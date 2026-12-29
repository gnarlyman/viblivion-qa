"""Read bounded reports and screenshots explicitly linked from an assistant reply."""

from __future__ import annotations

import base64
import io
import os
import re
from pathlib import Path
from urllib.parse import unquote

from fastapi import HTTPException
from PIL import Image
from pydantic import BaseModel, Field

from vibqa.config import AppConfig
from vibqa.ops.store import OpsStore
from vibqa.web.ai import _local_file

_MAX_BYTES = 2 * 1024 * 1024
_KINDS = {".md": "markdown", ".markdown": "markdown", ".json": "json", ".txt": "text", ".py": "text"}
_IMAGE_BYTES = 8 * 1024 * 1024
_IMAGES = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP", ".gif": "GIF"}
_HOME = Path.home()
_BRAIN = ".gemini/antigravity-cli/brain"
_RESERVED = getattr(os.path, "isreserved", lambda s: Path(s).is_reserved())


class DocumentRequest(BaseModel):
    message_id: int = Field(gt=0, le=2**63 - 1)
    links: list[str] = Field(min_length=1, max_length=8)


def _shared_artifact(parts: tuple[str, ...], suffix: str) -> bool:
    # Exports contain configuration and private logs too. Only expose linked evidence.
    if suffix in _IMAGES:
        match parts:
            case ("runtime", _, "ui", _):
                return True
            case ("artifacts", run, _) if run.startswith("vib_run_"):
                return True
            case ("worktrees", "pool", _, "docs", "assets", _):
                return True
            case ("worktrees", "pool", _, "var", _, "ui", _):
                return True
    return (len(parts) == 3 and parts[0] == "runtime" and parts[1].startswith("web-")
            and suffix == ".py")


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
        elif path.parts[0] in ("reviews", "runtime", "artifacts"):
            path = cfg.artifacts_root / path
        elif path.parts[0] == "docs":
            path = cfg.repo_root / path
        else:
            return None
    suffix = path.suffix.lower()
    if suffix not in _KINDS and suffix not in _IMAGES and suffix != ".log":
        raise HTTPException(415, "This file type does not support previews.")
    for root, folder in ((cfg.repo_root, "docs"), (_HOME, _BRAIN), (cfg.artifacts_root, "")):
        if not path.is_relative_to(root / folder):
            continue
        parts = path.relative_to(root).parts
        if any(part.endswith((" ", ".")) or ":" in part for part in parts):
            return None
        if suffix == ".log":
            if folder or parts != ("logs", "chat-rollover.log"):
                return None
        elif not folder and parts[0] != "reviews" and not _shared_artifact(parts, suffix):
            return None
        if folder == _BRAIN:
            relative = path.relative_to(root / folder)
            if (len(relative.parts) != 2 or path.suffix.lower() != ".md"
                    or not re.fullmatch(r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}", parts[-2])):
                return None
        if os.name == "nt" and any(_RESERVED(part) for part in parts):
            return None
        if found := _local_file(root, *parts):
            return found
        raise HTTPException(404, "The linked file is missing or no longer accessible.")
    return None


def _image(path: Path, data: bytes) -> dict[str, str]:
    fmt = _IMAGES[path.suffix.lower()]
    try:
        with Image.open(io.BytesIO(data), formats=[fmt]) as image:
            if image.width * image.height > 32_000_000:
                raise HTTPException(413, "Image exceeds the 32 megapixel preview limit.")
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(415, "The linked file is not a valid image.") from exc
    encoded = base64.b64encode(data).decode("ascii")
    return {"name": path.name, "kind": "image", "content": f"data:image/{fmt.lower()};base64,{encoded}"}


def preview_document(cfg: AppConfig, store: OpsStore, request: DocumentRequest) -> dict[str, str]:
    # Recheck every hop from persisted Markdown. Never trust a browser-supplied base directory.
    with store._conn() as conn:
        row = conn.execute(
            "SELECT content FROM chat_messages WHERE id=? AND role='assistant'", (request.message_id,)
        ).fetchone()
    text = row["content"] if row else ""
    path = None
    kind = "markdown"
    for index, href in enumerate(request.links):
        if (kind != "markdown" or not 0 < len(href) <= 2048
                or (f"]({href})" not in text and f"](<{href}>)" not in text)):
            raise HTTPException(404, "This link no longer matches the original message or document.")
        path = _document_path(cfg, href, path)
        if path is None:
            raise HTTPException(404, "This location is outside the shared preview folders.")
        is_image = path.suffix.lower() in _IMAGES
        limit = _IMAGE_BYTES if is_image else _MAX_BYTES
        try:
            with path.open("rb") as f:
                data = f.read(limit + 1)
            if len(data) > limit:
                raise HTTPException(413, f"File exceeds the {limit // 1024**2} MiB preview limit.")
            if is_image:
                if index + 1 != len(request.links):
                    raise HTTPException(404, "Images cannot contain document links.")
                return _image(path, data)
            text = data.decode("utf-8-sig")
            if "\x00" in text:
                raise HTTPException(415, "Not a text document")
        except UnicodeDecodeError as exc:
            raise HTTPException(415, "Preview requires UTF-8 text.") from exc
        except OSError as exc:
            raise HTTPException(404, "Unable to read the linked file.") from exc
        kind = _KINDS.get(path.suffix.lower(), "text")
    assert path is not None
    return {"name": path.name, "kind": kind, "content": text}
