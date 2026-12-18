"""Exercise Compare's selection and live updates without starting a game."""

from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from vibqa.web import app


def test_compare_follows_new_results_for_the_selected_scenario() -> None:
    pw = pytest.importorskip("playwright.sync_api")
    static = Path(app.__file__).with_name("static")

    def pair(name, candidate):
        return {
            "scenario_name": name,
            "retail_run_id": 1,
            "viblivion_run_id": candidate,
            "compared_at": f"2026-12-10T12:00:0{candidate}Z",
            "headline_pct": 90,
        }

    rows = [pair("door", 3), pair("door", 2)]
    errors = []
    with pw.sync_playwright() as p:
        if not Path(p.chromium.executable_path).exists():
            pytest.skip("Install Playwright Chromium to run the Compare check")
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(4000)
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.route("http://qa/", lambda r: r.fulfill(content_type="text/html", body="<main></main>"))
        page.route("**/views/compare.js", lambda r: r.fulfill(path=static / "views" / "compare.js"))
        page.route("**/api.js", lambda r: r.fulfill(path=static / "api.js"))
        page.route("**/api/runs?*", lambda r: r.fulfill(json={"runs": []}))
        page.route("**/api/builds?*", lambda r: r.fulfill(json={"builds": []}))
        page.route(
            "**/api/comparisons?*",
            lambda r: r.fulfill(
                json={
                    "history_version": str(len(rows)),
                    "comparisons": rows,
                    "scenarios": [{"name": "door"}, {"name": "sky"}],
                }
            ),
        )

        def report(route):
            candidate = int(parse_qs(urlsplit(route.request.url).query)["candidate_run_id"][0])
            route.fulfill(json={"shots": [], "scorecard": {"headline_pct": 80 + candidate}})

        page.route("**/api/compare?*", report)
        page.goto("http://qa/#compare?scenario=door")
        page.add_style_tag(path=static / "styles.css")
        page.evaluate("""async () => {
            window.compare = await import('/views/compare.js');
            await compare.renderCompare(document.querySelector('main'));
        }""")
        current = page.locator("#cmp-header-host .cmp-pair")
        pw.expect(current).to_contain_text("Latest")
        pw.expect(current).to_contain_text("#3")
        page.locator("#cmp-workspace").evaluate("el => el.style.width = '450px'")
        assert current.evaluate("el => el.scrollWidth <= el.clientWidth && el.offsetHeight < 42")
        assert page.locator("#cmp-recompute-btn").is_hidden()
        page.locator("#cmp-actions-toggle").click()
        assert page.locator("#cmp-recompute-btn").is_visible()
        page.locator("#cmp-history-toggle").click()
        assert page.locator("#cmp-recompute-btn").is_hidden()
        assert page.locator(".cmp-history-row").count() == 2
        page.locator('[data-pair="1_2"]').click()
        pw.expect(current).to_contain_text("Earlier")
        page.locator('[data-sc-name="door"]').click()
        pw.expect(current).to_contain_text("#3")
        page.locator("#cmp-history-toggle").click()
        page.locator('[data-pair="1_2"]').click()
        pw.expect(current).to_contain_text("#2")

        rows.insert(0, pair("sky", 4))
        page.evaluate("compare.patchCompareLive('compare_finished')")
        page.locator('[data-sc-name="sky"] .cmp-sc-pct').wait_for()
        pw.expect(current).to_contain_text("#2")
        rows.insert(0, pair("door", 5))
        page.evaluate("compare.patchCompareLive('compare_finished')")
        pw.expect(current).to_contain_text("#5")
        pw.expect(current).to_contain_text("Latest")
        pw.expect(page.locator(".cmp-headline-num")).to_contain_text("85")
        assert page.url.endswith("#compare?scenario=door")
        assert errors == []
        browser.close()
