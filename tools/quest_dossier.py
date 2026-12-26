"""Print what the master file says about one quest, to write its entry in play/walkthroughs/quests/ from.

    python tools/quest_dossier.py MG02Alter "Baiting the Trap" 17D0F [--talk] [--out SCRATCH_DIR]

A quest is named by editor ID, form ID (hex) or title. Printed: the stages with journal text and result
scripts, the targets with their stage conditions, what sets each stage, the quest's scripts, the dialogue
that acts or asks for something (--talk: all of it), and where the people and things named stand.

The output holds game text. Keep it on the console or in a folder outside the repository.
"""

from __future__ import annotations

import argparse
import re
import struct
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vibqa.play import esm_names as E  # noqa: E402
from vibqa.play import quest_spots  # noqa: E402

MASTER = Path("C:/Program Files (x86)/Steam/steamapps/common/Oblivion/Data/Oblivion.esm")
# Condition functions that dialogue, quests and packages of the master use.
FUNCTIONS = {
    1: "GetDistance", 5: "GetLocked", 14: "GetActorValue", 18: "GetCurrentTime", 27: "GetLineOfSight",
    32: "GetInSameCell", 35: "GetDisabled", 45: "GetDetected", 46: "GetDead", 47: "GetItemCount",
    48: "GetGold", 50: "GetTalkedToPC", 53: "GetScriptVariable", 56: "GetQuestRunning", 58: "GetStage",
    59: "GetStageDone", 62: "IsRaining", 63: "GetAttacked", 67: "GetInCell", 69: "GetIsRace",
    70: "GetIsSex", 71: "GetInFaction", 72: "GetIsID", 74: "GetGlobalValue", 76: "GetDisposition",
    77: "GetRandomPercent", 79: "GetQuestVariable", 80: "GetLevel", 84: "GetDeadCount", 91: "GetIsAlerted",
    131: "GetPCIsSex", 132: "GetPCInFaction", 136: "GetIsReference", 143: "GetCurrentAIProcedure",
    159: "GetSitting", 161: "GetIsCurrentPackage", 170: "GetDayOfWeek", 171: "IsPlayerInJail",
    180: "GetDetectionLevel", 182: "GetEquipped", 193: "GetPCExpelled", 223: "IsSpellTarget",
    230: "GetInCellParam", 249: "GetPCFame", 266: "IsPleasant", 280: "IsCellOwner", 289: "IsInCombat",
    300: "IsInInterior", 310: "GetInWorldspace", 313: "IsActorEvil", 365: "GetPlayerInSEWorld",
}
IS = ("==", "!=", ">", ">=", "<", "<=")
_PLAIN = {b"GRUP"}
_CELL_GROUPS = (6, 8, 9, 10)


class Master:
    def __init__(self, path: Path) -> None:
        self.buf = buf = memoryview(path.read_bytes())
        self.base: dict[int, tuple[str, str, str]] = {}  # form -> (type, editor ID, name)
        self.edid: dict[str, int] = {}
        self.script_of: dict[int, list[int]] = defaultdict(list)  # script -> objects that have it
        self.scripts: dict[int, str] = {}
        self.quests: dict[int, list[tuple[bytes, bytes]]] = {}
        self.infos: list[tuple[int, int, int, list[tuple[bytes, bytes]]]] = []  # quest, topic, form, subs
        self.topics: dict[int, str] = {}
        self.refs: dict[int, tuple[int, int, tuple[float, ...]]] = {}  # ref -> (base, cell, position)
        self.placed: dict[int, list[int]] = defaultdict(list)
        self.cells: dict[int, tuple[str, int | None]] = {}  # cell -> (name, world)
        self.holders: dict[int, list[tuple[int, int]]] = defaultdict(list)  # item -> (holder, count)
        self.markers: list[tuple[int | None, float, float, str]] = []
        self._walk(0, len(buf), None, None, 0)
        for ref, (base, _, _) in self.refs.items():
            self.placed[base].append(ref)

    def _walk(self, off: int, end: int, world: int | None, cell: int | None, topic: int) -> None:
        buf = self.buf
        while off + 20 <= end:
            if buf[off : off + 4] in _PLAIN:
                _, size, label, kind = E._GRP.unpack_from(buf, off)
                value = struct.unpack("<I", label)[0]
                self._walk(off + 20, off + size,
                           value if kind == 1 else None if kind == 0 else world,
                           value if kind in _CELL_GROUPS else None,
                           value if kind == 7 else topic)
                off += size
                continue
            tag, size, flags, form = E._REC.unpack_from(buf, off)
            body, off = off + 20, off + 20 + size
            if flags & 0x20 or tag in (b"LAND", b"PGRD", b"TES4"):
                continue
            subs = list(E._subrecords(E._record_data(buf, body, size, flags)))
            row = dict(subs)
            name = E._zstr(row.get(b"FULL", b""))
            edid = E._zstr(row.get(b"EDID", b""))
            if edid:
                self.edid[edid.casefold()] = form
            if tag in (b"REFR", b"ACHR", b"ACRE"):
                if len(row.get(b"NAME", b"")) >= 4:
                    base = struct.unpack_from("<I", row[b"NAME"])[0]
                    pos = struct.unpack_from("<3f", row[b"DATA"]) if len(row.get(b"DATA", b"")) >= 12 else ()
                    self.refs[form] = base, cell or 0, pos
                    if edid:
                        self.base[form] = tag.decode(), edid, ""
                    if base == 0x10 and name and pos:
                        self.markers.append((world, pos[0], pos[1], name))
                continue
            if tag == b"INFO":
                if len(row.get(b"QSTI", b"")) >= 4:
                    quest = struct.unpack_from("<I", row[b"QSTI"])[0]
                    self.infos.append((quest, topic, form, subs))
                continue
            self.base[form] = tag.decode(), edid, name
            if tag == b"CELL":
                self.cells[form] = name, world
            elif tag == b"DIAL":
                self.topics[form] = name or edid
            elif tag == b"QUST":
                self.quests[form] = subs
            elif tag == b"SCPT":
                self.scripts[form] = E._zstr(row.get(b"SCTX", b""))
            if len(row.get(b"SCRI", b"")) >= 4:
                self.script_of[struct.unpack_from("<I", row[b"SCRI"])[0]].append(form)
            for key, value in subs:
                if key == b"CNTO" and len(value) >= 8:
                    item, count = struct.unpack_from("<Ii", value)
                    self.holders[item].append((form, count))

    def name(self, form: int) -> str:
        if form == 0x14 or form == 7:
            return "Player"
        if form in self.refs:
            base = self.refs[form][0]
            own = self.base.get(form, ("", "", ""))[1]
            kind, edid, full = self.base.get(base, ("", f"{base:X}", ""))
            return f"{full or edid}" + (f" [{own}]" if own else "")
        kind, edid, full = self.base.get(form, ("", "", ""))
        if not full:
            return edid or f"{form:X}"
        return f"{full} [{edid}]" if kind not in ("NPC_",) else full

    def where(self, ref: int) -> str:
        base, cell, pos = self.refs[ref]
        name, world = self.cells.get(cell, ("", None))
        if world is None:
            return name or "?"
        area = self.base.get(world, ("", "", ""))[2]
        near = min((m for m in self.markers if m[0] == world and pos), default=None,
                   key=lambda m: (m[1] - pos[0]) ** 2 + (m[2] - pos[1]) ** 2)
        if near:
            far = ((near[1] - pos[0]) ** 2 + (near[2] - pos[1]) ** 2) ** 0.5
            return f"outdoors in {name or area}, {far:.0f} units from map marker {near[3]}"
        return f"outdoors in {name or area}"

    def condition(self, raw: bytes) -> str:
        kind, value, function, first, second = struct.unpack_from("<B3xfIII", raw)
        called = FUNCTIONS.get(function, f"fn{function}")
        args = [self.name(first)] if first else []
        if function in (59,):
            args.append(str(second))
        elif function in (53, 79):
            args.append(f"var{second}")
        elif second:
            args.append(self.name(second))
        test = IS[kind >> 5] if kind >> 5 < len(IS) else "?"
        target = "target." if kind & 2 else ""
        joined = " OR" if kind & 1 else ""
        return f"{target}{called} {' '.join(args)} {test} {value:g}{joined}".replace("  ", " ")


def compact(script: str) -> list[str]:
    lines = (re.sub(r";.*", "", line).strip() for line in script.splitlines())
    return [line for line in lines if line]


def find(master: Master, asked: str) -> list[int]:
    term = asked.casefold()
    if (form := master.edid.get(term)) in master.quests:
        return [form]
    titled = [f for f in master.quests if master.base[f][2].casefold() == term]
    if titled:
        return titled
    try:
        return [int(asked, 16)] if int(asked, 16) in master.quests else []
    except ValueError:
        return []


def setters(master: Master, edid: str) -> dict[int, list[str]]:
    """Stage -> where it is set from, with the conditions that stand in the script."""
    pattern = re.compile(rf"setstage\s+\"?{re.escape(edid)}\"?[\s,]+(\d+)", re.I)
    out: dict[int, list[str]] = defaultdict(list)

    def scan(script: str, source: str) -> None:
        for stack, line in quest_spots._under(script):
            if match := pattern.search(line):
                under = " && ".join(stack)
                out[int(match[1])].append(source + (f" [if {under}]" if under else ""))

    for form, text in master.scripts.items():
        if pattern.search(text):
            users = master.script_of.get(form, [])
            names = []
            for user in users[:4]:
                places = [master.where(r) for r in master.placed.get(user, [])[:2]]
                names.append(master.name(user) + (f" in {', '.join(places)}" if places else ""))
            scan(text, f"script {master.base[form][1]} on {'; '.join(names) or '?'}")
    for _quest, topic, _form, subs in master.infos:
        result = "\n".join(E._zstr(d) for t, d in subs if t == b"SCTX")
        if pattern.search(result):
            asks = [master.condition(d) for t, d in subs if t == b"CTDA"]
            scan(result, f"talk '{master.topics.get(topic, '?')}' ({'; '.join(asks)})")
    for quest, subs in master.quests.items():
        stage = None
        for tag, raw in subs:
            if tag == b"INDX":
                stage = struct.unpack_from("<h", raw)[0]
            elif tag == b"SCTX":
                scan(E._zstr(raw), f"result of {master.base[quest][1]} stage {stage}")
    return out


def dossier(master: Master, quest: int, talk: bool) -> str:
    subs = master.quests[quest]
    _, edid, title = master.base[quest]
    out = [f"=== {title} | {edid} | form {quest:X}"]
    script = next((struct.unpack_from("<I", d)[0] for t, d in subs if t == b"SCRI"), 0)
    set_by = setters(master, edid)
    named: set[str] = set()  # editor IDs and forms spoken of, to say where they are
    forms: set[int] = set()

    out.append("-- stages")
    stage, target, lines = None, None, []
    targets: list[tuple[int, list[str]]] = []
    for tag, raw in subs:
        if tag == b"INDX":
            stage, target = struct.unpack_from("<h", raw)[0], None
            out.append(f"stage {stage}")
            out += [f"   <- {s[:300]}" for s in dict.fromkeys(set_by.pop(stage, []))]
        elif tag == b"QSDT":
            if raw and raw[0] & 1:
                out.append("   (completes the quest)")
        elif tag == b"CNAM" and stage is not None:
            out.append(f"   J: {E._zstr(raw)[:330]}")
        elif tag == b"SCTX":
            lines = compact(E._zstr(raw))
            if lines:
                out.append("   does: " + " ; ".join(lines)[:500])
        elif tag == b"QSTA":
            target = struct.unpack_from("<I", raw)[0]
            targets.append((target, []))
            stage = None
        elif tag == b"CTDA":
            text = master.condition(raw)
            if target is not None:
                targets[-1][1].append(text)
            elif stage is not None:
                out.append(f"   only if {text}")
            else:
                out.append(f"   quest runs only if {text}")
    for left, sources in set_by.items():
        out.append(f"stage {left} (not a stage of the quest) <- {sources[0]}")
    out.append("-- targets")
    for ref, asks in targets:
        forms.add(ref)
        place = master.where(ref) if ref in master.refs else "?"
        out.append(f"{master.name(ref)} in {place} if {'; '.join(asks)}")

    scripts = [script] if script else []
    mentions = re.compile(rf"(?<!\w){re.escape(edid)}(?!\w)", re.I)
    scripts += [f for f, text in master.scripts.items() if f != script and mentions.search(text)]
    for form in scripts[:14]:
        body = compact(master.scripts.get(form, ""))
        users = [master.name(u) for u in master.script_of.get(form, [])[:4]]
        keep = body if form == script or len(body) <= 60 else body[:60]
        out.append(f"-- script {master.base[form][1]} on {', '.join(users) or 'the quest or nothing'}")
        out.append(" ; ".join(keep)[: 3500 if form == script else 1200])
        named.update(re.findall(r"[A-Za-z_]\w{3,}", " ".join(keep)))

    out.append("-- dialogue")
    seen = set()
    for owner, topic, _form, rows in master.infos:
        if owner != quest:
            continue
        asks = [d for t, d in rows if t == b"CTDA"]
        result = " ; ".join(line for t, d in rows if t == b"SCTX" for line in compact(E._zstr(d)))
        says = " / ".join(E._zstr(d) for t, d in rows if t == b"NAM1")
        for raw in asks:
            forms.update(x for x in struct.unpack_from("<II", raw, 12) if x)
        named.update(re.findall(r"[A-Za-z_]\w{3,}", result))
        greeting = master.topics.get(topic, "") in ("GREETING", "HELLO")
        acts = bool(result) or any(struct.unpack_from("<I", d, 8)[0] in (1, 18, 47, 48, 76, 84, 170)
                                   for d in asks)
        if not talk and not acts and not (greeting and says not in seen and len(seen) < 25):
            continue
        key = says[:60], result
        if key in seen or says in seen:
            continue
        seen.update((key, says))
        conditions = [master.condition(d) for d in asks]
        conditions = [c for c in conditions if not c.startswith(("GetIsRace", "GetIsSex"))]
        out.append(f"'{master.topics.get(topic, '?')}' if {'; '.join(conditions)}")
        out.append(f"   says: {says[: 500 if talk else 170]}")
        if result:
            out.append(f"   does: {result[:300]}")

    out.append("-- who and what")
    forms.update(master.edid[n.casefold()] for n in named if n.casefold() in master.edid)
    done: set[int] = set()
    for form in sorted(forms):
        base = master.refs[form][0] if form in master.refs else form
        kind, _, full = master.base.get(base, ("", "", ""))
        if base in done or not full or kind in ("CELL", "QUST", "DIAL", "RACE", "FACT", "SPEL", "WRLD"):
            continue
        done.add(base)
        refs = [form] if form in master.refs else master.placed.get(base, [])
        line = f"{full} ({kind} {master.base[base][1]})"
        if refs:
            line += f": {len(refs)} placed; " + "; ".join(dict.fromkeys(master.where(r) for r in refs[:3]))
        if holders := master.holders.get(base):
            if len(holders) <= 12:
                line += " | in " + ", ".join(
                    master.name(h) + (" (" + master.where(master.placed[h][0]) + ")"
                                      if master.placed.get(h) else "") for h, _ in holders[:5])
        out.append(line)
    return "\n".join(out[:])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("quest", nargs="+", help="editor ID, form ID or title")
    parser.add_argument("--master", type=Path, default=MASTER)
    parser.add_argument("--talk", action="store_true", help="all dialogue, not only what acts or asks")
    parser.add_argument("--out", type=Path, help="a folder outside the repository, one file per quest")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    master = Master(args.master)
    if args.out:
        if args.out.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
            parser.error("--out must lie outside the repository: it holds game text")
        args.out.mkdir(parents=True, exist_ok=True)
    for asked in args.quest:
        forms = find(master, asked)
        if not forms:
            print(f"no quest {asked!r}")
        for form in forms:
            text = dossier(master, form, args.talk)
            if args.out:
                path = args.out / f"{master.base[form][1] or f'{form:X}'}.txt"
                path.write_text(text, encoding="utf-8")
                print(path.name, len(text))
            else:
                print(text)


if __name__ == "__main__":
    main()
