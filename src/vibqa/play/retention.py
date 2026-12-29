"""How much disk the AI play sessions take, and the pictures of old ones as WebP (H-520).

A new session writes its pictures as WebP (`session._keep_frame`). The journals call every picture
`frames/tNNNN.png`, whatever its file is: `resolve_frame` gives the file. The packing of the logs is in
`play/packing.py`. `vibqa play pack` does both for sessions that have ended.
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import stat
import tempfile
import time
import zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageStat

from vibqa.crash_dumps import is_crash_exit_code
from vibqa.play import journal, packing, store
from vibqa.play.viewer import METHOD, QUALITY

# What is left of it, measured on whole sessions. The report calls what it says an estimate.
WEBP_FRACTION, LOG_FRACTION = 0.09, 0.012
ALIKE = 12.0  # mean difference of a color, of 255
WORKERS = 6  # pictures at a time: a stretch of two hours has 9,000
FRESH_H = 24.0  # somebody may still be looking at a session that ended today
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


def iter_records(folder: Path, stream: str = "turns", *, at: int | None = None):
    """Stream a session or a single chapter. Published chapters follow any legacy prefix.

    Old plain or packed journals may have a torn final line. New chapters must be
    sealed before inspection, so an active or interrupted shard cannot masquerade
    as a verified one.
    """
    from vibqa.play.soak.chapters import SEAL, STREAMS, read_chapter

    if stream not in STREAMS:
        raise ValueError("unknown play journal")
    folder = Path(folder)
    if folder.name == SEAL and folder.is_file():
        folder = folder.parent
    if (folder / SEAL).is_file():
        yield from read_chapter(folder, stream, at=at)
        return
    if folder.parent.name == "chapters":
        raise ValueError(f"Chapter is not sealed yet in {folder}")
    path = folder / f"{stream}.jsonl"
    if journal.kept(path):
        with journal.open_lines(path) as fp:
            for line in fp:
                if not line.endswith(b"\n"):
                    break
                row = json.loads(line)
                if at is None or row.get("turn") == at:
                    yield row
    chapters = folder / "chapters"
    if chapters.is_dir():
        folders = (p for p in chapters.iterdir() if p.name.isdecimal())
        for chapter in sorted(folders, key=lambda p: int(p.name)):
            if (chapter / SEAL).is_file():
                yield from read_chapter(chapter, stream, at=at)
    elif not journal.kept(path):
        raise FileNotFoundError(f"No {stream} journal in {folder}")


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


def crashed(folder: Path) -> bool:
    """Whether the game crashed or froze in it. Its pictures stay as exact as they are."""
    try:
        result = json.loads((folder / "result.json").read_bytes())
    except FileNotFoundError:
        result = {}
    ends = (result.get("game") or {}).values()
    return (
        result.get("stop_reason") in packing.CRASHED
        or any(isinstance(end, dict) and is_crash_exit_code(end.get("exit_code")) for end in ends)
        or (folder / "crash").is_dir()
        or any(folder.glob("*.dmp"))
    )


def _alike(one: Image.Image, other: Image.Image) -> bool:
    """The same picture, as far as WebP keeps it. Copies are 3 to 5 apart, another view mostly 20 or more."""
    return one.size == other.size and max(ImageStat.Stat(ImageChops.difference(one, other)).mean) < ALIKE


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
    """The copy beside the original, read back from the disk and compared. A pass that was cut off may have
    left one already."""
    info, dest = src.lstat(), src.with_suffix(".webp")
    if not _plain(info) or info.st_nlink != 1:
        return None
    with Image.open(src, formats=["PNG"]) as im:
        if im.mode != "RGB" or im.is_animated or im.width * im.height > 16_777_216:
            return None
        im.load()
        if not os.path.lexists(dest):
            buf = io.BytesIO()
            im.save(buf, format="WEBP", quality=QUALITY, method=METHOD)
            if buf.tell() >= info.st_size:
                return None
            _publish(dest, buf.getvalue())
        if not _ordinary(dest):
            return None
        with Image.open(dest, formats=["WEBP"]) as copy:
            if copy.is_animated or not _alike(im, copy.convert("RGB")):
                return None
    return info, dest.stat()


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


def _unchanged(path, then):
    now = path.lstat()
    return _plain(now) and (now.st_mtime_ns, now.st_size) == (then.st_mtime_ns, then.st_size)


def shrink(folder: Path) -> dict[str, int]:
    """The PNG pictures of a session that has ended become WebP. Those of a crash stay."""
    stats = {"converted": 0, "saved_bytes": 0, "skipped": 0}
    frames = folder / "frames"
    if not _session_id(folder.name) or store.is_active(folder) or not _ordinary(frames, True):
        return stats
    if not _tree(frames) or crashed(folder):
        return stats
    names = sorted(e.name for e in os.scandir(frames) if store.FRAME_RE.fullmatch(e.name))
    # Bound temporary disk use. A stop before unlink leaves two valid copies.
    with ThreadPoolExecutor(WORKERS) as pool:
        for start in range(0, len(names), 256):
            batch = names[start : start + 256]
            for name, ready in zip(batch, pool.map(lambda name: _try(frames / name), batch), strict=True):
                src = frames / name
                try:
                    if not ready or not _unchanged(src, ready[0]) or not _unchanged(
                            src.with_suffix(".webp"), ready[1]):
                        stats["skipped"] += 1
                        continue
                    src.unlink()
                except (FileNotFoundError, PermissionError):
                    # A Windows viewer may hold the PNG. Both copies are valid on a retry.
                    stats["skipped"] += 1
                    continue
                stats["converted"] += 1
                stats["saved_bytes"] += ready[0].st_size - ready[1].st_size
    left = set(os.listdir(frames))
    _relink(folder, {f"{n[:-5]}.png" for n in left if n.endswith(".webp")} - left)
    return stats


def report(root: Path, *, session=None):
    """Allocated logical file bytes and retained growth by UTC modification date. Never changes files."""
    if not _tree(root):
        raise ValueError("Sessions root is missing or linked")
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
        row = dict(session=folder.name, bytes=0, frames_bytes=0, png_bytes=0, log_bytes=0, state="closed")
        try:
            if store.is_active(folder):
                row["state"] = "running"
            elif crashed(folder):
                row["state"] = "crashed"
            for path, info in _walk(folder):
                size = info.st_size
                row["bytes"] += size
                days[int(info.st_mtime // 86400)] += size
                if path.parent.name.startswith("mailbox") or path.name in packing.LOGS:
                    row["log_bytes"] += size
                elif path.parent == folder / "frames":
                    row["frames_bytes"] += size
                    if store.FRAME_RE.fullmatch(path.name):
                        row["png_bytes"] += size
        except (OSError, ValueError, TypeError, AttributeError):
            row["state"] = "partial"
        saving = 0 if row["state"] in ("running", "partial") else row["log_bytes"] * (1 - LOG_FRACTION)
        if row["state"] == "closed":
            saving += row["png_bytes"] * (1 - WEBP_FRACTION)
        row["estimated_saving"] = round(saving)
        rows.append(row)
    rows.sort(key=lambda x: (-x["bytes"], x["session"]))
    return {
        "root": str(root),
        "free_bytes": usage.free,
        "session_count": len(rows),
        "states": dict(Counter(s["state"] for s in rows)),
        **{key: sum(s[key] for s in rows)
           for key in ("bytes", "frames_bytes", "png_bytes", "log_bytes", "estimated_saving")},
        "retained_bytes_by_modified_day_utc": {
            datetime.fromtimestamp(day * 86400, UTC).date().isoformat(): days[day] for day in sorted(days)
        },
        "sessions": rows,
    }


def _gb(n: float) -> str:
    return f"{n / 1e9:,.3f} GB"


def storage_cli(root, args):
    try:
        data = report(root, session=args.session)
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc
    if args.json:
        print(json.dumps(data, indent=2))
        return 0
    print(
        f"{data['session_count']} sessions, {_gb(data['bytes'])} total, {_gb(data['frames_bytes'])} frames, "
        f"{_gb(data['free_bytes'])} volume free"
    )
    print("Read only. Excludes _nodes and links.", data["states"])
    print("PNG pictures", _gb(data["png_bytes"]), "unpacked logs", _gb(data["log_bytes"]),
          "`vibqa play pack` would save about", _gb(data["estimated_saving"]))
    print("Retained bytes by last modification day (UTC)")
    for day, count in list(data["retained_bytes_by_modified_day_utc"].items())[-7:]:
        print(day, _gb(count))
    print("      Total       Frames  Status       Session")
    for row in data["sessions"][: max(0, args.limit)]:
        print(f"{_gb(row['bytes']):>11}  {_gb(row['frames_bytes']):>11}  {row['state']:<12} {row['session']}")
    return 0


def _rested(folder: Path, hours: float) -> bool:
    """Ended, and nothing was written to it for so long."""
    own = (p for p in folder.glob("*.json*") if p.name != journal.CONTENTS)
    newest = max((p.stat().st_mtime for p in own), default=0.0)
    return bool(newest) and time.time() - newest >= hours * 3600


def pack_cli(root: Path, args: Any) -> int:
    """The named sessions, or all that have ended a day ago. One that fails is told and left as it was.
    `--check` changes nothing: it reads what is packed and compares it with what it was."""
    if bool(args.session_ids) == bool(args.all):
        raise SystemExit("Name the sessions, or --all")
    if not _tree(root):
        raise SystemExit("Sessions root is missing or linked")
    for sid in args.session_ids:
        if not _session_id(sid) or not _ordinary(root / sid, True):
            raise SystemExit(f"Unknown session {sid}")
        if store.is_active(root / sid):
            raise SystemExit(f"{sid} is still running")
    if args.undo:
        for sid in args.session_ids:
            print(sid, "unpacked", ", ".join(packing.unpack(root / sid)) or "nothing")
        return 0
    part, parts = (int(n) for n in args.shard.split("/"))
    # By the name and not by the place in the list: sessions come and go while one of the parts starts anew.
    folders = [root / sid for sid in args.session_ids] or [
        p for p in sorted(root.iterdir()) if _session_id(p.name) and _ordinary(p, True)
        and zlib.crc32(p.name.encode()) % parts == part]
    began, failed, total = time.monotonic(), 0, Counter()
    for n, folder in enumerate(folders, 1):
        try:
            if args.check:
                if wrong := packing.check(folder):
                    raise ValueError("; ".join(wrong))
                total["checked"] += (folder / journal.CONTENTS).is_file()
            elif args.all and (store.is_active(folder) or not _rested(folder, FRESH_H)):
                total["left alone"] += 1
            else:
                with packing.alone(folder) as mine:
                    if not mine:
                        total["left alone"] += 1
                        continue
                    logs = packing.pack(folder)
                    pictures = shrink(folder) if args.pictures else {}
                total["saved"] += logs["before"] - logs["after"] + pictures.get("saved_bytes", 0)
                total["files"] += logs["files"]
                total["pictures"] += pictures.get("converted", 0)
        except packing.FAILED as exc:
            print(f"{folder.name}: {exc!r}", flush=True)
            failed += 1
        if args.check and n == len(folders):
            print(f"{total['checked']} packed sessions read back, {failed} with something wrong, "
                  f"{time.monotonic() - began:.0f} s", flush=True)
        elif not args.check and (n % 25 == 0 or n == len(folders)):
            print(f"{n} of {len(folders)}: {_gb(total['saved'])} saved, {total['files']} log files and "
                  f"{total['pictures']} pictures, {total['left alone']} left alone, {failed} failed, "
                  f"{time.monotonic() - began:.0f} s", flush=True)
    return 1 if failed else 0
