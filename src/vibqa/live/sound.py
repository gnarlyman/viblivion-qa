"""The game's sound between the shim and its listeners: 48 kHz stereo, 16 bit.

The shim makes one frame's worth of samples per game frame. That is real time while the game runs at 60 fps,
nothing at all while it is held, and several times too much while its clock is sped up for a chore.
"""

from __future__ import annotations

import numpy as np

from vibqa.live.frames import SOUND_RATE, SoundSource

FAST = 1.4  # more sound than time by this much: the game's clock is sped up
QUIET_S = 0.025  # no new sound for this long: the game is held
FADE = 240


def fit(pcm: np.ndarray, count: int) -> np.ndarray:
    """The same sound in `count` samples."""
    if count == len(pcm) or not len(pcm):
        return pcm
    at = np.linspace(0, len(pcm) - 1, max(1, count))
    x = np.arange(len(pcm))
    return np.stack([np.interp(at, x, pcm[:, c]) for c in (0, 1)], axis=1).astype(np.int16)


class SoundFeed:
    """New sound with the time it was made, sped up along with the game and faded out when it is held."""

    def __init__(self, source: SoundSource) -> None:
        self.source = source
        self._end = 0  # QPC of the newest sound
        self._last = np.zeros(2)

    def poll(self, now: int) -> tuple[np.ndarray, int] | None:
        got = self.source.read()
        freq = self.source.qpc_freq
        if got is None:
            if not self._last.any() or now - self._end < QUIET_S * freq:
                return None
            fade = (self._last * np.linspace(1, 0, FADE)[:, None]).astype(np.int16)
            self._last = np.zeros(2)
            return fade, now
        pcm = np.frombuffer(got[0], np.int16).reshape(-1, 2)
        span = (got[1] - self._end) * SOUND_RATE / freq
        if self._end and 0 < span * FAST < len(pcm):
            pcm = fit(pcm, int(span))
        self._end, self._last = got[1], pcm[-1].astype(float)
        return pcm, self._end


class SoundTrack:
    """One gapless track out of pieces that belong at a place in time: a recording's sound."""

    SLACK = SOUND_RATE // 20  # further off than this: a pause or lost sound, not clock drift
    DRIFT = SOUND_RATE // 100

    def __init__(self, size: int) -> None:
        self.size = size  # samples per block
        self.at = 0  # where the next sample goes
        self._parts: list[np.ndarray] = []
        self._held = 0

    def _add(self, pcm: np.ndarray) -> None:
        self._parts.append(pcm)
        self._held += len(pcm)
        self.at += len(pcm)

    def put(self, pcm: np.ndarray, end: int) -> None:
        """`pcm` ends at sample `end` of the track."""
        off = end - len(pcm) - self.at
        if off > self.SLACK:
            self._add(np.zeros((off, 2), np.int16))
        elif off < -self.SLACK:
            pcm = pcm[-off:]
        elif abs(off) > self.DRIFT:
            most = len(pcm) // 100  # one percent: nobody hears it
            pcm = fit(pcm, len(pcm) + max(-most, min(most, off)))
        if len(pcm):
            self._add(pcm)

    def fill(self, to: int) -> None:
        """Silence up to sample `to`."""
        if to > self.at:
            self._add(np.zeros((to - self.at, 2), np.int16))

    def blocks(self, final: bool = False) -> list[np.ndarray]:
        """Whole blocks of `size` samples; with `final`, the rest too, filled up with silence."""
        if final and self._held % self.size:
            self._add(np.zeros((self.size - self._held % self.size, 2), np.int16))
        count = self._held // self.size
        if not count:
            return []
        whole = np.concatenate(self._parts)
        cut = count * self.size
        self._parts, self._held = [whole[cut:]], self._held - cut
        return [whole[i * self.size : (i + 1) * self.size] for i in range(count)]
