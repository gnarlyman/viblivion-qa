"""Single-writer deterministic Markdown Issue Tracker (`docs/ISSUE_TRACKER.md` + `docs/issues/<ID>/`).

Every agent across Antigravity, Claude, and Codex authors rich Markdown findings directly, while
`IssueTrackerWriter` serializes ID allocation, 1-line row updates, and immediate git commit+push on
the main `viblivion-qa` checkout (`main`) so worktrees never split-brain or hit merge conflicts.
"""

from __future__ import annotations

import os
import re
import subprocess
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

VALID_PREFIXES = ("G", "H", "AI", "S", "I")
ISSUE_ID_RE = re.compile(r"\b(G|H|AI|S|I)-(\d+)\b")
ROW_ID_RE = re.compile(r"^\|\s*(?:~~)?\*\*\[(G|H|AI|S|I)-(\d+)\]\([^)]+\)\*\*(?:~~)?\s*\|")

# Historical tracker rows also include plain IDs, previous IDs after a <br>,
# and archived R/GH links. Read these without expanding the set of writable IDs.
TRACKER_PREFIXES = (*VALID_PREFIXES, "R", "GH")
_TRACKER_ID = re.compile(r"^(?:~~)?\*\*\[?(G|H|AI|S|I|R|GH)-#?(\d+)(?:\]|\*\*)")

SECTION_BY_PREFIX: dict[str, str] = {
    "G": "## Open Game Issues",
    "I": "## Open Game Issues",
    "H": "## Open Harness",
    "AI": "## Open AI Play",
    "S": "## Static Audit",
}

GITHUB_QA_SLUG = "gnarlyman/viblivion-qa"
_PROCESS_LOCK = threading.RLock()


@contextmanager
def _interprocess_lock(lock_path: Path, timeout_s: float = 30.0) -> Iterator[None]:
    """Cross-process atomic lockfile so CLI and `:8770` FastAPI serialize tracker writes."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout_s
    fd: int | None = None
    with _PROCESS_LOCK:
        while True:
            try:
                fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, f"{os.getpid()}\n".encode("ascii"))
                break
            except FileExistsError:
                # Reap stale lock older than 120s
                try:
                    if time.time() - lock_path.stat().st_mtime > 120.0:
                        lock_path.unlink(missing_ok=True)
                        continue
                except OSError:
                    pass
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"Timed out waiting for tracker lock: {lock_path}") from None
                time.sleep(0.15)
        try:
            yield
        finally:
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
            try:
                lock_path.unlink(missing_ok=True)
            except OSError:
                pass


def _sanitize_cell(text: str) -> str:
    return " ".join(str(text or "").replace("|", "\\|").splitlines()).strip()


class IssueTrackerManager:
    """Atomic reader/writer for `docs/ISSUE_TRACKER.md` and `docs/issues/<ID>/README.md`."""

    def __init__(
        self,
        main_repo_root: Path,
        *,
        lock_path: Path | None = None,
        github_slug: str = GITHUB_QA_SLUG,
    ) -> None:
        self.repo_root = Path(main_repo_root).resolve()
        self.tracker_path = self.repo_root / "docs" / "ISSUE_TRACKER.md"
        self.issues_dir = self.repo_root / "docs" / "issues"
        self.lock_path = lock_path or (self.repo_root / "var" / "ops" / "tracker.lock")
        self.github_slug = github_slug
        self._cache_lock = threading.Lock()
        self._tracker_sig = None
        self._rows: list[dict[str, Any]] = []
        self._issues_mtime = None
        self._readmes: set[str] = set()

    def parse_rows(self) -> list[dict[str, Any]]:
        with self._cache_lock:
            try:
                stat = self.tracker_path.stat()
            except OSError:
                return []
            sig = stat.st_mtime_ns, stat.st_size
            if sig != self._tracker_sig:
                self._rows = self._parse_tracker()
                self._tracker_sig = sig
            try:
                mtime = self.issues_dir.stat().st_mtime_ns
                if mtime != self._issues_mtime:
                    self._readmes = {
                        p.name for p in self.issues_dir.iterdir() if (p / "README.md").is_file()
                    }
                    self._issues_mtime = mtime
            except OSError:
                self._issues_mtime = None
                self._readmes = set()
            return [{**r, "readme_exists": r["id"] in self._readmes} for r in self._rows]

    def _parse_tracker(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        section = ""
        for idx, raw in enumerate(self.tracker_path.read_text(encoding="utf-8").splitlines(), 1):
            if raw.startswith("## "):
                section = raw[3:].strip()
                continue
            if not raw.startswith("|"):
                continue
            parts = [c.strip() for c in raw.strip().strip("|").split("|")]
            if not parts or not (m := _TRACKER_ID.match(parts[0])):
                continue
            # GH-#8 links to docs/issues/GH-08.
            number = m.group(2).zfill(2) if m.group(1) == "GH" else m.group(2)
            iid = f"{m.group(1)}-{number}"
            crossed = "~~" in parts[0]
            rows.append(
                {
                    "id": iid,
                    "prefix": m.group(1),
                    "number": int(m.group(2)),
                    "line": idx,
                    "label": m.group(0).strip("~*[]") + parts[0].partition("<br>")[2],
                    "section": section,
                    "resolved": crossed,
                    "domain": parts[1] if len(parts) > 1 else "",
                    "status": parts[2] if len(parts) > 2 else "",
                    "summary": parts[3] if len(parts) > 3 else "",
                    "refs": parts[4] if len(parts) > 4 else "",
                }
            )
        return rows

    def search(
        self, query: str = "", *, prefix: str = "", include_resolved: bool = True, limit: int | None = 50
    ) -> list[dict[str, Any]]:
        q = str(query or "").strip().lower()
        pfx = str(prefix or "").strip().upper()
        matches: list[dict[str, Any]] = []
        for r in self.parse_rows():
            if pfx and r["prefix"] != pfx:
                continue
            if not include_resolved and r["resolved"]:
                continue
            hay = f"{r['id']} {r['label']} {r['domain']} {r['status']} {r['summary']} {r['refs']}".lower()
            if not q or q in hay:
                matches.append(r)
            elif r["readme_exists"]:
                try:
                    body = (
                        (self.issues_dir / r["id"] / "README.md")
                        .read_text(encoding="utf-8", errors="replace")
                        .lower()
                    )
                    if q in body:
                        matches.append(r)
                except OSError:
                    pass
            if limit is not None and len(matches) >= limit:
                break
        return matches

    def get_issue(self, issue_id: str) -> dict[str, Any] | None:
        iid = str(issue_id or "").strip().upper()
        row = next((r for r in self.parse_rows() if r["id"] == iid), None)
        readme_path = self.issues_dir / iid / "README.md"
        if row is None and not readme_path.is_file():
            return None
        readme_text = (
            readme_path.read_text(encoding="utf-8", errors="replace") if readme_path.is_file() else ""
        )
        return {
            "id": iid,
            "row": row,
            "readme_path": str(readme_path),
            "readme_markdown": readme_text,
        }

    def next_free_id(self, prefix: str) -> str:
        pfx = str(prefix or "").strip().upper()
        if pfx not in VALID_PREFIXES:
            raise ValueError(f"prefix must be one of {VALID_PREFIXES}, got {prefix!r}")
        max_num = 0
        if self.tracker_path.is_file():
            text = self.tracker_path.read_text(encoding="utf-8", errors="replace")
            for m in ISSUE_ID_RE.finditer(text):
                if m.group(1) == pfx:
                    max_num = max(max_num, int(m.group(2)))
        if self.issues_dir.is_dir():
            for child in self.issues_dir.iterdir():
                m = re.fullmatch(rf"{re.escape(pfx)}-(\d+)", child.name)
                if m:
                    max_num = max(max_num, int(m.group(1)))
        return f"{pfx}-{max_num + 1}"

    def create_issue(
        self,
        *,
        prefix: str,
        title: str,
        domain: str,
        status: str = "**OPEN**",
        summary: str = "",
        refs: str = "-",
        readme_markdown: str = "",
        commit_and_push: bool = True,
    ) -> dict[str, Any]:
        pfx = str(prefix or "").strip().upper()
        if pfx not in VALID_PREFIXES:
            raise ValueError(f"prefix must be one of {VALID_PREFIXES}, got {prefix!r}")
        clean_title = str(title or "").strip()
        if not clean_title:
            raise ValueError("title is required")

        with _interprocess_lock(self.lock_path):
            if commit_and_push:
                self._git_sync_main_before_write()

            iid = self.next_free_id(pfx)
            issue_folder = self.issues_dir / iid
            issue_folder.mkdir(parents=True, exist_ok=True)
            readme_path = issue_folder / "README.md"

            row_summary = _sanitize_cell(summary or clean_title)
            row_domain = _sanitize_cell(domain or f"{pfx} Issue")
            row_status = _sanitize_cell(status or "**OPEN**")
            row_refs = _sanitize_cell(refs or "-")

            if readme_markdown.strip():
                body = readme_markdown.rstrip() + "\n"
            else:
                body = (
                    f"# {iid} · {clean_title}\n\n"
                    f"| Field | Value |\n| --- | --- |\n"
                    f"| **Domain** | {row_domain} |\n"
                    f"| **Status** | {row_status} |\n"
                    f"| **Refs** | {row_refs} |\n\n"
                    f"## Summary\n\n{row_summary}\n"
                )
            readme_path.write_text(body, encoding="utf-8")

            row_line = (
                f"| **[{iid}](issues/{iid}/README.md)** | {row_domain} | "
                f"{row_status} | {row_summary} | {row_refs} |"
            )
            self._insert_row_into_tracker(pfx, row_line)

            sha = self._git_commit_and_push(
                paths=[self.tracker_path, readme_path],
                message=f"Tracker: {iid} — {clean_title[:72]}",
                push=commit_and_push,
            )
            return {
                "id": iid,
                "commit_sha": sha,
                "canonical_main_path": str(readme_path),
                "github_permalink": (
                    f"https://github.com/{self.github_slug}/blob/{sha}/docs/issues/{iid}/README.md"
                    if sha
                    else ""
                ),
            }

    def update_issue(
        self,
        issue_id: str,
        *,
        status: str | None = None,
        summary: str | None = None,
        refs_add: str | None = None,
        append_markdown: str | None = None,
        replace_readme: str | None = None,
        cross_out: bool = False,
        commit_and_push: bool = True,
    ) -> dict[str, Any]:
        iid = str(issue_id or "").strip().upper()
        if not ISSUE_ID_RE.fullmatch(iid):
            raise ValueError(f"Invalid issue_id: {issue_id!r}")

        with _interprocess_lock(self.lock_path):
            if commit_and_push:
                self._git_sync_main_before_write()

            readme_path = self.issues_dir / iid / "README.md"
            touched = [self.tracker_path]
            if replace_readme is not None:
                readme_path.parent.mkdir(parents=True, exist_ok=True)
                readme_path.write_text(replace_readme.rstrip() + "\n", encoding="utf-8")
                touched.append(readme_path)
            elif append_markdown and append_markdown.strip():
                readme_path.parent.mkdir(parents=True, exist_ok=True)
                prev = readme_path.read_text(encoding="utf-8") if readme_path.is_file() else f"# {iid}\n"
                readme_path.write_text(
                    prev.rstrip() + "\n\n" + append_markdown.strip() + "\n", encoding="utf-8"
                )
                touched.append(readme_path)

            if self.tracker_path.is_file():
                self._mutate_existing_row(
                    iid,
                    status=status,
                    summary=summary,
                    refs_add=refs_add,
                    cross_out=cross_out,
                )

            sha = self._git_commit_and_push(
                paths=touched,
                message=f"Tracker: update {iid}" + (" (resolved)" if cross_out else ""),
                push=commit_and_push,
            )
            return {
                "id": iid,
                "commit_sha": sha,
                "canonical_main_path": str(readme_path),
                "github_permalink": (
                    f"https://github.com/{self.github_slug}/blob/{sha}/docs/issues/{iid}/README.md"
                    if sha
                    else ""
                ),
            }

    def _insert_row_into_tracker(self, prefix: str, row_line: str) -> None:
        if not self.tracker_path.is_file():
            self.tracker_path.parent.mkdir(parents=True, exist_ok=True)
            self.tracker_path.write_text(
                "# `viblivion` Differential QA Issue Tracker\n\n"
                "## Open Game Issues (1)\n\n"
                "| ID | Domain | Status | Summary | Refs & Assets |\n"
                "| :--- | :--- | :--- | :--- | :--- |\n"
                f"{row_line}\n",
                encoding="utf-8",
            )
            return

        lines = self.tracker_path.read_text(encoding="utf-8").splitlines()
        heading_prefix = SECTION_BY_PREFIX.get(prefix, "## Open Game Issues")
        sec_idx = next((i for i, ln in enumerate(lines) if ln.startswith(heading_prefix)), None)

        if sec_idx is None:
            lines.extend(
                [
                    "",
                    f"{heading_prefix} (1)",
                    "",
                    "| ID | Domain | Status | Summary | Refs & Assets |",
                    "| :--- | :--- | :--- | :--- | :--- |",
                    row_line,
                ]
            )
        else:
            # Find end of markdown table under sec_idx
            insert_at = None
            in_table = False
            for j in range(sec_idx + 1, len(lines)):
                s = lines[j].strip()
                if s.startswith("## "):
                    insert_at = j
                    break
                if s.startswith("|"):
                    in_table = True
                    insert_at = j + 1
                elif in_table and not s:
                    insert_at = j
                    break
            if insert_at is None:
                insert_at = len(lines)
            lines.insert(insert_at, row_line)
            # Increment `(N)` in section heading if present
            lines[sec_idx] = re.sub(
                r"\((\d+)\)", lambda m: f"({int(m.group(1)) + 1})", lines[sec_idx], count=1
            )

        self.tracker_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def _mutate_existing_row(
        self,
        iid: str,
        *,
        status: str | None,
        summary: str | None,
        refs_add: str | None,
        cross_out: bool,
    ) -> None:
        lines = self.tracker_path.read_text(encoding="utf-8").splitlines()
        found = False
        for i, raw in enumerate(lines):
            m = ROW_ID_RE.match(raw)
            if not m or f"{m.group(1)}-{m.group(2)}" != iid:
                continue
            parts = [c.strip() for c in raw.strip().strip("|").split("|")]
            while len(parts) < 5:
                parts.append("-")
            id_col = parts[0]
            if cross_out and not id_col.startswith("~~"):
                id_col = f"~~{id_col}~~"
            parts[0] = id_col
            if status is not None:
                parts[2] = _sanitize_cell(status)
            if summary is not None:
                parts[3] = _sanitize_cell(summary)
            if refs_add:
                add_s = _sanitize_cell(refs_add)
                parts[4] = add_s if parts[4] in ("", "-") else f"{parts[4]} · {add_s}"
            lines[i] = "| " + " | ".join(parts) + " |"
            found = True
            break
        if found:
            self.tracker_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def _git_sync_main_before_write(self) -> None:
        if not (self.repo_root / ".git").exists():
            return
        br = subprocess.run(
            ["git", "-C", str(self.repo_root), "rev-parse", "--abbrev-ref", "HEAD"],
            capture_output=True,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if br.returncode == 0 and br.stdout.strip() != "main":
            raise RuntimeError(
                f"Main QA checkout must be on 'main' for tracker writes (found {br.stdout.strip()!r})"
            )
        subprocess.run(
            ["git", "-C", str(self.repo_root), "pull", "--rebase", "--autostash", "origin", "main"],
            capture_output=True,
            text=True,
            timeout=30,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    def _git_commit_and_push(self, *, paths: list[Path], message: str, push: bool) -> str:
        if not push or not (self.repo_root / ".git").exists():
            return ""
        rel_paths = [str(p.resolve().relative_to(self.repo_root)) for p in paths if p.exists()]
        if not rel_paths:
            return ""
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.run(
            ["git", "-C", str(self.repo_root), "add", "--", *rel_paths],
            check=True,
            capture_output=True,
            text=True,
            creationflags=flags,
        )
        diff = subprocess.run(
            ["git", "-C", str(self.repo_root), "diff", "--cached", "--quiet"],
            creationflags=flags,
        )
        if diff.returncode != 0:
            env = {**os.environ, "VIBQA_ALLOW_WORKTREE_TRACKER": "1"}
            subprocess.run(
                ["git", "-C", str(self.repo_root), "commit", "-F", "-"],
                input=message,
                check=True,
                capture_output=True,
                text=True,
                env=env,
                creationflags=flags,
            )
            subprocess.run(
                ["git", "-C", str(self.repo_root), "push", "origin", "main"],
                check=True,
                capture_output=True,
                text=True,
                timeout=45,
                creationflags=flags,
            )
        sha_res = subprocess.run(
            ["git", "-C", str(self.repo_root), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            creationflags=flags,
        )
        return sha_res.stdout.strip() if sha_res.returncode == 0 else ""
