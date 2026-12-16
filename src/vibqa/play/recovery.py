"""Checkpoint selection shared by the play loop and the offline evidence audit."""

from __future__ import annotations

from typing import Any

MAX_RECOVERIES = 3


def recovery_node(result: dict[str, Any], from_node: str, retried: set[str]) -> str:
    for node in reversed(result.get("nodes") or []):
        if not isinstance(node, dict) or node.get("error"):
            continue
        nid = node.get("node_id")
        if isinstance(nid, str) and nid and nid not in retried:
            return nid
    return from_node if from_node not in retried else ""
