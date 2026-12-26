"""Hermetic sandbox management, deterministic INI builder, and host snapshot checks."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

# 2030-01-01 UTC, the date of every unpacked mod file. The game takes a loose file over an archived one only
# if it is newer (H-512), so this has to be later than any game archive.
MOD_FILE_DATE = 1_893_456_000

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
    ("HAVOK", "bPhysicsInterpolation", "1"),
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


_SHA_CACHE: dict[tuple[str, int, int], str] = {}


def cached_sha16(path: Path) -> str:
    """First 16 hex chars of a file's SHA-256, cached by path, size and mtime (the WebUI asks per request)."""
    try:
        st = path.stat()
    except OSError:
        return ""
    key = (str(path), st.st_size, st.st_mtime_ns)
    if key not in _SHA_CACHE:
        if len(_SHA_CACHE) > 4096:
            _SHA_CACHE.clear()
        _SHA_CACHE[key] = file_sha256(path)[:16]
    return _SHA_CACHE[key]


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
        elif cur_section.lower() == section.lower() and pat.match(line):
            if not done:
                line = f"{key}={value}"
                done = True
            else:
                # Drop duplicate entries (e.g., Oblivion_default.ini has two STestFile1= lines).
                continue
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
    extra_plugins: list[str] | None = None,
    mod_overlays: list[str | Path] | None = None,
    obse_plugins: list[str] | None = None,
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
    norm_plugins = normalize_scenario_plugins(extra_plugins)
    if norm_plugins:
        fp["extra_plugins"] = [p.lower() for p in norm_plugins]
    if mod_overlays:
        fp["mod_overlays"] = [str(p) for p in mod_overlays]
    norm_obse = normalize_scenario_obse_plugins(obse_plugins)
    if norm_obse:
        fp["obse_plugins"] = [p.lower() for p in norm_obse]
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


def write_obse_ini_overrides(
    sandbox_data: Path,
    overrides: list[tuple[str, str, str]] | None,
) -> Path | None:
    """Merge per-scenario `obse_ini_overrides` into sandbox `Data/OBSE/obse.ini` without touching targets."""
    if not overrides:
        return None
    obse_dir = sandbox_data / "OBSE"
    obse_dir.mkdir(parents=True, exist_ok=True)
    ini_path = obse_dir / "obse.ini"
    lines: list[str] = []
    if ini_path.exists() or ini_path.is_symlink():
        if ini_path.is_file():
            raw = ini_path.read_bytes().decode("latin-1")
            lines = [ln.rstrip("\r\n") for ln in raw.split("\n")]
            if lines and lines[-1] == "":
                lines.pop()
        # Unlink any symlink or hardlink before writing so host/mod-store files are never modified.
        ini_path.unlink()
    for sec, key, val in overrides:
        lines = set_ini_key(lines, sec, key, val)
    ini_path.write_bytes(("\r\n".join(lines) + "\r\n").encode("latin-1"))
    return ini_path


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


def normalize_scenario_plugins(raw: Any) -> list[str]:
    """Normalize per-scenario extra plugin filenames (.esp/.esm), rejecting path traversal."""
    if not raw:
        return []
    if isinstance(raw, str):
        items = [ln.strip() for ln in raw.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    elif isinstance(raw, (list, tuple)):
        items = [str(x).strip() for x in raw if str(x).strip()]
    else:
        raise ValueError("plugins must be a list of filenames")
    out: list[str] = []
    seen: set[str] = set()
    for name in items:
        if "/" in name or "\\" in name or ".." in name:
            raise ValueError(f"Plugin name must be a bare filename, got: {name!r}")
        low = name.lower()
        if low not in seen:
            seen.add(low)
            out.append(name)
    return out


def normalize_scenario_obse_plugins(raw: Any) -> list[str]:
    """Normalize per-scenario OBSE plugin DLL filenames (.dll), rejecting path traversal."""
    if not raw:
        return []
    if isinstance(raw, str):
        items = [ln.strip() for ln in raw.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    elif isinstance(raw, (list, tuple)):
        items = [str(x).strip() for x in raw if str(x).strip()]
    else:
        raise ValueError("obse_plugins must be a list of .dll filenames")
    out: list[str] = []
    seen: set[str] = set()
    for name in items:
        if "/" in name or "\\" in name or ".." in name or ":" in name:
            raise ValueError(f"OBSE plugin name must be a bare filename, got: {name!r}")
        if not name.lower().endswith(".dll") or len(name) <= 4:
            raise ValueError(f"OBSE plugin name must end with '.dll', got: {name!r}")
        low = name.lower()
        if low not in seen:
            seen.add(low)
            out.append(name)
    return out


def resolve_retail_obse_plugin_file(
    retail_obse_dir: Path, plugin_name: str, *, mod_dirs: Sequence[Path] = ()
) -> Path:
    """Locate a 32-bit OBSE plugin DLL in the scenario's mods, else in <retail_obse_dir>[/Plugins]."""
    norm = normalize_scenario_obse_plugins([plugin_name])[0]
    target_low = norm.lower()
    for folder in (*mod_dirs, retail_obse_dir / "Plugins", retail_obse_dir):
        if not folder.is_dir():
            continue
        direct = folder / norm
        if direct.is_file():
            return direct
        for entry in folder.iterdir():
            if entry.is_file() and entry.name.lower() == target_low:
                return entry
    raise FileNotFoundError(
        f"Retail 32-bit OBSE plugin {norm!r} not found in {retail_obse_dir / 'Plugins'}"
    )


def stage_retail_obse_overlay(
    sandbox_dir: Path,
    retail_obse_dir: Path,
    obse_plugins: list[str] | None,
    *,
    mod_dirs: Sequence[Path] = (),
) -> Path | None:
    """Stage 32-bit obse_1_2_416.dll + sandbox-local _obse_overlay/OBSE/Plugins/*.dll for Retail.

    Returns the sandbox-local overlay root to append to `stage_sandbox_data(..., mod_overlays=...)`
    so neither `game_dir/Data` nor shared `mods/*/Data` folders ever receive `.dll` or `.ini` files.
    """
    norm = normalize_scenario_obse_plugins(obse_plugins)
    if not norm:
        return None
    obse_dll = retail_obse_dir / "obse_1_2_416.dll"
    if not obse_dll.is_file():
        raise FileNotFoundError(
            f"Retail 32-bit obse_1_2_416.dll not found at {obse_dll}"
        )
    sandbox_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(obse_dll, sandbox_dir / "obse_1_2_416.dll")

    overlay_dir = sandbox_dir / "_obse_overlay"
    plugins_dst = overlay_dir / "OBSE" / "Plugins"
    plugins_dst.mkdir(parents=True, exist_ok=True)
    mod_roots = {Path(d).resolve() for d in mod_dirs if Path(d).is_dir()}
    staged_mod_roots: set[Path] = set()
    for plugin_name in norm:
        src_dll = resolve_retail_obse_plugin_file(retail_obse_dir, plugin_name, mod_dirs=mod_dirs)
        shutil.copy2(src_dll, plugins_dst / src_dll.name)
        sibling_ini = src_dll.with_suffix(".ini")
        if sibling_ini.is_file():
            shutil.copy2(sibling_ini, plugins_dst / sibling_ini.name)
        src_parent = src_dll.parent.resolve()
        if src_parent in mod_roots and src_parent not in staged_mod_roots:
            staged_mod_roots.add(src_parent)
            for child in src_parent.iterdir():
                if child.is_dir():
                    shutil.copytree(child, plugins_dst / child.name, dirs_exist_ok=True)
    return overlay_dir


def normalize_scenario_mod_overlays(
    raw: Any,
    *,
    artifacts_root: Path | None = None,
) -> list[Path]:
    """Resolve per-scenario mod Data overlay directories (absolute or relative to artifacts_root)."""
    if not raw:
        return []
    if isinstance(raw, (str, Path)):
        items = [raw]
    elif isinstance(raw, (list, tuple)):
        items = list(raw)
    else:
        raise ValueError("mod_overlays must be a list of directory paths")
    out: list[Path] = []
    for item in items:
        p = Path(str(item).strip())
        if not p.is_absolute() and artifacts_root is not None:
            p = artifacts_root / p
        resolved = p.resolve()
        if not resolved.is_dir():
            raise FileNotFoundError(f"Scenario mod overlay directory not found: {resolved}")
        out.append(resolved)
    return out


def scenario_testfile_ini_overrides(extra_plugins: list[str] | None) -> list[tuple[str, str, str]]:
    """Map up to 10 scenario-only plugins to [General] sTestFile1..10 so host Plugins.txt stays untouched."""
    norm = normalize_scenario_plugins(extra_plugins)
    if len(norm) > 10:
        raise ValueError(f"Oblivion supports at most 10 sTestFile entries, got {len(norm)}")
    return [("General", f"sTestFile{i}", name) for i, name in enumerate(norm, 1)]


def write_instance_plugins(
    base_plugins_path: Path,
    dest_dir: Path,
    extra_plugins: list[str] | None = None,
) -> Path:
    """Copy base Plugins.txt into sandbox, appending any scenario-only extra plugins."""
    dst = dest_dir / "Plugins.txt"
    norm = normalize_scenario_plugins(extra_plugins)
    if not norm:
        shutil.copy2(base_plugins_path, dst)
        return dst
    raw = base_plugins_path.read_bytes().decode("latin-1")
    lines = [ln.rstrip("\r\n") for ln in raw.split("\n") if ln.rstrip("\r\n").strip()]
    seen = {ln.strip().lower() for ln in lines}
    for name in norm:
        if name.lower() not in seen:
            lines.append(name)
            seen.add(name.lower())
    dst.write_bytes(("\r\n".join(lines) + "\r\n").encode("latin-1"))
    return dst


def _is_reparse_point(path: Path) -> bool:
    if path.is_symlink():
        return True
    is_junc = getattr(os.path, "isjunction", None)
    if is_junc is not None:
        try:
            return bool(is_junc(path))
        except OSError:
            pass
    try:
        st = os.lstat(path)
        return bool(getattr(st, "st_file_attributes", 0) & 0x0400)
    except OSError:
        return False


def _match_link_date(link: Path, target: Path) -> None:
    """Give a file symlink its target's modification date, without touching the target (H-512).

    Retail's 32-bit CRT reads the date of the link itself, viblivion the date of the target. A new
    link is dated "now", so every linked .bsa looked newer than the mod files that replace entries
    in it, and Retail's "loose file must be newer than the archive" rule rejected all of them.
    """
    mtime_ns = target.stat().st_mtime_ns
    if os.name != "nt":
        os.utime(link, ns=(mtime_ns, mtime_ns), follow_symlinks=False)
        return
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = (
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    )
    k32.SetFileTime.argtypes = (wintypes.HANDLE, wintypes.LPVOID, wintypes.LPVOID, wintypes.LPVOID)
    k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    file_write_attributes, share_all, open_existing = 0x0100, 0x7, 3
    open_reparse_point = 0x00200000  # open the link, not what it points to
    handle = k32.CreateFileW(
        str(link), file_write_attributes, share_all, None, open_existing, open_reparse_point, None
    )
    if handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        ticks = mtime_ns // 100 + 116_444_736_000_000_000  # 1601 epoch, 100 ns units
        date = wintypes.FILETIME(ticks & 0xFFFFFFFF, ticks >> 32)
        if not k32.SetFileTime(handle, None, None, ctypes.byref(date)):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        k32.CloseHandle(handle)


def _link_file(src: Path, dst: Path) -> None:
    if dst.exists() or dst.is_symlink():
        dst.unlink()
    # TESDataHandler::BuildFileList skips FindFirstFileA entries with size 0,
    # and Windows reports size 0 for file symlinks. Always copy/hardlink .esp/.esm.
    if src.suffix.lower() in (".esp", ".esm"):
        try:
            os.link(src, dst)
            return
        except OSError:
            pass
        shutil.copy2(src, dst)
        return
    try:
        os.symlink(src, dst)
    except OSError:
        pass
    else:
        _match_link_date(dst, src)
        return
    try:
        os.link(src, dst)
        return
    except OSError:
        pass
    shutil.copy2(src, dst)


_WRITABLE_OVERLAY_DIRS = frozenset({"conscribe logs", "obse", "plugins"})


def _merge_overlay_dir(dst_dir: Path, sources: list[Path]) -> None:
    """Merge multiple Data-like source directories into dst_dir (later sources win)."""
    dst_dir.mkdir(parents=True, exist_ok=True)
    # Keyed by lowercase name to match Windows case-insensitive semantics.
    dir_sources: dict[str, tuple[str, list[Path]]] = {}
    file_sources: dict[str, tuple[str, Path]] = {}

    for src_root in sources:
        if not src_root.is_dir():
            continue
        for entry in src_root.iterdir():
            key = entry.name.lower()
            if entry.is_dir():
                file_sources.pop(key, None)
                if key not in dir_sources:
                    dir_sources[key] = (entry.name, [entry])
                else:
                    dir_sources[key][1].append(entry)
            elif entry.is_file():
                dir_sources.pop(key, None)
                file_sources[key] = (entry.name, entry)

    for key, (name, sub_sources) in sorted(dir_sources.items()):
        target = dst_dir / name
        if len(sub_sources) == 1 and key not in _WRITABLE_OVERLAY_DIRS:
            create_junction(target, sub_sources[0])
        else:
            _merge_overlay_dir(target, sub_sources)

    for _, (name, src_file) in sorted(file_sources.items()):
        _link_file(src_file, dst_dir / name)


def stage_sandbox_data(
    sandbox_data: Path,
    game_data: Path,
    mod_overlays: list[Path] | None = None,
    plugin_order: list[str] | None = None,
) -> None:
    """Stage sandbox Data directory as a merged overlay tree so runtime writes stay inside sandbox_data."""
    overlays = list(mod_overlays or ())
    _merge_overlay_dir(sandbox_data, [game_data, *overlays])
    if overlays:
        _date_mod_plugins(sandbox_data, overlays, plugin_order or [])


def _date_mod_plugins(sandbox_data: Path, mod_overlays: list[Path], plugin_order: list[str]) -> None:
    """Make the scenario's plugin list the load order: the game sorts plugins by date, oldest first (H-515).

    Each one becomes a copy first. The staged file is a hard link, and its date is the mod file's own.
    """
    for n, name in enumerate(plugin_order, 1):
        source = next((f for d in reversed(mod_overlays) if (f := d / name).is_file()), None)
        if source is None:
            continue  # one of the game's own plugins
        dest = sandbox_data / name
        dest.unlink()
        shutil.copyfile(source, dest)
        os.utime(dest, (MOD_FILE_DATE + 60 * n, MOD_FILE_DATE + 60 * n))


def _unlink_reparse_point(path: Path) -> None:
    if path.is_symlink():
        try:
            path.unlink()
            return
        except OSError:
            pass
    try:
        os.rmdir(path)
    except OSError:
        if os.name == "nt":
            subprocess.run(["cmd.exe", "/c", "rmdir", str(path)], capture_output=True)
        else:
            os.unlink(path)


def safe_remove_sandbox(sandbox_dir: Path) -> None:
    """Safely remove a sandbox after unlinking any Data junction/symlinks so targets are never touched."""
    if not sandbox_dir.exists():
        return
    data_link = sandbox_dir / "Data"
    if os.path.lexists(data_link):
        if _is_reparse_point(data_link):
            _unlink_reparse_point(data_link)
        elif data_link.is_dir():
            # Unlink nested junctions/symlinks without descending into reparse points.
            for dp, dirnames, filenames in os.walk(data_link, topdown=True, followlinks=False):
                dp_path = Path(dp)
                keep_dirs: list[str] = []
                for d in dirnames:
                    p = dp_path / d
                    if _is_reparse_point(p):
                        _unlink_reparse_point(p)
                    else:
                        keep_dirs.append(d)
                dirnames[:] = keep_dirs
                for f in filenames:
                    p = dp_path / f
                    if _is_reparse_point(p):
                        p.unlink()
            shutil.rmtree(data_link)
        else:
            data_link.unlink()
    if os.path.lexists(data_link):
        raise RuntimeError(f"Refusing to remove sandbox while Data link still exists: {data_link}")
    shutil.rmtree(sandbox_dir)
