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
import time

from core.domain.services.source_activation_service import EmptySourceError
from core.ports.compute_lifecycle_port import WakeState

from animetix.containers import get_container
from animetix.models import MangaChapter, MediaItem, Notification
from animetix.tasks_registry import register_task

logger = logging.getLogger("animetix.manga_tasks")

# Un démarrage à froid de la VM dure environ une minute (mesuré au déploiement).
# Cinq minutes laissent de la marge à une machine lente sans qu'un incident
# transforme la tâche en attente sans fin.
_ATTENTE_MAX_S = 300
_PAUSE_S = 10


def _reveiller(lifecycle) -> WakeState:
    """Démarre la machine et ATTEND qu'elle réponde.

    `ensure_awake` ne bloque volontairement pas : côté vue, une requête HTTP ne
    peut pas durer une minute. Une tâche de fond n'a pas cette contrainte, et
    doit attendre elle-même — sinon elle sonde une machine encore en
    PROVISIONING, chaque source rend une liste vide, et l'activation conclut
    que les œuvres n'ont plus de chapitres.
    """
    etat = lifecycle.ensure_awake()
    limite = time.monotonic() + _ATTENTE_MAX_S
    while etat is WakeState.STARTING and time.monotonic() < limite:
        time.sleep(_PAUSE_S)
        etat = lifecycle.peek()
    return etat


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

    if not suwayomi_adapter:
        logger.warning("Adaptateur Suwayomi absent : vérification ignorée.")
        return "Synced 0 new chapters."

    # Le travail est établi AVANT tout réveil. La machine dort par défaut, et la
    # réveiller pour découvrir qu'il n'y a rien à faire coûterait une VM quatre
    # fois par jour — c'est l'état actuel de la production, où aucune œuvre
    # n'est en favori.
    # La LIAISON prime sur l'`external_id` : c'est elle qui décide de ce que la
    # fiche affiche. Une œuvre peut porter un ancien `suwayomi:` ET une liaison
    # plus récente.
    travail = []
    for manga in favoris:
        binding = MangaSourceBinding.objects.filter(manga=manga, is_active=True).first()
        if binding is not None or manga.external_id.startswith("suwayomi:"):
            travail.append((manga, binding))

    if not travail:
        logger.info("Aucune œuvre suivie n'a de source : machine laissée en veille.")
        return "Synced 0 new chapters."

    # Là où aucune machine n'est pilotée (local, CI), il n'y a rien à réveiller
    # et l'état rendu ne dit RIEN de la joignabilité de Suwayomi : on procède.
    lifecycle = container.persistence.suwayomi_lifecycle()
    if lifecycle.manages_machine():
        etat = _reveiller(lifecycle)
        if etat is not WakeState.RUNNING:
            # Sonder une machine absente rendrait des listes vides, et
            # l'activation marquerait alors toutes les fiches indisponibles.
            # Mieux vaut ne rien faire et repasser dans six heures.
            logger.warning(
                "Machine Suwayomi indisponible (%s) : %d œuvre(s) non vérifiée(s).",
                etat.value,
                len(travail),
            )
            return "Synced 0 new chapters."

    # La machine est debout POUR AUTRE CHOSE : rejouer le miroir du catalogue
    # ici ne coûte rien de plus, et c'est le seul moment gratuit. Le réveiller
    # exprès reviendrait à payer une VM toutes les six heures pour une liste que
    # personne ne lit.
    #
    # Best-effort, jamais bloquant : le miroir est un bonus, le rater ne doit
    # pas priver l'utilisateur de ses nouveaux chapitres.
    try:
        container.core.extension_catalog_service().refresh()
    except Exception:  # noqa: BLE001
        logger.warning("Rafraîchissement du catalogue impossible", exc_info=True)

    total = 0
    for manga, binding in travail:
        logger.info(
            f"Checking updates for manga: {manga.title} (ID: {manga.external_id})"
        )
        try:
            if binding is not None:
                total += _rafraichir_par_liaison(manga, binding, activation)
            else:
                total += _rafraichir_ancien_schema(manga, suwayomi_adapter)
        except Exception:  # noqa: BLE001 - une œuvre en échec n'arrête pas la veille
            logger.error("Échec de la vérification pour %s", manga.title, exc_info=True)

    logger.info(f"Background updates check completed. Found {total} new chapters.")
    return f"Synced {total} new chapters."
