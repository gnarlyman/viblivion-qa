"""Player housing registry and live ownership evaluator parsed from Oblivion.esm and active DLCs.

Keeps only the 12 quest identifiers and stage milestones in code. Cells, owned names, keys, furnishing
receipts, XESP enable trees, merchant shops, non-respawning containers, and beds are derived directly from
master/plugin records and scripts. Seen receipt FormIDs persist inside the branch-local storage ledger
(`ui.memory.ledger(session)["housing_receipts"]`) so storing or dropping a receipt never forgets an upgrade.
"""

from __future__ import annotations

import math
import re
import struct
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play import quest_log
from vibqa.play.ui.memory import ledger

_PLAYER_REF = 0x00000007
_PLAYER_FACTION = 0x0001DBCD
_DISABLED = 0x800
_RESPAWNS = 0x02

_BED_RE = re.compile(r"\b(?:bed|bedroll|coffin)\b", re.IGNORECASE)
_RENAME_RE = re.compile(r'setcellfullname[\s,]+"?(\w+)"?[\s,]+"([^"]+)"', re.IGNORECASE)
_CELL_OWN_RE = re.compile(r'\bsetcellownership[\s,]+"?(\w+)"?(?:[\s,]+"?(\w+)"?)?', re.IGNORECASE)
_ADD_ITEM_RE = re.compile(r'\bplayer\.additem[\s,]+"?(\w+)"?[\s,]+(\d+)', re.IGNORECASE)
_SET_FACTION_RE = re.compile(r'\bplayer\.setfactionrank[\s,]+"?(\w+)"?[\s,]+(-?\d+)', re.IGNORECASE)
_SET_OWN_RE = re.compile(r'\b(\w+)\.setownership[\s,]+"?(\w+)"?', re.IGNORECASE)
_ENABLE_RE = re.compile(r'\b(\w+)\.enable\b', re.IGNORECASE)
_DISABLE_RE = re.compile(r'\b(\w+)\.disable\b', re.IGNORECASE)
_ADD_TOPIC_RE = re.compile(r'\baddtopic[\s,]+"?(\w+)"?', re.IGNORECASE)
_IF_ITEM_RE = re.compile(r'\bif\b[^\n]*?\bplayer\.getitemcount[\s,]+"?(\w+)"?', re.IGNORECASE)
_SETSTAGE_RE = re.compile(r'\bsetstage[\s,]+"?(\w+)"?[\s,]+(\d+)', re.IGNORECASE)
_ENDIF_RE = re.compile(r'^\s*endif\b', re.IGNORECASE)
_GENERIC_QUERIES = frozenset({
    "my house",
    "my home",
    "home",
    "house",
    "my place",
    "my shack",
    "my stash",
    "my storage",
    "stash",
    "storage",
})
_STASH_QUERIES = frozenset({"my stash", "my storage", "stash", "storage"})
_KINDS = ("house", "home", "shack", "place")


@dataclass(frozen=True)
class _QuestSpec:
    edid: str
    city: str
    owned_stage: int
    visited_stage: int
    safe_stage: int
    furnished_stage: int | None
    location_hint: str


# Only the 12 player-home quest identifiers and stage milestones live in code.
_QUESTS: tuple[_QuestSpec, ...] = (
    _QuestSpec("HouseImperialCity", "Imperial City", 10, 20, 10, 30, "Imperial City, Waterfront"),
    _QuestSpec("HouseBravil", "Bravil", 10, 20, 10, 30, "Bravil"),
    _QuestSpec("HouseLeyawiin", "Leyawiin", 10, 20, 10, 30, "Leyawiin"),
    _QuestSpec("HouseBruma", "Bruma", 10, 20, 10, 30, "Bruma"),
    _QuestSpec("HouseCheydinhal", "Cheydinhal", 10, 20, 10, 30, "Cheydinhal"),
    _QuestSpec("HouseChorrol", "Chorrol", 10, 20, 10, 30, "Chorrol"),
    _QuestSpec("HouseSkingrad", "Skingrad", 10, 20, 10, 30, "Skingrad"),
    _QuestSpec("MS02", "Anvil", 30, 30, 110, 110, "Anvil"),
    _QuestSpec("DLCFrostcragSpire", "Frostcrag Spire", 20, 20, 20, None, "Jerall Mountains"),
    _QuestSpec("DLCBattlehornCastle", "Battlehorn Castle", 30, 30, 30, None, "Colovian Highlands"),
    _QuestSpec("DLCDeepscorn", "Deepscorn Hollow", 20, 20, 20, None, "Topal Bay"),
    _QuestSpec("DLC06ThievesDen", "Dunbarrow Cove", 18, 18, 18, None, "Anvil"),
)
_QUEST_BY_EDID = {q.edid.casefold(): q for q in _QUESTS}


@dataclass(frozen=True)
class ReceiptSpec:
    form_id: int
    name: str
    edid: str
    kind: str  # "storage" | "bed" | "upgrade"
    enables: frozenset[int]
    sets_stage: int | None = None


@dataclass(frozen=True)
class _PlacedInfo:
    ref: int
    cell: int
    base: int
    name: str
    initially_disabled: bool
    xesp_parent: int
    xesp_opposite: bool
    owner: int
    priority: int


@dataclass(frozen=True)
class HomeContainer:
    ref: str
    base: str
    cell: str
    name: str
    home_id: str
    home_name: str
    city: str
    location: str
    priority: int


@dataclass(frozen=True)
class HomeRecord:
    home_id: str
    quest_edid: str
    quest_form: int
    city: str
    location: str
    owned_name: str
    owned_stage: int
    visited_stage: int
    safe_stage: int
    furnished_stage: int | None
    cells: tuple[str, ...]
    key_forms: frozenset[str]
    deed_forms: frozenset[str]
    player_factions: frozenset[int]
    receipts: tuple[ReceiptSpec, ...]
    stage_enables: Mapping[int, frozenset[int]]
    stage_disables: Mapping[int, frozenset[int]]
    merchant_name: str
    merchant_shop: str
    merchant_cell: str | None
    containers: tuple[_PlacedInfo, ...]
    beds: tuple[_PlacedInfo, ...]
    xesp_map: Mapping[int, tuple[int, bool]]
    disabled_refs: frozenset[int]
    cell_entry_doors: Mapping[str, tuple[tuple[str, int], ...]]


@dataclass(frozen=True)
class Catalog:
    homes: tuple[HomeRecord, ...]
    by_home_id: Mapping[str, HomeRecord]
    by_cell: Mapping[str, tuple[HomeRecord, ...]]
    protected_forms: frozenset[str]
    protected_names: frozenset[str]
    receipt_forms: frozenset[str]


def _norm_id(value: Any) -> str | None:
    n = value if type(value) is int else P.parse_hex_id(value)
    return P.fmt_id(n) if n and 0 < n <= 0xFFFFFFFF else None


def _norm_words(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", str(text or "").casefold()))


def _receipt_kind(edid: str, name: str) -> str:
    low = f"{edid} {name}".casefold()
    if any(k in low for k in ("storage", "vault", "captainsqtr", "captain's quarters", "suite")):
        return "storage"
    if "bed" in low:
        return "bed"
    return "upgrade"


def _container_priority(name: str) -> int:
    low = name.casefold()
    if "chest" in low:
        return 0
    if "drawer" in low:
        return 1
    if any(k in low for k in ("cupboard", "armoire", "desk", "jewelry")):
        return 2
    return 3


def _read_furn_names(paths: E.Files) -> dict[int, str]:
    """Read FURN base FULL names translated into runtime load-order IDs."""
    names_to_slot = {p.name.casefold(): idx for idx, p in enumerate(paths)}
    out: dict[int, str] = {}
    for slot, path in enumerate(paths):
        with E._mapped(path) as buf:
            masters: list[int] = []
            for _, flags, _, body, size in E._top({b"TES4"}, buf, 0, len(buf)):
                data = E._record_data(buf, body, size, flags)
                for tag, val in E._subrecords(data):
                    if tag == b"MAST":
                        mname = E._zstr(val).casefold()
                        if mname in names_to_slot:
                            masters.append(names_to_slot[mname])
            slots = (*masters, slot)
            for _, flags, fid, body, size in E._top({b"FURN"}, buf, 0, len(buf)):
                if flags & E.DELETED:
                    continue
                data = E._record_data(buf, body, size, flags)
                subs = dict(E._subrecords(data))
                full = E._zstr(subs.get(b"FULL", b""))
                if full and _BED_RE.search(full):
                    try:
                        rid = E._runtime_id(fid, slots)
                    except ValueError:
                        continue
                    out[rid] = full
    return out


def _stage_blocks(data: bytes) -> list[tuple[int, str]]:
    blocks: list[tuple[int, str]] = []
    stage: int | None = None
    for tag, val in E._subrecords(data):
        if tag == b"INDX" and len(val) >= 2:
            stage = int.from_bytes(val[:2], "little")
        elif tag == b"SCTX" and stage is not None:
            blocks.append((stage, E._zstr(val)))
    return blocks


def _parse_quest_script_receipts(
    sctx: str,
    book_by_edid: dict[str, tuple[int, str]],
    ref_by_edid: dict[str, int],
) -> list[ReceiptSpec]:
    receipts: dict[int, tuple[str, str, set[int]]] = {}
    current_book: tuple[int, str, str] | None = None
    for raw_line in sctx.splitlines():
        line = raw_line.split(";", 1)[0].strip()
        if not line:
            continue
        if m := _IF_ITEM_RE.search(line):
            bed = m.group(1).casefold()
            if bed in book_by_edid:
                fid, name = book_by_edid[bed]
                current_book = (fid, bed, name)
                receipts.setdefault(fid, (bed, name, set()))
            else:
                current_book = None
            continue
        if _ENDIF_RE.match(line):
            current_book = None
            continue
        if current_book is not None:
            for em in _ENABLE_RE.finditer(line):
                target = em.group(1).casefold()
                if target in ref_by_edid:
                    receipts[current_book[0]][2].add(ref_by_edid[target])
    return [
        ReceiptSpec(
            form_id=fid,
            name=name,
            edid=edid,
            kind=_receipt_kind(edid, name),
            enables=frozenset(enables),
        )
        for fid, (edid, name, enables) in receipts.items()
        if enables
    ]


def _prefix_match(cell_edid: str, seed_edids: set[str]) -> bool:
    low = cell_edid.casefold()
    if any(tok in low for tok in ("dummy", "exterior", "clarabella")):
        return False
    return any(low.startswith(seed) or seed.startswith(low) for seed in seed_edids if len(seed) >= 8)


def _stem(edid: str) -> str:
    return re.sub(r"(?:haunted|basement|upperfloor|2floor|3floor|\d+)$", "", edid.casefold())


@lru_cache(maxsize=4)
def _catalog(paths: E.Files, _sig: str) -> Catalog:
    scpts: dict[int, tuple[str, str]] = {}
    for _, fid, data in E.records(paths, {b"SCPT"}):
        subs = dict(E._subrecords(data))
        scpts[fid] = (E._zstr(subs.get(b"EDID", b"")), E._zstr(subs.get(b"SCTX", b"")))

    books_by_edid: dict[str, tuple[int, str]] = {}
    books_by_fid: dict[int, tuple[str, str, int]] = {}
    for _, fid, data in E.records(paths, {b"BOOK"}):
        subs = dict(E._subrecords(data))
        edid = E._zstr(subs.get(b"EDID", b""))
        full = E._zstr(subs.get(b"FULL", b""))
        scri = int.from_bytes(subs.get(b"SCRI", b"\0\0\0\0"), "little")
        if edid:
            books_by_edid[edid.casefold()] = (fid, full)
        books_by_fid[fid] = (edid, full, scri)

    keys_by_edid: dict[str, tuple[int, str]] = {}
    for _, fid, data in E.records(paths, {b"KEYM"}):
        subs = dict(E._subrecords(data))
        edid = E._zstr(subs.get(b"EDID", b""))
        full = E._zstr(subs.get(b"FULL", b""))
        if edid:
            keys_by_edid[edid.casefold()] = (fid, full)

    factions_by_edid: dict[str, int] = {}
    for _, fid, data in E.records(paths, {b"FACT"}):
        subs = dict(E._subrecords(data))
        edid = E._zstr(subs.get(b"EDID", b""))
        if edid:
            factions_by_edid[edid.casefold()] = fid

    npcs_by_edid: dict[str, tuple[int, str]] = {}
    npcs_by_fid: dict[int, str] = {}
    for _, fid, data in E.records(paths, {b"NPC_"}):
        subs = dict(E._subrecords(data))
        edid = E._zstr(subs.get(b"EDID", b""))
        full = E._zstr(subs.get(b"FULL", b""))
        if edid:
            npcs_by_edid[edid.casefold()] = (fid, full)
        npcs_by_fid[fid] = full

    safe_conts: dict[int, str] = {}
    for _, fid, data in E.records(paths, {b"CONT"}):
        subs = dict(E._subrecords(data))
        if len(subs.get(b"DATA", b"")) == 5 and not (subs[b"DATA"][0] & _RESPAWNS) and b"SCRI" not in subs:
            safe_conts[fid] = E._zstr(subs.get(b"FULL", b""))

    furn_beds = _read_furn_names(paths)

    quest_records: dict[str, tuple[int, str, int, list[tuple[int, str]]]] = {}
    for _, fid, data in E.records(paths, {b"QUST"}):
        subs = dict(E._subrecords(data))
        edid = E._zstr(subs.get(b"EDID", b""))
        if edid.casefold() in _QUEST_BY_EDID:
            full = E._zstr(subs.get(b"FULL", b""))
            scri = int.from_bytes(subs.get(b"SCRI", b"\0\0\0\0"), "little")
            quest_records[edid.casefold()] = (fid, full, scri, _stage_blocks(data))

    # Index cells, refs, door links, and NPC locations in a single pass.
    cells: dict[int, tuple[str, str, bool, int]] = {}  # fid -> (edid, full, is_interior, owner)
    cell_by_edid: dict[str, int] = {}
    ref_by_edid: dict[str, int] = {}
    ref_cell: dict[int, int] = {}
    ref_owner: dict[int, int] = {}
    ref_disabled: set[int] = set()
    xesp_map: dict[int, tuple[int, bool]] = {}
    cont_refs_by_cell: dict[int, list[_PlacedInfo]] = defaultdict(list)
    bed_refs_by_cell: dict[int, list[_PlacedInfo]] = defaultdict(list)
    door_links: dict[int, tuple[int, int]] = {}  # door_ref -> (cell, dest_ref)
    npc_cell: dict[int, int] = {}
    addon_topic_npcs: dict[str, int] = {}

    for kind, flags, fid, world, cell, read in E.placed(paths, {b"CELL", b"REFR", b"ACHR"}):
        if flags & E.DELETED:
            continue
        subs = dict(E._subrecords(read()))
        edid = E._zstr(subs.get(b"EDID", b""))
        if kind == b"CELL":
            full = E._zstr(subs.get(b"FULL", b""))
            data_sub = subs.get(b"DATA", b"")
            is_interior = world is None and bool(data_sub and (data_sub[0] & 1))
            owner = (
                int.from_bytes(subs[b"XOWN"], "little") if len(subs.get(b"XOWN", b"")) == 4 else 0
            )
            cells[fid] = (edid, full, is_interior, owner)
            if edid:
                cell_by_edid[edid.casefold()] = fid
            continue
        if edid:
            ref_by_edid[edid.casefold()] = fid
        if cell is not None:
            ref_cell[fid] = cell
        if flags & _DISABLED:
            ref_disabled.add(fid)
        if xown_raw := subs.get(b"XOWN"):
            if len(xown_raw) == 4:
                ref_owner[fid] = int.from_bytes(xown_raw, "little")
        if xesp_raw := subs.get(b"XESP"):
            if len(xesp_raw) >= 4:
                parent = int.from_bytes(xesp_raw[:4], "little")
                opposite = bool(len(xesp_raw) >= 5 and (xesp_raw[4] & 1))
                xesp_map[fid] = (parent, opposite)
        base = int.from_bytes(subs.get(b"NAME", b"\0\0\0\0"), "little")
        if kind == b"ACHR":
            if cell is not None and base in npcs_by_fid:
                npc_cell[base] = cell
            continue
        if cell is None:
            continue
        if len(xtel := subs.get(b"XTEL", b"")) >= 4:
            dest_ref = int.from_bytes(xtel[:4], "little")
            door_links[fid] = (cell, dest_ref)
        xesp_pair = xesp_map.get(fid, (0, False))
        owner = ref_owner.get(fid, 0)
        if (
            base in safe_conts
            and b"XLOC" not in subs
            and b"XGLB" not in subs
        ):
            name = safe_conts[base]
            cont_refs_by_cell[cell].append(_PlacedInfo(
                ref=fid,
                cell=cell,
                base=base,
                name=name,
                initially_disabled=bool(flags & _DISABLED),
                xesp_parent=xesp_pair[0],
                xesp_opposite=xesp_pair[1],
                owner=owner,
                priority=_container_priority(name),
            ))
        elif base in furn_beds:
            bed_refs_by_cell[cell].append(_PlacedInfo(
                ref=fid,
                cell=cell,
                base=base,
                name=furn_beds[base],
                initially_disabled=bool(flags & _DISABLED),
                xesp_parent=xesp_pair[0],
                xesp_opposite=xesp_pair[1],
                owner=owner,
                priority=0,
            ))

    # Map book item scripts calling setstage on one of the 12 housing quests.
    book_receipts_by_quest: dict[str, list[ReceiptSpec]] = defaultdict(list)
    for bfid, (bedid, bname, scri) in books_by_fid.items():
        if not scri or scri not in scpts:
            continue
        _, sctx = scpts[scri]
        enables: set[int] = set()
        for em in _ENABLE_RE.finditer(sctx):
            if (target := em.group(1).casefold()) in ref_by_edid:
                enables.add(ref_by_edid[target])
        for sm in _SETSTAGE_RE.finditer(sctx):
            qed = sm.group(1).casefold()
            if qed in _QUEST_BY_EDID:
                stage_num = int(sm.group(2))
                book_receipts_by_quest[qed].append(ReceiptSpec(
                    form_id=bfid,
                    name=bname,
                    edid=bedid.casefold(),
                    kind=_receipt_kind(bedid, bname),
                    enables=frozenset(enables),
                    sets_stage=stage_num,
                ))

    # Discover upgrade merchants from dialogue topics and keys/deeds granted in INFO scripts.
    topic_forms: set[str] = set()
    for qinfo in quest_records.values():
        for _, sctx in qinfo[3]:
            for tm in _ADD_TOPIC_RE.finditer(sctx):
                if "upgrade" in tm.group(1).casefold():
                    topic_forms.add(tm.group(1).casefold())
    info_keys: dict[str, set[str]] = defaultdict(set)
    info_deeds: dict[str, set[str]] = defaultdict(set)
    cur_topic = ""
    for kind, _, _, data in E.talk(paths):
        subs = dict(E._subrecords(data))
        if kind == b"DIAL":
            cur_topic = E._zstr(subs.get(b"EDID", b"")).casefold()
        elif kind == b"INFO":
            if cur_topic in topic_forms:
                for tag, val in E._subrecords(data):
                    if tag in (b"CTDA", b"CTDT") and len(val) >= 16:
                        fn_id = struct.unpack_from("<H", val, 8)[0]
                        if fn_id == 72:  # GetIsID
                            npc_fid = struct.unpack_from("<I", val, 12)[0]
                            if npc_fid in npcs_by_fid:
                                addon_topic_npcs[cur_topic] = npc_fid
            if sctx_raw := subs.get(b"SCTX"):
                sctx_txt = E._zstr(sctx_raw)
                q_hits = {
                    sm.group(1).casefold()
                    for sm in _SETSTAGE_RE.finditer(sctx_txt)
                    if sm.group(1).casefold() in _QUEST_BY_EDID
                }
                if q_hits:
                    for am in _ADD_ITEM_RE.finditer(sctx_txt):
                        ed = am.group(1).casefold()
                        for qed in q_hits:
                            if ed in keys_by_edid:
                                info_keys[qed].add(ed)
                            elif ed in books_by_edid and "deed" in ed:
                                info_deeds[qed].add(ed)

    # Reverse interior door graph for same-building expansion.
    cell_doors_out: dict[int, list[tuple[int, int]]] = defaultdict(list)  # cell -> [(door_ref, dst_cell)]
    for dref, (src_cell, dst_ref) in door_links.items():
        if (dst_cell := ref_cell.get(dst_ref)) is not None and dst_cell != src_cell:
            cell_doors_out[src_cell].append((dref, dst_cell))

    homes: list[HomeRecord] = []
    protected_forms: set[str] = set()
    protected_names: set[str] = set()
    receipt_forms: set[str] = set()

    for spec in _QUESTS:
        qinfo = quest_records.get(spec.edid.casefold())
        if qinfo is None:
            continue
        q_form, q_full, q_scri, stage_blocks = qinfo
        stage_enables: dict[int, set[int]] = defaultdict(set)
        stage_disables: dict[int, set[int]] = defaultdict(set)
        owned_cell_ids: list[int] = []
        primary_cell: int | None = None
        owned_name = ""
        key_forms: set[str] = set()
        deed_forms: set[str] = set()
        player_factions: set[int] = {_PLAYER_FACTION}
        merchant_npc_fid = 0

        for stage_num, raw_sctx in stage_blocks:
            clean_lines = [ln.split(";", 1)[0] for ln in raw_sctx.splitlines()]
            sctx = "\n".join(clean_lines)
            for m in _RENAME_RE.finditer(sctx):
                cid = cell_by_edid.get(m.group(1).casefold())
                if cid is not None and cells.get(cid, ("", "", False, 0))[2]:
                    primary_cell = cid
                    owned_name = m.group(2).strip()
                    if cid not in owned_cell_ids:
                        owned_cell_ids.append(cid)
            for m in _CELL_OWN_RE.finditer(sctx):
                if m.group(2):
                    continue  # skip NPC-owned shops like Clarabella
                cid = cell_by_edid.get(m.group(1).casefold())
                if cid is not None and cells.get(cid, ("", "", False, 0))[2]:
                    if cid not in owned_cell_ids:
                        owned_cell_ids.append(cid)
            if stage_num <= spec.owned_stage:
                for m in _ADD_ITEM_RE.finditer(sctx):
                    ed = m.group(1).casefold()
                    if ed in keys_by_edid:
                        fid, name = keys_by_edid[ed]
                        khex = P.fmt_id(fid)
                        key_forms.add(khex)
                        protected_forms.add(khex)
                        if name:
                            protected_names.add(name.casefold())
                    elif ed in books_by_edid and "deed" in ed:
                        fid, name = books_by_edid[ed]
                        dhex = P.fmt_id(fid)
                        deed_forms.add(dhex)
                        protected_forms.add(dhex)
                        if name:
                            protected_names.add(name.casefold())
                for m in _SET_FACTION_RE.finditer(sctx):
                    if int(m.group(2)) >= 0 and (ffid := factions_by_edid.get(m.group(1).casefold())):
                        player_factions.add(ffid)
            for m in _SET_OWN_RE.finditer(sctx):
                npc_ed = m.group(2).casefold()
                if npc_ed in npcs_by_edid and not merchant_npc_fid:
                    merchant_npc_fid = npcs_by_edid[npc_ed][0]
            for m in _ENABLE_RE.finditer(sctx):
                if (ref := ref_by_edid.get(m.group(1).casefold())) is not None:
                    stage_enables[stage_num].add(ref)
            for m in _DISABLE_RE.finditer(sctx):
                if (ref := ref_by_edid.get(m.group(1).casefold())) is not None:
                    stage_disables[stage_num].add(ref)
            for m in _ADD_TOPIC_RE.finditer(sctx):
                if (ted := m.group(1).casefold()) in addon_topic_npcs and not merchant_npc_fid:
                    merchant_npc_fid = addon_topic_npcs[ted]

        # Add keys/deeds granted via dialogue INFO result scripts (e.g. Benirus Manor).
        for ed in info_keys.get(spec.edid.casefold(), ()):
            fid, name = keys_by_edid[ed]
            khex = P.fmt_id(fid)
            key_forms.add(khex)
            protected_forms.add(khex)
            if name:
                protected_names.add(name.casefold())
        for ed in info_deeds.get(spec.edid.casefold(), ()):
            fid, name = books_by_edid[ed]
            dhex = P.fmt_id(fid)
            deed_forms.add(dhex)
            protected_forms.add(dhex)
            if name:
                protected_names.add(name.casefold())

        # Parse quest script for receipt -> enable-parent mappings, addons merchant, and stage enables.
        receipts_by_fid: dict[int, ReceiptSpec] = {}
        addons_cells: set[int] = set()
        if q_scri and q_scri in scpts:
            _, q_sctx = scpts[q_scri]
            for rec in _parse_quest_script_receipts(q_sctx, books_by_edid, ref_by_edid):
                receipts_by_fid[rec.form_id] = rec
            for line in q_sctx.splitlines():
                stripped = line.split(";", 1)[0].strip()
                if not stripped:
                    continue
                if m := _SET_OWN_RE.search(stripped):
                    npc_ed = m.group(2).casefold()
                    if npc_ed in npcs_by_edid and not merchant_npc_fid:
                        merchant_npc_fid = npcs_by_edid[npc_ed][0]
                    if (aref := ref_by_edid.get(m.group(1).casefold())) and (ac := ref_cell.get(aref)):
                        addons_cells.add(ac)
                if "addonsref.enable" in stripped.casefold():
                    tok = stripped.split(".", 1)[0].casefold()
                    if aref := ref_by_edid.get(tok):
                        if ac := ref_cell.get(aref):
                            addons_cells.add(ac)
                        if aref in ref_owner and not merchant_npc_fid and ref_owner[aref] in npcs_by_fid:
                            merchant_npc_fid = ref_owner[aref]
                elif m := _ENABLE_RE.search(stripped):
                    tok = m.group(1).casefold()
                    if "clutterparent" in tok and (ref := ref_by_edid.get(tok)) is not None:
                        stage_enables[spec.owned_stage].add(ref)

        # Merge item-script receipts (Battlehorn / Dunbarrow) and tie stage enables to them.
        for rec in book_receipts_by_quest.get(spec.edid.casefold(), ()):
            merged_enables = set(rec.enables)
            if rec.sets_stage is not None and rec.sets_stage != 100:
                merged_enables.update(stage_enables.get(rec.sets_stage, ()))
            if rec.form_id in receipts_by_fid:
                prev = receipts_by_fid[rec.form_id]
                merged_enables.update(prev.enables)
            if not merged_enables:
                continue  # skip non-furnishing quest notes (e.g. diary scraps)
            receipts_by_fid[rec.form_id] = ReceiptSpec(
                form_id=rec.form_id,
                name=rec.name,
                edid=rec.edid,
                kind=rec.kind,
                enables=frozenset(merged_enables),
                sets_stage=rec.sets_stage,
            )

        # Merchant info from AddonsRef owner / SetOwnership / AddTopic speaker.
        merchant_name = npcs_by_fid.get(merchant_npc_fid, "") if merchant_npc_fid else ""
        merchant_shop = ""
        merchant_cell_int: int | None = None
        merchant_cell_hex: str | None = None
        if merchant_npc_fid and (m_cid := npc_cell.get(merchant_npc_fid)) in cells:
            merchant_shop = cells[m_cid][1]
            merchant_cell_int = m_cid
            merchant_cell_hex = P.fmt_id(m_cid)
            addons_cells.add(m_cid)

        receipts = tuple(receipts_by_fid.values())
        for rec in receipts:
            rhex = P.fmt_id(rec.form_id)
            receipt_forms.add(rhex)
            protected_forms.add(rhex)
            if rec.name:
                protected_names.add(rec.name.casefold())

        # Collect building cells from owned cells, receipt parent cells, and linked interior siblings.
        seed_cells: set[int] = set(owned_cell_ids) - addons_cells
        for rec in receipts:
            for ref in rec.enables:
                rc = ref_cell.get(ref)
                if rc is not None and rc not in addons_cells and cells.get(rc, ("", "", False, 0))[2]:
                    seed_cells.add(rc)
        for st_refs in stage_enables.values():
            for ref in st_refs:
                rc = ref_cell.get(ref)
                if rc is not None and rc not in addons_cells and cells.get(rc, ("", "", False, 0))[2]:
                    c_ed = cells[rc][0].casefold()
                    if any(
                        k in c_ed
                        for k in ("house", "manor", "frostcrag", "battlehorn", "lairvile", "dunbarrow")
                    ):
                        seed_cells.add(rc)

        # Pick stem prefixes to safely expand multi-floor interiors without pulling unrelated dungeons.
        seed_stems = {_stem(cells[c][0]) for c in seed_cells if c in cells and cells[c][0]}
        all_cells: set[int] = set(seed_cells)
        frontier = list(seed_cells)
        while frontier:
            cur_c = frontier.pop()
            for _, dst_c in cell_doors_out.get(cur_c, ()):
                if dst_c in all_cells or dst_c in addons_cells or dst_c not in cells:
                    continue
                d_ed, d_full, d_int, d_own = cells[dst_c]
                if not d_int or "dummy" in f"{d_ed} {d_full}".casefold():
                    continue
                if d_own and d_own not in ({_PLAYER_REF} | player_factions):
                    continue
                if _prefix_match(d_ed, seed_stems):
                    all_cells.add(dst_c)
                    frontier.append(dst_c)

        # Also add DLC sibling interiors sharing the exact stem (e.g. Battlehorn towers, Deepscorn wings).
        for cid, (c_ed, c_full, c_int, c_own) in cells.items():
            if not c_int or cid in all_cells or cid in addons_cells:
                continue
            if c_own and c_own not in ({_PLAYER_REF} | player_factions):
                continue
            low_both = f"{c_ed} {c_full}".casefold()
            if any(tok in low_both for tok in ("dummy", "exterior", "clarabella")):
                continue
            if any(c_ed.casefold().startswith(stem) for stem in seed_stems if len(stem) >= 8):
                all_cells.add(cid)

        # Remove dummy cells and the merchant's shop cell.
        all_cells = {
            c for c in all_cells
            if c in cells
            and c != merchant_cell_int
            and c not in addons_cells
            and "dummy" not in f"{cells[c][0]} {cells[c][1]}".casefold()
        }
        if not all_cells:
            continue

        if primary_cell is None or primary_cell not in all_cells:
            city_match = [
                c for c in sorted(all_cells)
                if cells[c][1].casefold() == spec.city.casefold()
            ]
            ext_cells = [
                c for c in sorted(all_cells)
                if any(not cells.get(dst, ("", "", True, 0))[2] for _, dst in cell_doors_out.get(c, ()))
            ]
            primary_cell = (
                city_match[0] if city_match else (ext_cells[0] if ext_cells else sorted(all_cells)[0])
            )
        ordered_cells = (primary_cell, *sorted(c for c in all_cells if c != primary_cell))
        cell_hexes = tuple(P.fmt_id(c) for c in ordered_cells)

        if not owned_name:
            owned_name = cells[primary_cell][1] or q_full or spec.city
            if owned_name.casefold() in ("shack for sale", "house for sale"):
                owned_name = f"My {spec.city} House"

        allowed_owners = {_PLAYER_REF} | player_factions
        containers = tuple(
            info
            for c in ordered_cells
            for info in cont_refs_by_cell.get(c, ())
            if not info.owner or info.owner in allowed_owners
        )
        beds = tuple(
            info
            for c in ordered_cells
            for info in bed_refs_by_cell.get(c, ())
            if not info.owner or info.owner in allowed_owners
        )

        # Record interior door edges into each non-primary cell so XESP-gated sub-cells stay locked off.
        entry_doors: dict[str, tuple[tuple[str, int], ...]] = {}
        for c in ordered_cells[1:]:
            incoming: list[tuple[str, int]] = []
            for src_c in ordered_cells:
                if src_c == c:
                    continue
                for dref, dst_c in cell_doors_out.get(src_c, ()):
                    if dst_c == c:
                        incoming.append((P.fmt_id(src_c), dref))
            if incoming:
                entry_doors[P.fmt_id(c)] = tuple(incoming)

        homes.append(HomeRecord(
            home_id=spec.edid.casefold(),
            quest_edid=spec.edid,
            quest_form=q_form,
            city=spec.city,
            location=spec.location_hint,
            owned_name=owned_name,
            owned_stage=spec.owned_stage,
            visited_stage=spec.visited_stage,
            safe_stage=spec.safe_stage,
            furnished_stage=spec.furnished_stage,
            cells=cell_hexes,
            key_forms=frozenset(key_forms),
            deed_forms=frozenset(deed_forms),
            player_factions=frozenset(player_factions),
            receipts=receipts,
            stage_enables={k: frozenset(v) for k, v in stage_enables.items()},
            stage_disables={k: frozenset(v) for k, v in stage_disables.items()},
            merchant_name=merchant_name,
            merchant_shop=merchant_shop,
            merchant_cell=merchant_cell_hex,
            containers=containers,
            beds=beds,
            xesp_map={
                ref: xesp_map[ref]
                for c in ordered_cells
                for ref in (
                    *(r.ref for r in cont_refs_by_cell.get(c, ())),
                    *(r.ref for r in bed_refs_by_cell.get(c, ())),
                    *(dref for dref, _ in cell_doors_out.get(c, ())),
                )
                if ref in xesp_map
            },
            disabled_refs=frozenset(
                ref for ref in ref_disabled if ref_cell.get(ref) in all_cells or ref in {
                    p for rec in receipts for p in rec.enables
                }
            ),
            cell_entry_doors=entry_doors,
        ))

    by_cell: dict[str, list[HomeRecord]] = defaultdict(list)
    for home in homes:
        for cid in home.cells:
            by_cell[cid].append(home)
    return Catalog(
        homes=tuple(homes),
        by_home_id={h.home_id: h for h in homes},
        by_cell={cid: tuple(rows) for cid, rows in by_cell.items()},
        protected_forms=frozenset(protected_forms),
        protected_names=frozenset(protected_names),
        receipt_forms=frozenset(receipt_forms),
    )


def load(master: Path, plugins: E.Plugins = None) -> Catalog:
    """Load the cached player-housing catalog for the given master and active plugins."""
    return _catalog(*E.active(Path(master), plugins))


def _session_catalog(session: Any) -> Catalog | None:
    if (kept := getattr(session, "housing", None)) is not None:
        return kept  # read before the game runs: it takes five seconds
    cfg = getattr(session, "cfg", None)
    game_dir = getattr(cfg, "game_dir", None) if cfg is not None else None
    if game_dir is None:
        return None
    esm = Path(game_dir) / "Data" / "Oblivion.esm"
    if not esm.is_file():
        return None
    try:
        return load(esm, getattr(session, "plugins", None))
    except (OSError, ValueError):
        return None


def _carried_ids(session: Any, obs: Mapping[str, Any] | None = None) -> set[str]:
    cur = obs if isinstance(obs, Mapping) else (getattr(session, "cur", None) or {})
    inv = cur.get("possessions") or {}
    out: set[str] = set()
    for row in inv.get("items") or ():
        if isinstance(row, Mapping) and (row.get("count") or 0) > 0:
            if fid := _norm_id(row.get("id")):
                out.add(fid)
    return out


def sync_receipts(session: Any, obs: Mapping[str, Any] | None = None) -> set[str]:
    """Persist any carried housing receipt FormIDs inside `ledger(session)["housing_receipts"]`."""
    cat = _session_catalog(session)
    store = ledger(session)
    existing = {fid for item in (store.get("housing_receipts") or ()) if (fid := _norm_id(item))}
    if cat is None:
        return existing
    found = _carried_ids(session, obs) & cat.receipt_forms
    if found - existing:
        merged = sorted(existing | found)
        store["housing_receipts"] = merged
        return set(merged)
    return existing


def _ref_active(
    ref: int,
    active_parents: set[int],
    disabled_parents: set[int],
    home: HomeRecord,
    _seen: set[int] | None = None,
) -> bool:
    if ref in disabled_parents:
        return False
    if ref in active_parents:
        return True
    seen = set() if _seen is None else _seen
    if ref in seen:
        return False
    seen.add(ref)
    if (pair := home.xesp_map.get(ref)) is not None:
        parent, opposite = pair
        parent_on = _ref_active(parent, active_parents, disabled_parents, home, seen)
        return (not parent_on) if opposite else parent_on
    return ref not in home.disabled_refs


def _home_state(
    home: HomeRecord,
    stages: Mapping[int, int],
    progress: Mapping[int, tuple[frozenset[int], dict[int, float]]],
    closed: set[int],
    carried_and_seen: set[str],
    cur_cell: str | None,
) -> dict[str, Any]:
    stage = stages.get(home.quest_form)
    done_stages = set(progress.get(home.quest_form, (frozenset(), {}))[0])
    if stage is not None:
        done_stages.add(stage)
    is_closed = home.quest_form in closed
    has_key = bool(home.key_forms & carried_and_seen)
    has_deed = bool(home.deed_forms & carried_and_seen)
    owned = (
        is_closed
        or (stage is not None and stage >= home.owned_stage)
        or any(s >= home.owned_stage for s in done_stages)
        or ((stage is None or stage >= home.owned_stage) and (has_key or has_deed))
    )
    if is_closed and home.furnished_stage is not None:
        effective_stage = home.furnished_stage
    elif stage is not None:
        effective_stage = stage
    elif done_stages:
        effective_stage = max(done_stages)
    else:
        effective_stage = home.owned_stage if owned else 0

    safe = owned and (is_closed or effective_stage >= home.safe_stage)
    visited = owned and (
        is_closed
        or effective_stage >= home.visited_stage
        or any(s >= home.visited_stage for s in done_stages)
        or (cur_cell is not None and cur_cell in home.cells)
    )
    furnished_all = owned and home.furnished_stage is not None and (
        is_closed or effective_stage >= home.furnished_stage
    )
    haunted = owned and not safe and home.safe_stage > home.owned_stage

    active_parents: set[int] = set()
    disabled_parents: set[int] = set()
    if owned:
        reached = set(done_stages)
        if is_closed and home.furnished_stage is not None:
            reached.add(home.furnished_stage)
        if effective_stage:
            reached.add(effective_stage)
        for st_num in sorted(reached):
            if st_num > effective_stage and not is_closed:
                continue
            disabled_parents.update(home.stage_disables.get(st_num, ()))
            active_parents.update(home.stage_enables.get(st_num, ()))
        for rec in home.receipts:
            rhex = P.fmt_id(rec.form_id)
            if furnished_all or rhex in carried_and_seen or (
                rec.sets_stage is not None and rec.sets_stage in done_stages
            ):
                active_parents.update(rec.enables)

    # Check if every interior entry door to a sub-cell is still disabled by XESP.
    blocked_cells: set[str] = set()
    for sub_cell, doors in home.cell_entry_doors.items():
        if not any(_ref_active(dref, active_parents, disabled_parents, home) for _, dref in doors):
            blocked_cells.add(sub_cell)

    containers: list[HomeContainer] = []
    beds: set[str] = set()
    if safe:
        for info in home.containers:
            chex = P.fmt_id(info.cell)
            if chex in blocked_cells:
                continue
            if _ref_active(info.ref, active_parents, disabled_parents, home):
                containers.append(HomeContainer(
                    ref=P.fmt_id(info.ref),
                    base=P.fmt_id(info.base),
                    cell=chex,
                    name=info.name,
                    home_id=home.home_id,
                    home_name=home.owned_name,
                    city=home.city,
                    location=home.location,
                    priority=info.priority,
                ))
        containers.sort(key=lambda c: (c.priority, c.cell != home.cells[0], c.ref))
        for info in home.beds:
            chex = P.fmt_id(info.cell)
            if chex in blocked_cells:
                continue
            if _ref_active(info.ref, active_parents, disabled_parents, home):
                beds.add(P.fmt_id(info.ref))

    has_storage = bool(containers)
    has_bed = bool(beds)
    if haunted:
        stage_state = "haunted_until_cleared"
    elif not visited:
        stage_state = "visit_first"
    elif has_storage:
        stage_state = "ready"
    else:
        stage_state = "unfurnished"

    priority: list[str] = []
    if owned and not haunted and home.merchant_name:
        if not has_storage and any(r.kind == "storage" for r in home.receipts):
            priority.append("Storage Area")

    return {
        "home_id": home.home_id,
        "name": home.owned_name,
        "city": home.city,
        "location": home.location,
        "cells": list(home.cells),
        "owned": owned,
        "safe": safe,
        "stage": effective_stage,
        "stage_state": stage_state,
        "has_storage": has_storage,
        "has_bed": has_bed,
        "entrance_query": home.owned_name,
        "furnishing_merchant": home.merchant_name or None,
        "merchant_shop": home.merchant_shop or None,
        "merchant_cell": home.merchant_cell,
        "priority_upgrades": priority,
        "containers": containers,
        "beds": beds,
    }


def _quest_snapshot(session: Any) -> tuple[
    dict[int, int],
    dict[int, tuple[frozenset[int], dict[int, float]]],
    set[int],
]:
    try:
        stages = dict(quest_log.stages_now(session) or {})
    except Exception:  # noqa: BLE001 - mock sessions in unit tests may lack catalog/journal
        stages = {}
    try:
        progress = dict(quest_log.progress_now(session) or {})
    except Exception:  # noqa: BLE001
        progress = {}
    try:
        closed = set(quest_log.over(session) or ())
    except Exception:  # noqa: BLE001
        closed = set()
    return stages, progress, closed


def _evaluate_all(session: Any, obs: Mapping[str, Any] | None = None) -> list[dict[str, Any]]:
    cat = _session_catalog(session)
    if cat is None:
        return []
    cur = obs if isinstance(obs, Mapping) else (getattr(session, "cur", None) or {})
    cur_cell = _norm_id(cur.get("cell_id"))
    carried_and_seen = _carried_ids(session, cur) | sync_receipts(session, cur)
    stages, progress, closed = _quest_snapshot(session)
    rows = [
        _home_state(home, stages, progress, closed, carried_and_seen, cur_cell)
        for home in cat.homes
    ]
    if any(r["owned"] and r["has_storage"] for r in rows):
        for r in rows:
            r["priority_upgrades"] = []
    return rows


def status(session: Any, obs: Mapping[str, Any] | None = None) -> list[dict[str, Any]]:
    """Return live state for every owned player home."""
    return [row for row in _evaluate_all(session, obs) if row["owned"]]


def brief(session: Any, obs: Mapping[str, Any] | None = None) -> list[dict[str, Any]]:
    """Compact summary of owned homes for planning prompts."""
    return [
        {
            "name": row["name"],
            "city": row["city"],
            "location": row["location"],
            "cells": row["cells"],
            "stage_state": row["stage_state"],
            "has_storage": row["has_storage"],
            "has_bed": row["has_bed"],
            "entrance_query": row["entrance_query"],
            **({"furnishing_merchant": row["furnishing_merchant"]} if row["furnishing_merchant"] else {}),
            **({"priority_upgrades": row["priority_upgrades"]} if row["priority_upgrades"] else {}),
        }
        for row in status(session, obs)
    ]


def owns_cell(session: Any, cell_id: str) -> bool:
    """True when `cell_id` belongs to a player home that the character currently owns."""
    cid = _norm_id(cell_id)
    if not cid:
        return False
    return any(cid in row["cells"] for row in status(session))


def active_containers(session: Any) -> dict[str, HomeContainer]:
    """Enabled, non-respawning, unscripted, unlocked containers in owned safe player homes."""
    out: dict[str, HomeContainer] = {}
    for row in status(session):
        for hc in row["containers"]:
            out[hc.ref] = hc
    return out


def active_beds(session: Any) -> set[str]:
    """Enabled bed reference IDs inside owned safe player homes."""
    out: set[str] = set()
    for row in status(session):
        out.update(row["beds"])
    return out


def protected_items(session: Any) -> set[str]:
    """FormIDs of house keys, deeds, and furnishing receipts that must never be deposited."""
    cat = _session_catalog(session)
    return set(cat.protected_forms) if cat is not None else set()


def protected_names(session: Any) -> set[str]:
    """Lowercase item names of house keys, deeds, and furnishing receipts."""
    cat = _session_catalog(session)
    return set(cat.protected_names) if cat is not None else set()


def _home_matches(row: Mapping[str, Any], query_norm: str) -> bool:
    """Only the whole name or "house in <city>". "Bravil" and "Castle Bravil" are never her house there."""
    if query_norm in _STASH_QUERIES:
        return bool(row["has_storage"])
    if query_norm in _GENERIC_QUERIES:
        return True
    name = _norm_words(row["name"])
    short = name.removesuffix(" my house")
    city = _norm_words(row["city"])
    if query_norm in (name, short) or short.startswith(city) and query_norm == city:
        return True
    asked = " ".join(w for w in query_norm.removeprefix("my ").split() if w != "the")
    if query_norm.startswith("my ") and asked in short.split():
        return True  # "my castle"
    return any(
        asked in (f"{place} {kind}", f"{kind} in {place}", f"{kind} at {place}")
        for place in {city, *map(_norm_words, str(row["location"]).split(",")), _norm_words(row["location"])}
        for kind in _KINDS
    )


def _distance_rank(
    session: Any,
    row: Mapping[str, Any],
    cur_cell: str | None,
    cur_region: str,
    cur_pos: Any,
    stops: list[str],
    *,
    prefer_storage: bool,
) -> tuple[Any, ...]:
    in_cell = bool(cur_cell and cur_cell in row["cells"])
    city_low = row["city"].casefold()
    in_city = bool(cur_region and city_low in cur_region.casefold())
    walk_cost = math.inf
    world = getattr(session, "world", None)
    if cur_cell and cur_pos and world is not None and callable(fn := getattr(world, "walks_to", None)):
        try:
            est = fn(cur_cell, cur_pos, row["cells"][0], None, stops)
        except Exception:  # noqa: BLE001
            est = None
        if est is not None and math.isfinite(est[0]):
            walk_cost = float(est[0])
    storage_key = 0 if (not prefer_storage or row["has_storage"]) else 1
    if in_cell:
        loc_key = 0
    elif in_city:
        loc_key = 1
    elif math.isfinite(walk_cost):
        loc_key = 2
    else:
        loc_key = 3
    return (storage_key, loc_key, walk_cost, row["name"])


def named(session: Any, query: str) -> list[str]:
    """Primary cell IDs of owned homes matching `query`, nearest first (`[]` when none is owned)."""
    q_norm = _norm_words(query)
    if not q_norm:
        return []
    owned = status(session)
    if not owned:
        return []
    matches = [row for row in owned if _home_matches(row, q_norm)]
    if not matches:
        return []
    cur = getattr(session, "cur", None) or {}
    cur_cell = _norm_id(cur.get("cell_id"))
    cur_pos = cur.get("pos")
    world = getattr(session, "world", None)
    cur_region = ""
    if cur_cell and world is not None and callable(fn := getattr(world, "region", None)):
        try:
            cur_region = str(fn(cur_cell) or "")
        except Exception:  # noqa: BLE001
            cur_region = ""
    stops = list(getattr(session, "discovered_stops", ()) or ())
    prefer_storage = q_norm in _STASH_QUERIES
    matches.sort(
        key=lambda row: _distance_rank(
            session, row, cur_cell, cur_region, cur_pos, stops, prefer_storage=prefer_storage
        )
    )
    return [row["cells"][0] for row in matches]


def meant(session: Any, query: str) -> str:
    """The name of her nearest home where the query means it ("my house"), else the query as it is."""
    asked = str(query or "").strip()
    way = "path to " if asked.casefold().startswith("path to ") else ""
    if not (cells := named(session, asked[len(way):])):
        return query
    place = getattr(getattr(session, "world", None), "place", None)
    return f"{way}{name}" if place and (name := place(cells[0])) else query


def shop_disambiguation(session: Any, obs: Mapping[str, Any] | None = None) -> str | None:
    """Warn when standing inside a furnishing merchant's shop instead of the player's owned home."""
    cur = obs if isinstance(obs, Mapping) else (getattr(session, "cur", None) or {})
    cur_cell = _norm_id(cur.get("cell_id"))
    if not cur_cell:
        return None
    for row in status(session, cur):
        if row["merchant_cell"] == cur_cell and row["merchant_shop"]:
            return (
                f"You are in {row['merchant_shop']} ({row['furnishing_merchant']}'s shop), "
                f"not your house. Your house is {row['name']} in {row['location']}: "
                f'leave the shop and travel to "{row["entrance_query"]}" '
                "(do not enter private doors here)."
            )
    return None


def premature_furnishing_buy(session: Any, item_query: str | None) -> str | None:
    """Return a reason when a furnishing purchase is requested before visiting the home once."""
    low = _norm_words(item_query or "")
    if not low or not any(
        tok in low
        for tok in (
            "area",
            "upgrade",
            "wall hangings",
            "racks assortment",
            "servants quarters",
            "alchemy lab",
            "wine cellar",
            "training room",
            "barracks",
            "bedroom",
        )
    ):
        return None
    cur = getattr(session, "cur", None) or {}
    cur_cell = _norm_id(cur.get("cell_id"))
    owned = status(session, cur)
    if cur_cell:
        at_shop = [row for row in owned if row["merchant_cell"] == cur_cell]
        if at_shop:
            target = next((row for row in at_shop if row["stage_state"] == "visit_first"), None)
            if not target:
                return None
            return (
                f"visit {target['name']} with your new key first (stage 10 -> 20) "
                f"before {target['furnishing_merchant']} stocks its furnishings"
            )
    visit_first = [row for row in owned if row["stage_state"] == "visit_first"]
    if not visit_first:
        return None
    city_hits = [row for row in visit_first if _norm_words(row["city"]) in low]
    target = (
        city_hits[0]
        if city_hits
        else (visit_first[0] if len(visit_first) == 1 and "house" in low else None)
    )
    if target is None:
        return None
    return (
        f"visit {target['name']} with your new key first (stage 10 -> 20) "
        f"before {target['furnishing_merchant']} stocks its furnishings"
    )


def unfurnished_reason(session: Any) -> str | None:
    """Explain why `stash` has no safe home container yet despite owning a home."""
    owned = status(session)
    if not owned:
        return None
    for state_name in ("visit_first", "unfurnished", "haunted_until_cleared"):
        hits = [row for row in owned if row["stage_state"] == state_name]
        if not hits:
            continue
        row = hits[0]
        if state_name == "visit_first":
            return (
                f"{row['name']} has no safe storage chest yet: visit it first and buy its "
                f"Storage Area from {row['furnishing_merchant']}"
            )
        if state_name == "unfurnished" and row["furnishing_merchant"]:
            return (
                f"{row['name']} has no safe storage chest yet: buy its Storage Area "
                f"from {row['furnishing_merchant']}"
            )
        if state_name == "haunted_until_cleared":
            return (
                f"{row['name']} is haunted until Where Spirits Have Lease reaches stage 110; "
                "its containers are not safe yet"
            )
    return None
