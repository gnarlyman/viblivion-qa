"""The logs of a finished session in a few small files (H-520).

Every line of `turns.jsonl` and `status.jsonl` says much the same as the one before: they pack to a
hundredth. The shim's mailbox is 30,000 files after two hours, and packs to a fiftieth.

    turns.jsonl    turns.jsonl.xz, with the last steps in turns.tail.jsonl for the page
    status.jsonl   status.jsonl.xz, with the last line in status.json
    mailbox*/      mailbox*.tar.xz
    packed.json    size, time and SHA-256 of what was packed

An original goes only after its copy has been read back and is the same, byte for byte. If the pass is cut
off, both are there and the next one goes on. `journal.open_lines` reads a journal either way, `mailbox` gives
the shim's files either way, and `unpack` puts everything back as it was.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import lzma
import os
import stat
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from vibqa.play import journal, store

LOGS = ("turns.jsonl", "status.jsonl")
BOX = ".tar.xz"
LOCK = "packing.lock"
SMALL = 4_000_000  # bytes: a session with less in these files stays as it is
TAIL = 1 << 20  # bytes of the last steps: as many as the page looks at (situation_v1/watch.py)
CHUNK = 8 << 20
PRESET = 1  # 120:1 at 240 MB/s. 6 gives little more and takes ten times as long
READERS = 8
FAILED = (OSError, ValueError, EOFError, lzma.LZMAError, tarfile.TarError)
CRASHED = frozenset(("game_exited", "obs_timeout", "shim_exit"))  # how a session ends when the game does


def _plain(info: os.stat_result, kind: Any = stat.S_ISREG) -> bool:
    linked = getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    return kind(info.st_mode) and not linked


def _boxes(folder: Path) -> list[Path]:
    return [box for box in sorted(folder.glob("mailbox*")) if _plain(box.lstat(), stat.S_ISDIR)]


def _files(box: Path) -> dict[str, os.stat_result]:
    """The files of a mailbox. It has no folders and no links. One that has is left alone."""
    out = {}
    with os.scandir(box) as entries:
        for entry in entries:
            info = entry.stat(follow_symlinks=False)
            if not _plain(info):
                raise ValueError(f"{box.name} has more in it than files: {entry.name}")
            out[entry.name] = info
    return dict(sorted(out.items()))


def _contents(folder: Path) -> dict[str, Any]:
    try:
        return json.loads((folder / journal.CONTENTS).read_bytes())
    except (OSError, ValueError):
        return {}


def _write(path: Path, data: bytes, at_ns: int | None = None) -> None:
    """A whole file under its name, or none."""
    part = path.with_name(path.name + ".part")
    part.write_bytes(data)
    if at_ns is not None:
        os.utime(part, ns=(at_ns, at_ns))
    os.replace(part, path)


def _digest(stream: Any, into: Any = None) -> tuple[int, str]:
    total, sha = 0, hashlib.sha256()
    while data := stream.read(CHUNK):
        total += len(data)
        sha.update(data)
        if into is not None:
            into.write(data)
    return total, sha.hexdigest()


def _pack_log(path: Path, info: os.stat_result) -> dict[str, Any]:
    """The packed copy, read back. The original stays for now."""
    goal = journal.packed(path)
    if goal.is_file():  # the last pass was cut off before it took the original away
        with path.open("rb") as src:
            was = _digest(src)
        copy = goal
    else:
        copy = goal.with_name(goal.name + ".part")
        with path.open("rb") as src, lzma.open(copy, "wb", preset=PRESET) as out:
            was = _digest(src, out)
    with lzma.open(copy, "rb") as back:
        if _digest(back) != was or was[0] != info.st_size:
            raise ValueError(f"{goal.name} is not the same as {path.name}")
    if copy != goal:
        os.utime(copy, ns=(info.st_mtime_ns, info.st_mtime_ns))
        os.replace(copy, goal)
    return {"bytes": was[0], "mtime_ns": info.st_mtime_ns, "sha256": was[1], "packed": goal.stat().st_size}


def _in_box(goal: Path) -> dict[str, tuple[int, bytes]]:
    out = {}
    with tarfile.open(goal, "r:xz") as tar:
        for member in tar:
            data = tar.extractfile(member)
            if data is None:
                raise ValueError(f"{goal.name} has more in it than files")
            raw = data.read()
            out[member.name] = len(raw), hashlib.sha256(raw).digest()
    return out


def _pack_box(box: Path, files: dict[str, os.stat_result], pool: ThreadPoolExecutor) -> dict[str, Any]:
    goal = box.with_name(box.name + BOX)

    def read(name: str) -> bytes:
        return (box / name).read_bytes()

    names, sums = list(files), {}
    copy = goal if goal.is_file() else goal.with_name(goal.name + ".part")
    with contextlib.ExitStack() as stack:
        tar = None if copy == goal else stack.enter_context(tarfile.open(copy, "w:xz", preset=PRESET))
        for at in range(0, len(names), 256):
            batch = names[at:at + 256]
            for name, raw in zip(batch, pool.map(read, batch), strict=True):
                sums[name] = len(raw), hashlib.sha256(raw).digest()
                if tar is not None:
                    member = tarfile.TarInfo(name)
                    member.size, member.mtime = len(raw), int(files[name].st_mtime)
                    tar.addfile(member, io.BytesIO(raw))
    back = _in_box(copy)
    # A pass that was cut off while it took the files away leaves a copy with more than there still is.
    if any(back.get(name) != was for name, was in sums.items()) or (copy != goal and len(back) != len(sums)):
        raise ValueError(f"{goal.name} is not the same as {box.name}")
    if copy != goal:
        os.replace(copy, goal)
    return {"files": len(back), "bytes": sum(n for n, _ in back.values()), "packed": goal.stat().st_size}


def _same(now: os.stat_result, then: os.stat_result) -> bool:
    return (now.st_size, now.st_mtime_ns) == (then.st_size, then.st_mtime_ns)


def _take(path: Path, info: os.stat_result) -> bool:
    """Away with an original whose copy was checked. One that is in use stays for the next pass."""
    try:
        if not _same(path.lstat(), info):
            raise ValueError(f"{path.name} was written to while it was packed")
        path.unlink()
        return True
    except (FileNotFoundError, PermissionError):
        return False


def _last_vitals(folder: Path) -> str | None:
    """Sessions of an older shim have no vitals.jsonl. The page takes their health from the last answer."""
    if (folder / "vitals.jsonl").is_file():
        return None
    status = store.current_status(folder) or {}
    seq, attempt = status.get("seq"), status.get("attempt") or 0
    if type(seq) is not int:
        return None
    return f"mailbox{f'_attempt{attempt}' if attempt else ''}/obs_{seq:06d}.json"


def pack(folder: Path, *, small: int = SMALL) -> dict[str, int]:
    """Only for a session that has ended."""
    stats = {"before": 0, "after": 0, "files": 0}
    if store.is_active(folder) or not _plain(folder.lstat(), stat.S_ISDIR):
        return stats
    logs = {folder / name: (folder / name).lstat() for name in LOGS if (folder / name).is_file()}
    logs = {path: info for path, info in logs.items() if _plain(info) and info.st_size}
    keep = _last_vitals(folder)
    boxes = {box: _files(box) for box in _boxes(folder)}
    boxes = {box: files for box, files in boxes.items() if {f"{box.name}/{name}" for name in files} - {keep}}
    size = sum(i.st_size for i in logs.values()) + sum(i.st_size for f in boxes.values() for i in f.values())
    if size < small and not (folder / journal.CONTENTS).is_file():
        return stats
    if not logs and not boxes:
        return stats
    contents = _contents(folder)
    with ThreadPoolExecutor(READERS) as pool:
        for path, info in logs.items():
            contents[path.name] = _pack_log(path, info)
        for box, files in boxes.items():
            contents[box.name] = _pack_box(box, files, pool)
        for path, info in logs.items():
            _aside(path, info)
        _write(folder / journal.CONTENTS, json.dumps(contents, indent=1).encode())
        for path, info in logs.items():
            _take(path, info)
        for box, files in boxes.items():
            away = [(box / name, info) for name, info in files.items() if f"{box.name}/{name}" != keep]
            list(pool.map(lambda one: _take(*one), away))
            with contextlib.suppress(OSError):  # the last vitals are still in it
                box.rmdir()
    stats["before"] = size
    stats["after"] = sum(contents[p.name]["packed"] for p in [*logs, *boxes])
    stats["files"] = len(logs) + sum(len(files) for files in boxes.values())
    return stats


def _aside(path: Path, info: os.stat_result) -> None:
    """What is looked at often, so that nobody unpacks a whole journal for its last line."""
    if path.name == "status.jsonl":
        last, goal = journal.last_line(path, max_back=CHUNK), path.with_name("status.json")
        if not isinstance(last, dict) or goal.is_file() and json.loads(goal.read_bytes()) != last:
            raise ValueError("status.jsonl has no last line, or there is another status")
        _write(goal, json.dumps(last, ensure_ascii=False).encode("utf-8"), info.st_mtime_ns)
    else:
        with path.open("rb") as fh:
            fh.seek(max(0, info.st_size - TAIL))
            raw = fh.read()
        _write(tail(path), raw if info.st_size <= TAIL else raw[raw.find(b"\n") + 1:], info.st_mtime_ns)


def tail(path: Path) -> Path:
    return path.with_name(path.stem + ".tail" + path.suffix)


def end_of(path: Path) -> Path:
    """The file with the last lines of this journal: the journal, or what was left of it for the page."""
    return path if path.is_file() or not tail(path).is_file() else tail(path)


@contextlib.contextmanager
def mailbox(folder: Path, name: str = "mailbox") -> Iterator[Path]:
    """The shim's files, unpacked for as long as they are looked at."""
    goal = folder / (name + BOX)
    if not goal.is_file():
        yield folder / name
        return
    with tempfile.TemporaryDirectory(prefix="vibqa-mailbox-") as home, tarfile.open(goal, "r:xz") as tar:
        tar.extractall(home, filter="data")
        yield Path(home)


@contextlib.contextmanager
def alone(folder: Path, name: str = LOCK) -> Iterator[bool]:
    """Whether no other process is at this session. The mark goes away with the process that made it."""
    mark, goes_by_itself = folder / name, getattr(os, "O_TEMPORARY", 0)
    try:
        fd = os.open(mark, os.O_CREAT | os.O_EXCL | os.O_RDWR | goes_by_itself)
    except (FileExistsError, PermissionError):
        yield False
        return
    try:
        yield True
    finally:
        os.close(fd)
        if not goes_by_itself:  # else it is gone, and one that is there now is of the next process
            mark.unlink(missing_ok=True)


def check(folder: Path) -> list[str]:
    """What no longer is what it was when it was packed: every file read back and compared."""
    contents = _contents(folder)
    there = [*(name for name in LOGS if journal.packed(folder / name).is_file()),
             *(box.name.removesuffix(BOX) for box in sorted(folder.glob("mailbox*" + BOX)))]
    wrong = [f"{name} is packed, but not in {journal.CONTENTS}" for name in there if name not in contents]
    for name, row in contents.items():
        try:
            if "sha256" in row:
                if not (path := journal.packed(folder / name)).is_file():
                    path = folder / name  # unpacked again, or never taken away
                with (lzma.open if path.suffix == ".xz" else open)(path, "rb") as src:
                    same = _digest(src) == (row["bytes"], row["sha256"])
            else:
                back = _in_box(folder / (name + BOX))
                same = (len(back), sum(n for n, _ in back.values())) == (row["files"], row["bytes"])
        except FAILED as exc:
            wrong.append(f"{name}: {exc!r}")
            continue
        if not same:
            wrong.append(f"{name} is not as it was")
    return wrong


def unpack(folder: Path) -> list[str]:
    """Everything as it was, for a tool that opens the files itself."""
    done = []
    for name, row in _contents(folder).items():
        if (box := folder / (name + BOX)).is_file():
            with tarfile.open(box, "r:xz") as tar:
                tar.extractall(folder / name, filter="data")
            if len(_files(folder / name)) != row["files"]:
                raise ValueError(f"{name} is not as it was")
            box.unlink()
        elif (copy := journal.packed(folder / name)).is_file():
            part = folder / (name + ".part")
            with lzma.open(copy, "rb") as src, part.open("wb") as out:
                if _digest(src, out) != (row["bytes"], row["sha256"]):
                    raise ValueError(f"{name} is not as it was")
            os.utime(part, ns=(row["mtime_ns"], row["mtime_ns"]))
            os.replace(part, folder / name)
            copy.unlink()
            (tail(folder / name) if name == "turns.jsonl" else folder / "status.json").unlink(missing_ok=True)
        else:
            continue
        done.append(name)
    (folder / journal.CONTENTS).unlink(missing_ok=True)
    return done


def start_worker(job: str, folder: Path) -> subprocess.Popen:
    """Use the same pinned code as the writer, even across a supervisor upgrade."""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[2])
    flags = 0
    if os.name == "nt":
        flags = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
    with (folder / "packing.log").open("ab") as log:
        def launch(extra):
            return subprocess.Popen(
                [sys.executable, "-m", "vibqa.play.packing", job, str(folder.resolve())],
                stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, env=env,
                creationflags=flags | extra, start_new_session=os.name != "nt",
            )
        if os.name == "nt":
            try:
                return launch(subprocess.CREATE_BREAKAWAY_FROM_JOB)
            except OSError:
                pass
        return launch(0)


def finalize(folder: Path) -> None:
    from collections import deque

    from vibqa.play import retention, review
    from vibqa.play.soak.chapters import _pack_chapter, metadata
    from vibqa.play.viewer import render_timeline

    result = json.loads((folder / "result.json").read_bytes())
    with alone(folder, ".packing.lock") as owner, alone(folder) as available:
        if not owner or not available:
            return
        for seal in sorted((folder / "chapters").glob("*/seal.json")):
            streams = metadata(seal.parent)["streams"]
            if any(streams[k]["bytes"] and "packed_bytes" not in streams[k] for k in ("turns", "status")):
                _pack_chapter(seal.parent)
        try:
            status = store.current_status(folder) or {}
            tail = folder / "turns.tail.jsonl"
            with journal.open_lines(tail if tail.exists() else folder / "turns.jsonl") as lines:
                turns = [json.loads(line) for line in deque(lines, maxlen=128)]
            render_timeline(folder, {**result, **status}, turns, refresh=False)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(f"Timeline unavailable: {exc}")
        try:
            review.write(folder)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(f"Review unavailable: {exc}")
        if os.environ.get("VIBQA_PLAY_UNPACKED") != "1":
            pack(folder)
            retention.shrink(folder)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--chapter", type=Path)
    mode.add_argument("--finalize", type=Path)
    args = parser.parse_args()
    if args.chapter:
        from vibqa.play.soak.chapters import _pack_chapter

        _pack_chapter(args.chapter)
    else:
        finalize(args.finalize)
