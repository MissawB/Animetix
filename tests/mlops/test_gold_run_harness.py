"""Le harnais de run : reprise, fusion des deux passes, rapport partiel.

POURQUOI CES TESTS EXISTENT.
Le dos Ollama ecrit en DEUX passes -- toutes les questions au fine-tune, puis
toutes a la base -- parce que les deux tags pesent 17 Gio chacun sur une carte
de 22 et ne tiennent pas ensemble. Alterner rechargerait un modele 154 fois.

Ce decoupage cree trois facons de perdre des donnees, et toutes sont muettes :

1. Si `load_done` REMPLACE au lieu de fusionner, la seconde passe efface la
   premiere en ecrivant sa propre ligne. Le fichier a l'air complet, les
   reponses du fine-tune ont disparu, et rien ne le signale.
2. Si la seconde passe ne relit pas le fichier, elle repose des questions deja
   repondues -- du GPU paye deux fois.
3. Si le rapport lit une question a moitie repondue, il compare un modele a la
   chaine vide. Tous les scores de l'autre cote montent, et le tableau reste
   parfaitement lisible.
"""

import io
import json
import pathlib
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts" / "training"))

from run_gold_set_comparison import load_done, report, run  # noqa: E402

ENTRIES = [
    {
        "index": 0,
        "query": "Qui a cree Naruto ?",
        "ground_truth": "Masashi Kishimoto a cree Naruto.",
        "expected_entities": ["Masashi Kishimoto"],
        "query_type": "graph",
    },
    {
        "index": 1,
        "query": "Quel studio a fait Cowboy Bebop ?",
        "ground_truth": "Le studio Sunrise a produit Cowboy Bebop.",
        "expected_entities": ["Sunrise"],
        "query_type": "graph",
    },
]


def _two_passes(calls):
    """Un faux dos Ollama : deux passes a un champ, qui note ses appels."""

    def ask_finetune(question):
        calls.append(("finetune", question))
        return (f"reponse courte a {question}",)

    def ask_base(question):
        calls.append(("base", question))
        return (f"reponse longue et detaillee a {question}",)

    return [(("finetune",), ask_finetune), (("base",), ask_base)]


def test_load_done_merges_the_two_halves_of_a_question(tmp_path):
    """LE test central. Deux lignes pour le meme index, une par passe : la
    fusion doit rendre UNE entree qui porte les deux cotes."""
    out = tmp_path / "run.jsonl"
    with out.open("w", encoding="utf-8") as fh:
        fh.write(json.dumps({"index": 0, "query": "q", "finetune": "court"}) + "\n")
        fh.write(json.dumps({"index": 0, "query": "q", "base": "long"}) + "\n")
    done = load_done(str(out))
    assert set(done) == {0}
    assert done[0]["finetune"] == "court"
    assert done[0]["base"] == "long", "la seconde passe a efface la premiere"


def test_a_two_pass_run_asks_every_question_once_per_side(tmp_path):
    out = tmp_path / "run.jsonl"
    calls = []
    assert run(ENTRIES, str(out), _two_passes(calls)) == 0
    assert calls == [
        ("finetune", ENTRIES[0]["query"]),
        ("finetune", ENTRIES[1]["query"]),
        ("base", ENTRIES[0]["query"]),
        ("base", ENTRIES[1]["query"]),
    ], "les passes doivent etre groupees par modele, pas alternees"
    done = load_done(str(out))
    assert len(done) == 2
    for record in done.values():
        assert record["finetune"] and record["base"]


def test_relaunching_a_finished_run_asks_nothing(tmp_path):
    """La reprise doit etre gratuite : relancer apres un run complet ne doit
    pas rallumer le GPU."""
    out = tmp_path / "run.jsonl"
    run(ENTRIES, str(out), _two_passes([]))
    calls = []
    run(ENTRIES, str(out), _two_passes(calls))
    assert calls == []


def test_the_second_pass_resumes_after_an_interrupted_first(tmp_path):
    """Une premiere passe coupee en cours ne doit pas faire reposer au dos les
    questions qu'elle avait deja payees."""
    out = tmp_path / "run.jsonl"
    # Premiere passe seule, sur la seule question 0.
    run(ENTRIES[:1], str(out), _two_passes([])[:1])
    calls = []
    run(ENTRIES, str(out), _two_passes(calls))
    assert ("finetune", ENTRIES[0]["query"]) not in calls, "question 0 repayee"
    assert ("finetune", ENTRIES[1]["query"]) in calls
    assert ("base", ENTRIES[0]["query"]) in calls


def test_the_report_drops_a_half_answered_question(tmp_path, capsys):
    """Comparer un modele a une chaine vide gonflerait tous ses scores, et le
    tableau resterait parfaitement lisible."""
    complete = dict(ENTRIES[0], finetune="Masashi Kishimoto", base="Kishimoto")
    half = dict(ENTRIES[1], finetune="Sunrise", base="")
    assert report([complete, half]) == 0
    out = capsys.readouterr().out
    assert "1 question(s) a moitie repondue(s)" in out
    assert "(1 questions)" in out


def test_the_report_refuses_when_nothing_is_complete(capsys):
    half = dict(ENTRIES[0], finetune="quelque chose", base="")
    assert report([half]) == 1
    assert "Aucune reponse complete" in capsys.readouterr().out


def test_the_written_record_keeps_the_gold_set_metadata(tmp_path):
    """Le rapport decoupe par query_type et par entites attendues : perdre ces
    champs a l'ecriture rendrait le fichier illisible apres coup, alors que le
    GPU est deja paye."""
    out = tmp_path / "run.jsonl"
    run(ENTRIES[:1], str(out), _two_passes([]))
    first = json.loads(io.open(out, encoding="utf-8").readline())
    assert first["expected_entities"] == ["Masashi Kishimoto"]
    assert first["query_type"] == "graph"
    assert first["ground_truth"]
