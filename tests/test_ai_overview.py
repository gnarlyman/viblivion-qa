"""Check the actual AI overview across polls, without a live server or a game."""

from pathlib import Path

import pytest

from vibqa.web import ai as ai_web


def test_preview_identity_and_first_frame() -> None:
    pw = pytest.importorskip("playwright.sync_api")
    static = Path(ai_web.__file__).with_name("static")
    with pw.sync_playwright() as p:
        if not Path(p.chromium.executable_path).exists():
            pytest.skip("Install Playwright Chromium to run the AI overview check")
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(3000)
        page.route("http://qa/", lambda r: r.fulfill(content_type="text/html", body="<main></main>"))
        page.route("http://qa/views/ai.js", lambda r: r.fulfill(path=static / "views/ai.js"))
        page.route("http://qa/api.js", lambda r: r.fulfill(path=static / "api.js"))
        page.route(
            "**/frames/*",
            lambda r: r.fulfill(
                content_type="image/svg+xml", body='<svg xmlns="http://www.w3.org/2000/svg" width="4"/>'
            ),
        )
        page.goto("http://qa/#ai")
        page.evaluate("""async () => {
            // Drive the normal list poll once per fixture, without relying on wall-clock timing.
            window.setTimeout = fn => { window.tick = fn; };
            window.fetch = async () => Response.json({active: window.cards, recent: []});
            window.render = (await import('/views/ai.js')).renderAi;
        }""")

        def card(sid: str, frame: int | None = None) -> dict:
            return {
                "session_id": sid,
                "active": True,
                "state": "playing" if frame else "waiting_slot",
                "frame": f"/{sid}/frames/{frame}.png" if frame else None,
            }

        def poll(*cards: dict) -> list[str]:
            page.evaluate("""cards => {
                window.cards = cards;
                return window.tick ? window.tick() : window.render(document.querySelector('main'));
            }""", list(cards))
            return page.locator(".ai-card").evaluate_all("els => els.map(el => el.dataset.sid)")

        assert poll(card("a", 1), card("b")) == ["a", "b"]
        page.wait_for_selector('[data-sid="a"] img[src="/a/frames/1.png?w=320"]')
        assert page.locator('[data-sid="b"] .is-empty:not(.hidden)').count() == 1
        # Most recently updated first in the API. Both cards should keep their original positions.
        assert poll(card("b", 1), card("a", 2)) == ["a", "b"]
        assert page.locator(".ai-card img:not(.hidden)").count() == 2
        assert page.locator(".ai-card .live-chip:not(.hidden)").count() == 2
        for sid, frame in (("a", 2), ("b", 1)):
            tile = page.locator(f'[data-sid="{sid}"]')
            assert tile.get_attribute("href") == f"#ai?s={sid}"
            tile.locator(f'img[src="/{sid}/frames/{frame}.png?w=320"]').wait_for()
        assert poll(card("c", 1), card("b", 2)) == ["b", "c"]
        assert poll() == []
        assert poll(card("c", 2)) == ["c"]
        assert page.locator(".ai-grid .empty-state").count() == 0
        browser.close()


def test_driver_level_and_location_display() -> None:
    pw = pytest.importorskip("playwright.sync_api")
    static = Path(ai_web.__file__).with_name("static")
    with pw.sync_playwright() as p:
        if not Path(p.chromium.executable_path).exists():
            pytest.skip("Install Playwright Chromium to run the AI overview check")
        browser = p.chromium.launch()
        page = browser.new_page()
        page.route("http://qa/", lambda r: r.fulfill(content_type="text/html", body="<main></main>"))
        page.route("http://qa/views/ai.js", lambda r: r.fulfill(path=static / "views/ai.js"))
        page.route("http://qa/api.js", lambda r: r.fulfill(path=static / "api.js"))
        page.goto("http://qa/#ai")
        page.evaluate("""async () => {
            window.setTimeout = () => {};
            window.fetch = async () => Response.json({
                active: [{session_id: "a", driver: "codex-cli", cost_usd: null,
                          level: 2, location: "Skingrad"}],
                recent: [{session_id: "b", driver: "openai-compatible", cost_usd: 0,
                          level: 4, location: "Near Chorrol"}]
            });
            await (await import('/views/ai.js')).renderAi(document.querySelector('main'));
        }""")
        assert "codex-cli" in page.locator(".ai-card").inner_text()
        assert "Cost" not in page.locator(".ai-card").inner_text()
        assert "Level 2" in page.locator(".ai-card").inner_text()
        assert page.locator(".ai-card .ai-location").inner_text() == "Skingrad"
        assert "openai-compatible" in page.locator(".ai-recent").inner_text()
        assert "$0.00" not in page.locator(".ai-recent").inner_text()
        assert page.locator(".ai-recent-place").inner_text() == "Near Chorrol"
        assert "4" in page.locator(".ai-recent tbody td").all_inner_texts()
        page.evaluate("""async () => {
            location.hash = '#ai?s=a';
            window.fetch = async () => Response.json({
                session: {session_id: 'a', driver: 'codex-cli', cost_usd: 1.5, active: false,
                          level: 3, location: "Chorrol"},
                guidance: {turn: 1, hint: {page: 1, total: 1, reason: 'requested', instruction: 'Go'}},
                events: []
            });
            await (await import('/views/ai.js')).renderAi(document.querySelector('main'));
        }""")
        stats = page.locator(".ai-stats").inner_text()
        assert "Level" in stats and "3" in stats and "$1.50" not in stats
        assert page.locator(".ai-location-now strong").inner_text() == "Chorrol"
        assert "codex-cli" in page.locator(".ai-stats").inner_text()
        assert "AI requested" in page.locator(".ai-guidance").inner_text()
        browser.close()
