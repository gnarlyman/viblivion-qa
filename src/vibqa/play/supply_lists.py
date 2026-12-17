"""Recognize loose supplies and estimate container contents. Neither grants permission."""

from __future__ import annotations

import math
import mmap
import re
import struct
from bisect import bisect_right
from pathlib import Path

from vibqa.play import esm_names as E

_CODES = {"REHE": "healing", "RESP": "magicka"}
_KINDS = {b"CONT", b"LVLI", b"ALCH", b"MISC"}


class SupplyLists:
    def __init__(self):
        self._compiled: dict[str, tuple[list[int], list[dict]]] = {}
        self._items: dict[str, tuple[str, str]] = {}

    @classmethod
    def load(cls, master: Path, magic) -> SupplyLists:
        """Read strict CNTO/LVLO layouts and compile only relevant threshold-dependent names."""
        result = cls()
        records = {}
        seen = set()
        with master.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
            with memoryview(mapping) as buf:
                if len(buf) < E._REC.size or E._REC.unpack_from(buf)[0] != b"TES4":
                    raise ValueError("supply lists require a TES4 master")
                for kind, fid, data in E.group_records(_KINDS, buf, 0, len(buf)):
                    if fid in seen:
                        records.pop(fid, None)
                        continue
                    seen.add(fid)
                    if not 0 < fid < 0x1000000:
                        continue
                    pairs = list(E._subrecords(data))
                    if sum(6 + len(raw) for _, raw in pairs) != len(data):
                        continue
                    records[fid] = kind, pairs
        items, containers, lists = {}, {}, {}
        for fid, (kind, pairs) in records.items():
            subs = dict(pairs)
            singular = [tag for tag, _ in pairs if tag not in (b"CNTO", b"LVLO")]
            if len(singular) != len(set(singular)):
                continue
            name = E._zstr(subs.get(b"FULL", b""))
            if kind in (b"ALCH", b"MISC"):
                if fid == 0xC and kind == b"MISC" and name and b"SCRI" not in subs:
                    items[fid] = "repair", name
                elif kind == b"ALCH" and magic and b"SCRI" not in subs:
                    info = magic.describe(f"{fid:08X}")
                    if not isinstance(info, dict):
                        continue
                    effects = info.get("effects") or []
                    if (info.get("kind") != "potion" or not isinstance(effects, list)
                            or len(effects) != 1 or not isinstance(effects[0], dict) or not info.get("name")):
                        continue
                    effect = effects[0]
                    magnitude = effect.get("magnitude")
                    if (
                        effect.get("code") in _CODES and effect.get("range") == "self"
                        and effect.get("hostile") is False and effect.get("detrimental") is False
                        and type(magnitude) in (int, float) and math.isfinite(magnitude) and magnitude > 0
                    ):
                        items[fid] = _CODES[effect["code"]], info["name"]
                continue
            if kind == b"CONT":
                editor = E._zstr(subs.get(b"EDID", b"")).casefold()
                if b"SCRI" in subs or any(s in editor for s in ("vendor", "merchant", "test", "dummy")):
                    continue
                rows = [raw for tag, raw in pairs if tag == b"CNTO"]
                if rows and all(len(raw) == 8 for raw in rows):
                    entries = [struct.unpack("<Ii", raw) for raw in rows]
                    if all(0 < ref < 0x1000000 and count > 0 for ref, count in entries):
                        containers[fid] = [ref for ref, _ in entries]
            elif kind == b"LVLI":
                chance, flags = subs.get(b"LVLD", b""), subs.get(b"LVLF", b"\0")
                rows = [raw for tag, raw in pairs if tag == b"LVLO"]
                if (len(chance) != 1 or chance[0] > 100 or len(flags) != 1 or flags[0] & ~7
                        or not rows or any(len(raw) != 12 for raw in rows)):
                    continue
                entries = [struct.unpack("<H2xIH2x", raw) for raw in rows]
                if any(not 0 < ref < 0x1000000 or count == 0 for _, ref, count in entries):
                    continue
                lists[fid] = chance[0], flags[0], entries

        def thresholds(ref, path):
            budget[0] += 1
            if budget[0] > 4096:
                raise ValueError("list traversal bound exceeded")
            if ref in path or len(path) >= 32:
                raise ValueError("cyclic or deep list")
            if ref not in lists:
                if records.get(ref, (None,))[0] == b"LVLI":
                    raise ValueError("unsupported nested list")
                return set()
            _, _, entries = lists[ref]
            levels = {max(1, level) for level, _, _ in entries}
            for _, child, _ in entries:
                levels.update(thresholds(child, path | {ref}))
                if len(levels) > 256:
                    raise ValueError("too many thresholds")
            return levels

        def expand(ref, level, path):
            budget[0] += 1
            if budget[0] > 16384:
                raise ValueError("list expansion bound exceeded")
            if ref in path or len(path) >= 32:
                return {}
            if ref in items:
                return {ref: False}
            if ref not in lists:
                return {}
            chance, flags, entries = lists[ref]
            eligible = [row for row in entries if row[0] <= level]
            if chance == 100 or not eligible:
                return {}
            if not flags & 5:
                highest = max(row[0] for row in eligible)
                eligible = [row for row in eligible if row[0] == highest]
            found = {}
            for _, child, _ in eligible:
                for item in expand(child, level, path | {ref}):
                    found[item] = True
            return found

        result._items = {f"{fid:08X}": info for fid, info in items.items()}
        for base, entries in containers.items():
            try:
                budget = [0]
                levels = {1}
                for ref in entries:
                    levels.update(thresholds(ref, set()))
                levels = sorted(levels)
                compiled = []
                for level in levels:
                    budget = [0]
                    found = {}
                    for ref in entries:
                        for item, leveled in expand(ref, level, set()).items():
                            found[item] = found.get(item, True) and leveled
                    by_kind = {}
                    for item, leveled in sorted(found.items()):
                        kind, label = items[item]
                        by_kind.setdefault(kind, []).append(dict(
                            id=f"{item:08X}", name=label, source="leveled" if leveled else "fixed",
                        ))
                    compiled.append({kind: rows[:5] for kind, rows in by_kind.items()})
                result._compiled[f"{base:08X}"] = levels, compiled
            except ValueError:
                continue
        return result

    def loose(self, base: str, form_type: str, kind: str) -> str | None:
        """Require a matching live form and screened base, regardless of display name."""
        item = self._items.get(base)
        expected = "MISC" if kind == "repair" else "ALCH"
        return item[1] if item and item[0] == kind and form_type == expected else None

    def loose_bases(self, kind: str) -> set[str]:
        return {base for base, (need, _) in self._items.items() if kind == need}

    def query(self, container_base: str, level: int, kind: str) -> dict:
        if (not isinstance(container_base, str) or not re.fullmatch(r"[0-9A-Fa-f]{8}", container_base)
                or type(level) is not int or not 1 <= level <= 65535
                or kind not in (*_CODES.values(), "repair")):
            return {}
        entry = self._compiled.get(container_base.upper())
        if not entry:
            return {}
        levels, states = entry
        rows = states[bisect_right(levels, level) - 1].get(kind, [])
        if not rows:
            return {}
        return {
            "potential": [dict(row) for row in rows[:4]], "more": len(rows) > 4,
            "check": "Static contents only; leveled rolls may yield nothing. Stock, access, ownership, "
                     "merchant linkage and safety are unverified. Inspect live before use.",
        }
