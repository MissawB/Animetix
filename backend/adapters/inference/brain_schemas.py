"""Les corps de requête acceptés par le service GPU « brain ».

Vingt-trois modèles Pydantic, sortis de `brain_service.py` où ils séparaient
la machinerie des routes de cent quarante lignes de pure déclaration.

Ce module est importable SANS EFFET DE BORD, ce que `brain_service` n'est pas :
celui-ci appelle `sys.exit(1)` à l'import quand `BRAIN_API_KEY` manque ou vaut
la clé de développement. Un test qui ne veut que vérifier la forme d'un
contrat n'a plus à monter l'application ni à préparer l'environnement.

`brain_service` réimporte tout ce fichier, donc
`from adapters.inference.brain_service import GenerateRequest` continue de
fonctionner — c'est ce que fait `test_brain_json_mode_contract`.

ATTENTION en touchant à ces classes : **un champ non déclaré est jeté en
silence par Pydantic**. C'est ce qui avait fait tourner la modération en texte
libre alors que l'appelant demandait un décodage contraint — le `json_mode`
partait bien du web et n'atteignait jamais le moteur.
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class GenerateRequest(BaseModel):
    prompt: str
    # `False` = pas de réflexion cachée (classification : modération, routage).
    # `None` = comportement du modèle servi. Voir `UnifiedInferenceAdapter`.
    think: Optional[bool] = None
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


class TextEmbeddingRequest(BaseModel):
    """Corps de `/v1/embeddings` -- la forme qu'envoie `BrainAPIAdapter`."""

    text: str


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
