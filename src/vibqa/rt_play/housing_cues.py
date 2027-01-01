"""Player housing cues for `rt_play`: owned homes, shop disambiguation, and lifecycle checks (AI-1228).

Duck-types to `vibqa.play.housing` when merged, and provides a deterministic 12-home fallback (all 7 city
`House*` quests, Benirus Manor `MS02`, and the 4 DLC player homes) so `rt_play` can guide purchases,
furnishing order, shop exits, and storage immediately without waiting on `play/**` leases.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from vibqa.play import belongings, quest_log, stash
from vibqa.play import protocol as P

_FURNISHING_TOKENS = (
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


@dataclass(frozen=True)
class _HomeSpec:
    home_id: str
    city: str
    owned_name: str
    quest_form: int  # local 24-bit form ID when `plugin` is set, full form ID otherwise
    quest_title: str
    owned_stage: int
    visited_stage: int
    furnished_stage: int | None
    key_form: int | None
    master_cells: tuple[int, ...] = ()
    plugin_cells: tuple[int, ...] = ()
    merchant_name: str = ""
    merchant_shop: str = ""
    merchant_cell: int | None = None
    location_hint: str = ""
    storage_receipts: tuple[int, ...] = ()
    bed_receipts: tuple[int, ...] = ()
    plugin: str | None = None
    default_slot: int = 0
    deed_form: int | None = None
    haunted_until: int | None = None
    innate_storage_stage: int | None = None
    innate_bed_stage: int | None = None
    receipt_prefix: str = "House "


_HOMES: tuple[_HomeSpec, ...] = (
    _HomeSpec(
        home_id="imperial_city",
        city="Imperial City",
        owned_name="My Imperial City House",
        quest_form=0x00085485,
        quest_title="Buy a house in the Imperial City",
        owned_stage=10,
        visited_stage=20,
        furnished_stage=30,
        key_form=0x0005319E,
        master_cells=(0x000477C8,),
        merchant_name="Sergius Verus",
        merchant_shop="Three Brothers Trade Goods",
        merchant_cell=0x0002C165,
        location_hint="Imperial City, Waterfront",
        storage_receipts=(0x00092023,),
        innate_bed_stage=10,
    ),
    _HomeSpec(
        home_id="bravil",
        city="Bravil",
        owned_name="My Bravil House",
        quest_form=0x00085480,
        quest_title="Buying a house in Bravil",
        owned_stage=10,
        visited_stage=20,
        furnished_stage=30,
        key_form=0x0004ED80,
        master_cells=(0x0002FF48,),
        merchant_name="Nilawen",
        merchant_shop="The Fair Deal",
        merchant_cell=0x0002FF54,
        location_hint="Bravil",
        storage_receipts=(0x00090EB4,),
        innate_bed_stage=10,
    ),
    _HomeSpec(
        home_id="leyawiin",
        city="Leyawiin",
        owned_name="My Leyawiin House",
        quest_form=0x0008547F,
        quest_title="Buying a house in Leyawiin",
        owned_stage=10,
        visited_stage=20,
        furnished_stage=30,
        key_form=0x0004ED86,
        master_cells=(0x0003052C,),
        merchant_name="Gundalas",
        merchant_shop="Best Goods and Guarantees",
        merchant_cell=0x0003053A,
        location_hint="Leyawiin",
        storage_receipts=(0x000B1584,),
        bed_receipts=(0x000B1581,),
    ),
    _HomeSpec(
        home_id="bruma",
        city="Bruma",
        owned_name="My Bruma House",
        quest_form=0x00085481,
        quest_title="Buying a house in Bruma",
        owned_stage=10,
        visited_stage=20,
        furnished_stage=30,
        key_form=0x0004ED88,
        master_cells=(0x000302EA,),
        merchant_name="Suurootan",
        merchant_shop="Novaroma",
        merchant_cell=0x000302F2,
        location_hint="Bruma",
        storage_receipts=(0x000B1594, 0x000B158F),
        bed_receipts=(0x000B1593,),
    ),
    _HomeSpec(
        home_id="cheydinhal",
        city="Cheydinhal",
        owned_name="My Cheydinhal House",
        quest_form=0x00085483,
        quest_title="Buying a house in Cheydinhal",
        owned_stage=10,
        visited_stage=20,
        furnished_stage=30,
        key_form=0x0004ED87,
        master_cells=(0x00030423,),
        merchant_name="Borba gra-Uzgash",
        merchant_shop="Borba's Goods and Stores",
        merchant_cell=0x0003042A,
        location_hint="Cheydinhal",
        storage_receipts=(0x000B15B0,),
        bed_receipts=(0x000B15AD,),
    ),
    _HomeSpec(
        home_id="chorrol",
        city="Chorrol",
        owned_name="Arborwatch - My House",
        quest_form=0x00085482,
        quest_title="Buying a house in Chorrol",
        owned_stage=10,
        visited_stage=20,
        furnished_stage=30,
        key_form=0x0004ED8A,
        master_cells=(0x00000823, 0x00026057, 0x00026056),
        merchant_name="Seed-Neeus",
        merchant_shop="Northern Goods and Trade",
        merchant_cell=0x00000807,
        location_hint="Chorrol",
        storage_receipts=(0x000B15DA, 0x000B15DC),
        bed_receipts=(0x000B15DA,),
    ),
    _HomeSpec(
        home_id="skingrad",
        city="Skingrad",
        owned_name="Rosethorn Hall - My House",
        quest_form=0x00085484,
        quest_title="Buying a house in Skingrad",
        owned_stage=10,
        visited_stage=20,
        furnished_stage=30,
        key_form=0x0004ED89,
        master_cells=(0x00027D51, 0x00029075, 0x0002AD5A),
        merchant_name="Gunder",
        merchant_shop="Colovian Traders",
        merchant_cell=0x00027D5D,
        location_hint="Skingrad",
        storage_receipts=(0x000B162C,),
        bed_receipts=(0x000B1628,),
    ),
    _HomeSpec(
        home_id="anvil",
        city="Anvil",
        owned_name="Benirus Manor",
        quest_form=0x0003636F,
        quest_title="Where Spirits Have Lease",
        owned_stage=20,
        visited_stage=20,
        furnished_stage=110,
        key_form=0x00003A97,
        deed_form=0x0000A1BC,
        master_cells=(0x0001D35F, 0x000147B1),
        merchant_name="",
        merchant_shop="",
        merchant_cell=None,
        location_hint="Anvil",
        haunted_until=110,
        innate_storage_stage=110,
        innate_bed_stage=110,
        receipt_prefix="",
    ),
    _HomeSpec(
        home_id="frostcrag",
        city="Frostcrag Spire",
        owned_name="Frostcrag Spire",
        quest_form=0x000D53,
        quest_title="Frostcrag Spire",
        owned_stage=20,
        visited_stage=20,
        furnished_stage=None,
        key_form=0x000D50,
        master_cells=(0x0001540D, 0x00018093, 0x0001B836),
        merchant_name="Aurelinwae",
        merchant_shop="Mystic Emporium",
        merchant_cell=0x0002C163,
        location_hint="Jerall Mountains",
        storage_receipts=(0x000D5D, 0x000D5A),
        bed_receipts=(0x000D5A,),
        plugin="DLCFrostcrag.esp",
        default_slot=0x06,
        innate_storage_stage=20,
        receipt_prefix="Frostcrag ",
    ),
    _HomeSpec(
        home_id="battlehorn",
        city="Battlehorn Castle",
        owned_name="Battlehorn Castle",
        quest_form=0x00B089,
        quest_title="Battlehorn Castle",
        owned_stage=30,
        visited_stage=30,
        furnished_stage=None,
        key_form=None,
        plugin_cells=(0x001197, 0x004E10, 0x00125B, 0x00131F, 0x00868E, 0x012E16, 0x012EC7, 0x0133CA),
        merchant_name="Nilphas Omellian",
        merchant_shop="The Merchants Inn",
        merchant_cell=0x0002C171,
        location_hint="Colovian Highlands",
        bed_receipts=(0x00B097,),
        plugin="DLCBattlehornCastle.esp",
        default_slot=0x07,
        innate_storage_stage=30,
        innate_bed_stage=30,
        receipt_prefix="Battlehorn ",
    ),
    _HomeSpec(
        home_id="deepscorn",
        city="Deepscorn Hollow",
        owned_name="Deepscorn Hollow",
        quest_form=0x0041C4,
        quest_title="Deepscorn Hollow",
        owned_stage=20,
        visited_stage=20,
        furnished_stage=None,
        key_form=0x0046AD,
        plugin_cells=(0x000CE6, 0x0013C8, 0x00208F, 0x005A65),
        merchant_name="Rowley Eardwulf",
        merchant_shop="Wawnet Inn",
        merchant_cell=0x00031349,
        location_hint="Topal Bay",
        storage_receipts=(0x0046B1,),
        bed_receipts=(0x0046AE,),
        plugin="DLCVileLair.esp",
        default_slot=0x05,
        innate_storage_stage=20,
        receipt_prefix="Deepscorn ",
    ),
    _HomeSpec(
        home_id="dunbarrow",
        city="Dunbarrow Cove",
        owned_name="Dunbarrow Cove",
        quest_form=0x003E84,
        quest_title="Dunbarrow Cove",
        owned_stage=18,
        visited_stage=18,
        furnished_stage=None,
        key_form=None,
        master_cells=(0x0005D36A, 0x0003347A, 0x000C46F0),
        plugin_cells=(0x000CE6, 0x000D94, 0x00139D),
        merchant_name="Dahlia Rackham",
        merchant_shop="The Sea Tub Clarabella",
        merchant_cell=0x00094931,
        location_hint="Anvil",
        storage_receipts=(0x00BF4F,),
        bed_receipts=(0x00BF4F,),
        plugin="DLCThievesDen.esp",
        default_slot=0x09,
        innate_storage_stage=18,
        innate_bed_stage=18,
        receipt_prefix="Captain's Quarters",
    ),
)


def _play_housing() -> Any | None:
    try:
        from vibqa.play import housing  # type: ignore[import-not-found]
    except ImportError:
        return None
    return housing


def _plugin_slot(session: Any, plugin: str | None, default_slot: int) -> int | None:
    if not plugin:
        return 0
    plugins = getattr(session, "plugins", None)
    if not plugins:
        return default_slot
    names = [Path(p).name.casefold() for p in plugins]
    target = plugin.casefold()
    if target not in names:
        return None
    idx = names.index(target)
    return idx if names[0] == "oblivion.esm" else idx + 1


def _resolve_id(slot: int | None, raw: int | None, *, base_game: bool = False) -> str | None:
    if raw is None or slot is None:
        return None
    if base_game or raw > 0x00FFFFFF:
        return P.fmt_id(raw)
    return P.fmt_id((slot << 24) | (raw & 0x00FFFFFF))


def _cells_for(slot: int, spec: _HomeSpec) -> list[str]:
    out = [P.fmt_id(raw) for raw in spec.master_cells]
    for raw in spec.plugin_cells:
        if cid := _resolve_id(slot, raw):
            out.append(cid)
    return out


def _norm_hex(value: Any) -> str | None:
    n = value if type(value) is int else P.parse_hex_id(value)
    return P.fmt_id(n) if n and 0 < n <= 0xFFFFFFFF else None


def _carried_ids(session: Any, obs: Mapping[str, Any] | None) -> set[str]:
    inv = (obs or {}).get("possessions") or (getattr(session, "cur", None) or {}).get("possessions") or {}
    out: set[str] = set()
    for row in inv.get("items") or ():
        if isinstance(row, Mapping) and (row.get("count") or 0) > 0:
            if fid := _norm_hex(row.get("id")):
                out.add(fid)
    return out


def _seen_receipts(session: Any) -> set[str]:
    st = getattr(session, "_stash", None)
    if not isinstance(st, Mapping):
        return set()
    raw = st.get("housing_receipts") or ()
    return {fid for item in raw if (fid := _norm_hex(item))}


def _quest_state(session: Any) -> tuple[dict[int, int], set[int]]:
    try:
        stages = dict(quest_log.stages_now(session) or {})
    except Exception:  # noqa: BLE001 - mock sessions in unit tests may lack catalog/journal
        stages = {}
    try:
        closed = set(quest_log.over(session) or ())
    except Exception:  # noqa: BLE001
        closed = set()
    if not closed:
        done_titles = {str(t).casefold() for t in getattr(session, "completed_quests", ()) or ()}
        if done_titles:
            for spec in _HOMES:
                if spec.quest_title.casefold() in done_titles:
                    slot = _plugin_slot(session, spec.plugin, spec.default_slot)
                    if fid := _resolve_id(slot, spec.quest_form):
                        closed.add(int(fid, 16))
    return stages, closed


def _evaluate(session: Any, obs: Mapping[str, Any] | None = None) -> list[dict[str, Any]]:
    cur = obs if isinstance(obs, Mapping) else (getattr(session, "cur", None) or {})
    cur_cell = _norm_hex(cur.get("cell_id"))
    carried = _carried_ids(session, cur) | _seen_receipts(session)
    stages, closed = _quest_state(session)
    rows: list[dict[str, Any]] = []
    for spec in _HOMES:
        slot = _plugin_slot(session, spec.plugin, spec.default_slot)
        if slot is None:
            continue
        q_hex = _resolve_id(slot, spec.quest_form)
        q_int = int(q_hex, 16) if q_hex else None
        stage = stages.get(q_int) if q_int is not None else None
        is_closed = q_int in closed if q_int is not None else False
        key_hex = _resolve_id(slot, spec.key_form)
        deed_hex = _resolve_id(slot, spec.deed_form)
        cells = _cells_for(slot, spec)
        has_key = bool(key_hex and key_hex in carried)
        has_deed = bool(deed_hex and deed_hex in carried)
        owned = (
            is_closed
            or (stage is not None and stage >= spec.owned_stage)
            or ((stage is None or stage >= spec.owned_stage) and (has_key or has_deed))
        )
        if not owned:
            continue
        if is_closed and spec.furnished_stage is not None:
            effective_stage = spec.furnished_stage
        else:
            effective_stage = stage if stage is not None else spec.owned_stage
        visited = bool(
            is_closed
            or effective_stage >= spec.visited_stage
            or (cur_cell is not None and cur_cell in cells)
        )
        haunted = spec.haunted_until is not None and not is_closed and effective_stage < spec.haunted_until
        furnished_all = (
            spec.furnished_stage is not None
            and (is_closed or effective_stage >= spec.furnished_stage)
        )
        storage_ids = {cid for raw in spec.storage_receipts if (cid := _resolve_id(slot, raw))}
        bed_ids = {cid for raw in spec.bed_receipts if (cid := _resolve_id(slot, raw))}
        has_storage = not haunted and (
            furnished_all
            or bool(storage_ids & carried)
            or (
                spec.innate_storage_stage is not None
                and (is_closed or effective_stage >= spec.innate_storage_stage)
            )
        )
        has_bed = not haunted and (
            furnished_all
            or bool(bed_ids & carried)
            or (
                spec.innate_bed_stage is not None
                and (is_closed or effective_stage >= spec.innate_bed_stage)
            )
        )
        if haunted:
            stage_state = "haunted_until_cleared"
        elif not visited and effective_stage < spec.visited_stage:
            stage_state = "visit_first"
        elif has_storage:
            stage_state = "ready"
        else:
            stage_state = "unfurnished"
        priority: list[str] = []
        if not haunted and spec.merchant_name and not has_storage and storage_ids:
            priority.append("Storage Area")
        merchant_cell = P.fmt_id(spec.merchant_cell) if spec.merchant_cell else None
        rows.append({
            "home_id": spec.home_id,
            "name": spec.owned_name,
            "city": spec.city,
            "location": spec.location_hint,
            "cells": cells,
            "stage_state": stage_state,
            "stage": effective_stage,
            "has_storage": has_storage,
            "has_bed": has_bed,
            "entrance_query": spec.owned_name,
            "furnishing_merchant": spec.merchant_name or None,
            "merchant_shop": spec.merchant_shop or None,
            "merchant_cell": merchant_cell,
            "priority_upgrades": priority,
            "receipt_prefix": spec.receipt_prefix,
        })
    if any(r["has_storage"] for r in rows):
        for r in rows:
            r["priority_upgrades"] = []
    return rows


def evaluate(session: Any, obs: Mapping[str, Any] | None = None) -> list[dict[str, Any]]:
    """Pure saved-state evaluator across all 12 player homes (SavedJournal + plugins + inventory + stash)."""
    if (mod := _play_housing()) is not None and callable(fn := getattr(mod, "status", None)):
        if rows := fn(session, obs):
            return list(rows)
    return _evaluate(session, obs)


def homes_brief(session: Any, obs: Mapping[str, Any] | None = None) -> list[dict[str, Any]]:
    """Compact summary of owned player homes for PlannerMind (`your_homes`)."""
    if (mod := _play_housing()) is not None and callable(fn := getattr(mod, "brief", None)):
        if out := fn(session, obs):
            return list(out)
    rows = _evaluate(session, obs)
    return [
        {
            "name": r["name"],
            "city": r["city"],
            "location": r["location"],
            "cells": r["cells"],
            "stage_state": r["stage_state"],
            "has_storage": r["has_storage"],
            "has_bed": r["has_bed"],
            "entrance_query": r["entrance_query"],
            **({"furnishing_merchant": r["furnishing_merchant"]} if r["furnishing_merchant"] else {}),
            **({"priority_upgrades": r["priority_upgrades"]} if r["priority_upgrades"] else {}),
        }
        for r in rows
    ]


def shop_note(session: Any, obs: Mapping[str, Any] | None = None) -> str | None:
    """Warn when standing inside a furnishing merchant's shop instead of the player's house."""
    if (mod := _play_housing()) is not None and callable(fn := getattr(mod, "shop_disambiguation", None)):
        if note := fn(session, obs):
            return str(note)
    cur = obs if isinstance(obs, Mapping) else (getattr(session, "cur", None) or {})
    cur_cell = _norm_hex(cur.get("cell_id"))
    if not cur_cell:
        return None
    for home in _evaluate(session, cur):
        if home["merchant_cell"] == cur_cell:
            return (
                f"You are in {home['merchant_shop']} ({home['furnishing_merchant']}'s shop), "
                f"not your house. Your house is {home['name']} in {home['location']}: "
                f'leave the shop and travel to "{home["entrance_query"]}" '
                "(do not enter private doors here)."
            )
    return None


def _looks_like_furnishing(item_name: str) -> bool:
    low = " ".join(item_name.casefold().split())
    return bool(low) and any(tok in low for tok in _FURNISHING_TOKENS)


def premature_furnishing_reason(session: Any, item_name: str | None) -> str | None:
    """Explain why buying a house furnishing must wait until the player visits the house (stage 10->20)."""
    if (mod := _play_housing()) is not None and callable(
        fn := getattr(mod, "premature_furnishing_buy", None)
    ):
        if reason := fn(session, item_name):
            return str(reason)
    text = str(item_name or "").strip()
    if not text or not _looks_like_furnishing(text):
        return None
    low = " ".join(text.casefold().split())
    cur = getattr(session, "cur", None) or {}
    cur_cell = _norm_hex(cur.get("cell_id"))
    homes = _evaluate(session, cur)
    # Prefer the city matching the shop the player stands in so an already-visited city isn't blocked.
    if cur_cell:
        at_shop = [h for h in homes if h["merchant_cell"] == cur_cell]
        if at_shop:
            target = next((h for h in at_shop if h["stage_state"] == "visit_first"), None)
            if not target:
                return None
            return (
                f"visit {target['name']} with your new key first (stage 10 -> 20) "
                f"before {target['furnishing_merchant']} stocks its furnishings"
            )
    visit_first = [h for h in homes if h["stage_state"] == "visit_first"]
    if not visit_first:
        return None
    city_hits = [h for h in visit_first if h["city"].casefold() in low]
    if city_hits:
        target = city_hits[0]
    elif len(visit_first) == 1 and ("house" in low or any(
        h["receipt_prefix"] and h["receipt_prefix"].casefold().strip() in low for h in visit_first
    )):
        target = visit_first[0]
    else:
        return None
    return (
        f"visit {target['name']} with your new key first (stage 10 -> 20) "
        f"before {target['furnishing_merchant']} stocks its furnishings"
    )


def unfurnished_stash_reason(session: Any) -> str | None:
    """Actionable reason when `stash` has no safe container yet despite owning one or more homes."""
    homes = _evaluate(session)
    if not homes:
        return None
    haunted = [h for h in homes if h["stage_state"] == "haunted_until_cleared"]
    visit_first = [h for h in homes if h["stage_state"] == "visit_first"]
    unfurnished = [h for h in homes if h["stage_state"] == "unfurnished" and not h["has_storage"]]
    if visit_first:
        h = visit_first[0]
        return (
            f"{h['name']} has no safe storage chest yet: visit it first and buy its "
            f"Storage Area from {h['furnishing_merchant']}"
        )
    if unfurnished:
        h = unfurnished[0]
        return (
            f"{h['name']} has no safe storage chest yet: buy its Storage Area "
            f"from {h['furnishing_merchant']}"
        )
    if haunted:
        h = haunted[0]
        return (
            f"{h['name']} is haunted until Where Spirits Have Lease reaches stage 110; "
            "its containers are not safe yet"
        )
    return None


def has_sufficient_home(session: Any, obs: Mapping[str, Any] | None = None) -> bool:
    """True once the character owns at least one home with active safe storage."""
    return any(bool(row.get("has_storage")) for row in homes_brief(session, obs))


def has_any_home(session: Any, obs: Mapping[str, Any] | None = None) -> bool:
    """True once the character owns at least one player home."""
    return bool(evaluate(session, obs))


def meant_place(session: Any, query: Any) -> str:
    """Resolve generic home queries ('my house', 'home') via `play.housing.meant` when available."""
    text = str(query or "").strip()
    if not text:
        return ""
    if (mod := _play_housing()) is not None and callable(fn := getattr(mod, "meant", None)):
        out = fn(session, text)
        if isinstance(out, str) and out.strip():
            return out.strip()
    return text


def redundant_house_topic_reason(session: Any, topic: Any) -> str | None:
    """Refuse asking to buy a house once the character already owns one."""
    if " ".join(str(topic or "").casefold().split()) != "buy a house in town":
        return None
    if has_any_home(session):
        return "one house is enough: she already owns a home"
    return None


_CITY_HOUSE_TITLES = {spec.quest_title.casefold(): spec for spec in _HOMES[:7]}
_GOLD_RESERVE = 3000
_COSMETIC_TOKENS = (
    "dining",
    "sitting",
    "wall hangings",
    "racks",
    "reading",
    "study",
    "kitchen",
    "servants",
    "balcony",
    "upper hall",
    "den area",
    "dressing",
    "display case",
    "wine cellar",
    "barracks",
    "training room",
    "library",
    "alchemy lab",
)
_STORAGE_TOKENS = ("storage", "vault", "captain's quarters", "captains quarters")
_CHORROL_SHOP = "00000807"


def is_house_purchase_title(title: str | None) -> bool:
    """True when `title` is one of the 7 city house purchase/furnishing quests."""
    key = " ".join(str(title or "").casefold().split())
    return key in _CITY_HOUSE_TITLES


def is_optional_house_quest(session: Any, title: str | None) -> bool:
    """True when a city house quest should not bind commitment or be surfaced as a mandatory lead.

    Returns False only when that house is owned at stage 10 (`visit_first`), since visiting it once
    costs no gold. Stage-20 cosmetic furnishing quests never bind the player.
    """
    key = " ".join(str(title or "").casefold().split())
    spec = _CITY_HOUSE_TITLES.get(key)
    if spec is None:
        return False
    homes = evaluate(session)
    match = next(
        (
            h
            for h in homes
            if h.get("home_id") == spec.home_id or h.get("city") == spec.city
        ),
        None,
    )
    if match is not None:
        return match.get("stage_state") != "visit_first"
    return has_sufficient_home(session)


def unneeded_furnishing_reason(session: Any, item_name: str | None) -> str | None:
    """Skip cosmetic furnishings and low-gold duplicate storage purchases."""
    text = " ".join(str(item_name or "").casefold().split())
    if not text:
        return None
    has_prefix = any(
        text.startswith(p) or f" {p}" in text
        for p in ("house ", "frostcrag ", "battlehorn ", "deepscorn ")
    ) or "captain's quarters" in text or "captains quarters" in text
    if not has_prefix or not _looks_like_furnishing(text):
        return None
    cur = getattr(session, "cur", None) or {}
    cur_cell = _norm_hex(cur.get("cell_id"))
    is_storage = any(tok in text for tok in _STORAGE_TOKENS) or (
        cur_cell == _CHORROL_SHOP and ("bedroom" in text or "suite" in text)
    )
    if not is_storage:
        if any(tok in text for tok in (*_COSMETIC_TOKENS, "bedroom", "suite")):
            return (
                "one storage-ready home is enough: skip cosmetic furnishings "
                "and keep gold for gear, repairs and supplies"
            )
        return None
    if not has_sufficient_home(session):
        return None
    gold = belongings.gold_count(cur.get("possessions") or {})
    if gold is not None and gold < _GOLD_RESERVE:
        return (
            f"she already has a storage-ready home, and her gold is below "
            f"the {_GOLD_RESERVE} reserve"
        )
    return None


def stash_chore_cue(
    session: Any, obs: Mapping[str, Any] | None, seen: Mapping[str, Any]
) -> dict[str, Any] | None:
    """Return chore metadata for `moves._chores` when spare gear should be stored at home/stash."""
    if not isinstance(obs, Mapping) or seen.get("menu"):
        return None
    if seen.get("expedition_active") or seen.get("expedition"):
        return None
    if (seen.get("situation") or {}).get("hostiles"):
        return None
    if not stash.own(session) or not stash.next_step(session, obs, seen):
        return None
    from vibqa.play import market

    packing = market.packing(session)
    spare = market.to_store(session)
    total = sum(row[0] for row in spare)
    inv = obs.get("possessions") or {}
    cap = inv.get("carry_capacity", seen.get("carry_capacity"))
    weight = inv.get("carry_weight", seen.get("carry_weight"))
    low_room = (
        isinstance(cap, (int, float))
        and isinstance(weight, (int, float))
        and cap - weight < stash.MIN_SPARE
    )
    in_shop = bool(shop_note(session, obs))
    if not packing and not (total >= market.WORTH_STORING and (low_room or in_shop)):
        return None
    places = [
        str(row.get("place") or "").removeprefix("Near ").strip()
        for row in stash.own(session).values()
        if row.get("place") and row.get("place") != "Cyrodiil wilderness"
    ]
    step = stash.next_step(session, obs, seen) or {}
    where = str(step.get("query") or "").strip() or (places[0] if places else "your storage")
    items = ", ".join(row[1] for row in spare[:3]) or "spare gear"
    return {"where": where, "items": items, "weight": round(total, 1)}
