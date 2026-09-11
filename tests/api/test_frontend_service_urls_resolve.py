"""Chaque URL ecrite dans un service du frontend doit exister cote backend.

Le 2026-09-10, `labService.ts` en portait TROIS qui ne resolvaient vers rien :
`/api/v1/lab/latent/`, `/api/v1/lab/manga/`, `/api/v1/lab/spatial/` -- au
singulier, alors que toutes les routes reelles disent `labs/`.

Elles etaient pourtant couvertes. Trois tests faisaient exactement ceci :

    vi.mock('../../../../utils/apiClient', () => ({ apiClient: vi.fn() }));
    ...
    expect(mocked).toHaveBeenCalledWith('/api/v1/lab/latent/');

C'est-a-dire : le client HTTP est remplace par un mock, puis on verifie que le
mock a bien recu la chaine qu'on vient d'ecrire juste a cote. Le test est vert
par construction, et il l'aurait ete pour n'importe quelle URL, existante ou
non. Ce depot connait ce motif et s'en mefie -- c'est le meme que
`waitFor(mock appelé)`, qui reussit au premier essai synchrone sans rien
mesurer. Ici il faisait mieux que ne rien mesurer : il donnait a lire trois
endpoints inexistants comme s'ils existaient.

Cette garde ferme le trou du seul cote qui compte : elle confronte les chaines
du frontend au ROUTEUR Django. Aucun mock ne peut la satisfaire.

Ce qu'elle ne verifie PAS, et il faut le dire : ni la methode HTTP, ni la forme
du corps, ni les permissions. Elle repond a une seule question -- « cette URL
mene-t-elle quelque part ? » -- et c'est celle a laquelle les trois tests
remplaces pretendaient repondre.

ETENDUE le 2026-09-10, apres un audit des labos qui a trouve quatre chemins
morts qu'elle ne regardait pas : elle lit desormais AUSSI les pages de labo (les
quatre defauts etaient dans des pages, pas dans des services) et reconstitue les
URL bâties sur une base en constante (`` `${API_BASE}/process/` ``), forme qui
echappait au motif principal. Ces deux ajouts ont fait remonter deux defauts de
plus, hors labos : `toggleFollow` inversait ses segments (suivre quelqu'un
rendait 404 depuis trois pages) et `codemangaService` appelait un backend REST
qui n'existe pas -- CodeManga est un jeu WebSocket, et ce service n'avait aucun
appelant hors de son propre test.
"""

import pathlib
import re

import pytest
from django.urls import Resolver404, resolve

RACINE = pathlib.Path(__file__).resolve().parents[2] / "frontend" / "src"

# Les litteraux d'URL d'API, en simple ou double quote comme en gabarit.
MOTIF_URL = re.compile(r"""['"`](/api/v1/[^'"`\s]*)['"`]""")


# Les PAGES de labo, ajoutees le 2026-09-10 apres un second audit.
#
# La restriction a `services/` etait justifiee -- ailleurs une chaine
# `/api/v1/...` peut etre de la prose -- mais elle laissait passer exactement la
# famille de defauts que cette garde existe pour attraper : QUATRE labos
# appelaient des chemins morts, et tous les quatre depuis leur PAGE, sans passer
# par un service. Le depouillage des commentaires (`_sans_commentaires`, deja en
# place) est ce qui rend l'extension tenable.
DOSSIERS_SURVEILLES = (("services",), ("pages", "labs"), ("features", "labs"))


def _chemins_de_services():
    """Les fichiers qui nomment des endpoints : services, et pages de labo."""

    def surveille(p) -> bool:
        parts = p.parts
        return any(
            all(seg in parts for seg in groupe) for groupe in DOSSIERS_SURVEILLES
        )

    return sorted(
        p
        for p in RACINE.rglob("*")
        if p.suffix in (".ts", ".tsx") and surveille(p) and "__tests__" not in p.parts
    )


# Une BASE extraite en constante -- `const API_BASE = '/api/v1/labs/audio';` --
# puis reutilisee en gabarit : `` `${API_BASE}/process/` ``. Le motif principal
# ne voit pas ces appels (le litteral ne commence pas par `/api/v1`), et c'est
# precisement ce qui a cache `/api/v1/labs/audio/process/`, une route qui n'a
# jamais existe, jusqu'au 2026-09-10.
MOTIF_CONSTANTE = re.compile(r"""const\s+(\w+)\s*=\s*['"](/api/v1/[^'"]*)['"]""")
MOTIF_GABARIT_BASE = re.compile(r"""`\$\{(\w+)\}([^`]*)`""")


def _urls_via_une_base(source: str):
    """Rend les URL reconstituees a partir d'une base declaree dans le fichier."""
    bases = dict(MOTIF_CONSTANTE.findall(source))
    for nom, suite in MOTIF_GABARIT_BASE.findall(source):
        if nom in bases:
            yield bases[nom] + suite


# Les commentaires ne sont pas du code. Sans ce depouillage, une URL PERIMEE
# citee dans un commentaire -- « `/api/v1/...` qui ne resolvait vers aucune
# route » -- serait extraite comme si elle etait appelee, et la garde rougirait
# sur sa propre documentation. Rencontre le 2026-09-10 en corrigeant
# `billingService`, ou l'ancienne URL est nommee juste au-dessus de la nouvelle.
MOTIF_COMMENTAIRE = re.compile(r"//[^\n]*|/\*.*?\*/", re.DOTALL)


def _sans_commentaires(source: str) -> str:
    return MOTIF_COMMENTAIRE.sub("", source)


def _normalise(url: str) -> str:
    """Rend l'URL resolvable : sans requete, avec les gabarits substitues.

    `${...}` devient `1` -- assez pour les convertisseurs `int` comme `str`.
    Une URL dont le segment dynamique n'accepte ni l'un ni l'autre serait un
    faux positif ; aucune de ce depot n'est dans ce cas, et le message d'echec
    dit quoi faire si ca arrive.
    """
    url = url.split("?", 1)[0].split("#", 1)[0]
    return re.sub(r"\$\{[^}]*\}", "1", url)


# URL PERIMEES, mesurees le 2026-09-10 en confrontant chaque litteral au
# routeur Django. Il en restait SIX ; QUATRE ont ete reglees le meme jour, et
# les deux qui subsistent ne sont pas des URL a corriger.
#
# Reglees :
#   /api/v1/admin/eval/                  fonction sans appelant -> supprimee
#   /api/v1/graph/lore-map/              idem (la vraie route est graph/world-map/)
#   /api/v1/billing/admin/.../summary/   -> /api/v1/admin/financials/, apres avoir
#                                        verifie CHAMP PAR CHAMP que la cible rend
#                                        les cinq cles que la page lit
#   /api/v1/club-events/<id>/join/       l'action `join` du ViewSet existait mais
#                                        n'etait ROUTEE nulle part -> route ajoutee
#
# Les deux restantes ont un appelant VIVANT et AUCUN backend, aujourd'hui ni
# jamais. Ce ne sont donc pas des fautes de frappe : ce sont deux ecrans qui
# promettent une fonctionnalite que le serveur n'a jamais eue. Les « corriger »
# demanderait de construire ces backends ou de retirer les ecrans -- une decision
# produit, pas un renommage.
#
#   /api/v1/admin/health/       REGLEE le 2026-09-10 : endpoint construit
#                               (`AdminHealthAPIView`), qui mesure base et cache
#                               pour de vrai, nomme Cloud Tasks au lieu de
#                               Celery (decommissionne) et NE SONDE PAS le brain.
#                               Redaction d'origine : `HealthPage` interroge cette URL toutes les 30 s
#                               et attend `{brain_status, cache_status,
#                               celery_status}`. Ces trois cles n'existent NULLE
#                               PART au backend, ni dans le contrat OpenAPI
#                               genere. Les trois tuiles n'ont jamais eu de
#                               producteur. Note de cout : les sonder naivement
#                               reveillerait le brain GPU deux fois par minute --
#                               le mecanisme mesure a ~35 demarrages L4/jour. Le
#                               panneau qui MARCHE est `ClusterHealthPanel`, sur
#                               `/api/monitoring/cluster-health/`.
#
#   /api/v1/support/tickets/    `SupportDashboardPage` liste, cree et note des
#   .../<id>/rate/              tickets. Le backend n'a pas UNE SEULE route
#                               contenant « tickets ». Meme famille que le
#                               Video-RAG et les collections textuelles vides.
# VIDE, et c'est l'etat vise : les six URL mesurees le 2026-09-10 sont toutes
# reglees. La derniere -- les tickets de support -- a demande de construire le
# serialiseur, la vue et les routes ; le MODELE `SupportTicket` existait deja en
# base, ce qui ne se devinait pas depuis le routeur.
#
# Cette liste doit RETRECIR, jamais grandir. Y ajouter une entree pour faire
# passer le test reintroduirait exactement le defaut qu'il mesure.
PERIMEES: set[str] = set()


def _urls_declarees():
    """Rend les (fichier, url brute, url normalisee) a verifier.

    Ne retient que les URL qui se TERMINENT par `/` (une fois les gabarits
    substitues). Toutes les routes de ce projet finissent par un slash ; une
    chaine qui n'en a pas est une BASE concatenee ailleurs
    (`'/api/v1/game/akinetix' + '/start/'`), et l'exiger resolvable produirait
    vingt faux positifs -- une garde qui crie au loup est desactivee le jour
    meme.
    """
    trouvees = []
    for chemin in _chemins_de_services():
        source = _sans_commentaires(chemin.read_text(encoding="utf-8"))
        brutes = list(MOTIF_URL.findall(source)) + list(_urls_via_une_base(source))
        for brute in brutes:
            if brute in PERIMEES:
                continue
            normalisee = _normalise(brute)
            if not normalisee.endswith("/"):
                continue
            trouvees.append((chemin.relative_to(RACINE).as_posix(), brute, normalisee))
    return trouvees


def test_chaque_URL_perimee_est_encore_ecrite_quelque_part():
    """Une derogation qui ne designe plus rien laisserait croire qu'un cas reste
    ouvert alors qu'il a ete corrige -- et masquerait une URL deplacee."""
    ecrites = {
        brute
        for chemin in _chemins_de_services()
        for brute in MOTIF_URL.findall(
            _sans_commentaires(chemin.read_text(encoding="utf-8"))
        )
    }
    fantomes = PERIMEES - ecrites

    assert not fantomes, (
        f"derogation(s) qui ne correspondent plus a aucun litteral : {fantomes}. "
        "Si l'URL a ete corrigee, retirer l'entree."
    )


def test_la_garde_a_bien_des_URL_a_verifier():
    """Sans ce test, un `rglob` sur un chemin faux ou un motif casse rendrait la
    garde principale verte en permanence, sans rien confronter. C'est le mode
    d'echec propre a toute verification qui parcourt des fichiers."""
    urls = _urls_declarees()

    assert len(urls) >= 10, (
        f"seulement {len(urls)} URL trouvees dans les services du frontend : "
        "le motif ou le chemin de recherche est casse, et la garde principale "
        "ne mesure plus rien"
    )


def test_la_garde_sait_reperer_une_URL_absente():
    """Garde de DIRECTION sur le resolveur lui-meme : on lui soumet l'une des
    trois URL retirees le 2026-09-10 et on exige qu'il la refuse."""
    with pytest.raises(Resolver404):
        resolve("/api/v1/lab/latent/")


@pytest.mark.parametrize(
    "fichier,brute,normalisee",
    [pytest.param(*u, id=f"{u[0]}::{u[1]}") for u in _urls_declarees()],
)
def test_chaque_URL_de_service_mene_quelque_part(fichier, brute, normalisee):
    try:
        resolve(normalisee)
    except Resolver404:
        pytest.fail(
            f"{fichier} appelle {brute!r}, qui ne resout vers AUCUNE route "
            f"Django (essaye : {normalisee!r}).\n"
            "Soit l'URL est perimee -- c'etait le cas de `/api/v1/lab/latent/`, "
            "`/api/v1/lab/manga/` et `/api/v1/lab/spatial/`, au singulier alors "
            "que les routes disent `labs/` -- soit son segment dynamique "
            "n'accepte pas la substitution par `1`, et il faut alors etendre "
            "`_normalise`."
        )
