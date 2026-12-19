from __future__ import annotations

import json
from typing import Any

import pytest

from vibqa.play.walkthrough import Walkthrough

SOURCE = {
    "url": "https://guide.example/quest",
    "section": "Opening",
    "retrieved": "2026-12-15",
    "sha256": "0" * 64,
    "edition": "Original PC Oblivion",
    "attribution": "Offline test fixture",
}


def _plan(*steps: dict[str, Any]) -> dict[str, Any]:
    return {"version": 1, "source": dict(SOURCE), "steps": list(steps)}


def _step(step_id: str, instruction: str, **until: Any) -> dict[str, Any]:
    return {"id": step_id, "instruction": instruction, "until": until}


def test_walkthrough_progress_is_ordered_and_reports_physical_evidence() -> None:
    guide = Walkthrough(
        _plan(
            _step("enter", "Enter the shop.", mode="game", cell="000123ab"),
            _step("meet", "Find Jensine.", mode="game", actor_near={"name": "Jensine", "distance": 100}),
            _step("speak", "Ask about the shop.", menu="dialogue", text_any=["competing shop"]),
        )
    )
    assert guide.current() == {"step": 1, "total": 3, "instruction": "Enter the shop."}
    actor = {"name": "JENSINE", "type": "NPC_", "dead": False, "dist": 100}
    nearby = {"mode": "game", "nearby": [actor]}
    guide.observe({"cell_id": "123ac"}, nearby, seq=4)
    guide.observe({"cell_id": "0x123AB"}, nearby, seq=5)
    guide.observe({"cell_id": "0x123AB"}, nearby, seq=5)
    guide.observe({"cell_id": "0x123AB"}, nearby, seq=4)
    assert guide.current() == {"step": 2, "total": 3, "instruction": "Find Jensine."}

    guide.observe({}, {"mode": "game", "nearby": [{**actor, "dead": True}]}, seq=6)
    guide.observe({}, {"mode": "game", "nearby": [{**actor, "dead": None}]}, seq=7)
    guide.observe({}, {"mode": "game", "nearby": [{**actor, "dist": 101}]}, seq=8)
    assert guide.report()["pending"] == ["meet", "speak"]
    guide.observe({}, nearby, seq=9)
    guide.observe(
        {}, {"mode": "menu", "menu": {"kind": "dialogue", "text": ["The COMPETING shop is busy."]}}, seq=10
    )

    assert guide.current() is None
    assert json.loads(json.dumps(guide.report())) == {
        "source": SOURCE,
        "matched": [{"id": "enter", "seq": 5}, {"id": "meet", "seq": 9}, {"id": "speak", "seq": 10}],
        "pending": [],
    }


def test_another_goal_can_use_alternatives_and_confirm_creature_death() -> None:
    guide = Walkthrough(
        _plan(
            _step(
                "lead",
                "Learn where the fish are.",
                any_of=[
                    {"menu": "dialogue", "text_any": ["Rumare"]},
                    {"mode": "game", "text_any": ["slaughterfish"]},
                ],
            ),
            _step("catch", "Defeat a slaughterfish.", mode="game", actor_dead="Rumare Slaughterfish"),
        )
    )
    guide.observe({}, {"mode": "menu", "menu": {"kind": "map", "text": ["Rumare"]}}, seq=0)
    guide.observe({"hud_since": ["A SLAUGHTERFISH swims nearby."]}, {"mode": "game"}, seq=1)
    fish = {"name": "Rumare Slaughterfish", "type": "CREA"}
    guide.observe({}, {"mode": "game", "nearby": [{**fish, "dead": False}]}, seq=2)
    guide.observe({}, {"mode": "game", "target": {**fish, "type": "ACTI", "dead": True}}, seq=3)
    assert guide.report()["pending"] == ["catch"]
    guide.observe({}, {"mode": "game", "target": {**fish, "dead": True}}, seq=4)
    assert guide.report()["matched"] == [{"id": "lead", "seq": 1}, {"id": "catch", "seq": 4}]


def test_wrong_claims_and_unavailable_text_cannot_move_the_guide() -> None:
    guide = Walkthrough(_plan(_step("gate", "Listen for the gate is open.", text_any=["gate is open"])))
    guide.observe(
        {"watch": {"quest": "gate is open"}},
        {
            "mode": "game",
            "note": "gate is open",
            "last": {"claim": "gate is open"},
            "quest": {"journal": "gate is open"},
            "menu": {"text": ["gate is open"]},
            "hud_since": ["gate is open"],
        },
        seq=1,
    )
    guide.observe({}, {"mode": "menu", "menu": {"options": [{"label": "gate is open"}]}}, seq=2)
    assert guide.report()["matched"] == []
    guide.observe({}, {"mode": "game", "heard": ["The Gate IS OPEN!"]}, seq=3)
    assert guide.report()["matched"] == [{"id": "gate", "seq": 3}]


@pytest.mark.parametrize(
    "until",
    [
        {},
        {"command": "anything"},
        {"mode": "loading"},
        {"cell": "word"},
        {"text_any": [""]},
        {"actor_dead": False},
        {"actor_near": {"name": "Fish", "distance": True}},
        {"actor_near": {"name": "Fish", "distance": float("inf")}},
        {"any_of": []},
        {"any_of": [{}]},
    ],
)
def test_invalid_observation_predicates_are_rejected(until: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"step 1\.until"):
        Walkthrough(_plan(_step("step", "Wait.", **until)))


def test_plan_requires_version_source_and_unique_step_ids() -> None:
    step = _step("repeat", "Wait.", mode="game")
    with pytest.raises(ValueError, match="version"):
        Walkthrough({**_plan(step), "version": True})
    with pytest.raises(ValueError, match="source"):
        Walkthrough({**_plan(step), "source": {}})
    with pytest.raises(ValueError, match="duplicate"):
        Walkthrough(_plan(step, step))


@pytest.mark.parametrize(
    ("field", "value"),
    [("url", "file:///guide"), ("url", "https://"), ("sha256", "f" * 63), ("sha256", "x" * 64)],
)
def test_walkthrough_provenance_requires_http_url_and_sha256(field: str, value: str) -> None:
    plan = _plan(_step("wait", "Wait.", mode="game"))
    plan["source"][field] = value
    with pytest.raises(ValueError, match=field):
        Walkthrough(plan)


def test_landmark_catches_up_after_missed_cue_without_claiming_interactions():
    plan = _plan(
        _step("optional", "Check the crate.", menu="container"),
        {**_step("entry", "Enter the inn.", cell="abcd", mode="game"), "landmark": True},
        _step("talk", "Talk to the innkeeper.", menu="dialogue"),
    )
    guide = Walkthrough(plan)
    for seq, (raw, mode) in enumerate(
        [
            ({"cell_id": "abcd"}, "menu"),
            ({"cell_id": "abcd", "fade_lock": 1}, "game"),
            ({"cell_id": "aa"}, "game"),
        ]
    ):
        guide.observe(raw, {"mode": mode}, seq=seq)
        assert guide.current()["step"] == 1
    guide.observe({"cell_id": "abcd"}, {"mode": "game"}, seq=3)
    assert guide.current()["step"] == 3
    assert guide.report()["matched"] == [{"id": "entry", "seq": 3}]
    assert guide.report()["skipped"] == ["optional"]
    loaded = Walkthrough(plan)
    loaded.restore(guide.resolved(), plan, guide.report()["skipped"])
    assert loaded.current() == guide.current() and loaded.report()["skipped"] == ["optional"]
    changed = json.loads(json.dumps(plan))
    changed["steps"][1]["until"]["cell"] = "bb"
    rerouted = Walkthrough(changed)
    rerouted.restore(guide.resolved(), plan, ["optional"])
    assert rerouted.current()["step"] == 2


def test_landmarks_require_unique_playable_cells():
    with pytest.raises(ValueError, match="landmark"):
        Walkthrough(_plan({**_step("new", "Leave.", menu="title"), "landmark": True}))
    with pytest.raises(ValueError, match="landmark"):
        Walkthrough(
            _plan(
                *[{**_step(i, "Leave.", mode="game", cell="abcd"), "landmark": True} for i in ["one", "two"]]
            )
        )


def test_hint_changes_only_after_actual_trigger_and_checkpoint_not_repeated():
    first = {**_step("ask", "Wait at the gate.", text_any=["step aside"]), "checkpoint": True}
    guide = Walkthrough(_plan(first, _step("go", "Move away.", menu="dialogue")))
    sent = guide.guidance(0)
    assert sent["hint"] == guide.current() and "Move away" not in str(sent)
    assert guide.observe({}, {"mode": "game", "note": "Step aside!"}, seq=1) is None
    assert guide.observe({"hud_since": ["Step aside!"]}, {"mode": "game"}, seq=2) == "ask"
    assert guide.observe({"hud_since": ["Step aside!"]}, {"mode": "game"}, seq=2) is None
    updated = guide.guidance(1)
    assert updated["hint"]["step"] == 2 and updated["trigger"]["seq"] == 2
    assert updated["trigger"]["evidence"] == "Step aside!"
    assert sent["hint"]["step"] == 1 and sent["trigger"] is None


def test_recent_request_expires_without_becoming_progress(tmp_path):
    from vibqa.play.walkthrough import load_plan

    file = tmp_path / "notes.txt"
    file.write_text("Keep. Speak to the captain.\n\nTunnel. Return the letter.")
    guide = Walkthrough(load_plan(file))
    entry = guide.read("Keep")
    assert guide.recent_request(5, "A", entry) is None
    assert guide.recent_request(5, "A", entry) is None
    for turn in (6, 7, 11):
        remembered = guide.recent_request(turn, "A", None)
        assert remembered == {**entry, "reason": "recent_request", "requested_turn": 5}
    assert entry["reason"] == "requested"
    assert guide.recent_request(12, "A", None) is None
    guide.recent_request(15, "A", entry)
    assert guide.recent_request(16, "B", None) is None
    assert guide.recent_request(17, "A", None) is None
    guide.recent_request(15, "A", entry)
    assert guide.recent_request(16, "A", None, invalidate=True) is None
    assert guide.recent_request(17, "A", None) is None
    speech = guide.read("Tunnel", reason="speech")
    guide.recent_request(15, "A", entry)
    assert guide.recent_request(16, "A", speech) is None
    assert guide.recent_request(17, "A", None) == {
        **speech, "reason": "recent_request", "requested_turn": 16
    }
    assert guide.recent_request(22, "A", None) == {
        **speech, "reason": "recent_request", "requested_turn": 16
    }
    assert guide.recent_request(23, "A", None) is None
    assert guide.current() is None


def test_reference_reads_in_either_direction_without_trigger_or_progress(tmp_path):
    from vibqa.play.walkthrough import load_plan

    file = tmp_path / "another.md"
    file.write_text("Find the key to the Crypt.\n\nCrypt. Find the scholar.\n\nLeave through the garden.")
    plan = load_plan(file)
    guide = Walkthrough(plan)
    assert guide.current() is None
    assert guide.read("crypt")["page"] == 2
    assert guide.read(page=3)["instruction"] == "Leave through the garden."
    assert guide.read(page=1)["page"] == 1
    assert guide.read(page=4) is None and guide.read("absent") is None
    assert guide.observe({"hud": ["Find the key"]}, {"mode": "game"}, seq=3) is None
    assert guide.resolved() == [] and guide.report()["mode"] == "reference"
    assert guide.guidance(5, guide.read("garden"))["hint"]["reason"] == "requested"
    assert guide.guidance(6)["hint"] is None
    with pytest.raises(ValueError):
        Walkthrough({**plan, "text": "changed"})


def test_guide_resolves_chapter_plus_following_topic_without_inventing_progress(tmp_path):
    from vibqa.play.walkthrough import load_plan

    file = tmp_path / "guide.txt"
    file.write_text(
        "Old Road. Speak to a local before going to Hill Farm.\n\n"
        "Hill Farm. Look in the barn for tracks.\n\nLantern. Find the merchant."
    )
    guide = Walkthrough(load_plan(file))
    assert guide.read("Old Road Hill Farm")["page"] == 2
    assert guide.read("Old Road")["page"] == 1
    assert guide.read("Old Road Lantern")["page"] == 1
    assert guide.read("Old Road Hill Farm", page=1)["page"] == 1
    evidence = {"quest": "Old Road", "topic": "Hill Farm"}
    passage = guide.from_dialogue(evidence)
    assert passage["page"] == 2 and passage["heard_topic"] == "Hill Farm"
    assert not guide.from_dialogue(dict(evidence, topic="Lantern"))
    assert not guide.from_dialogue(dict(evidence, quest="Another Chapter"))
    assert not guide.resolved()


def test_location_lookups_require_the_place_and_leave_topic_search_flexible(tmp_path):
    from vibqa.play.walkthrough import load_plan

    file = tmp_path / "guide.txt"
    file.write_text(
        "Guild jobs. Take the courier contract to Old Mine.\n\n"
        "North Gate. Find a crumbling wall and search the mine entrance.\n\n"
        "Lost Minefield. Leave the area."
    )
    guide = Walkthrough(load_plan(file))
    for reason in ("arrival", "stuck", "requested"):
        assert guide.read("Crumbling Mine", place="Crumbling Mine", reason=reason) is None
        assert guide.read("Old Mine", place="Old Mine", reason=reason)["page"] == 1
    assert guide.read("Lost Mine", reason="arrival") is None
    assert guide.read("Old Mine", reason="stuck")["page"] == 1
    assert guide.read("Crumbling Mine", named_place=True) is None
    assert guide.read("crumbling wall gate", place="Old Mine")["page"] == 2


def test_guide_prefers_matching_heading_to_incidental_destination_mention(tmp_path):
    from vibqa.play.walkthrough import load_plan

    file = tmp_path / "guide.txt"
    file.write_text(
        "Town. Travel to North Keep.\n\nNorth Keep. Speak with the captain."
        "\n\nTunnels. Look for the North Keep prisoners."
    )
    guide = Walkthrough(load_plan(file))
    assert guide.read("North Keep siege")["page"] == 2
    assert guide.read("North Keep prisoners")["page"] == 3
    assert guide.read("North Keep siege", place="Town")["page"] == 1
    assert not guide.resolved()


def test_long_guide_is_chunked_and_only_best_passage_returned(tmp_path):
    from vibqa.play.walkthrough import load_plan

    file = tmp_path / "guide.txt"
    file.write_text("A long story. " * 2000 + "\n\nTalk to the scholar.")
    guide = Walkthrough(load_plan(file))
    assert all(len(p) <= 600 for p in guide.pages)
    assert guide.read("scholar")["instruction"] == "Talk to the scholar."
    assert guide.current() is None


def test_search_includes_a_short_continuation_without_treating_it_as_progress(tmp_path):
    from vibqa.play.walkthrough import load_plan

    file = tmp_path / "guide.md"
    file.write_text("Tower ambush.\n\nTake the tunnel behind the ambusher.\n\n" + "Long text. " * 80)
    guide = Walkthrough(load_plan(file))
    assert guide.read("Tower")["instruction"] == "Tower ambush. [Page 2] Take the tunnel behind the ambusher."
    assert guide.read(page=1)["instruction"] == "Tower ambush."
    assert guide.read("tunnel")["instruction"] == "Take the tunnel behind the ambusher."
    assert guide.resolved() == []


def test_passage_for_speech_needs_unique_phrase_and_cannot_advance_the_guide():
    guide = Walkthrough({
        "version": 1, "source": SOURCE,
        "text": "Go to the door. Look above the arch.\n\nGo to the door. Meet the innkeeper there.",
    })
    assert not guide.match_speech(["Go to the door!"])
    assert not guide.match_speech(["Above the arch"])
    hint = guide.match_speech(["Quiet.", "Stranger, LOOK above the arch!"])
    assert hint["page"] == 1 and hint["reason"] == "speech"
    assert hint["query"] == "Stranger, LOOK above the arch!"
    assert guide.current() is None and guide.resolved() == []


def test_lock_hint_needs_a_unique_place_and_target_and_lookup_stays_global():
    guide = Walkthrough({
        "version": 1, "source": SOURCE,
        "text": "East Tower. The Gatehouse needs a key.\n\nWest Tower. The Gatehouse needs a key.",
    })
    assert not guide.match_lock("Tower", "Gatehouse")
    assert not guide.match_lock("East Tower", "Gate")
    assert not guide.match_lock("", "Gatehouse")
    hint = guide.match_lock("west tower", "Gatehouse")
    assert hint["reason"] == "locked" and hint["page"] == 2
    assert guide.read("key", place="West Tower")["page"] == 2
    assert guide.read("East Tower", place="West Tower")["page"] == 1
    assert guide.resolved() == [] and guide.current() is None


def test_prison_key_query_from_recorded_run_does_not_send_driver_to_later_quest():
    from pathlib import Path

    from vibqa.play.walkthrough import load_plan

    path = Path(__file__).parents[1] / "src/vibqa/play/walkthroughs/tutorial.json"
    guide = Walkthrough(load_plan(path))
    target = "Door to Imperial Subterrane"
    hint = guide.match_lock("Imperial Prison", target)
    assert hint and "Goblin Shaman" in hint["instruction"]
    assert guide.match_lock("The Sanctum", target) is None
    assert guide.match_lock("Imperial Prison", "Gate") is None
    assert not guide.match_speech(["An Imperial in the Imperial Prison."], "Imperial Prison")
    assert guide.match_speech(["Prisoner! Get over by the window, now!"], "Imperial Prison")
    query = guide.read("Renault key sewers door locked", place="Imperial Prison")
    assert query["page"] == hint["page"]
    assert "Baurus" not in query["instruction"]
    caverns = guide.read("Natural Caverns gate pull rope", place="Natural Caverns")
    assert caverns["instruction"].startswith("Natural Caverns.")


def test_prison_window_orders_explain_the_scenery_and_short_retreat():
    from pathlib import Path

    from vibqa.play.walkthrough import load_plan

    path = Path(__file__).parents[1] / "src/vibqa/play/walkthroughs/tutorial.json"
    guide = Walkthrough(load_plan(path))
    assert len(guide.pages) == 15
    for line in (
        "Prisoner! Stand away from the door! Over by the window, now!",
        "Prisoner! Get over by the window, now!",
        "You! Prisoner! Stand aside. Over by the window. Stay out of the way, and you won't get hurt.",
    ):
        hint = guide.match_speech([line], "Imperial Prison")
        assert hint and hint["page"] == 3
        text = hint["instruction"]
        assert "not a targetable object" in text
        assert "roughly 320 units" in text and "about 80 units" in text and "sidestep" in text
        assert "do not survey or inspect for a window" in text


def test_cavern_route_guidance_does_not_confuse_substructure_and_subterrane():
    from pathlib import Path

    from vibqa.play.walkthrough import load_plan

    path = Path(__file__).parents[1] / "src/vibqa/play/walkthroughs/tutorial.json"
    guide = Walkthrough(load_plan(path))
    ambush = guide.read(page=7)["instruction"]
    assert "Glenroy opens the barred iron doorway himself" in ambush
    assert "do not look for its key on the bodies" in ambush
    breach = guide.read(page=8)["instruction"]
    assert "Ignore the locked Door to Imperial Subterrane at the top of the ramp" in breach
    assert "the closed iron doorway behind you" in breach
    assert "Door to Imperial Substructure" in breach
    substructure = guide.read(page=10)["instruction"]
    assert "The bow and spell lessons are optional" in substructure
    assert "do not swap away from a reliable melee weapon" in substructure
    assert "switch back to your melee weapon before traveling through rat passages" in substructure
    caverns = guide.read(page=11)["instruction"]
    assert "prefer the travel route whose first door is the Door to Imperial Subterrane" in caverns
    assert "Wood Door to Imperial Substructure goes back" in caverns
    subterrane = guide.read(page=12)["instruction"]
    assert "This is not Imperial Substructure" in subterrane
