class AnimetixBaseError(Exception):
    """Base class for all project-specific errors."""

    def __init__(self, message: str, context: dict | None = None):
        super().__init__(message)
        self.context = context or {}


class DomainError(AnimetixBaseError):
    """Errors occurring within the domain logic."""

    pass


class InfrastructureError(AnimetixBaseError):
    """Errors occurring in external systems (LLM, DB, API)."""

    pass


class InferenceError(InfrastructureError):
    """Raised when an AI model or inference engine fails."""

    pass


class InferenceTimeoutError(InferenceError):
    """Raised when an AI model or inference engine times out."""

    pass


class RequestBudgetExceededError(InferenceError):
    """La chaîne d'appels au moteur a épuisé le temps alloué à la requête.

    Mesuré en prod le 2026-09-18 : Tree-of-Thoughts enchaîne une quinzaine
    d'appels au 27B à 10-25 s chacun, chaque appel attend jusqu'à 180 s, la
    somme dépasse les 300 s de Cloud Run (504) — et le contrefactuel a
    facturé 10 Bx après la coupure, pour un résultat de remplacement que
    personne n'a reçu. Le budget (`core.utils.request_budget`) arrête la
    chaîne AVANT la coupure, typé, pour que la vue dise « trop long, rien
    débité » plutôt que de faire payer un texte fabriqué.
    """

    pass


class EngineWarmingUpError(InferenceError):
    """Le moteur existe et charge un modèle, mais n'a pas fini dans le délai.

    Distinct de « aucun moteur » : le brain a répondu 503 `gpu_budget`
    (« attente du GPU dépassée ») ou n'a pas répondu dans le délai des
    capacités lourdes pendant qu'il chargeait. Mesuré en prod le
    2026-09-18 : FLUX met ~12 min à lire ses 34 Go depuis gcsfuse au
    premier appel ; « indisponible » était faux, « réessayez dans quelques
    minutes » est vrai.
    """

    pass


class QuotaExceededError(DomainError):
    """Raised when a user has reached their daily AI limit."""

    pass


class ContentModerationError(InfrastructureError):
    """Raised specifically when moderation fails to run."""

    pass


class ParsingError(DomainError):
    """Raised when JSON or AI-generated data fails to parse/validate."""

    pass


class PromptTemplateError(DomainError):
    """Raised when a prompt template is missing or malformed."""

    pass


class CatalogNotFoundError(DomainError):
    """Raised when an item is not found in the catalog."""

    pass


class GameLogicError(DomainError):
    """Raised when a game-specific rule is violated."""

    pass


class SearchIndexUnavailableError(DomainError):
    """Raised when a vector-backed search targets a collection that holds no
    data (index never built / not yet populated for this user).

    Callers MUST NOT interpret this the same way as "the search ran and
    matched nothing": the search never had a chance to succeed, so it must
    not be billed, and the caller must surface an honest "unavailable"
    signal instead of a silent empty result.
    """

    pass


class AgentLogicalFailure(DomainError):
    """Raised when an agent makes a logical error or reaches an inconsistent state."""

    pass


class KnowledgeGraphQueryError(InfrastructureError):
    """Raised when a query to the knowledge graph (Neo4j) fails."""

    pass


class SpatialComputingError(InferenceError):
    """Raised when depth estimation or 3D scene generation fails."""

    pass


class MangaProcessingError(InferenceError):
    """Raised when manga OCR, translation, or text inpainting fails."""

    pass


class VideoProcessingError(InferenceError):
    """Raised when video analysis, temporal embeddings, or action localization fails."""

    pass


class ImageGenerationError(InferenceError):
    """Raised when image generation or style transfer fails."""

    pass


class AdapterLoadError(InfrastructureError):
    """Raised when a model or adapter fails to load (e.g., missing weights, bad config)."""

    pass


class ConfigurationError(AnimetixBaseError):
    """Raised when environment variables or configurations are missing/invalid."""

    pass


# Compatibility layer for existing code (will be deprecated)
AnimetixError = AnimetixBaseError
