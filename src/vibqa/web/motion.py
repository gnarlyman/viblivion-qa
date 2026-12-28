"""Serve local motion lab viewers and their captured frames."""

from __future__ import annotations

import json
import re
import stat
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, Response

_LAB_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
_RUN_NAME = re.compile(r"vib_run_([1-9][0-9]*)")
_FRAME_NAME = re.compile(r"vib_f[0-9]{5,}\.png")
_DATA_MARKER = "const data="
_FRAME_PREFIX = "'../artifacts/vib_run_'"
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_BUFFER_LIMIT = 1024 * 1024
_VIEWER_HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
        "img-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


def _local_path(root: Path, *parts: str, directory: bool = False) -> Path | None:
    """Accept ordinary directories and files below the configured root."""
    path = root
    try:
        for index, part in enumerate(parts):
            path /= part
            info = path.lstat()
            # Windows junctions and other reparse points are not necessarily symlinks.
            if stat.S_ISLNK(info.st_mode) or (
                getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            ):
                return None
            expected = stat.S_ISDIR if directory or index < len(parts) - 1 else stat.S_ISREG
            if not expected(info.st_mode):
                return None
    except OSError:
        return None
    return path


def _lab_parts(lab: str) -> tuple[str, ...] | None:
    if lab == "root":
        return ()
    if lab == "~root":
        return ("scratch", "root")
    if _LAB_NAME.fullmatch(lab):
        return ("scratch", lab)
    return None


def _review(root: Path, lab: str) -> tuple[tuple[str, ...], Path] | None:
    parts = _lab_parts(lab)
    if parts is None or (page := _local_path(root, *parts, "motion", "review.html")) is None:
        return None
    try:
        info = page.stat()
        if _complete(page, info.st_mtime_ns, info.st_size, info.st_ino):
            return parts, page
    except OSError:
        pass
    return None


@lru_cache(maxsize=64)
def _complete(page: Path, mtime_ns: int, size: int, inode: int) -> bool:
    # Validate paths on every request, but avoid rereading 128 KiB of
    # unchanged HTML for every individual frame during playback.
    try:
        # The motion generator writes its data marker inline in the template.
        # Read both ends so discovery skips incomplete generated pages without
        # loading their measurements.
        with page.open("rb") as stream:
            prefix = stream.read(65536)
            stream.seek(max(0, size - 65536))
            suffix = stream.read()
        if not prefix.lower().startswith(b"<!doctype html>") or b"<script>" not in prefix:
            return False
        if not re.search(rb"const data=\s*\[\s*\{", prefix):
            return False
        if not re.search(rb"</script>\s*</html>\s*$", suffix, re.I) or _FRAME_PREFIX.encode() not in suffix:
            return False
    except OSError:
        return False
    return True


def _viewer(page: Path) -> str | None:
    try:
        before, marker, tail = page.read_text(encoding="utf-8").partition(_DATA_MARKER)
        if not marker:
            return None
        tail = tail.lstrip()
        data, end = json.JSONDecoder().raw_decode(tail)
    except (OSError, ValueError):
        return None
    after = tail[end:]
    if not data or not isinstance(data, list) or _FRAME_PREFIX not in after:
        return None
    # Measurements are embedded in the script. Keep their text from terminating
    # the script element, and scope its artifact URLs to the selected lab.
    encoded = json.dumps(data).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    # The standalone viewer eagerly buffers both recordings on selection.
    # On the web this ties up the browser's connections for hundreds of PNGs.
    # Show the requested frame immediately and let Play start the full buffer.
    after = after.replace("preloadTimer=setTimeout(()=>{if(!document.hidden)prepare()},180);", "")
    return before + marker + encoded + after.replace(_FRAME_PREFIX, "'artifacts/vib_run_'", 1)


def register_motion_routes(app: FastAPI, artifacts_root: Path) -> None:
    """Register motion discovery, the sandboxed viewer, and its PNG endpoint."""
    root = artifacts_root.resolve()

    @app.get("/api/motion")
    def motion_labs() -> dict:
        ids = ["root"]
        scratch = _local_path(root, "scratch", directory=True)
        if scratch is not None:
            try:
                ids.extend(
                    "~root" if child.name == "root" else child.name
                    for child in scratch.iterdir()
                    if _LAB_NAME.fullmatch(child.name)
                )
            except OSError:
                pass
        labs = []
        for lab in ids:
            found = _review(root, lab)
            if found is None:
                continue
            parts, page = found
            try:
                updated = page.stat().st_mtime
                filenames = [
                    entry.name
                    for entry in page.parent.iterdir()
                    if _local_path(root, *parts, "motion", entry.name) is not None
                ]
            except OSError:
                continue
            labs.append(
                {
                    "id": lab,
                    "label": parts[-1] if parts else "Motion lab",
                    "review_url": f"/api/motion/{lab}/review.html",
                    "updated_at": datetime.fromtimestamp(updated, UTC).isoformat(),
                    "runs": sum(bool(re.fullmatch(r"[1-9][0-9]*\.json", name)) for name in filenames),
                    "pairs": sum(name.startswith("pair-") and name.endswith(".json") for name in filenames),
                }
            )
        labs.sort(key=lambda entry: (entry["updated_at"], entry["id"]), reverse=True)
        return {"latest": labs[0] if labs else None, "labs": labs}

    @app.get("/api/motion/{lab}/review.html", response_class=HTMLResponse)
    def motion_review(lab: str) -> HTMLResponse:
        found = _review(root, lab)
        if found is None or (body := _viewer(found[1])) is None:
            raise HTTPException(404, "Motion viewer not found")
        return HTMLResponse(body, headers=_VIEWER_HEADERS)

    @app.get("/api/motion/{lab}/artifacts/{run}/{frame}")
    def motion_frame(lab: str, run: str, frame: str) -> Response:
        run_match = _RUN_NAME.fullmatch(run)
        if run_match is None or not _FRAME_NAME.fullmatch(frame):
            raise HTTPException(404, "Motion frame not found")
        found = _review(root, lab)
        if found is None:
            raise HTTPException(404, "Motion frame not found")
        parts, _ = found
        recording = _local_path(root, *parts, "motion", f"{run_match[1]}.json")
        capture = _local_path(root, *parts, "artifacts", run, frame)
        if recording is None or capture is None:
            raise HTTPException(404, "Motion frame not found")
        # Send ordinary 640x480 PNGs in one read. FileResponse reopens each
        # capture and dispatches a separate thread-pool job per 64 KiB chunk.
        try:
            with capture.open("rb") as stream:
                data = stream.read(_BUFFER_LIMIT + 1)
        except OSError as exc:
            raise HTTPException(404, "Motion frame not found") from exc
        if not data.startswith(_PNG_SIGNATURE):
            raise HTTPException(404, "Motion frame not found")
        headers = {
            "X-Content-Type-Options": "nosniff",
            "Content-Encoding": "identity",  # Skip GZip for already-compressed PNGs.
            "Cache-Control": "private, max-age=3600",
        }
        if len(data) > _BUFFER_LIMIT:
            return FileResponse(capture, media_type="image/png", headers=headers)
        return Response(data, media_type="image/png", headers=headers)
