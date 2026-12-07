"""Tests for vibqa.compare.x64_audit static hazard scanner and `vibqa audit-x64` CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from vibqa import cli
from vibqa.compare.x64_audit import scan_viblivion_source
from vibqa.config import AppConfig


def _write_cpp(root: Path, rel: str, content: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def test_scan_detects_all_four_rules_and_respects_allowlist(tmp_path: Path) -> None:
    _write_cpp(
        tmp_path,
        "Sub/Hazards.cpp",
        """\
// (UInt32)(uintptr_t)commentedPtr should be ignored
/*
 * (int)this inside block comment should be ignored
 * #pragma warning(disable: 4311)
 */
bool CompareKeys(void* a, void* b) {
    return (UInt32)(uintptr_t)a >= (UInt32)(uintptr_t)b;
}

int CastVariations(void* p, unsigned int* out, uintptr_t* d) {
    int x = (int)(uintptr_t)p;
    unsigned int y = (unsigned int)(uintptr_t)p;
    SInt32 z = (SInt32)(uintptr_t)p;
    DWORD w = (DWORD)(uintptr_t)d;
    return x + (int)y + z + (int)w;
}

struct ThisBox {
    int field;
    int GetField() { return (UInt32)this->field; }
    int TruncInt() { return (int)this; }
    unsigned int TruncUInt() { return (unsigned int)this; }
    SInt32 TruncS32() { return (SInt32)this; }
    UInt32 TruncU32() { return (UInt32)this; }
};

void SwizzleExamples(void*& pRef, TESForm* pOwner) {
    pRef = TESForm::GetFormByNumericID((UInt32)(uintptr_t)pRef);
    UInt32 fid = (UInt32)(uintptr_t)pOwner;
    AddCompileIndex(fid, nullptr);
}

void Foo::InitLoadGame() {
    m_target = (Target*)(UInt32)(uintptr_t)m_target;
}

void UpdateTimers(float dt) {
    if (1.0f < fsecondRunning) {
        UseSkill(0, 0, 0.0f);
        fsecondRunning = 0.0f;
    } else {
        fsecondRunning = fsecondRunning + appTimer.GetSeconds();
    }
    if (fsecondSneaking > 1.0f) {
        fsecondSneaking = 0.0f;
    } else {
        fsecondSneaking += dt;
    }
    fCustomTimer += appTimer.GetSeconds();
    if (fCustomTimer >= 2.0f) {
        fCustomTimer = 0.0f;
    }
}

void InitConstructorOnly() {
    fsecondRunning = 0.0f;
    fsecondSwimming = 0.0f;
}
""",
    )
    _write_cpp(
        tmp_path,
        "OBSE/prefix.h",
        """\
#pragma once
#pragma warning(disable: 4018 4312 4311 4996)
#pragma warning(disable: 4302)
#pragma warning(disable: 4996)
""",
    )
    _write_cpp(
        tmp_path,
        "RHI/VkStub.h",
        """\
struct Device {
    void SetGammaRamp(UINT, DWORD, const D3DGAMMARAMP*) override {}
    void SetGammaRampReal(UINT, DWORD, const D3DGAMMARAMP*) override { ApplyRamp(); }
};
""",
    )
    _write_cpp(
        tmp_path,
        "RHI/VkBias.cpp",
        """\
void SetDepthBias(VkFormat dsFormat) {
    float fBiasScale = dsFormat == VK_FORMAT_D16_UNORM ? 65535.0f : 16777215.0f;
    (void)fBiasScale;
}

void SetDepthBiasFixed(VkFormat dsFormat) {
    float fBiasScale = (dsFormat == VK_FORMAT_D16_UNORM || dsFormat == VK_FORMAT_D16_UNORM_S8_UINT)
        ? 65535.0f
        : (dsFormat == VK_FORMAT_D32_SFLOAT || dsFormat == VK_FORMAT_D32_SFLOAT_S8_UINT ? 1.0f : 16777215.0f);
    (void)fBiasScale;
}
""",
    )
    # Non-C++ file must be skipped
    _write_cpp(tmp_path, "notes.txt", "(UInt32)(uintptr_t)ignored\n")

    rep = scan_viblivion_source(tmp_path)
    assert rep["src_dir"] == str(tmp_path)
    assert rep["files_scanned"] == 4
    findings = rep["findings"]
    assert rep["total_findings"] == len(findings)
    assert sum(rep["by_category"].values()) == rep["total_findings"]
    assert sum(rep["by_severity"].values()) == rep["total_findings"]

    by_rule: dict[str, list[dict[str, object]]] = {}
    for item in findings:
        assert "/" in str(item["file"])
        assert "\\" not in str(item["file"])
        assert item["severity"] in {"HIGH", "MEDIUM"}
        by_rule.setdefault(str(item["rule_id"]), []).append(item)

    # PTR_TRUNC_CAST: line 7, 11..14, 21..24 -> 9 findings; swizzles/member casts/comments excluded
    ptr_lines = [int(i["line"]) for i in by_rule["PTR_TRUNC_CAST"]]
    assert ptr_lines == [7, 11, 12, 13, 14, 21, 22, 23, 24]

    # WARNING_SUPPRESSED_PTR_TRUNC: lines 2 and 3 in OBSE/prefix.h (4996 on line 4 ignored)
    warn_hits = [(i["file"], i["line"]) for i in by_rule["WARNING_SUPPRESSED_PTR_TRUNC"]]
    assert warn_hits == [("OBSE/prefix.h", 2), ("OBSE/prefix.h", 3)]

    # FPS_FLOAT_TIMER_RESET: lines 42, 47, 49 (InitConstructorOnly ignored)
    fps_lines = [int(i["line"]) for i in by_rule["FPS_FLOAT_TIMER_RESET"]]
    assert fps_lines == [42, 47, 49]

    # VULKAN_PARITY_STUB: VkStub.h:2 and VkBias.cpp:2 (SetDepthBiasFixed ignored)
    vk_hits = [(i["file"], i["line"]) for i in by_rule["VULKAN_PARITY_STUB"]]
    assert vk_hits == [("RHI/VkBias.cpp", 2), ("RHI/VkStub.h", 2)]


def test_cli_audit_x64_json_and_default_src_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo_dir = tmp_path / "viblivion"
    src_dir = repo_dir / "src"
    _write_cpp(src_dir, "OBSE/obse_prefix.h", "#pragma warning(disable: 4311 4312)\n")

    cfg = AppConfig(
        repo_root=tmp_path,
        viblivion_repo=repo_dir,
        oblivion_host_repo=tmp_path / "host",
        game_dir=tmp_path / "game",
        retail_exe=tmp_path / "Oblivion.exe",
        standins_dir=tmp_path / "standins",
        artifacts_root=tmp_path / "artifacts",
    )
    monkeypatch.setattr(cli, "load_config", lambda _p=None: cfg)

    # 1. Explicit --src-dir with --json
    rc_json = cli.main(["audit-x64", "--src-dir", str(src_dir), "--json"])
    assert rc_json == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["files_scanned"] == 1
    assert payload["total_findings"] == 1
    assert payload["findings"][0]["rule_id"] == "WARNING_SUPPRESSED_PTR_TRUNC"

    # 2. Default --src-dir -> cfg.viblivion_repo / "src" with human-readable output
    rc_text = cli.main(["audit-x64"])
    assert rc_text == 0
    out_text = capsys.readouterr().out
    assert "WARNING_SUPPRESSED_PTR_TRUNC" in out_text
    assert "OBSE/obse_prefix.h:1" in out_text

    # 3. Missing --src-dir returns exit code 1
    rc_missing = cli.main(["audit-x64", "--src-dir", str(tmp_path / "does_not_exist"), "--json"])
    assert rc_missing == 1
    err_payload = json.loads(capsys.readouterr().out)
    assert "error" in err_payload


def test_smoke_real_viblivion_src_if_present() -> None:
    from vibqa.config import DEFAULT_REPO_ROOT

    src = DEFAULT_REPO_ROOT.parent / "viblivion" / "src"
    if not src.is_dir():
        pytest.skip("viblivion source checkout not present")

    rep = scan_viblivion_source(src)
    assert rep["files_scanned"] > 500
    assert isinstance(rep["findings"], list)
    valid_severities = {"HIGH", "MEDIUM", "LOW", "INFO"}
    for f in rep["findings"]:
        assert f["severity"] in valid_severities
        assert isinstance(f["file"], str) and f["file"]
        assert int(f["line"]) >= 1
        assert isinstance(f["rule_id"], str) and f["rule_id"]


def test_preprocessor_inactive_branches_ignored(tmp_path: Path) -> None:
    _write_cpp(
        tmp_path,
        "Ported/DeadCode.cpp",
        """\
void TestGuards(void* ptr, float& fTimer) {
#ifdef XENON
    fTimer = fTimer + appTimer.GetSeconds();
    fTimer = 0.0f;
#else
    (void)fTimer;
#endif

#ifdef TES4_PTR64
    (void)ptr;
#else
    UInt32 bad32 = (UInt32)(uintptr_t)ptr;
    (void)bad32;
#endif

#if OBLIVION_VERSION < OBLIVION_1_2_0214
    UInt32 legacy = (UInt32)(uintptr_t)ptr;
    (void)legacy;
#endif
}
""",
    )
    rep = scan_viblivion_source(tmp_path)
    assert rep["total_findings"] == 0


def test_new_hidden_bug_detectors(tmp_path: Path) -> None:
    _write_cpp(
        tmp_path,
        "Oblivion/Interface/Menus/TestMenu.cpp",
        """\
void UpdateList(NiTList<Tile*>* pSiblings, Tile* pelem, NiTList<Tile*>* pOther) {
    pSiblings->Remove(pelem);
    pSiblings->AddTail(pelem);

    // Removing from a different list than AddTail must not trigger UI_LIST_ADDTAIL_REUSE.
    pOther->Remove(pelem);
    pSiblings->AddTail(pelem);

    // RemoveAll followed by AddTail does not reuse old sibling ordering.
    pOther->RemoveAll();
    pOther->AddTail(pelem);
}
""",
    )
    _write_cpp(
        tmp_path,
        "TESShared/SavePayloads.h",
        """\
struct PaddedSave {
    NiPoint3 pos;
    UInt8 count;
};

struct PtrSave {
    void* pTarget;
    UInt32 flags;
};

struct CleanSave {
    UInt32 id;
    UInt32 val;
};
""",
    )
    _write_cpp(
        tmp_path,
        "TESShared/SavePayloads.cpp",
        """\
void WritePayloads(bool ok) {
    PaddedSave dirty;
    dirty.pos.x = 1.0f;
    dirty.count = 2;
    TESForm::AddChunk(1, &dirty, sizeof(dirty));

    PaddedSave zeroed;
    memset(&zeroed, 0, sizeof(zeroed));
    zeroed.count = 1;
    TESForm::AddChunk(2, &zeroed, sizeof(zeroed));

    PtrSave rawPtr;
    rawPtr.pTarget = nullptr;
    rawPtr.flags = 0;
    TESForm::AddChunk(3, &rawPtr, sizeof(rawPtr));

    CleanSave clean;
    clean.id = 1;
    clean.val = 2;
    TESForm::AddChunk(4, &clean, sizeof(clean));
    (void)ok;
}
""",
    )
    _write_cpp(
        tmp_path,
        "RHI/Vulkan/VkDepthCheck.cpp",
        """\
void CheckStencilBad(VkFormat fmt) {
    bool bad = (fmt == VK_FORMAT_D24_UNORM_S8_UINT || fmt == VK_FORMAT_D32_SFLOAT_S8_UINT);
    (void)bad;
}

void CheckStencilFiller1() {}
void CheckStencilFiller2() {}
void CheckStencilFiller3() {}
void CheckStencilFiller4() {}
void CheckStencilFiller5() {}
void CheckStencilFiller6() {}
void CheckStencilFiller7() {}

void CheckStencilGood(VkFormat fmt) {
    bool good = (fmt == VK_FORMAT_D24_UNORM_S8_UINT
        || fmt == VK_FORMAT_D32_SFLOAT_S8_UINT
        || fmt == VK_FORMAT_D16_UNORM_S8_UINT);
    (void)good;
}
""",
    )
    _write_cpp(
        tmp_path,
        "Oblivion/AI/DeltaTrunc.cpp",
        """\
void TickLook(float afDelta, float axis, int& iOut) {
    float fStick = axis * afDelta * 60.0f;
    iOut += (SInt32)fStick;
    SInt32 r = Random((SInt32)appTimer.GetSeconds());
    _snprintf(buf, 32, "%.3f", (int)appTimer.GetSeconds());
    (void)r;
}
""",
    )
    _write_cpp(
        tmp_path,
        "Oblivion/Interface/GlyphBypass.cpp",
        """\
void LoadMenusBad(const char* pPath, UInt32 levels, UInt32 lower, UInt32 size, UInt8* image) {
    if (!_strnicmp(pPath, "\\\\menus", 6)) {}
    if (levels <= lower) {}
    UInt32 newSize = 128;
    CreateTextureFromFileInMemory(
        image, size, &tex);
    NiSourceTexture::Create(acGlyph, kPrefs, true);
    (void)newSize;
}

void Filler1() {}
void Filler2() {}
void Filler3() {}
void Filler4() {}
void Filler5() {}

void LoadMenusSafe(const char* pPath) {
    if (!_strnicmp(pPath, "\\\\menus\\\\glyphs", 13)) {}
}
""",
    )
    _write_cpp(
        tmp_path,
        "Oblivion/AI/RawPtrCast.cpp",
        """\
void HashPtrs(void* pObj, int apType, char* pOut) {
    UInt32 id1 = (SInt32)(intptr_t)pObj;
    UInt32 id2 = reinterpret_cast<UInt32>(pObj);
    UInt32 okEnum = (SInt32)apType;
    UInt32 okLen = static_cast<UInt32>(strlen(pOut));
    sprintf(pOut, "0x%08X", pObj);
    sprintf(pOut, "%s 0x%08X", pOut, id1);
    (void)id2;
    (void)okEnum;
    (void)okLen;
}
""",
    )
    _write_cpp(
        tmp_path,
        "RHI/Vulkan/ThreadUnsafe.cpp",
        """\
void WorkerTask::Run() {
    if (s_iFails++ < 20) {}
}

void SafeTask::Run() {
    std::lock_guard<std::mutex> lock(m_kMutex);
    if (s_iFails++ < 20) {}
}
""",
    )
    _write_cpp(
        tmp_path,
        "Oblivion/Interface/ControlMapOob.cpp",
        """\
void CheckMenuClose(Controls* pcontrols) {
    bool bad = pcontrols->GetMappedActionPerformed(DEVICE_MOUSE, pcontrols->cControlMap[1][0xF], TF_PRESSED);
    bool good = (pcontrols->cControlMap[0][0xF] != 0xFF
        && pcontrols->GetMappedActionPerformed(DEVICE_KEYBOARD, pcontrols->cControlMap[0][0xF], TF_PRESSED));
    bool mixed_bad = pcontrols->GetMouseButton(pcontrols->cControlMap[1][0xE], TF_PRESSED);
    (void)bad;
    (void)good;
    (void)mixed_bad;
}
""",
    )

    rep = scan_viblivion_source(tmp_path)
    by_rule: dict[str, list[tuple[str, int]]] = {}
    for item in rep["findings"]:
        by_rule.setdefault(str(item["rule_id"]), []).append((str(item["file"]), int(item["line"])))

    assert by_rule["UI_LIST_ADDTAIL_REUSE"] == [("Oblivion/Interface/Menus/TestMenu.cpp", 3)]
    assert by_rule["SAVE_STRUCT_TAIL_PADDING"] == [
        ("TESShared/SavePayloads.cpp", 5),
        ("TESShared/SavePayloads.cpp", 15),
    ]
    assert by_rule["VK_DEPTH_FORMAT_INCOMPLETE"] == [("RHI/Vulkan/VkDepthCheck.cpp", 2)]
    assert by_rule["FPS_DELTA_INT_TRUNCATION"] == [
        ("Oblivion/AI/DeltaTrunc.cpp", 3),
        ("Oblivion/AI/DeltaTrunc.cpp", 4),
    ]
    assert by_rule["UI_TEX_MIPSKIP_BYPASS"] == [
        ("Oblivion/Interface/GlyphBypass.cpp", 2),
        ("Oblivion/Interface/GlyphBypass.cpp", 3),
        ("Oblivion/Interface/GlyphBypass.cpp", 5),
        ("Oblivion/Interface/GlyphBypass.cpp", 7),
    ]
    assert by_rule["RAW_WIN32_OR_POINTER_HASH_TRUNC"] == [
        ("Oblivion/AI/RawPtrCast.cpp", 2),
        ("Oblivion/AI/RawPtrCast.cpp", 3),
        ("Oblivion/AI/RawPtrCast.cpp", 6),
    ]
    assert by_rule["UNPROTECTED_THREAD_CONTAINER"] == [("RHI/Vulkan/ThreadUnsafe.cpp", 2)]
    assert by_rule["UNBOUND_CONTROL_MAP_INDEX"] == [
        ("Oblivion/Interface/ControlMapOob.cpp", 2),
        ("Oblivion/Interface/ControlMapOob.cpp", 5),
    ]
