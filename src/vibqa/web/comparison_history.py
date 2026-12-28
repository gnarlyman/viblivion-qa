"""Read completed comparisons for the Compare page."""

from __future__ import annotations

import json
import os
import re
import stat
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Any

from vibqa.config import AppConfig
from vibqa.db import Database
from vibqa.sandbox import is_retail_oracle_stale

_PAIR_DIR = re.compile(r"cmp_([1-9][0-9]*)_([1-9][0-9]*)")
_CACHE_FILENAME = "compare_report_cache.json"
_SCORE_FIELDS = ("headline_pct", "hard_gate_failed", "verdict_label")


def _timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
        return parsed.replace(tzinfo=parsed.tzinfo or UTC).astimezone(UTC)
    except (ValueError, OverflowError):
        return None


def _read_cache(path: Path, pair: tuple[int, int], mtime_ns: int) -> tuple[datetime, dict[str, Any]] | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(payload, dict) or not isinstance(payload.get("cache_key"), dict):
        return None
    report = payload.get("report")
    if not isinstance(report, dict):
        return None
    base, cand, scorecard = (report.get(k) for k in ("baseline_run", "candidate_run", "scorecard"))
    if not all(isinstance(obj, dict) for obj in (base, cand, scorecard)):
        return None
    if (base.get("id"), cand.get("id")) != pair:
        return None

    compared_at = _timestamp(payload.get("compared_at")) or datetime.fromtimestamp(
        mtime_ns / 1_000_000_000, UTC
    )
    return compared_at, {k: scorecard.get(k) for k in _SCORE_FIELDS}


class ComparisonHistory:
    """Merge persisted scorecards and report caches without running comparisons."""

    def __init__(self, cfg: AppConfig, db: Database) -> None:
        self._artifacts_dir = cfg.artifacts_dir
        self._db = db
        self._lock = Lock()
        self._cache: dict[
            tuple[int, int], tuple[tuple[int, int, int], tuple[datetime, dict[str, Any]] | None]
        ] = {}

    def _cached_pairs(
        self, runs: dict[int, dict[str, Any]], saved: set[tuple[int, int]]
    ) -> dict[tuple[int, int], tuple[datetime, dict[str, Any]]]:
        with self._lock:
            memo = {}
            results = {}
            try:
                with os.scandir(self._artifacts_dir) as dirs:
                    for directory in dirs:
                        match = _PAIR_DIR.fullmatch(directory.name)
                        if match is None:
                            continue
                        pair = (int(match[1]), int(match[2]))
                        if pair in saved or not self._valid_pair(pair, runs):
                            continue
                        path = Path(directory.path) / _CACHE_FILENAME
                        try:
                            info = path.stat()
                        except OSError:
                            continue
                        if not stat.S_ISREG(info.st_mode):
                            continue
                        stamp = (info.st_mtime_ns, info.st_size, info.st_ino)
                        hit = self._cache.get(pair)
                        if hit is None or hit[0] != stamp:
                            hit = (stamp, _read_cache(path, pair, info.st_mtime_ns))
                        memo[pair] = hit
                        if hit[1] is not None:
                            results[pair] = hit[1]
            except OSError:
                pass
            self._cache = memo
            return results

    @staticmethod
    def _valid_pair(pair: tuple[int, int], runs: dict[int, dict[str, Any]]) -> bool:
        base, cand = (runs.get(run_id) for run_id in pair)
        return (
            base is not None
            and cand is not None
            and pair[0] != pair[1]
            and base["scenario_name"] == cand["scenario_name"]
            and base["engine_kind"] in {"retail", "viblivion"}
            and cand["engine_kind"] == "viblivion"
            and bool(base["weather_sync"]) == bool(cand["weather_sync"])
        )

    def completed(
        self, entries: list[dict[str, Any]], *, oracle: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        """Return every completed ordered pair, newest first."""
        with self._db.connect() as conn:
            runs = {
                row["id"]: dict(row)
                for row in conn.execute(
                    """
                    SELECT r.id, r.engine_kind, r.scenario_name,
                           CASE WHEN r.engine_kind = 'retail'
                                THEN json_extract(r.summary_json, '$.oracle_fingerprint') END AS fingerprint,
                           CASE WHEN json_extract(r.summary_json, '$.console_errors.scanned')
                             THEN COALESCE(
                                json_extract(r.summary_json, '$.console_errors.ref_error_count'), 0)
                           END AS ref_errors,
                           json_extract(r.summary_json, '$.weather_sync') AS weather_sync,
                           COALESCE(NULLIF(b.label, ''), r.engine_kind) AS build_label,
                           s.subsystem
                    FROM runs r
                    LEFT JOIN builds b ON b.id = r.build_id
                    LEFT JOIN scenarios s ON s.name = r.scenario_name
                    WHERE r.status NOT IN ('pending', 'running')
                    """
                )
            }
            summaries = conn.execute(
                """
                SELECT baseline_run_id, candidate_run_id, updated_at, headline_pct,
                       hard_gate_failed, verdict_label
                FROM comparison_summaries
                """
            ).fetchall()

        if oracle is not None:
            # The Compare picker needs run badges and scores, not the checks,
            # thumbnails and full scorecards used by Board and Annotations.
            for run in runs.values():
                if run["engine_kind"] == "retail":
                    fp = run.pop("fingerprint")
                    actual = json.loads(fp) if isinstance(fp, str) and fp.startswith("{") else None
                    run["stale"] = is_retail_oracle_stale(actual, oracle)
        saved = {}
        for row in summaries:
            fields = dict(row)
            pair = (fields.pop("baseline_run_id"), fields.pop("candidate_run_id"))
            compared_at = _timestamp(fields.pop("updated_at"))
            if compared_at is not None and self._valid_pair(pair, runs):
                fields["hard_gate_failed"] = bool(fields["hard_gate_failed"])
                saved[pair] = (compared_at, fields)

        items = {(entry["retail_run_id"], entry["viblivion_run_id"]): entry for entry in entries}
        completed = self._cached_pairs(runs, set(saved)) | saved
        ordered = sorted(completed, key=lambda pair: (completed[pair][0], pair[1], pair[0]), reverse=True)
        out = []
        for pair in ordered:
            compared_at, fields = completed[pair]
            base, cand = (runs[run_id] for run_id in pair)
            previous = items.get(pair, {})
            if oracle is not None and base["engine_kind"] == "retail":
                previous = {
                    "retail_oracle_stale": base["stale"],
                    "ref_errors": {"retail": base["ref_errors"], "viblivion": cand["ref_errors"]},
                }
            out.append(
                {
                    **fields,
                    **{
                        k: previous[k]
                        for k in ("needs_triage_count", "ref_errors", "retail_oracle_stale")
                        if k in previous
                    },
                    "scenario_name": cand["scenario_name"],
                    "subsystem": cand["subsystem"] or "",
                    "retail_run_id": pair[0],
                    "viblivion_run_id": pair[1],
                    "retail_run": {"build_label": base["build_label"]},
                    "viblivion_run": {"build_label": cand["build_label"]},
                    "compared_at": compared_at.isoformat(),
                    "is_build_pair": base["engine_kind"] == "viblivion",
                    "undiffed": False,
                }
            )
        return out
