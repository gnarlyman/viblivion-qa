"""Run an exported Ops/WebUI build using the main checkout's environment, data and scenarios.

Start from the main checkout with its Python interpreter. The two modes must run in
separate processes so restarts of the web task never end the chat task.
"""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

import vibqa
from vibqa.config import load_config


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] not in {"web", "chat"}:
        raise SystemExit("Usage: run-local.py web|chat [options]")
    mode = sys.argv.pop(1)
    package = Path(__file__).resolve().parents[1] / "src" / "vibqa"
    if not (package / "ops" / "chat_service.py").is_file():
        raise SystemExit(f"Missing chat service in {package}")
    vibqa.__path__.insert(0, str(package))

    config = load_config()
    if config.repo_root.resolve() != Path.cwd().resolve():
        raise SystemExit("Start the local build in the configured QA checkout")
    if sys.stdout is None or sys.stderr is None:
        config.logs_dir.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = (config.logs_dir / f"{mode}-local.log").open(
            "a", encoding="utf-8", buffering=1
        )
    if mode == "chat":
        runpy.run_module("vibqa.ops.chat_service", run_name="__main__")
    else:
        sys.argv[1:1] = ["serve", "--no-worker"]
        runpy.run_module("vibqa", run_name="__main__")


if __name__ == "__main__":
    main()
