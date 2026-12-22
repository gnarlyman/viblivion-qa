"""Unit tests for vibqa.static_audit Playbook v1, Stage-0 detectors, and Coverage Map."""

from __future__ import annotations

import json
from pathlib import Path

from vibqa.static_audit.ledger import (
    DEFAULT_AUDIT_ROOT,
    filter_playbook_for_axes,
    render_coverage_map,
    write_jsonl,
)
from vibqa.static_audit.stage0 import build_raw_ptr_field_index, scan_unit_heuristics

HOLDOUT_TERMS = (
    "G-156",
    "G-162",
    "ArrowProjectile",
    "pShooter",
    "ExtraPackage",
    "SetPackageExtra",
    "CreateFollowforEscort",
    "NullOutActorsPackage",
    "Uuras",
)


def test_playbook_schema_and_blind_purity() -> None:
    rules_path = DEFAULT_AUDIT_ROOT / "playbook_rules.json"
    data = json.loads(rules_path.read_text(encoding="utf-8"))
    assert data["version"] == "1.4"
    assert len(data["positive_rules"]) == 12
    assert len(data["negative_filters"]) == 13
    targets = [
        DEFAULT_AUDIT_ROOT / "PLAYBOOK.md",
        rules_path,
        DEFAULT_AUDIT_ROOT / "prompts" / "stage1_helium.md",
        DEFAULT_AUDIT_ROOT / "prompts" / "stage2_neon.md",
        DEFAULT_AUDIT_ROOT / "prompts" / "stage3_carbon.md",
    ]
    for path in targets:
        low = path.read_text(encoding="utf-8").lower()
        for term in HOLDOUT_TERMS:
            assert term.lower() not in low, f"Holdout leak {term!r} found in {path.name}"


def test_filter_playbook_for_axes() -> None:
    rules_path = DEFAULT_AUDIT_ROOT / "playbook_rules.json"
    text = filter_playbook_for_axes(rules_path, ["CONCURRENCY_LOCKFREE"])
    assert "PB-007" in text
    assert "PB-008" in text
    assert "PB-006" not in text
    assert "FP-002" in text
    assert "FP-003" in text


def test_raw_ptr_field_index_flags_uncleared_only(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (src / "Foo.h").write_text(
        "class Foo {\n"
        "public:\n"
        "    Actor* pOwner;    // raw trailing comment\n"
        "    Actor* pCleared;\n"
        "};\n",
        encoding="utf-8",
    )
    (src / "Foo.cpp").write_text(
        "void Foo::SaveGame() {\n"
        "    if (pOwner != 0) { pOwner->GetFormID(); }\n"
        "    if (pCleared != 0) { pCleared->GetFormID(); }\n"
        "}\n",
        encoding="utf-8",
    )
    (src / "Sink.cpp").write_text(
        "void ProcessLists::ReferDestructorNullOut() {\n"
        "    pCleared = 0;\n"
        "}\n",
        encoding="utf-8",
    )
    fields = build_raw_ptr_field_index(
        tmp_path,
        ["src/Foo.h", "src/Foo.cpp"],
        sink_files=("src/Sink.cpp",),
    )
    by_name = {f["field"]: f for f in fields}
    assert by_name["pOwner"]["anchor_tag"] == "RAW_FORM_PTR_FIELD"
    assert by_name["pCleared"]["anchor_tag"] is None


def test_scan_unit_heuristics_and_xenon_mask(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (src / "Sample.cpp").write_text(
        "void ReadStuff(UInt32 dataLen) {\n"
        "    char name[0x104];\n"
        "    UInt16 nameLen = 0;\n"
        "    intfc->ReadRecordData(&name, nameLen);\n"
        "    while (dataLen > 0) {\n"
        "        dataLen -= sizeof(double);\n"
        "    }\n"
        "    RemoveReference(obj);\n"
        "    delete obj;\n"
        "#ifdef XENON\n"
        "    strcpy(name, bad);\n"
        "#endif\n"
        "}\n",
        encoding="utf-8",
    )
    hits = scan_unit_heuristics(tmp_path, ["src/Sample.cpp"])
    tags = {h["tag"] for h in hits}
    assert "UNCHECKED_READBUF_SIZE" in tags
    assert "UNSIGNED_REMAINING_SUB" in tags
    assert "UNLINK_BEFORE_CHILD_DTOR" in tags
    assert not any("strcpy" in h["snippet"] for h in hits)


def test_render_coverage_map(tmp_path: Path) -> None:
    units_path = tmp_path / "audit_units.jsonl"
    out_md = tmp_path / "COVERAGE_MAP.md"
    write_jsonl(
        units_path,
        [
            {
                "unit_id": "AU-0-1",
                "tier": "Tier 0",
                "title": "Lock-free maps",
                "file_count": 4,
                "total_bytes": 102400,
                "audited_commit_sha": "81c0ecd",
                "stage_reached": "UNSCANNED",
                "pr_overlap": "PARTIAL",
                "overlapping_prs": [{"repo": "gnarlyman/viblivion", "number": 42, "title": "RefMap"}],
                "leads_total": 3,
                "leads_killed_stage2": 1,
                "leads_refuted_stage3": 0,
                "s_minted": ["S-1"],
                "g_promoted": [],
            }
        ],
    )
    md = render_coverage_map(units_path, out_md)
    assert "## Totals by Tier" in md
    assert "`AU-0-1`" in md
    assert "fork#42" in md
    assert "S-1" in md
