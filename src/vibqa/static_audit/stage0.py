"""Stage-0 deterministic pre-indexers reusing vibqa.compare.x64_audit comment/ifdef parsers."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from vibqa.compare.x64_audit import (
    _compute_inactive_mask,
    _is_swizzle_context,
    _scan_file,
    _strip_comments_per_line,
)
from vibqa.static_audit.ledger import filter_playbook_for_axes

TEARDOWN_SINK_FILES: tuple[str, ...] = (
    "src/Oblivion/AI/Actor.cpp",
    "src/TESShared/TESObjectREFR.cpp",
    "src/Oblivion/AI/ProcessLists.cpp",
    "src/TESShared/TESObjectCELL.cpp",
    "src/Oblivion/AI/LowProcess.cpp",
    "src/TESShared/Package.cpp",
)

RAW_PTR_TYPES: tuple[str, ...] = (
    "TESForm",
    "TESObjectREFR",
    "Actor",
    "Character",
    "Creature",
    "MobileObject",
    "TESPackage",
    "TESObjectCELL",
    "MagicCaster",
    "MagicTarget",
    "BSExtraData",
    "Tile",
    "NiAVObject",
    "NiNode",
)

_RAW_PTR_FIELD_RE = re.compile(
    r"^\s*(?:mutable\s+)?(?:const\s+)?(?:"
    + "|".join(RAW_PTR_TYPES)
    + r")\s*\*\s*([A-Za-z_]\w*)\s*;\s*$"
)
_CLASS_HEADER_RE = re.compile(r"^\s*(?:class|struct)\s+(?:\w+_EXPORT\s+)?([A-Za-z_]\w*)\b")
_METHOD_DEF_RE = re.compile(
    r"^\s*(?:[\w:<>,*&~]+\s+)+([A-Za-z_]\w*::[~A-Za-z_]\w*)\s*\("
)
_SAVELOAD_METHOD_RE = re.compile(
    r"\b([A-Za-z_]\w*::(?:GetSaveSize|SaveGame|LoadGame|InitLoadGame|FinishInitLoadGame|Revert))\s*\("
)
_READ_CALL_RE = re.compile(r"\b(?:ReadRecordData|ReadBuf|LoadDataEndian|strcpy|strcat|sprintf|vsprintf)\s*\(")
_FIXED_ARRAY_RE = re.compile(r"\b(?:char|UInt8|uint8_t|BYTE)\s+([A-Za-z_]\w*)\s*\[\s*([^\]]+)\s*\]")
_UNSIGNED_WHILE_RE = re.compile(r"\bwhile\s*\(\s*([A-Za-z_]\w*)\s*>\s*0\s*\)")
_UINT16_LEN_CAST_RE = re.compile(
    r"\(\s*(?:UInt16|uint16_t|WORD|unsigned\s+short)\s*\)\s*[\w.\->()]*?(?:len|size|count|bytes)",
    re.IGNORECASE,
)
_UINT8_LOOP_RE = re.compile(r"\bfor\s*\(\s*(?:UInt8|uint8_t|BYTE|unsigned\s+char)\s+([A-Za-z_]\w*)\s*=")
_MOD_INDEX_FF_RE = re.compile(r"(?:>>\s*24|ucCompileIndex|cModIndex|iFileCount|pFiles\[)")
_FIXED_255_RE = re.compile(r"\[\s*(?:0xFF|0x100|255|256)\s*\]")
_UNLINK_CALL_RE = re.compile(r"\b(?:RemoveReference|RemoveFromList|Unlink)\s*\(")
_DELETE_RE = re.compile(r"\bdelete\s+(?:\[\s*\]\s*)?[A-Za-z_]")
_LIST_WALK_RE = re.compile(
    r"\b(?:BSSimpleList|NiTPointerList|NiTPointerMap|NiTListIterator|GetHead|GetNext|std::vector)\b"
)
_REENTRANT_CALL_RE = re.compile(
    r"\b(?:Activate|Kill|Resurrect|RemoveItem|EquipItem|MoveTo|RunScript|Dispatch|Invoke|CallFunction)\s*\("
)
_STATIC_NIPTR_RE = re.compile(
    r"\bstatic\s+(?:NiPointer\s*<[^>]+>|Ni[A-Za-z0-9_]+Ptr|BS[A-Za-z0-9_]+Ptr)\s+([A-Za-z_]\w*)"
)


def _read_active_lines(path: Path) -> tuple[list[str], list[str], list[bool]]:
    raw_lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    code_lines = _strip_comments_per_line(raw_lines)
    inactive = _compute_inactive_mask(code_lines)
    return raw_lines, code_lines, inactive


def _extract_method_ranges(code_lines: list[str], inactive: list[bool]) -> list[tuple[str, int, int]]:
    """Best-effort list of (Class::Method, start_idx, end_idx) for top-level definitions."""
    out: list[tuple[str, int, int]] = []
    n = len(code_lines)
    i = 0
    while i < n:
        if inactive[i]:
            i += 1
            continue
        m = _METHOD_DEF_RE.match(code_lines[i])
        if not m:
            i += 1
            continue
        name = m.group(1)
        # Skip forward declarations / single-line calls ending with ';'
        open_idx = -1
        for k in range(i, min(n, i + 6)):
            if inactive[k]:
                continue
            if "{" in code_lines[k]:
                open_idx = k
                break
            if ";" in code_lines[k] and "{" not in code_lines[k]:
                break
        if open_idx == -1:
            i += 1
            continue
        depth = 0
        end_idx = open_idx
        for k in range(open_idx, n):
            line = code_lines[k]
            depth += line.count("{") - line.count("}")
            if depth <= 0 and k >= open_idx:
                end_idx = k
                break
        out.append((name, i, end_idx))
        i = end_idx + 1
    return out


def build_raw_ptr_field_index(
    audit_tree: Path,
    unit_files: list[str],
    sink_files: tuple[str, ...] = TEARDOWN_SINK_FILES,
) -> list[dict[str, Any]]:
    """Find raw TES/Actor/Ref/Package/Cell pointer members and measure clears vs SaveGame/tick reads."""
    fields: list[dict[str, Any]] = []
    seen_field_keys: set[tuple[str, str]] = set()
    for rel in unit_files:
        if not rel.lower().endswith((".h", ".hpp")):
            continue
        p = audit_tree / rel
        if not p.is_file():
            continue
        raw_lines, code_lines, inactive = _read_active_lines(p)
        cur_class = Path(rel).stem
        brace_depth = 0
        class_depth = -1
        for idx, code in enumerate(code_lines):
            if inactive[idx]:
                continue
            cm = _CLASS_HEADER_RE.match(code)
            if cm and ";" not in code and not code.strip().endswith(")"):
                cur_class = cm.group(1)
                class_depth = brace_depth + 1
            if class_depth >= 0 and brace_depth <= class_depth:
                fm = _RAW_PTR_FIELD_RE.match(code)
                if fm and "(" not in code and "NiPointer" not in code:
                    fname = fm.group(1)
                    key = (cur_class, fname)
                    if key not in seen_field_keys:
                        seen_field_keys.add(key)
                        fields.append(
                            {
                                "class": cur_class,
                                "field": fname,
                                "decl_file": rel,
                                "decl_line": idx + 1,
                                "decl_text": raw_lines[idx].strip()[:180],
                                "sink_clears": [],
                                "local_clears": [],
                                "save_reads": [],
                                "tick_reads": [],
                                "anchor_tag": None,
                            }
                        )
            brace_depth += code.count("{") - code.count("}")
            if class_depth >= 0 and brace_depth < class_depth - 1:
                class_depth = -1

    if not fields:
        return []

    # Precompile field patterns once.
    clear_res = {
        f["field"]: re.compile(
            rf"(?:(?:\.|->|\b){re.escape(f['field'])}\b)\s*=\s*(?:0|NULL|nullptr)\s*;"
        )
        for f in fields
    }
    read_res = {
        f["field"]: re.compile(rf"\b{re.escape(f['field'])}\b\s*(?:->|\.|!=|==|,|\))")
        for f in fields
    }
    by_field_name: dict[str, list[dict[str, Any]]] = {}
    for f in fields:
        by_field_name.setdefault(f["field"], []).append(f)

    def scan_for_refs(rel_path: str, *, is_sink: bool) -> None:
        p = audit_tree / rel_path
        if not p.is_file():
            return
        _, code_lines, inactive = _read_active_lines(p)
        methods = _extract_method_ranges(code_lines, inactive)
        # Build quick line -> method mapping
        line_method: list[str] = [""] * len(code_lines)
        for mname, st, en in methods:
            for k in range(st, en + 1):
                line_method[k] = mname
        for idx, code in enumerate(code_lines):
            if inactive[idx] or not code.strip():
                continue
            mname = line_method[idx]
            mlo = mname.lower()
            in_save = any(t in mlo for t in ("savegame", "getsavesize"))
            in_tick = any(t in mlo for t in ("update", "process", "tick", "idle", "finish"))
            in_dtor_or_clear = any(
                t in mlo
                for t in (
                    "~",
                    "nullout",
                    "cleanup",
                    "unload",
                    "resurrect",
                    "clear",
                    "remove",
                    "destroy",
                    "revert",
                )
            )
            for fname, flist in by_field_name.items():
                if fname not in code:
                    continue
                if clear_res[fname].search(code):
                    entry = f"{rel_path}:{idx + 1} ({mname or 'scope'})"
                    for item in flist:
                        if is_sink and in_dtor_or_clear and len(item["sink_clears"]) < 10:
                            item["sink_clears"].append(entry)
                        elif not is_sink and len(item["local_clears"]) < 10:
                            item["local_clears"].append(entry)
                elif read_res[fname].search(code) and not is_sink:
                    entry = f"{rel_path}:{idx + 1} ({mname or 'scope'})"
                    for item in flist:
                        if in_save and len(item["save_reads"]) < 8:
                            item["save_reads"].append(entry)
                        elif in_tick and len(item["tick_reads"]) < 6:
                            item["tick_reads"].append(entry)

    sink_set = set(sink_files)
    for rel in sorted(sink_set):
        scan_for_refs(rel, is_sink=True)
    for rel in unit_files:
        if rel.lower().endswith((".c", ".cc", ".cpp", ".cxx", ".inl")):
            scan_for_refs(rel, is_sink=rel in sink_set)

    for item in fields:
        has_risk_use = bool(item["save_reads"] or item["tick_reads"])
        if has_risk_use and not item["sink_clears"]:
            is_extra = "extra" in item["class"].lower() or "extra" in item["decl_file"].lower()
            item["anchor_tag"] = "EXTRA_RAW_PTR_SINK" if is_extra else "RAW_FORM_PTR_FIELD"
    return fields


def scan_unit_heuristics(audit_tree: Path, unit_files: list[str]) -> list[dict[str, Any]]:
    """Run x64_audit._scan_file plus targeted Stage-0 heuristics on active lines only."""
    findings: list[dict[str, Any]] = []
    src_root = audit_tree / "src"

    for rel in unit_files:
        p = audit_tree / rel
        if not p.is_file():
            continue
        # Reuse existing x64_audit scanner for 64-bit pointer truncation, format widths, etc.
        if p.is_relative_to(src_root):
            for xhit in _scan_file(p, src_root, struct_registry=None):
                sev = str(xhit.get("severity") or "MEDIUM")
                if sev in ("HIGH", "CRITICAL") or "PTR" in str(xhit.get("rule_id") or ""):
                    findings.append(
                        {
                            "tag": str(xhit.get("rule_id") or "PTR_TO_32BIT_TRUNC"),
                            "source": "x64_audit",
                            "file": rel,
                            "line": int(xhit["line"]),
                            "snippet": str(xhit.get("snippet") or "")[:200],
                            "note": str(xhit.get("message") or xhit.get("rule_id") or ""),
                        }
                    )

        raw_lines, code_lines, inactive = _read_active_lines(p)
        n = len(code_lines)
        fixed_bufs: dict[str, str] = {}
        quartet_seen: dict[str, list[str]] = {}

        for idx, code in enumerate(code_lines):
            if inactive[idx] or not code.strip():
                continue
            line_no = idx + 1
            snip = raw_lines[idx].strip()[:200]

            # Track fixed-size stack/local buffers for ReadRecordData/ReadBuf checks
            bm = _FIXED_ARRAY_RE.search(code)
            if bm:
                fixed_bufs[bm.group(1)] = bm.group(2).strip()
                if _FIXED_255_RE.search(code):
                    findings.append(
                        {
                            "tag": "FIXED_ARRAY_255_256",
                            "source": "stage0",
                            "file": rel,
                            "line": line_no,
                            "snippet": snip,
                            "note": "Fixed 255/256-slot array; check mod/slot index bounds.",
                        }
                    )

            # Save/Load quartet presence & early returns inside InitLoadGame
            qm = _SAVELOAD_METHOD_RE.search(code)
            if qm and "{" in "".join(code_lines[idx : min(n, idx + 4)]):
                cls, meth = qm.group(1).split("::", 1)
                quartet_seen.setdefault(cls, []).append(meth)

            # Unchecked ReadRecordData/ReadBuf/strcpy/sprintf into fixed buffer
            if _READ_CALL_RE.search(code):
                hit_buf = next(
                    (b for b in fixed_bufs if re.search(rf"\b{re.escape(b)}\b", code)),
                    None,
                )
                if hit_buf or re.search(r"\b(?:strcpy|strcat|sprintf|vsprintf)\s*\(", code):
                    findings.append(
                        {
                            "tag": "UNCHECKED_READBUF_SIZE",
                            "source": "stage0",
                            "file": rel,
                            "line": line_no,
                            "snippet": snip,
                            "note": (
                                f"Stream/string write into buffer ({hit_buf or 'string call'}); "
                                "verify length clamp."
                            ),
                        }
                    )

            # Unsigned while (len > 0) { ... len -= ... } without len >= guard
            wm = _UNSIGNED_WHILE_RE.search(code)
            if wm:
                var = wm.group(1)
                body = "\n".join(code_lines[idx : min(n, idx + 35)])
                if re.search(rf"\b{re.escape(var)}\s*-=", body) and not re.search(
                    rf"\b{re.escape(var)}\s*>=\s*", body
                ):
                    findings.append(
                        {
                            "tag": "UNSIGNED_REMAINING_SUB",
                            "source": "stage0",
                            "file": rel,
                            "line": line_no,
                            "snippet": snip,
                            "note": f"Loop decrements `{var}` without `{var} >= step` underflow check.",
                        }
                    )

            if _UINT16_LEN_CAST_RE.search(code) and not _is_swizzle_context(code_lines, idx):
                findings.append(
                    {
                        "tag": "UINT16_CHUNK_LEN",
                        "source": "stage0",
                        "file": rel,
                        "line": line_no,
                        "snippet": snip,
                        "note": "Narrowing cast to UInt16 on length/size/count; check >64KB overflow.",
                    }
                )

            if _UINT8_LOOP_RE.search(code) and _MOD_INDEX_FF_RE.search(
                "\n".join(code_lines[idx : min(n, idx + 4)])
            ):
                findings.append(
                    {
                        "tag": "UINT8_MOD_LOOP_WRAP",
                        "source": "stage0",
                        "file": rel,
                        "line": line_no,
                        "snippet": snip,
                        "note": "UInt8 loop counter touching mod/file index; wraps at 255.",
                    }
                )

            # Unlink-before-delete within 25 active lines
            if _UNLINK_CALL_RE.search(code):
                window = code_lines[idx + 1 : min(n, idx + 26)]
                if any(_DELETE_RE.search(w) for w in window):
                    findings.append(
                        {
                            "tag": "UNLINK_BEFORE_CHILD_DTOR",
                            "source": "stage0",
                            "file": rel,
                            "line": line_no,
                            "snippet": snip,
                            "note": (
                                "Registry/list unlink followed within 25 lines by `delete`; "
                                "check scrub ordering."
                            ),
                        }
                    )

            # Container walk calling re-entrant gameplay/script dispatch
            if _LIST_WALK_RE.search(code) and re.search(r"\b(?:for|while)\s*\(", code):
                window = "\n".join(code_lines[idx : min(n, idx + 30)])
                if _REENTRANT_CALL_RE.search(window):
                    findings.append(
                        {
                            "tag": "LIST_WALK_REENTRANT_DISPATCH",
                            "source": "stage0",
                            "file": rel,
                            "line": line_no,
                            "snippet": snip,
                            "note": "Container walk invokes potentially re-entrant mutation/callback.",
                        }
                    )

            if _STATIC_NIPTR_RE.search(code):
                findings.append(
                    {
                        "tag": "STATIC_NIPTR_ARRAY",
                        "source": "stage0",
                        "file": rel,
                        "line": line_no,
                        "snippet": snip,
                        "note": "Static smart pointer; check CRT atexit vs pool shutdown order.",
                    }
                )

        # Emit quartet asymmetry summaries per class
        core_quartet = {"GetSaveSize", "SaveGame", "LoadGame", "InitLoadGame"}
        for cls, seen in sorted(quartet_seen.items()):
            missing = sorted(core_quartet - set(seen))
            if missing and len(set(seen)) >= 2:
                findings.append(
                    {
                        "tag": "SAVELOAD_QUARTET_ASYMMETRY",
                        "source": "stage0",
                        "file": rel,
                        "line": 1,
                        "snippet": f"{cls}: found={sorted(set(seen))}, missing={missing}",
                        "note": f"Check Save/Load quartet symmetry for {cls}.",
                    }
                )

    return findings


def _extract_named_func(path: Path, pattern: str, max_lines: int = 160) -> str:
    if not path.is_file():
        return f"// MISSING FILE: {path}\n"
    raw_lines, code_lines, inactive = _read_active_lines(path)
    rx = re.compile(pattern)
    for idx, code in enumerate(code_lines):
        if inactive[idx] or not rx.search(code):
            continue
        open_idx = -1
        for k in range(idx, min(len(code_lines), idx + 6)):
            if "{" in code_lines[k]:
                open_idx = k
                break
            if ";" in code_lines[k]:
                break
        if open_idx == -1:
            continue
        depth = 0
        end_idx = min(len(code_lines) - 1, open_idx + max_lines - 1)
        for k in range(open_idx, len(code_lines)):
            depth += code_lines[k].count("{") - code_lines[k].count("}")
            if depth <= 0 and k >= open_idx:
                end_idx = min(k, open_idx + max_lines - 1)
                break
        body = [f"{ln + 1:5d}: {raw_lines[ln]}" for ln in range(idx, end_idx + 1)]
        if end_idx < len(code_lines) - 1 and depth > 0:
            body.append(f"      // ... truncated after {max_lines} lines ...")
        return "\n".join(body) + "\n"
    return f"// NOT FOUND matching {pattern} in {path.name}\n"


def extract_teardown_context_pack(audit_tree: Path) -> str:
    """Extract neutral, alphabetical line-numbered verbatim bodies of core teardown/eviction sinks."""
    specs = [
        ("src/Oblivion/AI/Actor.cpp", r"\bActor::Resurrect\s*\(", 110),
        ("src/Oblivion/AI/Actor.cpp", r"\bActor::~Actor\s*\(", 120),
        ("src/Oblivion/AI/LowProcess.cpp", r"\bLowProcess::CreateFollowforEscort\s*\(", 80),
        ("src/Oblivion/AI/LowProcess.cpp", r"\bLowProcess::~LowProcess\s*\(", 90),
        ("src/Oblivion/AI/ProcessLists.cpp", r"\bProcessLists::NullOutActorsPackage\s*\(", 70),
        ("src/Oblivion/AI/ProcessLists.cpp", r"\bProcessLists::ReferDestructorNullOut\s*\(", 120),
        ("src/Oblivion/AI/ProcessLists.cpp", r"\bProcessLists::RemoveReference\s*\(", 60),
        ("src/TESShared/Package.cpp", r"\bTESPackage::~TESPackage\s*\(", 70),
        ("src/TESShared/TESObjectCELL.cpp", r"\bTESObjectCELL::HandleExpiredReferences\s*\(", 90),
        ("src/TESShared/TESObjectCELL.cpp", r"\bTESObjectCELL::UnLoadAllTempData\s*\(", 120),
        ("src/TESShared/TESObjectREFR.cpp", r"\bTESObjectREFR::~TESObjectREFR\s*\(", 90),
    ]
    chunks = [
        "// Core Object Teardown, Process-List & Cell-Eviction Context Pack (origin/main)",
        "// Neutral alphabetical listing of lifecycle sinks referenced by raw-pointer audits.",
        "",
    ]
    for rel, pat, limit in specs:
        chunks.append(f"// === {rel} ({pat}) ===")
        chunks.append(_extract_named_func(audit_tree / rel, pat, max_lines=limit))
    return "\n".join(chunks)


def generate_unit_packet(
    audit_tree: Path,
    unit: dict[str, Any],
    open_prs: dict[str, Any],
    rules_json: Path,
    out_dir: Path,
    *,
    blind: bool = False,
) -> dict[str, Any]:
    """Generate Stage-0 heatmap, bundle JSON, and optional teardown pack for one Audit Unit."""
    uid = str(unit["unit_id"])
    unit_dir = out_dir / uid
    unit_dir.mkdir(parents=True, exist_ok=True)
    unit_files = list(unit.get("files") or [])

    ptr_fields = build_raw_ptr_field_index(audit_tree, unit_files)
    heuristics = scan_unit_heuristics(audit_tree, unit_files)
    playbook_slice = filter_playbook_for_axes(rules_json, list(unit.get("invariant_axes") or []))

    teardown_text = ""
    teardown_path: str | None = None
    if unit.get("include_teardown_pack"):
        teardown_text = extract_teardown_context_pack(audit_tree)
        tp = unit_dir / "teardown_pack.cpp.txt"
        tp.write_text(teardown_text, encoding="utf-8")
        teardown_path = str(tp)

    anchors = [f for f in ptr_fields if f.get("anchor_tag")]
    hm_lines = [
        f"# Stage-0 Heatmap: `{uid}`",
        "",
        f"- **Title:** {unit.get('title', '')}",
        f"- **Invariant Axes:** {', '.join(unit.get('invariant_axes') or [])}",
        f"- **Source Files ({len(unit_files)}):** " + ", ".join(f"`{f}`" for f in unit_files),
        f"- **Raw-Pointer Anchors (`[P0-RAW-PTR-ANCHOR]`):** {len(anchors)} of {len(ptr_fields)} raw fields",
        f"- **Heuristic Findings:** {len(heuristics)}",
        "",
    ]
    if not blind and unit.get("overlapping_prs"):
        hm_lines.append("## Overlapping Open PRs")
        for pr in unit["overlapping_prs"]:
            hm_lines.append(f"- `{pr['repo']}#{pr['number']}`: {pr['title']}")
        hm_lines.append("")

    if anchors:
        hm_lines.append("## `[P0-RAW-PTR-ANCHOR]` Raw Pointer Fields Without Cross-Sink Clears")
        for a in anchors[:40]:
            sreads = ", ".join(a["save_reads"][:2]) or "none"
            treads = ", ".join(a["tick_reads"][:2]) or "none"
            hm_lines.append(
                f"- **`{a['anchor_tag']}`** `{a['class']}::{a['field']}` "
                f"(`{a['decl_file']}:{a['decl_line']}`) — `save_reads`: {sreads}; `tick_reads`: {treads}; "
                f"`sink_clears`: 0"
            )
        hm_lines.append("")

    if heuristics:
        hm_lines.append("## Active-Line Heuristic Hits")
        for h in heuristics[:80]:
            hm_lines.append(
                f"- **`{h['tag']}`** `{h['file']}:{h['line']}` — {h['note']} | `{h['snippet'][:120]}`"
            )
        if len(heuristics) > 80:
            hm_lines.append(f"- *(+{len(heuristics) - 80} more hits in `stage0_bundle.json`)*")
        hm_lines.append("")

    heatmap_md = "\n".join(hm_lines) + "\n"
    heatmap_path = unit_dir / "stage0_heatmap.md"
    heatmap_path.write_text(heatmap_md, encoding="utf-8")

    src_bytes = sum((audit_tree / f).stat().st_size for f in unit_files if (audit_tree / f).is_file())
    est_bytes = src_bytes + len(teardown_text.encode("utf-8")) + len(heatmap_md.encode("utf-8"))
    est_tokens = est_bytes // 4

    bundle = {
        "unit_id": uid,
        "blind": blind,
        "source_bytes": src_bytes,
        "teardown_bytes": len(teardown_text.encode("utf-8")),
        "heatmap_bytes": len(heatmap_md.encode("utf-8")),
        "total_bytes": est_bytes,
        "estimated_tokens": est_tokens,
        "teardown_pack_path": teardown_path,
        "heatmap_path": str(heatmap_path),
        "raw_ptr_fields": ptr_fields,
        "raw_ptr_anchors": anchors,
        "heuristics": heuristics,
        "playbook_slice": playbook_slice,
    }
    if not blind:
        bundle["overlapping_prs"] = unit.get("overlapping_prs") or []
    (unit_dir / "stage0_bundle.json").write_text(json.dumps(bundle, indent=2) + "\n", encoding="utf-8")
    return bundle
