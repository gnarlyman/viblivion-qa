"""Display unavailable prices without conflating them with a priced zero."""

import pytest

from vibqa.play.viewer import render_timeline


@pytest.mark.parametrize(
    ("driver", "cost", "expected"),
    [("codex-cli", None, "Unknown"), ("openai-compatible", 0.0, "$0.0000")],
)
def test_timeline_cost_and_driver(tmp_path, driver, cost, expected):
    path = render_timeline(tmp_path, {"driver": driver, "cost_usd": cost}, [])
    content = path.read_text(encoding="utf-8")
    assert f"<b>Driver:</b> {driver}" in content
    assert f"<b>Cost:</b> {expected}" in content
