"""Les règles du salon Sketchix, sans I/O : chrono serveur, fenêtre de grâce,
fin de manche, classement, passage en final."""

from core.domain.services import sketchix_room as sr


def _room(state="drawing", rounds=3, index=1, ends_at=100.0):
    room = sr.fresh_room()
    room["host"] = "h"
    room["players"] = {
        "h": {"name": "Host", "channel": "c1", "user_id": 1, "total_score": 0},
        "g": {"name": "Guest", "channel": "c2", "user_id": None, "total_score": 0},
    }
    room["settings"]["rounds"] = rounds
    room["state"] = state
    room["round"] = sr.new_round(
        index, {"title": "T", "image": "i", "external_id": "1"}, ends_at - 60, 60
    )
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
    assert out == {"difficulty": "Hard", "round_seconds": 90, "rounds": 5}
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
    cur = {"difficulty": "Hard", "round_seconds": 90, "rounds": 5}
    out = sr.normalize_settings(
        {"difficulty": "InvalidDiff", "round_seconds": 999, "rounds": 10}, cur
    )
    assert out == sr.DEFAULT_SETTINGS


def test_key_builders_format_and_uppercase():
    """Key builders should produce exact formats with uppercase codes."""
    assert sr.room_key("abc") == "sketchix_room_ABC"
    assert sr.group_name("abc") == "sketchix_ABC"
    assert sr.status_key("abc", 2, "cid-x") == "sketchix_status_ABC_2_cid-x"
    assert sr.thumb_key("abc", 2, "cid-x") == "sketchix_thumb_ABC_2_cid-x"


def test_new_round_sets_server_clock():
    rnd = sr.new_round(2, {"title": "T", "image": "i", "external_id": "1"}, 10.0, 30)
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
