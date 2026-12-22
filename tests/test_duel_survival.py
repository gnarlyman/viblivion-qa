import json
import subprocess
from types import SimpleNamespace

import pytest

from tools import duel_survival as lab_runner
from tools.duel_survival import Survival, classify, console


def observe(*, hp=176, nearby=(), action=None, ref=None, outcome=None, mode="game", cell="000231AD"):
    last = {"action": action, "ref": ref, "result": {"outcome": outcome}} if action else None
    return {"mode": mode, "hp": hp, "nearby": list(nearby), "last": last, "cell": cell}


def actor(ref="FF002035", name="Dremora Caitiff", *, dead=False, hostile=False, dist=100):
    return {"ref": ref, "name": name, "dead": dead, "hostile": hostile, "type": "NPC_", "dist": dist}


def spawn_first(lab):
    assert lab.next_action(observe()) == console("coc TestingHall")
    assert lab.next_action(observe(action="console", outcome="ran")) == {"type": "wait", "ms": 500}
    assert lab.next_action(observe(action="wait")) == console("player.placeatme 00000FCE 1")


def attack_first(lab):
    spawn_first(lab)
    assert lab.next_action(observe(nearby=[actor()], action="console", outcome="ran")) == console(
        "FF002035.startcombat player"
    )
    assert lab.next_action(
        observe(hp=170, nearby=[actor(hostile=True)], action="console", outcome="ran")
    ) == {"type": "attack", "ref": "FF002035", "style": "duel"}


def test_clannfear_uses_the_creature_and_rejects_an_adventurer():
    lab = Survival(["clannfear"], [], 0)
    lab.next_action(observe())
    lab.next_action(observe(action="console", outcome="ran"))
    assert lab.next_action(observe(action="wait")) == console("player.placeatme 00034EA3 1")
    action = lab.next_action(observe(nearby=[actor(name="Adventurer")], action="console", outcome="ran"))
    assert action["type"] == "give_up" and lab.outcome == "spawn_unconfirmed"


def test_survives_two_foes_using_one_health_pool():
    lab = Survival(["dremora_caitiff", "dremora_caitiff"], [], 0)
    attack_first(lab)
    assert lab.next_action(observe(hp=108, action="attack", ref="FF002035", outcome="killed")) == console(
        "player.placeatme 00000FCE 1"
    )
    assert lab.next_action(
        observe(hp=108, nearby=[actor(), actor("FF002036", hostile=True)], action="console", outcome="ran")
    ) == {"type": "attack", "ref": "FF002036", "style": "duel"}
    done = lab.next_action(
        observe(
            hp=56, nearby=[actor("FF002036", dead=True)], action="attack", ref="FF002036", outcome="killed"
        )
    )
    assert done["type"] == "done"
    assert lab.outcome == "survived"
    assert lab.index == 2
    assert [row["hp_before_spawn"] for row in lab.fights] == [176, 108]
    assert [row["hp_after"] for row in lab.fights] == [108, 56]
    assert [lab.hp_start, lab.hp_sampled_min, lab.hp_end] == [176, 56, 56]


@pytest.mark.parametrize(
    ("outcome", "rows", "ref", "expected"),
    [
        ("hp_low", [], "FF002035", "hp_low"),
        ("lost", [], "FF002035", "lost"),
        ("timeout", [actor(dead=True)], "FF002035", "timeout"),
        ("killed", [actor()], "FF002035", "kill_unconfirmed"),
        ("killed", [actor(dead=True)], "FF002036", "attack_unconfirmed"),
    ],
)
def test_non_kill_ends_the_sequence(outcome, rows, ref, expected):
    lab = Survival(["dremora_caitiff", "scamp"], [], 0)
    attack_first(lab)
    assert lab.next_action(observe(hp=40, nearby=rows, action="attack", ref=ref, outcome=outcome)) == {
        "type": "give_up",
        "reason": expected,
    }
    assert lab.index == 0
    assert len(lab.fights) == 1


def test_death_takes_priority_over_a_kill():
    lab = Survival(["dremora_caitiff", "scamp"], [], 0)
    attack_first(lab)
    assert lab.next_action(
        observe(hp=0, nearby=[actor(dead=True)], action="attack", ref="FF002035", outcome="killed"),
        raw_hp=0,
    ) == {"type": "give_up", "reason": "dead"}
    assert lab.hp_sampled_min == lab.hp_end == 0


@pytest.mark.parametrize("pack", [False, True])
def test_rounded_zero_hp_does_not_end_a_living_trial(pack):
    lab = attack_pack() if pack else Survival(["dremora_caitiff"], [], 0)
    if not pack:
        attack_first(lab)
    ref = "FF002036" if pack else "FF002035"
    observation = observe(hp=0.0, action="attack", ref=ref, outcome="killed")
    observation["last"]["result"]["also_killed"] = ["FF002035"] if pack else []
    assert lab.next_action(observation, raw_hp=0.04)["type"] == "done"
    assert lab.hp_sampled_min == lab.hp_end == 0.04


def test_unconfirmed_zero_hp_requires_terminal_death_evidence():
    lab = Survival(["dremora_caitiff"], [], 0)
    attack_first(lab)
    assert lab.next_action(observe(hp=0.0, action="attack", ref="FF002035", outcome="killed")) == {
        "type": "give_up",
        "reason": "player_health_unconfirmed",
    }
    assert classify(lab.outcome, "give_up") == ("invalid", "player_health_unconfirmed")
    assert classify(lab.outcome, "dead") == ("lost", "dead")


def test_attack_result_is_preserved_while_menu_is_open():
    lab = Survival(["dremora_caitiff", "scamp"], [], 0)
    attack_first(lab)
    assert lab.next_action(
        observe(hp=None, mode="menu", action="attack", ref="FF002035", outcome="menu_opened")
    ) == {"type": "give_up", "reason": "menu_opened"}
    assert lab.fights[-1]["result"] == {"outcome": "menu_opened"}


def test_setup_precedes_spawn_and_rep_delay_follows_first_spawn_only():
    setup = "player.restoreav health 12"
    lab = Survival(["dremora_caitiff", "scamp"], [setup], 2)
    assert lab.next_action(observe(hp=100)) == console("coc TestingHall")
    assert lab.next_action(observe(hp=100, action="console", outcome="ran"))["type"] == "wait"
    assert lab.next_action(observe(hp=100, action="wait")) == console(setup)
    assert lab.next_action(observe(hp=112, action="console", outcome="ran")) == console(
        "player.placeatme 00000FCE 1"
    )
    assert lab.fights[0]["hp_before_spawn"] == lab.hp_start == 112
    assert lab.next_action(observe(hp=112, nearby=[actor()], action="console", outcome="ran")) == {
        "type": "wait",
        "ms": 340,
    }
    assert lab.next_action(observe(hp=112, nearby=[actor()], action="wait")) == console(
        "FF002035.startcombat player"
    )
    assert (
        lab.next_action(observe(hp=112, nearby=[actor(hostile=True)], action="console", outcome="ran"))[
            "type"
        ]
        == "attack"
    )
    assert lab.next_action(observe(hp=102, action="attack", ref="FF002035", outcome="killed")) == console(
        "player.placeatme 0002D802 1"
    )
    assert lab.next_action(
        observe(hp=102, nearby=[actor("FF002036", "Scamp")], action="console", outcome="ran")
    ) == console("FF002036.startcombat player")


def test_setup_stops_when_teleport_leaves_player_outside_testing_hall():
    lab = Survival(["scamp"], ["player.restoreav health 12"], 0)
    exterior = "0000DB46"
    assert lab.next_action(observe(cell=exterior)) == console("coc TestingHall")
    assert lab.next_action(observe(action="console", outcome="ran", cell=exterior)) == {
        "type": "wait",
        "ms": 500,
    }
    assert lab.next_action(observe(action="wait", cell=exterior)) == {
        "type": "give_up",
        "reason": "arena_unconfirmed",
    }
    assert lab.fights == []


def test_first_foe_is_rechecked_after_rep_delay():
    lab = Survival(["dremora_caitiff"], [], 2)
    spawn_first(lab)
    assert lab.next_action(observe(nearby=[actor()], action="console", outcome="ran"))["type"] == "wait"
    assert lab.next_action(observe(nearby=[actor(dead=True)], action="wait")) == {
        "type": "give_up",
        "reason": "combat_unconfirmed",
    }


def attack_pack():
    lab = Survival(["dremora_caitiff", "dremora_caitiff"], [], 0, pack=True)
    spawn_first(lab)
    first = actor(dist=150)
    second = actor("FF002036", dist=80)
    assert lab.next_action(observe(nearby=[first], action="console", outcome="ran")) == console(
        "player.placeatme 00000FCE 1"
    )
    assert lab.next_action(observe(nearby=[first, second], action="console", outcome="ran")) == console(
        "FF002036.startcombat player"
    )
    second["hostile"] = True
    assert lab.next_action(observe(nearby=[first, second], action="console", outcome="ran")) == console(
        "FF002035.startcombat player"
    )
    first["hostile"] = True
    assert lab.next_action(observe(nearby=[first, second], action="console", outcome="ran")) == {
        "type": "attack",
        "ref": "FF002036",
        "style": "duel",
    }
    return lab


def test_pack_attacks_survivor_after_first_kill():
    lab = attack_pack()
    assert lab.next_action(
        observe(hp=108, nearby=[actor(hostile=True)], action="attack", ref="FF002036", outcome="killed")
    ) == {"type": "attack", "ref": "FF002035", "style": "duel"}
    assert (
        lab.next_action(observe(hp=56, action="attack", ref="FF002035", outcome="killed"))["type"] == "done"
    )
    assert lab.remaining_foes() == []


def test_raw_alive_disproves_pack_member_kill_from_earlier_attack():
    lab = attack_pack()
    assert (
        lab.next_action(
            observe(hp=108, nearby=[actor(hostile=True)], action="attack", ref="FF002036", outcome="killed")
        )["ref"]
        == "FF002035"
    )
    assert lab.next_action(
        observe(hp=56, action="attack", ref="FF002035", outcome="killed"),
        raw_alive=frozenset({"FF002036"}),
    ) == {"type": "give_up", "reason": "kill_unconfirmed"}
    assert lab.index == 1
    assert lab.remaining_foes() == [{"foe": "dremora_caitiff", "ref": "FF002036", "state": "alive"}]


@pytest.mark.parametrize("evidence", ["also_killed", "raw_dead", "observed_dead"])
def test_pack_accepts_explicit_incidental_kills(evidence):
    lab = attack_pack()
    rows = [actor(dead=True)] if evidence == "observed_dead" else []
    observation = observe(hp=97, nearby=rows, action="attack", ref="FF002036", outcome="killed")
    raw = frozenset({"FF002035"}) if evidence == "raw_dead" else frozenset()
    if evidence == "also_killed":
        observation["last"]["result"]["also_killed"] = ["FF002035", "FF00FFFF"]
    assert lab.next_action(observation, raw)["type"] == "done"
    assert lab.index == 2
    assert [fight["kill_evidence"] for fight in lab.fights] == [evidence, "duel_killed"]


def test_missing_pack_member_is_not_counted_as_dead():
    lab = attack_pack()
    action = lab.next_action(observe(hp=97, action="attack", ref="FF002036", outcome="killed"))
    assert action == {"type": "give_up", "reason": "remaining_foe_missing"}
    assert lab.index == 1
    assert lab.remaining_foes() == [{"foe": "dremora_caitiff", "ref": "FF002035", "state": "missing"}]


def test_pack_does_not_continue_after_a_nonkill():
    lab = attack_pack()
    observation = observe(hp=48, action="attack", ref="FF002036", outcome="hp_low")
    observation["last"]["result"]["also_killed"] = ["FF002035"]
    assert lab.next_action(observation) == {"type": "give_up", "reason": "hp_low"}
    assert lab.index == 1
    assert lab.remaining_foes()[0]["ref"] == "FF002036"


def test_pull_kill_cannot_be_attributed_to_missing_requested_target():
    lab = attack_pack()
    observation = observe(hp=97, nearby=[actor(dead=True)], action="attack", ref="FF002036", outcome="killed")
    observation["last"]["result"]["pull"] = {"door": "00001234"}
    assert lab.next_action(observation) == {"type": "give_up", "reason": "pull_target_unconfirmed"}
    assert lab.index == 1
    assert lab.remaining_foes()[0]["ref"] == "FF002036"


def test_pull_kill_with_requested_target_explicitly_dead_can_continue():
    lab = attack_pack()
    observation = observe(
        hp=97, nearby=[actor(hostile=True)], action="attack", ref="FF002036", outcome="killed"
    )
    observation["last"]["result"]["pull"] = {"door": "00001234"}
    assert lab.next_action(observation, frozenset({"FF002036"})) == {
        "type": "attack",
        "ref": "FF002035",
        "style": "duel",
    }


def test_raw_deaths_match_the_latest_attack_turn(tmp_path):
    rows = [
        {
            "turn": 5,
            "model_turn": 3,
            "action": {"type": "attack", "ref": "FF002036"},
            "after": {"hp": 0.04, "nearby": [{"ref": "FF002035", "dead": 1}, {"ref": "FF002036", "dead": 0}]},
        },
        {
            "turn": 6,
            "model_turn": 4,
            "action": {"type": "attack", "ref": "FF002036"},
            "after": {"nearby": [{"ref": "FF002036", "dead": 1}]},
        },
    ]
    (tmp_path / "turns.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    request = {"turn": 4, "observation": observe(action="attack", ref="FF002036")}
    after = lab_runner.raw_turn_after(tmp_path, request)
    assert after["hp"] == 0.04
    assert lab_runner.raw_attack_state(after) == (
        frozenset({"FF002035"}),
        frozenset({"FF002036"}),
    )


@pytest.mark.parametrize(
    ("outcome", "stop", "invalid", "expected"),
    [
        ("menu_opened", "give_up", None, ("lost", "menu_opened")),
        ("hp_low", "give_up", None, ("lost", "hp_low")),
        ("timeout", "give_up", None, ("lost", "timeout")),
        ("pull_door_failed", "give_up", None, ("lost", "pull_door_failed")),
        ("pull_target_unconfirmed", "give_up", None, ("invalid", "pull_target_unconfirmed")),
        ("console_failed", "give_up", None, ("invalid", "console_failed")),
        ("wall_limit", "wall_limit", None, ("invalid", "wall_limit")),
        ("survived", "done", None, ("survived", "survived")),
        ("survived", "error", None, ("invalid", "session_error")),
        ("dead", "dead", "source_changed", ("invalid", "source_changed")),
    ],
)
def test_classification(outcome, stop, invalid, expected):
    assert classify(outcome, stop, invalid) == expected


def test_source_fingerprint_rejects_changes(tmp_path):
    path = tmp_path / "duel.py"
    path.write_text("RESUME_PROMOTION = False\n", encoding="utf-8")
    sources = {"duel": lab_runner.fingerprint(path)}
    lab_runner.verify_sources(sources)
    path.write_text("RESUME_PROMOTION = True\n", encoding="utf-8")
    with pytest.raises(lab_runner.SourceChanged, match="Combat source changed"):
        lab_runner.verify_sources(sources)


def test_child_records_sources_before_refusing_a_missing_hook(tmp_path, monkeypatch):
    modules = {}
    for name in lab_runner.COMBAT_MODULES:
        path = tmp_path / f"{name}.py"
        path.write_text(f"# {name}\n", encoding="utf-8")
        modules[f"vibqa.play.{name}"] = SimpleNamespace(__file__=str(path))
    modules["vibqa.play.duel"].RESUME_PROMOTION = True
    shim = tmp_path / "shim.dll"
    shim.write_bytes(b"sample shim")
    monkeypatch.setenv("VIBQA_SHIM_DLL", str(shim))
    monkeypatch.delenv("VIBQA_DUEL_RESUME_PROMOTION", raising=False)
    monkeypatch.setattr(
        lab_runner.importlib.util, "find_spec", lambda name: SimpleNamespace(origin=modules[name].__file__)
    )
    monkeypatch.setattr(lab_runner.importlib, "import_module", modules.__getitem__)
    sources_path = tmp_path / "combat_sources.json"
    assert lab_runner.child_main(sources_path, []) == 2
    report = json.loads(sources_path.read_text(encoding="utf-8"))
    assert set(report["sources"]) == {*lab_runner.COMBAT_MODULES, "shim", "package"}
    assert all(len(row["sha256"]) == 64 for row in report["sources"].values())
    assert report["hooks"] == {"duel.RESUME_PROMOTION": True, "care.SURVIVAL_LAB": None}


def test_stop_requests_normal_teardown_before_escalation(tmp_path, monkeypatch):
    calls = []
    poll = iter([None, None, None])

    def wait(timeout):
        calls.append(("wait", timeout))
        if timeout == 60:
            raise subprocess.TimeoutExpired("test", timeout)

    proc = SimpleNamespace(pid=123, poll=lambda: next(poll), wait=wait, kill=lambda: calls.append(("kill",)))
    monkeypatch.setattr(lab_runner, "request_stop", lambda path: calls.append(("stop", path)))
    monkeypatch.setattr(
        lab_runner.subprocess, "run", lambda argv, **kwargs: calls.append(("tree", argv, kwargs["timeout"]))
    )
    assert "Forced cleanup of session PID 123" in lab_runner.stop_child(proc, tmp_path)
    expected = [("stop", tmp_path), ("wait", 60)]
    if lab_runner.os.name == "nt":
        expected.append(("tree", ["taskkill", "/T", "/F", "/PID", "123"], 10))
    assert calls == [*expected, ("kill",), ("wait", 10)]


def test_unseen_caitiff_still_alive_counts_as_a_pack_loss():
    lab = attack_pack()
    observation = observe(hp=97, action="attack", ref="FF002036", outcome="killed")
    action = lab.next_action(observation, raw_alive=frozenset({"FF002035"}))
    assert action == {"type": "give_up", "reason": "pack_not_cleared"}
    assert lab.remaining_foes()[0]["state"] == "alive"
    assert classify(lab.outcome, "give_up") == ("lost", "pack_not_cleared")


def test_frozen_package_hash_covers_driver_dependencies(tmp_path):
    nested = tmp_path / "play"
    nested.mkdir()
    skills = nested / "skills.py"
    skills.write_text("attack = 1", encoding="utf-8")
    sources = {"package": lab_runner.package_fingerprint(tmp_path)}
    skills.write_text("attack = 2", encoding="utf-8")
    with pytest.raises(lab_runner.SourceChanged):
        lab_runner.verify_sources(sources)
