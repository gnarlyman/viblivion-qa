"""Verify the shared sidebar and targeted promotion without invoking a provider."""

import threading
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from vibqa.config import AppConfig
from vibqa.db import Database
from vibqa.ops import chat_service
from vibqa.ops.chat_harness import LeadChatCoordinator
from vibqa.ops.chat_service import ChatClient, serve
from vibqa.ops.store import OpsStore
from vibqa.web import ops


@pytest.fixture
def active_service(tmp_path, monkeypatch, request):
    lid = request.param + "-lead"
    monkeypatch.setattr(chat_service, "supports_acp", lambda exe: True)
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
    store = OpsStore(cfg.artifacts_root / "db" / "ops.sqlite", pool_root=tmp_path / "pool")
    client = ChatClient(store, tmp_path)
    started = []
    pending = []
    release = threading.Event()
    # Simulate a prompt that predates the active turn after earlier preemption.
    older = store.add_chat_message(lead_id=lid, role="user", status="queued", content="busy")

    def stream(self, lead, user, turn, output):
        started.append((user["id"], user["context"]))
        if user["content"] == "busy":
            while not turn.stopped and not release.is_set():
                release.wait(0.01)
                with self._lock:
                    pending[:] = list(turn.pending.values())
            for mid in list(turn.pending):
                turn.pending.pop(mid)
                self.store.update_chat_message(mid, delivery="delivered")
        output["acc_text"].append(user["content"])

    monkeypatch.setattr(LeadChatCoordinator, "_stream", stream)
    monkeypatch.setattr(ChatClient, "_start_if_needed", lambda self: None)
    stop = threading.Event()
    thread = threading.Thread(target=serve, args=(cfg.artifacts_root, tmp_path, stop), daemon=True)
    thread.start()
    try:
        for _ in range(200):
            if client.status()["online"] and started:
                break
            time.sleep(0.025)
        assert started == [(older["id"], {})]
        turn = store.get_chat_lead(lid)["active_turn_id"]
        app = FastAPI()
        ops.register_ops_routes(app, cfg, db)
        with TestClient(app) as web:
            yield web, client, store, lid, turn, started, pending, release, older
    finally:
        release.set()
        stop.set()
        thread.join(timeout=3)


@pytest.mark.parametrize("active_service", ["agy"], indirect=True)
def test_force_existing_message_keeps_context_and_order(active_service):
    web, client, store, lid, turn, started, pending, release, older = active_service
    first = client.request("send", lid, text="earlier", delivery="queue")["user_message"]["id"]
    context = {"route": "ai"}
    chosen = client.request("send", lid, text="urgent", context=context, delivery="queue")["user_message"][
        "id"
    ]
    url = f"/api/ops/chat/{lid}/queued/{chosen}/force"
    for route, target in (
        (url, turn + 1),
        (url.replace(lid, "claude-lead"), turn),
        (url.replace(f"/{chosen}/", f"/{older['id']}/"), turn),
    ):
        assert web.post(route, params={"expected_turn_id": target}).status_code == 422
    assert len(started) == 1
    assert web.post(url, params={"expected_turn_id": turn}).json()["interrupted"]
    assert web.post(url, params={"expected_turn_id": turn}).status_code == 422
    for _ in range(200):
        if store.get_chat_lead(lid)["status"] == "idle":
            break
        time.sleep(0.025)
    assert started == [(older["id"], {}), (chosen, context), (first, {})]
    messages = store.list_chat_messages(lid)
    assert [m["id"] for m in messages if m["role"] == "user"] == [older["id"], first, chosen]
    assert [m["status"] for m in messages if m["role"] == "assistant"] == ["interrupted", "done", "done"]


@pytest.mark.parametrize("active_service", ["agy", "claude", "codex"], indirect=True)
def test_peer_and_selected_message_steer_same_task(active_service):
    web, client, store, lid, turn, started, pending, release, older = active_service
    url = f"/api/ops/chat/{lid}"
    assert lid.split("-")[0] in client.status()["steering"]
    ctx = {"peer_from": "@other-lead"}

    def send(text, **kwargs):
        r = web.post(url + "/send", json=dict(text=text, context=ctx, **kwargs))
        assert r.status_code == 200
        return r.json()["user_message"]

    first = send("later", delivery="queue")
    steer = send("urgent", delivery="queue")
    last = send("last", delivery="queue")
    automatic = send("peer")
    assert automatic["delivery"] == "pending"
    endpoint = url + f"/queued/{steer['id']}/steer"
    assert web.post(endpoint, params={"expected_turn_id": turn + 1}).status_code == 422
    assert web.post(endpoint, params={"expected_turn_id": turn}).json()["user_message"]["id"] == steer["id"]
    assert web.post(endpoint, params={"expected_turn_id": turn}).status_code == 422
    assert store.get_chat_lead(lid)["active_turn_id"] == turn
    assert [(m["id"], m["context"]) for m in pending] == [(automatic["id"], ctx), (steer["id"], ctx)]
    release.set()
    for _ in range(200):
        if store.get_chat_lead(lid)["status"] == "idle":
            break
        time.sleep(0.025)
    assert started == [(older["id"], {}), (first["id"], ctx), (last["id"], ctx)]
    messages = store.list_chat_messages(lid)
    assert all(m["status"] == "done" for m in messages)
    assert [m["id"] for m in messages if m["delivery"] == "delivered"] == [steer["id"], automatic["id"]]
    assert len([m for m in messages if m["role"] == "user"]) == 5


def _check_sidebar_scrolling(page):
    # Exercise both ends of a long thread and a thread shorter than the panel.
    page.locator("main").evaluate("el => el.style.minHeight = '3000px'")
    page.evaluate("window.scrollTo(0, 500)")
    chat = page.locator(".ops-transcript")
    assert page.evaluate("window.scrollY") == 500

    def wheel(target, delta):
        target.hover()
        page.mouse.wheel(0, delta)
        # Wheel input is asynchronous. Let the compositor apply any page scroll.
        page.wait_for_timeout(150)
        assert page.evaluate("window.scrollY") == 500

    wheel(chat, 200)
    wheel(page.locator(".ops-input"), -200)
    wheel(page.locator(".ops-lead-tabs"), 200)
    chat.evaluate("el => el.firstElementChild.style.minHeight = '2000px'")
    chat.evaluate("el => el.scrollTop = 0")
    wheel(chat, -200)
    wheel(chat, 200)
    assert chat.evaluate("el => el.scrollTop") > 0
    chat.evaluate("el => el.scrollTop = el.scrollHeight")
    wheel(chat, 200)
    page.mouse.move(400, 300)
    page.mouse.wheel(0, 200)
    page.wait_for_function("window.scrollY > 500")


@pytest.mark.parametrize(
    "harness, action", [("agy", "force"), ("agy", "steer"), ("claude", "steer"), ("codex", "steer")]
)
def test_sidebar_width_and_queued_button(harness, action):
    pw = pytest.importorskip("playwright.sync_api")
    static = Path(ops.__file__).with_name("static")
    lid = f"{harness}-lead"
    lead = dict(lead_id=lid, title=f"@{lid}", harness=harness, status="running", active_turn_id=9)
    queued = dict(
        id=7, lead_id=lid, context={"peer_from": "@other"}, role="user", status="queued", content="earlier"
    )
    sent = []

    def force(route):
        sent.append(route.request.url)
        queued.update(status="done")
        route.fulfill(json={"interrupted": True})

    with pw.sync_playwright() as playwright:
        if not Path(playwright.chromium.executable_path).exists():
            pytest.skip("Install Playwright Chromium for the sidebar check")
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 800})
        page.set_default_timeout(4500)
        html = (static / "index.html").read_text(encoding="utf8").split("<script")[0]
        page.route("http://qa/", lambda r: r.fulfill(content_type="text/html", body=html))
        page.route(
            "http://qa/static/**",
            lambda r: r.fulfill(path=static / r.request.url.removeprefix("http://qa/static/")),
        )
        page.route(
            "**/api/ops/overview*",
            lambda r: r.fulfill(json={"leads": [lead], "chat_service": {"steering": [harness]}}),
        )
        page.route("**/api/ops/tracker/search*", lambda r: r.fulfill(json={"rows": []}))
        page.add_init_script(f"localStorage.setItem('vibqa.ops.lead', '{lid}')")
        page.route(f"**/api/ops/chat/{lid}*", lambda r: r.fulfill(json={"messages": [queued]}))
        page.route(f"**/queued/7/{action}*", force)
        page.goto("http://qa/#ops")
        page.evaluate("""async () => {
            window.ops = await import('/static/views/ops.js');
            ops.initOpsDrawer();
            ops.syncOpsDrawerRoute("ops");
            await ops.renderOps(document.querySelector("main"));
        }""")
        handle = page.get_by_role("separator", name="Chat width")
        draft = page.locator("textarea.ops-input")
        draft.fill("draft")
        width = page.locator("#app").bounding_box()["width"]
        box = handle.bounding_box()
        page.mouse.move(box["x"] + 3, box["y"] + 50)
        page.mouse.down()
        page.mouse.move(100, 40, steps=5)
        page.mouse.up()
        assert handle.get_attribute("aria-valuenow") == handle.get_attribute("aria-valuemax")
        assert 600 <= page.locator("#app").bounding_box()["width"] < width
        handle.press("Home")
        assert handle.get_attribute("aria-valuenow") == handle.get_attribute("aria-valuemin")
        page.evaluate("location.hash = 'ai?all=1'; ops.syncOpsDrawerRoute('ai')")
        pw.expect(page.locator(".ops-ctx-chip")).to_contain_text("#ai")
        page.keyboard.press("Control+.")
        pw.expect(draft).not_to_be_visible()
        page.get_by_role("button", name="Open chat").click()
        pw.expect(draft).to_have_value("draft")
        button = page.locator(f'[data-msg-id="7"] button[data-ops-do="{action}-queued"]')
        pw.expect(page.get_by_role("button", name="Queue for later")).to_be_visible()
        if action == "force":
            page.once("dialog", lambda d: d.dismiss())
            button.click()
            assert not sent
            page.once("dialog", lambda d: d.accept())
        button.click()
        pw.expect(button).to_have_count(0)
        assert sent == [f"http://qa/api/ops/chat/{lid}/queued/7/{action}?expected_turn_id=9"]
        assert draft.input_value() == "draft"
        _check_sidebar_scrolling(page)
        browser.close()
