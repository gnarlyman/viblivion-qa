"""Exercise the Tracker tab against the actual search routes with fixture data."""

from pathlib import Path
from urllib.parse import urlsplit

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from vibqa.config import AppConfig
from vibqa.db import Database
from vibqa.web import ops


@pytest.fixture
def tracker(tmp_path, monkeypatch):
    cfg = AppConfig(
        repo_root=tmp_path,
        artifacts_root=tmp_path / "var",
        game_dir=tmp_path,
        retail_exe=tmp_path / "Oblivion.exe",
        standins_dir=tmp_path,
        viblivion_repo=tmp_path,
    )
    db = Database(cfg.db_path)
    db.init_schema()
    monkeypatch.setattr(ops, "resolve_main_qa_repo", lambda cfg: tmp_path)
    docs = tmp_path / "docs"
    issue = docs / "issues" / "AI-1"
    issue.mkdir(parents=True)
    (issue / "README.md").write_text("# Camera drift", encoding="utf8")
    rows = [f"| **[G-{i}](issues/G-{i}/README.md)** | Game | Open | Crash | - |" for i in range(1, 51)]
    rows.extend(
        [
            "| **[AI-1](issues/AI-1/README.md)** <br>(was H-190) | Play | Open | Jump | - |",
            "| ~~**[AI-17](issues/AI-17/README.md)**~~ <br>(was H-206) | Play | Fixed | Jump | - |",
            "| **AI-282** | Play | Open | Driver | - |",
            "| **[H-12](issues/H-12/README.md)** | QA | Open | Compare | - |",
            "| **[S-2](issues/S-2/README.md)** | Static | Open | Helmet | - |",
            "| **[I-06](issues/I-06/README.md)** | Input | Open | Controls | - |",
            "| ~~**[R-04](issues/R-04/README.md)**~~ | Game | Fixed | Physics | - |",
            "| ~~**[GH-#8](issues/GH-08/README.md)**~~ | Game | Merged | Menu | - |",
        ]
    )
    (docs / "ISSUE_TRACKER.md").write_text("\n".join(rows), encoding="utf8")
    app = FastAPI()
    ops.register_ops_routes(app, cfg, db)
    with TestClient(app) as client:
        yield client


def test_tracker_includes_legacy_ids_and_paginates_after_filtering(tracker):
    def search(**params):
        return tracker.get("/api/ops/tracker/search", params=params).json()

    first = search()
    assert first["count"] == 35 and first["total"] == 58
    assert {r["prefix"] for r in first["rows"]} == {"G", "AI", "H", "S", "I", "R", "GH"}
    all_rows = first["rows"] + search(offset=35)["rows"]
    assert len({r["id"] for r in all_rows}) == 58
    assert search(prefix="g", offset=35)["count"] == 15
    assert search(prefix="AI", open_only=True)["total"] == 2
    assert search(prefix="AI", resolved_only=True)["rows"][0]["id"] == "AI-17"
    for q in ("ai-1", "camera drift", "H-190"):
        assert search(q=q)["rows"][0]["id"] == "AI-1"
    assert search(q="GH-#8")["rows"][0]["id"] == "GH-08"
    assert tracker.get("/api/ops/tracker/AI-282").json()["row"]["summary"] == "Driver"


def test_tracker_filters_with_focus_and_live_updates(tracker):
    pw = pytest.importorskip("playwright.sync_api")
    static = Path(ops.__file__).with_name("static")

    def serve_tracker(route):
        url = urlsplit(route.request.url)
        response = tracker.get(url.path + "?" + url.query)
        route.fulfill(status=response.status_code, json=response.json())

    with pw.sync_playwright() as playwright:
        if not Path(playwright.chromium.executable_path).exists():
            pytest.skip("Install Playwright Chromium to run the tracker check")
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(4000)
        page.route("http://qa/", lambda r: r.fulfill(content_type="text/html", body="<main></main>"))
        page.route(
            "http://qa/**/*.js", lambda r: r.fulfill(path=static / r.request.url.removeprefix("http://qa/"))
        )
        page.route("**/api/ops/overview*", lambda r: r.fulfill(json={"leads": []}))
        page.route("**/api/ops/tracker/**", serve_tracker)
        page.route("**/api/ops/chat/*", lambda r: r.fulfill(json={"messages": []}))
        page.goto("http://qa/#ops")
        page.evaluate("""async () => {
            window.ops = await import('/views/ops.js');
            ops.initOpsDrawer();
            ops.syncOpsDrawerRoute("ops");
            await ops.renderOps(document.querySelector('main'));
        }""")
        page.get_by_role("button", name="Tracker", exact=True).click()
        rows = page.locator("[data-issue]")
        pw.expect(rows).to_have_count(35)
        page.get_by_role("button", name="Next", exact=True).click()
        pw.expect(rows).to_have_count(23)
        prefix = page.get_by_label("Issue prefix")
        prefix.select_option("AI")
        pw.expect(rows).to_have_count(3)
        status = page.get_by_label("Issue status")
        status.select_option("open")
        pw.expect(rows).to_have_count(2)
        q = page.get_by_label("Search issues")
        q.fill("camera")
        q.press("Enter")
        pw.expect(rows).to_have_count(1)
        page.evaluate("ops.patchOpsLiveEvent('ops_work_order_updated', {})")
        pw.expect(q).to_be_focused()
        rows.click()
        pw.expect(page.locator(".ops-issue-md")).to_contain_text("Camera drift")
        page.get_by_role("button", name="Back to list").click()
        pw.expect(q).to_have_value("camera")
        q.fill("missing")
        pw.expect(page.get_by_text("No issues match these filters.")).to_be_visible()
        q.fill("")
        status.select_option("resolved")
        pw.expect(rows).to_have_attribute("data-issue", "AI-17")
        browser.close()
