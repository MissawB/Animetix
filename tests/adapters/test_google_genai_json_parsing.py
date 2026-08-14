"""Gemini encadre ses reponses ; les regex de cet adaptateur l'ignoraient.

Sept sites extrayaient le JSON par `re.search` (3 sur objet, 4 sur tableau),
sans gerer les clotures ``` — alors qu'`unified` avait deja un helper qui les
gere. Ces tests fixent les DEUX changements de comportement que le partage
apporte, pour qu'ils soient des decisions et non des effets de bord.
"""

from unittest.mock import MagicMock

import pytest
from adapters.inference.google_genai_adapter import GoogleGenAIAdapter


@pytest.fixture
def adapter(mocker):
    mocker.patch("google.genai.Client", return_value=MagicMock())
    return GoogleGenAIAdapter(api_key="k")


def test_une_classification_encadree_reste_lue(adapter, mocker):
    """CARACTERISATION, pas un progres — verifie et corrige.

    Je pensais que la cloture cassait l'extraction : c'est faux. `re.search`
    trouve les accolades A L'INTERIEUR de la cloture. Le bloc de clotures ne
    porte que si du texte a accolades SUIT la cloture. Ce test fige donc l'acquis
    plutot que d'annoncer un gain qui n'existe pas.
    """
    mocker.patch.object(
        adapter,
        "generate_image_description",
        return_value='```json\n{"chat": 0.9, "chien": 0.1}\n```',
    )

    assert adapter.classify_image(b"img", ["chat", "chien"]) == {
        "chat": 0.9,
        "chien": 0.1,
    }


def test_un_reranking_sur_plusieurs_lignes_est_desormais_lu(adapter, mocker):
    """Le vrai progres : ce site n'avait meme pas `re.DOTALL`.

    Un tableau formate sur plusieurs lignes — la sortie naturelle d'un LLM —
    n'etait jamais reconnu, et `rerank_documents` rendait silencieusement
    `[0.0, 0.0]`. Un reranker qui note tout a zero ne reordonne rien : la panne
    est invisible, elle degrade juste la pertinence.
    """
    reponse = MagicMock()
    reponse.text = "Voici les scores :\n[\n  0.8,\n  0.2\n]"
    mocker.patch.object(adapter, "generate", return_value=reponse)

    assert adapter.rerank_documents("q", ["d1", "d2"]) == [0.8, 0.2]


def test_une_classification_illisible_rend_toujours_le_defaut(adapter, mocker):
    """Garde contre la sur-correction : le repli propre au site doit survivre.

    C'est ce que la variante NON LEVANTE protege — le helper levant d'`unified`
    aurait fait remonter une `InferenceError` via le `except` alentour.
    """
    mocker.patch.object(
        adapter, "generate_image_description", return_value="je ne sais pas"
    )

    assert adapter.classify_image(b"img", ["chat"]) == {"chat": 0.0}
