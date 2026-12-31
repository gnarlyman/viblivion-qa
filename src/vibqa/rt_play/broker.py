"""Multi-Session Inference Broker & Quota/Rate-Limit Pacer (`1..12` concurrent real-time sessions).

Ensures up to 12 simultaneous 60 Hz `Oblivion64.exe` sessions never:
  1. Freeze or block their 60 Hz `motor.py` loop waiting for model responses (all inference is async),
  2. Stampede Windows `CreateProcess` with 12 simultaneous CLI subprocesses (`max_concurrent_cli = 3`),
  3. Synchronize into thundering-herd 429 bursts on shared API keys or CLI subscriptions.
"""

from __future__ import annotations

import concurrent.futures
import os
import random
import threading
import time
from typing import Any

from vibqa.config import AppConfig
from vibqa.rt_play.intents import IntentCandidate
from vibqa.rt_play.providers import (
    PROVIDERS_BY_ID,
    DecisionResult,
    PlanResult,
    ProviderExecutor,
)


def _default_max_cli_workers() -> int:
    try:
        return max(1, int(os.environ.get("VIBQA_MAX_CLI_WORKERS", "6")))
    except ValueError:
        return 6


class InferenceBroker:
    """Shared async execution & rate-pacing pool across 1..12 concurrent `rt_play` sessions."""

    def __init__(
        self,
        cfg: AppConfig,
        *,
        max_api_workers: int = 12,
        max_cli_workers: int | None = None,
    ) -> None:
        self.cfg = cfg
        if max_cli_workers is None:
            max_cli_workers = _default_max_cli_workers()
        self._executor_impl = ProviderExecutor(cfg)
        self._api_pool = concurrent.futures.ThreadPoolExecutor(
            max_workers=max(2, int(max_api_workers)),
            thread_name_prefix="rt_api",
        )
        self._cli_pool = concurrent.futures.ThreadPoolExecutor(
            max_workers=max(1, int(max_cli_workers)),
            thread_name_prefix="rt_cli",
        )
        self._lock = threading.Lock()
        self._provider_backoff_until: dict[str, float] = {}
        self._last_cli_dispatch_ts = 0.0

    def close(self) -> None:
        self._api_pool.shutdown(wait=False, cancel_futures=True)
        self._cli_pool.shutdown(wait=False, cancel_futures=True)
        self._executor_impl.close()

    def recommended_cruise_interval_s(
        self,
        provider: str,
        *,
        active_sessions: int = 1,
        cadence_mode: str = "adaptive",
    ) -> float:
        """Compute per-session cruising decision interval scaled across `1..12` active games."""
        spec = PROVIDERS_BY_ID.get(provider)
        n = max(1, min(12, int(active_sessions)))
        if provider == "heuristic-soak":
            return 0.35
        is_cli = bool(spec and spec.category == "subscription")
        if cadence_mode == "fast":
            base = 1.8 if is_cli else 0.45
        elif cadence_mode == "soak":
            base = 6.0 if is_cli else 2.5
        else:  # adaptive
            base = 3.2 if is_cli else 1.1
        # Gentle scaling across 1..12 concurrent sessions + jitter so sessions de-synchronize
        scale = 1.0 + (0.18 * (n - 1) if is_cli else 0.06 * (n - 1))
        return base * scale * random.uniform(0.88, 1.12)

    def _is_backed_off(self, provider: str) -> bool:
        with self._lock:
            return time.monotonic() < self._provider_backoff_until.get(provider, 0.0)

    def _note_result(self, provider: str, error: str | None) -> None:
        if not error:
            return
        low = error.lower()
        if "429" in low or "rate" in low or "quota" in low or "exhausted" in low:
            with self._lock:
                self._provider_backoff_until[provider] = time.monotonic() + random.uniform(8.0, 16.0)

    def submit_decision(
        self,
        *,
        provider: str,
        model: str,
        goal_text: str,
        state_summary: dict[str, Any],
        candidates: list[IntentCandidate],
        blackboard_hints: dict[str, Any],
        jpeg_frame: bytes | None = None,
        effort: str = "low",
        session: str | None = None,
    ) -> concurrent.futures.Future[DecisionResult]:
        spec = PROVIDERS_BY_ID.get(provider)
        is_cli = bool(spec and spec.category == "subscription")

        def _task() -> DecisionResult:
            if self._is_backed_off(provider) and candidates:
                top = candidates[0]
                return DecisionResult(
                    chosen_id=top.intent_id,
                    why=f"[rate_backoff_curiosity] {top.summary}",
                    probabilities={top.intent_id: 1.0},
                    provider=provider,
                    model=model,
                    cost_usd=0.0,
                )
            if is_cli:
                # Pace CLI launches slightly so concurrent sessions never spike process startup together
                with self._lock:
                    now = time.monotonic()
                    wait_s = max(0.0, (self._last_cli_dispatch_ts + 0.20) - now)
                    self._last_cli_dispatch_ts = now + wait_s
                if wait_s > 0:
                    time.sleep(wait_s)
            res = self._executor_impl.decide(
                provider=provider,
                model=model,
                goal_text=goal_text,
                state_summary=state_summary,
                candidates=candidates,
                blackboard_hints=blackboard_hints,
                jpeg_frame=jpeg_frame,
                effort=effort,
                session=session,
            )
            self._note_result(provider, res.error)
            return res

        pool = self._cli_pool if is_cli else self._api_pool
        return pool.submit(_task)

    def submit_plan(
        self,
        *,
        provider: str,
        model: str,
        goal_text: str,
        state_summary: dict[str, Any],
        current_errand: str,
        effort: str = "medium",
    ) -> concurrent.futures.Future[PlanResult]:
        spec = PROVIDERS_BY_ID.get(provider)
        is_cli = bool(spec and spec.category == "subscription")

        def _task() -> PlanResult:
            if self._is_backed_off(provider):
                return PlanResult(payload={}, provider=provider, model=model, error="rate_backoff")
            res = self._executor_impl.plan(
                provider=provider,
                model=model,
                goal_text=goal_text,
                state_summary=state_summary,
                current_errand=current_errand,
                effort=effort,
            )
            self._note_result(provider, res.error)
            return res

        pool = self._cli_pool if is_cli else self._api_pool
        return pool.submit(_task)
