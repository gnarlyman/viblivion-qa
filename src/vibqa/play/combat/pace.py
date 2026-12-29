"""Immutable, branch-local measurements. A controller commits each completed turn once."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace


@dataclass(frozen=True, slots=True)
class _Rate:
    mean: float = 0
    count: int = 0

    def sample(self, value: float) -> _Rate:
        # Short half-life for equipment changes. Limit the influence of a final, nearly instant hit.
        weight = 1 / min(self.count + 1, 6)
        if self.count and self.mean > 0:
            value = min(value, self.mean * 4)
        return _Rate(self.mean + weight * (value - self.mean), self.count + 1)

    def estimate(self, prior: float, strength: float) -> float:
        n = min(12, self.count)
        return (strength * prior + n * self.mean) / (strength + n)


@dataclass(frozen=True, slots=True)
class _LogRate:
    """Positive work per combat second. Smooth multiplicative errors symmetrically."""

    mean: float = 0
    count: int = 0

    def sample(self, value: float) -> _LogRate:
        if value == 0:
            return self  # No completed work from which to estimate a positive rate.
        if not self.count:
            return _LogRate(value, 1)
        weight = 1 / min(self.count + 1, 6)
        log_mean = (1 - weight) * math.log(self.mean) + weight * math.log(value)
        return _LogRate(math.exp(log_mean), self.count + 1)

    def estimate(self, prior: float, strength: float) -> float:
        if not self.count:
            return prior
        n = min(12, self.count)
        return math.exp((strength * math.log(prior) + n * math.log(self.mean)) / (strength + n))


@dataclass(frozen=True, slots=True)
class _Opponent:
    key: str
    taken: _Rate = _Rate()
    healing: _Rate = _Rate()


@dataclass(frozen=True, slots=True)
class CharacterPace:
    last_turn: int = -1
    dealt: _LogRate = _LogRate()
    opponents: tuple[_Opponent, ...] = ()

    def fork(self) -> CharacterPace:
        """Start a new session at this exact checkpoint, retaining its past measurements."""
        return replace(self, last_turn=-1)

    def observe(
        self,
        *,
        turn: int,
        seconds: float,
        archetype: str,
        form: str | None = None,
        dealt: float | None = None,
        combat_seconds: float | None = None,
        taken: float | None = None,
        healed: float | None = None,
    ) -> CharacterPace:
        """Measure incoming damage and healing over the whole exposure, dealt work after approach."""
        if turn <= self.last_turn:
            raise ValueError("measurements must advance the turn")
        if not math.isfinite(seconds) or seconds <= 0:
            raise ValueError("invalid observation duration")

        if combat_seconds is None:
            combat_seconds = seconds
        if not math.isfinite(combat_seconds) or combat_seconds <= 0:
            raise ValueError("invalid combat duration")

        def update(rate, amount, duration=seconds):
            if amount is None:
                return rate
            if not math.isfinite(amount) or amount < 0 or not math.isfinite(amount / duration):
                raise ValueError("invalid measured amount")
            return rate.sample(amount / duration)

        rows = list(self.opponents)
        if taken is not None or healed is not None:
            for key in _keys(archetype, form):
                row = next((r for r in rows if r.key == key), _Opponent(key))
                if row in rows:
                    rows.remove(row)
                rows.append(_Opponent(key, update(row.taken, taken), update(row.healing, healed)))
        return CharacterPace(turn, update(self.dealt, dealt, combat_seconds), tuple(rows[-128:]))

    def rates(self, archetype: str, form: str | None, incoming: float) -> tuple[float, float]:
        """Pool sparse base-form observations toward their archetype. Never key on actor references."""
        healing = 0.0
        for key in _keys(archetype, form):
            row = next((r for r in self.opponents if r.key == key), None)
            if row:
                incoming = row.taken.estimate(incoming, 3)
                if row.healing.count:
                    healing = row.healing.mean
        return incoming, healing

    def dps(self, *, level: int | None, max_hp: float, weapon_out: bool, mp: float) -> float:
        """Effective work per combat second after approach, including time lost to blocks."""
        rank = level if level is not None else max(1, (max_hp - 90) / 12)
        prior = (0.45 + 0.21 * rank + 0.004 * max_hp) * (0.8 + min(0.5, mp / 480))
        prior *= 1.05 if weapon_out else 1
        return self.dealt.estimate(prior, 4)


def _keys(archetype, form):
    yield "type:" + archetype
    if form:
        yield "form:" + form
