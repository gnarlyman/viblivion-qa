"""Isolated git worktree builder and vswhere-keyed MSVC environment resolver for viblivion."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

from vibqa.compare.pe_audit import audit_viblivion_exe
from vibqa.config import AppConfig
from vibqa.db import Database
from vibqa.doctor import detect_vs2022


def resolve_vcvars_env(cfg: AppConfig) -> dict[str, str]:
    """Load or regenerate cached x64 MSVC env vars keyed by (installationVersion, vcToolsVersion)."""
    vs = detect_vs2022()
    if not vs.get("found"):
        raise RuntimeError(f"VS2022 toolchain unavailable: {vs.get('reason', 'unknown')}")

    env_key = f"{vs['installationVersion']}|{vs['vcToolsVersion']}|{vs['vcvarsall']}"
    key_sha = hashlib.sha256(env_key.encode("utf-8")).hexdigest()[:16]
    cache_file = cfg.builds_dir / f"vcvars_{key_sha}.json"

    if cache_file.is_file():
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        if cached.get("_key") == env_key and isinstance(cached.get("env"), dict):
            return {str(k): str(v) for k, v in cached["env"].items()}

    cmd = f'call "{vs["vcvarsall"]}" x64 >nul && set'
    res = subprocess.run(["cmd.exe", "/c", cmd], capture_output=True, text=True, errors="replace")
    if res.returncode != 0:
        raise RuntimeError(f"vcvarsall x64 failed (rc={res.returncode}): {res.stderr}")

    env_dict: dict[str, str] = {}
    for line in res.stdout.splitlines():
        if "=" in line and not line.startswith("="):
            k, v = line.split("=", 1)
            env_dict[k] = v

    if "VCToolsInstallDir" not in env_dict:
        raise RuntimeError("vcvarsall x64 output missing VCToolsInstallDir")

    cfg.builds_dir.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(
        json.dumps({"_key": env_key, "env": env_dict}, indent=2),
        encoding="utf-8",
    )
    return env_dict


def resolve_git_ref(repo: Path, ref: str = "HEAD") -> tuple[str, str]:
    """Return (full_sha, branch_name) for a ref in viblivion without modifying the working tree."""
    sha_res = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", ref], capture_output=True, text=True, check=True
    )
    br_res = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--abbrev-ref", ref], capture_output=True, text=True
    )
    return sha_res.stdout.strip(), br_res.stdout.strip() or ref


def build_viblivion_ref(
    cfg: AppConfig,
    db: Database,
    *,
    ref: str = "HEAD",
    pr_number: int | None = None,
    clean: bool = False,
) -> dict[str, Any]:
    """Build a viblivion commit in an isolated git worktree and run PE audit."""
    cfg.ensure_runtime_dirs()
    sha, branch = resolve_git_ref(cfg.viblivion_repo, ref)
    short_sha = sha[:10]
    wt_dir = cfg.worktrees_dir / f"wt_{short_sha}"

    if clean and wt_dir.exists():
        subprocess.run(
            ["git", "-C", str(cfg.viblivion_repo), "worktree", "remove", "--force", str(wt_dir)],
            capture_output=True,
        )

    if not wt_dir.exists():
        res = subprocess.run(
            ["git", "-C", str(cfg.viblivion_repo), "worktree", "add", "--detach", str(wt_dir), sha],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            raise RuntimeError(f"git worktree add failed: {res.stderr or res.stdout}")

    # Verify required third-party deps exist in viblivion_repo before attempting cl/link
    deps_root = cfg.viblivion_repo / "toolchain" / "deps"
    ffmpeg_root = cfg.viblivion_repo / "toolchain" / "ffmpeg"
    if not (deps_root / "SDL2-2.30.12").is_dir() or not (ffmpeg_root / "include").is_dir():
        build_id = db.create_build(
            engine_kind="viblivion",
            git_sha=sha,
            branch=branch,
            pr_number=pr_number,
            label=f"vib-{short_sha}",
            status="blocked_deps",
            meta={"error": "Missing toolchain/deps or toolchain/ffmpeg in viblivion repo"},
        )
        raise RuntimeError(
            "viblivion dependencies missing (toolchain/deps or toolchain/ffmpeg). "
            f"Recorded blocked build #{build_id}."
        )

    # Junction toolchain/deps and toolchain/ffmpeg read-only into isolated worktree if missing
    for sub in ("deps", "ffmpeg"):
        wt_sub = wt_dir / "toolchain" / sub
        src_sub = cfg.viblivion_repo / "toolchain" / sub
        if not wt_sub.exists() and src_sub.is_dir():
            subprocess.run(["cmd.exe", "/c", "mklink", "/J", str(wt_sub), str(src_sub)], check=True)

    env = resolve_vcvars_env(cfg)
    if cfg.game_dir.is_dir():
        env["OBLIVION_DIR"] = str(cfg.game_dir)

    build_py = wt_dir / "toolchain" / "build_x64.py"
    res = subprocess.run(
        ["python", "-I", str(build_py), "--link"],
        cwd=str(wt_dir),
        env=env,
        capture_output=True,
        text=True,
        errors="replace",
    )
    exe_path = wt_dir / "build" / "x64" / "Oblivion.exe"
    if res.returncode != 0 or not exe_path.is_file():
        db.create_build(
            engine_kind="viblivion",
            git_sha=sha,
            branch=branch,
            pr_number=pr_number,
            label=f"vib-{short_sha}",
            status="failed",
            meta={"stdout": res.stdout[-3000:], "stderr": res.stderr[-2000:]},
        )
        raise RuntimeError(f"build_x64.py --link failed for {short_sha}:\n{res.stdout[-1500:]}")

    pe = audit_viblivion_exe(exe_path)
    build_id = db.create_build(
        engine_kind="viblivion",
        git_sha=sha,
        branch=branch,
        pr_number=pr_number,
        label=f"vib-{short_sha}",
        exe_path=str(exe_path),
        status="ready" if pe["ok"] else "pe_audit_failed",
        pe_audit=pe,
    )
    db.emit_event("build_finished", {"build_id": build_id, "sha": short_sha, "pe_ok": pe["ok"]})
    return {"build_id": build_id, "git_sha": sha, "exe_path": str(exe_path), "pe_audit": pe}
