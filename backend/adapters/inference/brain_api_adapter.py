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
from core.utils.cloud_run_identity import identity_token, service_audience
from core.utils.inference_config import check_llm_config
from core.utils.security import safe_http_request

logger = logging.getLogger("animetix.inference.brain")

# Le jeton d'identite Google vit dans `core.utils.cloud_run_identity`, partage
# avec la couche `backend/pipeline/` : le 2026-09-11 une premiere bascule IAM a
# ete annulee parce que seul cet adaptateur le portait. L'alias `_identity_token`
# reste pour les tests qui le remplacent au niveau du module.
_identity_token = identity_token


from core.domain.entities.exceptions import EngineWarmingUpError  # noqa: E402
from core.utils.request_budget import (  # noqa: E402
    bounded_timeout,
    check_budget,
    remaining_seconds,
)


def _detail(response) -> str:
    try:
        body = response.json()
    except Exception:  # noqa: BLE001
        return response.text[:120]
    detail = body.get("detail", body) if isinstance(body, dict) else body
    return str(detail.get("message", detail) if isinstance(detail, dict) else detail)[
        :160
    ]


COLD_START_RETRY_S = float(os.getenv("BRAIN_COLD_START_RETRY_S", "30"))


def _is_cold_start(response) -> bool:
    """429 de Cloud Run lui-même (« no available instance ») : l'instance
    unique démarre encore. Le brain (FastAPI) ne rend jamais de 429 ; s'il en
    rendait un, il porterait un `detail` JSON — on ne le confond donc pas."""
    if response.status_code != 429:
        return False
    try:
        body = response.json()
    except Exception:  # noqa: BLE001 - corps texte ou vide : Cloud Run
        return True
    return not (isinstance(body, dict) and "detail" in body)


def _is_gpu_wait(response) -> bool:
    """503 dont le corps porte `gpu_budget` (brain_service.handle_brain_errors)."""
    try:
        body = response.json()
    except Exception:  # noqa: BLE001
        return False
    detail = body.get("detail", body) if isinstance(body, dict) else None
    return isinstance(detail, dict) and detail.get("error") == "gpu_budget"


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
        # Délai de la génération NON streamée. Sans lui, httpx applique 5 s :
        # mesuré le 2026-09-13 (carte du monde, exécution lrmqk), le brain
        # réveillé et sur GPU répondait 200 en 15 à 25 s par appel et
        # l'adaptateur jetait chaque réponse (« The read operation timed
        # out » à 5,05 s) — seize générations payées sur le L4 pour zéro
        # résumé. Réglable sans redéployer.
        # 600 s : mesuré le 2026-09-19, le brain recharge le 27B autour de chaque
        # appel (15 Go, watchdog du runner, garde-fou 1,5B) — 3 à 4 min avant le
        # premier jeton, pour 40 s de génération. Borné par le budget de la
        # requête (110 s en JSON, 840 s en flux) ; les jobs l'ont entier.
        self.generate_timeout = float(os.getenv("BRAIN_GENERATE_TIMEOUT_S", "600"))
        # Délai des routes de DONNÉES (vision, embeddings, audio) : du travail
        # GPU, secondes à dizaines de secondes. Mesuré le 2026-09-18 en prod
        # (manche Sketchix IA) : /vision/character/embedding a répondu 200 en
        # 10,1 s — la première passe CCIP charge le modèle — et le client
        # avait abandonné à 5 s : 503 « L'IA est indisponible » pour un travail
        # pourtant fait. La modération garde son délai court : elle est sur le
        # chemin d'une conversation et doit rester fail-open sur un brain froid.
        self.request_timeout = float(os.getenv("BRAIN_REQUEST_TIMEOUT_S", "60"))
        # Les capacités lourdes (image, vidéo, audio, 3D, manga) : le bail GPU
        # du brain attend jusqu'à 300 s qu'un modèle se charge, et Cloud Run
        # coupe la requête web à 300 s. À 60 s, le web abandonnait un
        # inpainting que le brain a fini de servir (200 à 15:23:43 le
        # 2026-09-18, personne ne l'a reçu) : « indisponible » pour un
        # moteur qui travaillait. Depuis l'appel long en flux (`long_call`),
        # une requête a un budget qui borne ce délai (110 s en JSON, 840 s en
        # flux) : le défaut suit le flux ; les jobs, sans budget, l'ont entier.
        self.heavy_timeout = float(os.getenv("BRAIN_HEAVY_TIMEOUT_S", "840"))
        # La modération ATTEND son verdict (90 s), comme le repli qui la suit.
        # À 5 s, mesuré sur 7 jours au 2026-09-25 : 72 appels /moderate, 22
        # seulement sous 5 s, 41 s en moyenne sur le 27B. Les deux autres fois
        # sur trois, le web abandonnait un travail que le brain finissait
        # quand même, puis `GuardrailService._llm_moderate` refaisait la MÊME
        # modération par /generate — en file derrière l'appel abandonné. Aucun
        # appelant ne coupe ce repli (`allow_llm`), donc le délai court ne
        # rendait jamais la conversation plus rapide : il doublait le travail.
        self.moderation_timeout = float(os.getenv("BRAIN_MODERATION_TIMEOUT_S", "90"))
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
            token = _identity_token(service_audience(destination))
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
        timeout: Optional[float] = None,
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
        # Sans `timeout` explicite : le délai des routes de données, jamais
        # les 5 s par défaut de httpx (voir `request_timeout`).
        # Sous un budget de requête (`core.utils.request_budget`), l'appel ne
        # peut pas attendre plus que ce qu'il reste : la chaîne s'arrête avant
        # la coupure de Cloud Run, et rien n'est facturé après elle.
        check_budget(what)
        extra: Dict[str, Any] = {
            "timeout": bounded_timeout(
                self.request_timeout if timeout is None else timeout
            )
        }
        try:
            while True:
                response = safe_http_request(
                    "POST",
                    f"{base_url or self.api_url}{path}",
                    json=body,
                    headers=self._get_headers(
                        self.vision_api_key if base_url is not None else self.api_key,
                        audience=base_url or self.api_url,
                    ),
                    **extra,
                )
                if not _is_cold_start(response):
                    break
                # Cloud Run n'a pas d'instance prête : la seule (max 1) démarre,
                # ~3 min 30 pour précharger le 27B (mesuré le 2026-09-19 : 429
                # après 180 s d'attente). Sous un budget d'appel long on attend
                # et on réessaie ; sinon c'est un réveil, dit comme tel.
                left = remaining_seconds()
                logger.warning(
                    f"BrainAPI {what}: 429 sans instance ({(response.text or '')[:80]!r})"
                )
                if left is None or left < COLD_START_RETRY_S + 15:
                    raise EngineWarmingUpError(
                        f"{what}: le brain démarre (aucune instance prête)"
                    )
                logger.warning(
                    f"BrainAPI {what}: aucune instance prête, nouvel essai dans "
                    f"{COLD_START_RETRY_S:.0f} s ({left:.0f} s de budget)"
                )
                time.sleep(COLD_START_RETRY_S)
                extra["timeout"] = bounded_timeout(extra["timeout"])
            if response.status_code == 503 and _is_gpu_wait(response):
                # Le bail GPU du brain a attendu 300 s qu'un modèle se charge :
                # le moteur existe et travaille. Ne pas le confondre avec une
                # panne — la vue le dira en « réessayez dans quelques minutes ».
                raise EngineWarmingUpError(
                    f"{what}: le brain charge encore son modèle ({_detail(response)})"
                )
            response.raise_for_status()
            data = response.json()
            return data if key is None else data[key]
        except EngineWarmingUpError:
            logger.warning(f"BrainAPI {what}: moteur en cours de chargement")
            raise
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

        # Le rôle épinglé gagne : un `model=` glissé par un appelant ne déroute
        # pas la modération (7B) vers un autre tag. Sans épinglage, le choix de
        # l'appelant passe.
        if self.model:
            payload["model"] = self.model

        # _post journalise déjà "BrainAPI Generation failed" et relève tel
        # quel : pas de try/except ici, un second log dupliquerait la ligne
        # sur chaque échec et fausserait tout comptage d'erreurs basé sur les
        # logs.
        data = self._post(
            "/generate", payload, what="Generation", timeout=self.generate_timeout
        )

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
            return self._post(
                "/moderate",
                body,
                "moderation",
                what="Moderation",
                timeout=self.moderation_timeout,
            )
        except Exception:
            # `_post` a déjà journalisé. Le repli sur l'implémentation de base
            # est délibéré et inchangé : une modération indisponible ne doit pas
            # faire échouer l'appel, elle doit être refaite par le modèle.
            return super().moderate_content(text, categories)

    def wake_up(self, *, max_wait_s: float = 600.0) -> bool:
        """Réveille un brain endormi et dit s'il se déclare en ligne.

        `health_check` sonde en 5 s : c'est le bon délai pour ROUTER un appel
        utilisateur, pas pour attendre un démarrage à froid. Mesuré le
        2026-09-12 dans le job de la carte du monde : le brain dormait, son
        premier `/health` a mis 192 s (démarrage L4 + chargement du 27B), la
        sonde a abandonné à 5 s, le routage l'a écarté sans une ligne de log et
        les 16 résumés sont partis vers Gemini, clé morte. Un job qui veut le
        GPU doit l'attendre AVANT de router. Cloud Run retient la requête le
        temps du démarrage, donc un seul GET porté par un délai à la mesure
        suffit. Ne lève jamais : un brain qui reste endormi est un repli
        (résumés déterministes), pas une panne du job.
        """
        try:
            res = httpx.get(
                f"{self.api_url}/health",
                timeout=max_wait_s,
                headers=self._get_headers(),
            )
        except Exception as e:
            logger.warning(
                "BrainAPI wake_up: aucune réponse en %.0f s (%s).", max_wait_s, e
            )
            return False
        if res.status_code != 200:
            logger.warning("BrainAPI wake_up: /health a répondu %s.", res.status_code)
            return False
        try:
            status = res.json().get("status", "online")
        except Exception:
            status = "online"
        if status != "online":
            logger.warning("BrainAPI wake_up: joignable mais se déclare %s.", status)
            return False
        logger.info("BrainAPI wake_up: en ligne.")
        return True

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
            extra = {
                k: v for k, v in probe.items() if k not in ("status", "remote_status")
            }
            return self._health_status(
                remote,
                error=f"remote engine reports '{remote}' (service reachable)",
                **extra,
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
