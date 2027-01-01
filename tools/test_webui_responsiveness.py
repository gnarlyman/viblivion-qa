"""Browser regressions for the WebUI under concurrent chat, navigation and video updates."""

from pathlib import Path

import pytest

from vibqa.web import ops

STATIC = Path(ops.__file__).with_name("static")
LEAD = {"lead_id": "agy-lead", "title": "@agy", "harness": "agy", "status": "running", "active_turn_id": 9}
CHAT = "/api/ops/chat/agy-lead"
FULL = "<literal>" + "x" * 50_000


@pytest.fixture(scope="module")
def browser():
    pw = pytest.importorskip("playwright.sync_api")
    with pw.sync_playwright() as playwright:
        if not Path(playwright.chromium.executable_path).exists():
            pytest.skip("Install Playwright Chromium to run the responsiveness checks")
        chromium = playwright.chromium.launch()
        yield chromium
        chromium.close()


@pytest.fixture
def page(browser):
    tab = browser.new_page(viewport={"width": 1440, "height": 900})
    tab.set_default_timeout(5000)
    errors = []
    tab.on("pageerror", lambda exc: errors.append(str(exc)))
    html = (STATIC / "index.html").read_text(encoding="utf8").split("<script")[0]
    tab.route("http://qa/", lambda r: r.fulfill(content_type="text/html", body=html))
    tab.route(
        "http://qa/static/**",
        lambda r: r.fulfill(path=STATIC / r.request.url.removeprefix("http://qa/static/")),
    )
    tab.route("**/api/**", lambda r: r.fulfill(json={}))
    tab.route("**/api/ops/overview*", lambda r: r.fulfill(json={"leads": [LEAD]}))
    tab.goto("http://qa/#ops")
    yield tab
    tab.close()
    assert not errors


def _open_chat(page):
    messages = [
        dict(id=i, lead_id="agy-lead", role="assistant", status="done", content=f"Reply {i}", updated_at="01")
        for i in range(1, 81)
    ]
    messages[-2].update(thoughts=FULL[:1600], thoughts_truncated=True, thoughts_len=len(FULL))
    messages[-1].update(status="streaming", thoughts="initial", tool_calls=[{"name": "Read"}])
    page.route(f"**{CHAT}?compact=true", lambda r: r.fulfill(json={"messages": messages}))
    page.evaluate("""async () => {
        window.ops = await import('/static/views/ops.js');
        window.delta = patch => ops.patchOpsLiveEvent('ops_chat_delta', {message: {
            id:80, lead_id:'agy-lead', role:'assistant', status:'streaming', partial:true, ...patch
        }});
        ops.initOpsDrawer();
        ops.syncOpsDrawerRoute('ops');
        await ops.renderOps(document.querySelector('main'));
    }""")
    page.locator('[data-msg-id="80"]').wait_for()


def test_unchanged_history_survives_routes_and_lead_updates(page):
    _open_chat(page)
    assert page.evaluate("""() => {
        const observer = new MutationObserver(() => {});
        const articles = [...document.querySelectorAll('.ops-msg')];
        for (const article of articles) observer.observe(article, {
            attributes:true, childList:true, characterData:true, subtree:true
        });
        for (const tab of ['live', 'doctor', 'ops', 'ai']) {
            history.replaceState(null, '', '#' + tab);
            ops.syncOpsDrawerRoute(tab);
            ops.patchOpsLiveEvent('ops_lead_updated', {lead:{lead_id:'agy-lead', queued_count:2}});
        }
        return [articles.length, articles.every(el => el.isConnected && !!el.dataset.msgRev),
                observer.takeRecords().length];
    }""") == [80, True, 0]
    assert page.locator(".ops-ctx-chip code").text_content() == "#ai"


def test_lazy_thoughts_partial_merge_and_cached_expansion(page):
    fetched = []

    def load(route):
        fetched.append(route.request.url)
        route.fulfill(json={"message": {"id": 79, "thoughts": FULL}})

    page.route(f"**{CHAT}/messages/79", load)
    _open_chat(page)
    page.evaluate("""() => {
        delta({updated_at:'02', thoughts:'A'.repeat(50000), thoughts_len:50000});
        delta({updated_at:'03', content:'**updated**'});
        delta({updated_at:'02', content:'stale'});
    }""")
    live = page.locator('[data-msg-id="80"]')
    live.locator("strong").wait_for()
    assert live.locator("strong").text_content() == "updated"
    assert live.locator("summary").text_content() == "Reasoning / Thinking (50000 chars)"
    assert "Read" in live.locator(".ops-tools").inner_text()
    assert page.locator(".ops-thoughts pre").all_text_contents() == ["", ""]
    assert not fetched
    older = page.locator('[data-msg-id="79"]')
    older.locator("summary").click()
    page.wait_for_function("document.querySelector('.ops-thoughts pre').textContent.startsWith('<literal>')")
    assert older.locator("pre").text_content() == FULL
    older.locator("summary").click()
    page.evaluate("ops.renderOps(document.querySelector('main'))")
    older.locator("summary").click()
    assert older.locator("pre").text_content() == FULL
    assert fetched == [f"http://qa{CHAT}/messages/79"]


def test_pointer_click_during_stream_and_trailing_flush(page):
    _open_chat(page)
    live = page.locator('[data-msg-id="80"]')
    live.locator("summary").hover()
    page.mouse.down()
    page.evaluate("""async () => {
        const body = document.querySelector('[data-msg-id="80"] .ops-msg-body');
        window.renders = [];
        new MutationObserver(() => renders.push(performance.now())).observe(body, {childList:true});
        for (let i = 10; i <= 25; ++i) {
            delta({updated_at:String(i), content:'text ' + i, thoughts:'step ' + i});
            await new Promise(requestAnimationFrame);
        }
    }""")
    page.mouse.up()
    live.locator("details[open]").wait_for()
    page.wait_for_function("document.querySelector('.is-streaming pre').textContent === 'step 25'")
    page.wait_for_function("document.querySelector('.is-streaming .ops-md').textContent.includes('text 25')")
    assert page.evaluate("renders.length <= 1 + Math.ceil((renders.at(-1) - renders[0]) / 100)")
    page.evaluate("""async () => {
        delta({content:'pending', updated_at:'26'});
        await new Promise(requestAnimationFrame);
        delta({partial:false, status:'done', updated_at:'27', content:'**final**'});
    }""")
    live.locator("strong").wait_for()
    page.wait_for_timeout(150)
    assert live.locator(".ops-msg-body").inner_text() == "final"
    assert live.locator("footer, details, .ops-tools").count() == 0


def test_delta_before_history_keeps_omitted_fields(page):
    page.evaluate("""async () => {
        const ops = await import('/static/views/ops.js');
        const fetch = window.fetch;
        window.fetch = async (url, options) => {
            if (!url.startsWith('/api/ops/chat/')) return fetch(url, options);
            const base = {id:1, lead_id:'agy-lead', role:'assistant', status:'streaming'};
            const message = {...base, updated_at:'02', partial:true, thoughts:'new'};
            ops.patchOpsLiveEvent('ops_chat_delta', {message});
            return Response.json({messages:[{...base, updated_at:'01', content:'earlier'}]});
        };
        ops.initOpsDrawer();
        await ops.renderOps(document.querySelector('main'));
    }""")
    page.locator(".ops-thoughts summary").click()
    page.wait_for_function("document.querySelector('.ops-thoughts pre').textContent === 'new'")
    assert page.locator(".ops-md").inner_text() == "earlier"


def test_tab_sweep_does_not_prepare_video(page):
    posts = []
    sessions = [dict(session_id=sid, active=True, state="playing", video=False) for sid in "abcde"]
    page.route("**/api/ai/sessions?*", lambda r: r.fulfill(json={"active": sessions}))
    page.route("**/api/ai/sessions/a?*", lambda r: r.fulfill(json={"session": sessions[0], "events": []}))

    def video(route):
        posts.append((route.request.method, route.request.url))
        route.fulfill(json={})

    page.route("**/api/ai/sessions/*/video", video)
    page.evaluate("""async () => {
        const {renderWatch} = await import('/static/views/ai_watch.js');
        await renderWatch(document.querySelector('main'), 'a');
    }""")
    links = page.locator(".aiw-tabs a")
    links.nth(4).wait_for()
    links.evaluate_all("""links => {
        for (const link of links) {
            link.dispatchEvent(new PointerEvent('pointerover', {bubbles:true}));
            link.dispatchEvent(new PointerEvent('pointerout', {bubbles:true}));
        }
        links[1].dispatchEvent(new PointerEvent('pointerover', {bubbles:true}));
        links[1].dispatchEvent(new PointerEvent('pointercancel', {bubbles:true}));
    }""")
    page.wait_for_timeout(550)
    assert posts == []
    with page.expect_request("**/api/ai/sessions/c/video"):
        links.nth(2).hover()
    page.wait_for_timeout(50)
    assert posts == [("POST", "http://qa/api/ai/sessions/c/video")]


def test_decision_span_changes_with_same_data(page):
    data = {
        "session": {"session_id": "a", "active": True, "state": "playing"},
        "decision_stats": {"session": {"span_s": 3600}, "window_60s": {"span_s": 60}},
    }
    page.route("**/api/ai/sessions/a?*", lambda r: r.fulfill(json=data, headers={"ETag": "one"}))
    page.evaluate("""async () => {
        const {renderWatch} = await import('/static/views/ai_watch.js');
        await renderWatch(document.querySelector('main'), 'a');
    }""")
    page.locator('[data-panel="Decisions"]').click()
    for span in ("session", "window_60s"):
        page.locator(f'[data-span="{span}"]').click()
        assert page.locator('[data-span][aria-pressed="true"]').get_attribute("data-span") == span


def test_video_player_records_stalls_and_limits_samples(page):
    video = page.evaluate("""async () => {
        window.WebSocket = class {
            static OPEN = 1;
            readyState = 1;
            close() { this.readyState = 3; }
        };
        const {LivePlayer} = await import('/static/views/ai_video.js');
        let show;
        const video = {
            currentTime:0,
            dataset:{},
            addEventListener() {},
            removeEventListener() {},
            requestVideoFrameCallback(fn) { show = fn; },
        };
        const player = new LivePlayer(video, 'test', {onState() {}});
        player.wanted = true;
        player.connect();
        player.buffer = {buffered:{length:1, start:()=>0, end:()=>5}};
        player.newest = {captured:Date.now()-75};
        player.follow();
        player.watchFrames();
        for (const now of [100, 200, 599, 600]) show(now, {mediaTime:4.9});
        player.queue.length = 91;
        player.media(new ArrayBuffer(10));
        player.socket.onclose();
        player.destroy();
        return __vibqaPerf.snapshot().video;
    }""")
    assert [row["event"] for row in video] == ["seek", "sample", "sample", "queue_drop", "reconnect"]
    assert video[1]["latency_ms"] >= 75 and video[1]["target_ms"] == 80


def test_streaming_does_not_evict_markdown_cache(page):
    assert (
        page.evaluate("""async () => {
        const { renderMarkdown } = await import('/static/markdown.js');
        const { default: purifier } = await import('/static/vendor/dompurify.esm.js');
        const history = Array.from({length:80}, (_, i) => 'settled ' + i);
        history.forEach(text => renderMarkdown(text));
        for (let i = 0; i < 200; i++) renderMarkdown('stream ' + i, {streaming:true});
        const sanitize = purifier.sanitize;
        let calls = 0;
        purifier.sanitize = (...args) => { calls++; return sanitize(...args); };
        history.forEach(text => renderMarkdown(text));
        renderMarkdown('uncached control');
        return calls;
    }""")
        == 1
    )


def test_ops_page_click_and_event_log_under_sse(page):
    page.evaluate("""async () => {
        window.EventSource = class extends EventTarget {
            constructor() { super(); window.events = this; }
        };
        window.emit = (name, payload) => events.dispatchEvent(
            new MessageEvent(name, {data: JSON.stringify({payload})}));
        await import('/static/app.js');
    }""")
    button = page.locator('[data-ltab="worktrees"]')
    button.hover()
    page.mouse.down()
    assert page.evaluate("""() => {
        for (let i = 0; i < 65; i++) emit('run_finished', {run_id:i});
        emit('run_progress', {run_id:123});
        emit('ops_chat_delta', {message:{lead_id:"agy-lead", id:1, role:"user", delivery:"delivered"}});
        emit('ops_lead_updated', {lead:{lead_id:'agy-lead', queued_count:3}});
        return [__vibqaPointerActive(), __vibqaEvents.length, __vibqaEvents[0].payload.run_id];
    }""") == [True, 60, 64]
    page.mouse.up()
    page.locator('[data-ltab="worktrees"].is-active').wait_for()
    page.wait_for_function("!__vibqaPointerActive()")
    page.get_by_text("Delivered", exact=True).wait_for()


def test_api_metrics_include_timing_and_preserve_get_coalescing(page):
    page.route(
        "**/api/sample*", lambda r: r.fulfill(json={"n": 1}, headers={"Server-Timing": "app;dur=1.25"})
    )
    result = page.evaluate("""async () => {
        const {apiGet, apiPost} = await import('/static/api.js');
        const [a,b] = await Promise.all([apiGet('/api/sample?q=x'), apiGet('/api/sample?q=x')]);
        a.n = 2;
        await apiPost('/api/sample');
        return [b.n, __vibqaPerf.snapshot().api];
    }""")
    assert result[0] == 1
    assert [s["method"] for s in result[1]] == ["GET", "POST"]
    for sample in result[1]:
        assert sample["url"] == "/api/sample" and sample["status"] == 200
        assert sample["server_ms"] == 1.25 and sample["bytes"] > 0
        assert sample["total_ms"] >= sample["headers_ms"] >= 0
        assert sample["json_parse_ms"] >= 0
        assert sample["stall_or_queue_ms"] == max(0, sample["headers_ms"] - 1.25)


def test_bounded_telemetry_and_doctor_reset(page):
    perf = {
        "event_loop": {"p50_ms": 1, "p95_ms": 8, "max_ms": 110, "stalls_50ms": 3},
        "video_relay": {
            "active_viewers": 2,
            "frames_relayed": 375,
            "audio_packets_relayed": 80,
            "max_send_stall_ms": 63,
        },
        "routes": {
            "/api/demo": {"count": 20, "p50_ms": 18, "p95_ms": 80, "304": 5, "bytes_sent": 4000},
            "/api/ai/sessions/{sid}": {"samples": 10, "p50_ms": 8, "p95_ms": 20},
        },
        "storage": {
            "vibqa.sqlite": {"size_bytes": 12_000_000, "free_bytes": 8000, "event_id_span": 92},
            "ops.sqlite": {"size_bytes": 2_000_000, "free_bytes": 1_000_000, "event_id_span": 7},
            "runtime_exports_count": 43,
        },
    }
    resets = []

    def reset(route):
        resets.append(route.request.method)
        perf["routes"].clear()
        route.fulfill(json={"ok": True})

    page.route("**/api/perf/webui", lambda r: r.fulfill(json=perf))
    page.route("**/api/perf/webui/reset", reset)
    page.route("**/api/doctor/disks", lambda r: r.fulfill(json={"disks": [], "sampled_at": 0}))
    sizes = page.evaluate("""async () => {
        const observers = {};
        window.PerformanceObserver = class {
            constructor(callback) { this.callback = callback; }
            observe({type}) { observers[type] = this.callback; }
            takeRecords() { return []; }
        };
        const perf = await import('/static/perf_telemetry.js');
        for (let i = 0; i < 230; i++) {
            perf.recordApiMetric({url:'/api/' + i, method:'GET', headers_ms:130, server_ms:40});
            perf.recordVideoMetric('sample', {latency_ms:i, target_ms:80});
            observers.resource({getEntries:() => [{
                initiatorType:'fetch', name:location.origin + '/api/ai/sessions/a?since=' + i,
                responseStatus:i % 2 ? 304 : 200, encodedBodySize:i % 2 ? 0 : 112
            }]});
            for (const callback of [observers.longtask, observers.event]) {
                callback({getEntries:() => [{name:'click', duration:i}, {name:'click', duration:1}]});
            }
        }
        for (const action of ['seek', 'reconnect', 'queue_drop']) perf.recordVideoMetric(action);
        const snap = __vibqaPerf.snapshot();
        const doctor = await import('/static/views/doctor.js');
        await doctor.renderDoctor(document.querySelector('main'));
        return [Object.values(snap).map(a => a.length), snap.api[0].url, snap.video.at(-1).event];
    }""")
    assert sizes == [[160] * 5, "/api/70", "queue_drop"]
    card = page.locator("#webui-perf")
    text = card.inner_text()
    for phrase in (
        "WebUI Performance & Storage Health",
        "3 stalls",
        "375 frames",
        "8 KB on freelist",
        "1 MB on freelist",
        "Runtime exports 43",
        "90 ms · GET /api/229",
        "Long tasks 160",
        "Slow interactions 160",
        "Seeks 1 · Reconnects 1 · Queue drops 1",
        "Latency 229 ms",
    ):
        assert phrase in text
    rows = card.locator("tbody tr")
    assert rows.nth(0).locator("td").all_text_contents() == ["/api/demo", "18", "80", "25", "20", "200"]
    assert rows.nth(1).locator("td").all_text_contents() == [
        "/api/ai/sessions/{sid}",
        "8",
        "20",
        "50*",
        "10",
        "56*",
    ]
    assert "Based on recent requests in this tab" in text
    card.get_by_role("button", name="Reset WebUI metrics").click()
    card.get_by_text("Long tasks 0", exact=False).wait_for()
    assert resets == ["POST"] and card.locator("table").count() == 0
    assert page.evaluate("__vibqaPerf.snapshot().video") == []


def test_doctor_without_server_metrics(page):
    page.route("**/api/perf/webui", lambda r: r.fulfill(status=404, json={}))
    page.evaluate("""async () => {
        const doctor = await import('/static/views/doctor.js');
        await doctor.renderDoctor(document.querySelector('main'));
    }""")
    page.get_by_text("Server metrics unavailable", exact=False).wait_for()
    page.get_by_role("button", name="Re-run checks").wait_for()
