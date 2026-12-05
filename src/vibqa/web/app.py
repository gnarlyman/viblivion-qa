"""FastAPI backend + SSE live stream + static asset server for viblivion-qa."""

from __future__ import annotations

import asyncio
import json
import re
import threading
from collections import OrderedDict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel, Field

from vibqa import __version__
from vibqa.compare.orchestrator import (
    compute_compare_cache_key,
    get_cached_or_compare_runs,
    refresh_report_classifications,
)
from vibqa.config import AppConfig
from vibqa.db import (
    VALID_CLASSIFICATION_STATUSES,
    VALID_SCENARIO_STATUSES,
    Database,
)
from vibqa.doctor import run_doctor
from vibqa.sandbox import (
    PINNED_FILES,
    compute_retail_oracle_fingerprint,
    ini_overrides_dict,
    normalize_ini_overrides,
)
from vibqa.scenarios import load_scenario_index

STATIC_DIR = Path(__file__).resolve().parent / "static"
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
VALID_JOB_KINDS = (
    "doctor",
    "retail_capture",
    "viblivion_run",
    "scenario_ab_test",
    "compare_runs",
    "viblivion_build",
    "fetch_release",
)


class ScenarioStatusUpdate(BaseModel):
    status: str
    owner_note: str | None = None


class ClassifySignatureRequest(BaseModel):
    status: str
    max_delta: float | None = None
    note: str = ""
    pr_url: str = ""


class EnqueueJobRequest(BaseModel):
    kind: str
    payload: dict[str, Any] = Field(default_factory=dict)
    priority: int = 50


def create_app(cfg: AppConfig) -> FastAPI:
    """Construct the FastAPI application wired to cfg and its SQLite database."""
    cfg.ensure_runtime_dirs()
    db = Database(cfg.db_path)
    db.init_schema()
    entries = load_scenario_index(cfg.scenarios_dir)
    if entries:
        db.sync_scenarios_from_index(entries)

    oracle_fp_lock = threading.Lock()
    oracle_fp_cache: dict[str, Any] = {"sig": None, "val": None}
    cmp_cache_lock = threading.Lock()
    cmp_mem_cache: OrderedDict[tuple[int, int], tuple[dict[str, Any], dict[str, Any]]] = OrderedDict()
    art_cache_lock = threading.Lock()
    art_path_cache: dict[str, Path] = {}

    def _expected_oracle_fp() -> dict[str, Any]:
        sig_parts: list[tuple[str, int, int] | tuple[str, None, None]] = []
        for rel in PINNED_FILES:
            p = cfg.sandbox_config_dir.joinpath(*rel.split("/"))
            try:
                st = p.stat()
                sig_parts.append((rel, st.st_mtime_ns, st.st_size))
            except OSError:
                sig_parts.append((rel, None, None))
        sig = tuple(sig_parts)
        with oracle_fp_lock:
            if oracle_fp_cache["sig"] == sig and oracle_fp_cache["val"] is not None:
                return dict(oracle_fp_cache["val"])
        fp = compute_retail_oracle_fingerprint(
            cfg.sandbox_config_dir,
            width=640,
            height=480,
            ffdup=0,
            state_every=1,
        )
        with oracle_fp_lock:
            oracle_fp_cache["sig"] = sig
            oracle_fp_cache["val"] = fp
        return dict(fp)

    def _store_cmp_mem(pair: tuple[int, int], key: dict[str, Any], report: dict[str, Any]) -> None:
        with cmp_cache_lock:
            cmp_mem_cache[pair] = (key, report)
            cmp_mem_cache.move_to_end(pair)
            while len(cmp_mem_cache) > 48:
                cmp_mem_cache.popitem(last=False)

    def _resolve_artifact_path(sha256: str) -> Path:
        low = sha256.lower()
        if not SHA256_RE.fullmatch(low):
            raise HTTPException(status_code=400, detail="Invalid artifact sha256")
        with art_cache_lock:
            cached_path = art_path_cache.get(low)
        if cached_path is not None and cached_path.is_file():
            return cached_path

        art = db.get_artifact_by_sha(low)
        if art is None:
            raise HTTPException(status_code=404, detail="Artifact not found")

        root_resolved = cfg.artifacts_root.resolve()
        file_resolved = (root_resolved / art["rel_path"]).resolve()
        try:
            file_resolved.relative_to(root_resolved)
        except ValueError as exc:
            raise HTTPException(status_code=403, detail="Artifact path outside artifacts_root") from exc
        if not file_resolved.is_file():
            raise HTTPException(status_code=404, detail="Artifact file missing on disk")

        with art_cache_lock:
            if len(art_path_cache) > 2048:
                art_path_cache.clear()
            art_path_cache[low] = file_resolved
        return file_resolved

    def _ensure_thumb(sha256: str, src_path: Path) -> Path:
        low = sha256.lower()
        thumb_dir = cfg.artifacts_dir / "_thumbs"
        thumb_path = thumb_dir / f"{low}.jpg"
        if thumb_path.is_file():
            return thumb_path
        thumb_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = thumb_dir / f"{low}.{threading.get_ident()}.tmp.jpg"
        with Image.open(src_path) as im:
            rgb = im.convert("RGB")
            rgb.thumbnail((240, 180), Image.Resampling.LANCZOS)
            rgb.save(tmp_path, format="JPEG", quality=84, optimize=True)
        tmp_path.replace(thumb_path)
        return thumb_path

    warmup_stop = threading.Event()
    warmup_thread: threading.Thread | None = None

    def _warmup_worker(pairs: list[tuple[int, int]]) -> None:
        for base_id, cand_id in pairs:
            if warmup_stop.is_set():
                return
            try:
                report, key = get_cached_or_compare_runs(
                    cfg, db, base_id, cand_id, persist_observations=False
                )
                _store_cmp_mem((base_id, cand_id), key, report)
                for s in report.get("shots", []):
                    if warmup_stop.is_set():
                        return
                    for k in ("cand_sha256", "ref_sha256"):
                        sha = s.get(k)
                        if sha and SHA256_RE.fullmatch(str(sha).lower()):
                            try:
                                src = _resolve_artifact_path(str(sha))
                                _ensure_thumb(str(sha), src)
                            except Exception:
                                pass
            except Exception:
                continue

    @asynccontextmanager
    async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
        nonlocal warmup_thread
        try:
            cmps = db.list_comparisons(limit=40)["comparisons"]
            # Warm latest-per-scenario pairs first, then remaining historical pairs
            ordered = sorted(cmps, key=lambda c: (0 if c.get("is_latest_for_scenario") else 1))
            pairs = [
                (int(c["retail_run_id"]), int(c["viblivion_run_id"]))
                for c in ordered
                if not c.get("undiffed")
            ]
            if pairs:
                warmup_thread = threading.Thread(
                    target=_warmup_worker, args=(pairs,), name="vibqa-cmp-warmup", daemon=True
                )
                warmup_thread.start()
        except Exception:
            pass
        try:
            yield
        finally:
            warmup_stop.set()
            if warmup_thread is not None and warmup_thread.is_alive():
                warmup_thread.join(timeout=1.5)

    app = FastAPI(title="viblivion-qa", version=__version__, lifespan=_lifespan)
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.state.cfg = cfg
    app.state.db = db

    @app.get("/api/health")
    def api_health() -> dict[str, Any]:
        return {
            "ok": True,
            "version": __version__,
            "artifacts_root": str(cfg.artifacts_root),
            "web_port": cfg.web_port,
            "worker": db.get_worker_status(),
        }

    @app.get("/api/overview")
    def api_overview() -> dict[str, Any]:
        summary = db.overview_summary()
        summary["builds"] = db.list_builds(limit=8)
        summary["worker"] = db.get_worker_status()
        cmps = db.list_comparisons(limit=200, expected_oracle_fp=_expected_oracle_fp())
        latest_cmps = [c for c in cmps["comparisons"] if c["is_latest_for_scenario"]]
        latest_counts: dict[str, Any] = {
            "MATCH": 0,
            "INTENTIONAL": 0,
            "KNOWN_BUG": 0,
            "NEW_DIFF": 0,
            "REGRESSION": 0,
            "matched_comparisons": 0,
            "total_latest_comparisons": len(latest_cmps),
            "mean_headline_pct": None,
        }
        headline_vals: list[float] = []
        for c in latest_cmps:
            sc_counts = c.get("status_counts") or {}
            for k in ("MATCH", "INTENTIONAL", "KNOWN_BUG", "NEW_DIFF", "REGRESSION"):
                latest_counts[k] += int(sc_counts.get(k, 0))
            if not c["undiffed"] and c["total_checks"] > 0 and c["unmatched_count"] == 0:
                latest_counts["matched_comparisons"] += 1
            if c.get("headline_pct") is not None:
                headline_vals.append(float(c["headline_pct"]))
        if headline_vals:
            latest_counts["mean_headline_pct"] = round(sum(headline_vals) / len(headline_vals), 1)
        summary["running_comparisons"] = cmps["running"]
        summary["recent_comparisons"] = cmps["comparisons"][:12]
        summary["triage_comparisons"] = [c for c in latest_cmps if c["needs_triage_count"] > 0]
        summary["latest_ledger_counts"] = latest_counts
        return summary

    @app.get("/api/doctor")
    def api_doctor() -> dict[str, Any]:
        snap = db.latest_doctor_snapshot()
        if snap is not None:
            return snap
        rep = run_doctor(cfg)
        db.save_doctor_snapshot(rep["ok"], rep["checks"])
        return db.latest_doctor_snapshot() or rep

    @app.post("/api/doctor/refresh")
    async def api_doctor_refresh() -> dict[str, Any]:
        rep = await run_in_threadpool(run_doctor, cfg)
        await run_in_threadpool(db.save_doctor_snapshot, rep["ok"], rep["checks"])
        return db.latest_doctor_snapshot() or rep

    @app.get("/api/scenarios")
    def api_scenarios(
        status: str | None = None,
        subsystem: str | None = None,
        q: str | None = None,
    ) -> dict[str, Any]:
        items = db.list_scenarios(status=status, subsystem=subsystem)
        expected_fp = _expected_oracle_fp()
        latest_cmp_by_sc = {
            c["scenario_name"]: c
            for c in db.list_comparisons(limit=500, expected_oracle_fp=expected_fp)["comparisons"]
            if c["is_latest_for_scenario"]
        }
        latest_retail: dict[str, dict[str, Any]] = {}
        latest_vib: dict[str, dict[str, Any]] = {}
        latest_retail_ok: dict[str, dict[str, Any]] = {}
        latest_vib_ok: dict[str, dict[str, Any]] = {}
        for r in db.list_runs(limit=1000):
            target = latest_retail if r["engine_kind"] == "retail" else latest_vib
            target.setdefault(r["scenario_name"], r)
            if r["status"] == "ok":
                ok_target = latest_retail_ok if r["engine_kind"] == "retail" else latest_vib_ok
                ok_target.setdefault(r["scenario_name"], r)

        needle = (q or "").strip().lower()
        enriched: list[dict[str, Any]] = []
        for sc in items:
            if needle and needle not in sc["name"].lower() and needle not in sc["intent"].lower():
                continue
            sc_copy = dict(sc)
            r_ok = latest_retail_ok.get(sc["name"])
            v_ok = latest_vib_ok.get(sc["name"])
            sc_copy["latest_retail_run"] = latest_retail.get(sc["name"])
            sc_copy["latest_viblivion_run"] = latest_vib.get(sc["name"])
            sc_copy["latest_retail_ok_run"] = r_ok
            sc_copy["latest_viblivion_ok_run"] = v_ok
            sc_copy["retail_oracle_stale"] = bool(
                r_ok is not None and r_ok.get("summary", {}).get("oracle_fingerprint") != expected_fp
            )
            sc_copy["latest_comparison"] = latest_cmp_by_sc.get(sc["name"])
            enriched.append(sc_copy)

        subsystems = sorted({s["subsystem"] for s in db.list_scenarios()})
        return {"scenarios": enriched, "subsystems": subsystems, "total": len(enriched)}

    @app.get("/api/scenarios/{name}")
    def api_scenario_detail(name: str) -> dict[str, Any]:
        sc = db.get_scenario(name)
        if sc is None:
            raise HTTPException(status_code=404, detail=f"Scenario not found: {name}")
        script_path = cfg.scenarios_dir / "scripts" / f"{name}.txt"
        script_text = script_path.read_text(encoding="utf-8") if script_path.is_file() else ""
        runs = db.list_runs(scenario_name=name, limit=25)
        cmps = db.list_comparisons(
            scenario_name=name, limit=25, expected_oracle_fp=_expected_oracle_fp()
        )["comparisons"]
        return {"scenario": sc, "script_text": script_text, "runs": runs, "comparisons": cmps}

    @app.post("/api/scenarios/{name}/status")
    def api_scenario_status(name: str, body: ScenarioStatusUpdate) -> dict[str, Any]:
        if body.status not in VALID_SCENARIO_STATUSES:
            raise HTTPException(status_code=422, detail=f"Invalid status: {body.status}")
        try:
            updated = db.update_scenario_status(name, body.status, body.owner_note)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"scenario": updated}

    @app.get("/api/builds")
    def api_builds(limit: int = Query(default=100, ge=1, le=500)) -> dict[str, Any]:
        return {"builds": db.list_builds(limit=limit)}

    @app.get("/api/runs")
    def api_runs(
        scenario: str | None = None,
        engine_kind: str | None = None,
        limit: int = Query(default=100, ge=1, le=500),
    ) -> dict[str, Any]:
        return {"runs": db.list_runs(scenario_name=scenario, engine_kind=engine_kind, limit=limit)}

    @app.get("/api/runs/{run_id}")
    def api_run_detail(run_id: int) -> dict[str, Any]:
        run = db.get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail=f"Run not found: {run_id}")
        return run

    @app.get("/api/comparisons")
    def api_comparisons(
        scenario: str | None = None,
        limit: int = Query(default=100, ge=1, le=500),
        include_observations: bool = False,
        include_scenarios: bool = False,
        include_baseline: int | None = None,
        include_candidate: int | None = None,
    ) -> dict[str, Any]:
        pair = (
            (include_baseline, include_candidate)
            if (include_baseline is not None and include_candidate is not None)
            else None
        )
        return db.list_comparisons(
            scenario_name=scenario,
            limit=limit,
            expected_oracle_fp=_expected_oracle_fp(),
            include_observations=include_observations,
            include_pair=pair,
            include_scenarios=include_scenarios,
        )

    @app.get("/api/compare")
    async def api_compare(baseline_run_id: int, candidate_run_id: int) -> dict[str, Any]:
        base = db.get_run(baseline_run_id)
        cand = db.get_run(candidate_run_id)
        if base is None:
            raise HTTPException(status_code=404, detail=f"Run not found: {baseline_run_id}")
        if cand is None:
            raise HTTPException(status_code=404, detail=f"Run not found: {candidate_run_id}")
        if (
            base["engine_kind"] != "retail"
            or cand["engine_kind"] != "viblivion"
            or base["scenario_name"] != cand["scenario_name"]
        ):
            raise HTTPException(
                status_code=422,
                detail=(
                    "Comparisons must pair a Retail baseline (left) with a viblivion "
                    "candidate (right) for the same scenario."
                ),
            )
        pair = (baseline_run_id, candidate_run_id)
        expected_key = compute_compare_cache_key(cfg, base, cand)
        with cmp_cache_lock:
            mem_hit = cmp_mem_cache.get(pair)
            if mem_hit is not None and mem_hit[0] == expected_key:
                cmp_mem_cache.move_to_end(pair)
                return refresh_report_classifications(db, mem_hit[1])

        try:
            report, fresh_key = await run_in_threadpool(
                get_cached_or_compare_runs,
                cfg,
                db,
                baseline_run_id,
                candidate_run_id,
                persist_observations=False,
            )
            _store_cmp_mem(pair, fresh_key, report)
            return report
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/comparisons/{baseline_run_id}/{candidate_run_id}/recompute")
    async def api_recompute_comparison(baseline_run_id: int, candidate_run_id: int) -> dict[str, Any]:
        base = db.get_run(baseline_run_id)
        cand = db.get_run(candidate_run_id)
        if base is None:
            raise HTTPException(status_code=404, detail=f"Run not found: {baseline_run_id}")
        if cand is None:
            raise HTTPException(status_code=404, detail=f"Run not found: {candidate_run_id}")
        if (
            base["engine_kind"] != "retail"
            or cand["engine_kind"] != "viblivion"
            or base["scenario_name"] != cand["scenario_name"]
        ):
            raise HTTPException(
                status_code=422,
                detail=(
                    "Recompute requires Retail baseline (left) vs viblivion candidate (right) "
                    "for the same scenario."
                ),
            )
        report, fresh_key = await run_in_threadpool(
            get_cached_or_compare_runs,
            cfg,
            db,
            baseline_run_id,
            candidate_run_id,
            force_recompute=True,
            persist_observations=True,
        )
        _store_cmp_mem((baseline_run_id, candidate_run_id), fresh_key, report)
        return report

    @app.get("/api/ledger")
    def api_ledger(status: str | None = None, scenario: str | None = None) -> dict[str, Any]:
        if status and status not in VALID_CLASSIFICATION_STATUSES:
            raise HTTPException(status_code=422, detail=f"Invalid classification status: {status}")
        return {"entries": db.list_ledger(status=status, scenario_name=scenario)}

    @app.post("/api/ledger/{signature_id}/classify")
    def api_classify(signature_id: int, body: ClassifySignatureRequest) -> dict[str, Any]:
        if body.status not in VALID_CLASSIFICATION_STATUSES:
            raise HTTPException(status_code=422, detail=f"Invalid classification status: {body.status}")
        try:
            entry = db.classify_signature(
                signature_id,
                status=body.status,
                max_delta=body.max_delta,
                note=body.note,
                pr_url=body.pr_url,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"entry": entry}

    @app.get("/api/jobs")
    def api_jobs(limit: int = Query(default=100, ge=1, le=500)) -> dict[str, Any]:
        return {"jobs": db.list_jobs(limit=limit)}

    @app.get("/api/active")
    def api_active() -> dict[str, Any]:
        return {
            "active_runs": db.active_runs(),
            "jobs": db.list_jobs(limit=30),
            "worker": db.get_worker_status(),
        }

    @app.post("/api/jobs")
    def api_enqueue_job(body: EnqueueJobRequest) -> dict[str, Any]:
        if body.kind not in VALID_JOB_KINDS:
            raise HTTPException(status_code=422, detail=f"Unsupported job kind: {body.kind}")
        payload = dict(body.payload or {})
        if body.kind in ("retail_capture", "viblivion_run", "scenario_ab_test"):
            sc_name = str(payload.get("scenario", ""))
            if not db.get_scenario(sc_name):
                raise HTTPException(status_code=404, detail=f"Scenario not found: {sc_name}")

        if "harness_mode" in payload and payload["harness_mode"] is not None:
            hm = str(payload["harness_mode"]).strip().lower()
            if hm not in ("tier0", "shim"):
                raise HTTPException(
                    status_code=422,
                    detail=f"harness_mode must be 'tier0' or 'shim', got {payload['harness_mode']!r}",
                )
            if hm == "tier0":
                payload.pop("harness_mode", None)
                payload.pop("shim_fps", None)
            else:
                payload["harness_mode"] = hm
                payload.pop("parity_fps", None)

        if "shim_fps" in payload and payload["shim_fps"] is not None:
            raw_sfps = payload["shim_fps"]
            if isinstance(raw_sfps, bool):
                raise HTTPException(status_code=422, detail="shim_fps must be an integer 1..1000")
            try:
                sfps_val = int(raw_sfps)
            except (TypeError, ValueError) as exc:
                raise HTTPException(status_code=422, detail=f"Invalid shim_fps: {raw_sfps!r}") from exc
            if sfps_val < 1 or sfps_val > 1000:
                raise HTTPException(status_code=422, detail=f"shim_fps must be 1..1000, got {sfps_val}")
            if sfps_val == 60:
                payload.pop("shim_fps", None)
            else:
                payload["shim_fps"] = sfps_val

        if "parity_fps" in payload and payload["parity_fps"] is not None:
            raw_fps = payload["parity_fps"]
            if isinstance(raw_fps, bool):
                raise HTTPException(status_code=422, detail="parity_fps must be an integer 0..1000")
            try:
                fps_val = int(raw_fps)
            except (TypeError, ValueError) as exc:
                raise HTTPException(status_code=422, detail=f"Invalid parity_fps: {raw_fps!r}") from exc
            if fps_val < 0 or fps_val > 1000:
                raise HTTPException(status_code=422, detail=f"parity_fps must be 0..1000, got {fps_val}")
            if fps_val == 0:
                payload.pop("parity_fps", None)
            else:
                payload["parity_fps"] = fps_val

        if "ini_overrides" in payload:
            try:
                norm_ov = normalize_ini_overrides(payload["ini_overrides"])
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            if norm_ov:
                payload["ini_overrides"] = ini_overrides_dict(norm_ov)
            else:
                payload.pop("ini_overrides", None)

        job_id = db.enqueue_job(body.kind, payload, priority=body.priority)
        return {"job_id": job_id, "status": "queued"}

    @app.post("/api/jobs/{job_id}/cancel")
    def api_cancel_job(job_id: int) -> dict[str, Any]:
        ok = db.cancel_job(job_id)
        if not ok:
            raise HTTPException(status_code=404, detail=f"Job not cancellable or missing: {job_id}")
        return {"job_id": job_id, "status": "cancelled"}

    @app.get("/api/events")
    async def api_events(
        since_id: int | None = None,
        max_polls: int | None = Query(default=None, ge=1, le=1000),
    ) -> StreamingResponse:
        async def _stream() -> AsyncIterator[str]:
            last_id = (
                since_id
                if since_id is not None
                else await run_in_threadpool(db.max_event_id)
            )
            yield f"event: ready\ndata: {json.dumps({'last_id': last_id})}\n\n"
            polls = 0
            ticks_since_ping = 0
            while max_polls is None or polls < max_polls:
                polls += 1
                rows = await run_in_threadpool(db.fetch_events_since, last_id, 50)
                if rows:
                    for ev in rows:
                        last_id = int(ev["id"])
                        payload = json.dumps(ev)
                        yield f"id: {last_id}\nevent: {ev['topic']}\ndata: {payload}\n\n"
                    ticks_since_ping = 0
                else:
                    ticks_since_ping += 1
                    if ticks_since_ping >= 30:
                        yield ": keepalive\n\n"
                        ticks_since_ping = 0
                if max_polls is not None and polls >= max_polls:
                    break
                await asyncio.sleep(0.5)

        return StreamingResponse(
            _stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.get("/api/artifacts/{sha256}/thumb")
    async def api_artifact_thumb(sha256: str) -> FileResponse:
        file_resolved = _resolve_artifact_path(sha256)
        try:
            thumb_path = await run_in_threadpool(_ensure_thumb, sha256, file_resolved)
            return FileResponse(
                thumb_path,
                media_type="image/jpeg",
                headers={"Cache-Control": "public, max-age=31536000, immutable"},
            )
        except Exception:
            return FileResponse(
                file_resolved,
                headers={"Cache-Control": "public, max-age=31536000, immutable"},
            )

    @app.get("/api/artifacts/{sha256}")
    def api_artifact(sha256: str) -> FileResponse:
        file_resolved = _resolve_artifact_path(sha256)
        return FileResponse(
            file_resolved,
            headers={"Cache-Control": "public, max-age=31536000, immutable"},
        )

    @app.get("/")
    def serve_index() -> HTMLResponse:
        index_html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        return HTMLResponse(index_html, headers={"Cache-Control": "no-store"})

    class NoStoreStaticFiles(StaticFiles):
        async def get_response(self, path: str, scope: Any) -> Any:
            resp = await super().get_response(path, scope)
            resp.headers["Cache-Control"] = "no-store"
            return resp

    app.mount("/static", NoStoreStaticFiles(directory=str(STATIC_DIR)), name="static")
    return app
