"""Multi-verb objective/area churn detection and throttled Lead notifications."""

from __future__ import annotations

import json
import os
import time
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from vibqa.play.results import ActionResult, ActionStatus

FAIL_OUTCOMES = frozenset(
    {
        "timeout",
        "stuck",
        "no_safe_route",
        "no_route",
        "wrong_floor",
        "same_blocked_route",
        "arrived_no_target",
        "refused",
        "shut_gate",
        "locked_door",
    }
)


@dataclass(frozen=True, slots=True)
class StuckLoopAlert:
    turn: int
    anchor_cell: str
    place: str
    quest_stage_hash: str
    dry_turns: int
    fail_turns: int
    survey_turns: int
    top_actions: tuple[tuple[str, int], ...]
    start_frame: str | None = None

    @property
    def top_summary(self) -> str:
        return ", ".join(f"{act} ({n}x)" for act, n in self.top_actions)

    @property
    def top_target(self) -> str:
        if not self.top_actions:
            return "unknown"
        return self.top_actions[0][0].split("->", 1)[0] or "unknown"

    @property
    def dedupe_key(self) -> str:
        return f"churn:{self.anchor_cell}:{self.quest_stage_hash}:{self.top_target[:48]}"

    @property
    def summary(self) -> str:
        where = self.place or self.anchor_cell
        return (
            f"Stuck in {where} for {self.dry_turns} decisions without progress "
            f"({self.fail_turns} failures, {self.survey_turns} lookups): {self.top_summary}"
        )[:280]

    def submit(
        self,
        store: Any,
        *,
        session_id: str,
        build_id: int | None = None,
        evidence_path: str = "",
    ) -> dict[str, Any]:
        return store.record_raw_incident(
            source="play.churn",
            kind="stuck_loop",
            summary=self.summary,
            dedupe_key=self.dedupe_key,
            session_id=session_id,
            build_id=build_id,
            severity="high",
            evidence_path=evidence_path,
            meta=asdict(self),
        )


class ChurnDetector:
    """Detect semantic loops that vary verbs or step out and back across one door."""

    def __init__(
        self,
        *,
        dry_threshold: int = 18,
        min_failures: int = 4,
        min_surveys: int = 6,
        new_cell_sustain: int = 3,
    ) -> None:
        self.dry_threshold = dry_threshold
        self.min_failures = min_failures
        self.min_surveys = min_surveys
        self.new_cell_sustain = new_cell_sustain
        self.dry_turns = 0
        self.fail_turns = 0
        self.survey_turns = 0
        self.alerted = False
        self.anchor_cell = ""
        self.start_frame: str | None = None
        self._quest_hash: str | None = None
        self._visited_cells: set[str] = set()
        self._pending_cell: str | None = None
        self._new_cell_streak = 0
        self._seen_hostiles: set[str] = set()
        self._dead_hostiles: set[str] = set()
        self._peak_items: dict[str, int] = {}
        self._tried: Counter[str] = Counter()

    def reset(self, *, full: bool = False) -> None:
        self.dry_turns = 0
        self.fail_turns = 0
        self.survey_turns = 0
        self.alerted = False
        self.anchor_cell = ""
        self.start_frame = None
        self._quest_hash = None
        self._visited_cells.clear()
        self._pending_cell = None
        self._new_cell_streak = 0
        self._tried.clear()
        if full:
            self._seen_hostiles.clear()
            self._dead_hostiles.clear()
            self._peak_items.clear()

    def observe(
        self,
        *,
        turn: int,
        kind: str,
        target: str,
        result: ActionResult,
        obs: Mapping[str, Any],
        quest_stage_hash: str,
        place: str = "",
        frame_path: str | None = None,
        is_idle: bool = False,
    ) -> StuckLoopAlert | None:
        if is_idle:
            return None
        cell = str(obs.get("cell_id") or "")
        progressed = False

        if self._quest_hash is None:
            self._quest_hash = quest_stage_hash
            if cell:
                self._visited_cells.add(cell)
        elif quest_stage_hash != self._quest_hash:
            progressed = True

        for row in obs.get("nearby") or ():
            if not isinstance(row, Mapping):
                continue
            ref = str(row.get("ref") or "")
            if not ref:
                continue
            if row.get("hostile") and not row.get("dead"):
                self._seen_hostiles.add(ref)
            elif (
                row.get("dead")
                and (row.get("hostile") or ref in self._seen_hostiles)
                and ref not in self._dead_hostiles
            ):
                self._dead_hostiles.add(ref)
                progressed = True

        out_word = str(result.detail.get("outcome") or result.status.value)
        if kind == "attack" and out_word in ("killed", "other_killed"):
            progressed = True

        if result.effect.gold > 0 or (
            any(v > 0 for v in result.effect.items.values()) and kind not in ("wear", "repair")
        ):
            progressed = True

        possessions = obs.get("possessions")
        if isinstance(possessions, Mapping) and possessions.get("items_complete"):
            items = possessions.get("items")
            if isinstance(items, list):
                counts: Counter[str] = Counter()
                for item in items:
                    if isinstance(item, Mapping) and type(item.get("count")) is int:
                        counts[str(item.get("id") or "")] += item["count"]
                if not self._peak_items:
                    self._peak_items = dict(counts)
                else:
                    for fid, cnt in counts.items():
                        if cnt > self._peak_items.get(fid, 0):
                            self._peak_items[fid] = cnt
                            if kind not in ("wear", "repair"):
                                progressed = True

        if cell and cell not in self._visited_cells:
            if self._pending_cell == cell:
                self._new_cell_streak += 1
            else:
                self._pending_cell = cell
                self._new_cell_streak = 1
            if self._new_cell_streak >= self.new_cell_sustain:
                progressed = True
        else:
            self._pending_cell = None
            self._new_cell_streak = 0

        if progressed:
            self._quest_hash = quest_stage_hash
            self.dry_turns = 0
            self.fail_turns = 0
            self.survey_turns = 0
            self.alerted = False
            self._tried.clear()
            self._visited_cells = {cell} if cell else set()
            self._pending_cell = None
            self._new_cell_streak = 0
            self.anchor_cell = cell
            self.start_frame = frame_path
            return None

        if self.dry_turns == 0:
            self.anchor_cell = cell
            self.start_frame = frame_path
        self.dry_turns += 1
        if kind in ("survey", "consult"):
            self.survey_turns += 1
        if (
            (result.goal_met is False and result.status is not ActionStatus.INTERRUPTED)
            or result.status in (ActionStatus.FAILED, ActionStatus.IMPOSSIBLE)
            or out_word in FAIL_OUTCOMES
        ):
            self.fail_turns += 1
        label = f"{kind}:{target}->{out_word}" if target else f"{kind}->{out_word}"
        self._tried[label] += 1

        if (
            not self.alerted
            and self.dry_turns >= self.dry_threshold
            and (self.fail_turns >= self.min_failures or self.survey_turns >= self.min_surveys)
        ):
            self.alerted = True
            return StuckLoopAlert(
                turn=turn,
                anchor_cell=self.anchor_cell or cell,
                place=place,
                quest_stage_hash=quest_stage_hash,
                dry_turns=self.dry_turns,
                fail_turns=self.fail_turns,
                survey_turns=self.survey_turns,
                top_actions=tuple(self._tried.most_common(3)),
                start_frame=self.start_frame,
            )
        return None


def notify_play_incident(
    ops_db: Path,
    *,
    dedupe_key: str,
    session_id: str,
    incident_id: int | None,
    kind: str,
    summary: str,
    evidence_path: str,
    target_lead: str = "claude-lead",
    cooldown_s: float = 300.0,
    send_fn: Callable[..., Any] | None = None,
    now_epoch: float | None = None,
) -> bool:
    """Send a deduplicated, rate-limited `#ops` wake message for a play incident."""
    if os.environ.get("VIBQA_OPS_AUTO_NOTIFY", "1") == "0":
        return False
    ops_dir = ops_db.parent.parent / "ops"
    if send_fn is None and not ops_dir.is_dir():
        return False

    ledger_path = ops_dir / "play_incident_notifications.json"
    now = time.time() if now_epoch is None else now_epoch
    notified: list[str] = []
    last_sent = 0.0
    if ledger_path.is_file():
        try:
            raw = json.loads(ledger_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                notified = [str(k) for k in raw.get("notified") or ()]
                last_sent = float(raw.get("last_sent_epoch") or 0.0)
        except (OSError, ValueError, TypeError):
            notified = []
            last_sent = 0.0

    if dedupe_key in notified or (last_sent > 0.0 and (now - last_sent) < cooldown_s):
        return False

    body = (
        f"Auto-detected AI-play `{kind}` in `{session_id}` (raw_incident #{incident_id}): {summary}\n"
        f"Evidence: `{evidence_path}`"
    )
    try:
        if send_fn is not None:
            send_fn(target_lead=target_lead, sender="soak-watchdog", text=body)
        else:
            from vibqa.config import load_config
            from vibqa.ops.cli_handlers import send_ops_peer_message

            send_ops_peer_message(load_config(), target_lead=target_lead, sender="soak-watchdog", text=body)
    except Exception:
        return False

    try:
        ops_dir.mkdir(parents=True, exist_ok=True)
        notified.append(dedupe_key)
        tmp = ledger_path.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps({"notified": notified[-500:], "last_sent_epoch": now}, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(tmp, ledger_path)
    except OSError:
        pass
    return True
