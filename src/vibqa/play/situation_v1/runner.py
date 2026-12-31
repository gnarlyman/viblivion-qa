"""Experimental Situation Model v1 Runner, Reflex Controller, and Shadow Mode.

- `SituationController`: attached lazily to `PlaySession` ONLY when `decision_mode == "situation-v1"`.
  Writes isolated artifacts under `<session_dir>/situation/*.jsonl`.
- `run_shadow(session_dir)`: runs the full Sensor Fusion -> Tracker -> Dynamics -> Tactical Field
  -> Anomaly Oracle pipeline passively over any recorded Classic session (`turns.jsonl`) to
  validate tracking, TTK/TTD calibration, and bug detection before letting it control play.
"""

from __future__ import annotations

import dataclasses
import json
import math
from pathlib import Path
from typing import Any

from vibqa.play import (
    companions,
    engagement,
    free_gear,
    immunity,
    journal,
    loot,
    onward,
    preparation,
    reach,
    skills,
)
from vibqa.play import protocol as P
from vibqa.play.combat import AllyView, CharacterPace, FightAssessment, FightModel, FightWorld
from vibqa.play.results import ActionResult
from vibqa.play.situation_v1 import MODE_ID, SCHEMA_VERSION
from vibqa.play.situation_v1.anomaly import AnomalyOracle
from vibqa.play.situation_v1.belief import SituationState
from vibqa.play.situation_v1.context import (
    PREPARATION_PROMPT,
    SITUATION_SYSTEM_PROMPT,
    compile_situation_observation,
)
from vibqa.play.situation_v1.dynamics import PriorRegistry, advance_pace, fight_world, update_priors_from_step
from vibqa.play.situation_v1.memory import SituationMemory
from vibqa.play.situation_v1.options import OptionForecast, exit_route, generate_options
from vibqa.play.situation_v1.preparation_options import preparation_options
from vibqa.play.situation_v1.reflex import (
    HP_RESERVE_RATIO,
    arm_commitment,
    attack_slice_frames,
    evaluate_reflex,
)
from vibqa.play.situation_v1.tactics import TacticalField
from vibqa.play.situation_v1.tracking import SituationTracker
from vibqa.play.state import WorldSnapshot

LAYERS = {  # who decided, by the `source` of a decision, for the figures
    "onward": "onward", "reflex": "reflex", "arbiter": "arbiter", "obvious": "plan", "vision": "vision",
    "decision": "decision", "fallback": "fallback"}


def _load_default_priors() -> PriorRegistry:
    p = Path(__file__).resolve().parents[4] / "knowledge" / "situation" / "v1" / "priors.json"
    if not p.is_file():
        return PriorRegistry()
    raw = json.loads(p.read_text(encoding="utf-8"))
    return PriorRegistry(raw.get("priors") or {})


def _id(value: Any) -> str | None:
    return P.fmt_id(P.parse_hex_id(value))


def _allies(model_obs: dict, state: SituationState, actors: dict) -> tuple[AllyView, ...]:
    # PlaySession already calls companions.view. Keep its roster, joining the
    # raw action target and HP which are omitted from the short driver text.
    roster = model_obs.get("goes_with_you") or model_obs.get("companions") or ()
    rows = roster.get("who", ()) if isinstance(roster, dict) else roster
    foes = {_id(t.ref_id): t for t in state.live_hostiles()}
    allies = []
    for row in rows:
        ref = _id(row.get("ref"))
        raw = actors.get(ref, {})
        if not ref or raw.get("dead") or row.get("dead"):
            continue
        attackers = {_id(r) for r in row.get("attacked_by") or ()}
        attackers.update(r for r in foes if _id(actors.get(r, {}).get("after")) == ref)
        pressure = sum(t.threat.expected_dps for r, t in foes.items() if r in attackers)
        hp = raw.get("hp", row.get("hp"))
        target = foes.get(_id(raw.get("after") or row.get("target")))
        allies.append(AllyView(
            ref, tuple(t.ref_id for r, t in foes.items() if r in attackers),
            seconds_left=max(0, hp) / pressure if pressure and hp is not None else math.inf,
            essential=bool(raw.get("essential") or row.get("essential")),
            dps=max(0, row.get("dps") or 0), target=target.ref_id if target else None,
        ))
    return tuple(allies)


def _finite(value: Any) -> Any:
    """Unknown survival time or an unkillable foe must still produce valid JSON."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, (list, tuple)):
        return [_finite(v) for v in value]
    if isinstance(value, dict):
        return {k: _finite(v) for k, v in value.items()}
    return value


def _fight_record(world: FightWorld, assessment: FightAssessment, pace: CharacterPace) -> dict:
    record = dataclasses.asdict(assessment)
    for row, foe in zip(record["foes"], world.foes, strict=True):
        row.update(base_id=foe.form, archetype=foe.archetype, immune=foe.immune,
                   reachable=foe.reachable, hp=foe.hp)
    record.update(weapon=world.weapon, can_heal=world.can_heal, on_pathgrid=world.on_pathgrid,
                  choke_available=world.choke_available,
                  pace={"last_turn": pace.last_turn, "samples": pace.dealt.count,
                        "dps": world.personal_dps(pace),
                        "latest_form": dataclasses.asdict(pace.opponents[-1]) if pace.opponents else None})
    return _finite(record)


class SituationController:
    """Manages the Situation Model v1 pipeline for one live PlaySession."""

    def __init__(self, session: Any) -> None:
        self.session = session
        self.priors = _load_default_priors()
        self.pace = CharacterPace()
        self.fight_world: FightWorld | None = None
        self.memory = SituationMemory.load_default()
        lineage = (
            str(getattr(session, "opt", None).from_node or "root")
            if getattr(session, "opt", None)
            else "root"
        )
        self.tracker = SituationTracker(self.priors.lookup, save_lineage_id=lineage)
        self.tactics = TacticalField()
        self.oracle = AnomalyOracle()
        self.prev_state: SituationState | None = None
        self.last_action: dict[str, Any] | None = None
        self.last_spot_key: str | None = None
        self.recent_anomalies: list[dict[str, Any]] = []
        self.last_options: list[OptionForecast] = []
        self.last_masked: set[str] = set()
        self.out_dir = Path(session.dir) / "situation"
        self.out_dir.mkdir(parents=True, exist_ok=True)
        (self.out_dir / "anomalies.jsonl").touch(exist_ok=True)
        (self.out_dir / "reflex.jsonl").touch(exist_ok=True)
        self._journals: dict[str, journal.Journal] = {}
        meta_path = self.out_dir / "meta.json"
        if not meta_path.exists():
            journal.write_once(
                meta_path,
                {"mode": MODE_ID, "schema_version": SCHEMA_VERSION, "lineage": lineage},
            )

    def _log(self, filename: str, record: dict[str, Any]) -> None:
        j = self._journals.get(filename)
        if j is None:
            j = journal.Journal(self.out_dir / filename)
            self._journals[filename] = j
        j.append(record)

    def _town(self, obs: dict[str, Any]) -> str | None:
        """Where the road to safety leads. From the coast near Leyawiin it led to Chorrol (AI-784)."""
        world = getattr(self.session, "world", None)
        return world.nearest_town(obs.get("cell_id"), obs.get("pos"), free_gear.CITIES) if hasattr(
            world, "nearest_town") else None

    def critical_escape(self, action: dict) -> bool:
        """Only the selected withdrawal can shorten a walk, even at the same survey index."""
        state = self.tracker.state
        comm = state.active_commitment
        return (comm is not None and comm.option_id == "escape_via_travel"
                and comm.option_args == action and state.player.hp_ratio < HP_RESERVE_RATIO
                and state.interior is False)

    def _counted(self, turn: int, reply: dict, dec: dict, **more: Any) -> tuple[dict, dict]:
        """Told to the figures of this session, where it keeps any (H-531)."""
        if (ds := getattr(self.session, "decision_stats", None)) is not None:
            ds.on_decision(**{
                "turn": turn, "layer": LAYERS.get(dec["source"], "decision"), "model": None,
                "action": reply["action"], "why": reply.get("why") or "",
                "latency_ms": 1000.0 * (dec.get("latency_s") or 0.0),
                "gap_frames": self.session.cur.get("gap_frames") or 0, "sure": dec.get("sure"),
                "intent": reply.get("note") or "", **more})
        return reply, dec

    def _count_end(self, mobs: dict[str, Any], turn: int) -> None:
        """How the decision before this one ended."""
        end = (mobs.get("last") or {}).get("result")
        if end and (ds := getattr(self.session, "decision_stats", None)) is not None:
            end = dict(end.detail, outcome=end.detail.get("outcome") or end.status.value) if isinstance(
                end, ActionResult) else end
            ds.on_decision_outcome(
                turn=turn - 1, outcome=end.get("outcome"), frames_run=end.get("frames") or 0)

    def _goes_without_saying(self, action: dict[str, Any], seen: dict[str, Any], turn: int) -> None:
        """`onward` takes this step without a question."""

    def _leaves_behind(self, state: SituationState) -> bool:
        """Whether she is on her way to a door out of here while somebody who goes with her is in a fight. To
        walk about in the same place leaves nobody behind."""
        comm = state.active_commitment
        ref = comm.option_args.get("ref") if comm and comm.option_args.get("type") == "go_to" else None
        return bool(ref) and skills.is_load_door(self.session, ref) and companions.fighting(
            self.session, self.session.cur)

    def _check_tactical_feedback(self, prev: SituationState, curr: SituationState) -> None:
        """Update tactical spot hypotheses when observed motion or damage contradicts them."""
        if not self.last_spot_key or curr.discontinuity is not None:
            return
        moved = math.dist(prev.player.pos[:2], curr.player.pos[:2])
        if moved < 25.0 and (self.last_action or {}).get("type") in ("evade", "go_to"):
            self.tactics.record_failed_motion(self.last_spot_key)
        if curr.player.hp < prev.player.hp - 5.0 and self.last_spot_key.startswith("cover:"):
            self.tactics.record_los_violation(self.last_spot_key)

    def _try_reflex_continuation(self, state: SituationState) -> dict[str, Any] | None:
        """Continue an active Commitment without an LLM call while its assumptions hold."""
        comm = state.active_commitment
        if comm is None:
            return None
        if comm.slices_executed >= comm.max_slices or state.sim_frame >= comm.deadline_frame:
            state.active_commitment = None
            return None
        if state.discontinuity is not None or state.player.mode != "game":
            state.active_commitment = None
            return None
        # Check abort predicates
        if "hp_below_reserve" in comm.abort_if and state.player.hp_ratio < 0.35:
            state.active_commitment = None
            return None
        if "new_hostile" in comm.abort_if and state.live_hostiles():
            state.active_commitment = None
            return None
        if "motion_blocked" in comm.abort_if and self.prev_state is not None:
            if math.dist(self.prev_state.player.pos[:2], state.player.pos[:2]) < 20.0:
                state.active_commitment = None
                return None
        return None  # Default safe: defer to Tactician LLM unless explicitly armed for reflex slicing

    def _assess(self, state: SituationState, raw: dict, seen: dict, anomalous: bool,
                masked: set[str]) -> tuple[FightWorld, FightAssessment]:
        actors = {ref: r for r in raw.get("nearby") or () if (ref := _id(r.get("ref")))}
        hp = {t.ref_id: value for t in state.tracks.values()
              if isinstance(value := actors.get(_id(t.ref_id), {}).get("hp"), (float, int))
              and math.isfinite(value)}
        before = self.fight_world
        if state.discontinuity == "reload" or (before and state.revision <= before.turn):
            self.pace = CharacterPace()
        elif before and not anomalous and self.last_action:
            self.pace = advance_pace(
                self.pace, before, state, self.last_action, seconds=state.dt_frames / P.SHIM_FPS,
                observed_hp=hp, last=seen.get("last"),
            )

        foes = state.live_hostiles()
        immune = {t.ref_id for t in foes if immunity.refusal(self.session, t.ref_id)}
        pack = raw.get("possessions") or {}
        level = pack.get("level") or raw.get("level") or seen.get("level") or (
            seen.get("last_checkpoint") or getattr(self.session, "saved_stats", None) or {}).get("level")
        comm = state.active_commitment
        focus = comm.option_args.get("ref") if comm and comm.option_args.get("type") == "attack" else None
        world = fight_world(
            state, self.pace, allies=_allies(seen, state, actors), immune=immune, focus=focus,
            level=level if isinstance(level, int) else None,
            snapshot=WorldSnapshot.from_obs({"possessions": pack}) if foes else None,
            observed_hp=hp,
        )
        # Don't bridge an anomalous sample, menu, or broken time series.
        self.fight_world = world if not anomalous and state.player.mode == "game" else None
        route = exit_route(state, seen, masked) if foes else None
        return world, FightModel.assess(world, pace=self.pace, exit_route=route)

    def prepare_observation(
        self,
        raw_obs: dict[str, Any],
        model_obs: dict[str, Any],
        *,
        build_id: int | None = None,
        last_commitment_outcome: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], SituationState]:
        """Run Perception -> Tracker -> Anomaly -> Priors -> Tactics -> Options -> Cards -> Compiler."""
        # The view before this one, also when no decision came of it: a way through a door in between was
        # taken for a fall through the floor (AI-776).
        prev = self.tracker.state if self.tracker.state.revision else self.prev_state
        state = self.tracker.update(raw_obs, model_obs, last_action=self.last_action)

        anomalies = self.oracle.check(prev, state, self.last_action)
        for anom in anomalies:
            rec = anom.to_dict()
            self.recent_anomalies.append(rec)
            self._log("anomalies.jsonl", rec)

        if prev is not None:
            update_priors_from_step(prev, state, anomalous=bool(anomalies))
            self._check_tactical_feedback(prev, state)

        state.tactical_spots = self.tactics.build_spots(state, model_obs)
        cards, masked = self.memory.retrieve(state, build_id=build_id)
        was_committed = bool(
            state.active_commitment and state.active_commitment.option_id.startswith("engage_")
        )
        world, fight = self._assess(state, raw_obs, model_obs, bool(anomalies), masked)
        options, exchange = generate_options(
            state, model_obs, masked_kinds=masked, was_committed=was_committed,
            pace=self.pace, world=world, fight=fight,
            turns=getattr(self.session, 'turns', None), town=self._town(raw_obs),
        )
        lost = {foe.ref for foe in world.foes if foe.immune}
        if lost:
            options = [o for o in options
                       if o.action.get("ref") not in lost or o.action.get("type") != "attack"]
        if not state.live_hostiles() and state.player.mode != "menu":
            # AI-364: with no foe listed, getting ready competes with moving on.
            options += [o for o in preparation_options(model_obs) if o.kind not in masked]
        self.last_options = options
        self.last_masked = masked

        compiled = compile_situation_observation(
            model_obs,
            state,
            exchange,
            options,
            cards,
            self.recent_anomalies,
            last_commitment_outcome=last_commitment_outcome,
        )
        record = _fight_record(world, fight, self.pace)
        if fight.foes:
            compiled["situation"]["fight"] = record
        self._log("beliefs.jsonl", state.to_summary_dict())
        self._log(
            "forecasts.jsonl",
            {
                "revision": state.revision,
                "sim_frame": state.sim_frame,
                "exchange": exchange.to_dict(),
                "fight": record,
                "options": [o.to_card() for o in options[:6]],
                "cards": [c.card_id for c in cards],
            },
        )
        return compiled, state

    def consult(
        self, compiled_obs: dict[str, Any], model_turn: int, note: str, **limits: Any
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """The question to the model, with the game standing still. `rt_play.pilot` asks another way."""
        # Swap in the lean cacheable Situation system prompt for this decision call
        orig_rules = self.session.rules
        self.session.rules = SITUATION_SYSTEM_PROMPT + (
            PREPARATION_PROMPT if preparation.active(getattr(self.session, "goal", None)) else "")
        try:
            return self.session._decide_classic(compiled_obs, model_turn, note, **limits)
        finally:
            self.session.rules = orig_rules

    def decide(
        self,
        mobs: dict[str, Any],
        model_turn: int,
        note: str,
        *,
        nearby_refs: set[str] | None = None,
        n_markers: int | None = None,
        n_options: int | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Drop-in decision hook called by PlaySession._decide when decision_mode == 'situation-v1'."""
        build_id = (self.session.build or {}).get("id")
        self._count_end(mobs, model_turn)
        prev = self.prev_state
        last = mobs.get("last") or {}
        result = last.get("result")
        typed = result if isinstance(result, ActionResult) else None
        if typed is not None:
            result = dict(typed.detail)
            mobs = {**mobs, "last": {**last, "result": result}}
        elif result:
            action = (self.last_action or {}).get("type") or last.get("action") or ""
            typed = ActionResult.from_legacy(str(action), result)
        compiled_obs, state = self.prepare_observation(self.session.cur, mobs, build_id=build_id)

        if going := onward.decide(self.session, mobs, note):
            state.active_commitment = self.tracker.state.active_commitment = None
            self.last_action, self.last_spot_key, self.prev_state = going[0]["action"], None, state
            self.session._attack_max_frames = None
            self._log("decisions.jsonl", {"turn": model_turn, "revision": state.revision,
                                          "sim_frame": state.sim_frame, "source": "onward", **going[0],
                                          "latency_s": 0.0})
            self._goes_without_saying(going[0]["action"], compiled_obs, model_turn)
            return self._counted(model_turn, *going)
        if "it_said" in mobs:
            compiled_obs["it_said"] = mobs["it_said"]

        # Phase 1.5: Evaluate active Commitment via deterministic Reflex layer before calling LLM
        last_result = (mobs.get("last") or {}).get("result") or {}
        last_outcome = last_result.get("outcome")
        contact = last_result.get("hostile") if last_outcome == "hostile_near" else None
        if contact and reach.refusal(self.session.cur, contact):
            contact = None  # by now it has no way to her
        if contact and engagement.enabled(self.session):
            compiled_obs["pull_contact"] = {"ref": contact, "hint": engagement.CONTACT_HINT}
        verdict = evaluate_reflex(
            prev,
            state,
            last_result=typed,
            immune={f.ref for f in self.fight_world.foes if f.immune} if self.fight_world else None,
            pull_contact=compiled_obs.get("pull_contact", {}).get("ref"),
            masked_kinds=self.last_masked,
            nearby_refs=nearby_refs,
            supplies={r["ref"] for r in mobs.get("nearby") or () if r.get("type") in {"CONT", *loot.LOOSE}},
            leaves_behind=self._leaves_behind(state),
        )
        if state.active_commitment is not None:
            self._log(
                "reflex.jsonl",
                {
                    "turn": model_turn,
                    "revision": state.revision,
                    "sim_frame": state.sim_frame,
                    "option_id": state.active_commitment.option_id,
                    "slices_executed": state.active_commitment.slices_executed,
                    "last_result": {"status": typed.status, "cause": typed.cause,
                                    "goal_met": typed.goal_met, "retry": typed.retry} if typed else None,
                    **verdict.to_dict(),
                },
            )

        if verdict.continue_reflex and verdict.action is not None and state.active_commitment is not None:
            state.active_commitment.slices_executed += 1
            ref = str(verdict.action.get("ref") or "")
            if ref in state.tracks and state.tracks[ref].hp is not None:
                state.active_commitment.expect["target_hp_before"] = round(state.tracks[ref].hp, 1)
            reply = {"action": verdict.action, "why": verdict.why, "note": note}
            dec = {
                "source": "reflex",
                "latency_s": 0.0,
                "cost_usd": 0.0,
                "usage": {},
                "valid": True,
                "reflex_reason": verdict.reason,
            }
            self.last_action = verdict.action
            self.session._attack_max_frames = (
                attack_slice_frames(state) if verdict.action.get("type") == "attack" else None
            )
            self.prev_state = state
            self._log(
                "decisions.jsonl",
                {
                    "turn": model_turn,
                    "revision": state.revision,
                    "sim_frame": state.sim_frame,
                    "source": "reflex",
                    "action": verdict.action,
                    "why": verdict.why,
                    "note": note,
                    "latency_s": 0.0,
                },
            )
            return self._counted(model_turn, reply, dec)

        # Commitment ended or aborted: clear it and inform Tactician why it was woken up
        if state.active_commitment is not None:
            abort_info = {
                "option_id": state.active_commitment.option_id,
                "reason": verdict.reason,
                "expect_met": verdict.expect_met,
                "details": verdict.details,
            }
            compiled_obs["situation"]["last_commitment_outcome"] = abort_info
            state.active_commitment = None
            self.tracker.state.active_commitment = None

        reply, dec = self.consult(
            compiled_obs,
            model_turn,
            note,
            nearby_refs=nearby_refs,
            n_markers=n_markers,
            n_options=n_options,
        )

        action = reply.get("action") or {}
        self.last_action = action
        self.session._attack_max_frames = (
            attack_slice_frames(state) if action.get("type") == "attack" else None
        )
        self.last_spot_key = None
        if action.get("type") == "evade" and action.get("option") is not None:
            self.last_spot_key = f"cover:{action['option']}"
        elif action.get("type") == "go_to" and action.get("ref"):
            self.last_spot_key = f"door:{action['ref']}"

        # Arm a fresh falsifiable Commitment if the Tactician chose a multi-step action
        matched = next((o for o in self.last_options if o.action == action), None)
        new_comm = arm_commitment(
            state, action, matched_option=matched, note=str(reply.get("note") or "")
        )
        state.active_commitment = new_comm
        self.tracker.state.active_commitment = new_comm
        self.prev_state = state

        self._log(
            "decisions.jsonl",
            {
                "turn": model_turn,
                "revision": state.revision,
                "sim_frame": state.sim_frame,
                "source": dec.get("source", "model"),
                "action": action,
                "why": reply.get("why", ""),
                "note": reply.get("note", ""),
                "latency_s": dec.get("latency_s"),
                "commitment_armed": new_comm.option_id if new_comm else None,
            },
        )
        return self._counted(model_turn, reply, dec)


def run_shadow(session_dir: Path, *, out_dir: Path | None = None) -> dict[str, Any]:
    """Run Situation Model v1 passively in Shadow Mode over a recorded Classic session's `turns.jsonl`.

    Produces `beliefs.jsonl`, `forecasts.jsonl`, and `anomalies.jsonl` without launching a game,
    returning calibration and coverage metrics.
    """
    turns_path = session_dir / "turns.jsonl"
    if not journal.kept(turns_path):
        raise FileNotFoundError(f"No turns.jsonl found in {session_dir}")

    dest = out_dir or (session_dir / "situation_shadow")
    dest.mkdir(parents=True, exist_ok=True)
    for fn in ("beliefs.jsonl", "forecasts.jsonl", "anomalies.jsonl", "summary.json"):
        p = dest / fn
        if p.exists():
            p.unlink()

    j_beliefs = journal.Journal(dest / "beliefs.jsonl")
    j_forecasts = journal.Journal(dest / "forecasts.jsonl")
    (dest / "anomalies.jsonl").touch(exist_ok=True)
    j_anomalies = journal.Journal(dest / "anomalies.jsonl")

    priors = _load_default_priors()
    memory = SituationMemory.load_default()
    tracker = SituationTracker(priors.lookup, save_lineage_id=session_dir.name)
    tactics = TacticalField()
    oracle = AnomalyOracle()

    prev_state: SituationState | None = None
    last_action: dict[str, Any] | None = None
    turns_processed = 0
    combat_turns = 0
    anomalies_found = 0
    cards_fired_total = 0

    try:
        for rec in journal.read_lines(turns_path):
            raw_obs = rec.get("before") or rec.get("after")
            model_obs = rec.get("model_obs")
            if not isinstance(raw_obs, dict) or not isinstance(model_obs, dict):
                continue

            state = tracker.update(raw_obs, model_obs)
            anoms = oracle.check(prev_state, state, last_action)
            for a in anoms:
                anomalies_found += 1
                j_anomalies.append(a.to_dict())

            if prev_state is not None:
                update_priors_from_step(prev_state, state, anomalous=bool(anoms))

            state.tactical_spots = tactics.build_spots(state, model_obs)
            cards, masked = memory.retrieve(state)
            cards_fired_total += len(cards)
            options, exchange = generate_options(state, model_obs, masked_kinds=masked)
            if state.live_hostiles():
                combat_turns += 1

            j_beliefs.append(state.to_summary_dict())
            j_forecasts.append(
                {
                    "turn": rec.get("turn"),
                    "revision": state.revision,
                    "sim_frame": state.sim_frame,
                    "classic_action": rec.get("action"),
                    "exchange": exchange.to_dict(),
                    "top_options": [o.option_id for o in options[:4]],
                    "cards": [c.card_id for c in cards],
                }
            )
            prev_state = state
            last_action = rec.get("action")
            turns_processed += 1
    finally:
        j_beliefs.close()
        j_forecasts.close()
        j_anomalies.close()

    summary = {
        "mode": MODE_ID,
        "shadow": True,
        "source_session": session_dir.name,
        "out_dir": str(dest),
        "turns_processed": turns_processed,
        "combat_turns": combat_turns,
        "anomalies_found": anomalies_found,
        "avg_cards_per_turn": round(cards_fired_total / max(1, turns_processed), 2),
    }
    journal.write_once(dest / "summary.json", summary)
    return summary
