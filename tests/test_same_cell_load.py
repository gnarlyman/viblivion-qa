"""H-108: a load that stays in the same cell (map fast travel) gets a load span and a `jump` mark."""

from __future__ import annotations

import re

from vibqa.compare.state_diff import (
    SAME_CELL_LOAD_JUMP,
    StateSample,
    build_shim_frame_lookup,
)
from vibqa.config import DEFAULT_REPO_ROOT
from vibqa.runners.viblivion_runner import extract_shim_script_from_retail_script

WORLD = 800
CELL = "0x00007BC4"
MAP_OPEN = 900  # map menu opens (mode 2)
JUMP = 950  # Retail row where the player position jumps (fast travel), same cell
FADE = 1050  # loading fade-in (mode 4)
BACK = 1058  # first gameplay row


def _sample(f: int, *, mode: int, pos: tuple[float, float, float], cell: str = CELL) -> StateSample:
    return StateSample(
        frame=f,
        world_frame=(f - WORLD) if f >= WORLD else None,
        mode=mode,
        cell_id=cell,
        cflags=0,
        pos=pos,
        rot=(0.0, 0.0),
    )


def _fast_travel(f: int, *, jump: float = 733.0, end_mode: int = 4) -> StateSample:
    if MAP_OPEN <= f < FADE:
        mode = 2
    elif FADE <= f < BACK:
        mode = end_mode
    else:
        mode = 1
    pos = (490.0 + (jump if f >= JUMP else 0.0), 63204.0, 961.0)
    return _sample(f, mode=mode, pos=pos)


def _track(**kw: float | int) -> list[StateSample]:
    return [_fast_travel(f, **kw) for f in range(700, 1200)]  # type: ignore[arg-type]


def test_same_cell_fast_travel_is_a_load_span() -> None:
    _ws, at = build_shim_frame_lookup(_track(), load_from_cell_change=True)
    assert at.load_spans == [(JUMP, BACK)]  # type: ignore[attr-defined]
    assert at.jump_load_starts == frozenset({JUMP})  # type: ignore[attr-defined]
    mark = at(JUMP)
    # The map time before the jump is interactive and stays 1:1; the load is excluded.
    assert mark == JUMP - WORLD
    assert at(BACK) == mark
    assert at(1100) == mark + (1100 - BACK)


def test_same_cell_jump_without_fade_in_is_not_a_load() -> None:
    """A console SetPos / moveto run closes straight back to mode 1 (no mode 4): no load."""
    for samples in (_track(end_mode=2), _track(jump=SAME_CELL_LOAD_JUMP - 1.0)):
        _ws, at = build_shim_frame_lookup(samples, load_from_cell_change=True)
        assert at.load_spans == []  # type: ignore[attr-defined]
        assert at.jump_load_starts == frozenset()  # type: ignore[attr-defined]
        assert at(1100) == 1100 - WORLD


def test_jump_settling_after_a_cell_change_stays_one_load() -> None:
    """A position jump a few frames after a cell change is that load settling, not a second load."""

    def s(f: int) -> StateSample:
        mode = 2 if MAP_OPEN <= f < FADE else (4 if f < BACK else 1)
        cell = "0x000313B2" if f < JUMP - 3 else CELL
        return _sample(f, mode=mode, cell=cell, pos=(0.0, 0.0, 0.0 if f < JUMP else -500.0))

    _ws, at = build_shim_frame_lookup([s(f) for f in range(700, 1200)], load_from_cell_change=True)
    assert at.load_spans == [(JUMP - 3, BACK)]  # type: ignore[attr-defined]
    assert at.jump_load_starts == frozenset()  # type: ignore[attr-defined]


def test_shim_script_marks_same_cell_load_with_jump() -> None:
    txt = "850 key_down 0x11\n860 key_up 0x11\n1000 key_down 0x39\n1100 key_up 0x39\n"
    out = extract_shim_script_from_retail_script(txt, retail_state_samples=_track(), load_pause=True)
    mark = JUMP - WORLD
    assert out.splitlines()[1:] == [
        "50 key_down 0x11",
        "60 key_up 0x11",
        f"{mark} load_mark jump",
        f"{mark} key_down 0x39",  # Retail input inside its load collapses onto the mark (H-23)
        f"{mark + 1100 - BACK} key_up 0x39",
    ]


def test_shim_detects_same_cell_load_only_with_a_jump_mark() -> None:
    src = (DEFAULT_REPO_ROOT / "tools" / "vib_shim" / "vib_sdl2_shim.cpp").read_text(encoding="utf-8")
    m = re.search(r"kSameCellLoadJump = ([0-9.]+)f;", src)
    assert m and float(m.group(1)) == SAME_CELL_LOAD_JUMP
    assert 'g_loadMarkJump[g_numLoadMarks] = (strncmp(p, "jump", 4) == 0);' in src
    body = src[src.index("static void UpdateLoadPause()") :]
    body = body[: body.index("\n}\n")]
    jump_branch = body[body.index("} else if (jumped && ") :]
    jump_branch = jump_branch[: jump_branch.index("} else {")]
    # A jump with no Retail jump mark nearby is ignored (never skips the run, never pauses).
    assert "g_loadMarkJump[c]" in jump_branch and "kLoadMarkWindow" in jump_branch
    assert "g_lpSkipRun = true" not in jump_branch
    assert re.search(r"if \(jumpMark\) \{\s*g_lpSawChange = true;\s*g_lpChangeFrame = f;", jump_branch)
