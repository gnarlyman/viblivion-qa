"""Preparation as options beside the fight (AI-364): search, rest, brew, repair, forage, store, practice.

`preparation.view` finds what is possible from here. This turns each into the same card a fight gets, so the
model weighs them in one list: what it does for readiness, how long it takes and what it risks.
"""

from __future__ import annotations

from typing import Any

from vibqa.play import readiness
from vibqa.play.situation_v1.options import OptionForecast

# Leaving a spot to walk about can meet a foe; standing still at a menu cannot (the game is paused).
RISK = {"loot": 0.01, "forage": 0.02, "store": 0.02, "rest": 0.01}
# A gain missed before the tenth major is lost for good.
WORTH = {**readiness.WEIGHTS, "level": 15, "quests": 12}
SLOW_S = 120.0  # an option this long loses half its pull


def score(helps: list[str], seconds: float) -> float:
    """0.3 to 0.9: more for a need that weighs much in the readiness score, less for a long job."""
    worth = max((WORTH.get(h, 2) for h in helps), default=2) / max(WORTH.values())
    return round(0.3 + 0.6 * worth / (1.0 + max(0.0, seconds) / SLOW_S), 2)


def preparation_options(model_obs: dict[str, Any]) -> list[OptionForecast]:
    """Best first. None while hurt: the recharge options come first then."""
    card = model_obs.get("readiness") or {}
    if (model_obs.get("injury") or {}).get("in_danger"):
        return []
    out = []
    for row in card.get("do_now") or ():
        out.append(OptionForecast(
            option_id=f"prepare_{row['id']}", kind=str(row["action"].get("type")), summary=row["summary"],
            action=row["action"], horizon_s=min(float(row["seconds"]), 60.0), expected_hp_delta=0.0,
            p_death_10s=RISK.get(row["id"], 0.0), progress_score=score(row["helps"], row["seconds"]),
            info_gain_score=0.1, survival_margin=99.0, abort_if=["new_hostile"],
            metadata={"helps": row["helps"]},
        ))
    return sorted(out, key=lambda o: -o.progress_score)
