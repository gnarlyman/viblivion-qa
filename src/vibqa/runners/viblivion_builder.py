"""Isolated git worktree builder and vswhere-keyed MSVC environment resolver for viblivion."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import uuid
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from vibqa.compare.pe_audit import audit_viblivion_exe
from vibqa.config import AppConfig
from vibqa.db import Database
from vibqa.doctor import detect_vs2022
from vibqa.sandbox import create_junction

DEFAULT_REPO_SLUG = "new-coke/viblivion"
_RUNTIME_FALLBACK_DLLS: tuple[str, ...] = (
    "shaderc_shared.dll",
    "msvcp140.dll",
    "vcruntime140.dll",
    "vcruntime140_1.dll",
)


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
    res = subprocess.run(
        f'cmd.exe /s /c "{cmd}"',
        capture_output=True,
        text=True,
        errors="replace",
    )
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


def fetch_open_pr_numbers(repo_slug: str = DEFAULT_REPO_SLUG) -> list[int]:
    """Return sorted non-draft open PR numbers from GitHub using `gh pr list`."""
    res = subprocess.run(
        [
            "gh",
            "pr",
            "list",
            "--repo",
            repo_slug,
            "--state",
            "open",
            "--json",
            "number,isDraft",
            "--limit",
            "200",
        ],
        capture_output=True,
        text=True,
        errors="replace",
    )
    if res.returncode != 0:
        detail = (res.stderr or res.stdout).strip()
        raise RuntimeError(f"gh pr list failed for {repo_slug} (rc={res.returncode}): {detail}")
    try:
        items = json.loads(res.stdout or "[]")
    except ValueError as exc:
        raise RuntimeError(f"Invalid JSON from gh pr list for {repo_slug}: {exc}") from exc
    if not isinstance(items, list):
        raise RuntimeError(f"Unexpected gh pr list payload for {repo_slug}: expected list")

    prs = {
        int(item["number"])
        for item in items
        if isinstance(item, dict) and not bool(item.get("isDraft")) and item.get("number") is not None
    }
    return sorted(prs)


def _is_reparse_or_symlink(path: Path) -> bool:
    if not os.path.lexists(path):
        return False
    if os.path.islink(path):
        return True
    is_junc = getattr(os.path, "isjunction", None)
    if callable(is_junc) and is_junc(path):
        return True
    try:
        st = os.lstat(path)
    except OSError:
        return False
    attrs = getattr(st, "st_file_attributes", 0)
    return bool(attrs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))


def _unlink_junction_safely(path: Path) -> None:
    """Remove a directory junction or symlink without ever touching its target contents."""
    if not _is_reparse_or_symlink(path):
        return
    if os.path.islink(path):
        try:
            os.unlink(path)
        except OSError:
            os.rmdir(path)
    else:
        try:
            os.rmdir(path)
        except OSError:
            if os.name == "nt":
                subprocess.run(["cmd.exe", "/c", "rmdir", str(path)], capture_output=True)
            else:
                os.unlink(path)
    if os.path.lexists(path):
        raise RuntimeError(f"Refusing to delete worktree while junction/symlink still exists: {path}")


def _remove_worktree_safely(repo: Path, wt_dir: Path) -> None:
    """Unlink toolchain junctions before removing a detached git worktree and pruning metadata."""
    if os.path.lexists(wt_dir):
        for sub in ("deps", "ffmpeg"):
            _unlink_junction_safely(wt_dir / "toolchain" / sub)
        subprocess.run(
            ["git", "-C", str(repo), "worktree", "remove", "--force", str(wt_dir)],
            capture_output=True,
            text=True,
        )
        if os.path.lexists(wt_dir):
            for sub in ("deps", "ffmpeg"):
                _unlink_junction_safely(wt_dir / "toolchain" / sub)
            shutil.rmtree(wt_dir, ignore_errors=True)
    subprocess.run(
        ["git", "-C", str(repo), "worktree", "prune"],
        capture_output=True,
        text=True,
    )


def _iter_existing_staged_viblivion_dirs(
    cfg: AppConfig, *, exclude_dir: Path | None = None
) -> list[Path]:
    """Return existing `builds/*/viblivion` directories sorted with releases newest-first."""
    if not cfg.builds_dir.is_dir():
        return []
    excl_res = exclude_dir.resolve() if exclude_dir is not None else None
    releases: list[Path] = []
    others: list[Path] = []
    for cand in cfg.builds_dir.glob("*/viblivion"):
        if not cand.is_dir():
            continue
        if excl_res is not None and cand.parent.resolve() == excl_res:
            continue
        if cand.parent.name.startswith("release-"):
            releases.append(cand)
        else:
            others.append(cand)
    releases.sort(key=lambda p: p.parent.name, reverse=True)
    others.sort(key=lambda p: p.parent.name)
    return releases + others


def _find_preferred_glyphs_dir(
    cfg: AppConfig, wt_dir: Path, *, exclude_dir: Path | None = None
) -> Path | None:
    """Prefer an existing non-empty staged `builds/*/Glyphs` directory over `wt_dir/toolchain/glyphs`."""
    if cfg.builds_dir.is_dir():
        excl_res = exclude_dir.resolve() if exclude_dir is not None else None
        releases: list[Path] = []
        others: list[Path] = []
        for cand in cfg.builds_dir.glob("*/Glyphs"):
            if not cand.is_dir():
                continue
            if excl_res is not None and cand.parent.resolve() == excl_res:
                continue
            if not any(p.is_file() for p in cand.rglob("*")):
                continue
            if cand.parent.name.startswith("release-"):
                releases.append(cand)
            else:
                others.append(cand)
        releases.sort(key=lambda p: p.parent.name, reverse=True)
        others.sort(key=lambda p: p.parent.name)
        staged = releases + others
        if staged:
            return staged[0]

    wt_glyphs = wt_dir / "toolchain" / "glyphs"
    if wt_glyphs.is_dir() and any(p.is_file() for p in wt_glyphs.rglob("*")):
        return wt_glyphs
    return None


def _prepare_worktree_for_build(cfg: AppConfig, wt_dir: Path, env: dict[str, str]) -> None:
    """Prepare toolchain junctions, pre-written x64 env.json, and shaderc_shared.dll in wt_dir."""
    for sub in ("deps", "ffmpeg"):
        wt_sub = wt_dir / "toolchain" / sub
        src_sub = cfg.viblivion_repo / "toolchain" / sub
        if not os.path.lexists(wt_sub) and src_sub.is_dir():
            wt_sub.parent.mkdir(parents=True, exist_ok=True)
            create_junction(wt_sub, src_sub)

    build_out = wt_dir / "build" / "x64"
    build_out.mkdir(parents=True, exist_ok=True)
    env_payload = {str(k): str(v) for k, v in env.items()}
    (build_out / "env.json").write_text(json.dumps(env_payload), encoding="utf-8")

    shaderc_src: Path | None = None
    for vib_dir in _iter_existing_staged_viblivion_dirs(cfg):
        cand = vib_dir / "shaderc_shared.dll"
        if cand.is_file():
            shaderc_src = cand
            break
    if shaderc_src is None:
        for fallback in (
            cfg.viblivion_repo / "build" / "x64" / "shader_precompile" / "shaderc_shared.dll",
            cfg.viblivion_repo / "build" / "x64" / "viblivion" / "shaderc_shared.dll",
        ):
            if fallback.is_file():
                shaderc_src = fallback
                break
    if shaderc_src is not None:
        dst = build_out / "shader_precompile" / "shaderc_shared.dll"
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.is_file() or shaderc_src.resolve() != dst.resolve():
            shutil.copy2(shaderc_src, dst)


def _stage_built_viblivion(cfg: AppConfig, wt_dir: Path, stage_dir: Path) -> Path:
    """Stage built x64 executable, PDB, shaders, UI glyphs, and runtime DLLs cleanly into stage_dir."""
    build_out = wt_dir / "build" / "x64"
    src_exe = build_out / "Oblivion.exe"
    if not src_exe.is_file():
        raise FileNotFoundError(f"Built viblivion executable missing: {src_exe}")

    glyphs_src = _find_preferred_glyphs_dir(cfg, wt_dir, exclude_dir=stage_dir)
    fallback_vib_dirs = _iter_existing_staged_viblivion_dirs(cfg, exclude_dir=stage_dir)

    if stage_dir.exists():
        shutil.rmtree(stage_dir)
    stage_dir.mkdir(parents=True, exist_ok=True)

    staged_exe = stage_dir / "Oblivion64.exe"
    shutil.copy2(src_exe, staged_exe)

    src_pdb = build_out / "Oblivion.pdb"
    if src_pdb.is_file():
        shutil.copy2(src_pdb, stage_dir / "Oblivion64.pdb")

    src_shaders = build_out / "VkShaders"
    if src_shaders.is_dir():
        shutil.copytree(src_shaders, stage_dir / "VkShaders", dirs_exist_ok=True)

    if glyphs_src is not None:
        shutil.copytree(glyphs_src, stage_dir / "Glyphs", dirs_exist_ok=True)

    vib_dst = stage_dir / "viblivion"
    vib_dst.mkdir(parents=True, exist_ok=True)

    built_vib_dir = build_out / "viblivion"
    if built_vib_dir.is_dir():
        for dll in sorted(built_vib_dir.glob("*.dll")):
            if dll.is_file():
                shutil.copy2(dll, vib_dst / dll.name)

    for ffmpeg_bin in (
        cfg.viblivion_repo / "toolchain" / "ffmpeg" / "bin",
        wt_dir / "toolchain" / "ffmpeg" / "bin",
    ):
        if ffmpeg_bin.is_dir():
            for dll in sorted(ffmpeg_bin.glob("*.dll")):
                dst_dll = vib_dst / dll.name
                if dll.is_file() and not dst_dll.is_file():
                    shutil.copy2(dll, dst_dll)

    precompile_shaderc = build_out / "shader_precompile" / "shaderc_shared.dll"
    if precompile_shaderc.is_file() and not (vib_dst / "shaderc_shared.dll").is_file():
        shutil.copy2(precompile_shaderc, vib_dst / "shaderc_shared.dll")

    for dll_name in _RUNTIME_FALLBACK_DLLS:
        dst_dll = vib_dst / dll_name
        if dst_dll.is_file():
            continue
        for fb_dir in fallback_vib_dirs:
            cand = fb_dir / dll_name
            if cand.is_file():
                shutil.copy2(cand, dst_dll)
                break

    for fb_dir in fallback_vib_dirs:
        for cand in sorted(fb_dir.glob("*.dll")):
            if cand.name.lower() == "sdl2_real.dll":
                continue
            dst_dll = vib_dst / cand.name
            if cand.is_file() and not dst_dll.is_file():
                shutil.copy2(cand, dst_dll)

    return staged_exe


def _sanitize_label(raw_label: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", str(raw_label or "").strip()).strip(".-")
    return cleaned or "viblivion-build"


def _default_stack_label(base_ref: str, base_sha: str, prs: list[int]) -> str:
    short_base = base_sha[:7]
    if not prs:
        ref_part = base_ref.split("/")[-1]
        return _sanitize_label(f"{ref_part}-{short_base}")
    if len(prs) == 1:
        return _sanitize_label(f"pr-{prs[0]}-{short_base}")
    if len(prs) <= 6:
        joined = "-".join(str(p) for p in prs)
        return _sanitize_label(f"pr-stack-{joined}-{short_base}")
    digest = hashlib.sha256(",".join(str(p) for p in prs).encode("utf-8")).hexdigest()[:8]
    return _sanitize_label(f"pr-stack-{len(prs)}prs-{digest}-{short_base}")


def _verify_viblivion_deps(cfg: AppConfig) -> str | None:
    deps_root = cfg.viblivion_repo / "toolchain" / "deps"
    ffmpeg_root = cfg.viblivion_repo / "toolchain" / "ffmpeg"
    if not (deps_root / "SDL2-2.30.12").is_dir() or not (ffmpeg_root / "include").is_dir():
        return "Missing toolchain/deps or toolchain/ffmpeg in viblivion repo"
    return None


def build_viblivion_ref(
    cfg: AppConfig,
    db: Database,
    *,
    ref: str = "HEAD",
    pr_number: int | None = None,
    clean: bool = False,
) -> dict[str, Any]:
    """Build a viblivion commit in an isolated git worktree, stage it, and run PE audit."""
    cfg.ensure_runtime_dirs()
    sha, branch = resolve_git_ref(cfg.viblivion_repo, ref)
    short_sha = sha[:10]
    label = f"vib-{short_sha}"
    wt_dir = cfg.worktrees_dir / f"wt_{short_sha}"

    if clean and os.path.lexists(wt_dir):
        _remove_worktree_safely(cfg.viblivion_repo, wt_dir)

    if not wt_dir.exists():
        res = subprocess.run(
            ["git", "-C", str(cfg.viblivion_repo), "worktree", "add", "--detach", str(wt_dir), sha],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            raise RuntimeError(f"git worktree add failed: {res.stderr or res.stdout}")

    dep_err = _verify_viblivion_deps(cfg)
    if dep_err is not None:
        build_id = db.create_build(
            engine_kind="viblivion",
            git_sha=sha,
            branch=branch,
            pr_number=pr_number,
            label=label,
            status="blocked_deps",
            meta={"error": dep_err},
        )
        raise RuntimeError(
            "viblivion dependencies missing (toolchain/deps or toolchain/ffmpeg). "
            f"Recorded blocked build #{build_id}."
        )

    vcvars_env = resolve_vcvars_env(cfg)
    build_env = dict(vcvars_env)
    if cfg.game_dir.is_dir():
        build_env["OBLIVION_DIR"] = str(cfg.game_dir)

    _prepare_worktree_for_build(cfg, wt_dir, vcvars_env)

    build_py = wt_dir / "toolchain" / "build_x64.py"
    res = subprocess.run(
        [sys.executable, "-I", str(build_py), "--link"],
        cwd=str(wt_dir),
        env=build_env,
        capture_output=True,
        text=True,
        errors="replace",
    )
    raw_exe = wt_dir / "build" / "x64" / "Oblivion.exe"
    if res.returncode != 0 or not raw_exe.is_file():
        db.create_build(
            engine_kind="viblivion",
            git_sha=sha,
            branch=branch,
            pr_number=pr_number,
            label=label,
            status="failed",
            meta={"stdout": res.stdout[-3000:], "stderr": res.stderr[-2000:]},
        )
        raise RuntimeError(f"build_x64.py --link failed for {short_sha}:\n{res.stdout[-1500:]}")

    staged_exe = _stage_built_viblivion(cfg, wt_dir, cfg.builds_dir / label)
    pe = audit_viblivion_exe(staged_exe)
    build_id = db.create_build(
        engine_kind="viblivion",
        git_sha=sha,
        branch=branch,
        pr_number=pr_number,
        label=label,
        exe_path=str(staged_exe),
        status="ready" if pe["ok"] else "pe_audit_failed",
        pe_audit=pe,
    )
    db.emit_event("build_finished", {"build_id": build_id, "sha": short_sha, "pe_ok": pe["ok"]})
    return {"build_id": build_id, "git_sha": sha, "exe_path": str(staged_exe), "pe_audit": pe}


def build_viblivion_pr_stack(
    cfg: AppConfig,
    db: Database,
    *,
    base_ref: str = "origin/main",
    pr_numbers: Sequence[int] | Iterable[int] = (),
    label: str = "",
    fetch: bool = True,
    clean: bool = False,
    repo_slug: str = DEFAULT_REPO_SLUG,
) -> dict[str, Any]:
    """Merge a sequence of PR heads onto `base_ref` in a detached worktree, build, stage, and register."""
    from vibqa.runners.viblivion_runner import _resolve_pdb_rvas_for_exe

    cfg.ensure_runtime_dirs()
    repo = cfg.viblivion_repo
    if not (repo / ".git").exists():
        raise FileNotFoundError(f"viblivion git repository not found: {repo}")

    prs: list[int] = []
    seen_prs: set[int] = set()
    for raw_pr in pr_numbers:
        pr = int(raw_pr)
        if pr <= 0:
            raise ValueError(f"PR number must be positive, got {pr}")
        if pr not in seen_prs:
            seen_prs.add(pr)
            prs.append(pr)

    dep_err = _verify_viblivion_deps(cfg)
    if dep_err is not None:
        raise RuntimeError(f"viblivion dependencies missing: {dep_err}")

    pr_commits: dict[int, str] = {}
    if fetch:
        prune_res = subprocess.run(
            ["git", "-C", str(repo), "fetch", "origin", "--prune"],
            capture_output=True,
            text=True,
            errors="replace",
        )
        if prune_res.returncode != 0:
            detail = (prune_res.stderr or prune_res.stdout).strip()
            raise RuntimeError(f"git fetch origin --prune failed: {detail}")

        for pr in prs:
            pr_fetch = subprocess.run(
                ["git", "-C", str(repo), "fetch", "origin", f"pull/{pr}/head"],
                capture_output=True,
                text=True,
                errors="replace",
            )
            if pr_fetch.returncode != 0:
                detail = (pr_fetch.stderr or pr_fetch.stdout).strip()
                raise RuntimeError(f"Failed to fetch pull/{pr}/head from origin: {detail}")
            sha_res = subprocess.run(
                ["git", "-C", str(repo), "rev-parse", "FETCH_HEAD"],
                capture_output=True,
                text=True,
                errors="replace",
            )
            if sha_res.returncode != 0 or not sha_res.stdout.strip():
                raise RuntimeError(f"Could not resolve FETCH_HEAD after fetching PR #{pr}")
            pr_commits[pr] = sha_res.stdout.strip()
    else:
        for pr in prs:
            resolved_pr = ""
            for ref_cand in (f"refs/pull/{pr}/head", f"origin/pr/{pr}"):
                sha_res = subprocess.run(
                    ["git", "-C", str(repo), "rev-parse", "--verify", f"{ref_cand}^{{commit}}"],
                    capture_output=True,
                    text=True,
                    errors="replace",
                )
                if sha_res.returncode == 0 and sha_res.stdout.strip():
                    resolved_pr = sha_res.stdout.strip()
                    break
            if not resolved_pr:
                raise RuntimeError(
                    f"PR #{pr} ref not found locally with fetch=False (tried refs/pull/{pr}/head)"
                )
            pr_commits[pr] = resolved_pr

    base_sha, resolved_branch = resolve_git_ref(repo, base_ref)
    safe_label = _sanitize_label(label) if str(label or "").strip() else _default_stack_label(
        base_ref, base_sha, prs
    )

    worktrees_root = cfg.builds_dir / "_worktrees"
    worktrees_root.mkdir(parents=True, exist_ok=True)
    wt_dir = worktrees_root / f"wt_{safe_label}_{uuid.uuid4().hex[:8]}"

    merged_prs: list[int] = []
    try:
        wt_res = subprocess.run(
            ["git", "-C", str(repo), "worktree", "add", "--detach", str(wt_dir), base_sha],
            capture_output=True,
            text=True,
            errors="replace",
        )
        if wt_res.returncode != 0:
            detail = (wt_res.stderr or wt_res.stdout).strip()
            raise RuntimeError(f"git worktree add failed for {base_ref} ({base_sha[:10]}): {detail}")

        for pr in prs:
            pr_sha = pr_commits[pr]
            merge_res = subprocess.run(
                [
                    "git",
                    "-C",
                    str(wt_dir),
                    "-c",
                    "user.name=vibqa",
                    "-c",
                    "user.email=vibqa@localhost",
                    "-c",
                    "commit.gpgsign=false",
                    "merge",
                    "--no-edit",
                    pr_sha,
                ],
                capture_output=True,
                text=True,
                errors="replace",
            )
            if merge_res.returncode != 0:
                subprocess.run(
                    ["git", "-C", str(wt_dir), "merge", "--abort"],
                    capture_output=True,
                    text=True,
                )
                detail = (merge_res.stderr or merge_res.stdout).strip()
                raise RuntimeError(
                    f"Merge conflict/failure merging PR #{pr} ({pr_sha[:10]}) onto {base_ref} "
                    f"({base_sha[:10]}): {detail}"
                )
            merged_prs.append(pr)

        head_res = subprocess.run(
            ["git", "-C", str(wt_dir), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            errors="replace",
        )
        head_sha = (
            head_res.stdout.strip()
            if head_res.returncode == 0 and head_res.stdout.strip()
            else base_sha
        )

        if clean:
            build_out = wt_dir / "build" / "x64"
            if build_out.exists():
                shutil.rmtree(build_out)

        vcvars_env = resolve_vcvars_env(cfg)
        build_env = dict(vcvars_env)
        if str(cfg.game_dir or "").strip():
            build_env["OBLIVION_DIR"] = str(cfg.game_dir)

        _prepare_worktree_for_build(cfg, wt_dir, vcvars_env)

        # Avoid passing `--clean` to build_x64.py because its clean step deletes
        # `build/x64` (including pre-written `env.json` and `shaderc_shared.dll`)
        # before `load_env()` runs; the temporary detached worktree is already clean.
        build_py = wt_dir / "toolchain" / "build_x64.py"
        build_res = subprocess.run(
            [sys.executable, "-I", str(build_py), "--link"],
            cwd=str(wt_dir),
            env=build_env,
            capture_output=True,
            text=True,
            errors="replace",
        )
        raw_exe = wt_dir / "build" / "x64" / "Oblivion.exe"
        if build_res.returncode != 0 or not raw_exe.is_file():
            tail = (build_res.stdout or build_res.stderr)[-2000:]
            raise RuntimeError(f"build_x64.py --link failed for {safe_label}:\n{tail}")

        stage_dir = cfg.builds_dir / safe_label
        staged_exe = _stage_built_viblivion(cfg, wt_dir, stage_dir)
    finally:
        _remove_worktree_safely(repo, wt_dir)

    pe = audit_viblivion_exe(staged_exe)
    pdb_rvas = _resolve_pdb_rvas_for_exe(staged_exe)
    status = "ready" if pe.get("ok") else "pe_audit_failed"
    branch_label = (
        resolved_branch
        if not merged_prs
        else (
            f"pr-{merged_prs[0]}"
            if len(merged_prs) == 1
            else f"pr-stack-{'-'.join(str(p) for p in merged_prs)}"
        )
    )
    pr_commits_str = {str(pr): sha for pr, sha in pr_commits.items()}
    meta: dict[str, Any] = {
        "source": f"pr_stack:{repo_slug}",
        "base_ref": base_ref,
        "base_sha": base_sha,
        "head_sha": head_sha,
        "merged_prs": merged_prs,
        "pr_commits": pr_commits_str,
        "pdb_rvas": pdb_rvas,
    }
    build_id = db.create_build(
        engine_kind="viblivion",
        git_sha=head_sha,
        branch=branch_label,
        pr_number=merged_prs[0] if len(merged_prs) == 1 else None,
        label=safe_label,
        exe_path=str(staged_exe),
        status=status,
        pe_audit=pe,
        meta=meta,
    )
    db.emit_event(
        "build_finished",
        {
            "build_id": build_id,
            "label": safe_label,
            "pe_ok": bool(pe.get("ok")),
            "merged_prs": merged_prs,
        },
    )
    return {
        "build_id": build_id,
        "label": safe_label,
        "status": status,
        "exe_path": str(staged_exe),
        "base_ref": base_ref,
        "base_sha": base_sha,
        "head_sha": head_sha,
        "merged_prs": merged_prs,
        "pr_commits": pr_commits_str,
        "pe_audit": pe,
        "pdb_rvas": pdb_rvas,
    }
