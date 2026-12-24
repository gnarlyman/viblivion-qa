"""The game's sound between the shim and its listeners: 48 kHz stereo, 16 bit.

The shim makes one frame's worth of samples per game frame. That is real time while the game runs at 60 fps,
nothing at all while it is held, and several times too much while its clock is sped up for a chore.
"""

from __future__ import annotations

import numpy as np

from vibqa.live.frames import SOUND_RATE, SoundSource

FAST = 1.4  # more sound than time by this much: the game's clock is sped up


def fit(pcm: np.ndarray, count: int) -> np.ndarray:
    """The same sound in `count` samples."""
    if count == len(pcm) or not len(pcm):
        return pcm
    at = np.linspace(0, len(pcm) - 1, max(1, count))
    x = np.arange(len(pcm))
    return np.stack([np.interp(at, x, pcm[:, c]) for c in (0, 1)], axis=1).astype(np.int16)


class Smoother:
    """Even sound out of a game that stops for a moment between two actions.

    Some 90 ms of sound wait in a buffer. When it runs low, a stretch of the sound is played twice, and when
    it runs full one is left out: a whole number of its waves, so that pitch and tone stay. Sound that came
    evenly passes unchanged. When nothing comes for longer, the rest is played and faded out.
    """

    BLOCK = SOUND_RATE // 100
    START, LOW, HIGH = 4800, 3840, 8160  # samples in the buffer
    DELAY = 4320  # from the game to the output, about
    BRIDGE = 7200  # the longest pause that is played over, besides what is in the buffer
    FADE = 240
    LAGS = (120, 720)  # 2.5 to 15 ms: one wave of a deep voice
    MATCH = 480
    GOOD = 0.6

    def __init__(self) -> None:
        self._pcm = np.zeros((0, 2), np.float32)
        self._at = 0
        self._out: int | None = None  # the clock at the end of what was played, None: silent
        self._fed = 0  # the clock when sound last came

    def put(self, pcm: np.ndarray, now: int) -> None:
        if not len(pcm):
            return
        drop = max(0, self._at - self.LAGS[1] - self.MATCH)
        self._pcm, self._at = np.concatenate([self._pcm[drop:], pcm.astype(np.float32)]), self._at - drop
        self._fed = now

    def take(self, now: int) -> tuple[np.ndarray, int] | None:
        """What is to be heard up to `now`, and the clock at its end. The clock counts samples."""
        parts = []
        if self._out is None:
            left = len(self._pcm) - self._at
            if left < self.START and (not left or now - self._fed < self.START):
                return None
            self._out = now - self.BLOCK
            block = self._block(now)
            block[: self.FADE] *= np.linspace(0, 1, self.FADE, dtype=np.float32)[:, None]
            parts.append(block)
            self._out += self.BLOCK
        while self._out is not None and self._out + self.BLOCK <= now:
            left = len(self._pcm) - self._at
            if left < self.BLOCK + self.FADE and now - self._fed > self.BRIDGE:
                rest = self._pcm[self._at :].copy()
                rest *= np.linspace(1, 0, len(rest), dtype=np.float32)[:, None]
                parts.append(rest)
                end = self._out + len(rest)
                self._at, self._out = len(self._pcm), None
                return self._whole(parts), end
            parts.append(self._block(now))
            self._out += self.BLOCK
        return (self._whole(parts), self._out) if parts else None

    @staticmethod
    def _whole(parts: list[np.ndarray]) -> np.ndarray:
        return np.concatenate(parts).round().clip(-32768, 32767).astype(np.int16)

    def _block(self, now: int) -> np.ndarray:
        at, left = self._at, len(self._pcm) - self._at
        if left < self.LOW and now - self._fed <= self.BRIDGE:
            lag, score = self._lag(back=True, least=self.BLOCK + self.FADE - left)
            if lag and (score > self.GOOD or left < self.LOW // 2):
                return self._splice(at - lag)
        elif left > self.HIGH:
            lag, score = self._lag(back=False)
            if lag and (score > self.GOOD or left > self.HIGH * 2):
                return self._splice(at + lag)
        return self._splice(at)

    def _splice(self, to: int) -> np.ndarray:
        """A block from `to` on, blended in when that is not where the last one ended."""
        block = self._pcm[to : to + self.BLOCK].copy()
        if to != self._at:
            old = self._pcm[self._at : self._at + self.FADE]
            weight = np.linspace(0, 1, self.FADE, dtype=np.float32)[: len(old), None]
            block[: len(old)] = old * (1 - weight) + block[: len(old)] * weight
        self._at = min(to + self.BLOCK, len(self._pcm))
        if len(block) < self.BLOCK:
            block = np.concatenate([block, np.zeros((self.BLOCK - len(block), 2), np.float32)])
        return block

    def _lag(self, back: bool, least: int = 0) -> tuple[int, float]:
        """How far to jump so that the sound goes on as it was, and how alike both places are."""
        low, high, at = max(self.LAGS[0], least), self.LAGS[1], self._at
        if back:
            high = min(high, at - self.MATCH)
            area = self._pcm[max(0, at - high - self.MATCH) : at]
        else:
            area = self._pcm[at : at + high + self.MATCH]
        if high < low:
            return 0, 0.0
        step = 4  # 12 kHz is enough to compare
        mono = area.sum(axis=1)
        mono = mono[: len(mono) // step * step].reshape(-1, step).mean(axis=1)
        size = self.MATCH // step
        own = mono[-size:] if back else mono[:size]
        rows = np.lib.stride_tricks.sliding_window_view(mono, size)
        lags = np.arange(low // step, high // step + 1)
        lags = lags[lags < len(rows)]
        if not len(lags):
            return 0, 0.0
        rows = rows[len(rows) - 1 - lags] if back else rows[lags]
        power = np.sqrt((rows * rows).sum(axis=1) * (own * own).sum())
        if power.max() < 1e4 * size:  # as good as silent: any place will do
            return int(lags[-1] * step), 1.0
        score = rows @ own / (power + 1)
        best = int(score.argmax())
        return int(lags[best] * step), float(score[best])


class SoundFeed:
    """The game's sound, sped up along with the game and without the gaps between its actions."""

    def __init__(self, source: SoundSource) -> None:
        self.source = source
        self._end = 0  # QPC of the newest sound
        self._smoother = Smoother()

    def release(self) -> None:
        self.source.release()
        self._smoother = Smoother()

    def poll(self, now: int) -> tuple[np.ndarray, int] | None:
        """New sound and the time at which the end of it was made (both clocks: QPC)."""
        freq = self.source.qpc_freq
        clock = now * SOUND_RATE // freq
        if (got := self.source.read()) is not None:
            pcm = np.frombuffer(got[0], np.int16).reshape(-1, 2)
            span = (got[1] - self._end) * SOUND_RATE / freq
            if self._end and 0 < span * FAST < len(pcm):
                pcm = fit(pcm, int(span))
            self._end = got[1]
            self._smoother.put(pcm, clock)
        if (out := self._smoother.take(clock)) is None:
            return None
        return out[0], (out[1] - Smoother.DELAY) * freq // SOUND_RATE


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
