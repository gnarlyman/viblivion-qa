"""One character's whole life: what comes after each session (AI-379)."""

import json
from pathlib import Path

import pytest

from vibqa.play import career, cli, readiness
from vibqa.play.judge import load_goal


def life(part="kvatch_sigil", node="a_t1", **more):
    return {**career.fresh("a", "knight", 1), "part": part, "node": node, "began": node, **more}


def ended(reason, *nodes, start="a_t1", verdict="failed", cell="0x00000001"):
    return {"session_id": "a_002", "stop_reason": reason, "verdict": verdict, "from_node": start,
            "nodes": [{"node_id": n, "cell_id": cell} for n in nodes]}


def lost(state, cell="00000009"):
    return {"cell": cell, "place": "Rending Halls", "foes": {"Scamp": 2}, "since": state["began"], "level": 6}


def test_every_part_is_a_goal_that_can_follow_a_new_game():
    for part in (*career.PARTS[1:], career.LIFE):
        assert load_goal(part)["requires_new_game_node"] is True
    knight = json.loads((career.CHARACTERS / "knight.json").read_text(encoding="utf-8"))
    for part in (*career.PARTS, career.LIFE):
        assert "Orc knight" in career.words(knight, part)


def test_a_part_done_leads_to_the_next_from_its_last_save():
    s = life("deliver_amulet")
    assert career.settle(s, ended("complete", "a_t5", "a_t9", verdict="passed")) == "next"
    assert (s["part"], s["node"], s["began"]) == (career.PREPARE, "a_t9", "a_t9")


TEXTS = {0x1E724: {10, 20, 30, 40, 50}, 0x1E725: {10, 20, 30, 40, 45, 50, 60}, 0x1E726: {10, 20, 25, 30, 50},
         0x224D8: {8, 10, 20, 30, 40, 50, 60, 70, 80, 90, 200}}  # the stages with a journal text


def test_the_save_says_which_parts_of_the_story_are_done():
    assert career.done({}, TEXTS) == set()
    assert career.done({0x1E724: {10, 20, 40, 50}, 0x1E725: {10}}, TEXTS) == {"deliver_amulet"}
    shara = {0x1E724: {10, 20, 30, 40}, 0x224D8: {50, 60, 70, 80, 90}}  # shara_after_001
    assert career.done(shara, TEXTS) == {"kvatch_sigil"}
    whole = {0x1E724: {50}, 0x1E725: {10, 50}, 0x1E726: {10, 30, 50}, 0x224D8: {50}}
    assert career.done(whole, TEXTS) == {*career.PARTS[1:]} - {career.PREPARE}


def test_the_next_part_is_the_first_one_the_save_does_not_prove():
    s = life("kvatch_sigil")
    assert career.settle(s, ended("complete", "a_t9", verdict="passed"),
                         proven=lambda nid: {"kvatch_sigil"}) == "next"
    assert s["part"] == "deliver_amulet"
    assert career.settle(s, ended("complete", "a_t12", verdict="passed"),
                         proven=lambda nid: {"deliver_amulet", "kvatch_sigil"}) == "next"
    assert s["part"] == "find_heir"  # she does not prepare for a gate that is closed
    assert career.upcoming(career.PREPARE, {"deliver_amulet"}) == "kvatch_sigil"
    assert career.upcoming("new_game", set()) == "deliver_amulet"
    assert career.upcoming(career.LIFE, {*career.PARTS}) == career.LIFE


def test_after_the_story_she_lives_on_and_aims_higher_each_time():
    s = life(career.PARTS[-1])
    for bar in (1, 2):
        assert career.settle(s, ended("complete", f"a_t{bar}", verdict="passed")) == "next"
        assert (s["part"], s["node"], s["bar"]) == (career.LIFE, f"a_t{bar}", bar)
    for _ in range(8):
        assert career.settle(s, ended("dead", start="a_t2"), lost(s)) == "retry" and s["part"] == career.LIFE
    assert cli.own_goals(career.LIFE) and cli.own_goals(career.PREPARE) and not cli.own_goals("kvatch_sigil")


def test_out_of_time_goes_on_and_a_stop_by_hand_ends_it():
    s = life()
    assert career.settle(s, ended("max_turns", "a_t7")) == "on"
    assert (s["part"], s["node"]) == ("kvatch_sigil", "a_t7")
    assert career.settle(s, ended("stopped", "a_t8", start="a_t7")) == "halt"
    assert s["node"] == "a_t8"


def test_a_death_goes_back_to_the_newest_save_and_then_one_further_each_time():
    s, line = life(), lambda nid: [nid, "a_t0", "a_start"]
    assert career.settle(s, ended("dead", "a_t5", "a_t9"), lost(s, "00000007"), line) == "retry"
    assert s["node"] == "a_t9"
    s["node"] = "a_t9"
    line = lambda nid: [nid, "a_t5", "a_t1"]  # noqa: E731
    assert career.settle(s, ended("dead", start="a_t9"), lost(s), line) == "retry"
    assert s["node"] == "a_t5"


def test_a_second_loss_in_one_place_does_not_go_on_from_a_save_inside_it():
    s = life(career.PREPARE)
    career.settle(s, ended("dead", "a_t5", cell="0x00000009"), lost(s))
    assert s["node"] == "a_t5"
    again = ended("dead", "a_t8", start="a_t5", cell="0x00000009")
    career.settle(s, again, lost(s), lambda nid: [nid, "a_t1"])
    assert s["node"] == "a_t1"


def test_a_part_that_keeps_killing_her_waits_until_she_has_prepared_further():
    s = life()
    for n in range(career.SAME_PLACE - 1):
        assert career.settle(s, ended("dead", f"a_t{n + 5}"), lost(s)) == "retry"
    assert career.settle(s, ended("dead", "a_t20"), lost(s)) == "aside"
    # From where the part began, so not from inside the gate.
    assert (s["part"], s["node"], s["resume"], s["bar"]) == (career.PREPARE, "a_t1", "kvatch_sigil", 1)
    assert career.settle(s, ended("complete", "a_t30", verdict="passed")) == "next"
    assert (s["part"], s["resume"]) == ("kvatch_sigil", "")
    # The old losses do not count against the new try.
    assert career.settle(s, ended("dead", "a_t40"), lost(s)) == "retry"


def test_preparing_is_never_set_aside():
    s = life(career.PREPARE)
    for n in range(9):
        assert career.settle(s, ended("dead", f"a_t{n + 5}"), lost(s)) == "retry"
    assert s["part"] == career.PREPARE


def test_a_broken_harness_is_tried_again_but_not_for_ever():
    s = life()
    assert [career.settle(s, ended("error")) for _ in range(3)] == ["again", "again", "halt"]
    s = life()
    career.settle(s, ended("error"))
    career.settle(s, ended("driver_invalid", "a_t7"))  # it got somewhere: count anew
    assert s["failures"] == 1


def test_she_is_told_where_she_died_at_the_start_and_when_she_is_back():
    row = {"part": "x", "reason": "dead", "cell": "00000009", "place": "Black Rock Caverns", "level": 2,
           "foes": {"Bandit": 2}}
    first = career.told([row], "0x00000001", 0, 2)
    assert "You died: Black Rock Caverns, with 2 Bandit near you" in first and "earlier save" in first
    assert career.told([row], "0x00000001", 5, 2) is None
    assert "You died here" in career.told([row], 9, 40, 2)
    assert "2 times" in career.told([row, row], 9, 40, 2)
    assert career.told([row], 9, 40, 4) is None  # two levels on it is another fight
    assert career.told([], 9, 0) is None


def test_the_loss_names_living_enemies_close_by():
    state = life()
    last = {"cell_id": "0x00000009", "pos": [0, 0, 0], "nearby_ok": 1, "nearby": [
        {"ref": "0x1", "base": "0x2", "pos": [100, 0, 0], "dist": 100, "hostile": 1, "dead": 0, "hp": 5},
        {"ref": "0x3", "base": "0x2", "pos": [100, 0, 0], "dist": 100, "hostile": 1, "dead": 1, "hp": 0}]}
    row = career.describe(state, ended("dead"), last, lambda ref, base: "Scamp")
    assert row["cell"] == "00000009" and row["foes"] == {"Scamp": 1} and row["since"] == "a_t1"


def test_the_code_played_is_a_copy(tmp_path):
    for rel in ("src/vibqa/a.py", "src/vibqa/__pycache__/a.pyc", "knowledge/k.json", "sandbox_config/x.ini"):
        (tmp_path / "repo" / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "repo" / rel).write_text("1")
    one = career.snapshot(tmp_path / "home", tmp_path / "repo")
    assert (one / "src/vibqa/a.py").is_file() and not list(one.rglob("*.pyc"))
    assert career.snapshot(tmp_path / "home", tmp_path / "repo") == one
    (tmp_path / "repo/src/vibqa/a.py").write_text("2")
    assert career.snapshot(tmp_path / "home", tmp_path / "repo") != one
    assert (one / "src/vibqa/a.py").read_text() == "1"


def test_the_command_starts_new_and_goes_on_from_a_save(tmp_path):
    knight = json.loads((career.CHARACTERS / "knight.json").read_text(encoding="utf-8"))
    new = career.command(career.fresh("a", "knight", 7), knight, "a_001", tmp_path / "c.json", [])
    assert "--from-node" not in new and new[new.index("--decision-mode") + 1] == "classic"
    on = career.command(life(), knight, "a_002", tmp_path / "c.json", ["--driver", "mock"])
    assert on[on.index("--from-node") + 1] == "a_t1" and on[-1] == "mock"


def test_the_settings_belong_to_the_code_copy(tmp_path, monkeypatch):
    repo = Path(career.__file__).resolve().parents[3]
    env = career.environment(tmp_path, repo, tmp_path / "shim.dll")
    assert env["VIBQA_DUEL_ENGAGEMENT"] == "1" and Path(env["VIBQA_DUEL_LEDGER_SEED"]).is_file()
    assert env["VIBQA_FIGHT_MEMORY"] == str(tmp_path / "fight_memory.json")


@pytest.mark.parametrize("bar, health", [(0, 176), (2, 212)])
def test_a_part_set_aside_raises_the_bar(bar, health):
    session = type("S", (), {"opt": type("O", (), {"career": {"bar": bar}})()})()
    assert readiness.health_needed(session) == health


def test_after_a_circle_she_goes_back_to_before_it_began():
    s = life(career.PREPARE)
    result = {**ended("stalled", "a_t5", "a_t9"), "last_gain": {"turn": 6, "decisions_since": 100}}
    for node, turn in zip(result["nodes"], (5, 9), strict=True):
        node["turn"] = turn
    assert career.settle(s, result, lost(s)) == "retry"
    assert s["node"] == "a_t5"
