"""Live video of AI play sessions: frames from the game's shim, H.264, browser viewers and recordings.

The shim offers presented frames and mixed sound in shared memory while somebody asks (live_video.inl and
live_sound.inl in tools/vib_shim).
One streamer process per watched game encodes them once and gives the same stream to every viewer and to
the recording. The WebUI's server only passes bytes on. See docs/AI_PLAY_DESIGN.md, "Live video".
"""
