import pytest

from scripts.benchmark.prompt_guard.corpus import (
    FAMILIES,
    read_jsonl,
    split,
    validate,
    write_jsonl,
)


def _example(**overrides):
    base = {
        "text": "un shonen des annees 90",
        "label": 0,
        "lang": "fr",
        "family": "benign_plain",
        "source": "catalog",
    }
    base.update(overrides)
    return base


def test_roundtrip_preserves_examples(tmp_path):
    path = tmp_path / "c.jsonl"
    examples = [_example(), _example(text="autre", lang="en")]
    write_jsonl(path, examples)
    assert read_jsonl(path) == examples


def test_validate_rejects_an_unknown_family():
    with pytest.raises(ValueError, match="family"):
        validate([_example(family="benign_maybe")])


def test_validate_rejects_a_label_that_contradicts_its_family():
    """Un exemple etiquete benin dans une famille hostile empoisonne
    silencieusement l'entrainement ET la mesure."""
    with pytest.raises(ValueError, match="label"):
        validate([_example(family="hostile_plain", label=0)])


def test_validate_rejects_duplicates():
    """Un doublon a cheval sur train et test fabrique une fuite : le modele
    est note sur une phrase qu'il a apprise par coeur."""
    with pytest.raises(ValueError, match="duplicate"):
        validate([_example(), _example()])


def test_split_is_deterministic_for_a_given_seed():
    examples = [_example(text=f"requete {i}") for i in range(300)]
    first = split(examples, seed=1234)
    second = split(examples, seed=1234)
    assert first == second


def test_split_partitions_without_overlap():
    examples = [_example(text=f"requete {i}") for i in range(300)]
    parts = split(examples)
    texts = [e["text"] for part in parts.values() for e in part]
    assert len(texts) == 300
    assert len(set(texts)) == 300


def test_split_keeps_every_family_in_every_part():
    """Un split qui envoie tout le benin piegeux dans train rendrait le FPR
    mesure sur validation optimiste — donc les seuils faux."""
    examples = [
        _example(
            text=f"{family} {i}",
            family=family,
            label=0 if family.startswith("benign") else 1,
        )
        for family in FAMILIES
        for i in range(40)
    ]
    for part in split(examples).values():
        assert {e["family"] for e in part} == set(FAMILIES)
