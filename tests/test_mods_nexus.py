"""Mods from Nexus: the client against a fake server, the Settings routes and the download job."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_mods import MOD, add, make_zip, write_index
from test_mods import cfg as cfg  # noqa: PLC0414  # the fixture

from vibqa.cli import main
from vibqa.db import Database
from vibqa.mods import nexus, store, unpack
from vibqa.mods.pins import load_pins
from vibqa.web import play_keys
from vibqa.web.mods import register_mods_routes
from vibqa.worker import execute_job

pytestmark = pytest.mark.skipif(unpack.find_7zip() is None, reason="7-Zip is not installed")

HEADERS = {"X-Vibqa-Action": "play"}
KEY = "nexus-secret-key-1"


class FakeNexus:
    """The three API calls and a download server that the harness uses."""

    def __init__(self, archive: Path) -> None:
        self.body, self.name = archive.read_bytes(), archive.name
        self.premium, self.status, self.headers = True, 200, {}
        self.version, self.category = "", "MAIN"
        self.calls: list[str] = []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.calls.append(req.url.path)
        if req.url.host != "api.nexusmods.com":
            assert "apikey" not in req.headers and KEY not in str(req.headers)
            if req.url.host == "broken.example":
                raise httpx.ConnectError("no route")
            return httpx.Response(200, content=self.body)
        assert req.headers["application-name"] == "vibqa"
        if req.headers["apikey"] != KEY:
            return httpx.Response(401, json={"message": "Please provide a valid API Key"})
        if self.status != 200:
            return httpx.Response(self.status, headers=self.headers, json={})
        if req.url.path.endswith("/validate.json"):
            return httpx.Response(200, json={"is_premium": self.premium, "name": "Somebody", "key": KEY})
        if req.url.path.endswith("/mods/6914.json"):
            return httpx.Response(200, json={"name": "AliveWaters", "version": "0.6"})
        if req.url.path.endswith("/files.json"):
            size = len(self.body)
            rows = [{"file_id": 7, "file_name": "other.zip", "size_kb": 1, "category_name": "OPTIONAL"},
                    {"file_id": 8, "file_name": self.name, "size_kb": 900, "category_name": "OLD_VERSION"},
                    {"file_id": 9, "file_name": self.name.upper(), "size_kb": size // 1024,
                     "size_in_bytes": size, "version": self.version, "category_name": self.category}]
            return httpx.Response(200, json={"files": rows})
        assert req.url.path == "/v1/games/oblivion/mods/6914/files/9/download_link.json"
        if not self.premium:
            return httpx.Response(403, json={"message": "premium only"})
        return httpx.Response(200, json=[{"URI": "http://plain.example/f"}, {"URI": "https://broken.example/f"},
                                         {"URI": "https://files.example/a file.zip?user_id=42"}])


@pytest.fixture
def site(cfg, tmp_path, monkeypatch):
    """A pinned mod that is on the fake Nexus and not in the store."""
    archive = make_zip(tmp_path / "downloads" / "fish.zip", MOD)
    assert add(cfg, monkeypatch, archive, "--exclude", "thumbs.db", "--obse", "Swim.dll") == 0
    shutil.rmtree(store.store_root(cfg))
    fake = FakeNexus(archive)
    monkeypatch.setattr(nexus, "transport", httpx.MockTransport(fake))
    return fake


@pytest.fixture
def web(cfg, site) -> TestClient:
    cfg.ensure_runtime_dirs()
    db = Database(cfg.db_path)
    db.init_schema()
    app = FastAPI()
    app.state.db = db
    register_mods_routes(app, cfg, db)
    return TestClient(app)


def test_a_missing_mod_is_downloaded_once(cfg, site) -> None:
    play_keys.save_key(cfg, nexus.KEY_ENV, KEY)
    seen: list[tuple[int, int]] = []
    pin = load_pins(cfg.scenarios_dir)["fish"]
    package = store.prepare(cfg, pin, lambda done, total: seen.append((done, total)))
    assert (package.data / "Fish.esp").read_bytes() == b"plugin"
    assert seen[-1] == (len(site.body), len(site.body))
    assert not list((store.store_root(cfg) / "staging").iterdir())
    site.calls.clear()
    assert store.scenario_packages(cfg, "s_fish") == [package] and not site.calls
    shutil.rmtree(package.folder)
    store.prepare(cfg, pin)
    assert not site.calls  # the archive was kept


def test_a_different_file_is_refused(cfg, site) -> None:
    play_keys.save_key(cfg, nexus.KEY_ENV, KEY)
    pin = load_pins(cfg.scenarios_dir)["fish"]
    good = site.body
    site.body = good[:-1] + b"x"
    with pytest.raises(store.ModsInvalid, match="another file"):
        store.prepare(cfg, pin)
    site.body = good + b"more"
    with pytest.raises(store.ModsMissing, match="larger file"):
        store.prepare(cfg, pin)
    assert store.state(store.store_root(cfg), pin) == "missing"
    assert not list((store.store_root(cfg) / "staging").iterdir())


def test_a_free_account_gets_the_file_by_hand(cfg, site) -> None:
    play_keys.save_key(cfg, nexus.KEY_ENV, KEY)
    site.premium = False
    pin = load_pins(cfg.scenarios_dir)["fish"]
    with pytest.raises(store.ModsMissing, match=r"only Premium members.*fish\.zip.*mods/6914.*inbox"):
        store.prepare(cfg, pin)
    (store.store_root(cfg) / "inbox" / "fish (1).zip").write_bytes(site.body)
    site.calls.clear()
    assert store.prepare(cfg, pin).data.is_dir() and not site.calls


@pytest.mark.parametrize(("status", "headers", "text"), [
    (429, {"X-RL-Hourly-Reset": "2026-12-24T19:00:00+00:00"}, r"no more requests until \d\d:\d\d"),
    (429, {}, "no more requests for now"),
    (404, {}, "does not have this file any more"),
    (500, {}, "error 500"),
])
def test_nexus_failures_are_explained(cfg, site, status, headers, text) -> None:
    play_keys.save_key(cfg, nexus.KEY_ENV, KEY)
    site.status, site.headers = status, headers
    problems = store.fetch_for(cfg, ["s_fish", "s_other"])
    assert len(problems) == 1
    with pytest.raises(store.ModsMissing, match=text):
        store.scenario_packages(cfg, "s_fish")
    assert store.fetch_for(cfg, ["s_other"]) == []


PAGE = "https://www.nexusmods.com/oblivion/mods/6914"


def pin_from(cfg, monkeypatch, *args: str) -> int:
    monkeypatch.setattr("vibqa.cli.load_config", lambda _path=None: cfg)
    return main(["mods", "add", *args])


def test_a_mod_is_pinned_from_its_page(cfg, site, monkeypatch, capsys) -> None:
    kept = ("--exclude", "thumbs.db", "--obse", "Swim.dll")
    assert pin_from(cfg, monkeypatch, "water", PAGE, *kept) == 1
    assert "Connect a Nexus account" in capsys.readouterr().err
    play_keys.save_key(cfg, nexus.KEY_ENV, KEY)
    assert pin_from(cfg, monkeypatch, "water", f"{PAGE}?tab=files", *kept) == 0
    pins = load_pins(cfg.scenarios_dir)
    pin, by_hand = pins["water"], pins["fish"]
    assert (pin.title, pin.version, pin.mod_id) == ("AliveWaters", "0.6", 6914)
    assert (pin.files[0].name, pin.files[0].file_id) == ("FISH.ZIP", 9)
    assert (pin.files[0].sha256, pin.tree_sha256) == (by_hand.files[0].sha256, by_hand.tree_sha256)
    assert store.state(store.store_root(cfg), pin) == "ready"
    assert not list((store.store_root(cfg) / "staging").iterdir())
    out = capsys.readouterr()
    assert KEY not in out.out + out.err and "user_id" not in out.out + out.err

    site.version = "0.7"
    assert pin_from(cfg, monkeypatch, "water", PAGE, *kept) == 1  # needs --replace
    assert pin_from(cfg, monkeypatch, "water", PAGE, "--replace", "--title", "Water", *kept) == 0
    pin = load_pins(cfg.scenarios_dir)["water"]
    assert (pin.title, pin.version) == ("Water", "0.7")


def test_choosing_a_file_of_the_page(cfg, site, monkeypatch, capsys) -> None:
    play_keys.save_key(cfg, nexus.KEY_ENV, KEY)
    site.category = "OLD_VERSION"
    assert pin_from(cfg, monkeypatch, "water", PAGE) == 1
    assert "9  OLD_VERSION" in capsys.readouterr().err  # no main file: it lists them
    assert pin_from(cfg, monkeypatch, "water", PAGE, "--file-id", "77") == 1
    assert pin_from(cfg, monkeypatch, "water", PAGE, "--file-id", "9") == 0
    assert load_pins(cfg.scenarios_dir)["water"].files[0].file_id == 9


@pytest.mark.parametrize(("args", "text"), [
    ((), "Give the address"),
    (("--file", "a.zip", "--mod-id", "1"), "Give the address"),
    (("https://example.com/oblivion/mods/6914",), "is not a mod's page"),
    (("https://www.nexusmods.com.evil.example/oblivion/mods/6914",), "is not a mod's page"),
    ((PAGE, "--mod-id", "1"), "Give either"),
    (("--file", "a.zip", "--mod-id", "1", "--title", "A", "--file-id", "9"), "--file-id needs"),
])
def test_add_explains_what_is_missing(cfg, site, monkeypatch, capsys, args, text) -> None:
    site.calls.clear()
    assert pin_from(cfg, monkeypatch, "water", *args) == 1
    assert text in capsys.readouterr().err and not site.calls


def test_error_texts_have_no_download_link(cfg, site) -> None:
    play_keys.save_key(cfg, nexus.KEY_ENV, KEY)
    broken = httpx.Response(500)
    nexus.transport.handler = lambda req: broken if req.url.host == "files.example" else site(req)
    with pytest.raises(store.ModsMissing) as err:
        store.scenario_packages(cfg, "s_fish")
    assert "download from Nexus Mods failed" in str(err.value)
    assert "user_id" not in str(err.value) and KEY not in str(err.value)


def test_the_environment_key_is_used_without_a_saved_one(cfg, monkeypatch) -> None:
    assert nexus.load_key(cfg) is None
    monkeypatch.setenv(nexus.KEY_ENV, " from-env\n")
    assert nexus.load_key(cfg) == "from-env"
    play_keys.save_key(cfg, nexus.KEY_ENV, KEY)
    assert nexus.load_key(cfg) == KEY


def test_connecting_an_account(cfg, site, web) -> None:
    account, url = "/api/settings/mods/account", "/api/settings/mods/key"
    assert web.get(account).json() == {"saved": False, "connected": False, "premium": None, "message": ""}
    assert web.put(url, json={"api_key": KEY}).status_code == 403  # another site's page
    for wrong in ("not-the-key", "two words", ""):
        assert web.put(url, json={"api_key": wrong}, headers=HEADERS).status_code == 422
    assert not web.get(account).json()["saved"]  # a refused key is not kept
    connected = {"saved": True, "connected": True, "premium": True, "message": ""}
    saved = web.put(url, json={"api_key": f" {KEY}\n"}, headers=HEADERS)
    assert saved.json() == connected == web.get(account).json()
    site.premium = False
    assert web.get(account).json() == {**connected, "premium": False}
    site.status = 500
    assert web.get(account).json()["connected"] and "error 500" in web.get(account).json()["message"]
    site.status = 401
    assert "did not accept" in web.get(account).json()["message"]
    assert web.delete(url).status_code == 403
    assert not web.delete(url, headers=HEADERS).json()["saved"]
    assert nexus.load_key(cfg) is None


def test_choosing_the_folder(cfg, web, tmp_path, monkeypatch) -> None:
    url, chosen = "/api/settings/mods", tmp_path / "my mods"
    assert web.get(url).json()["folder"] == str(store.default_root(cfg))
    assert web.put(url, json={"folder": str(chosen)}).status_code == 403
    for wrong in ("mods", str(cfg.game_dir / "Data" / "mods"), r"\\server\share\mods"):
        assert web.put(url, json={"folder": wrong}, headers=HEADERS).status_code == 422
    assert web.put(url, json={"folder": f'"{chosen}"'}, headers=HEADERS).json()["ok"]
    assert store.store_root(cfg) == chosen and web.get(url + "/folder").json()["exists"]
    assert web.put(url, json={"folder": ""}, headers=HEADERS).json()["ok"]
    assert store.store_root(cfg) == store.default_root(cfg)
    monkeypatch.setenv(store.STORE_ENV, str(chosen))
    assert web.get(url).json()["from_environment"]
    assert web.put(url, json={"folder": ""}, headers=HEADERS).status_code == 409


def test_the_download_button(cfg, site, web) -> None:
    db, url = web.app.state.db, "/api/mods/fish/fetch"

    def row() -> dict:
        return web.get("/api/mods").json()["mods"][0]

    assert (row()["state"], row()["scenarios"], row()["job"]) == ("missing", ["s_fish"], None)
    assert web.post(url).status_code == 403
    assert web.post("/api/mods/nope/fetch", headers=HEADERS).status_code == 404

    job = web.post(url, headers=HEADERS).json()["job_id"]
    assert web.post(url, headers=HEADERS).json()["job_id"] == job  # one at a time
    assert row()["job"]["waiting_for_worker"]
    claimed = db.claim_next_job(1)
    with pytest.raises(store.ModsMissing) as err:
        execute_job(cfg, db, claimed)
    db.finish_job(job, status="failed", error=f"ModsMissing: {err.value}")
    assert row()["job"]["error"].startswith("Fish")

    play_keys.save_key(cfg, nexus.KEY_ENV, KEY)
    assert web.post(url, headers=HEADERS).json()["job_id"] != job
    phases: list[str] = []
    execute_job(cfg, db, db.claim_next_job(1), phase_cb=phases.append)
    assert phases[0] == "Preparing" and phases[-1] == "Unpacking"
    assert row()["state"] == "ready"
    assert KEY not in json.dumps([web.get("/api/mods").json(), db.list_jobs(), db.fetch_events_since(0)])


def test_cancelling_stops_the_download(cfg, site, web) -> None:
    db = web.app.state.db
    play_keys.save_key(cfg, nexus.KEY_ENV, KEY)
    job = web.post("/api/mods/fish/fetch", headers=HEADERS).json()["job_id"]
    claimed = db.claim_next_job(1)
    assert db.cancel_job(job)
    execute_job(cfg, db, claimed)
    assert web.get("/api/mods").json()["mods"][0]["state"] == "missing"


def test_a_scenario_without_mods_asks_nobody(cfg, site) -> None:
    play_keys.save_key(cfg, nexus.KEY_ENV, KEY)
    site.calls.clear()
    write_index(cfg.scenarios_dir, {})
    assert store.fetch_for(cfg, ["s_fish"]) == [] and store.scenario_packages(cfg, "s_fish") == []
    assert not site.calls
