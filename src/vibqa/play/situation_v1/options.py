"""Composable, interruptible Tactical Options and Forecasts for Situation Model v1.

Each Option represents a grounded, legal action choice with:
- preconditions (checked deterministically before presenting to the LLM)
- forecast (predicted outcome distribution, risk, resource cost, duration)
- adaptive horizon (short slices during active combat contact; longer on safe routes)
- concrete translation into a validated `vibqa.play` action dict
"""

from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass, field
from typing import Any

from vibqa.play import protocol as P
from vibqa.play.combat import CharacterPace, FightAssessment, FightModel, FightWorld, Opponent
from vibqa.play.situation_v1.belief import DEAD_END, OUTSIDE, SituationState, TacticalSpot
from vibqa.play.situation_v1.dynamics import (
    DEFAULT_PLAYER_DPS,
    ExchangeForecast,
    fight_world,
    predict_exchange,
)


@dataclass(slots=True)
class OptionForecast:
    """Predicted outcome of selecting an Option from the current SituationState."""

    option_id: str
    kind: str
    summary: str
    action: dict[str, Any]
    horizon_s: float
    expected_hp_delta: float
    p_death_10s: float
    progress_score: float  # 0..1
    info_gain_score: float  # 0..1
    survival_margin: float
    abort_if: list[str] = field(default_factory=list)
    masked_reason: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_card(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "id": self.option_id,
            "kind": self.kind,
            "summary": self.summary,
            "action": self.action,
            "horizon_s": round(self.horizon_s, 2),
            "expected_hp_delta": round(self.expected_hp_delta, 1),
            "p_death_10s": round(self.p_death_10s, 2),
            "survival_margin": round(self.survival_margin, 2),
            "abort_if": self.abort_if,
        }
        if self.metadata:
            out["meta"] = self.metadata
        return out


# An escape to something nearer than this shook the enemy off in 1 of 18 cases, one farther off in 6 of 27.
# The first row of a survey for herbs was a flower beside the enemies (AI-851).
ESCAPE_FAR = 2000.0
PLANTS, PLANT_WAITS = ("FLOR", "INGR"), 1500.0  # nothing to pick with an enemy so near


def _in_need(state: SituationState, exchange: ExchangeForecast, stays: bool) -> bool:
    """Whether there is a reason to run: she is hurt, one of them cannot be beaten, or by the forecast she
    will be dead soon. In 47 of 71 recorded escapes she had more than 60% of her health and no end in sight
    within 30 s, only two enemies near or one that would take long: batch1_neutral_120 ran 16,000 units from
    the Gatekeeper with 488 of 488 health, and left behind Jayred, who had come to shoot it (AI-916)."""
    return stays or state.player.hp_ratio < HURT or (
        exchange.recommendation in ("disengage", "funnel_or_kite", "heal_now") and exchange.ttd_p10_s < SOON)


def _gets_away(row: dict[str, Any], hostiles: list[Any]) -> bool:
    """Whether going there leaves the enemies behind: through a door, or far enough. Unknown counts as far.
    The last survey may have been for the enemy itself."""
    dist = row.get("dist")
    if row.get("type") == "CREA" or any(row.get("ref") == h.ref_id or row.get("name") == h.name
                                        for h in hostiles):
        return False
    return bool(row.get("type") == "DOOR" or row.get("doors") or dist is None or dist >= ESCAPE_FAR)


HURT, SOON = 0.65, 20.0  # share of her health, and seconds until the forecast has her dead
PACK = 3  # so many are fought in a doorway, whatever her health

BUDGET_MARGIN = 20.0
LEFT_OVER = 0.33  # share of her health left after all of them, at worst: she takes the near one first
FOE_PACE = 400.0  # units a second at which the others come (gate foes 400 to 460)


def exit_route(state: SituationState, seen: dict, masked: set[str]) -> str | None:
    if "withdraw" in masked:
        return None
    for spot in state.tactical_spots:
        if (spot.kind == "exit" and spot.ref_id and spot.traversable.value and spot.leads != DEAD_END
                and spot.ref_id not in state.unreachable_refs
                and getattr(state.tracks.get(spot.ref_id), "door_state", None) != "locked"):
            return spot.ref_id
    if state.interior is False and state.player.on_pathgrid:
        for row in seen.get("survey") or ():
            if (isinstance(row, dict) and "i" in row and row.get("destination_area") != "interior"
                    and not row.get("locked") and not row.get("into_oblivion")
                    and _gets_away(row, state.live_hostiles())):
                return f"travel:{row['i']}"
    return None


def fight_budget(state: SituationState, hostiles: list[Any], behind: list[dict[str, Any]],
                 *, pace: CharacterPace | None, world: FightWorld,
                 fight: FightAssessment | None) -> tuple[float, int]:
    """Price the same-floor pack plus pursuers using the very same damage model."""
    nearby = {h.ref_id for h in hostiles if abs(h.dz) < 180 and h.dist <= 1500}
    foes = tuple(f for f in world.foes if f.ref in nearby) + tuple(
        Opponent(str(b.get("ref")), b.get("hp"), distance=b.get("dist") or 0) for b in behind)
    if fight is None or foes != world.foes:
        fight = FightModel.assess(dataclasses.replace(world, foes=foes), pace=pace or CharacterPace(),
                                  player_dps=DEFAULT_PLAYER_DPS if pace is None else None)
    return state.player.hp - fight.total_cost, len(foes)


FOLLOWS = 300.0  # units behind her at a door. In 183 passages, 85 of 150 as near as that came after her


def followers(model_obs: dict[str, Any], hostiles: list[Any]) -> list[dict[str, Any]]:
    """Who was close behind her at the door she has just come through, and is not here yet. batch1_knight_046
    was told to finish a bear, "isolated", with a Minotaur 69 units behind her and a wisp at 282. Both came
    after her, and she went from 182 health to none (AI-816)."""
    here = {h.ref_id for h in hostiles}
    return [b for b in model_obs.get("behind_the_door") or ()
            if b.get("ref") not in here and (b.get("dist") or 0) <= FOLLOWS]


def alone_with(primary: Any, others: list[Any], fight: FightAssessment | None = None) -> tuple[bool, str]:
    """Whether she can finish this foe before any other is there, and who else is around. A gap of 280 units
    used to count as alone: that is a second's run, in fights of 24 (AI-816). Those who cannot or will not
    come are not among the hostiles (reach.py)."""
    if not others:
        return True, ""

    def comes_in(h: Any) -> float:
        return max(0.0, h.dist - h.threat.reach) / max(FOE_PACE, h.threat.move_speed)

    soonest = sorted(others, key=comes_in)
    hp = primary.hp if primary.hp is not None and primary.hp > 0 else 60.0
    ttk = next((v.seconds_to_kill[1] for v in fight.foes if v.ref == primary.ref_id), None) if fight else None
    if (ttk if ttk is not None else hp / DEFAULT_PLAYER_DPS) < comes_in(soonest[0]):
        return True, ""
    names = ", ".join(f"{h.name} {round(h.dist)}u" for h in soonest[:3])
    more = f" and {len(soonest) - 3} more" if len(soonest) > 3 else ""
    return False, (f" [NOT ALONE: {names}{more}; the first can be here in "
                   f"{max(1, round(comes_in(soonest[0])))} s]")


def _nearly_dead_close(model_obs: dict[str, Any], track: Any) -> bool:
    if track.dist > 300.0:
        return False
    row = next(
        (r for r in model_obs.get("nearby") or () if isinstance(r, dict) and r.get("ref") == track.ref_id),
        None,
    )
    pct = (row or {}).get("health_pct")
    return isinstance(pct, (int, float)) and 0 < pct <= 25


def _healed_at_a_loss(model_obs: dict[str, Any]) -> bool:
    """Whether the healing she has just tried under fire left her worse off. vanilla_new_knight_047 backed
    away with a spell five times in the reach of Mehrunes Dagon. Each gave 23 health and cost 91, until she
    died, with the door she had to reach beside her."""
    result = (model_obs.get("last") or {}).get("result") or {}
    tried = (result.get("healing_attempt") or {}).get("hp") or (
        result.get("hp_before"), result.get("hp_after"))
    return len(tried) == 2 and all(isinstance(v, (int, float)) for v in tried) and tried[1] < tried[0]


def _failed_split(state: SituationState, turns: list[dict]) -> str | None:
    """Door on this side of a recent round trip with the same two enemies still close (nat_01_x)."""
    foes = {h.ref_id for h in state.live_hostiles() if h.dist <= 450 and abs(h.dz) < 180}
    if len(foes) < 2 or not state.cell_id:
        return None
    arrival = state.cell_id
    for turn in reversed(turns[-128:]):
        before, after = turn.get("before") or {}, turn.get("after") or {}
        if before.get("cell_id") == after.get("cell_id"):
            continue
        frame = before.get("world_frame")
        if type(frame) is not int or not 0 <= state.sim_frame - frame <= 30 * P.SHIM_FPS:
            return None
        view = turn.get("model_obs") or {}
        door = view.get("target") or {}
        origin = view.get("cell")
        if ((turn.get("action") or {}).get("type") != "activate" or door.get("type") != "DOOR"
                or not origin or not door.get("ref") or origin == arrival
                or P.fmt_id(P.parse_hex_id(after.get("cell_id"))) != arrival):
            return None
        foes.intersection_update(
            r.get("ref") for r in view.get("nearby") or ()
            if r.get("hostile") and not r.get("dead") and (r.get("dist") or 9999) <= 450
            and abs(r.get("dz") or 0) < 180
        )
        if len(foes) < 2:
            return None
        if arrival != state.cell_id:
            return door["ref"] if origin == state.cell_id else None
        arrival = origin
    return None


def generate_options(
    state: SituationState,
    model_obs: dict[str, Any],
    *,
    masked_kinds: set[str] | None = None,
    was_committed: bool = False,
    pace: CharacterPace | None = None,
    world: FightWorld | None = None,
    fight: FightAssessment | None = None,
    turns: list[dict] | None = None,
    town: str | None = None,
) -> tuple[list[OptionForecast], ExchangeForecast]:
    """Generate a compact Pareto-relevant set of executable Options with Forecasts."""
    masked = masked_kinds or set()
    options: list[OptionForecast] = []
    if pace is not None:
        world = world or fight_world(state, pace)
        fight = fight or FightModel.assess(world, pace=pace)
    exchange = predict_exchange(state, style="guarded", was_committed=was_committed,
                                pace=pace, world=world, fight=fight)
    stays = {r.get("ref") for r in model_obs.get("nearby") or () if r.get("outlook")}
    stand = any(h.ref_id in stays for h in state.live_hostiles())
    if stand:
        # Gable healed as fast as batch1_knight_010 hurt him, and the forecast said "commit", 89% (AI-781).
        exchange = dataclasses.replace(exchange, recommendation="disengage", p_win_before_reserve=0.0)

    if state.player.mode == "menu":
        menu = model_obs.get("menu") or {}
        for opt in (menu.get("options") or [])[:8]:
            i = opt.get("i")
            label = str(opt.get("label") or f"option {i}")
            options.append(
                OptionForecast(
                    option_id=f"menu_{i}",
                    kind="menu_select",
                    summary=f"Select menu option {i}: {label}",
                    action={"type": "menu_select", "option": i},
                    horizon_s=0.5,
                    expected_hp_delta=0.0,
                    p_death_10s=0.0,
                    progress_score=0.6,
                    info_gain_score=0.2,
                    survival_margin=99.0,
                )
            )
        return options, exchange

    hostiles = state.live_hostiles()
    failed = _failed_split(state, turns) if turns and "readiness" in model_obs else None
    primary = (
        next((t for t in hostiles if t.ref_id == exchange.focus_order[0]), hostiles[0])
        if hostiles and exchange.focus_order
        else (hostiles[0] if hostiles else None)
    )

    # 0. Emergency gear recovery: NEVER fight bare-handed when weapon/shield broke!
    weapon_broken = any(u.key == "weapon_missing" for u in state.unknowns) or bool(
        world and world.weapon == "broken")
    shield_broken = any(u.key == "shield_missing" for u in state.unknowns)
    if weapon_broken or shield_broken:
        what = (
            "weapon & shield"
            if (weapon_broken and shield_broken)
            else ("weapon" if weapon_broken else "shield")
        )
        options.append(
            OptionForecast(
                option_id="equip_or_repair_gear",
                kind="repair_or_equip",
                summary=(
                    f"CRITICAL: {what} broke/unequipped! Open Inventory -> Misc -> Repair Hammer "
                    "to repair it (or equip backup weapon/shield) before fighting."
                ),
                action={"type": "press", "key": "inventory"},
                horizon_s=0.3,
                expected_hp_delta=0.0,
                p_death_10s=0.0,
                progress_score=0.99,
                info_gain_score=0.2,
                survival_margin=99.0,
            )
        )

    # 1. Off-pathgrid recovery & wall-bypass options (skip during active 1v1 commit fights)
    in_winnable_1v1 = (
        len(hostiles) == 1
        and exchange.recommendation == "commit"
        and state.player.hp_ratio >= 0.55
    )
    near_wall = next(
        (
            o
            for o in reversed(state.blocked_obstacles)
            if not o.expired(state.sim_frame)
            and math.dist(o.pos[:2], state.player.pos[:2]) <= 95.0
            and abs(((o.blocked_yaw_deg - state.player.yaw_deg + 180.0) % 360.0) - 180.0) <= 35.0
        ),
        None,
    )
    if near_wall is not None and not in_winnable_1v1:
        # Pick clear lateral bypass direction (flip side if right is also blocked, none if both are)
        blocked_yaw = near_wall.blocked_yaw_deg
        turns = [
            ((o.blocked_yaw_deg - blocked_yaw + 180.0) % 360.0) - 180.0
            for o in state.blocked_obstacles
            if not o.expired(state.sim_frame) and math.dist(o.pos[:2], state.player.pos[:2]) <= 120.0
        ]
        right_blocked = any(20.0 <= turn <= 110.0 for turn in turns)
        left_blocked = any(-110.0 <= turn <= -20.0 for turn in turns)
        bypass_dir = "left" if right_blocked else "right"
        if not state.player.on_pathgrid:
            bypass_act: dict[str, Any] = {"type": "rejoin_path"}
            bypass_desc = (
                f"Wall at yaw {blocked_yaw:.0f}° ({round(state.player.distance_to_path)}u off-grid): "
                "rejoin_path to snap back onto a walkable pathgrid route"
            )
        else:
            bypass_act = {"type": "move", "dir": bypass_dir, "ms": 950, "stop_on_target": False}
            bypass_desc = (
                f"Wall/obstacle ahead at yaw {blocked_yaw:.0f}°: strafe {bypass_dir} around obstacle "
                "instead of grinding forward"
            )
        if bypass_act["type"] == "rejoin_path" or not (left_blocked and right_blocked):
            options.append(
                OptionForecast(
                    option_id="steer_around_wall",
                    kind="rejoin_path" if bypass_act["type"] == "rejoin_path" else "move",
                    summary=bypass_desc,
                    action=bypass_act,
                    horizon_s=1.2,
                    expected_hp_delta=-exchange.expected_hp_loss_3s * 0.3 if hostiles else 0.0,
                    p_death_10s=exchange.p_death_10s if hostiles else 0.0,
                    progress_score=0.93,
                    info_gain_score=0.25,
                    survival_margin=exchange.survival_margin if hostiles else 99.0,
                    abort_if=["hp_drop"],
                )
            )
    if not state.player.on_pathgrid and state.player.distance_to_path > 45.0 and not in_winnable_1v1:
        options.append(
            OptionForecast(
                option_id="rejoin_path",
                kind="rejoin_path",
                summary=f"Rejoin nearest pathgrid node ({round(state.player.distance_to_path)}u off-grid)",
                action={"type": "rejoin_path"},
                horizon_s=2.0,
                expected_hp_delta=-exchange.expected_hp_loss_3s * 0.5 if hostiles else 0.0,
                p_death_10s=exchange.p_death_10s,
                progress_score=0.75,
                info_gain_score=0.1,
                survival_margin=exchange.survival_margin,
                abort_if=["hp_drop", "stuck"],
            )
        )

    # 2. Combat options when live hostiles are present
    if primary is not None:
        # Offer Shield buff (protect) before/during a tough fight if available and not active
        prot = model_obs.get("protection") or {}
        if prot and not prot.get("active") and primary.dist >= 160.0 and exchange.survival_margin < 2.2:
            options.append(
                OptionForecast(
                    option_id="cast_protect",
                    kind="protect",
                    summary=f"Cast {prot.get('name', 'Shield')} before engaging {primary.name}",
                    action={"type": "protect"},
                    horizon_s=1.2,
                    expected_hp_delta=0.0,
                    p_death_10s=exchange.p_death_10s * 0.65,
                    progress_score=0.8,
                    info_gain_score=0.0,
                    survival_margin=exchange.survival_margin * 1.35,
                )
            )

        # Tactical / backpedal / guarded engagement on Smith-rule primary target
        behind = followers(model_obs, hostiles)
        isolated_pursuer = len(hostiles) == 1 and state.discontinuity == "cell_change" and not behind
        close_hostiles = [h for h in hostiles if h.dist <= 450.0 and abs(h.dz) < 180.0]
        alone, others_near = alone_with(primary, [h for h in hostiles if h.ref_id != primary.ref_id], fight)
        spatially_isolated = len(hostiles) >= 2 and alone and not behind
        if behind:
            names = ", ".join(f"{b['name']} {b['dist']}u" for b in behind[:3])
            others_near += f" [NOT ALONE: close behind you at the door: {names}; most follow within seconds]"
        isolated_1v1 = isolated_pursuer or spatially_isolated
        outnumbered_close = len(close_hostiles) >= 2
        best_style = "tactical" if ("tactical" not in masked and "backpedal" not in masked) else "guarded"
        styles_to_emit = [best_style]
        if best_style == "tactical" and "guarded" not in masked and not isolated_1v1:
            styles_to_emit.append("guarded")
        pack = world or fight_world(state, pace or CharacterPace(), focus=primary.ref_id)
        budget, pack_n = fight_budget(state, hostiles, behind, pace=pace, world=pack, fight=fight)
        over_budget = pack_n >= 2 and budget < BUDGET_MARGIN
        for style in styles_to_emit:
            if style in masked:
                continue
            f_opt = predict_exchange(state, style=style, was_committed=was_committed,
                                     pace=pace, world=world, fight=fight)
            style_desc = (
                "Tactical (power-attack counter, block-kite, ranged-rush, touch spells)"
                if style == "tactical"
                else style.title()
            )
            if isolated_pursuer:
                iso_tag = " [ISOLATED 1v1 PURSUER — finish now instead of cycling back into pack]"
            elif spatially_isolated:
                iso_tag = " [ISOLATED 1v1 — finish this foe now before reinforcements arrive]"
            else:
                iso_tag = others_near
            if weapon_broken:
                prog = 0.15
            elif isolated_pursuer and style == best_style:
                prog = 0.95
            elif spatially_isolated and style == best_style:
                prog = 0.94
            elif (others_near and not outnumbered_close and style == best_style
                  and budget >= LEFT_OVER * state.player.max_hp):
                prog = 0.86  # before `pull_and_isolate`: she can pay for them all
            elif outnumbered_close:
                prog = 0.55 if style == best_style else 0.35
            else:
                prog = 0.85 if f_opt.recommendation in ("commit", "guarded_trade") else 0.4
            if over_budget and not isolated_1v1:
                prog = min(prog, 0.3)
                worst = round(state.player.hp - budget) if math.isfinite(budget) else "unbounded"
                advice = (f"the same pair followed both ways through {failed}. "
                          "Try another exit or defend here" if failed else
                          "get away from this door first" if behind else "split them through a door first")
                iso_tag += (f" [OVER BUDGET: {pack_n} foes cost ~{worst} HP at worst, "
                            f"you have {round(state.player.hp)}: {advice}]")
            if fight and fight.verdict in ("leave", "no_way_out", "heal_first", "fight_at_choke"):
                prog = min(prog, 0.2)
            options.append(
                OptionForecast(
                    option_id=f"engage_{style}",
                    kind=style,
                    summary=f"{style_desc} on {primary.name} ({round(primary.dist)}u, Smith #1){iso_tag}",
                    action={"type": "attack", "ref": primary.ref_id, "style": style},
                    horizon_s=min(3.5, max(1.0, f_opt.ttk_p50_s)),
                    expected_hp_delta=-f_opt.expected_hp_loss_3s,
                    p_death_10s=f_opt.p_death_10s,
                    progress_score=prog,
                    info_gain_score=0.2,
                    survival_margin=f_opt.survival_margin,
                    abort_if=["hp_below_reserve", "exchange_reversed", "new_flanker"],
                    metadata={"target_ref": primary.ref_id, "p_win": round(f_opt.p_win_before_reserve, 2)},
                )
            )

        # Pull-and-isolate option when outnumbered (>= 2 hostiles): drag the leader away into a 1v1
        # Not one that heals as fast as she hurts it: alone it would not fall either (AI-753).
        if len(hostiles) >= 2 and not spatially_isolated and hostiles[0].ref_id not in stays:
            leader = hostiles[0]
            door_spot = next(
                (
                    s
                    for s in state.tactical_spots
                    if s.kind in ("doorway", "exit") and s.ref_id and s.ref_id != failed and s.dist <= 900.0
                    and not s.foe_first
                ),
                None,
            )
            if door_spot is not None:
                pull_action: dict[str, Any] = (
                    {"type": "activate"} if _at_door(state, door_spot)
                    else {"type": "go_to", "ref": door_spot.ref_id})
                pull_desc = (
                    f"Pull & isolate {leader.name} via {door_spot.label} ({round(door_spot.dist)}u) "
                    f"to break {len(hostiles)}v1 and kill pursuer 1v1"
                )
            else:
                pull_target = leader
                if _nearly_dead_close(model_obs, pull_target):
                    pull_target = next(
                        (
                            h for h in hostiles
                            if h.ref_id not in stays and not _nearly_dead_close(model_obs, h)
                        ),
                        None,
                    )
                if pull_target is not None:
                    pull_action = {"type": "retreat", "ref": pull_target.ref_id,
                                   "heal": not failed and state.player.hp_ratio < 0.75}
                    pull_desc = (
                        f"Pull & isolate {pull_target.name} away from {len(hostiles)}v1 pack "
                        "to fight foes one at a time"
                    )
                else:
                    pull_action = {}
                    pull_desc = ""
            if pull_action:
                options.append(
                    OptionForecast(
                        option_id="pull_and_isolate",
                        kind="withdraw",
                        summary=pull_desc,
                        action=pull_action,
                        horizon_s=2.5,
                        expected_hp_delta=-exchange.expected_hp_loss_3s * 0.45,
                        p_death_10s=exchange.p_death_10s * 0.5,
                        progress_score=0.97 if over_budget else (0.94 if outnumbered_close else 0.84),
                        info_gain_score=0.15,
                        survival_margin=exchange.survival_margin * 1.45,
                        abort_if=["hp_below_reserve"],
                    )
                )

        # Direct offensive pressure (faster TTK, higher incoming damage) when margin is very strong
        if "melee" not in masked and exchange.survival_margin >= 1.8:
            f_melee = predict_exchange(state, style="melee", was_committed=was_committed)
            options.append(
                OptionForecast(
                    option_id="pressure_melee",
                    kind="melee",
                    summary=f"Aggressive melee pressure on {primary.name} (fast finish)",
                    action={"type": "attack", "ref": primary.ref_id, "style": "melee"},
                    horizon_s=min(2.5, max(0.8, f_melee.ttk_p50_s)),
                    expected_hp_delta=-f_melee.expected_hp_loss_3s,
                    p_death_10s=f_melee.p_death_10s,
                    progress_score=0.9,
                    info_gain_score=0.1,
                    survival_margin=f_melee.survival_margin,
                    abort_if=["hp_below_reserve", "new_flanker"],
                    metadata={"target_ref": primary.ref_id},
                )
            )

        # Moving self-heal ONLY when separated (>= 450u from all hostiles) — never face-heal! Nor again after
        # one that cost more than it gave, nor with a remedy at hand that works at once.
        nearest = min(hostiles, key=lambda h: h.dist, default=primary)
        nearest_dist = nearest.dist if hostiles else 9999.0
        remedy = (model_obs.get("injury") or {}).get("emergency_potion")
        if (
            state.player.hp_ratio < 0.65
            and state.player.has_heal_spell
            and state.player.mp >= 15.0
            and nearest_dist >= 450.0
            and "withdraw" not in masked
            and not remedy
            and not _healed_at_a_loss(model_obs)
        ):
            options.append(
                OptionForecast(
                    option_id="retreat_and_heal",
                    kind="heal",
                    summary=f"Back away from {nearest.name} ({round(nearest_dist)}u off) and cast healing",
                    action={"type": "retreat", "ref": nearest.ref_id, "heal": True},
                    horizon_s=2.0,
                    expected_hp_delta=min(state.player.max_hp - state.player.hp, 16.0),
                    p_death_10s=max(0.0, exchange.p_death_10s * 0.4),
                    progress_score=0.72,
                    info_gain_score=0.0,
                    survival_margin=exchange.survival_margin * 1.25,
                    abort_if=["motion_blocked", "hp_drop_spike"],
                    metadata={"target_ref": nearest.ref_id},
                )
            )

        # The pack stops the game: nothing hits her while she drinks.
        if state.player.hp_ratio < 0.55 and state.player.instant_heal_potions > 0:
            options.append(
                OptionForecast(
                    option_id="drink_instant_heal",
                    kind="drink_instant_heal",
                    summary=(
                        f"Nearly dead ({round(state.player.hp)} of {round(state.player.max_hp)} health): "
                        "drink as many healing potions as it takes, at once. The game stands still meanwhile"
                        if remedy else "Open inventory to drink instant Restore Health potion"
                    ),
                    action={"type": "heal"} if remedy else {"type": "press", "key": "inventory"},
                    horizon_s=0.25,
                    expected_hp_delta=min(state.player.max_hp - state.player.hp, 40.0),
                    p_death_10s=max(0.0, exchange.p_death_10s * 0.25),
                    progress_score=0.7,
                    info_gain_score=0.0,
                    survival_margin=exchange.survival_margin * 1.8,
                )
            )

        # Tactical spot options: funnel / cover / withdraw (skip distant evades during clean 1v1 commits)
        spot_added = False
        in_need = _in_need(state, exchange, stand)
        if not (isolated_1v1 and exchange.recommendation == "commit" and state.player.hp_ratio >= 0.55):
            for spot in state.tactical_spots[:3]:
                if failed and spot.ref_id == failed:
                    continue
                if spot.kind != "cover" and not in_need and (len(hostiles) < PACK or _at_door(state, spot)):
                    continue
                opt = _spot_option(state, spot, exchange, masked)
                if opt is not None:
                    options.append(opt)
                    spot_added = True

        # Mapped pathgrid escape route when wounded outdoors (never travel deeper into indoor dungeons!)
        need_escape = state.interior is False and in_need
        if need_escape and "withdraw" not in masked:
            # Not through the door of a place, either: Elara ran from two foes into the goblin mine she was on
            # her way to, and died there (AI-848).
            survey_rows = [r for r in model_obs.get("survey") or [] if isinstance(r, dict) and "i" in r
                           and r.get("destination_area") != "interior" and _gets_away(r, hostiles)]
            if survey_rows:
                dest_label = str(survey_rows[0].get("name") or "mapped route")
                options.append(
                    OptionForecast(
                        option_id="escape_via_travel",
                        kind="withdraw",
                        summary=f"Break contact along surveyed pathgrid route to {dest_label}",
                        # One that stops for the enemy she runs from is no escape: emma_lab_3 got four steps
                        # far, twice, with Gable behind her (AI-784).
                        action={"type": "travel", "option": int(survey_rows[0]["i"]), "past_enemies": True},
                        horizon_s=3.0,
                        expected_hp_delta=-exchange.expected_hp_loss_3s * 0.25,
                        p_death_10s=exchange.p_death_10s * 0.3,
                        progress_score=0.85,
                        info_gain_score=0.2,
                        survival_margin=exchange.survival_margin * 1.6,
                        abort_if=["motion_blocked", "hp_drop_spike"],
                    )
                )
            elif model_obs.get("current_area") != "separate exterior":
                options.append(
                    OptionForecast(
                        option_id="survey_road_escape",
                        kind="withdraw",
                        summary="Survey mapped pathgrid road toward town to break contact safely",
                        action={"type": "survey", "query": f"path to {town or 'Chorrol'}"},
                        horizon_s=0.1,
                        expected_hp_delta=0.0,
                        p_death_10s=0.0,
                        progress_score=0.8,
                        info_gain_score=0.9,
                        survival_margin=exchange.survival_margin * 1.5,
                    )
                )

        # Fallback retreat option when wounded or outmatched and no tactical spot is available
        if (
            not spot_added
            and "withdraw" not in masked
            and in_need
            and not _nearly_dead_close(model_obs, primary)
        ):
            options.append(
                OptionForecast(
                    option_id="retreat_from_hostile",
                    kind="withdraw",
                    summary=f"Get away from {primary.name}: out by a door or a run along the paths",
                    action={"type": "retreat", "ref": primary.ref_id},
                    horizon_s=1.5,
                    expected_hp_delta=-exchange.expected_hp_loss_3s * 0.4,
                    p_death_10s=exchange.p_death_10s * 0.6,
                    progress_score=0.5,
                    info_gain_score=0.2,
                    survival_margin=exchange.survival_margin * 1.2,
                    abort_if=["motion_blocked", "hp_drop"],
                    metadata={"target_ref": primary.ref_id},
                )
            )

    # 3. Safe HP & Magicka recharge between fights (1-hour wait instantly refills both!)
    stunted = bool((model_obs.get("conditions") or {}).get("magicka"))  # waiting brings no magicka
    mp_ratio = 1.0 if stunted else state.player.mp / max(1.0, state.player.max_mp)
    needs_recharge = not hostiles and (state.player.hp_ratio < 0.85 or mp_ratio < 0.75)
    # A refused wait advances no game frames. Repeating it cannot clear door pursuit.
    last = model_obs.get("last") or {}
    refused = last.get("action") == "wait_hour" and (last.get("result") or {}).get("outcome") in (
        "unsafe", "wait_blocked",
    )
    if needs_recharge and not model_obs.get("pursuit") and not refused:
        options.append(
            OptionForecast(
                option_id="wait_hour_recharge",
                kind="wait_hour",
                summary=(
                    f"Wait 1 hour to refill HP ({round(state.player.hp)}/{round(state.player.max_hp)}) "
                    f"& MP ({round(state.player.mp)}/{round(state.player.max_mp)}) before doors/advancing"
                ),
                action={"type": "wait_hour"},
                horizon_s=1.0,
                expected_hp_delta=max(0.0, state.player.max_hp - state.player.hp),
                p_death_10s=0.0,
                progress_score=0.92,
                info_gain_score=0.0,
                survival_margin=99.0,
                abort_if=["new_hostile"],
            )
        )
    if (
        not hostiles
        and state.player.hp_ratio < 0.80
        and (state.player.has_heal_spell or state.player.instant_heal_potions > 0)
    ):
        options.append(
            OptionForecast(
                option_id="safe_heal",
                kind="heal",
                summary=(
                    "Try healing before a pursuer arrives" if model_obs.get("pursuit")
                    else f"Heal safely ({round(state.player.hp)}/{round(state.player.max_hp)} HP)"
                ),
                action={"type": "heal"},
                horizon_s=2.0,
                expected_hp_delta=min(state.player.max_hp - state.player.hp, 35.0),
                p_death_10s=0.0,
                progress_score=0.78,
                info_gain_score=0.0,
                survival_margin=99.0,
                abort_if=["new_hostile"],
            )
        )

    # 4. Direct interaction with current crosshair target (door / NPC / container / loot)
    if state.player.target_ref and state.player.target_ref != failed:
        is_local_open_door = (
            state.player.target_type == "DOOR"
            and state.player.target_door_state in ("open", "opening")
            and "door to" not in (state.player.target_name or "").casefold()
        )
        target_track = state.tracks.get(state.player.target_ref)
        target_obs = model_obs.get("target") or {}
        live_hostile_target = (
            state.player.target_type in ("CREA", "NPC_")
            and (
                (target_track is not None and target_track.hostile and not target_track.dead)
                or (target_obs.get("hostile") and not target_obs.get("dead"))
            )
        )
        if is_local_open_door:
            door_lbl = state.player.target_name or "Door"
            door_st = str(state.player.target_door_state or "open").upper()
            options.append(
                OptionForecast(
                    option_id="pass_through_open_door",
                    kind="move",
                    summary=f"{door_lbl} is ALREADY {door_st}: walk forward (do NOT activate)",
                    action={"type": "move", "dir": "forward", "ms": 1100, "stop_on_target": False},
                    horizon_s=1.1,
                    expected_hp_delta=0.0,
                    p_death_10s=exchange.p_death_10s if hostiles else 0.0,
                    progress_score=0.85,
                    info_gain_score=0.2,
                    survival_margin=exchange.survival_margin,
                )
            )
        elif live_hostile_target:
            pass
        elif state.player.target_type in PLANTS and any(h.dist < PLANT_WAITS for h in hostiles):
            pass  # Veyra stopped for a Lady's Mantle with four Daedra behind her, and died (AI-851)
        else:
            door_tag = (
                f" ({state.player.target_door_state})"
                if state.player.target_type == "DOOR" and state.player.target_door_state
                else ""
            )
            target_lbl = state.player.target_name or state.player.target_type
            options.append(
                OptionForecast(
                    option_id="activate_target",
                    kind="activate",
                    summary=f"Activate {target_lbl}{door_tag} under crosshair",
                    action={"type": "activate"},
                    horizon_s=1.0,
                    expected_hp_delta=0.0,
                    p_death_10s=exchange.p_death_10s if hostiles else 0.0,
                    progress_score=0.75,
                    info_gain_score=0.3,
                    survival_margin=exchange.survival_margin,
                )
            )

    return options, exchange


def _at_door(state: SituationState, spot: TacticalSpot) -> bool:
    """She stands before that way out, with it under the crosshair, and only has to use it. batch1_good_066
    walked to the door that she was at, with three Daedra around her, and lost 126 health there (AI-855)."""
    ref, aimed = (str(r or "").upper().removeprefix("0X") for r in (spot.ref_id, state.player.target_ref))
    return ref != "" and ref == aimed and state.player.target_type == "DOOR" and (
        str(state.player.target_door_state or "").casefold() not in ("open", "opening", "locked"))


def _spot_option(
    state: SituationState,
    spot: TacticalSpot,
    exchange: ExchangeForecast,
    masked: set[str],
) -> OptionForecast | None:
    if spot.kind == "cover" and spot.cover_index is not None and "evade" not in masked:
        can_escape = spot.travel_s < exchange.ttd_p10_s
        return OptionForecast(
            option_id=f"funnel_to_{spot.spot_id}",
            kind="evade",
            summary=f"Move to {spot.spot_id} ({spot.label}, funnel≤{spot.max_simultaneous_attackers})",
            action={"type": "evade", "option": spot.cover_index},
            horizon_s=max(0.5, spot.travel_s),
            expected_hp_delta=-exchange.expected_hp_loss_3s * min(1.0, spot.travel_s / 3.0) * 0.6,
            p_death_10s=exchange.p_death_10s * (0.45 if can_escape else 0.9),
            progress_score=0.75 if exchange.recommendation in ("funnel_or_kite", "disengage") else 0.35,
            info_gain_score=0.35,
            survival_margin=exchange.survival_margin * (1.4 if can_escape else 0.9),
            abort_if=["motion_blocked", "los_violated", "hp_drop"],
            metadata={
                "spot_id": spot.spot_id,
                "spot_key": f"cover:{spot.cover_index}",
                "can_escape": can_escape,
            },
        )
    if spot.kind in ("doorway", "exit") and spot.ref_id and "withdraw" not in masked:
        there = _at_door(state, spot)
        can_escape = there or spot.travel_s < exchange.ttd_p10_s and not spot.foe_first
        return OptionForecast(
            option_id=f"withdraw_via_{spot.spot_id}",
            kind="withdraw",
            summary=(f"Leave through {spot.spot_id} ({spot.label}), under the crosshair now" if there else
                     f"Approach {spot.spot_id} ({spot.label}) to funnel or disengage"),
            # Out of the hull it was 787 units, and each blow she took on the way ended the walk (AI-785).
            action={"type": "activate"} if there else {
                "type": "go_to", "ref": spot.ref_id, "past_enemies": True},
            horizon_s=max(0.5, spot.travel_s),
            expected_hp_delta=-exchange.expected_hp_loss_3s * min(1.0, spot.travel_s / 3.0) * 0.7,
            p_death_10s=exchange.p_death_10s * (0.35 if can_escape else 0.95),
            progress_score=(0.8 if exchange.recommendation == "disengage" else 0.4) + {
                OUTSIDE: 0.15, DEAD_END: -0.3}.get(spot.leads, 0.0),
            info_gain_score=0.25,
            survival_margin=exchange.survival_margin * (1.5 if can_escape else 0.85),
            abort_if=["motion_blocked", "hp_drop"],
            metadata={"spot_id": spot.spot_id, "spot_key": f"door:{spot.ref_id}", "can_escape": can_escape},
        )
    return None
