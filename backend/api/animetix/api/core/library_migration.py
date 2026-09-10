"""Détection des œuvres orphelines et migration vers une autre source.

Une œuvre manga importée depuis Suwayomi porte son origine dans son
`external_id` (`suwayomi:<sourceId>:<mangaId>`). Si l'extension source est
désinstallée côté Suwayomi, l'œuvre reste en bibliothèque mais n'a plus rien
qui la serve : c'est une œuvre « orpheline ». Ce module ne fait QUE détecter
cet état — la migration proprement dite (Task 4) s'appuie sur
`_split_external_id`, réutilisée ici (et par `library_backup.py`, voir
`library_coercion.py` pour le contrat partagé).
"""

import logging

from adapters.persistence.suwayomi_adapter import (
    SuwayomiQueryFailed,
    SuwayomiUnavailableError,
)
from django.db import transaction
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from ...containers import Container
from .library_coercion import _split_external_id
from .library_progress import apply_chapter_progress

logger = logging.getLogger(__name__)


def _reject(error, message):
    """Réponse 400 uniforme pour la migration : `error` sert au branchement
    front, `message` est ce qui s'affiche."""
    return Response(
        {"error": error, "message": message}, status=status.HTTP_400_BAD_REQUEST
    )


def _sources():
    """Indirection remplacée par les tests : ne pas inliner l'appel à
    l'adaptateur, exactement comme `_suwayomi_identities` dans
    `library_backup.py` (le conteneur d'injection est global au processus).

    `get_sources_or_raise`, PAS `get_sources` : ce dernier avale
    `SuwayomiQueryFailed` en liste vide (contrat historique, pour ses autres
    appelants), ce qui ferait ici lire un Suwayomi joignable mais EN ERREUR
    (401, 502, schéma dérivé) comme « zéro source installée » — et donc toute
    la bibliothèque comme orpheline, sous un `status: "ok"` trompeur. C'est
    exactement la distinction que la Task 2 a construit `_query_or_raise`
    pour rendre possible.
    """
    return Container.persistence.suwayomi_adapter().get_sources_or_raise()


def source_progress(user, source):
    """La progression de l'œuvre d'origine, VERROUILLÉE en lecture.

    `select_for_update` et pas un simple `filter` : ces lignes sont réécrites
    par le lecteur à chaque page tournée. Lues sans verrou, une page tournée
    entre la lecture et l'écriture de la migration n'était pas emportée — la
    perte est récupérable par un retour B→A, mais silencieuse.

    Le verrou n'a d'effet qu'en **PostgreSQL** : le backend SQLite de Django
    déclare `has_select_for_update = False` et laisse tomber la directive sans
    rien dire. Les tests tournant sur SQLite, ils vérifient que la directive
    est bien ÉMISE (`query.select_for_update`), pas que la base l'honore —
    c'est le seul niveau observable ici, et le dire vaut mieux que de laisser
    croire à une garantie mesurée.

    À n'appeler que dans un `transaction.atomic()` : hors transaction,
    PostgreSQL refuse le verrou.
    """
    from animetix.models import MangaReadingProgress

    return (
        MangaReadingProgress.objects.filter(user=user, chapter__manga=source)
        .select_related("chapter")
        .select_for_update()
    )


def _probe(suwayomi_manga_id):
    """Indirection remplacée par les tests."""
    return Container.persistence.suwayomi_adapter().probe_manga_chapters(
        suwayomi_manga_id
    )


class LibraryOrphansView(APIView):
    """Les œuvres de la bibliothèque dont la source n'est plus installée."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        from animetix.models import FavoriteManga

        try:
            sources = _sources()
        except (SuwayomiUnavailableError, SuwayomiQueryFailed) as exc:
            # Serveur injoignable OU joignable mais EN ERREUR (401 après
            # rotation du mot de passe, 502/503 en cours de démarrage, schéma
            # dérivé sur les deux variantes de la requête) : dans les deux
            # cas, on N'A PAS vérifié quelles sources sont installées. Le
            # confondre avec « aucune source » ferait passer TOUTE la
            # bibliothèque pour orpheline — le mensonge le plus coûteux que
            # cette fonctionnalité puisse produire, puisqu'il pousserait à
            # migrer des œuvres qui vont parfaitement bien, et une migration
            # inutile disperse la progression sur une source non choisie.
            # « Impossible de vérifier » est un état de première classe,
            # distinct de « zéro orpheline ».
            logger.warning(
                "Détection des orphelines impossible (Suwayomi injoignable "
                f"ou en erreur), bibliothèque déclarée `unknown`: {exc}"
            )
            return Response({"status": "unknown", "orphans": []})

        if not sources:
            # Une requête qui RÉUSSIT en rendant zéro source ne lève RIEN —
            # elle échappe au `except` ci-dessus. Cet état est INDISCERNABLE
            # d'un Suwayomi qui vient de démarrer et dont les extensions ne
            # sont pas encore chargées : le lire comme « aucune source
            # installée » ferait ressortir CHAQUE favori Suwayomi comme
            # orphelin, sous un `status: "ok"` qui se prétend fiable — le
            # mensonge que cette vue existe pour empêcher, revenu par la
            # porte d'à côté. Et de toute façon la fonctionnalité n'a rien à
            # proposer dans cet état : le dialogue de migration n'aurait
            # aucune source à interroger.
            logger.warning(
                "Détection des orphelines impossible (Suwayomi ne rend "
                "aucune source), bibliothèque déclarée `unknown`"
            )
            return Response({"status": "unknown", "orphans": []})

        installed = {str(s.get("id")) for s in sources}

        orphans = []
        # Filtré et projeté en base : seules les œuvres Suwayomi peuvent être
        # orphelines (une œuvre `tmdb:*` n'a pas de source à quitter), et la
        # vue n'a besoin que de `external_id`/`title` — hydrater le
        # `MediaItem` complet (synopsis, métadonnées...) pour chaque favori
        # serait payé pour rien. `external_id` est indexé (`db_index=True`),
        # le filtre est donc bon marché.
        favorites = FavoriteManga.objects.filter(
            user=request.user, manga__external_id__startswith="suwayomi:"
        ).values("manga__external_id", "manga__title")
        for favorite in favorites:
            external_id = favorite["manga__external_id"]
            source_id, _manga_id = _split_external_id(external_id)
            if source_id is None or source_id in installed:
                # Le filtre SQL ne garantit QUE le préfixe `suwayomi:`, pas un
                # mangaId numérique : un id malformé (`suwayomi:999:abc`) fait
                # échouer le parsing STRICT de `_split_external_id`, qui rend
                # `(None, None)`. Écarté plutôt que listé : `_split_external_id`
                # est le MÊME contrat strict que consulte `LibraryMigrateView`
                # (voir `library_coercion.py`), donc une telle œuvre serait
                # STRUCTURELLEMENT immigrable — la lister enverrait
                # l'utilisateur chercher un candidat, importer une œuvre au
                # catalogue pour rien, puis échouer à `not_suwayomi` à chaque
                # tentative. Signaler une action qu'on ne peut pas mener au
                # bout est pire que le silence. Source encore installée ->
                # toujours servie.
                continue
            orphans.append(
                {
                    "external_id": external_id,
                    "title": favorite["manga__title"],
                    "source_id": source_id,
                }
            )
        return Response({"status": "ok", "orphans": orphans})


class MangaSourceHealthView(APIView):
    """Sonde UNE œuvre : sa source la sert-elle encore ?

    Coûteuse (elle force une récupération à la source), donc jamais en
    balayage : appelée seulement quand l'utilisateur ouvre une œuvre dont la
    liste de chapitres est vide — et bornée aux œuvres DE SA bibliothèque
    (voir plus bas) : rien d'autre ne justifie de forcer cet aller-retour.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        from animetix.models import FavoriteManga

        external_id = request.query_params.get("external_id")
        _source_id, manga_id = _split_external_id(external_id)
        if manga_id is None:
            return Response(
                {
                    "error": "not_suwayomi",
                    "message": "Cette œuvre n'a pas de source.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        # La sonde force un vrai aller-retour vers la source (son propre
        # docstring le dit : « jamais en balayage »). Sans ce garde, elle
        # serait ouverte à n'importe quel id Suwayomi arbitraire, y compris
        # hors bibliothèque — ce dépôt a déjà vu toute son API passer en 429
        # à cause d'une route sondée sans garde-fou. Le seul usage prévu est
        # la fiche d'une œuvre déjà favorite : c'est ce périmètre qu'on
        # impose ici, plutôt qu'un throttle générique.
        in_library = FavoriteManga.objects.filter(
            user=request.user, manga__external_id=external_id
        ).exists()
        if not in_library:
            return Response(
                {
                    "error": "not_in_library",
                    "message": "Cette œuvre n'est pas dans votre bibliothèque.",
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            return Response({"state": _probe(manga_id)})
        except (SuwayomiQueryFailed, SuwayomiUnavailableError) as exc:
            # Une requête en échec n'est PAS une œuvre vide. Les confondre
            # enverrait migrer une œuvre à cause d'un hoquet réseau — l'état
            # « je ne sais pas » doit rester distinct de « vide ».
            logger.warning(f"Sonde de {external_id} indéterminée: {exc}")
            return Response({"state": "unknown"})


class LibraryMigrateView(APIView):
    """Déplace une œuvre de la bibliothèque vers son équivalent sur une autre
    source, en emportant favori, catégories, trackers et progression.

    Ne CRÉE PAS la cible : le front appelle d'abord
    `explore/suwayomi/import/` (`SuwayomiImportView`), le chemin déjà
    emprunté quand on ouvre une œuvre depuis l'explorateur. Dupliquer ici la
    création du `MediaItem` maintiendrait deux chemins de création
    divergents pour la même chose.
    """

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        from animetix.models import (
            FavoriteManga,
            MangaTrackerLink,
            MediaItem,
        )

        payload = request.data if isinstance(request.data, dict) else {}
        source_ext = payload.get("from_external_id")
        target_ext = payload.get("to_external_id")

        if _split_external_id(source_ext) == (None, None) or _split_external_id(
            target_ext
        ) == (None, None):
            return _reject(
                "not_suwayomi", "Seules les œuvres d'une source peuvent être migrées."
            )
        if source_ext == target_ext:
            return _reject("same_work", "L'œuvre de destination est la même.")

        favorite = (
            FavoriteManga.objects.filter(
                user=request.user, manga__external_id=source_ext
            )
            .select_related("manga")
            .first()
        )
        if favorite is None:
            return _reject(
                "not_in_library", "Cette œuvre n'est pas dans votre bibliothèque."
            )

        target = MediaItem.objects.filter(
            external_id=target_ext, media_type="Manga"
        ).first()
        if target is None:
            return _reject(
                "target_missing", "L'œuvre de destination n'a pas encore été importée."
            )
        if not target.chapters.exists():
            # Sans chapitres locaux chez la cible, `apply_chapter_progress` ne
            # rattacherait RIEN : on déplacerait le favori en dispersant toute
            # la progression. Mieux vaut refuser franchement.
            return _reject(
                "target_without_chapters",
                "Les chapitres de l'œuvre de destination ne sont pas encore connus.",
            )

        source = favorite.manga

        with transaction.atomic():
            # Les valeurs VOULUES viennent de la progression existante de
            # l'œuvre d'origine : même forme que les entrées d'un fichier
            # d'import, donc le même moteur les applique.
            #
            # Lue DANS la transaction et sous verrou (voir `source_progress`) :
            # elle l'était auparavant en dehors, si bien qu'une page tournée
            # entre la lecture et l'écriture n'était pas emportée.
            numbers = {}
            for row in source_progress(request.user, source):
                numbers[row.chapter.number] = {
                    "last_page_read": row.last_page_read,
                    "is_read": row.is_read,
                    "is_bookmarked": row.is_bookmarked,
                }

            target_favorite, created = FavoriteManga.objects.get_or_create(
                user=request.user,
                manga=target,
                defaults={"status": favorite.status},
            )
            # Une œuvre migrée n'est pas une œuvre NOUVELLEMENT ajoutée : sans
            # cette reprise, `created_at` repartait à « maintenant » et un tri
            # « récemment ajouté » faisait remonter en tête une œuvre suivie
            # depuis des mois. La migration réussissait, la progression était
            # portée — seul l'ordre de la bibliothèque mentait.
            #
            # Écriture APRÈS création, et non un `defaults` : `created_at` est
            # en `auto_now_add`, donc Django écrase toute valeur fournie à
            # l'INSERT. Et seulement si l'on vient de créer : quand la cible
            # était déjà suivie, sa propre date d'ajout est la bonne.
            if created:
                target_favorite.created_at = favorite.created_at
                target_favorite.save(update_fields=["created_at"])
            # `last_read_chapter` ne recule jamais, même quand la cible était
            # déjà suivie et plus avancée.
            highest = max(target_favorite.last_read_chapter, favorite.last_read_chapter)
            if highest != target_favorite.last_read_chapter:
                target_favorite.last_read_chapter = highest
                target_favorite.save(update_fields=["last_read_chapter"])

            for category in favorite.categories.all():
                category.favorites.add(target_favorite)

            # Les liens de trackers désignent l'œuvre chez un tracker tiers,
            # pas chez la source : ils suivent. `update` plutôt que boucle —
            # `unique_together (user, manga, tracker)` interdit le doublon, donc
            # on ne déplace que ceux qui n'existent pas déjà côté cible.
            existing = set(
                MangaTrackerLink.objects.filter(
                    user=request.user, manga=target
                ).values_list("tracker", flat=True)
            )
            MangaTrackerLink.objects.filter(user=request.user, manga=source).exclude(
                tracker__in=existing
            ).update(manga=target)

            # Une SEULE requête de vérité : `matched` (le compte) et
            # `unmatched` (la liste) sont TOUS DEUX dérivés du même ensemble
            # rendu par `apply_chapter_progress`, jamais recalculés par une
            # seconde requête. Les `MangaChapter` sont créés PARESSEUSEMENT
            # (à l'ouverture de la liste des chapitres) : une requête
            # indépendante — même dans cette même transaction — pourrait voir
            # un chapitre apparu entre les deux lectures et prétendre à tort
            # qu'il a été rattaché, alors que le moteur n'a rien écrit pour
            # lui. Diverger de ce que le moteur a RÉELLEMENT appliqué est
            # exactement le mensonge que la règle « ce qui ne s'apparie pas
            # est listé » interdit.
            matched_numbers = apply_chapter_progress(request.user, target, numbers)
            matched = len(matched_numbers)
            unmatched = sorted(set(numbers) - matched_numbers)
            # L'ancien favori quitte la bibliothèque ; le MediaItem et ses
            # chapitres RESTENT (filet si la migration s'avère mauvaise).
            favorite.delete()

        return Response(
            {
                "matched": matched,
                "unmatched": unmatched,
                "target_external_id": target_ext,
            }
        )
