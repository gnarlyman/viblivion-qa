"""Read autonomous New Game evidence from completed session artifacts."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path, PureWindowsPath
from typing import Any

from vibqa.play import agenda, belongings, checkpoints, journal, packing, protocol, store, v3
from vibqa.play.drivers import (
    CHAT_DRIVERS,
    MODEL_DRIVERS,
    RECENT_TURNS,
    DecisionRequest,
    user_prompt,
)
from vibqa.play.judge import judge_for

_GOAL = Path(__file__).parent / "goals" / "new_game.json"
_ORIGIN = {"ok": True, "origin": "new_game", "menu": "title", "saves": 0}
_PRISON_CELL = 0x0001FBB9
_NATURAL_STOPS = {"exited", "done", "max_turns", "max_active_ms", "dead", "load_menu", "stalled", "give_up"}
_HASH = re.compile(r"[0-9a-f]{64}")
_INPUT_LINE = re.compile(
    r"\d+ (?:key_(?:down|up) 0x[0-9a-f]{2}|mouse_move -?\d+ -?\d+|mouse_button [012] (?:down|up)"
    r"|mouse_wheel -?\d+)",
    re.IGNORECASE,
)
_FORBIDDEN_KEYS = {"0x29", "0x43"}  # grave (console), F9 (quickload)


def _object(value: Any) -> dict:
    if not isinstance(value, dict):
        raise ValueError("expected a JSON object")
    return value


def _read(path: Path) -> dict:
    return _object(json.loads(path.read_bytes()))


def _rows(path: Path) -> list[dict]:
    # A finished attempt must have complete journals. The live reader tolerates torn and bad lines.
    with journal.open_lines(path) as stream:
        rows = []
        for line in stream:
            if not line.endswith(b"\n"):
                raise ValueError(f"incomplete {path.name} record")
            rows.append(_object(json.loads(line)))
    if not rows:
        raise ValueError(f"empty {path.name}")
    return rows


def _identity(folder: Path, manifest: dict, result: dict, goal_id: str, goal_bytes: bytes) -> dict:
    goal = _object(json.loads(goal_bytes))
    options = _object(manifest["options"])
    run = _object(result["run"])
    build = _object(manifest["build"])
    if (
        not store.SESSION_ID_RE.fullmatch(folder.name)
        or manifest["session_id"] != folder.name
        or result["session_id"] != folder.name
        or manifest["goal"] != goal_id
        or options["goal"] != goal_id
        or manifest["goal_text"] != goal["goal_text"]
        or manifest["goal_sha256"] != hashlib.sha256(goal_bytes).hexdigest()
        or manifest["driver"] not in MODEL_DRIVERS
        or result["driver"] != manifest["driver"]
        or not isinstance(manifest["model"], str)
        or not manifest["model"].strip()
        or result["model"] != manifest["model"]
        or manifest["prompt_file"] != "driver_clean.txt"
        or not _HASH.fullmatch(manifest["prompt_sha256"])
        or manifest["senses"] != 3
        or options["senses"] != 3
        or type(build["id"]) is not int
        or build["id"] < 1
        or not re.fullmatch(r"[0-9a-f]{40}", build["git_sha"])
        or PureWindowsPath(build["exe_path"]).name.casefold() != "oblivion64.exe"
        or not _HASH.fullmatch(run["exe_sha256"])
        or run["symbols"]["exe_sha256"] != run["exe_sha256"]
        or not _HASH.fullmatch(manifest["shim"]["shim_dll_sha256"])
    ):
        raise ValueError("attempt identity or clean New Game goal does not match")
    return goal


def _launch(folder: Path, manifest: dict, result: dict, *, resumed: bool = False) -> None:
    launches = result["run"]["launches"]
    if len(launches) != 1 or launches[0]["attempt"] != 0:
        raise ValueError("expected one fresh game launch")
    launch = launches[0]
    env = _object(launch["env"])
    ini = {(section.casefold(), key.casefold()): value for section, key, value in launch["ini_overrides"]}
    if (
        env.get("VIBQA_ANCHOR_MODE") != ("world" if resumed else "boot")
        or env.get("VIBQA_TURN_NEW_GAME") != (None if resumed else "1")
        or env.get("VIBQA_SHIM_ENABLED") != "1"
        or PureWindowsPath(env["VIBQA_TURN_DIR"]).parts[-2:] != (folder.name, "mailbox")
        or ini.get(("general", "sharnessloadsave")) != ("weye" if resumed else "")
        or ini.get(("general", "ballowconsole")) != "0"
        or ini.get(("general", "bharnessgodmode")) != "0"
        or (resumed and (env.get("VIBQA_INPUT_SCRIPT") or ini.get(("general", "sharnessconsole"))))
    ):
        raise ValueError("launch settings do not establish a clean boot")
    created, launched, finished = (
        datetime.fromisoformat(value)
        for value in (manifest["created_at"], launch["at"], result["finished_at"])
    )
    if created.tzinfo is None or not created <= launched <= finished:
        raise ValueError("attempt timestamps do not agree")
    final = _object(result["game"]["final"])
    stops = _NATURAL_STOPS | {"complete"} if resumed else _NATURAL_STOPS
    # A game left running for the character's next session did not quit, and did not crash (AI-880).
    parked = final.get("parked") is True and final["exit_code"] is None
    if (
        result["stop_reason"] not in stops
        or not parked and (
            final["clean_exit"] is not True or final["killed"] is not False or final["exit_code"] != 0)
        or result["oblivion_processes_after"] != []
    ):
        raise ValueError("attempt did not finish cleanly on its own")


def _start(folder: Path, manifest: dict, result: dict, goal_bytes: bytes) -> dict:
    goal = _identity(folder, manifest, result, "new_game", goal_bytes)
    options = manifest["options"]
    run = result["run"]
    if (
        manifest["seed_save_sha256"] is not None
        or manifest["from_node"] is not None
        or manifest["lineage"] is not None
        or manifest.get("origin_assisted", False) is not False
        or result["from_node"] is not None
        or options["start_seed"] is not None
        or options["from_node"] != ""
        or options.get("recovery") is not None
        or options.get("hold_delays_s") != []
        or result["preroll"] != []
        or run.get("preroll", []) != []
        or (folder / "control.jsonl").exists()
    ):
        raise ValueError("attempt was seeded, resumed, assisted or operator-controlled")
    if result["first_obs_check"] != _ORIGIN or run["first_obs_check"] != _ORIGIN:
        raise ValueError("first observation did not establish fresh title and empty saves")
    _launch(folder, manifest, result)
    return goal


def _observation(mailbox: Path, sample: dict, seq: int) -> None:
    raw = _read(mailbox / f"obs_{seq:06d}.json")
    # Only the body annotation is derived before recording a raw shim sample.
    if "underwater_flag" in (sample.get("body") or {}):
        body = dict(sample["body"])
        body["underwater"] = body.pop("underwater_flag")
        body.pop("breath_max")
        sample = {**sample, "body": body}
    if "hp_raw" in sample:  # a dead player's health is recorded as 0 (AI-285)
        sample = {k: v for k, v in sample.items() if k != "hp_raw"} | {"hp": sample["hp_raw"]}
    if sample != raw or type(raw["seq"]) is not int or raw["seq"] != seq:
        raise ValueError(f"shim observation mismatch at sequence {seq}")


def _settle_wait(turns: list[dict], i: int, seq: int) -> bool:
    """Only allow the longer no-input wait in a bounded arrival sequence."""
    row = turns[i]
    if row["action"] == {"type": "wait", "ms": 100.0}:
        frames = 6
    elif row["action"] == {"type": "wait", "ms": 500.0}:
        start = i
        while start and i - start < checkpoints.ARRIVAL_WAITS - 1 and turns[start - 1]["phase"] == "settle":
            start -= 1
        if not 0 < start < i or turns[start]["action"] != {"type": "wait", "ms": 100.0}:
            return False
        arrival = turns[start - 1]
        if arrival["actor"] != "model" or not checkpoints.interaction_target(
            arrival, arrival["after"], set(), pending_fade=True
        ):
            return False
        frames = 30
    else:
        return False
    return (
        row["compiled"] == f"turn {seq}\nframes {frames}\nstop_on_target 0\nend\n"
        and not any(row["result"]["delivered"].values())
    )


def _trace(
    mailbox: Path, result: dict, turns: list[dict], *, resumed: bool = False,
) -> tuple[list[dict], int]:
    seq = 0
    models = []
    harness = 0
    entered_game = resumed
    current = _object(turns[0]["before"])
    _observation(mailbox, current, 0)
    if resumed:
        if current["stop_reason"] != "start" or current.get("mode") != 1 or not current.get("cell_id"):
            raise ValueError("trace did not start in gameplay from the parent save")
    else:
        menu = v3.menu_of(current)
        if current["stop_reason"] != "start" or not menu or menu["kind"] != "title":
            raise ValueError("trace did not start at the title screen")

    for i, turn in enumerate(turns):
        action = _object(turn["action"])
        outcome = _object(turn["result"])
        actor, phase, physical = turn["actor"], turn["phase"], turn["seq"]
        if type(turn["turn"]) is not int or turn["turn"] != i or turn["attempt"] != 0:
            raise ValueError(f"non-contiguous turn journal at record {i}")
        if action["type"] == "raw" or "marker" in action:
            raise ValueError(f"forbidden raw or marker input on turn {i}")
        if resumed and (turn.get("injected") or (
            action["type"] == "menu_select" and checkpoints._selects_saved_game(turn)
        )):
            raise ValueError(f"injected or saved-game input on turn {i}")
        if actor == "model" and phase == "play":
            if type(turn["model_turn"]) is not int or turn["model_turn"] != len(models):
                raise ValueError(f"non-contiguous model decisions on turn {i}")
            models.append(turn)
        elif actor == "harness" and (
            (phase == "confirm" and action["type"] == "wait")
            or (resumed and phase == "settle" and _settle_wait(turns, i, seq))
            or (
                phase == "checkpoint"
                and (action["type"] == "wait" or action == {"type": "press", "key": "quicksave"})
            )
        ):
            harness += 1
        elif actor != "skill" or action["type"] != "skill_step":
            raise ValueError(f"unrecognized actor or phase on turn {i}")
        if actor != "model" and (physical is None or turn.get("decision") is not None):
            raise ValueError(f"invalid non-model input on turn {i}")

        before = _object(turn["before"])
        after = turn["after"]
        if physical is None:
            if action["type"] in ("done", "give_up"):
                if i != len(turns) - 1 or action["type"] != result["stop_reason"] or after is not None:
                    raise ValueError(f"invalid terminal action on turn {i}")
                start = current
            else:
                span = outcome["skill_turns"]
                if span and (
                    len(span) != 2
                    or not 0 <= span[0] <= span[1] == i - 1
                    or any(t["actor"] != "skill" or t["phase"] != action["type"] for t in turns[span[0] : i])
                ):
                    raise ValueError(f"invalid skill span on turn {i}")
                start = turns[span[0]]["before"] if span else current
                if after != current:
                    raise ValueError(f"skill observation mismatch on turn {i}")
            if before != start or turn.get("compiled") is not None:
                raise ValueError(f"invalid summary record on turn {i}")
            continue

        if protocol.at_load_menu(before):
            raise ValueError(f"input from load menu at sequence {seq}")
        compiled = turn["compiled"]
        inputs = compiled.splitlines()
        after = _object(after)
        if (
            type(physical) is not int
            or physical != seq
            or before != current
            or _object(after.get("delivered")) != outcome["delivered"]
            or after["frame"] <= before["frame"]
            or any(outcome[key] != after[key] for key in ("stop_reason", "frames_run", "settle_frames"))
            or not compiled.startswith(f"turn {seq}\n")
            or inputs[-1] != "end"
            or not re.fullmatch(r"frames [1-9]\d*", inputs[1])
            or inputs[2] not in ("stop_on_target 0", "stop_on_target 1")
            or any(
                not _INPUT_LINE.fullmatch(line) or line.split()[-1].lower() in _FORBIDDEN_KEYS
                for line in inputs[3:-1]
            )
            or compiled != (mailbox / f"act_{seq:06d}.txt").read_text(encoding="ascii")
        ):
            raise ValueError(f"physical input or observation mismatch at sequence {seq}")
        seq += 1
        _observation(mailbox, after, seq)
        if not entered_game and after.get("mode") == 1 and after.get("cell_id"):
            if protocol.parse_hex_id(after["cell_id"]) != _PRISON_CELL:
                raise ValueError("first gameplay sample is outside the starting prison")
            entered_game = True
        current = after

    if (
        not models
        or not seq
        or (result["verdict"] == "passed" and not entered_game)
        or (result["records"], result["model_turns"], result["harness_turns"])
        != (len(turns), len(models), harness)
    ):
        raise ValueError("turn counts do not match the completed attempt")
    if (mailbox / f"act_{seq:06d}.txt").exists() or (mailbox / f"obs_{seq + 1:06d}.json").exists():
        raise ValueError("extra shim inputs follow the terminal trace")
    return models, seq


def _model_output(call: dict, manifest: dict, seen: set[str], i: int) -> Any:
    driver = manifest["driver"]
    error = f"model response provenance mismatch on decision {i}"
    if driver == "claude-cli":
        payload = _object(json.loads(call["raw"]))
        if (
            call.get("driver", driver) != driver
            or payload.get("type") != "result"
            or payload.get("is_error") is not False
        ):
            raise ValueError(error)
        call_id, usage, raw = payload["session_id"], payload["usage"], payload["structured_output"]
    else:
        if call.get("driver") != driver:
            raise ValueError(error)
        if driver == "codex-cli":
            from vibqa.play.codex_driver import parse_codex_response

            raw, call_id, model_id, usage = parse_codex_response(call["raw"])
            if model_id != manifest["model"]:
                raise ValueError(error)
        else:
            from vibqa.play.chat_driver import parse_chat_completion

            completion = parse_chat_completion(call["raw"])
            if completion.finish_reason != "stop":
                raise ValueError(error)
            raw = completion.content
            call_id, model_id, usage = completion.completion_id, completion.model_id, completion.usage
        if (
            not isinstance(model_id, str)
            or not model_id.strip()
            or call.get("model_id") != model_id
            or any(type(count) is not int for count in _object(call["usage"]).values())
        ):
            raise ValueError(error)
    if (
        not isinstance(call_id, str)
        or not call_id.strip()
        or call_id in seen
        or _object(call["usage"]) != usage
        or type(call["usage"].get("output_tokens")) is not int
        or call["usage"]["output_tokens"] < 1
    ):
        raise ValueError(error)
    seen.add(call_id)
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            if driver == "claude-cli":
                raise
            raise protocol.ActionError(f"malformed JSON: {exc.msg}") from exc
    return raw


def _validated_reply(call: dict, obs: dict, manifest: dict, seen: set[str], i: int) -> dict:
    raw = _model_output(call, manifest, seen, i)
    agenda.check_planning_action(obs, raw)
    belongings.check_transfer_action(obs, raw)
    menu = obs.get("menu") or {}
    return protocol.validate_reply(
        v3.resolve_survey_door(raw, obs, manifest),
        senses=3,
        clean=True,
        nearby_refs=v3.nearby_refs(obs),
        menu_kind=menu.get("kind"),
        resume_play=bool((obs.get("last") or {}).get("resume_play")),
        n_options=len(menu.get("options") or []),
        n_markers=0,
        n_results=len(obs.get("survey") or []),
    )


def _model_calls(rows: list[dict], driver: str) -> list[dict]:
    """A failed process launch has no reply. Require an immediate retry of that same request."""
    fields = {"turn", "call", "transport_attempt", "at", "source", "error", "latency_s", "valid", "transport"}
    calls = []
    attempt = 0
    for i, row in enumerate(rows):
        if "transport" not in row:
            calls.append(row)
            attempt = 0
            continue
        if (
            driver in CHAT_DRIVERS
            or row.keys() != fields
            or row["transport"] is not True
            or row["source"] != "model"
            or row["valid"] is not False
            or not str(row["error"]).startswith("launch_failed: ")
            or type(row["transport_attempt"]) is not int
            or row["transport_attempt"] != attempt
            or attempt >= protocol.TRANSPORT_RETRIES
            or i + 1 == len(rows)
            or any(type(row[k]) is not int or row[k] != rows[i + 1][k] for k in ("turn", "call"))
        ):
            raise ValueError("unverified driver transport retry")
        attempt += 1
    return calls


def _decisions(
    folder: Path, manifest: dict, result: dict, models: list[dict], *, initial_note: str = "",
) -> None:
    calls = _model_calls(_rows(folder / "driver_io.jsonl"), manifest["driver"])
    events = _rows(folder / "events.jsonl")
    if len(events) != len(models) or result["model_calls"] != len(calls):
        raise ValueError("missing or repeated model calls")
    seen = set()
    cursor = 0
    recent = []
    note = initial_note
    new_driver = manifest["driver"] != "claude-cli"
    initial_model_id = calls[0].get("model_id")
    for i, (turn, event) in enumerate(zip(models, events, strict=True)):
        decision = _object(turn["decision"])
        if (
            decision["source"] != "model"
            or decision.get("fallback")
            or len(decision["calls"]) not in (1, 2)
            or event["actor"] != "model"
            or event["model_turn"] != i
            or event["action"] != turn["action"]
            or event["why"] != decision["why"]
            or event.get("note", "") != decision["note"]
            or event["model_obs"] != (turn.get("model_obs_after") or turn["model_obs"])
            or event.get("breadcrumb") != turn.get("breadcrumb")
            or event.get("breadcrumb_events") != turn.get("breadcrumb_events")
        ):
            raise ValueError(f"invalid, assisted or inconsistent model decision {i}")
        obs = _object(turn["model_obs"])
        if obs.get("compass") or obs.get("markers"):
            raise ValueError(f"marker advice was present on decision {i}")
        prompt = calls[cursor]["prompt"].splitlines()
        if (
            len(prompt) != 4
            or prompt[0] != f"Goal: {manifest['goal_text']}"
            or (not prompt[3].startswith("Observation: ") or json.loads(prompt[3][13:]) != obs)
        ):
            raise ValueError(f"model prompt mismatch on decision {i}")
        if new_driver:
            expected = user_prompt(
                DecisionRequest(
                    goal_text=manifest["goal_text"],
                    rules_text="",
                    recent=recent[-RECENT_TURNS:],
                    note=note,
                    observation=obs,
                    turn=i,
                )
            )
            if calls[cursor]["prompt"] != expected:
                raise ValueError(f"model prompt mismatch on decision {i}")
        # A repair is another model call at the same gate. Reproduce the rejected action's
        # exact validation error, then require the same prompt plus only that feedback.
        reply = None
        for j, meta in enumerate(decision["calls"]):
            call = calls[cursor]
            cursor += 1
            if (
                type(call["turn"]) is not int
                or call["turn"] != i
                or type(call["call"]) is not int
                or call["call"] != j
                or call["source"] != "model"
                or (new_driver and call.get("model_id") != initial_model_id)
                or meta != {key: call[key] for key in ("call", "error", "latency_s", "source")}
                or call["prompt"].splitlines() != prompt
            ):
                raise ValueError(f"model call mismatch on decision {i}")
            try:
                reply = _validated_reply(call, obs, manifest, seen, i)
            except protocol.ActionError as exc:
                if j or call["valid"] is not False or call["error"] != str(exc):
                    raise ValueError(f"unverified model repair on decision {i}") from exc
                prompt.append(
                    f"Your previous reply was rejected: {exc}. Reply again with one valid JSON object."
                )
            else:
                if call["valid"] is not True or call["error"] is not None or j + 1 != len(decision["calls"]):
                    raise ValueError(f"unexpected model repair on decision {i}")
        if reply != {"action": turn["action"], "why": decision["why"], "note": decision["note"]}:
            raise ValueError(f"recorded action differs from model reply on decision {i}")
        recent.append(
            {
                "turn": i,
                "action": turn["action"],
                "stop_reason": (turn.get("result") or {}).get("stop_reason"),
                "last": (turn.get("model_obs_after") or {}).get("last"),
            }
        )
        note = decision["note"]
    if cursor != len(calls):
        raise ValueError("extra model calls after terminal decision")


def _audited_turns(
    folder: Path, manifest: dict, result: dict, *, resumed: bool = False, initial_note: str = "",
) -> list[dict]:
    status_rows = _rows(folder / "status.jsonl")
    status = status_rows[-1]
    if (
        any(row.get("control") or row["state"] == "paused" for row in status_rows)
        or any(row["session_id"] != folder.name for row in status_rows)
        or any(
            status[key] != result[key]
            for key in (
                "session_id", "driver", "model", "records", "verdict", "stop_reason", "model_calls",
            )
        )
        or status["state"] != "finished"
        or status["goal"] != manifest["goal"]
    ):
        raise ValueError("status journal does not establish an autonomous finished attempt")
    turns = sorted(_rows(folder / "turns.jsonl"), key=lambda record: record["turn"])
    with packing.mailbox(folder) as mailbox:
        models, seq = _trace(mailbox, result, turns, resumed=resumed)
    if (status["attempt"], status["turn"], status["seq"]) != (0, len(models), seq):
        raise ValueError("terminal status does not match the trace")
    _decisions(folder, manifest, result, models, initial_note=initial_note)
    return turns


def load_attempt(folder: Path, *, require_pass: bool = True) -> tuple[dict, dict, list[dict]]:
    """Return a finished attempt's manifest, result and full trace in turn order.

    Reconcile the session, model and shim records before re-running the New Game judge. This detects
    damage or disagreement between local artifacts. These artifacts carry no cryptographic attestation.
    A clean non-pass may be reviewed for a failed suggestion when ``require_pass`` is false.
    """
    try:
        manifest = _read(folder / "manifest.json")
        result = _read(folder / "result.json")
        goal = _start(folder, manifest, result, _GOAL.read_bytes())
        if require_pass and result["verdict"] != "passed":
            raise ValueError("attempt has no verified pass")
        turns = _audited_turns(folder, manifest, result)
        judge = judge_for("new_game", goal)
        if judge is None:
            raise ValueError("no independent judge for the New Game goal")
        audit = judge(turns, goal, forced_stop=False)
        checks = {**audit["checks"], "origin_verified": True, "assisted": False}
        if (
            result["verdict"] != audit["verdict"]
            or result["judge_checks"] != checks
            or result["verdict_reasons"] != audit["reasons"]
        ):
            raise ValueError("recorded verdict disagrees with the independent judge")
        return manifest, result, turns
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        raise ValueError(f"{folder.name}: {exc}") from exc
