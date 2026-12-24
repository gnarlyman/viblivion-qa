"""Check the actual AI overview across polls, without a live server or a game."""

from pathlib import Path

import pytest

from vibqa.web import ai as ai_web


def test_start_form_pins_checkpoint_and_sends_explicit_limits() -> None:
    pw = pytest.importorskip("playwright.sync_api")
    static = Path(ai_web.__file__).with_name("static")
    with pw.sync_playwright() as p:
        if not Path(p.chromium.executable_path).exists():
            pytest.skip("Install Playwright Chromium to run the AI start check")
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(2500)
        page.route("http://qa/", lambda r: r.fulfill(content_type="text/html", body="<main></main>"))
        page.route("http://qa/views/*.js",
                   lambda r: r.fulfill(path=static / "views" / r.request.url.split("/")[-1]))
        page.route("http://qa/api.js", lambda r: r.fulfill(path=static / "api.js"))
        old = dict(node_id="pilot_t00012", build_id=135, goal="field_training", location="Test inn",
                   level=3, driver="codex-cli", model="test-pilot", images=False, effort="low")
        options = dict(builds=[dict(id=135, label="Test build")], source=old,
                       shim_ready=True, max_recoveries=3,
                       goals=[dict(id="field_training", mode="save", text="Choose your own goals."),
                              dict(id="new_game", mode="new", text="Begin.")],
                       defaults=dict(driver="claude-cli", model="default", max_turns=80),
                       drivers={"codex-cli": "", "claude-cli": "", "openai-compatible": "",
                                "deepseek": "", "mock": ""})
        page.route("**/api/ai/start-options*", lambda r: r.fulfill(json=options))
        newer = old | dict(node_id="pilot_t00099")
        page.route("**/api/ai/checkpoints*", lambda r: r.fulfill(json={"nodes": [newer]}))
        sent = []

        def send(route):
            sent.append((route.request.post_data_json, route.request.headers.get("x-vibqa-action")))
            if len(sent) == 1:
                route.fulfill(status=422, json={"detail": "Checkpoint refused."})
            else:
                route.fulfill(status=202, json={"session_id": "child"})

        page.route("**/api/ai/sessions", send)
        page.route("**/api/ai/start-status/child", lambda r: r.fulfill(json={"session_id": "child"}))
        page.goto("http://qa/#ai?start=1&from=pilot_t00012")
        page.evaluate("""async () => {
            await (await import('/views/ai.js')).renderAi(document.querySelector('main'));
        }""")
        assert page.locator('[name=model]').input_value() == "test-pilot"
        assert page.locator('[name=from_node]').input_value() == old["node_id"]
        page.locator('[name=driver]').select_option("openai-compatible")
        page.locator('[name=model]').fill("vendor/other:8b")
        page.locator('[name=limit_mode]').select_option("turns")
        page.locator('[name=max_turns]').fill("16")
        page.get_by_role("button", name="Start run").click()
        page.get_by_text("Checkpoint refused.").wait_for()
        body, header = sent[0]
        assert header == "play" and body["from_node"] == old["node_id"]
        assert body["model"] == "vendor/other:8b" and body["max_turns"] == 16 and not body.get("effort")
        assert body["limit_mode"] == "turns" and "wall_minutes" not in body
        page.locator('[name=limit_mode]').select_option("wall")
        assert page.locator('[name=max_turns]').is_hidden()
        assert page.locator('[name=wall_minutes]').is_visible()
        assert page.locator('[name=active_minutes]').is_hidden()
        page.locator('[name=limit_mode]').select_option("unlimited")
        assert page.locator('[name=wall_minutes]').is_hidden()
        assert page.locator('[name=recoveries]').is_visible()
        page.locator('[name=goal]').select_option("new_game")
        page.locator('[name=start]').select_option("new")
        page.get_by_role("button", name="Start run").click()
        page.wait_for_url("http://qa/#ai?s=child")
        assert len(sent) == 2 and not sent[-1][0]["from_node"]
        assert sent[-1][0]["limit_mode"] == "unlimited"
        assert not {"wall_minutes", "active_minutes", "max_turns"} & sent[-1][0].keys()
        browser.close()


def test_start_form_offers_deepseek_models_images_and_effort() -> None:
    pw = pytest.importorskip("playwright.sync_api")
    static = Path(ai_web.__file__).with_name("static")
    with pw.sync_playwright() as p:
        if not Path(p.chromium.executable_path).exists():
            pytest.skip("Install Playwright Chromium to run the AI start check")
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(2500)
        page.route("http://qa/", lambda r: r.fulfill(content_type="text/html", body="<main></main>"))
        page.route(
            "http://qa/views/*.js",
            lambda r: r.fulfill(path=static / "views" / r.request.url.split("/")[-1]),
        )
        page.route("http://qa/api.js", lambda r: r.fulfill(path=static / "api.js"))
        missing = "The DeepSeek API key is missing. Set it in AI Sessions or in the server environment."
        no_key = {"required": True, "saved": False, "environment": False, "available": False}
        options = dict(
            builds=[dict(id=135, label="Test build")],
            source=None,
            shim_ready=True,
            max_recoveries=1,
            goals=[dict(id="new_game", mode="new", text="Begin.")],
            defaults=dict(driver="claude-cli", model="default", max_turns=80),
            drivers={"codex-cli": "", "claude-cli": "", "openai-compatible": "",
                     "deepseek": missing,
                     "mock": ""},
            key_status={
                "deepseek": no_key,
                "openai-compatible": dict(required=True, saved=False, environment=True, available=True),
            },
        )
        page.route("**/api/ai/start-options*", lambda r: r.fulfill(json=options))
        key_calls = []

        def key_api(route):
            request = route.request
            key_calls.append((request.method, request.post_data_json, request.headers.get("x-vibqa-action")))
            if request.method == "POST":
                assert request.post_data_json == {"api_key": "sk-ui-test-secret"}
                route.fulfill(json={
                    "driver": "deepseek",
                    "key_status": {"required": True, "saved": True, "environment": False, "available": True},
                    "driver_error": "",
                })
            else:
                route.fulfill(json={
                    "driver": "deepseek",
                    "key_status": no_key,
                    "driver_error": missing,
                })

        page.route("**/api/ai/keys/deepseek", key_api)
        page.goto("http://qa/#ai?start=1")
        page.evaluate("""async () => {
            await (await import('/views/ai.js')).renderAi(document.querySelector('main'));
        }""")
        assert page.locator('[name=driver] option[value=deepseek]').inner_text() == "DeepSeek API"
        page.locator('[name=driver]').select_option("deepseek")
        assert page.locator('[name=model]').input_value() == "deepseek-flash"
        ids = page.locator("#ai-models option").evaluate_all("els => els.map(e => e.value)")
        assert ids[:2] == ["deepseek-flash", "deepseek-v4-pro"]
        assert page.locator('[name=effort]').is_visible()
        assert page.locator('[name=images]').is_visible()
        assert "DeepSeek" in page.locator(".ai-driver-note").inner_text()
        assert "DEEPSEEK_API_KEY" in page.locator(".ai-driver-note").inner_text()
        page.locator('[name=effort]').select_option("none")
        assert page.locator('[name=effort]').input_value() == "none"
        page.locator('[name=model]').fill("deepseek-v4-pro")
        assert page.locator('[name=images]').is_hidden()
        page.locator('[name=model]').fill("deepseek-flash")
        assert page.locator('[name=images]').is_visible()
        assert page.locator(".ai-key-box").is_visible()
        assert page.locator(".ai-key-status").inner_text() == "Not set"
        assert page.locator(".ai-launch-warning").inner_text() == options["drivers"]["deepseek"]
        page.locator("[name=api_key]").fill("sk-ui-test-secret")
        page.locator(".ai-key-save").click()
        page.get_by_text("API key saved on the server.").wait_for()
        assert page.locator("[name=api_key]").input_value() == ""
        assert page.locator(".ai-key-status").inner_text() == "Saved on server"
        assert "DeepSeek API key is missing" not in page.locator(".ai-launch-warning").inner_text()
        assert "sk-ui-test-secret" not in page.content()
        page.locator(".ai-key-clear").click()
        page.get_by_text("Saved key cleared.").wait_for()
        assert page.locator(".ai-key-status").inner_text() == "Not set"
        assert "DeepSeek API key is missing" in page.locator(".ai-launch-warning").inner_text()
        assert key_calls == [
            ("POST", {"api_key": "sk-ui-test-secret"}, "play"),
            ("DELETE", None, "play"),
        ]
        page.locator('[name=driver]').select_option("codex-cli")
        assert page.locator('[name=effort]').input_value() == ""
        assert page.locator('[name=effort] option[value=none]').is_disabled()
        assert page.locator(".ai-key-box").is_hidden()
        browser.close()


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
        page.route("http://qa/views/*.js", lambda r: r.fulfill(path=static / r.request.url[10:]))
        page.route("http://qa/api.js", lambda r: r.fulfill(path=static / "api.js"))
        page.route(
            "**/frames/*",
            lambda r: r.fulfill(
                content_type="image/svg+xml", body='<svg xmlns="http://www.w3.org/2000/svg" width="4"/>'
            ),
        )
        page.goto("http://qa/#ai?all=1")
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
        page.wait_for_selector('[data-sid="a"] img[src="/a/frames/1.png?w=640"]')
        assert page.locator('[data-sid="b"] .is-empty:not(.hidden)').count() == 1
        # Most recently updated first in the API. Both cards should keep their original positions.
        assert poll(card("b", 1), card("a", 2)) == ["a", "b"]
        assert page.locator(".ai-card img:not(.hidden)").count() == 2
        assert page.locator(".ai-card .ai-chip:not(.hidden)").all_inner_texts() == ["Playing", "Playing"]
        for sid, frame in (("a", 2), ("b", 1)):
            tile = page.locator(f'[data-sid="{sid}"]')
            assert tile.get_attribute("href") == f"#ai?s={sid}"
            tile.locator(f'img[src="/{sid}/frames/{frame}.png?w=640"]').wait_for()
        assert poll(card("c", 1), card("b", 2)) == ["b", "c"]
        assert poll() == []
        assert poll(card("c", 2)) == ["c"]
        assert page.locator(".ai-grid .empty-state").count() == 0
        browser.close()


def test_vitals_update_between_turns_in_both_views() -> None:
    pw = pytest.importorskip("playwright.sync_api")
    static = Path(ai_web.__file__).with_name("static")
    with pw.sync_playwright() as p:
        if not Path(p.chromium.executable_path).exists():
            pytest.skip("Install Playwright Chromium to run the AI vitals check")
        browser = p.chromium.launch()
        page = browser.new_page()
        page.route("http://qa/", lambda r: r.fulfill(content_type="text/html", body="<main></main>"))
        page.route("http://qa/views/*.js", lambda r: r.fulfill(path=static / r.request.url[10:]))
        page.route("http://qa/api.js", lambda r: r.fulfill(path=static / "api.js"))
        for route in ("ai?all=1", "ai?s=a"):
            page.goto("http://qa/#" + route)
            page.evaluate("""async () => {
                window.setTimeout = fn => { window.tick = fn; };
                window.EventSource = class {
                    constructor(url) { window.stream = this; this.url = url; }
                    close() { this.closed = true; }
                };
                const vitals = {hp: 50, max_hp: 200, mp: 0, max_mp: 80, fatigue: 60, revision: 1};
                const session = {session_id: 'a', active: true, state: 'playing', turn: 2, vitals};
                window.fetch = async () => Response.json({active:[session], recent:[], session, events:[]});
                await (await import('/views/ai.js')).renderAi(document.querySelector('main'));
            }""")
            meters = page.locator(".ai-vitals strong")
            assert meters.all_text_contents() == ["50", "0", "60"]
            assert page.evaluate("stream.url") == "/api/ai/vitals?sid=a"
            page.evaluate("""() => stream.onmessage({data: JSON.stringify({a: {
                hp: 0, max_hp: 200, mp: 20, max_mp: 80, fatigue: 90, max_fatigue: 120, revision: 2
            }})})""")
            assert meters.all_text_contents() == ["0", "20", "90"]
            page.evaluate("tick()")  # A late metadata response still carries the old numbers.
            assert meters.all_text_contents() == ["0", "20", "90"]
            page.evaluate("document.querySelector('main').replaceWith(document.createElement('main'))")
            assert page.evaluate("stream.closed")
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
        page.route("http://qa/views/*.js", lambda r: r.fulfill(path=static / r.request.url[10:]))
        page.route("http://qa/api.js", lambda r: r.fulfill(path=static / "api.js"))
        page.goto("http://qa/#ai?all=1")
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
        # The tile says what happens. Driver, model and level are one click away.
        assert page.locator(".ai-card .ai-location").inner_text() == "a, Skingrad"
        assert "Cost" not in page.locator(".ai-card").inner_text()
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
        assert page.locator(".aiw-facts .ai-location").inner_text() == "Chorrol"
        assert page.locator(".aiw-panel").is_hidden()
        page.get_by_role("button", name="Run", exact=True).click()
        stats = page.locator(".ai-stats").inner_text()
        assert "Level" in stats and "3" in stats and "$1.50" not in stats
        assert "codex-cli" in stats
        page.get_by_role("button", name="Guide", exact=True).click()
        assert "AI requested" in page.locator(".ai-guidance").inner_text()
        browser.close()
