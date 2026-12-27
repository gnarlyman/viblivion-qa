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

from vibqa.play import companions, engagement, free_gear, immunity, journal, loot, onward, preparation
from vibqa.play.situation_v1 import MODE_ID, SCHEMA_VERSION
from vibqa.play.situation_v1.anomaly import AnomalyOracle
from vibqa.play.situation_v1.belief import SituationState
from vibqa.play.situation_v1.context import (
    PREPARATION_PROMPT,
    SITUATION_SYSTEM_PROMPT,
    compile_situation_observation,
)
from vibqa.play.situation_v1.dynamics import PriorRegistry, update_priors_from_step
from vibqa.play.situation_v1.memory import SituationMemory
from vibqa.play.situation_v1.options import OptionForecast, generate_options
from vibqa.play.situation_v1.preparation_options import preparation_options
from vibqa.play.situation_v1.reflex import (
    HP_RESERVE_RATIO,
    arm_commitment,
    attack_slice_frames,
    evaluate_reflex,
)
from vibqa.play.situation_v1.tactics import TacticalField
from vibqa.play.situation_v1.tracking import SituationTracker


def _load_default_priors() -> PriorRegistry:
    p = Path(__file__).resolve().parents[4] / "knowledge" / "situation" / "v1" / "priors.json"
    if not p.is_file():
        return PriorRegistry()
    raw = json.loads(p.read_text(encoding="utf-8"))
    return PriorRegistry(raw.get("priors") or {})


class SituationController:
    """Manages the Situation Model v1 pipeline for one live PlaySession."""

    def __init__(self, session: Any) -> None:
        self.session = session
        self.priors = _load_default_priors()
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
        options, exchange = generate_options(
            state, model_obs, masked_kinds=masked, was_committed=was_committed,
            turns=getattr(self.session, 'turns', None), town=self._town(raw_obs),
        )
        # A ghost or a wisp and no silver: the forecast counts blows that would do nothing (AI-464).
        lost = {ref for o in options if (ref := o.action.get("ref")) and o.action.get("type") == "attack"
                and immunity.refusal(self.session, ref)}
        if lost:
            options = [o for o in options if o.action.get("ref") not in lost]
            exchange = dataclasses.replace(exchange, recommendation="disengage", p_win_before_reserve=0.0)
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
        self._log("beliefs.jsonl", state.to_summary_dict())
        self._log(
            "forecasts.jsonl",
            {
                "revision": state.revision,
                "sim_frame": state.sim_frame,
                "exchange": exchange.to_dict(),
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
        prev = self.prev_state
        compiled_obs, state = self.prepare_observation(self.session.cur, mobs, build_id=build_id)

        if going := onward.decide(self.session, mobs, note):
            state.active_commitment = self.tracker.state.active_commitment = None
            self.last_action, self.last_spot_key, self.prev_state = going[0]["action"], None, state
            self.session._attack_max_frames = None
            self._log("decisions.jsonl", {"turn": model_turn, "revision": state.revision,
                                          "sim_frame": state.sim_frame, "source": "onward", **going[0],
                                          "latency_s": 0.0})
            return going

        # Phase 1.5: Evaluate active Commitment via deterministic Reflex layer before calling LLM
        last_result = (mobs.get("last") or {}).get("result") or {}
        last_outcome = last_result.get("outcome")
        contact = last_result.get("hostile") if last_outcome == "hostile_near" else None
        if contact and engagement.enabled(self.session):
            compiled_obs["pull_contact"] = {"ref": contact, "hint": engagement.CONTACT_HINT}
        verdict = evaluate_reflex(
            prev,
            state,
            last_outcome=str(last_outcome) if last_outcome else None,
            pull_contact=compiled_obs.get("pull_contact", {}).get("ref"),
            masked_kinds=self.last_masked,
            nearby_refs=nearby_refs,
            supplies={r["ref"] for r in mobs.get("nearby") or () if r.get("type") in {"CONT", *loot.LOOSE}},
            leaves_behind=companions.fighting(self.session, self.session.cur),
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
            return reply, dec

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
        return reply, dec


def run_shadow(session_dir: Path, *, out_dir: Path | None = None) -> dict[str, Any]:
    """Run Situation Model v1 passively in Shadow Mode over a recorded Classic session's `turns.jsonl`.

    Produces `beliefs.jsonl`, `forecasts.jsonl`, and `anomalies.jsonl` without launching a game,
    returning calibration and coverage metrics.
    """
    turns_path = session_dir / "turns.jsonl"
    if not turns_path.is_file():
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
        for line in turns_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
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
