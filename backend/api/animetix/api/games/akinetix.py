from animetix_project.logging_config import get_logger  # noqa: E402
from core.domain.services.akinetix_engine import AkinetixEngine  # noqa: E402
from dependency_injector.wiring import Provide, inject
from django.utils.decorators import method_decorator
from django_ratelimit.decorators import ratelimit
from rest_framework import status
from rest_framework.response import Response

from animetix.api.dependencies import get_session_service  # noqa: E402

from ...containers import Container  # noqa: E402
from ...models import GameplaySession  # noqa: E402
from .base import CpuGameAPIView

logger = get_logger("animetix." + __name__)

from ...serializers import (  # noqa: E402
    AkinetixAnswerSerializer,
    AkinetixConfirmSerializer,
    AkinetixStartSerializer,
)

# ... (rest of imports unchanged)

# --- AKINETIX MODE ---


def _detail_path(media_type: str, item: dict) -> str | None:
    """L'adresse de la fiche. La page de détail cherche d'abord en base par
    `external_id` — l'id MyAnimeList pour les œuvres (Frieren : 52991) — alors
    que le catalogue Akinetix porte l'id AniList (154587)."""
    if media_type == "Character":
        return f"/character/{item['id']}/" if item.get("id") else None
    detail_id = item.get("idMal") or item.get("id")
    return f"/media/{media_type}/{detail_id}/" if detail_id else None


def _result_card(catalog_service, media_type: str, name) -> dict | None:
    """La fiche de l'œuvre (ou du personnage) nommée, pour l'écran de fin.

    Cherchée dans le catalogue de la partie par titre ou nom, sans casse ; None
    si elle n'y est pas (le joueur peut nommer une œuvre hors catalogue). Avant
    le 2026-10-02 la confirmation ne rendait rien de tel : « C'est ça »
    relançait une partie, le client ne connaissait que le titre.
    """
    wanted = str(name or "").strip().casefold()
    if not wanted:
        return None
    cat_data = catalog_service.load_data(media_type) or {}
    for item in cat_data.get("db") or []:
        labels = (item.get("title"), item.get("name"), item.get("title_english"))
        if any(str(label).strip().casefold() == wanted for label in labels if label):
            return {
                "id": item.get("id"),
                "title": item.get("title") or item.get("name"),
                "image": item.get("image"),
                "year": item.get("year"),
                "format": item.get("format"),
                "studios": list(item.get("studios") or []),
                "media_type": media_type,
                "detail_path": _detail_path(media_type, item),
            }
    return None


def _session_details(state, is_correct, port, validated) -> dict:
    """Contexte de fin de partie, pour que la défaite soit analysable.

    ``was_won`` seul ne distingue pas un moteur qui s'est trompé de nom d'un
    moteur à court de tours : deux défaites qui n'appellent pas le même
    correctif. Tout ce que l'on sait aujourd'hui de leur répartition vient
    d'une **simulation** (docs/analysis/2026-08-09-akinetix-eig-prod-benchmark.md) ;
    ces champs sont ce qui permettra un jour de la confronter au réel — dont
    les taux d'ignorance par espace de noms, que `history[].attr` porte.
    """
    asked = len(state.asked_attrs or [])
    rejected = list(state.rejected_guesses or [])
    # Le budget de CETTE partie, pas la constante de classe : il varie avec la
    # taille du vivier depuis le 2026-08-16, et comparer à 25 étiquetterait en
    # « nom faux » une partie à 2000 œuvres qui a simplement épuisé ses 32
    # tours — soit exactement l'inverse du diagnostic à poser.
    max_steps = getattr(state, "max_steps", None) or AkinetixEngine.MAX_STEPS_TOTAL

    if is_correct:
        outcome = "ai_won"
    elif validated.get("give_up"):
        outcome = "user_gave_up"
    elif asked >= max_steps:
        outcome = "turns_spent"
    elif len(rejected) >= AkinetixEngine.MAX_GUESSES:
        outcome = "guesses_spent"
    else:
        outcome = "wrong_guess"

    return {
        "outcome": outcome,
        "difficulty": port.get("akinetix_difficulty", "Normal"),
        "questions_asked": asked,
        # Le budget servi, sans lequel `questions_asked` n'est comparable d'un
        # mode à l'autre : 26 questions sont un budget épuisé à Normal et une
        # partie à peine entamée à Impossible.
        "max_steps": max_steps,
        "rejected_guesses": rejected,
        "final_guess": state.ai_guess,
        "confidence": state.confidence,
    }


class AkinetixGameStateView(CpuGameAPIView):
    @inject
    def get(self, request, akinetix_service=Provide[Container.core.akinetix_service]):
        session_service = get_session_service(request)
        port = session_service.port
        state = akinetix_service.get_state(port)
        if not state.current_q:
            return Response(
                {"error": "No game in progress"}, status=status.HTTP_400_BAD_REQUEST
            )

        return Response(
            {
                "media_type": port.get("media_type", "Anime"),
                "current_question": state.current_q,
                "history": [
                    q.model_dump() if hasattr(q, "model_dump") else q
                    for q in state.history
                ],
                "game_over": state.game_over,
                "ai_guess": state.ai_guess,
                "is_daily": state.is_daily,
                "confidence": state.confidence,
            }
        )


@method_decorator(
    ratelimit(key="user_or_ip", rate="60/m", method="POST", block=True), name="post"
)
class AkinetixGameStartView(CpuGameAPIView):
    @inject
    def post(
        self,
        request,
        catalog_service=Provide[Container.core.catalog_service],
        akinetix_service=Provide[Container.core.akinetix_service],
    ):
        serializer = AkinetixStartSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        session_service = get_session_service(request)
        port = session_service.port
        media_type = data["media_type"]
        port.set("media_type", media_type)
        is_daily = data["is_daily"]
        difficulty = request.data.get("difficulty", "Normal")
        # The answer view must re-apply the same difficulty slice: the state's
        # probability vector is sized on the sliced pool at start.
        port.set("akinetix_difficulty", difficulty)

        cat_data = catalog_service.load_data(media_type)
        if not cat_data:
            return Response(
                {"error": "Catalog not found"}, status=status.HTTP_404_NOT_FOUND
            )

        # Difficulty bounds the candidate pool to the top-N most popular works
        # (Easy = famous, Impossible = whole catalogue). Catalogue is pop-sorted.
        from ...services import AKINETIX_DIFFICULTY_RANK  # noqa: E402

        limit = AKINETIX_DIFFICULTY_RANK.get(difficulty)
        db = cat_data["db"][:limit] if limit else cat_data["db"]

        game_state = akinetix_service.start_new_game(db, media_type=media_type)
        if is_daily:
            game_state.is_daily = True

        akinetix_service.save_state(port, game_state)

        return Response(
            {
                "status": "started",
                "media_type": media_type,
                "current_question": game_state.current_q,
                "history": [
                    q.model_dump() if hasattr(q, "model_dump") else q
                    for q in game_state.history
                ],
                "game_over": game_state.game_over,
                "ai_guess": game_state.ai_guess,
                "is_daily": game_state.is_daily,
                "confidence": game_state.confidence,
            }
        )


@method_decorator(
    ratelimit(key="user_or_ip", rate="60/m", method="POST", block=True), name="post"
)
class AkinetixGameAnswerView(CpuGameAPIView):
    @inject
    def post(
        self,
        request,
        catalog_service=Provide[Container.core.catalog_service],
        akinetix_service=Provide[Container.core.akinetix_service],
    ):
        session_service = get_session_service(request)
        port = session_service.port
        state = akinetix_service.get_state(port)
        if not state.current_q:
            return Response(
                {"error": "No game in progress"}, status=status.HTTP_400_BAD_REQUEST
            )

        if state.game_over:
            return Response(
                {"error": "Game already over"}, status=status.HTTP_400_BAD_REQUEST
            )

        serializer = AkinetixAnswerSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        answer = serializer.validated_data["answer"]
        media_type = port.get("media_type", "Anime")
        cat_data = catalog_service.load_data(media_type)
        if not cat_data:
            return Response(
                {"error": "Catalog not found"}, status=status.HTTP_404_NOT_FOUND
            )

        # Same difficulty slice as at start: state.probs is sized on that pool.
        from ...services import AKINETIX_DIFFICULTY_RANK  # noqa: E402

        limit = AKINETIX_DIFFICULTY_RANK.get(port.get("akinetix_difficulty", ""))
        db = cat_data["db"][:limit] if limit else cat_data["db"]

        new_state = akinetix_service.process_answer(db, state, answer)
        akinetix_service.save_state(port, new_state)

        return Response(
            {
                "media_type": media_type,
                "current_question": new_state.current_q,
                "history": [
                    q.model_dump() if hasattr(q, "model_dump") else q
                    for q in new_state.history
                ],
                "game_over": new_state.game_over,
                "ai_guess": new_state.ai_guess,
                "is_daily": new_state.is_daily,
                "confidence": new_state.confidence,
            }
        )


@method_decorator(
    ratelimit(key="user", rate="2/m", method="POST", block=True), name="dispatch"
)
class AkinetixGameConfirmView(CpuGameAPIView):
    @inject
    def post(
        self,
        request,
        catalog_service=Provide[Container.core.catalog_service],
        akinetix_service=Provide[Container.core.akinetix_service],
    ):
        session_service = get_session_service(request)
        port = session_service.port
        state = akinetix_service.get_state(port)

        if not state.current_q and not state.ai_guess:
            return Response(
                {"error": "No game in progress to confirm"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = AkinetixConfirmSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        is_correct = serializer.validated_data["correct"]
        media_type = port.get("media_type", "Anime")
        unlocked_achievements = []

        # --- UNE DEVINETTE FAUSSE N'EST PAS UNE FIN DE PARTIE ---
        # Mesuré le 2026-08-09 : 8 % des parties à Normal et 10 % à Impossible
        # se terminaient sur un nom faux prononcé dès l'étape 5, alors que le
        # moteur avait encore une vingtaine de tours. Tant qu'il reste du
        # budget, on élimine le titre refusé et on repose une question. Le
        # joueur ne gagne — et n'a donc à nommer sa cible — que lorsque le
        # moteur a réellement épuisé ses propositions.
        if not is_correct and not serializer.validated_data.get("give_up", False):
            cat_data = catalog_service.load_data(media_type)
            if cat_data:
                from ...services import AKINETIX_DIFFICULTY_RANK  # noqa: E402

                limit = AKINETIX_DIFFICULTY_RANK.get(
                    port.get("akinetix_difficulty", "")
                )
                db = cat_data["db"][:limit] if limit else cat_data["db"]
                # `reject_guess` mute l'état en place et le rend : `state`
                # porte déjà le titre éliminé et le posterior renormalisé,
                # aucune réaffectation n'est nécessaire pour la suite.
                resumed = akinetix_service.reject_guess(db, state)
                if not resumed.game_over:
                    akinetix_service.save_state(port, resumed)
                    return Response(
                        {
                            "status": "resumed",
                            "media_type": media_type,
                            "current_question": resumed.current_q,
                            "history": [
                                q.model_dump() if hasattr(q, "model_dump") else q
                                for q in resumed.history
                            ],
                            "game_over": False,
                            "ai_guess": None,
                            "is_daily": resumed.is_daily,
                            "confidence": resumed.confidence,
                            "rejected_guesses": resumed.rejected_guesses,
                            "guesses_left": max(
                                0,
                                akinetix_service.engine.MAX_GUESSES
                                - len(resumed.rejected_guesses),
                            ),
                        }
                    )

        # --- ANTI-CHEAT VALIDATION ---
        if not is_correct:
            actual_target = serializer.validated_data.get("actual_target")
            if not actual_target:
                return Response(
                    {
                        "error": "You must specify the character you were thinking of to claim a victory."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Simple normalization for comparison
            normalized_guess = (state.ai_guess or "").lower().strip()
            normalized_actual = str(actual_target).lower().strip()

            if normalized_actual == normalized_guess:
                logger.warning(
                    f"🚩 Potential cheat detected: User {request.user} claimed AI was wrong, but provided the same target: {normalized_guess}"
                )
                return Response(
                    {
                        "error": "Cheat detected: The character you provided is the same as the AI guess!",
                        "is_cheat": True,
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            # Award XP only if validation passes
            if request.user.is_authenticated:
                try:
                    newly_unlocked = request.user.profile.add_win(
                        is_daily=state.is_daily,
                        game_mode="akinetix",
                        media_type=media_type,
                    )
                    if newly_unlocked:
                        for ach in newly_unlocked:
                            unlocked_achievements.append(
                                {
                                    "name": ach.name,
                                    "description": ach.description,
                                    "xp_reward": ach.xp_reward,
                                    "badge_url": (
                                        ach.badge_url
                                        if hasattr(ach, "badge_url")
                                        else None
                                    ),
                                }
                            )
                except Exception as e:
                    logger.error(
                        f"Error updating profile in Akinetix confirm: {e}",
                        exc_info=True,
                    )

        GameplaySession.objects.create(
            user=request.user if request.user.is_authenticated else None,
            game_mode="akinetix",
            media_type=media_type,
            target_item=serializer.validated_data.get(
                "actual_target", state.ai_guess or "Unknown"
            ),
            history=[
                q.model_dump() if hasattr(q, "model_dump") else q for q in state.history
            ],
            was_won=is_correct,
            details=_session_details(
                state, is_correct, port, serializer.validated_data
            ),
        )

        # La fiche de l'écran de fin, AVANT la remise à zéro : l'état porte la
        # proposition de l'IA, l'historique et les titres refusés.
        target = (
            state.ai_guess
            if is_correct
            else serializer.validated_data.get("actual_target")
        )
        found = _result_card(catalog_service, media_type, target)

        # Reset the Akinetix session state
        akinetix_service.reset_state(port)

        return Response(
            {
                "status": "confirmed",
                "was_won": is_correct,
                "user_won": not is_correct,
                "newly_unlocked_achievements": unlocked_achievements,
                "found": found,
                "target": target,
                "questions": len(state.history or []),
                "rejected": len(state.rejected_guesses or []),
            }
        )
