"""Expedition commitment, step-level departure checks, mechanical leave predicates, and v2 lineage state."""

from __future__ import annotations

import json
import math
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
    rested_quests: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a `plan_state.jsonl` v2 payload preserving legacy top-level keys."""
    exp_dict = (
        expedition.to_dict()
        if isinstance(expedition, Expedition)
        else dict(expedition)
        if isinstance(expedition, Mapping)
        else None
    )
    row: dict[str, Any] = {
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
    if rested_quests:
        row["rested_quests"] = dict(rested_quests)
    return row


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


_CELL_UNITS = 4096.0


def _xy(pos: Sequence[float] | None) -> tuple[float, float] | None:
    if not isinstance(pos, Sequence) or isinstance(pos, str | bytes) or len(pos) < 2:
        return None
    x, y = pos[0], pos[1]
    if isinstance(x, bool) or isinstance(y, bool):
        return None
    if not (isinstance(x, int | float) and isinstance(y, int | float)):
        return None
    fx, fy = float(x), float(y)
    return (fx, fy) if math.isfinite(fx) and math.isfinite(fy) else None


def _point_box_dist(px: float, py: float, x0: float, y0: float, x1: float, y1: float) -> float:
    dx = max(x0 - px, 0.0, px - x1)
    dy = max(y0 - py, 0.0, py - y1)
    return math.hypot(dx, dy)


def _point_seg_dist(
    px: float, py: float, ax: float, ay: float, bx: float, by: float
) -> float:
    vx, vy = bx - ax, by - ay
    denom = vx * vx + vy * vy
    if denom <= 0.0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / denom))
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))


def _seg_hits_box(
    ax: float, ay: float, bx: float, by: float, x0: float, y0: float, x1: float, y1: float
) -> bool:
    dx, dy = bx - ax, by - ay
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, ax - x0), (dx, x1 - ax), (-dy, ay - y0), (dy, y1 - ay)):
        if p == 0.0:
            if q < 0.0:
                return False
        else:
            r = q / p
            if p < 0.0:
                if r > t1:
                    return False
                if r > t0:
                    t0 = r
            else:
                if r < t0:
                    return False
                if r < t1:
                    t1 = r
    return t0 <= t1


def _exterior_grid_on_way(
    grid: tuple[int, int],
    start_xy: Sequence[float] | None,
    end_xy: Sequence[float] | None,
    reach: float = _CELL_UNITS,
) -> bool:
    """Whether walking from `start_xy` to `end_xy` passes within `reach` of exterior cell `grid`."""
    a, b = _xy(start_xy), _xy(end_xy)
    if a is None or b is None or reach < 0.0:
        return False
    ax, ay = a
    bx, by = b
    x0, y0 = grid[0] * _CELL_UNITS, grid[1] * _CELL_UNITS
    x1, y1 = x0 + _CELL_UNITS, y0 + _CELL_UNITS
    cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
    if (
        _point_box_dist(ax, ay, x0, y0, x1, y1) <= reach
        and (bx - ax) * (cx - ax) + (by - ay) * (cy - ay) <= 0.0
        and math.hypot(bx - cx, by - cy) > math.hypot(ax - cx, ay - cy)
    ):
        return False
    if _seg_hits_box(ax, ay, bx, by, x0, y0, x1, y1):
        return True
    dist = min(
        _point_box_dist(ax, ay, x0, y0, x1, y1),
        _point_box_dist(bx, by, x0, y0, x1, y1),
        _point_seg_dist(x0, y0, ax, ay, bx, by),
        _point_seg_dist(x1, y0, ax, ay, bx, by),
        _point_seg_dist(x0, y1, ax, ay, bx, by),
        _point_seg_dist(x1, y1, ax, ay, bx, by),
    )
    return dist <= reach


def _grid_box_gap(g1: tuple[int, int], g2: tuple[int, int]) -> float:
    return math.hypot(max(0, abs(g1[0] - g2[0]) - 1), max(0, abs(g1[1] - g2[1]) - 1)) * _CELL_UNITS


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
    way_cells: Iterable[Any] = (),
    origin_cell: Any = None,
    origin_pos: Sequence[float] | None = None,
    dest_points: Iterable[tuple[Any, Sequence[float] | None]] = (),
    way_reach: float = _CELL_UNITS,
) -> list[dict[str, Any]]:
    """Career death rows matching `cells`, where `quest` points, or along the way (AI-1194)."""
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
    route_cells = {c for raw in (way_cells or ()) if (c := norm_cell(raw))}
    walk_dests: list[tuple[str, Sequence[float] | None]] = [
        (nc, dpos)
        for dc, dpos in (dest_points or ())
        if (nc := norm_cell(dc))
    ]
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
                        for key in ("way_cells", "path_cells", "route_cells"):
                            raw_way = spot.get(key)
                            if isinstance(raw_way, list | tuple | set):
                                route_cells.update(
                                    wc for raw in raw_way if (wc := norm_cell(raw))
                                )
                        if origin_cell and origin_pos is not None and not route_cells:
                            walk_dests.append((cid, spot.get("pos")))
            except Exception:
                pass

    world = getattr(session, "world", None) if session is not None else None
    raw_cells = getattr(world, "_cells", None)
    cell_map = raw_cells if isinstance(raw_cells, Mapping) else None

    def _cell_info(cid: str) -> Any:
        if not cell_map or len(cid) != 8:
            return None
        try:
            return cell_map.get(int(cid, 16))
        except ValueError:
            return None

    target_spaces: set[Any] = set()
    if hasattr(world, "site") and hasattr(world, "space_of"):
        for cid in target_cells:
            target_spaces.update(world.site(cid) or ())
    target_regions: set[str] = set()
    if same_region and hasattr(world, "region"):
        target_regions = {
            reg for cid in target_cells if (reg := str(world.region(cid) or "").strip())
        }
    route_ext: list[tuple[Any, tuple[int, int]]] = []
    if route_cells and cell_map and way_reach >= 0.0:
        for cid in route_cells | target_cells:
            info = _cell_info(cid)
            if info is not None and getattr(info, "grid", None) is not None:
                route_ext.append((getattr(info, "world", None), tuple(info.grid)))
    orig_cid = norm_cell(origin_cell)
    orig_info = _cell_info(orig_cid) if (orig_cid and origin_pos is not None and not route_cells) else None
    orig_world = (
        getattr(orig_info, "world", None)
        if orig_info is not None and getattr(orig_info, "grid", None) is not None
        else None
    )
    entry_low = q_entry.casefold()

    out: list[dict[str, Any]] = []
    for row in rows:
        if row.get("alive") or row.get("reason") not in ("dead", "load_menu"):
            continue
        loss_lvl = _int_level(row.get("level"))
        if cur_lvl is not None and loss_lvl is not None and cur_lvl > loss_lvl + max_above:
            continue
        rc = norm_cell(row.get("cell"))
        matched = bool(rc and (rc in target_cells or rc in route_cells))
        if not matched and rc and target_spaces and hasattr(world, "space_of"):
            matched = world.space_of(rc) in target_spaces
        if not matched and rc and target_regions and hasattr(world, "region"):
            matched = str(world.region(rc) or "").strip() in target_regions
        if not matched and rc and (route_ext or (orig_world is not None and walk_dests)):
            rc_info = _cell_info(rc)
            rc_grid = getattr(rc_info, "grid", None) if rc_info is not None else None
            rc_world = getattr(rc_info, "world", None) if rc_info is not None else None
            if rc_grid is not None:
                grid_pair = tuple(rc_grid)
                if route_ext:
                    matched = any(
                        w == rc_world and _grid_box_gap(grid_pair, rg) <= way_reach
                        for w, rg in route_ext
                    )
                elif orig_world is not None and rc_world == orig_world:
                    for dc, dpos in walk_dests:
                        d_info = _cell_info(dc)
                        if (
                            d_info is not None
                            and getattr(d_info, "world", None) == orig_world
                            and getattr(d_info, "grid", None) is not None
                            and _exterior_grid_on_way(grid_pair, origin_pos, dpos, way_reach)
                        ):
                            matched = True
                            break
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


def way_deaths(
    session: Any,
    offer: Mapping[str, Any],
    *,
    origin_cell: Any = None,
    origin_pos: Sequence[float] | None = None,
    level: int | str | None = None,
    max_above: int = 1,
    way_reach: float = _CELL_UNITS,
    losses: Iterable[Mapping[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Career deaths along the way to a survey offer (`way_cells`, destination cell/site, or corridor)."""
    world = getattr(session, "world", None) if session is not None else None
    raw_way: list[Any] = []
    for key in ("way_cells", "path_cells", "route_cells"):
        val = offer.get(key)
        if isinstance(val, list | tuple | set):
            raw_way.extend(val)
    raw_bm = offer.get("by_map_from")
    bm = raw_bm if isinstance(raw_bm, Mapping) else None
    start_cell = origin_cell
    start_pos = origin_pos
    if bm and bm.get("pos") is not None:
        start_cell = bm.get("cell") or offer.get("cell")
        start_pos = bm.get("pos")
    elif isinstance(raw_bm, str) and raw_bm.strip() and hasattr(world, "_set_down"):
        landed = world._set_down([raw_bm.strip()])
        if landed and landed[0][1] is not None:
            start_pos = landed[0][1]
            if hasattr(world, "_grid_cell") and (xy := _xy(start_pos)) is not None:
                gc = world._grid_cell(
                    0x3C,
                    (int(math.floor(xy[0] / _CELL_UNITS)), int(math.floor(xy[1] / _CELL_UNITS))),
                )
                start_cell = f"{int(gc):08X}" if gc is not None else (offer.get("cell") or origin_cell)
            else:
                start_cell = offer.get("cell") or origin_cell
    dest_cell = offer.get("cell")
    dest_pos = offer.get("pos")
    beyond = (
        world.door_destination(offer["ref"])
        if offer.get("type") == "DOOR" and offer.get("ref") and hasattr(world, "door_destination")
        else None
    )
    orig_cid = norm_cell(origin_cell)
    orig_space = (
        world.space_of(orig_cid)
        if orig_cid and hasattr(world, "space_of")
        else None
    )
    dest_cells: list[str] = []
    for cand in (dest_cell, beyond):
        nc = norm_cell(cand)
        if not nc or nc in dest_cells:
            continue
        if orig_cid and nc == orig_cid:
            continue
        if orig_space is not None and hasattr(world, "site"):
            site = world.site(nc) or ()
            if site and orig_space in site:
                continue
        dest_cells.append(nc)
    dest_pts: list[tuple[Any, Sequence[float] | None]] = []
    if dest_cell and dest_pos is not None:
        dest_pts.append((dest_cell, dest_pos))
    via_ref = offer.get("via_ref") or (
        offer["getting_there"].get("ref")
        if isinstance(offer.get("getting_there"), Mapping)
        else None
    )
    by_ref = getattr(world, "_by_ref", None)
    if via_ref and isinstance(by_ref, Mapping):
        norm_via = norm_cell(via_ref)
        if len(norm_via) == 8:
            try:
                door_rec = by_ref.get(int(norm_via, 16))
            except ValueError:
                door_rec = None
            if door_rec is not None and getattr(door_rec, "cell", None) is not None:
                door_pt = getattr(door_rec, "approach", None) or getattr(door_rec, "pos", None)
                if door_pt is not None:
                    dest_pts.append((f"{int(door_rec.cell):08X}", door_pt))
    return deaths_at(
        session,
        cells=dest_cells,
        level=level,
        max_above=max_above,
        losses=losses,
        way_cells=raw_way,
        origin_cell=start_cell,
        origin_pos=start_pos,
        dest_points=dest_pts,
        way_reach=way_reach,
    )


def format_way_deaths(hits: Sequence[Mapping[str, Any]]) -> str:
    """Short warning text for career deaths encountered along a travel offer's path."""
    if not hits:
        return ""
    count = len(hits)
    places = [str(r.get("place") or r.get("cell") or "").strip() for r in hits]
    where = next((p for p in reversed(places) if p), "there")
    foes: list[str] = []
    for r in hits:
        for name in (r.get("foes") or {}):
            text = str(name).strip()
            if text and text not in foes:
                foes.append(text)
    detail = f"{where}: {', '.join(foes[:3])}" if foes else where
    times = "once" if count == 1 else f"{count} times"
    return f"died {times} on this way ({detail})"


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
            origin_cell=cur_obs.get("cell_id"),
            origin_pos=cur_obs.get("pos"),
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


# --- Basis-gated quest resting and fresh-lead steering ---

UNSTARTED_ENTRY = "__unstarted__"
REST_KINDS = (
    "needs_thing",
    "needs_hour",
    "disposition",
    "too_strong",
    "no_way_left",
    "compass",
    "standstill",
    "unstarted_lead",
)
_ROUTINE_CONSUMABLES = frozenset({"0000000A", "0000000C", "0000000F"})
_BRIBE_GOLD_CEILING = 2000
_AFTER_PREREQ = re.compile(r"^\s*(?:after|follows)\s+([^,.(:;]+)[,:]", re.IGNORECASE)
_HOUR_CLOCK = re.compile(r"\b([01]?\d|2[0-3]):([0-5]\d)\b")
_HOUR_AMPM = re.compile(r"\b([1-9]|1[0-2])\s*(am|pm)\b", re.IGNORECASE)
_HOUR_PREP = re.compile(r"\b(?:at|until|after|from)\s+([01]?\d|2[0-3])\b", re.IGNORECASE)
_HOUR_WORDS = (
    ("midnight", 0),
    ("dawn", 6),
    ("morning", 9),
    ("noon", 12),
    ("midday", 12),
    ("dusk", 18),
    ("evening", 19),
    ("night", 21),
)


@dataclass(slots=True)
class RestedQuest:
    """A quest or lead put aside with the snapshot of facts that must change before revisiting."""

    quest: str
    kind: str
    reason: str
    about: str = ""
    entry: str = ""
    basis: dict[str, Any] = field(default_factory=dict)
    rested_turn: int = 0

    def __post_init__(self) -> None:
        self.quest = str(self.quest or "").strip()
        kind = str(self.kind or "standstill").strip()
        self.kind = kind if kind in REST_KINDS else "standstill"
        self.reason = " ".join(str(self.reason or "").split())[:200]
        self.about = " ".join(str(self.about or "").split())[:160]
        self.entry = str(self.entry or "")
        self.basis = dict(self.basis) if isinstance(self.basis, Mapping) else {}
        self.rested_turn = int(self.rested_turn or 0)

    def to_dict(self) -> dict[str, Any]:
        return {
            "quest": self.quest,
            "kind": self.kind,
            "reason": self.reason,
            "about": self.about,
            "entry": self.entry,
            "basis": dict(self.basis),
            "rested_turn": self.rested_turn,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | None) -> RestedQuest | None:
        if not isinstance(data, Mapping):
            return None
        quest = str(data.get("quest") or "").strip()
        if not quest:
            return None
        basis_raw = data.get("basis")
        return cls(
            quest=quest,
            kind=str(data.get("kind") or "standstill"),
            reason=str(data.get("reason") or ""),
            about=str(data.get("about") or ""),
            entry=str(data.get("entry") or ""),
            basis=dict(basis_raw) if isinstance(basis_raw, Mapping) else {},
            rested_turn=int(data.get("rested_turn") or 0),
        )


def _safe_int(value: Any, default: int = 0) -> int:
    if isinstance(value, bool) or value is None:
        return default
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    raw = str(value).strip()
    return int(raw) if raw.isdigit() else default


def _stat_ci(mapping: Any, key: str) -> int:
    if not isinstance(mapping, Mapping):
        return 0
    low = key.casefold()
    for k, v in mapping.items():
        if str(k).casefold() == low:
            return _safe_int(v)
    return 0


def _parse_target_hour(text: str) -> int | None:
    raw = " ".join(str(text or "").split())
    if not raw:
        return None
    if raw.isdigit():
        num = int(raw)
        return num if 0 <= num <= 23 else None
    if m := _HOUR_CLOCK.search(raw):
        return int(m.group(1))
    if m := _HOUR_AMPM.search(raw):
        h = int(m.group(1)) % 12
        return h + (12 if m.group(2).casefold() == "pm" else 0)
    if m := _HOUR_PREP.search(raw):
        return int(m.group(1))
    low = raw.casefold()
    for word, hour in _HOUR_WORDS:
        if re.search(rf"\b{word}\b", low):
            return hour
    return None


def _item_counts_and_sets(
    session: Any, poss: Mapping[str, Any]
) -> tuple[dict[str, int], list[str], list[str], int, dict[str, int]]:
    from vibqa.play import protocol as P

    items: dict[str, int] = {}
    keys: set[str] = set()
    sig_items: set[str] = set()
    by_name: dict[str, int] = {}
    lockpicks = 0
    qitems_raw = getattr(session, "quest_items", None) or () if session is not None else ()
    qitems = {c for raw in qitems_raw if (c := norm_cell(raw))}
    name_of = getattr(session, "name_of", None) if session is not None else None

    for row in poss.get("items") or ():
        if not isinstance(row, Mapping):
            continue
        fid = norm_cell(row.get("id"))
        count = _safe_int(row.get("count"))
        if count <= 0:
            continue
        ft_name = P.FORM_TYPES.get(row.get("ft"))
        if fid and fid != "0000000F":
            items[fid] = items.get(fid, 0) + count
        if fid == "0000000A":
            lockpicks += count
        elif fid == "0000000B":
            lockpicks += 1
            keys.add(fid)
        elif ft_name == "KEYM" and fid:
            keys.add(fid)
        if fid and fid not in _ROUTINE_CONSUMABLES:
            if fid in qitems or ft_name not in ("AMMO", "ALCH"):
                sig_items.add(fid)
        label = str(row.get("name") or "").strip()
        if not label and fid and callable(name_of):
            try:
                label = str(name_of(None, fid) or "").strip()
            except Exception:
                label = ""
        if label:
            low = label.casefold()
            by_name[low] = by_name.get(low, 0) + count
    return items, sorted(keys), sorted(sig_items), lockpicks, by_name


def _gold_now(poss: Mapping[str, Any]) -> int:
    try:
        from vibqa.play import belongings

        val = belongings.gold_count(dict(poss))
        if val is not None:
            return int(val)
    except Exception:
        pass
    total = 0
    for row in poss.get("items") or ():
        if isinstance(row, Mapping) and norm_cell(row.get("id")) == "0000000F":
            total += max(0, _safe_int(row.get("count")))
    return total


def _charm_magnitude(session: Any, poss: Mapping[str, Any]) -> int:
    try:
        from vibqa.play import care

        spell = care._known_charm(
            dict(poss),
            getattr(session, "magic", None),
            getattr(session, "saved_stats", None),
        )
        if isinstance(spell, Mapping):
            return max(0, _safe_int(spell.get("magnitude")))
    except Exception:
        pass
    return 0


def _held_names_map(session: Any, by_name: Mapping[str, int]) -> dict[str, int]:
    out = dict(by_name)
    try:
        from vibqa.play import errands

        for name, count in (errands._held(session) or {}).items():
            low = str(name).strip().casefold()
            if low:
                out[low] = max(out.get(low, 0), _safe_int(count))
    except Exception:
        pass
    return out


def _candidate_item_names(session: Any, entry: str, about: str) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()
    for part in str(about or "").split(","):
        cleaned = " ".join(part.split()).strip()
        if cleaned and cleaned.casefold() not in seen:
            seen.add(cleaned.casefold())
            names.append(cleaned)
    if entry and entry != UNSTARTED_ENTRY and session is not None:
        try:
            from vibqa.play import errands

            pack_check = errands.in_the_pack(session, entry)
            for item in (pack_check or {}).get("not_in_your_pack") or ():
                cleaned = " ".join(str(item).split()).strip()
                if cleaned and cleaned.casefold() not in seen:
                    seen.add(cleaned.casefold())
                    names.append(cleaned)
        except Exception:
            pass
    return names


def capture_quest_basis(
    session: Any,
    obs: Mapping[str, Any] | None = None,
    *,
    quest: str = "",
    entry: str = "",
    about: str = "",
) -> dict[str, Any]:
    """Snapshot the compact game facts that govern when a rested quest may wake."""
    cur_obs: Mapping[str, Any] = (
        obs
        if isinstance(obs, Mapping)
        else (getattr(session, "cur", None) or {} if session is not None else {})
    )
    poss = cur_obs.get("possessions") if isinstance(cur_obs.get("possessions"), Mapping) else {}
    items_complete = poss.get("items_complete") is True
    items, keys, sig_items, lockpicks, by_name = _item_counts_and_sets(session, poss)
    held_names = _held_names_map(session, by_name)
    gold = _gold_now(poss)

    sought_gold_needed = 0
    if quest and session is not None and entry != UNSTARTED_ENTRY:
        try:
            from vibqa.play import sought

            if pr := sought.price(session, quest):
                sought_gold_needed = max(0, _safe_int(pr[1]))
        except Exception:
            sought_gold_needed = 0

    candidates = _candidate_item_names(session, entry, about)
    wanted_names: dict[str, int] = {}
    wanted_lacks: dict[str, bool] = {}
    for name in candidates:
        low = name.casefold()
        count = held_names.get(low, 0)
        if session is not None:
            try:
                from vibqa.play import errands

                canon = str(errands.the_name(session, name) or "").strip().casefold()
                if canon:
                    count = max(count, held_names.get(canon, 0))
            except Exception:
                pass
        wanted_names[low] = count
    if about and session is not None:
        for part in str(about).split(","):
            cleaned = " ".join(part.split()).strip()
            if not cleaned:
                continue
            try:
                from vibqa.play import belongings

                wanted_lacks[cleaned.casefold()] = bool(belongings.lacks(session, cleaned))
            except Exception:
                pass

    stats = getattr(session, "saved_stats", None) if session is not None else None
    stats_map = stats if isinstance(stats, Mapping) else {}
    skills = stats_map.get("skills")
    attrs = stats_map.get("attributes")
    level = _int_level(stats_map.get("level")) or 1
    speechcraft = _stat_ci(skills, "Speechcraft")
    security = _stat_ci(skills, "Security")
    alteration = _stat_ci(skills, "Alteration")
    illusion = _stat_ci(skills, "Illusion")
    personality = _stat_ci(attrs, "Personality")
    charm_mag = _charm_magnitude(session, poss) if session is not None else 0

    refused_text = ""
    locked_away = False
    theft_blocked = False
    barred_foes: list[str] = []
    if quest and session is not None and entry != UNSTARTED_ENTRY:
        try:
            from vibqa.play import liking

            refused_text = str(liking.refused(session, quest) or "")[:200]
        except Exception:
            refused_text = ""
        try:
            from vibqa.play import quest_things

            locked_away = bool(quest_things.locked_away(session, quest))
            theft_blocked = bool(quest_things.theft(session, quest))
        except Exception:
            locked_away = theft_blocked = False
        try:
            from vibqa.play import quest_news

            barred_foes = sorted(str(f) for f in (quest_news.barred(session, quest, entry) or ()))
        except Exception:
            barred_foes = []

    weapon_pace = 0.0
    if session is not None:
        try:
            from vibqa.play import prospects

            weapon_pace = round(float(prospects.pace(session)[0]), 1)
        except Exception:
            weapon_pace = 0.0

    no_heal = False
    if session is not None:
        try:
            from vibqa.play import care

            no_heal = bool(care.no_heal_now(session))
        except Exception:
            no_heal = False

    hours = 0.0
    completed_count = 0
    if session is not None:
        try:
            hours = float(ui_memory.ledger(session).get("hours") or 0.0)
        except Exception:
            hours = 0.0
        done_titles = {str(x).casefold() for x in (getattr(session, "completed_quests", None) or ())}
        over_count = 0
        try:
            from vibqa.play import quest_log

            over_count = len(quest_log.over(session) or ())
        except Exception:
            over_count = 0
        completed_count = len(done_titles) + over_count

    gh = cur_obs.get("game_hour")
    game_hour = float(gh) if isinstance(gh, int | float) and not isinstance(gh, bool) else None
    return {
        "items_complete": items_complete,
        "items": items,
        "keys": keys,
        "sig_items": sig_items,
        "lockpicks": lockpicks,
        "gold": gold,
        "sought_gold_needed": sought_gold_needed,
        "wanted_names": wanted_names,
        "wanted_lacks": wanted_lacks,
        "level": level,
        "speechcraft": speechcraft,
        "security": security,
        "alteration": alteration,
        "illusion": illusion,
        "personality": personality,
        "charm_mag": charm_mag,
        "refused_text": refused_text,
        "locked_away": locked_away,
        "theft_blocked": theft_blocked,
        "barred_foes": barred_foes,
        "weapon_pace": weapon_pace,
        "no_heal": no_heal,
        "hours": hours,
        "game_hour": game_hour,
        "completed_count": completed_count,
    }


def _safe_refused(session: Any, quest: str) -> str:
    try:
        from vibqa.play import liking

        return str(liking.refused(session, quest) or "")
    except Exception:
        return ""


def _safe_too_dear(session: Any, quest: str) -> bool:
    try:
        from vibqa.play import sought

        return bool(sought.too_dear(session, quest))
    except Exception:
        return False


def is_quest_blocked(session: Any, quest: str) -> bool:
    """Whether `quest` currently shows a known game/readiness blocker before switching away."""
    if not session or not quest:
        return False
    try:
        from vibqa.play import quest_spots

        if quest_spots.silent(session, quest):
            return True
    except Exception:
        pass
    try:
        from vibqa.play import quest_news

        if quest_news.stuck(session, quest):
            return True
    except Exception:
        pass
    try:
        from vibqa.play import revisits

        if revisits.holds_back(session, quest):
            return True
    except Exception:
        pass
    return bool(_safe_refused(session, quest) or _safe_too_dear(session, quest))


def classify_quest_rest(
    session: Any,
    quest: str,
    *,
    entry: str,
    leaves_spec: Any = None,
    verdict_reason: str = "",
    surrender: bool = False,
    silent_reason: str = "",
    evidence: Mapping[str, Any] | None = None,
    obs: Mapping[str, Any] | None = None,
) -> tuple[str, str, str]:
    """Classify why `quest` is being rested as `(kind, reason, about)`."""
    del obs
    if entry == UNSTARTED_ENTRY:
        return "unstarted_lead", verdict_reason or "lead did not start when tried", ""
    refused = _safe_refused(session, quest)
    if isinstance(leaves_spec, Mapping) and not surrender:
        lr = str(leaves_spec.get("reason") or "").strip()
        ab = " ".join(str(leaves_spec.get("about") or "").split())
        if lr == "compass" and refused:
            return "disposition", refused[:160], ab
        if lr in ("needs_thing", "needs_hour", "too_strong", "no_way_left", "compass"):
            return lr, verdict_reason or ab or lr, ab
    if refused:
        return "disposition", refused[:160], ""
    if _safe_too_dear(session, quest):
        terms = ""
        try:
            from vibqa.play import sought

            terms = str(sought.terms(session, quest) or "")
        except Exception:
            terms = ""
        return "needs_thing", terms[:160] or "short of required gold", "Gold"
    try:
        from vibqa.play import errands

        pack = errands.in_the_pack(session, entry)
        if miss := (pack or {}).get("not_in_your_pack"):
            names = ", ".join(str(x) for x in miss[:3])
            return "needs_thing", f"missing {names}", names
    except Exception:
        pass
    barred_now = False
    try:
        from vibqa.play import quest_news

        barred_now = bool(quest_news.barred(session, quest, entry))
    except Exception:
        barred_now = False
    ev = evidence or {}
    if barred_now or ev.get("combat_deficit"):
        return "too_strong", verdict_reason or "foes too strong right now", ""
    if ev.get("had_wait_later"):
        return "needs_hour", verdict_reason or "waiting for required hour", ""
    locked_now = False
    theft_now = False
    try:
        from vibqa.play import quest_things

        locked_now = bool(quest_things.locked_away(session, quest))
        theft_now = bool(quest_things.theft(session, quest))
    except Exception:
        locked_now = theft_now = False
    if locked_now or ev.get("had_shut"):
        return "no_way_left", verdict_reason or "blocked by locked or shut access", ""
    if ev.get("alignment_refused") or theft_now:
        return "compass", verdict_reason or "blocked by moral compass", ""
    return "standstill", silent_reason or verdict_reason or "left without progress", ""


def quest_rest_waits_for(rested: RestedQuest) -> str:
    """Short human-readable wake condition for planner prompts and refusal messages."""
    if rested.kind == "needs_thing":
        what = rested.about or "a missing required item"
        return f"journal moves or you obtain {what}"
    if rested.kind == "needs_hour":
        target_h = _parse_target_hour(rested.about)
        return (
            f"journal moves or game clock reaches {target_h:02d}:00"
            if target_h is not None
            else "journal moves or 6+ game hours pass"
        )
    if rested.kind == "disposition":
        return "journal moves or Speechcraft, Personality, Charm, Illusion tier, or gold improves"
    if rested.kind == "too_strong":
        return "journal moves, you level up, weapon improves, or healing/foe status clears"
    if rested.kind == "no_way_left":
        return (
            "journal moves, you gain a key/lockpick, Security/Alteration improves, "
            "or another quest finishes"
        )
    if rested.kind == "compass":
        return "journal moves or access/speech/charm options change"
    if rested.kind == "unstarted_lead":
        return "you gain a level, key, significant item, or finish another quest"
    return "journal moves, you gain a level, key, significant item, or finish another quest"


def quest_rest_woke(
    rested: RestedQuest,
    session: Any,
    obs: Mapping[str, Any] | None = None,
    *,
    journal: Mapping[str, str] | None = None,
) -> tuple[bool, str]:
    """Deterministically test whether the blocking basis for `rested` has changed."""
    if journal is not None:
        j = dict(journal)
    else:
        try:
            from vibqa.play import quest_log

            j = dict(quest_log.current(session) or {})
        except Exception:
            j = {}
    j_ci = {k.casefold(): (k, v) for k, v in j.items()}
    q_low = rested.quest.casefold()
    if rested.entry == UNSTARTED_ENTRY:
        if q_low in j_ci:
            return True, "quest_started"
    else:
        if j and q_low not in j_ci:
            return True, "quest_closed"
        if q_low in j_ci and j_ci[q_low][1] != rested.entry:
            return True, "journal_moved"

    now = capture_quest_basis(
        session,
        obs,
        quest=rested.quest,
        entry=rested.entry,
        about=rested.about,
    )
    old = rested.basis
    kind = rested.kind

    if kind == "needs_thing":
        needed_gold = _safe_int(old.get("sought_gold_needed"))
        if needed_gold > 0 and now["gold"] >= needed_gold:
            return True, "gold_acquired"
        old_lacks = old.get("wanted_lacks") or {}
        now_lacks = now.get("wanted_lacks") or {}
        if any(was is True and now_lacks.get(k) is False for k, was in old_lacks.items()):
            return True, "item_acquired"
        old_names = old.get("wanted_names") or {}
        now_names = now.get("wanted_names") or {}
        if any(now_names.get(k, 0) > _safe_int(old_n) for k, old_n in old_names.items()):
            return True, "item_count_increased"
        if (
            not old_names
            and not needed_gold
            and old.get("items_complete")
            and now.get("items_complete")
        ):
            old_items = old.get("items") or {}
            if any(cnt > _safe_int(old_items.get(fid)) for fid, cnt in now["items"].items()):
                return True, "inventory_gained"
        return False, ""

    if kind == "needs_hour":
        target_h = _parse_target_hour(rested.about)
        dt = float(now.get("hours") or 0.0) - float(old.get("hours") or 0.0)
        old_gh, now_gh = old.get("game_hour"), now.get("game_hour")
        if target_h is not None and isinstance(now_gh, int | float):
            if (dt >= 0.5 and 0.0 <= (float(now_gh) - target_h) % 24.0 <= 3.5) or dt >= 12.0:
                return True, "hour_reached"
            return False, ""
        if dt >= 6.0:
            return True, "hours_elapsed"
        if (
            dt >= 1.5
            and isinstance(old_gh, int | float)
            and isinstance(now_gh, int | float)
            and (6.0 <= float(old_gh) % 24.0 < 20.0) != (6.0 <= float(now_gh) % 24.0 < 20.0)
        ):
            return True, "day_phase_changed"
        return False, ""

    if kind == "disposition":
        old_gold = _safe_int(old.get("gold"))
        if (
            (old.get("refused_text") and not now.get("refused_text"))
            or now["speechcraft"] > _safe_int(old.get("speechcraft"))
            or now["personality"] > _safe_int(old.get("personality"))
            or now["charm_mag"] > _safe_int(old.get("charm_mag"))
            or (now["illusion"] // 25) > (_safe_int(old.get("illusion")) // 25)
            or (
                old_gold < _BRIBE_GOLD_CEILING
                and now["gold"] >= max(old_gold + 150, int(old_gold * 1.5))
            )
        ):
            return True, "disposition_tools_improved"
        return False, ""

    if kind == "too_strong":
        if (
            now["level"] > _safe_int(old.get("level"), 1)
            or now["weapon_pace"] > float(old.get("weapon_pace") or 0.0) + 1.5
            or (bool(old.get("barred_foes")) and not now.get("barred_foes"))
            or (bool(old.get("no_heal")) and not now.get("no_heal") and "died at" not in rested.reason)
        ):
            return True, "readiness_improved"
        return False, ""

    if kind == "no_way_left":
        if (
            bool(set(now.get("keys") or ()) - set(old.get("keys") or ()))
            or (_safe_int(old.get("lockpicks")) == 0 and _safe_int(now.get("lockpicks")) > 0)
            or now["security"] > _safe_int(old.get("security"))
            or (now["alteration"] // 25) > (_safe_int(old.get("alteration")) // 25)
            or (bool(old.get("locked_away")) and not now.get("locked_away"))
            or now["completed_count"] > _safe_int(old.get("completed_count"))
        ):
            return True, "access_changed"
        return False, ""

    if kind == "compass":
        if (
            (bool(old.get("theft_blocked")) and not now.get("theft_blocked"))
            or bool(set(now.get("keys") or ()) - set(old.get("keys") or ()))
            or now["charm_mag"] > _safe_int(old.get("charm_mag"))
            or now["speechcraft"] > _safe_int(old.get("speechcraft"))
        ):
            return True, "compass_options_changed"
        return False, ""

    old_names = old.get("wanted_names") or {}
    now_names = now.get("wanted_names") or {}
    if (
        now["completed_count"] > _safe_int(old.get("completed_count"))
        or now["level"] > _safe_int(old.get("level"), 1)
        or bool(set(now.get("keys") or ()) - set(old.get("keys") or ()))
        or (
            old.get("items_complete")
            and now.get("items_complete")
            and bool(set(now.get("sig_items") or ()) - set(old.get("sig_items") or ()))
        )
        or any(now_names.get(k, 0) > _safe_int(old_n) for k, old_n in old_names.items())
    ):
        return True, "state_progressed"
    return False, ""


def has_rested_quests(session: Any) -> bool:
    raw = ui_memory.ledger(session).get("rested_quests")
    return isinstance(raw, Mapping) and bool(raw)


def serialize_rested_quests(session: Any) -> dict[str, dict[str, Any]]:
    raw = ui_memory.ledger(session).get("rested_quests")
    if not isinstance(raw, Mapping):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for k, val in raw.items():
        if rq := RestedQuest.from_dict(val if isinstance(val, Mapping) else None):
            out[str(k or rq.quest).casefold()] = rq.to_dict()
    return out


def store_rested_quests(session: Any, data: Mapping[str, Any] | None) -> None:
    store = ui_memory.ledger(session)
    if not isinstance(data, Mapping) or not data:
        store.pop("rested_quests", None)
        return
    cleaned: dict[str, dict[str, Any]] = {}
    for val in data.values():
        if rq := RestedQuest.from_dict(val if isinstance(val, Mapping) else None):
            cleaned[rq.quest.casefold()] = rq.to_dict()
    if cleaned:
        store["rested_quests"] = cleaned
    else:
        store.pop("rested_quests", None)


def rest_quest(
    session: Any,
    quest: str,
    *,
    entry: str,
    leaves_spec: Any = None,
    verdict_reason: str = "",
    surrender: bool = False,
    silent_reason: str = "",
    evidence: Mapping[str, Any] | None = None,
    turn: int = 0,
    obs: Mapping[str, Any] | None = None,
) -> RestedQuest | None:
    """Persist `quest` in `ledger(session)['rested_quests']` with its current blocking basis."""
    q_name = str(quest or "").strip()
    if not q_name or session is None:
        return None
    kind, reason, about = classify_quest_rest(
        session,
        q_name,
        entry=entry,
        leaves_spec=leaves_spec,
        verdict_reason=verdict_reason,
        surrender=surrender,
        silent_reason=silent_reason,
        evidence=evidence,
        obs=obs,
    )
    basis = capture_quest_basis(session, obs, quest=q_name, entry=entry, about=about)
    rq = RestedQuest(
        quest=q_name,
        kind=kind,
        reason=reason,
        about=about,
        entry=entry,
        basis=basis,
        rested_turn=turn,
    )
    bucket = ui_memory.ledger(session).setdefault("rested_quests", {})
    if isinstance(bucket, dict):
        bucket[q_name.casefold()] = rq.to_dict()
    return rq


def _prereq_unmet(
    start_text: str,
    journal: Mapping[str, str],
    session: Any,
) -> bool:
    m = _AFTER_PREREQ.match(str(start_text or ""))
    if not m:
        return False
    prereq = " ".join(m.group(1).split()).casefold()
    if not prereq:
        return False
    if any(k.casefold() == prereq for k in journal):
        return True
    done_titles = {str(x).casefold() for x in (getattr(session, "completed_quests", None) or ())}
    catalog = getattr(session, "quest_catalog", None) or {}
    closed: set[Any] = set()
    try:
        from vibqa.play import quest_log

        closed = set(quest_log.over(session) or ())
    except Exception:
        closed = set()
    if prereq == "the main quest":
        has_mq_done = "light the dragonfires" in done_titles or any(
            fid in closed and str(getattr(q_obj, "title", "") or "").casefold() == "light the dragonfires"
            for fid, q_obj in catalog.items()
        )
        return bool(catalog) and not has_mq_done
    for fid, q_obj in catalog.items():
        title = str(getattr(q_obj, "title", "") or "").strip().casefold()
        if title == prereq:
            return title not in done_titles and fid not in closed
    return False


def fresh_lead_cards(
    session: Any,
    *,
    rested: Mapping[str, Any] | None = None,
    journal: Mapping[str, str] | None = None,
    limit: int = 6,
) -> list[dict[str, str]]:
    """Return unstarted quest leads not rested and not blocked by an unfinished prerequisite."""
    if session is None or limit <= 0:
        return []
    try:
        from vibqa.play import talk

        raw_leads = list(talk.leads(session) or ())
    except Exception:
        return []
    from vibqa.rt_play import housing_cues

    sufficient_home = housing_cues.has_sufficient_home(session)
    j = dict(journal) if journal is not None else {}
    rested_ci = {str(k).casefold() for k in (rested or ())}
    buckets: dict[str, list[dict[str, str]]] = {}
    for card in raw_leads:
        if not isinstance(card, Mapping):
            continue
        title = str(card.get("title") or "").strip()
        if not title or title.casefold() in rested_ci:
            continue
        area = str(card.get("area") or "").strip()
        line = str(card.get("line") or "Jobs")
        if sufficient_home and (line == "Houses" or housing_cues.is_house_purchase_title(title)):
            continue
        start = str(card.get("start") or "").strip()
        if _prereq_unmet(start, j, session):
            continue
        buckets.setdefault(line, []).append({
            "title": title,
            "area": area,
            "start": start.split(". ")[0].rstrip(".")[:160],
        })
    out: list[dict[str, str]] = []
    while len(out) < limit and any(buckets.values()):
        for key in list(buckets):
            if buckets[key]:
                out.append(buckets[key].pop(0))
                if len(out) >= limit:
                    break
            else:
                del buckets[key]
    return out


def _open_unblocked_exists(
    session: Any,
    journal: Mapping[str, str],
    active: Mapping[str, RestedQuest],
) -> bool:
    for q in journal:
        if q.casefold() in active:
            continue
        blocked = False
        for mod_name, fn_name in (
            ("quest_spots", "silent"),
            ("quest_news", "stuck"),
            ("alignment", "refuses"),
            ("quest_things", "theft"),
        ):
            try:
                mod = __import__(f"vibqa.play.{mod_name}", fromlist=[fn_name])
                if getattr(mod, fn_name)(session, q):
                    blocked = True
                    break
            except Exception:
                continue
        if not blocked:
            return True
    return False


def active_rested_quests(
    session: Any,
    obs: Mapping[str, Any] | None = None,
    *,
    journal: Mapping[str, str] | None = None,
) -> dict[str, RestedQuest]:
    """Return currently resting quests after waking changed ones and avoiding total deadlocks."""
    raw = ui_memory.ledger(session).get("rested_quests")
    if not isinstance(raw, Mapping) or not raw:
        return {}
    if journal is not None:
        j = dict(journal)
    else:
        try:
            from vibqa.play import quest_log

            j = dict(quest_log.current(session) or {})
        except Exception:
            j = {}
    active: dict[str, RestedQuest] = {}
    changed = False
    for key, val in list(raw.items()):
        rq = RestedQuest.from_dict(val if isinstance(val, Mapping) else None)
        if rq is None:
            changed = True
            continue
        woke, _ = quest_rest_woke(rq, session, obs, journal=j)
        if woke:
            changed = True
            continue
        active[rq.quest.casefold()] = rq
        if str(key) != rq.quest.casefold():
            changed = True

    if active and not _open_unblocked_exists(session, j, active) and not fresh_lead_cards(
        session, rested=active, journal=j, limit=1
    ):
        non_silent: list[RestedQuest] = []
        for rq in active.values():
            try:
                from vibqa.play import quest_spots

                is_silent = bool(quest_spots.silent(session, rq.quest))
            except Exception:
                is_silent = False
            if not is_silent:
                non_silent.append(rq)
        candidates = non_silent or list(active.values())
        release = min(candidates, key=lambda r: (r.rested_turn, r.quest.casefold()))
        active.pop(release.quest.casefold(), None)
        changed = True

    if changed:
        store_rested_quests(session, {k: v.to_dict() for k, v in active.items()})
    return active
