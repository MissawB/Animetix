import logging
from typing import Any, Dict, List, Optional

import httpx
from core.config import settings
from core.ports.suwayomi_port import SuwayomiPort

logger = logging.getLogger("animetix.suwayomi")


_FILTER_TYPES = {
    "HeaderFilter": "header",
    "SeparatorFilter": "separator",
    "TextFilter": "text",
    "CheckBoxFilter": "checkbox",
    "TriStateFilter": "tristate",
    "SelectFilter": "select",
    "SortFilter": "sort",
    "GroupFilter": "group",
}


def _normalise_filters(
    nodes: List[Dict[str, Any]], nested: bool = False
) -> List[Dict[str, Any]]:
    """Aplati l'union GraphQL en JSON discriminé.

    `position` est l'INDEX dans la liste : c'est ce que `FilterChangeInput`
    attend. Un type inconnu garde donc sa place plutôt que d'être écarté —
    l'écarter décalerait toutes les positions suivantes.
    """
    out: List[Dict[str, Any]] = []
    for position, node in enumerate(nodes):
        # `or ""` : un `__typename` absent vaut déjà « inconnu » côté table de
        # correspondance, mais `None` n'est pas une clé valide pour son `.get`.
        kind = _FILTER_TYPES.get(node.get("__typename") or "", "unsupported")
        entry: Dict[str, Any] = {
            "type": kind,
            "position": position,
            "name": node.get("name") or "",
        }
        if kind == "text":
            entry["default"] = node.get("textDefault") or ""
        elif kind == "checkbox":
            entry["default"] = bool(node.get("boolDefault"))
        elif kind == "tristate":
            entry["default"] = node.get("triDefault") or "IGNORE"
        elif kind == "select":
            entry["values"] = node.get("values") or []
            entry["default"] = node.get("selectDefault") or 0
        elif kind == "sort":
            entry["values"] = node.get("values") or []
            raw_default = node.get("sortDefault") or {}
            entry["default"] = {
                "index": raw_default.get("index") or 0,
                "ascending": bool(raw_default.get("ascending")),
            }
        elif kind == "group":
            # Les groupes imbriqués (groupe dans groupe) ne sont pas interrogés
            # par la requête GraphQL : il n'y a pas de fragment `... on GroupFilter`
            # au niveau imbriqué. Un groupe imbriqué reste typé "group" mais avec
            # `filters: []` forcé (ses enfants ne sont pas récupérés).
            entry["filters"] = (
                []
                if nested
                else _normalise_filters(node.get("filters") or [], nested=True)
            )
        out.append(entry)
    return out


class SuwayomiUnavailableError(Exception):
    """Le serveur Suwayomi/Tachidesk est injoignable (non démarré ou mauvaise URL).

    Distinct d'une réponse vide (serveur joignable, sans sources/extensions) : les
    vues peuvent ainsi renvoyer un 503 explicite au lieu d'une liste vide muette.
    """


class SuwayomiQueryFailed(Exception):
    """La requête n'a pas abouti — distinct d'un résultat vide.

    `_query` rend `{}` dans les deux cas, ce qui convient à ses appelants
    (best-effort) mais interdit à la détection de faire la différence entre
    « cette œuvre n'a plus de chapitres » et « la requête a échoué ».
    """


class SuwayomiAdapter(SuwayomiPort):

    def __init__(self):
        self.url = f"{settings.SUWAYOMI_URL.rstrip('/')}/api/graphql"
        self.headers = {"Content-Type": "application/json"}
        if settings.SUWAYOMI_PASSWORD:
            self.headers["Authorization"] = f"Bearer {settings.SUWAYOMI_PASSWORD}"

    def _query_or_raise(
        self, query: str, variables: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Comme `_query`, mais lève au lieu de rendre `{}`. Le corps est
        celui de `_query` ; seules les deux sorties d'échec changent."""
        try:
            with httpx.Client(timeout=15.0) as client:
                res = client.post(
                    self.url,
                    json={"query": query, "variables": variables or {}},
                    headers=self.headers,
                )
                res.raise_for_status()
                data = res.json()
                if "errors" in data:
                    logger.error(f"GraphQL Errors: {data['errors']}")
                    raise SuwayomiQueryFailed(str(data["errors"]))
                return data.get("data", {})
        except httpx.RequestError as e:
            # Erreur de transport (connexion refusée / timeout) : le serveur
            # Suwayomi n'est pas joignable (non démarré ou mauvaise URL).
            logger.warning(f"Suwayomi unreachable at {self.url}: {e}")
            raise SuwayomiUnavailableError(str(e)) from e
        except SuwayomiQueryFailed:
            raise
        except Exception as e:
            logger.error(f"Failed to query Suwayomi at {self.url}: {e}")
            raise SuwayomiQueryFailed(str(e)) from e

    def _query(
        self, query: str, variables: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Contrat inchangé : `{}` sur tout échec sauf serveur injoignable."""
        try:
            return self._query_or_raise(query, variables)
        except SuwayomiQueryFailed:
            return {}

    def probe_manga_chapters(self, suwayomi_manga_id: str) -> str:
        """`"alive"` si la source rend au moins un chapitre, `"empty"` si elle
        répond mais ne rend rien.

        Passe par la MUTATION `fetchChapters` et non par `manga(id){chapters}` :
        cette dernière lit le cache de Suwayomi, qui rendrait des chapitres même
        pour une source morte depuis des mois — on déclarerait vivante une
        source qu'on ne peut plus joindre. Coût assumé : un vrai aller-retour
        vers la source, d'où une sonde à la demande et jamais en balayage."""
        mut = """
        mutation FetchChapters($id: Int!) {
          fetchChapters(input: { mangaId: $id }) {
            chapters { id }
          }
        }
        """
        data = self._query_or_raise(mut, {"id": int(suwayomi_manga_id)})
        chapters = (data.get("fetchChapters") or {}).get("chapters") or []
        return "alive" if chapters else "empty"

    @staticmethod
    def _sources_query(with_extension: bool) -> str:
        extension = "extension { pkgName }" if with_extension else ""
        return f"""
        query {{
          sources {{
            nodes {{
              id
              name
              lang
              {extension}
            }}
          }}
        }}
        """

    def get_sources(self) -> List[Dict[str, Any]]:
        """Contrat inchangé : liste vide sur tout échec de REQUÊTE (jamais
        d'exception pour ça), `SuwayomiUnavailableError` propagée telle
        quelle sur panne de transport — c'était déjà le comportement avant
        l'extraction de `get_sources_or_raise` ci-dessous, `_query` ne
        rattrapant jamais cette dernière."""
        try:
            return self.get_sources_or_raise()
        except SuwayomiQueryFailed:
            return []

    def get_sources_or_raise(self) -> List[Dict[str, Any]]:
        """Comme `get_sources`, mais laisse `SuwayomiQueryFailed` sortir au
        lieu de la confondre avec « aucune source installée ».

        Nécessaire à la détection d'œuvres orphelines : un Suwayomi joignable
        mais EN ERREUR (mot de passe tourné -> 401 sur chaque requête, 502/503
        pendant un démarrage, dérive de schéma sur les DEUX variantes de la
        requête ci-dessous) ne doit jamais se lire comme « zéro source
        installée » — ce serait annoncer toute la bibliothèque orpheline.

        Le repli sans `extension` (schéma dérivé, cf. commentaire plus bas)
        est conservé À L'IDENTIQUE : cette variante ne change QUE le
        traitement d'un échec qui persiste au second essai, pas la tolérance
        au premier.
        """
        try:
            data = self._query_or_raise(self._sources_query(with_extension=True))
        except SuwayomiQueryFailed:
            # Le schéma Suwayomi a déjà dérivé sous nos pieds une fois (cf.
            # `get_pages`). Si `SourceType` n'expose pas `extension`, la
            # requête ENTIÈRE est invalide et cet appel lève : on ne sait pas
            # encore si c'est ce cas précis ou une panne réelle, donc on
            # rejoue sans le champ enrichi. Si CE second essai échoue aussi,
            # ce n'est plus une question de schéma — l'exception sort.
            data = self._query_or_raise(self._sources_query(with_extension=False))
        else:
            if not data.get("sources"):
                logger.warning(
                    "Suwayomi: `extension` absent du schéma des sources, "
                    "repli sur la requête sans regroupement d'extension"
                )
                data = self._query_or_raise(self._sources_query(with_extension=False))
        nodes = data.get("sources", {}).get("nodes", [])
        # `pkg` est aplati ici plutôt que rendu imbriqué : c'est l'identité
        # d'extension dont le client a besoin pour regrouper les 61 variantes de
        # langue d'une même extension, et le contrat de cette route est plat.
        # Une source sans extension garde `None` et reste dans la liste — elle
        # formera sa propre entrée côté client, plutôt que de disparaître.
        return [
            {
                "id": n.get("id"),
                "name": n.get("name"),
                "lang": n.get("lang"),
                "pkg": (n.get("extension") or {}).get("pkgName"),
            }
            for n in nodes
        ]

    # Les membres de l'union `Filter` typent `default` différemment (String,
    # Boolean, TriState, SortSelection) : sans ALIAS, Suwayomi rejette la
    # requête avec `FieldsConflict` et l'arbre revient vide.
    _FILTER_FIELDS = """
      __typename
      ... on HeaderFilter { name }
      ... on SeparatorFilter { name }
      ... on TextFilter { name textDefault: default }
      ... on CheckBoxFilter { name boolDefault: default }
      ... on TriStateFilter { name triDefault: default }
      ... on SelectFilter { name values selectDefault: default }
      ... on SortFilter { name values sortDefault: default { ascending index } }
    """

    def get_source_filters(self, source_id: str) -> List[Dict[str, Any]]:
        q = """
        query SourceFilters($id: LongString!) {
          source(id: $id) {
            filters {
              %(fields)s
              ... on GroupFilter {
                name
                filters {
                  %(fields)s
                  ... on GroupFilter { name }
                }
              }
            }
          }
        }
        """ % {"fields": self._FILTER_FIELDS}
        data = self._query(q, {"id": str(source_id)})
        source = data.get("source") or {}
        return _normalise_filters(source.get("filters") or [])

    def search_manga(
        self,
        source_id: str,
        query: str = "",
        page: int = 1,
        filters: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        # Suwayomi ≥ v1.x : `fetchSourceManga` est une MUTATION à `input:{}` (et le
        # type enum est `FetchSourceMangaType`). L'ancienne forme
        # `query { fetchSourceManga(source: ...) }` renvoie "Field undefined" ->
        # aucun manga affiché dans l'onglet Catalog.
        # Retourne {mangas, hasNextPage} pour permettre la pagination du catalogue.
        q = """
        mutation Search($source: LongString!, $query: String, $type: FetchSourceMangaType!, $page: Int!, $filters: [FilterChangeInput!]) {
          fetchSourceManga(input: { source: $source, query: $query, type: $type, page: $page, filters: $filters }) {
            hasNextPage
            mangas {
              id
              title
              thumbnailUrl
            }
          }
        }
        """
        # `POPULAR` n'applique PAS les filtres : mesuré sur la source, une
        # sélection de genre y renvoie le catalogue inchangé. Dès qu'une
        # sélection existe, la requête DOIT partir en SEARCH — sinon l'interface
        # annonce des filtres actifs au-dessus de résultats qui ne le sont pas.
        vars = {
            "source": source_id,
            "query": query,
            "type": "SEARCH" if (query or filters) else "POPULAR",
            "page": max(1, int(page)),
            "filters": filters or None,
        }
        data = self._query(q, vars)
        fsm = data.get("fetchSourceManga") or {}
        return {
            "mangas": fsm.get("mangas", []),
            "hasNextPage": bool(fsm.get("hasNextPage")),
        }

    _MAX_PAGE = 100000  # garde-fou anti-boucle infinie

    def find_last_page(
        self,
        source_id: str,
        query: str = "",
        filters: Optional[List[Dict[str, Any]]] = None,
    ) -> int:
        """Trouve le numéro de la dernière page (recherche exponentielle puis
        binaire sur `hasNextPage`). Les jeux de résultats Suwayomi n'exposent pas
        de total ; on le déduit en ~O(log N) requêtes (rapides car la source
        pagine en mémoire). La source clampe les pages au-delà de la fin, donc la
        1re page avec `hasNextPage=False` EST la dernière page réelle."""
        # Exponentiel : 1, 2, 4, 8, … jusqu'à une page sans page suivante.
        lo, hi = 1, 1
        while self.search_manga(source_id, query, hi, filters).get("hasNextPage"):
            lo = hi
            hi *= 2
            if hi >= self._MAX_PAGE:
                return self._MAX_PAGE
        # Binaire : plus petite page (lo, hi] avec hasNextPage=False.
        while lo + 1 < hi:
            mid = (lo + hi) // 2
            if self.search_manga(source_id, query, mid, filters).get("hasNextPage"):
                lo = mid
            else:
                hi = mid
        return hi

    @staticmethod
    def _title_initial(title: str) -> str:
        """Initiale normalisée d'un titre pour le tri alphabétique. Les titres qui
        ne commencent pas par une lettre (#, chiffres…) trient AVANT 'A'."""
        t = (title or "").strip().upper()
        c = t[0] if t else "#"
        return c if c.isalpha() else "#"  # '#' (ASCII 35) < 'A' (65)

    def find_page_for_letter(
        self,
        source_id: str,
        query: str,
        letter: str,
        last_page: int,
        filters: Optional[List[Dict[str, Any]]] = None,
    ) -> int:
        """Page où commence une lettre donnée, par recherche binaire sur l'initiale
        du 1er titre de chaque page (le catalogue Suwayomi est trié alphabétiquement
        pour la plupart des sources). '#' -> page 1."""
        letter = (letter or "").strip().upper()
        if not letter or letter == "#" or not letter.isalpha():
            return 1
        lo, hi = 1, max(1, int(last_page))
        while lo < hi:
            mid = (lo + hi) // 2
            mangas = (
                self.search_manga(source_id, query, mid, filters).get("mangas") or []
            )
            initial = self._title_initial(mangas[0]["title"]) if mangas else "Z"
            if initial < letter:
                lo = mid + 1
            else:
                hi = mid
        return lo

    def get_manga_details(self, suwayomi_manga_id: str) -> Dict[str, Any]:
        q = """
        query GetManga($id: Int!) {
          manga(id: $id) {
            id
            title
            description
            thumbnailUrl
            author
            artist
            status
          }
        }
        """
        vars = {"id": int(suwayomi_manga_id)}
        data = self._query(q, vars)
        return data.get("manga", {}) or {}

    def fetch_manga_details(self, suwayomi_manga_id: str) -> Dict[str, Any]:
        """Détails COMPLETS depuis la source (description, auteur, genres, statut).

        `manga(id:)` ne renvoie que les données minimales du listing (titre +
        vignette) ; la description n'est peuplée qu'après un fetch source. La
        mutation `fetchManga` déclenche ce fetch et renvoie la fiche complète."""
        q = """
        mutation FetchManga($id: Int!) {
          fetchManga(input: { id: $id }) {
            manga {
              id
              title
              description
              thumbnailUrl
              author
              artist
              status
              genre
              realUrl
            }
          }
        }
        """
        data = self._query(q, {"id": int(suwayomi_manga_id)})
        manga = (data.get("fetchManga") or {}).get("manga") or {}
        if not manga:
            # Repli : au moins les données en cache si le fetch source a échoué.
            manga = self.get_manga_details(suwayomi_manga_id)
        return manga

    def get_chapters(self, suwayomi_manga_id: str) -> List[Dict[str, Any]]:
        # Suwayomi v2.x : `manga.chapters` est un ChapterNodeList (connection),
        # donc il faut passer par `nodes` — sinon "Field 'id' in type
        # 'ChapterNodeList' is undefined" -> la requête échoue et on re-scrape la
        # source à chaque ouverture (lent). On lit d'abord le cache via `nodes`.
        q = """
        query GetChapters($id: Int!) {
          manga(id: $id) {
            chapters {
              nodes {
                id
                name
                chapterNumber
              }
            }
          }
        }
        """
        vars = {"id": int(suwayomi_manga_id)}
        data = self._query(q, vars)
        manga = data.get("manga") or {}
        chapters = (manga.get("chapters") or {}).get("nodes") or []
        if not chapters:
            mut = """
            mutation FetchChapters($id: Int!) {
              fetchChapters(input: { mangaId: $id }) {
                chapters {
                  id
                  name
                  chapterNumber
                }
              }
            }
            """
            data_mut = self._query(mut, {"id": int(suwayomi_manga_id)})
            chapters = data_mut.get("fetchChapters", {}).get("chapters", [])
        return chapters

    def get_pages(self, suwayomi_chapter_id: str) -> List[str]:
        # Suwayomi v2.x : l'argument s'appelle `chapterId` (pas `id`) et les URLs
        # sont exposées par `pages` À LA RACINE du payload — `ChapterType` n'a pas
        # de champ `pages`. Avec l'ancienne forme, la requête était rejetée à la
        # validation : 0 page renvoyée, donc un lecteur vide sans erreur visible.
        # Il n'existe pas de requête de repli : la mutation est le seul moyen
        # d'obtenir les pages (elle sert aussi le cache si déjà récupérées).
        mut = """
        mutation FetchPages($chapterId: Int!) {
          fetchChapterPages(input: { chapterId: $chapterId }) {
            pages
          }
        }
        """
        data = self._query(mut, {"chapterId": int(suwayomi_chapter_id)})
        payload = data.get("fetchChapterPages") or {}
        return payload.get("pages") or []

    def update_chapters_read_state(
        self,
        chapter_ids: List[str],
        is_read: bool,
        last_page_read: Optional[int] = None,
    ) -> bool:
        """Miroir de l'état de lecture vers Suwayomi (best-effort).

        Contrat v2.x : `updateChapters(input:{ids:[Int!]!, patch:{...}})`. Le patch
        n'accepte que `isRead`, `lastPageRead` et `isBookmarked`.
        """
        if not chapter_ids:
            return False

        patch: Dict[str, Any] = {"isRead": is_read}
        if last_page_read is not None:
            patch["lastPageRead"] = last_page_read

        mut = """
        mutation UpdateChaptersRead($ids: [Int!]!, $patch: UpdateChapterPatchInput!) {
          updateChapters(input: { ids: $ids, patch: $patch }) {
            chapters {
              id
              isRead
            }
          }
        }
        """
        data = self._query(
            mut, {"ids": [int(cid) for cid in chapter_ids], "patch": patch}
        )
        return bool(data.get("updateChapters"))

    def get_extensions(self) -> List[Dict[str, Any]]:
        q = """
        query {
          extensions {
            nodes {
              pkgName
              name
              versionName
              isInstalled
              hasUpdate
              lang
              iconUrl
              isNsfw
              isObsolete
            }
          }
        }
        """
        data = self._query(q)
        return data.get("extensions", {}).get("nodes", [])

    def get_extension_icon(self, pkg: str) -> Optional[Dict[str, Any]]:
        """Les octets du logo d'une extension, ou `None`.

        Suwayomi sert ses icônes hors GraphQL, sur un chemin REST à lui. On rend
        `None` plutôt que de lever : une icône absente doit dégrader l'affichage,
        jamais faire échouer la découverte qui l'accompagne.
        """
        base = settings.SUWAYOMI_URL.rstrip("/")
        try:
            response = httpx.get(
                f"{base}/api/v1/extension/icon/{pkg}",
                headers={k: v for k, v in self.headers.items() if k != "Content-Type"},
                timeout=20.0,
                follow_redirects=True,
            )
        except httpx.HTTPError as exc:
            logger.warning("Icône %s injoignable : %s", pkg, exc)
            return None

        if response.status_code != 200 or not response.content:
            logger.warning("Icône %s : HTTP %s", pkg, response.status_code)
            return None

        return {
            "content_type": response.headers.get("content-type", "image/png"),
            "data": response.content,
        }

    def update_extensions(self, ids: List[str], action: str) -> List[Dict[str, Any]]:
        mut = """
        mutation UpdateExtensions($ids: [String!]!, $patch: UpdateExtensionPatchInput!) {
          updateExtensions(input: { ids: $ids, patch: $patch }) {
            extensions {
              pkgName
              name
              isInstalled
              hasUpdate
            }
          }
        }
        """
        patch = {}
        if action == "install":
            patch["install"] = True
        elif action == "uninstall":
            patch["uninstall"] = True
        elif action == "update":
            patch["update"] = True
        else:
            raise ValueError(f"Invalid action: {action}")

        vars = {"ids": ids, "patch": patch}
        data = self._query(mut, vars)
        return data.get("updateExtensions", {}).get("extensions", [])

    # Les trois opérations de la file de téléchargement de Suwayomi. Elles
    # écrivent sur le disque du SERVEUR : elles ne rendent rien lisible hors
    # ligne dans le navigateur, elles évitent de re-scraper la source ensuite.

    @staticmethod
    def _empty_status() -> Dict[str, Any]:
        # Fabrique plutôt qu'un attribut de classe : un dict littéral partagé
        # entre instances laisserait `queue` (une LISTE) partagée par
        # référence — `dict(...)` ne copie que le premier niveau, donc un
        # appelant qui mute `résultat["queue"]` en place contaminerait tous
        # les statuts vides rendus ensuite, pour toute la durée du process.
        return {"state": "STOPPED", "queue": []}

    _STATUS_FIELDS = """
      state
      queue {
        position
        progress
        state
        tries
        chapter { id name chapterNumber }
        manga { id title }
      }
    """

    def enqueue_downloads(self, chapter_ids: List[int]) -> Dict[str, Any]:
        """Empile des chapitres PUIS démarre le téléchargeur.

        Les deux appels sont indispensables : vérifié sur l'instance réelle,
        `enqueueChapterDownloads` laisse `downloadStatus.state` à `STOPPED` et
        les éléments à `QUEUED`. Empiler sans démarrer ne télécharge rien, sans
        aucun signal d'erreur.
        """
        enqueue = f"""
        mutation Enqueue($ids: [Int!]!) {{
          enqueueChapterDownloads(input: {{ ids: $ids }}) {{
            downloadStatus {{ {self._STATUS_FIELDS} }}
          }}
        }}
        """
        enqueued = self._query(enqueue, {"ids": [int(i) for i in chapter_ids]})
        # Le résultat du PREMIER appel ne peut pas être ignoré : `_query` rend
        # `{}` sur erreur GraphQL comme sur toute exception non-transport
        # (dont `raise_for_status`). Sans ce garde, un empilement qui a échoué
        # démarrerait quand même le téléchargeur et rendrait un 200 avec un
        # statut plausible : rien n'est empilé, personne n'est prévenu. Mieux
        # vaut un 503 honnête qu'un succès simulé.
        if not (enqueued.get("enqueueChapterDownloads") or {}).get("downloadStatus"):
            raise SuwayomiUnavailableError(
                "enqueueChapterDownloads n'a rien rendu : rien n'a été empilé."
            )

        start = f"""
        mutation Start {{
          startDownloader(input: {{}}) {{
            downloadStatus {{ {self._STATUS_FIELDS} }}
          }}
        }}
        """
        data = self._query(start)
        # Le statut rendu est celui d'APRÈS le démarrage : celui de l'empilement
        # annonce encore `STOPPED` et ferait afficher une file à l'arrêt.
        return (data.get("startDownloader") or {}).get(
            "downloadStatus"
        ) or self._empty_status()

    def get_download_status(self) -> Dict[str, Any]:
        query = f"query Status {{ downloadStatus {{ {self._STATUS_FIELDS} }} }}"
        data = self._query(query)
        return data.get("downloadStatus") or self._empty_status()

    def stop_downloader(self) -> Dict[str, Any]:
        mutation = f"""
        mutation Stop {{
          stopDownloader(input: {{}}) {{
            downloadStatus {{ {self._STATUS_FIELDS} }}
          }}
        }}
        """
        data = self._query(mutation)
        return (data.get("stopDownloader") or {}).get(
            "downloadStatus"
        ) or self._empty_status()

    def get_manga_identities(
        self, suwayomi_ids: List[int]
    ) -> Dict[int, Dict[str, Any]]:
        """Rend, par id Suwayomi, l'identité PORTABLE de l'œuvre.

        L'id Suwayomi est un auto-incrément interne à l'instance : les mêmes
        œuvres portent 1841 ici et 1861 ailleurs. Le couple `(sourceId, url)`
        est en revanche stable — le `sourceId` est un hachage de l'extension et
        de sa langue, l'`url` est la clé de l'œuvre chez la source.

        Une seule requête, quel que soit le nombre d'œuvres.
        """
        if not suwayomi_ids:
            return {}
        q = """
        query Identities($ids: [Int!]!) {
          mangas(filter: { id: { in: $ids } }) {
            nodes { id url title sourceId }
          }
        }
        """
        data = self._query(q, {"ids": [int(i) for i in suwayomi_ids]})
        nodes = (data.get("mangas") or {}).get("nodes") or []
        return {
            n["id"]: {
                "url": n.get("url"),
                "sourceId": n.get("sourceId"),
                "title": n.get("title"),
            }
            for n in nodes
            if n.get("id") is not None
        }
