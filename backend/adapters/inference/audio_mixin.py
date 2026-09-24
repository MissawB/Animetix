"""Audio processing mixin for Inference adapters."""

import base64  # noqa: E402
import io  # noqa: E402
import logging  # noqa: E402
import os  # noqa: E402
import tempfile  # noqa: E402
import wave  # noqa: E402
from typing import TYPE_CHECKING, Any, Dict, Optional  # noqa: E402

from adapters.inference.lazy_load_mixin import LazyLoadMixin  # noqa: E402
from core.domain.exceptions import InferenceError  # noqa: E402
from core.ports.inference_port import InferenceNotImplementedError  # noqa: E402
from core.utils.lazy_import import lazy_import  # noqa: E402
from core.utils.model_registry import get_verified_revision  # noqa: E402

torch = lazy_import("torch")
np = lazy_import("numpy")

logger = logging.getLogger("animetix.inference.audio_mixin")

# Ids des modèles chargés ici : ce sont aussi les clés de GPU_COSTS_MB que le
# bail VRAM lit (UnifiedInferenceAdapter._capability_costs).
STT_MODEL_ID = "kyutai/stt-1b-en_fr-trfs"
XTTS_MODEL_ID = "tts_models/multilingual/multi-dataset/xtts_v2"
AUDIOLDM_MODEL_ID = "cvssp/audioldm-s-full-v2"
DEFAULT_XTTS_SPEAKER = "Ana Florence"
DEFAULT_S2S_SYSTEM = "Tu es un assistant vocal francophone. Réponds brièvement."


class AudioMixin(LazyLoadMixin):
    """
    Mixin providing audio capabilities:
    - Voice Cloning (XTTS/RVC)
    - Soundscapes (AudioLDM)
    - Native S2S (Kyutai STT + XTTS cascade)
    """

    if TYPE_CHECKING:
        from core.domain.entities.ai_schemas import InferenceResponse

        def _log_usage(
            self,
            engine: str,
            input_tokens: int = 0,
            output_tokens: int = 0,
            units: int = 0,
            allocated_budget: int = 0,
        ) -> None: ...

        def generate(
            self,
            prompt: str,
            system_prompt: str = "...",
            thinking_budget: int = 0,
            thinking_mode: bool = False,
            include_logprobs: bool = False,
            **kwargs: Any,
        ) -> "InferenceResponse": ...

    def _load_xtts(self):
        if not torch.cuda.is_available():
            logger.warning(
                "⚠️ GPU CUDA non détecté. Chargement local des modèles audio désactivé."
            )
            raise InferenceError(
                "CUDA GPU is not available. Local audio models loading is disabled."
            )
        self._lazy_load("_tts_model", self._build_xtts, label="XTTS", on_error="raise")

    def _build_xtts(self):
        from TTS.api import TTS  # noqa: E402

        # Check for mounted local volume
        mount_path = os.getenv("GCP_MODELS_MOUNT_PATH", "/mnt/models")
        local_model_path = os.path.join(mount_path, "xtts_v2")
        # Le dossier seul ne prouve rien : sur le bucket de prod il n'a jamais
        # contenu qu'un `dummy.txt` (mesuré sur le L4 le 2026-09-12 : « [!]
        # Unknown config file type »). Sans `config.json`, c'est le hub.
        if os.path.isfile(os.path.join(local_model_path, "config.json")):
            logger.info(
                f"🎙️ Loading XTTS Model from local FUSE path: {local_model_path}"
            )
            self._tts_model = TTS(model_path=local_model_path)
        else:
            # Depuis le 2026-09-24 le modèle est cuit sous TTS_HOME (/opt/tts) :
            # coqui le trouve sans rien télécharger. Sans TTS_HOME, il le
            # retélécharge dans le disque en mémoire à chaque démarrage.
            logger.info(
                f"🎙️ Loading XTTS {XTTS_MODEL_ID} (coqui, TTS_HOME="
                f"{os.getenv('TTS_HOME', 'non défini : téléchargement')})"
            )
            self._tts_model = TTS(XTTS_MODEL_ID)

        if torch.cuda.is_available():
            self._tts_model.to("cuda")

    def _load_audioldm(self):
        if not torch.cuda.is_available():
            logger.warning(
                "⚠️ GPU CUDA non détecté. Chargement local des modèles audio désactivé."
            )
            raise InferenceError(
                "CUDA GPU is not available. Local audio models loading is disabled."
            )
        self._lazy_load(
            "_audioldm_pipeline",
            self._build_audioldm,
            label="AudioLDM",
            on_error="raise",
        )

    def _build_audioldm(self):
        from diffusers import AudioLDMPipeline  # noqa: E402

        logger.info("🎧 Loading AudioLDM for Soundscapes...")
        model_id = AUDIOLDM_MODEL_ID
        revision = get_verified_revision(model_id)
        self._audioldm_pipeline = AudioLDMPipeline.from_pretrained(
            model_id,
            revision=revision,
            torch_dtype=(torch.float16 if torch.cuda.is_available() else torch.float32),
        )
        if torch.cuda.is_available():
            self._audioldm_pipeline.to("cuda")

    def _load_stt(self):
        if not torch.cuda.is_available():
            logger.warning(
                "⚠️ GPU CUDA non détecté. Chargement local des modèles audio désactivé."
            )
            raise InferenceError(
                "CUDA GPU is not available. Local audio models loading is disabled."
            )
        self._lazy_load(
            "_stt_model", self._build_stt, label="Kyutai STT", on_error="raise"
        )

    def _build_stt(self):
        from transformers import (  # noqa: E402
            KyutaiSpeechToTextForConditionalGeneration,
            KyutaiSpeechToTextProcessor,
        )

        logger.info("🗣️ Loading Kyutai STT (en_fr, transformers)...")
        revision = get_verified_revision(STT_MODEL_ID)
        self._stt_processor = KyutaiSpeechToTextProcessor.from_pretrained(
            STT_MODEL_ID, revision=revision
        )
        self._stt_model = KyutaiSpeechToTextForConditionalGeneration.from_pretrained(
            STT_MODEL_ID, revision=revision, device_map="cuda", torch_dtype="auto"
        )

    def _transcribe(self, audio_input: bytes) -> str:
        """Stage 1: input audio bytes -> transcript text (EN/FR)."""
        from pydub import AudioSegment  # noqa: E402

        audio = (
            AudioSegment.from_file(io.BytesIO(audio_input))
            .set_frame_rate(24000)
            .set_channels(1)
        )
        samples = np.array(audio.get_array_of_samples()).astype(np.float32)
        samples /= float(1 << (8 * audio.sample_width - 1))

        # `KyutaiSpeechToTextProcessor.__call__` a pour signature
        # (images=None, text=None, videos=None, audio=None, **kwargs) : en
        # positionnel, `samples` atterrit dans `images` et est ignore.
        inputs = self._stt_processor(
            audio=samples, sampling_rate=24000, return_tensors="pt"
        ).to("cuda")
        with torch.no_grad():
            tokens = self._stt_model.generate(**inputs)
        return self._stt_processor.batch_decode(tokens, skip_special_tokens=True)[
            0
        ].strip()

    def _synthesize(self, text: str) -> bytes:
        """Stage 3: reply text -> WAV bytes via XTTS-v2 (French)."""
        self._load_xtts()
        if not self._tts_model:
            raise InferenceError("XTTS model not loaded.")
        wav = self._tts_model.tts(
            text=text, speaker=DEFAULT_XTTS_SPEAKER, language="fr"
        )
        pcm = np.asarray(wav, dtype=np.float32)
        return self._pcm_to_wav(pcm, 24000)

    def _pcm_to_wav(self, pcm, sample_rate: int) -> bytes:
        pcm_int16 = (np.clip(pcm, -1.0, 1.0) * 32767).astype(np.int16)
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(pcm_int16.tobytes())
        return buffer.getvalue()

    def clone_voice(
        self, text: str, reference_audio: bytes, language: str = "fr"
    ) -> bytes:
        """Utilise XTTS v2 pour le clonage de voix zero-shot."""
        # Bail VRAM `xtts` : chargement et synthèse sous le même bail.
        with self.gpu_budget.lease("xtts"):
            self._load_xtts()
            if not self._tts_model:
                raise InferenceError("XTTS model not loaded.")
            try:
                with tempfile.NamedTemporaryFile(
                    delete=False, suffix=".wav"
                ) as tmp_ref:
                    tmp_ref.write(reference_audio)
                    tmp_ref_path = tmp_ref.name
                with tempfile.NamedTemporaryFile(
                    delete=False, suffix=".wav"
                ) as tmp_out:
                    tmp_out_path = tmp_out.name

                self._tts_model.tts_to_file(
                    text=text,
                    speaker_wav=tmp_ref_path,
                    language=language,
                    file_path=tmp_out_path,
                )

                with open(tmp_out_path, "rb") as f:
                    audio_data = f.read()

                os.unlink(tmp_ref_path)
                os.unlink(tmp_out_path)

                self._log_usage(engine="transformers:xtts_v2", units=1)
                return audio_data
            except Exception as e:
                logger.error(f"❌ Voice Cloning failed: {e}")
                raise InferenceError(f"Voice cloning failed: {str(e)}") from e

    def generate_soundscape(
        self, video_metadata: Dict[str, Any], prompt: Optional[str] = None
    ) -> str:
        """Génère une ambiance sonore via AudioLDM."""
        # Bail VRAM `audioldm` : chargement et génération sous le même bail.
        with self.gpu_budget.lease("audioldm"):
            self._load_audioldm()
            if not self._audioldm_pipeline:
                raise InferenceError("AudioLDM pipeline not loaded.")
            try:
                import scipy.io.wavfile as wavfile  # noqa: E402

                actions = video_metadata.get("actions", [])
                scene = video_metadata.get("scene", "generic environment")
                base_prompt = f"Soundscape for {scene}, featuring {', '.join(actions) if actions else 'ambient sounds'}."
                final_prompt = f"{prompt}. {base_prompt}" if prompt else base_prompt

                audio_output = self._audioldm_pipeline(
                    final_prompt, num_inference_steps=10, audio_length_in_s=5.0
                )
                waveform = audio_output.audios[0]

                buffer = io.BytesIO()
                wavfile.write(buffer, 16000, waveform)

                self._log_usage(engine="transformers:audioldm", units=1)
                return f"data:audio/wav;base64,{base64.b64encode(buffer.getvalue()).decode('utf-8')}"
            except Exception as e:
                logger.error(f"❌ Soundscape generation failed: {e}")
                raise InferenceError(f"Soundscape generation failed: {str(e)}") from e

    def speech_to_speech(self, audio_input: bytes, system_prompt: str = "") -> bytes:
        """End-to-End Voice via the Kyutai STT -> LLM -> XTTS cascade.

        Stage 1 STT (kyutai/stt-1b-en_fr-trfs, transformers) -> stage 2 LLM
        (self.generate) -> stage 3 TTS (XTTS-v2, French).

        Stage 2 needs a host that actually serves text. Since the 2026-08-26
        extraction that is `animetix-llm` (SERVES_TEXT=1), not the brain: the
        brain image no longer ships Ollama at all, so this cascade cannot run
        there. Requires an LLM-capable host (UnifiedInferenceAdapter against a
        live model server).
        """
        if not audio_input:
            raise InferenceError("Audio input is empty")

        try:
            # Trois baux à la suite, jamais emboîtés : `stt` (chargement +
            # transcription), puis `llm` (pris par `generate` lui-même), puis
            # `xtts` (chargement + synthèse dans `_synthesize`). Le GPU n'a
            # donc jamais à tenir deux modèles de la cascade en même temps.
            with self.gpu_budget.lease("stt"):
                self._load_stt()
                transcript = self._transcribe(audio_input)
            try:
                reply = self.generate(
                    prompt=transcript,
                    system_prompt=system_prompt or DEFAULT_S2S_SYSTEM,
                ).text
            except InferenceNotImplementedError as e:
                raise InferenceError(
                    "S2S requires an LLM-capable host (no generate available)."
                ) from e
            with self.gpu_budget.lease("xtts"):
                audio_bytes = self._synthesize(reply)
            self._log_usage(engine="kyutai_stt+xtts", units=1)
            return audio_bytes
        except InferenceError:
            raise
        except Exception as e:
            logger.error(f"❌ S2S failed: {e}")
            raise InferenceError(f"Native S2S failed: {str(e)}") from e
