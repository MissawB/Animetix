"""Export et import de la bibliothèque manga d'un utilisateur.

À ne pas confondre avec `createBackup` de Suwayomi, que le TODO nommait : la
bibliothèque de Suwayomi est VIDE ici et le restera, cette application ne
l'alimente jamais — elle s'en sert comme proxy de sources. Ce qu'on sauvegarde,
c'est la bibliothèque de l'utilisateur dans la base de l'application.
"""

from adapters.persistence.suwayomi_adapter import SuwayomiUnavailableError
from django.db import transaction
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from ...containers import Container

FORMAT = "animetix-manga-library"
VERSION = 1

# Plafond défensif sur un fichier importé : au-delà, on refuse franchement
# (400) plutôt que de risquer un timeout au milieu d'un import monstrueux.
# Une bibliothèque légitime (des centaines d'œuvres, quelques dizaines de
# catégories) reste très largement sous ces seuils.
MAX_WORKS = 5000
MAX_CATEGORIES = 500


def _suwayomi_identities(suwayomi_ids):
    """Indirection volontaire : les tests la remplacent sans toucher au
    conteneur d'injection, qui est global au processus."""
    return Container.persistence.suwayomi_adapter().get_manga_identities(suwayomi_ids)


def _split_external_id(external_id):
    """`suwayomi:<sourceId>:<mangaId>` -> `(sourceId, mangaId)`, sinon
    `(None, None)`. Une œuvre venue d'ailleurs n'a pas d'identité portable ;
    elle reste exportable, mais ne se restaurera que sur cette instance."""
    parts = (external_id or "").split(":")
    if len(parts) != 3 or parts[0] != "suwayomi":
        return None, None
    try:
        return parts[1], int(parts[2])
    except (TypeError, ValueError):
        return None, None


def _as_str(value):
    """Rend `value` si c'est une chaîne, sinon `None`. Un fichier importé est
    une entrée utilisateur : un champ du mauvais type ne doit jamais finir en
    clé de dict non hachable (`TypeError`) ou dans une requête SQL malformée."""
    return value if isinstance(value, str) else None


def _as_list(value):
    """Rend `value` si c'est une liste, sinon une liste vide : un champ du
    mauvais type est traité comme absent, pas comme une erreur."""
    return value if isinstance(value, list) else []


def _to_float(value):
    """Convertit vers un float, ou `None` si impossible — jamais d'exception.
    Une valeur numérique illisible dans un fichier importé est traitée comme
    absente, pas comme une erreur fatale : c'est ce qui évite qu'un
    `"number": "abc"` ou un `"last_page_read": {}"` fasse planter la vue."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


def _to_int(value):
    """Comme `_to_float`, pour les compteurs entiers (pages lues, position)."""
    as_float = _to_float(value)
    return int(as_float) if as_float is not None else None


class LibraryExportView(APIView):
    """Rend la bibliothèque de l'utilisateur sous forme de fichier."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        from animetix.models import FavoriteManga, MangaCategory, MangaReadingProgress

        user = request.user

        favorites = {
            f.manga_id: f
            for f in FavoriteManga.objects.filter(
                user=user, manga__media_type="Manga"
            ).select_related("manga")
        }
        # Les catégories pointent vers le FAVORI, pas vers l'œuvre : une œuvre
        # n'est catégorisable que si elle est favorite.
        # `prefetch_related` : sans lui, `category.favorites` refait une requête
        # SQL PAR catégorie (N+1) — une seule requête suffit, groupée par la
        # relation M2M.
        categories = list(
            MangaCategory.objects.filter(user=user)
            .prefetch_related("favorites")
            .order_by("position", "name")
        )
        names_by_favorite = {}
        for category in categories:
            for favorite in category.favorites.all():
                names_by_favorite.setdefault(favorite.id, []).append(category.name)

        rows = (
            MangaReadingProgress.objects.filter(user=user)
            .select_related("chapter", "chapter__manga")
            .order_by("chapter__number")
        )
        chapters_by_manga = {}
        works_by_id = {}
        for row in rows:
            manga = row.chapter.manga
            works_by_id[manga.id] = manga
            chapters_by_manga.setdefault(manga.id, []).append(
                {
                    "number": row.chapter.number,
                    "last_page_read": row.last_page_read,
                    "is_read": row.is_read,
                    "is_bookmarked": row.is_bookmarked,
                }
            )
        for manga_id, favorite in favorites.items():
            works_by_id.setdefault(manga_id, favorite.manga)

        # Une seule requête vers Suwayomi, quel que soit le nombre d'œuvres.
        suwayomi_ids, source_ids = {}, {}
        for manga_id, manga in works_by_id.items():
            source_id, suwayomi_id = _split_external_id(manga.external_id)
            source_ids[manga_id] = source_id
            if suwayomi_id is not None:
                suwayomi_ids[manga_id] = suwayomi_id

        portable = True
        identities = {}
        try:
            identities = _suwayomi_identities(list(suwayomi_ids.values()))
        except SuwayomiUnavailableError:
            # Le fichier reste utilisable pour restaurer CETTE instance, ce qui
            # est le cas d'usage principal. Il s'annonce simplement non portable.
            portable = False

        works = []
        for manga_id, manga in works_by_id.items():
            identity = identities.get(suwayomi_ids.get(manga_id)) or {}
            if not identity.get("url"):
                portable = False
            favorite = favorites.get(manga_id)
            works.append(
                {
                    "external_id": manga.external_id,
                    "source_id": source_ids.get(manga_id),
                    "url": identity.get("url"),
                    "title": manga.title,
                    "favorite_status": favorite.status if favorite else None,
                    "last_read_chapter": (
                        favorite.last_read_chapter if favorite else 0.0
                    ),
                    "categories": (
                        names_by_favorite.get(favorite.id, []) if favorite else []
                    ),
                    "chapters": chapters_by_manga.get(manga_id, []),
                }
            )

        return Response(
            {
                "format": FORMAT,
                "version": VERSION,
                "exported_at": timezone.now().isoformat(),
                "portable": portable,
                "categories": [
                    {"name": c.name, "position": c.position} for c in categories
                ],
                "works": works,
            }
        )


class LibraryImportView(APIView):
    """Restaure une bibliothèque exportée.

    Fusionne et ne recule jamais : aucune suppression, et chaque valeur ne peut
    qu'avancer. C'est ce qui rend l'import rejouable sans dégât, et évite de
    devoir demander « remplacer ou fusionner ? ».

    L'entrée est un fichier fourni par l'utilisateur : rien n'est présumé sur
    sa forme au-delà de « c'est un objet ». Toute valeur du mauvais type est
    normalisée ou ignorée AVANT d'écrire quoi que ce soit ; ce qui reste
    inexploitable au niveau du fichier (racine, `works`, `categories`) rend
    400, jamais un 500 issu d'une exception non attrapée.
    """

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        from animetix.models import MediaItem

        payload = request.data if isinstance(request.data, dict) else {}
        if payload.get("format") != FORMAT:
            return self._reject(
                "unknown_format", "Ce fichier n'est pas un export Animetix."
            )
        version = payload.get("version")
        if (
            not isinstance(version, int)
            or isinstance(version, bool)  # bool est une sous-classe d'int
            or version > VERSION
        ):
            # Version supérieure à celle qu'on sait lire : on refuse franchement
            # plutôt que d'interpréter à moitié un format qu'on ne connaît pas.
            return self._reject(
                "unsupported_version", "Ce fichier vient d'une version plus récente."
            )

        works = payload.get("works")
        if works is None:
            works = []
        if not isinstance(works, list) or any(not isinstance(w, dict) for w in works):
            return self._reject(
                "invalid_payload", "La liste des œuvres du fichier est invalide."
            )
        if len(works) > MAX_WORKS:
            return self._reject(
                "too_many_works", f"Le fichier contient plus de {MAX_WORKS} œuvres."
            )

        categories_decl = payload.get("categories")
        if categories_decl is None:
            categories_decl = []
        if not isinstance(categories_decl, list) or any(
            not isinstance(c, dict) for c in categories_decl
        ):
            return self._reject(
                "invalid_payload", "La liste des catégories du fichier est invalide."
            )
        if len(categories_decl) > MAX_CATEGORIES:
            return self._reject(
                "too_many_categories",
                f"Le fichier contient plus de {MAX_CATEGORIES} catégories.",
            )

        user = request.user

        # Une seule requête Suwayomi pour tout le lot : on ne résout par identité
        # portable que ce que l'external_id local n'a pas déjà trouvé.
        external_ids = [
            eid for eid in (_as_str(w.get("external_id")) for w in works) if eid
        ]
        known = {
            m.external_id: m
            for m in MediaItem.objects.filter(
                external_id__in=external_ids, media_type="Manga"
            )
        }
        unresolved = [w for w in works if _as_str(w.get("external_id")) not in known]
        by_identity = {}
        if unresolved:
            local = MediaItem.objects.filter(
                media_type="Manga", external_id__startswith="suwayomi:"
            )
            # Groupé par id Suwayomi plutôt qu'écrasé : deux œuvres locales de
            # SOURCES différentes peuvent partager le même id numérique côté
            # Suwayomi (ids propres à chaque source), et la seconde ne doit
            # pas effacer silencieusement la première.
            local_by_id = {}
            for manga in local:
                source_id, suwayomi_id = _split_external_id(manga.external_id)
                if suwayomi_id is not None:
                    local_by_id.setdefault(suwayomi_id, []).append((source_id, manga))
            try:
                identities = _suwayomi_identities(list(local_by_id.keys()))
            except SuwayomiUnavailableError:
                identities = {}
            for suwayomi_id, entries in local_by_id.items():
                identity = identities.get(suwayomi_id) or {}
                if not identity.get("url"):
                    continue
                for source_id, manga in entries:
                    # Le sourceId rendu par Suwayomi doit correspondre à celui
                    # de l'external_id LOCAL : sans ce garde-fou, une instance
                    # Suwayomi réinstallée (mêmes ids, sources redistribuées)
                    # rattacherait la progression à la mauvaise œuvre — la
                    # règle n°2 de la conception, sur le chemin même censé la
                    # servir (la résolution portable).
                    if identity.get("sourceId") == source_id:
                        by_identity[(source_id, identity["url"])] = manga

        resolved, skipped = [], []
        for work in works:
            manga = known.get(_as_str(work.get("external_id"))) or by_identity.get(
                (_as_str(work.get("source_id")), _as_str(work.get("url")))
            )
            if manga is None:
                # Jamais de rattachement par titre : une progression posée sur la
                # mauvaise œuvre est pire que pas de restauration du tout.
                title = work.get("title")
                title = title if isinstance(title, str) and title else "?"
                skipped.append({"title": title, "reason": "unresolved"})
                continue
            resolved.append((work, manga))

        applied = 0
        with transaction.atomic():
            # Les catégories ne sont créées qu'une fois la résolution connue,
            # et seulement à partir des œuvres RÉSOLUES : sinon un fichier dont
            # aucune œuvre ne se résout laisserait des catégories vides,
            # jamais rattachées à rien.
            categories = (
                self._ensure_categories(
                    user, categories_decl, [w for w, _m in resolved]
                )
                if resolved
                else {}
            )
            for work, manga in resolved:
                self._apply_work(user, manga, work, categories)
                applied += 1

        return Response({"applied": applied, "skipped": skipped})

    def _reject(self, error, message):
        return Response(
            {"error": error, "message": message}, status=status.HTTP_400_BAD_REQUEST
        )

    def _ensure_categories(self, user, declared, works):
        """Crée les catégories manquantes, réutilise les existantes. Les noms
        cités par les œuvres comptent autant que la liste déclarée : un fichier
        peut référencer une catégorie que la liste a oubliée."""
        from animetix.models import MangaCategory

        max_len = MangaCategory._meta.get_field("name").max_length
        wanted = {}
        for entry in declared:
            name = entry.get("name")
            if not isinstance(name, str):
                continue
            name = name.strip()
            if not name or len(name) > max_len:
                # Nom vide ou trop long pour la colonne : ignoré plutôt que
                # de risquer un DataError (Postgres l'applique, sqlite non —
                # la suite de tests locale ne l'aurait jamais vu).
                continue
            wanted.setdefault(name, _to_int(entry.get("position")) or 0)
        for work in works:
            for name in _as_list(work.get("categories")):
                if not isinstance(name, str):
                    continue
                name = name.strip()
                if not name or len(name) > max_len:
                    continue
                wanted.setdefault(name, 0)

        existing = {
            c.name: c for c in MangaCategory.objects.filter(user=user, name__in=wanted)
        }
        missing = [name for name in wanted if name not in existing]
        if missing:
            # Une seule requête d'écriture pour tout le lot, plutôt qu'un
            # `create()` par catégorie manquante.
            MangaCategory.objects.bulk_create(
                MangaCategory(user=user, name=name, position=wanted[name])
                for name in missing
            )
            existing.update(
                {
                    c.name: c
                    for c in MangaCategory.objects.filter(user=user, name__in=missing)
                }
            )
        return existing

    def _apply_work(self, user, manga, work, categories):
        from animetix.models import FavoriteManga, MangaChapter, MangaReadingProgress

        status_value = work.get("favorite_status")
        if status_value:
            valid_statuses = {choice for choice, _label in FavoriteManga.STATUS_CHOICES}
            valid = isinstance(status_value, str) and status_value in valid_statuses
            # Un statut hors des choix connus est ignoré : le favori est quand
            # même créé, avec le défaut du modèle — rien n'empêche de restaurer
            # la progression et les catégories qui en dépendent pour autant.
            defaults = {"status": status_value} if valid else {}
            favorite, _ = FavoriteManga.objects.get_or_create(
                user=user, manga=manga, defaults=defaults
            )
            # `status` n'est PAS mis à jour sur un favori déjà existant, même
            # s'il diffère de celui du fichier : c'est voulu. Contrairement à
            # `last_read_chapter`, un statut n'est pas ordonné (aucune valeur
            # n'« avance » sur une autre) — l'écraser serait un recul possible
            # qu'on ne pourrait jamais détecter.
            # `last_read_chapter` ne recule pas non plus.
            highest = max(
                favorite.last_read_chapter,
                _to_float(work.get("last_read_chapter")) or 0.0,
            )
            if highest != favorite.last_read_chapter:
                favorite.last_read_chapter = highest
                favorite.save(update_fields=["last_read_chapter"])
            # Les catégories pointent vers le FAVORI : il doit exister d'abord.
            for name in _as_list(work.get("categories")):
                if not isinstance(name, str):
                    continue
                category = categories.get(name.strip())
                if category:
                    category.favorites.add(favorite)

        numbers = {}
        for entry in _as_list(work.get("chapters")):
            if not isinstance(entry, dict):
                continue
            number = _to_float(entry.get("number"))
            if number is None:
                # Numéro illisible : traité comme un chapitre absent, pas
                # comme une erreur — le reste du fichier continue de
                # s'appliquer. Conversion faite ICI, explicitement : la confier
                # à la requête SQL (qui coercerait `"1.0"` -> `1.0` toute
                # seule) laisserait la clé du dict Python en chaîne, et
                # `numbers[chapter.number]` lèverait un KeyError plus bas.
                continue
            numbers[number] = entry
        if not numbers:
            return
        for chapter in MangaChapter.objects.filter(
            manga=manga, number__in=numbers.keys()
        ):
            wanted = numbers[chapter.number]
            row, _ = MangaReadingProgress.objects.get_or_create(
                user=user, chapter=chapter
            )
            row.last_page_read = max(
                row.last_page_read, _to_int(wanted.get("last_page_read")) or 0
            )
            row.is_read = row.is_read or bool(wanted.get("is_read"))
            row.is_bookmarked = row.is_bookmarked or bool(wanted.get("is_bookmarked"))
            row.save(update_fields=["last_page_read", "is_read", "is_bookmarked"])
