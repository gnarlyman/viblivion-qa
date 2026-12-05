"""Hermetic sandbox management, deterministic INI builder, and host snapshot checks."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Literal

PINNED_FILES = (
    "Oblivion_default.ini",
    "Plugins.txt",
    "DLCList.txt",
    "Saves/weye.ess",
)

BASE_INI_SETTINGS: tuple[tuple[str, str, str], ...] = (
    ("General", "bUseMyGamesDirectory", "0"),
    ("Display", "bFull Screen", "0"),
    ("Display", "iPresentInterval", "0"),
    ("General", "SIntroSequence", ""),
    ("General", "SMainMenuMovieIntro", ""),
    ("General", "SMainMenuMovie", ""),
    ("General", "bAllowConsole", "1"),
    # Oblivion 1.2.0416 compiled out the legacy FaceGen worker thread (#if < 1.2), so
    # bUseMultiThreadedFaceGen=1 spawns zero extra threads; setting it to 0 trips
    # TESNPC::InitParts -> LinearFaceGenHeadLoad -> CreateHead(..., abPrepareObjects=false),
    # attaching a duplicate unshaded FF head with raw 0xFF14FFFF teal hair vertex colors.
    ("BackgroundLoad", "bUseMultiThreadedFaceGen", "1"),
)

DETERMINISM_INI_SETTINGS: tuple[tuple[str, str, str], ...] = (
    ("BackgroundLoad", "bUseBackgroundFileLoader", "0"),
    ("BackgroundLoad", "bBackgroundCellLoads", "0"),
    ("BackgroundLoad", "bLoadBackgroundFaceGen", "0"),
    ("BackgroundLoad", "bBackgroundLoadLipFiles", "0"),
    ("BackgroundLoad", "bLoadHelmetsInBackground", "0"),
    ("General", "bUseThreadedMorpher", "0"),
    ("General", "bUseThreadedParticleSystem", "0"),
    ("General", "bUseThreadedTempEffects", "0"),
    ("PathFinding", "bUseBackgroundPathing", "0"),
    ("General", "bPreloadIntroSequence", "0"),
)

VIBLIVION_PARITY_SETTINGS: tuple[tuple[str, str, str], ...] = (
    ("HAVOK", "bPhysicsInterpolation", "0"),
    ("Display", "bNativeResolution", "0"),
    ("Display", "iSceneScale", "100"),
    ("Display", "iUIScale", "100"),
    ("Display", "bShowStats", "0"),
    ("Display", "iMaxFPS", "0"),
    ("General", "bHarnessAlwaysActive", "1"),
    ("General", "bDisplayMissingContentDialogue", "0"),
    ("General", "bFPSLogFrames", "1"),
    ("General", "bProfilePhases", "1"),
)


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_sandbox_config(
    sandbox_config_dir: Path,
    game_dir: Path | None = None,
    check_data: bool = True,
) -> list[str]:
    """Verify pinned config SHA-256 hashes and (optionally) game Data archive size/mtime."""
    problems: list[str] = []
    manifest_path = sandbox_config_dir / "manifest.json"
    if not manifest_path.is_file():
        return [f"Missing manifest.json at {manifest_path}"]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    for rel in PINNED_FILES:
        p = sandbox_config_dir.joinpath(*rel.split("/"))
        if not p.is_file():
            problems.append(f"Missing pinned file: {rel}")
            continue
        expected = manifest.get(rel, {}).get("sha256")
        if not expected:
            problems.append(f"Missing manifest entry for {rel}")
            continue
        actual = file_sha256(p)
        if actual != expected:
            problems.append(f"SHA-256 mismatch for {rel}: got {actual[:12]}, expected {expected[:12]}")

    if check_data and game_dir is not None:
        data_manifest_path = sandbox_config_dir / "data_manifest.json"
        if not data_manifest_path.is_file():
            problems.append(f"Missing data_manifest.json at {data_manifest_path}")
        else:
            dm = json.loads(data_manifest_path.read_text(encoding="utf-8"))
            data_dir = game_dir / "Data"
            for name, meta in dm.items():
                target = data_dir / name
                if not target.exists():
                    problems.append(f"Missing game Data file: {name}")
                    continue
                st = target.stat()
                if st.st_size != meta["size"] or int(st.st_mtime) != int(meta["mtime"]):
                    problems.append(
                        f"Game Data drift for {name}: size={st.st_size}/{meta['size']} "
                        f"mtime={int(st.st_mtime)}/{meta['mtime']}"
                    )
    return problems


def set_ini_key(lines: list[str], section: str, key: str, value: str) -> list[str]:
    """Section-aware INI key update preserving unrelated lines and comments."""
    out: list[str] = []
    cur_section = ""
    done = False
    seen_section = False
    pat = re.compile(rf"^{re.escape(key)}\s*=", re.IGNORECASE)
    sec_pat = re.compile(r"^\[(.+)\]\s*$")

    for line in lines:
        m = sec_pat.match(line)
        if m:
            if cur_section.lower() == section.lower() and not done:
                out.append(f"{key}={value}")
                done = True
            cur_section = m.group(1).strip()
            if cur_section.lower() == section.lower():
                seen_section = True
        elif cur_section.lower() == section.lower() and not done and pat.match(line):
            line = f"{key}={value}"
            done = True
        out.append(line)

    if not done:
        if not seen_section:
            out.append(f"[{section}]")
        out.append(f"{key}={value}")
    return out


def get_ini_key(lines: list[str], section: str, key: str) -> str | None:
    """Case-insensitive, section-aware INI key lookup."""
    cur_section = ""
    pat = re.compile(rf"^{re.escape(key)}\s*=(.*)$", re.IGNORECASE)
    sec_pat = re.compile(r"^\[(.+)\]\s*$")
    for line in lines:
        m_sec = sec_pat.match(line)
        if m_sec:
            cur_section = m_sec.group(1).strip()
            continue
        if cur_section.lower() == section.lower():
            m_kv = pat.match(line)
            if m_kv:
                raw = m_kv.group(1).strip()
                # Strip inline comment if present after whitespace? Oblivion INI values rarely use ';',
                # preserve raw stripped value safely.
                return raw
    return None


def compute_retail_oracle_fingerprint(
    sandbox_config_dir: Path,
    *,
    width: int = 640,
    height: int = 480,
    ffdup: int = 0,
    state_every: int = 1,
) -> dict[str, Any]:
    """Compute a comparability fingerprint for Retail Golden reference captures."""
    ini_path = sandbox_config_dir / "Oblivion_default.ini"
    ini_sha = file_sha256(ini_path)[:16] if ini_path.is_file() else ""
    return {
        "version": 4,
        "ffdup": int(ffdup),
        "state_every": int(state_every),
        "multithreaded_facegen": 1,
        "end_save": 1,
        "width": int(width),
        "height": int(height),
        "ini_sha256": ini_sha,
    }


def build_ini_lines(
    base_ini_path: Path,
    *,
    width: int = 640,
    height: int = 480,
    engine: Literal["retail", "viblivion"] = "retail",
    threads: bool = False,
    extra_overrides: list[tuple[str, str, str]] | None = None,
) -> list[str]:
    """Build deterministic per-instance Oblivion.ini lines from the pinned base INI."""
    raw = base_ini_path.read_bytes().decode("latin-1")
    lines = [ln.rstrip("\r\n") for ln in raw.split("\n")]
    if lines and lines[-1] == "":
        lines.pop()

    settings: list[tuple[str, str, str]] = list(BASE_INI_SETTINGS)
    settings.extend([("Display", "iSize W", str(width)), ("Display", "iSize H", str(height))])
    if not threads:
        settings.extend(DETERMINISM_INI_SETTINGS)
    if engine == "viblivion":
        settings.extend(VIBLIVION_PARITY_SETTINGS)

    for sec, key, val in settings:
        lines = set_ini_key(lines, sec, key, val)

    explicit_blur = False
    if extra_overrides:
        for sec, key, val in extra_overrides:
            if sec.lower() == "blurshader" and key.lower() == "buseblurshader":
                explicit_blur = True
            lines = set_ini_key(lines, sec, key, val)

    if engine == "viblivion" and not explicit_blur:
        # Retail Oblivion disables Bloom whenever HDR is active (!BSShaderManager::bHDR),
        # whereas viblivion's TES4_FPS_UNLOCK allows both simultaneously (Renderer.cpp:1398).
        # Only disable Bloom when HDR is enabled so LDR+Bloom tests remain valid.
        hdr_val = get_ini_key(lines, "BlurShaderHDR", "bDoHighDynamicRange")
        if hdr_val is not None and hdr_val.strip() not in ("0", ""):
            lines = set_ini_key(lines, "BlurShader", "bUseBlurShader", "0")

    return lines


def write_instance_ini(
    sandbox_config_dir: Path,
    dest_dir: Path,
    *,
    width: int = 640,
    height: int = 480,
    engine: Literal["retail", "viblivion"] = "retail",
    threads: bool = False,
    extra_overrides: list[tuple[str, str, str]] | None = None,
) -> Path:
    lines = build_ini_lines(
        sandbox_config_dir / "Oblivion_default.ini",
        width=width,
        height=height,
        engine=engine,
        threads=threads,
        extra_overrides=extra_overrides,
    )
    out_path = dest_dir / "Oblivion.ini"
    out_path.write_bytes(("\r\n".join(lines) + "\r\n").encode("latin-1"))
    return out_path


def host_watch_roots(game_dir: Path) -> list[tuple[Path, bool]]:
    """Return host paths that an instance must never touch: (path, recurse)."""
    user_profile = Path(os.environ.get("USERPROFILE", str(Path.home())))
    local_app = Path(os.environ.get("LOCALAPPDATA", str(user_profile / "AppData" / "Local")))
    return [
        (user_profile / "Documents" / "My Games" / "Oblivion", True),
        (local_app / "Oblivion", True),
        (game_dir, False),
    ]


def snapshot_host_dirs(roots: list[tuple[Path, bool]]) -> dict[str, tuple[int, int]]:
    """Capture (size, int_mtime) for every file under host watch roots."""
    snap: dict[str, tuple[int, int]] = {}
    for root, recurse in roots:
        if not root.exists():
            continue
        if not recurse:
            for item in root.iterdir():
                if item.is_file():
                    st = item.stat()
                    snap[str(item)] = (st.st_size, int(st.st_mtime))
            continue
        for dp, _, fns in os.walk(root):
            for fn in fns:
                p = Path(dp) / fn
                try:
                    st = p.stat()
                    snap[str(p)] = (st.st_size, int(st.st_mtime))
                except OSError:
                    pass
    return snap


def diff_host_snapshots(
    before: dict[str, tuple[int, int]],
    after: dict[str, tuple[int, int]],
) -> list[str]:
    """Return sorted list of files added, removed, or modified."""
    return sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))


def create_junction(link: Path, target: Path) -> None:
    """Create a Windows directory junction cleanly without touching target files."""
    if link.exists() or link.is_symlink():
        return
    if os.name == "nt":
        res = subprocess.run(
            ["cmd.exe", "/c", "mklink", "/J", str(link), str(target)],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            raise RuntimeError(f"mklink /J failed ({link} -> {target}): {res.stderr or res.stdout}")
    else:
        os.symlink(target, link, target_is_directory=True)


def safe_remove_sandbox(sandbox_dir: Path) -> None:
    """Safely remove a sandbox after unlinking any Data junction first so game Data is never touched."""
    if not sandbox_dir.exists():
        return
    data_link = sandbox_dir / "Data"
    if os.path.lexists(data_link):
        try:
            os.rmdir(data_link)
        except OSError:
            if os.name == "nt":
                subprocess.run(["cmd.exe", "/c", "rmdir", str(data_link)], capture_output=True)
            else:
                os.unlink(data_link)
    if os.path.lexists(data_link):
        raise RuntimeError(f"Refusing to remove sandbox while Data link still exists: {data_link}")
    shutil.rmtree(sandbox_dir)
