"""Export et import de la bibliothèque manga d'un utilisateur.

À ne pas confondre avec `createBackup` de Suwayomi, que le TODO nommait : la
bibliothèque de Suwayomi est VIDE ici et le restera, cette application ne
l'alimente jamais — elle s'en sert comme proxy de sources. Ce qu'on sauvegarde,
c'est la bibliothèque de l'utilisateur dans la base de l'application.
"""

import math

from adapters.persistence.suwayomi_adapter import SuwayomiUnavailableError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from ...containers import Container

FORMAT = "animetix-manga-library"
VERSION = 1

# Plafonds défensifs sur un fichier importé. Le corps est déjà entièrement
# désérialisé quand `post()` s'exécute (DRF a fait ce travail avant d'y entrer) :
# ces plafonds ne protègent PAS la mémoire — c'est le rôle de
# `DATA_UPLOAD_MAX_MEMORY_SIZE`, en amont. Ils bornent l'AMPLIFICATION en base
# (nombre de requêtes SQL, durée de la transaction d'écriture) pour qu'un
# fichier légitime mais énorme échoue en 400 plutôt qu'en timeout au milieu
# d'une transaction ouverte depuis des minutes.
MAX_WORKS = 5000
MAX_CATEGORIES = 500
MAX_CHAPTERS = 200_000

# Borne d'un IntegerField sur Postgres (32 bits signé). sqlite, utilisé en
# test, n'a pas cette contrainte et ne verrait jamais le dépassement.
_MAX_INT32 = 2_147_483_647

# Borne de bon sens sur un numéro de chapitre : très largement au-delà de
# n'importe quelle œuvre réelle (les séries les plus longues plafonnent à
# quelques milliers), pour laisser toute marge légitime tout en excluant un
# `1e300` qui, une fois écrit via `max()`, y resterait pour toujours.
_MAX_CHAPTER_NUMBER = 100_000.0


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


def _as_bool(value):
    """Rend `True` UNIQUEMENT si `value` est littéralement le booléen `True` ;
    tout le reste (`"false"`, `"no"`, `"0"`, `1`, `None`...) est traité comme
    `False` plutôt que comme un signal ambigu. `bool("false")` vaut `True` en
    Python — sans ce garde, un fichier bricolé à la main marquerait un
    chapitre lu, et le `or` de « ne recule jamais » rendrait ce mensonge
    définitif. Même famille que le hors-bornes de `_to_int` (P1) : une valeur
    douteuse est absente, jamais fabriquée."""
    return value is True


def _to_float(value):
    """Convertit vers un float FINI, ou `None` si impossible — jamais
    d'exception. Une valeur numérique illisible dans un fichier importé est
    traitée comme absente, pas comme une erreur fatale : c'est ce qui évite
    qu'un `"number": "abc"` ou un `"last_page_read": {}"` fasse planter la vue.

    JSON n'a pas de borne d'entier : `float(10**400)` lève `OverflowError`, et
    `float("1e400")` rend `inf` SANS lever (c'est `int(inf)` en aval qui
    planterait) — les deux sont couverts ici, pas seulement le cas `ValueError`
    d'une chaîne non numérique.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        try:
            result = float(value)
        except OverflowError:
            return None
        return result if math.isfinite(result) else None
    if isinstance(value, str):
        try:
            result = float(value)
        except ValueError:
            return None
        return result if math.isfinite(result) else None
    return None


def _to_int(value):
    """Comme `_to_float`, pour les compteurs entiers (pages lues, position).

    Hors de l'intervalle d'un `IntegerField` Postgres, la valeur est rendue
    ABSENTE (`None`), jamais fabriquée par troncature : la règle centrale de
    l'import est que rien ne recule (`max()` sur `last_page_read`), donc une
    valeur bidon tronquée à la borne (un octet corrompu qui donne
    `3_000_000_000`) s'y écrirait une bonne fois pour toutes — réimporter
    ensuite un fichier correct ne pourrait plus jamais corriger la valeur
    inventée. Illisible et hors bornes sont donc traités pareil : une
    progression absente, pas une progression fausse.

    Le plancher à 0 sert aussi `MangaCategory.position`, qui est un
    `IntegerField` et non un `PositiveIntegerField` : l'app n'écrit
    aujourd'hui aucune position négative (`enumerate`, `max_position + 1`),
    donc ce n'est pas un bug actuel — mais si l'ordonnancement adopte un jour
    des positions négatives (« épingler en tête »), l'import les ignorerait
    silencieusement plutôt que de les recaler à 0.
    """
    as_float = _to_float(value)
    if as_float is None:
        return None
    as_int = int(as_float)
    return as_int if 0 <= as_int <= _MAX_INT32 else None


def _to_chapter_number(value):
    """Comme `_to_int`, mais pour `last_read_chapter` : hors bornes = absent,
    jamais fabriqué. `_to_float` seule n'exclut que le non-fini — un
    `"last_read_chapter": 1e300` la traverserait, s'écrirait via `max()` (qui
    ne recule jamais), et resterait planté là pour toujours. Même
    raisonnement que `_to_int` (P1), qui s'applique mot pour mot ici : un
    `FloatField` n'est pas borné par Postgres comme un `IntegerField`, mais
    « ne recule jamais » rend la fabrication tout aussi irréversible."""
    as_float = _to_float(value)
    if as_float is None:
        return None
    return as_float if 0 <= as_float <= _MAX_CHAPTER_NUMBER else None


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
            url = identity.get("url")
            local_source_id = source_ids.get(manga_id)
            if url and str(identity.get("sourceId")) != local_source_id:
                # Le sourceId rendu par Suwayomi ne correspond pas à celui de
                # l'external_id LOCAL : une instance réindexée peut associer
                # la même url à une AUTRE œuvre que celle qu'on exporte (voir
                # 1841/1861 dans la conception : même url MangaDex, sourceId
                # différent — EN vs FR). Sans ce garde-fou, symétrique de
                # celui de l'import, le fichier mentirait sur une autre
                # instance. L'œuvre reste restaurable par `external_id` SUR
                # CETTE instance ; elle cesse seulement de prétendre être
                # portable.
                url = None
            if not url:
                portable = False
            favorite = favorites.get(manga_id)
            works.append(
                {
                    "external_id": manga.external_id,
                    "source_id": local_source_id,
                    "url": url,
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

    Règle de lecture du fichier : ce qui casse au niveau de la STRUCTURE
    (« works » ou « categories » qui n'est pas une liste d'objets — je ne
    peux même pas dire ce que c'est) rend 400. Ce qui casse au niveau d'une
    VALEUR-FEUILLE dans une œuvre par ailleurs bien formée (un `external_id`
    qui est un entier, un `number` illisible...) est traité comme absent et
    l'œuvre est simplement listée dans `skipped` — jamais silencieusement
    perdue : `{"external_id": 42}` rend `external_id=None`, ne résout nulle
    part, et finit dans `skipped` avec `title: "?"`.

    `skipped` et `partial` répondent à deux questions différentes. `skipped`
    veut dire « rien n'a été restauré pour cette œuvre » (non résolue).
    `partial` veut dire « l'œuvre EST rattachée (favori, catégories), mais
    une partie de sa progression ne l'est pas » — le cas d'une œuvre dont le
    `MediaItem` existe localement (retrouvée sur une autre instance) mais
    dont les `MangaChapter` n'ont pas encore été créés : ils le sont
    PARESSEUSEMENT, à l'ouverture de la liste des chapitres, jamais par un
    job de fond. Mettre une telle œuvre dans `skipped` mentirait (le favori
    EST restauré) ; ne rien dire du tout mentirait aussi (le rapport
    annoncerait « restaurée » alors qu'une progression entière a disparu).
    Réparable par l'utilisateur : ouvrir la liste des chapitres crée les
    lignes manquantes, un second import applique alors ce qui manquait —
    l'import est rejouable par construction.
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
        if isinstance(version, bool) or not isinstance(version, int):
            # Distinct de `unsupported_version` ci-dessous : une version
            # absente ou du mauvais type n'est pas « trop récente », elle est
            # illisible — dire l'inverse serait faux, et cette fonctionnalité
            # repose entièrement sur le fait de dire la vérité à l'utilisateur.
            return self._reject(
                "invalid_payload", "Le fichier ne précise pas de version valide."
            )
        if version > VERSION:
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
        # Le plafond sur `categories_decl` seul ne suffit pas : les œuvres
        # résolues peuvent en citer bien d'autres (voir plus bas, une fois la
        # fusion faite) — c'est CE total-là qui est réellement borné.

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
        # Seules les sources CITÉES par les œuvres non résolues sont
        # candidates au rattachement `(sourceId, url)` : énumérer tout le
        # catalogue `suwayomi:*` local enverrait des milliers d'ids sans
        # rapport dans la requête GraphQL (client à 15 s), pour un fichier
        # qui n'en cite peut-être qu'une. Et sans le moindre `source_id`
        # exploitable, aucun couple portable n'existe — Suwayomi n'est même
        # pas contacté. Borné par construction : au plus MAX_WORKS sources
        # distinctes, en pratique une poignée.
        cited_sources = {
            sid for sid in (_as_str(w.get("source_id")) for w in unresolved) if sid
        }
        by_identity = {}
        if cited_sources:
            from_cited_sources = Q()
            for source_id in cited_sources:
                from_cited_sources |= Q(
                    external_id__startswith=f"suwayomi:{source_id}:"
                )
            local = MediaItem.objects.filter(media_type="Manga").filter(
                from_cited_sources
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
                identity_source_id = identity.get("sourceId")
                for source_id, manga in entries:
                    # Le sourceId rendu par Suwayomi doit correspondre à celui
                    # de l'external_id LOCAL : sans ce garde-fou, une instance
                    # Suwayomi réinstallée (mêmes ids, sources redistribuées)
                    # rattacherait la progression à la mauvaise œuvre — la
                    # règle n°2 de la conception, sur le chemin même censé la
                    # servir (la résolution portable).
                    # `str(...)` des deux côtés : `source_id` (local) est
                    # toujours une chaîne, mais le GraphQL de Suwayomi peut
                    # rendre `sourceId` en nombre selon la version — une
                    # comparaison `int == str` serait TOUJOURS fausse, et la
                    # résolution portable mourrait en silence (suite verte).
                    if identity_source_id is not None and (
                        str(identity_source_id) == source_id
                    ):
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

        resolved_works = [w for w, _m in resolved]

        # Les catégories ne sont considérées qu'une fois la résolution connue,
        # et seulement à partir des œuvres RÉSOLUES : sinon un fichier dont
        # aucune œuvre ne se résout laisserait des catégories vides, jamais
        # rattachées à rien.
        wanted_categories = (
            self._collect_wanted_categories(categories_decl, resolved_works)
            if resolved
            else {}
        )
        # Plafonné APRÈS fusion (déclarées + citées par les œuvres résolues) :
        # `categories_decl` seul peut être petit pendant que les œuvres, elles,
        # en citent des dizaines chacune — c'est le total qui doit tenir sous
        # le plafond, pas seulement la liste déclarée en tête de fichier.
        if len(wanted_categories) > MAX_CATEGORIES:
            return self._reject(
                "too_many_categories",
                f"Le fichier contient plus de {MAX_CATEGORIES} catégories.",
            )
        total_chapters = sum(len(_as_list(w.get("chapters"))) for w in resolved_works)
        if total_chapters > MAX_CHAPTERS:
            return self._reject(
                "too_many_chapters",
                f"Le fichier contient plus de {MAX_CHAPTERS} chapitres.",
            )

        applied = 0
        partial = []
        with transaction.atomic():
            categories = (
                self._ensure_categories(user, wanted_categories)
                if wanted_categories
                else {}
            )
            # Attaches de catégories groupées PAR CATÉGORIE plutôt qu'un
            # `add()` par (œuvre, catégorie) : jusqu'à
            # MAX_WORKS × MAX_CATEGORIES paires possibles sans ce
            # regroupement. `_apply_work` ne fait plus l'attache elle-même ;
            # elle rend le favori pour qu'on la fasse une seule fois ici, en
            # fin de boucle, un seul `add(*favorites)` par catégorie.
            category_favorites = {}
            for work, manga in resolved:
                favorite, wrote_anything, requested, matched = self._apply_work(
                    user, manga, work, categories
                )
                if favorite is not None:
                    for name in _as_list(work.get("categories")):
                        if not isinstance(name, str):
                            continue
                        category = categories.get(name.strip())
                        if category:
                            category_favorites.setdefault(category, []).append(favorite)
                # `applied` ne compte que les œuvres où quelque chose a
                # réellement été traité (favori et/ou au moins un chapitre
                # matché) : une œuvre résolue mais sans `favorite_status` ET
                # sans aucun chapitre local ne doit pas se prétendre
                # restaurée.
                if wrote_anything:
                    applied += 1
                missing = requested - matched
                if missing > 0:
                    # Les lignes `MangaChapter` sont créées PARESSEUSEMENT
                    # (à l'ouverture de la liste des chapitres d'une œuvre) :
                    # une œuvre juste retrouvée sur une autre instance peut
                    # avoir son `MediaItem` sans un seul chapitre local. Sans
                    # cette liste, sa progression entière disparaîtrait en
                    # silence pendant que le rapport annoncerait « restaurée ».
                    # Distinct de `skipped` : ici l'œuvre EST rattachée (favori,
                    # catégories), seule une partie de sa progression ne l'est
                    # pas — dire « ignorée » serait aussi faux que de ne rien
                    # dire. Réparable : ouvrir la liste des chapitres de
                    # l'œuvre crée les lignes manquantes, un second import
                    # applique alors la progression restante.
                    title = work.get("title")
                    title = title if isinstance(title, str) and title else "?"
                    partial.append({"title": title, "missing_chapters": missing})
            for category, favorites in category_favorites.items():
                category.favorites.add(*favorites)

        return Response({"applied": applied, "skipped": skipped, "partial": partial})

    def _reject(self, error, message):
        return Response(
            {"error": error, "message": message}, status=status.HTTP_400_BAD_REQUEST
        )

    def _collect_wanted_categories(self, declared, works):
        """Fusionne les catégories déclarées et celles citées par les œuvres
        RÉSOLUES, filtre les noms invalides (vide, trop long). Séparé de
        l'écriture pour pouvoir plafonner le total AVANT d'ouvrir la
        transaction — le plafond sur la liste déclarée seule ne suffirait pas,
        les œuvres pouvant en citer bien d'autres."""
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
        return wanted

    def _ensure_categories(self, user, wanted):
        """Crée les catégories manquantes, réutilise les existantes.

        Comparaison par nom NETTOYÉ des deux côtés : `wanted` est déjà
        strippé par `_collect_wanted_categories`, mais une catégorie
        existante enregistrée avec des espaces superflus par un AUTRE chemin
        que cet import (l'API de catégories, par exemple) ne matcherait
        jamais un `filter(name__in=wanted)` qui ne cherche que la version
        nettoyée — elle serait recréée en double plutôt que réutilisée. Toutes
        les catégories de l'utilisateur sont donc lues (l'ensemble reste
        petit), et comparées ici plutôt qu'en SQL.

        Deux catégories ne différant que par des espaces (` À lire ` vs
        `À lire`) partagent la même clé nettoyée : le choix doit être
        DÉTERMINISTE, pas « dernière ligne du queryset » (ordre non
        spécifié). Le nom exact gagne toujours ; sans candidate exacte, la
        plus ancienne. Ni perte ni doublon dans les deux cas — seulement un
        rattachement stable d'un import à l'autre.
        """
        from animetix.models import MangaCategory

        existing = {}
        for category in MangaCategory.objects.filter(user=user).order_by("id"):
            key = category.name.strip()
            holder = existing.get(key)
            if holder is None or (holder.name != key and category.name == key):
                existing[key] = category
        missing = [name for name in wanted if name not in existing]
        if missing:
            # Une seule requête d'écriture pour tout le lot, plutôt qu'un
            # `create()` par catégorie manquante. `ignore_conflicts=True` :
            # `unique_together` porte sur (user, name), et ce lot est calculé
            # après une lecture — la même course que celle fermée pour la
            # progression (`bulk_create` de `_apply_chapter_progress`) : une
            # catégorie créée par ailleurs entre la lecture et l'écriture
            # ferait sinon échouer toute la transaction (500) plutôt que de
            # simplement laisser gagner la version concurrente.
            MangaCategory.objects.bulk_create(
                (
                    MangaCategory(user=user, name=name, position=wanted[name])
                    for name in missing
                ),
                ignore_conflicts=True,
            )
            existing.update(
                {
                    c.name.strip(): c
                    for c in MangaCategory.objects.filter(user=user, name__in=missing)
                }
            )
        return existing

    def _apply_work(self, user, manga, work, categories):
        """Applique le statut favori / `last_read_chapter` / la progression
        des chapitres d'une œuvre. Rend `(favorite, wrote_anything, requested,
        matched)` :
        - `favorite` : le `FavoriteManga` (ou `None` si l'œuvre n'en réclame
          pas) — l'attache aux catégories se fait une seule fois pour tout le
          lot, groupée PAR CATÉGORIE, dans `post()`, pas ici.
        - `wrote_anything` : faux seulement quand rien n'était à faire pour
          cette œuvre (ni `favorite_status`, ni un seul chapitre matché) — ce
          qui distingue une œuvre réellement traitée d'une œuvre résolue mais
          pour laquelle il ne s'est rien passé.
        - `requested`/`matched` : nombre de chapitres demandés par le fichier
          et nombre qui ont trouvé un `MangaChapter` local — la différence
          alimente `partial` dans `post()`.
        """
        from animetix.models import FavoriteManga

        favorite = None
        wrote_anything = False
        status_value = work.get("favorite_status")
        if status_value:
            wrote_anything = True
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
            # `last_read_chapter` ne recule pas non plus. `_to_chapter_number`
            # (pas `_to_float` seule) : hors bornes = absent, pas fabriqué —
            # sinon un `1e300` s'écrirait via ce `max()` et y resterait pour
            # toujours (même raisonnement que `_to_int` pour `last_page_read`).
            highest = max(
                favorite.last_read_chapter,
                _to_chapter_number(work.get("last_read_chapter")) or 0.0,
            )
            if highest != favorite.last_read_chapter:
                favorite.last_read_chapter = highest
                favorite.save(update_fields=["last_read_chapter"])

        numbers = {}
        for entry in _as_list(work.get("chapters")):
            if not isinstance(entry, dict):
                continue
            number = _to_float(entry.get("number"))
            if number is None:
                # Numéro illisible ("abc", un dict, une liste...) : la
                # branche `ValueError`/type de `_to_float` rend `None`, et le
                # chapitre est traité comme absent, pas comme une erreur — le
                # reste du fichier continue de s'appliquer. Conversion faite
                # ICI, explicitement : la confier à la requête SQL (qui
                # coercerait `"1.0"` -> `1.0` toute seule) laisserait la clé du
                # dict Python en chaîne, et `numbers[chapter.number]`
                # lèverait un KeyError plus bas.
                #
                # Ce `continue` est en pratique redondant avec le
                # comportement SQL : même sans lui, une clé `None` produirait
                # `number IN (NULL, ...)`, qui ne matche jamais aucun
                # chapitre (`NULL` n'est jamais égal à rien, pas même à
                # `NULL`) — vérifié par mutation. Gardé explicite quand même :
                # plus lisible qu'un invariant SQL implicite, et ne coûte rien.
                continue
            numbers[number] = entry

        requested = len(numbers)
        matched = self._apply_chapter_progress(user, manga, numbers) if numbers else 0
        if matched:
            wrote_anything = True

        return favorite, wrote_anything, requested, matched

    def _apply_chapter_progress(self, user, manga, numbers):
        """Groupé PAR ŒUVRE : deux lectures (les chapitres, les progressions
        existantes) puis un `bulk_create`/`bulk_update` pour ce qui manque ou
        a changé — au lieu d'un aller-retour par chapitre. Les règles ne
        changent pas d'un iota : `max()` sur `last_page_read`,
        `is_read`/`is_bookmarked` seulement faux -> vrai, aucune ligne
        supprimée, aucun champ non mentionné réécrit, et seules les lignes
        RÉELLEMENT modifiées sont touchées. Rend le nombre de chapitres
        DEMANDÉS qui ont trouvé un `MangaChapter` local — `post()` en déduit
        ce qui n'a pas matché pour `partial`."""
        from animetix.models import MangaChapter, MangaReadingProgress

        chapters = list(
            MangaChapter.objects.filter(manga=manga, number__in=numbers.keys())
        )
        if not chapters:
            # Les `MangaChapter` sont créés PARESSEUSEMENT (à l'ouverture de
            # la liste des chapitres) : une œuvre tout juste retrouvée sur
            # une autre instance peut n'en avoir aucun. `post()` reporte ce
            # cas dans `partial`, pas dans `skipped` — l'œuvre elle-même
            # (favori, catégories) est bien rattachée.
            return 0
        # `select_for_update()` : verrouille les lignes existantes pour la
        # durée de la transaction. Sans lui, le `max()` plus bas se calcule en
        # Python sur une lecture non verrouillée ; une écriture concurrente
        # (le lecteur qui tourne une page dans un autre onglet PENDANT
        # l'import) entre ce SELECT et le `bulk_update` serait écrasée — un
        # recul, exactement ce que la règle centrale interdit. Les lignes
        # seront verrouillées par l'UPDATE de toute façon : ceci prend
        # simplement le verrou plus tôt, dans la même transaction. Sans effet
        # sur sqlite (tests) : `has_select_for_update` y est `False`, la
        # clause est silencieusement omise plutôt que de lever — la garantie
        # ne vaut que pour Postgres (prod), seule base réellement concurrente.
        existing = {
            row.chapter_id: row
            for row in MangaReadingProgress.objects.filter(
                user=user, chapter__in=chapters
            ).select_for_update()
        }

        to_create, to_update = [], []
        for chapter in chapters:
            wanted = numbers[chapter.number]
            wanted_page = _to_int(wanted.get("last_page_read")) or 0
            wanted_read = _as_bool(wanted.get("is_read"))
            wanted_bookmarked = _as_bool(wanted.get("is_bookmarked"))
            row = existing.get(chapter.id)
            if row is None:
                to_create.append(
                    MangaReadingProgress(
                        user=user,
                        chapter=chapter,
                        last_page_read=wanted_page,
                        is_read=wanted_read,
                        is_bookmarked=wanted_bookmarked,
                    )
                )
                continue
            new_page = max(row.last_page_read, wanted_page)
            new_read = row.is_read or wanted_read
            new_bookmarked = row.is_bookmarked or wanted_bookmarked
            if (new_page, new_read, new_bookmarked) == (
                row.last_page_read,
                row.is_read,
                row.is_bookmarked,
            ):
                continue
            row.last_page_read = new_page
            row.is_read = new_read
            row.is_bookmarked = new_bookmarked
            to_update.append(row)

        if to_create:
            # `ignore_conflicts=True` : `get_or_create` (avant cette réécriture
            # en bulk) attrapait l'`IntegrityError` d'une ligne (user,
            # chapitre) apparue entre la lecture et l'écriture, et rejouait la
            # lecture. `bulk_create` nu ne le fait pas : sans ce paramètre, la
            # même course ferait échouer l'`IntegrityError` jusqu'en haut,
            # annulant toute la transaction (500) au lieu de fusionner. Avec
            # lui, la ligne concurrente gagne — exactement la sémantique de
            # fusion voulue, pas une perte.
            MangaReadingProgress.objects.bulk_create(to_create, ignore_conflicts=True)
        if to_update:
            # `bulk_update` ne déclenche pas `auto_now` sur `updated_at`,
            # exactement comme le `save(update_fields=[...])` qu'il remplace
            # (qui excluait déjà `updated_at` de la liste) : comportement
            # inchangé, pas une régression de ce round.
            MangaReadingProgress.objects.bulk_update(
                to_update, ["last_page_read", "is_read", "is_bookmarked"]
            )
        return len(chapters)
