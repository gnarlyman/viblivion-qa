"""The decision statistics in the AI session pages, in a real browser: the strip on a card, the line beside
the picture and the panel "Decisions". Any value may be missing ("decision-stats/1", docs/issues/H-531)."""

# ruff: noqa: F811 - pytest finds the shared fixtures by the names of the arguments

from __future__ import annotations

import copy
import re
from typing import Any

import pytest
from test_ai_viewer import SESSION, _bodies, _open, browser, page  # noqa: F401 - fixtures

HEALTH = {
    "health": "ok", "active_layer": "decision", "active_mind": "gemini-decision-2",
    "intent": "Guarded on Wolf", "goal": "own_life", "plan_open": 2, "plan_total": 5,
    "planner_inflight": True, "duty_cycle_60s_pct": 88.2, "gap_60s_pct": 11.8,
    "step_cadence_ms": 416.667, "last_dec_ms": 1234.0, "think_60s_pct": 4.25, "carry_drops_60s": 1,
}  # fmt: skip
LOOP = {
    "steps": 140, "controlled_frames": 3175, "gap_frames": 425, "settle_frames": 90, "total_frames": 3600,
    "duty_cycle_pct": 88.2, "gap_pct": 11.8, "cadence_p50_ms": 416.7, "cadence_p95_ms": 1633.3,
    "step_overhead_p50_ms": 42.5, "step_overhead_p95_ms": 180.0, "obs_build_p50_ms": 1.23,
    "obs_build_p95_ms": 3.3, "shot_p50_ms": 62, "shot_p95_ms": 115, "log_io_p50_ms": 0.4,
    "log_io_p95_ms": 12, "carry_steps": 60, "carry_drops": 1, "carry_continuity_pct": 98.3,
    "think_frames": 150, "stand_by_s": 2.5, "think_pause_pct": 4.2,
}  # fmt: skip
LAYERS = {
    "planner": {
        "model": "gpt-6.3-astra", "calls": 2, "errors": 0, "timeouts": 1, "invalidations": 1,
        "latency_p50_ms": 9730.0, "latency_p95_ms": 12100.0, "queue_wait_p50_ms": 15.0,
        "tokens_in": 21000, "tokens_out": 900, "cost_usd": 0.21,
        "triggers": {"a step failed: <b>travel</b>": 2},
    },
    "arbiter_situation": {
        "total": 20, "plan_hits": 6, "llm_calls": 11, "arbiter_preempts": 3, "plan_hit_rate_pct": 30.0,
        "llm_wait_p50_ms": 268.0, "llm_wait_p95_ms": 419.0, "sure_p50": 0.506, "tokens_in": 27210,
        "cost_usd": 0.0027, "overtaken": 1,
    },
    "overrides": {"reflex_slices": 4, "onward_steps": 7, "skill_steps": 15,
                  "vision_replans": 0, "fallbacks": 0},
}  # fmt: skip


def _decision(turn: int, **more: Any) -> dict[str, Any]:
    return {
        "turn": turn, "at": f"2026-12-31T18:30:{turn % 60:02d}+00:00", "t_ms": turn * 1000,
        "why": f"Reason {turn}", "layer": "decision", "model": "gemini-decision-2",
        "latency_ms": 215.0, "gap_frames": 2, "carry_dropped": False, "sure": 0.449,
        "action": {"type": "heal"}, "action_label": f"Label {turn}", "outcome": "restored",
        "frames_run": 40, **more,
    }  # fmt: skip


def _stats(**more: Any) -> dict[str, Any]:
    whole = {**LOOP, "steps": 9000, "duty_cycle_pct": 41.0}
    return {
        "schema": "decision-stats/1", "updated_at": "2026-12-31T18:30:32+00:00", "decision_mode": "rt-play",
        "live": {**HEALTH, "planner_model": "gpt-6.3-astra", "errand": "Reach the tower", "plan_epoch": 3,
                 "planner_wait_ms": 3200, "planner_trigger": "a step failed", "last_sure": 0.449},
        "window_60s": {"span_s": 60, "loop": LOOP, "layers": LAYERS},
        "session": {"span_s": 3932.6, "loop": whole, "layers": LAYERS},
        "recent_decisions": [_decision(n) for n in range(1, 36)], **more,
    }  # fmt: skip


def _clean(text: str) -> None:
    assert not re.search(r"NaN|undefined|null|\[object|Infinity", text), text


def _panel(page: Any, stats: Any, session: dict[str, Any] | None = None) -> Any:
    _open(page, "/#ai?s=a", _bodies(session, decision_stats=stats))
    page.locator('.aiw-more [data-panel="Decisions"]').click()
    return page.locator(".aiw-panel-body")


def _cards(page: Any, *health: Any) -> None:
    active = [{**SESSION, "session_id": f"s{i}", "decision_health": h} for i, h in enumerate(health)]
    _open(page, "/#ai?all=1", {"/api/ai/sessions?": {"active": active, "recent": []}})


def test_a_card_has_two_lines_whatever_is_in_them(page) -> None:
    long = {**HEALTH, "health": "stalled", "intent": "Many words. " * 40, "active_layer": "onward"}
    _cards(page, HEALTH, long, dict.fromkeys(HEALTH))
    strips = page.locator(".ai-health")
    assert strips.nth(0).inner_text().split("\n")[-1] == "Guarded on Wolf"
    signs = strips.nth(0).locator(".aid-signs").inner_text()
    assert re.sub(r"\s+", " ", signs).strip() == "DECISION Duty 88% Step 417 ms Choice 1.2 s Think 4.3%"
    assert strips.nth(1).locator(".aid-badge").inner_text() == "SKILL"
    assert strips.nth(1).locator(".aid-intent").get_attribute("title") == long["intent"]
    tones = [strips.nth(i).locator(".aid-dot").get_attribute("class") for i in range(3)]
    assert tones == ["aid-dot is-ok", "aid-dot is-bad", "aid-dot is-dim"]
    assert {strips.nth(i).bounding_box()["height"] for i in range(3)} == {40}
    _clean(strips.nth(2).evaluate("el => el.outerHTML"))


def test_a_card_without_statistics_has_no_strip(page) -> None:
    _cards(page, None)
    assert page.locator(".ai-health").is_hidden()


def test_the_line_beside_the_picture_is_only_there_for_a_live_session(page) -> None:
    pill = page.locator(".aiw-facts .aid-signs")
    _open(page, "/#ai?s=a", _bodies({"decision_health": HEALTH}))
    assert "Duty 88%" in pill.inner_text()
    _open(page, "/#ai?s=a", _bodies(decision_stats=_stats()))  # an older card: the same from the long form
    assert "Step 417 ms" in pill.inner_text()
    assert "Think 4.2%" in pill.inner_text()
    assert pill.evaluate("""el => { const box = el.getBoundingClientRect();
        return [...el.children].every(c => { const r = c.getBoundingClientRect();
            return r.bottom <= box.bottom + 1 && r.right <= box.right + 1; }); }""")  # nothing is cut off
    for session, stats in (({}, None), ({"active": False, "state": "finished"}, _stats())):
        _open(page, "/#ai?s=a", _bodies(session, decision_stats=stats))
        assert pill.count() == 0


def test_the_panel_shows_the_loop_the_layers_and_the_newest_decisions(page) -> None:
    body = _panel(page, _stats())
    assert page.locator(".aiw-panel h2").inner_text() == "Decision & Loop Telemetry"
    text = body.inner_text()
    for words in ("Duty cycle", "Carry", "Think pause", "2 of 5 steps left", "9.7 s / 12.1 s", "27,210"):
        assert words in text
    assert "<b>travel</b>" in text  # from a log: shown, not run as HTML
    rows = body.locator(".aid-log li")
    assert rows.count() == 30
    assert rows.first.locator("b").inner_text() == "Label 35"
    assert "45% sure" in rows.first.inner_text()
    assert "Healed" in rows.first.inner_text()
    hints = body.locator(".aid-meter, .aid-lines > div, .aid-times tbody tr")
    assert all(hints.nth(i).get_attribute("title") for i in range(hints.count()))


def test_the_chosen_time_stays_and_nothing_is_drawn_twice(page) -> None:
    body = _panel(page, _stats())
    duty = body.locator(".aid-meter b").first
    assert duty.inner_text() == "88%"
    body.get_by_role("button", name="Full Session").click()
    assert duty.inner_text() == "41%"
    assert page.evaluate("document.activeElement.dataset.span") == "session"
    page.evaluate("""() => {
        window.changes = 0;
        new MutationObserver(list => { window.changes += list.length; })
            .observe(document.querySelector('.aiw-panel-body'), {childList: true, subtree: true});
    }""")
    page.evaluate("async () => { await window.tick(); }")
    assert page.evaluate("window.changes") == 0
    stats = _stats()
    stats["session"]["loop"] = {**LOOP, "duty_cycle_pct": 42.0}
    page.evaluate("async b => { window.bodies = b; await window.tick(); }", _bodies(decision_stats=stats))
    assert duty.inner_text() == "42%"
    assert page.evaluate("window.changes") == 1  # only the part with the loop


def test_a_decision_tells_what_went_wrong_and_says_nothing_twice(page) -> None:
    late = _decision(8, layer="arbiter", gap_frames=27, carry_dropped=True, outcome="stuck")
    why = "Retreat from Wolf"
    twice = _decision(7, why=why, action_label=f"{why} (costs 8)", action={"type": "retreat"})
    bare = {"turn": 6, "action": "heal"}
    rows = _panel(page, _stats(recent_decisions=[bare, twice, late])).locator(".aid-log li")
    first = rows.nth(0).inner_text()
    for words in ("ARBITER", "27 gap frames", "Keys dropped", "Got stuck"):
        assert words in first
    assert rows.nth(1).locator("b").inner_text() == "Retreat"
    assert rows.nth(2).locator("b").inner_text() == "Heal"
    _clean(rows.nth(2).evaluate("el => el.outerHTML"))


def _holes(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _holes(v) for k, v in value.items()}
    return [_holes(v) for v in value] if isinstance(value, list) else None


@pytest.mark.parametrize("stats", [
    None, {}, dict.fromkeys(_stats()),
    _holes(copy.deepcopy(_stats())), _stats(recent_decisions=[None, {}, 3]),
    _stats(live={}, window_60s={"loop": {"steps": 3}, "layers": {"planner": {"calls": 1}}}),
])  # fmt: skip
@pytest.mark.parametrize("active", [True, False])
def test_missing_values_are_never_shown_as_code(page, stats, active) -> None:
    body = _panel(page, stats, {"active": active, "state": "playing" if active else "finished"})
    assert body.inner_text().strip()
    _clean(body.evaluate("el => el.outerHTML"))
    if stats:
        body.get_by_role("button", name="Full Session").click()
        _clean(body.evaluate("el => el.outerHTML"))
