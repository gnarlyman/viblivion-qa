"""Single-flight planning for a polling turn loop. No game or model client dependency."""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Sequence
from concurrent.futures import Future
from dataclasses import dataclass, field, replace
from threading import Event, Lock, Thread

from vibqa.play.state import WorldSnapshot

from .arbiter import ArbiterDecision, BrainState, Failure, PlanStep


@dataclass(frozen=True, slots=True)
class PlannerRequest:
    epoch: int
    snapshot: WorldSnapshot
    goal: str = ""
    frames: tuple[bytes, ...] = field(default=(), repr=False)
    failure_summary: str = ""
    blocked: Failure | None = None
    context: object | None = field(default=None, repr=False)

    def __post_init__(self):
        frames = tuple(self.frames)
        if any(not isinstance(frame, bytes) or not frame for frame in frames):
            raise ValueError("Expected nonempty encoded frames")
        object.__setattr__(self, "frames", frames)


@dataclass(frozen=True, slots=True)
class PlannerReply:
    epoch: int
    plan: tuple[PlanStep, ...] = ()
    error: str | None = None
    sequence: int = 0


@dataclass(slots=True)
class _Flight:
    request: PlannerRequest
    deadline: float
    future: Future[tuple[float, PlannerReply]]
    ready: Event
    expired: bool = False


class AsyncPlanner:
    """Call tick on every decision, including while another owner is running.

    Timeout releases the arbiter, never starting a second callable over one still
    running. A non-cooperative callable retains the single worker slot until it
    returns. Queued work also has a deadline. The worker cannot mutate brain state.
    """

    def __init__(
        self,
        plan: Callable[[PlannerRequest], Sequence[PlanStep]],
        *,
        timeout_s: float = 30.0,
        backoff_s: float = 1.0,
        max_backoff_s: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ):
        if not all(math.isfinite(t) and t > 0 for t in (timeout_s, backoff_s, max_backoff_s)):
            raise ValueError("Planner timings must be finite and positive")
        if backoff_s > max_backoff_s:
            raise ValueError("Backoff exceeds its cap")
        self._plan = plan
        self._clock = clock
        self._timeout = timeout_s
        self._base = backoff_s
        self._cap = max_backoff_s
        self._delay = backoff_s
        self._retry_at = 0.0
        self._lock = Lock()
        self._epoch = 0
        self._sequence = 0
        self._flight: _Flight | None = None
        self._pending: PlannerRequest | None = None
        self._pending_deadline = 0.0
        self._ready = Event()
        self._reset = False
        self._reason = ""

    @property
    def epoch(self) -> int:
        with self._lock:
            return self._epoch

    @property
    def invalidation_reason(self) -> str:
        with self._lock:
            return self._reason

    def invalidate(self, reason: str) -> int:
        """Discard old work, including a reply already polled but not yet applied."""
        with self._lock:
            self._epoch += 1
            self._reason = reason
            self._reset = True
            self._pending = None
            self._delay = self._base
            self._retry_at = 0.0
            return self._epoch

    def request(
        self,
        snapshot: WorldSnapshot,
        *,
        goal: str = "",
        frames: Sequence[bytes] = (),
        failure_summary: str = "",
        blocked: Failure | None = None,
        context: object | None = None,
    ) -> Event:
        """Keep the latest distinct request. Repeated signals cannot extend a deadline.

        The returned event signals worker completion only. Poll for a current reply
        or timeout. Superseded pending requests never run.
        """
        with self._lock:
            request = PlannerRequest(
                self._epoch, snapshot, goal, tuple(frames), failure_summary, blocked, context
            )
            self._reset = False
            if self._flight and not self._flight.expired and request == self._flight.request:
                self._pending = None
                return self._flight.ready
            if self._pending == request:
                return self._ready
            now = self._clock()
            if self._pending is None:
                self._pending_deadline = max(now, self._retry_at) + self._timeout
            self._pending = request
            self._ready = Event()
            self._sequence += 1
            self._start(now)
            return self._ready

    def _start(self, now: float) -> None:
        if self._flight or self._pending is None or now < self._retry_at:
            return
        flight = _Flight(self._pending, now + self._timeout, Future(), self._ready)
        flight.future.add_done_callback(lambda _, ready=flight.ready: ready.set())
        self._flight = flight
        self._pending = None
        # Blocking provider code never runs under the broker lock. A hung provider
        # cannot block process exit or create an unbounded executor queue.
        worker = Thread(target=self._run, args=(flight,), daemon=True, name="play-planner")
        try:
            worker.start()
        except RuntimeError:
            flight.future.set_result((now, PlannerReply(self._epoch, error="worker unavailable")))

    def _run(self, flight: _Flight) -> None:
        request = flight.request
        try:
            steps = tuple(self._plan(request))
            if not all(isinstance(step, PlanStep) for step in steps):
                raise TypeError("Expected PlanStep sequence")
            if steps and request.blocked:
                first, prior = steps[0], request.blocked
                if (first.action, first.target) == (prior.action, prior.target) and (
                    first.approach is None or first.approach == prior.approach
                ):
                    raise ValueError("Planner repeated the blocked approach")
            reply = PlannerReply(request.epoch, steps)
        except Exception as exc:
            reply = PlannerReply(request.epoch, error=type(exc).__name__)
        flight.future.set_result((self._clock(), reply))

    def _failed(self, now: float, error: str) -> PlannerReply | None:
        self._retry_at = now + self._delay
        self._delay = min(self._cap, 2 * self._delay)
        if self._pending is not None:
            self._pending_deadline = self._retry_at + self._timeout
            if self._pending.blocked is not None:
                # An older error must not release the arbiter to overwrite a queued visual replan.
                return None
        return PlannerReply(self._epoch, error=error, sequence=self._sequence)

    def poll(self) -> PlannerReply | None:
        """Advance queued work and take at most one current reply without waiting."""
        with self._lock:
            now = self._clock()
            flight = self._flight
            if flight and flight.future.done():
                self._flight = None
                finished, reply = flight.future.result()
                if not flight.expired and reply.epoch == self._epoch:
                    if finished >= flight.deadline:
                        return self._failed(now, "timeout")
                    if reply.error:
                        return self._failed(now, reply.error)
                    self._delay = self._base
                    if self._pending is None:
                        return replace(reply, sequence=self._sequence)
            elif flight and not flight.expired and now >= flight.deadline:
                flight.expired = True
                if flight.request.epoch == self._epoch:
                    return self._failed(now, "timeout")
            if self._pending is not None and now >= self._pending_deadline:
                self._pending = None
                return self._failed(now, "timeout")
            self._start(now)
            return None

    def apply_reply(self, state: BrainState, reply: PlannerReply | None) -> BrainState:
        """Commit a matching reply and release refresh_pending as one immutable update."""
        with self._lock:
            if reply is None:
                if self._reset:
                    self._reset = False
                    return replace(state, refresh_pending=False)
                return state
            if reply.epoch != self._epoch or reply.sequence != self._sequence:
                return state
            self._sequence += 1
            return replace(state, plan=state.plan if reply.error else reply.plan, refresh_pending=False)

    def tick(
        self,
        decision: ArbiterDecision,
        snapshot: WorldSnapshot,
        *,
        goal: str = "",
        frames: Sequence[bytes] | Callable[[], Sequence[bytes]] = (),
    ) -> BrainState:
        """Only a visual escalation reads the caller's recent frame ring, oldest first."""
        if decision.request_plan:
            if decision.request_vision:
                images = frames() if callable(frames) else frames
                self.request(
                    snapshot,
                    goal=goal,
                    frames=images,
                    failure_summary=decision.failure_summary,
                    blocked=decision.failure,
                )
            else:
                self.request(snapshot, goal=goal)
        return self.apply_reply(decision.state, self.poll())
