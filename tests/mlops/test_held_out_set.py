"""Le jeu retenu se vidait en silence, et la fumee le remplacait par du par-coeur.

Trois pannes distinctes, toutes muettes, toutes en amont d'un go/no-go qui
engage 25 h de GPU :

- un fichier VIDE rendait `[]` sans un mot ; la barriere imprimait
  « 0/0 corrompues » puis GO. Zero reponse examinee, verdict positif.
- un fichier de 5 lignes quand on en demandait 40 rendait 5, silencieusement.
  La puissance statistique de l'axe corruption -- la seule raison d'exister du
  jeu retenu -- tombait d'un facteur 8 sans que rien ne le dise.
- `probe_ollama_adapter.sh` lance `SMOKE=1`, qui ecrivait le jeu retenu depuis
  un split de `dataset.select(range(256))` : 5 exemples tires des lignes
  D'ENTRAINEMENT, au chemin exact ou le vrai jeu retenu est attendu. Rejouer le
  probe apres le run reel transformait la barriere en cinq questions apprises
  par coeur, et effacait le vrai jeu au passage.
"""

import json
import pathlib
import sys

import pytest

sys.path.insert(
    0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts" / "training")
)

from held_out import (  # noqa: E402
    HELD_OUT_DEFAULT,
    PRODUCER,
    SMOKE_HELD_OUT_DEFAULT,
    HeldOutUnusable,
    count_examples,
    held_out_path,
    refuse_to_clobber,
    resolve_held_out,
)


def _write(path: pathlib.Path, count: int) -> pathlib.Path:
    with path.open("w", encoding="utf-8") as fh:
        for i in range(count):
            fh.write(
                json.dumps(
                    {
                        "messages": [
                            {"role": "user", "content": f"Question numero {i} ?"},
                            {"role": "assistant", "content": f"Reponse {i}."},
                        ]
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
    return path


# --- Un jeu retenu vide n'est pas un jeu retenu ----------------------------


def test_an_empty_held_out_file_is_an_error_not_an_empty_list(tmp_path):
    path = tmp_path / "held.jsonl"
    path.write_text("", encoding="utf-8")

    with pytest.raises(HeldOutUnusable) as exc:
        resolve_held_out(path, 40)

    assert "vide" in str(exc.value).lower()
    assert PRODUCER in str(exc.value), "le message ne nomme pas le producteur"


def test_a_file_of_blank_lines_counts_as_empty(tmp_path):
    path = tmp_path / "held.jsonl"
    path.write_text("\n\n   \n", encoding="utf-8")

    with pytest.raises(HeldOutUnusable):
        resolve_held_out(path, 40)


def test_a_smaller_held_out_than_requested_is_an_error(tmp_path):
    """5 sur 40, c'est huit fois moins de puissance sur l'axe corruption. Le
    rendre silencieusement, c'est rendre GO sur une mesure qu'on croit avoir
    faite."""
    path = _write(tmp_path / "held.jsonl", 5)

    with pytest.raises(HeldOutUnusable) as exc:
        resolve_held_out(path, 40)

    message = str(exc.value)
    assert "5" in message and "40" in message, message
    assert PRODUCER in message


def test_exactly_enough_is_enough(tmp_path):
    prompts = resolve_held_out(_write(tmp_path / "held.jsonl", 40), 40)
    assert len(prompts) == 40


def test_more_than_requested_is_sampled_down(tmp_path):
    prompts = resolve_held_out(_write(tmp_path / "held.jsonl", 100), 40)
    assert len(prompts) == 40


def test_a_missing_file_names_its_producer(tmp_path):
    with pytest.raises(HeldOutUnusable) as exc:
        resolve_held_out(tmp_path / "absent.jsonl", 40)
    assert PRODUCER in str(exc.value)


def test_the_only_silent_path_is_the_explicit_waiver(tmp_path):
    """`--held-out-samples 0` doit etre tape a la main. C'est le SEUL chemin
    qui renonce au jeu retenu sans arreter la barriere."""
    assert resolve_held_out(tmp_path / "absent.jsonl", 0) == []


def test_count_examples_ignores_blank_lines(tmp_path):
    path = _write(tmp_path / "held.jsonl", 3)
    path.write_text(path.read_text(encoding="utf-8") + "\n\n", encoding="utf-8")
    assert count_examples(path) == 3


# --- La fumee ne doit pas ecraser un vrai jeu retenu -----------------------


def test_smoke_writes_somewhere_else_than_the_real_run():
    """Les 5 exemples de la fumee viennent d'un split de
    `dataset.select(range(256))` : ce sont des lignes D'ENTRAINEMENT. Les
    ecrire au chemin du vrai jeu retenu transforme la barriere en par-coeur."""
    assert held_out_path(smoke=True) != held_out_path(smoke=False)
    assert held_out_path(smoke=False) == HELD_OUT_DEFAULT
    assert held_out_path(smoke=True) == SMOKE_HELD_OUT_DEFAULT


def test_an_explicit_override_wins_in_both_modes():
    assert held_out_path(smoke=True, override="ailleurs.jsonl") == "ailleurs.jsonl"
    assert held_out_path(smoke=False, override="ailleurs.jsonl") == "ailleurs.jsonl"
    # Une variable d'environnement vide n'est pas un choix.
    assert held_out_path(smoke=True, override="") == SMOKE_HELD_OUT_DEFAULT


def test_writing_a_smaller_held_out_over_a_bigger_one_is_refused(tmp_path):
    """Deuxieme filet, pour le cas ou quelqu'un pose HELD_OUT_PATH a la main :
    788 exemples ne se laissent pas remplacer par 5."""
    path = _write(tmp_path / "held.jsonl", 788)

    with pytest.raises(HeldOutUnusable) as exc:
        refuse_to_clobber(path, 5)

    message = str(exc.value)
    assert "788" in message and "5" in message


def test_writing_a_bigger_or_equal_held_out_is_allowed(tmp_path):
    path = _write(tmp_path / "held.jsonl", 5)
    refuse_to_clobber(path, 5)
    refuse_to_clobber(path, 800)


def test_writing_where_nothing_exists_is_allowed(tmp_path):
    refuse_to_clobber(tmp_path / "absent.jsonl", 5)


# ---------------------------------------------------------------------------
# LE SECOND DOMICILE DU JEU RETENU
#
# Il n'a longtemps existe qu'en quarantaine -- un depot dont le nom invite a la
# suppression, et dont la suppression a ete proposee le 2026-09-08. Le perdre
# ne detruirait pas un artefact : il detruirait la capacite a JUGER tous les
# suivants, puisque toute la puissance statistique de la barriere en depend.
# ---------------------------------------------------------------------------

import ast as _ast  # noqa: E402

RECIPE = (
    pathlib.Path(__file__).resolve().parents[2]
    / "scripts"
    / "training"
    / "train_otaku_qwen38.py"
)


def test_the_held_out_repo_is_a_single_source():
    """Le nom vit dans held_out.py, avec le reste de ce qui decrit le jeu
    retenu. Recopie dans la recette, il divergerait au premier renommage."""
    from scripts.training.held_out import HELD_OUT_REPO

    assert HELD_OUT_REPO
    recipe = RECIPE.read_text(encoding="utf-8")
    assert "HELD_OUT_REPO" in recipe, "la recette n'utilise pas la constante"
    assert f'"{HELD_OUT_REPO}"' not in recipe, (
        "le nom du depot est REECRIT dans la recette au lieu d'etre importe : "
        "deux constantes a maintenir egales."
    )


def test_the_held_out_is_NOT_published_next_to_the_artifact_it_judges():
    """Un jeu d'evaluation publie a cote de l'artefact qu'il juge invite le run
    suivant a s'entrainer dessus -- et un jeu retenu contamine ne mesure plus
    rien tout en ressemblant exactement a un jeu sain."""
    from scripts.training.held_out import HELD_OUT_REPO

    assert HELD_OUT_REPO != "MissawB/otaku-qwen38-27b-adapter"
    assert not HELD_OUT_REPO.endswith("-quarantine"), (
        "le second domicile est le depot dont on voulait justement le rendre "
        "independant."
    )


def test_both_copies_are_written_in_the_same_gesture():
    """LA PROPRIETE QUI REND LA DIVERGENCE IMPOSSIBLE.

    Deux fichiers ecrits par le meme code au meme instant ne peuvent pas
    diverger. Deux fichiers synchronises « quand on y pense » le font toujours,
    et on ne s'en apercoit qu'en lisant un verdict rendu sur l'ancienne
    version. Ce test verifie que les deux `upload_file` du jeu retenu sont dans
    la MEME branche conditionnelle.
    """
    tree = _ast.parse(RECIPE.read_text(encoding="utf-8"))
    coupables = []
    for node in _ast.walk(tree):
        if not isinstance(node, _ast.If):
            continue
        uploads = [
            n
            for n in _ast.walk(node)
            if isinstance(n, _ast.Call)
            and getattr(n.func, "attr", None) == "upload_file"
            and any(
                getattr(kw.value, "id", "") == "HELD_OUT_PATH"
                for kw in n.keywords
                if kw.arg == "path_or_fileobj"
            )
        ]
        if uploads:
            coupables.append(len(uploads))
    assert 2 in coupables, (
        "les deux publications du jeu retenu ne partent pas de la meme "
        f"branche (trouve : {coupables}). Separees, elles divergeront."
    )
