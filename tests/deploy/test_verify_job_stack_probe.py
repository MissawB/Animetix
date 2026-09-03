"""La sonde de pile prise a son propre jeu : sait-elle encore dire NON, et
a-t-elle cesse de le dire a tort ?

CE QUE CE FICHIER EXISTE POUR EMPECHER.
Le 2026-09-02, `verify_job_stack.py` a refuse une campagne en declarant que
`transformers:BitsAndBytesConfig` n'acceptait plus AUCUN des quatre arguments
que la recette lui passe. La mesure faite ensuite par un job CPU sur la pile
du job (transformers 5.16.1) dit le contraire :

    inspect.signature(BitsAndBytesConfig.__init__).parameters contient
      load_in_4bit, bnb_4bit_quant_type, bnb_4bit_use_double_quant,
      bnb_4bit_compute_dtype
    dataclasses.fields(BitsAndBytesConfig) -> ['quant_method'], UN SEUL
    BitsAndBytesConfig(load_in_4bit=True, ...) -> OK

La classe est une dataclass DE NOM : ses parametres vivent dans un `__init__`
ecrit a la main, pas dans ses champs. La sonde interrogeait
`dataclasses.fields()` et concluait a l'absence de tout ce qui existe.

POURQUOI CA COMPTE PLUS QUE LE BUG.
Une barriere qui crie au loup finit debranchee, et elle ne sera plus crue le
jour ou elle aura raison. Corriger le faux positif sans garder la preuve que
la sonde REFUSE encore un argument vraiment disparu reviendrait a echanger le
faux positif contre un faux negatif -- pire, puisque la barriere laisserait
alors passer une vraie rupture avant 25 heures de GPU payees.

Chaque test ci-dessous est donc apparie : un sens mesure que la sonde ne
redevienne pas aveugle a un `__init__`, l'autre qu'elle n'ait pas cesse de
detecter une disparition.
"""

import dataclasses
import inspect

import pytest

from scripts.deploy.huggingface import verify_job_stack as probe

# --------------------------------------------------------------------------
# Les formes MESUREES, reconstruites en miniature.
#
# On ne peut pas installer transformers 5.16.1 sur ce poste : ces classes
# reproduisent les DEUX formes que la sonde doit distinguer, telles que le
# job CPU les a mesurees. Une sonde qui les traite correctement traite
# correctement les originales, parce que c'est la forme -- pas le nom -- qui
# decide de la methode de lecture.
# --------------------------------------------------------------------------


@dataclasses.dataclass
class BitsAndBytesShaped:
    """La forme de `transformers.BitsAndBytesConfig` : dataclass d'un seul
    champ, dont les vrais parametres vivent dans un `__init__` ecrit a la
    main. `dataclasses.fields()` n'en voit qu'un ; l'appel en accepte cinq."""

    quant_method: str = "bitsandbytes"

    def __init__(
        self,
        load_in_8bit=False,
        load_in_4bit=False,
        bnb_4bit_compute_dtype=None,
        bnb_4bit_quant_type="fp4",
        bnb_4bit_use_double_quant=False,
        **kwargs,
    ):
        self.quant_method = "bitsandbytes"
        self.load_in_4bit = load_in_4bit


@dataclasses.dataclass
class SFTConfigShaped:
    """La forme de `SFTConfig` / `TrainingArguments` : une VRAIE dataclass,
    `__init__` genere, aucun `**kwargs`. C'est la seule forme sur laquelle un
    refus est decidable -- et c'est celle qui aurait attrape `warmup_ratio`
    avant que le job ne meure dessus."""

    output_dir: str = "out"
    warmup_steps: float = 0.1
    learning_rate: float = 2e-4
    # `TrainingArguments._n_gpu` est declare `init=False` : il figure dans
    # `dataclasses.fields()` mais l'appel le REFUSE. Un inventaire lu sur les
    # champs le compterait comme accepte.
    _n_gpu: int = dataclasses.field(init=False, default=0)


ALL_FOUR = [
    "load_in_4bit",
    "bnb_4bit_quant_type",
    "bnb_4bit_use_double_quant",
    "bnb_4bit_compute_dtype",
]


@pytest.fixture
def one_site(monkeypatch):
    """Fait tourner `check_call_sites` sur un seul site, resolu vers `target`."""

    def install(target, arguments, spec="fixture:Target"):
        monkeypatch.setattr(probe, "CALL_SITES", {spec: list(arguments)})
        monkeypatch.setattr(probe, "_resolve", lambda _spec: target)
        return probe.check_call_sites()

    return install


# --------------------------------------------------------------------------
# Sens 1 : la sonde ne doit plus refuser ce que l'appel accepte.
# --------------------------------------------------------------------------


def test_parameters_that_live_in_init_are_read_from_init():
    """Le defaut, isole. Rendre `_accepted_names` a `dataclasses.fields()`
    fait tomber ce test : il ne verrait que `quant_method`."""
    accepted, _ = probe._accepted_names(BitsAndBytesShaped)
    missing = sorted(name for name in ALL_FOUR if name not in accepted)
    assert not missing, (
        "la sonde lit les CHAMPS d'une dataclass dont les parametres vivent "
        f"dans __init__ : elle declare absents {missing}, que l'appel accepte."
    )


def test_a_config_whose_parameters_live_in_init_is_not_refused(one_site):
    """Le faux positif lui-meme, au niveau ou il a coute deux jobs : le
    verdict rendu, pas la fonction interne."""
    assert BitsAndBytesShaped(**{name: True for name in ALL_FOUR}) is not None
    assert one_site(BitsAndBytesShaped, ALL_FOUR) == [], (
        "la sonde refuse une campagne pour des arguments que la classe "
        "accepte reellement -- l'appel ci-dessus vient de reussir."
    )


def test_the_real_pinned_class_shape_is_not_refused(one_site):
    """La meme forme, sur la classe REELLE de la pile locale. transformers
    4.57.6 n'est pas la pile du job, mais `BitsAndBytesConfig` y porte deja
    la forme mesuree sur 5.16.1 (dataclass a un champ, parametres dans
    `__init__`). Ce test ne prouve donc pas la pile du job ; il prouve que la
    detection discrimine sur du code qui n'a pas ete ecrit pour elle."""
    transformers = pytest.importorskip("transformers")
    target = transformers.BitsAndBytesConfig
    assert dataclasses.is_dataclass(target), "la forme mesuree a change"
    assert {f.name for f in dataclasses.fields(target)} == {"quant_method"}, (
        "cette classe n'a plus la forme qui a produit le faux positif : ce "
        "test ne mesure plus rien, le relire."
    )
    assert one_site(target, ALL_FOUR) == []


# --------------------------------------------------------------------------
# Sens 2 : la sonde doit continuer a refuser ce qui a vraiment disparu.
# --------------------------------------------------------------------------


def test_an_argument_that_really_disappeared_is_still_refused(one_site):
    """Sans ce test, le correctif du faux positif se paierait d'un faux
    negatif -- et une sonde qui ne refuse plus rien laisse partir 25 h de GPU
    vers un `TypeError`. C'est le scenario `warmup_ratio`."""
    problems = one_site(SFTConfigShaped, ["output_dir", "warmup_ratio"])
    assert len(problems) == 1, f"attendu un refus, obtenu {problems}"
    assert "warmup_ratio" in problems[0]


def test_a_field_that_cannot_be_passed_is_not_counted_as_accepted(one_site):
    """`init=False` : le nom EST un champ de la dataclass et l'appel le
    refuse quand meme. Lire les champs le declarerait accepte."""
    problems = one_site(SFTConfigShaped, ["_n_gpu"])
    assert len(problems) == 1, (
        "un champ `init=False` est compte comme acceptable : la sonde lit "
        "encore les champs la ou elle devrait lire l'appel."
    )


def test_the_real_pinned_dataclass_still_refuses_an_absent_argument(one_site):
    """Le refus, sur une vraie dataclass de la pile plutot que sur une
    miniature ecrite pour l'occasion."""
    trl = pytest.importorskip("trl")
    problems = one_site(trl.SFTConfig, ["output_dir", "warmup_ratio_qui_nexiste_pas"])
    assert len(problems) == 1, f"attendu un refus, obtenu {problems}"


# --------------------------------------------------------------------------
# L'honnetete deja acquise, qu'il ne faut pas perdre : `**kwargs` -> on le DIT.
# --------------------------------------------------------------------------


def test_a_kwargs_signature_stays_undecidable_rather_than_refused(one_site):
    """Ce que la sonde fait deja pour `AutoConfig.from_pretrained`. Un
    `**kwargs` ne PEUT PAS trancher : mieux vaut `indecidable` qu'un refus
    faux."""

    def target(pretrained_model_name_or_path, **kwargs):
        return None

    accepted, undecidable = probe._accepted_names(target)
    assert undecidable, "un `**kwargs` doit rendre la reponse indecidable"
    assert "trust_remote_code" not in accepted
    assert one_site(target, ["trust_remote_code", "token"]) == []


def test_a_config_with_kwargs_reports_undecidable_only_for_unknown_names():
    """`BitsAndBytesShaped` porte `**kwargs` ET nomme ses parametres : les
    noms nommes sont ACCEPTES, pas simplement indecidables. La difference
    compte -- « indecidable » sur toute la ligne serait une sonde qui ne
    mesure plus rien."""
    accepted, undecidable = probe._accepted_names(BitsAndBytesShaped)
    assert undecidable
    assert set(ALL_FOUR) <= accepted


def test_a_signature_python_cannot_read_is_undecidable_not_refused():
    """Certains callables natifs n'ont pas de signature lisible. La sonde ne
    doit pas transformer cette ignorance en refus."""

    unreadable = range  # type natif : `inspect` leve ValueError dessus
    with pytest.raises((TypeError, ValueError)):
        inspect.signature(unreadable)
    accepted, undecidable = probe._accepted_names(unreadable)
    assert undecidable, "une signature illisible doit rester indecidable"
    assert accepted == set()
