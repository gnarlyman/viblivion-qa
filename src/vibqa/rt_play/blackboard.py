"""Thread-safe Strategic Blackboard for non-blocking System-2 quest & exploration planning.

System-2 runs asynchronously on a background worker pool without ever pausing the 60 Hz simulation.
Whenever it completes a planning pass, it atomically publishes persistent `errand` memory,
priority target names/refs, dialogue topics, and character creation presets that `intents.py`
and System-1 consume on the next decision tick.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class BlackboardSnapshot:
    revision: int = 0
    errand: str = ""
    target_names: list[str] = field(default_factory=list)
    target_refs: list[str] = field(default_factory=list)
    preferred_topics: list[str] = field(default_factory=list)
    character_name: str = "VibQA"
    updated_at_mono: float = 0.0

    def to_hints(self) -> dict[str, Any]:
        return {
            "revision": self.revision,
            "errand": self.errand,
            "target_names": list(self.target_names),
            "target_refs": list(self.target_refs),
            "preferred_topics": list(self.preferred_topics),
            "character_name": self.character_name,
        }


class StrategicBlackboard:
    def __init__(self, *, character_name: str = "VibQA") -> None:
        self._lock = threading.Lock()
        self._snap = BlackboardSnapshot(character_name=character_name or "VibQA")
        self._last_trigger_cell = ""
        self._last_trigger_ts = 0.0

    def snapshot(self) -> BlackboardSnapshot:
        with self._lock:
            return BlackboardSnapshot(
                revision=self._snap.revision,
                errand=self._snap.errand,
                target_names=list(self._snap.target_names),
                target_refs=list(self._snap.target_refs),
                preferred_topics=list(self._snap.preferred_topics),
                character_name=self._snap.character_name,
                updated_at_mono=self._snap.updated_at_mono,
            )

    def should_wake_planner(
        self,
        *,
        cell_hex: str,
        need_planner_flag: bool,
        top_confidence: float,
        min_interval_s: float = 15.0,
    ) -> bool:
        now = time.monotonic()
        with self._lock:
            if (now - self._last_trigger_ts) < min_interval_s:
                return False
            cell_changed = bool(cell_hex and cell_hex != self._last_trigger_cell)
            if need_planner_flag or top_confidence < 0.42 or (cell_changed and self._snap.revision == 0):
                self._last_trigger_ts = now
                self._last_trigger_cell = cell_hex
                return True
            return False

    def apply_plan(self, payload: dict[str, Any]) -> BlackboardSnapshot:
        with self._lock:
            self._snap.revision += 1
            if isinstance(payload.get("errand"), str) and payload["errand"].strip():
                self._snap.errand = payload["errand"].strip()[:280]
            if isinstance(payload.get("target_names"), list):
                self._snap.target_names = [
                    str(x).strip()[:80] for x in payload["target_names"][:6] if str(x).strip()
                ]
            if isinstance(payload.get("target_refs"), list):
                self._snap.target_refs = [
                    str(x).strip().upper()[:16] for x in payload["target_refs"][:6] if str(x).strip()
                ]
            if isinstance(payload.get("preferred_topics"), list):
                self._snap.preferred_topics = [
                    str(x).strip()[:60] for x in payload["preferred_topics"][:6] if str(x).strip()
                ]
            self._snap.updated_at_mono = time.monotonic()
            return BlackboardSnapshot(
                revision=self._snap.revision,
                errand=self._snap.errand,
                target_names=list(self._snap.target_names),
                target_refs=list(self._snap.target_refs),
                preferred_topics=list(self._snap.preferred_topics),
                character_name=self._snap.character_name,
                updated_at_mono=self._snap.updated_at_mono,
            )
