"""FastAPI entrypoint of the standalone GPU "brain" inference service.

This module is NOT imported by the Django application — it is the app served
by the dedicated Cloud Run GPU service (see ``deploy/Dockerfile.brain``:
``uvicorn adapters.inference.brain_service:app``). The web side talks to it
over HTTP through ``BrainAPIAdapter`` (``brain_api_adapter.py``).

Historical note: this file used to be named ``brain_api.py``, whose
near-identical name with the adapter repeatedly got it misflagged as dead
code — a 2026-07-05 debt audit even scheduled it for deletion.
"""

import base64
import logging
import os
import sys
import threading
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from fastapi.security import APIKeyHeader
from starlette.concurrency import run_in_threadpool

# Ajout du chemin src pour l'import des adapters et ports
sys.path.append(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)
sys.path.append(
    os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "api",
    )
)

from adapters.inference.brain_schemas import (  # noqa: E402
    Base64ImageRequest,
    ClassifyRequest,
    ClipTextEmbeddingRequest,
    CloneVoiceRequest,
    DescribeImageRequest,
    DetectRequest,
    DiagnosticsRequest,
    DocumentRerankRequest,
    Generate3DRequest,
    GenerateRequest,
    ImageGenerateRequest,
    MangaInpaintRequest,
    MangaTranslateRequest,
    ModerateRequest,
    RerankRequest,
    SimilarityRequest,
    SoundscapeRequest,
    SpeechToSpeechRequest,
    TextEmbeddingRequest,
    TransformRequest,
    UncertaintyRequest,
    VideoLocalizeRequest,
    VideoRequest,
    VideoTransformRequest,
)
from adapters.inference.gpu_budget import GpuBudgetError  # noqa: E402
from adapters.inference.unified_inference_adapter import (  # noqa: E402
    UnifiedInferenceAdapter,
)
from core.utils.local_models import LLM_OLLAMA_MODEL  # noqa: E402

logger = logging.getLogger("animetix.brain")

# uvicorn ne configure que ses propres loggers : sans ceci, tout ce que le
# code écrit en INFO (journal du bail VRAM, chargements de modèles) est perdu,
# et seul WARNING et plus sort par le gestionnaire de dernier recours. Mesuré
# en prod le 2026-09-19 : deux blocages du GPU sans une ligne `evict`/`wait`.
if not logging.getLogger().handlers:
    logging.basicConfig(
        level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s"
    )
logging.getLogger("animetix").setLevel(logging.INFO)

# --- AUTHENTICATION ---
API_KEY_NAME = "X-API-Key"
api_key_header = APIKeyHeader(name=API_KEY_NAME, auto_error=False)


def _pick_api_key(llm_key: Optional[str], brain_key: Optional[str]) -> Optional[str]:
    """Ce module est servi par DEUX images (Dockerfile.llm ET Dockerfile.brain,
    revue 1 -- 2026-08-26) : chacune ne monte qu'un seul secret. LLM_API_KEY
    est prioritaire (c'est le service texte, sur le chemin de chat critique) ;
    BRAIN_API_KEY reste un repli valide pour l'image vision, qui ne monte que
    celui-là.

    Fonction pure -- séparée de la lecture d'env ci-dessous -- pour être
    testable sans réimporter ce module (son import a un effet de bord,
    `sys.exit(1)`, et sa fonction FastAPI capture le module comme un
    singleton partagé par toute la suite de tests : un `importlib.reload`
    depuis un test casserait silencieusement tous les autres fichiers de
    test qui capturent `app`/`brain_engine` à la collecte).
    """
    return llm_key or brain_key


EXPECTED_API_KEY = _pick_api_key(os.getenv("LLM_API_KEY"), os.getenv("BRAIN_API_KEY"))
DEV_INSECURE_KEY = "dev-insecure-key-animetix-2026"

if not EXPECTED_API_KEY or EXPECTED_API_KEY == DEV_INSECURE_KEY:
    logger.critical(
        "FATAL: ni LLM_API_KEY ni BRAIN_API_KEY ne sont configurées (ou sécurisées)."
        " Le service ne peut pas démarrer."
    )
    sys.exit(1)


async def verify_api_key(api_key: str = Depends(api_key_header)):
    if not api_key or api_key != EXPECTED_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API Key",
        )
    return api_key


from contextlib import asynccontextmanager  # noqa: E402

# Configuration des moteurs d'inférence
api_base = os.getenv("LLM_API_BASE", "http://localhost:11434/v1")
model_name = LLM_OLLAMA_MODEL

# Initialisation de l'unité de calcul locale (Unified avec GPU). Servi par DEUX
# images (revue 1, correction 1 -- 2026-08-26) : `brain_engine` porte la vision
# (CLIP, CCIP, SmolVLM -- ne dialent jamais Ollama) sur les deux, ET reste le
# moteur de texte par défaut de /generate et /moderate sur animetix-llm, la
# seule à poser SERVES_TEXT=1.
brain_engine = UnifiedInferenceAdapter(api_base=api_base, model_name=model_name)

# `Dockerfile.llm` pose SERVES_TEXT=1 ; `Dockerfile.brain` ne le pose pas.
# brain_service.py est le MÊME module applicatif dans les deux images -- retirer
# /generate et /moderate purement et simplement casserait animetix-llm, dont
# c'est la seule raison d'être (correction 1, 2026-08-26 : la CI était restée
# verte alors que le prochain build LLM aurait perdu sa route de génération).
# Un 503 qui nomme le bon service est honnête ; une route absente ou un 500
# mentiraient -- ce dépôt a déjà payé ce mensonge deux fois (health "online" sur
# un moteur mort, tag qui 404 en silence).
SERVES_TEXT = os.getenv("SERVES_TEXT") == "1"


def _require_text_serving() -> None:
    if not SERVES_TEXT:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Text generation is not served by this image. "
                "Call animetix-llm instead."
            ),
        )


# Un engine par modèle servi, construit à la demande et conservé. Les modèles sont
# bakés dans l'image, donc la liste ne bouge pas de la vie du process.
_engines: dict[str, UnifiedInferenceAdapter] = {model_name: brain_engine}
_served_models_cache: Optional[set[str]] = None
# Un moteur par tag : sans verrou, deux premières requêtes concurrentes sur le
# même tag en construisaient deux (suivi de la revue de l'étage SLM).
_engines_lock = threading.Lock()


def _served_models() -> set[str]:
    """Tags réellement registrés auprès d'Ollama, d'après la sonde /api/tags.

    Un résultat vide n'est PAS mis en cache : au tout début du démarrage Ollama
    peut ne pas encore répondre, et figer un ensemble vide condamnerait toute
    sélection de modèle pour la vie du process.
    """
    global _served_models_cache
    if _served_models_cache:
        return _served_models_cache
    probe = brain_engine.health_check()
    # Narrowing par isinstance plutôt qu'un `- {None}` après coup : la soustraction
    # retire bien le None à l'exécution, mais laisse le type à set[Any | None], que
    # mypy refuse d'assigner au cache set[str].
    served: set[str] = set()
    for entry in probe.get("models", []):
        if isinstance(entry, dict):
            name = entry.get("name")
            if isinstance(name, str):
                served.add(name)
    if served:
        _served_models_cache = served
    return served


def engine_for(model: Optional[str]) -> UnifiedInferenceAdapter:
    """Engine servant `model`, ou l'engine par défaut si `model` est absent.

    Un client ne choisit pas un tag arbitraire : un tag inconnu part en 404 côté
    Ollama, que rien en aval ne distingue d'une panne du service. On le refuse
    explicitement, en 400.
    """
    if not model or model == model_name:
        return brain_engine
    if model not in _engines:
        # Ollama résout un nom sans tag en ":latest" : même règle d'appartenance
        # que `_downgrade_if_model_unserved` côté adaptateur, sinon un
        # `mistral` parfaitement servi (registré `mistral:latest`) se ferait
        # refuser en 400 ici alors que le health check le dit sain.
        served = _served_models()
        if model not in served and f"{model}:latest" not in served:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Model '{model}' is not served by this brain.",
            )
        with _engines_lock:
            if model not in _engines:
                _engines[model] = UnifiedInferenceAdapter(
                    api_base=api_base, model_name=model
                )
    return _engines[model]


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing telemetry for brain-api...")
    try:
        from animetix.telemetry import init_telemetry  # noqa: E402

        init_telemetry("animetix-brain")
    except Exception as e:
        logger.warning(f"Could not initialize telemetry: {e}")
    logger.info(f"🧠 Brain API running with engine {model_name}")
    yield


app = FastAPI(title="Animetix Brain API", version="2.0.0", lifespan=lifespan)


from functools import wraps  # noqa: E402


def handle_brain_errors(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except HTTPException:
            raise
        except GpuBudgetError as exc:
            # Le GPU ne peut pas servir cette capacité MAINTENANT (bail refusé :
            # trop gros pour le L4, ou attente dépassée) : ce n'est pas une
            # panne interne, le client doit pouvoir réessayer ou basculer.
            # Avant `Exception` -- GpuBudgetError hérite d'InferenceError.
            logger.warning("gpu_budget: %s refusé : %s", func.__name__, exc)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={"error": "gpu_budget", "message": str(exc)},
            ) from exc
        except Exception as exc:
            logger.exception(
                "Error in brain service endpoint %s: %s", func.__name__, exc
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Internal server error",
            ) from exc

    return wrapper


# --- MIDDLEWARE & HOOKS ---


@app.middleware("http")
async def add_telemetry_headers(request: Request, call_next):
    try:
        from opentelemetry import trace  # noqa: E402

        span = trace.get_current_span()
        response = await call_next(request)
        if span.get_span_context().is_valid:
            trace_id = format(span.get_span_context().trace_id, "032x")
            response.headers["X-Trace-ID"] = trace_id
        return response
    except ImportError:
        # Fallback if telemetry libraries are not available
        return await call_next(request)


@app.get("/health")
@handle_brain_errors
def health():
    """Ce module est servi par DEUX images : la réponse dépend du rôle.

    **animetix-llm (`SERVES_TEXT=1`)** sert Ollama. On rend le verdict que le
    moteur porte sur LUI-MÊME (`brain_engine.health_check()`), qui contient
    `models` et applique `_downgrade_if_model_unserved` : c'est exactement le
    mécanisme qui a rattrapé la panne `qwen3.5:9b` (tag non baké, 404 sur
    chaque génération, /health « online » pendant six semaines). Rendre ici une
    charge utile en dur le mettrait hors circuit, et `BrainAPIAdapter`, qui lit
    `status` pour décider de la démotion, n'aurait plus rien à lire.

    **animetix-brain (pas de `SERVES_TEXT`)** n'embarque plus Ollama depuis le
    2026-08-26 : sonder un port qui n'existe plus répondrait "offline" à
    perpétuité, et le routeur écarte un brain "offline" de la rotation en
    entier -- ce qui emporterait la vision avec lui. Rien à sonder non plus :
    CLIP/CCIP/SmolVLM se chargent paresseusement en mémoire via transformers,
    il n'y a pas de processus séparé dont l'accessibilité se vérifie par un
    ping HTTP. Si ce handler répond, le processus qui sert la vision est vivant
    -- c'est tout ce que cette image a à déclarer. Pas de clé `models` : il n'y
    a pas de serveur de modèles, et en annoncer une, fût-elle vide, serait un
    mensonge de plus.

    Dans les deux cas le corps porte la clé `status` que lit
    `BrainAPIAdapter.health_check` (`remote_status = body.get("status",
    "online")`) : ce contrat ne doit jamais mentir.
    """
    if SERVES_TEXT:
        return brain_engine.health_check()
    return {"status": "online", "engine": "vision", "role": "vision"}


@app.get("/gpu-budget", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def gpu_budget():
    """Résidents et journal du bail VRAM du moteur (même forme que
    `GET labs/admin/gpu-budget/` côté web).

    Pourquoi une route et pas les logs : le bail journalise ses `load` /
    `evict` / `unload_llm` en INFO, que le processus brain ne remonte pas à
    Cloud Logging (seuls ses refus, en WARNING, y arrivent -- mesuré le
    2026-09-12 : deux lignes sur une passe de douze appels). C'est ici que se
    lisent les coûts réels par modèle (`free_mb` avant/après chaque `load`).
    """
    budget = getattr(brain_engine, "gpu_budget", None)
    if budget is None:
        return {"residents": [], "journal": []}
    held = budget.held_mb() if hasattr(budget, "held_mb") else {}
    mem_free = getattr(budget, "_mem_free", None)
    return {
        "residents": list(budget.residents()),
        "held_mb": held,
        "ollama_mb": budget.ollama_mb() if hasattr(budget, "ollama_mb") else None,
        "free_mb": mem_free() if callable(mem_free) else None,
        "orphan_mb": budget.orphan_mb() if hasattr(budget, "orphan_mb") else None,
        "journal": list(getattr(budget, "journal", [])),
    }


@app.post("/generate", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def generate(req: GenerateRequest):
    _require_text_serving()
    res = engine_for(req.model).generate(
        req.prompt,
        req.system_prompt,
        thinking_budget=req.thinking_budget,
        thinking_mode=req.thinking_mode,
        include_logprobs=req.include_logprobs,
        json_mode=req.json_mode,
        max_tokens=req.max_tokens,
    )
    return {
        "text": res.text,
        "usage": res.metadata.usage if res.metadata else {},
        "logprobs": (
            [
                {
                    "token": lp.token,
                    "logprob": lp.logprob,
                    "top_logprobs": lp.top_logprobs,
                }
                for lp in res.metadata.logprobs
            ]
            if res.metadata and res.metadata.logprobs
            else None
        ),
    }


@app.post("/similarity/visual", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def visual_similarity(req: SimilarityRequest):
    score = brain_engine.calculate_visual_similarity(
        req.query, req.item_id, req.media_type
    )
    return {"score": score}


# --- Flux de texte : `/stream_generate` -------------------------------------
# Le web l'appelait depuis toujours (`BrainAPIAdapter.stream_generate`), la
# route vivait dans l'image `llm` jamais déployée : chaque synthèse d'Expert
# Nexus prenait un 404 puis retombait sur `/generate` entier, et le visiteur
# recevait la réponse en un bloc après 30 s (mesuré le 2026-09-21). Le corps est
# du texte brut, morceau par morceau -- ce que lit `response.iter_text()`.

_STREAM_END = object()


async def _stream_text(first, rest):
    """Renvoie le premier morceau déjà tiré, puis le reste du générateur.

    Le générateur du moteur tient le bail GPU « llm » jusqu'à sa fermeture :
    si le client coupe, on le ferme explicitement pour rendre le GPU, sans
    attendre le ramasse-miettes.
    """
    try:
        if first is not _STREAM_END and first.text:
            yield first.text
        while first is not _STREAM_END:
            chunk = await run_in_threadpool(next, rest, _STREAM_END)
            if chunk is _STREAM_END:
                break
            if chunk.text:
                yield chunk.text
    finally:
        try:
            await run_in_threadpool(rest.close)
        except ValueError:
            # « generator already executing » : un `next` est encore en vol
            # dans un fil ; il finira son morceau et le bail tombera avec lui.
            logger.warning("stream_generate: fermeture différée du flux")


@app.post("/stream_generate", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def stream_generate(req: GenerateRequest):
    _require_text_serving()
    gen = engine_for(req.model).stream_generate(
        req.prompt,
        req.system_prompt,
        thinking_budget=req.thinking_budget,
        thinking_mode=req.thinking_mode,
        include_logprobs=req.include_logprobs,
        max_tokens=req.max_tokens,
    )
    # Premier morceau tiré ICI, avant l'envoi des en-têtes : un bail refusé ou
    # un Ollama en panne rend encore un vrai 503/500 (le client bascule sur
    # `/generate`), au lieu d'un 200 suivi d'un flux vide.
    first = next(gen, _STREAM_END)
    return StreamingResponse(
        _stream_text(first, gen), media_type="text/plain; charset=utf-8"
    )


# --- Embeddings de texte : `/v1/embeddings` -----------------------------------
# Même histoire que `/stream_generate` (404 depuis toujours). Petit encodeur de
# phrases multilingue sur CPU : aucun bail GPU, il ne gêne jamais le 27B. Choisi
# le 2026-09-25 sur des paires mesurées (paraphrases FR : 0,85 à 0,99 ; e5
# small/base écrasaient tout vers 0,95-0,99). Cuit dans l'image
# (`Dockerfile.brain-code`). Sert les souvenirs des visiteurs.
TEXT_EMBEDDING_MODEL = os.getenv(
    "TEXT_EMBEDDING_MODEL",
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
)
_text_embedder = None
_text_embedder_lock = threading.Lock()


def _embed_text(text: str) -> list:
    global _text_embedder
    if _text_embedder is None:
        with _text_embedder_lock:
            if _text_embedder is None:
                from sentence_transformers import SentenceTransformer  # noqa: E402

                logger.info(
                    "Chargement de l'encodeur de texte %s", TEXT_EMBEDDING_MODEL
                )
                _text_embedder = SentenceTransformer(TEXT_EMBEDDING_MODEL, device="cpu")
    return _text_embedder.encode(text, normalize_embeddings=True).tolist()


@app.post("/v1/embeddings", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def text_embedding(req: TextEmbeddingRequest):
    return {"embedding": _embed_text(req.text), "model": TEXT_EMBEDDING_MODEL}


@app.post("/vision/embedding", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def vision_embedding(req: Base64ImageRequest):
    img_bytes = base64.b64decode(req.image)
    emb = brain_engine.get_image_embedding(img_bytes, req.model_id)
    return {"embedding": emb}


@app.post("/vision/embedding/text", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def vision_embedding_text(req: ClipTextEmbeddingRequest):
    """Tour TEXTE d'un CLIP -- pour la recherche visuelle par description.

    Route dédiée, distincte de `/vision/embedding` : elle porte le même
    routage que le mixin (`ClipVisionMixin.get_text_embedding_clip`), jamais
    l'encodeur de phrases générique de `/v1/embeddings`.
    """
    emb = brain_engine.get_text_embedding_clip(req.text, req.model_id)
    return {"embedding": emb}


@app.post("/vision/character/embedding", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def vision_character_embedding(req: Base64ImageRequest):
    """Embedding CCIP -- « est-ce le MÊME personnage ? ». Pas de `model_id` :
    CCIP est un modèle unique, contrairement à la tour CLIP multi-modèle.
    """
    img_bytes = base64.b64decode(req.image)
    emb = brain_engine.get_character_embedding(img_bytes)
    return {"embedding": emb}


@app.post("/vision/detect", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def vision_detect(req: DetectRequest):
    img_bytes = base64.b64decode(req.image)
    objects = brain_engine.detect_objects(img_bytes, req.candidate_labels, req.model_id)
    return {"objects": objects}


@app.post("/vision/describe", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def vision_describe(req: DescribeImageRequest):
    img_bytes = base64.b64decode(req.image)
    desc = brain_engine.generate_image_description(img_bytes, req.prompt)
    return {"description": desc}


@app.post("/video/describe", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def video_describe(req: VideoRequest):
    vid_bytes = base64.b64decode(req.video)
    desc = brain_engine.generate_video_description(vid_bytes, req.prompt)
    return {"description": desc}


@app.post("/v1/rerank", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def rerank_documents(req: DocumentRerankRequest):
    scores = brain_engine.rerank_documents(req.query, req.documents)
    return {"scores": scores}


@app.post("/vision/depth", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def vision_depth(req: Base64ImageRequest):
    img_bytes = base64.b64decode(req.image)
    depth_bytes = brain_engine.estimate_depth(img_bytes)
    depth_b64 = base64.b64encode(depth_bytes).decode("utf-8")
    return {"depth_b64": depth_b64}


@app.post("/vision/rerank", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def vision_rerank(req: RerankRequest):
    items = brain_engine.visual_rerank(
        req.query, req.image_urls, req.system_prompt or ""
    )
    return {"reranked_items": items}


@app.post("/vision/classify", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def vision_classify(req: ClassifyRequest):
    img_bytes = base64.b64decode(req.image)
    labels = brain_engine.classify_image(img_bytes, req.candidate_labels, req.model_id)
    return {"labels": labels}


@app.post("/video/embeddings", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def video_embeddings(req: VideoRequest):
    vid_bytes = base64.b64decode(req.video)
    embs = brain_engine.get_video_temporal_embeddings(vid_bytes)
    return {"embeddings": embs}


@app.post("/video/localize", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def video_localize(req: VideoLocalizeRequest):
    vid_bytes = base64.b64decode(req.video)
    actions = brain_engine.localize_video_actions(vid_bytes, req.queries)
    return {"actions": actions}


@app.post("/vision/transform/anime", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def transform_image_anime(req: TransformRequest):
    img_bytes = base64.b64decode(req.image)
    res = brain_engine.transform_image_to_anime(
        img_bytes, req.studio_style, req.prompt or ""
    )
    return {"image_url_or_b64": res}


@app.post("/video/transform/anime", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def transform_video_anime(req: VideoTransformRequest):
    vid_bytes = base64.b64decode(req.video)
    res = brain_engine.transform_video_to_anime(
        vid_bytes, req.studio_style, req.prompt or ""
    )
    return {"video_url_or_b64": res}


@app.post("/audio/generate/soundscape", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def generate_soundscape(req: SoundscapeRequest):
    res = brain_engine.generate_soundscape(req.video_metadata, req.prompt)
    return {"audio_url_or_b64": res}


@app.post("/audio/clone-voice", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def clone_voice(req: CloneVoiceRequest):
    ref_bytes = base64.b64decode(req.reference_audio)
    audio_bytes = brain_engine.clone_voice(req.text, ref_bytes, req.language)
    audio_b64 = base64.b64encode(audio_bytes).decode("utf-8")
    return {"audio_b64": audio_b64}


@app.post("/audio/speech-to-speech", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def speech_to_speech(req: SpeechToSpeechRequest):
    aud_bytes = base64.b64decode(req.audio)
    audio_bytes = brain_engine.speech_to_speech(aud_bytes, req.system_prompt or "")
    audio_b64 = base64.b64encode(audio_bytes).decode("utf-8")
    return {"audio_b64": audio_b64}


@app.post("/vision/manga/process", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def process_manga_page(req: Base64ImageRequest):
    img_bytes = base64.b64decode(req.image)
    res = brain_engine.process_manga_page(img_bytes)
    return res


@app.post("/vision/manga/translate", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def translate_manga_page(req: MangaTranslateRequest):
    img_bytes = base64.b64decode(req.image)
    res = brain_engine.translate_manga_page(img_bytes, req.target_lang)
    return res


@app.post("/vision/manga/inpaint", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def inpaint_manga_page(req: MangaInpaintRequest):
    img_bytes = base64.b64decode(req.image)
    res = brain_engine.inpaint_text_bubbles(img_bytes, req.text_placements)
    return {"image_url_or_b64": res}


@app.post("/diagnostics", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def diagnostics(req: DiagnosticsRequest):
    res = brain_engine.get_diagnostics(req.prompt, req.completion)
    return {"diagnostics": res}


@app.post("/uncertainty", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def uncertainty(req: UncertaintyRequest):
    res = brain_engine.calculate_uncertainty(req.prompt, req.completion)
    return {"uncertainty_metrics": res}


@app.post("/vision/generate-3d", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def generate_3d(req: Generate3DRequest):
    img_bytes = base64.b64decode(req.image)
    depth_bytes = base64.b64decode(req.depth_map)
    res = brain_engine.generate_3d_scene(img_bytes, depth_bytes)
    return {"scene_data": res}


@app.post("/moderate", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def moderate(req: ModerateRequest):
    """La modération est une capacité TEXTE (guardrail), pas de la vision : ce
    handler n'est appelé que sur animetix-llm, où `brain_guardrail_adapter`
    (containers/inference.py) envoie `model=GUARDRAIL_OLLAMA_MODEL` pour router
    sur le petit modèle plutôt que sur le gros. `engine_for` restauré en
    correction 1 (2026-08-26) -- il vit sur le même module que /generate, donc
    la même garde `SERVES_TEXT` s'applique.
    """
    _require_text_serving()
    res = engine_for(req.model).moderate_content(req.text, req.categories or [])
    return {"moderation": res}


@app.post("/vision/late-interaction", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def vision_late_interaction(req: Base64ImageRequest):
    img_bytes = base64.b64decode(req.image)
    res = brain_engine.get_multimodal_late_interaction(img_bytes)
    return {"embeddings": res}


@app.post("/vision/generate", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def vision_generate(req: ImageGenerateRequest):
    res = brain_engine.generate_image(req.prompt, req.style or "")
    return {"image_url_or_b64": res}


if __name__ == "__main__":
    import os  # noqa: E402

    import uvicorn  # noqa: E402

    host = os.getenv("BRAIN_API_HOST", "127.0.0.1")
    uvicorn.run(app, host=host, port=7861)
