"""Les règles du salon Sketchix, sans I/O : chrono serveur, fenêtre de grâce,
fin de manche, classement, passage en final."""

from core.domain.services import sketchix_room as sr


def _subject():
    return {"kind": "character", "title": "T", "image": "i", "external_id": "1"}


def _room(state="drawing", rounds=3, index=1, ends_at=100.0):
    room = sr.fresh_room()
    room["host"] = "h"
    room["players"] = {
        "h": {"name": "Host", "channel": "c1", "user_id": 1, "total_score": 0},
        "g": {"name": "Guest", "channel": "c2", "user_id": None, "total_score": 0},
    }
    room["settings"]["rounds"] = rounds
    room["state"] = state
    room["round"] = sr.new_round(index, _subject(), ends_at - 60, 60)
    return room


def test_fresh_room_defaults():
    room = sr.fresh_room()
    assert room["state"] == "lobby"
    assert room["settings"] == sr.DEFAULT_SETTINGS
    assert room["round"] is None and room["history"] == []


def test_normalize_settings_keeps_valid_and_falls_back():
    cur = dict(sr.DEFAULT_SETTINGS)
    out = sr.normalize_settings(
        {"difficulty": "Hard", "round_seconds": 90, "rounds": 5}, cur
    )
    assert out == {
        "difficulty": "Hard",
        "round_seconds": 90,
        "rounds": 5,
        "mode": "ai",
        "style": "character",
        "hardcore": False,
    }
    out = sr.normalize_settings(
        {"difficulty": "Nope", "round_seconds": 7, "rounds": 99}, cur
    )
    assert out == sr.DEFAULT_SETTINGS


def test_normalize_settings_partial_update_keeps_current():
    """Missing keys in raw should preserve current values, not reset to defaults."""
    cur = {"difficulty": "Hard", "round_seconds": 90, "rounds": 5}
    out = sr.normalize_settings({"rounds": 4}, cur)
    assert out == {"difficulty": "Hard", "round_seconds": 90, "rounds": 4}


def test_normalize_settings_invalid_value_falls_to_default():
    """Invalid values present in raw should fall to defaults."""
    cur = {
        "difficulty": "Hard",
        "round_seconds": 90,
        "rounds": 5,
        "mode": "ai",
        "style": "character",
        "hardcore": False,
    }
    out = sr.normalize_settings(
        {"difficulty": "InvalidDiff", "round_seconds": 999, "rounds": 10}, cur
    )
    assert out == sr.DEFAULT_SETTINGS


def test_key_builders_format_and_uppercase():
    """Key builders should produce exact formats with uppercase codes. Les
    clés par joueur portent l'époque (numéro de partie) AVANT l'index de
    manche : deux parties dans le même salon ne partagent aucune clé."""
    assert sr.room_key("abc") == "sketchix_room_ABC"
    assert sr.group_name("abc") == "sketchix_ABC"
    assert sr.status_key("abc", 0, 2, "cid-x") == "sketchix_status_ABC_0_2_cid-x"
    assert sr.thumb_key("abc", 0, 2, "cid-x") == "sketchix_thumb_ABC_0_2_cid-x"
    assert sr.status_key("abc", 1, 2, "cid-x") != sr.status_key("abc", 0, 2, "cid-x")


def test_fresh_room_starts_at_epoch_zero_and_back_to_lobby_bumps_it():
    room = sr.fresh_room()
    assert room["epoch"] == 0 and sr.epoch_of(room) == 0
    room["players"] = {"h": {"name": "H", "total_score": 40}}
    room["state"], room["history"] = "final", [{"subject": {}, "ranking": []}]
    room["round"] = sr.new_round(3, _subject(), 0.0, 60)
    sr.back_to_lobby(room)
    assert room["epoch"] == 1
    assert room["state"] == "lobby" and room["round"] is None
    assert room["history"] == [] and room["players"]["h"]["total_score"] == 0
    sr.back_to_lobby(room)
    assert room["epoch"] == 2


def test_epoch_of_a_v1_room_without_the_field_is_zero():
    room = sr.fresh_room()
    del room["epoch"]
    assert sr.epoch_of(room) == 0
    sr.back_to_lobby(room)
    assert room["epoch"] == 1


def test_new_round_sets_server_clock():
    rnd = sr.new_round(2, _subject(), 10.0, 30)
    assert rnd["index"] == 2 and rnd["started_at"] == 10.0 and rnd["ends_at"] == 40.0
    assert rnd["scoring_since"] is None


def test_accepts_submission_only_in_window():
    room = _room(ends_at=100.0)
    assert not sr.accepts_submission(room, now=90.0)  # trop tôt
    assert sr.accepts_submission(room, now=96.0)  # grâce avant la fin
    room["state"] = "scoring"
    room["round"]["scoring_since"] = 100.0
    assert sr.accepts_submission(room, now=110.0)
    room["state"] = "results"
    assert not sr.accepts_submission(room, now=110.0)
    assert not sr.accepts_submission(sr.fresh_room(), now=0.0)


def test_accepts_submission_has_an_absolute_upper_bound_even_on_stale_state():
    """Réveil perdu, pod redémarré : l'état peut rester `scoring` bien après
    la manche. Au-delà de grâce + plafond dur, plus rien n'est accepté."""
    room = _room(state="scoring", ends_at=100.0)
    room["round"]["scoring_since"] = 100.0
    limit = 100.0 + sr.GRACE_SECONDS + sr.SCORING_HARD_CAP_SECONDS
    assert sr.accepts_submission(room, now=limit)
    assert not sr.accepts_submission(room, now=limit + 0.5)
    room["state"] = "drawing"
    assert not sr.accepts_submission(room, now=limit + 0.5)


def test_advance_clock_moves_drawing_to_scoring_at_ends_at():
    room = _room(ends_at=100.0)
    assert not sr.advance_clock(room, {}, now=99.0)
    assert sr.advance_clock(room, {}, now=100.0)
    assert room["state"] == "scoring" and room["round"]["scoring_since"] == 100.0


def test_advance_clock_finishes_when_everyone_is_terminal():
    room = _room(state="scoring", ends_at=100.0)
    room["round"]["scoring_since"] = 100.0
    subs = {
        "h": {"status": "scored", "score": 70},
        "g": {"status": "guest", "score": None},
    }
    assert sr.advance_clock(room, subs, now=101.0)
    assert room["state"] == "results"
    assert room["players"]["h"]["total_score"] == 70
    assert room["history"][0]["ranking"][0] == {
        "cid": "h",
        "name": "Host",
        "score": 70,
        "status": "scored",
    }


def test_advance_clock_waits_for_pending_then_times_out():
    room = _room(state="scoring", ends_at=100.0)
    room["round"]["scoring_since"] = 100.0
    subs = {"h": {"status": "scored", "score": 70}}  # g pending
    assert not sr.advance_clock(room, subs, now=110.0)
    assert sr.advance_clock(room, subs, now=100.0 + sr.SCORING_SECONDS)
    assert room["state"] == "results"
    assert [r["cid"] for r in room["history"][0]["ranking"]] == ["h", "g"]
    assert room["history"][0]["ranking"][1]["status"] == "pending"


def test_pending_without_inflight_still_times_out_at_scoring_seconds():
    """Un `pending` sans `inflight_since` est un joueur qui n'a rien envoyé :
    il ne retient pas la manche au-delà des 20 s (comportement d'origine)."""
    room = _room(state="scoring", ends_at=100.0)
    room["round"]["scoring_since"] = 100.0
    subs = {
        "h": {"status": "scored", "score": 70},
        "g": {"status": "pending", "score": None, "inflight_since": None},
    }
    assert not sr.advance_clock(room, subs, now=119.0)
    assert sr.advance_clock(room, subs, now=100.0 + sr.SCORING_SECONDS)
    assert room["state"] == "results"


def test_in_flight_slot_holds_the_round_past_scoring_seconds():
    """Brain froid : une notation partie avant la fin des 20 s retient la
    manche — la note arrivée après aurait été facturée sans jamais compter."""
    room = _room(state="drawing", ends_at=100.0)
    subs = {
        "h": {"status": "pending", "score": None, "inflight_since": 99.0},
        "g": {"status": "guest", "score": None},
    }
    assert sr.advance_clock(room, subs, now=100.0)  # drawing → scoring
    assert room["state"] == "scoring"
    assert not sr.advance_clock(room, subs, now=100.0 + sr.SCORING_SECONDS)
    assert not sr.advance_clock(room, subs, now=100.0 + sr.SCORING_SECONDS + 30)
    assert room["state"] == "scoring"
    subs["h"] = {"status": "scored", "score": 80}
    assert sr.advance_clock(room, subs, now=100.0 + sr.SCORING_SECONDS + 31)
    assert room["state"] == "results"
    assert room["players"]["h"]["total_score"] == 80


def test_hard_cap_ends_the_round_even_with_a_slot_in_flight():
    room = _room(state="scoring", ends_at=100.0)
    room["round"]["scoring_since"] = 100.0
    subs = {"h": {"status": "pending", "score": None, "inflight_since": 101.0}}
    cap = 100.0 + sr.SCORING_HARD_CAP_SECONDS
    assert not sr.advance_clock(room, subs, now=cap - 1)
    assert sr.advance_clock(room, subs, now=cap)
    assert room["state"] == "results"
    # Un slot en vol est un `pending` pour le classement comme pour l'état public.
    assert room["history"][0]["ranking"][0]["status"] == "pending"
    assert room["history"][0]["ranking"][0]["score"] is None


def test_public_state_exposes_in_flight_slot_as_plain_pending():
    room = _room(state="scoring", ends_at=100.0)
    room["round"]["scoring_since"] = 100.0
    subs = {"h": {"status": "pending", "score": None, "inflight_since": 101.0}}
    entry = sr.public_state(room, subs, now=102.0)["round"]["submissions"]["h"]
    assert entry == {"status": "pending", "score": None, "recognized_rank": None}
    assert sr.is_in_flight(subs["h"]) and not sr.is_in_flight(subs.get("g"))
    assert not sr.is_in_flight({"status": "pending", "inflight_since": None})
    assert not sr.is_in_flight({"status": "scored", "inflight_since": 101.0})


def test_next_wake_is_always_in_the_future():
    room = _room(state="drawing", ends_at=100.0)
    assert sr.next_wake(room, now=50.0) == 100.0
    room["state"] = "scoring"
    room["round"]["scoring_since"] = 100.0
    assert sr.next_wake(room, now=101.0) == 100.0 + sr.SCORING_SECONDS
    # Après les 20 s (slot en vol), le réveil suivant est le plafond dur —
    # jamais un instant déjà passé, qui ferait boucler le filet à vide.
    assert sr.next_wake(room, now=100.0 + sr.SCORING_SECONDS) == (
        100.0 + sr.SCORING_HARD_CAP_SECONDS
    )
    assert sr.next_wake(room, now=100.0 + sr.SCORING_HARD_CAP_SECONDS) is None
    room["state"] = "results"
    assert sr.next_wake(room, now=0.0) is None
    assert sr.next_wake(sr.fresh_room(), now=0.0) is None


def test_last_round_goes_final():
    room = _room(state="scoring", rounds=1, index=1, ends_at=100.0)
    room["round"]["scoring_since"] = 100.0
    sr.advance_clock(
        room, {"h": {"status": "failed"}, "g": {"status": "guest"}}, now=101.0
    )
    assert room["state"] == "final"


def test_ranking_orders_scored_first_then_by_score_desc():
    room = _room(state="scoring")
    room["players"]["x"] = {
        "name": "X",
        "channel": "c3",
        "user_id": 3,
        "total_score": 0,
    }
    subs = {
        "h": {"status": "scored", "score": 40},
        "x": {"status": "scored", "score": 90},
        "g": {"status": "guest"},
    }
    sr.finish_round(room, subs)
    assert [r["cid"] for r in room["history"][0]["ranking"]] == ["x", "h", "g"]


def test_public_state_hides_thumbnails_until_results():
    room = _room(state="scoring", ends_at=100.0)
    subs = {"h": {"status": "scored", "score": 1, "thumbnail": "data:…"}}
    pub = sr.public_state(room, subs, now=101.0)
    assert "thumbnail" not in pub["round"]["submissions"]["h"]
    assert pub["server_now"] == 101.0
    assert "channel" not in pub["players"][0] and "user_id" not in pub["players"][0]
    assert (
        pub["players"][0]["is_host"] is True and pub["players"][1]["is_guest"] is True
    )
    room["state"] = "results"
    pub = sr.public_state(room, subs, now=101.0)
    assert pub["round"]["submissions"]["h"]["thumbnail"] == "data:…"


# ── v2 : réglages (mode/style/hardcore), sujet généralisé, phase de vote ───


def test_settings_defaults_include_mode_style_hardcore():
    s = sr.fresh_room()["settings"]
    assert s["mode"] == "ai" and s["style"] == "character" and s["hardcore"] is False


def test_normalize_settings_mode_style_hardcore():
    cur = dict(sr.DEFAULT_SETTINGS)
    out = sr.normalize_settings(
        {"mode": "free", "style": "poster", "hardcore": True}, cur
    )
    assert (
        out["mode"] == "free" and out["style"] == "poster" and out["hardcore"] is True
    )
    out = sr.normalize_settings(
        {"mode": "cheat", "style": "photo", "hardcore": "yes"}, cur
    )
    assert (
        out["mode"] == "ai" and out["style"] == "character" and out["hardcore"] is False
    )
    out = sr.normalize_settings(
        {"rounds": 2}, {**cur, "mode": "free", "style": "manga", "hardcore": True}
    )
    assert out["mode"] == "free" and out["style"] == "manga" and out["hardcore"] is True


def test_vote_key_format():
    assert sr.vote_key("abc", 0, 2, "cid-v") == "sketchix_vote_ABC_0_2_cid-v"
    assert sr.vote_key("abc", 1, 2, "cid-v") == "sketchix_vote_ABC_1_2_cid-v"


def test_history_keeps_the_original_url_never_the_hardcore_data_url():
    """Cinq manches hardcore × une data-URL JPEG de dizaines de Ko, rediffusées
    à chaque état : l'historique ne garde que l'URL d'origine."""
    room = _room(state="scoring", ends_at=100.0)
    room["round"]["scoring_since"] = 100.0
    room["round"]["subject"] = {
        **_subject(),
        "image": "data:image/jpeg;base64,FILTERED",
        "original_image": "https://orig/x.png",
        "filters": ["blur"],
    }
    subs = {"h": {"status": "scored", "score": 70}, "g": {"status": "guest"}}
    assert sr.advance_clock(room, subs, now=101.0)
    kept = room["history"][0]["subject"]
    assert kept["image"] == "https://orig/x.png"
    assert "data:" not in str(kept)
    assert kept["title"] == "T" and kept["filters"] == ["blur"]
    # La manche courante, elle, garde bien la data-URL (révélation aux résultats).
    assert room["round"]["subject"]["image"].startswith("data:")


def test_history_keeps_the_plain_image_when_not_hardcore():
    room = _room(state="scoring", ends_at=100.0)
    room["round"]["scoring_since"] = 100.0
    sr.advance_clock(room, {"h": {"status": "guest"}, "g": {"status": "guest"}}, 101.0)
    assert room["history"][0]["subject"] == _subject()


def test_new_round_carries_subject_and_voting_until():
    rnd = sr.new_round(1, _subject(), 10.0, 30)
    assert rnd["subject"] == _subject() and rnd["voting_until"] is None


def _free_room(state="scoring", players=("h", "g", "x")):
    room = sr.fresh_room()
    room["host"] = "h"
    room["settings"]["mode"] = "free"
    room["state"] = state
    room["players"] = {
        c: {"name": c.upper(), "channel": f"c-{c}", "user_id": None, "total_score": 0}
        for c in players
    }
    room["round"] = sr.new_round(1, _subject(), 40.0, 60)
    room["round"]["scoring_since"] = 100.0
    return room


def test_free_mode_goes_to_voting_when_all_submitted():
    room = _free_room()
    subs = {c: {"status": "guest"} for c in room["players"]}
    assert sr.advance_clock(room, subs, now=101.0)
    assert room["state"] == "voting"
    assert room["round"]["voting_until"] == 101.0 + sr.VOTING_SECONDS


def test_entering_voting_never_finishes_in_the_same_tick_even_with_stale_votes():
    """Un `votes` déjà rempli (valeurs périmées, ex. manche précédente) ne
    doit jamais faire s'effondrer scoring → voting → results en un seul
    appel : une manche qui ENTRE en vote reçoit toujours sa fenêtre entière."""
    room = _free_room(state="scoring")
    subs = {c: {"status": "guest"} for c in room["players"]}
    votes = {c: "h" for c in room["players"]}  # tout le monde a déjà voté
    assert sr.advance_clock(room, subs, now=101.0, votes=votes)
    assert room["state"] == "voting"
    assert room["round"]["voting_until"] == 101.0 + sr.VOTING_SECONDS
    # Second appel, toujours dans la fenêtre : ces votes la clôturent bien.
    assert sr.advance_clock(room, subs, now=105.0, votes=votes)
    assert room["state"] == "results"


def test_free_mode_skips_voting_when_alone():
    room = _free_room(players=("h",))
    assert sr.advance_clock(room, {"h": {"status": "guest"}}, now=101.0)
    assert room["state"] == "results"
    assert room["history"][0]["ranking"][0]["score"] == 0


def test_ai_mode_never_enters_voting():
    room = _free_room()
    room["settings"]["mode"] = "ai"
    subs = {c: {"status": "scored", "score": 10} for c in room["players"]}
    sr.advance_clock(room, subs, now=101.0)
    assert room["state"] == "results"


def test_accepts_vote_only_during_voting_window():
    room = _free_room(state="voting")
    room["round"]["voting_until"] = 130.0
    assert sr.accepts_vote(room, now=120.0)
    assert not sr.accepts_vote(room, now=131.0)
    room["state"] = "scoring"
    assert not sr.accepts_vote(room, now=120.0)


def test_voting_finishes_when_everyone_voted_and_scores_votes():
    room = _free_room(state="voting")
    room["round"]["voting_until"] = 130.0
    subs = {c: {"status": "guest"} for c in room["players"]}
    votes = {"h": "g", "g": "x", "x": "g"}
    assert sr.advance_clock(room, subs, now=110.0, votes=votes)
    assert room["state"] == "results"
    ranking = room["history"][0]["ranking"]
    assert [(r["cid"], r["score"]) for r in ranking] == [("g", 2), ("x", 1), ("h", 0)]
    assert room["players"]["g"]["total_score"] == 2


def test_voting_times_out():
    room = _free_room(state="voting")
    room["round"]["voting_until"] = 130.0
    subs = {c: {"status": "guest"} for c in room["players"]}
    assert not sr.advance_clock(room, subs, now=129.0, votes={"h": "g"})
    assert sr.advance_clock(room, subs, now=130.0, votes={"h": "g"})
    assert room["state"] == "results"


def test_next_wake_in_voting_is_voting_until():
    room = _free_room(state="voting")
    room["round"]["voting_until"] = 130.0
    assert sr.next_wake(room, now=110.0) == 130.0


def test_public_state_reveals_thumbnails_in_voting_and_hides_original():
    room = _free_room(state="voting")
    room["round"]["voting_until"] = 130.0
    room["round"]["subject"] = {
        **_subject(),
        "image": "data:filtered",
        "original_image": "https://orig",
        "filters": ["blur"],
    }
    subs = {"h": {"status": "guest", "thumbnail": "data:image/jpeg;base64,A"}}
    pub = sr.public_state(room, subs, now=110.0, votes={"g": "h"})
    assert pub["round"]["submissions"]["h"]["thumbnail"] == "data:image/jpeg;base64,A"
    assert "original_image" not in pub["round"]["subject"]
    assert pub["round"]["subject"]["filters"] == ["blur"]
    assert pub["round"]["votes"] == {"h": 1}
    room["state"] = "results"
    pub = sr.public_state(room, subs, now=110.0, votes={"g": "h"})
    assert pub["round"]["subject"]["original_image"] == "https://orig"
