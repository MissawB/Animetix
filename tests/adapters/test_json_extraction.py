"""Extraction du JSON d'une sortie LLM — le comportement, avant de le partager.

`UnifiedInferenceAdapter._extract_json_object` gere les clotures ``` et le
prefixe `json` ; `google_genai_adapter` fait la meme chose six fois par
expression reguliere, sans les clotures. Avant de mutualiser, on fige ce que
l'existant fait — y compris les lignes que la couverture donnait a decouvert
(unified:291-295, le bloc de clotures : aucun test ne l'exercait).

Ces tests-ci sont des tests de CARACTERISATION : ils passent avant le
refactoring. Leur valeur est de rester verts pendant que le code bouge. Leur
non-vacuite est prouvee par mutation, pas par un echec initial.
"""

import pytest
from adapters.inference.components.json_extraction import extract_json_object, find_json
from adapters.inference.unified_inference_adapter import UnifiedInferenceAdapter
from core.domain.exceptions import InferenceError

extraire = UnifiedInferenceAdapter._extract_json_object


class TestComportementExistant:
    def test_un_objet_nu(self):
        assert extraire('{"a": 1}') == {"a": 1}

    def test_du_texte_autour_est_tolere(self):
        assert extraire('Voici la reponse : {"a": 1} — voila.') == {"a": 1}

    def test_une_cloture_avec_le_mot_json(self):
        assert extraire('```json\n{"a": 1}\n```') == {"a": 1}

    def test_une_cloture_sans_le_mot_json(self):
        assert extraire('```\n{"a": 1}\n```') == {"a": 1}

    def test_la_cloture_delimite_quand_du_texte_la_suit(self):
        """LE test qui rend le bloc de clotures porteur.

        Les quatre precedents passent AUSSI sans ce bloc : `find("{")` et
        `rfind("}")` retrouvent l'objet a travers les backticks. Verifie par
        mutation — desactiver le bloc ne les faisait pas tomber, ils etaient
        donc vacuous sur ce point.

        Ici la cloture porte : sans elle, `rfind("}")` attrape l'accolade du
        SECOND objet et `json.loads` recoit '{"a": 1}\\n```\\nEt aussi {"b": 2}',
        qui n'est pas du JSON.
        """
        assert extraire('```json\n{"a": 1}\n```\nEt aussi {"b": 2}') == {"a": 1}

    def test_un_objet_imbrique_est_pris_en_entier(self):
        """`find`/`rfind` prennent la plage la plus large, pas la premiere paire."""
        assert extraire('{"a": {"b": 2}}') == {"a": {"b": 2}}

    def test_sans_accolade_ca_leve(self):
        with pytest.raises(InferenceError):
            extraire("desole, je ne sais pas")

    def test_une_accolade_fermante_avant_l_ouvrante_leve(self):
        with pytest.raises(InferenceError):
            extraire("} puis {")


class TestHelperPartage:
    """`find_json` NE LEVE JAMAIS : c'est ce qui permet de remplacer les six
    regex de `google_genai_adapter` sans changer leur contrat.

    Chacun de ces six sites fait `if match:` puis retombe sur un defaut propre.
    Le helper d'`unified`, lui, leve — l'utiliser tel quel aurait converti ces
    replis en exceptions, dont une en `InferenceError` a `:597`.
    """

    def test_rend_l_objet_trouve(self):
        assert find_json('{"a": 1}') == {"a": 1}

    def test_rend_none_plutot_que_de_lever_sur_du_texte(self):
        assert find_json("desole") is None

    def test_rend_none_sur_du_json_malforme(self):
        """Le vrai piege : des accolades sans JSON valide entre elles."""
        assert find_json('{"a": }') is None

    def test_sait_lire_un_tableau(self):
        assert find_json("[1, 2]", array=True) == [1, 2]

    def test_un_tableau_n_est_pas_trouve_en_mode_objet(self):
        assert find_json("[1, 2]") is None

    def test_gere_les_clotures_comme_l_existant(self):
        assert find_json('```json\n{"a": 1}\n```\nEt {"b": 2}') == {"a": 1}

    def test_gere_les_clotures_aussi_pour_les_tableaux(self):
        assert find_json("```json\n[1, 2]\n```\nEt [3]", array=True) == [1, 2]

    def test_la_variante_levante_reste_disponible(self):
        assert extract_json_object('{"a": 1}') == {"a": 1}
        with pytest.raises(InferenceError):
            extract_json_object("rien")
