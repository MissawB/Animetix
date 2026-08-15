"""Le parsing des logprobs etait ecrit trois fois dans la meme classe.

`generate`, `stream_generate` et `astream_generate` portaient le meme bloc.
Verifie au niveau AST plutot qu'au texte (l'indentation et les retours a la
ligne different par construction, `black` reformate selon la profondeur) : les
trois `If` sont IDENTIQUES, 1993 caracteres d'AST chacun.

Ces tests decrivent le contrat du bloc commun, qui n'en avait aucun.
"""

from adapters.inference.unified_inference_adapter import UnifiedInferenceAdapter

parser = UnifiedInferenceAdapter._parse_logprobs


def _choice(contenu):
    return {"logprobs": {"content": contenu}}


class TestParsingDesLogprobs:
    def test_sans_clef_logprobs_rend_none(self):
        assert parser({}) is None

    def test_logprobs_a_none_rend_none(self):
        assert parser({"logprobs": None}) is None

    def test_sans_contenu_rend_none(self):
        """Le garde exige les TROIS conditions : clef, valeur, et `content`."""
        assert parser({"logprobs": {}}) is None

    def test_un_token_simple(self):
        [token] = parser(_choice([{"token": "Bon", "logprob": -0.1}]))
        assert token.token == "Bon"
        assert token.logprob == -0.1
        assert token.top_logprobs is None

    def test_les_alternatives_sont_converties_en_liste_de_dicts(self):
        """Forme imposee par le schema : une liste de {token: logprob}."""
        [token] = parser(
            _choice(
                [
                    {
                        "token": "Bon",
                        "logprob": -0.1,
                        "top_logprobs": [
                            {"token": "Bon", "logprob": -0.1},
                            {"token": "Sal", "logprob": -2.0},
                        ],
                    }
                ]
            )
        )
        assert token.top_logprobs == [{"Bon": -0.1}, {"Sal": -2.0}]

    def test_des_alternatives_vides_ne_produisent_pas_de_liste_vide(self):
        [token] = parser(_choice([{"token": "a", "logprob": -1.0, "top_logprobs": []}]))
        assert token.top_logprobs is None

    def test_plusieurs_tokens_gardent_leur_ordre(self):
        tokens = parser(
            _choice(
                [
                    {"token": "un", "logprob": -0.1},
                    {"token": "deux", "logprob": -0.2},
                ]
            )
        )
        assert [t.token for t in tokens] == ["un", "deux"]

    def test_un_contenu_vide_rend_une_liste_vide_pas_none(self):
        """Distinction qui compte : « pas de logprobs demandes » (None) n'est
        pas « logprobs demandes, aucun token » (liste vide)."""
        assert parser(_choice([])) == []
