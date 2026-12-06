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
    ("HAVOK", "fMaxTime", "0.0166667"),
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

FORBIDDEN_USER_INI_KEYS: frozenset[tuple[str, str]] = frozenset(
    {("general", "busemygamesdirectory")}
)

VIBLIVION_ONLY_INI_KEYS: frozenset[tuple[str, str]] = frozenset(
    {
        ("display", "imaxfps"),
        ("display", "bshowfps"),
        ("display", "irefreshrate"),
        ("display", "bnativeresolution"),
        ("display", "iscenescale"),
        ("display", "iuiscale"),
        ("display", "badaptiveresolution"),
        ("display", "irhiworkerthreads"),
        ("display", "irhiqueuedepth"),
        ("havok", "bphysicsinterpolation"),
    }
)


def _validate_ini_triple(sec_raw: Any, key_raw: Any, val_raw: Any) -> tuple[str, str, str]:
    if not isinstance(sec_raw, str) or not isinstance(key_raw, str):
        raise ValueError("INI section and key must be strings")
    sec = sec_raw.strip()
    key = key_raw.strip()
    val = "" if val_raw is None else str(val_raw).strip()
    if not sec or not key:
        raise ValueError("INI override must have non-empty Section and Key")
    for ch in ("\r", "\n"):
        if ch in sec or ch in key or ch in val:
            raise ValueError("INI override values cannot contain newlines")
    if "[" in sec or "]" in sec or ":" in key or "=" in key:
        raise ValueError(f"Malformed INI key specification: {sec}:{key}")
    if (sec.lower(), key.lower()) in FORBIDDEN_USER_INI_KEYS:
        raise ValueError(f"INI override not allowed for sandbox safety: {sec}:{key}")
    return sec, key, val


def _parse_section_key(spec: str) -> tuple[str, str]:
    if ":" not in spec:
        raise ValueError(f"INI override must be 'Section:Key=Value', got: {spec!r}")
    sec, key = spec.split(":", 1)
    return sec, key


def normalize_ini_overrides(raw: Any) -> list[tuple[str, str, str]]:
    """Parse dict / list-of-triples / 'Section:Key=Value' lines into deduplicated triples."""
    if raw is None or raw == "" or raw == {} or raw == []:
        return []

    parsed: list[tuple[str, str, str]] = []
    if isinstance(raw, dict):
        for spec, val in raw.items():
            if not isinstance(spec, str):
                raise ValueError("INI override dict keys must be 'Section:Key' strings")
            sec, key = _parse_section_key(spec)
            parsed.append(_validate_ini_triple(sec, key, val))
    elif isinstance(raw, str):
        for raw_line in raw.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or line.startswith(";"):
                continue
            if "=" not in line:
                raise ValueError(f"INI override line missing '=': {line!r}")
            lhs, val = line.split("=", 1)
            sec, key = _parse_section_key(lhs)
            parsed.append(_validate_ini_triple(sec, key, val))
    elif isinstance(raw, (list, tuple)):
        for item in raw:
            if isinstance(item, str):
                line = item.strip()
                if not line or line.startswith("#") or line.startswith(";"):
                    continue
                if "=" not in line:
                    raise ValueError(f"INI override entry missing '=': {line!r}")
                lhs, val = line.split("=", 1)
                sec, key = _parse_section_key(lhs)
                parsed.append(_validate_ini_triple(sec, key, val))
            elif isinstance(item, (list, tuple)) and len(item) == 3:
                parsed.append(_validate_ini_triple(item[0], item[1], item[2]))
            else:
                raise ValueError(
                    "INI override list items must be 'Section:Key=Value' strings "
                    "or [Section, Key, Value] triples"
                )
    else:
        raise ValueError("ini_overrides must be a dict, list, or multiline string")

    dedup: dict[tuple[str, str], tuple[str, str, str]] = {}
    for sec, key, val in parsed:
        k_norm = (sec.lower(), key.lower())
        if k_norm in dedup:
            del dedup[k_norm]
        dedup[k_norm] = (sec, key, val)
    return list(dedup.values())


def ini_overrides_dict(overrides: list[tuple[str, str, str]]) -> dict[str, str]:
    """Serialize normalized INI triples into a flat Section:Key -> Value dictionary."""
    return {f"{sec}:{key}": val for sec, key, val in overrides}


def filter_retail_ini_overrides(
    overrides: list[tuple[str, str, str]],
) -> list[tuple[str, str, str]]:
    """Strip viblivion-specific INI keys so shared settings only propagate cleanly to Retail."""
    return [
        (sec, key, val)
        for sec, key, val in overrides
        if (sec.lower(), key.lower()) not in VIBLIVION_ONLY_INI_KEYS
    ]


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
                if st.st_size != meta["size"]:
                    problems.append(
                        f"Game Data size mismatch for {name}: got {st.st_size}, expected {meta['size']}"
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
    ini_overrides: Any = None,
    weather_sync: bool = False,
) -> dict[str, Any]:
    """Compute a comparability fingerprint for Retail Golden reference captures."""
    ini_path = sandbox_config_dir / "Oblivion_default.ini"
    ini_sha = file_sha256(ini_path)[:16] if ini_path.is_file() else ""
    fp: dict[str, Any] = {
        "version": 7,
        "ffdup": int(ffdup),
        "state_every": int(state_every),
        "multithreaded_facegen": 1,
        "end_save": 1,
        "render_window": 0,
        "render_offscreen_triggers": 1,
        "render_occlusion_window": 18,
        "havok_max_time": "0.0166667",
        "width": int(width),
        "height": int(height),
        "ini_sha256": ini_sha,
    }
    if weather_sync:
        fp["weather_sync"] = 1
    retail_ov = filter_retail_ini_overrides(normalize_ini_overrides(ini_overrides))
    if retail_ov:
        canon = sorted([sec.lower(), key.lower(), val] for sec, key, val in retail_ov)
        ov_sha = hashlib.sha256(json.dumps(canon, separators=(",", ":")).encode("utf-8")).hexdigest()
        fp["ini_overrides_sha256"] = ov_sha[:16]
    return fp


def is_retail_oracle_stale(actual_fp: Any, expected_base_fp: dict[str, Any] | None) -> bool:
    """Return True if a Retail run's oracle_fingerprint predates or mismatches expected base settings."""
    if expected_base_fp is None:
        return False
    if not isinstance(actual_fp, dict):
        return True
    return any(actual_fp.get(k) != v for k, v in expected_base_fp.items())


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
