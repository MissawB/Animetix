import logging
from typing import Any, Dict

from core.ports.inference_port import InferencePort

logger = logging.getLogger("animetix.audio")


# Ce module a longtemps porté une seconde classe `VoiceCloningService`, homonyme
# de `core/domain/services/voice_cloning_service.py`. Le conteneur servait
# celle-ci alors que ses deux appelants invoquaient `.clone(...)`, méthode
# qu'elle n'avait pas : toute requête levait. Supprimée le 2026-08-10, une fois
# le câblage corrigé — son seul apport propre était un appel de « lissage LNN »
# sur un signal constant codé en dur, dont le résultat était jeté sans jamais
# toucher l'audio rendu. Ne pas réintroduire d'homonyme ici.


class NativeSpeechLLMService:
    """
    Service d'interaction End-to-End Voice (Speech-to-Speech).
    """

    def __init__(self, inference_engine: InferencePort):
        self.inference_engine = inference_engine

    def process_voice_interaction(
        self, user_audio_input: bytes, persona_prompt: str = ""
    ) -> Dict[str, Any]:
        """
        Traite une requête vocale entrante et génère une réponse vocale directe.
        """
        logger.info("🎧 Native S2S: Processing real-time voice input...")

        response_audio = self.inference_engine.speech_to_speech(
            audio_input=user_audio_input, system_prompt=persona_prompt
        )

        if not response_audio:
            return {
                "status": "error",
                "audio_data": b"",
                "message": "Voice processing failed.",
            }

        return {
            "status": "success",
            "audio_data": response_audio,
            "latency_note": "End-to-End processed without intermediate text.",
        }
