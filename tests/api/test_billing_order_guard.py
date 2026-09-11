"""Aucune route ne doit debiter des Bx AVANT d'avoir rendu le service.

Le 2026-09-09, neuf sites d'appel faisaient l'inverse : `deduct_berrix` en
premier, le travail ensuite dans un `try`, et un `except` qui rend 500 sans
rembourser. Ce n'etait pas neuf bugs independants mais UN motif recopie, avec la
meme justification erronee en commentaire :

    « Before the try so a 402 isn't swallowed into a 500 »

Elle est juste sur la PROPAGATION de l'exception, et n'a rien a voir avec
l'ORDRE. Le depot tient deja la convention qui satisfait les deux, commentee en
toutes lettres dans `MangaCleanLabView` : « controle AVANT (lecture seule),
debit APRES le travail ». `ensure_berrix` verifie le solde et leve 402 sans rien
ecrire, donc la propagation en 402 est conservee ; seul l'ordre change.

Ce n'est pas theorique : ces routes passent par le brain GPU, qui DORT par
defaut et rend 404 le temps d'un demarrage a froid. L'echec est le mode courant.
Mesure sur l'Arene avant correction : solde 88 au lieu de 100, soit 12 Bx pour
un combat qui n'a jamais eu lieu.

POURQUOI UNE VERIFICATION STATIQUE ICI, alors que ce depot se mefie des gardes
qui n'executent rien : la propriete asservie EST une propriete du source --
l'ordre de deux appels dans une fonction. Un test comportemental par route
prouverait le cas mesure et ne dirait rien de la dixieme route ecrite demain ;
celui-ci les couvre toutes, y compris celles qui n'existent pas encore. La
preuve que la propriete signifie bien ce qu'on croit est faite ailleurs, par
execution : `tests/api/games/test_vs_battle_billing_honesty.py` mesure le SOLDE
sur les cinq chemins de l'Arene.
"""

import ast
import io
import pathlib

RACINE = pathlib.Path(__file__).resolve().parents[2] / "backend" / "api" / "animetix"

# Un appel qui COUTE : passage par un service, un moteur ou un adaptateur. La
# plomberie (serializers, cache, ORM) n'en fait pas partie -- ce qu'on protege
# est l'argent depense contre un travail cher qui peut echouer.
MARQUEURS_TRAVAIL = (
    "inference_engine",
    "_service.",
    "service.",
    "adapter",
    "client",
    "brain",
    "llm",
    # 2026-09-11 : `GraphNeighborsView` debitait 10 Bx puis interrogeait
    # `self.graph_manager` -- un Neo4j qui n'existe plus, dont l'adaptateur
    # avale l'erreur et rend un voisinage vide. La garde ne le voyait pas :
    # aucun marqueur ne couvrait un « manager ».
    "_manager.",
)

# VIDE, et c'est l'etat vise. La derniere entree est tombee le 2026-09-10.
#
# Elle couvrait `MangaVoiceLabView` (200 Bx), qui declenche un workflow GCP
# ASYNCHRONE : la vue rend un `task_id` et le travail se poursuit ailleurs. La
# question ouverte etait « ou est le service rendu ? ». Reponse retenue, la
# meme que pour `archetypist` : l'ACCEPTATION de la tache. Le 202 promet que
# le workflow est declenche et son polling en file ; c'est la seule chose que
# la vue puisse garantir, et c'est donc ce qu'elle facture. Le debit a suivi
# `enqueue_polling_task`, un `ensure_berrix` refuse tot les fonds insuffisants
# (402), et un `trigger_pipeline` qui echoue ne facture plus rien.
#
# Cette liste doit RETRECIR, jamais grandir. Y ajouter une entree pour faire
# passer le test reintroduirait exactement le defaut qu'il mesure.
DEROGATIONS: set[tuple[str, str, int]] = set()


def _sites_fautifs():
    """Rend les (fichier, fonction, ligne) ou le debit precede le travail."""
    fautifs = []
    for chemin in sorted(RACINE.rglob("*.py")):
        source = io.open(chemin, encoding="utf-8").read()
        if "deduct_berrix(" not in source or chemin.name == "billing.py":
            continue
        relatif = chemin.relative_to(RACINE).as_posix()
        for noeud in ast.walk(ast.parse(source)):
            if not isinstance(noeud, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            corps = ast.unparse(noeud)
            if "deduct_berrix(" not in corps:
                continue
            debits, travaux = [], []
            for appel in ast.walk(noeud):
                if not isinstance(appel, ast.Call):
                    continue
                if ast.unparse(appel.func).endswith("deduct_berrix"):
                    debits.append(appel.lineno)
                elif any(m in ast.unparse(appel) for m in MARQUEURS_TRAVAIL):
                    travaux.append(appel.lineno)
            if debits and travaux and min(debits) < min(travaux):
                fautifs.append((relatif, noeud.name, min(debits)))
    return fautifs


def test_aucune_route_ne_debite_avant_de_rendre_le_service():
    fautifs = [s for s in _sites_fautifs() if s not in DEROGATIONS]

    assert not fautifs, (
        "Ces routes prelevent des Bx AVANT le travail : si celui-ci echoue -- et "
        "le brain GPU dort par defaut -- l'utilisateur paie pour rien, sans "
        "remboursement.\n"
        + "\n".join(f"  - {f}:{ligne} ({fn})" for f, fn, ligne in fautifs)
        + "\n\nConvention du depot (voir `MangaCleanLabView`) : `ensure_berrix` "
        "AVANT (lecture seule, leve 402 sans rien ecrire), `deduct_berrix` APRES "
        "le travail, hors du `try`."
    )


def test_la_verification_sait_reperer_un_site_fautif():
    """Garde de DIRECTION, et elle est indispensable ici.

    Une analyse qui ne trouverait JAMAIS rien -- marqueur mal ecrit, `rglob` sur
    un chemin faux, `ast.unparse` qui ne rend pas ce qu'on croit -- rendrait le
    test ci-dessus vert en permanence et sans rien mesurer. C'est precisement le
    mode d'echec qu'une verification statique invite.

    On lui soumet donc un source fautif fabrique, et on exige qu'elle le voie.
    """
    fautif = ast.parse(
        "def post(self, request):\n"
        "    deduct_berrix(request.user, 12, 'x')\n"
        "    return self.mon_service.travailler()\n"
    )
    fn = fautif.body[0]
    debits, travaux = [], []
    for appel in ast.walk(fn):
        if not isinstance(appel, ast.Call):
            continue
        if ast.unparse(appel.func).endswith("deduct_berrix"):
            debits.append(appel.lineno)
        elif any(m in ast.unparse(appel) for m in MARQUEURS_TRAVAIL):
            travaux.append(appel.lineno)

    assert debits and travaux and min(debits) < min(travaux), (
        "l'analyse ne repere pas un debit-avant-travail evident : le test "
        "principal serait vert quoi qu'il arrive"
    )


def test_la_derogation_correspond_encore_a_un_site_reel():
    """Une derogation qui ne designe plus rien est une ligne morte qui laisserait
    croire qu'un cas reste ouvert alors qu'il a ete traite -- ou qui masquerait
    un site deplace de quelques lignes."""
    reels = set(_sites_fautifs())
    perimees = DEROGATIONS - reels

    assert not perimees, (
        f"derogation(s) qui ne designent plus un site fautif : {perimees}. "
        "Si le site a ete corrige, retirer l'entree ; s'il a bouge, la mettre a jour."
    )
