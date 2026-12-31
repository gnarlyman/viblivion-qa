"""Exercise a fresh launch and its input turns using the fake shim mailbox."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests.test_play_session import REPO, FakeGame, FakeSymbols
from vibqa.config import AppConfig
from vibqa.play import cli
from vibqa.play import session as S
from vibqa.play.drivers import MockDriver
from vibqa.play.store import load_turns
from vibqa.runners import viblivion_runner
from vibqa.sandbox import get_ini_key


class FreshGame(FakeGame):
    def __init__(self, *args: Any, menu: int, **kwargs: Any) -> None:
        self.menu = menu
        self.name = "Enter character name."
        super().__init__(*args, **kwargs)

    def _extra_obs(self) -> dict[str, Any]:
        label = {1044: "New Game", 1001: "Yes", 1036: "Done"}.get(self.menu)
        in_world = self.menu in (0, 1036)
        return {
            "mode": 2 if self.menu else 1,
            "top_menu": self.menu,
            "cell_id": "0009776E" if in_world else None,
            "valid": {"im": True, "target": True, "player": in_world, "cell": in_world},
            "cursor": [8, 8],
            "menu_tiles": [
                {
                    "i": 0,
                    "id": 1,
                    "n": "button_0",
                    "v": 1,
                    "tg": 1,
                    "s": label,
                    "x": 20,
                    "y": 30,
                    "w": 70,
                    "h": 40,
                }
            ] + ([dict(i=1, id=10, n="race_name", v=1, tg=1, s=self.name, x=50, y=90, w=90, h=10)]
                 if self.menu == 1036 else [])
            if label
            else [],
        }

    def _run_turn(self, text: str) -> tuple[str, int]:
        reason, ran = super()._run_turn(text)
        if self.menu == 1036 and " mouse_button 0 up" in text and self.name == "Enter character name.":
            self.name = "|"
        elif self.menu == 1036 and self.name == "|" and " key_down 0x1E" in text:
            self.name = "Ab|"
        elif " mouse_button 0 up" in text:
            self.menu = {1044: 1001, 1001: 1036, 1036: 0}[self.menu]
        return reason, ran


@pytest.fixture
def fresh_launch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[AppConfig, Path]:
    shim = tmp_path / "shim.dll"
    shim.write_bytes(b"shim")
    monkeypatch.setenv("VIBQA_SHIM_DLL", str(shim))
    monkeypatch.setenv("VIBQA_INPUT_SCRIPT", "must not be inherited")
    monkeypatch.setattr(S, "create_junction", lambda dst, _src: dst.mkdir())
    exe = tmp_path / "Oblivion64.exe"
    exe.write_bytes(b"fake exe")
    runtime = tmp_path / "viblivion"
    runtime.mkdir()
    (runtime / "SDL2.dll").write_bytes(b"real SDL stub")
    cfg = AppConfig(
        repo_root=REPO,
        viblivion_repo=REPO,
        game_dir=tmp_path / "game",
        retail_exe=tmp_path / "retail.exe",
        standins_dir=tmp_path / "standins",
        artifacts_root=tmp_path / "art",
    )
    return cfg, exe


def _session(
    fresh_launch: tuple[AppConfig, Path],
    driver: MockDriver,
    *,
    menu: int = 1044,
    existing_save: bool = False,
    **opts: Any,
) -> S.PlaySession:
    cfg, exe = fresh_launch

    def popen(args: list[str], **kwargs: Any) -> FreshGame:
        if existing_save:
            (Path(kwargs["cwd"]) / "Saves" / "unwanted.ess").touch()
        return FreshGame(args, menu=menu, **kwargs)

    return S.PlaySession(
        cfg,
        exe_path=exe,
        build={"id": 135},
        driver=driver,
        options=S.PlayOptions(
            goal="new_game", senses=3, skip_idle_check=True, keep_sandbox=True, obs_timeout_s=3, **opts
        ),
        popen=popen,
        symbol_check=lambda *_a, **_kw: FakeSymbols(),
    )


def _replies(*actions: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"action": action, "why": "offline input"} for action in actions]


def test_unlimited_title_gate_outlives_the_shim_frame_clock(fresh_launch):
    sess = _session(fresh_launch, MockDriver("noop"), max_turns=None, wall_limit_s=None, max_active_ms=None)
    settings = {key: value for _, key, value in sess._ini_overrides()}
    assert settings["sHarnessLoadSave"] == ""
    assert float(settings["fHarnessQuitAfter"]) > 2**63


def test_new_game_launch_selects_title_and_confirmation_before_typing_name(fresh_launch) -> None:
    select = {"type": "menu_select", "option": 0}
    driver = MockDriver(
        "fixed_list",
        fixed_list=_replies(select, select, {"type": "name_character", "name": "Ab"}, select),
    )
    sess = _session(fresh_launch, driver)
    result = sess.run()
    assert result["stop_reason"] == "done", result
    assert result["first_obs_check"] == {"ok": True, "origin": "new_game", "menu": "title", "saves": 0}
    assert result["preroll"] == [] and result["harness_turns"] == 0
    assert list((sess.sandbox / "Saves").iterdir()) == []
    assert sess.manifest["seed_save_sha256"] is None
    assert sess.manifest["from_node"] is None
    assert len(result["run"]["launches"]) == 1
    env = result["run"]["launches"][0]["env"]
    assert env["VIBQA_ANCHOR_MODE"] == "boot" and env["VIBQA_TURN_NEW_GAME"] == "1"
    assert "VIBQA_INPUT_SCRIPT" not in env
    assert env["ALSOFT_DRIVERS"] == "null"

    ini = (sess.sandbox / "Oblivion.ini").read_text(encoding="latin-1").splitlines()
    stock = (sess.cfg.sandbox_config_dir / "Oblivion_default.ini").read_text(encoding="latin-1").splitlines()
    for key in ("SIntroSequence", "SMainMenuMovieIntro", "SMainMenuMovie"):
        original = get_ini_key(stock, "General", key)
        assert original and get_ini_key(ini, "General", key) == original
    assert get_ini_key(ini, "General", "sHarnessLoadSave") == ""
    assert get_ini_key(ini, "GamePlay", "bGeneralSubtitles") == "1"
    for key in ("fHarnessLoadDelay", "bHarnessGodMode", "bAllowConsole"):
        assert get_ini_key(ini, "General", key) == "0"
    assert float(get_ini_key(ini, "General", "fHarnessQuitAfter") or "0") > sess.opt.wall_limit_s

    turns = load_turns(sess.dir)
    model = [turn for turn in turns if turn["actor"] == "model"]
    assert [turn["action"]["type"] for turn in model] == [
        "menu_select",
        "menu_select",
        "name_character",
        "menu_select",
        "done",
    ]
    assert [turn["model_obs"]["menu"]["kind"] for turn in model[:3]] == [
        "title",
        "message",
        "character_creation",
    ]
    assert model[-1]["model_obs"]["mode"] == "game"
    steps = [t for t in turns if t["actor"] == "skill"]
    clicks = [t["compiled"] for t in steps if t["action"]["kind"] == "click"]
    assert len(clicks) == 4 and all(" mouse_button 0 up" in click for click in clicks)
    assert model[2]["result"]["go_to"]["outcome"] == "name_verified"
    compiled = next(t["compiled"] for t in steps if t["action"]["kind"] == "type_name")
    typed = [line.split()[1:] for line in compiled.splitlines() if line[0].isdigit()]
    assert typed == [
        ["key_down", "0x2A"],
        ["key_down", "0x1E"],
        ["key_up", "0x1E"],
        ["key_up", "0x2A"],
        ["key_down", "0x30"],
        ["key_up", "0x30"],
    ]


def test_guide_uses_each_physical_step_and_preserves_transient_speech(
    fresh_launch, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = FreshGame._extra_obs

    def spoken(game: FreshGame) -> dict[str, Any]:
        obs = original(game)
        if game.menu == 1036:
            obs["hud_since"] = ["Stand back!", "Stand back!"]
        return obs

    monkeypatch.setattr(FreshGame, "_extra_obs", spoken)
    plan = {
        "version": 1,
        "steps": [
            {"id": "start", "instruction": "Choose New", "until": {"menu": "message"}},
            {"id": "speech", "instruction": "Listen", "until": {"text_any": ["Stand back"]}},
            {"id": "wrong", "instruction": "Check another line", "until": {"text_any": ["no such line"]}},
        ],
    }
    plan["source"] = {
        "url": "https://example.org/",
        "section": "a",
        "edition": "PC",
        "sha256": "a" * 64,
        "retrieved": "2026-12-15",
        "attribution": "test",
    }
    path = tmp_path / "custom.json"
    path.write_text(json.dumps(plan), encoding="utf-8")
    select = {"type": "menu_select", "option": 0}
    sess = _session(
        fresh_launch, MockDriver("fixed_list", fixed_list=_replies(select, select)), walkthrough=str(path)
    )
    result = sess.run()
    assert result["walkthrough"]["matched"] == [{"id": "start", "seq": 1}, {"id": "speech", "seq": 2}]
    assert result["walkthrough"]["pending"] == ["wrong"]
    assert result["verdict"] == "unverified"
    model = [t["model_obs"] for t in load_turns(sess.dir) if t["actor"] == "model"]
    assert [m["walkthrough"]["instruction"] for m in model] == ["Choose New", "Listen", "Check another line"]
    assert model[2]["heard"] == ["Stand back!"]
    assert "no such line" not in json.dumps(model)
    assert sess.manifest["walkthrough"] == plan


def test_guide_can_be_disabled(fresh_launch) -> None:
    sess = _session(
        fresh_launch, MockDriver("fixed_list", fixed_list=_replies({"type": "done"})), walkthrough="off"
    )
    assert sess.run()["walkthrough"] is None
    assert "walkthrough" not in load_turns(sess.dir)[0]["model_obs"]


def test_new_game_breath_starts_in_the_world(fresh_launch) -> None:
    sess = _session(fresh_launch, MockDriver("noop"))
    for mode, breath, underwater in [(2, 20, None), (1, 16, 0), (1, 14, 1)]:
        body = {"breath": breath}
        sess._derive_body({"mode": mode, "cell_id": "0001FBB9", "body": body})
        assert body.get("underwater") == underwater


def test_a_lower_full_breath_out_of_water_is_not_underwater(fresh_launch) -> None:
    """AI-290: Haiku v17bo's full breath fell 22.9 -> 19.9 on dry land; it read as underwater for good."""
    sess = _session(fresh_launch, MockDriver("noop"))
    samples = [(22.9, 0, 0), (19.9, 0, 0), (19.9, 0, 0), (18.0, 1, 1), (19.9, 0, 0)]
    for breath, in_water, underwater in samples:
        body = {"breath": breath, "in_water": in_water}
        sess._derive_body({"mode": 1, "cell_id": "0001FBB9", "body": body})
        assert body["underwater"] == underwater, (breath, in_water)


def test_new_game_waiting_at_title_does_not_enter_game(fresh_launch) -> None:
    driver = MockDriver("fixed_list", fixed_list=_replies({"type": "wait", "ms": 500}))
    sess = _session(fresh_launch, driver)
    result = sess.run()
    assert result["stop_reason"] == "done"
    assert result["verdict"] != "passed"
    turns = load_turns(sess.dir)
    assert len(turns) == 2 and all(turn["before"]["top_menu"] == 1044 for turn in turns)
    assert turns[0]["after"]["top_menu"] == 1044


@pytest.mark.parametrize(("menu", "existing_save"), [(0, False), (1044, True)])
def test_new_game_refuses_non_title_or_existing_save(fresh_launch, menu: int, existing_save: bool) -> None:
    sess = _session(fresh_launch, MockDriver("noop"), menu=menu, existing_save=existing_save)
    result = sess.run()
    assert result["stop_reason"] == "invalid_start", result
    assert not load_turns(sess.dir)
    assert not list(sess.mailbox.glob("act_*.txt"))


@pytest.mark.parametrize("opts", [{"from_node": "some-save"}, {"start_seed": 0}])
def test_new_game_refuses_save_and_preroll_options(fresh_launch, opts: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"--from-node|--start-seed"):
        _session(fresh_launch, MockDriver("noop"), **opts)


@pytest.mark.parametrize(
    ("action", "error"),
    [
        ({"type": "raw", "frames": 30, "lines": ["0 key_down 0x29"]}, "raw"),
        ({"type": "go_to", "marker": 0}, "marker"),
        ({"type": "name_character", "name": "Ab"}, "character creation"),
    ],
)
def test_new_game_rejects_forbidden_actions_before_input(
    fresh_launch, action: dict[str, Any], error: str
) -> None:
    driver = MockDriver("fixed_list", fixed_list=_replies(action, action, action))
    driver.name = "external"  # An ordinary external session can request raw turn files.
    sess = _session(fresh_launch, driver)
    result = sess.run()
    assert result["stop_reason"] == "driver_invalid", result
    io = [
        json.loads(line) for line in (sess.dir / "driver_io.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert len(io) == 3 and all(not call["valid"] and error in call["error"] for call in io)
    (only_turn,) = load_turns(sess.dir)
    assert only_turn["action"]["type"] == "wait"  # the safe wait after the failed repair
    assert not any(line[0].isdigit() for line in only_turn["compiled"].splitlines())


def test_new_game_cli_selects_senses_three(fresh_launch, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg, exe = fresh_launch
    parser = argparse.ArgumentParser()
    cli.add_play_parser(parser.add_subparsers(dest="cmd"))
    args = parser.parse_args(["play", "start", "--build-id", "135", "--goal", "new_game", "--driver", "mock"])
    monkeypatch.setattr(
        viblivion_runner, "_pick_viblivion_build", lambda *_: {"id": 135, "exe_path": str(exe)}
    )

    def create_session(_cfg: AppConfig, *, options: S.PlayOptions, **_kwargs: Any) -> Any:
        assert options.goal == "new_game" and options.senses == 3
        return SimpleNamespace(run=lambda: {"verdict": "unverified"})

    monkeypatch.setattr(S, "PlaySession", create_session)
    assert cli._start(cfg, args) == 1  # ending at the title does not satisfy the goal
    assert args.senses == 3


def test_first_playable_cell_supplies_arrival_once_after_character_creation():
    session = S.PlaySession.__new__(S.PlaySession)
    session._entered_world = session._arrival = False
    session._derive_body({"mode": 2, "cell_id": "0x00012345"})
    session._derive_body({"mode": 1, "cell_id": "0x00000000"})
    assert not session._entered_world and not session._arrival
    session._derive_body({"mode": 1, "cell_id": "0x00012345"})
    assert session._entered_world and session._arrival
    session._arrival = False
    session._derive_body({"mode": 1, "cell_id": "0x00012345"})
    assert not session._arrival


def test_a_dead_player_reading_full_health_is_recorded_at_zero():
    """AI-285: DeepSeek v15cg/v15ch lay dead in Anvil while hp read 138, so no death check fired."""
    session = S.PlaySession.__new__(S.PlaySession)
    session._entered_world = True
    me = {"ref": "0x00000014", "life": 2, "dead": 1, "hp": 138.0, "hp_base": 138.0}
    obs = {"mode": 1, "cell_id": "0x0000AC07", "hp": 138.0, "nearby": [me]}
    session._derive_body(obs)
    assert obs["hp"] == 0.0 and obs["hp_raw"] == 138.0
    alive = {"mode": 1, "cell_id": "0x0000AC07", "hp": 98.0, "nearby": [{**me, "life": 0, "dead": 0}]}
    session._derive_body(alive)
    assert alive["hp"] == 98.0 and "hp_raw" not in alive


@pytest.mark.parametrize("form_type,prompt", [(24, "Needs a key"), (23, "Hard"), (24, "Average")])
def test_lock_hint_is_delivered_once_across_a_menu_and_rearms_after_leaving(
    fresh_launch, tmp_path, monkeypatch, form_type, prompt
):
    original = FreshGame._extra_obs
    scenes = iter(["locked", "menu", "locked", "clear", "locked"])

    def scene(game):
        sample = original(game)
        if game.menu == 0:
            state = next(scenes, "locked")
            if state == "menu":
                sample.update(mode=2, top_menu=1001, menu_tiles=[])
            elif state == "locked":
                sample.update(
                    target={"ref": "0x000000A1", "base": "0x000000B1", "form_type": form_type},
                    hud=[prompt],
                )
        return sample

    monkeypatch.setattr(FreshGame, "_extra_obs", scene)
    guide = tmp_path / "guide.txt"
    guide.write_text("Start a game.\n\nThe locked arch in North Hall leads to the garden.")
    select = {"type": "menu_select", "option": 0}
    wait = {"type": "wait", "ms": 100}
    driver = MockDriver(
        "fixed_list",
        fixed_list=_replies(
            select, select, {"type": "name_character", "name": "Ab"}, select, wait, wait, wait, wait
        ),
    )
    # Eight decisions without a save are due for one, which this game cannot make.
    session = _session(fresh_launch, driver, walkthrough=str(guide), checkpoints=False)
    session.world = SimpleNamespace(place=lambda _: "North Hall")
    session.names["000000A1"] = "Arch"
    result = session.run()
    assert result["stop_reason"] == "done", result["detail"]
    views = [t["model_obs"] for t in load_turns(session.dir) if t["actor"] == "model"]
    assert [v["turn"] for v in views if (v.get("walkthrough") or {}).get("reason") == "locked"] == [4, 8]
    assert views[5]["mode"] == "menu"
    assert "walkthrough" not in views[6] and views[6]["target"]["lock_prompt"] == prompt
    assert views[6].get("locked_door") == ("000000A1" if form_type == 24 else None)


def test_a_door_stays_locked_while_the_word_for_its_lock_is_not_back_yet(fresh_launch, monkeypatch):
    """batch1_good_205 closed the lock menu, saw a door that was only closed, and opened the menu again."""
    original, scenes = FreshGame._extra_obs, iter([["Hard"], None, [], ["Quicksaving..."], ["North Hall"]])

    def scene(game):
        sample = original(game)
        if game.menu == 0:
            hud = next(scenes, ["North Hall"])
            sample.update({"mode": 2, "top_menu": 1014, "menu_tiles": []} if hud is None else {
                "target": {"ref": "0x000000A1", "base": "0x000000B1", "form_type": 24}, "hud": hud})
        return sample

    monkeypatch.setattr(FreshGame, "_extra_obs", scene)
    select, wait = {"type": "menu_select", "option": 0}, {"type": "wait", "ms": 100}
    replies = _replies(select, select, {"type": "name_character", "name": "Ab"}, select, *[wait] * 5)
    session = _session(fresh_launch, MockDriver("fixed_list", fixed_list=replies), checkpoints=False)
    session.world = SimpleNamespace(place=lambda _: "North Hall")
    session.names["000000A1"] = "North Hall"
    session.run()
    views = [t["model_obs"] for t in load_turns(session.dir) if t["actor"] == "model"][4:9]
    assert [(v.get("locked_door"), (v.get("target") or {}).get("lock_prompt")) for v in views] == [
        ("000000A1", "Hard"), (None, None), ("000000A1", "Hard"), ("000000A1", "Hard"), (None, None)]


@pytest.mark.parametrize("over", [{"mode": 2, "top_menu": 1038}, {"hp": 0.0}])
@pytest.mark.parametrize("startled", [False, True])
def test_a_game_that_was_lost_while_a_model_thought_is_over(fresh_launch, over, startled):
    """Martin was slain while the planner thought, and rt_life_29 chose a save in the load menu (AI-681)."""
    select, wait = {"type": "menu_select", "option": 0}, {"type": "wait", "ms": 100}
    replies = _replies(select, select, {"type": "name_character", "name": "Ab"}, select, wait, wait, wait)
    session = _session(fresh_launch, MockDriver("fixed_list", fixed_list=replies), checkpoints=False)
    decide, asked = session._decide, []

    def slow(*args, **kwargs):
        asked.append(decide(*args, **kwargs))
        if len(asked) == 6:
            session.cur = {**session.cur, **over}
            if startled:
                raise S.P.Overtaken("menu")
        return asked[-1]

    session._decide = slow
    assert session.run()["stop_reason"] == ("load_menu" if "mode" in over else "dead")
    assert len(asked) == 6
    assert sum(t["actor"] == "model" for t in load_turns(session.dir)) == 5  # and nothing was clicked


def test_completed_jobs_stay_bounded_with_a_searchable_history(fresh_launch):
    session = _session(fresh_launch, MockDriver("fixed_list", fixed_list=[]))
    session._senses = lambda *a: {"mode": "game"}
    session.completed_quests = [f"Job {i}" for i in range(50)]
    assert session._model_obs({}, 2, None)["recently_completed"] == ["Job 47", "Job 48", "Job 49"]
    action = dict(type="consult", topic="completed", query="job 2")
    result = session._skill_for(action)()
    assert result["count"] == 11 and result["quests"][0] == "Job 29"
    assert session._skill_for(dict(action, page=2))()["quests"] == ["Job 21", "Job 20", "Job 2"]
    assert not session._skill_for(dict(action, query="unused"))()["quests"]


def test_critical_saved_wear_shows_only_in_safe_play_and_clears_during_repair(fresh_launch):
    s = _session(fresh_launch, MockDriver("fixed_list", fixed_list=[]))
    view = dict(mode="game")
    s._senses = lambda *a: dict(view)
    s.goal = S.load_goal("field_training")
    s.training = S.advancement.Training({}, {}, {}, durability={"00000001": ("ARMO", "Buckler", 100, False)})
    s.saved_wear = {"00000001": 5}
    obs = {"possessions": dict(items_complete=True, items=[
        dict(id="00000001", count=1, ft=20, equipped=True), dict(id="0000000C", count=2, ft=27),
    ])}
    assert s._model_obs(obs, 0, None)["maintenance"]["repair_hammers"] == 2
    view.update(mode="menu", menu=dict(kind="inventory", options=[dict(i=3, label="Scroll down")]))
    assert "Scroll down" in s._model_obs(obs, 1, None)["maintenance"]["check"]
    view["menu"]["options"].append(dict(i=7, label="Miscellaneous tab"))
    assert "Miscellaneous tab" in s._model_obs(obs, 1, None)["maintenance"]["check"]
    view["menu"]["options"].append(dict(i=4, label="Repair Hammer"))
    assert "Scroll" not in s._model_obs(obs, 1, None)["maintenance"]["check"]
    view["menu"]["kind"] = "item_selection"
    assert "maintenance" not in s._model_obs(obs, 1, None)
    view["menu"]["kind"] = "inventory"
    view["menu"]["options"].clear()
    assert "Scroll" not in s._model_obs(obs, 1, None)["maintenance"]["check"]
    view.pop("menu")
    view.update(mode="game")
    view.update(nearby=[dict(hostile=True, dead=False)])
    assert "maintenance" not in s._model_obs(obs, 1, None)
    view.pop("nearby")
    s._progress_event = "repair_attempt"
    assert "maintenance" not in s._model_obs(obs, 2, None)
    s._progress_event = None
    s.saved_wear["00000001"] = 80
    assert "maintenance" not in s._model_obs(obs, 3, None)


def test_self_directed_campaign_only_delivers_quest_walkthroughs_on_request(fresh_launch):
    s = _session(fresh_launch, MockDriver("fixed_list", fixed_list=[]))
    s._senses = lambda *a: {"mode": "game"}
    s.goal = S.load_goal("field_training")
    s.guide = S.Walkthrough(S.load_plan(Path(S.__file__).parent / "walkthroughs/field_training.txt"))
    shown = s._model_obs({}, 0, None)
    assert "walkthrough" not in shown and "choose" in shown["your_plan"]
    lookup = s._skill_for(dict(type="consult", topic="guide", query="Anvil Fighters Guild"))()
    assert "Azzan" in json.dumps(lookup["walkthrough_entry"])  # an entry of the quest guide (AI-585)
    lookup = s._skill_for(dict(type="consult", topic="guide", query="Opportunities"))()
    requested = s._model_obs({}, 1, dict(action="consult", result=lookup))
    assert "Opportunities" in requested["walkthrough"]["instruction"]
    assert "walkthrough" not in s._model_obs({}, 2, None)
    s.goal.pop("self_directed")
    assert s._model_obs({}, 0, None)["walkthrough"]["reason"] == "start"


def test_reference_guide_checked_only_against_saved_journal_by_exact_title(fresh_launch):
    session = _session(fresh_launch, MockDriver("fixed_list", fixed_list=[]))
    session._senses = lambda *a: {"mode": "game"}
    session.guide = S.Walkthrough(S.load_plan(Path(S.__file__).parent / "walkthroughs/field_training.txt"))
    session.quest_catalog = {
        1: S.quest_log.Quest("Lost Sheep", ((10, "Find the flock."), (20, "Return to the farmer."))),
        2: S.quest_log.Quest("Other job", ((10, "Find the merchant."),)),
    }
    consult = session._skill_for(dict(type="consult", topic="journal", query="Lost Sheep"))

    def check(title):
        passage = {"instruction": f"{title}. Bring the flock home.", "page": 2, "reason": "requested"}
        last = {"result": {"passage": passage}}
        return session._model_obs({}, 1, last).get("guide_check")

    assert consult()["outcome"] == "unavailable" and not check("Lost Sheep")
    session.saved_journal = S.quest_log.SavedJournal(((2, 10, 0),), 2)
    assert consult()["outcome"] == "not_in_saved_log" and "warning" in check("Lost Sheep")
    assert not check("Lost") and not check("Unrelated")
    session.saved_journal = S.quest_log.SavedJournal(((1, 10, 0), (2, 10, 0)), 2)
    assert check("Lost Sheep")["entry"] == "Find the flock."
    assert consult()["quests"][0]["active"] is False
    session.saved_journal = S.quest_log.SavedJournal(((1, 20, 1), (2, 10, 0), (1, 10, 0)), 2)
    assert check("Lost Sheep")["earlier_saved_excerpts"] == ["Find the flock."]
    session.quest_updates.pending.add("lost sheep")
    assert "earlier_saved_excerpts" not in check("Lost Sheep")
    session.quest_updates.saved()
    session.quest_catalog[3] = session.quest_catalog[1]
    assert not check("Lost Sheep")


def test_guide_looks_up_a_unique_saved_mention_without_resurrecting_old_instructions(fresh_launch):
    s = _session(fresh_launch, MockDriver("fixed_list", fixed_list=[]))
    s.guide = S.Walkthrough(S.load_plan(Path(S.__file__).parent / "walkthroughs/field_training.txt"))
    s.goal["self_directed"] = True
    s.quest_catalog = {
        1: S.quest_log.Quest("The Errand", ((10, "Ask Miriam first."), (15, "Talk to SecretName."),
                                           (20, "Visit Oak Cottage."), (30, "I got paid."))),
        2: S.quest_log.Quest("Post", ((10, "Find Miriam."),)),
    }
    s.saved_journal = S.quest_log.SavedJournal(((1, 20, 2), (1, 10, 0)), 1)
    def lookup(term):
        return s._skill_for(dict(type="consult", topic="guide", query=term))()

    result = lookup("Miriam")
    assert result["outcome"] == "read" and result["guide_match"] is False
    # A word like Rock in an unrelated cave chapter must not win a qualified title.
    specific = lookup("The Errand Fisherman's Rock")
    assert "passage" not in specific and specific["quests"] == result["quests"]
    assert result["quests"][0]["entry"] == "Visit Oak Cottage."
    assert result["quests"][0]["title"] == "The Errand"
    assert result["possible_entries"]["excerpts"] == ["I got paid."]
    assert "passage" not in result
    for query in ("Miri", "SecretName"):
        assert "quests" not in lookup(query)
    s.quest_updates.pending.add("the errand")
    assert "quests" not in lookup("Miriam")
    s.quest_updates.saved()
    s.completed_quests.append("The Errand")
    assert "quests" not in lookup("Miriam")
    s.completed_quests.clear()
    s.saved_journal = S.quest_log.SavedJournal(((2, 10, 0), (1, 20, 2), (1, 10, 0)), 1)
    assert "quests" not in lookup("Miriam")


def test_newly_discovered_quest_with_no_chapter_uses_the_journal_instead_of_a_common_word(fresh_launch):
    s = _session(fresh_launch, MockDriver("fixed_list", fixed_list=[]))
    s.guide = S.Walkthrough(S.load_plan(Path(S.__file__).parent / "walkthroughs/field_training.txt"))
    title = "The Bronze Lantern"
    s.quest_catalog = {1: S.quest_log.Quest(title, ((10, "Call on Pat at the Inn."),))}
    s.saved_journal = S.quest_log.SavedJournal(((1, 10, 0),), 1)
    read = s._skill_for(dict(type="consult", topic="guide", query=title))
    result = read()
    assert "passage" not in result and result["guide_match"] is False
    assert result["quests"][0]["entry"] == "Call on Pat at the Inn."
    s.goal["self_directed"] = True
    s.quest_catalog[1] = S.quest_log.Quest(title, (
        (10, "Call on Pat at the Inn."), (10, "Another opening."),
        (20, "I delivered the parcel."), (20, "Pat turned me away."), (30, "Closed."),
    ))
    view = read()
    assert view["quests"] == result["quests"]
    possible = view["possible_entries"]
    assert "reference" in possible["source"] and "branches" in possible["check"]
    assert possible["excerpts"] == ["I delivered the parcel.", "Pat turned me away."]
    assert not any(k in possible for k in ("stage", "target", "ref"))
    s.saved_journal = S.quest_log.SavedJournal(((1, 20, 0),), 1)
    assert "possible_entries" not in read()
    s.saved_journal = S.quest_log.SavedJournal((), 0)
    assert read()["possible_entries"]["excerpts"] == ["Call on Pat at the Inn.", "Another opening."]
    s.saved_journal = S.quest_log.SavedJournal(((1, 10, 0),), 1)
    s.quest_updates.observe(dict(hud_since=["Quest updated: The Bronze Lantern"]))
    pending = read()
    assert "possible_entries" not in pending
    assert pending["outcome"] == "pending_checkpoint" and not pending["quests"]
    assert s._skill_for(dict(type="consult", topic="guide", page=1))()["passage"]["page"] == 1
    # A quest that has an entry of its own is told from there (AI-585).
    s.quest_catalog[2] = S.quest_log.Quest("Canvas the Castle", ((10, "A portrait."),))
    chapter = s._skill_for(dict(type="consult", topic="guide", query="Canvas the Castle"))()
    assert chapter["walkthrough_entry"]["quest"] == "Canvas the Castle"


def test_newer_quest_notice_hides_old_assignment_until_safe_save(fresh_launch):
    session = _session(fresh_launch, MockDriver("fixed_list", fixed_list=[]))
    session._senses = lambda *a: {"mode": "game"}
    session.guide = S.Walkthrough(S.load_plan(Path(S.__file__).parent / "walkthroughs/field_training.txt"))
    session.quest_catalog = {
        1: S.quest_log.Quest("Lost Sheep", ((10, "Find the flock."), (20, "Return home."))),
        2: S.quest_log.Quest("Market", ((10, "Find the merchant."),)),
    }
    session.saved_journal = S.quest_log.SavedJournal(((1, 10, 0), (2, 10, 0)), 2)
    read = session._skill_for(dict(type="consult", topic="journal", query="Lost Sheep"))
    other = session._skill_for(dict(type="consult", topic="journal", query="Market"))
    assert "Find the flock" in read()["quests"][0]["entry"]
    obs = dict(hud_since=["Quest updated: Lost Sheep", "Goodbye."])
    session.quest_updates.observe(obs)
    assert read()["outcome"] == "pending_checkpoint" and not read()["quests"]
    assert other()["quests"][0]["entry"] == "Find the merchant."
    last = dict(result=dict(passage=dict(instruction="Lost Sheep. Find the flock.", page=2)))
    shown = session._model_obs({}, 1, last)["guide_check"]
    assert "warning" in shown and "entry" not in shown
    session.saved_journal = S.quest_log.SavedJournal(((1, 20, 1), (1, 10, 0), (2, 10, 0)), 2)
    session.quest_updates.saved()
    session.quest_updates.observe(obs)
    assert read()["quests"][0]["entry"] == "Return home."
    session.quest_updates.observe({})
    session.quest_updates.observe(obs)
    assert read()["outcome"] == "pending_checkpoint"


def test_recent_quest_reply_survives_a_different_active_journal_and_fades_to_search(fresh_launch):
    session = _session(fresh_launch, MockDriver("fixed_list", fixed_list=[]))
    session._senses = lambda *a: {"mode": "game"}
    notice, line = "Quest updated: Lost Sheep", "Check the meadow tonight."
    rec = {
        "action": {"type": "menu_select", "option": 1},
        "model_obs": {"menu": {
            "kind": "dialogue", "text": ["Farmer"], "options": [{"i": 1, "label": "Stray"}],
        }},
        "model_obs_after": {"heard": [notice, line]},
        "result": {"stop_reason": "clicked", "dialogue": {"lines": [line]}},
    }
    visits = session.progress
    search = session._skill_for(dict(type="consult", topic="briefings", query="farmer stray"))
    visits.remember_visit(dict(rec, result={}))
    assert not search()["count"]
    visits.remember_visit(rec)
    visits.remember_visit({"model_obs_after": {"heard": [notice, "Goodbye."]}})
    session.last_read_quest = {"name": "Go Home", "entry": "Return to town."}
    shown = session._model_obs({}, 1, None)
    assert shown["recent_quest_dialogue"] == {
        "speaker": "Farmer", "quest": "Lost Sheep", "topic": "Stray", "reply": line,
    }
    assert shown["last_read_quest"]["name"] == "Go Home"
    for _ in range(12):
        visits.remember_visit({"action": {"type": "consult"}})
    assert "recent_quest_dialogue" not in session._model_obs({}, 13, None)
    session.node = {"node_id": "resume"}
    assert session._model_obs({}, 0, None)["recent_quest_dialogue"] == shown["recent_quest_dialogue"]
    assert search()["briefings"] == [shown["recent_quest_dialogue"]]
    visits.remember_visit({"model_obs_after": {"heard": [notice]}})
    assert not search()["count"]
    visits.remember_visit(rec)
    visits.remember_visit({"model_obs_after": {"heard": ["Quest completed: Lost Sheep"]}})
    assert not search()["count"] and not visits.recent_briefing()
    visits.remember_visit(dict(rec, model_obs_after={"heard": ["Quest completed: Lost Sheep", line]}))
    completed = visits.recent_briefing()
    assert completed["completed"] and completed["reply"] == line
    assert search()["briefings"] == [completed]


def test_pending_progress_distinguishes_live_menu_from_saved_ranks(fresh_launch):
    session = _session(fresh_launch, MockDriver("fixed_list", fixed_list=[]))
    view = {"mode": "menu", "menu": {"kind": "inventory", "options": []}}
    session._senses = lambda *args: dict(view)
    session.training_focus = ("Strength", "Speed", "Agility")
    assert "pending_checkpoint" not in session._model_obs({}, 1, None)
    session._progress_event = "skill_notice"
    shown = session._model_obs({}, 2, None)
    assert shown["pending_checkpoint"]["event"] == "skill_notice"
    assert shown["pending_checkpoint"]["focus"] == list(session.training_focus)
    assert "last_checkpoint" not in shown
    assert "pending_checkpoint" in session._model_obs({}, 3, None)
    view.clear()
    view.update(mode="game")
    assert "pending_checkpoint" not in session._model_obs({}, 4, None)
    session._progress_event = None
    view.update(mode="menu")
    assert "pending_checkpoint" not in session._model_obs({}, 5, None)


def test_remember_only_the_entry_read_in_the_active_quest_menu(fresh_launch):
    session = _session(fresh_launch, MockDriver("fixed_list", fixed_list=[]))
    session._scene_lines = ["Quest updated: Test", "Stay here."]
    view = {"mode": "game", "hp": 100}
    session._senses = lambda *a: dict(view)

    def observe():
        return session._model_obs({}, 1, None)

    assert observe().get("recent_speech_and_notices") == ["Stay here."]
    entries = [{"label": "Test", "detail": "Keep watch."}, {"label": "Test", "detail": "Find shop."}]
    menu = {"kind": "map", "text": ["Completed Quests"], "options": entries}
    view.update(mode="menu", menu=menu)
    observe()
    assert not session.last_read_quest
    menu["text"] = ["Active Quest", "10:42 pm"]
    observe()
    view.clear()
    view.update(mode="game")
    session.heard = ["Goodbye."]
    assert observe()["last_read_quest"] == {"name": "Test", "entry": "Keep watch."}
    session.heard = ["Quest updated: Test"]
    assert "last_read_quest" not in observe()
    session.heard.clear()
    assert "last_read_quest" not in observe()
    # A journal popup can interrupt an action without any accompanying HUD line.
    session.last_read_quest = {"name": "Test", "entry": "Keep watch."}
    view.update(mode="menu", menu={"kind": "generic", "text": ["Report back.", "Test", "Quest updated"]})
    tiles = [
        dict(v=1, n="qadd_quest_name", s="Test"), dict(v=1, n="map_item_body", s="Report back."),
        dict(v=0, n="map_item_body", s="Hidden."),
    ]
    session._model_obs(dict(menu_class=1011, menu_tiles=tiles), 2, None)
    assert session.last_read_quest == {"name": "Test", "entry": "Report back."}
    tiles[1]["v"] = 0
    session._model_obs(dict(menu_class=1011, menu_tiles=tiles), 3, None)
    assert not session.last_read_quest


def test_interrupted_arrival_rejects_premature_done_at_the_same_gate(fresh_launch, monkeypatch):
    select = {"type": "menu_select", "option": 0}
    driver = MockDriver("fixed_list", fixed_list=_replies(select, {"type": "done"}, select))
    session = _session(fresh_launch, driver)
    real_judge = session._judge

    def judge():
        # Reuse the fake's first modal as a notification. The transition judge
        # itself is exercised with physical samples in test_play_exit_transition.
        if session.cur.get("top_menu") == 1001:
            return {"checks": {"exit_turn": 1, "exterior_notice": True}}
        return real_judge()

    monkeypatch.setattr(session, "_judge", judge)
    result = session.run()
    assert result["stop_reason"] == "done", result
    decisions = [t for t in session.turns if t["actor"] == "model"]
    assert [t["action"]["type"] for t in decisions] == ["menu_select", "menu_select", "done"]
    assert decisions[1]["model_obs"]["last"]["resume_play"]
    rejected, retry = decisions[1]["decision"]["calls"]
    assert "resume play" in rejected["error"] and retry["error"] is None
    assert "resume_play" not in decisions[2]["model_obs"]["last"]
    assert len(decisions[2]["decision"]["calls"]) == 1
    assert result["verdict"] != "passed"


@pytest.mark.parametrize("images", [False, True])
def test_driver_rules_describe_available_view_and_record_the_rendered_hash(fresh_launch, images):
    session = _session(fresh_launch, MockDriver("fixed_list", fixed_list=[]), driver_images=images)
    assert ("requests a screenshot" in session.rules) == images
    assert ("text-only" in session.rules) != images
    assert "{inspect_mode}" not in session.rules
    assert '{"type":"activate"}' in session.rules and "never add ref" in session.rules
    session.run()
    assert session.manifest["prompt_sha256"] == S._sha256_text(session.rules)


def test_tutorial_journal_tip_explains_it_is_optional_and_not_a_loop(fresh_launch):
    session = _session(fresh_launch, MockDriver("fixed_list", fixed_list=[]))
    session.quest_catalog = {
        1: S.quest_log.Quest(
            "Tutorial",
            ((36, "Click on the spell icon at the bottom of the journal to bring up the magic tab."),),
        )
    }
    session.saved_journal = S.quest_log.SavedJournal(((1, 36, 0),), 1)
    result = session._skill_for(dict(type="consult", topic="journal", query="Tutorial"))()
    assert result["outcome"] == "read" and result["quests"][0]["entry"].startswith("Click on")
    assert "optional lesson tips" in result["tutorial_note"]
    assert "two honest attempts" in result["tutorial_note"]
    session.quest_catalog = {1: S.quest_log.Quest("Lost Sheep", ((10, "Find the flock."),))}
    session.saved_journal = S.quest_log.SavedJournal(((1, 10, 0),), 1)
    other = session._skill_for(dict(type="consult", topic="journal", query="Lost Sheep"))()
    assert "tutorial_note" not in other
