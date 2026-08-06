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
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.security import APIKeyHeader
from pydantic import BaseModel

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

from adapters.inference.unified_inference_adapter import (  # noqa: E402
    UnifiedInferenceAdapter,
)
from core.utils.local_models import LLM_OLLAMA_MODEL  # noqa: E402

logger = logging.getLogger("animetix.brain")

# --- AUTHENTICATION ---
API_KEY_NAME = "X-API-Key"
api_key_header = APIKeyHeader(name=API_KEY_NAME, auto_error=False)

EXPECTED_API_KEY = os.getenv("BRAIN_API_KEY")
DEV_INSECURE_KEY = "dev-insecure-key-animetix-2026"

if not EXPECTED_API_KEY or EXPECTED_API_KEY == DEV_INSECURE_KEY:
    logger.critical(
        "FATAL: BRAIN_API_KEY non configurée ou non sécurisée. Le cerveau ne peut pas démarrer."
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

# Initialisation de l'unité de calcul locale (Unified avec GPU)
brain_engine = UnifiedInferenceAdapter(api_base=api_base, model_name=model_name)

# Un engine par modèle servi, construit à la demande et conservé. Les modèles sont
# bakés dans l'image, donc la liste ne bouge pas de la vie du process.
_engines: dict[str, UnifiedInferenceAdapter] = {model_name: brain_engine}
_served_models_cache: Optional[set[str]] = None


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
        _engines[model] = UnifiedInferenceAdapter(api_base=api_base, model_name=model)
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
        except Exception as exc:
            logger.exception(
                "Error in brain service endpoint %s: %s", func.__name__, exc
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Internal server error",
            ) from exc

    return wrapper


# --- SCHÉMAS DE REQUÊTES PYDANTIC ---


class GenerateRequest(BaseModel):
    prompt: str
    system_prompt: str = "Tu es un expert en Anime, Manga et culture Otaku."
    thinking_budget: int = 0
    thinking_mode: bool = False
    include_logprobs: bool = False
    model: Optional[str] = None
    # Décodage contraint (température basse + `response_format: json_object`).
    # Le champ doit exister ICI ou Pydantic le jette en silence : l'appelant le
    # met dans le payload (`BrainAPIAdapter.generate` propage ses `**kwargs`),
    # et un champ non déclaré n'arriverait jamais jusqu'au moteur. C'est ce qui
    # tient la forme de sortie du modérateur -- un petit modèle rend de la prose
    # sans lui, et une modération illisible est une modération sautée.
    json_mode: bool = False


class SimilarityRequest(BaseModel):
    query: str
    item_id: str
    media_type: str


class Base64ImageRequest(BaseModel):
    image: str
    model_id: Optional[str] = None


class ClipTextEmbeddingRequest(BaseModel):
    """La tour TEXTE d'un modèle CLIP. `model_id` est OBLIGATOIRE ici (contrairement
    à `Base64ImageRequest.model_id`) : il n'existe pas de tour texte par défaut
    sensée -- `get_text_embedding_clip` doit savoir dans quel espace joint chercher.
    """

    text: str
    model_id: str


class DetectRequest(BaseModel):
    image: str
    candidate_labels: List[str]
    model_id: Optional[str] = None


class DescribeImageRequest(BaseModel):
    image: str
    prompt: str = "Décris cette image manga/anime en détail."


class VideoRequest(BaseModel):
    video: str
    prompt: str = "Décris les événements clés et l'ambiance de cette séquence vidéo."


class DocumentRerankRequest(BaseModel):
    query: str
    documents: List[str]


class RerankRequest(BaseModel):
    query: str
    image_urls: List[str]
    system_prompt: Optional[str] = None


class ClassifyRequest(BaseModel):
    image: str
    candidate_labels: List[str]
    model_id: Optional[str] = None


class VideoLocalizeRequest(BaseModel):
    video: str
    queries: List[str]


class TransformRequest(BaseModel):
    image: str
    studio_style: str
    prompt: Optional[str] = None


class VideoTransformRequest(BaseModel):
    video: str
    studio_style: str
    prompt: Optional[str] = None


class SoundscapeRequest(BaseModel):
    video_metadata: Dict[str, Any]
    prompt: Optional[str] = None


class CloneVoiceRequest(BaseModel):
    text: str
    reference_audio: str
    language: str = "fr"


class SpeechToSpeechRequest(BaseModel):
    audio: str
    system_prompt: Optional[str] = None


class MangaTranslateRequest(BaseModel):
    image: str
    target_lang: str = "fr"


class MangaInpaintRequest(BaseModel):
    image: str
    text_placements: List[Dict[str, Any]]


class DiagnosticsRequest(BaseModel):
    prompt: str
    completion: str


class UncertaintyRequest(BaseModel):
    prompt: str
    completion: str


class Generate3DRequest(BaseModel):
    image: str
    depth_map: str


class ModerateRequest(BaseModel):
    text: str
    categories: Optional[List[str]] = None
    model: Optional[str] = None


class ImageGenerateRequest(BaseModel):
    prompt: str
    style: Optional[str] = None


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
    return brain_engine.health_check()


@app.post("/generate", dependencies=[Depends(verify_api_key)])
@handle_brain_errors
def generate(req: GenerateRequest):
    res = engine_for(req.model).generate(
        req.prompt,
        req.system_prompt,
        thinking_budget=req.thinking_budget,
        thinking_mode=req.thinking_mode,
        include_logprobs=req.include_logprobs,
        json_mode=req.json_mode,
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
