"""Read-only C++ static hazard scanner for 64-bit, Vulkan parity, and high-FPS issues."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Any

SCAN_EXTENSIONS: frozenset[str] = frozenset({".h", ".hpp", ".c", ".cpp", ".inl"})

_VENDOR_SKIP_PREFIXES: tuple[str, ...] = ("ThirdParty/", "Havok/sdk/")

_PTR_TRUNC_CAST_RE = re.compile(
    r"\(\s*(?:UInt32|SInt32|int|unsigned\s+int|DWORD)\s*\)\s*\(\s*uintptr_t\s*\)"
    r"|\(\s*(?:int|unsigned\s+int|SInt32|UInt32)\s*\)\s*this(?![\w.])(?!\s*(?:->|\.|\[))"
)

_RAW_PTR_TRUNC_RE = re.compile(
    r"\(\s*(?:UInt32|SInt32|int|unsigned\s+int|DWORD|LONG|ULONG)\s*\)\s*\(\s*"
    r"(?:intptr_t|size_t|ptrdiff_t|INT_PTR|UINT_PTR|LONG_PTR|ULONG_PTR|DWORD_PTR)\s*\)"
    r"|\breinterpret_cast\s*<\s*(?:UInt32|SInt32|int|unsigned\s+int|DWORD|LONG|ULONG)\s*>\s*\("
    r"|\(\s*(?:UInt32|SInt32|int|unsigned\s+int|DWORD)\s*\)\s*"
    r"(?:&[A-Za-z_]\w*|\(\s*void\s*\*\s*\)\s*\w+|"
    r"(?!(?:ap|pk|sp|lp|p)(?:Type|Index|Count|Flag|Flags|Mode|State|Size|Mask|Level|Enum)\b)"
    r"(?:(?:ap|pk|sp|lp)[A-Z]|p[A-Z])\w*"
    r"|h(?:Wnd|DC|Instance|Module)\b)"
    r"(?![\w.\->\[])"
)

_PRINTF_CALL_RE = re.compile(
    r"\b(?:_?s?n?printf|vsprintf|Log|Warning|Error|HarnessLog)\s*\(([^;]+)\)\s*;"
)
_FMT_SPEC_RE = re.compile(
    r"%(?!%)(?:[-+ #0]*)(?:\*|\d+)?(?:\.(?:\*|\d+))?(?:hh|h|ll|l|z|t|j|I64|I32)?([diuoxXfFeEgGaAcspn])"
)
_RAW_PTR_ARG_RE = re.compile(
    r"^(?:this\b|&\s*[A-Za-z_]\w*|(?:ap|pk|sp|lp)[A-Z]\w*|p[A-Z]\w*|\(\s*void\s*\*\s*\)\s*\w+)$"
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

_FPS_DELTA_CAST_DIRECT_RE = re.compile(
    r"(?:\(\s*(?:SInt32|int|UInt32|unsigned\s+int)\s*\)|static_cast\s*<\s*(?:SInt32|int)\s*>)\s*"
    r"(?:\([^;\n]*\b(?:afDelta|g_fDelta|appTimer\.GetSeconds)\b|\s*appTimer\.GetSeconds\s*\(\s*\))"
)
_FPS_DELTA_SCALE_VAR_RE = re.compile(
    r"^\s*(?:float\s+)?([A-Za-z_]\w*)\s*(?:\*=|=[^;\n]*\*)\s*"
    r"(?:afDelta|g_fDelta|appTimer\.GetSeconds\s*\(\s*\))"
)
_DEBUG_PRINT_RE = re.compile(r"\b(?:_?s?n?printf|DEBUGTEXT\w*|HarnessLog|Log|Warning)\s*\(")

_VK_GAMMA_STUB_RE = re.compile(
    r"\bSetGammaRamp\s*\([^)]*\)\s*(?:override\s*)?\{\s*\}"
)
_VK_BIAS_SCALE_RE = re.compile(r"\bfBiasScale\b.*\b(?:VK_FORMAT_)?D16_UNORM\b")
_VK_DEPTH_CMP_RE = re.compile(
    r"(?:==\s*|\bcase\s+)VK_FORMAT_D24_UNORM_S8_UINT\b"
)

_UI_REMOVE_RE = re.compile(r"([\w.\->()\[\]]+?)\s*(->|\.)Remove\s*\(")
_UI_MENU_CHECK_RE = re.compile(r'"\\\\?menus(?:\\\\|/)?"', re.IGNORECASE)
_UI_GLYPH_CREATE_RE = re.compile(
    r"NiSourceTexture::Create\s*\(\s*(?:\w*Glyph\w*|acGlyph)\s*,[^;\n]*,\s*true\s*\)",
    re.IGNORECASE,
)
_DDS_LEVELS_BUG_RE = re.compile(r"\bif\s*\(\s*levels\s*<=\s*lower\b")
_DDS_STALE_SIZE_RE = re.compile(
    r"CreateTextureFromFileInMemory\s*\([^;]*,\s*size\s*,"
)

_SAVE_CALL_RE = re.compile(r"\b(?:AddChunk|SaveGameData|SaveData|SaveBuffer)\s*\(([^;]+)\)")

_THREAD_ENTRY_RE = re.compile(
    r"\b(?:ThreadProcedure|ThreadProc|BSThreadProc|::Run|WorkerMain|OptimizerThread"
    r"|PrewarmMain|ResolveFF|CompileModule|SamplerThread|PlaySequenceThread)\s*\("
)
_THREAD_LOCK_RE = re.compile(
    r"\b(?:Lock|Enter|EnterCriticalSection|TryEnterCriticalSection|lock_guard|"
    r"unique_lock|scoped_lock|std::atomic|Interlocked\w+)\b|\.lock\s*\("
)
_THREAD_MUTATION_RE = re.compile(
    r"\b(allForms\w*|QueuedCellMap\w*|m_kProf|s_\w+|g_\w+)\s*(?:\.|->)\s*"
    r"(?:SetAt|RemoveAt|RemoveAll|AddHead|AddTail|Append|Remove|push_back|emplace\w*|erase|insert|clear)\s*\("
    r"|\b(s_i\w+|g_\w+)\s*(?:\+\+|--|\+=|-=)"
)

_UNBOUND_CTRL_RE = re.compile(
    r"\b(?:GetMappedActionPerformed|GetMouseButton|GetKeyboardButton)\s*\([^;\n]*?"
    r"(cControlMap\s*\[[^\]]+\]\s*\[[^\]]+\])"
)

# Fast lossless file pre-filter: a file cannot trigger any rule unless one of these appears.
_QUICK_FILE_RE = re.compile(
    r"uintptr_t|intptr_t|size_t|ptrdiff_t|INT_PTR|UINT_PTR|LONG_PTR|ULONG_PTR|DWORD_PTR"
    r"|reinterpret_cast|\)\s*this\b|\)\s*(?:&|\(\s*void|ap[A-Z]|pk[A-Z]|sp[A-Z]|lp[A-Z]|p[A-Z]|h(?:Wnd|DC))"
    r"|4311|4312|4302|fsecond(?:Running|Sneaking|Swimming)|appTimer\.GetSeconds|afDelta|g_fDelta"
    r"|SetGammaRamp|fBiasScale|VK_FORMAT_D24_UNORM_S8_UINT"
    r"|AddTail|AddChunk|SaveGameData|SaveData|SaveBuffer"
    r"|levels\s*<=|CreateTextureFromFileInMemory|NiSourceTexture::Create"
    r"|ThreadProc|ThreadProcedure|BSThreadProc|::Run|WorkerMain|OptimizerThread|PrewarmMain|ResolveFF|CompileModule|SamplerThread|PlaySequenceThread"
    r"|%[0-9.]*[xX]|menus|cControlMap"
    ,
    re.IGNORECASE,
)

_TYPE_SIZE_ALIGN: dict[str, tuple[int, int]] = {
    "char": (1, 1),
    "signed char": (1, 1),
    "unsigned char": (1, 1),
    "SInt8": (1, 1),
    "UInt8": (1, 1),
    "bool": (1, 1),
    "BYTE": (1, 1),
    "short": (2, 2),
    "unsigned short": (2, 2),
    "SInt16": (2, 2),
    "UInt16": (2, 2),
    "WORD": (2, 2),
    "int": (4, 4),
    "unsigned int": (4, 4),
    "long": (4, 4),
    "unsigned long": (4, 4),
    "SInt32": (4, 4),
    "UInt32": (4, 4),
    "DWORD": (4, 4),
    "float": (4, 4),
    "FORM_ID": (4, 4),
    "CHUNK_ID": (4, 4),
    "NiPoint2": (8, 4),
    "NiPoint3": (12, 4),
    "NiColor": (12, 4),
    "NiColorA": (16, 4),
    "SInt64": (8, 8),
    "UInt64": (8, 8),
    "double": (8, 8),
    "int64_t": (8, 8),
    "uint64_t": (8, 8),
}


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


def _compute_inactive_mask(code_lines: list[str]) -> list[bool]:
    """Identify lines inside dead non-PC64 preprocessor arms (XENON, pre-1.2.0416, #else of TES4_PTR64)."""
    # Stack entries: (known_polarity, in_inactive_arm, any_branch_taken)
    stack: list[tuple[bool, bool, bool]] = []
    inactive: list[bool] = []

    def eval_cond(cond: str) -> bool | None:
        c = cond.strip()
        if c == "0":
            return False
        if re.search(r"\bXENON\b", c):
            return True if "!defined" in c else False
        if re.match(r"^(?:defined\s*\(\s*TES4_PTR64\s*\)|TES4_PTR64)$", c):
            return True
        if re.match(r"^!\s*defined\s*\(\s*TES4_PTR64\s*\)$", c):
            return False
        if re.search(r"OBLIVION_VERSION\s*<\s*OBLIVION_(?:1_0|1_1|1_2_0214|1_2_0416)", c):
            return False
        if re.search(r"OBLIVION_VERSION\s*>=\s*OBLIVION_(?:1_1|1_2_0214|1_2_0416)", c):
            return True
        return None

    for line in code_lines:
        s = line.strip()
        parent_inactive = any(item[1] for item in stack)
        if s.startswith("#"):
            inactive.append(parent_inactive)
            m_ifdef = re.match(r"^#\s*ifdef\s+(\w+)", s)
            m_ifndef = re.match(r"^#\s*ifndef\s+(\w+)", s)
            m_if = re.match(r"^#\s*if\b\s*(.+)", s)
            m_elif = re.match(r"^#\s*elif\b\s*(.+)", s)
            if m_ifdef:
                val = eval_cond(m_ifdef.group(1))
                stack.append((val is not None, val is False, val is True))
            elif m_ifndef:
                val = eval_cond(f"!defined({m_ifndef.group(1)})")
                stack.append((val is not None, val is False, val is True))
            elif m_if:
                val = eval_cond(m_if.group(1))
                stack.append((val is not None, val is False, val is True))
            elif m_elif and stack:
                known, _, taken = stack[-1]
                val = eval_cond(m_elif.group(1))
                if taken:
                    stack[-1] = (True, True, True)
                elif known and val is not None:
                    stack[-1] = (True, not val, val)
                else:
                    stack[-1] = (False, False, False)
            elif re.match(r"^#\s*else\b", s) and stack:
                known, _, taken = stack[-1]
                if known:
                    stack[-1] = (True, taken, True)
                else:
                    stack[-1] = (False, False, False)
            elif re.match(r"^#\s*endif\b", s) and stack:
                stack.pop()
        else:
            inactive.append(parent_inactive)
    return inactive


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


def _find_enclosing_func_range(code_lines: list[str], line_idx: int) -> tuple[int, int]:
    """Return (start_line_idx, end_line_idx) of the enclosing function/block, bounded reasonably."""
    start = max(0, line_idx - 120)
    for j in range(line_idx, max(-1, line_idx - 250), -1):
        if j < line_idx and code_lines[j].startswith("}"):
            start = j + 1
            break
    end = min(len(code_lines), line_idx + 120)
    for j in range(line_idx, min(len(code_lines), line_idx + 250)):
        if j > line_idx and code_lines[j].startswith("}"):
            end = j + 1
            break
    return start, end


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


def _collect_pod_structs_and_fields(
    files: list[Path],
    src_dir: Path,
) -> dict[str, Any]:
    """Collect POD struct layouts, enums, and owner::member -> struct type mappings."""
    enums: dict[str, tuple[int, int]] = {}
    structs: dict[str, dict[str, Any]] = {}
    short_structs: dict[str, list[dict[str, Any]]] = {}
    member_types: dict[tuple[str, str], str] = {}
    zeroed_inits: set[str] = set()

    enum_re = re.compile(r"^\s*enum\s+(?:class\s+)?([A-Za-z_]\w*)(?:\s*:\s*([A-Za-z_][\w\s]*))?")
    cls_hdr_re = re.compile(r"^\s*(struct|class)\s+([A-Za-z_]\w*)\b(.*)$")
    field_re = re.compile(
        r"^(?:const\s+|volatile\s+|mutable\s+|enum\s+)?(.+?)\s+(\*?\s*[A-Za-z_]\w*)"
        r"(?:\s*\[\s*(0x[0-9A-Fa-f]+|\d+)\s*\])?\s*;$"
    )
    init_hdr_re = re.compile(
        r"\b([A-Za-z_]\w*)::(?:\1|Initialize\w*)\s*\([^)]*\)"
    )

    def find_class_open_line(lines: list[str], inact: list[bool], start: int) -> int:
        for k in range(start, min(len(lines), start + 6)):
            if inact[k]:
                continue
            lk = lines[k]
            if ";" in lk and "{" not in lk:
                return -1
            if "{" in lk:
                # ignore forward decl / single-line empty `{}` only if `;` after `}`? still parse body.
                return k
        return -1

    # First quick scan for enum types and initializers that explicitly zero padding.
    parsed_files: list[tuple[str, list[str], list[bool]]] = []
    for path in files:
        rel = path.relative_to(src_dir).as_posix()
        if rel.startswith(_VENDOR_SKIP_PREFIXES):
            continue
        raw_text = path.read_text(encoding="utf-8", errors="replace")
        if not any(k in raw_text for k in ("struct ", "class ", "enum ", "Initialize")):
            continue
        code_lines = _strip_comments_per_line(raw_text.splitlines())
        inact = _compute_inactive_mask(code_lines)
        parsed_files.append((rel, code_lines, inact))

        scope_stack: list[tuple[str, int]] = []
        depth = 0
        for idx, line in enumerate(code_lines):
            if inact[idx]:
                continue
            s = line.strip()
            em = enum_re.match(s)
            if em and ";" not in s.split("{")[0]:
                ename = em.group(1)
                under = (em.group(2) or "").strip()
                sz_al = _TYPE_SIZE_ALIGN.get(under, (4, 4))
                qual = "::".join([x[0] for x in scope_stack] + [ename])
                enums[qual] = sz_al
                enums.setdefault(ename, sz_al)
            cm = cls_hdr_re.match(s)
            if cm and ";" not in s:
                open_ln = find_class_open_line(code_lines, inact, idx)
                if open_ln != -1:
                    scope_stack.append((cm.group(2), depth))
            im = init_hdr_re.search(s)
            if im and ";" not in s and idx + 1 < len(code_lines):
                body_end = min(len(code_lines), idx + 60)
                body_txt = "\n".join(code_lines[idx:body_end])
                if re.search(r"\b(?:memset|ZeroMemory)\s*\([^;]*,\s*0\s*,", body_txt):
                    zeroed_inits.add(im.group(1))
                elif "iPadding" in body_txt and re.search(r"\biPadding\w*\s*=\s*0\s*;", body_txt):
                    zeroed_inits.add(im.group(1))
            depth += line.count("{") - line.count("}")
            while scope_stack and (idx == 0 or depth <= scope_stack[-1][1]):
                # Keep newly pushed Allman-style header until its `{` line is processed.
                if cm and ";" not in s and scope_stack[-1][0] == cm.group(2) and "{" not in line:
                    break
                scope_stack.pop()

    # Second pass: parse structs/classes (including inline anonymous unions) and member types.
    def resolve_type(ftype: str, owner_qual: str) -> tuple[int, int, bool]:
        if "*" in ftype:
            return (8, 8, True)
        if ftype in _TYPE_SIZE_ALIGN:
            sz, al = _TYPE_SIZE_ALIGN[ftype]
            return (sz, al, False)
        if ftype in enums:
            sz, al = enums[ftype]
            return (sz, al, False)
        if "::" in ftype:
            tail = ftype.split("::")[-1]
            if tail in enums:
                sz, al = enums[tail]
                return (sz, al, False)
        cand = f"{owner_qual}::{ftype}" if owner_qual else ftype
        for key in (cand, ftype):
            if key in structs:
                st = structs[key]
                return (int(st["size"]), int(st["align"]), bool(st["ptr"]))
        return (0, 0, False)

    def parse_union_block(
        code_lines: list[str],
        inact: list[bool],
        u_start: int,
        owner_qual: str,
    ) -> tuple[int, int, int, bool]:
        """Parse an inline `union { ... };` starting near u_start, returning (end_ln, size, align, ptr)."""
        cur_d = 0
        u_open = -1
        max_sz = 0
        max_al = 1
        u_ptr = False
        j = u_start
        while j < len(code_lines):
            if not inact[j]:
                lj = code_lines[j]
                if "{" in lj and u_open == -1:
                    u_open = j
                cur_d += lj.count("{") - lj.count("}")
                if u_open != -1 and cur_d == 1 and j > u_open:
                    s_u = lj.strip()
                    if ":" not in s_u or "::" in s_u:
                        fm = field_re.match(s_u)
                        if fm:
                            ft = fm.group(1).strip()
                            fn_raw = fm.group(2).strip()
                            if fn_raw.startswith("*"):
                                ft += "*"
                            sz, al, is_ptr = resolve_type(ft, owner_qual)
                            if sz > max_sz:
                                max_sz = sz
                            if al > max_al:
                                max_al = al
                            if is_ptr:
                                u_ptr = True
                if u_open != -1 and cur_d <= 0:
                    return j, max_sz, max_al, u_ptr
            j += 1
        return u_start, 0, 1, False

    for _pass in range(2):
        for _rel, code_lines, inact in parsed_files:
            i = 0
            n = len(code_lines)
            scope_stack: list[tuple[str, int]] = []
            pending_push: tuple[str, int, int] | None = None
            depth = 0
            while i < n:
                if inact[i]:
                    i += 1
                    continue
                line = code_lines[i]
                if pending_push and i == pending_push[2]:
                    scope_stack.append((pending_push[0], pending_push[1]))
                    pending_push = None

                cm = cls_hdr_re.match(line.strip())
                if cm and ";" not in line:
                    sname = cm.group(2)
                    open_ln = find_class_open_line(code_lines, inact, i)
                    if open_ln != -1:
                        owner_prefix = "::".join(x[0] for x in scope_stack)
                        qual = f"{owner_prefix}::{sname}" if owner_prefix else sname
                        target_d = depth + 1
                        cur_d = depth
                        j = open_ln
                        # Track tuple: (kind, type_or_union_sz, align_or_name, arr_or_ptr)
                        items: list[tuple[Any, ...]] = []
                        has_virtual = False
                        has_bitfield = False
                        while j < n:
                            if not inact[j]:
                                lj = code_lines[j]
                                s = lj.strip()
                                if cur_d == target_d and re.match(r"^union\b", s):
                                    u_end, u_sz, u_al, u_ptr = parse_union_block(code_lines, inact, j, qual)
                                    if u_sz > 0:
                                        items.append(("UNION", u_sz, u_al, u_ptr))
                                        j = u_end + 1
                                        continue
                                if "virtual " in lj and cur_d == target_d:
                                    has_virtual = True
                                cur_d += lj.count("{") - lj.count("}")
                                if cur_d == target_d and j > open_ln:
                                    if (
                                        s
                                        and not s.startswith("#")
                                        and s not in ("public:", "protected:", "private:")
                                        and "(" not in s
                                        and s.endswith(";")
                                        and not s.startswith(("typedef ", "friend ", "using "))
                                    ):
                                        if ":" in s and "::" not in s:
                                            has_bitfield = True
                                        else:
                                            fm = field_re.match(s)
                                            if fm:
                                                ftype = fm.group(1).strip()
                                                fname_raw = fm.group(2).strip()
                                                if fname_raw.startswith("*"):
                                                    ftype = ftype + "*"
                                                    fname = fname_raw.lstrip("*").strip()
                                                else:
                                                    fname = fname_raw
                                                member_types[(qual, fname)] = ftype
                                                member_types[(sname, fname)] = ftype
                                                items.append(("FIELD", ftype, fname, fm.group(3)))
                                if cur_d <= depth:
                                    break
                            j += 1

                        if not has_virtual and not has_bitfield and items and len(items) <= 100:
                            off = 0
                            max_al = 1
                            has_ptr = False
                            has_pad_name = False
                            gap = False
                            known = True
                            for it in items:
                                if it[0] == "UNION":
                                    _, sz, al, is_ptr = it
                                    fname = ""
                                    arr = None
                                else:
                                    _, ftype, fname, arr = it
                                    sz, al, is_ptr = resolve_type(ftype, qual)
                                if sz == 0:
                                    known = False
                                    break
                                if is_ptr:
                                    has_ptr = True
                                if fname and re.match(r"^(?:pad|iPadding)\w*", fname, re.IGNORECASE):
                                    has_pad_name = True
                                cnt = (
                                    int(arr, 16)
                                    if (arr and arr.startswith("0x"))
                                    else (int(arr) if arr else 1)
                                )
                                rem = off % al
                                if rem != 0:
                                    gap = True
                                    off += al - rem
                                off += sz * cnt
                                if al > max_al:
                                    max_al = al
                            if known and off > 0 and max_al > 0:
                                tail = (max_al - (off % max_al)) % max_al
                                info = {
                                    "name": qual,
                                    "short": sname,
                                    "size": off + tail,
                                    "align": max_al,
                                    "tail": tail,
                                    "gap": gap,
                                    "pad_name": has_pad_name,
                                    "ptr": has_ptr,
                                    "zeroed_init": (
                                        sname in zeroed_inits or qual in zeroed_inits
                                    ),
                                }
                                structs[qual] = info
                                short_structs.setdefault(sname, [])
                                if all(x["name"] != qual for x in short_structs[sname]):
                                    short_structs[sname].append(info)
                        if open_ln == i:
                            scope_stack.append((sname, depth))
                        else:
                            pending_push = (sname, depth, open_ln)
                depth += line.count("{") - line.count("}")
                while scope_stack and depth <= scope_stack[-1][1]:
                    scope_stack.pop()
                i += 1

    return {
        "structs": structs,
        "short_structs": short_structs,
        "member_types": member_types,
        "zeroed_inits": zeroed_inits,
    }


def _split_top_level_args(text: str) -> list[str]:
    args: list[str] = []
    cur: list[str] = []
    depth = 0
    in_str: str | None = None
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if in_str is not None:
            cur.append(ch)
            if ch == "\\" and i + 1 < n:
                cur.append(text[i + 1])
                i += 2
                continue
            if ch == in_str:
                in_str = None
        elif ch in ('"', "'"):
            in_str = ch
            cur.append(ch)
        elif ch in ("(", "[", "{"):
            depth += 1
            cur.append(ch)
        elif ch in (")", "]", "}"):
            if depth > 0:
                depth -= 1
            cur.append(ch)
        elif ch == "," and depth == 0:
            args.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
        i += 1
    if cur:
        args.append("".join(cur).strip())
    return args


def _resolve_struct_for_save_call(
    code_lines: list[str],
    idx: int,
    args_str: str,
    registry: dict[str, Any] | None,
) -> tuple[dict[str, Any], str | None] | None:
    if not registry:
        return None
    structs: dict[str, dict[str, Any]] = registry["structs"]
    short_structs: dict[str, list[dict[str, Any]]] = registry["short_structs"]
    member_types: dict[tuple[str, str], str] = registry["member_types"]

    arg_parts = _split_top_level_args(args_str)
    buf_expr = arg_parts[1] if ("AddChunk" in code_lines[idx] and len(arg_parts) >= 2) else arg_parts[0]
    m_buf = re.match(
        r"^(?:\(\s*void\s*\*\s*\)\s*)?&\s*(?:[A-Za-z_]\w*\s*->\s*)?([A-Za-z_]\w*)(?:\.([A-Za-z_]\w*))?$"
        r"|^(?:\(\s*void\s*\*\s*\)\s*)?(?:[A-Za-z_]\w*\s*->\s*)?([A-Za-z_]\w*)$",
        buf_expr.strip(),
    )
    var_name = (m_buf.group(1) or m_buf.group(3)) if m_buf else None
    ptr_owner_m = re.match(
        r"^(?:\(\s*void\s*\*\s*\)\s*)?&\s*([A-Za-z_]\w*)\s*->\s*([A-Za-z_]\w*)$",
        buf_expr.strip(),
    )
    ptr_owner = ptr_owner_m.group(1) if ptr_owner_m else ""

    # First check explicit sizeof(Type) in the call.
    sz_m = re.search(r"\bsizeof\s*\(\s*([A-Za-z_]\w*(?:::[A-Za-z_]\w*)?)\s*\)", args_str)
    func_start, _ = _find_enclosing_func_range(code_lines, idx)
    func_prefix = "\n".join(code_lines[func_start : idx + 1])

    # Determine enclosing class name from `Class::Method(...)`.
    headers = _find_enclosing_headers(code_lines, idx)
    cls_m = re.search(r"\b([A-Za-z_]\w*)::[A-Za-z_~]\w*\s*\(", headers)
    enclosing_cls = cls_m.group(1) if cls_m else ""

    def lookup_type(tname: str) -> dict[str, Any] | None:
        if tname in structs:
            return structs[tname]
        if enclosing_cls and f"{enclosing_cls}::{tname}" in structs:
            return structs[f"{enclosing_cls}::{tname}"]
        cands = short_structs.get(tname.split("::")[-1], [])
        return cands[0] if len(cands) == 1 else None

    # 1. Check ptr_owner->field (e.g. &pAlchemy->data) in enclosing function.
    if ptr_owner:
        owner_dm = re.search(
            rf"\b([A-Za-z_]\w*)\s*\*\s*{re.escape(ptr_owner)}\b",
            func_prefix,
        )
        if owner_dm and var_name:
            ftype = member_types.get((owner_dm.group(1), var_name))
            if ftype:
                st = lookup_type(ftype.strip())
                if st is not None:
                    return (st, var_name)

    # 2. Check enclosing class member `(enclosing_cls, var_name)` BEFORE short `sizeof(var_name)` collisions.
    if var_name and enclosing_cls:
        ftype = member_types.get((enclosing_cls, var_name))
        if ftype:
            st = lookup_type(ftype.strip())
            if st is not None:
                return (st, var_name)

    # 3. Look up local variable declaration `Type var;` or `Type* var` in enclosing function.
    if var_name:
        decl_m = re.search(
            rf"\b([A-Za-z_]\w*(?:::[A-Za-z_]\w*)?)\s*(?:\*\s*)?{re.escape(var_name)}\b",
            func_prefix,
        )
        if decl_m:
            st = lookup_type(decl_m.group(1))
            if st is not None:
                return (st, var_name)

    # 4. Fall back to explicit sizeof(Type) when Type is a known struct (e.g. sizeof(ScriptEffectSaveData)).
    if sz_m:
        sz_tok = sz_m.group(1)
        st = lookup_type(sz_tok)
        if st is not None:
            return (st, var_name)
        if enclosing_cls:
            ftype = member_types.get((enclosing_cls, sz_tok))
            if ftype:
                st = lookup_type(ftype.strip())
                return (st, var_name) if st is not None else None

    return None


def _add_finding(
    findings: list[dict[str, Any]],
    rel_path: str,
    line_no: int,
    rule_id: str,
    category: str,
    severity: str,
    snippet: str,
) -> None:
    findings.append(
        {
            "file": rel_path,
            "line": line_no,
            "rule_id": rule_id,
            "category": category,
            "severity": severity,
            "snippet": snippet,
        }
    )


def _scan_file(
    path: Path,
    src_dir: Path,
    struct_registry: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    raw_text = path.read_text(encoding="utf-8", errors="replace")
    if not _QUICK_FILE_RE.search(raw_text):
        return []
    raw_lines = raw_text.splitlines()
    code_lines = _strip_comments_per_line(raw_lines)
    inact = _compute_inactive_mask(code_lines)
    rel_path = path.relative_to(src_dir).as_posix()
    is_vendor = rel_path.startswith(_VENDOR_SKIP_PREFIXES)
    findings: list[dict[str, Any]] = []
    n_lines = len(code_lines)
    zeroed_inits: set[str] = struct_registry["zeroed_inits"] if struct_registry else set()

    for idx, code in enumerate(code_lines):
        if inact[idx] or not code.strip():
            continue
        line_no = idx + 1
        snippet = raw_lines[idx].strip()[:240]

        # 1. Legacy PTR_TRUNC_CAST (kept exact for baseline/tests)
        ptr_trunc_hit = False
        if _PTR_TRUNC_CAST_RE.search(code) and not _is_swizzle_context(code_lines, idx):
            ptr_trunc_hit = True
            _add_finding(
                findings,
                rel_path,
                line_no,
                "PTR_TRUNC_CAST",
                "64-bit / Pointer Truncation",
                "HIGH",
                snippet,
            )

        # 2. WARNING_SUPPRESSED_PTR_TRUNC
        if _PRAGMA_WARN_SUPPRESS_RE.search(code):
            _add_finding(
                findings,
                rel_path,
                line_no,
                "WARNING_SUPPRESSED_PTR_TRUNC",
                "64-bit / Compiler Warning Suppression",
                "MEDIUM",
                snippet,
            )

        # 3. FPS_FLOAT_TIMER_RESET
        m_fps = _FPS_ACCUM_APPTIMER_RE.search(code) or _FPS_ACCUM_KNOWN_RE.search(code)
        if m_fps is not None:
            var_name = m_fps.group(1)
            reset_re = re.compile(rf"\b(?:this->)?{re.escape(var_name)}\s*=\s*0\.0f\b")
            win = [
                code_lines[k]
                for k in range(max(0, idx - 6), min(n_lines, idx + 7))
                if not inact[k]
            ]
            if any(reset_re.search(w) for w in win):
                _add_finding(
                    findings,
                    rel_path,
                    line_no,
                    "FPS_FLOAT_TIMER_RESET",
                    "High-FPS / Float Timer Drift",
                    "MEDIUM",
                    snippet,
                )

        # 4. VULKAN_PARITY_STUB
        if _VK_GAMMA_STUB_RE.search(code):
            _add_finding(
                findings,
                rel_path,
                line_no,
                "VULKAN_PARITY_STUB",
                "Rendering / Vulkan Parity",
                "MEDIUM",
                snippet,
            )
        elif _VK_BIAS_SCALE_RE.search(code):
            vk_win = "\n".join(code_lines[max(0, idx - 1) : min(n_lines, idx + 5)])
            if "D32_SFLOAT" not in vk_win or "D16_UNORM_S8_UINT" not in vk_win:
                _add_finding(
                    findings,
                    rel_path,
                    line_no,
                    "VULKAN_PARITY_STUB",
                    "Rendering / Vulkan Parity",
                    "MEDIUM",
                    snippet,
                )

        if is_vendor:
            continue

        # 5. RAW_WIN32_OR_POINTER_HASH_TRUNC
        if not ptr_trunc_hit and _RAW_PTR_TRUNC_RE.search(code) and not _is_swizzle_context(code_lines, idx):
            _add_finding(
                findings,
                rel_path,
                line_no,
                "RAW_WIN32_OR_POINTER_HASH_TRUNC",
                "64-bit / Pointer Truncation",
                "HIGH",
                snippet,
            )
        else:
            m_pf = _PRINTF_CALL_RE.search(code)
            if m_pf:
                sm = re.search(r'"((?:\\.|[^"\\])*)"\s*,(.*)$', m_pf.group(1))
                if sm:
                    specs = _FMT_SPEC_RE.findall(sm.group(1))
                    if any(s in ("x", "X") for s in specs):
                        pargs = _split_top_level_args(sm.group(2))
                        for s_idx, sp in enumerate(specs):
                            if sp in ("x", "X") and s_idx < len(pargs):
                                arg = pargs[s_idx]
                                if _RAW_PTR_ARG_RE.match(arg) and "FormID" not in arg:
                                    _add_finding(
                                        findings,
                                        rel_path,
                                        line_no,
                                        "RAW_WIN32_OR_POINTER_HASH_TRUNC",
                                        "64-bit / Pointer Truncation",
                                        "HIGH",
                                        snippet,
                                    )
                                    break

        # 6. UI_LIST_ADDTAIL_REUSE
        m_rm = _UI_REMOVE_RE.search(code)
        if m_rm and (
            "Menu" in rel_path
            or "Interface" in rel_path
            or "xChildren" in code
            or "pChildren" in code
            or "Siblings" in code
        ):
            recv = m_rm.group(1).strip()
            add_re = re.compile(rf"{re.escape(recv)}\s*(?:->|\.)AddTail\s*\(")
            rm_all_re = re.compile(rf"{re.escape(recv)}\s*(?:->|\.)RemoveAll\s*\(")
            b_depth = 0
            for j in range(idx + 1, min(n_lines, idx + 15)):
                if inact[j]:
                    continue
                lj = code_lines[j]
                if rm_all_re.search(lj):
                    break
                if add_re.search(lj):
                    _add_finding(
                        findings,
                        rel_path,
                        j + 1,
                        "UI_LIST_ADDTAIL_REUSE",
                        "UI / Menu List Ordering",
                        "HIGH",
                        raw_lines[j].strip()[:240],
                    )
                    break
                b_depth += lj.count("{") - lj.count("}")
                if b_depth < 0:
                    break

        # 7. SAVE_STRUCT_TAIL_PADDING
        m_sv = _SAVE_CALL_RE.search(code)
        if m_sv and ("sizeof" in code or "&" in code):
            resolved = _resolve_struct_for_save_call(code_lines, idx, m_sv.group(1), struct_registry)
            if resolved is not None:
                st_info, buf_var = resolved
                f_start, _ = _find_enclosing_func_range(code_lines, idx)
                func_prefix = "\n".join(code_lines[f_start : idx + 1])
                if buf_var:
                    has_local_zero = bool(
                        re.search(
                            rf"\b(?:memset|ZeroMemory)\s*\(\s*&?\s*(?:this\s*->\s*)?{re.escape(buf_var)}\b"
                            rf"|\b{re.escape(buf_var)}\s*=\s*\{{",
                            func_prefix,
                        )
                    )
                else:
                    has_local_zero = bool(
                        re.search(r"\b(?:memset|ZeroMemory)\s*\([^;]*,\s*0\s*,", func_prefix)
                    )
                enc_headers = _find_enclosing_headers(code_lines, idx)
                is_owner_zeroed = st_info["zeroed_init"] or any(
                    cls in zeroed_inits for cls in re.findall(r"\b([A-Za-z_]\w*)::", enc_headers)
                )
                # Flag raw pointer structs or unzeroed structs with padding/gaps.
                has_pad = bool(st_info["tail"] > 0 or st_info["gap"] or st_info["pad_name"])
                if st_info["ptr"] or (has_pad and not has_local_zero and not is_owner_zeroed):
                    _add_finding(
                        findings,
                        rel_path,
                        line_no,
                        "SAVE_STRUCT_TAIL_PADDING",
                        "Save / Serialization Padding & x64 Layout",
                        "HIGH",
                        snippet,
                    )

        # 8. VK_DEPTH_FORMAT_INCOMPLETE
        if "RHI/Vulkan/" in rel_path and "VkFormats" not in rel_path and _VK_DEPTH_CMP_RE.search(code):
            vk_win = "\n".join(code_lines[max(0, idx - 2) : min(n_lines, idx + 10)])
            if "D32_SFLOAT_S8_UINT" not in vk_win or "D16_UNORM_S8_UINT" not in vk_win:
                _add_finding(
                    findings,
                    rel_path,
                    line_no,
                    "VK_DEPTH_FORMAT_INCOMPLETE",
                    "Rendering / Vulkan Parity",
                    "MEDIUM",
                    snippet,
                )

        # 9. FPS_DELTA_INT_TRUNCATION
        if _FPS_DELTA_CAST_DIRECT_RE.search(code):
            stmt_ctx = "\n".join(code_lines[max(0, idx - 2) : idx + 1])
            if not _DEBUG_PRINT_RE.search(stmt_ctx):
                _add_finding(
                    findings,
                    rel_path,
                    line_no,
                    "FPS_DELTA_INT_TRUNCATION",
                    "High-FPS / Float Delta Truncation",
                    "MEDIUM",
                    snippet,
                )
        m_dscale = _FPS_DELTA_SCALE_VAR_RE.match(code)
        if m_dscale:
            dvar = m_dscale.group(1)
            cast_var_re = re.compile(
                rf"(?:\(\s*(?:SInt32|int|UInt32|unsigned\s+int)\s*\)|static_cast\s*<\s*(?:SInt32|int)\s*>)\s*{re.escape(dvar)}\b"
            )
            for j in range(idx + 1, min(n_lines, idx + 20)):
                if inact[j]:
                    continue
                if cast_var_re.search(code_lines[j]):
                    _add_finding(
                        findings,
                        rel_path,
                        j + 1,
                        "FPS_DELTA_INT_TRUNCATION",
                        "High-FPS / Float Delta Truncation",
                        "MEDIUM",
                        raw_lines[j].strip()[:240],
                    )
                    break

        # 10. UI_TEX_MIPSKIP_BYPASS
        if _UI_MENU_CHECK_RE.search(code):
            ctx_mip = "\n".join(code_lines[max(0, idx - 2) : min(n_lines, idx + 6)]).lower()
            if "glyphs" not in ctx_mip:
                _add_finding(
                    findings,
                    rel_path,
                    line_no,
                    "UI_TEX_MIPSKIP_BYPASS",
                    "Rendering / Texture & UI Mip-Skip",
                    "HIGH",
                    snippet,
                )
        elif _DDS_LEVELS_BUG_RE.search(code) or _UI_GLYPH_CREATE_RE.search(code):
            _add_finding(
                findings,
                rel_path,
                line_no,
                "UI_TEX_MIPSKIP_BYPASS",
                "Rendering / Texture & UI Mip-Skip",
                "HIGH",
                snippet,
            )
        elif _DDS_STALE_SIZE_RE.search(
            " ".join(code_lines[idx : min(n_lines, idx + 2)])
        ):
            prev_win = "\n".join(code_lines[max(0, idx - 40) : idx])
            if "newSize" in prev_win:
                _add_finding(
                    findings,
                    rel_path,
                    line_no,
                    "UI_TEX_MIPSKIP_BYPASS",
                    "Rendering / Texture & UI Mip-Skip",
                    "HIGH",
                    snippet,
                )

        # 11. UNPROTECTED_THREAD_CONTAINER
        if _THREAD_ENTRY_RE.search(code) and not code.lstrip().startswith(
            ("if ", "while ", "for ", "return ")
        ):
            depth = 0
            open_ln = -1
            close_ln = -1
            for k in range(idx, min(n_lines, idx + 300)):
                if inact[k]:
                    continue
                lk = code_lines[k]
                if ";" in lk and open_ln == -1:
                    break
                for ch in lk:
                    if ch == "{":
                        if open_ln == -1:
                            open_ln = k
                        depth += 1
                    elif ch == "}" and depth > 0:
                        depth -= 1
                        if depth == 0 and open_ln != -1:
                            close_ln = k
                            break
                if close_ln != -1 or (open_ln == -1 and k - idx > 5):
                    break
            if open_ln != -1 and close_ln > open_ln:
                body = "\n".join(code_lines[open_ln : close_ln + 1])
                if not _THREAD_LOCK_RE.search(body):
                    for k in range(open_ln + 1, close_ln):
                        if inact[k]:
                            continue
                        mm = _THREAD_MUTATION_RE.search(code_lines[k])
                        if mm:
                            target = mm.group(1) or mm.group(2)
                            if re.search(rf"LockFreeMap[^\n]*\b{re.escape(target)}\b", body):
                                continue
                            _add_finding(
                                findings,
                                rel_path,
                                k + 1,
                                "UNPROTECTED_THREAD_CONTAINER",
                                "Concurrency / Thread Safety",
                                "HIGH",
                                raw_lines[k].strip()[:240],
                            )

        # 12. UNBOUND_CONTROL_MAP_INDEX
        for m_ctrl in _UNBOUND_CTRL_RE.finditer(code):
            cmap_expr = re.sub(r"\s+", "", m_ctrl.group(1))
            guard_win = "\n".join(
                code_lines[k]
                for k in range(max(0, idx - 3), min(n_lines, idx + 4))
                if not inact[k]
            )
            guard_pat = re.compile(
                rf"{re.escape(cmap_expr)}\s*(?:!=|==)\s*(?:0x[Ff][Ff]|255)\b"
            )
            if not guard_pat.search(re.sub(r"\s+", "", guard_win)):
                _add_finding(
                    findings,
                    rel_path,
                    line_no,
                    "UNBOUND_CONTROL_MAP_INDEX",
                    "Input / Unbound Sentinel Index OOB",
                    "HIGH",
                    snippet,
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

    struct_registry = _collect_pod_structs_and_fields(files, root)

    findings: list[dict[str, Any]] = []
    for path in files:
        findings.extend(_scan_file(path, root, struct_registry=struct_registry))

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
