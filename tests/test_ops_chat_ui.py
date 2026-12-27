"""Exercise busy chat controls in Chromium without contacting a provider."""

from pathlib import Path

import pytest

from vibqa.web import ops


def test_busy_chat_controls_and_delivery_events():
    pw = pytest.importorskip("playwright.sync_api")
    static = Path(ops.__file__).with_name("static")
    leads = [
        dict(lead_id=f"{name}-lead", title=name, harness=name, status="running", active_turn_id=idx)
        for idx, name in enumerate(("agy", "claude", "codex"), 1)
    ]
    requests = []
    errors = []

    def send(route):
        requests.append(route.request.post_data_json)
        if requests[-1]["delivery"] == "force":
            route.fulfill(status=422, json={"detail": "Task changed"})
        else:
            route.fulfill(json={})

    with pw.sync_playwright() as playwright:
        if not Path(playwright.chromium.executable_path).exists():
            pytest.skip("Install Playwright Chromium to run the chat check")
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(3500)
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.route("http://qa/", lambda r: r.fulfill(content_type="text/html", body="<main></main>"))
        page.route(
            "http://qa/**/*.js", lambda r: r.fulfill(path=static / r.request.url.removeprefix("http://qa/"))
        )
        page.route("**/api/ops/overview*", lambda r: r.fulfill(json={"leads": leads}))
        page.route("**/api/ops/tracker/search*", lambda r: r.fulfill(json={"rows": []}))
        page.route("**/api/ops/chat/*", lambda r: r.fulfill(json={"messages": []}))
        page.route("**/api/ops/chat/*/send", send)
        page.goto("http://qa/#ops")
        page.evaluate("""async () => {
            const ops = await import('/views/ops.js');
            const api = await import('/api.js');
            window.EventSource = class extends EventTarget {
                constructor() { super(); window.events = this; }
            };
            api.startSse(ops.patchOpsLiveEvent, () => {});
            ops.initOpsDrawer();
            ops.syncOpsDrawerRoute("ops");
            await ops.renderOps(document.querySelector("main"));
        }""")
        draft = page.locator("textarea.ops-input")
        draft.fill("later")
        draft.press("Enter")
        pw.expect(draft).to_have_value("")
        assert requests[-1]["delivery"] == "auto"
        draft.fill("priority")
        force = page.get_by_role("button", name="Force send")
        page.once("dialog", lambda dialog: dialog.dismiss())
        force.click()
        assert draft.input_value() == "priority" and len(requests) == 1
        page.once("dialog", lambda dialog: dialog.accept())
        force.click()
        page.get_by_text("Task changed", exact=False).wait_for()
        assert requests[-1]["expected_turn_id"] == 1 and draft.input_value() == "priority"

        for name in ("claude", "codex"):
            page.locator(f'[data-ops-do="select-lead"][data-lead="{name}-lead"]').click()
            page.locator(f'[data-ops-form="{name}-lead"]').wait_for()
            assert force.count() == 0
            draft.fill("follow")
            draft.press("Shift+Enter")
            assert draft.input_value().endswith("\n")
            draft.press("Enter")
            pw.expect(draft).to_have_value("")
            assert requests[-1]["delivery"] == "auto"
            draft.fill("separate")
            page.get_by_role("button", name="Queue for later").click()
            pw.expect(draft).to_have_value("")
            assert requests[-1]["delivery"] == "queue"

        draft.fill("draft")
        page.evaluate("""() => {
            const message = {lead_id:"codex-lead", id:12, role:"user", delivery:"delivered"};
            const data = JSON.stringify({message});
            window.events.dispatchEvent(new MessageEvent("ops_chat_delta", {data}));
        }""")
        page.get_by_text("Delivered", exact=True).wait_for()
        assert draft.input_value() == "draft" and not errors
        browser.close()
