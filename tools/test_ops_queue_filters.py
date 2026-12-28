"""Queue controls in the Ops pane with isolated work orders and no provider processes."""

from pathlib import Path

import pytest

from vibqa.web import ops


def test_queue_filters():
    pw = pytest.importorskip("playwright.sync_api")
    static = Path(ops.__file__).with_name("static")
    orders = [
        dict(id=i, status=status, title=status.title(), queue="queue:" + queue)
        for i, (status, queue) in enumerate(
            [
                ("open", "engineering"),
                ("claimed", "scenarios-and-gates"),
                ("done", "engineering"),
                ("blocked", "qa-and-play-engineering"),
                ("cancelled", "engineering"),
            ],
            start=1,
        )
    ]
    overview = {
        "work_orders": orders,
        "incidents": [dict(id=1, source="watchdog", kind="test", summary="Visible incident")],
        "leads": [dict(lead_id="agy-lead", title="Test", harness="agy", status="idle")],
    }
    with pw.sync_playwright() as playwright:
        if not Path(playwright.chromium.executable_path).exists():
            pytest.skip("Install Playwright Chromium to run the queue check")
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(4000)
        page.route("http://qa/", lambda r: r.fulfill(content_type="text/html", body="<main></main>"))
        page.route(
            "http://qa/**/*.js", lambda r: r.fulfill(path=static / r.request.url.removeprefix("http://qa/"))
        )
        page.route("**/api/ops/overview*", lambda r: r.fulfill(json=overview))
        page.route("**/api/ops/tracker/search*", lambda r: r.fulfill(json={"rows": []}))
        page.route("**/api/ops/chat/*", lambda r: r.fulfill(json={"messages": []}))
        page.goto("http://qa/#ops")
        page.evaluate("""async () => {
            window.ops = await import('/views/ops.js');
            ops.initOpsDrawer();
            ops.syncOpsDrawerRoute("ops");
            await ops.renderOps(document.querySelector('main'));
        }""")
        status = page.get_by_label("Work order status")
        queue = page.get_by_label("Work order queue")
        titles = page.locator(".ops-right-body .ops-item-title")
        assert status.input_value() == "hide-done"
        assert titles.all_text_contents() == ["Open", "Claimed", "Blocked", "Cancelled"]
        assert page.locator("[data-order-count]").inner_text() == "4 of 5"
        status.select_option("")
        assert titles.count() == 5
        queue.select_option("queue:engineering")
        assert titles.all_text_contents() == ["Open", "Done", "Cancelled"]
        status.select_option("done")
        assert titles.all_text_contents() == ["Done"]
        page.get_by_role("button", name="PR Stacks").click()
        page.get_by_role("button", name="Queues", exact=True).click()
        assert status.input_value() == "done"
        assert queue.input_value() == "queue:engineering"
        status.select_option("hide-done")
        queue.focus()
        orders[0]["status"] = "done"
        page.evaluate("ops.patchOpsLiveEvent('ops_work_order_updated', {})")
        pw.expect(titles).to_have_text(["Cancelled"])
        pw.expect(queue).to_be_focused()
        status.select_option("blocked")
        assert titles.count() == 0
        assert page.get_by_text("No work orders match these filters.").is_visible()
        assert page.get_by_text("Visible incident").is_visible()
        queue.select_option("queue:qa-and-play-engineering")
        assert titles.all_text_contents() == ["Blocked"]
        browser.close()
