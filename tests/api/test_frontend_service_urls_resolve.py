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
"""

import pathlib
import re

import pytest
from django.urls import Resolver404, resolve

RACINE = pathlib.Path(__file__).resolve().parents[2] / "frontend" / "src"

# Les litteraux d'URL d'API, en simple ou double quote comme en gabarit.
MOTIF_URL = re.compile(r"""['"`](/api/v1/[^'"`\s]*)['"`]""")


def _chemins_de_services():
    """Les fichiers de service : la couche qui nomme les endpoints.

    Volontairement restreint a `services/` : ailleurs une chaine `/api/v1/...`
    peut etre un exemple de documentation ou une donnee de test, et une garde
    qui rougit sur de la prose ne serait pas tenue longtemps.
    """
    return sorted(
        p
        for p in RACINE.rglob("*.ts")
        if "services" in p.parts and "__tests__" not in p.parts
    )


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
# routeur Django. Chacune est datee, et la vraie route est nommee quand elle
# existe : la liste doit RETRECIR.
#
# Elles ne sont PAS corrigees ici, et c'est deliberé : remplacer une URL ne
# suffit pas, il faut verifier que la route cible rend la FORME que la page
# attend -- sinon on echange un 404 franc contre un rendu casse, ce qui est
# pire. Trois d'entre elles ont de plus un appelant vivant, donc la page
# correspondante ne peut aujourd'hui QUE rater.
#
#   frontend                                        -> route reelle mesuree
#   /api/v1/admin/eval/                             -> api/v1/admin/ai_eval/data/
#   /api/v1/admin/health/                           -> AUCUNE candidate evidente
#   /api/v1/billing/admin/financial-summary/        -> api/v1/admin/financials/
#   /api/v1/graph/lore-map/                         -> api/v1/graph/world-map/
#                                                      (fonction sans appelant)
#   /api/v1/support/tickets/...                     -> AUCUNE : le backend n'a
#                                                      pas une seule route
#                                                      contenant « tickets »
#   /api/v1/club-events/<id>/join/                  -> seuls `club-events/` et
#                                                      `club-events/<int:pk>/`
PERIMEES = {
    "/api/v1/admin/eval/",
    "/api/v1/admin/health/",
    "/api/v1/billing/admin/financial-summary/",
    "/api/v1/graph/lore-map/",
    "/api/v1/support/tickets/",
    "/api/v1/support/tickets/${id}/rate/",
    "/api/v1/club-events/${eventId}/join/",
}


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
        source = chemin.read_text(encoding="utf-8")
        for brute in MOTIF_URL.findall(source):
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
        for brute in MOTIF_URL.findall(chemin.read_text(encoding="utf-8"))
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
