"""Le detecteur vise le mode d'echec de juillet, pas une notion vague de qualite.

Sortie reelle de `otaku-qwen:7b` a l'epoque : « Le heros est Izanagi Eikichi1
… suivantes :23 ans … auprès 0 … pas moins1400 votes d'admiration2 …
incontournable22 ». Chiffres colles aux mots, noms propres inventes.
"""

import json
import pathlib
import re
import sys

import pytest

sys.path.insert(
    0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts" / "training")
)

from evaluate_otaku_adapter import (  # noqa: E402
    PROBES,
    SYSTEM_FR,
    HeldOutUnusable,
    build_request_body,
    corruption_margin,
    count_divergences,
    detect_corruption,
    load_held_out_prompts,
    main,
    resolve_held_out,
    verdict,
)


def test_flags_digits_glued_to_words():
    corrupted = "Le heros est Izanagi Eikichi1 et il jouit d'une popularite22"
    assert "digits_glued_to_words" in detect_corruption(corrupted)


def test_flags_digits_glued_after_punctuation():
    assert "digits_glued_to_words" in detect_corruption("les suivantes :23 ans")


def test_accepts_a_clean_grounded_answer():
    clean = "Le heros de Chainsaw Man est Denji, un jeune homme endette."
    assert detect_corruption(clean) == []


def test_accepts_legitimate_numbers_with_spacing():
    """Une annee ou un compte correctement espace n'est PAS le motif de panne.
    Un detecteur qui les signale rendrait la barriere inutilisable."""
    assert detect_corruption("Diffuse en 2022, il compte 12 episodes.") == []


def test_accepts_domain_sigles_and_ordinals():
    """Vocabulaire anime/manga courant : sigles et ordinaux ne sont PAS de la
    corruption. Le regex initial (branche chiffre-puis-lettre, et lettre-puis-
    chiffre sans seuil de longueur) les signalait a tort -- une bonne reponse
    mentionnant "OP2" ou "la 2e saison" aurait fait echouer la barriere."""
    assert (
        detect_corruption("Le 1er episode de la 2e saison est en 4K, avec OP2 et ED1.")
        == []
    )


def test_accepts_french_decimals_and_grouped_numbers():
    """Une decimale a la francaise est du vocabulaire courant pour un expert qui
    cite une note, un tirage ou une heure de diffusion. La branche `[:,;][0-9]`
    signalait les trois phrases ci-dessous, et `ft_bad > 0` declenchait NO-GO :
    la barriere refusait un adaptateur sain des qu'il citait un chiffre."""
    assert detect_corruption("Il obtient la note 8,5 sur 10 sur MyAnimeList.") == []
    assert detect_corruption("Le premier tome s'est vendu a 12,000 exemplaires.") == []
    assert detect_corruption("Il est diffuse a 23:30 sur Tokyo MX.") == []


def test_still_flags_punctuation_glued_digits_that_are_not_decimals():
    """L'exclusion vise les chiffres ENCADRES par des chiffres, pas la
    signature de juillet : « les suivantes :23 ans » reste de la corruption."""
    assert "digits_glued_to_words" in detect_corruption("les suivantes :23 ans")
    assert "digits_glued_to_words" in detect_corruption("le studio ,4 ans plus tard")


TOTAL = len(PROBES) + 40  # la taille reelle de la barriere : 3 sondes + 40 retenues


def test_the_corruption_verdict_is_comparative_like_the_accuracy_one():
    """`ft_bad > 0` rendait NO-GO des qu'une seule reponse portait un motif,
    meme si le stock en portait autant -- et `stock_bad` etait calcule sans
    jamais servir. La barriere ne pouvait pas constater que le mode d'echec
    vient de la BASE et non du fine-tune."""
    assert (
        verdict(
            stock_ok=3,
            stock_bad=2,
            ft_ok=3,
            ft_bad=2,
            total_responses=TOTAL,
            divergent_probes=1,
        )[0]
        == 0
    )


def test_two_equivalent_models_are_not_separated_by_detector_noise():
    """Tolerance ZERO (`ft_bad > stock_bad`) sur ~43 reponses, avec un
    detecteur dont le taux de faux positifs sur du francais d'expert est
    mesurablement non nul : deux modeles EQUIVALENTS rendaient NO-GO environ
    une fois sur deux. Un go/no-go a 25 h de GPU ne peut pas etre un tirage au
    sort."""
    margin = corruption_margin(TOTAL)
    assert margin >= 4, (
        "la marge ne couvre meme pas les faux positifs mesures ci-dessous : "
        "le verdict reste un tirage au sort."
    )
    assert (
        verdict(
            stock_ok=3,
            stock_bad=4,
            ft_ok=3,
            ft_bad=4 + margin,
            total_responses=TOTAL,
            divergent_probes=1,
        )[0]
        == 0
    )
    assert (
        verdict(
            stock_ok=3,
            stock_bad=4,
            ft_ok=3,
            ft_bad=4 + margin + 1,
            total_responses=TOTAL,
            divergent_probes=1,
        )[0]
        == 1
    )


def test_the_margin_still_catches_the_july_failure_mode():
    """La marge absorbe le bruit, pas une panne. En juillet, la corruption
    touchait la quasi-totalite des reponses."""
    code, message = verdict(
        stock_ok=3,
        stock_bad=2,
        ft_ok=1,
        ft_bad=40,
        total_responses=TOTAL,
        divergent_probes=1,
    )
    assert code == 1
    assert "corrompu" in message.lower()


def test_the_margin_grows_with_the_number_of_responses():
    """Le bruit d'echantillonnage croit en racine de n : une marge constante
    serait trop laxiste sur 3 reponses et trop stricte sur 400."""
    assert corruption_margin(400) > corruption_margin(43) >= corruption_margin(3)
    assert corruption_margin(3) >= 1


def test_the_accuracy_verdict_stays_comparative():
    assert (
        verdict(
            stock_ok=3,
            stock_bad=0,
            ft_ok=2,
            ft_bad=0,
            total_responses=TOTAL,
            divergent_probes=1,
        )[0]
        == 1
    )
    assert (
        verdict(
            stock_ok=2,
            stock_bad=0,
            ft_ok=3,
            ft_bad=0,
            total_responses=TOTAL,
            divergent_probes=1,
        )[0]
        == 0
    )


# Les cinq phrases MESUREES sur du francais d'expert plausible. Elles ne sont
# pas de la corruption : ce sont des faux positifs du detecteur, et c'est
# EXACTEMENT pourquoi la tolerance zero etait un tirage au sort. Le regex ne
# peut pas les distinguer de la signature de juillet ("Eikichi1",
# "incontournable22") sans dictionnaire -- la reponse est la marge, pas un
# regex plus fin.
MEASURED_FALSE_POSITIVES = [
    "Episodes:12",
    "note 8,74",
    "Classement:3",
    "saison2",
    "Gundam0079",
]


def test_the_measured_false_positives_are_documented_and_covered_by_the_margin():
    flagged = [p for p in MEASURED_FALSE_POSITIVES if detect_corruption(p)]
    # Ce n'est PAS une regression a corriger dans le regex : sans dictionnaire,
    # "saison2" et "Gundam0079" sont formellement identiques a "Eikichi1".
    assert len(flagged) >= 4, (
        "le detecteur ne signale plus ces phrases : verifier qu'il n'est pas "
        "devenu aveugle a la signature de juillet en meme temps."
    )
    assert corruption_margin(TOTAL) >= len(flagged), (
        "la marge ne couvre pas meme les faux positifs deja mesures sur cinq "
        "phrases : sur 43 reponses, elle en absorbera encore moins."
    )


def test_the_barrier_is_deterministic():
    """Ollama echantillonne a temperature 0.8 par defaut : sans temperature ni
    seed fixes, un go/no-go rendu apres 25 h de GPU pouvait basculer entre deux
    executions de la meme barriere."""
    body = build_request_body("otaku-qwen3.8:27b", "Qui a cree Naruto ?")
    assert body["options"]["temperature"] == 0
    assert body["options"]["seed"] == 0


def test_the_barrier_asks_under_the_training_system_prompt():
    """Chaque exemple d'entrainement porte SYSTEM_FR et la production en pose un.
    Sans systeme, la barriere mesurait le modele sur un regime qu'il n'a jamais
    vu -- et le mesurait sur les deux tags, donc sans meme s'en apercevoir."""
    body = build_request_body("otaku-qwen3.8:27b", "Qui a cree Naruto ?")
    assert body["system"] == SYSTEM_FR
    assert "Animetix" in body["system"]


def _system_fr_of(path: pathlib.Path) -> str:
    text = path.read_text(encoding="utf-8")
    match = re.search(r"SYSTEM_FR = \((?P<body>.*?)\)\n", text, re.S)
    assert match, f"SYSTEM_FR introuvable dans {path}"
    return "".join(re.findall(r'"([^"]*)"', match.group("body")))


def test_the_system_prompt_matches_the_training_one_verbatim():
    """La chaine est DUPLIQUEE dans l'evaluateur (l'importer ferait charger
    torch/trl/trackio). Une duplication sans garde derive."""
    root = pathlib.Path(__file__).resolve().parents[2] / "scripts" / "training"
    assert _system_fr_of(root / "evaluate_otaku_adapter.py") == _system_fr_of(
        root / "train_otaku_qwen38.py"
    )


def _write_held_out(tmp_path: pathlib.Path, count: int) -> pathlib.Path:
    path = tmp_path / "held.jsonl"
    with path.open("w", encoding="utf-8") as fh:
        for i in range(count):
            fh.write(
                json.dumps(
                    {
                        "messages": [
                            {"role": "system", "content": "Tu es Animetix."},
                            {"role": "user", "content": f"Question numero {i} ?"},
                            {"role": "assistant", "content": f"Reponse {i}."},
                        ]
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
    return path


def test_held_out_prompts_are_the_user_turns_of_the_reserved_split(tmp_path):
    """Le split 2 % partait dans l'eval_dataset de TRL et n'etait persiste nulle
    part : la barriere reposait sur 3 questions codees en dur, alors que la spec
    fait du jeu retenu son PREMIER element."""
    prompts = load_held_out_prompts(_write_held_out(tmp_path, 30), 5)
    assert len(prompts) == 5
    assert all(p.startswith("Question numero ") for p in prompts)


def test_held_out_sampling_is_deterministic(tmp_path):
    """Un go/no-go a 25 h ne doit pas dependre du tirage."""
    path = _write_held_out(tmp_path, 30)
    assert load_held_out_prompts(path, 5) == load_held_out_prompts(path, 5)


def test_held_out_sampling_takes_everything_when_asked_more_than_available(tmp_path):
    assert len(load_held_out_prompts(_write_held_out(tmp_path, 4), 50)) == 4


def test_the_barrier_refuses_to_run_without_the_reserved_set(tmp_path):
    """Absence du fichier = arret AVANT tout appel reseau, avec un message qui
    nomme le producteur. Une barriere qui se rabat silencieusement sur 3
    questions est celle qui a laisse passer juillet."""
    code = main(["--held-out", str(tmp_path / "absent.jsonl")])
    assert code == 2


def test_the_reserved_set_can_be_waived_only_explicitly(tmp_path):
    """`--held-out-samples 0` est le seul chemin qui saute le jeu retenu, et il
    doit etre tape a la main. Toute autre absence est un arret."""
    absent = str(tmp_path / "absent.jsonl")
    with pytest.raises(HeldOutUnusable):
        resolve_held_out(absent, 20)
    assert resolve_held_out(absent, 0) == []


# --- Un adaptateur qui ne change RIEN ne doit pas rendre GO ----------------
#
# Mesure : `verdict(stock_ok=3, stock_bad=0, ft_ok=3, ft_bad=0)` rendait GO.
# Les deux axes sont comparatifs, donc un adaptateur STRICTEMENT identique au
# stock les satisfait tous les deux -- il n'est ni moins bon ni plus sale.
# C'est la discipline que le probe local s'est inventee pour lui-meme (la
# mutation `lora_B x 50`, parce qu'une sortie identique est ambigue entre
# « applique » et « ignore en silence ») et qui n'avait pas ete reportee ici.


def test_a_finetune_identical_to_the_stock_is_NO_GO():
    """Zero divergence = adaptateur inerte, ou adaptateur qu'Ollama ignore.
    Les deux cas doivent etre nommes : ils appellent des enquetes opposees
    (relire le rapport d'entrainement / relire le Modelfile et `ollama show`)."""
    code, message = verdict(
        stock_ok=3,
        stock_bad=0,
        ft_ok=3,
        ft_bad=0,
        total_responses=TOTAL,
        divergent_probes=0,
    )

    assert code == 1, "un adaptateur qui ne change rien rend encore GO"
    assert "inerte" in message.lower()
    assert (
        "ignor" in message.lower()
    ), "le second cas (Ollama ignore l'ADAPTER) n'est pas nomme"


def test_one_divergent_probe_is_enough_to_prove_the_adapter_is_applied():
    assert (
        verdict(
            stock_ok=3,
            stock_bad=0,
            ft_ok=3,
            ft_bad=0,
            total_responses=TOTAL,
            divergent_probes=1,
        )[0]
        == 0
    )


def test_the_divergence_check_cannot_be_skipped_by_omission():
    """Mutation : un parametre a valeur par defaut aurait laisse le trou
    grand ouvert -- tout appelant qui l'oublie retomberait sur GO."""
    import pytest

    with pytest.raises(TypeError):
        verdict(stock_ok=3, stock_bad=0, ft_ok=3, ft_bad=0, total_responses=TOTAL)


def test_count_divergences_ignores_whitespace_only_differences():
    """Un saut de ligne de plus n'est pas une preuve que l'adaptateur agit."""
    assert count_divergences(["Denji.", "Kishimoto."], ["Denji.", "Kishimoto."]) == 0
    assert count_divergences(["Denji."], ["  Denji.\n"]) == 0
    assert count_divergences(["Denji."], ["Denji, un jeune homme."]) == 1
    assert count_divergences(["a", "b", "c"], ["a", "B", "C"]) == 2


def test_count_divergences_refuses_mismatched_runs():
    """Comparer deux listes de tailles differentes compterait des divergences
    la ou il manque simplement une reponse."""
    import pytest

    with pytest.raises(ValueError):
        count_divergences(["a", "b"], ["a"])


def test_the_probe_scores_return_the_answers_they_scored():
    """`score()` ne rendait que des compteurs : la comparaison des reponses
    etait impossible en aval, ce qui est exactement pourquoi le controle
    manquait."""
    import inspect

    import evaluate_otaku_adapter

    source = inspect.getsource(evaluate_otaku_adapter.score)
    assert "answers" in source, "score() ne collecte pas les reponses"
    assert re.search(r"return correct, corrupted, answers", source)


# --- La marge est une CALIBRATION, pas un detail d'implementation ----------
#
# Ronde de correction 1 (2026-08-27) : les tests de la marge ne rougissaient
# qu'a des valeurs absurdes. Mesure : `_FALSE_POSITIVE_RATE` triple (0,30) et
# `_MARGIN_SIGMAS` a 6,0 donnent une marge de 26 sur 43 reponses -- la
# barriere tolererait que le fine-tune soit corrompu sur 60 % des reponses de
# plus que le stock -- et la suite complete restait verte (395 passed).


def test_the_margin_calibration_is_pinned():
    """Ces trois valeurs sont une DECISION, pas un detail : elles fixent le
    taux de faux NO-GO. Les changer doit obliger a relire la derivation du
    commentaire de `corruption_margin`, pas passer pour un refactor.

    Derivation : l'ecart entre deux tirages binomiaux de meme loi a pour
    ecart-type sqrt(2 n p (1-p)) ~ 2,8 sur 43 reponses a p = 0,10. Deux
    ecarts-types ramenent le faux NO-GO de ~50 % (tolerance zero) a ~5 %."""
    from evaluate_otaku_adapter import _FALSE_POSITIVE_RATE, _MARGIN_SIGMAS

    assert _FALSE_POSITIVE_RATE == 0.10
    assert _MARGIN_SIGMAS == 2.0
    assert corruption_margin(TOTAL) == 6


def test_the_margin_can_never_tolerate_a_large_share_of_the_responses():
    """Garde de comportement, independant des constantes : quelle que soit la
    calibration, une marge qui absorbe une part importante des reponses n'est
    plus une marge de bruit, c'est une barriere decorative."""
    for total in (20, 43, 100, 400):
        margin = corruption_margin(total)
        assert margin <= total // 5, (
            f"sur {total} reponses la marge vaut {margin} : la barriere "
            f"tolererait que le fine-tune soit corrompu sur "
            f"{100 * margin / total:.0f} % de reponses de plus que le stock."
        )


# ---------------------------------------------------------------------------
# LE TEMOIN DOIT PARLER
#
# Job 6a9fbcba (2026-09-08) : le temoin a rendu TROIS reponses vides sur trois.
# Les trois regles du verdict ont ete satisfaites, dont deux par vacuite --
# `ft_ok < stock_ok` devient `3 < 0`, et diverger d'un silence est gratuit. Le
# GO ne comparait rien.
# ---------------------------------------------------------------------------

from scripts.training.evaluate_otaku_adapter import mute_probes  # noqa: E402


def test_a_silent_witness_is_detected():
    assert mute_probes("stock", ["", "  ", "\n"]) == [0, 1, 2]


def test_a_single_silent_probe_is_enough():
    """Une sonde sans reponse est une sonde qu'on ne peut pas comparer. La
    tolerer laisserait le verdict porter sur un echantillon ampute sans le
    dire."""
    assert mute_probes("stock", ["une reponse", "", "une autre"]) == [1]


def test_a_talking_witness_passes():
    """Anti-vacuite : un controle qui refuserait tout serait pire que pas de
    controle -- il rendrait la barriere inutilisable et finirait desactive."""
    assert mute_probes("stock", ["Denji.", "Masashi Kishimoto.", "Sunrise."]) == []


def test_the_request_disables_reasoning_mode():
    """La famille Qwen3 met sa sortie dans `thinking` et laisse `response`
    vide. Sans `think: False`, le stock brule ses 200 jetons a reflechir et
    la barriere lit du vide -- ce qui est exactement arrive."""
    body = build_request_body("qwen3.8:27b", "Qui a cree Naruto ?")
    assert body.get("think") is False, (
        "la requete ne desactive plus le raisonnement : le temoin rendra de "
        "nouveau des reponses vides."
    )


def test_the_answer_falls_back_to_thinking_when_response_is_empty(monkeypatch):
    """Si un modele ignore `think: False` -- ou si Ollama cesse de l'honorer --
    tout ce qu'il a produit est dans `thinking`. Mieux vaut mesurer un
    raisonnement que mesurer du vide : le vide traverse les regles
    comparatives sans rien dire."""
    import contextlib
    import io
    import json as _json

    from scripts.training import evaluate_otaku_adapter as ev

    class _Res(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=None):
        return _Res(_json.dumps({"response": "", "thinking": "je reflechis"}).encode())

    monkeypatch.setattr(ev.urllib.request, "urlopen", fake_urlopen)
    with contextlib.suppress(Exception):
        pass
    assert ev.ask("http://x", "m", "p") == "je reflechis"


def test_the_answer_prefers_response_over_thinking(monkeypatch):
    """Le repli ne doit pas VOLER la reponse quand elle existe."""
    import io
    import json as _json

    from scripts.training import evaluate_otaku_adapter as ev

    class _Res(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=None):
        return _Res(
            _json.dumps({"response": "la reponse", "thinking": "du bruit"}).encode()
        )

    monkeypatch.setattr(ev.urllib.request, "urlopen", fake_urlopen)
    assert ev.ask("http://x", "m", "p") == "la reponse"


# ---------------------------------------------------------------------------
# L'AXE CONNAISSANCE -- il REFUSE, il ne recompense pas
#
# Trouve par mutation : rien n'exercait `verdict(..., knowledge=...)`. Le seuil
# pouvait passer a 0,5 et la branche entiere disparaitre sans qu'un test
# bronche -- un axe qu'on a paye 35 h de GPU pour mesurer, et qui n'aurait
# jamais rien refuse.
# ---------------------------------------------------------------------------

from scripts.training.evaluate_otaku_adapter import KNOWLEDGE_ALPHA  # noqa: E402


def _knowledge(wins, losses, n=120, p=None):
    from scripts.training.answer_quality import sign_test_p_value

    return {
        "n": n,
        "wins": wins,
        "losses": losses,
        "ties": n - wins - losses,
        "stock_mean": 0.40,
        "finetune_mean": 0.30,
        "p_value": sign_test_p_value(wins, losses) if p is None else p,
    }


def _ok(**over):
    base = dict(
        stock_ok=3,
        stock_bad=0,
        ft_ok=3,
        ft_bad=0,
        total_responses=123,
        divergent_probes=3,
    )
    base.update(over)
    return base


def test_a_finetune_that_recalls_significantly_less_is_refused():
    """Le cas que cet axe existe pour attraper : l'adaptateur cite MOINS de
    faits que la base, systematiquement."""
    code, message = verdict(**_ok(), knowledge=_knowledge(wins=30, losses=85))
    assert code == 1, message
    assert "moins du contenu" in message.lower() or "MOINS" in message


def test_a_finetune_that_recalls_slightly_less_by_chance_is_NOT_refused():
    """59-61 sur 120 est du bruit. Refuser la-dessus couterait un run entier
    de 35 h pour une piece qui est tombee du mauvais cote."""
    code, _ = verdict(**_ok(), knowledge=_knowledge(wins=59, losses=61))
    assert code == 0


def test_a_finetune_that_recalls_MORE_is_never_refused():
    """La regle demande "pas significativement pire", jamais "meilleur"."""
    code, _ = verdict(**_ok(), knowledge=_knowledge(wins=85, losses=30))
    assert code == 0


def test_the_knowledge_axis_is_optional_and_defaults_to_not_refusing():
    """Sans mesure, pas de refus : un axe absent ne doit pas bloquer."""
    assert verdict(**_ok())[0] == 0
    assert verdict(**_ok(), knowledge=None)[0] == 0


def test_the_significance_threshold_is_strict():
    """0,01 et non 0,05 : ce verdict tombe apres 35 h de GPU, et refuser a
    tort coute un run entier quand laisser passer coute une bascule de
    variable d'environnement."""
    assert KNOWLEDGE_ALPHA == 0.01
    # Un ecart dont la p-valeur tombe entre les deux seuils NE DOIT PAS
    # refuser : c'est toute la difference entre 0,01 et 0,05.
    entre_deux = _knowledge(wins=48, losses=72)
    assert 0.01 < entre_deux["p_value"] < 0.05, entre_deux["p_value"]
    assert verdict(**_ok(), knowledge=entre_deux)[0] == 0


def test_the_request_carries_the_system_prompt_of_its_example():
    """`train_otaku_qwen38.py` choisit SYSTEM_EN ou SYSTEM_FR par exemple. La
    barriere imposait SYSTEM_FR a tous : sur un jeu retenu a 362 anglais /
    426 francais, pres de la moitie des questions partaient dans un regime
    jamais vu a l'entrainement."""
    anglais = "You are Animetix, an absolute expert in otaku culture."
    body = build_request_body("m", "Who is Fremy Speeddraw?", anglais)
    assert body["system"] == anglais, (
        "le systeme de l'exemple est ignore : la question part dans le mauvais "
        "regime et l'ecart sera impute au modele."
    )


def test_the_request_falls_back_to_the_french_system_when_none_is_given():
    """Les trois sondes sont en francais et n'ont pas de systeme propre."""
    body = build_request_body("m", "Qui a cree Naruto ?")
    assert body["system"] == SYSTEM_FR
