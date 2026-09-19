"""Un résultat vide est-il une réponse, ou une panne déguisée en réponse ?

`FallbackInferenceAdapter._fallback_call` s'arrêtait au premier résultat
non-`None`. Un moteur qui rend `[]` — ce que fait
`UnifiedInferenceAdapter.get_text_embedding` sur un HTTP 200 au corps
inattendu — gagnait donc la course contre un moteur qui marche, et la chaîne
s'arrêtait là.

Ce module tranche, méthode par méthode. La règle : on conserve le défaut
d'aujourd'hui partout où c'est un remplissage documenté que l'appelant sait
lire ; on bascule en panne uniquement là où la valeur vide n'est utilisable par
AUCUN consommateur.

La table ne gouverne que les méthodes servies par `_fallback_call`.
`generate`, `stream_generate`, `astream_generate` ont leur propre sentinelle
typée (`InferenceResponse.is_error`) ; `rerank_documents` calcule son défaut à
partir de la longueur de son entrée.
"""

import copy
from typing import Any, Dict, FrozenSet, Sized

# Un vide ici est une panne déguisée : on passe au moteur suivant, et on lève
# `InferenceError` si aucun ne sert.
EMPTY_IS_FAILURE: FrozenSet[str] = frozenset(
    {
        "get_text_embedding",
        "get_image_embedding",
        "get_text_embedding_clip",
        "get_character_embedding",
        "get_multimodal_late_interaction",
        "process_manga_page",
        "translate_manga_page",
        "inpaint_text_bubbles",
        "transform_image_to_anime",
        "transform_video_to_anime",
        "generate_sprite",
        "generate_image_description",
        "generate_video_description",
        "generate_soundscape",
        "clone_voice",
        "speech_to_speech",
        "estimate_depth",
        "generate_3d_scene",
    }
)

# Un vide ici est une réponse légitime (« aucun objet trouvé »), ou un
# remplissage documenté. La valeur est ce que rend la façade une fois tous les
# moteurs épuisés.
DEFAULT_WHEN_EXHAUSTED: Dict[str, Any] = {
    "detect_objects": [],
    "classify_image": {},
    "visual_rerank": [],
    "get_video_temporal_embeddings": [],
    "localize_video_actions": [],
    "get_diagnostics": {},
    "calculate_uncertainty": {},
    "calculate_visual_similarity": 0.0,
    # « Aucune image produite ». Ce n'est PAS un vide silencieux : la façade
    # `FallbackInferenceAdapter.generate_image` lit ce retour en `if res:` et,
    # sur une valeur fausse, bascule sur le worker auto-hébergé. `""` garde
    # donc exactement le flux d'aujourd'hui (`default_for` rendait `None`,
    # faute de déclaration) tout en le rendant explicite.
    "generate_image": "",
    # Remplissage DÉLIBÉRÉ : `inference_port` documente que l'absence de clé
    # "source" signale une preuve manquante, et `GuardrailService.
    # _is_model_verdict` s'en sert pour refaire le contrôle sémantique.
    "moderate_content": {"is_safe": True},
}

# Le premier indice de l'opérateur quand toute la chaîne a échoué.
# Un vide est une réponse (une page sans bulle), mais une PANNE de tous les
# moteurs n'en est pas une : « brain injoignable » rendu comme « aucune bulle »
# faisait dire 422 à la traduction manga pour un brain endormi (2026-09-19).
# À l'épuisement avec une erreur, ces méthodes lèvent au lieu de combler.
CRASH_IS_FAILURE: frozenset[str] = frozenset({"detect_objects"})

FAILURE_HINT: Dict[str, str] = {
    "get_image_embedding": "impossible d'encoder cette image",
    "get_text_embedding": "impossible d'encoder ce texte",
    "get_text_embedding_clip": "la recherche texte sur cet espace est impossible",
    "get_character_embedding": "impossible d'encoder ce personnage",
    "generate_sprite": "impossible de générer le sprite de ce personnage",
    "process_manga_page": "impossible d'analyser cette planche",
    "translate_manga_page": "impossible de traduire cette planche",
    "inpaint_text_bubbles": "impossible de réincruster le texte traduit",
}


def is_empty(value: Any) -> bool:
    """La vacuité se mesure à la TAILLE, jamais à la véracité.

    `not value` serait faux ici : `calculate_visual_similarity` rend
    légitimement `0.0`, et `False` est une réponse booléenne valide.
    """
    return value is None or (isinstance(value, Sized) and len(value) == 0)


def default_for(method_name: str) -> Any:
    """Copie fraîche du défaut d'épuisement.

    Rendre l'objet de la table tel quel laisserait un appelant qui le mute
    empoisonner tous les appels suivants du process.
    """
    value = DEFAULT_WHEN_EXHAUSTED.get(method_name)
    return copy.deepcopy(value) if isinstance(value, (list, dict, set)) else value
