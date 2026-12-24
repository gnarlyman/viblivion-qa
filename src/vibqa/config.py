"""Configuration loading, Oblivion install auto-detection, and path helpers for viblivion-qa."""

from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

if os.name == "nt":
    import winreg
else:
    winreg = None  # type: ignore[assignment]

DEFAULT_REPO_ROOT = Path(__file__).resolve().parents[2]
# Selects another SDL2 proxy shim DLL for viblivion --shim runs (H-109 experiments).
SHIM_DLL_ENV = "VIBQA_SHIM_DLL"
RETAIL_OBSE_DIR_ENV = "VIBQA_RETAIL_OBSE_DIR"

_COMMON_OBLIVION_DIRS: tuple[Path, ...] = (
    Path(r"C:\Program Files (x86)\Steam\steamapps\common\Oblivion"),
    Path(r"C:\Program Files\Steam\steamapps\common\Oblivion"),
    Path(r"C:\GOG Games\Oblivion"),
    Path(r"C:\Program Files (x86)\GOG Galaxy\Games\Oblivion"),
    Path(r"D:\SteamLibrary\steamapps\common\Oblivion"),
    Path(r"E:\SteamLibrary\steamapps\common\Oblivion"),
)


def _is_valid_oblivion_dir(path: Path) -> bool:
    return (path / "Data" / "Oblivion.esm").is_file() or (path / "Oblivion.exe").is_file()


def _read_reg_str(root: int, subkey: str, value_name: str) -> str:
    if winreg is None:
        return ""
    try:
        with winreg.OpenKey(root, subkey) as key:
            val, _ = winreg.QueryValueEx(key, value_name)
            return str(val).strip() if val else ""
    except OSError:
        return ""


def detect_oblivion_game_dir() -> Path:
    """Auto-detect an installed 2006 Oblivion directory on Windows (Registry, Steam VDF, GOG)."""
    env_dir = os.environ.get("OBLIVION_DIR", "").strip()
    if env_dir:
        cand = Path(env_dir)
        if _is_valid_oblivion_dir(cand):
            return cand

    if winreg is not None:
        reg_probes = (
            (
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\WOW6432Node\Bethesda Softworks\Oblivion",
                "Installed Path",
            ),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Bethesda Softworks\Oblivion", "Installed Path"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\GOG.com\Games\1458058109", "path"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\GOG.com\Games\1458058109", "path"),
        )
        for hkey, sub, val_name in reg_probes:
            raw = _read_reg_str(hkey, sub, val_name)
            if raw:
                cand = Path(raw.rstrip("\\/"))
                if _is_valid_oblivion_dir(cand):
                    return cand

        steam_root_raw = _read_reg_str(
            winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"
        ) or _read_reg_str(
            winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"
        )
        if steam_root_raw:
            steam_root = Path(steam_root_raw)
            direct = steam_root / "steamapps" / "common" / "Oblivion"
            if _is_valid_oblivion_dir(direct):
                return direct
            vdf = steam_root / "steamapps" / "libraryfolders.vdf"
            if vdf.is_file():
                try:
                    txt = vdf.read_text(encoding="utf-8", errors="replace")
                    for m in re.finditer(r'"path"\s+"([^"]+)"', txt):
                        lib = Path(m.group(1).replace("\\\\", "\\"))
                        cand = lib / "steamapps" / "common" / "Oblivion"
                        if _is_valid_oblivion_dir(cand):
                            return cand
                except OSError:
                    pass

    for cand in _COMMON_OBLIVION_DIRS:
        if _is_valid_oblivion_dir(cand):
            return cand

    return _COMMON_OBLIVION_DIRS[0]


def _resolve_cfg_path(raw_val: object, base_dir: Path) -> Path:
    p = Path(str(raw_val))
    if not p.is_absolute():
        return (base_dir / p).resolve()
    return p


def _toml_escape(path_or_str: Path | str) -> str:
    return str(path_or_str).replace("\\", "\\\\")


@dataclass(slots=True)
class PlayConfig:
    """`[play]` table: AI play session limits and the driver role (docs/AI_PLAY_POC_SPEC.md 6.6)."""

    max_turns: int = 80
    driver_timeout_s: float = 120.0
    driver_provider: str = "claude-cli"
    driver_model: str = "claude-opus-5-5"
    driver_base_url: str = ""
    driver_api_key_env: str = ""
    driver_reasoning_effort: str = ""
    driver_images: bool = True
    web_shim: str = ""  # Optional play-only DLL for launches from AI Sessions.
    # Host-wide Viblivion game ceiling (AGENTS.md section 3) that a play session waits under: running
    # Oblivion64 processes or, if larger, running sweeps' pool widths plus running play sessions.
    max_total_games: int = 12
    slot_wait_s: float = 1800.0
    # Free space on the artifacts drive a session needs to start; each game already running keeps another
    # 10 GB. A running session ends itself below half of this. One Kvatch run writes 4-5 GB (2026-12-22).
    min_free_gb: float = 100.0


def _parse_play(raw: object) -> PlayConfig:
    if not isinstance(raw, dict):
        return PlayConfig()
    roles = raw.get("roles") if isinstance(raw.get("roles"), dict) else {}
    drv = roles.get("driver") if isinstance(roles.get("driver"), dict) else {}
    base = PlayConfig()
    provider = str(drv.get("provider", base.driver_provider))
    default_model = base.driver_model if provider == base.driver_provider else ""
    return PlayConfig(
        max_turns=int(raw.get("max_turns", base.max_turns)),
        driver_timeout_s=float(raw.get("driver_timeout_s", base.driver_timeout_s)),
        driver_provider=provider,
        driver_model=str(drv.get("model", default_model)),
        driver_base_url=str(drv.get("base_url", "")),
        driver_api_key_env=str(drv.get("api_key_env", "")),
        driver_reasoning_effort=str(drv.get("reasoning_effort", "")),
        driver_images=bool(drv.get("images", True)),
        web_shim=str(raw.get("web_shim", "")),
        max_total_games=int(raw.get("max_total_games", base.max_total_games)),
        slot_wait_s=float(raw.get("slot_wait_s", base.slot_wait_s)),
        min_free_gb=float(raw.get("min_free_gb", base.min_free_gb)),
    )


@dataclass(slots=True)
class AppConfig:
    repo_root: Path
    viblivion_repo: Path
    game_dir: Path
    retail_exe: Path
    standins_dir: Path
    artifacts_root: Path
    oblivion_host_repo: Path = field(default_factory=lambda: DEFAULT_REPO_ROOT / "scenarios")
    web_host: str = "127.0.0.1"
    web_port: int = 8770
    # Real ms the d3d9 stand-in sleeps per Present (OBLIVION_FRAME_MS). The fixed clock does not
    # depend on it; it only gives Retail's loader threads wall time per frame (H-44).
    retail_frame_ms: int = 16
    # Directory of the config.toml that was loaded (None when no file was found). Untracked build
    # outputs (shim DLL, stand-ins) fall back to it when repo_root lacks them (H-165).
    config_dir: Path | None = None
    play: PlayConfig = field(default_factory=PlayConfig)
    config_file: Path | None = None  # Preserve even a nonstandard --config filename for child CLIs.

    def harness_output(self, *rel: str) -> Path:
        """An untracked harness build output (`tools/.../out/...`) under repo_root, else under config_dir.

        H-165: a sweep run from a git worktree (`PYTHONPATH=<worktree>\\src`) gets repo_root = the
        worktree, where `out/` directories are untracked and absent. The repo that owns config.toml
        has them, so use its copy when repo_root has none. Returns the repo_root path when neither
        exists (the path to build into, and the path a missing-file error names).
        """
        primary = self.repo_root.joinpath(*rel)
        if primary.exists() or self.config_dir is None:
            return primary
        fallback = self.config_dir.joinpath(*rel)
        return fallback if fallback.exists() else primary

    @property
    def sandbox_config_dir(self) -> Path:
        return self.repo_root / "sandbox_config"

    @property
    def scenarios_dir(self) -> Path:
        return self.repo_root / "scenarios"

    @property
    def db_dir(self) -> Path:
        return self.artifacts_root / "db"

    @property
    def db_path(self) -> Path:
        return self.db_dir / "vibqa.sqlite"

    @property
    def artifacts_dir(self) -> Path:
        return self.artifacts_root / "artifacts"

    @property
    def archive_dir(self) -> Path:
        return self.artifacts_root / "archive"

    @property
    def golden_dir(self) -> Path:
        return self.artifacts_root / "golden"

    @property
    def sandboxes_dir(self) -> Path:
        return self.artifacts_root / "sandboxes"

    @property
    def builds_dir(self) -> Path:
        return self.artifacts_root / "builds"

    @property
    def worktrees_dir(self) -> Path:
        return self.artifacts_root / "worktrees"

    @property
    def logs_dir(self) -> Path:
        return self.artifacts_root / "logs"

    @property
    def retail_obse_dir(self) -> Path:
        """Directory holding 32-bit obse_1_2_416.dll and Plugins/*.dll for Retail OBSE scenarios."""
        override = os.environ.get(RETAIL_OBSE_DIR_ENV, "").strip()
        if override:
            p = Path(override).expanduser()
            return p if p.is_absolute() else (self.artifacts_root / p)
        return self.artifacts_root / "obse_retail"

    @property
    def retail_obse_launcher(self) -> Path:
        """32-bit retail_obse_launch.exe helper for injecting obse_1_2_416.dll on Retail runs."""
        cand = self.harness_output("tools", "retail_standins", "out", "retail_obse_launch.exe")
        if cand.is_file():
            return cand
        alt = self.standins_dir / "retail_obse_launch.exe"
        return alt if alt.is_file() else cand

    @property
    def default_shim_dll(self) -> Path:
        return self.harness_output("tools", "vib_shim", "out", "vib_sdl2_shim.dll")

    @property
    def shim_dll(self) -> Path:
        """The SDL2 proxy shim runs use: `VIBQA_SHIM_DLL` (a path; relative = repo root) or the default.

        A run with another DLL records it (`shim_dll_custom`, `shim_dll_sha256` in the run summary), and
        run reuse matches on that sha, so an experimental shim never picks up default-shim results.
        The default falls back to the config repo's copy when repo_root has none (H-165).
        """
        override = os.environ.get(SHIM_DLL_ENV, "").strip()
        if override:
            p = Path(override).expanduser()
            return p if p.is_absolute() else (self.repo_root / p)
        return self.default_shim_dll

    @property
    def shim_dll_is_custom(self) -> bool:
        try:
            return self.shim_dll.resolve() != self.default_shim_dll.resolve()
        except OSError:
            return self.shim_dll != self.default_shim_dll

    def ensure_runtime_dirs(self) -> None:
        for p in (
            self.artifacts_root,
            self.db_dir,
            self.artifacts_dir,
            self.archive_dir,
            self.golden_dir,
            self.sandboxes_dir,
            self.builds_dir,
            self.worktrees_dir,
            self.logs_dir,
        ):
            p.mkdir(parents=True, exist_ok=True)


def find_config_file(config_path: str | Path | None = None) -> Path | None:
    """Locate an explicit or local config.toml (never falling back to config.example.toml)."""
    if config_path is not None:
        p = Path(config_path)
        return p if p.is_file() else None
    env_cfg = os.environ.get("VIBQA_CONFIG")
    if env_cfg:
        p = Path(env_cfg)
        if p.is_file():
            return p
    for base in (Path.cwd(), DEFAULT_REPO_ROOT):
        p = base / "config.toml"
        if p.is_file():
            return p
    return None


def write_default_config(target_path: Path | None = None) -> Path:
    """Generate a local git-ignored config.toml with auto-detected Oblivion paths if missing."""
    dest = Path(target_path) if target_path is not None else (DEFAULT_REPO_ROOT / "config.toml")
    if dest.is_file():
        return dest
    game_dir = detect_oblivion_game_dir()
    unpacked_cand = game_dir / "Oblivion.unpacked.exe"
    retail_exe = unpacked_cand if unpacked_cand.is_file() else (game_dir / "Oblivion.exe")
    content = (
        "# Local machine configuration (auto-generated by `vibqa init`, git-ignored).\n"
        f'game_dir = "{_toml_escape(game_dir)}"\n'
        f'retail_exe = "{_toml_escape(retail_exe)}"\n'
        'viblivion_repo = "..\\\\viblivion"\n'
        'artifacts_root = ".\\\\var"\n'
        'standins_dir = ".\\\\tools\\\\retail_standins\\\\out"\n'
        "\n"
        'web_host = "127.0.0.1"\n'
        "web_port = 8770\n"
    )
    dest.write_text(content, encoding="utf-8")
    return dest


def load_config(config_path: str | Path | None = None) -> AppConfig:
    """Load configuration from config.toml (or portable auto-detected defaults) with VIBQA_HOME override."""
    cfg_file = find_config_file(config_path)
    raw: dict[str, object] = {}
    base_dir = DEFAULT_REPO_ROOT
    if cfg_file is not None:
        base_dir = cfg_file.resolve().parent
        with cfg_file.open("rb") as fh:
            raw = tomllib.load(fh)

    repo_root = (
        _resolve_cfg_path(raw["repo_root"], base_dir)
        if "repo_root" in raw
        else DEFAULT_REPO_ROOT
    )
    artifacts_override = os.environ.get("VIBQA_HOME")
    if artifacts_override:
        artifacts_root = Path(artifacts_override)
    elif "artifacts_root" in raw:
        artifacts_root = _resolve_cfg_path(raw["artifacts_root"], base_dir)
    else:
        artifacts_root = repo_root / "var"

    game_dir = (
        _resolve_cfg_path(raw["game_dir"], base_dir)
        if "game_dir" in raw
        else detect_oblivion_game_dir()
    )
    if "retail_exe" in raw:
        retail_exe = _resolve_cfg_path(raw["retail_exe"], base_dir)
    else:
        unpacked = game_dir / "Oblivion.unpacked.exe"
        retail_exe = unpacked if unpacked.is_file() else (game_dir / "Oblivion.exe")

    viblivion_repo = (
        _resolve_cfg_path(raw["viblivion_repo"], base_dir)
        if "viblivion_repo" in raw
        else (repo_root.parent / "viblivion")
    )
    config_dir = cfg_file.resolve().parent if cfg_file is not None else None
    if "standins_dir" in raw:
        standins_dir = _resolve_cfg_path(raw["standins_dir"], base_dir)
    else:
        # H-165: like the shim DLL, the untracked out/ dir falls back to the config repo's copy.
        standins_dir = repo_root / "tools" / "retail_standins" / "out"
        if not standins_dir.is_dir() and config_dir is not None:
            alt = config_dir / "tools" / "retail_standins" / "out"
            if alt.is_dir():
                standins_dir = alt
    oblivion_host_repo = (
        _resolve_cfg_path(raw["oblivion_host_repo"], base_dir)
        if "oblivion_host_repo" in raw
        else (repo_root / "scenarios")
    )

    return AppConfig(
        repo_root=repo_root,
        viblivion_repo=viblivion_repo,
        oblivion_host_repo=oblivion_host_repo,
        game_dir=game_dir,
        retail_exe=retail_exe,
        standins_dir=standins_dir,
        artifacts_root=artifacts_root,
        web_host=str(raw.get("web_host", "127.0.0.1")),
        web_port=int(raw.get("web_port", 8770)),
        retail_frame_ms=int(raw.get("retail_frame_ms", 16)),
        config_dir=config_dir,
        config_file=cfg_file.resolve() if cfg_file else None,
        play=_parse_play(raw.get("play")),
    )
