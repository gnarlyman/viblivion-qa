"""FastAPI backend + SSE live stream + static asset server for viblivion-qa."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import threading
from collections import OrderedDict
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel, Field

from vibqa import __version__
from vibqa.compare.gpu_profiles import VALID_GPU_PROFILES
from vibqa.compare.orchestrator import (
    ModMismatchError,
    WeatherSyncMismatchError,
    classify_build_pair_scenario,
    compute_compare_cache_key,
    compute_retail_delta,
    extract_direct_compare_metrics,
    find_matching_vib_run,
    find_retail_comparison_summary,
    get_build_by_id,
    get_cached_or_compare_runs,
    read_cached_compare_report,
    refresh_report_classifications,
    run_shim_dll_key,
    validate_mod_match,
    validate_weather_sync_match,
)
from vibqa.config import AppConfig
from vibqa.db import (
    VALID_CLASSIFICATION_STATUSES,
    VALID_SCENARIO_STATUSES,
    Database,
)
from vibqa.doctor import run_doctor
from vibqa.net import keep_listening
from vibqa.perf import find_regressions, perf_rows, run_fps
from vibqa.runners.viblivion_runner import register_viblivion_exe
from vibqa.sandbox import (
    PINNED_FILES,
    compute_retail_oracle_fingerprint,
    ini_overrides_dict,
    is_retail_oracle_stale,
    normalize_ini_overrides,
)
from vibqa.scenarios import load_scenario_index, scenario_manifest_snapshot
from vibqa.web.ai import register_ai_routes
from vibqa.web.ai_start import register_start_routes
from vibqa.web.ai_video import register_video_routes
from vibqa.web.comparison_history import ComparisonHistory
from vibqa.web.disks import disk_usage
from vibqa.web.metrics import WebUiMetrics, WebUiMiddleware, storage_health
from vibqa.web.mods import register_mods_routes
from vibqa.web.motion import register_motion_routes
from vibqa.web.ops import register_ops_routes
from vibqa.web.provider_settings import register_provider_routes
from vibqa.web.twitch_settings import register_twitch_routes

STATIC_DIR = Path(__file__).resolve().parent / "static"
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
# H-127: how often the server cancels 'running' runs whose owner process is gone.
ORPHAN_REAP_INTERVAL_S = 60.0
VALID_JOB_KINDS = (
    "doctor",
    "retail_capture",
    "viblivion_run",
    "scenario_ab_test",
    "compare_runs",
    "viblivion_build",
    "fetch_release",
)


def _json_default(o: Any) -> Any:
    if isinstance(o, Path):
        return str(o)
    if isinstance(o, datetime):
        return o.isoformat()
    if isinstance(o, (set, frozenset)):
        return list(o)
    raise TypeError(f"Object of type {type(o).__name__} is not JSON serializable")


def _json(data: Any) -> Response:
    """JSON response without FastAPI's jsonable_encoder walk (about 5x the cost of json.dumps
    on the large run/comparison lists). Same encoding as Starlette's JSONResponse."""
    body = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"), default=_json_default)
    return Response(body.encode("utf-8"), media_type="application/json")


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


class RegisterBuildRequest(BaseModel):
    exe_path: str
    label: str = ""


def _event_frames(db: Database, last_id: int) -> tuple[int, list[str]]:
    """Fold each message into its last event, preserving the order of everything else."""
    events = db.fetch_events_since(last_id, 80)
    latest = {}
    superseded = set()
    for event in events:
        last_id = max(last_id, event["id"])
        if event["topic"] != "ops_chat_delta":
            continue
        payload = event["payload"]
        msg = payload.get("message")
        if not isinstance(msg, dict) or "lead_id" not in msg or "id" not in msg:
            continue
        key = msg["lead_id"], msg["id"]
        if previous := latest.get(key):
            superseded.add(previous["id"])
            if msg.get("partial") and msg.get("status", "streaming") == "streaming":
                payload["message"] = previous["payload"]["message"] | msg
        latest[key] = event
    return last_id, [
        f"id: {ev['id']}\nevent: {ev['topic']}\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n"
        for ev in events if ev["id"] not in superseded
    ]


def create_app(cfg: AppConfig) -> FastAPI:
    """Construct the FastAPI application wired to cfg and its SQLite database."""
    cfg.ensure_runtime_dirs()
    db = Database(cfg.db_path)
    db.init_schema()
    comparison_history = ComparisonHistory(cfg, db)
    metrics = WebUiMetrics()
    entries = load_scenario_index(cfg.scenarios_dir)
    if entries:
        db.sync_scenarios_from_index(entries)

    oracle_fp_lock = threading.Lock()
    oracle_fp_cache: dict[str, Any] = {"sig": None, "val": None}
    cmp_cache_lock = threading.Lock()
    cmp_mem_cache: OrderedDict[tuple[int, int], tuple[dict[str, Any], dict[str, Any]]] = OrderedDict()
    art_cache_lock = threading.Lock()
    art_path_cache: dict[str, Path] = {}

    inputs_fp_lock = threading.Lock()
    inputs_fp_cache: dict[str, tuple[Any, dict[str, Any]]] = {}

    def _stat_sig(p: Path) -> tuple[int, int] | None:
        try:
            st = p.stat()
        except OSError:
            return None
        return (st.st_mtime_ns, st.st_size)

    def _shared_inputs_sig() -> tuple[Any, ...]:
        """Stats of every file capture_inputs_fingerprint reads besides the scenario's own script."""
        from vibqa.runners.retail_oracle import STANDIN_DLLS

        paths = [cfg.scenarios_dir / name for name in ("index.json", "save_checkpoints.json", "mods.json")]
        paths += [cfg.standins_dir / dll for dll in STANDIN_DLLS]
        return (int(getattr(cfg, "retail_frame_ms", 16)), *(_stat_sig(p) for p in paths))

    def _inputs_fp(name: str, shared_sig: tuple[Any, ...]) -> dict[str, Any]:
        """capture_inputs_fingerprint, memoized on the stats of the files it reads (~1.4 ms per call)."""
        from vibqa.runners.retail_oracle import capture_inputs_fingerprint

        sig = (shared_sig, _stat_sig(cfg.scenarios_dir / "scripts" / f"{name}.txt"))
        with inputs_fp_lock:
            hit = inputs_fp_cache.get(name)
        if hit is not None and hit[0] == sig:
            return hit[1]
        fp = capture_inputs_fingerprint(cfg, name)
        with inputs_fp_lock:
            inputs_fp_cache[name] = (sig, fp)
        return fp

    def _golden_ok() -> Callable[[dict[str, Any]], bool]:
        """Predicate: may this finished Retail run be a golden now? (current inputs, H-33/H-40/H-44)"""
        from vibqa.runners.retail_oracle import retail_inputs_current

        shared = _shared_inputs_sig()

        def ok(run: dict[str, Any]) -> bool:
            name = str(run.get("scenario_name") or "")
            return retail_inputs_current(cfg, run, _inputs_fp(name, shared))

        return ok

    def _cmp_cache_token(expected_fp: dict[str, Any]) -> str:
        """Changes whenever _golden_ok() or the expected oracle fingerprint could decide differently."""
        scripts: list[tuple[str, int, int]] = []
        try:
            with os.scandir(cfg.scenarios_dir / "scripts") as it:
                for e in it:
                    if e.name.endswith(".txt"):
                        st = e.stat()
                        scripts.append((e.name, st.st_mtime_ns, st.st_size))
        except OSError:
            pass
        scripts.sort()
        blob = json.dumps([expected_fp, repr(_shared_inputs_sig()), scripts], sort_keys=True, default=str)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    @scenario_manifest_snapshot()
    def _list_comparisons(**kw: Any) -> dict[str, Any]:
        """db.list_comparisons with the WebUI's golden predicate and the cross-request cache."""
        expected_fp = _expected_oracle_fp()
        return db.list_comparisons(
            expected_oracle_fp=expected_fp,
            golden_ok=_golden_ok(),
            cache_token=_cmp_cache_token(expected_fp),
            **kw,
        )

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

        root_abs = Path(os.path.abspath(cfg.artifacts_root))
        cand_abs = Path(os.path.abspath(root_abs / art["rel_path"]))
        try:
            cand_abs.relative_to(root_abs)
        except ValueError as exc:
            raise HTTPException(status_code=403, detail="Artifact path outside artifacts_root") from exc
        file_resolved = cand_abs.resolve()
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

    def _warmup_worker() -> None:
        # Use exactly the index served to Board and Runs. Keep the server
        # responsive while the first queries populate the shared caches.
        try:
            _list_comparisons(limit=500)
            if warmup_stop.is_set():
                return
            comparison_history.completed([], oracle=_expected_oracle_fp())
        except Exception:
            return
        # Leave report generation to the selected pair. Running comparators for
        # every scenario at startup competed with requests and evicted the
        # newest reports from the 48-entry memory cache before they were used.

    reaper_stop = threading.Event()
    reaper_thread: threading.Thread | None = None

    def _reap_orphans() -> None:
        """H-127: cancel 'running' runs whose owner process died (cheap: one SELECT when none run)."""
        try:
            db.reap_orphaned_runs()
        except Exception:
            pass

    def _reaper_worker() -> None:
        while not reaper_stop.wait(ORPHAN_REAP_INTERVAL_S):
            _reap_orphans()

    @asynccontextmanager
    async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
        nonlocal warmup_thread, reaper_thread
        keep_listening(asyncio.get_running_loop())
        await run_in_threadpool(_reap_orphans)
        reaper_thread = threading.Thread(target=_reaper_worker, name="vibqa-run-reaper", daemon=True)
        reaper_thread.start()
        warmup_thread = threading.Thread(target=_warmup_worker, name="vibqa-cmp-warmup", daemon=True)
        warmup_thread.start()
        drain_stop = threading.Event()
        drain_thread = threading.Thread(
            target=db.drain_old_events, args=(drain_stop,), name="vibqa-event-retention", daemon=True
        )
        drain_thread.start()
        monitor = asyncio.create_task(metrics.monitor(), name="webui-loop-lag")
        try:
            yield
        finally:
            warmup_stop.set()
            reaper_stop.set()
            drain_stop.set()
            monitor.cancel()
            with suppress(asyncio.CancelledError):
                await monitor
            await run_in_threadpool(drain_thread.join, timeout=1.5)
            if warmup_thread is not None and warmup_thread.is_alive():
                warmup_thread.join(timeout=1.5)

    app = FastAPI(title="viblivion-qa", version=__version__, lifespan=_lifespan)
    # Compression runs on the event loop. Favor a quick pass on large lists and reports.
    app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=2)
    app.add_middleware(WebUiMiddleware, metrics=metrics)
    app.state.webui_metrics = metrics
    app.state.cfg = cfg
    app.state.db = db
    register_motion_routes(app, cfg.artifacts_root)
    register_ai_routes(app, cfg.artifacts_root, max_total_games=int(cfg.play.max_total_games),
                       master=cfg.game_dir / "Data" / "Oblivion.esm" if cfg.game_dir else None)
    register_start_routes(app, cfg, db)
    register_provider_routes(app, cfg, db)
    register_video_routes(app, cfg.artifacts_root)
    register_twitch_routes(app, cfg.artifacts_root)
    register_mods_routes(app, cfg, db)
    register_ops_routes(app, cfg, db)

    def _ui_version() -> str:
        files = sorted(
            (path.relative_to(STATIC_DIR).as_posix(), _stat_sig(path))
            for path in STATIC_DIR.rglob("*")
            if path.suffix in {".html", ".js", ".css"}
        )
        return hashlib.blake2s(repr(files).encode(), digest_size=12).hexdigest()

    @app.get("/api/perf/webui")
    def api_webui_metrics() -> dict[str, Any]:
        return metrics.snapshot(storage_health(cfg))

    @app.post("/api/perf/webui/reset")
    def reset_webui_metrics() -> dict[str, bool]:
        metrics.reset()
        return {"ok": True}

    @app.get("/api/health")
    def api_health() -> dict[str, Any]:
        return {
            "ok": True,
            "version": __version__,
            "ui_version": _ui_version(),
            "artifacts_root": str(cfg.artifacts_root),
            "web_port": cfg.web_port,
            "worker": db.get_worker_status(),
        }

    @app.get("/api/overview")
    def api_overview() -> Response:
        summary = db.overview_summary()
        summary["builds"] = db.list_builds(limit=8)
        summary["worker"] = db.get_worker_status()
        cmps = _list_comparisons(limit=48)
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
        return _json(summary)

    app.get("/api/doctor/disks")(disk_usage)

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
        compact: bool = False,
        choices: bool = False,
    ) -> Response:
        items = db.list_scenarios(status=status, subsystem=subsystem)
        needle = (q or "").strip().lower()
        if choices:
            return _json({"scenarios": [
                {"name": sc["name"], "subsystem": sc["subsystem"]} for sc in items
                if not needle or needle in sc["name"].lower() or needle in sc["intent"].lower()
            ]})
        expected_fp = _expected_oracle_fp()
        latest_cmp_by_sc = {
            c["scenario_name"]: c
            for c in _list_comparisons(limit=500)["comparisons"]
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
            sc_copy["retail_oracle_stale"] = (
                is_retail_oracle_stale(r_ok.get("summary", {}).get("oracle_fingerprint"), expected_fp)
                if r_ok is not None
                else False
            )
            sc_copy["latest_comparison"] = latest_cmp_by_sc.get(sc["name"])
            if compact:
                for key in (
                    "latest_retail_run", "latest_viblivion_run",
                    "latest_retail_ok_run", "latest_viblivion_ok_run",
                ):
                    if run := sc_copy[key]:
                        sc_copy[key] = {"id": run["id"], "status": run["status"]}
                if cmp := sc_copy["latest_comparison"]:
                    sc_copy["latest_comparison"] = _comparison_card(cmp)
            enriched.append(sc_copy)

        subsystems = sorted({s["subsystem"] for s in db.list_scenarios()})
        return _json({"scenarios": enriched, "subsystems": subsystems, "total": len(enriched)})

    @app.get("/api/scenarios/{name}")
    def api_scenario_detail(name: str) -> Response:
        sc = db.get_scenario(name)
        if sc is None:
            raise HTTPException(status_code=404, detail=f"Scenario not found: {name}")
        script_path = cfg.scenarios_dir / "scripts" / f"{name}.txt"
        script_text = script_path.read_text(encoding="utf-8") if script_path.is_file() else ""
        runs = db.list_runs(scenario_name=name, limit=25)
        cmps = _list_comparisons(scenario_name=name, limit=25)["comparisons"]
        return _json({"scenario": sc, "script_text": script_text, "runs": runs, "comparisons": cmps})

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
    def api_builds(limit: int = Query(default=100, ge=1, le=500), compact: bool = False) -> Response:
        builds = db.list_builds(limit=limit)
        if compact:
            for build in builds:
                build.pop("meta", None)
                audit = build.get("pe_audit") or {}
                build["pe_audit"] = {k: audit[k] for k in ("ok", "delay_imports") if k in audit}
        return _json({"builds": builds})

    @app.post("/api/builds/register")
    async def api_builds_register(body: RegisterBuildRequest) -> dict[str, Any]:
        raw_exe = body.exe_path.strip().strip('"')
        if not raw_exe:
            raise HTTPException(status_code=422, detail="exe_path is required")
        try:
            return await run_in_threadpool(
                register_viblivion_exe,
                cfg,
                db,
                Path(raw_exe),
                label=body.label.strip(),
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/builds/compare")
    def api_builds_compare(
        baseline_build_id: int,
        candidate_build_id: int,
        scenarios: str = "",
    ) -> dict[str, Any]:
        build_a = get_build_by_id(db, baseline_build_id)
        if build_a is None:
            raise HTTPException(status_code=404, detail=f"Build not found: {baseline_build_id}")
        build_b = get_build_by_id(db, candidate_build_id)
        if build_b is None:
            raise HTTPException(status_code=404, detail=f"Build not found: {candidate_build_id}")
        if build_a["engine_kind"] != "viblivion":
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Baseline build #{baseline_build_id} must have engine_kind='viblivion', "
                    f"got {build_a['engine_kind']!r}"
                ),
            )
        if build_b["engine_kind"] != "viblivion":
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Candidate build #{candidate_build_id} must have engine_kind='viblivion', "
                    f"got {build_b['engine_kind']!r}"
                ),
            )

        all_confirmed = db.list_scenarios(status="confirmed")
        by_name = {s["name"]: s for s in all_confirmed}
        if scenarios.strip():
            req_names = [n.strip() for n in scenarios.split(",") if n.strip()]
            sc_list: list[dict[str, Any]] = []
            for req in req_names:
                sc_obj = by_name.get(req) or db.get_scenario(req)
                if sc_obj is None:
                    raise HTTPException(status_code=404, detail=f"Scenario not found: {req}")
                sc_list.append(sc_obj)
        else:
            sc_list = sorted(all_confirmed, key=lambda s: (int(s["exit_frame"]), str(s["name"])))

        counts: dict[str, int] = {
            "IDENTICAL": 0,
            "IMPROVED_VS_RETAIL": 0,
            "REGRESSED_VS_RETAIL": 0,
            "CRASH_FIXED": 0,
            "NEW_CRASH": 0,
            "BOTH_FAILED": 0,
            "MISSING_RUNS": 0,
            "CHANGED": 0,
            "UNDIFFED": 0,
        }
        items: list[dict[str, Any]] = []
        for sc in sc_list:
            sc_name = str(sc["name"])
            run_b = find_matching_vib_run(
                db,
                sc_name,
                build_id=candidate_build_id,
                harness_mode=None,
                shim_fps=None,
                parity_fps=None,
                ini_ov_dict=None,
                weather_sync=None,
                force_high_va=None,
                load_pause=None,
                guard_heap=None,
                gpu_profile=None,
                include_failed=True,
                retail_clock=None,
                shim_dll_sha=None,
                drain_workers=None,
            )
            run_a: dict[str, Any] | None = None
            if run_b is not None:
                rb_sum = run_b.get("summary") or {}
                rb_mode = str(rb_sum.get("harness_mode") or "tier0")
                rb_ws = bool(rb_sum.get("weather_sync", False))
                run_a = find_matching_vib_run(
                    db,
                    sc_name,
                    build_id=baseline_build_id,
                    harness_mode=rb_mode,
                    shim_fps=int(rb_sum.get("shim_fps") or 60) if rb_mode == "shim" else None,
                    parity_fps=int(rb_sum.get("parity_fps") or 0) if rb_mode == "tier0" else None,
                    ini_ov_dict=dict(rb_sum.get("ini_overrides") or {}),
                    weather_sync=rb_ws,
                    force_high_va=bool(rb_sum.get("force_high_va", False)),
                    load_pause=bool(rb_sum.get("load_pause", False)),
                    guard_heap=int(rb_sum.get("guard_heap") or 0),
                    gpu_profile=str(rb_sum.get("gpu_profile") or "default"),
                    include_failed=True,
                    retail_clock=bool(rb_sum.get("retail_clock", False)),
                    shim_dll_sha=run_shim_dll_key(rb_sum),
                    headless=bool(rb_sum.get("headless", False)),
                    preworld_sync=str(rb_sum.get("h121_preworld_sync") or ""),
                    drain_workers=bool(rb_sum.get("drain_workers", False)),
                    mods=dict(rb_sum.get("mod_inputs") or {}),
                )
                if run_a is None:
                    run_a = find_matching_vib_run(
                        db,
                        sc_name,
                        build_id=baseline_build_id,
                        harness_mode=rb_mode,
                        shim_fps=None,
                        parity_fps=None,
                        ini_ov_dict=None,
                        weather_sync=rb_ws,
                        force_high_va=None,
                        load_pause=None,
                        guard_heap=None,
                        gpu_profile=None,
                        include_failed=True,
                        retail_clock=None,
                        shim_dll_sha=None,
                        drain_workers=None,
                    )
            if run_a is None:
                run_a = find_matching_vib_run(
                    db,
                    sc_name,
                    build_id=baseline_build_id,
                    harness_mode=None,
                    shim_fps=None,
                    parity_fps=None,
                    ini_ov_dict=None,
                    weather_sync=None,
                    force_high_va=None,
                    load_pause=None,
                    guard_heap=None,
                    gpu_profile=None,
                    include_failed=True,
                    retail_clock=None,
                    shim_dll_sha=None,
                    drain_workers=None,
                )

            run_a_id = int(run_a["id"]) if run_a is not None else None
            run_b_id = int(run_b["id"]) if run_b is not None else None
            ra_sum = (run_a.get("summary") or {}) if run_a is not None else {}
            rb_sum = (run_b.get("summary") or {}) if run_b is not None else {}
            ra_mode = str(ra_sum.get("harness_mode") or "tier0") if run_a is not None else None
            rb_mode = str(rb_sum.get("harness_mode") or "tier0") if run_b is not None else None

            cached_report: dict[str, Any] | None = None
            direct_diff_dir: str | None = None
            if (
                run_a is not None
                and run_b is not None
                and run_a.get("status") == "ok"
                and run_b.get("status") == "ok"
                and run_a_id is not None
                and run_b_id is not None
            ):
                cached_report = read_cached_compare_report(cfg, run_a_id, run_b_id)
                if cached_report is not None:
                    direct_diff_dir = str(cfg.artifacts_dir / f"cmp_{run_a_id}_{run_b_id}")

            retail_a = find_retail_comparison_summary(
                db,
                sc_name,
                build_id=baseline_build_id,
                run_id=run_a_id,
                harness_mode=ra_mode,
                shim_fps=int(ra_sum.get("shim_fps") or 60) if ra_mode == "shim" else None,
                parity_fps=int(ra_sum.get("parity_fps") or 0) if ra_mode == "tier0" else None,
                weather_sync=bool(ra_sum.get("weather_sync", False)) if run_a is not None else None,
            )
            retail_b = find_retail_comparison_summary(
                db,
                sc_name,
                build_id=candidate_build_id,
                run_id=run_b_id,
                harness_mode=rb_mode,
                shim_fps=int(rb_sum.get("shim_fps") or 60) if rb_mode == "shim" else None,
                parity_fps=int(rb_sum.get("parity_fps") or 0) if rb_mode == "tier0" else None,
                weather_sync=bool(rb_sum.get("weather_sync", False)) if run_b is not None else None,
            )
            retail_delta = compute_retail_delta(retail_a, retail_b)
            status, direct_metrics = classify_build_pair_scenario(
                run_a=run_a,
                run_b=run_b,
                direct_report=cached_report,
                retail_delta=retail_delta,
                allow_undiffed=True,
            )
            counts[status] = counts.get(status, 0) + 1
            direct_scorecard = cached_report.get("scorecard") if cached_report is not None else None
            direct_summary = (
                direct_metrics
                if direct_metrics is not None
                else (
                    extract_direct_compare_metrics(cached_report)
                    if cached_report is not None
                    else None
                )
            )
            items.append(
                {
                    "scenario_name": sc_name,
                    "subsystem": sc.get("subsystem", ""),
                    "exit_frame": sc.get("exit_frame"),
                    "status": status,
                    "run_a": run_a,
                    "run_b": run_b,
                    "run_a_id": run_a_id,
                    "run_b_id": run_b_id,
                    "direct_compare_cached": cached_report is not None,
                    "direct_diff_dir": direct_diff_dir,
                    "direct_scorecard": direct_scorecard,
                    "direct_summary": direct_summary,
                    "retail_a": retail_a,
                    "retail_b": retail_b,
                    "retail_delta": retail_delta,
                }
            )

        return {
            "baseline_build_id": baseline_build_id,
            "candidate_build_id": candidate_build_id,
            "baseline_build": build_a,
            "candidate_build": build_b,
            "counts": counts,
            "total_scenarios": len(items),
            "scenarios": items,
        }

    @app.get("/api/runs")
    @scenario_manifest_snapshot()
    def api_runs(
        scenario: str | None = None,
        engine_kind: str | None = None,
        limit: int = Query(default=100, ge=1, le=500),
        compact: bool = False,
        thumbs: bool = False,
        goldens: bool = False,
    ) -> Response:
        runs = db.list_runs(scenario_name=scenario, engine_kind=engine_kind, limit=limit)
        # Whether each finished Retail capture can serve as a golden now (current script, stand-ins
        # and frame sleep). Captures that cannot are never compared, so the Board must not call them
        # "not compared yet".
        if not compact or goldens:
            golden_ok = _golden_ok()
            for r in runs:
                if r.get("engine_kind") == "retail" and r.get("status") == "ok":
                    r["golden_current"] = golden_ok(r)
        if compact:
            for run in runs:
                summary = run.get("summary") or {}
                run["summary"] = {k: summary[k] for k in (
                    "weather_sync", "render_devtype", "ini_overrides", "shots_captured", "shots_expected",
                    "console_errors", "orphaned", "saves_captured", "fps", "wall_seconds", "throughput",
                ) if k in summary}
                run.pop("artifact_dir", None)
        if thumbs:
            shots = db.last_shots([r["id"] for r in runs])
            for run in runs:
                run["thumb_sha"] = shots.get(run["id"])
        return _json({"runs": runs})

    perf_lock = threading.Lock()
    perf_cache: tuple[tuple[Any, ...], list[dict[str, Any]]] | None = None

    @app.get("/api/perf")
    def api_perf(
        scenario: str | None = None,
        engine: str | None = None,
        drop_pct: float = Query(default=15.0, ge=1.0, le=90.0),
        limit: int = Query(default=3000, ge=1, le=20000),
    ) -> Response:
        """Real fps per finished run with its concurrency, plus suspected regressions (H-42)."""
        nonlocal perf_cache
        with perf_lock:
            # Include writes to finished-run throughput, even when no run ID
            # or status changed. SQLite may have committed to the WAL only.
            key = (
                db.data_fingerprint(), _stat_sig(db.db_path), _stat_sig(Path(str(db.db_path) + "-wal")),
                scenario, engine, limit,
            )
            if perf_cache is None or perf_cache[0] != key:
                all_runs = db.run_perf_rows()
                # Concurrency needs every overlapping span, but only displayed
                # rows need their own mean and peak calculated.
                sel = [
                    r for r in all_runs
                    if (scenario is None or r["scenario_name"] == scenario)
                    and (engine is None or r["engine_kind"] == engine)
                    and r.get("status") == "ok" and run_fps(r)
                ][-limit:]
                builds = {int(b["id"]): b for b in db.list_builds(limit=1000)}
                perf_cache = key, perf_rows(sel, all_runs, builds)
            rows = perf_cache[1]
        regressions = find_regressions(rows, drop_pct=drop_pct)
        return _json({"rows": rows, "regressions": regressions, "drop_pct": drop_pct})

    @app.get("/api/runs/{run_id}")
    def api_run_detail(run_id: int) -> Response:
        run = db.get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail=f"Run not found: {run_id}")
        return _json(run)

    def _comparison_card(c: dict[str, Any]) -> dict[str, Any]:
        # Never prune the cached object itself. Detailed reports and older API
        # clients still receive every field.
        card = {k: v for k, v in c.items() if k not in ("tracks", "retail_run", "verdict_counts")}
        if "observations" in c:
            # The annotations table uses the headline metric and summary.
            # Box geometry and per-region metrics live in the full report.
            skip = {"boxes", "scene_match_pct", "hud_match_pct", "shift_compensated_match_pct"}
            card["observations"] = [
                {k: v for k, v in obs.items() if k not in skip and v is not None and v != ""}
                for obs in c["observations"]
            ]
        return card

    @app.get("/api/comparisons")
    def api_comparisons(
        scenario: str | None = None,
        limit: int = Query(default=100, ge=1, le=500),
        include_observations: bool = False,
        include_scenarios: bool = False,
        include_baseline: int | None = None,
        include_candidate: int | None = None,
        history: bool = False,
        history_version: str | None = None,
        compact: bool = False,
        running_only: bool = False,
    ) -> Response:
        if running_only:
            return _json(db.list_comparisons(scenario_name=scenario, running_only=True))
        if history:
            # Compare needs the complete history of each scenario. Other views use the
            # limited Retail index, including suggestions that have no saved report yet.
            if compact:
                data = db.list_comparisons(running_only=True, include_scenarios=include_scenarios)
                entries, version = comparison_history.completed_with_version([], oracle=_expected_oracle_fp())
            else:
                data = _list_comparisons(limit=None, include_scenarios=include_scenarios)
                entries, version = comparison_history.completed_with_version(data.pop("comparisons"))
            if scenario:
                entries = [c for c in entries if c["scenario_name"] == scenario]
                data["running"] = [r for r in data["running"] if r["scenario_name"] == scenario]
                version = comparison_history.version(entries)
            data["history_version"] = version
            if history_version == data["history_version"]:
                return _json({"history_version": history_version, "running": data["running"]})
            data["comparisons"] = entries
            return _json(data)
        pair = (
            (include_baseline, include_candidate)
            if (include_baseline is not None and include_candidate is not None)
            else None
        )
        data = _list_comparisons(
            scenario_name=scenario,
            limit=limit,
            include_observations=include_observations,
            include_pair=pair,
            include_scenarios=include_scenarios,
        )
        if compact:
            data["comparisons"] = [_comparison_card(c) for c in data["comparisons"]]
        return _json(data)

    def _validate_compare_pair(
        base: dict[str, Any],
        cand: dict[str, Any],
        *,
        action: str = "Comparisons",
        allow_weather_sync_mismatch: bool = False,
    ) -> None:
        if base["scenario_name"] != cand["scenario_name"]:
            raise HTTPException(
                status_code=422,
                detail=f"{action} must pair runs for the same scenario.",
            )
        is_retail_vs_vib = (
            base["engine_kind"] == "retail" and cand["engine_kind"] == "viblivion"
        )
        is_vib_vs_vib = (
            base["engine_kind"] == "viblivion"
            and cand["engine_kind"] == "viblivion"
            and int(base["id"]) != int(cand["id"])
        )
        if not (is_retail_vs_vib or is_vib_vs_vib):
            raise HTTPException(
                status_code=422,
                detail=(
                    f"{action} must pair a Retail baseline (left) with a viblivion candidate "
                    "(right), or two distinct viblivion runs for the same scenario."
                ),
            )
        try:
            validate_weather_sync_match(
                base, cand, allow_mismatch=allow_weather_sync_mismatch
            )
            validate_mod_match(base, cand)
        except (ModMismatchError, WeatherSyncMismatchError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/compare")
    def api_compare(
        baseline_run_id: int,
        candidate_run_id: int,
        allow_weather_sync_mismatch: bool = False,
    ) -> Response:
        base = db.get_run(baseline_run_id)
        cand = db.get_run(candidate_run_id)
        if base is None:
            raise HTTPException(status_code=404, detail=f"Run not found: {baseline_run_id}")
        if cand is None:
            raise HTTPException(status_code=404, detail=f"Run not found: {candidate_run_id}")
        _validate_compare_pair(
            base,
            cand,
            action="Comparisons",
            allow_weather_sync_mismatch=allow_weather_sync_mismatch,
        )
        pair = (baseline_run_id, candidate_run_id)
        expected_key = compute_compare_cache_key(cfg, base, cand)
        with cmp_cache_lock:
            mem_hit = cmp_mem_cache.get(pair)
            if mem_hit is not None and mem_hit[0] == expected_key:
                cmp_mem_cache.move_to_end(pair)
            else:
                mem_hit = None
        if mem_hit:
            return _json(refresh_report_classifications(db, mem_hit[1]))

        try:
            report, fresh_key = get_cached_or_compare_runs(
                cfg,
                db,
                baseline_run_id,
                candidate_run_id,
                persist_observations=False,
                allow_weather_sync_mismatch=allow_weather_sync_mismatch,
            )
            _store_cmp_mem(pair, fresh_key, report)
            return _json(report)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except WeatherSyncMismatchError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/comparisons/{baseline_run_id}/{candidate_run_id}/recompute")
    async def api_recompute_comparison(
        baseline_run_id: int,
        candidate_run_id: int,
        allow_weather_sync_mismatch: bool = False,
    ) -> dict[str, Any]:
        base = db.get_run(baseline_run_id)
        cand = db.get_run(candidate_run_id)
        if base is None:
            raise HTTPException(status_code=404, detail=f"Run not found: {baseline_run_id}")
        if cand is None:
            raise HTTPException(status_code=404, detail=f"Run not found: {candidate_run_id}")
        _validate_compare_pair(
            base,
            cand,
            action="Recompute",
            allow_weather_sync_mismatch=allow_weather_sync_mismatch,
        )
        is_cross_engine = base["engine_kind"] != cand["engine_kind"]
        report, fresh_key = await run_in_threadpool(
            get_cached_or_compare_runs,
            cfg,
            db,
            baseline_run_id,
            candidate_run_id,
            force_recompute=True,
            persist_observations=is_cross_engine,
            allow_weather_sync_mismatch=allow_weather_sync_mismatch,
        )
        _store_cmp_mem((baseline_run_id, candidate_run_id), fresh_key, report)
        return report

    @app.get("/api/ledger")
    def api_ledger(status: str | None = None, scenario: str | None = None) -> Response:
        if status and status not in VALID_CLASSIFICATION_STATUSES:
            raise HTTPException(status_code=422, detail=f"Invalid classification status: {status}")
        return _json({"entries": db.list_ledger(status=status, scenario_name=scenario)})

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

    @app.get("/api/batches")
    def api_batches(
        limit: int = Query(default=20, ge=1, le=200),
        hours: int = Query(default=24, ge=1, le=24 * 30),
    ) -> dict[str, Any]:
        """CLI batches (sweep / compare-builds) plus real activity totals for the Queue page (H-32)."""
        since = (datetime.now(UTC) - timedelta(hours=hours)).replace(microsecond=0).isoformat()
        return {"batches": db.list_batches(limit=limit), "counts": db.activity_counts(since), "hours": hours}

    @app.get("/api/active")
    def api_active() -> dict[str, Any]:
        return {
            "active_runs": db.active_runs(),
            "jobs": db.list_jobs(limit=30),
            "worker": db.get_worker_status(),
            # The nav badge needs only these; it used to poll the much heavier /api/overview.
            "job_counts": db.job_counts(),
            # AI play sessions are not DB runs (they must never pair with comparisons) but hold a game each;
            # listed so agents checking the host before a sweep see them (AGENTS.md section 3).
            "ai_sessions": app.state.ai_index.active(),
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

        if "load_pause" in payload:
            # Kept explicit (not dropped when false): its default may be on (DEFAULT_LOAD_PAUSE).
            payload["load_pause"] = bool(payload["load_pause"])
        for bool_key in ("weather_sync", "allow_weather_sync_mismatch", "force_high_va"):
            if bool_key in payload:
                if bool(payload[bool_key]):
                    payload[bool_key] = True
                else:
                    payload.pop(bool_key, None)

        if "guard_heap" in payload and payload["guard_heap"] is not None:
            raw_gh = payload["guard_heap"]
            if isinstance(raw_gh, bool):
                raise HTTPException(status_code=422, detail="guard_heap must be 0, 1, or 2")
            try:
                gh_val = int(raw_gh)
            except (TypeError, ValueError) as exc:
                raise HTTPException(status_code=422, detail=f"Invalid guard_heap: {raw_gh!r}") from exc
            if gh_val not in (0, 1, 2):
                raise HTTPException(status_code=422, detail=f"guard_heap must be 0, 1, or 2, got {gh_val}")
            if gh_val == 0:
                payload.pop("guard_heap", None)
            else:
                payload["guard_heap"] = gh_val

        if "gpu_profile" in payload and payload["gpu_profile"] is not None:
            gp_val = str(payload["gpu_profile"]).strip().lower() or "default"
            if gp_val not in VALID_GPU_PROFILES:
                raise HTTPException(
                    status_code=422,
                    detail=f"gpu_profile must be one of {VALID_GPU_PROFILES}, got {payload['gpu_profile']!r}",
                )
            if gp_val == "default":
                payload.pop("gpu_profile", None)
            else:
                payload["gpu_profile"] = gp_val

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
                last_id, frames = await run_in_threadpool(_event_frames, db, last_id)
                if frames:
                    for frame in frames:
                        yield frame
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
    def api_artifact_thumb(sha256: str) -> FileResponse:
        file_resolved = _resolve_artifact_path(sha256)
        try:
            thumb_path = _ensure_thumb(sha256, file_resolved)
            return FileResponse(
                thumb_path,
                media_type="image/jpeg",
                headers={
                    "Cache-Control": "public, max-age=31536000, immutable",
                    "Content-Encoding": "identity",
                },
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

    class RevalidateStaticFiles(StaticFiles):
        """Always revalidate (so UI edits show up at once), but let the browser keep a copy:
        an unchanged file costs a 304 on its ETag instead of a full download."""

        async def get_response(self, path: str, scope: Any) -> Any:
            resp = await super().get_response(path, scope)
            resp.headers["Cache-Control"] = "no-cache"
            return resp

    app.mount("/static", RevalidateStaticFiles(directory=str(STATIC_DIR)), name="static")
    return app
