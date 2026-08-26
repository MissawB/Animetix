"""La veille périodique des nouveaux chapitres.

Deux façons d'atteindre une œuvre coexistent, et la tâche doit connaître les
deux : la LIAISON de source (`MangaSourceBinding`, le chemin actuel, y compris
pour les fiches AniList) et l'ancien `external_id` `suwayomi:<source>:<id>`,
que portent les fiches ajoutées avant les liaisons.

Elle ne parcourt que les œuvres mises en FAVORI : c'est le seul cas où une
notification a un destinataire, et réveiller la machine pour rafraîchir ce que
personne ne suit serait un coût sec.
"""

import logging

from core.domain.services.source_activation_service import EmptySourceError

from animetix.containers import get_container
from animetix.models import MangaChapter, MediaItem, Notification
from animetix.tasks_registry import register_task

logger = logging.getLogger("animetix.manga_tasks")


def _notifier(manga, numeros, titres):
    """Prévient ceux qui suivent l'œuvre, un message par chapitre neuf."""
    abonnes = list(manga.favorited_by.all())
    for numero in numeros:
        titre = titres.get(numero, f"Chapitre {numero}")
        for favori in abonnes:
            Notification.objects.create(
                user=favori.user,
                title="Nouveau chapitre disponible !",
                message=(
                    f"Le chapitre {numero} de '{manga.title}' ({titre}) "
                    "est maintenant disponible."
                ),
                notification_type="info",
                link=f"/media/manga/{manga.external_id}/{numero}/",
            )


def _rafraichir_par_liaison(manga, binding, activation) -> int:
    """Rejoue l'activation SUR LA SOURCE DÉJÀ ACTIVE.

    Réutiliser l'activation plutôt que de resynchroniser à la main, c'est
    hériter de ce qu'elle sait déjà : marquer les chapitres absents au lieu de
    les supprimer, conserver signets et état « lu », remettre à zéro la page
    courante des seuls chapitres dont l'identifiant de source a changé, et
    refuser une source muette. Ce dernier point est capital — `get_chapters`
    avale les erreurs et rend une liste vide, donc une panne passagère
    ressemble à « cette œuvre n'a plus de chapitres ».
    """
    avant = dict(
        MangaChapter.objects.filter(manga=manga).values_list("number", "title")
    )

    try:
        activation.activate(binding.id)
    except EmptySourceError:
        # La source n'a rien rendu : la bascule a été refusée et annulée. Rien
        # à signaler, rien à écrire.
        logger.warning(
            "%s (%s) n'a rendu aucun chapitre pour %s : rafraîchissement ignoré.",
            binding.source_name,
            binding.lang,
            manga.title,
        )
        return 0

    apres = dict(
        MangaChapter.objects.filter(manga=manga, is_available=True).values_list(
            "number", "title"
        )
    )
    nouveaux = sorted(n for n in apres if n not in avant)
    if nouveaux:
        logger.info(
            "%d nouveau(x) chapitre(s) pour %s via %s",
            len(nouveaux),
            manga.title,
            binding.source_name,
        )
        _notifier(manga, nouveaux, apres)
    return len(nouveaux)


def _rafraichir_ancien_schema(manga, suwayomi_adapter) -> int:
    """Le chemin des fiches sans liaison, adressées par `suwayomi:<src>:<id>`.

    Conservé tel quel : ces fiches existent en base, et les faire tomber
    silencieusement serait une régression.
    """
    parts = manga.external_id.split(":")
    if len(parts) < 3:
        logger.warning("external_id `%s` illisible, ignoré.", manga.external_id)
        return 0

    existants = set(
        MangaChapter.objects.filter(manga=manga).values_list("number", flat=True)
    )
    chapitres = suwayomi_adapter.get_chapters(parts[2]) or []

    neufs = {}
    for brut in chapitres:
        numero = float(brut.get("chapterNumber", 0.0) or 0.0)
        if numero in existants:
            continue
        chapitre = MangaChapter.objects.create(
            manga=manga,
            number=numero,
            title=brut.get("name", f"Chapitre {numero}"),
            external_id=str(brut.get("id")),
        )
        neufs[numero] = chapitre.title
        logger.info("Nouveau chapitre : %s - Ch.%s", manga.title, numero)

    if neufs:
        _notifier(manga, sorted(neufs), neufs)
    return len(neufs)


@register_task("check_manga_updates_task")
def check_manga_updates_task():
    """Cherche de nouveaux chapitres pour les œuvres suivies."""
    from animetix.models import MangaSourceBinding

    logger.info("Starting background manga updates check...")

    favoris = MediaItem.objects.filter(
        media_type="Manga", favorited_by__isnull=False
    ).distinct()
    logger.info(f"Found {favoris.count()} favorited mangas to check.")

    container = get_container()
    suwayomi_adapter = container.persistence.suwayomi_adapter()
    activation = container.core.source_activation_service()

    total = 0
    for manga in favoris:
        logger.info(
            f"Checking updates for manga: {manga.title} (ID: {manga.external_id})"
        )
        if not suwayomi_adapter:
            logger.warning("Adaptateur Suwayomi absent : vérification ignorée.")
            continue

        # La LIAISON prime sur l'`external_id` : c'est elle qui décide de ce que
        # la fiche affiche, donc c'est elle qu'il faut suivre. Une fiche peut
        # porter un ancien `suwayomi:` ET une liaison plus récente.
        binding = MangaSourceBinding.objects.filter(manga=manga, is_active=True).first()

        try:
            if binding is not None:
                total += _rafraichir_par_liaison(manga, binding, activation)
            elif manga.external_id.startswith("suwayomi:"):
                total += _rafraichir_ancien_schema(manga, suwayomi_adapter)
        except Exception:  # noqa: BLE001 - une œuvre en échec n'arrête pas la veille
            logger.error("Échec de la vérification pour %s", manga.title, exc_info=True)

    logger.info(f"Background updates check completed. Found {total} new chapters.")
    return f"Synced {total} new chapters."
