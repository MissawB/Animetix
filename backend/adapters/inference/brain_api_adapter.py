import base64
import logging
import os
import time
from typing import Any, Dict, List, Optional

import httpx
from adapters.inference.brain_api_capabilities import BrainAPICapabilitiesMixin
from adapters.inference.reachability_health_mixin import ReachabilityHealthCheckMixin
from core.domain.entities.ai_schemas import (
    InferenceMetadata,
    InferenceResponse,
    TokenLogProb,
)
from core.domain.exceptions import ConfigurationError
from core.ports.inference_port import InferencePort
from core.ports.usage_port import UsagePort
from core.utils.inference_config import check_llm_config
from core.utils.security import safe_http_request

logger = logging.getLogger("animetix.inference.brain")

# Jetons d'identite Google, pour appeler un service Cloud Run qui n'accorde
# plus `run.invoker` a `allUsers`. Le `X-API-Key` applicatif reste : il valide
# QUI parle a l'application, le jeton valide qui a le droit de reveiller le
# service. Les deux repondent a des questions differentes.
#
# Le cache est indexe par AUDIENCE parce que cet adaptateur parle a deux URL
# (texte et vision) : Cloud Run verifie l'audience, donc un jeton emis pour
# l'une est rejete par l'autre.
_TOKEN_CACHE: Dict[str, tuple] = {}
# 50 min : les jetons Google valent 1 h, on renouvelle avant la falaise sans
# relire l'expiration reelle, qui demanderait de decoder le JWT.
_TOKEN_TTL_SECONDS = 3000
# Duree du cache NEGATIF, quand aucun jeton n'est disponible.
_NEGATIVE_TTL_SECONDS = 60


def _on_cloud_run() -> bool:
    """Cloud Run pose `K_SERVICE` sur ses services et `CLOUD_RUN_JOB` sur ses
    jobs. Les deux comptent : les 9 jobs appellent le brain autant que le web.
    """
    return bool(os.getenv("K_SERVICE") or os.getenv("CLOUD_RUN_JOB"))


def _fetch_id_token(audience: str) -> str:
    """Le seul point d'appel a google-auth, isole pour rester remplacable.

    Import local : le module doit s'importer meme la ou google-auth n'est pas
    installe (outillage, tests hors image web).
    """
    from google.auth.transport.requests import Request
    from google.oauth2 import id_token

    return id_token.fetch_id_token(Request(), audience)


def _identity_token(audience: str) -> Optional[str]:
    """Jeton pour `audience`, ou ``None`` s'il n'y en a pas a avoir.

    ``None`` n'est pas une erreur : en local il n'existe pas de serveur de
    metadonnees et le brain n'est pas protege par IAM. En production, un
    en-tete absent devient un 403 visible de Cloud Run -- ce qui vaut mieux
    qu'une exception qui ferait tomber toute la generation sur un hoquet du
    serveur de metadonnees.
    """
    if not _on_cloud_run():
        # Rien a tenter : hors Cloud Run il n'y a pas de serveur de
        # metadonnees, et l'interroger coute un delai d'attente complet. C'est
        # ce qui faisait passer la suite du brain de 84 s a 164 s.
        return None
    now = time.time()
    cached = _TOKEN_CACHE.get(audience)
    if cached is not None and cached[1] > now:
        return cached[0]
    try:
        token = _fetch_id_token(audience)
    except Exception:
        # L'echec est mis en cache, BRIEVEMENT. Sans ce cache negatif, chaque
        # appel repaie le delai d'attente du serveur de metadonnees la ou il
        # n'y en a pas : mesure sur la suite du brain, 84 s au depart et plus
        # de 600 s une fois le jeton branche. Court, parce qu'un hoquet
        # passager ne doit pas condamner l'audience pour la duree d'un jeton.
        logger.debug("Pas de jeton d'identite pour %s", audience, exc_info=True)
        _TOKEN_CACHE[audience] = (None, now + _NEGATIVE_TTL_SECONDS)
        return None
    _TOKEN_CACHE[audience] = (token, now + _TOKEN_TTL_SECONDS)
    return token


class BrainAPIAdapter(
    BrainAPICapabilitiesMixin, ReachabilityHealthCheckMixin, InferencePort
):
    """
    Client pour l'API centrale d'Animetix (Brain), orchestrant les modèles SOTA.
    """

    def __init__(
        self,
        api_url: Optional[str] = None,
        api_key: Optional[str] = None,
        usage_port: Optional[UsagePort] = None,
        model: Optional[str] = None,
        vision_api_url: Optional[str] = None,
        vision_api_key: Optional[str] = None,
    ):
        super().__init__(usage_port=usage_port)
        # Revue 1 (2026-08-26) : le repli d'environnement visait BRAIN_API_URL.
        # Le conteneur passe déjà api_url=os.getenv("LLM_API_URL", "") -- une
        # chaîne VIDE si la variable manque -- donc ce repli composait
        # SILENCIEUSEMENT le brain (une chaîne vide est falsy) et
        # check_llm_config validait une URL de brain bien formée sans rien
        # lever. Le repli vise désormais LLM_API_URL/LLM_API_KEY : sans eux,
        # l'adaptateur échoue bruyamment plutôt que de dialer le mauvais
        # service.
        self.api_url = api_url or os.getenv("LLM_API_URL")
        config_error = check_llm_config(self.api_url)
        if config_error:
            raise ConfigurationError(config_error)
        self.api_key = api_key or os.getenv("LLM_API_KEY")
        # Tag servi par le brain pour CET adaptateur. None = le modèle par défaut du
        # brain. Permet d'épingler un rôle (modération) sur un modèle plus petit sans
        # dupliquer l'adaptateur ni router côté serveur.
        self.model = model
        # `BrainAPICapabilitiesMixin` (vision/audio/3D/manga) n'a PAS déménagé
        # avec le texte : ces routes restent servies par le brain. Sans
        # vision_api_url explicite, repli sur api_url pour ne pas casser les
        # constructions existantes (adaptateur texte-seul, tests).
        self.vision_api_url = vision_api_url or self.api_url
        # Revue finale (2026-08-26) : la découpe ne portait que sur l'URL. Les
        # deux images valident contre DEUX secrets distincts (`_pick_api_key`
        # dans brain_service.py : l'image LLM ne monte que LLM_API_KEY, l'image
        # vision que BRAIN_API_KEY), donc envoyer une clé unique aux deux
        # destinations = 401 sur les 28 routes de `BrainAPICapabilitiesMixin`.
        # Symétrique de `vision_api_url` : repli sur `api_key` pour que les
        # constructions mono-service (tests, adaptateur texte-seul) ne changent
        # pas de comportement.
        self.vision_api_key = vision_api_key or self.api_key

    def _get_headers(
        self, api_key: Optional[str] = None, audience: Optional[str] = None
    ) -> Dict[str, str]:
        """En-têtes pour la destination visée. Sans argument : la clé texte.

        L'argument existe parce que cet adaptateur parle à DEUX services. Le
        défaut reste la clé texte : `stream_generate`, `astream_generate` et
        `health_check` composent tous `self.api_url`.
        """
        key = self.api_key if api_key is None else api_key
        headers = {"X-API-Key": key} if key else {}
        destination = audience or self.api_url
        if destination:
            token = _identity_token(destination)
            if token:
                headers["Authorization"] = f"Bearer {token}"
        return headers

    @staticmethod
    def _b64(data: bytes) -> str:
        return base64.b64encode(data).decode("utf-8")

    def _post(
        self,
        path: str,
        body: Dict[str, Any],
        key: Optional[str] = None,
        *,
        what: str,
        base_url: Optional[str] = None,
    ) -> Any:
        """Le seul point de sortie HTTP pour les appels de données.

        Seule exception, délibérée : `health_check`, qui est un ping GET de
        vivacité porté par `_http_ping_health` et dont la sémantique est autre
        (il lit le verdict que le brain porte sur lui-même). Tout le reste —
        génération, embeddings, classification, modération — passe ici.

        `safe_http_request` ne vérifie pas le code de retour, et cette classe ne
        l'a jamais fait non plus : un brain qui 404 — le tag de modèle non baké
        de l'incident prod — traversait jusqu'à `data["clé"]` et ressortait en
        `KeyError`, indiscernable d'un changement de format côté serveur.

        L'exception est re-levée TELLE QUELLE, jamais enveloppée : les
        appelants de `FallbackInferenceAdapter` distinguent une panne de
        transport d'un `InferenceNotImplementedError`, et les tests de cet
        adaptateur attendent l'exception d'origine.
        """
        # `base_url` n'est passé QUE par `BrainAPICapabilitiesMixin`, et
        # toujours avec `self.vision_api_url` : sa présence identifie donc une
        # route vision, qui doit porter la clé du brain. La clé suit la
        # destination, sinon le service d'en face rejette en 401.
        try:
            response = safe_http_request(
                "POST",
                f"{base_url or self.api_url}{path}",
                json=body,
                headers=self._get_headers(
                    self.vision_api_key if base_url is not None else self.api_key,
                    audience=base_url or self.api_url,
                ),
            )
            response.raise_for_status()
            data = response.json()
            return data if key is None else data[key]
        except Exception as e:
            logger.error(f"BrainAPI {what} failed: {e}")
            raise

    def generate(
        self,
        prompt: str,
        system_prompt: str = "Tu es un expert en Anime, Manga et culture Otaku.",
        thinking_budget: int = 0,
        thinking_mode: bool = False,
        include_logprobs: bool = False,
        **kwargs,
    ) -> InferenceResponse:
        """Appelle l'API Brain pour générer du texte."""
        if not self.api_url:
            raise ValueError("Brain API URL not configured")

        payload = {
            "prompt": prompt,
            "system_prompt": system_prompt,
            "thinking_budget": thinking_budget,
            "thinking_mode": thinking_mode,
            "include_logprobs": include_logprobs,
            **kwargs,
        }

        if self.model and "model" not in payload:
            payload["model"] = self.model

        # _post journalise déjà "BrainAPI Generation failed" et relève tel
        # quel : pas de try/except ici, un second log dupliquerait la ligne
        # sur chaque échec et fausserait tout comptage d'erreurs basé sur les
        # logs.
        data = self._post("/generate", payload, what="Generation")

        self._log_usage(
            engine="brain:api",
            input_tokens=data.get("usage", {}).get("prompt_tokens", 0),
            output_tokens=data.get("usage", {}).get("completion_tokens", 0),
            allocated_budget=thinking_budget,
        )

        logprobs = None
        if "logprobs" in data and data["logprobs"] is not None:
            logprobs = [
                TokenLogProb(token=lp["token"], logprob=lp["logprob"])
                for lp in data["logprobs"]
            ]

        metadata = InferenceMetadata(
            logprobs=logprobs,
            usage=data.get("usage"),
            thinking=data.get("thinking"),
        )
        return InferenceResponse(text=data["text"], metadata=metadata)

    def stream_generate(
        self,
        prompt: str,
        system_prompt: str = "Tu es un expert en Anime, Manga et culture Otaku.",
        thinking_budget: int = 0,
        thinking_mode: bool = False,
        include_logprobs: bool = False,
        **kwargs,
    ):
        """Appelle l'API Brain pour générer du texte en streaming."""
        if not self.api_url:
            raise ValueError("Brain API URL not configured")

        payload = {
            "prompt": prompt,
            "system_prompt": system_prompt,
            "thinking_budget": thinking_budget,
            "thinking_mode": thinking_mode,
            "include_logprobs": include_logprobs,
            **kwargs,
        }

        try:
            with httpx.stream(
                "POST",
                f"{self.api_url}/stream_generate",  # Assuming a dedicated streaming endpoint
                json=payload,
                headers=self._get_headers(),
                timeout=None,  # Streaming responses can take a long time  # nosec B113
            ) as response:
                response.raise_for_status()
                for (
                    chunk
                ) in response.iter_text():  # Or iter_bytes() if chunks are not text
                    yield InferenceResponse(text=chunk)
        except httpx.HTTPStatusError as e:
            logger.error(f"BrainAPI Streaming Generation HTTP error: {e}")
            raise
        except httpx.RequestError as e:
            logger.error(f"BrainAPI Streaming Generation network error: {e}")
            raise
        except Exception as e:
            logger.error(f"BrainAPI Streaming Generation failed: {e}")
            raise

    async def astream_generate(
        self,
        prompt: str,
        system_prompt: str = "Tu es un expert en Anime, Manga et culture Otaku.",
        thinking_budget: int = 0,
        thinking_mode: bool = False,
        include_logprobs: bool = False,
        **kwargs,
    ):
        """Appelle l'API Brain pour générer du texte en streaming de façon asynchrone."""
        if not self.api_url:
            raise ValueError("Brain API URL not configured")

        payload = {
            "prompt": prompt,
            "system_prompt": system_prompt,
            "thinking_budget": thinking_budget,
            "thinking_mode": thinking_mode,
            "include_logprobs": include_logprobs,
            **kwargs,
        }

        try:
            async with httpx.AsyncClient() as client:
                async with client.stream(
                    "POST",
                    f"{self.api_url}/stream_generate",
                    json=payload,
                    headers=self._get_headers(),
                    timeout=None,
                ) as response:
                    response.raise_for_status()
                    async for chunk in response.aiter_text():
                        yield InferenceResponse(text=chunk)
        except httpx.HTTPStatusError as e:
            logger.error(f"BrainAPI Streaming Generation HTTP error: {e}")
            raise
        except httpx.RequestError as e:
            logger.error(f"BrainAPI Streaming Generation network error: {e}")
            raise
        except Exception as e:
            logger.error(f"BrainAPI Streaming Generation failed: {e}")
            raise

    def get_text_embedding(self, text: str) -> List[float]:
        """Appelle l'API Brain pour générer un embedding."""
        embedding = self._post(
            "/v1/embeddings", {"text": text}, key="embedding", what="Embedding"
        )
        self._log_usage(engine="brain:embeddings", units=1)
        return embedding

    def moderate_content(self, text: str, categories: List[str]) -> Dict[str, Any]:
        body: Dict[str, Any] = {"text": text, "categories": categories}
        if self.model:
            body["model"] = self.model
        try:
            # Passe par `_post` comme les autres appels : c'est ce qui apporte
            # `raise_for_status`. Sans lui, un corps d'erreur contenant
            # fortuitement une clé `moderation` — page de proxy, réponse
            # dégradée d'une passerelle — était servi comme un verdict. Or un
            # verdict de modération décide si on bloque un utilisateur.
            return self._post("/moderate", body, "moderation", what="Moderation")
        except Exception:
            # `_post` a déjà journalisé. Le repli sur l'implémentation de base
            # est délibéré et inchangé : une modération indisponible ne doit pas
            # faire échouer l'appel, elle doit être refaite par le modèle.
            return super().moderate_content(text, categories)

    def health_check(self) -> dict:
        # Single HTTP-ping reachability probe; httpx.get is resolved here so the
        # module-level patch in the tests still applies (see the mixin docstring).
        probe = self._http_ping_health(
            httpx.get,
            f"{self.api_url}/health",
            timeout=5.0,
            headers=self._get_headers(),
            engine="BrainAPI",
            with_latency=True,
            ok_extra=lambda res: {"remote_status": res.json().get("status", "online")},
        )
        # `self.api_url` is the TEXT service (animetix-llm since 2026-08-26), so
        # this probe grades the adapter's generation path, not the vision one.
        #
        # A 200 only proves that service's FastAPI answered. It grades ITS OWN
        # engine in the body (`brain_service.health()` returns
        # `brain_engine.health_check()` when SERVES_TEXT is set, which is
        # "degraded" when Ollama does not serve the configured model), and that
        # verdict is the one that matters: trusting the status code alone is
        # what kept a service that 404ed on every generation in the
        # FallbackAdapter rotation.
        #
        # This comment was momentarily false: the shared module returned a
        # hard-coded vision payload on BOTH images, so `remote_status` was
        # always "online" and the demotion below could never fire. Restored in
        # the final review of the extraction branch.
        # Only an explicit, well-formed negative verdict demotes the adapter: a
        # body that could not be parsed is missing evidence, not bad news.
        remote = probe.get("remote_status")
        if (
            probe["status"] == "online"
            and isinstance(remote, str)
            and remote != "online"
        ):
            logger.warning(
                "BrainAPI reachable but reports %s -- taking it out of rotation.",
                remote,
            )
            return self._health_status(
                remote, **{k: v for k, v in probe.items() if k != "status"}
            )
        return probe

    def generate_structured(
        self,
        prompt: str,
        response_model: type,
        system_prompt: str = "Tu es un expert en extraction de données structurées.",
        max_retries: int = 3,
    ) -> Any:
        """Brain API supporte nativement le JSON schema pour plus de précision."""
        try:
            # Si le serveur supporte nativement Pydantic/JSON Schema
            return super().generate_structured(
                prompt, response_model, system_prompt, max_retries
            )
        except Exception as e:
            logger.error(f"BrainAPI Structured Generation failed: {e}")
            raise
