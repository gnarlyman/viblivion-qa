"""H-87: sHarnessShots must survive viblivion's 255-character INI string cap."""

from __future__ import annotations

import math
from fractions import Fraction
from pathlib import Path

import pytest

from vibqa.runners.viblivion_runner import (
    HARNESS_INI_STRING_CAP,
    SHOT_COMPACT_MARGIN_FRAMES,
    _shot_fire_frame,
    build_tier0_harness_overrides,
    encode_harness_shots,
    harness_shots_message,
    shim_log_harness_shots_applied,
)

# s_g40_scamp_state_probe (V#3277): 54 shots, 395 chars; the game kept 255 and fired a bogus "5".
G40_SHOTS = (
    "25.5833,31.65,34.4166,34.5833,34.75,34.9166,35.0833,35.25,35.4166,35.5833,35.75,35.9166,"
    "36.0833,36.25,36.4166,36.5833,36.75,36.9166,37.0833,37.25,37.4166,37.5833,37.75,37.9166,"
    "38.0833,38.25,43.7833,49.85,50.15,50.3166,50.4833,50.65,50.8166,50.9833,51.15,51.3166,"
    "51.4833,51.65,51.8166,51.9833,52.15,52.3166,52.4833,52.65,52.8166,52.9833,53.15,53.3166,"
    "53.4833,53.65,53.8166,59.3166,65.3833,66.0833"
)
# s_wave3_particles_magic_effects (V#3279): 38 shots, 272 chars.
WAVE3_SHOTS = (
    "0.95,23.8833,23.9833,24.0833,24.1833,24.2833,24.3833,24.4833,24.55,24.65,24.7833,24.95,"
    "25.15,25.3833,25.65,25.95,34.2,34.3833,34.4833,34.5833,34.6833,34.8833,35.1166,37.2166,"
    "43.15,53.65,53.75,53.85,53.95,54.0833,66.3666,69.0833,71.6333,78.2666,85.8666,92.1,"
    "101.266,104.316"
)


def _secs(text: str) -> list[float]:
    return [float(t) for t in text.split(",")]


def _simulate_harness(tokens: list[str], frames: int, *, fps: int = 60, mark: int = 12345) -> list[int]:
    """FpsUnlock::HarnessTick's shot loop on the shim's virtual QPC (one tick per frame).

    QPC(f) = floor(f * QPF / fps) (VirtualQpcForFrame); fsince = (QPC(now) - QPC(mark)) / QPF as a
    double; shot i is taken when it is next and `fsince >= atof(token_i)`, at most one per frame.
    """
    qpf = 10_000_000

    def qpc(f: int) -> int:
        return (f // fps) * qpf + ((f % fps) * qpf) // fps

    done = 0
    fired: list[int] = []
    for k in range(1, frames + 1):
        fsince = (qpc(mark + k) - qpc(mark)) / qpf
        if done < len(tokens) and fsince >= float(tokens[done]):
            fired.append(k)
            done += 1
    return fired


def test_fitting_list_is_unchanged() -> None:
    secs = _secs(WAVE3_SHOTS)[:25]
    plain = ",".join(f"{s:.6g}" for s in secs)
    assert len(plain) <= HARNESS_INI_STRING_CAP
    enc = encode_harness_shots(secs, fps=60)
    assert enc.text == plain
    assert enc.names == [f"HarnessShot_{s:.6g}.png" for s in secs]
    assert not enc.compacted and enc.dropped == 0 and enc.raw_len == len(plain)


def test_long_list_is_compacted_onto_the_same_frames() -> None:
    secs = _secs(WAVE3_SHOTS)
    assert len(WAVE3_SHOTS) == 272
    enc = encode_harness_shots(secs, fps=60)
    assert enc.compacted and enc.dropped == 0
    assert len(enc.text) <= HARNESS_INI_STRING_CAP
    tokens = enc.text.split(",")
    plain = WAVE3_SHOTS.split(",")
    assert len(tokens) == len(plain)
    for tok, orig in zip(tokens, plain, strict=True):
        k = _shot_fire_frame(orig, 60)
        assert _shot_fire_frame(tok, 60) == k
        # Never later than the original, and a quarter frame clear of the previous frame.
        assert Fraction(tok) <= Fraction(orig)
        assert Fraction(tok) >= (k - 1 + SHOT_COMPACT_MARGIN_FRAMES) / 60
        # File name is what the game's %g prints for atof(token).
        assert f"{float(tok):.6g}" == tok
    assert enc.names == [f"HarnessShot_{t}.png" for t in tokens]
    # The game's own loop takes every shot on the same frame as with the uncut plain list.
    assert _simulate_harness(tokens, 7000) == _simulate_harness(plain, 7000)
    assert len(_simulate_harness(tokens, 7000)) == len(plain)


@pytest.mark.parametrize("mark", [0, 1, 2, 59, 777, 123457])
def test_compacted_tokens_fire_like_plain_for_any_mark(mark: int) -> None:
    plain = G40_SHOTS.split(",")
    enc = encode_harness_shots(_secs(G40_SHOTS), fps=60, cap=10_000)  # no cap: compaction alone
    assert not enc.compacted  # fits the huge cap, so unchanged
    enc = encode_harness_shots(_secs(G40_SHOTS), fps=60)
    compact = [n.removeprefix("HarnessShot_").removesuffix(".png") for n in enc.names]
    assert _simulate_harness(compact, 4200, mark=mark) == _simulate_harness(plain, 4200, mark=mark)


def test_still_too_long_drops_whole_tail_tokens() -> None:
    secs = _secs(G40_SHOTS)
    enc = encode_harness_shots(secs, fps=60)
    assert enc.raw_len == 395 and enc.compacted
    assert len(enc.text) <= HARNESS_INI_STRING_CAP
    kept = enc.text.split(",")
    names = [n.removeprefix("HarnessShot_").removesuffix(".png") for n in enc.names]
    assert kept == names[: len(kept)]  # a prefix of whole tokens, never a cut one
    assert enc.dropped == len(secs) - len(kept) > 0
    # The next whole token would not have fit.
    assert len(",".join(names[: len(kept) + 1])) > HARNESS_INI_STRING_CAP


def test_without_a_virtual_clock_only_whole_tokens_are_kept() -> None:
    secs = _secs(G40_SHOTS)
    enc = encode_harness_shots(secs, fps=None)
    assert not enc.compacted
    kept = enc.text.split(",")
    assert kept == G40_SHOTS.split(",")[: len(kept)]
    assert enc.dropped == len(secs) - len(kept) == 19


def _g40_scenario() -> dict:
    # Frames chosen so the no-Retail-reference path yields > 255 chars: 1/60 s steps from the anchor.
    anchor = 750
    return {
        "name": "s_h87_probe",
        "exit_frame": anchor + 4300,
        "world_anchor_frame": anchor,
        "shot_frames": [anchor + int(round(s * 60)) for s in _secs(G40_SHOTS)],
    }


def test_build_overrides_reports_dropped_shots_and_full_list() -> None:
    from vibqa.compare.state_diff import StateSample

    sc = _g40_scenario()
    samples = [
        StateSample(
            frame=f, world_frame=f - 750, mode=1, cell_id="000313B2",
            cflags=0, pos=(0.0, 0.0, 0.0), rot=(0.0, 0.0),
        )
        for f in range(750, 750 + 4400, 7)
    ]
    report: dict = {}
    ov, shot_map = build_tier0_harness_overrides(
        sc, retail_state_samples=samples, harness_mode="shim", shots_report=report
    )
    ini = dict(((f"{s}:{k}", v) for s, k, v in ov))["General:sHarnessShots"]
    assert len(ini) <= HARNESS_INI_STRING_CAP
    assert report["raw_len"] > HARNESS_INI_STRING_CAP and report["compacted"]
    assert report["shots_dropped_ini_cap"] == report["ini_dropped"] > 0
    assert report["dropped_frames"] == sc["shot_frames"][-report["ini_dropped"] :]
    assert report["shim_full_list"] == ""
    assert len(shot_map) == len(sc["shot_frames"])  # expected count stays the scenario's
    assert "WARNING" in harness_shots_message(report)

    # With the shim's sHarnessShots RVA the full plain list goes to the shim instead.
    report2: dict = {}
    ov2, shot_map2 = build_tier0_harness_overrides(
        sc, retail_state_samples=samples, harness_mode="shim", shots_report=report2,
        shim_full_shots=True,
    )
    ini2 = dict(((f"{s}:{k}", v) for s, k, v in ov2))["General:sHarnessShots"]
    assert ini2 == ini  # the INI fallback is the same
    assert report2["shots_dropped_ini_cap"] == 0 and report2["dropped_frames"] == []
    full = report2["shim_full_list"].split(",")
    assert len(full) == len(sc["shot_frames"]) and len(report2["shim_full_list"]) == report2["raw_len"]
    assert list(shot_map2) == [f"HarnessShot_{t}.png" for t in full]
    assert list(shot_map2.values()) == sc["shot_frames"]
    assert "passed to the shim" in harness_shots_message(report2)


def test_build_overrides_fitting_list_unchanged_with_full_shots_flag() -> None:
    sc = {"name": "s_x", "exit_frame": 1728, "world_anchor_frame": 750, "shot_frames": [805, 1261]}
    report: dict = {}
    ov_a, map_a = build_tier0_harness_overrides(sc, harness_mode="shim")
    ov_b, map_b = build_tier0_harness_overrides(
        sc, harness_mode="shim", shots_report=report, shim_full_shots=True
    )
    assert ov_a == ov_b and map_a == map_b
    assert report["shim_full_list"] == "" and report["shots_dropped_ini_cap"] == 0
    assert harness_shots_message(report) == ""


def test_shim_log_harness_shots_applied(tmp_path: Path) -> None:
    log = tmp_path / "shim.log"
    assert not shim_log_harness_shots_applied(log)
    log.write_text("harness_shots: full list 395 chars, rva=0xC89348\n", encoding="utf-8")
    assert not shim_log_harness_shots_applied(log)
    log.write_text(
        "harness_shots: f=3 replaced the 251-char INI value with the 395-char full list\n",
        encoding="utf-8",
    )
    assert shim_log_harness_shots_applied(log)


def test_fire_frame_rule() -> None:
    assert _shot_fire_frame("34.4166", 60) == 2065  # floor-formatted 2065/60
    assert _shot_fire_frame("1", 60) == 60  # exact: fsince(60) == 1.0
    assert _shot_fire_frame("0.9167", 60) == math.ceil(0.9167 * 60)


def test_shim_shots_on_consecutive_frames_keep_their_frames() -> None:
    """H-100: shim shots one frame apart fire on their own frames; a duplicate is moved and reported."""
    from vibqa.compare.state_diff import StateSample

    anchor = 750
    frames = [anchor + 2000 + i for i in range(17)] + [anchor + 2016, anchor + 2100]
    sc = {
        "name": "s_h100_probe",
        "exit_frame": anchor + 2400,
        "world_anchor_frame": anchor,
        "shot_frames": frames,
    }
    samples = [
        StateSample(
            frame=f, world_frame=f - anchor, mode=1, cell_id="000313B2",
            cflags=0, pos=(0.0, 0.0, 0.0), rot=(0.0, 0.0),
        )
        for f in range(anchor, anchor + 2400)
    ]
    report: dict = {}
    _ov, shot_map = build_tier0_harness_overrides(
        sc, retail_state_samples=samples, harness_mode="shim", shots_report=report
    )
    names = list(shot_map)
    fire = [_shot_fire_frame(n[len("HarnessShot_") : -len(".png")], 60) for n in names]
    # The 17 consecutive shots fire on 17 consecutive frames (the old 0.05 s gap made it 48).
    assert [b - a for a, b in zip(fire[:16], fire[1:17], strict=True)] == [1] * 16
    # The repeated frame is pushed one frame later and reported; the far shot is untouched.
    assert fire[17] == fire[16] + 1 and fire[18] - fire[0] == 100
    assert report["retimed"] == [[anchor + 2016, 1]]
    assert "H-100" in harness_shots_message(report)
