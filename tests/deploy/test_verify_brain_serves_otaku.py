"""Gardes de la sonde qui valide le tag servi par le brain.

Elle decide d'un go/no-go apres un deploiement, donc sa logique de verdict doit
etre testee SANS reseau -- sinon on ne la verifie qu'en la lancant contre une
production qu'on vient peut-etre de casser.

Les deux modes d'echec qu'elle doit distinguer ont ete MESURES le 2026-09-10 :
le tag absent (le brain servait qwen2.5 quand le code demandait qwen3.8:27b) et
le tag present mais corrompu (`otaku-qwen:7b` repondait 200 en degenerant en
centaines de chiffres). Une sonde qui n'en verrait qu'un validerait l'autre.
"""

import pathlib
import sys

import pytest

RACINE = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "scripts" / "deploy" / "gcp"))

from verify_brain_serves_otaku import (  # noqa: E402
    tag_est_registre,
    verdict,
)

SANTE_REELLE = {
    "status": "online",
    "models": [
        {"name": "qwen2.5:3b-instruct"},
        {"name": "qwen2.5:1.5b-instruct"},
        {"name": "qwen2.5:7b-instruct"},
        {"name": "otaku-qwen:7b"},
    ],
}


def test_le_tag_absent_est_vu_malgre_un_health_online():
    """L'etat REEL de la production le 2026-09-10 : quatre tags annonces,
    « online », et pas celui que le code demande."""
    assert tag_est_registre(SANTE_REELLE, "otaku-qwen3.8:27b") is False


def test_le_tag_present_est_reconnu():
    assert tag_est_registre(SANTE_REELLE, "otaku-qwen:7b") is True


def test_un_prefixe_ne_suffit_pas():
    """Ollama distingue `qwen3.8` de `qwen3.8:27b`, et c'est exactement la
    confusion qui a casse la prod (« qwen3.5 demande, qwen3.5:9b bake »)."""
    sante = {"models": [{"name": "qwen3.8:27b"}]}
    assert tag_est_registre(sante, "qwen3.8") is False
    assert tag_est_registre(sante, "qwen3.8:27b") is True


def test_un_health_sans_modeles_ne_plante_pas():
    """Le `/health` du code actuel n'a plus de cle `models`. La sonde doit
    rendre « absent », pas lever -- sinon elle transforme un diagnostic en
    panne de l'outil."""
    assert tag_est_registre({"status": "online"}, "otaku-qwen3.8:27b") is False


def test_le_tag_absent_est_un_echec_dur():
    code, message = verdict(
        registre=False, corrompues=0, justes=3, total=3, divergentes=3
    )
    assert code == 1
    assert "pas enregistre" in message


def test_la_corruption_est_refusee_meme_avec_des_reponses_justes():
    """Le cas d'`otaku-qwen:7b` : il nommait parfois la bonne oeuvre TOUT EN
    degenerant en chiffres. Compter les bonnes reponses seules l'aurait
    valide."""
    code, message = verdict(
        registre=True, corrompues=1, justes=3, total=3, divergentes=3
    )
    assert code == 1
    assert "corruption" in message


def test_un_tag_propre_mais_ignorant_est_refuse():
    """Zero sonde juste sur trois questions du domaine signale un adaptateur
    non applique -- le tag servirait la base sous un autre nom."""
    code, message = verdict(
        registre=True, corrompues=0, justes=0, total=3, divergentes=3
    )
    assert code == 1
    assert "ne sait rien" in message


def test_le_cas_sain_passe():
    code, message = verdict(
        registre=True, corrompues=0, justes=2, total=3, divergentes=2
    )
    assert code == 0
    assert message.startswith("GO")


@pytest.mark.parametrize("justes", [1, 2, 3])
def test_une_seule_sonde_juste_suffit_a_passer(justes):
    """Le seuil est volontairement bas : cette sonde valide un DEPLOIEMENT, pas
    la qualite d'un modele. Exiger 3/3 la rendrait rouge sur une reformulation
    heureuse, et quelqu'un finirait par la desactiver."""
    code, _ = verdict(
        registre=True, corrompues=0, justes=justes, total=3, divergentes=1
    )
    assert code == 0


# ---------------------------------------------------------------------------
# L'axe divergence -- celui qui manquait, et que la sonde n'avait donc pas
# mesure lors de son premier GO en production.
# ---------------------------------------------------------------------------


def test_un_adaptateur_inerte_est_refuse():
    """LE test qui manquait le 2026-09-10. La sonde avait rendu GO sur trois
    reponses justes -- or la base repond juste aux memes questions. Un
    adaptateur ignore par Ollama aurait donc passe, et la prod aurait servi la
    base sous le nom du fine-tune."""
    code, message = verdict(
        registre=True, corrompues=0, justes=3, total=3, divergentes=0
    )
    assert code == 1
    assert "base sous un autre nom" in message


def test_une_seule_divergence_suffit_a_prouver_que_l_adaptateur_agit():
    """Les deux tags sont interroges au meme decodage : a modele identique, la
    reponse est identique. Une seule divergence n'est donc pas du bruit."""
    code, _ = verdict(registre=True, corrompues=0, justes=1, total=3, divergentes=1)
    assert code == 0


def test_la_divergence_ne_sauve_pas_un_tag_corrompu():
    """Le charabia de juillet divergeait evidemment de la base. L'ordre des
    controles compte : la corruption est refusee AVANT que la divergence ne
    puisse la faire passer pour un adaptateur actif."""
    code, message = verdict(
        registre=True, corrompues=2, justes=0, total=3, divergentes=3
    )
    assert code == 1
    assert "corruption" in message


def test_l_axe_divergence_est_obligatoire():
    """Sans valeur par defaut : c'est par omission que ce controle manquait, et
    un parametre optionnel laisserait le trou grand ouvert pour le prochain
    appelant."""
    with pytest.raises(TypeError):
        verdict(registre=True, corrompues=0, justes=3, total=3)


# ---------------------------------------------------------------------------
# L'encodage de la sortie -- la sonde est morte dessus en pleine mesure.
# ---------------------------------------------------------------------------


def test_la_sonde_force_utf8_sur_sa_sortie():
    """Sous Windows, un `stdout` redirige vers un tube est en cp1252. Le
    2026-09-10 cette sonde est morte sur le « o » macron de « Sadoji », avec le
    code de sortie 1 -- donc lue comme un NO-GO. Une sonde de deploiement qui
    invente une panne sur un nom japonais, dans un domaine ANIME, est pire
    qu'absente.

    Garde de SOURCE et non de comportement : reconfigurer `sys.stdout` dans un
    test casserait la capture de pytest, et l'effet a verifier est justement
    que l'appel est fait a l'import.
    """
    source = (
        RACINE / "scripts" / "deploy" / "gcp" / "verify_brain_serves_otaku.py"
    ).read_text(encoding="utf-8")
    assert 'reconfigure(encoding="utf-8"' in source
    assert "sys.stderr" in source, "stderr aussi : les erreurs portent des noms propres"


def test_les_macrons_du_domaine_ne_passent_PAS_en_cp1252():
    """Le caractere exact qui a fait tomber la sonde, et son voisin.

    Les MACRONS sont le cas qui compte, et la transcription du japonais en est
    pleine. A ne pas confondre avec les signes typographiques riches : l'em-dash
    « — », lui, EXISTE en cp1252 (0x97) -- la premiere version de ce test
    l'affirmait absent et echouait, ce qui est le bon comportement d'un test."""
    for texte in ("Sadōji Shōma", "Jūjutsu Kaisen"):
        assert texte.encode("utf-8").decode("utf-8") == texte
        with pytest.raises(UnicodeEncodeError):
            texte.encode("cp1252")
    # Temoin en sens inverse : ce caractere-la passe, donc ce n'est pas lui qui
    # a fait tomber la sonde.
    assert "Attaque des Titans — S2".encode("cp1252")
