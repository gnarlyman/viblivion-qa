"""Read-only check for the English build 135 opening. Never provided to the driver."""

import json
import sys
from pathlib import Path

from vibqa.play import checkpoints


def check(folder: Path) -> dict:
    manifest = json.loads((folder / "manifest.json").read_bytes())
    result = json.loads((folder / "result.json").read_bytes())
    if (
        result["first_obs_check"] != {"ok": True, "origin": "new_game", "menu": "title", "saves": 0}
        or manifest["driver"] in {"mock", "external"}
        or any(manifest.get(k) for k in ("from_node", "seed_save_sha256", "lineage"))
    ):
        raise ValueError("requires a fresh model session")

    evidence = {}
    with (folder / "turns.jsonl").open("rb") as stream:
        for line in stream:
            rec = json.loads(line)
            if rec["actor"] in {"skill", "harness"}:
                continue
            if rec["actor"] != "model" or rec["decision"].get("source") != "model":
                raise ValueError("non-model decision")
            obs, action, raw = rec["model_obs"], rec["action"], rec["after"]
            if "compass" in obs or "marker" in action or action["type"] == "raw":
                raise ValueError("unexpected assistance")
            n = rec["model_turn"]
            menu = obs.get("menu") or {}
            skill = rec["result"].get("go_to") or {}
            clicked = action["type"] == "menu_select" and skill.get("outcome") == "clicked"
            if clicked and menu.get("kind") == "title" and any(
                row["i"] == action["option"] and row["label"] == "New" for row in menu["options"]
            ):
                evidence.setdefault("new", n)
            if "new" in evidence and action["type"] == "name_character" and any(
                tile.get("n") == "race_name" and tile.get("s") == action["name"] + "|"
                for tile in raw.get("menu_tiles", [])
            ):
                evidence.setdefault("name", n)
            if "name" not in evidence or raw.get("cell_id") != "0x0001FBB9":
                continue
            if raw["mode"] == 1 and raw["hp"] > 0:
                evidence.setdefault("playable", n)
            if "playable" in evidence and any(
                actor["ref"] in {"0x00032A15", "0x00032A16", "0x00032A17"}
                and actor.get("dead") == 0
                and actor["pos"][0] > 400
                and -240 < actor["pos"][1] < 130
                and -180 < actor["pos"][2] < 0
                for actor in raw.get("nearby", [])
            ):
                evidence.setdefault("guards", n)
            if (
                "guards" in evidence and clicked and menu.get("kind") == "dialogue"
                and "Emperor Uriel Septim" in menu["text"]
                and (rec["result"].get("dialogue") or {}).get("outcome") == "closed"
            ):
                evidence.setdefault("dialogue_closed", n)
            if (
                "dialogue_closed" in evidence and n > evidence["dialogue_closed"]
                and raw["mode"] == 1 and raw["hp"] > 0 and raw["pos"][1] > 500 and raw["pos"][2] < -200
            ):
                evidence.update(passage=n, frame=rec["frame"], hp=raw["hp"])
                break
    if "passage" not in evidence:
        raise ValueError(f"incomplete opening, observed {evidence}")
    for entry in result["nodes"]:
        if entry["turn"] >= rec["turn"]:
            node = checkpoints.load(folder.parent, entry["node_id"], verify=True)
            if checkpoints.clean_progress(folder.parent, node)["assisted"]:
                raise ValueError("assisted checkpoint")
            return {**evidence, "checkpoint": entry["node_id"]}
    raise ValueError("missing checkpoint after passage")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Supply one or more completed session directories")
    failed = False
    for path in map(Path, sys.argv[1:]):
        try:
            print(path.name, check(path))
        except ValueError as exc:
            print(path.name, "FAILED", exc)
            failed = True
    sys.exit(int(failed))
