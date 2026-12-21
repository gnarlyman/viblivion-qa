"""Structured Situation Cards, 2-Stage Retriever, and Save-Lineage Memory Store.

Replaces the 56 KB `driver_clean.txt` prose-rule soup with typed, predicate-gated,
Beta-scored Situation Cards stored in `knowledge/situation/v1/cards.json`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from vibqa.play.situation_v1.belief import SituationState

MAX_RETRIEVED_CARDS = 6


@dataclass(slots=True)
class SituationCard:
    """One structured, empirically scored situational rule."""

    card_id: str
    domain: str  # combat | navigation | survival | dialogue | economy
    predicates: dict[str, Any]  # hard applicability conditions
    advise: str
    mask_options: list[str] = field(default_factory=list)
    boost_options: list[str] = field(default_factory=list)
    alpha: float = 2.0
    beta: float = 1.0
    provenance: list[str] = field(default_factory=list)
    status: str = "active"  # candidate | shadow | active | retired
    build_id: int | None = None

    @property
    def confidence(self) -> float:
        return self.alpha / max(1e-6, self.alpha + self.beta)

    def matches(self, state: SituationState, *, build_id: int | None = None) -> bool:
        if self.status != "active":
            return False
        if self.build_id is not None and build_id is not None and self.build_id != build_id:
            return False
        p = self.predicates
        if "mode" in p and state.player.mode != p["mode"]:
            return False
        if "min_hostiles" in p and len(state.live_hostiles()) < int(p["min_hostiles"]):
            return False
        if "max_hostiles" in p and len(state.live_hostiles()) > int(p["max_hostiles"]):
            return False
        if "max_hp_ratio" in p and state.player.hp_ratio > float(p["max_hp_ratio"]):
            return False
        if "min_hp_ratio" in p and state.player.hp_ratio < float(p["min_hp_ratio"]):
            return False
        if "requires_potions" in p and bool(p["requires_potions"]) and state.player.instant_heal_potions <= 0:
            return False
        if "min_ledge_risk" in p and state.ledge_risk_behind < float(p["min_ledge_risk"]):
            return False
        if "off_pathgrid" in p and bool(p["off_pathgrid"]) != (not state.player.on_pathgrid):
            return False
        if "min_distance_to_path" in p and state.player.distance_to_path < float(p["min_distance_to_path"]):
            return False
        if "ignore_discontinuities" in p and state.discontinuity in set(p["ignore_discontinuities"]):
            return False
        if "archetype" in p:
            want = str(p["archetype"])
            if not any(t.threat.archetype == want for t in state.live_hostiles()):
                return False
        return True

    def to_prompt_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "id": self.card_id,
            "advise": self.advise,
            "conf": round(self.confidence, 2),
        }
        if self.mask_options:
            out["mask"] = self.mask_options
        if self.boost_options:
            out["prefer"] = self.boost_options
        return out


class SituationMemory:
    """Two-stage Situation Card retriever + save-lineage-aware memory container."""

    def __init__(self, cards: list[SituationCard] | None = None) -> None:
        self.cards: list[SituationCard] = list(cards or [])
        self._failure_episodes: dict[str, list[dict[str, Any]]] = {}  # keyed by save_lineage_id

    @classmethod
    def load_default(cls) -> SituationMemory:
        root = Path(__file__).resolve().parents[4] / "knowledge" / "situation" / "v1" / "cards.json"
        if not root.is_file():
            return cls([])
        raw = json.loads(root.read_text(encoding="utf-8"))
        cards = [
            SituationCard(
                card_id=row["id"],
                domain=row.get("domain", "general"),
                predicates=row.get("predicates") or {},
                advise=row["advise"],
                mask_options=list(row.get("mask_options") or []),
                boost_options=list(row.get("boost_options") or []),
                alpha=float(row.get("alpha", 2.0)),
                beta=float(row.get("beta", 1.0)),
                provenance=list(row.get("provenance") or []),
                status=row.get("status", "active"),
                build_id=row.get("build_id"),
            )
            for row in raw.get("cards", [])
        ]
        return cls(cards)

    def retrieve(
        self,
        state: SituationState,
        *,
        build_id: int | None = None,
        limit: int = MAX_RETRIEVED_CARDS,
    ) -> tuple[list[SituationCard], set[str]]:
        """Stage 1: hard predicate filter. Stage 2: rank by confidence & option-ordering impact."""
        eligible = [c for c in self.cards if c.matches(state, build_id=build_id)]
        # Cards that actively mask/boost options rank ahead of purely advisory cards at equal confidence.
        eligible.sort(
            key=lambda c: (bool(c.mask_options or c.boost_options), c.confidence, len(c.predicates)),
            reverse=True,
        )
        chosen = eligible[:limit]
        masked: set[str] = set()
        for c in chosen:
            masked.update(c.mask_options)
        return chosen, masked

    def record_failure(self, lineage_id: str, episode: dict[str, Any]) -> None:
        self._failure_episodes.setdefault(lineage_id, []).append(episode)

    def recent_failures(self, lineage_id: str, limit: int = 3) -> list[dict[str, Any]]:
        return list(self._failure_episodes.get(lineage_id, [])[-limit:])
