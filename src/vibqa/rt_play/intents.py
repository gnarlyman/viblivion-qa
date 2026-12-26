"""Closed-set Gameplay & QA Curiosity Intents for 60 Hz real-time play (`2..64` candidates/decision).

Because `motor.py` closes the 60 Hz camera aim, pathgrid steering, melee shield/recoil, and menu cursor
loops locally, the Decision Model never needs discretized `look +30` or `move 900ms` pulses. Instead,
it scores high-level Intents while `CuriosityMemory` boosts unvisited doors, cells, NPCs, and menus
to maximize engine subsystem coverage during multi-hour QA soak runs.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from vibqa.play import esm_names
from vibqa.play import v3 as V3
from vibqa.rt_play.shm_bridge import (
    DIK_F2_INV,
    DIK_F3_MAGIC,
    DIK_F4_MAP,
    FastTelemetry,
)

MAX_CANDIDATES = 48


@dataclass(slots=True)
class IntentCandidate:
    intent_id: str
    kind: str
    summary: str
    prior_score: float  # 0.0 .. 1.0 heuristic/curiosity utility prior
    params: dict[str, Any] = field(default_factory=dict)

    def to_action_dict(self) -> dict[str, Any]:
        return {
            "type": self.kind,
            "intent": self.kind,
            "id": self.intent_id,
            "summary": self.summary,
            **self.params,
        }


@dataclass(slots=True)
class CuriosityMemory:
    """Tracks visited cells, interacted references, and failed targets during a soak session."""

    visited_cells: set[str] = field(default_factory=set)
    activated_refs: dict[str, int] = field(default_factory=dict)
    failed_refs: dict[str, int] = field(default_factory=dict)
    opened_menus: dict[str, int] = field(default_factory=dict)
    roam_heading_idx: int = 0

    def observe_cell(self, cell_hex: str) -> None:
        if cell_hex and cell_hex != "0x00000000":
            self.visited_cells.add(cell_hex.upper())

    def note_activated(self, ref_hex: str) -> None:
        k = ref_hex.upper()
        self.activated_refs[k] = self.activated_refs.get(k, 0) + 1

    def note_failed(self, ref_hex: str) -> None:
        k = ref_hex.upper()
        self.failed_refs[k] = self.failed_refs.get(k, 0) + 1

    def note_menu_opened(self, menu_tag: str) -> None:
        self.opened_menus[menu_tag] = self.opened_menus.get(menu_tag, 0) + 1

    def is_blacklisted(self, ref_hex: str) -> bool:
        return self.failed_refs.get(ref_hex.upper(), 0) >= 3


def _fmt_ref(raw: Any) -> str:
    if isinstance(raw, int):
        return f"0x{raw & 0xFFFFFFFF:08X}"
    s = str(raw or "").strip()
    if not s:
        return ""
    try:
        v = int(s, 16) if s.lower().startswith("0x") else int(s, 16)
        return f"0x{v & 0xFFFFFFFF:08X}"
    except ValueError:
        return s.upper()


def enumerate_intents(
    fast: FastTelemetry,
    obs: dict[str, Any] | None,
    curiosity: CuriosityMemory,
    *,
    blackboard_hints: dict[str, Any] | None = None,
    name_index: esm_names.NameIndex | None = None,
    screen_width: int = 640,
    screen_height: int = 480,
) -> list[IntentCandidate]:
    """Compile a bounded `2..48` table of grounded, legal intents for the current game frame."""
    obs = obs or {}
    blackboard_hints = blackboard_hints or {}
    cell_hex = f"0x{fast.cell_id:08X}" if fast.cell_id else "0x00000000"
    curiosity.observe_cell(cell_hex)
    candidates: list[IntentCandidate] = []

    def resolve_name(row: dict[str, Any]) -> str:
        if row.get("name"):
            return str(row["name"])
        if name_index is not None:
            r = _fmt_ref(row.get("ref")).removeprefix("0x")
            b = _fmt_ref(row.get("base")).removeprefix("0x")
            found = name_index.name_of(r, b)
            if found:
                return found
        ft = int(row.get("form_type") or row.get("type_id") or 0)
        return {24: "Door", 35: "NPC", 36: "Creature", 23: "Container", 21: "Book", 18: "Switch"}.get(
            ft, f"Object({ft})"
        )

    # 1. Loading / fade transitional wait
    if fast.top_menu == 1007 or fast.fade_lock:
        return [
            IntentCandidate(
                intent_id="wait_transition",
                kind="idle_wait",
                summary="Wait cleanly for active cell load or screen fade transition to finish",
                prior_score=0.99,
                params={"duration_s": 0.5},
            ),
            IntentCandidate(
                intent_id="hold_guard",
                kind="idle_wait",
                summary="Stand still during transition",
                prior_score=0.50,
                params={"duration_s": 0.25},
            ),
        ]

    # 2. Menu mode (`mode != 1`)
    if fast.mode != 1:
        menu = V3.menu_of(obs, width=screen_width, height=screen_height, clean=True) or {}
        mkind = str(menu.get("kind") or V3.MENU_NAMES.get(fast.top_menu, f"menu_{fast.top_menu}"))
        curiosity.opened_menus[mkind] = curiosity.opened_menus.get(mkind, 0) + 1
        options = list(menu.get("options") or [])

        if fast.top_menu == 1036:  # Character creation name entry
            char_name = str(blackboard_hints.get("character_name") or "VibQA")
            candidates.append(
                IntentCandidate(
                    intent_id="type_char_name",
                    kind="type_text",
                    summary=f"Enter character name '{char_name}' and confirm",
                    prior_score=0.96,
                    params={"text": char_name},
                )
            )

        for opt in options[:28]:
            idx = int(opt.get("i", len(candidates)))
            label = str(opt.get("label") or f"Option {idx}").strip()
            px = opt.get("px")
            low = label.casefold()
            # Boost sensible menu actions (New, Yes, Continue, Take All, unread dialogue, Exit/Done)
            prior = 0.60
            if mkind == "title" and "new" in low:
                prior = 0.95
            elif mkind in ("message", "generic") and any(
                w in low for w in ("yes", "ok", "continue", "done", "exit")
            ):
                prior = 0.92
            elif mkind == "container" and "take all" in low:
                prior = 0.88
            elif mkind == "dialogue" and "goodbye" in low:
                prior = 0.45 if len(options) > 1 else 0.90
            elif any(t.casefold() in low for t in (blackboard_hints.get("preferred_topics") or ())):
                prior = 0.93

            candidates.append(
                IntentCandidate(
                    intent_id=f"menu_opt_{idx}",
                    kind="menu_click",
                    summary=f"[{mkind}] Click option {idx}: {label[:72]}",
                    prior_score=prior,
                    params={"option": idx, "label": label[:72], "px": px, "menu_kind": mkind},
                )
            )

        if mkind == "dialogue" and not options:
            candidates.append(
                IntentCandidate(
                    intent_id="advance_spoken_line",
                    kind="dialogue_advance",
                    summary="Click to advance spoken NPC dialogue line",
                    prior_score=0.94,
                )
            )

        if mkind not in ("title", "message"):
            candidates.append(
                IntentCandidate(
                    intent_id="close_menu_tab",
                    kind="close_menu",
                    summary=f"Close {mkind} menu (Tab / Escape) and return to 3D gameplay",
                    prior_score=0.55 if options else 0.90,
                )
            )
        if len(candidates) == 1:
            candidates.append(
                IntentCandidate(
                    intent_id="menu_wait_brief",
                    kind="idle_wait",
                    summary="Wait briefly for menu widgets to settle",
                    prior_score=0.25,
                    params={"duration_s": 0.4},
                )
            )
        return candidates[:MAX_CANDIDATES]

    # 3. 3D Gameplay mode (`mode == 1`)
    raw_nearby = [r for r in (obs.get("nearby") or []) if isinstance(r, dict)]
    px, py, pz = fast.pos

    enriched: list[dict[str, Any]] = []
    for row in raw_nearby:
        ref_hex = _fmt_ref(row.get("ref"))
        if not ref_hex or ref_hex.endswith("00000014") or curiosity.is_blacklisted(ref_hex):
            continue
        rpos = row.get("pos")
        if isinstance(rpos, list) and len(rpos) >= 3:
            dist = math.dist((px, py, pz), (float(rpos[0]), float(rpos[1]), float(rpos[2])))
            dz = float(rpos[2]) - pz
        else:
            dist = float(row.get("dist") or 9999.0)
            dz = float(row.get("dz") or 0.0)
        ft = int(row.get("form_type") or row.get("ft") or 0)
        dead = bool(row.get("dead"))
        hostile = bool(row.get("hostile"))
        enriched.append(
            {
                **row,
                "ref_hex": ref_hex,
                "ft": ft,
                "dist": dist,
                "dz": dz,
                "dead": dead,
                "hostile": hostile,
                "label": resolve_name(row),
            }
        )
    enriched.sort(key=lambda r: r["dist"])

    # 3a. Live hostiles -> Combat & Survival Intents
    hostiles = [
        r for r in enriched if r["hostile"] and not r["dead"] and r["dist"] <= 1400.0 and abs(r["dz"]) < 320.0
    ]
    hp_ratio = (fast.hp / fast.max_hp) if fast.max_hp > 0 else 1.0

    if hp_ratio < 0.55 and fast.mp >= 15.0:
        candidates.append(
            IntentCandidate(
                intent_id="cast_self_heal",
                kind="cast_heal",
                summary=f"Cast self-heal / recovery spell (HP {fast.hp:.0f}/{fast.max_hp:.0f})",
                prior_score=0.92 if hp_ratio < 0.35 else 0.78,
            )
        )

    for h in hostiles[:4]:
        ref_h = h["ref_hex"]
        lbl = h["label"]
        d_u = round(h["dist"])
        candidates.append(
            IntentCandidate(
                intent_id=f"engage_tactical_{ref_h[-6:]}",
                kind="combat_engage",
                summary=f"Tactical block-and-counter duel against {lbl} ({d_u}u)",
                prior_score=0.90 if hp_ratio >= 0.35 else 0.55,
                params={"ref": ref_h, "pos": h.get("pos"), "style": "tactical", "label": lbl},
            )
        )
        if len(hostiles) >= 2 or hp_ratio < 0.45:
            candidates.append(
                IntentCandidate(
                    intent_id=f"kite_retreat_{ref_h[-6:]}",
                    kind="combat_kite",
                    summary=f"Backpedal & shield-kite away from {lbl} ({len(hostiles)} hostiles near)",
                    prior_score=0.88 if hp_ratio < 0.40 else 0.72,
                    params={"ref": ref_h, "pos": h.get("pos"), "label": lbl},
                )
            )

    # 3b. Direct crosshair target activation (only on genuinely interactive form types, never STAT=28)
    interactive_fts = {18, 19, 20, 21, 22, 23, 24, 25, 27, 31, 32, 33, 34, 35, 36, 38, 39, 40, 42}
    if (
        fast.target_ref
        and fast.target_form_type in interactive_fts
        and not curiosity.is_blacklisted(f"0x{fast.target_ref:08X}")
    ):
        t_hex = f"0x{fast.target_ref:08X}"
        used = curiosity.activated_refs.get(t_hex, 0)
        if used < 2:
            candidates.append(
                IntentCandidate(
                    intent_id="activate_crosshair",
                    kind="activate_now",
                    summary=f"Activate current crosshair target {t_hex} (form_type={fast.target_form_type})",
                    prior_score=0.89 if used == 0 else 0.58,
                    params={"ref": t_hex, "form_type": fast.target_form_type},
                )
            )

    # 3c. Nearby Doors, Switches, NPCs, Books, Containers & Corpses (Curiosity-weighted)
    preferred_refs = {str(r).upper() for r in (blackboard_hints.get("target_refs") or ())}
    preferred_names = [str(n).casefold() for n in (blackboard_hints.get("target_names") or ())]

    interactables = [
        r
        for r in enriched
        if r["ft"] in (18, 20, 21, 22, 23, 24, 25, 27, 31, 32, 33, 35, 36, 39, 40)
        and not (r["ft"] in (35, 36) and r["hostile"] and not r["dead"])
        and r["dist"] <= 2600.0
    ]

    for row in interactables[:16]:
        ref_hex = row["ref_hex"]
        ft = row["ft"]
        lbl = row["label"]
        used = curiosity.activated_refs.get(ref_hex, 0)
        d_u = round(row["dist"])
        novelty = 0.24 if used == 0 else max(-0.25, -0.12 * used)

        if ft == 24:  # DOOR
            kind = "approach_interact"
            desc = f"Approach and open door '{lbl}' ({ref_hex}, {d_u}u)"
            base = 0.68
        elif ft == 18:  # ACTI (lever / switch / gate wheel)
            kind = "approach_interact"
            desc = f"Approach and pull activator/switch '{lbl}' ({ref_hex}, {d_u}u)"
            base = 0.74
        elif ft == 35 and not row["dead"]:  # Living non-hostile NPC
            kind = "approach_interact"
            desc = f"Walk up and talk to {lbl} ({ref_hex}, {d_u}u)"
            base = 0.64
        elif ft in (23, 35, 36) and (ft == 23 or row["dead"]):  # Container or corpse
            if used >= 1:
                continue
            kind = "approach_interact"
            desc = f"Approach and search {lbl} ({ref_hex}, {d_u}u)"
            base = 0.58
        elif ft == 21:  # Book
            if used >= 1:
                continue
            kind = "approach_interact"
            desc = f"Read/inspect book '{lbl}' ({ref_hex}, {d_u}u)"
            base = 0.62
        else:
            if used >= 1:
                continue
            kind = "approach_interact"
            desc = f"Collect/inspect '{lbl}' ({ref_hex}, {d_u}u)"
            base = 0.50

        bb_boost = 0.0
        if ref_hex in preferred_refs or any(pn and pn in lbl.casefold() for pn in preferred_names):
            bb_boost = 0.28
        dist_pen = min(0.22, row["dist"] / 12000.0)
        score = max(0.10, min(0.97, base + novelty + bb_boost - dist_pen))
        candidates.append(
            IntentCandidate(
                intent_id=f"interact_{ref_hex[-6:]}",
                kind=kind,
                summary=desc,
                prior_score=round(score, 3),
                params={
                    "ref": ref_hex,
                    "pos": row.get("pos"),
                    "form_type": ft,
                    "label": lbl,
                },
            )
        )

    # 3d. Continuous Roam / Patrol Directions (always ensures >=4 spatial exploration choices)
    headings = (
        ("forward", 0.0, "Continue exploring straight ahead"),
        ("left_45", -45.0, "Veer 45 deg left to explore adjacent corridor/ground"),
        ("right_45", 45.0, "Veer 45 deg right to explore adjacent corridor/ground"),
        ("turn_back", 155.0, "Turn around to explore the opposite direction"),
    )
    for idx, (tag, rel_deg, desc) in enumerate(headings):
        rot_bonus = 0.08 if (curiosity.roam_heading_idx % len(headings)) == idx else 0.0
        candidates.append(
            IntentCandidate(
                intent_id=f"roam_{tag}",
                kind="roam_heading",
                summary=desc,
                prior_score=round(0.48 + rot_bonus if not hostiles else 0.20, 3),
                params={"rel_yaw_deg": rel_deg, "duration_s": 2.4},
            )
        )

    # 3e. Subsystem QA Menu & Wait Exercisers (when safe out of combat)
    if not hostiles:
        for m_tag, dik, label in (
            ("inventory", DIK_F2_INV, "Open Inventory (F2) to exercise gear/item UI"),
            ("map_journal", DIK_F4_MAP, "Open Map & Quest Journal (F4) to inspect objectives/fast travel"),
            ("magic", DIK_F3_MAGIC, "Open Magic Menu (F3) to exercise spells UI"),
        ):
            if not curiosity.opened_menus.get(m_tag):
                candidates.append(
                    IntentCandidate(
                        intent_id=f"open_{m_tag}",
                        kind="tap_hotkey",
                        summary=label,
                        prior_score=0.52,
                        params={"dik": dik, "menu_tag": m_tag},
                    )
                )

    candidates.sort(key=lambda c: -c.prior_score)
    if len(candidates) < 2:
        candidates.append(
            IntentCandidate(
                intent_id="fallback_idle",
                kind="idle_wait",
                summary="Pause movement briefly and observe surroundings",
                prior_score=0.15,
                params={"duration_s": 0.5},
            )
        )
    return candidates[:MAX_CANDIDATES]
