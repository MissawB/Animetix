import asyncio
import json
import logging
import os
import time
from io import BytesIO
from typing import Any, Dict, List, Optional

import httpx
from adapters.inference.audio_mixin import AudioMixin

# Focused Mixin imports
from adapters.inference.ccip_vision import CcipVisionMixin
from adapters.inference.clip_vision import ClipVisionMixin
from adapters.inference.components.context import InferenceComponentContext
from adapters.inference.components.json_extraction import extract_json_object
from adapters.inference.components.manga_ocr_component import MangaOcrComponent
from adapters.inference.components.rerank_component import RerankComponent
from adapters.inference.depth_estimation import DepthEstimationMixin
from adapters.inference.gpu_budget import (
    GpuBudget,
    GpuLeaseMixin,
    NoopGpuBudget,
    capability_costs,
    process_budget,
)
from adapters.inference.image_gen_mixin import ImageGenMixin
from adapters.inference.lazy_load_mixin import LazyLoadMixin, _empty_cuda_cache
from adapters.inference.reachability_health_mixin import ReachabilityHealthCheckMixin
from adapters.inference.video_analysis import VideoAnalysisMixin
from adapters.inference.vlm_mixin import VlmMixin
from core.domain.entities.ai_schemas import (
    InferenceMetadata,
    InferenceResponse,
    TokenLogProb,
)
from core.domain.exceptions import ConfigurationError, InferenceError
from core.ports.inference_port import InferencePort
from core.utils.inference_config import check_unified_config
from core.utils.local_models import LLM_OLLAMA_MODEL
from core.utils.security import is_safe_url, safe_http_request
from PIL import Image
from pydantic import BaseModel

logger = logging.getLogger("animetix." + __name__)


class UnifiedInferenceAdapter(
    ReachabilityHealthCheckMixin,
    ClipVisionMixin,
    CcipVisionMixin,
    DepthEstimationMixin,
    VideoAnalysisMixin,
    AudioMixin,
    ImageGenMixin,
    VlmMixin,
    InferencePort,
):
    """
    Unified Inference Adapter supporting local Ollama and OpenAI-compatible endpoints.
    Composes specialized mixins for vision, audio, and image generation as local fallbacks.
    """

    # La table des attributs par capacité (`MODEL_ATTRS_BY_CAPABILITY`,
    # `MODEL_ATTRS`) et le `release(clé)` générique vivent sur `GpuLeaseMixin`
    # (gpu_budget.py) : tout hôte d'un mixin les partage. Ici ne restent que
    # les clés portées par des composants (`ocr`, `rerank`).
    #
    # Toutes les clés que `release` sait libérer (`llm` n'en fait pas partie :
    # Ollama se décharge par LlmResident.unload, pas par le moteur).
    RELEASABLE_CAPABILITIES: tuple[str, ...] = (
        *GpuLeaseMixin.MODEL_ATTRS_BY_CAPABILITY,
        "ocr",
        "rerank",
    )

    def __init__(
        self,
        api_base: Optional[str] = None,
        model_name: Optional[str] = None,
        api_key: Optional[str] = None,
        max_retries: int = 3,
        timeout: int | None = None,
        usage_port: Optional[Any] = None,
    ):
        super().__init__(usage_port=usage_port)
        # Plafond d'UNE génération. 90 s convenait au poste ; sur le brain, un
        # tour de débat du 27B (adaptateur LoRA, prompt long, cache froid)
        # l'a dépassé le 2026-09-20 après un réveil, et les deux réessais ont
        # fait la queue derrière la génération toujours en cours dans Ollama :
        # 3 × 90 s pour un 500. Le web, lui, attend jusqu'à 600 s (`LLM_TIMEOUT_S`).
        if timeout is None:
            timeout = int(os.getenv("LLM_TIMEOUT_S", "90"))
        # Default to local Ollama OpenAI-compatible endpoint
        self.api_base = (
            api_base or os.getenv("LLM_API_BASE") or "http://localhost:11434/v1"
        )
        self.model_name = model_name or LLM_OLLAMA_MODEL
        self.api_key = api_key or os.getenv("LLM_API_KEY") or "ollama"
        self.max_retries = max_retries
        self.timeout = timeout

        # Cache for diagnostics & advanced uncertainty
        self._last_completion: str = ""
        self._last_logprobs: List[TokenLogProb] = []

        # Le bail VRAM du L4 en temps partagé (gpu_budget.py) : réel sous CUDA,
        # no-op strict sinon. Contrat : tout appel Ollama des méthodes texte
        # synchrones (`generate`, `generate_structured`, `stream_generate`) passe
        # sous `with self.gpu_budget.lease("llm")`, tentatives et itération
        # comprises ; les mixins enveloppent chacun leur capacité (clé par
        # clé : MODEL_ATTRS_BY_CAPABILITY), et les composants ci-dessous
        # reçoivent ce même bail par leur contexte. Reste hors bail :
        # `astream_generate` (voir sa docstring) et ce qui ne parle pas au GPU
        # (`calculate_uncertainty`, `get_diagnostics` lisent un cache).
        # Construit AVANT les composants : ils gardent l'objet, pas un renvoi.
        self.gpu_budget = self._build_gpu_budget()

        # Composed capability components (replacing MangaOcr/Rerank mixins).
        _component_ctx = InferenceComponentContext(
            log_usage=self._log_usage,
            generate=self.generate,
            gpu_budget=self.gpu_budget,
        )
        self._rerank = RerankComponent(_component_ctx)
        self._manga_ocr = MangaOcrComponent(_component_ctx)

        config_error = check_unified_config(self.api_base)
        if config_error:
            raise ConfigurationError(config_error)

        logger.info(
            f"Initialized UnifiedInferenceAdapter for {self.model_name} at {self.api_base}"
        )

    def _build_gpu_budget(self) -> GpuBudget | NoopGpuBudget:
        """LE bail du processus (gpu_budget.process_budget), partagé avec tout
        hôte d'un mixin ; ce moteur s'y inscrit pour que l'éviction sache
        trouver ses modèles. Ne lève jamais (un moteur sans bail vaut mieux
        qu'un moteur qui ne démarre pas) ; sans CUDA, no-op strict."""
        budget = process_budget(api_base=self.api_base, model_name=self.model_name)
        self._register_with(budget)
        return budget

    def _capability_costs(self) -> dict[str, int]:
        """Alias fin de `gpu_budget.capability_costs` avec les ids de ce moteur
        (image_gen_mixin lit `self.model_id` s'il existe, sinon le défaut)."""
        return capability_costs(self.model_name, getattr(self, "model_id", None))

    def rerank_documents(self, query: str, documents: List[str]) -> List[float]:
        return self._rerank.rerank_documents(query, documents)

    def process_manga_page(self, image_data: bytes) -> Dict[str, Any]:
        return self._manga_ocr.process_manga_page(image_data)

    _MANGA_TRANSLATION_SYSTEM = (
        "You translate manga speech bubbles. Answer with the translation only, "
        "no quotes, no commentary, keep the tone and the length."
    )

    def translate_manga_page(
        self, image_data: bytes, target_lang: str = "Français"
    ) -> Dict[str, Any]:
        """OCR -> traduction bulle par bulle (LLM) -> réincrustation.

        Même composition que `MangaFlowService.translate_manga_page` côté web,
        portée ici pour que le serveur brain (`/vision/manga/translate`) ait
        enfin une méthode derrière son handler.
        """
        ocr = self.process_manga_page(image_data)
        layout = [b for b in ocr.get("layout", []) if b.get("text") and b.get("bbox")]
        full_text = ocr.get("text", "")

        # Pas de bulle exploitable mais du texte quand même : on traduit la page
        # entière comme une seule bulle couvrant toute l'image (même repli que
        # `MangaFlowService.translate_manga_page` côté web).
        if not layout and full_text:
            translated = self.generate(
                f"Translate into {target_lang}: {full_text}",
                system_prompt=self._MANGA_TRANSLATION_SYSTEM,
            ).text.strip()
            with Image.open(BytesIO(image_data)) as img:
                width, height = img.size
            bbox = [0, 0, width, height]
            image_b64 = self.inpaint_text_bubbles(
                image_data, [{"text": translated, "bbox": bbox}]
            )
            return {
                "image_url_or_b64": image_b64,
                "bubbles": [
                    {"original": full_text, "translated": translated, "bbox": bbox}
                ],
            }

        bubbles, placements = [], []
        for bubble in layout:
            translated = self.generate(
                f"Translate into {target_lang}: {bubble['text']}",
                system_prompt=self._MANGA_TRANSLATION_SYSTEM,
            ).text.strip()
            bubbles.append(
                {
                    "original": bubble["text"],
                    "translated": translated,
                    "bbox": bubble["bbox"],
                }
            )
            placements.append({"text": translated, "bbox": bubble["bbox"]})
        image_b64 = self.inpaint_text_bubbles(image_data, placements)
        return {"image_url_or_b64": image_b64, "bubbles": bubbles}

    def _drop_capability(self, capability: str) -> list[str]:
        """Le chemin générique du mixin (table `MODEL_ATTRS_BY_CAPABILITY`),
        plus les deux clés portées par des composants. Sans vider le cache
        CUDA : `release` (hérité) et `release_models` le font une fois."""
        freed = super()._drop_capability(capability)
        if capability == "ocr":
            ocr = getattr(self, "_manga_ocr", None)
            if ocr is not None and getattr(ocr, "_pipeline", None) is not None:
                ocr._pipeline = None
                freed.append("_manga_ocr._pipeline")
        if capability == "rerank":
            # _rerank est un LazyLoadMixin a part entiere (son CrossEncoder est
            # charge via _lazy_load DANS le composant) : on delegue plutot que
            # de dupliquer la mecanique de nettoyage.
            rerank = getattr(self, "_rerank", None)
            if isinstance(rerank, LazyLoadMixin):
                freed.extend(f"_rerank.{attr}" for attr in rerank.release_models())
        return freed

    def release_models(self) -> list[str]:
        """Libere tous les modeles charges par ce moteur (via `_lazy_load` ou
        directement par un mixin), pour permettre a la sonde locale de charger
        la capacite suivante sur un GPU trop petit pour les faire cohabiter."""
        freed = list(LazyLoadMixin.release_models(self))
        for capability in self.RELEASABLE_CAPABILITIES:
            freed += self._drop_capability(capability)
        _empty_cuda_cache()
        return sorted(set(freed))

    def _get_headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def get_text_embedding(self, text: str) -> List[float]:
        """Génère un embedding vectoriel pour un texte donné."""
        try:
            url = f"{self.api_base}/embeddings"
            payload = {"model": self.model_name, "input": text}
            # Utilisation de safe_http_request avec allow_internal=True car api_base est configuré
            res = safe_http_request(
                "POST",
                url,
                json=payload,
                headers=self._get_headers(),
                timeout=self.timeout,
                allow_internal=True,
            )
            if res.status_code == 200:
                data = res.json()
                if "data" in data and len(data["data"]) > 0:
                    return data["data"][0]["embedding"]
                elif "embedding" in data:
                    return data["embedding"]

            # Fallback to direct Ollama api
            direct_url = f"{self.api_base.replace('/v1', '')}/api/embeddings"
            direct_payload = {"model": self.model_name, "prompt": text}
            res = safe_http_request(
                "POST",
                direct_url,
                json=direct_payload,
                timeout=self.timeout,
                allow_internal=True,
            )
            if res.status_code == 200:
                return res.json().get("embedding", [])

            res.raise_for_status()
        except Exception as e:
            logger.error(
                f"Failed to generate text embedding via UnifiedInferenceAdapter: {e}"
            )
            raise InferenceError(f"Embedding generation failed: {e}") from e
        return []

    def generate(
        self,
        prompt: str,
        system_prompt: str = "Tu es un expert en Anime, Manga et culture Otaku.",
        thinking_budget: int = 0,
        thinking_mode: bool = False,
        include_logprobs: bool = False,
        **kwargs,
    ) -> InferenceResponse:
        json_mode = kwargs.get("json_mode", False)
        payload = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2 if json_mode else 0.7,
        }

        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        if thinking_mode or thinking_budget > 0:
            payload["extra_body"] = {
                "thinking_budget": thinking_budget,
                "thinking_mode": thinking_mode,
            }

        if include_logprobs:
            payload["logprobs"] = True
            payload["top_logprobs"] = 5

        last_error = None
        # Un seul bail pour toutes les tentatives : le relâcher entre deux
        # essais laisserait un autre modèle s'intercaler et évincer le LLM.
        with self.gpu_budget.lease("llm"):
            if kwargs.get("think") is False:
                native = self._generate_without_thinking(
                    prompt, system_prompt, json_mode=json_mode
                )
                if native is not None:
                    return native
            for attempt in range(self.max_retries):
                try:
                    url = f"{self.api_base}/chat/completions"
                    res = safe_http_request(
                        "POST",
                        url,
                        json=payload,
                        headers=self._get_headers(),
                        timeout=self.timeout,
                        allow_internal=True,
                    )

                    if res.status_code == 400 and "extra_body" in payload:
                        logger.warning(
                            "Target LLM server rejected thinking parameters, retrying without them."
                        )
                        del payload["extra_body"]
                        res = safe_http_request(
                            "POST",
                            url,
                            json=payload,
                            headers=self._get_headers(),
                            timeout=self.timeout,
                            allow_internal=True,
                        )

                    if res.status_code == 400 and json_mode:
                        logger.warning(
                            "Target LLM server rejected JSON mode, retrying with raw text."
                        )
                        del payload["response_format"]
                        res = safe_http_request(
                            "POST",
                            url,
                            json=payload,
                            headers=self._get_headers(),
                            timeout=self.timeout,
                            allow_internal=True,
                        )

                    res.raise_for_status()
                    data = res.json()

                    usage = data.get("usage", {})
                    self._log_usage(
                        engine=f"unified:{self.model_name}",
                        input_tokens=usage.get("prompt_tokens", 0),
                        output_tokens=usage.get("completion_tokens", 0),
                    )

                    if isinstance(data, dict) and "choices" in data:
                        choice = data["choices"][0]
                        raw_content = choice["message"]["content"]

                        # Extraction des logprobs si présentes
                        parsed_logprobs = self._parse_logprobs(choice)
                    else:
                        raw_content = str(data)
                        parsed_logprobs = None

                    if "---" in raw_content:
                        raw_content = raw_content.split("---")[0].strip()

                    self._last_completion = raw_content
                    self._last_logprobs = parsed_logprobs or []

                    return InferenceResponse(
                        text=raw_content,
                        metadata=InferenceMetadata(
                            logprobs=parsed_logprobs, usage=usage
                        ),
                    )
                except httpx.TimeoutException as e:
                    # Ollama sert une requête à la fois : la génération continue
                    # après notre abandon, un réessai ferait la queue derrière
                    # elle. On rend la main tout de suite.
                    last_error = e
                    logger.error(
                        f"Inference timed out after {self.timeout}s "
                        f"(attempt {attempt + 1}, no retry)"
                    )
                    break
                except httpx.RequestError as e:
                    last_error = e
                    logger.error(
                        f"Inference attempt {attempt + 1}/{self.max_retries} failed: {e}"
                    )
                    time.sleep(1)
                except Exception as e:
                    last_error = e
                    logger.error(f"Unexpected error in UnifiedInferenceAdapter: {e}")
                    break

        raise InferenceError(
            f"Le service d'inférence ({self.model_name}) est indisponible. Dernier essai: {last_error}"
        )

    def _generate_without_thinking(
        self, prompt: str, system_prompt: str, json_mode: bool = False
    ) -> Optional[InferenceResponse]:
        """Une génération SANS réflexion cachée, par l'API native d'Ollama.

        Le 27B servi réfléchit par défaut, et rien ne l'affiche : mesuré le
        2026-09-27 dans les journaux de llama-server, un appel JSON de
        modération faisait DEUX tâches — ~110 jetons de réflexion libre (≈ 6 s)
        puis ~45 jetons de JSON contraint (≈ 2,5 s). `thinking_mode=False`,
        que `LLMService` passe par défaut, n'a jamais rien désactivé : seul le
        cas « réflexion demandée » envoyait quelque chose. L'endpoint
        compatible OpenAI n'a pas d'équivalent documenté de `think` ; l'API
        native `/api/chat` l'a.

        Rend `None` si ce chemin échoue (serveur non-Ollama, 404, schéma de
        réponse inattendu) : l'appelant retombe sur le chemin compatible
        OpenAI, avec réflexion — plus lent, jamais absent.
        """
        native_url = f"{self.api_base.replace('/v1', '')}/api/chat"
        payload: Dict[str, Any] = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "think": False,
            "options": {"temperature": 0.2 if json_mode else 0.7},
            "keep_alive": os.getenv("OLLAMA_KEEP_ALIVE", "1h"),
        }
        if json_mode:
            payload["format"] = "json"
        try:
            res = safe_http_request(
                "POST",
                native_url,
                json=payload,
                headers=self._get_headers(),
                timeout=self.timeout,
                allow_internal=True,
            )
            res.raise_for_status()
            data = res.json()
            content = (data.get("message") or {}).get("content")
            if not isinstance(content, str):
                raise ValueError(f"réponse native sans contenu : {str(data)[:200]}")
        except httpx.TimeoutException:
            # Même règle que le chemin principal : Ollama sert une requête à la
            # fois, retenter derrière la génération abandonnée ferait la queue.
            raise
        except Exception as e:  # noqa: BLE001 - repli sur le chemin OpenAI
            logger.warning(f"Génération sans réflexion indisponible ({e}) : repli.")
            return None
        usage = {
            "prompt_tokens": data.get("prompt_eval_count", 0),
            "completion_tokens": data.get("eval_count", 0),
            "total_tokens": data.get("prompt_eval_count", 0)
            + data.get("eval_count", 0),
        }
        self._log_usage(
            engine=f"unified:{self.model_name}",
            input_tokens=usage["prompt_tokens"],
            output_tokens=usage["completion_tokens"],
        )
        self._last_completion = content
        self._last_logprobs = []
        return InferenceResponse(text=content, metadata=InferenceMetadata(usage=usage))

    def moderate_content(self, text: str, categories: List[str]) -> Dict[str, Any]:
        """La modération est une classification : pas de réflexion cachée."""
        return self._moderate_content_impl(text, categories, think=False)

    @staticmethod
    def _parse_logprobs(choice: Dict[str, Any]) -> Optional[List[TokenLogProb]]:
        """Lit les logprobs d'un `choice` OpenAI-compatible, ou rend `None`.

        Ce bloc était écrit **trois fois** dans cette classe — `generate`,
        `stream_generate`, `astream_generate` — et les trois étaient identiques
        au niveau de l'arbre syntaxique (vérifié : 1993 caractères d'AST
        chacun ; le texte, lui, diffère, `black` reformatant selon la
        profondeur d'indentation).

        `None` et `[]` ne veulent pas dire la même chose : `None` signifie que
        la réponse ne porte pas de logprobs (on n'en a pas demandé, ou le
        serveur n'en rend pas), `[]` qu'elle en porte mais sans aucun token.
        """
        bloc = choice.get("logprobs")
        if not bloc or "content" not in bloc:
            return None
        tokens: List[TokenLogProb] = []
        for lp in bloc["content"]:
            alternatives = lp.get("top_logprobs")
            tokens.append(
                TokenLogProb(
                    token=lp["token"],
                    logprob=lp["logprob"],
                    # Forme imposée par le schéma : une liste de {token: logprob}.
                    top_logprobs=(
                        [{item["token"]: item["logprob"]} for item in alternatives]
                        if alternatives
                        else None
                    ),
                )
            )
        return tokens

    @staticmethod
    def _extract_json_object(text: str) -> Dict[str, Any]:
        """Extrait le premier objet JSON d'une sortie LLM (tolère les ``` et le
        texte parasite autour).

        L'implémentation vit dans `components/json_extraction` : elle était en
        double avec les six extractions par expression régulière de
        `google_genai_adapter`. Cette méthode reste comme point d'entrée pour ne
        pas casser ses appelants.
        """
        return extract_json_object(text)

    @staticmethod
    def _coerce_structured(response_model: type, data: Any) -> Any:
        """Valide `data` via le modèle Pydantic si possible, sinon renvoie le
        dict brut. Le port autorise un response_model non-Pydantic (ex. `dict`),
        pour lequel model_validate n'existe pas — on ne doit pas planter."""
        validate = getattr(response_model, "model_validate", None)
        return validate(data) if callable(validate) else data

    def generate_structured(
        self,
        prompt: str,
        response_model: type,
        system_prompt: str = "Tu réponds uniquement par un objet JSON valide.",
        max_retries: int = 3,
        **kwargs,
    ) -> Any:
        """Sortie structurée via le mode JSON d'Ollama.

        Sans cette méthode, l'adaptateur Ollama n'était pas retenu pour les appels
        structurés (JSON typé) : ceux-ci sautaient Ollama et tombaient sur le Brain
        API (souvent injoignable en local), d'où l'absence de score LLM. On demande
        ici un JSON conforme au schéma Pydantic, puis on le valide.

        Un seul bail `llm` couvre l'appel natif ET son repli par `generate`
        (bail réentrant) : le LLM reste chargé d'un bout à l'autre.
        """
        with self.gpu_budget.lease("llm"):
            return self._generate_structured_impl(
                prompt,
                response_model,
                system_prompt=system_prompt,
                max_retries=max_retries,
                **kwargs,
            )

    def _generate_structured_impl(
        self,
        prompt: str,
        response_model: type,
        system_prompt: str,
        max_retries: int,
        **kwargs,
    ) -> Any:
        # response_model est un modèle Pydantic ; le port le type `type` (générique)
        # pour les impls non-Pydantic, donc on rebinde ici sur type[BaseModel] afin
        # d'exposer model_json_schema()/model_validate() sans casser la signature.
        response_cls: type[BaseModel] = response_model
        try:
            schema = response_cls.model_json_schema()
        except Exception:  # noqa: BLE001 - schéma optionnel (mock/legacy)
            schema = None

        # 1) Sortie structurée NATIVE d'Ollama : le schéma est passé dans `format`,
        # ce qui contraint le décodage (grammaire) -> le JSON respecte forcément le
        # schéma. On NE dump PAS le schéma dans le prompt : un petit modèle a tendance
        # à recopier la structure du schéma ({"properties": {...}, "title": ...}) au
        # lieu de renvoyer les données, ce qui faisait échouer la validation Pydantic.
        if schema is not None:
            try:
                native_url = f"{self.api_base.replace('/v1', '')}/api/chat"
                payload = {
                    "model": self.model_name,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt},
                    ],
                    "format": schema,
                    "stream": False,
                    **({"think": False} if kwargs.get("think") is False else {}),
                    "options": {"temperature": 0.2},
                    "keep_alive": os.getenv("OLLAMA_KEEP_ALIVE", "1h"),
                }
                res = safe_http_request(
                    "POST",
                    native_url,
                    json=payload,
                    headers=self._get_headers(),
                    timeout=self.timeout,
                    allow_internal=True,
                )
                if res.status_code == 200:
                    content = res.json().get("message", {}).get("content", "")
                    data = self._extract_json_object(content)
                    return self._coerce_structured(response_cls, data)
                logger.warning(
                    "Ollama native structured output HTTP %s, falling back to JSON prompt mode.",
                    res.status_code,
                )
            except (
                Exception
            ) as e:  # noqa: BLE001 - endpoint non-Ollama ou schéma refusé
                logger.warning(
                    "Ollama native structured output failed (%s), falling back to JSON prompt mode.",
                    e,
                )

        # 2) Repli (endpoints OpenAI-compat non-Ollama, ou natif indisponible) :
        # mode JSON + instruction explicite, SANS dumper le schéma brut (cf.
        # commentaire ci-dessus), avec quelques tentatives car un modèle peut
        # renvoyer un JSON invalide sur un essai isolé.
        guided_prompt = (
            f"{prompt}\n\n"
            "Réponds UNIQUEMENT par un objet JSON valide (sans texte ni balises "
            "autour). Ne recopie pas la structure d'un schéma : renvoie directement "
            "les données demandées."
        )
        last_error: Optional[Exception] = None
        for _ in range(max(1, max_retries)):
            try:
                res = self.generate(
                    guided_prompt,
                    system_prompt=system_prompt,
                    json_mode=True,
                    **kwargs,
                )
                text = res.text if hasattr(res, "text") else str(res)
                data = self._extract_json_object(text)
                # Filet de sécurité : certains modèles enveloppent la sortie dans
                # "properties" en recopiant le schéma -> on déballe avant validation.
                if isinstance(data, dict) and "properties" in data and len(data) <= 2:
                    inner = data.get("properties")
                    if isinstance(inner, dict):
                        data = inner
                return self._coerce_structured(response_cls, data)
            except Exception as e:  # noqa: BLE001 - on retente puis on abandonne
                last_error = e
        raise InferenceError(
            f"UnifiedInferenceAdapter.generate_structured failed after "
            f"{max_retries} attempts: {last_error}"
        )

    def stream_generate(
        self,
        prompt: str,
        system_prompt: str = "Tu es un expert en Anime, Manga et culture Otaku.",
        thinking_budget: int = 0,
        thinking_mode: bool = False,
        include_logprobs: bool = False,
        **kwargs,
    ):
        """Flux SSE sous bail `llm` : le bail couvre toute l'itération, du
        premier `next()` à l'épuisement (ou à la fermeture) du générateur.
        Rien n'est tenu tant que l'appelant n'a pas tiré le premier morceau."""
        with self.gpu_budget.lease("llm"):
            yield from self._stream_generate_impl(
                prompt,
                system_prompt=system_prompt,
                thinking_budget=thinking_budget,
                thinking_mode=thinking_mode,
                include_logprobs=include_logprobs,
                **kwargs,
            )

    def _stream_generate_impl(
        self,
        prompt: str,
        system_prompt: str = "Tu es un expert en Anime, Manga et culture Otaku.",
        thinking_budget: int = 0,
        thinking_mode: bool = False,
        include_logprobs: bool = False,
        **kwargs,
    ):
        self._last_completion = ""
        self._last_logprobs = []
        payload = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.7,
            "stream": True,
        }

        if thinking_mode or thinking_budget > 0:
            payload["extra_body"] = {
                "thinking_budget": thinking_budget,
                "thinking_mode": thinking_mode,
            }

        if include_logprobs:
            payload["logprobs"] = True
            payload["top_logprobs"] = 5

        url = f"{self.api_base}/chat/completions"
        try:
            # Sécurité SSRF: On valide l'URL avant le stream
            if not is_safe_url(url, allow_internal=True):
                raise ValueError(f"Unsafe stream URL: {url}")

            with httpx.Client(timeout=self.timeout, follow_redirects=False) as client:
                with client.stream(
                    "POST", url, json=payload, headers=self._get_headers()
                ) as res:
                    if res.status_code == 400 and "extra_body" in payload:
                        logger.warning(
                            "Target LLM server rejected thinking parameters for streaming, retrying without."
                        )
                        # Retrying in a stream is complex, here we just return the error for now or would need to restart the loop
                        pass

                    res.raise_for_status()
                    for line in res.iter_lines():
                        if line:
                            if line.startswith("data: "):
                                data_content = line[6:].strip()
                                if data_content == "[DONE]":
                                    break
                                try:
                                    chunk = json.loads(data_content)
                                    choice = chunk["choices"][0]
                                    delta = choice.get("delta", {})

                                    # Extraction des logprobs par token si présentes dans le chunk
                                    parsed_logprobs = self._parse_logprobs(choice)
                                    if "content" in delta:
                                        self._last_completion += delta["content"]
                                        if parsed_logprobs:
                                            self._last_logprobs.extend(parsed_logprobs)
                                        yield InferenceResponse(
                                            text=delta["content"],
                                            metadata=InferenceMetadata(
                                                logprobs=parsed_logprobs,
                                                usage=chunk.get("usage"),
                                            ),
                                        )
                                except Exception as e:
                                    logger.warning(f"Error parsing stream chunk: {e}")
                                    continue
        except Exception as e:
            logger.error(f"Unified Stream Error: {e}")
            raise InferenceError(f"Streaming failed: {e}") from e

    async def astream_generate(
        self,
        prompt: str,
        system_prompt: str = "Tu es un expert en Anime, Manga et culture Otaku.",
        thinking_budget: int = 0,
        thinking_mode: bool = False,
        include_logprobs: bool = False,
        **kwargs,
    ):
        """Variante async native de stream_generate (httpx.AsyncClient, SSE).

        Volontairement HORS bail `llm` : le bail est un RLock de thread. Tenu
        ici, il serait pris dans le thread de la boucle d'événements — un
        `acquire(timeout=300 s)` bloquant qui gèlerait tout le serveur async
        dès qu'un worker synchrone tient le GPU — et, réentrant par thread, il
        n'isolerait pas deux coroutines de la même boucle l'une de l'autre.
        """
        self._last_completion = ""
        self._last_logprobs = []
        payload = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.7,
            "stream": True,
        }

        if thinking_mode or thinking_budget > 0:
            payload["extra_body"] = {
                "thinking_budget": thinking_budget,
                "thinking_mode": thinking_mode,
            }

        if include_logprobs:
            payload["logprobs"] = True
            payload["top_logprobs"] = 5

        url = f"{self.api_base}/chat/completions"
        try:
            if not await asyncio.to_thread(is_safe_url, url, allow_internal=True):
                raise ValueError(f"Unsafe stream URL: {url}")

            async with httpx.AsyncClient(
                timeout=self.timeout, follow_redirects=False
            ) as client:
                async with client.stream(
                    "POST", url, json=payload, headers=self._get_headers()
                ) as res:
                    res.raise_for_status()
                    async for line in res.aiter_lines():
                        if not line or not line.startswith("data: "):
                            continue
                        data_content = line[6:].strip()
                        if data_content == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data_content)
                            choice = chunk["choices"][0]
                            delta = choice.get("delta", {})

                            parsed_logprobs = self._parse_logprobs(choice)
                            if "content" in delta:
                                self._last_completion += delta["content"]
                                if parsed_logprobs:
                                    self._last_logprobs.extend(parsed_logprobs)
                                yield InferenceResponse(
                                    text=delta["content"],
                                    metadata=InferenceMetadata(
                                        logprobs=parsed_logprobs,
                                        usage=chunk.get("usage"),
                                    ),
                                )
                        except Exception as e:
                            logger.warning(f"Error parsing async stream chunk: {e}")
                            continue
        except Exception as e:
            logger.error(f"Unified Async Stream Error: {e}")
            raise InferenceError(f"Async streaming failed: {e}") from e

    def health_check(self) -> dict:
        # Multi-endpoint reachability: prefer the Ollama /api/tags probe (richer:
        # surfaces the model list), then fall back to the OpenAI-compatible
        # /models endpoint. safe_http_request is resolved here so the tests'
        # module-level patch still applies (see the mixin docstring).
        ollama = self._http_ping_health(
            safe_http_request,
            "GET",
            f"{self.api_base.replace('/v1', '')}/api/tags",
            timeout=5,
            allow_internal=True,
            engine="Ollama/Unified",
            ok_extra=lambda res: {"models": res.json().get("models", [])},
        )
        if ollama["status"] == "online":
            return self._downgrade_if_model_unserved(ollama)

        openai = self._http_ping_health(
            safe_http_request,
            "GET",
            f"{self.api_base}/models",
            headers=self._get_headers(),
            timeout=5,
            allow_internal=True,
            engine="OpenAI-Compatible/Unified",
        )
        if openai["status"] == "online":
            # No downgrade here: the OpenAI-compatible /models probe is not
            # enriched with a model list, so there is nothing to compare against.
            return openai

        return self._health_status("offline", engine="Unified")

    def _downgrade_if_model_unserved(self, probe: dict) -> dict:
        """Reachability is not readiness: a server that answers can still 404.

        ``/api/tags`` returning 200 only proves Ollama is up. If it does not
        serve ``self.model_name``, every generation 404s -- which is exactly how
        prod ran unnoticed for two weeks (`qwen3.5:9b` pinned on an image that
        only baked `qwen2.5:7b-instruct`), because this probe reported "online"
        throughout. FallbackAdapter routes only to adapters whose status is
        "online", so degrading here takes the engine out of rotation whenever a
        healthy engine can serve the same method. Until 2026-08-10 that was a
        claim this file made and `FallbackInferenceAdapter` did not honour: its
        ordering was `online + offline`, which merely put the sick engine LAST
        and therefore handed it every request as soon as it was alone.

        The exclusion `_route` performs is strict: a degraded engine gets
        nothing back while a healthy one exists, even if that healthy one
        fails on this exact call. The price is a blind window bounded by
        `_health_ttl` (10s by default) -- between two probes, an engine that
        reports "online" here but genuinely 404s on every generation (this
        method's own scenario) absorbs all the traffic with no fallback to
        the degraded set. `FallbackInferenceAdapter._report_failure` shortens
        that window: a call-time failure invalidates the cached health
        (`_last_health_ts = None`), so the next `_route` re-probes
        immediately instead of waiting out the TTL.
        """
        served = {m.get("name") for m in probe.get("models", []) if isinstance(m, dict)}
        # An empty list means the enrichment could not parse the body (it is
        # best-effort upstream), not that Ollama serves nothing -- do not
        # downgrade on missing evidence.
        if not served:
            return probe
        # Ollama resolves a tagless name to ":latest"; treat that as a match so
        # a legitimate `LLM_MODEL_NAME=mistral` is not reported as unserved.
        if self.model_name in served or f"{self.model_name}:latest" in served:
            return probe

        logger.error(
            "Model %s is not served by %s (available: %s) -- every generation "
            "would 404. Reporting degraded.",
            self.model_name,
            self.api_base,
            sorted(n for n in served if n),
        )
        fields = {k: v for k, v in probe.items() if k != "status"}
        fields["error"] = (
            f"model '{self.model_name}' is not registered on this server; "
            f"available: {sorted(n for n in served if n)}"
        )
        return self._health_status("degraded", **fields)

    def set_model_name(self, model_name: str):
        """Change dynamiquement le modèle cible."""
        old_model = self.model_name
        self.model_name = model_name
        logger.info(
            f"🔄 UnifiedInferenceAdapter: Model changed from {old_model} to {self.model_name}"
        )

    def calculate_uncertainty(self, prompt: str, completion: str) -> Dict[str, float]:
        """Estime l'incertitude d'une génération à partir des logprobs natifs.

        Si l'adaptateur a mis en cache les logprobs réels de *completion*
        (``_last_logprobs``), on les utilise ; sinon on retombe sur une
        heuristique normalisée afin que la métrique soit toujours disponible.
        L'entropie maximale de référence (~10.8) correspond à ln(|vocab|).
        """
        import math  # noqa: E402

        logprobs: List[float] = []
        if getattr(self, "_last_completion", None) == completion:
            cached = getattr(self, "_last_logprobs", None) or []
            logprobs = [lp.logprob for lp in cached if lp.logprob is not None]

        if logprobs:
            avg_neg_logprob = -sum(logprobs) / len(logprobs)
        else:
            # Heuristique : plus la réponse est longue et variée, moins on est sûr.
            tokens = completion.split() or [""]
            avg_neg_logprob = min(10.8, 0.5 + len(set(tokens)) / max(len(tokens), 1))

        confidence = max(0.0, min(1.0, 1.0 - (avg_neg_logprob / 10.8)))
        return {
            "entropy": round(avg_neg_logprob, 4),
            "perplexity": round(float(math.exp(avg_neg_logprob)), 4),
            "confidence": round(confidence, 4),
        }

    def get_diagnostics(self, prompt: str, completion: str) -> Dict[str, Any]:
        """Diagnostics légers et agnostiques du modèle.

        Le backend OpenAI-compatible n'expose pas les attentions/logits internes,
        on renvoie donc une vue structurellement complète et déterministe (carte
        d'attention uniforme + trajectoire 'logit lens' dérivée des tokens).
        """
        tokens = (completion or " ").split()[:10] or [" "]
        n = len(tokens)
        attention_map = [[round(1.0 / n, 4) for _ in range(n)] for _ in range(n)]

        uncertainty = self.calculate_uncertainty(prompt, completion)
        logit_lens_trajectory = [
            {
                "layer": f"Layer {i} ({name})",
                "top_token": tokens[min(i, n - 1)],
                "confidence": uncertainty["confidence"],
            }
            for i, name in enumerate(["Embeddings", "Middle", "Output"])
        ]
        return {
            "attention_map": attention_map,
            "logit_lens_trajectory": logit_lens_trajectory,
            "model_signature": f"{getattr(self, 'model_name', 'unified')}:native-logprobs",
        }

    def generate_sprite(self, prompt: str, style: str = "") -> str:
        """Génère un sprite de personnage (généralement sur fond transparent ou blanc)."""
        # Leveraging the existing generate_image from ImageGenMixin
        # Adding specific modifiers for sprite generation
        modified_prompt = (
            f"{prompt}, full body, character sheet, "
            f"transparent background, no shadows, clean lines, "
            f"digital art, high resolution, {style}"
        )
        return self.generate_image(modified_prompt, style)
