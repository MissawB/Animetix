"""Le VLM local rendait un message d'erreur EN GUISE de description.

`VlmMixin.generate_image_description` attrape tout et rend la chaine
« Échec description locale. » ; `detect_objects` attrape tout et rend `[]`.

Ce n'est pas un detail de journalisation, ca defait une piece que ce depot a
construite exprès. `result_policy.py` s'ouvre sur la question « Un resultat vide
est-il une reponse, ou une panne deguisee en reponse ? » et range
`generate_image_description` dans `EMPTY_IS_FAILURE` : « un vide ici est une
panne deguisee : on passe au moteur suivant, et on leve `InferenceError` si
aucun ne sert ».

Mais `is_empty` mesure la TAILLE -- volontairement, pour ne pas confondre `0.0`
ou `False` avec une absence. « Échec description locale. » fait 25 caracteres :
la politique la lit donc comme un SUCCES, `_fallback_call` s'arrete au premier
moteur, et ni le brain ni Gemini ne sont jamais consultes. Le message d'erheur
part ensuite dans ce qui consomme des descriptions.

La convention du depot est pourtant claire ailleurs :
`GoogleGenAIVision.generate_image_description` leve `InferenceError`, et les
deux endpoints du brain sont enveloppes de `@handle_brain_errors` qui traduit
une exception en 500 -- que le client relit comme un echec, donc la chaine
bascule. `VlmMixin` etait le seul a avaler.

Ces tests utilisent le VRAI mixin, avec de vrais octets invalides pour le faire
echouer : c'est un televersement corrompu, pas un montage. Et le point mesure
n'est pas « une exception est levee » mais « la chaine consulte le moteur
suivant » -- ce que l'utilisateur constate.
"""

import pytest
from adapters.inference.fallback_adapter import FallbackInferenceAdapter
from adapters.inference.vlm_mixin import VlmMixin
from core.domain.exceptions import InferenceError
from core.ports.inference_port import InferencePort

# Des octets qui ne sont pas une image : `Image.open` leve des la premiere ligne
# du `try`. Aucun patch, aucun modele charge.
PAS_UNE_IMAGE = b"ceci n'est pas une image"


class _Base(InferencePort):
    """`InferencePort` concret et NON-mock : la detection de capacites de
    `FallbackInferenceAdapter` ignore explicitement les mocks, donc un
    `MagicMock` ne serait jamais enregistre comme moteur."""

    def __init__(self, nom="Faux", online=True):
        super().__init__()
        self._nom = nom
        self._online = online
        self.appels = []

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)

    def health_check(self):
        return {"status": "online" if self._online else "offline"}

    def _log_usage(self, *args, **kwargs):
        pass

    # Les trois abstraites d'`InferencePort`, sans quoi la classe n'est pas
    # instanciable. Elles levent : aucun de ces tests ne passe par le texte.
    def generate(self, prompt, system_prompt="sys", **kwargs):
        raise NotImplementedError

    def stream_generate(self, prompt, system_prompt="sys", **kwargs):
        raise NotImplementedError

    def get_text_embedding(self, text):
        raise NotImplementedError


class VlmLocal(VlmMixin, _Base):
    """Le vrai mixin par-dessus un port concret.

    `VlmMixin` en PREMIER dans les bases : sinon les implementations abstraites
    d'`InferencePort` gagneraient la resolution et on ne testerait plus le
    mixin.
    """


class MoteurQuiMarche(_Base):
    def generate_image_description(self, image_data, prompt=""):
        self.appels.append(prompt)
        return "Une jeune fille sous un cerisier en fleurs."

    def detect_objects(self, image_data, candidate_queries, model_id=None):
        self.appels.append(candidate_queries)
        return [{"label": "katana", "score": 0.91, "box": [0, 0, 10, 10]}]


def test_un_echec_du_VLM_local_laisse_la_chaine_essayer_le_suivant():
    """Le point qui compte : l'utilisateur doit recevoir la description du
    moteur qui marche, pas le message d'echec de celui qui a rate."""
    local, distant = VlmLocal("local"), MoteurQuiMarche("distant")
    chaine = FallbackInferenceAdapter([local, distant])

    description = chaine.generate_image_description(PAS_UNE_IMAGE, "Décris.")

    assert description == "Une jeune fille sous un cerisier en fleurs.", (
        "la chaine s'est arretee sur l'echec du VLM local au lieu de basculer ; "
        f"elle a rendu {description!r}"
    )
    assert distant.appels, "le moteur suivant n'a jamais ete consulte"


def test_le_message_d_echec_n_est_jamais_servi_comme_description():
    """Garde separee, et pas redondante : elle tient meme si la chaine change de
    forme. « Échec description locale. » ne doit atteindre AUCUN consommateur --
    ni un index, ni un ecran."""
    chaine = FallbackInferenceAdapter([VlmLocal("local"), MoteurQuiMarche("distant")])

    description = chaine.generate_image_description(PAS_UNE_IMAGE)

    assert "Échec" not in description
    assert "chec description locale" not in description


def test_une_detection_qui_echoue_laisse_la_chaine_essayer_le_suivant():
    """`detect_objects` rendait `[]`, que la politique lit comme « aucun objet
    trouve » -- une reponse legitime. La chaine s'arretait donc, et une panne
    locale se presentait comme un constat d'absence."""
    local, distant = VlmLocal("local"), MoteurQuiMarche("distant")
    chaine = FallbackInferenceAdapter([local, distant])

    objets = chaine.detect_objects(PAS_UNE_IMAGE, ["katana", "mecha"])

    assert objets == [{"label": "katana", "score": 0.91, "box": [0, 0, 10, 10]}], (
        f"la chaine a rendu {objets!r} : une panne locale s'est fait passer pour "
        "une absence d'objets"
    )


def test_le_mixin_leve_plutot_que_de_rendre_une_sentinelle():
    """Au niveau du mixin lui-meme, pour que le contrat soit lisible sans
    dérouler toute la chaine. Meme convention que `GoogleGenAIVision`."""
    local = VlmLocal("local")

    with pytest.raises(InferenceError):
        local.generate_image_description(PAS_UNE_IMAGE)

    with pytest.raises(InferenceError):
        local.detect_objects(PAS_UNE_IMAGE, ["katana"])


def test_une_vraie_absence_d_objets_reste_une_reponse():
    """GARDE DE DIRECTION, et elle est indispensable.

    Le correctif ne doit PAS devenir « lever des que c'est vide ». `[]` est
    range dans `DEFAULT_WHEN_EXHAUSTED` de `result_policy` precisement parce que
    « aucun objet trouve » est une reponse legitime. Une detection qui ABOUTIT
    sur zero objet doit donc rendre `[]` sans lever -- sinon on remplace une
    fausseté silencieuse par une panne inventee.
    """

    class DetecteurVide(VlmMixin, _Base):
        """Le pipeline tourne et ne trouve rien : chemin de SUCCES."""

        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            self._detector_pipeline = lambda img, **kwargs: []

    import io

    from PIL import Image

    tampon = io.BytesIO()
    Image.new("RGB", (8, 8), (10, 20, 30)).save(tampon, format="PNG")

    assert DetecteurVide("vide").detect_objects(tampon.getvalue(), ["katana"]) == []
