"""Load a Bravil ESS in a private, headless run, retaining the input hash."""

import argparse
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

from vibqa.cli import _sync_db
from vibqa.config import AppConfig, load_config
from vibqa.runners.viblivion_runner import run_viblivion_scenario


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("save", type=Path)
    parser.add_argument("build", type=int)
    args = parser.parse_args()
    cfg = load_config()
    db = _sync_db(cfg)
    with tempfile.TemporaryDirectory(dir=cfg.artifacts_root) as tmp:
        sandbox = Path(tmp) / "sandbox_config"
        shutil.copytree(cfg.sandbox_config_dir, sandbox)
        data = args.save.read_bytes()
        (sandbox / "Saves/weye.ess").write_bytes(data)

        class SeedConfig(AppConfig):
            @property
            def sandbox_config_dir(self):
                return sandbox

        private = SeedConfig(**{k: getattr(cfg, k) for k in AppConfig.__slots__})
        result = run_viblivion_scenario(
            private,
            db,
            "s_nitime_resume",
            build_id=args.build,
            harness_mode="shim",
            shim_fps=60,
            timeout_s=120,
        )
        metadata = {
            "seed": str(args.save.resolve()),
            "sha256": hashlib.sha256(data).hexdigest(),
            "run": result["id"],
            "build": args.build,
        }
        path = cfg.artifacts_dir / f"vib_run_{result['id']}" / "seed.json"
        path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        print(metadata)


if __name__ == "__main__":
    main()
