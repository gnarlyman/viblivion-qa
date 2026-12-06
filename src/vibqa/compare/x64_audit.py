"""Read-only C++ static hazard scanner for 64-bit, Vulkan parity, and high-FPS issues."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Any

SCAN_EXTENSIONS: frozenset[str] = frozenset({".h", ".hpp", ".c", ".cpp", ".inl"})

_PTR_TRUNC_CAST_RE = re.compile(
    r"\(\s*(?:UInt32|SInt32|int|unsigned\s+int|DWORD)\s*\)\s*\(\s*uintptr_t\s*\)"
    r"|\(\s*(?:int|unsigned\s+int|SInt32|UInt32)\s*\)\s*this(?![\w.])(?!\s*(?:->|\.|\[))"
)

# Legitimate 32-bit FormID / save-handle swizzle contexts in Oblivion/viblivion.
_SWIZZLE_CONTEXT_RE = re.compile(
    r"GetFormByNumericID"
    r"|GetMagicItemByNumericID"
    r"|GetMagicCasterByNumericID"
    r"|GetMagicTargetByNumericID"
    r"|AddCompileIndex"
    r"|allForms\.GetAt"
    r"|TESForm::InitLoadGame"
    r"|FindCombatMagicItem"
    r"|bNeedsFinishInitLoadGame"
    r"|GetContainerInitialized"
    r"|apCOFile->iObjectID"
    r"|->GetFormID\(\)"
)

_SWIZZLE_FUNC_RE = re.compile(
    r"\b\w*(?:InitLoadGame|FinishInitLoadGame|LoadGame|InitItem|LoadMagicItemChunk|LoadForm)\b"
)

_PRAGMA_WARN_SUPPRESS_RE = re.compile(
    r"#\s*pragma\s+warning\s*\([^)]*\bdisable\s*:[^)]*\b(?:4311|4312|4302)\b"
)

_KNOWN_ACCUM_TIMERS = r"(?:fsecondRunning|fsecondSneaking|fsecondSwimming)"
_FPS_ACCUM_KNOWN_RE = re.compile(
    rf"(?:this->)?({_KNOWN_ACCUM_TIMERS})\s*(?:\+=|=\s*[^;\n]*\+)"
)
_FPS_ACCUM_APPTIMER_RE = re.compile(
    r"(?:this->)?(\w+)\s*(?:\+=\s*appTimer\.GetSeconds\s*\(\s*\)"
    r"|=\s*(?:(?:this->)?\1\s*\+\s*appTimer\.GetSeconds\s*\(\s*\)"
    r"|appTimer\.GetSeconds\s*\(\s*\)\s*\+\s*(?:this->)?\1))"
)

_VK_GAMMA_STUB_RE = re.compile(
    r"\bSetGammaRamp\s*\([^)]*\)\s*(?:override\s*)?\{\s*\}"
)
_VK_BIAS_SCALE_RE = re.compile(r"\bfBiasScale\b.*\b(?:VK_FORMAT_)?D16_UNORM\b")

# Fast lossless file pre-filter: a file cannot trigger any of the 4 rules unless one of these appears.
_QUICK_FILE_RE = re.compile(
    r"uintptr_t|\)\s*this\b|4311|4312|4302|fsecond(?:Running|Sneaking|Swimming)|appTimer\.GetSeconds|SetGammaRamp|fBiasScale"
)


def _strip_comments_per_line(lines: list[str]) -> list[str]:
    """Return lines with C/C++ comments blanked out while preserving line count."""
    cleaned: list[str] = []
    in_block = False
    for line in lines:
        out: list[str] = []
        i = 0
        n = len(line)
        in_str: str | None = None
        while i < n:
            ch = line[i]
            nxt = line[i + 1] if i + 1 < n else ""
            if in_block:
                if ch == "*" and nxt == "/":
                    in_block = False
                    i += 2
                    continue
                i += 1
                continue
            if in_str is not None:
                out.append(ch)
                if ch == "\\" and i + 1 < n:
                    out.append(nxt)
                    i += 2
                    continue
                if ch == in_str:
                    in_str = None
                i += 1
                continue
            if ch in ('"', "'"):
                in_str = ch
                out.append(ch)
                i += 1
                continue
            if ch == "/" and nxt == "/":
                break
            if ch == "/" and nxt == "*":
                in_block = True
                i += 2
                continue
            out.append(ch)
            i += 1
        cleaned.append("".join(out))
    return cleaned


def _find_enclosing_headers(code_lines: list[str], line_idx: int) -> str:
    """Walk backwards collecting enclosing `{` block headers up to the outermost function."""
    depth = 0
    min_depth = 0
    headers: list[str] = []
    for j in range(line_idx, max(-1, line_idx - 200), -1):
        txt = code_lines[j]
        # Stop if we hit a previous top-level function/struct closing brace at column 0.
        if j < line_idx and txt.startswith("}"):
            break
        for ch in reversed(txt):
            if ch == "}":
                depth += 1
            elif ch == "{":
                depth -= 1
                if depth < min_depth:
                    min_depth = depth
                    start = max(0, j - 2)
                    headers.append(
                        " ".join(s.strip() for s in code_lines[start : j + 1] if s.strip())
                    )
    return "\n".join(headers)


def _is_swizzle_context(code_lines: list[str], line_idx: int) -> bool:
    """Return True if a pointer-to-32-bit cast sits inside a LoadGame/FormID-swizzle context."""
    # Collect up to 4 preceding lines and up to 5 following lines without crossing enclosing block exits.
    win_lines = [code_lines[line_idx]]

    b_depth = 0
    for k in range(line_idx - 1, max(-1, line_idx - 5), -1):
        txt = code_lines[k]
        for ch in reversed(txt):
            if ch == "}":
                b_depth += 1
            elif ch == "{":
                b_depth -= 1
        if b_depth < 0:
            break
        win_lines.append(txt)

    f_depth = 0
    for k in range(line_idx + 1, min(len(code_lines), line_idx + 6)):
        txt = code_lines[k]
        for ch in txt:
            if ch == "{":
                f_depth += 1
            elif ch == "}":
                f_depth -= 1
        if f_depth < 0:
            break
        win_lines.append(txt)

    if _SWIZZLE_CONTEXT_RE.search("\n".join(win_lines)):
        return True
    headers = _find_enclosing_headers(code_lines, line_idx)
    return bool(headers and _SWIZZLE_FUNC_RE.search(headers))


def _scan_file(path: Path, src_dir: Path) -> list[dict[str, Any]]:
    raw_text = path.read_text(encoding="utf-8", errors="replace")
    if not _QUICK_FILE_RE.search(raw_text):
        return []
    raw_lines = raw_text.splitlines()
    code_lines = _strip_comments_per_line(raw_lines)
    rel_path = path.relative_to(src_dir).as_posix()
    findings: list[dict[str, Any]] = []
    n_lines = len(code_lines)

    for idx, code in enumerate(code_lines):
        if not code.strip():
            continue
        line_no = idx + 1
        snippet = raw_lines[idx].strip()[:240]

        if _PTR_TRUNC_CAST_RE.search(code) and not _is_swizzle_context(code_lines, idx):
            findings.append(
                {
                    "file": rel_path,
                    "line": line_no,
                    "rule_id": "PTR_TRUNC_CAST",
                    "category": "64-bit / Pointer Truncation",
                    "severity": "HIGH",
                    "snippet": snippet,
                }
            )

        if _PRAGMA_WARN_SUPPRESS_RE.search(code):
            findings.append(
                {
                    "file": rel_path,
                    "line": line_no,
                    "rule_id": "WARNING_SUPPRESSED_PTR_TRUNC",
                    "category": "64-bit / Compiler Warning Suppression",
                    "severity": "MEDIUM",
                    "snippet": snippet,
                }
            )

        m_fps = _FPS_ACCUM_APPTIMER_RE.search(code) or _FPS_ACCUM_KNOWN_RE.search(code)
        if m_fps is not None:
            var_name = m_fps.group(1)
            reset_re = re.compile(rf"\b(?:this->)?{re.escape(var_name)}\s*=\s*0\.0f\b")
            win = code_lines[max(0, idx - 6) : min(n_lines, idx + 7)]
            if any(reset_re.search(w) for w in win):
                findings.append(
                    {
                        "file": rel_path,
                        "line": line_no,
                        "rule_id": "FPS_FLOAT_TIMER_RESET",
                        "category": "High-FPS / Float Timer Drift",
                        "severity": "MEDIUM",
                        "snippet": snippet,
                    }
                )

        if _VK_GAMMA_STUB_RE.search(code):
            findings.append(
                {
                    "file": rel_path,
                    "line": line_no,
                    "rule_id": "VULKAN_PARITY_STUB",
                    "category": "Rendering / Vulkan Parity",
                    "severity": "MEDIUM",
                    "snippet": snippet,
                }
            )
        elif _VK_BIAS_SCALE_RE.search(code):
            vk_win = "\n".join(code_lines[max(0, idx - 1) : min(n_lines, idx + 5)])
            if "D32_SFLOAT" not in vk_win or "D16_UNORM_S8_UINT" not in vk_win:
                findings.append(
                    {
                        "file": rel_path,
                        "line": line_no,
                        "rule_id": "VULKAN_PARITY_STUB",
                        "category": "Rendering / Vulkan Parity",
                        "severity": "MEDIUM",
                        "snippet": snippet,
                    }
                )

    return findings


def scan_viblivion_source(src_dir: Path) -> dict[str, Any]:
    """Scan viblivion C/C++ source tree for 64-bit, Vulkan parity, and high-FPS hazards."""
    root = Path(src_dir)
    if not root.is_dir():
        raise FileNotFoundError(f"Source directory not found: {root}")

    files = sorted(
        (p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in SCAN_EXTENSIONS),
        key=lambda p: p.relative_to(root).as_posix().lower(),
    )

    findings: list[dict[str, Any]] = []
    for path in files:
        findings.extend(_scan_file(path, root))

    findings.sort(key=lambda item: (str(item["file"]), int(item["line"]), str(item["rule_id"])))

    cat_counts = Counter(str(item["category"]) for item in findings)
    sev_counts = Counter(str(item["severity"]) for item in findings)

    return {
        "src_dir": str(root),
        "files_scanned": len(files),
        "total_findings": len(findings),
        "by_category": dict(sorted(cat_counts.items())),
        "by_severity": dict(sorted(sev_counts.items())),
        "findings": findings,
    }


def format_x64_audit_report(report: dict[str, Any]) -> str:
    """Format a scan_viblivion_source report as a grouped human-readable summary."""
    lines = [
        f"vibqa audit-x64: scanned {report['files_scanned']} files in {report['src_dir']}",
        f"Total findings: {report['total_findings']}",
    ]
    by_sev: dict[str, int] = report.get("by_severity", {})
    if by_sev:
        sev_str = ", ".join(f"{k}={v}" for k, v in by_sev.items())
        lines.append(f"By severity: {sev_str}")
    by_cat: dict[str, int] = report.get("by_category", {})
    if by_cat:
        lines.append("By category:")
        for cat, cnt in by_cat.items():
            lines.append(f"  - {cat}: {cnt}")

    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in report.get("findings", []):
        grouped.setdefault(str(item["rule_id"]), []).append(item)

    for rule_id in sorted(grouped):
        items = grouped[rule_id]
        cat = items[0]["category"]
        sev = items[0]["severity"]
        lines.append(f"\n[{sev}] {rule_id} ({cat}) — {len(items)} finding(s):")
        for item in items:
            lines.append(f"  {item['file']}:{item['line']}: {item['snippet']}")
    return "\n".join(lines)
