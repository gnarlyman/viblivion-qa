import json
from dataclasses import asdict, replace
from datetime import UTC, datetime

import pytest

from vibqa.play.soak import ChapterWriter, EngineProcessRun, SoakHealthSummary, SoakLimits


def sample(at, **extra):
    return dict(at=at, pid=12, born=0, build_id=406) | extra


def test_100h_stream_handover_and_milestones():
    run = EngineProcessRun(12, 0, 406)
    assert run.summary().cell_loads is None and run.summary().save_loads is None
    for minute in range(6001):
        part = minute // 1500
        run.observe(
            sample(
                minute * 60,
                session_id=f"s{part}",
                code=str(part // 2),
                chapter=(minute % 1500) // 30 + 1,
                world_frame=minute * 100,
                cell_loads=minute // 10,
                loads=part,
                private_mb=500,
                handles=90,
            )
        )
        if minute in (359, 360, 1439, 1440, 5999, 6000):
            assert run.summary().milestones == tuple(h for h in (6, 24, 100) if minute >= 60 * h)
    summary = run.summary()
    assert isinstance(summary, SoakHealthSummary)
    assert (summary.samples, summary.uptime_s, summary.sessions, summary.chapters) == (6001, 360000, 5, 201)
    assert (summary.releases, summary.handovers) == (2, 2)
    assert (summary.cell_loads, summary.save_loads) == (600, 4)
    assert summary.anomaly is None and summary.private_mib_h == 0
    assert summary.working_set_mib_h is None
    json.dumps(asdict(summary), allow_nan=False)


def test_post_warmup_slopes_windows_and_recovery():
    limits = SoakLimits(warmup_s=120, window_s=120)
    run = EngineProcessRun(12, 0, 406, limits=limits)
    run.observe(sample(0, private_mb=0, working_set_mb=0, handles=1))
    run.observe(sample(60, private_mb=5000, working_set_mb=4000, handles=500))
    assert run.summary().private_mib_h is None
    for i in range(5):
        run.observe(
            sample(
                120 + i * 60,
                private_bytes=(1000 + i) << 20,
                working_set_mb=900 + 2 * i,
                handles=200 + 3 * i,
                world_frame=i,
            )
        )
        if i < 4:
            assert run.summary().anomaly is None
    summary = run.summary()
    assert summary.private_mib_h == pytest.approx(60)
    assert summary.working_set_mib_h == pytest.approx(120)
    assert summary.handles_h == pytest.approx(180)
    assert summary.anomaly.reasons == ("working_set_growth", "private_growth", "handle_growth")
    assert summary.anomaly.pid == 12 and summary.anomaly.at == 360
    for at in (420, 480):
        run.observe(sample(at, private_mb=1004, working_set_mb=908, handles=212))
    assert run.summary().anomaly is None


def test_irregular_samples_missing_metrics_and_single_jump():
    run = EngineProcessRun(12, 0, 406, limits=SoakLimits(warmup_s=0, window_s=120))
    for t in (0, 10, 120, 165, 240, 300, 360):
        run.observe(
            sample(
                t,
                working_set_bytes=(100 if t < 120 else 1000) << 20,
                private_mb=None if t == 120 else 1000 - t / 60,
                handles=float("nan"),
            )
        )
    assert run.summary().anomaly is None
    assert run.summary().private_mib_h == pytest.approx(-60)
    assert run.summary().handles_h is None


def test_missing_interval_breaks_sustained_growth():
    limits = SoakLimits(warmup_s=0, window_s=120, max_gap_s=90)
    run = EngineProcessRun(12, 0, 406, limits=limits)
    for t in (0, 60, 120, 600, 660, 720):
        run.observe(sample(t, private_mb=100 + t))
    assert run.summary().anomaly is None


@pytest.mark.parametrize(
    "interrupt",
    [
        {"paused": True},
        {"parked": True},
        {"loading": True},
        {"world_frame": None},
        {"loads": 1},
        {"cell_loads": 1},
        {"session_id": "next"},
        {"world_frame": 0},
    ],
)
def test_stall_requires_observed_continuity(interrupt):
    run = EngineProcessRun(12, 0, 406)
    for at in (0, 60, 120, 180):
        run.observe(sample(at, world_frame=44, session_id="s", loads=0, cell_loads=0))
    assert run.summary().anomaly.reasons == ("frame_stall",)
    assert run.summary().frame_stalled_s == 180
    run.observe(sample(240, world_frame=44) | interrupt)
    assert run.summary().anomaly is None and run.summary().frame_stalled_s == 0
    run.observe(sample(600, world_frame=44))
    assert run.summary().anomaly is None


def test_reused_pid_build_identity_and_timestamp_order():
    run = EngineProcessRun(12, 0, 406)
    assert run.observe(sample(60, save_loads=3, loads=21))
    before = run.summary()
    assert before.save_loads == 3 and before.cell_loads is None
    for key in ({"pid": 13}, {"born": 1}, {"build_id": 407}):
        with pytest.raises(ValueError, match="Different"):
            run.observe(sample(120) | key)
    assert not run.observe(sample(59, cell_loads=100))
    assert not run.observe(sample(60, loads=3))
    assert run.summary() == before
    for bad in (dict(max_gap_s=0), dict(warmup_s=-1), dict(window_s=float("nan")), dict(sustained_windows=0)):
        with pytest.raises(ValueError):
            replace(SoakLimits(), **bad)


def test_meter_filetime_seals_and_code_transitions(tmp_path):
    born = 134430431953632436
    start = (born - 116444736000000000) / 10_000_000
    run = EngineProcessRun(12, born, 406)
    for i, code in enumerate(("abc", "abc", "def")):
        folder = tmp_path / f"s{i}"
        folder.mkdir()
        (folder / "manifest.json").write_text(json.dumps(dict(build={"id": 406}, code=code)))
        game = dict(pid=12, born=born, build=406)
        (folder / "result.json").write_text(json.dumps(dict(running=game, handover=True)))
        at = datetime.fromtimestamp(start + 60 * (i + 1), UTC).isoformat()
        row = dict(pid=12, born=born, at=at, loads=i, world_frame=None, private_mb=100)
        (folder / "proc_metrics.jsonl").write_text(json.dumps(row) + "\n" + '{"at":')
        assert run.ingest_session(folder) == 1
        assert run.summary().handovers == i
        with ChapterWriter(folder) as writer:
            writer.append("turns", {"turn": 1})
        assert run.ingest_session(folder) == 0
        assert run.ingest_session(folder) == 0
    result = run.summary()
    assert result.uptime_s == pytest.approx(180)
    assert (result.sessions, result.samples, result.chapters, result.handovers, result.releases) == (
        3,
        3,
        3,
        2,
        1,
    )
    assert result.save_loads == 2 and result.cell_loads is None
    assert result.private_mib_h is None
    (folder / "manifest.json").write_text(json.dumps(dict(build={"id": 407})))
    with pytest.raises(ValueError, match="build"):
        run.ingest_session(folder)
