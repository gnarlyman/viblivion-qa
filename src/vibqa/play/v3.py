"""Senses v3 (docs/AI_PLAY_POC_SPEC.md section 16): compass markers, menus, body state, journal and the
goal's inventory items, and the actions that use them (`go_to` a marker, `attack`, `menu_select`,
`surface`).

Pure functions over the shim observation, like protocol.py. What the model sees is what the HUD and the
menus show a player:

* `compass`: the active quest's markers as bearings relative to the heading, `through_door` when the
  marker stands on a load door (the HUD's door arrow); no distance, as on the HUD.
* `menu`: the top menu's visible text (`text`) and its clickable entries (`options`), read from the menu's
  own tile tree. Pixel positions stay in the session; the model picks an option index.
* `body`: swimming, under water, breath left (the breath meter), weapon out.
* `quest`: the active quest's name and its latest journal entry (Oblivion.esm), as the journal shows it.
* `inventory`: the counts of the goal's listed items, as the inventory screen shows them.
"""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import protocol as P

ACTION_TYPES_V3 = (
    "look",
    "move",
    "activate",
    "wait",
    "press",
    "go_to",
    "attack",
    "menu_select",
    "surface",
    "done",
    "give_up",
)
_KEYS_V3: dict[str, dict[str, bool]] = {
    **{k: v for k, v in P._ACTION_KEYS.items() if k != "go_to"},
    "go_to": {"type": True, "ref": False, "marker": False},
    "attack": {"type": True, "ref": True},
    "menu_select": {"type": True, "option": True},
    "surface": {"type": True},
}
# tab closes the inventory, journal and container menus; map (F4) opens the map, whose tabs hold the journal.
PRESS_KEYS_V3 = (*P.PRESS_KEYS, "tab", "map")
KEY_DIK_V3 = {**P.KEY_DIK, "tab": 0x0F, "map": 0x3E}

BREATH_MAX_S = 20.0  # fallback only: the session derives the real full breath (session._derive_body)

# Top menu ids (Tile::enumMenus) -> the name the model sees.
MENU_NAMES = {
    1001: "message",
    1002: "inventory",
    1003: "stats",
    1008: "container",
    1009: "dialogue",
    1011: "generic",
    1012: "sleep_wait",
    1013: "pause",
    1016: "quantity",
    1022: "magic",
    1023: "map",
    1025: "negotiate",
    1026: "book",
    1027: "level_up",
    1034: "persuasion",
}


def validate_reply_v3(
    reply: Any,
    *,
    nearby_refs: set[str] | None = None,
    n_markers: int | None = None,
    n_options: int | None = None,
) -> dict[str, Any]:
    if not isinstance(reply, dict):
        raise P.ActionError("reply must be a JSON object")
    extra = set(reply) - set(P._REPLY_KEYS)
    if extra:
        raise P.ActionError(f"unknown reply keys {sorted(extra)}")
    if "action" not in reply or "why" not in reply:
        raise P.ActionError("reply.action and reply.why are required")
    why, note = reply.get("why", ""), reply.get("note", "")
    if not isinstance(why, str) or not isinstance(note, str):
        raise P.ActionError("why and note must be strings")
    if P._words(why) > P.WHY_MAX_WORDS or len(why) > P.TEXT_MAX_CHARS:
        raise P.ActionError(f"why longer than {P.WHY_MAX_WORDS} words")
    if P._words(note) > P.NOTE_MAX_WORDS or len(note) > P.TEXT_MAX_CHARS:
        raise P.ActionError(f"note longer than {P.NOTE_MAX_WORDS} words")
    action = reply["action"]
    if not isinstance(action, dict):
        raise P.ActionError("action must be an object")
    typ = action.get("type")
    if typ not in ACTION_TYPES_V3:
        raise P.ActionError(f"unknown action type {typ!r}")
    spec = _KEYS_V3[typ]
    bad = set(action) - set(spec)
    if bad:
        raise P.ActionError(f"unknown keys for {typ}: {sorted(bad)}")
    for k, req in spec.items():
        if req and k not in action:
            raise P.ActionError(f"action.{k} is required for {typ}")
    if typ == "press":
        if action["key"] not in PRESS_KEYS_V3:
            raise P.ActionError(f"action.key must be one of {list(PRESS_KEYS_V3)}")
        return {"action": {"type": "press", "key": action["key"]}, "why": why, "note": note}
    if typ in ("look", "move", "activate", "wait", "done", "give_up"):
        return P.validate_reply({"action": action, "why": why, "note": note}, senses=2)
    out: dict[str, Any] = {"type": typ}
    if typ == "go_to":
        has_ref, has_marker = "ref" in action, "marker" in action
        if has_ref == has_marker:
            raise P.ActionError("go_to needs exactly one of ref (from nearby) or marker (from compass)")
        if has_ref:
            out["ref"] = _ref(action["ref"], nearby_refs)
        else:
            out["marker"] = _index(action["marker"], n_markers, "marker", "compass")
    elif typ == "attack":
        out["ref"] = _ref(action["ref"], nearby_refs)
    elif typ == "menu_select":
        out["option"] = _index(action["option"], n_options, "option", "menu.options")
    return {"action": out, "why": why, "note": note}


def _ref(raw: Any, nearby_refs: set[str] | None) -> str:
    if not isinstance(raw, str) or P.parse_hex_id(raw) is None:
        raise P.ActionError("ref must be a ref from nearby")
    ref = P.fmt_id(P.parse_hex_id(raw))
    assert ref is not None
    if nearby_refs is not None and ref not in nearby_refs:
        raise P.ActionError(f"ref {ref} is not in nearby")
    return ref


def _index(raw: Any, n: int | None, what: str, where: str) -> int:
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise P.ActionError(f"{what} must be an integer index into {where}")
    if n is not None and not 0 <= raw < n:
        raise P.ActionError(f"{what} {raw} is not in {where} (0..{n - 1})" if n else f"{where} is empty")
    return int(raw)


def reply_schema_v3() -> dict[str, Any]:
    sch = P.reply_schema(2)
    act = sch["properties"]["action"]["properties"]
    act["type"]["enum"] = list(ACTION_TYPES_V3)
    act["key"]["enum"] = list(PRESS_KEYS_V3)
    act["marker"] = {"type": "integer", "minimum": 0}
    act["option"] = {"type": "integer", "minimum": 0}
    return sch


# ---- observation ----


def markers_raw(obs: dict[str, Any]) -> list[dict[str, Any]]:
    """Compass markers in the shim's order: target ref, load door (or None), position."""
    out = []
    for m in obs.get("markers") or []:
        if not m.get("pos"):
            continue
        door = P.parse_hex_id(m.get("door"))
        out.append(
            {
                "target": P.fmt_id(P.parse_hex_id(m.get("target"))),
                "door": P.fmt_id(door) if door else None,
                "pos": [float(v) for v in m["pos"]],
            }
        )
    return out


def compass_of(obs: dict[str, Any]) -> list[dict[str, Any]]:
    ppos, yaw = obs.get("pos"), P.yaw_deg_of(obs)
    if not ppos or yaw is None:
        return []
    out = []
    for i, m in enumerate(markers_raw(obs)):
        b = P.bearing_deg(ppos, yaw, m["pos"])
        out.append(
            {
                "marker": i,
                "bearing_deg": round(b, 1),
                "through_door": m["door"] is not None,
                "in_view": abs(b) <= P.VIEW_FOV_DEG / 2.0,
            }
        )
    return out


def body_of(obs: dict[str, Any]) -> dict[str, Any] | None:
    b = obs.get("body")
    if not isinstance(b, dict):
        return None
    out: dict[str, Any] = {
        "swimming": b.get("swimming") == 1 or b.get("in_water") == 1,
        "underwater": b.get("underwater") == 1,
        "weapon_out": b.get("weapon_out") == 1,
    }
    if out["underwater"] and isinstance(b.get("breath"), (int, float)) and b["breath"] >= 0:
        bmax = float(b.get("breath_max") or BREATH_MAX_S)
        out["breath_pct"] = int(round(100.0 * max(0.0, min(1.0, float(b["breath"]) / bmax))))
    return out


def _px_scale(width: int, height: int) -> tuple[float, float]:
    """Menu units -> screen pixels. The menu canvas is 960 units high (and 960 * aspect wide) at UI scale
    100 (InterfaceManager::GetScreenWidth/Height); so one unit is height / 960 pixels on both axes."""
    s = float(height) / 960.0
    return s, s


# Icon buttons with no text of their own.
BUTTON_LABELS = {
    "dialog_goodbye": "Goodbye",
    # MapMenu's tab strip (menus/map/map_menu.xml); the journal is the quest tabs of the map.
    "map_tab_page_1_target": "Local map tab",
    "map_tab_page_2_target": "World map tab",
    "map_tab_page_3_target": "Active quest tab",
    "map_tab_page_4_target": "Current quests tab",
    "map_tab_page_5_target": "Completed quests tab",
}
DETAIL_MAX = 300
# Click targets that are not choices (the dialogue's full-screen "continue" layout; the session clicks it).
NOT_OPTIONS = {"dialog_text_layout", "map_background"}


def _shown(t: dict[str, Any]) -> bool:
    """Drawn: no `visible` = false on it or an ancestor (shim "v"), and its own alpha (if any) above 0.
    Alpha is per tile: a layout tile with alpha 0 still draws its text children."""
    if not t.get("v"):
        return False
    a = t.get("a")
    return a is None or float(a) > 0


def dialogue_speaking(obs: dict[str, Any]) -> bool:
    """DialogMenu hides its topic list (`dialog_topics` visible = 1) while the speaker talks; topics show
    again (visible = 2) once the lines are done. The headless game never finishes a voice line on its own,
    so the session clicks the line away (DialogMenu::DoClick id 4, the full-screen text layout)."""
    if int(obs.get("top_menu", 0) or 0) != 1009:
        return False
    for t in obs.get("menu_tiles") or []:
        if isinstance(t, dict) and t.get("n") == "dialog_topics":
            return int(t.get("vt", 0)) == 1
    return False


def menu_of(obs: dict[str, Any], *, width: int = 640, height: int = 480) -> dict[str, Any] | None:
    """The model-facing menu and the session-side click points: {"kind", "text", "options"} where each
    option has "i", "label" (and privately "px" in screen pixels). None in game mode."""
    if int(obs.get("mode", 0)) == 1:
        return None
    # Menu mode's main menus (map, inventory, stats, magic) report top menu 1; the shim names the shown one.
    top = int(obs.get("menu_class") or obs.get("top_menu", 0) or 0)
    tiles = obs.get("menu_tiles")
    out: dict[str, Any] = {"kind": MENU_NAMES.get(top, f"menu_{top}"), "text": [], "options": []}
    if not isinstance(tiles, list):
        return out
    by_i = {int(t["i"]): t for t in tiles if isinstance(t, dict) and "i" in t}
    kids: dict[int, list[dict[str, Any]]] = {}
    for t in tiles:
        kids.setdefault(int(t.get("p", -1)), []).append(t)
    sx, sy = _px_scale(width, height)

    def label_of(t: dict[str, Any]) -> str:
        if t.get("s"):
            return str(t["s"]).strip() if _shown(t) or _shown_text_child(t) else ""
        texts = [k for k in kids.get(int(t["i"]), []) if _shown(k) and k.get("s")]
        named = [k for k in texts if str(k.get("n", "")).endswith("_name")]  # a journal entry's quest name
        for k in named or texts:
            return str(k["s"]).strip()
        return BUTTON_LABELS.get(str(t.get("n", "")), "") if t.get("v") else ""

    def detail_of(t: dict[str, Any], label: str) -> str:
        parts = [
            str(k["s"]).strip()
            for k in kids.get(int(t["i"]), [])
            if _shown(k) and k.get("s") and not str(k.get("n", "")).endswith("_date")
        ]
        d = " ".join(x for x in parts if x and x != label)
        return d[:DETAIL_MAX]

    def _shown_text_child(t: dict[str, Any]) -> bool:
        return any(_shown(k) and k.get("s") for k in kids.get(int(t["i"]), []))

    def on_screen(t: dict[str, Any]) -> bool:
        x, y, w, h = (float(t.get(k, 0.0)) for k in ("x", "y", "w", "h"))
        cx, cy = (x + w / 2.0) * sx, (y + h / 2.0) * sy
        return 0 <= cx < width and 0 <= cy < height

    seen_labels: set[str] = set()
    used_text: set[int] = set()
    for t in tiles:
        if not t.get("v") or not t.get("tg") or int(t.get("id", -1)) <= 0 or t.get("n") in NOT_OPTIONS:
            continue
        lab = label_of(t)
        if not lab or not on_screen(t):
            continue
        x, y, w, h = (float(t.get(k, 0.0)) for k in ("x", "y", "w", "h"))
        key = f"{lab}@{round(y)}"
        if key in seen_labels:
            continue
        seen_labels.add(key)
        used_text.add(int(t["i"]))
        for k in kids.get(int(t["i"]), []):
            used_text.add(int(k["i"]))
        opt: dict[str, Any] = {
            "i": len(out["options"]),
            "label": lab,
            "_px": [round((x + w / 2.0) * sx, 1), round((y + h / 2.0) * sy, 1)],
            "_tile": int(t["i"]),
        }
        det = detail_of(t, lab)
        if det:
            opt["detail"] = det
        out["options"].append(opt)
    for t in tiles:
        if not _shown(t) or not t.get("s") or int(t["i"]) in used_text:
            continue
        # A text tile inside an option (deeper than its direct children) still belongs to that option.
        p, inside = int(t.get("p", -1)), False
        while p >= 0:
            if p in used_text:
                inside = True
                break
            p = int(by_i.get(p, {}).get("p", -1))
        if inside:
            continue
        s = str(t["s"]).strip()
        if s and s not in out["text"]:
            out["text"].append(s)
    # Top to bottom, then left to right, as a player reads them.
    out["options"].sort(key=lambda o: (o["_px"][1], o["_px"][0]))
    for i, o in enumerate(out["options"]):
        o["i"] = i
    return out


def public_menu(menu: dict[str, Any] | None) -> dict[str, Any] | None:
    if menu is None:
        return None
    return {
        "kind": menu["kind"],
        "text": menu["text"],
        "options": [{k: o[k] for k in ("i", "label", "detail") if k in o} for o in menu["options"]],
    }


def quest_of(obs: dict[str, Any], quests: dict[str, Any] | None) -> dict[str, Any] | None:
    """Active quest name and journal entry (the latest log text at or below the current stage)."""
    qid = P.fmt_id(P.parse_hex_id(obs.get("active_quest")))
    if not qid:
        return None
    q = (quests or {}).get(qid)
    if not q:
        return {"name": None, "journal": None}
    stage = obs.get("active_quest_stage")
    journal = None
    if isinstance(stage, int):
        logs = {int(k): v for k, v in (q.get("logs") or {}).items()}
        cands = [s for s in logs if s <= stage]
        if cands:
            journal = logs[max(cands)]
    return {"name": q.get("name"), "journal": journal}


def inventory_of(obs: dict[str, Any], items: dict[str, str]) -> dict[str, int]:
    w = obs.get("watch") or {}
    out: dict[str, int] = {}
    for fid, name in items.items():
        v = w.get(f"i{fid.upper()}")
        if isinstance(v, int) and v >= 0:
            out[name] = v
    return out


def model_observation_v3(
    obs: dict[str, Any],
    *,
    turn: int,
    world0: int,
    names: dict[str, str],
    last: dict[str, Any] | None,
    name_of: Any,
    quests: dict[str, Any] | None = None,
    items: dict[str, str] | None = None,
    width: int = 640,
    height: int = 480,
    heard: list[str] | None = None,
) -> dict[str, Any]:
    base = P.model_observation(
        obs, turn=turn, world0=world0, names=names, last=None, senses=2, name_of=name_of
    )
    out: dict[str, Any] = {"v": 3}
    for k in ("turn", "stop_reason", "t_ms", "mode", "cell", "interior", "pos", "yaw_deg", "pitch_deg"):
        if k in base:
            out[k] = base[k]
    menu = menu_of(obs, width=width, height=height)
    out["menu"] = public_menu(menu)
    if heard:
        # Everything the speaker said since the last action, in order (the session clicks through the lines).
        # Outside the dialogue too: a conversation can end on its last line.
        out["heard"] = list(heard)
        if out["menu"] is not None:
            out["menu"]["text"] = [t for t in out["menu"]["text"] if t not in heard]
    if out["mode"] == "game":
        out["target"] = base.get("target")
        out["nearby"] = base.get("nearby", [])
        out["compass"] = compass_of(obs)
    if "hp" in base:
        out["hp"] = base["hp"]
    body = body_of(obs)
    if body is not None:
        out["body"] = body
    out["quest"] = quest_of(obs, quests)
    if items:
        out["inventory"] = inventory_of(obs, items)
    out["last"] = last
    return out


def marker_pos(obs: dict[str, Any], i: int) -> list[float] | None:
    ms = markers_raw(obs)
    return ms[i]["pos"] if 0 <= i < len(ms) else None


def dist_xy(a: list[float], b: list[float]) -> float:
    return math.dist(a[:2], b[:2])
