"""H-98: the shim's load-paused clock must give post-load inputs as many gameplay frames as Retail."""

from __future__ import annotations

import re

from vibqa.compare.state_diff import StateSample, build_shim_frame_lookup
from vibqa.config import DEFAULT_REPO_ROOT

WORLD = 800
CHANGE = 910  # Retail state.log row where the new cell first shows (load start, mode != 1)
BACK = 960  # first Retail row back in mode 1


def _retail(f: int) -> StateSample:
    return StateSample(
        frame=f,
        world_frame=(f - WORLD) if f >= WORLD else None,
        mode=2 if CHANGE <= f < BACK else 1,
        cell_id="0x000313B2" if f < CHANGE else "0x0002B578",
        cflags=0,
        pos=(0.0, 0.0, 0.0),
        rot=(0.0, 0.0),
    )


def _shim_clock(load_start: int, load_end: int, mark: int, frames: int, *, end_hold: bool) -> list[int]:
    """Model of UpdateLoadPause/ScriptRelFrame: clock value each frame (frame 0 = world anchor).

    The pause counts frames load_start..load_end-1 (mode != 1, new cell), snapping the held value
    to `mark` at the start; `end_hold` also counts load_end, the first gameplay frame (H-98).
    """
    paused = 0
    out: list[int] = []
    for f in range(frames):
        rel = f - paused
        out.append(rel)
        if f == load_start:
            paused += rel - mark
        if load_start <= f < load_end or (end_hold and f == load_end):
            paused += 1
    return out


def _gameplay_frames_before(clock: list[int], load_end: int, event: int) -> int:
    """Gameplay frames from the first post-load frame until the one that delivers (and shows) `event`."""
    fire = next(f for f in range(load_end, len(clock)) if clock[f] >= event)
    return fire - load_end


def test_post_load_inputs_get_retail_gameplay_frames() -> None:
    _ws, shim_at = build_shim_frame_lookup(
        [_retail(f) for f in range(700, 1100)], load_from_cell_change=True
    )
    mark = shim_at(CHANGE)
    assert mark == CHANGE - WORLD
    # Retail's mapping keeps the mark on the inputs of the first two gameplay frames after the
    # load (rows BACK and BACK+1 show inputs BACK-1 and BACK, H-74), then advances 1:1.
    assert shim_at(BACK - 1) == shim_at(BACK) == mark
    assert shim_at(BACK + 1) == mark + 1

    retail_input = 1000
    event = shim_at(retail_input)
    # Retail: the input at frame 1000 first shows on row 1001; gameplay rows BACK..1000 come first.
    retail_gameplay = retail_input - BACK + 1

    # The shim sees its load one frame before the mark (rel == mark-1 on every snapped load
    # measured, H-98) and shows an input on the frame that delivers it. Its load length differs.
    load_start = mark - 1
    for load_len in (5, 50, 119):
        load_end = load_start + load_len
        fixed = _shim_clock(load_start, load_end, mark, 400, end_hold=True)
        old = _shim_clock(load_start, load_end, mark, 400, end_hold=False)
        assert fixed[load_start] == mark - 1 and fixed[load_start + 1] == mark
        assert _gameplay_frames_before(fixed, load_end, event) == retail_gameplay
        # Before H-98 every load took one gameplay frame off the stretch that follows it.
        assert _gameplay_frames_before(old, load_end, event) == retail_gameplay - 1


def test_shim_holds_clock_on_first_gameplay_frame() -> None:
    src = (DEFAULT_REPO_ROOT / "tools" / "vib_shim" / "vib_sdl2_shim.cpp").read_text(encoding="utf-8")
    body = src[src.index("static void UpdateLoadPause()") :]
    body = body[: body.index("\n}\n")]
    end_branch = body[body.index("} else if (g_lpPauseStartFrame >= 0) {") :]
    assert re.search(r"InterlockedIncrement64\(&g_pausedFrames\);\s*\+\+g_lpPauseSpans;", end_branch)
    assert "end_hold=1" in end_branch
