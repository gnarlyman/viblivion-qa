"""Check chat document permissions and navigation without running a provider."""

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from vibqa.config import AppConfig
from vibqa.db import Database
from vibqa.web import ops_documents
from vibqa.web.ops import register_ops_routes


@pytest.fixture
def preview(tmp_path, monkeypatch):
    monkeypatch.setattr(ops_documents, "_HOME", tmp_path)
    cfg = AppConfig(
        repo_root=tmp_path,
        artifacts_root=tmp_path / "artifacts",
        game_dir=tmp_path,
        retail_exe=tmp_path / "Oblivion.exe",
        standins_dir=tmp_path,
        viblivion_repo=tmp_path,
    )
    app = FastAPI()
    register_ops_routes(app, cfg, Database(cfg.db_path))
    reviews = cfg.artifacts_root / "reviews"
    reviews.mkdir()
    with TestClient(app) as client:
        def send(content, role="assistant"):
            mid = app.state.ops_store.add_chat_message(lead_id="agy-lead", role=role, content=content)["id"]

            def get(*links):
                return client.post("/api/ops/document", json={"message_id": mid, "links": links})

            return get
        yield reviews, send


def test_nested_reports_require_each_link_and_refresh_from_disk(preview, tmp_path):
    reviews, send = preview
    brain = tmp_path / ops_documents._BRAIN / "11111111-2222-3333-4444-555555555555"
    brain.mkdir(parents=True)
    first = brain / "Blueprint.md"
    second = reviews / "Team spec.md"
    first.write_text(f"[team]({second.as_uri()})")
    second.write_text("[audit](audit.json)", encoding="utf-8-sig")
    (reviews / "audit.json").write_text('{"n":42}')
    chain = first.as_uri(), second.as_uri(), "audit.json"
    msg = f"[proposal]({chain[0]})"
    get = send(msg)
    assert get(chain[0]).json()["kind"] == "markdown"
    assert get(*chain).json() == {"name": "audit.json", "kind": "json", "content": '{"n":42}'}
    assert get(chain[1]).status_code == 404
    assert get(chain[0], chain[2]).status_code == 404
    assert send(msg, "user")(chain[0]).status_code == 404
    second.write_text("revised")
    assert get(*chain[:2]).json()["content"] == "revised"
    assert get(*chain).status_code == 404


def test_preview_confined_even_when_linked(preview, tmp_path):
    reviews, send = preview
    outside = reviews.parent / "private.json"
    outside.write_text("private")
    (reviews / "binary.txt").write_bytes(b"abc\x00")
    (reviews / "bad.md").write_bytes(b"\xff")
    (reviews / "config.ini").write_text("settings")
    (reviews / "large.md").write_bytes(b"x" * (ops_documents._MAX_BYTES + 1))
    for href, status in (
        (outside.as_uri(), 404),
        ("reviews/%2e%2e/private.json", 404),
        ("file://server/share/report.md", 404),
        ("reviews/binary.txt", 415),
        ("reviews/bad.md", 404),
        ("reviews/config.ini", 404),
        ("reviews/large.md", 413),
        ("reviews/absent.md", 404),
    ):
        assert send(f"[file]({href})")(href).status_code == status
    (tmp_path / "docs").mkdir()
    doc = tmp_path / "docs" / "guide.md"
    doc.write_text("ok")
    assert send("[guide](docs/guide.md)")("docs/guide.md").json()["content"] == "ok"
    assert send(f"[guide]({doc.as_posix()})")(doc.as_posix()).json()["content"] == "ok"


def test_document_preview_in_chromium():
    pw = pytest.importorskip("playwright.sync_api")
    static = Path(ops_documents.__file__).with_name("static")
    with pw.sync_playwright() as playwright:
        if not Path(playwright.chromium.executable_path).exists():
            pytest.skip("Install Playwright Chromium to run the chat check")
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(3500)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.route("http://qa/", lambda r: r.fulfill(content_type="text/html", body="<main></main>"))
        page.route("http://qa/**/*.js", lambda r: r.fulfill(path=static / r.request.url.removeprefix("http://qa/")))
        page.route("**/api/ops/overview*", lambda r: r.fulfill(json={"leads": [
            {"lead_id": "agy-lead", "title": "Agy", "harness": "agy", "status": "idle"},
        ]}))
        uri = "file:///E:/ViblivionQA/reviews/report.md"
        message = dict(id=12, role="assistant", lead_id="agy-lead", status="done",
                       content=f"[Report]({uri}) [External](https://example.org/notes.md)")
        page.route("**/api/ops/chat/*", lambda r: r.fulfill(json={"messages": [message]}))
        calls = []

        def document(route):
            calls.append(route.request.post_data_json)
            if len(calls) == 1:
                route.fulfill(json=dict(name="report.md", kind="markdown",
                                        content="# Results\n\n[Audit](audit.json)\n\n<input autofocus>"))
            else:
                route.fulfill(json=dict(name="audit.json", kind="json", content='{"a":"<button>"}'))

        page.route("**/api/ops/document", document)
        page.goto("http://qa/#overview")
        page.evaluate("""async () => {
            const ops = await import('/views/ops.js');
            ops.initOpsDrawer();
            ops.syncOpsDrawerRoute("overview");
        }""")
        page.locator(".ops-doc-link").first.click()
        modal = page.locator("dialog.ops-doc")
        pw.expect(modal.locator("h1")).to_have_text("Results")
        assert modal.locator("input").count() == 0
        modal.get_by_text("Audit").click()
        pw.expect(modal.locator("pre")).to_have_text('{"a":"<button>"}')
        assert calls == [{"message_id": 12, "links": [uri]}, {"message_id": 12, "links": [uri, "audit.json"]}]
        modal.locator("[data-back]").click()
        pw.expect(modal.locator("h1")).to_have_text("Results")
        page.keyboard.press("Escape")
        pw.expect(modal).to_have_count(0)
        assert page.url == "http://qa/#overview"
        assert page.locator(".ops-md a").first.get_attribute("target") == "_blank"
        assert not errors
        browser.close()
