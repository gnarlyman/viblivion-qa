"""Straight from the shim's picture to WebP, and the last moments of a crash in full (H-520)."""

from collections import deque
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from PIL import Image

from vibqa.play import session as S
from vibqa.play.retention import _alike


def game(tmp_path, images=True, mode="rt-play"):
    (tmp_path / "mailbox").mkdir()
    (tmp_path / "frames").mkdir()
    s = SimpleNamespace(
        dir=tmp_path, mailbox=tmp_path / "mailbox", frames=tmp_path / "frames", frame_n=0,
        opt=SimpleNamespace(driver_images=images, decision_mode=mode), _raw_frames=deque(),
        _frame_pool=ThreadPoolExecutor(1))
    for name in ("_keep_frame", "_settle_frames", "_frame_later", "_frame_png"):
        setattr(s, name, getattr(S.PlaySession, name).__get__(s))
    return s


def shot(s, seq):
    picture = Image.linear_gradient("L").resize((64, 48)).rotate(seq * 7).convert("RGB")
    picture.save(s.mailbox / f"frame_{seq:06d}.bmp")
    return picture


def names(folder):
    return sorted(p.name for p in folder.iterdir())


@pytest.mark.parametrize("crashed", [False, True])
def test_the_last_moments_of_a_crash_stay_in_full(tmp_path, monkeypatch, crashed):
    monkeypatch.setattr(S, "RAW_FRAMES", 3)
    s = game(tmp_path)
    taken = [shot(s, i) for i in range(6)]
    # The journal calls every picture .png, and one numbering runs through both ways to take one.
    assert [s._frame_png(0), *(s._frame_later(i) for i in range(1, 6))] == [
        f"frames/t{i:04d}.png" for i in range(6)]
    s._frame_pool.shutdown(wait=True)
    assert names(s.frames) == [f"t{i:04d}.webp" for i in range(6)]
    assert names(s.mailbox) == [f"frame_{i:06d}.bmp" for i in (3, 4, 5)]
    s._settle_frames(crashed)
    assert names(s.mailbox) == []
    last = "png" if crashed else "webp"
    assert names(s.frames) == [f"t{i:04d}.{'webp' if i < 3 else last}" for i in range(6)]
    for i, was in enumerate(taken):
        with Image.open(s.dir / S.on_disk(s.dir, f"frames/t{i:04d}.png")) as now:
            assert _alike(was, now.convert("RGB"))
            assert not (crashed and i >= 3) or now.convert("RGB").tobytes() == was.tobytes()


@pytest.mark.parametrize("images, mode, kind", [
    (True, "classic", "png"), (False, "classic", "webp"), (True, "rt-play", "webp")])
def test_a_model_that_is_shown_the_pictures_gets_png(tmp_path, images, mode, kind):
    s = game(tmp_path, images, mode)
    shot(s, 0)
    assert s._frame_png(0) == "frames/t0000.png"
    assert names(s.frames) == [f"t0000.{kind}"]


def test_a_picture_that_never_came_has_no_name(tmp_path):
    s = game(tmp_path)
    assert s._frame_png(0) is None and s.frame_n == 0
    (s.mailbox / "frame_000001.bmp").write_bytes(b"BM" + bytes(100))  # cut off by a crash
    assert s._frame_png(1) is None and names(s.frames) == []
