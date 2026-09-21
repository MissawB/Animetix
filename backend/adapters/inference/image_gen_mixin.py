"""Image generation and transformation mixin for Inference adapters."""

import base64  # noqa: E402
import os  # noqa: E402
import tempfile  # noqa: E402
from io import BytesIO  # noqa: E402
from typing import TYPE_CHECKING, Dict, List  # noqa: E402

from adapters.inference.lazy_load_mixin import LazyLoadMixin  # noqa: E402
from core.domain.exceptions import InferenceError  # noqa: E402
from core.utils.lazy_import import lazy_import  # noqa: E402
from core.utils.local_models import (  # noqa: E402
    DIFFUSION_QUANT,
    LOCAL_DIFFUSION_MODEL_ID,
    LOCAL_VIDEO_DIFFUSION_MODEL,
)
from core.utils.model_registry import (  # noqa: E402
    resolve_trust_remote_code,
    trusted_revision,
)

torch = lazy_import("torch")
np = lazy_import("numpy")
imageio = lazy_import("imageio")
Image = lazy_import("PIL.Image")
ImageDraw = lazy_import("PIL.ImageDraw")
ImageFont = lazy_import("PIL.ImageFont")

import logging  # noqa: E402

logger = logging.getLogger("animetix.inference.image_gen_mixin")


def _enable_vae_tiling(pipe) -> None:
    """Le tuilage du VAE quand le pipeline le propose. `Flux2KleinPipeline`
    ne l'a pas : mesuré le 2026-09-21, l'AttributeError faisait échouer le
    premier chargement (419 s pour la première image au lieu de 20)."""
    tile = getattr(pipe, "enable_vae_tiling", None)
    if callable(tile):
        tile()


def diffusion_family(model_id: str) -> str:
    """« dit » pour les transformeurs de flux récents (FLUX.2 [klein], Z-Image,
    Qwen-Image) : bf16 natif, pas de variante fp16, chargés par la classe de
    leur `model_index.json` ; « turbo » pour SD/SDXL-Turbo ; « flux1 » pour
    FLUX.1 ; « sd » sinon. Essai comparatif du 2026-09-21 (klein 4B et
    Z-Image-Turbo, tous deux Apache-2.0 et présents dans diffusers 0.39)."""
    low = model_id.lower()
    if any(k in low for k in ("flux.2", "z-image", "qwen-image")):
        return "dit"
    if "turbo" in low:
        return "turbo"
    if "flux" in low:
        return "flux1"
    return "sd"


def sampling_for(model_id: str) -> tuple[int, float]:
    """(pas, guidance) par modèle, tels que leurs cartes les donnent :
    FLUX.2 [klein] 4 pas à guidance 1,0 ; Z-Image-Turbo 9 pas sans CFG ;
    FLUX.1-schnell 4 pas sans CFG ; SD/SDXL-Turbo 1 pas ; sinon 30 pas à 7,5."""
    low = model_id.lower()
    if "klein" in low:
        return 4, 1.0
    if "z-image-turbo" in low:
        return 9, 0.0
    if "schnell" in low:
        return 4, 0.0
    if "turbo" in low:
        return 1, 0.0
    return 30, 7.5


class CrossFrameAttentionProcessor:
    """Attention inter-images (FateZero « lite ») : chaque image attend aussi
    sur la première du lot, pour garder une apparence stable d'une image à
    l'autre.

    Enveloppe le processeur d'ORIGINE de la couche et lui délègue le calcul.
    L'ancienne version appelait `attn.processor.__call__` -- or après
    `unet.set_attn_processor(proc)`, `attn.processor` EST ce processeur :
    récursion sans fin, la clé doublant à chaque niveau (image d'ancrage
    reconcaténée), jusqu'à saturer n'importe quel GPU. Mesuré le 2026-09-12 :
    « Tried to allocate 10.00 GiB » sur un L4 de 24 Go, « 11.9 GiB » sur
    8 Go, même traceback empilé sur `image_gen_mixin.py:51`. FateZero n'avait
    donc jamais rendu une vidéo, sur aucune carte.

    L'ancrage ne vaut que pour l'auto-attention (attn1) ; l'attention croisée
    sur le texte (attn2) passe telle quelle.
    """

    def __init__(self, base_processor, unet_chunk_size=2):
        if isinstance(base_processor, CrossFrameAttentionProcessor):
            raise ValueError(
                "CrossFrameAttentionProcessor ne peut pas envelopper un "
                "CrossFrameAttentionProcessor : ce serait la récursion d'origine."
            )
        self.base_processor = base_processor
        self.unet_chunk_size = unet_chunk_size

    def __call__(
        self,
        attn,
        hidden_states,
        encoder_hidden_states=None,
        attention_mask=None,
        **kwargs,
    ):
        if encoder_hidden_states is None:
            batch_size = hidden_states.shape[0]
            anchor_frame = hidden_states[0:1].expand(batch_size, -1, -1)
            encoder_hidden_states = torch.cat([hidden_states, anchor_frame], dim=1)
        return self.base_processor(
            attn, hidden_states, encoder_hidden_states, attention_mask, **kwargs
        )


class ImageGenMixin(LazyLoadMixin):
    """Provides image generation, transformation, and inpainting capabilities."""

    if TYPE_CHECKING:

        def _log_usage(
            self,
            engine: str,
            input_tokens: int = 0,
            output_tokens: int = 0,
            units: int = 0,
            allocated_budget: int = 0,
        ) -> None: ...

    def _get_dtype(self):
        return torch.float16 if torch.cuda.is_available() else torch.float32

    def _get_variant(self):
        return "fp16" if self._get_dtype() == torch.float16 else None

    def _diffusion_load_kwargs(self) -> dict:
        """Arguments de chargement communs aux trois pipelines image.

        En nf4 (`DIFFUSION_QUANT`), FLUX ne tient a cote du LLM resident sur
        le L4 qu'avec `transformer` et `text_encoder_2` (T5-XXL) quantifies
        en 4 bits par bitsandbytes ; le calcul reste en bf16 et le `variant`
        fp16 n'a plus de sens sur des poids quantifies."""
        model_id = getattr(self, "model_id", LOCAL_DIFFUSION_MODEL_ID)
        family = diffusion_family(model_id)
        if family == "dit" and DIFFUSION_QUANT != "nf4":
            # bf16 natif, aucune variante fp16 publiée ; klein 4B tient en
            # ~13 Go avec l'offload CPU, Z-Image-Turbo en ~13 Go de pic.
            return {"torch_dtype": torch.bfloat16}
        if DIFFUSION_QUANT != "nf4":
            return {"torch_dtype": self._get_dtype(), "variant": self._get_variant()}
        from diffusers import PipelineQuantizationConfig  # noqa: E402

        return {
            "torch_dtype": torch.bfloat16,
            "quantization_config": PipelineQuantizationConfig(
                quant_backend="bitsandbytes_4bit",
                quant_kwargs={
                    "load_in_4bit": True,
                    "bnb_4bit_quant_type": "nf4",
                    "bnb_4bit_compute_dtype": torch.bfloat16,
                },
                # FLUX.1 : T5-XXL est `text_encoder_2` ; les DiT récents n'ont
                # qu'un encodeur (Qwen3), `text_encoder`.
                components_to_quantize=(
                    ["transformer", "text_encoder"]
                    if family == "dit"
                    else ["transformer", "text_encoder_2"]
                ),
            ),
        }

    def _place_diffusion_pipe(self, pipe) -> None:
        """Placement GPU des pipelines image : `.to("cuda")` puis offload CPU.

        En nf4, bitsandbytes charge deja ses modules 4 bits sur le GPU et
        `PipelineUtils.to()` ne sait les deplacer qu'a condition de versions
        (accelerate >= 1.1, transformers > 4.44) -- on s'en passe : l'offload
        CPU place chaque composant a la demande, quantifie ou non."""
        model_id = getattr(self, "model_id", LOCAL_DIFFUSION_MODEL_ID)
        if DIFFUSION_QUANT != "nf4" and diffusion_family(model_id) != "dit":
            pipe.to("cuda")
        # Famille dit : jamais `.to("cuda")` d'abord — Z-Image-Turbo en bf16
        # (12 Go de DiT + 8 Go d'encodeur) ne tient sur le L4 qu'un composant
        # à la fois ; l'offload CPU place chacun à la demande.
        pipe.enable_model_cpu_offload()

    def _existing_diffusion_pipe(self):
        """Le premier pipeline FLUX déjà chargé, pour en partager les composants.

        Mesuré sur le L4 (2026-09-17) : chaque pipeline (txt2img, img2img,
        inpaint) chargé par `from_pretrained` relit 34 Go par gcsfuse (~11 min)
        et pose sa propre copie nf4 en VRAM (~10 Go) -- deux pipelines ne
        tiennent plus à côté de rien. `from_pipe` réutilise transformer, T5,
        CLIP et VAE déjà en mémoire : zéro téléchargement, zéro VRAM en plus.
        """
        for attr in ("pipe", "_img2img_pipe", "_inpaint_pipe"):
            existing = getattr(self, attr, None)
            if existing is not None:
                return existing
        return None

    def _load_txt2img(self):
        if not torch.cuda.is_available():
            raise InferenceError("CUDA GPU is not available for local diffusion.")
        self._lazy_load("pipe", self._build_txt2img, label="txt2img")

    def _build_txt2img(self):
        from diffusers import AutoPipelineForText2Image  # noqa: E402

        model_id = getattr(self, "model_id", LOCAL_DIFFUSION_MODEL_ID)
        shared = self._existing_diffusion_pipe()
        if shared is not None:
            logger.info(f"🏗️ Txt2Img depuis les composants déjà chargés ({model_id})")
            self.pipe = AutoPipelineForText2Image.from_pipe(shared)
            _enable_vae_tiling(self.pipe)
            return
        logger.info(f"🏗️ Loading Txt2Img: {model_id}")
        loader = AutoPipelineForText2Image
        if diffusion_family(model_id) == "dit":
            # `AutoPipelineForText2Image` ne connaît pas toutes les classes
            # récentes ; `DiffusionPipeline` prend celle du `model_index.json`
            # (Flux2KleinPipeline, ZImagePipeline).
            from diffusers import DiffusionPipeline  # noqa: E402

            loader = DiffusionPipeline
        self.pipe = loader.from_pretrained(
            model_id,
            trust_remote_code=resolve_trust_remote_code(model_id),
            revision=trusted_revision(model_id) or "main",
            **self._diffusion_load_kwargs(),
        )
        self._place_diffusion_pipe(self.pipe)
        _enable_vae_tiling(self.pipe)

    def _load_img2img(self):
        if not torch.cuda.is_available():
            raise InferenceError("CUDA GPU is not available for local diffusion.")
        self._lazy_load("_img2img_pipe", self._build_img2img, label="img2img")

    def _build_img2img(self):
        from diffusers import AutoPipelineForImage2Image  # noqa: E402

        model_id = getattr(self, "model_id", LOCAL_DIFFUSION_MODEL_ID)
        if diffusion_family(model_id) == "dit":
            # FLUX.2 [klein] génère ET édite avec le même pipeline (`image=`
            # références) : pas de classe img2img à part, pas de `strength`.
            self._load_txt2img()
            self._img2img_pipe = self.pipe
            return
        shared = self._existing_diffusion_pipe()
        if shared is not None:
            logger.info(f"🏗️ Img2Img depuis les composants déjà chargés ({model_id})")
            self._img2img_pipe = AutoPipelineForImage2Image.from_pipe(shared)
            return
        logger.info(f"🏗️ Loading Img2Img: {model_id}")
        self._img2img_pipe = AutoPipelineForImage2Image.from_pretrained(
            model_id,
            trust_remote_code=resolve_trust_remote_code(model_id),
            revision=trusted_revision(model_id) or "main",
            **self._diffusion_load_kwargs(),
        )
        self._place_diffusion_pipe(self._img2img_pipe)

    def _load_video_pipe(self):
        if not torch.cuda.is_available():
            raise InferenceError("CUDA GPU is not available for local diffusion.")
        self._lazy_load("_video_pipe", self._build_video_pipe, label="video")

    def _build_video_pipe(self):
        """Pipeline img2img propre a la video (SD/SDXL-Turbo, jamais FLUX).

        `transform_video_to_anime` pose un processeur d'attention inter-images
        sur `pipe.unet` : FLUX n'a pas d'UNet, la famille SD/SDXL si. Petit
        et sans `transformer`, ce pipeline ne se quantifie pas (nf4 ne vise
        que l'image) ; `model_id` reste l'override du modele image."""
        from diffusers import AutoPipelineForImage2Image  # noqa: E402

        logger.info(f"🏗️ Loading video Img2Img: {LOCAL_VIDEO_DIFFUSION_MODEL}")
        self._video_pipe = AutoPipelineForImage2Image.from_pretrained(
            LOCAL_VIDEO_DIFFUSION_MODEL,
            torch_dtype=self._get_dtype(),
            variant=self._get_variant(),
            trust_remote_code=resolve_trust_remote_code(LOCAL_VIDEO_DIFFUSION_MODEL),
            revision=trusted_revision(LOCAL_VIDEO_DIFFUSION_MODEL) or "main",
        )
        self._video_pipe.to("cuda")
        self._video_pipe.enable_model_cpu_offload()

    def _load_inpainting(self):
        if not torch.cuda.is_available():
            raise InferenceError("CUDA GPU is not available for local diffusion.")
        self._lazy_load("_inpaint_pipe", self._build_inpainting, label="inpainting")

    def _build_inpainting(self):
        from diffusers import AutoPipelineForInpainting  # noqa: E402

        model_id = getattr(self, "model_id", LOCAL_DIFFUSION_MODEL_ID)
        shared = self._existing_diffusion_pipe()
        if shared is not None:
            logger.info(
                f"🏗️ Inpainting depuis les composants déjà chargés ({model_id})"
            )
            self._inpaint_pipe = AutoPipelineForInpainting.from_pipe(shared)
            return
        logger.info(f"🏗️ Loading Inpainting: {model_id}")
        self._inpaint_pipe = AutoPipelineForInpainting.from_pretrained(
            model_id,
            trust_remote_code=resolve_trust_remote_code(model_id),
            revision=trusted_revision(model_id) or "main",
            **self._diffusion_load_kwargs(),
        )
        self._place_diffusion_pipe(self._inpaint_pipe)

    def generate_image(self, prompt: str, style: str = "") -> str:
        # Bail VRAM `flux` : chargement et inférence sous le même bail.
        with self.gpu_budget.lease("flux"):
            self._load_txt2img()
            try:
                model_id = getattr(self, "model_id", LOCAL_DIFFUSION_MODEL_ID)
                num_steps, guidance_scale = sampling_for(model_id)
                image = self.pipe(
                    prompt=f"{prompt}, {style}",
                    num_inference_steps=num_steps,
                    guidance_scale=guidance_scale,
                ).images[0]
                self._log_usage(engine=f"diffusers:{model_id}:txt2img", units=1)
                buffered = BytesIO()
                image.save(buffered, format="JPEG", quality=85)
                return f"data:image/jpeg;base64,{base64.b64encode(buffered.getvalue()).decode('utf-8')}"
            except Exception as e:
                logger.error(f"❌ Image Gen failed: {e}")
                raise InferenceError(f"Image generation failed: {e}") from e

    def generate_sprite(self, prompt: str, style: str = "") -> str:
        """Génère un sprite de personnage sur fond blanc pour un détourage facile."""
        sprite_prompt = (
            f"character sprite, full body standing, anime style, {prompt}, "
            f"centered, isolated on pure white background, masterpiece, high quality, "
            f"game asset, concept art"
        )
        return self.generate_image(sprite_prompt, style)

    def transform_image_to_anime(
        self, image_data: bytes, studio_style: str = "", prompt: str = ""
    ) -> str:
        # Bail VRAM `flux` : chargement et inférence sous le même bail.
        with self.gpu_budget.lease("flux"):
            self._load_img2img()
            try:
                model_id = getattr(self, "model_id", LOCAL_DIFFUSION_MODEL_ID)
                pil_img = (
                    Image.open(BytesIO(image_data)).convert("RGB").resize((512, 512))
                )
                if diffusion_family(model_id) == "dit":
                    steps, guidance = sampling_for(model_id)
                    res = self._img2img_pipe(
                        prompt=f"anime style, {studio_style}, {prompt}",
                        image=[pil_img],
                        num_inference_steps=steps,
                        guidance_scale=guidance,
                    ).images[0]
                else:
                    res = self._img2img_pipe(
                        prompt=f"anime style, {studio_style}, {prompt}",
                        image=pil_img,
                        strength=0.5,
                        num_inference_steps=2 if "turbo" in model_id.lower() else 20,
                    ).images[0]
                self._log_usage(engine=f"diffusers:{model_id}:img2img", units=1)
                buf = BytesIO()
                res.save(buf, format="JPEG")
                return f"data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode('utf-8')}"
            except Exception as e:
                logger.error(f"❌ Img2Anime failed: {e}")
                raise InferenceError(f"Style transfer failed: {e}") from e

    def transform_video_to_anime(
        self, video_data: bytes, studio_style: str = "", prompt: str = ""
    ) -> str:
        # Pipeline video dedie (SD/SDXL-Turbo) : le processeur d'attention
        # inter-images ci-dessous a besoin d'un UNet, que FLUX n'a pas.
        # Bail VRAM `sdxl_turbo` : chargement et inférence sous le même bail.
        with self.gpu_budget.lease("sdxl_turbo"):
            self._load_video_pipe()
            try:
                # Import local, comme les pipelines : imageio ne se charge que
                # si une vidéo arrive, pas à l'import du module.
                from core.utils.video_frames import read_video
                from PIL import Image as PILImage  # noqa: E402

                frames, fps = read_video(video_data)
                pil_frames = [PILImage.fromarray(f).resize((512, 512)) for f in frames]
                input_frames = pil_frames[:8]
                unet = self._video_pipe.unet
                # Un processeur inter-images PAR couche, chacun enveloppant le
                # processeur d'origine de sa couche ; les originaux sont remis
                # après (pas un `AttnProcessor()` neuf, qui laisserait l'UNet
                # sur le chemin lent sans SDPA pour toutes les vidéos suivantes).
                original_processors = dict(unet.attn_processors)
                unet.set_attn_processor(
                    {
                        name: CrossFrameAttentionProcessor(
                            proc, unet_chunk_size=len(input_frames)
                        )
                        for name, proc in original_processors.items()
                    }
                )
                try:
                    styled_images = self._video_pipe(
                        prompt=[f"anime style, {studio_style}, {prompt}"]
                        * len(input_frames),
                        image=input_frames,
                        strength=0.6,
                        num_inference_steps=20,
                    ).images
                finally:
                    unet.set_attn_processor(original_processors)
                with tempfile.NamedTemporaryFile(
                    delete=False, suffix=".mp4"
                ) as tmp_out:
                    writer = imageio.get_writer(tmp_out.name, fps=fps)
                    for img in styled_images:
                        writer.append_data(np.array(img))
                    writer.close()
                    with open(tmp_out.name, "rb") as f:
                        res_base64 = base64.b64encode(f.read()).decode("utf-8")
                os.unlink(tmp_out.name)
                self._log_usage(
                    engine=f"diffusers:{LOCAL_VIDEO_DIFFUSION_MODEL}:fatezero_lite",
                    units=len(input_frames),
                )
                return f"data:video/mp4;base64,{res_base64}"
            except Exception as e:
                logger.error(f"❌ Video2Anime failed: {e}")
                raise InferenceError(f"Style transfer failed: {e}") from e

    def inpaint_text_bubbles(self, image_data: bytes, bubbles: List[Dict]) -> str:
        from PIL import (
            Image as PILImage,  # noqa: E402
            ImageDraw as PILImageDraw,
            ImageFont as PILImageFont,
        )

        # Bail VRAM `flux` : chargement et inférence sous le même bail ; le
        # `with` enveloppe le `try` pour qu'un refus du bail remonte tel quel.
        with self.gpu_budget.lease("flux"):
            try:
                init_image = PILImage.open(BytesIO(image_data)).convert("RGB")
                w, h = init_image.size
                try:
                    self._load_inpainting()
                except Exception as e:
                    logger.warning(
                        f"Could not load inpainting model, falling back to basic replacement: {e}"
                    )
                if hasattr(self, "_inpaint_pipe") and self._inpaint_pipe:
                    mask = PILImage.new("L", (w, h), 0)
                    d = PILImageDraw.Draw(mask)
                    for b in bubbles:
                        bbox = b.get("bbox")
                        if bbox:
                            d.rectangle(bbox, fill=255)
                    model_id = getattr(self, "model_id", LOCAL_DIFFUSION_MODEL_ID)
                    inpainted = self._inpaint_pipe(
                        prompt="clean manga bubble, no text, white background",
                        image=init_image,
                        mask_image=mask,
                        num_inference_steps=4 if "turbo" in model_id.lower() else 25,
                    ).images[0]
                else:
                    inpainted = init_image.copy()
                    d = PILImageDraw.Draw(inpainted)
                    for b in bubbles:
                        bbox = b.get("bbox")
                        if bbox:
                            d.rectangle(bbox, fill="white")
                d_final = PILImageDraw.Draw(inpainted)
                try:
                    font = PILImageFont.truetype("arial.ttf", 20)
                except Exception:
                    font = PILImageFont.load_default()
                for b in bubbles:
                    bbox, text = b.get("bbox"), b.get("text")
                    if bbox and text:
                        x1, y1, x2, y2 = bbox
                        t_bbox = d_final.textbbox((0, 0), text, font=font)
                        t_w, t_h = t_bbox[2] - t_bbox[0], t_bbox[3] - t_bbox[1]
                        d_final.text(
                            ((x1 + x2) / 2 - t_w / 2, (y1 + y2) / 2 - t_h / 2),
                            text,
                            fill="black",
                            font=font,
                        )
                buf = BytesIO()
                inpainted.save(buf, format="JPEG", quality=85)
                self._log_usage(engine="vision:inpaint", units=1)
                return f"data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode('utf-8')}"
            except Exception as e:
                logger.error(f"❌ Inpaint failed: {e}")
                raise InferenceError(f"Inpainting failed: {e}") from e
