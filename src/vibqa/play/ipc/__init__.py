"""Play transport over the shim's real-time stream."""

from .bridge import Inputs, RawFrameState, TurnStreamBridge

connect_shm = TurnStreamBridge.connect_shm

__all__ = ["Inputs", "RawFrameState", "TurnStreamBridge", "connect_shm"]
