"""The situation model on what the game showed last, for somebody who watches (AI-775).

A session writes the model's view down when a decision is due, and a whole fight is one decision. In
batch1_good_009 an enemy was near in 1,575 steps, and in 14 of the 157 views. The page said "None nearby" in
the middle of a fight, or where the enemy had stood when it began. Every step of the game is on disk, so the
same model is run here on the last of them.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any

from vibqa.play import immunity, v3
from vibqa.play import protocol as P
from vibqa.play.situation_v1.dynamics import predict_exchange, update_priors_from_step
from vibqa.play.situation_v1.runner import _load_default_priors
from vibqa.play.situation_v1.tactics import TacticalField
from vibqa.play.situation_v1.tracking import SituationTracker

TAIL = 1 << 20  # bytes: a dozen steps
APART, BACK = 30, 240  # frames between two views, and how far back the first may be: enough for a speed
ACTORS = ("NPC_", "CREA")
# What the game's own record does not say, from what the character was last shown.
KEPT = ("injury", "healing_shortage", "max_hp", "max_mp", "observed_hp_peak")

Names = Callable[[str | None, str | None], str | None]
_priors = lru_cache(maxsize=1)(_load_default_priors)


def steps(path: Path, size: int | None = None) -> list[dict[str, Any]]:
    """What the game showed after each of the last steps, the oldest first."""
    return observations(records(path, size))


def records(path: Path, size: int | None = None) -> list[dict[str, Any]]:
    """Read a single bounded slice shared by the watch, equipment and timing views."""
    try:
        with path.open("rb") as fh:
            size = path.stat().st_size if size is None else size
            fh.seek(max(0, size - TAIL))
            raw = fh.read(min(size, TAIL))
            if size > TAIL:
                raw = raw.partition(b"\n")[2]
            return parse_records(raw, reuse=True)
    except OSError:
        return []


# Adjacent polls normally overlap by almost the entire megabyte. Only keep
# ordinary-sized rows, so a few unusually large records cannot grow the cache.
_decoded = lru_cache(maxsize=96)(json.loads)


def parse_records(raw: bytes, *, reuse: bool = False) -> list[dict[str, Any]]:
    out = []
    for line in raw.splitlines():
        try:
            row = _decoded(line) if reuse and len(line) <= 128 * 1024 else json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            out.append(row)
    return out


def observations(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [obs for row in rows if isinstance(obs := row.get("after"), dict)
            and obs.get("cell_id") and obs.get("world_frame") is not None]


def _views(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The last step in the game world, and a few before it. Menus do not show who is near."""
    out: list[dict[str, Any]] = []
    for obs in reversed(rows):
        if obs.get("mode") != 1 or not obs.get("pos") or not isinstance(obs.get("nearby"), list):
            continue
        if out:
            gone = out[-1]["world_frame"] - obs["world_frame"]
            if gone < 0 or obs["cell_id"] != out[-1]["cell_id"] or (
                    out[0]["world_frame"] - obs["world_frame"] > BACK):
                break
            if gone < APART:
                continue
        out.append(obs)
    return out[::-1]


def _shown(obs: dict[str, Any], last: dict[str, Any], names: Names) -> dict[str, Any]:
    """What the character would be shown of it: the doors, and every enemy, however many others are there."""
    kinds = {n for n, kind in P.FORM_TYPES.items() if kind in (*ACTORS, "DOOR")}
    rows = [r for r in obs["nearby"] if isinstance(r, dict) and r.get("ft") in kinds]
    foes = {P.fmt_id(P.parse_hex_id(r.get("ref"))) for r in rows
            if not r.get("dead") and (r.get("hostile") == 1 or r.get("unaware"))}
    seen = P.model_observation({**obs, "nearby": rows}, turn=0, world0=0, names={}, last=None, senses=2,
                               name_of=names, preferred_refs=foes)
    seen["body"] = v3.body_of(obs) or {}
    covers = []
    for spot in last.get("cover_candidates") or ():
        if isinstance(point := spot.get("point"), list) and len(point) == 3 and "yaw_deg" in seen:
            far = math.dist(point[:2], obs["pos"][:2])
            covers.append({**spot, "dist": far, "route_distance": max(far, 1.0),
                           "dz": point[2] - obs["pos"][2],
                           "bearing_deg": P.bearing_deg(obs["pos"], seen["yaw_deg"], point)})
    return {**{k: last[k] for k in KEPT if last.get(k) is not None}, "cover_candidates": covers, **seen}


def look(rows: list[dict[str, Any]], last: dict[str, Any], names: Names) -> dict[str, Any] | None:
    """`belief` and `exchange` as the session writes them, who has not noticed her (`unaware`), and what else
    of the newest step the page shows (`now`). None when the game world is not in these steps."""
    views = _views(rows)
    if not views:
        return None
    tracker, before, seen = SituationTracker(_priors().lookup, save_lineage_id="watch"), None, {}
    for obs in views:
        seen = _shown(obs, last, names)
        state = tracker.update(obs, seen)
        if before is not None:
            update_priors_from_step(before, state)
        before = state
    state.tactical_spots = TacticalField().build_spots(state, seen) if state.live_hostiles() else []
    exchange = predict_exchange(state, style="guarded").to_dict()
    # Blows that would do nothing are no way to win: the session knows her weapons, and told her (AI-464).
    proof = {row.get("ref") for row in last.get("nearby") or ()
             if immunity.NONE in str(row.get("hurt_by")) or row.get("outlook")}
    if any(foe.ref_id in proof for foe in state.live_hostiles()):
        exchange.update(recommendation="disengage", p_win_before_reserve=0.0)
    unaware = {r["ref"] for r in P.nearby_raw(views[-1]) if r.get("unaware") and not r["dead"]}
    return {
        "belief": state.to_summary_dict(), "exchange": exchange,
        "unaware": [row for row in seen["nearby"] if row["ref"] in unaware and not row.get("hostile")],
        "now": _now(rows[-1], last, names),
    }


def _now(obs: dict[str, Any], last: dict[str, Any], names: Names) -> dict[str, Any]:
    """The rest of the newest step, in the words of the observation. A menu keeps what the character saw."""
    seen = P.model_observation(obs, turn=0, world0=0, names={}, last=None, senses=2, name_of=names)
    out = {k: seen[k] for k in ("mode", "cell", "interior", "pos", "yaw_deg", "target") if k in seen}
    out["menu"] = last.get("menu") if seen["mode"] == last.get("mode") == "menu" else None
    if (body := v3.body_of(obs)) is not None:
        out["body"] = body
    if out["cell"] != last.get("cell"):
        out["place"] = None  # that was another one
    return out
