"""Expedition commitment, step-level departure checks, mechanical leave predicates, and v2 lineage state."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterable, Mapping, MutableMapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from vibqa.play.ui import memory as ui_memory

SCHEMA_VERSION = 2
KINDS = ("oblivion", "dungeon", "city_interior")
LEAVE_REASONS = ("journal", "needs_thing", "needs_hour", "too_strong", "no_way_left", "compass")
ASIDE_STEPS = frozenset({"repair", "loot", "gather", "brew", "buy", "sell", "heal", "recover_magicka"})
TOWN_GOALS = frozenset({
    "practice_weapon",
    "guilds",
    "hammers",
    "sell",
    "heal_spell",
    "shield_spell",
    "restoration",
    "level_up",
})
CHORE_GOALS = TOWN_GOALS | frozenset({
    "potions",
    "alchemy",
    "condition",
    "weight",
    "armor",
    "endurance",
    "strength",
    "willpower",
    "attributes",
})
CITIES = frozenset({
    "anvil",
    "bravil",
    "bruma",
    "cheydinhal",
    "chorrol",
    "imperial city",
    "kvatch",
    "leyawiin",
    "skingrad",
})
OUTSIDE_LANDS = (
    "cyrodiil",
    "tamriel",
    "the heartlands",
    "the great forest",
    "the west weald",
    "the gold coast",
    "the nibenay",
    "the jerall mountains",
    "the colovian highlands",
    "blackwood",
)
TOWN_VENUES = (
    "fighters guild",
    "mages guild",
    "market district",
    "general store",
    "smithy",
    "chapel",
)
CHORE_THINGS = (
    "practice weapon",
    "practice dagger",
    "practice blade",
    "weak weapon",
    "iron dagger",
    "rusty iron dagger",
)
Z_SHIFT_CLEAR = 120.0
MAX_REJECTIONS = 2
EMPTY_WAYS_REJECTIONS = 1
_HEX8 = frozenset("0123456789abcdefABCDEF")
_NON_SLUG = re.compile(r"[^a-z0-9]+")


def norm_cell(cell: Any) -> str:
    """Canonical cell identifier: 8-digit uppercase hex for FormIDs, stripped string otherwise."""
    if isinstance(cell, int) and not isinstance(cell, bool):
        return f"{cell:08X}"
    raw = str(cell or "").strip()
    if not raw:
        return ""
    has_prefix = raw.lower().startswith("0x")
    body = raw[2:] if has_prefix else raw
    if body and len(body) <= 8 and (has_prefix or len(body) == 8) and all(c in _HEX8 for c in body):
        return f"{int(body, 16):08X}"
    return raw


def quest_slug(title: str) -> str:
    """Stable lowercase slug for an open quest title."""
    slug = _NON_SLUG.sub("_", str(title or "").strip().casefold()).strip("_")
    return slug or "quest"


@dataclass(slots=True)
class Expedition:
    """Committed quest site (`Quest -> Expedition -> Plan`) keyed by `(quest_slug, root_cell)`."""

    quest: str
    entry: str
    kind: str
    root_cell: str
    origin_cell: str = ""
    region_cells: list[str] = field(default_factory=list)
    milestone: str = ""
    started_turn: int = 0
    started_hour: float | None = None
    rejections: int = 0
    last_reject_sig: str = ""
    paused_for: str | None = None

    def __post_init__(self) -> None:
        self.quest = str(self.quest or "").strip()
        self.entry = str(self.entry or "")
        self.kind = str(self.kind or "dungeon")
        if self.kind not in KINDS:
            self.kind = "dungeon"
        self.root_cell = norm_cell(self.root_cell)
        self.origin_cell = norm_cell(self.origin_cell)
        ordered: list[str] = []
        seen: set[str] = set()
        for raw in (self.root_cell, *(self.region_cells or ())):
            cid = norm_cell(raw)
            if cid and cid not in seen:
                seen.add(cid)
                ordered.append(cid)
        self.region_cells = ordered
        self.milestone = str(self.milestone or "")
        self.started_turn = int(self.started_turn or 0)
        self.started_hour = float(self.started_hour) if isinstance(self.started_hour, int | float) else None
        self.rejections = max(0, int(self.rejections or 0))
        self.last_reject_sig = str(self.last_reject_sig or "")
        self.paused_for = str(self.paused_for) if self.paused_for else None

    @property
    def id(self) -> str:
        return f"{quest_slug(self.quest)}:{self.root_cell}"

    def note_cell(self, cell_id: Any) -> bool:
        """Record a visited or linked cell inside this expedition region."""
        cid = norm_cell(cell_id)
        if not cid or cid in self.region_cells:
            return False
        self.region_cells.append(cid)
        return True

    def evidence_sig(self, untried_ways: Sequence[str] = (), *, extra: str = "") -> str:
        """Signature of open ways and site progress since the last rejected departure."""
        payload = {
            "quest": self.quest,
            "entry": self.entry,
            "milestone": self.milestone,
            "region": sorted(set(self.region_cells)),
            "untried": sorted({str(w).strip() for w in untried_ways if str(w).strip()}),
            "extra": str(extra or ""),
        }
        return json.dumps(payload, sort_keys=True, separators=(",", ":"))

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "quest": self.quest,
            "entry": self.entry,
            "kind": self.kind,
            "root_cell": self.root_cell,
            "origin_cell": self.origin_cell,
            "region_cells": list(self.region_cells),
            "milestone": self.milestone,
            "started_turn": self.started_turn,
            "started_hour": self.started_hour,
            "rejections": self.rejections,
            "last_reject_sig": self.last_reject_sig,
            "paused_for": self.paused_for,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | None) -> Expedition | None:
        if not isinstance(data, Mapping):
            return None
        quest = str(data.get("quest") or "").strip()
        root_cell = norm_cell(data.get("root_cell"))
        if not quest or not root_cell:
            return None
        region_raw = data.get("region_cells")
        region = list(region_raw) if isinstance(region_raw, list | tuple | set) else []
        return cls(
            quest=quest,
            entry=str(data.get("entry") or ""),
            kind=str(data.get("kind") or "dungeon"),
            root_cell=root_cell,
            origin_cell=norm_cell(data.get("origin_cell")),
            region_cells=region,
            milestone=str(data.get("milestone") or ""),
            started_turn=int(data.get("started_turn") or 0),
            started_hour=data.get("started_hour"),
            rejections=int(data.get("rejections") or 0),
            last_reject_sig=str(data.get("last_reject_sig") or ""),
            paused_for=str(data.get("paused_for")) if data.get("paused_for") else None,
        )


def load_ledger_expedition(state: Mapping[str, Any] | None) -> Expedition | None:
    if not isinstance(state, Mapping):
        return None
    raw = state.get("expedition")
    return Expedition.from_dict(raw) if isinstance(raw, Mapping) else None


def save_ledger_expedition(state: MutableMapping[str, Any], expedition: Expedition | None) -> None:
    if expedition is None:
        state.pop("expedition", None)
    else:
        state["expedition"] = expedition.to_dict()


def session_expedition(session: Any) -> Expedition | None:
    return load_ledger_expedition(ui_memory.ledger(session))


def store_session_expedition(session: Any, expedition: Expedition | None) -> None:
    save_ledger_expedition(ui_memory.ledger(session), expedition)


def dismiss_expedition(session: Any, expedition: Expedition) -> dict[str, Any]:
    """Record a surrendered or verified-left expedition so `_sync_expedition` does not re-acquire in place."""
    record = {
        "id": expedition.id,
        "quest": expedition.quest,
        "entry": expedition.entry,
        "kind": expedition.kind,
        "root_cell": expedition.root_cell,
        "region_cells": list(expedition.region_cells),
    }
    ui_memory.ledger(session)["dismissed_expedition"] = record
    return dict(record)


def load_dismissed_expedition(session: Any) -> dict[str, Any] | None:
    raw = ui_memory.ledger(session).get("dismissed_expedition")
    if not isinstance(raw, Mapping) or not raw.get("id") or not raw.get("quest"):
        return None
    cells = raw.get("region_cells")
    return {
        "id": str(raw["id"]),
        "quest": str(raw["quest"]),
        "entry": str(raw.get("entry") or ""),
        "kind": str(raw.get("kind") or ""),
        "root_cell": norm_cell(raw.get("root_cell")),
        "region_cells": [norm_cell(c) for c in (cells if isinstance(cells, list | tuple | set) else ()) if c],
    }


def clear_dismissed_expedition(session: Any) -> None:
    ui_memory.ledger(session).pop("dismissed_expedition", None)


def build_plan_state_row(
    *,
    strategy: str,
    goal: str | None,
    who: str,
    steps: list[dict[str, Any]],
    focus_state: Mapping[str, Any] | None = None,
    expedition: Expedition | Mapping[str, Any] | None = None,
    plan_quest: str | None = None,
    plan_turn: int | None = None,
    last_event: str | None = None,
) -> dict[str, Any]:
    """Build a `plan_state.jsonl` v2 payload preserving legacy top-level keys."""
    exp_dict = (
        expedition.to_dict()
        if isinstance(expedition, Expedition)
        else dict(expedition)
        if isinstance(expedition, Mapping)
        else None
    )
    return {
        "strategy": strategy,
        "goal": goal,
        "who": who,
        "steps": steps,
        "schema_version": SCHEMA_VERSION,
        "focus": dict(focus_state) if isinstance(focus_state, Mapping) else None,
        "expedition": exp_dict,
        "plan_quest": plan_quest,
        "plan_turn": plan_turn,
        "last_event": last_event,
    }


def _valid_state_row(row: Any, max_t: int) -> bool:
    if not isinstance(row, dict):
        return False
    version = row.get("schema_version")
    if version not in (None, 1, SCHEMA_VERSION):
        return False
    t = row.get("t")
    if not isinstance(t, int | float) or isinstance(t, bool) or t > max_t:
        return False
    return isinstance(row.get("steps"), list) and isinstance(row.get("strategy", ""), str)


def reverse_read_jsonl_up_to(
    path: Path,
    max_t: int,
    *,
    chunk_bytes: int = 65_536,
) -> dict[str, Any] | None:
    """Bounded reverse JSONL reader returning the last valid record with `t <= max_t`.

    Torn suffixes, malformed JSON lines, future turns (`t > max_t`), and unknown
    `schema_version` values are ignored without loading entire multi-hour logs into RAM.
    """
    if not path.is_file():
        return None
    step = max(16, int(chunk_bytes))
    try:
        with path.open("rb") as fh:
            fh.seek(0, os.SEEK_END)
            pos = fh.tell()
            carry = b""
            while pos > 0:
                read_len = min(step, pos)
                pos -= read_len
                fh.seek(pos)
                buf = fh.read(read_len) + carry
                lines = buf.split(b"\n")
                if pos > 0:
                    carry = lines[0]
                    check_lines = lines[1:]
                else:
                    carry = b""
                    check_lines = lines
                for raw in reversed(check_lines):
                    raw = raw.strip()
                    if not raw:
                        continue
                    try:
                        row = json.loads(raw.decode("utf-8"))
                    except (UnicodeDecodeError, ValueError):
                        continue
                    if _valid_state_row(row, max_t):
                        return row
    except OSError:
        return None
    return None


def _parse_node_cut(nid: str) -> tuple[str, int] | None:
    sid, sep, raw_t = str(nid or "").strip().rpartition("_t")
    if not sep or not sid or not raw_t.isdigit():
        return None
    return sid, int(raw_t)


def _load_node_meta(sessions_root: Path, nid: str) -> dict[str, Any] | None:
    meta_path = sessions_root / "_nodes" / nid / "node.json"
    if not meta_path.is_file():
        return None
    try:
        doc = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def iter_lineage_cuts(
    sessions_root: Path,
    from_node: str | None,
    *,
    max_ancestors: int = 64,
) -> list[tuple[str, int, str]]:
    """Return `[(session_id, cut_turn, node_id), ...]` walking strictly along `from_node` ancestry."""
    out: list[tuple[str, int, str]] = []
    seen_nodes: set[str] = set()
    cur = str(from_node or "").strip()
    while cur and not cur.startswith("seed:") and cur not in seen_nodes and len(out) < max_ancestors:
        seen_nodes.add(cur)
        meta = _load_node_meta(sessions_root, cur)
        sid_cut: tuple[str, int] | None = None
        if meta is not None:
            sid, turn = meta.get("session_id"), meta.get("turn")
            if isinstance(sid, str) and sid and isinstance(turn, int) and not isinstance(turn, bool):
                sid_cut = (sid, turn)
        if sid_cut is None:
            sid_cut = _parse_node_cut(cur)
        if sid_cut is not None:
            out.append((sid_cut[0], sid_cut[1], cur))
        parent = str(meta.get("parent") or "").strip() if meta is not None else ""
        cur = parent
    return out


def read_lineage_plan_state(
    sessions_root: Path,
    from_node: str | None,
    *,
    state_rel: str = "situation/plan_state.jsonl",
    max_ancestors: int = 64,
    chunk_bytes: int = 65_536,
) -> dict[str, Any] | None:
    """Resolve the most recent ancestor `plan_state.jsonl` snapshot fenced at `t <= cut`."""
    for sid, cut, _nid in iter_lineage_cuts(sessions_root, from_node, max_ancestors=max_ancestors):
        row = reverse_read_jsonl_up_to(
            sessions_root / sid / state_rel,
            cut,
            chunk_bytes=chunk_bytes,
        )
        if row is not None:
            return row
    return None


def _expedition_home_city(expedition: Expedition, session: Any = None) -> str:
    world = getattr(session, "world", None) if session is not None else None
    for cid in (expedition.root_cell, expedition.origin_cell):
        if not cid:
            continue
        if hasattr(world, "region"):
            reg = str(world.region(cid) or "").casefold()
            for city in CITIES:
                if city in reg:
                    return city
        low = cid.casefold()
        for city in CITIES:
            if city in low:
                return city
    return ""


def _query_city(query: str) -> str:
    low = " ".join(str(query or "").casefold().split())
    if not low:
        return ""
    if low in CITIES:
        return low
    for city in CITIES:
        if re.search(rf"\b{re.escape(city)}\b", low):
            return city
    return ""


def _local_quest_stash(session: Any, expedition: Expedition) -> bool:
    if session is None:
        return False
    stash_state = ui_memory.ledger(session)
    containers = stash_state.get("containers") if isinstance(stash_state, Mapping) else None
    if not isinstance(containers, Mapping):
        return False
    region = {norm_cell(c) for c in expedition.region_cells if c}
    for info in containers.values():
        if isinstance(info, Mapping) and norm_cell(info.get("cell")) in region and info.get("first"):
            return True
    return False


def step_leaves_expedition(
    reply: Any,
    expedition: Expedition | None,
    session: Any = None,
    *,
    journal: Mapping[str, str] | None = None,
) -> tuple[bool, str]:
    """Check `quest`, `goal`, AND `steps` to detect whether a plan leaves an active `Expedition`."""
    if expedition is None or not isinstance(reply, Mapping):
        return False, ""
    raw_quest = str(reply.get("quest") or "").strip()
    if not raw_quest:
        return True, "quest_omitted"
    if raw_quest.casefold() != expedition.quest.casefold():
        if journal:
            titles = {t.casefold(): t for t in journal}
            resolved = titles.get(raw_quest.casefold(), raw_quest)
        else:
            resolved = raw_quest
        if resolved.casefold() != expedition.quest.casefold():
            return True, f"quest_changed:{resolved}"

    goal = str(reply.get("goal") or "").strip().casefold()
    if goal in TOWN_GOALS:
        return True, f"town_goal:{goal}"

    region = {norm_cell(c) for c in expedition.region_cells if c}
    home_city = _expedition_home_city(expedition, session)
    world = getattr(session, "world", None) if session is not None else None

    steps = reply.get("steps")
    if not isinstance(steps, Sequence):
        return False, ""

    for row in steps:
        action = row.get("action") if isinstance(row, Mapping) else None
        if not isinstance(action, Mapping):
            continue
        kind = str(action.get("type") or "").strip()
        query = " ".join(str(action.get("query") or "").split())
        q_low = query.casefold()
        ref = str(action.get("ref") or "").strip()

        if kind == "fast_travel":
            return True, f"fast_travel:{query or 'map'}"
        if kind == "stash" and not _local_quest_stash(session, expedition):
            return True, "town_stash"
        if kind == "practice" and goal in CHORE_GOALS:
            return True, f"chore_step:{kind}"

        if kind == "go_to" and ref and world is not None:
            behind = world.behind(ref) if hasattr(world, "behind") else None
            if behind:
                dest_cell = norm_cell(behind[0])
                if dest_cell and dest_cell not in region:
                    if expedition.kind == "oblivion" and hasattr(world, "behind_gate"):
                        if not world.behind_gate(dest_cell):
                            return True, f"exit_oblivion:{ref}"
                    elif hasattr(world, "worldspace") and world.worldspace(dest_cell) is not None:
                        return True, f"exit_interior:{ref}"

        if kind == "travel" and q_low:
            target_city = _query_city(q_low)
            if expedition.kind == "oblivion":
                if target_city:
                    return True, f"travel_city_from_oblivion:{query}"
                if any(land in q_low for land in OUTSIDE_LANDS):
                    return True, f"travel_tamriel_from_oblivion:{query}"
                if any(venue in q_low for venue in TOWN_VENUES):
                    return True, f"travel_town_venue_from_oblivion:{query}"
                if q_low in ("bed", "oblivion gate", "return to cyrodiil", "exit gate"):
                    return True, f"travel_exit_from_oblivion:{query}"
            else:
                if target_city and home_city and target_city != home_city:
                    return True, f"travel_other_city:{query}"
                if q_low in CITIES:
                    return True, f"travel_outside_city:{query}"
                if q_low.startswith(("door to ", "exit to ")):
                    dest_label = q_low.split(" to ", 1)[1].strip()
                    if dest_label in CITIES or any(land in dest_label for land in OUTSIDE_LANDS):
                        return True, f"travel_exit_door:{query}"
                if q_low == "bed" and goal in CHORE_GOALS:
                    return True, "travel_bed_for_chore"
                if world is not None and hasattr(world, "in_town"):
                    hall = world.in_town(query)
                    if isinstance(hall, tuple) and len(hall) >= 2:
                        hall_cell = norm_cell(hall[1])
                        if hall_cell and region and hall_cell not in region:
                            return True, f"travel_other_building:{query}"

    return False, ""


def _item_in_region(about: str, expedition: Expedition | None, session: Any, obs: Mapping[str, Any]) -> bool:
    needle = about.strip().casefold()
    if not needle:
        return False
    for row in obs.get("nearby") or ():
        if isinstance(row, Mapping):
            name = str(row.get("name") or "").casefold()
            has = str(row.get("has") or "").casefold()
            if needle in name or needle in has:
                return True
    if session is not None and expedition is not None:
        region = {norm_cell(c) for c in expedition.region_cells if c}
        quest_things_mod = None
        try:
            from vibqa.play import quest_things as quest_things_mod
        except ImportError:
            quest_things_mod = None
        if quest_things_mod is not None and hasattr(quest_things_mod, "rows"):
            for row in quest_things_mod.rows(session, expedition.quest) or ():
                if isinstance(row, Mapping) and needle in str(row.get("name") or "").casefold():
                    if norm_cell(row.get("cell")) in region and not row.get("no_way"):
                        return True
    return False


_FOE_REACH = 1200.0
_BROAD_PLACES = CITIES | set(OUTSIDE_LANDS) | {"the wilds", "cyrodiil wilderness"}


def _int_level(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    raw = str(value).strip()
    if raw.isdigit():
        num = int(raw)
        return num if num > 0 else None
    return None


def career_losses(session: Any) -> list[dict[str, Any]]:
    """Return career death/loss rows from `session.opt.career["losses"]` (or `UiMemory.unsaved`)."""
    if session is None:
        return []
    opt = getattr(session, "opt", None)
    career_state = getattr(opt, "career", None)
    if isinstance(career_state, Mapping):
        rows = career_state.get("losses")
        if isinstance(rows, Sequence) and not isinstance(rows, str | bytes):
            return [dict(r) for r in rows if isinstance(r, Mapping)]
    mem = getattr(session, "ui_memory", None)
    unsaved = getattr(mem, "unsaved", None)
    if isinstance(unsaved, Mapping):
        fallback = unsaved.get("career_losses")
        if isinstance(fallback, Sequence) and not isinstance(fallback, str | bytes):
            return [dict(r) for r in fallback if isinstance(r, Mapping)]
    return []


def _collect_foes(session: Any, cur: Mapping[str, Any], prev: Mapping[str, Any]) -> dict[str, int]:
    from vibqa.play import protocol as P

    name_of = getattr(session, "name_of", lambda _r, _b: None)
    candidates: list[Mapping[str, Any]] = []
    for sample in (cur, prev):
        if not sample:
            continue
        parsed = P.nearby_raw(dict(sample))
        if parsed:
            candidates = parsed
            break
    if not candidates:
        for sample in (cur, prev):
            raw = sample.get("nearby") if isinstance(sample, Mapping) else None
            if isinstance(raw, Sequence) and not isinstance(raw, str | bytes) and raw:
                candidates = [r for r in raw if isinstance(r, Mapping)]
                break
    foes: dict[str, int] = {}
    for row in candidates:
        if not row.get("hostile") or row.get("dead"):
            continue
        dist = row.get("dist")
        if isinstance(dist, int | float) and dist > _FOE_REACH:
            continue
        name = name_of(row.get("ref"), row.get("base")) or row.get("name") or "someone"
        foes[str(name)] = foes.get(str(name), 0) + 1
    return foes


def record_death(
    session: Any,
    *,
    obs: Mapping[str, Any] | None = None,
    fallback_obs: Mapping[str, Any] | None = None,
    level: int | str | None = None,
    reason: str = "dead",
) -> dict[str, Any]:
    """Record an in-session death directly into the session's career `losses` list."""
    cur = obs if isinstance(obs, Mapping) else (getattr(session, "cur", None) or {})
    prev = fallback_obs if isinstance(fallback_obs, Mapping) else {}
    cell = norm_cell(cur.get("cell_id") or prev.get("cell_id")) or None
    world = getattr(session, "world", None)
    place = (
        (str(world.place(cell) or "") if cell and hasattr(world, "place") else "")
        or str(cur.get("place") or prev.get("place") or "")
        or None
    )
    lvl = _int_level(level) or _int_level((getattr(session, "saved_stats", None) or {}).get("level"))
    row: dict[str, Any] = {
        "cell": cell,
        "place": place,
        "foes": _collect_foes(session, cur, prev),
        "level": lvl,
        "reason": reason,
    }
    opt = getattr(session, "opt", None)
    if opt is not None:
        career_state = getattr(opt, "career", None)
        if not isinstance(career_state, dict):
            career_state = dict(career_state) if isinstance(career_state, Mapping) else {}
            opt.career = career_state
        existing = career_state.get("losses")
        if not isinstance(existing, list):
            existing = list(existing) if isinstance(existing, Sequence) and not isinstance(
                existing, str | bytes
            ) else []
            career_state["losses"] = existing
        existing.append(row)
    elif session is not None:
        bucket = ui_memory.ui_memory(session).unsaved.setdefault("career_losses", [])
        if isinstance(bucket, list):
            bucket.append(row)
    return row


def deaths_at(
    session: Any = None,
    *,
    cells: Iterable[Any] = (),
    quest: str | None = None,
    journal: Mapping[str, str] | None = None,
    entry: str = "",
    level: int | str | None = None,
    max_above: int = 1,
    same_region: bool = False,
    losses: Iterable[Mapping[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Career death rows matching `cells` (or where `quest` points) not outgrown by `max_above` levels."""
    rows = (
        [dict(r) for r in losses if isinstance(r, Mapping)]
        if losses is not None
        else career_losses(session)
    )
    if not rows:
        return []
    cur_lvl = _int_level(level)
    if cur_lvl is None and session is not None:
        cur_lvl = _int_level((getattr(session, "saved_stats", None) or {}).get("level"))
    if cur_lvl is None and session is not None:
        try:
            from vibqa.play import leveling

            cur_lvl = _int_level(leveling.current(session).get("level"))
        except Exception:
            cur_lvl = None

    target_cells = {c for raw in (cells or ()) if (c := norm_cell(raw))}
    q_title = str(quest or "").strip()
    q_entry = str(entry or "").strip()
    if q_title:
        if not q_entry and journal:
            q_entry = str(
                next((v for k, v in journal.items() if k.casefold() == q_title.casefold()), "") or ""
            ).strip()
        if not q_entry and session is not None:
            try:
                from vibqa.play import quest_log

                q_entry = str(
                    next(
                        (
                            v
                            for k, v in (quest_log.current(session) or {}).items()
                            if k.casefold() == q_title.casefold()
                        ),
                        "",
                    )
                    or ""
                ).strip()
            except Exception:
                q_entry = ""
        if session is not None:
            try:
                from vibqa.play import vision

                for spot in vision.where_it_goes_on(session, q_title.casefold()) or ():
                    if isinstance(spot, Mapping) and (cid := norm_cell(spot.get("cell"))):
                        target_cells.add(cid)
            except Exception:
                pass

    world = getattr(session, "world", None) if session is not None else None
    target_spaces: set[Any] = set()
    if hasattr(world, "site") and hasattr(world, "space_of"):
        for cid in target_cells:
            target_spaces.update(world.site(cid) or ())
    target_regions: set[str] = set()
    if same_region and hasattr(world, "region"):
        target_regions = {
            reg for cid in target_cells if (reg := str(world.region(cid) or "").strip())
        }
    entry_low = q_entry.casefold()

    out: list[dict[str, Any]] = []
    for row in rows:
        if row.get("alive") or row.get("reason") not in ("dead", "load_menu"):
            continue
        loss_lvl = _int_level(row.get("level"))
        if cur_lvl is not None and loss_lvl is not None and cur_lvl > loss_lvl + max_above:
            continue
        rc = norm_cell(row.get("cell"))
        matched = bool(rc and rc in target_cells)
        if not matched and rc and target_spaces and hasattr(world, "space_of"):
            matched = world.space_of(rc) in target_spaces
        if not matched and rc and target_regions and hasattr(world, "region"):
            matched = str(world.region(rc) or "").strip() in target_regions
        if not matched and entry_low:
            p_low = str(row.get("place") or "").strip().casefold()
            if (
                len(p_low) >= 4
                and p_low not in _BROAD_PLACES
                and re.search(rf"\b{re.escape(p_low)}\b", entry_low)
            ):
                matched = True
        if matched:
            out.append(row)
    return out


def sanitize_expedition_region(expedition: Expedition, world: Any) -> bool:
    """Drop foreign cells from a non-Oblivion expedition's region list outside `world.site(root_cell)`."""
    if expedition.kind == "oblivion" or not (hasattr(world, "site") and hasattr(world, "space_of")):
        return False
    site = world.site(expedition.root_cell)
    if not site:
        return False
    valid = [
        rc
        for rc in expedition.region_cells
        if rc == expedition.root_cell or world.space_of(rc) in site
    ]
    if valid != expedition.region_cells:
        expedition.region_cells = valid
        return True
    return False


def quest_goes_on_in_site(session: Any, quest: str, site: frozenset[Any] | set[Any]) -> bool | None:
    """Determine whether `quest` still has active work inside `site`, consulting QSTA targets when needed."""
    if session is None or not quest or not site:
        return None
    site_set = frozenset(site)
    try:
        from vibqa.play import afoot

        res = afoot.goes_on_in(session, quest, site_set)
    except Exception:
        res = None
    if isinstance(res, bool):
        return res

    world = getattr(session, "world", None)
    try:
        from vibqa.play import quest_spots, quest_things, quest_uses

        if hasattr(world, "same_space"):
            for row in quest_spots.in_here(session) or ():
                if (
                    isinstance(row, Mapping)
                    and str(row.get("name") or "").casefold() == quest.casefold()
                ):
                    return True
        if hasattr(world, "space_of"):
            for mod in (quest_things, quest_uses):
                for row in mod.rows(session, quest) or ():
                    if (
                        isinstance(row, Mapping)
                        and (cid := norm_cell(row.get("cell")))
                        and world.space_of(cid) in site_set
                    ):
                        return True
    except Exception:
        pass

    try:
        from vibqa.play import quest_targets, whereabouts
    except ImportError:
        return None

    form = next(
        (
            fid
            for fid, q_obj in (getattr(session, "quest_catalog", None) or {}).items()
            if str(getattr(q_obj, "title", "") or "").casefold() == quest.casefold()
        ),
        None,
    )
    if form is None or not hasattr(world, "space_of"):
        return None
    rows = (getattr(session, "quest_targets", None) or {}).get(form) or ()
    saved = quest_targets._progress(session, form)
    if not rows or saved is None:
        return None

    by_ref: dict[int, list[Any]] = {}
    for ref, asks in rows:
        by_ref.setdefault(ref, []).append(asks)

    try:
        tell = whereabouts.of(session)
    except Exception:
        tell = None

    def _target_space(ref: int) -> Any | None:
        if callable(tell):
            try:
                pl = tell(ref)
            except Exception:
                pl = None
            if (
                pl is not None
                and not getattr(pl, "gone", False)
                and isinstance(getattr(pl, "cell", None), int)
                and pl.cell
            ):
                return world.space_of(f"{pl.cell:08X}")
        rec = world._person_record(ref) if hasattr(world, "_person_record") else None
        if rec is None and isinstance(getattr(world, "_by_ref", None), Mapping):
            rec = world._by_ref.get(ref)
        if rec is not None and isinstance(getattr(rec, "cell", None), int) and rec.cell:
            return world.space_of(f"{rec.cell:08X}")
        return None

    active_in_site = False
    inactive_in_site = False
    active_count = 0
    active_all_located = True
    for ref, asks_group in by_ref.items():
        fin = quest_targets.finished_with(session, form, ref)
        active = (not fin) and any(
            quest_targets._all_met(asks, saved) is not False for asks in asks_group
        )
        sp = _target_space(ref)
        if active:
            active_count += 1
            if sp is None:
                active_all_located = False
            elif sp in site_set:
                active_in_site = True
        elif sp is not None and sp in site_set:
            inactive_in_site = True

    if active_in_site:
        return True
    if inactive_in_site:
        return False
    if active_count > 0 and active_all_located:
        return False
    return None


def expedition_milestone(session: Any, quest: str, entry: str) -> str:
    """Short milestone text for an expedition, preferring live targets on branching quests."""
    default = " ".join(str(entry or "").split()[:16])
    if session is None or not quest:
        return default
    found = next(
        (
            (fid, q_obj)
            for fid, q_obj in (getattr(session, "quest_catalog", None) or {}).items()
            if str(getattr(q_obj, "title", "") or "").casefold() == quest.casefold()
        ),
        None,
    )
    if found is None or not getattr(found[1], "branches", False):
        return default
    form, q_obj = found
    try:
        from vibqa.play import quest_targets

        how_text = quest_targets.how(session, quest)
    except Exception:
        how_text = None
    if isinstance(how_text, str) and how_text.startswith("It points at "):
        return " ".join(how_text.split()[:20])
    sj = getattr(session, "saved_journal", None)
    for fid, _st, item in (getattr(sj, "entries", None) or ()):
        if fid == form and 0 <= item < len(q_obj.entries) and (txt := q_obj.entries[item][1]):
            return " ".join(str(txt).split()[:16])
    return default


def verify_leave(
    leaves_spec: Any,
    expedition: Expedition | None,
    *,
    journal: Mapping[str, str] | None = None,
    journal_moved: bool = False,
    session: Any = None,
    obs: Mapping[str, Any] | None = None,
    untried_ways: Iterable[str] = (),
    lacks_item: bool | None = None,
    item_required: bool | None = None,
    item_in_region: bool | None = None,
    had_wait_later: bool = False,
    had_shut: bool = False,
    combat_deficit: bool = False,
    no_healing: bool = False,
    alignment_refused: bool = False,
    player_level: int | str | None = None,
    quest: str | None = None,
    losses: Iterable[Mapping[str, Any]] | None = None,
) -> tuple[bool, str]:
    """Mechanically verify a planner's `leaves` specification against game and session state."""
    if not isinstance(leaves_spec, Mapping):
        return False, "missing leaves specification"
    reason = str(leaves_spec.get("reason") or "").strip()
    about = " ".join(str(leaves_spec.get("about") or "").split())
    if reason not in LEAVE_REASONS:
        return False, f"invalid leave reason: {reason or 'none'}"

    cur_obs: Mapping[str, Any] = obs if isinstance(obs, Mapping) else (
        getattr(session, "cur", None) or {} if session is not None else {}
    )
    ways = [str(w).strip() for w in untried_ways if str(w).strip()]

    if reason == "journal":
        if journal_moved:
            return True, "journal entry moved"
        if expedition is not None and journal is not None:
            if expedition.quest not in journal or journal.get(expedition.quest) != expedition.entry:
                return True, "journal entry moved"
        return False, "journal entry has not moved"

    if reason == "needs_thing":
        if not about:
            return False, "needs_thing must name the missing item or key"
        low = about.casefold()
        if any(chore in low for chore in CHORE_THINGS) and item_required is not True:
            return False, f"{about} is a chore item, not a quest prerequisite"
        missing = lacks_item
        if missing is None and session is not None:
            try:
                from vibqa.play import belongings

                missing = bool(belongings.lacks(session, about))
            except Exception:
                missing = False
        if not missing:
            return False, f"{about} is already carried or not verified missing"
        in_region = (
            item_in_region
            if item_in_region is not None
            else _item_in_region(about, expedition, session, cur_obs)
        )
        if in_region:
            return False, f"{about} is available inside this expedition region"
        required = item_required
        if required is None:
            required = True
            if session is not None:
                try:
                    from vibqa.play import errands

                    pack_check = (
                        errands.in_the_pack(session, expedition.entry)
                        if expedition is not None and expedition.entry
                        else None
                    )
                    short_map = errands.short(session)
                    if pack_check is not None or short_map:
                        wanted_names = {
                            *(n.casefold() for n in (pack_check or {}).get("not_in_your_pack") or ()),
                            *(n.casefold() for n in short_map),
                        }
                        if wanted_names:
                            required = any(low in w or w in low for w in wanted_names)
                except Exception:
                    required = True
        if not required:
            return False, f"{about} is not required by the current quest stage or lock"
        return True, f"missing required {about}"

    if reason == "needs_hour":
        if had_wait_later or had_shut:
            return True, f"time or schedule gate verified ({about or 'later'})"
        target = cur_obs.get("target")
        if isinstance(target, Mapping) and (target.get("lock_prompt") or target.get("lock_note")):
            if cur_obs.get("trespassing"):
                return True, "trespassing or closed hours verified"
        if cur_obs.get("trespassing") or cur_obs.get("wait_blocked"):
            return True, "waiting in place is blocked here"
        return False, "no verified schedule or closed-door hour gate"

    if reason == "too_strong":
        lvl = player_level
        if lvl is None and session is not None:
            lvl = (getattr(session, "saved_stats", None) or {}).get("level")
        q_name = str(quest or (expedition.quest if expedition is not None else "") or "").strip()
        q_entry = expedition.entry if expedition is not None else ""
        if hits := deaths_at(
            session,
            cells=expedition.region_cells if expedition is not None else (),
            quest=q_name,
            journal=journal,
            entry=q_entry,
            level=lvl,
            max_above=1,
            losses=losses,
        ):
            last = hits[-1]
            where = str(last.get("place") or last.get("cell") or "this site")
            at_lvl = _int_level(last.get("level"))
            return True, f"died at {where}" + (f" at level {at_lvl}" if at_lvl is not None else "")
        if combat_deficit or no_healing:
            return True, "lethal combat deficit or no healing remaining"
        forecast = ((cur_obs.get("situation") or {}).get("exchange_forecast") or {}) if isinstance(
            cur_obs.get("situation"), Mapping
        ) else {}
        if isinstance(forecast, Mapping):
            rec = str(forecast.get("recommendation") or "").casefold()
            margin = forecast.get("survival_margin")
            if rec in ("retreat", "flee", "avoid") or (isinstance(margin, int | float) and margin < 0):
                return True, f"combat forecast unsafe ({rec or margin})"
        for row in cur_obs.get("nearby") or ():
            if isinstance(row, Mapping) and row.get("hostile") and row.get("killable") is False:
                return True, f"unkillable hostile present ({row.get('name') or row.get('ref')})"
        return False, "no verified lethal deficit, death at level, or healing exhaustion"

    if reason == "no_way_left":
        if ways:
            return False, f"not tried: {', '.join(ways[:4])}"
        return True, "all known ways in region exhausted"

    if reason == "compass":
        if alignment_refused:
            return True, f"moral compass restriction verified ({about or 'refused'})"
        target = cur_obs.get("target")
        if isinstance(target, Mapping) and target.get("crime_warning"):
            if session is None:
                return True, "crime warning on target"
            try:
                from vibqa.play import alignment

                if alignment.of(session).moral != "evil":
                    return True, "crime warning conflicts with character alignment"
            except Exception:
                return True, "crime warning on target"
        return False, "no moral compass or crime restriction blocks this objective"

    return False, "unverified leave reason"
