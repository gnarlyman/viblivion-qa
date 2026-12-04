"""Allow `python -m vibqa ...` execution."""

from __future__ import annotations

import sys

from vibqa.cli import main

if __name__ == "__main__":
    sys.exit(main())
