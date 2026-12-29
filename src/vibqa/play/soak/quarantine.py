"""Scoped backoff and a bounded, non-blocking handoff to incident reporting."""

from __future__ import annotations

import hashlib
import json
import math
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from queue import Full, Queue

from vibqa.play import journal


@dataclass(frozen=True, slots=True)
class AIPlayAnomaly:
    verb: str
    target_id: str
    quest_stage_hash: str
    failures: int
    cooldown_s: float
    reason: str

    def submit(self, store, *, session_id: str, build_id: int | None = None):
        """For the consuming worker. No database calls on the decision path."""
        key = json.dumps([session_id, self.verb, self.target_id, self.quest_stage_hash]).encode()
        return store.record_raw_incident(
            source="play.soak",
            kind="AIPlayAnomaly",
            session_id=session_id,
            build_id=build_id,
            summary=f"{self.verb} failed on {self.target_id} ({self.reason})",
            dedupe_key="play:" + hashlib.sha256(key).hexdigest(),
            meta=asdict(self),
        )


class QuarantineLedger:
    """Single-controller ledger. Drain anomalies on a separate worker or supply its queue."""

    def __init__(
        self,
        *,
        base_s: float = 10,
        max_s: float = 600,
        decay_s: float = 300,
        capacity: int = 1024,
        clock: Callable[[], float] = time.monotonic,
        anomalies: Queue[AIPlayAnomaly] | None = None,
    ):
        if not all(math.isfinite(s) and s > 0 for s in (base_s, max_s, decay_s)) or base_s > max_s:
            raise ValueError("invalid cooldown durations")
        if capacity < 1:
            raise ValueError("positive ledger capacity required")
        self.clock, self.capacity = clock, capacity
        self.base_s, self.max_s, self.decay_s = base_s, max_s, decay_s
        self.anomalies = anomalies if anomalies is not None else Queue(maxsize=capacity)
        self.dropped = 0
        self._entries: OrderedDict[tuple[str, str, str], tuple[int, float]] = OrderedDict()

    def snapshot(self, *, wall_time: float | None = None) -> dict:
        """JSON view for the status publisher. Convert monotonic deadlines to UTC epoch seconds."""
        now = self.clock()
        stamp = time.time() if wall_time is None else wall_time
        return {
            "at": stamp,
            "dropped": self.dropped,
            "cooldowns": [
                dict(
                    verb=key[0],
                    target_id=key[1],
                    quest_stage_hash=key[2],
                    failures=count,
                    expires_at=stamp + (until - now),
                )
                for key, (count, until) in self._entries.items()
                if until > now
            ],
        }

    def publish(self, folder: Path) -> None:
        """Publish from the periodic status path, outside the decision loop."""
        log = journal.Journal(folder / "quarantine.jsonl")
        try:
            log.append(self.snapshot())
        finally:
            log.close()

    def remaining(self, verb: str, target_id: str, quest_stage_hash: str) -> float:
        entry = self._entries.get((verb, target_id, quest_stage_hash))
        return max(0.0, entry[1] - self.clock()) if entry else 0.0

    def success(self, verb: str, target_id: str, quest_stage_hash: str):
        self._entries.pop((verb, target_id, quest_stage_hash), None)

    def fail(self, verb: str, target_id: str, quest_stage_hash: str, reason: str) -> float:
        key = (verb, target_id, quest_stage_hash)
        now = self.clock()
        count, until = self._entries.get(key, (0, now))
        if now < until:
            return until - now
        count = 1 + max(0, count - int((now - until) / self.decay_s))
        # Saturate the penalty as well as the duration, so it can decay after a long soak.
        count = min(count, 1 + math.ceil(math.log2(self.max_s / self.base_s)))
        delay = min(self.max_s, self.base_s * 2 ** (count - 1))
        self._entries[key] = (count, now + delay)
        self._entries.move_to_end(key)
        if len(self._entries) > self.capacity:
            self._entries.popitem(last=False)
        try:
            self.anomalies.put_nowait(AIPlayAnomaly(*key, count, delay, reason))
        except Full:
            self.dropped += 1
        return delay
