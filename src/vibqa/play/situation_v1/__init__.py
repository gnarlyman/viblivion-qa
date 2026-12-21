"""Experimental Situation Model v1 for autonomous Oblivion play (`decision_mode="situation-v1"`).

Strictly isolated from the Classic decision model:
- `situation_v1` may import stable low-level utilities from `vibqa.play` (`protocol`, `navguide`, etc.).
- Nothing in `vibqa.play` may eagerly import `situation_v1`; only the lazy dispatch seam in
  `PlaySession` loads it when `PlayOptions.decision_mode == "situation-v1"`.
"""

from __future__ import annotations

MODE_ID = "situation-v1"
SCHEMA_VERSION = 1
SUPPORTED_OBS_TIERS = ("player", "assist", "oracle")

__all__ = ["MODE_ID", "SCHEMA_VERSION", "SUPPORTED_OBS_TIERS"]
