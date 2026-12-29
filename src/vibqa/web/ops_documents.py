"""Read bounded text documents explicitly linked from an assistant reply."""

from __future__ import annotations

import os
import re
from pathlib import Path
from urllib.parse import unquote

from fastapi import HTTPException
from pydantic import BaseModel, Field

from vibqa.config import AppConfig
from vibqa.ops.store import OpsStore
from vibqa.web.ai import _local_file

_MAX_BYTES = 2 * 1024 * 1024
_KINDS = {".md": "markdown", ".markdown": "markdown", ".json": "json", ".txt": "text", ".py": "text"}
_HOME = Path.home()
_BRAIN = ".gemini/antigravity-cli/brain"
_RESERVED = getattr(os.path, "isreserved", lambda s: Path(s).is_reserved())


class DocumentRequest(BaseModel):
    message_id: int = Field(gt=0, le=2**63 - 1)
    links: list[str] = Field(min_length=1, max_length=8)


def _document_path(cfg: AppConfig, href: str, parent: Path | None) -> Path | None:
    """Check lexical containment before touching disk, then reject links and junctions."""
    name = unquote(href.split("#", 1)[0]).replace("\\", "/")
    if name.lower().startswith("file:///"):
        name = name[7:]
        if re.match(r"^/[a-zA-Z]:/", name):
            name = name[1:]
    if name.startswith("//") or any(ord(ch) < 32 for ch in name):
        return None
    path = Path(name)
    if not path.is_absolute():
        if path.anchor or not path.parts:
            return None
        if parent:
            path = parent.parent / path
        elif path.parts[0] == "reviews":
            path = cfg.artifacts_root / path
        elif path.parts[0] == "docs":
            path = cfg.repo_root / path
        else:
            return None
    if path.suffix.lower() not in _KINDS:
        return None
    for root, folder in ((cfg.artifacts_root, "reviews"), (cfg.repo_root, "docs"), (_HOME, _BRAIN)):
        if not path.is_relative_to(root / folder):
            continue
        parts = path.relative_to(root).parts
        if any(part.endswith((" ", ".")) or ":" in part for part in parts):
            return None
        if folder == _BRAIN:
            relative = path.relative_to(root / folder)
            if (len(relative.parts) != 2 or path.suffix.lower() != ".md"
                    or not re.fullmatch(r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}", parts[-2])):
                return None
        if os.name == "nt" and any(_RESERVED(part) for part in parts):
            return None
        return _local_file(root, *parts)
    return None


def preview_document(cfg: AppConfig, store: OpsStore, request: DocumentRequest) -> dict[str, str]:
    # Recheck every hop from persisted Markdown. Never trust a browser-supplied base directory.
    with store._conn() as conn:
        row = conn.execute(
            "SELECT content FROM chat_messages WHERE id=? AND role='assistant'", (request.message_id,)
        ).fetchone()
    text = row["content"] if row else ""
    path = None
    kind = "markdown"
    for href in request.links:
        if (kind != "markdown" or not 0 < len(href) <= 2048
                or (f"]({href})" not in text and f"](<{href}>)" not in text)):
            raise HTTPException(404, "Document unavailable")
        path = _document_path(cfg, href, path)
        if path is None:
            raise HTTPException(404, "Document unavailable")
        try:
            with path.open("rb") as f:
                data = f.read(_MAX_BYTES + 1)
            if len(data) > _MAX_BYTES:
                raise HTTPException(413, "Document exceeds the 2 MiB preview limit")
            text = data.decode("utf-8-sig")
            if "\x00" in text:
                raise HTTPException(415, "Not a text document")
        except (OSError, UnicodeDecodeError) as exc:
            raise HTTPException(404, "Document unavailable") from exc
        kind = _KINDS[path.suffix.lower()]
    assert path is not None
    return {"name": path.name, "kind": kind, "content": text}
