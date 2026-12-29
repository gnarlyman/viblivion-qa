import time
from dataclasses import replace
from threading import Event

import pytest

from vibqa.play.brain import Arbiter, AsyncPlanner, BrainState, PlanStep
from vibqa.play.state import WorldSnapshot

WALK = PlanStep("walk", "nav", "A")
TALK = PlanStep("talk", "quests", "B")
WAITING = BrainState(plan=(WALK,), refresh_pending=True)


def snapshot(seq=1):
    return WorldSnapshot.from_obs(dict(seq=seq))


def receive(planner):
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        reply = planner.poll()
        if reply is not None:
            return reply
        time.sleep(0.001)
    pytest.fail("planner reply never arrived")


def test_single_flight_and_only_latest_snapshot_runs():
    started, release = Event(), Event()
    calls = []

    def plan(request):
        calls.append(request)
        if request.snapshot.seq == 1:
            started.set()
            assert release.wait(5)
        return [PlanStep("walk", "nav", request.goal)]

    broker = AsyncPlanner(plan)
    try:
        broker.request(snapshot(), goal="first")
        assert started.wait(2)
        for _ in range(5):
            broker.request(snapshot(), goal="first")
        broker.request(snapshot(2), goal="second")
        for _ in range(5):
            broker.request(snapshot(3), goal="third")
        assert len(calls) == 1
        assert broker.poll() is None
        assert broker.apply_reply(WAITING, None) is WAITING
    finally:
        release.set()
    reply = receive(broker)
    assert [(r.epoch, r.snapshot.seq, r.goal) for r in calls] == [(0, 1, "first"), (0, 3, "third")]
    assert reply.plan == (replace(WALK, target="third"),)
    applied = broker.apply_reply(WAITING, reply)
    assert applied.plan == reply.plan and not applied.refresh_pending
    assert broker.apply_reply(WAITING, reply) is WAITING
    assert broker.poll() is None


def test_duplicate_request_is_one_call_and_output_is_frozen():
    calls, steps = [], [TALK]

    def plan(request):
        calls.append(request)
        return steps

    broker = AsyncPlanner(plan)
    for _ in range(30):
        broker.request(snapshot())
    reply = receive(broker)
    steps.clear()
    assert len(calls) == 1 and reply.plan == (TALK,)
    assert broker.poll() is None
    assert broker.apply_reply(WAITING, reply) == BrainState(plan=(TALK,))


def test_invalidate_discards_in_flight_and_old_pending_and_releases_arbiter():
    release = Event()
    calls = []

    def plan(request):
        calls.append(request.epoch)
        assert release.wait(5)
        return [WALK if request.epoch == 0 else TALK]

    broker = AsyncPlanner(plan)
    try:
        broker.request(snapshot())
        broker.request(snapshot(2))
        assert broker.invalidate("save changed") == 1
        assert broker.invalidation_reason == "save changed"
        assert broker.apply_reply(WAITING, broker.poll()) == BrainState(plan=(WALK,))
        broker.request(snapshot(3))
        assert broker.invalidate("new goal") == 2
        broker.request(snapshot(4))
    finally:
        release.set()
    reply = receive(broker)
    assert calls == [0, 2]
    assert reply.epoch == broker.epoch == 2
    assert broker.apply_reply(WAITING, reply) == BrainState(plan=(TALK,))


def test_invalidate_between_poll_and_apply_and_out_of_order_same_epoch():
    broker = AsyncPlanner(lambda request: [TALK])
    broker.request(snapshot())
    first = receive(broker)
    broker.request(snapshot(2))
    assert broker.apply_reply(WAITING, first) is WAITING
    second = receive(broker)
    broker.invalidate("world reset")
    assert broker.apply_reply(WAITING, second) is WAITING
    assert broker.apply_reply(WAITING, None) == BrainState(plan=(WALK,))


def test_exception_backoff_doubles_caps_and_recovers():
    now = 0
    calls = []

    def plan(request):
        calls.append(now)
        if len(calls) <= 3:
            raise RuntimeError("provider unavailable")
        return [TALK]

    broker = AsyncPlanner(plan, clock=lambda: now, backoff_s=1, max_backoff_s=2)
    broker.request(snapshot())
    for delay in (1, 2, 2):
        reply = receive(broker)
        assert reply.error == "RuntimeError"
        assert broker.apply_reply(WAITING, reply) == BrainState(plan=(WALK,))
        broker.request(snapshot())
        now += delay - 0.25
        assert broker.poll() is None
        now += 0.25
    assert broker.apply_reply(WAITING, receive(broker)).plan == (TALK,)
    assert calls == [0, 1, 3, 5]


def test_timeout_never_overlaps_or_applies_late_work():
    release, started = Event(), Event()
    now = 0
    calls = []

    def plan(request):
        calls.append(request.snapshot.seq)
        if len(calls) == 1:
            started.set()
            assert release.wait(5)
            return [WALK]
        return [TALK]

    broker = AsyncPlanner(plan, timeout_s=2, clock=lambda: now)
    try:
        broker.request(snapshot())
        assert started.wait(2)
        now = 2
        timeout = broker.poll()
        assert timeout.error == "timeout"
        assert broker.apply_reply(WAITING, timeout) == BrainState(plan=(WALK,))
        broker.request(snapshot(2))
        now = 4
        assert broker.poll() is None
        broker.request(snapshot(3))
        now = 5
        queued = broker.poll()
        assert queued.error == "timeout"
        assert not broker.apply_reply(WAITING, queued).refresh_pending
        assert calls == [1]
    finally:
        release.set()
    now = 7
    broker.request(snapshot(4))
    reply = receive(broker)
    assert reply.plan == (TALK,) and calls == [1, 4]


def test_deadline_uses_finish_time_even_if_caller_polls_late():
    now = 0

    def plan(request):
        nonlocal now
        now = 11
        return [TALK]

    broker = AsyncPlanner(plan, timeout_s=10, clock=lambda: now)
    broker.request(snapshot())
    assert receive(broker).error == "timeout"


def test_bad_provider_return_is_a_failure():
    broker = AsyncPlanner(lambda request: ["not a step"])
    broker.request(snapshot())
    reply = receive(broker)
    assert reply.error == "TypeError"
    assert broker.apply_reply(WAITING, reply).plan == (WALK,)


@pytest.mark.parametrize(
    "kwargs", [dict(timeout_s=0), dict(backoff_s=-1), dict(max_backoff_s=0.5), dict(timeout_s=float("nan"))]
)
def test_invalid_timings(kwargs):
    with pytest.raises(ValueError):
        AsyncPlanner(lambda request: [], **kwargs)


def test_arbiter_keeps_working_while_pending_and_reply_preserves_commitment():
    started, release = Event(), Event()

    def plan(request):
        started.set()
        assert release.wait(5)
        return [TALK]

    broker = AsyncPlanner(plan)
    world = snapshot()
    try:
        fallback = Arbiter.next(BrainState(), world, obs={})
        assert fallback.request_plan
        state = broker.tick(fallback, world)
        assert started.wait(2)
        assert state.refresh_pending
        safety = Arbiter.next(state, world, obs={"lava": True})
        assert safety.action == "escape_lava"
        assert broker.tick(safety, world) == state
    finally:
        release.set()
    active = replace(state, active=WALK)
    updated = broker.apply_reply(active, receive(broker))
    assert updated.active == WALK and updated.plan == (TALK,) and not updated.refresh_pending


def test_queued_request_respects_provider_error_backoff():
    now = 0
    calls = []

    def provider(request):
        calls.append(request.snapshot.seq)
        if len(calls) == 1:
            raise ValueError("offline")
        return [TALK]

    broker = AsyncPlanner(provider, clock=lambda: now)
    broker.request(snapshot())
    broker.request(snapshot(2))
    failure = receive(broker)
    assert failure.error == "ValueError"
    assert not broker.apply_reply(WAITING, failure).refresh_pending
    assert broker.poll() is None and calls == [1]
    now = 1
    assert receive(broker).plan == (TALK,)
    assert calls == [1, 2]


def test_worker_start_failure_releases_pending(monkeypatch):
    def unavailable(worker):
        raise RuntimeError("no workers")

    monkeypatch.setattr("vibqa.play.brain.planner.Thread.start", unavailable)
    broker = AsyncPlanner(lambda request: [TALK])
    broker.request(snapshot())
    reply = broker.poll()
    assert reply.error == "worker unavailable"
    assert broker.apply_reply(WAITING, reply) == BrainState(plan=(WALK,))


def test_ordinary_refresh_never_reads_frame_ring():
    calls = []

    def provider(request):
        calls.append(request)
        return [WALK]

    broker = AsyncPlanner(provider)
    world = snapshot()
    decision = Arbiter.next(BrainState(), world, obs={})
    updated = broker.tick(decision, world, frames=lambda: pytest.fail("captured first-try frames"))
    if updated.refresh_pending:
        updated = broker.apply_reply(updated, receive(broker))
    assert updated.plan == (WALK,) and calls[0].frames == () and not calls[0].failure_summary


@pytest.mark.parametrize("text_error", [False, True])
def test_visual_refresh_supersedes_pending_text_and_replaces_the_approach(text_error):
    from vibqa.play.results import ActionResult, ActionStatus, Retry

    world = snapshot()
    started, release = Event(), Event()
    requests = []

    def provider(request):
        requests.append(request)
        if len(requests) == 1:
            started.set()
            assert release.wait(5)
            if text_error:
                raise ValueError("text plan failed")
            return [WALK]
        return [replace(WALK, approach="flank_left", avoid=((1, 2, 3),))]

    broker = AsyncPlanner(provider, backoff_s=0.01)
    captured = []

    def capture():
        captured.append(True)
        return [b"before", b"current"]

    try:
        broker.request(world)
        assert started.wait(2)
        failed = ActionResult(ActionStatus.FAILED, retry=Retry.NOW)
        first = Arbiter.next(BrainState(active=WALK, refresh_pending=True), world, obs={}, result=failed)
        state = broker.tick(first, world, frames=capture)
        assert not captured
        second = Arbiter.next(state, world, obs={}, result=failed)
        state = broker.tick(second, world, frames=capture)
        assert captured == [True] and state.refresh_pending
    finally:
        release.set()
    updated = broker.apply_reply(state, receive(broker))
    assert not updated.refresh_pending and len(requests) == 2
    assert requests[-1].frames == (b"before", b"current")
    assert "walk" in requests[-1].failure_summary and "2 unsuccessful" in requests[-1].failure_summary
    step = Arbiter.next(updated, world, obs={}).state.active
    assert step.approach == "flank_left" and step.avoid == ((1, 2, 3),)


def test_visual_provider_cannot_repeat_blocked_approach():
    from vibqa.play.results import ActionResult, ActionStatus

    broker = AsyncPlanner(lambda request: [WALK])
    world = snapshot()
    stalled = ActionResult(ActionStatus.DONE, goal_met=False)
    first = Arbiter.next(BrainState(active=WALK), world, obs={}, result=stalled)
    second = Arbiter.next(first.state, world, obs={}, result=stalled)
    updated = broker.tick(second, world, frames=(b"view",))
    if updated.refresh_pending:
        updated = broker.apply_reply(updated, receive(broker))
    assert updated.plan == () and updated.active is None and not updated.refresh_pending
