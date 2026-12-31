"""One character's whole life: what comes after each session (AI-379)."""

import json
from pathlib import Path

import pytest

from vibqa.play import alignment, career, checkpoints, cli, readiness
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


def test_one_process_plays_a_character(tmp_path, monkeypatch):
    """onward_try_020 began ten seconds after the stop of 019, before it had written down its last save."""
    home, waits = tmp_path / "a", []
    assert career.alone(home) and career.alone(home)  # her own note is no reason to wait
    (home / career.PLAYING).write_text(json.dumps([4, "then"]), encoding="utf-8")
    monkeypatch.setattr(career, "probe_process", lambda pid: ("alive", "then" if len(waits) < 3 else "later"))
    assert career.alone(home, pause=waits.append) and len(waits) == 3
    waits.clear()
    (home / career.PLAYING).write_text(json.dumps([4, "then"]), encoding="utf-8")
    monkeypatch.setattr(career, "probe_process", lambda pid: ("alive", "then"))
    assert not career.alone(home, patience_s=5, pause=waits.append) and len(waits) == 5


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


def test_after_two_losses_in_each_of_two_halls_she_goes_back_to_before_both():
    """Shara died twice in the shrine from a save in its antechamber, and the other way round (AI-401)."""
    cells = {"a_t9": "00000008", "a_t7": "00000009", "a_t5": "00000008", "a_t1": "00000001"}
    s = life(career.LIFE)
    for place in ("00000008", "00000008", "00000009", "00000009"):
        career.settle(s, ended("dead", start="a_t9"), lost(s, place), lambda nid: list(cells),
                      about=lambda nid: {"cell": cells[nid]})
    assert s["node"] == "a_t1"


def test_after_two_losses_without_her_gear_she_goes_back_to_when_she_had_it():
    who = {"name": "Harrow", "cell": "0000000C"}
    s = life(career.LIFE)
    for place in ("00000008", "00000009"):
        career.settle(s, ended("dead", start="a_t9"), lost(s, place), lambda nid: ["a_t9", "a_t7", "a_t5"],
                      about=lambda nid: {"cell": "0000000C", "keeper": None if nid == "a_t5" else who})
    assert s["node"] == "a_t5" and s["losses"][-1]["keeper"] == who
    for cell, turn in (("0x00000001", 0), ("0x0000000C", 40)):  # at the start, and where it was taken
        assert "You gave Harrow all your things and died 2 times" in career.told(s["losses"], cell, turn)
    assert career.told(s["losses"], "0x00000001", 40) is None
    assert career.told(s["losses"], "0x0000000C", 40, beaten={"Harrow"}) is None
    back = career.told(s["losses"], "0x00000009", 40)
    assert "2 Scamp" in back and "Harrow had all your gear then" in back
    assert "You died" in career.told(s["losses"], "0x0000000C", 0, stripped=True)


def test_a_save_tells_where_it_stands_and_who_has_her_things(tmp_path):
    node = tmp_path / "_nodes" / "a_t1"
    node.mkdir(parents=True)
    assert career.about(tmp_path, "a_t1") == {}
    (node / "save.ess").write_bytes(b"")
    (node / "node.json").write_text(json.dumps({"cell_id": "0x00033912", "stash": {
        "keeper": {"name": "Harrow", "cell": "0x0001E8CD", "items": {}}}}), encoding="utf-8")
    assert career.about(tmp_path, "a_t1") == {
        "cell": "00033912", "keeper": {"name": "Harrow", "cell": "0001E8CD"}}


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


def test_the_planner_knows_every_place_that_killed_her():
    """batch1_neutral_057 planned its way to two ogres that had killed it before (AI-836)."""
    halls = {"reason": "dead", "cell": "0003379A", "place": "Fort Blueblood Halls", "level": 22,
             "foes": {"Ogre": 2}}
    ship = {"reason": "dead", "cell": "0004BD3F", "place": "Emma May Mid Deck", "level": 22,
            "foes": {"Gloom Wraith": 4}}
    fall = {"reason": "load_menu", "cell": "00000009", "place": "Black Rock Caverns", "level": 22}
    stuck, alive = {**fall, "reason": "stalled", "cell": "1"}, {**fall, "alive": True, "cell": "2"}
    assert career.deadly([halls, stuck, alive, fall, ship, halls], 22) == [
        "Fort Blueblood Halls: died there 2 times, last with 2 Ogre near",
        "Emma May Mid Deck: died there once, last with 4 Gloom Wraith near",
        "Black Rock Caverns: died there once, last with no enemy near"]
    assert career.deadly([halls, ship], 24) == [] == career.deadly([], 1)  # two levels on she may try again


def test_the_loss_names_living_enemies_close_by():
    state = life()
    last = {"cell_id": "0x00000009", "pos": [0, 0, 0], "nearby_ok": 1, "nearby": [
        {"ref": "0x1", "base": "0x2", "pos": [100, 0, 0], "dist": 100, "hostile": 1, "dead": 0, "hp": 5},
        {"ref": "0x3", "base": "0x2", "pos": [100, 0, 0], "dist": 100, "hostile": 1, "dead": 1, "hp": 0}]}
    row = career.describe(state, ended("dead"), last, lambda ref, base: "Scamp")
    assert row["cell"] == "00000009" and row["foes"] == {"Scamp": 1} and row["since"] == "a_t1"


def test_only_the_session_after_a_loss_begins_with_it():
    s = life(career.LIFE, sessions=[{"session": "a_002"}])
    career.settle(s, ended("dead"), lost(s))
    assert career.briefing(s)["again"] is True
    s["sessions"].append({"session": "a_003"})  # stopped by hand
    assert career.briefing(s)["again"] is False and career.briefing(s)["losses"] == s["losses"]


def test_who_killed_her_is_read_before_the_game_clears_it(tmp_path):
    """shara_after_038: five of the Mythic Dawn at 24 health, none hostile at 0."""
    foe = {"ref": "0x1", "base": "0x2", "pos": [100, 0, 0], "dead": 0, "hp": 5}
    rows = [{"cell_id": "0x9", "hp": hp, "pos": [0, 0, 0], "nearby": [{**foe, "hostile": int(hp > 0)}]}
            for hp in (24.0, 0.0)]
    (tmp_path / "turns.jsonl").write_text("".join(json.dumps({"after": r}) + "\n" for r in rows),
                                          encoding="utf-8")
    row = career.describe(life(), ended("dead"), career.last_state(tmp_path), lambda ref, base: "Harrow")
    assert row["foes"] == {"Harrow": 1}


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


def test_in_rt_play_the_model_that_was_asked_for_makes_the_plans(tmp_path):
    knight = json.loads((career.CHARACTERS / "knight.json").read_text(encoding="utf-8"))
    player = {"--driver": "codex-cli", "--model": "m", "--reasoning-effort": "low",
              "--decision-mode": "rt-play"}
    begin = career.fresh("a", "knight", 7)  # from the title screen on (AI-758)
    for state in ({**begin, "player": player}, {**life(), "player": player}):
        argv = career.command(state, knight, "a_002", tmp_path / "c")
        assert argv[argv.index("--decision-mode") + 1] == "rt-play" and "--driver" not in argv
        assert [argv[argv.index(f"--planner-{k}") + 1] for k in ("provider", "model", "effort")] == [
            "codex-cli", "m", "low"]
    v1 = career.command({**begin, "player": {**player, "--decision-mode": "situation-v1"}}, knight, "a_001",
                        tmp_path / "c")
    assert v1[v1.index("--decision-mode") + 1] == "classic" and v1[v1.index("--driver") + 1] == "codex-cli"


@pytest.mark.parametrize("path", sorted(career.CHARACTERS.glob("*.json")), ids=lambda path: path.stem)
def test_every_character_has_words_for_every_part(path):
    character = json.loads(path.read_text(encoding="utf-8"))
    assert character["id"] == path.stem and alignment.parse(character["alignment"])
    assert all(career.words(character, part) for part in (*career.PARTS, career.LIFE))


def test_the_settings_belong_to_the_code_copy(tmp_path, monkeypatch):
    repo = Path(career.__file__).resolve().parents[3]
    env = career.environment(tmp_path, repo, tmp_path / "shim.dll")
    assert env["VIBQA_DUEL_ENGAGEMENT"] == "1" and "VIBQA_DUEL_LEDGER_SEED" not in env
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


def test_a_crash_of_the_game_is_in_the_record_even_when_the_session_was_only_stopped():
    clean = {"stop_reason": "stopped", "game": {"final": {"exit_code": 0, "clean_exit": True}}}
    assert career.crashes(clean) == {} and career.crashes({"stop_reason": "no_result"}) == {}
    quit_ = {"stop_reason": "stopped", "game": {"final": {"exit_code": 3221225477, "crash_dump": "F:/d.dmp"}}}
    assert career.crashes(quit_) == {"crash": [{"code": "0xC0000005", "when": "on quit", "dump": "F:/d.dmp"}]}
    assert career.crashes({**quit_, "stop_reason": "game_exited"})["crash"][0]["when"] == "in play"
    assert career.crashes({"stop_reason": "stopped", "game": {"final": {"error": "no process"}}}) == {}


def test_after_a_game_lost_while_she_lived_each_loss_goes_twice_as_far_back():
    """AI-692: Martin was slain at the end of the Great Gate's 15 minutes. She went on from the newest
    save, two minutes before that, and then from two newer ones. batch1_knight_181 went back to the first of
    59 saves instead, and lost an hour of play over a battle of three minutes."""
    line = [f"a_t{n}" for n in range(9, 0, -1)]
    s, back = life(career.LIFE), lambda nid: line[line.index(nid):] if nid in line else [nid]
    clock = {**lost(s), "alive": True}
    career.settle(s, ended("load_menu", *line[::-1], start="a_t1"), dict(clock), back)
    assert s["node"] == "a_t9"  # the newest
    career.settle(s, ended("load_menu", start="a_t9"), dict(clock), back)
    assert s["node"] == "a_t7"
    career.settle(s, ended("load_menu", start="a_t7"), dict(clock), back)
    assert s["node"] == "a_t3"
    career.settle(s, ended("load_menu", start="a_t3"), dict(clock), back)
    assert s["node"] == "a_t1"  # there is none before it
    said = career.told(s["losses"], "0x00000001", 0)
    assert "lost while you lived" in said and "Leave this place" not in said
    assert career.told(s["losses"], "0x00000009", 40) is None  # the place is not to blame


@pytest.mark.parametrize("reason, hp, alive", [("load_menu", 53.2, True), ("load_menu", 0.0, False),
                                               ("dead", 0.0, False), ("dead", None, False)])
def test_whether_she_lived_when_the_game_was_lost(reason, hp, alive):
    result = {**ended(reason), "outcome": {"ended": {"hp": hp, "place": "World Breaker"}}}
    assert career.describe(life(), result, {}, lambda ref, base: None).get("alive", False) is alive


def test_the_tutorial_does_not_begin_again_outside():
    # start_01_002 went on outside without the proof of her exit. The next session would have looked for the
    # sewers' gate from there (AI-761).
    cells = {"a_t1": "000272F2", "a_t2": "00005E3D", "a_t3": "0000A1B2"}
    assert career.outside(["a_t3", "a_t2", "a_t1"], lambda nid: {"cell": cells[nid]})
    assert not career.outside(["a_t1"], lambda nid: {"cell": cells[nid]})


def test_after_a_death_a_save_from_the_flight_before_it_is_the_last_choice():
    # batch1_neutral_012 began with 38 of 111 health and the pack behind it, and lived 51 seconds (AI-782).
    lost_ones = {"a_t9", "a_t8"}
    s, line = life(), lambda nid: [nid, "a_t0"]
    career.settle(s, ended("dead", "a_t5", "a_t8", "a_t9"), lost(s, "00000007"), line,
                  about=lambda nid: {"lost": True} if nid in lost_ones else {})
    assert s["node"] == "a_t5"
    s = life()
    career.settle(s, ended("dead", "a_t9"), lost(s, "00000007"), lambda nid: [],
                  about=lambda nid: {"lost": True})
    assert s["node"] == "a_t9"  # there is no other


@pytest.mark.parametrize("trigger, lost_one", [
    ({"hunted": 0.34}, True), ({"hunted": 0.9}, False), ({"hunted": None}, False), ({}, False)])
def test_a_save_tells_whether_she_was_losing_a_fight(tmp_path, trigger, lost_one):
    node = tmp_path / "_nodes" / "a_t1"
    node.mkdir(parents=True)
    (node / "save.ess").write_bytes(b"")
    (node / "node.json").write_text(json.dumps({"cell_id": "0x00033912", "trigger": trigger}),
                                    encoding="utf-8")
    assert career.about(tmp_path, "a_t1").get("lost", False) is lost_one


@pytest.mark.parametrize("row, hunts", [
    ({}, True), ({"dead": 1}, False), ({"hostile": 0}, False), ({"ref": "0x00000014"}, False),
    ({"ft": 24}, False)])
def test_a_save_with_an_enemy_in_view_says_so(row, hunts):
    ogre = {"ref": "0xFF0030EE", "ft": 36, "hostile": 1, "dead": 0, "pos": [2400.0, 0.0, 0.0], **row}
    assert checkpoints.hunted({"pos": [0.0, 0.0, 0.0], "nearby": [ogre]}) is hunts


def test_resolve_target_build_id_defers_while_game_waiting():
    cert = {"build_id": 408, "on_game_stop_build_id": 410, "defer_while_game_running": True}
    assert career.resolve_target_build_id(cert, game_waiting=True) is None
    assert career.resolve_target_build_id(cert, game_waiting=False) == 410
    assert career.resolve_target_build_id({"build_id": 409}, game_waiting=True) == 409


def test_resolve_on_stop_career_build_id(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from vibqa.play import running

    ops = tmp_path / "ops"
    ops.mkdir()
    (ops / "certified_build.json").write_text(
        json.dumps({"build_id": 408, "on_game_stop_build_id": 410, "defer_while_game_running": True}),
        encoding="utf-8",
    )
    cfg = SimpleNamespace(artifacts_root=tmp_path)
    home = tmp_path / "ai_sessions" / "_careers" / "batch1_good"
    ctx = home / "context" / "batch1_good_184.json"
    ctx.parent.mkdir(parents=True)
    ctx.write_text("{}", encoding="utf-8")
    career.save(home, career.fresh("batch1_good", "good", 408))
    game = home / "game.json"

    # Case 1: parked game alive on 408 -> keep 408
    game.write_text(json.dumps({"build": 408}), encoding="utf-8")
    monkeypatch.setattr(running, "waits", lambda path: True)
    args = SimpleNamespace(build_id=408, career=ctx, take_over=game)
    assert cli.resolve_on_stop_career_build_id(args, cfg) == 408

    # Case 2: parked game stopped/missing -> switch to 410
    monkeypatch.setattr(running, "waits", lambda path: False)
    assert cli.resolve_on_stop_career_build_id(args, cfg) == 410
    no_takeover = SimpleNamespace(build_id=408, career=ctx, take_over=None)
    assert cli.resolve_on_stop_career_build_id(no_takeover, cfg) == 410

    # Case 3: parked game already running on 410 -> keep 410 for handover
    game.write_text(json.dumps({"build": 410}), encoding="utf-8")
    monkeypatch.setattr(running, "waits", lambda path: True)
    assert cli.resolve_on_stop_career_build_id(args, cfg) == 410

    # A newer build is certified meanwhile -> the parked game keeps its own, and is not sent back to 408
    cert = json.loads((ops / "certified_build.json").read_text(encoding="utf-8"))
    (ops / "certified_build.json").write_text(
        json.dumps({**cert, "on_game_stop_build_id": 413}), encoding="utf-8")
    assert cli.resolve_on_stop_career_build_id(args, cfg) == 410
    (ops / "certified_build.json").write_text(json.dumps(cert), encoding="utf-8")

    # Case 4: opted out / rolled back -> keep 408
    monkeypatch.setattr(running, "waits", lambda path: False)
    st = career.load(home)
    assert st is not None
    st["auto_upgrade_build"] = False
    career.save(home, st)
    assert cli.resolve_on_stop_career_build_id(args, cfg) == 408

    st["auto_upgrade_build"] = True
    st["build_rollbacks"] = [{"failed_build": 410, "reverted_to": 408}]
    career.save(home, st)
    assert cli.resolve_on_stop_career_build_id(args, cfg) == 408

