from pathlib import Path

import numpy as np
from PIL import Image

from vibqa.compare.hud_template import load_hud_template
from vibqa.probe_dialogue import dialogue_visible, speaker_signature


def _capture(
    path: Path,
    *,
    spoken: bool = True,
    speaker: bool = True,
    another_speaker: bool = False,
    topics: bool = False,
    hud: bool = False,
    background: tuple[int, int, int] = (38, 43, 44),
) -> Path:
    pixels = np.full((480, 640, 3), background, dtype=np.uint8)
    if speaker:
        color = (254, 244, 183)
        positions = (564, 574, 584, 594, 604, 614) if another_speaker else (592, 602, 614)
        for x in positions:
            pixels[444:454, x : x + 2] = color
            pixels[445:448, x : x + 6] = color
    if spoken:
        for x in range(273, 370, 9):
            pixels[401:411, x : x + 3] = (220, 218, 205)
    if topics:
        pixels[315:440, 36:39] = (240, 223, 118)
        pixels[303:311, 31:45] = (240, 223, 118)
        pixels[438:446, 31:45] = (240, 223, 118)
    if hud:
        template = load_hud_template(640, 480)
        assert template is not None
        pixels[template.mask] = template.rgb[template.mask]
    Image.fromarray(pixels).save(path)
    return path


def test_spoken_name_signature_matches_both_dialogue_layouts(tmp_path: Path) -> None:
    source = _capture(tmp_path / "spoken.png")
    signature = speaker_signature(source)
    assert len(signature) == 388 and signature.isascii()

    another_view = _capture(tmp_path / "view.png", background=(135, 135, 135))
    options = _capture(tmp_path / "topics.png", spoken=False, topics=True)
    assert dialogue_visible(another_view, signature)
    assert dialogue_visible(options, signature)
    assert speaker_signature(options) == signature


def test_other_speaker_and_missing_dialogue_are_rejected(tmp_path: Path) -> None:
    signature = speaker_signature(_capture(tmp_path / "spoken.png"))
    other_speaker = _capture(tmp_path / "other.png", another_speaker=True)
    assert speaker_signature(other_speaker)
    assert not dialogue_visible(other_speaker, signature)
    for name, capture in (
        ("unnamed", _capture(tmp_path / "unnamed.png", speaker=False)),
        ("label only", _capture(tmp_path / "label.png", spoken=False)),
        ("gameplay", _capture(tmp_path / "hud.png", hud=True)),
    ):
        assert speaker_signature(capture) == "", name
        assert not dialogue_visible(capture, signature), name


def test_unreadable_paths_and_bad_signatures_fail_closed(tmp_path: Path) -> None:
    capture = _capture(tmp_path / "spoken.png")
    for signature in ("", "bad", "!" * 388, "A" * 388):
        assert not dialogue_visible(capture, signature)

    wrong_size = tmp_path / "wrong.png"
    Image.new("RGB", (320, 240)).save(wrong_size)
    missing = tmp_path / "missing.png"
    for path in (wrong_size, missing):
        assert speaker_signature(path) == ""
        assert not dialogue_visible(path, speaker_signature(capture))
