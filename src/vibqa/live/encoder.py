"""H.264 with no frame held back: every frame in gives its packet out at once."""

from __future__ import annotations

import ctypes
from fractions import Fraction

import av
from av.codec.context import Flags
from av.video.frame import PictureType

from vibqa.live import fmp4
from vibqa.live.frames import BGRA_FORMATS, RGBA_FORMATS, Frame

KEY_EVERY_S = 2
# In order of preference. The GPU's encoder is a separate unit: it takes neither the game's shaders nor CPU.
_ENCODERS = (
    ("h264_nvenc", None, {
        "preset": "p4", "tune": "ull", "rc": "vbr", "cq": "23", "b": "0", "delay": "0", "zerolatency": "1",
        "forced-idr": "1", "spatial-aq": "1",
    }),
    ("libx264", "yuv420p", {"preset": "veryfast", "tune": "zerolatency", "crf": "23", "forced-idr": "1"}),
)


class Encoder:
    def __init__(self, frame: Frame, fps: int) -> None:
        if frame.format in BGRA_FORMATS:
            self.pix_fmt = "bgr0"
        elif frame.format in RGBA_FORMATS:
            self.pix_fmt = "rgb0"
        else:
            raise ValueError(f"unsupported picture format {frame.format}")
        self.source = (frame.width, frame.height, frame.format)
        self.width, self.height = frame.width & ~1, frame.height & ~1
        bitrate = min(60_000_000, max(4_000_000, int(self.width * self.height * fps * 0.35)))
        errors = []
        for name, pix_fmt, options in _ENCODERS:
            ctx = av.CodecContext.create(name, "w")
            ctx.width, ctx.height, ctx.pix_fmt = self.width, self.height, pix_fmt or self.pix_fmt
            ctx.time_base = Fraction(1, fmp4.TIMESCALE)
            ctx.framerate = Fraction(fps, 1)
            ctx.gop_size, ctx.max_b_frames = fps * KEY_EVERY_S, 0
            ctx.flags |= Flags.global_header
            ctx.options = {**options, "maxrate": str(bitrate), "bufsize": str(bitrate // 2)}
            try:
                ctx.open()
            except av.error.FFmpegError as exc:  # no free encoder session, or no NVIDIA GPU
                errors.append(f"{name}: {exc}")
                continue
            self.name, self._ctx, self._convert = name, ctx, pix_fmt
            break
        else:
            raise RuntimeError("no H.264 encoder: " + "; ".join(errors))
        sps, pps = fmp4.parameter_sets(bytes(self._ctx.extradata or b""))
        self.codec = fmp4.codec_string(sps)
        self.init = fmp4.init_segment(sps, pps, self.width, self.height)
        self._picture = av.VideoFrame(self.width, self.height, self.pix_fmt)

    def load(self, frame: Frame) -> None:
        """Copy the pixels out of shared memory."""
        picture = av.VideoFrame(self.width, self.height, self.pix_fmt)
        plane = picture.planes[0]
        if plane.line_size == frame.stride:
            ctypes.memmove(plane.buffer_ptr, frame.address, frame.stride * self.height)
        else:
            for y in range(self.height):
                ctypes.memmove(plane.buffer_ptr + y * plane.line_size, frame.address + y * frame.stride,
                               self.width * 4)
        self._picture = picture

    def encode(self, pts: int, key: bool) -> tuple[bytes, bool] | None:
        """The loaded picture at `pts`. Calling it again repeats the picture for a few bytes."""
        picture = self._picture.reformat(format=self._convert) if self._convert else self._picture
        picture.pts, picture.time_base = pts, Fraction(1, fmp4.TIMESCALE)
        picture.pict_type = PictureType.I if key else PictureType.NONE
        packets = self._ctx.encode(picture)
        if not packets:
            return None
        return b"".join(bytes(p) for p in packets), any(p.is_keyframe for p in packets)
