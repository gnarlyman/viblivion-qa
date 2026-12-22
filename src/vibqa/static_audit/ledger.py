"""Ledger, open-PR sync, codebase partitioning, playbook filtering, and coverage map rendering."""

from __future__ import annotations

import json
import subprocess
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_AUDIT_ROOT = REPO_ROOT / "docs" / "static_audit"
DEFAULT_AUDIT_TREE = REPO_ROOT / "var" / "audit_tree"

SOURCE_EXTENSIONS: frozenset[str] = frozenset({".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".inl"})

PROMOTED_GAMEBRYO_STEMS: tuple[str, ...] = (
    "nitpointermap",
    "nitmapbase",
    "nitlargearray",
    "nitarray",
    "nismartpointer",
    "nistream",
    "nicloningprocess",
    "nid3dpass",
    "nid3dshader",
    "nidefaultavobjectpalette",
    "nimemmanager",
    "niallocator",
)

UPSTREAM_REPO = "new-coke/viblivion"
FORK_REPO = "gnarlyman/viblivion"
MAX_SPLIT_BYTES = 380 * 1024


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s:
            rows.append(json.loads(s))
    return rows


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    path.write_text(text, encoding="utf-8")


def append_jsonl(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def update_unit_record(units_jsonl: Path, unit_id: str, updates: dict[str, Any]) -> dict[str, Any]:
    rows = load_jsonl(units_jsonl)
    updated: dict[str, Any] | None = None
    for row in rows:
        if row.get("unit_id") == unit_id:
            row.update(updates)
            updated = row
            break
    if updated is None:
        raise KeyError(f"Audit unit not found: {unit_id}")
    write_jsonl(units_jsonl, rows)
    return updated


def _fetch_open_prs(repo: str) -> list[dict[str, Any]]:
    cmd = [
        "gh",
        "pr",
        "list",
        "--repo",
        repo,
        "--state",
        "open",
        "--limit",
        "100",
        "--json",
        "number,title,headRefName,headRefOid,updatedAt,files",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    raw = json.loads(res.stdout or "[]")
    out: list[dict[str, Any]] = []
    for item in raw:
        files = [f["path"].replace("\\", "/") for f in (item.get("files") or []) if f.get("path")]
        out.append(
            {
                "repo": repo,
                "number": int(item["number"]),
                "title": str(item.get("title") or ""),
                "head_ref": str(item.get("headRefName") or ""),
                "head_oid": str(item.get("headRefOid") or ""),
                "updated_at": str(item.get("updatedAt") or ""),
                "files": sorted(files),
            }
        )
    return out


def sync_open_prs(out_path: Path) -> dict[str, Any]:
    """Fetch open PRs from upstream and fork repos and build a file->PR index."""
    upstream = _fetch_open_prs(UPSTREAM_REPO)
    fork = _fetch_open_prs(FORK_REPO)
    file_to_prs: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for pr in [*upstream, *fork]:
        ref = {"repo": pr["repo"], "number": pr["number"], "title": pr["title"]}
        for path in pr["files"]:
            file_to_prs[path].append(ref)
    payload = {
        "captured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "upstream": upstream,
        "fork": fork,
        "file_to_prs": dict(sorted(file_to_prs.items())),
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def _is_promoted_gamebryo(rel: str) -> bool:
    stem = Path(rel).stem.lower()
    return any(stem.startswith(p) for p in PROMOTED_GAMEBRYO_STEMS)


def _pr_overlap_for_files(
    files: list[str], file_to_prs: dict[str, list[dict[str, Any]]]
) -> tuple[list[dict[str, Any]], str]:
    if not files:
        return [], "NONE"
    hit_files = 0
    seen: dict[tuple[str, int], dict[str, Any]] = {}
    for rel in files:
        prs = file_to_prs.get(rel) or []
        if prs:
            hit_files += 1
            for pr in prs:
                seen[(pr["repo"], int(pr["number"]))] = pr
    overlapping = sorted(seen.values(), key=lambda p: (p["repo"], int(p["number"])))
    if not overlapping:
        return [], "NONE"
    ratio = hit_files / len(files)
    if ratio >= 0.5 or hit_files >= 4:
        return overlapping, "HEAVY_IN_FLIGHT"
    return overlapping, "PARTIAL"


def _make_unit(
    unit_id: str,
    tier: str,
    title: str,
    files: list[str],
    sizes: dict[str, int],
    invariant_axes: list[str],
    commit_sha: str,
    file_to_prs: dict[str, list[dict[str, Any]]],
    *,
    include_teardown_pack: bool = False,
    split_strategy: str = "unit",
    stage_reached: str = "UNSCANNED",
) -> dict[str, Any]:
    sorted_files = sorted(set(files))
    total_bytes = sum(sizes[f] for f in sorted_files)
    overlapping_prs, pr_overlap = _pr_overlap_for_files(sorted_files, file_to_prs)
    if total_bytes > MAX_SPLIT_BYTES and len(sorted_files) == 1:
        split_strategy = "method_clusters"
    return {
        "unit_id": unit_id,
        "tier": tier,
        "title": title,
        "files": sorted_files,
        "file_count": len(sorted_files),
        "total_bytes": total_bytes,
        "invariant_axes": invariant_axes,
        "include_teardown_pack": include_teardown_pack,
        "split_strategy": split_strategy,
        "audited_commit_sha": commit_sha,
        "stage_reached": stage_reached,
        "rules_applied": [],
        "pr_overlap": pr_overlap,
        "overlapping_prs": overlapping_prs,
        "leads_total": 0,
        "leads_killed_stage2": 0,
        "leads_refuted_stage3": 0,
        "s_minted": [],
        "g_promoted": [],
    }


def _chunk_by_bytes(
    files: list[str], sizes: dict[str, int], max_bytes: int = MAX_SPLIT_BYTES
) -> list[list[str]]:
    chunks: list[list[str]] = []
    cur: list[str] = []
    cur_bytes = 0
    for rel in sorted(files):
        sz = sizes[rel]
        if cur and cur_bytes + sz > max_bytes:
            chunks.append(cur)
            cur = []
            cur_bytes = 0
        cur.append(rel)
        cur_bytes += sz
    if cur:
        chunks.append(cur)
    return chunks


def _collect_src_files(audit_tree: Path) -> dict[str, int]:
    src_root = audit_tree / "src"
    if not src_root.is_dir():
        raise FileNotFoundError(f"audit_tree/src not found: {src_root}")
    sizes: dict[str, int] = {}
    for p in sorted(src_root.rglob("*")):
        if p.is_file() and p.suffix.lower() in SOURCE_EXTENSIONS:
            rel = p.relative_to(audit_tree).as_posix()
            sizes[rel] = p.stat().st_size
    return sizes


def build_audit_units(
    audit_tree: Path,
    open_prs: dict[str, Any],
    commit_sha: str,
    out_jsonl: Path,
) -> list[dict[str, Any]]:
    """Partition 100% of audit_tree/src source/header files into explicit Audit Units."""
    sizes = _collect_src_files(audit_tree)
    all_files = set(sizes.keys())
    assigned: set[str] = set()
    file_to_prs = open_prs.get("file_to_prs") or {}
    units: list[dict[str, Any]] = []

    def take(pred) -> list[str]:
        picked = sorted(f for f in (all_files - assigned) if pred(f))
        assigned.update(picked)
        return picked

    def add_single_or_split(
        base_id: str,
        tier: str,
        title: str,
        files: list[str],
        axes: list[str],
        *,
        include_teardown_pack: bool = False,
        max_bytes: int = MAX_SPLIT_BYTES,
    ) -> None:
        if not files:
            return
        total = sum(sizes[f] for f in files)
        if total <= max_bytes or len(files) == 1:
            units.append(
                _make_unit(
                    base_id,
                    tier,
                    title,
                    files,
                    sizes,
                    axes,
                    commit_sha,
                    file_to_prs,
                    include_teardown_pack=include_teardown_pack,
                )
            )
            return
        chunks = _chunk_by_bytes(files, sizes, max_bytes=max_bytes)
        for idx, chunk in enumerate(chunks, start=1):
            units.append(
                _make_unit(
                    f"{base_id}-{idx}",
                    tier,
                    f"{title} (part {idx}/{len(chunks)})",
                    chunk,
                    sizes,
                    axes,
                    commit_sha,
                    file_to_prs,
                    include_teardown_pack=include_teardown_pack,
                )
            )

    # 1. SKIP tier (vendor/SDK & non-promoted Gamebryo)
    skip_third_party = take(lambda f: f.startswith("src/ThirdParty/"))
    skip_havok_sdk = take(lambda f: f.startswith("src/Havok/sdk/"))
    skip_gamebryo = take(
        lambda f: f.startswith("src/Gamebryo2.0/CORELIBS/") and not _is_promoted_gamebryo(f)
    )
    for uid, title, fls in (
        ("SKIP-THIRD-PARTY", "ThirdParty vendor headers & libraries", skip_third_party),
        ("SKIP-HAVOK-SDK", "Havok SDK (Stage-0 64-bit cast scan only)", skip_havok_sdk),
        ("SKIP-GAMEBRYO-OTHER", "Gamebryo non-container/non-pool corelibs", skip_gamebryo),
    ):
        if fls:
            units.append(
                _make_unit(
                    uid,
                    "SKIP",
                    title,
                    fls,
                    sizes,
                    [],
                    commit_sha,
                    file_to_prs,
                    stage_reached="SKIPPED",
                )
            )

    # 2. Tier 0 — Direct Carbon High (concurrency, allocators, teardown, FpsUnlock/render locks)
    au01 = take(
        lambda f: f
        in {
            "src/TESShared/ThreadSafeStructures.h",
            "src/TESShared/ThreadSafeStructures.inl",
            "src/TESShared/ModelLoader.h",
            "src/TESShared/ModelLoader.cpp",
            "src/TESShared/SpeedTree/BSTreeManager.h",
            "src/TESShared/SpeedTree/BSTreeManager.cpp",
            "src/Oblivion/AI/LipSyncBackgroundManager.h",
            "src/Oblivion/AI/LipSyncBackgroundManager.cpp",
        }
    )
    add_single_or_split(
        "AU-0-1",
        "Tier 0",
        "Lock-free containers & model/tree/lip maps",
        au01,
        ["CONCURRENCY_LOCKFREE", "RAW_PTR_LIFETIME"],
    )

    au02 = take(
        lambda f: Path(f).stem.lower().startswith(("iomanager", "queued", "bstaskthread", "backgroundclone"))
        and f.startswith(("src/TESShared/", "src/Oblivion/", "src/BSShared/"))
    )
    add_single_or_split(
        "AU-0-2",
        "Tier 0",
        "Async IO & background task manager",
        au02,
        ["CONCURRENCY_LOCKFREE", "RAW_PTR_LIFETIME", "TEARDOWN_ORDER"],
    )

    au03 = take(
        lambda f: f.startswith("src/SDK/BSMemory/")
        or f in {"src/Oblivion/Misc/Main.h", "src/Oblivion/Misc/Main.cpp"}
        or (
            f.startswith("src/Gamebryo2.0/CORELIBS/")
            and Path(f)
            .stem.lower()
            .startswith(("nid3dpass", "nid3dshader", "nimemmanager", "nismartpointer"))
            and Path(f).stem.lower() in {"nid3dpass", "nid3dshader", "nimemmanager", "nismartpointer"}
        )
    )
    add_single_or_split(
        "AU-0-3",
        "Tier 0",
        "Memory heap/pool allocators & Main/static teardown order",
        au03,
        ["TEARDOWN_ORDER", "RAW_PTR_LIFETIME", "RENDER_RESOURCE"],
    )

    au04 = take(
        lambda f: Path(f)
        .stem.lower()
        .startswith(("fpsunlock", "siminterp", "shadowscenenode", "bsbatchrenderer"))
    )
    add_single_or_split(
        "AU-0-4",
        "Tier 0",
        "FpsUnlock, frame pacing & render-thread scene/light locks",
        au04,
        ["CONCURRENCY_LOCKFREE", "RENDER_RESOURCE", "X64_PORT_ABI"],
    )

    # 3. Tier 1 — Pilot Unit A & Pilot Unit B (explicit IDs)
    au1c1a = take(
        lambda f: f.startswith("src/Oblivion/AI/ArrowProjectile.")
        or (f.startswith("src/Oblivion/Magic/Magic") and "Projectile." in f)
    )
    add_single_or_split(
        "AU-1C-1a",
        "Tier 1",
        "Pilot A1: Arrow & Magic projectiles + teardown pack",
        au1c1a,
        ["RAW_PTR_LIFETIME", "SAVELOAD_SYMMETRY", "X64_PORT_ABI"],
        include_teardown_pack=True,
    )

    au1c1b = take(
        lambda f: f
        in {
            "src/TESShared/ExtraDataList.h",
            "src/TESShared/ExtraDataList.cpp",
            "src/TESShared/ExtraDataCell.h",
            "src/TESShared/ExtraDataCell.cpp",
        }
    )
    add_single_or_split(
        "AU-1C-1b",
        "Tier 1",
        "Pilot A2: ExtraDataList & ExtraDataCell + teardown pack",
        au1c1b,
        ["RAW_PTR_LIFETIME", "TEARDOWN_ORDER", "SAVELOAD_SYMMETRY"],
        include_teardown_pack=True,
    )

    au1c1c_names = {
        "ActiveEffect",
        "AssociatedItemEffect",
        "BoundItemEffect",
        "SummonCreatureEffect",
        "ReanimateEffect",
        "TelekinesisEffect",
        "AbsorbEffect",
        "MagicHitEffect",
        "MagicModelHitEffect",
        "MagicShaderHitEffect",
        "ScriptEffect",
    }
    au1c1c = take(
        lambda f: f.startswith("src/Oblivion/Magic/") and Path(f).stem in au1c1c_names
    )
    add_single_or_split(
        "AU-1C-1c",
        "Tier 1",
        "Pilot A3: ActiveEffect & stateful magic effects + teardown pack",
        au1c1c,
        ["RAW_PTR_LIFETIME", "SAVELOAD_SYMMETRY", "ITERATOR_INVALIDATION"],
        include_teardown_pack=True,
    )

    au1c1d = take(
        lambda f: f in {"src/TESShared/ExtraDataObjects.h", "src/TESShared/ExtraDataObjects.cpp"}
    )
    add_single_or_split(
        "AU-1C-1d",
        "Tier 1",
        "ExtraDataObjects raw pointers & save serialization",
        au1c1d,
        ["RAW_PTR_LIFETIME", "TEARDOWN_ORDER", "SAVELOAD_SYMMETRY"],
        include_teardown_pack=True,
    )

    au1d1_names = {
        "Serialization",
        "InternalSerialization",
        "ModTable",
        "ArrayVar",
        "StringVar",
        "InventoryReference",
        "EventManager",
        "FunctionScripts",
        "ExpressionEvaluator",
    }
    au1d1 = take(lambda f: f.startswith("src/OBSE/") and Path(f).stem in au1d1_names)
    add_single_or_split(
        "AU-1D-1",
        "Tier 1",
        "Pilot B: OBSE co-save, mod table, arrays/strings & ephemeral refs",
        au1d1,
        ["OBSE_RUNTIME", "SAVELOAD_SYMMETRY", "BUFFER_ARITHMETIC", "MOD_LIMITS", "RAW_PTR_LIFETIME"],
    )

    # Remaining Tier 1: Save core, Form/Cell/Ref/Inventory, AI processes/actors, remaining OBSE core
    add_single_or_split(
        "AU-1A-1",
        "Tier 1",
        "TESSaveLoadGame core serializer/loader",
        take(lambda f: f in {"src/TESShared/TESSaveLoadGame.h", "src/TESShared/TESSaveLoadGame.cpp"}),
        ["SAVELOAD_SYMMETRY", "BUFFER_ARITHMETIC", "MOD_LIMITS", "RAW_PTR_LIFETIME"],
        max_bytes=500 * 1024,
    )
    add_single_or_split(
        "AU-1A-2",
        "Tier 1",
        "TESDataHandler & TESFile plugin loading / mod limits",
        take(
            lambda f: Path(f).stem in {"TESDataHandler", "TESFile"} and f.startswith("src/TESShared/")
        ),
        ["MOD_LIMITS", "BUFFER_ARITHMETIC", "SAVELOAD_SYMMETRY", "RAW_PTR_LIFETIME"],
    )
    for uid, title, stems in (
        ("AU-1B-1", "InventoryChanges serialization & item ownership", {"InventoryChanges"}),
        ("AU-1B-2", "TESObjectREFR lifecycle & teardown", {"TESObjectREFR"}),
        ("AU-1B-3", "TESObjectCELL unload/respawn & refs", {"TESObjectCELL"}),
        ("AU-1B-4", "TES world state, TESForm & Package", {"TES", "TESForm", "Package"}),
    ):
        add_single_or_split(
            uid,
            "Tier 1",
            title,
            take(lambda f, s=stems: f.startswith("src/TESShared/") and Path(f).stem in s),
            ["RAW_PTR_LIFETIME", "SAVELOAD_SYMMETRY", "TEARDOWN_ORDER", "ITERATOR_INVALIDATION"],
        )

    for uid, title, stems in (
        ("AU-1C-2", "Actor core lifecycle & AI hooks", {"Actor"}),
        ("AU-1C-3", "PlayerCharacter state & save/load", {"PlayerCharacter"}),
        ("AU-1C-4", "HighProcess & CombatController", {"HighProcess", "CombatController"}),
        (
            "AU-1C-5",
            "MiddleHigh/Low/BaseProcess & ProcessLists",
            {"MiddleHighProcess", "MiddleLowProcess", "LowProcess", "BaseProcess", "ProcessLists"},
        ),
        ("AU-1C-6", "Remaining Oblivion/AI units", set()),
    ):
        if stems:
            fls = take(lambda f, s=stems: f.startswith("src/Oblivion/AI/") and Path(f).stem in s)
        else:
            fls = take(lambda f: f.startswith("src/Oblivion/AI/"))
        add_single_or_split(
            uid,
            "Tier 1",
            title,
            fls,
            ["RAW_PTR_LIFETIME", "TEARDOWN_ORDER", "SAVELOAD_SYMMETRY", "ITERATOR_INVALIDATION"],
        )

    add_single_or_split(
        "AU-1D-2",
        "Tier 1",
        "Remaining OBSE core (non-Commands)",
        take(lambda f: f.startswith("src/OBSE/") and not Path(f).name.startswith("Commands_")),
        ["OBSE_RUNTIME", "RAW_PTR_LIFETIME", "X64_PORT_ABI", "BUFFER_ARITHMETIC"],
    )

    # 4. Tier 2 — Scripts, OBSE Commands, Interface, FaceGen, Havok, Vulkan, SpeedTree, Magic, Gamebryo
    tier2_specs = [
        (
            "AU-2A-1",
            "TESScriptFunctions & script compiler/runtime",
            lambda f: f.startswith("src/TESShared/TESScript"),
            ["X64_PORT_ABI", "BUFFER_ARITHMETIC", "MOD_LIMITS", "RAW_PTR_LIFETIME"],
        ),
        (
            "AU-2A-2",
            "OBSE script command handlers",
            lambda f: f.startswith("src/OBSE/Commands_"),
            ["OBSE_RUNTIME", "X64_PORT_ABI", "BUFFER_ARITHMETIC", "RAW_PTR_LIFETIME"],
        ),
        (
            "AU-2B-1",
            "Oblivion/Interface menus & UI tiles",
            lambda f: f.startswith("src/Oblivion/Interface/"),
            ["RAW_PTR_LIFETIME", "ITERATOR_INVALIDATION", "BUFFER_ARITHMETIC"],
        ),
        (
            "AU-2B-2",
            "FaceGen & TESShared/FaceGen",
            lambda f: f.startswith(("src/TESShared/FaceGen/", "src/SDK/FaceGen/")),
            ["RAW_PTR_LIFETIME", "BUFFER_ARITHMETIC", "X64_PORT_ABI"],
        ),
        (
            "AU-2C-1",
            "BSHavok & TESShared/Havok integration",
            lambda f: f.startswith(("src/BSHavok/", "src/TESShared/Havok/")),
            ["X64_PORT_ABI", "RAW_PTR_LIFETIME", "CONCURRENCY_LOCKFREE"],
        ),
        (
            "AU-2D-1",
            "RHI/Vulkan renderer & backend",
            lambda f: f.startswith("src/RHI/"),
            ["RENDER_RESOURCE", "CONCURRENCY_LOCKFREE", "BUFFER_ARITHMETIC", "X64_PORT_ABI"],
        ),
        (
            "AU-2D-2",
            "BSShader shaders & pools",
            lambda f: f.startswith("src/BSShader/"),
            ["RENDER_RESOURCE", "TEARDOWN_ORDER", "CONCURRENCY_LOCKFREE"],
        ),
        (
            "AU-2D-3",
            "SpeedTree & TESShared/SpeedTree",
            lambda f: f.startswith(("src/SpeedTree/", "src/TESShared/SpeedTree/")),
            ["RENDER_RESOURCE", "TEARDOWN_ORDER", "BUFFER_ARITHMETIC"],
        ),
        (
            "AU-2E-1",
            "Remaining Oblivion/Magic & TESShared/Magic",
            lambda f: f.startswith(("src/Oblivion/Magic/", "src/TESShared/Magic/")),
            ["RAW_PTR_LIFETIME", "SAVELOAD_SYMMETRY", "ITERATOR_INVALIDATION"],
        ),
        (
            "AU-2F-1",
            "Promoted Gamebryo containers, streams & shader pools",
            lambda f: f.startswith("src/Gamebryo2.0/CORELIBS/"),
            ["RAW_PTR_LIFETIME", "TEARDOWN_ORDER", "SAVELOAD_SYMMETRY", "BUFFER_ARITHMETIC"],
        ),
    ]
    for uid, title, pred, axes in tier2_specs:
        add_single_or_split(uid, "Tier 2", title, take(pred), axes)

    # 5. Tier 3 — Remaining active source files
    tier3_specs = [
        ("AU-3A", "Oblivion/Pathfinding", lambda f: f.startswith("src/Oblivion/Pathfinding/")),
        ("AU-3B", "Oblivion/Audio", lambda f: f.startswith("src/Oblivion/Audio/")),
        (
            "AU-3C",
            "Oblivion/Dialogue, Misc, Profile & root",
            lambda f: f.startswith(("src/Oblivion/Dialogue/", "src/Oblivion/Misc/", "src/Oblivion/Profile/"))
            or f.count("/") == 2 and f.startswith("src/Oblivion/"),
        ),
        (
            "AU-3D",
            "TESShared/Sky & RegionSystem",
            lambda f: f.startswith(("src/TESShared/Sky/", "src/TESShared/RegionSystem/")),
        ),
        (
            "AU-3E",
            "TESShared/FileIO, Settings & TempEffects",
            lambda f: f.startswith(
                ("src/TESShared/FileIO/", "src/TESShared/Settings/", "src/TESShared/TempEffects/")
            ),
        ),
        ("AU-3F", "Remaining TESShared", lambda f: f.startswith("src/TESShared/")),
        ("AU-3G", "BSShared", lambda f: f.startswith("src/BSShared/")),
        ("AU-3H", "Port platform layers", lambda f: f.startswith("src/Port/")),
        ("AU-3I", "Remaining SDK & src root", lambda f: True),
    ]
    for uid, title, pred in tier3_specs:
        add_single_or_split(
            uid,
            "Tier 3",
            title,
            take(pred),
            ["RAW_PTR_LIFETIME", "BUFFER_ARITHMETIC", "X64_PORT_ABI"],
        )

    unassigned = all_files - assigned
    assert not unassigned, f"Unassigned files: {len(unassigned)} e.g. {sorted(unassigned)[:5]}"
    write_jsonl(out_jsonl, units)
    return units


def render_coverage_map(units_jsonl: Path, out_md: Path) -> str:
    """Render docs/static_audit/COVERAGE_MAP.md from audit_units.jsonl."""
    units = load_jsonl(units_jsonl)
    tier_order = ["Tier 0", "Tier 1", "Tier 2", "Tier 3", "SKIP"]
    tier_stats: dict[str, dict[str, int]] = {
        t: {"units": 0, "files": 0, "bytes": 0, "s": 0, "g": 0} for t in tier_order
    }
    stage_counts: Counter[str] = Counter()
    overlap_counts: Counter[str] = Counter()

    for u in units:
        t = str(u.get("tier") or "Tier 3")
        tier_stats.setdefault(t, {"units": 0, "files": 0, "bytes": 0, "s": 0, "g": 0})
        tier_stats[t]["units"] += 1
        tier_stats[t]["files"] += int(u.get("file_count") or 0)
        tier_stats[t]["bytes"] += int(u.get("total_bytes") or 0)
        tier_stats[t]["s"] += len(u.get("s_minted") or [])
        tier_stats[t]["g"] += len(u.get("g_promoted") or [])
        stage_counts[str(u.get("stage_reached") or "UNSCANNED")] += 1
        overlap_counts[str(u.get("pr_overlap") or "NONE")] += 1

    commit_sha = units[0].get("audited_commit_sha", "unknown") if units else "unknown"
    total_files = sum(v["files"] for v in tier_stats.values())
    total_bytes = sum(v["bytes"] for v in tier_stats.values())
    active_units = [u for u in units if u.get("tier") != "SKIP"]

    mb = total_bytes / (1024 * 1024)
    lines = [
        "# Static Audit Coverage Map",
        "",
        (
            f"> Pinned `origin/main`: `{commit_sha}` · Total source files accounted for: "
            f"**{total_files:,}** ({mb:.2f} MB) across **{len(active_units)}** active Audit Units "
            f"+ **{len(units) - len(active_units)}** `SKIP` buckets."
        ),
        "",
        "## Totals by Tier",
        "",
        "| Tier | Units | Files | Size (MB) | `S-n` Minted | `G-n` Promoted |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for t in tier_order:
        st = tier_stats[t]
        t_mb = st["bytes"] / (1024 * 1024)
        lines.append(
            f"| **{t}** | {st['units']} | {st['files']:,} | {t_mb:.2f} | {st['s']} | {st['g']} |"
        )

    lines.extend(
        [
            "",
            "## Stage Breakdown",
            "",
            "| Stage | Units |",
            "| --- | ---: |",
        ]
    )
    for st, cnt in sorted(stage_counts.items()):
        lines.append(f"| `{st}` | {cnt} |")

    lines.extend(
        [
            "",
            "## Open-PR Overlap Breakdown",
            "",
            "| Overlap | Units |",
            "| --- | ---: |",
        ]
    )
    for ov, cnt in sorted(overlap_counts.items()):
        lines.append(f"| `{ov}` | {cnt} |")

    lines.extend(
        [
            "",
            "## Audit Units",
            "",
            "| Unit | Tier | Stage | Files | KB | PR Overlap | Leads (K2/R3) | `S-n` / `G-n` | Title |",
            "| :--- | :--- | :--- | ---: | ---: | :--- | :--- | :--- | :--- |",
        ]
    )
    for u in units:
        prs = u.get("overlapping_prs") or []
        pr_str = str(u.get("pr_overlap") or "NONE")
        if prs:
            refs = ", ".join(
                f"{'fork#' if 'gnarlyman' in p['repo'] else '#'}{p['number']}" for p in prs[:4]
            )
            if len(prs) > 4:
                refs += f" +{len(prs) - 4}"
            pr_str = f"`{pr_str}` ({refs})"
        s_list = ", ".join(u.get("s_minted") or []) or "-"
        g_list = ", ".join(u.get("g_promoted") or []) or "-"
        k2 = u.get("leads_killed_stage2", 0)
        r3 = u.get("leads_refuted_stage3", 0)
        leads_str = f"{u.get('leads_total', 0)} ({k2}/{r3})"
        lines.append(
            f"| `{u['unit_id']}` | {u['tier']} | `{u.get('stage_reached', 'UNSCANNED')}` | "
            f"{u.get('file_count', 0)} | {u.get('total_bytes', 0) / 1024:.1f} | {pr_str} | "
            f"{leads_str} | {s_list} / {g_list} | {u.get('title', '')} |"
        )
    text = "\n".join(lines) + "\n"
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text(text, encoding="utf-8")
    return text


def filter_playbook_for_axes(rules_json_path: Path, axes: list[str]) -> str:
    """Format only PB-* rules and FP-* filters matching the requested invariant axes."""
    data = json.loads(rules_json_path.read_text(encoding="utf-8"))
    axis_set = set(axes)
    pos = [
        r
        for r in data.get("positive_rules") or []
        if not axis_set or axis_set.intersection(r.get("invariant_axes") or [])
    ]
    neg = [
        f
        for f in data.get("negative_filters") or []
        if "*" in (f.get("invariant_axes") or [])
        or not axis_set
        or axis_set.intersection(f.get("invariant_axes") or [])
    ]
    lines = [
        f"### Filtered Playbook v{data.get('version', '1.0')} (Axes: {', '.join(sorted(axis_set)) or 'ALL'})",
        "",
        "#### Positive Bug Classes",
    ]
    for r in pos:
        tags = ", ".join(r.get("stage0_anchor_tags") or [])
        lines.append(
            f"- **`{r['id']}` — {r['name']}** (`{r['severity']}` | Tags: `{tags}`): "
            f"{r['what_to_look_for']} *Proof:* {r['stage4_runtime_proof']}"
        )
    lines.extend(["", "#### Negative False-Positive Filters"])
    for f in neg:
        lines.append(f"- **`{f['id']}` — {f['name']}** (`{f['action']}`): {f['rule']}")
    return "\n".join(lines) + "\n"
