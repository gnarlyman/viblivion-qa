"""Read-only session accounting and opt-in retention of future, closed skill captures.

Journal frame names are stable identifiers. Only ordinary in-world skill steps can have a
smaller physical WebP sibling. All model, human, menu and discovery evidence stays PNG.
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import stat
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from PIL import Image

from vibqa.play import journal, store

QUALITY = 80
# Measured sample of 60 gameplay screenshots at 640x480. Reports label projections as estimates.
WEBP_FRACTION = 0.07
WORKERS = 6  # pictures at a time: a stretch of two hours has 9,000
_LOGICAL = re.compile(r"frames/(t[0-9]{4,6})\.png")
_LINK = re.compile(rb'((?:href|src)="frames/)(t[0-9]{4,6}\.png)"')


def _session_id(name: str) -> bool:
    return (
        bool(store.SESSION_ID_RE.fullmatch(name))
        and not name.startswith(("_", "."))
        and not name.endswith(".")
    )


def _plain(info, directory=False):
    return not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT and (
        stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
    )


def _ordinary(path, directory=False):
    try:
        return _plain(path.lstat(), directory)
    except OSError:
        return False


def _tree(path):
    """Check each ancestor before opening the next, including the configured root."""
    path = path.absolute()
    return all(p.name.casefold() != "_nodes" and _ordinary(p, True) for p in (*reversed(path.parents), path))


def resolve_frame(folder: Path, frame: str | None) -> str | None:
    """Return an evidence link for an audit without changing the source journal."""
    if isinstance(frame, str) and (match := _LOGICAL.fullmatch(frame)):
        webp = f"frames/{match[1]}.webp"
        if not (folder / frame).exists() and _ordinary(folder / webp):
            return webp
    return frame


def _walk(folder):
    with os.scandir(folder) as entries:
        for ent in entries:
            if ent.name.casefold() == "_nodes":
                continue
            try:
                info = ent.stat(follow_symlinks=False)
            except FileNotFoundError:
                continue
            if _plain(info, True):
                yield from _walk(Path(ent.path))
            elif _plain(info):
                yield Path(ent.path), info


def _references(docs):
    """Use the checkout's docs even when the play package runs from a frozen copy."""
    if docs is None:
        docs = next(
            (p / "docs" for p in Path(__file__).parents if (p / "docs/ISSUE_TRACKER.md").is_file()), None
        )
    if not docs or not _tree(docs):
        raise ValueError("Cannot check documentation references")
    tokens = set()
    for path, _ in _walk(docs):
        tokens.add(path.stem.casefold())
        if path.suffix.lower() in {".md", ".txt", ".json", ".jsonl", ".html", ".csv", ".py", ".rst", ".yml"}:
            for token in re.findall(rb"[a-z0-9_.-]+", path.read_bytes().lower()):
                name = token.decode("ascii").strip(".-")
                tokens.add(name)
                # Saved reports are often linked as <sid>-audit.json or <sid>.log.
                tokens.add(name.split(".")[0].removesuffix("-audit"))
    return tokens


def _cited(sid, tokens):
    name = sid.casefold()
    # Trial reports also use cNN to refer to sig_cNN.
    return name in tokens or (name.startswith("sig_c") and name[4:] in tokens)


def _json(path):
    if not _ordinary(path):
        return {}
    value = json.loads(path.read_bytes())
    return value if isinstance(value, dict) else {}


def _closed(folder, *, opt_in):
    sid = folder.name
    if not _session_id(sid) or not _tree(folder / "frames"):
        return None
    manifest = _json(folder / "manifest.json")
    if opt_in and manifest.get("compact_skill_frames") is not True:
        return None
    result = _json(folder / "result.json")
    if not _ordinary(folder / "status.jsonl") or not _ordinary(folder / "turns.jsonl"):
        return None
    status = journal.last_line(folder / "status.jsonl")
    if not isinstance(status, dict) or any(x.get("session_id") != sid for x in [manifest, result, status]):
        return None
    if status.get("state") != "finished" or not result.get("finished_at"):
        return None
    if result.get("stop_reason") not in {
        "complete",
        "done",
        "exited",
        "dead",
        "max_turns",
        "wall_limit",
        "max_active_ms",
        "give_up",
        "stalled",
        "stopped",  # how each stretch of a career ends: 33 of the 99 sessions of `batch1` (H-520)
        "disk_low",
    }:
        return None
    if not (result.get("records") == status.get("records") and type(result.get("records")) is int):
        return None
    return status


def _candidates(folder, status):
    # One physical frame may also be a later model/human summary. Defer decisions until EOF.
    protected = {"t0000.png", Path(str(status.get("latest_frame") or "")).name}
    eligible = set()
    n = 0
    with (folder / "turns.jsonl").open("rb") as stream:
        for line in stream:
            if not line.endswith(b"\n"):
                raise ValueError("Incomplete turns journal")
            row = json.loads(line)
            if not isinstance(row, dict) or type(row.get("turn")) is not int:
                raise ValueError("Invalid turn")
            if any(
                row.get(key) is not None and not isinstance(row[key], dict)
                for key in ("action", "before", "after")
            ):
                raise ValueError("Invalid observation or action")
            n += 1
            if not row.get("frame"):
                continue
            match = _LOGICAL.fullmatch(str(row["frame"]))
            if not match:
                raise ValueError("Unexpected frame path")
            name = match[1] + ".png"
            if (
                row.get("actor") == "skill"
                and type(row.get("seq")) is int
                and not row.get("checkpoint")
                and row.get("phase") not in ("dialogue", "checkpoint", "preroll")
                and (row.get("action") or {}).get("type") == "skill_step"
                and all((row.get(key) or {}).get("mode") == 1 for key in ("before", "after"))
                and name not in eligible
            ):
                eligible.add(name)
            else:
                protected.add(name)
    if n != status["records"]:
        raise ValueError("Turn count differs from the final status")
    # Driver inputs can be distinct from the frame at the end of the model turn.
    log = folder / "driver_io.jsonl"
    if os.path.lexists(log):
        if not _ordinary(log):
            raise ValueError("Linked driver log")
        with log.open("rb") as stream:
            for line in stream:
                item = json.loads(line)
                if not isinstance(item, dict) or not line.endswith(b"\n"):
                    raise ValueError("Invalid driver log")
                shot = item.get("screenshot")
                if isinstance(shot, str):
                    protected.add(shot.replace("\\", "/").rsplit("/", 1)[-1])
    return eligible - protected


def _encode(src):
    with Image.open(src, formats=["PNG"]) as im:
        if im.mode != "RGB" or im.is_animated or im.width * im.height > 16_777_216:
            return None
        buf = io.BytesIO()
        im.save(buf, format="WEBP", quality=QUALITY)
        return im.size, buf.getvalue()


def _publish(path, data, *, replace=False):
    """Publish a complete file. Never overwrite a pre-existing frame, even after a crash."""
    tmp = tempfile.NamedTemporaryFile(dir=path.parent, prefix=".compact-", delete=False)
    temp = Path(tmp.name)
    try:
        with tmp:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        if replace:
            if path.name != "timeline.html":
                raise ValueError("Only the closed timeline may be republished")
            os.replace(temp, path.parent / "timeline.html")
        else:
            os.link(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _prepare(src):
    info = src.lstat()
    if not _plain(info) or info.st_nlink != 1:
        return None
    encoded = _encode(src)
    if not encoded or len(encoded[1]) >= info.st_size:
        return None
    size, data = encoded
    dest = src.with_suffix(".webp")
    if not os.path.lexists(dest):
        _publish(dest, data)
    if not _ordinary(dest) or dest.stat().st_size != len(data) or dest.read_bytes() != data:
        return None
    with Image.open(dest, formats=["WEBP"]) as im:
        im.load()
        if im.size != size or im.is_animated:
            return None
    return info, data


def _try(src):
    try:
        return _prepare(src)
    except (OSError, ValueError, KeyError, Image.DecompressionBombError):
        return None


def _relink(folder, names):
    # Generated HTML must also work from disk, without the WebUI's .png fallback.
    html = folder / "timeline.html"
    if not os.path.lexists(html):
        return
    if not _ordinary(html):
        raise ValueError("Unsafe timeline")

    def physical(m):
        name = m[2].decode("ascii")
        return m[1] + m[2][:-3] + b'webp"' if name in names else m[0]

    old = html.read_bytes()
    new = _LINK.sub(physical, old)
    if new != old:
        _publish(html, new, replace=True)


def compact_closed(folder: Path, *, docs: Path | None = None) -> dict:
    """Only for the end-of-session hook, after closing journals. No conversion CLI for old sessions."""
    stats = {"converted": 0, "saved_bytes": 0, "skipped": 0}
    status = _closed(folder, opt_in=True)
    if not status or _cited(folder.name, _references(docs)):
        return stats
    names = sorted(_candidates(folder, status))
    frames = folder / "frames"
    # Bound temporary disk use. A crash before unlink leaves two valid copies.
    for start in range(0, len(names), 256):
        batch = [name for name in names[start : start + 256] if _ordinary(frames / name)]
        with ThreadPoolExecutor(WORKERS) as pool:
            found = list(pool.map(lambda name: _try(frames / name), batch))
        ready = {name: candidate for name, candidate in zip(batch, found, strict=True) if candidate}
        stats["skipped"] += len(batch) - len(ready)
        if not ready:
            continue
        if not _tree(frames):
            raise ValueError("Session directory changed during compaction")
        _relink(folder, ready)
        for name, (original, data) in ready.items():
            src = frames / name
            dest = src.with_suffix(".webp")
            now = src.lstat()
            if (
                not _plain(now)
                or not os.path.samestat(now, original)
                or now.st_mtime_ns != original.st_mtime_ns
                or now.st_size != original.st_size
                or not _ordinary(dest)
                or dest.stat().st_size != len(data)
                or dest.read_bytes() != data
            ):
                stats["skipped"] += 1
                continue
            try:
                src.unlink()
            except PermissionError:
                # A Windows viewer may hold the PNG. Both copies are valid on a retry.
                stats["skipped"] += 1
                continue
            stats["converted"] += 1
            stats["saved_bytes"] += original.st_size - len(data)
    return stats


def report(root: Path, *, session=None, scan_turns=False, docs=None):
    """Allocated logical file bytes and retained growth by UTC modification date. Never changes files."""
    if not _tree(root):
        raise ValueError("Sessions root is missing or linked")
    refs = _references(docs)
    if session is not None:
        if not _session_id(session) or not _ordinary(root / session, True):
            raise ValueError("Unknown or unsafe session ID")
        folders = [root / session]
    else:
        folders = [p for p in root.iterdir() if _session_id(p.name) and _ordinary(p, True)]
    usage = shutil.disk_usage(root)
    days = Counter()
    rows = []
    for folder in folders:
        if not (_ordinary(folder / "manifest.json") or _ordinary(folder / "frames", True)):
            if session:
                raise ValueError("No session manifest")
            continue
        row = dict(
            session=folder.name,
            bytes=0,
            frames_bytes=0,
            png_bytes=0,
            eligible_bytes=0,
            estimated_saving=0,
            state="closed",
        )
        try:
            candidates = None
            if _cited(folder.name, refs):
                row["state"] = "cited"
            elif not (status := _closed(folder, opt_in=False)):
                row["state"] = "ineligible"
            elif scan_turns or session:
                candidates = _candidates(folder, status)
            else:
                row["state"] = "unscanned"
        except (OSError, ValueError, TypeError, AttributeError):
            row["state"] = "unreadable"
        try:
            frames = folder / "frames"
            for path, info in _walk(folder):
                size = info.st_size
                row["bytes"] += size
                days[int(info.st_mtime // 86400)] += size
                if path.parent == frames:
                    row["frames_bytes"] += size
                    if store.FRAME_RE.fullmatch(path.name):
                        row["png_bytes"] += size
                        # DirEntry reports zero links on Windows. Use lstat for destructive decisions.
                        if candidates is not None and path.name in candidates and info.st_nlink in (0, 1):
                            row["eligible_bytes"] += size
        except OSError:
            row["state"] = "partial"
            row["eligible_bytes"] = 0
        row["estimated_saving"] = round(row["eligible_bytes"] * (1 - WEBP_FRACTION))
        rows.append(row)
    rows.sort(key=lambda x: (-x["bytes"], x["session"]))
    return {
        "root": str(root),
        "free_bytes": usage.free,
        "session_count": len(rows),
        "states": dict(Counter(s["state"] for s in rows)),
        "bytes": sum(s["bytes"] for s in rows),
        "frames_bytes": sum(s["frames_bytes"] for s in rows),
        "png_ceiling_bytes": sum(s["png_bytes"] for s in rows if s["state"] in ("unscanned", "closed")),
        "eligible_bytes": sum(s["eligible_bytes"] for s in rows),
        "estimated_saving": sum(s["estimated_saving"] for s in rows) if session or scan_turns else None,
        "assumed_webp_fraction": WEBP_FRACTION,
        "retained_bytes_by_modified_day_utc": {
            datetime.fromtimestamp(day * 86400, UTC).date().isoformat(): days[day] for day in sorted(days)
        },
        "sessions": rows,
    }


def storage_cli(root, args):
    try:
        data = report(root, session=args.session, scan_turns=args.scan_turns)
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc
    if args.json:
        print(json.dumps(data, indent=2))
        return 0

    def gb(n):
        return f"{n / 1e9:,.3f} GB"

    print(
        f"{data['session_count']} sessions, {gb(data['bytes'])} total, {gb(data['frames_bytes'])} frames, "
        f"{gb(data['free_bytes'])} volume free"
    )
    print("Read only. Excludes _nodes and links.", data["states"])
    print("Uncited closed PNG ceiling", gb(data["png_ceiling_bytes"]))
    if data["estimated_saving"] is None:
        print("For projected savings, use --scan-turns or --session ID to check exact frame references.")
    else:
        print(
            "Candidate PNGs",
            gb(data["eligible_bytes"]),
            "estimated saving",
            gb(data["estimated_saving"]),
            "(WebP q80 at 7% of PNG size, projection only)",
        )
    print("Retained bytes by last modification day (UTC)")
    for day, count in list(data["retained_bytes_by_modified_day_utc"].items())[-7:]:
        print(day, gb(count))
    print("      Total       Frames  Status       Session")
    for row in data["sessions"][: max(0, args.limit)]:
        print(f"{gb(row['bytes']):>11}  {gb(row['frames_bytes']):>11}  {row['state']:<12} {row['session']}")
    return 0
