"""AI play runs the threads a player's game runs. Scenario runs stay repeatable."""

from pathlib import Path

from vibqa.play import session as S
from vibqa.play import symbols
from vibqa.sandbox import build_ini_lines, get_ini_key, write_instance_ini

BASE = Path(__file__).resolve().parents[1] / "sandbox_config" / "Oblivion_default.ini"
# The game's own defaults for these are on (RHIConfig.cpp, FpsUnlock.cpp, ModelLoader, PathBuilder.cpp).
THREADED = (
    ("BackgroundLoad", "bBackgroundCellLoads"),
    ("BackgroundLoad", "bLoadHelmetsInBackground"),
    ("PathFinding", "bUseBackgroundPathing"),
)


def _staged(tmp_path, monkeypatch) -> list[str]:
    seen: dict = {}
    monkeypatch.setattr(S, "write_instance_ini", lambda *a, **k: seen.update(args=a, kw=k))
    monkeypatch.setattr(S, "create_junction", lambda *a: None)
    exe, shim, seed = (tmp_path / n for n in ("Oblivion64.exe", "shim.dll", "seed.ess"))
    config = tmp_path / "config"
    (tmp_path / "viblivion").mkdir()
    config.mkdir()
    sdl = tmp_path / "viblivion" / "SDL2.dll"
    for f in (exe, shim, seed, sdl, config / "Plugins.txt", config / "DLCList.txt"):
        f.write_bytes(b"x")
    ses = object.__new__(S.PlaySession)
    ses.sandbox, ses.exe, ses.fresh, ses.new_game = tmp_path / "sb", exe, False, False
    ses.seed_save, ses.ordered = (lambda: seed), (640, 480)
    ses.opt = type("O", (), dict(width=640, height=480, max_active_ms=1000, allow_console=False,
                                 music_enabled=False))()
    ses.cfg = type("C", (), dict(sandbox_config_dir=config, shim_dll=shim, game_dir=tmp_path))()
    ses._stage_sandbox()
    out = write_instance_ini(BASE.parent, tmp_path, **seen["kw"])
    return out.read_text(encoding="latin-1").splitlines()


def test_ai_play_keeps_the_players_threads_on(tmp_path, monkeypatch) -> None:
    lines = _staged(tmp_path, monkeypatch)
    assert get_ini_key(lines, "Display", "iRHIWorkerThreads") == "1"
    assert get_ini_key(lines, "HAVOK", "bPhysicsInterpolation") == "1"
    for section, key in THREADED:
        assert get_ini_key(lines, section, key) in (None, "1"), key


def test_scenario_runs_keep_background_loading_off() -> None:
    lines = build_ini_lines(BASE, engine="viblivion")
    assert [get_ini_key(lines, section, key) for section, key in THREADED] == ["0", "0", "0"]


def test_the_shim_is_told_where_the_games_frame_counters_are() -> None:
    offsets = {key for key, _, _ in symbols.SLEEP_OFFSET_SPECS}
    assert {"off_ren_device", "off_vk_api_frame", "off_vk_exec_frame"} <= offsets
    assert {"rt_busy", "rhi_renderer", "vt_vk_device"} <= symbols.SLEEP_SYMBOLS.keys()
