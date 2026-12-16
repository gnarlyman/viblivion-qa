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


def test_locked_door_hint_is_delivered_once_across_a_menu_and_rearms_after_leaving(
    fresh_launch, tmp_path, monkeypatch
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
                    target={"ref": "0x000000A1", "base": "0x000000B1", "form_type": 24},
                    hud=["Needs a key"],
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
    session = _session(fresh_launch, driver, walkthrough=str(guide))
    session.world = SimpleNamespace(place=lambda _: "North Hall")
    session.names["000000A1"] = "Arch"
    result = session.run()
    assert result["stop_reason"] == "done", result["detail"]
    views = [t["model_obs"] for t in load_turns(session.dir) if t["actor"] == "model"]
    assert [v["turn"] for v in views if (v.get("walkthrough") or {}).get("reason") == "locked"] == [4, 8]
    assert views[5]["mode"] == "menu"
    assert views[6]["locked_door"] == "000000A1" and "walkthrough" not in views[6]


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
    session.run()
    assert session.manifest["prompt_sha256"] == S._sha256_text(session.rules)
