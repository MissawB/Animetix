import contextlib
import json
import logging
from io import StringIO

from core.domain.services.swarm.journal import SentinelJournal


def _trace_and_fp():
    from core.domain.services.swarm.debate import (
        AgentVote,
        DebateTrace,
        extract_fingerprint,
    )

    trace = DebateTrace(
        fact="Luffy possède le Gomu Gomu no Mi.",
        media="One Piece",
        # revised=True : cet agent a réellement répondu au tour 2 (et tenu),
        # sinon il ne serait plus compté comme dissident (cf. spec §5).
        votes=(AgentVote("Expert Lore", 0.2, 0.2, 0.9, True),),
        consensus_score=0.74,
        threshold=0.70,
        accepted=True,
    )
    return trace, extract_fingerprint(trace)


def test_une_ligne_jsonl_par_examen(tmp_path):
    from core.domain.services.swarm.journal import SentinelJournal

    path = tmp_path / "sub" / "sentinel.jsonl"
    journal = SentinelJournal(str(path))
    trace, fp = _trace_and_fp()

    journal.record(trace, fp, flipped=True, mode="active")
    journal.record(trace, fp, flipped=False, mode="active")

    lines = path.read_text(encoding="utf-8").strip().split("\n")
    assert len(lines) == 2
    first = json.loads(lines[0])
    assert first["flipped"] is True
    assert first["mode"] == "active"
    assert first["media"] == "One Piece"
    assert first["fingerprint"]["top_dissent_relevance"] == 0.9


def test_le_journal_enregistre_la_decision_pas_seulement_son_application(tmp_path):
    """En mode shadow, `flipped` vaut toujours False — donc une ligne de journal
    qui ne porte que `flipped` ne dit PAS ce que le décideur a décidé. Or c'est
    exactement ce que le mode shadow existe pour accumuler (spec §7/§8) : sans
    `would_flip`, le corpus ne permet même pas de compter combien de fois v1
    aurait renversé, et le passage à `active` resterait indécidable."""
    from core.domain.services.swarm.journal import SentinelJournal

    path = tmp_path / "sentinel.jsonl"
    trace, fp = _trace_and_fp()
    SentinelJournal(str(path)).record(
        trace, fp, flipped=False, would_flip=True, mode="shadow"
    )

    entry = json.loads(path.read_text(encoding="utf-8").strip())
    assert entry["flipped"] is False
    assert entry["would_flip"] is True


def test_le_fait_est_hache_pas_recopie(tmp_path):
    from core.domain.services.swarm.journal import SentinelJournal

    path = tmp_path / "sentinel.jsonl"
    trace, fp = _trace_and_fp()
    SentinelJournal(str(path)).record(trace, fp, flipped=False, mode="shadow")

    entry = json.loads(path.read_text(encoding="utf-8").strip())
    assert "Gomu Gomu" not in json.dumps(entry)
    assert len(entry["fact_hash"]) == 16


def test_un_chemin_impossible_ne_leve_pas(tmp_path):
    from core.domain.services.swarm.journal import SentinelJournal

    # Un fichier là où le journal attend un dossier : l'écriture échouera.
    blocker = tmp_path / "blocker"
    blocker.write_text("x", encoding="utf-8")
    journal = SentinelJournal(str(blocker / "sentinel.jsonl"))
    trace, fp = _trace_and_fp()

    journal.record(trace, fp, flipped=False, mode="active")  # ne doit pas lever


def test_sans_variable_d_environnement_le_chemin_par_defaut_est_utilise(monkeypatch):
    from core.domain.services.swarm.journal import (
        DEFAULT_JOURNAL_PATH,
        SentinelJournal,
    )

    monkeypatch.delenv("SWARM_SENTINEL_JOURNAL", raising=False)

    assert SentinelJournal().path == DEFAULT_JOURNAL_PATH


def test_la_variable_d_environnement_fournit_le_chemin(monkeypatch, tmp_path):
    """Résolu à la CONSTRUCTION, pas à l'import : un chemin relatif au CWD est
    inutilisable sur un système de fichiers en lecture seule (Cloud Run)."""
    from core.domain.services.swarm.journal import SentinelJournal

    chemin = str(tmp_path / "ailleurs" / "sentinel.jsonl")
    monkeypatch.setenv("SWARM_SENTINEL_JOURNAL", chemin)

    assert SentinelJournal().path == chemin


# --- Le journal doit survivre au conteneur ---------------------------------
#
# `SWARM_SENTINEL_JOURNAL=/tmp/swarm_sentinel.jsonl` est pose au deploiement
# depuis le 2026-08-16, donc le journal ECRIT enfin. Mais `/tmp` sur Cloud Run
# est un tmpfs EN RAM attache a l'instance : le fichier meurt a chaque
# scale-down -- a ce niveau de trafic, chaque periode creuse -- et deux
# instances concurrentes tiennent deux journaux disjoints qui ne se rejoignent
# jamais.
#
# Consequence, et c'est le motif meme du mode `shadow` : le corpus durable que
# promet le §7 du design n'existe pas, donc le passage a `active` (§8) reste
# indecidable sur donnees. Les lignes portent pourtant deja `would_flip`, le
# champ qui rendrait le comptage possible -- c'est la DESTINATION qui manque,
# pas la donnee.
#
# Le fichier reste, pour l'inspection locale. La durabilite vient de
# l'emission vers la sortie standard, que Cloud Run remonte dans Cloud Logging
# sans configuration : les lignes survivent a l'instance, sont interrogeables,
# et un sink BigQuery peut etre branche plus tard SANS toucher au code.


def test_le_journal_emet_une_ligne_durable_en_plus_du_fichier(tmp_path):
    trace, fingerprint = _trace_and_fp()
    chemin = tmp_path / "j.jsonl"

    with _lignes_emises() as flux:
        SentinelJournal(path=str(chemin)).record(
            trace, fingerprint, flipped=False, mode="shadow", would_flip=True
        )

    assert flux.getvalue().strip(), (
        "aucune ligne emise : le journal ne survivrait pas au conteneur, "
        "seul le fichier ephemere aurait ete ecrit"
    )
    # « EN PLUS du fichier » : l'emission ne remplace pas l'inspection locale.
    assert chemin.read_text(encoding="utf-8").strip()


@contextlib.contextmanager
def _lignes_emises():
    """Branche un handler sur le logger du journal et rend ce qu'il a recu.

    Un `StreamHandler` plutot que `caplog` : le logger `animetix` porte
    `propagate: False` dans le LOGGING de Django, donc les enregistrements
    n'atteignent jamais le handler racine sur lequel `caplog` s'installe.
    """
    flux = StringIO()
    handler = logging.StreamHandler(flux)
    logger = logging.getLogger("animetix.swarm.sentinel.journal")
    logger.addHandler(handler)
    niveau = logger.level
    logger.setLevel(logging.INFO)
    try:
        yield flux
    finally:
        logger.removeHandler(handler)
        logger.setLevel(niveau)


def test_la_ligne_emise_porte_would_flip_le_champ_qui_decide_du_passage_en_actif(
    tmp_path,
):
    """Sans ce champ, le corpus ne dit pas combien de fois la regle AURAIT
    renverse, et le §8 reste indecidable -- ce que l'emission est justement
    censee rendre possible."""
    trace, fingerprint = _trace_and_fp()

    with _lignes_emises() as flux:
        SentinelJournal(path=str(tmp_path / "j.jsonl")).record(
            trace, fingerprint, flipped=False, mode="shadow", would_flip=True
        )

    charge = json.loads(flux.getvalue().strip().splitlines()[-1])
    assert charge["would_flip"] is True
    assert charge["mode"] == "shadow"
    # Le corps complet, pas un resume : c'est ce qui fait du flux un corpus.
    assert charge["fingerprint"]["top_dissent_relevance"] == 0.9


def test_la_ligne_durable_part_meme_quand_le_fichier_est_inecrivable(tmp_path):
    """Garde de DIRECTION, et le cas reel.

    En production le journal vit sur un systeme de fichiers qui peut refuser
    l'ecriture (Cloud Run est en lecture seule hors `/tmp`). Si l'emission
    etait faite APRES le fichier, le `except` avalerait tout et il ne
    resterait rien -- exactement l'etat qu'on corrige. Une implementation qui
    emet en dernier passe les deux tests ci-dessus et echoue ici.
    """
    trace, fingerprint = _trace_and_fp()
    # Un fichier la ou le journal attend un repertoire : `open()` echoue.
    obstacle = tmp_path / "obstacle"
    obstacle.write_text("", encoding="utf-8")

    with _lignes_emises() as flux:
        SentinelJournal(path=str(obstacle / "j.jsonl")).record(
            trace, fingerprint, flipped=False, mode="shadow", would_flip=True
        )

    assert flux.getvalue().strip(), (
        "l'ecriture fichier a echoue et la ligne durable est partie avec elle : "
        "le journal ne survit toujours pas au conteneur"
    )


def test_la_ligne_sortie_par_la_config_django_est_du_JSON_PUR(monkeypatch, tmp_path):
    """La chaine COMPLETE : reglages Django -> handler -> sortie standard.

    Cloud Run range une ligne de stdout qui est un objet JSON en
    `jsonPayload`, dont chaque champ devient interrogeable. Passee par le
    handler `structured_console` du reste de l'application, la meme ligne
    ressortirait prefixee de « [date] INFO [nom:ligne] [time_ms:0] » : un
    `textPayload` que tout lecteur -- et tout sink BigQuery -- devrait
    eplucher avant de pouvoir le parser.

    Le test applique la VRAIE configuration du projet, pas une reconstruction :
    un reglage juste mais non branche ne sert a rien.
    """
    import logging.config
    import sys

    from django.conf import settings

    capture = StringIO()
    # Avant `dictConfig` : `ext://sys.stdout` est resolu au moment de la
    # configuration, pas a l'emission.
    monkeypatch.setattr(sys, "stdout", capture)
    logging.config.dictConfig(settings.LOGGING)
    try:
        trace, fingerprint = _trace_and_fp()
        SentinelJournal(path=str(tmp_path / "j.jsonl")).record(
            trace, fingerprint, flipped=False, mode="shadow", would_flip=True
        )
        sortie = capture.getvalue().strip()
    finally:
        monkeypatch.undo()
        logging.config.dictConfig(settings.LOGGING)

    assert sortie, "rien n'est sorti sur stdout : la config ne branche pas le journal"
    charge = json.loads(sortie.splitlines()[-1])  # leve si la ligne est prefixee
    assert charge["would_flip"] is True
