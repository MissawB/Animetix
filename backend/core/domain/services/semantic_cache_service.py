import logging
from typing import Optional

from core.ports.cache_port import SemanticCachePort
from core.ports.inference_port import InferencePort

logger = logging.getLogger("animetix.cache")


class SemanticCacheService:
    """
    Service de mise en cache sémantique pour réduire les coûts et la latence des appels LLM.
    Utilise un port de persistance (SemanticCachePort) pour isoler le domaine de l'infrastructure Django.
    """

    def __init__(
        self,
        inference_engine: Optional[InferencePort] = None,
        cache_port: Optional[SemanticCachePort] = None,
        similarity_threshold: Optional[float] = None,
    ):
        self.inference_engine = inference_engine
        self.cache_port = cache_port
        # None = correspondance EXACTE seulement (défaut depuis le 2026-09-25).
        # Mesuré sur des questions françaises : aucun encodeur ne sépare une
        # paraphrase d'une question voisine. « Recommande-moi un MANGA comme
        # Steins;Gate » cote 0,902 contre sa version ANIME, au-dessus de vraies
        # paraphrases (0,852) ; les e5 multilingues montent à 0,991. Avec un
        # seuil, le cache servirait la réponse d'une AUTRE question.
        self.similarity_threshold = similarity_threshold

    def get_cached_response(self, query: str) -> Optional[str]:
        """Cherche une réponse en cache via correspondance exacte ou similarité sémantique."""
        if not self.cache_port:
            return None

        try:
            # 1. Tentative de correspondance exacte (très rapide)
            exact = self.cache_port.get(query)
            if exact:
                logger.info(f"⚡ [Cache] Exact hit for: {query[:50]}...")
                return exact

            # 2. Vectoriel, seulement si un seuil a été choisi explicitement
            if (
                self.similarity_threshold is not None
                and self.inference_engine
                and hasattr(self.inference_engine, "get_text_embedding")
            ):
                emb = self.inference_engine.get_text_embedding(query)
                res = self.cache_port.get_semantic(emb, self.similarity_threshold)
                if res:
                    logger.info("🧠 [Cache] Semantic hit")
                    return res

            return None
        except Exception as e:
            logger.error(f"Cache Retrieval Error: {e}")
            return None

    def set_cached_response(self, query: str, response: str):
        """Stocke une réponse dans le cache avec son embedding."""
        if not self.cache_port:
            return

        try:
            emb = []
            if (
                self.similarity_threshold is not None
                and self.inference_engine
                and hasattr(self.inference_engine, "get_text_embedding")
            ):
                emb = self.inference_engine.get_text_embedding(query)

            self.cache_port.set(query, emb, response)
            logger.info(f"💾 [Cache] Stored response for: {query[:50]}...")
        except Exception as e:
            logger.error(f"Cache Storage Error: {e}")
