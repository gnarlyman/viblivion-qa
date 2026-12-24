"""Settings page: the mods folder, the Nexus account, and the mods that scenarios use (vibqa.mods)."""

from __future__ import annotations

import os
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from vibqa.config import AppConfig
from vibqa.db import Database
from vibqa.live.settings import folder_status, prepare_folder, resolve_folder
from vibqa.mods import nexus, store
from vibqa.mods.pins import PinError, load_pins
from vibqa.web import play_keys
from vibqa.web.ai_start import _require_action
from vibqa.web.folder_check import folder_call

JOB = "mod_fetch"


class ModsFolder(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    folder: str = Field(max_length=400)  # "" = the default


class NexusKey(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    api_key: str


def register_mods_routes(app: FastAPI, cfg: AppConfig, db: Database) -> None:
    def check(text: str, *, create: bool = False) -> dict:
        folder = resolve_folder(text)
        try:
            store.check_store_root(cfg, folder)
        except store.ModsInvalid as exc:
            return {"ok": False, "message": str(exc)}
        return (prepare_folder if create else folder_status)(str(folder))

    @app.get("/api/settings/mods")
    def get_settings() -> dict:
        return {
            "folder": str(store.store_root(cfg)),
            "default_folder": str(store.default_root(cfg)),
            "from_environment": bool(os.environ.get(store.STORE_ENV, "").strip()),
        }

    @app.get("/api/settings/mods/folder")
    def get_folder() -> dict:
        return folder_call(check, str(store.store_root(cfg)))

    @app.put("/api/settings/mods")
    def put_settings(request: Request, body: ModsFolder) -> dict:
        _require_action(request)
        text = body.folder.strip().strip('"')
        if os.environ.get(store.STORE_ENV, "").strip():
            raise HTTPException(409, f"The folder is set by {store.STORE_ENV} on the server.")
        status = folder_call(lambda t: check(t, create=True), text or str(store.default_root(cfg)))
        if not status["ok"]:
            raise HTTPException(422, str(status["message"]))
        same = text.lower() == str(store.default_root(cfg)).lower()
        store.save_folder(cfg, "" if same else text)
        return status

    @app.get("/api/settings/mods/account")
    def account() -> dict:
        """Asks Nexus, so the page calls it on its own. Never returns the key or the account's name."""
        saved = play_keys.load_key(cfg, nexus.KEY_ENV) is not None
        key = nexus.load_key(cfg)
        out: dict[str, Any] = {"saved": saved, "connected": False, "premium": None, "message": ""}
        if key is None:
            return out
        try:
            return {**out, "connected": True, "premium": nexus.is_premium(key)}
        except nexus.KeyRejected as exc:
            return {**out, "message": str(exc)}
        except nexus.NexusError as exc:
            return {**out, "connected": True, "message": str(exc)}

    @app.put("/api/settings/mods/key")
    def save_key(request: Request, body: NexusKey) -> dict:
        """Saves the key only if Nexus accepts it."""
        _require_action(request)
        try:
            key = play_keys.clean_api_key(body.api_key)
            premium = nexus.is_premium(key)
            play_keys.save_key(cfg, nexus.KEY_ENV, key)
        except (ValueError, nexus.KeyRejected) as exc:
            raise HTTPException(422, str(exc)) from None
        except nexus.NexusError as exc:
            raise HTTPException(503, str(exc)) from None
        except OSError:
            raise HTTPException(503, "Could not save the API key on the server.") from None
        return {"saved": True, "connected": True, "premium": premium, "message": ""}

    @app.delete("/api/settings/mods/key")
    def clear_key(request: Request) -> dict:
        _require_action(request)
        try:
            play_keys.clear_key(cfg, nexus.KEY_ENV)
        except OSError:
            raise HTTPException(503, "Could not remove the API key on the server.") from None
        return account()

    @app.get("/api/mods")
    def mods() -> dict:
        root, jobs = store.store_root(cfg), _jobs()
        users = store.mod_users(cfg.scenarios_dir)
        rows = [
            {
                "name": pin.name,
                "title": pin.title,
                "version": pin.version,
                "url": pin.url,
                "files": [f.name for f in pin.files],
                "size": sum(f.size for f in pin.files),
                "state": store.state(root, pin),
                "scenarios": users.get(pin.name, []),
                "job": jobs.get(pin.name),
            }
            for pin in _pins().values()
        ]
        return {"inbox": str(root / "inbox"), "mods": rows}

    @app.post("/api/mods/{name}/fetch")
    def fetch(request: Request, name: str) -> dict:
        _require_action(request)
        if name not in _pins():
            raise HTTPException(404, "This mod is not in scenarios/mods.json.")
        job = _jobs().get(name) or {}
        if job.get("status") not in ("queued", "running"):
            job = {"id": db.enqueue_job(JOB, {"mod": name}, priority=80), "status": "queued"}
        return {"job_id": job["id"], "status": job["status"]}

    def _pins() -> dict:
        try:
            return load_pins(cfg.scenarios_dir)
        except (PinError, OSError) as exc:
            raise HTTPException(500, f"scenarios/mods.json cannot be used: {exc}") from None

    def _jobs() -> dict[str, dict]:
        """The newest download job of each mod, with what its worker is doing."""
        newest: dict[str, dict] = {}
        for job in db.list_jobs(limit=300):
            if job["kind"] == JOB:
                newest.setdefault(str(job["payload"].get("mod")), job)
        workers = db.get_worker_status().get("workers") or [] if newest else []
        phases = {w.get("current_job_id"): w.get("phase") for w in workers}
        return {
            name: {
                "id": job["id"],
                "status": job["status"],
                "phase": phases.get(job["id"]) or "",
                "waiting_for_worker": job["status"] == "queued" and not workers,
                "error": str(job.get("error") or "").partition(": ")[2],
            }
            for name, job in newest.items()
        }
