"""Configuration loading and path helpers for viblivion-qa."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

DEFAULT_REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass(slots=True)
class AppConfig:
    repo_root: Path
    viblivion_repo: Path
    oblivion_host_repo: Path
    game_dir: Path
    retail_exe: Path
    standins_dir: Path
    artifacts_root: Path
    web_host: str = "0.0.0.0"
    web_port: int = 8770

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
    def shim_dll(self) -> Path:
        return self.repo_root / "tools" / "vib_shim" / "out" / "vib_sdl2_shim.dll"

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


def _find_config_file(config_path: str | Path | None = None) -> Path | None:
    if config_path is not None:
        p = Path(config_path)
        return p if p.is_file() else None
    env_cfg = os.environ.get("VIBQA_CONFIG")
    if env_cfg:
        p = Path(env_cfg)
        if p.is_file():
            return p
    for base in (Path.cwd(), DEFAULT_REPO_ROOT):
        for name in ("config.toml", "config.example.toml"):
            p = base / name
            if p.is_file():
                return p
    return None


def load_config(config_path: str | Path | None = None) -> AppConfig:
    """Load configuration from config.toml (or fallback) with VIBQA_HOME override."""
    cfg_file = _find_config_file(config_path)
    raw: dict[str, object] = {}
    if cfg_file is not None:
        with cfg_file.open("rb") as fh:
            raw = tomllib.load(fh)

    repo_root = Path(str(raw.get("repo_root", DEFAULT_REPO_ROOT))).resolve()
    artifacts_override = os.environ.get("VIBQA_HOME")
    artifacts_root = Path(
        artifacts_override if artifacts_override else str(raw.get("artifacts_root", r"E:\ViblivionQA"))
    )

    return AppConfig(
        repo_root=repo_root,
        viblivion_repo=Path(str(raw.get("viblivion_repo", r"C:\Users\mschon\repos\viblivion"))),
        oblivion_host_repo=Path(str(raw.get("oblivion_host_repo", r"C:\Users\mschon\repos\oblivion-host"))),
        game_dir=Path(
            str(raw.get("game_dir", r"C:\Program Files (x86)\Steam\steamapps\common\Oblivion"))
        ),
        retail_exe=Path(
            str(
                raw.get(
                    "retail_exe",
                    r"C:\Program Files (x86)\Steam\steamapps\common\Oblivion\Oblivion.exe",
                )
            )
        ),
        standins_dir=Path(
            str(raw.get("standins_dir", r"C:\Users\mschon\repos\oblivion-host\tools\standins\out"))
        ),
        artifacts_root=artifacts_root,
        web_host=str(raw.get("web_host", "0.0.0.0")),
        web_port=int(raw.get("web_port", 8770)),
    )
