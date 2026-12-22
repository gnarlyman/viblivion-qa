"""Lean Situation Context Compiler for Situation Model v1.

Replaces the 56 KB `driver_clean.txt` monolithic prompt with:
1. A compact, cacheable ~2 KB core system prompt (identity, QA ethics, action schema).
2. A structured, decision-ready Situation Brief: player state, combat geometry, tracked hostiles,
   named tactical spots, Pareto-ranked Options with Forecasts, and top retrieved Situation Cards.
"""

from __future__ import annotations

from typing import Any

from vibqa.play.situation_v1.belief import SituationState
from vibqa.play.situation_v1.dynamics import ExchangeForecast
from vibqa.play.situation_v1.memory import SituationCard
from vibqa.play.situation_v1.options import OptionForecast

SITUATION_SYSTEM_PROMPT = """\
You are an autonomous QA playtester for The Elder Scrolls IV: Oblivion (Viblivion 64-bit port),
running in experimental Situation Model v1 mode. The game pauses while you decide.

You receive a structured `situation` brief computed from live telemetry: persistent entity tracks
(kinematics, closing speed, intent, threat), probabilistic combat forecasts (`ttk_p50_s`,
`ttd_p10_s`, `survival_margin`, `recommendation`), named tactical spots (`P1`, `P2`, ...),
grounded executable `options`, and context-matched `cards`.

Core rules:
1. Use ordinary player controls only. Never invent refs or option indices absent from the current
   observation or `options`.
2. Prefer grounded `options` when they fit your goal; respect `mask` directives in active `cards`.
   In combat, `attack` runs a reactive duel: it reads the foe's wind-up, takes the blow on the
   shield, power-attacks the recoil and sidesteps spells. It ends `killed`, or `hp_low` below 30%
   health so you can heal or break off. Pick the target and the place; it does the swordwork.
3. In menus, use `menu_select {"option": i}` or `press {"key": "tab"}`. Never send `activate`
   with extra fields — send only `{"type": "activate"}` when `target` is what you want.
4. Valid action types: `activate`, `go_to {"ref"}`, `travel {"option"}`, `survey {"query"}`,
   `attack {"ref", "style": "auto|melee|guarded|backpedal|tactical"}`, `retreat {"ref", "heal": bool}`,
   `evade {"option"}`, `rejoin_path`, `heal`, `protect`, `charm {"ref"}`, `follow {"ref"}`,
   `wait_hour`, `recover_magicka`, `menu_select {"option"}`, `press {"key"}`, `look`, `move`,
   `wait {"ms"}`, `consult {"topic", "query"|"page"}` (pass `query` or `page` for `guide`),
   `plan {"goals": [...]}`, `fast_travel {"place"}`,
   `done {"claim"}`, `give_up {"reason"}`.
5. Record a concise falsifiable expectation in `note` (<=40 words) and reply with one valid JSON
   object: {"action": {...}, "why": "<=25 words", "note": "<=40 words"}.
"""

# Keys already synthesized into `situation` whose raw Classic prose/dicts are redundant.
_REDUNDANT_CLASSIC_KEYS = frozenset({"cover_candidates", "engagement"})


def compile_situation_observation(
    base_model_obs: dict[str, Any],
    state: SituationState,
    exchange: ExchangeForecast,
    options: list[OptionForecast],
    cards: list[SituationCard],
    recent_anomalies: list[dict[str, Any]],
    last_commitment_outcome: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the lean situation-augmented observation passed to the LLM driver."""
    situation_block: dict[str, Any] = {
        "v": "situation-v1",
        **state.to_summary_dict(),
        "exchange_forecast": exchange.to_dict(),
        "options": [o.to_card() for o in options[:8]],
    }
    if cards:
        situation_block["cards"] = [c.to_prompt_dict() for c in cards]
    if recent_anomalies:
        situation_block["anomalies"] = recent_anomalies[-2:]
    if last_commitment_outcome:
        situation_block["last_commitment_outcome"] = last_commitment_outcome

    # Preserve essential Classic interaction fields while stripping keys already modeled in `situation`.
    compiled = {k: v for k, v in base_model_obs.items() if k not in _REDUNDANT_CLASSIC_KEYS}
    if isinstance(compiled.get("pathgrid"), dict):
        compiled["pathgrid"] = {k: v for k, v in compiled["pathgrid"].items() if k not in ("note", "warning")}
    # Surface engine-verified door_state ("open" / "closed") directly on target and nearby doors
    if isinstance(compiled.get("target"), dict) and state.player.target_door_state:
        compiled["target"] = {**compiled["target"], "door_state": state.player.target_door_state}
    if isinstance(compiled.get("nearby"), list):
        annotated_nearby = []
        for row in compiled["nearby"]:
            if isinstance(row, dict):
                ref_s = str(row.get("ref") or "")
                extra: dict[str, Any] = {}
                if row.get("type") == "DOOR":
                    tr = state.tracks.get(ref_s)
                    if tr and tr.door_state:
                        extra["door_state"] = tr.door_state
                if ref_s and ref_s in state.unreachable_refs:
                    extra["unreachable"] = state.unreachable_refs[ref_s]
                if extra:
                    row = {**row, **extra}
            annotated_nearby.append(row)
        compiled["nearby"] = annotated_nearby
    compiled["situation"] = situation_block
    return compiled
