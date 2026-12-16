"""Recognize the evidenced speaker in a default 640×480 dialogue capture."""

from __future__ import annotations

from base64 import b64decode, b64encode
from binascii import Error
from pathlib import Path

import numpy as np
from PIL import Image

from vibqa.compare.exemptions import default_hud_regions
from vibqa.compare.hud_template import hud_gate_mask, load_hud_template

_SIZE = (640, 480)
_NAME_PAINT = (254, 244, 183)
_SPEECH_PAINT = (220, 218, 205)
# The right-aligned name occupies rows 440–459. Pack 2×2 foreground blocks.
_NAME_BLOCKS = (10, 232)
_SIGNATURE_BYTES = _NAME_BLOCKS[0] * _NAME_BLOCKS[1] // 8
_SIGNATURE_LENGTH = 4 * ((_SIGNATURE_BYTES + 2) // 3)


def _paint_mask(pixels: np.ndarray, rgb: tuple[int, int, int]) -> np.ndarray:
    return (np.abs(pixels - rgb) <= 2).all(axis=2)


def _topic_rail(pixels: np.ndarray) -> bool:
    # The topics layout has a thin gold shaft with a diamond at each end.
    red, green, blue = pixels[292:463, 27:48].transpose(2, 0, 1)
    gold = (red >= 145) & (green >= 120) & (green - blue >= 32) & (red - green >= -14) & (red - green <= 70)
    shaft = red[30:140]
    contrast = shaft[:, 8:13].max(axis=1) - np.maximum(
        shaft[:, 5:8].mean(axis=1), shaft[:, 13:16].mean(axis=1)
    )
    bright_shaft = gold[30:140, 8:13].any(axis=1) & (contrast >= 35)
    upper_diamond = gold[11:19, 3:18].sum(axis=1) >= 5
    lower_diamond = gold[146:154, 3:18].sum(axis=1) >= 5
    return bool(bright_shaft.mean() >= 0.65 and upper_diamond.sum() >= 3 and lower_diamond.sum() >= 3)


def _dialogue_name(path: Path) -> np.ndarray | None:
    try:
        with Image.open(path) as image:
            if image.format != "PNG" or image.size != _SIZE:
                return None
            pixels = np.asarray(image.convert("RGB"), dtype=np.int16)
    except (OSError, ValueError):
        return None

    name = _paint_mask(pixels[440:460, 160:624], _NAME_PAINT)
    if name.sum() < 25 or not name[:, -12:].any():
        return None
    speech = _paint_mask(pixels[360:429, 25:615], _SPEECH_PAINT)
    if speech.sum() < 24 and not _topic_rail(pixels):
        return None

    hud_template = load_hud_template(*_SIZE)
    if hud_template is None:
        return None
    _, visible_widgets = hud_gate_mask(
        pixels,
        hud_template,
        default_hud_regions(*_SIZE),
        match_tol=12,
        min_visible_frac=0.3,
    )
    if visible_widgets:
        return None
    height, width = _NAME_BLOCKS
    return name.reshape(height, 2, width, 2).any(axis=(1, 3))


def speaker_signature(path: Path) -> str:
    """Encode visible dialogue name foreground, or return an empty string without evidence."""
    name = _dialogue_name(path)
    return b64encode(np.packbits(name).tobytes()).decode("ascii") if name is not None else ""


def dialogue_visible(path: Path, signature: str) -> bool:
    """Check for the same speaker with dialogue text or topics visible and the gameplay HUD hidden."""
    if not isinstance(signature, str) or len(signature) != _SIGNATURE_LENGTH:
        return False
    try:
        packed = b64decode(signature, validate=True)
    except (Error, ValueError):
        return False
    if len(packed) != _SIGNATURE_BYTES:
        return False
    actual = _dialogue_name(path)
    if actual is None:
        return False
    expected = np.unpackbits(np.frombuffer(packed, dtype=np.uint8)).reshape(_NAME_BLOCKS).astype(bool)
    overlap = 2 * np.count_nonzero(expected & actual) / (expected.sum() + actual.sum())
    return bool(overlap >= 0.82)
