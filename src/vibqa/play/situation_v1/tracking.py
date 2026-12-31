"""Sensor Fusion and Persistent Multi-Object Tracker for Situation Model v1.

Key invariants:
- All velocities, closing speeds, and HP rates are computed in elapsed `world_frame` (60 Hz sim time),
  never turn sequence numbers or wall-clock time.
- Discontinuities (cell changes, menu pauses, checkpoint reloads) reset local motion derivatives
  while preserving persistent identity / save-lineage state.
- Save-lineage rollback: switching `save_lineage_id` clears world-specific tracks so future facts
  never leak into an earlier checkpoint branch.
"""

from __future__ import annotations

import math
import os
from typing import Any

from vibqa.play import protocol as P
from vibqa.play import reach
from vibqa.play.situation_v1.belief import (
    Belief,
    BlockedObstacle,
    EntityTrack,
    IntentKind,
    PlayerState,
    SituationState,
    ThreatPosterior,
    TrackSample,
    Unknown,
)

SIM_FPS = float(P.SHIM_FPS)
TRACK_MISSING_TTL_FRAMES = 30 * P.SHIM_FPS  # 30s simulated time before forgetting a missing hostile
MELEE_REACH_DEFAULT = 145.0
_ASIDE = {"right": 90.0, "back": 180.0, "left": -90.0}  # where a step goes, from where she looks
ACT_ATTACK = 2  # HighProcess::sAnimAction, also used by duel.py
OPEN_STATE_NAMES: dict[int, str] = {1: "open", 2: "opening", 3: "closed", 4: "closing"}
RANGED_KEYWORDS = ("archer", "mage", "imp", "necromancer", "conjurer", "shaman", "spriggan", "wisp", "lich")
# AI-352 sig_p30 t2187: Scamp FF002058 fought us for 4347 frames, the duel timed out, and the game then
# reported it non-hostile at 75 HP. A foe that was hostile within this range stays a target until it dies,
# so a fight that stalls is finished later instead of forgotten. Off: VIBQA_GRUDGE=0.
GRUDGE = os.environ.get("VIBQA_GRUDGE", "1") != "0"
GRUDGE_RANGE = 800.0  # 1200 held idle Runts 784-800 above on another level (sig_p33/p34)

CHARGER_KEYWORDS = ("wolf", "boar", "lion", "clannfear", "bear", "rat", "mudcrab", "hound")


def classify_archetype(name: str, entity_type: str) -> tuple[str, bool]:
    """Return (archetype, is_ranged) from observed name & form type."""
    low = (name or "").casefold()
    if any(k in low for k in RANGED_KEYWORDS):
        return ("ranged_caster", True)
    if any(k in low for k in CHARGER_KEYWORDS):
        return ("fast_charger", False)
    if "scamp" in low:
        return ("scamp_skirmisher", True)
    if "dremora" in low:
        return ("dremora_melee", False)
    if "bandit" in low or "marauder" in low or "goblin" in low:
        return ("humanoid_melee", False)
    if entity_type == "CREA":
        return ("creature_melee", False)
    return ("generic_melee", False)


def _angular_spread_deg(bearings: list[float]) -> float:
    """Maximum angular separation across a list of relative bearings in [-180, 180]."""
    if len(bearings) < 2:
        return 0.0
    ang = sorted(((b + 360.0) % 360.0) for b in bearings)
    gaps = [(ang[(i + 1) % len(ang)] - ang[i]) % 360.0 for i in range(len(ang))]
    return max(0.0, 360.0 - max(gaps))


class SituationTracker:
    """Pure-ish stateful tracker turning raw + model observations into a typed SituationState."""

    def __init__(self, prior_lookup: Any | None = None, *, save_lineage_id: str = "root") -> None:
        self._prior_lookup = prior_lookup
        self.save_lineage_id = save_lineage_id
        self.state = SituationState(save_lineage_id=save_lineage_id)
        self._last_raw_frame: int | None = None
        self._last_mode: str | None = None
        self._last_cell: str = ""
        self._grudge: set[str] = set()

    def rollback_to_lineage(self, save_lineage_id: str) -> None:
        """Clear world-local tracks when switching to an earlier checkpoint lineage."""
        if save_lineage_id == self.save_lineage_id:
            return
        self.save_lineage_id = save_lineage_id
        self.state = SituationState(save_lineage_id=save_lineage_id, discontinuity="reload")
        self._last_raw_frame = None
        self._last_mode = None
        self._last_cell = ""
        self._grudge = set()

    def update(
        self,
        raw_obs: dict[str, Any],
        model_obs: dict[str, Any],
        *,
        save_lineage_id: str | None = None,
        last_action: dict[str, Any] | None = None,
    ) -> SituationState:
        """Fuse one freeze-boundary observation into the next SituationState revision."""
        if save_lineage_id is not None and save_lineage_id != self.save_lineage_id:
            self.rollback_to_lineage(save_lineage_id)

        sim_frame = int(raw_obs.get("world_frame") or 0)
        cell_id = P.fmt_id(P.parse_hex_id(raw_obs.get("cell_id"))) or str(model_obs.get("cell") or "")
        mode = str(model_obs.get("mode") or ("menu" if raw_obs.get("mode") == 2 else "game"))

        discontinuity: str | None = None
        if self._last_raw_frame is None:
            discontinuity = "first_obs"
            dt_frames = 0
        elif sim_frame < self._last_raw_frame:
            discontinuity = "reload"
            dt_frames = 0
            self.state.tracks.clear()
        elif cell_id and self._last_cell and cell_id != self._last_cell:
            discontinuity = "cell_change"
            dt_frames = max(0, sim_frame - self._last_raw_frame)
        elif self._last_mode == "menu" and mode == "game":
            discontinuity = "menu_exit"
            dt_frames = max(0, sim_frame - self._last_raw_frame)
        else:
            dt_frames = max(0, sim_frame - self._last_raw_frame)

        dt_s = dt_frames / SIM_FPS if dt_frames > 0 else 0.0
        prev_player = self.state.player

        player = self._extract_player(raw_obs, model_obs, prev_player, dt_s, discontinuity)
        self._update_tracks(raw_obs, model_obs, player, sim_frame, cell_id, dt_s, discontinuity)
        if player.target_ref and player.target_ref in self.state.tracks:
            player.target_door_state = self.state.tracks[player.target_ref].door_state

        # Compute combat geometry aggregates
        live = [t for t in self.state.tracks.values() if t.hostile and not t.dead and t.visible_now]
        in_reach_now = sum(1 for t in live if t.dist <= t.threat.reach and abs(t.dz) <= 140.0)
        in_reach_2s = sum(
            1
            for t in live
            if (t.dist <= t.threat.reach or (t.time_to_contact_s is not None and t.time_to_contact_s <= 2.0))
            and abs(t.dz) <= 180.0
        )
        spread = _angular_spread_deg([t.bearing_deg for t in live])

        # Conservative ledge risk estimate from off-pathgrid dz & nearby steep drop signals
        ledge_risk = 0.0
        pg = model_obs.get("pathgrid") or {}
        if pg.get("on_pathgrid") is False:
            dz_path = abs(float(pg.get("dz_to_path") or 0.0))
            if dz_path >= 120.0:
                ledge_risk = min(1.0, dz_path / 300.0)
            else:
                ledge_risk = 0.35

        unknowns = self._extract_unknowns(model_obs, live)
        # Maintain local spatial memory of walls/rocks bumped into in this cell
        obstacles: list[BlockedObstacle] = (
            []
            if discontinuity in ("cell_change", "reload")
            else [o for o in self.state.blocked_obstacles if not o.expired(sim_frame)]
        )
        if (
            isinstance(last_action, dict)
            and last_action.get("type") in ("go_to", "travel", "rejoin_path", "evade", "move")
            and discontinuity is None
        ):
            moved_3d = math.dist(self.state.player.pos, player.pos)
            last_out = str(((model_obs.get("last") or {}).get("result") or {}).get("outcome") or "")
            act_name = str(last_action.get("type"))
            # A walk says itself how it ended: one that arrived, or never set out, met no wall.
            tells = act_name in ("move", "evade") or last_out in ("", "completed", "timeout")
            if last_out in ("stuck", "blocked", "no_path") or (tells and dt_s >= 1.0 and moved_3d < 35.0):
                aside = _ASIDE.get(str(last_action.get("dir")), 0.0) if act_name == "move" else 0.0
                blocked_yaw = (player.yaw_deg + aside) % 360.0
                # Record blocked heading in local obstacle map (dedupe within 60u & 25 deg)
                dup = any(
                    math.dist(o.pos[:2], player.pos[:2]) < 60.0
                    and abs(((o.blocked_yaw_deg - blocked_yaw + 180.0) % 360.0) - 180.0) < 25.0
                    for o in obstacles
                )
                if not dup:
                    obstacles.append(
                        BlockedObstacle(
                            pos=player.pos,
                            blocked_yaw_deg=blocked_yaw,
                            cell_id=cell_id,
                            sim_frame=sim_frame,
                        )
                    )
                    if len(obstacles) > 16:
                        obstacles = obstacles[-16:]
                unknowns.append(
                    Unknown(
                        "wall_stuck",
                        f"Blocked/running into obstacle at yaw {blocked_yaw:.0f}°: {act_name} moved "
                        f"only {moved_3d:.0f}u over {dt_s:.1f}s ({last_out or 'low_progress'}); "
                        "steer 75° around obstacle or rejoin_path instead of repeating.",
                        "high",
                        evidence_hint="steer_around_wall / rejoin_path / alternate route",
                    )
                )

        # Carry per-cell unreachable refs (cleared on cell_change/reload); mark timed-out/stuck go_to targets.
        unreachable_refs: dict[str, str] = (
            {} if discontinuity in ("cell_change", "reload") else dict(self.state.unreachable_refs)
        )
        if isinstance(last_action, dict) and last_action.get("type") == "go_to":
            ref = str(last_action.get("ref") or "")
            last_res = (model_obs.get("last") or {}).get("result") or {}
            outcome = str(last_res.get("outcome") or "")
            if ref and outcome in ("timeout", "stuck", "blocked", "no_path", "unreachable"):
                tr = self.state.tracks.get(ref)
                dz_val = tr.dz if tr is not None else 0.0
                is_door = tr is not None and tr.entity_type == "DOOR"
                # Never mark doors unreachable (tower/dungeon doors on higher floors are reached via ramps).
                hard_fail = outcome in ("stuck", "blocked", "no_path", "unreachable")
                if not is_door and (abs(dz_val) >= 180.0 or hard_fail):
                    reason = f"{outcome} (dz={dz_val:+.0f})" if abs(dz_val) >= 180.0 else outcome
                    unreachable_refs[ref] = reason
                    if len(unreachable_refs) > 12:
                        oldest = next(iter(unreachable_refs))
                        unreachable_refs.pop(oldest, None)

        self.state = SituationState(
            revision=self.state.revision + 1,
            sim_frame=sim_frame,
            dt_frames=dt_frames,
            cell_id=cell_id,
            place=str(model_obs.get("place") or model_obs.get("cell") or ""),
            interior=P.is_interior(raw_obs),
            save_lineage_id=self.save_lineage_id,
            discontinuity=discontinuity,
            player=player,
            tracks=dict(self.state.tracks),
            tactical_spots=list(self.state.tactical_spots),
            active_commitment=self.state.active_commitment,
            unknowns=unknowns,
            surround_spread_deg=spread,
            attackers_in_reach_now=in_reach_now,
            attackers_in_reach_2s=in_reach_2s,
            ledge_risk_behind=ledge_risk,
            unreachable_refs=unreachable_refs,
            blocked_obstacles=obstacles,
        )

        self._last_raw_frame = sim_frame
        self._last_mode = mode
        self._last_cell = cell_id
        return self.state

    def _extract_player(
        self,
        raw_obs: dict[str, Any],
        model_obs: dict[str, Any],
        prev: PlayerState,
        dt_s: float,
        discontinuity: str | None,
    ) -> PlayerState:
        raw_pos = raw_obs.get("pos") or model_obs.get("pos") or [0.0, 0.0, 0.0]
        pos = (float(raw_pos[0]), float(raw_pos[1]), float(raw_pos[2]))
        if dt_s > 0 and discontinuity is None:
            vel = (
                (pos[0] - prev.pos[0]) / dt_s,
                (pos[1] - prev.pos[1]) / dt_s,
                (pos[2] - prev.pos[2]) / dt_s,
            )
        else:
            vel = (0.0, 0.0, 0.0)

        hp = float(raw_obs.get("hp") if raw_obs.get("hp") is not None else model_obs.get("hp") or prev.hp)
        max_hp = float(
            (raw_obs.get("possessions") or {}).get("max_hp")
            or model_obs.get("max_hp")
            or model_obs.get("observed_hp_peak")
            or max(hp, prev.max_hp, 1.0)
        )
        mp = float(raw_obs.get("mp") if raw_obs.get("mp") is not None else model_obs.get("mp") or prev.mp)
        max_mp = float(
            (raw_obs.get("possessions") or {}).get("max_mp")
            or model_obs.get("max_mp")
            or max(mp, prev.max_mp, 1.0)
        )
        fatigue = float(raw_obs.get("fatigue") if raw_obs.get("fatigue") is not None else prev.fatigue)
        hp_dps = (hp - prev.hp) / dt_s if (dt_s > 0 and discontinuity is None) else 0.0

        body = model_obs.get("body") or {}
        pg = model_obs.get("pathgrid") or {}
        injury = model_obs.get("injury") or {}
        menu = model_obs.get("menu") or {}
        target = model_obs.get("target") or {}

        instant_potions = 1 if injury.get("emergency_potion") else 0
        magicka_potions = 1 if injury.get("magicka_potion") else 0
        # Also inspect healing_shortage if present
        shortage = model_obs.get("healing_shortage") or {}
        free_sources = shortage.get("free_sources") or {}
        has_heal_spell = bool(
            free_sources.get("heal_spell") or injury.get("heal_spell") or injury.get("moving_heal")
        )

        return PlayerState(
            pos=pos,
            vel=vel,
            yaw_deg=float(model_obs.get("yaw_deg") or P.yaw_deg_of(raw_obs) or 0.0),
            pitch_deg=float(model_obs.get("pitch_deg") or P.pitch_deg_of(raw_obs) or 0.0),
            hp=hp,
            max_hp=max_hp,
            mp=mp,
            max_mp=max_mp,
            fatigue=fatigue,
            hp_delta_per_s=hp_dps,
            weapon_out=bool(body.get("weapon_out")),
            sneaking=bool(body.get("sneaking")),
            swimming=bool(body.get("swimming")),
            underwater=bool(body.get("underwater")),
            breath_pct=body.get("breath_pct"),
            on_pathgrid=bool(pg.get("on_pathgrid", True)),
            distance_to_path=float(pg.get("distance_to_path") or 0.0),
            instant_heal_potions=instant_potions,
            magicka_potions=magicka_potions,
            has_heal_spell=has_heal_spell,
            mode=str(model_obs.get("mode") or "game"),
            menu_kind=menu.get("kind") if isinstance(menu, dict) else None,
            target_ref=target.get("ref") if isinstance(target, dict) else None,
            target_type=target.get("type") if isinstance(target, dict) else None,
            target_name=target.get("name") if isinstance(target, dict) else None,
        )

    def _update_tracks(
        self,
        raw_obs: dict[str, Any],
        model_obs: dict[str, Any],
        player: PlayerState,
        sim_frame: int,
        cell_id: str,
        dt_s: float,
        discontinuity: str | None,
    ) -> None:
        raw_by_ref = {r["ref"]: r for r in P.nearby_raw(raw_obs) if r.get("ref")}
        # Read optional assist-tier fields (VIBQA_OBS_EXT=1) directly from raw shim entries
        raw_ext_by_ref = {
            P.fmt_id(P.parse_hex_id(e.get("ref"))): e
            for e in (raw_obs.get("nearby") or [])
            if isinstance(e, dict) and P.parse_hex_id(e.get("ref")) is not None
        }
        model_nearby = model_obs.get("nearby") or []
        seen_refs: set[str] = set()

        for row in model_nearby:
            ref = row.get("ref")
            if not ref:
                continue
            seen_refs.add(ref)
            norm_ref = P.fmt_id(P.parse_hex_id(ref)) or ref
            ext = raw_ext_by_ref.get(norm_ref) or {}
            raw = raw_by_ref.get(norm_ref) or ext
            base = P.parse_hex_id(ext.get("base"))
            base_id = P.fmt_id(base) if base and 0 < base <= 0xFFFFFFFF else None
            ent_type = str(row.get("type") or raw.get("type") or "UNKNOWN")
            name = str(row.get("name") or ent_type)
            rpos = raw.get("pos")
            if isinstance(rpos, (list, tuple)) and len(rpos) >= 3:
                epos = (float(rpos[0]), float(rpos[1]), float(rpos[2]))
                pos_source = "engine"
            else:
                # Reconstruct approximate relative position from bearing/dist/dz if raw pos absent
                ang = math.radians(player.yaw_deg + float(row.get("bearing_deg") or 0.0))
                d = float(row.get("dist") or 0.0)
                epos = (
                    player.pos[0] + d * math.sin(ang),
                    player.pos[1] + d * math.cos(ang),
                    player.pos[2] + float(row.get("dz") or 0.0),
                )
                pos_source = "inferred"

            dist = float(row.get("dist") if row.get("dist") is not None else raw.get("dist") or 0.0)
            bearing = float(row.get("bearing_deg") or 0.0)
            dz = float(row.get("dz") if row.get("dz") is not None else epos[2] - player.pos[2])
            hostile = bool(row.get("hostile") or raw.get("hostile") == 1)
            dead = bool(row.get("dead") or raw.get("dead") == 1)
            if GRUDGE and not dead:
                gap = math.hypot(float(row.get("dist") or raw.get("dist") or 0.0), dz)
                if hostile and gap <= GRUDGE_RANGE:
                    self._grudge.add(ref)
                elif not hostile and ref in self._grudge and reach.refusal(raw_obs, ref) is None:
                    hostile = True  # it fought us, is still alive, and may be attacked now (AI-718)
            hp_val = raw.get("hp")
            if hp_val is None and row.get("health_pct") is not None:
                hp_val = float(row["health_pct"])
            hp = float(hp_val) if isinstance(hp_val, (int, float)) and math.isfinite(hp_val) else None

            track = self.state.tracks.get(ref)
            if track is None or (base_id and track.base_id and track.base_id != base_id):
                archetype, is_ranged = classify_archetype(name, ent_type)
                threat = (
                    self._prior_lookup(base_id, archetype)
                    if self._prior_lookup is not None
                    else ThreatPosterior(archetype=archetype, ranged=is_ranged)
                )
                track = EntityTrack(
                    ref_id=ref,
                    entity_type=ent_type,
                    name=name,
                    base_id=base_id,
                    threat=threat,
                )
                self.state.tracks[ref] = track

            track.base_id = base_id or track.base_id
            prev_sample = track.history[-1] if track.history else None
            track.name = name
            track.entity_type = ent_type
            track.hostile = hostile
            track.dead = dead
            track.dist = dist
            track.bearing_deg = bearing
            track.dz = dz
            track.visible_now = True
            track.last_known_pos = epos
            track.last_seen_cell = cell_id
            track.pos = Belief(epos, 1.0 if pos_source == "engine" else 0.7, pos_source, sim_frame, 600)

            if (
                prev_sample is not None
                and discontinuity is None
                and sim_frame > prev_sample.sim_frame
                and dt_s > 0
            ):
                samp_dt = (sim_frame - prev_sample.sim_frame) / SIM_FPS
                vx = (epos[0] - prev_sample.pos[0]) / samp_dt
                vy = (epos[1] - prev_sample.pos[1]) / samp_dt
                vz = (epos[2] - prev_sample.pos[2]) / samp_dt
                track.vel = Belief((vx, vy, vz), 0.85, "inferred", sim_frame, 180)
                closing = (prev_sample.dist - dist) / samp_dt
                track.radial_closing_speed = closing
                if closing > 10.0 and dist > track.threat.reach:
                    track.time_to_contact_s = max(0.0, (dist - track.threat.reach) / closing)
                elif dist <= track.threat.reach:
                    track.time_to_contact_s = 0.0
                else:
                    track.time_to_contact_s = None
                if hp is not None and prev_sample.hp is not None:
                    track.hp_delta_per_s = (hp - prev_sample.hp) / samp_dt
            else:
                track.vel = Belief((0.0, 0.0, 0.0), 0.2, "inferred", sim_frame, 180)
                track.radial_closing_speed = 0.0
                track.time_to_contact_s = (
                    0.0 if (hostile and not dead and dist <= track.threat.reach) else None
                )
                track.hp_delta_per_s = 0.0

            track.hp = hp
            raw_mp = ext.get("mp")
            track.mp = float(raw_mp) if isinstance(raw_mp, (int, float)) and math.isfinite(raw_mp) else None
            raw_fat = ext.get("fatigue")
            track.fatigue = (
                float(raw_fat) if isinstance(raw_fat, (int, float)) and math.isfinite(raw_fat) else None
            )
            raw_wd = ext.get("weapon_drawn")
            track.weapon_drawn = bool(raw_wd) if isinstance(raw_wd, (int, bool)) else None
            raw_os = ext.get("open_state")
            if isinstance(raw_os, int) and raw_os in OPEN_STATE_NAMES:
                track.door_state = OPEN_STATE_NAMES[raw_os]
            elif ent_type == "DOOR" and isinstance(row.get("swing"), str):
                sw = row["swing"].casefold()
                if "open" in sw:
                    track.door_state = "open"
                elif "shut" in sw or "closed" in sw:
                    track.door_state = "closed"
            track.intent = self._infer_intent(track, sim_frame, ext.get("act"))
            track.history.append(TrackSample(sim_frame, epos, dist, hp, hostile, dead))

        # Mark unseen tracks; retain missing hostiles across doors/occlusion until TTL expires
        stale_refs: list[str] = []
        for ref, track in self.state.tracks.items():
            if ref in seen_refs:
                continue
            track.visible_now = False
            track.radial_closing_speed = 0.0
            track.time_to_contact_s = None
            age = track.pos.age(sim_frame)
            if track.hostile and not track.dead and age < TRACK_MISSING_TTL_FRAMES:
                track.intent = Belief(
                    "missing", max(0.2, 1.0 - age / TRACK_MISSING_TTL_FRAMES), "inferred", sim_frame, 600
                )
            else:
                stale_refs.append(ref)
        for ref in stale_refs:
            del self.state.tracks[ref]

    @staticmethod
    def _infer_intent(track: EntityTrack, sim_frame: int, act: int | None = None) -> Belief[IntentKind]:
        if track.dead:
            return Belief("dead", 1.0, "engine", sim_frame, 600)
        if not track.hostile:
            return Belief("idle", 0.7, "inferred", sim_frame, 300)
        if abs(track.dz) > 220.0 and track.radial_closing_speed < 15.0:
            return Belief("unreachable", 0.7, "inferred", sim_frame, 180)
        if track.radial_closing_speed >= 35.0:
            return Belief("approach", 0.85, "inferred", sim_frame, 180)
        if track.radial_closing_speed <= -35.0:
            return Belief("retreat", 0.75, "inferred", sim_frame, 180)
        if track.threat.ranged and track.dist > track.threat.reach:
            if track.mp is not None and track.mp < 12.0:
                return Belief("approach", 0.80, "engine", sim_frame, 180)  # caster out of magicka
            return Belief("cast", 0.65, "inferred", sim_frame, 180)
        # nat_01_x m25: two enemies at 33 and 81 units, both act=-1. Proximity is a risk,
        # but only the attack animation is evidence of a windup, and even it can miss.
        if act == ACT_ATTACK and track.dist <= track.threat.reach * 1.15:
            return Belief("windup", 1.0, "engine", sim_frame, 12)
        if track.dist <= track.threat.reach:
            return Belief("in_reach", 0.6, "inferred", sim_frame, 120)
        return Belief("hold_range", 0.55, "inferred", sim_frame, 180)

    @staticmethod
    def _extract_unknowns(model_obs: dict[str, Any], live_hostiles: list[EntityTrack]) -> list[Unknown]:
        out: list[Unknown] = []
        if model_obs.get("pursuit"):
            out.append(Unknown("pursuit", "A hostile may follow through the door", "high"))
        if any(t.intent.value == "unreachable" for t in live_hostiles):
            out.append(
                Unknown("elevation_path", "Hostile is on a different vertical level; path unclear", "medium")
            )
        if model_obs.get("stalled"):
            out.append(Unknown("stall", str(model_obs["stalled"]), "high"))
        gp = model_obs.get("gear_priorities")
        if isinstance(gp, dict):
            w1 = gp.get("1_weapon")
            if (isinstance(w1, dict) and str(w1.get("wielding") or "").startswith("nothing")
                    and not w1.get("attack_draws")):
                better_w = w1.get("carried_better") or []
                w_hint = (
                    f"open inventory and equip {better_w[0].get('name')}"
                    if better_w and isinstance(better_w[0], dict) and better_w[0].get("name")
                    else "open inventory to equip a spare weapon or loot one"
                )
                out.append(
                    Unknown(
                        "weapon_missing",
                        f"Fighting bare-handed (weapon broke or unequipped)! {w_hint} immediately.",
                        "high",
                        evidence_hint=w_hint,
                    )
                )
            s2 = gp.get("2_shield")
            if isinstance(s2, dict) and s2.get("wearing") is None and s2.get("carried"):
                out.append(
                    Unknown(
                        "shield_missing",
                        f"No shield equipped (broke or unequipped), but carrying {s2['carried']} — "
                        "open inventory and equip it.",
                        "high",
                        evidence_hint=f"equip {s2['carried']} from inventory",
                    )
                )
        if not live_hostiles:
            armor = gp.get("3_armor") if isinstance(gp, dict) else None
            unused = armor.get("armor_skill_unused") if isinstance(armor, dict) else None
            wrong = armor.get("wrong_kind_armor") if isinstance(armor, dict) else None
            if isinstance(wrong, dict) and wrong.get("wrong_pieces"):
                sk = str(wrong.get("preferred_skill") or "major armor")
                rk = wrong.get("rank", "?")
                pieces_str = ", ".join(str(p) for p in wrong["wrong_pieces"][:4])
                repl = wrong.get("carried_replacements") or []
                if repl:
                    hint = f"equip {', '.join(str(r) for r in repl[:3])} from inventory now"
                else:
                    hint = f"loot/buy {sk} pieces to replace {pieces_str}"
                out.append(
                    Unknown(
                        "armor_skill_mismatch",
                        f"Wearing wrong-class armor ({pieces_str}) despite {sk} rank {rk}; {hint}.",
                        "medium",
                        evidence_hint=hint,
                    )
                )
            elif isinstance(unused, dict) and unused.get("skill"):
                sk = str(unused["skill"])
                rk = unused.get("rank", "?")
                worn = unused.get("pieces_of_that_kind_worn", 0)
                out.append(
                    Unknown(
                        "armor_skill_mismatch",
                        f"Wearing {worn} pieces of major armor skill {sk} (rank {rk}); "
                        f"loot or equip {sk} pieces and matching shield when safe.",
                        "medium",
                        evidence_hint="consult equipment / loot bodies & chests",
                    )
                )
        return out
