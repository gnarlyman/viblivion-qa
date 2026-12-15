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

Clean sessions use actual menu, HUD and dialogue text in place of the compass, inferred journal and
goal inventory. They use the same gameplay sensors, with actor life state required for each actor shown.
"""

from __future__ import annotations

import math
import re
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
ACTION_TYPES_CLEAN = (
    *ACTION_TYPES_V3,
    "name_character",
    "listen",
    "heal",
    "consult",
    "survey",
    "travel",
    "drop",
    "retreat",
    "inspect",
)
CHARACTER_CREATION_MENU = "character_creation"
_CHARACTER_NAME = r"[A-Za-z]{1,16}"
_KEYS_V3: dict[str, dict[str, bool]] = {
    **{k: v for k, v in P._ACTION_KEYS.items() if k != "go_to"},
    "go_to": {"type": True, "ref": False, "marker": False},
    "attack": {"type": True, "ref": True},
    "menu_select": {"type": True, "option": True},
    "name_character": {"type": True, "name": True},
    "listen": {"type": True},
    "heal": {"type": True},
    "consult": {"type": True, "topic": True, "query": False, "page": False},
    "retreat": {"type": True, "ref": True},
    "inspect": {"type": True, "yaw_deg": False, "pitch_deg": False},
    "survey": {"type": True, "query": True},
    "travel": {"type": True, "option": True},
    "drop": {"type": True, "option": True},
    "surface": {"type": True},
}
# tab closes the inventory, journal and container menus; map (F4) opens the map, whose tabs hold the journal.
PRESS_KEYS_V3 = (*P.PRESS_KEYS, "tab", "map")
TOPICS = ("guide", "inventory", "equipment", "spells", "effects", "body")
PRESS_KEYS_CLEAN = (*PRESS_KEYS_V3, "inventory", "magic", "cast")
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
    1029: "birthsign",
    1030: "class",
    1031: "attributes",
    1032: "birthsign",
    1033: "specialization",
    1034: "persuasion",
    1036: CHARACTER_CREATION_MENU,
    1044: "title",
}


def validate_reply_v3(
    reply: Any,
    *,
    nearby_refs: set[str] | None = None,
    n_markers: int | None = None,
    n_options: int | None = None,
    clean: bool = False,
    menu_kind: str | None = None,
    n_results: int = 0,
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
    if typ not in (ACTION_TYPES_CLEAN if clean else ACTION_TYPES_V3):
        raise P.ActionError(f"unknown action type {typ!r}")
    spec = P._ACTION_KEYS["go_to"] if clean and typ == "go_to" else _KEYS_V3[typ]
    bad = set(action) - set(spec)
    if bad:
        raise P.ActionError(f"unknown keys for {typ}: {sorted(bad)}")
    for k, req in spec.items():
        if req and k not in action:
            raise P.ActionError(f"action.{k} is required for {typ}")
    if typ == "press":
        keys = PRESS_KEYS_CLEAN if clean else PRESS_KEYS_V3
        if action["key"] not in keys:
            raise P.ActionError(f"action.key must be one of {list(keys)}")
        return {"action": {"type": "press", "key": action["key"]}, "why": why, "note": note}
    if typ in ("look", "move", "activate", "wait", "done", "give_up"):
        return P.validate_reply({"action": action, "why": why, "note": note}, senses=2)
    out: dict[str, Any] = {"type": typ}
    if clean and nearby_refs is None:
        nearby_refs = set()  # no nearby list while in a menu
    if typ == "go_to":
        has_ref, has_marker = "ref" in action, "marker" in action
        if has_ref == has_marker:
            raise P.ActionError("go_to needs exactly one of ref (from nearby) or marker (from compass)")
        if has_ref:
            out["ref"] = _ref(action["ref"], nearby_refs)
        else:
            out["marker"] = _index(action["marker"], n_markers, "marker", "compass")
    elif typ in ("attack", "retreat"):
        out["ref"] = _ref(action["ref"], nearby_refs)
    elif typ == "inspect" and ("yaw_deg" in action or "pitch_deg" in action):
        if menu_kind:
            raise P.ActionError("turning to inspect requires game mode")
        out["yaw_deg"] = P._num(action, "yaw_deg", -180, 180) if "yaw_deg" in action else 0.0
        out["pitch_deg"] = P._num(action, "pitch_deg", -60, 60) if "pitch_deg" in action else 0.0
    elif typ == "consult":
        if action["topic"] not in TOPICS:
            raise P.ActionError(f"consult needs a topic from {TOPICS}")
        out["topic"] = action["topic"]
        if "query" in action:
            q = action["query"]
            if not isinstance(q, str) or not q.strip() or len(q) > 90:
                raise P.ActionError("consult query must be 1 to 90 characters")
            out["query"] = q.strip()
        if "page" in action:
            page = action["page"]
            if type(page) is not int or not 1 <= page <= 100000:
                raise P.ActionError("page must be a positive integer up to 100000")
            if action["topic"] == "guide" and "query" in action:
                raise P.ActionError("request a guide page or search by query")
            out["page"] = page
    elif typ in ("listen", "survey", "travel", "heal"):
        if menu_kind and not (typ == "listen" and menu_kind == "dialogue"):
            raise P.ActionError(f"{typ} requires game mode")
        if typ == "survey":
            query = action["query"]
            if not isinstance(query, str) or not query.strip() or len(query) > 90:
                raise P.ActionError("survey requires 1 to 90 characters")
            out["query"] = query.strip()
        elif typ == "travel":
            if n_results == 0:
                raise P.ActionError("No current route. Use survey with a query before travel.")
            out["option"] = _index(action["option"], n_results, "option", "survey")
    elif typ in ("menu_select", "drop"):
        if typ == "drop" and menu_kind != "inventory":
            raise P.ActionError("drop requires inventory")
        out["option"] = _index(action["option"], n_options, "option", "menu.options")
    elif typ == "name_character":
        if menu_kind != CHARACTER_CREATION_MENU:
            raise P.ActionError("name_character requires the character creation menu")
        name = action["name"]
        if not isinstance(name, str) or re.fullmatch(_CHARACTER_NAME, name) is None:
            raise P.ActionError("action.name must contain 1 to 16 ASCII letters")
        out["name"] = name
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


def reply_schema_v3(*, clean: bool = False) -> dict[str, Any]:
    sch = P.reply_schema(2)
    act = sch["properties"]["action"]["properties"]
    act["type"]["enum"] = list(ACTION_TYPES_CLEAN if clean else ACTION_TYPES_V3)
    act["key"]["enum"] = list(PRESS_KEYS_CLEAN if clean else PRESS_KEYS_V3)
    if clean:
        sch["required"].append("note")
        sch["properties"]["note"]["minLength"] = 1
        act["topic"] = {"type": "string", "enum": list(TOPICS)}
        act["page"] = {"type": "integer", "minimum": 1, "maximum": 100000}
        act["query"] = {"type": "string", "minLength": 1, "maxLength": 90}
        act["name"] = {"type": "string", "pattern": f"^{_CHARACTER_NAME}$"}
    else:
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
_GEAR_MENUS = {1002: "inv", 1008: "cont", 1022: "magic"}
_ITEM_TABS = ("All items", "Weapons", "Armor and clothing", "Alchemy", "Miscellaneous")
_GEAR_BUTTONS = {
    **{f"inv_tabs_p{i}": f"{label} tab" for i, label in enumerate(_ITEM_TABS, 1)},
    **{f"cont_p{i}_tab": f"{label} tab" for i, label in enumerate(_ITEM_TABS, 1)},
    **{
        f"magic_tabs_p{i}": f"{label} tab"
        for i, label in enumerate(
            ("All magic", "Target magic", "Touch magic", "Self magic", "Active effects"), 1
        )
    },
    "cont_icon_inv_off": "Show your inventory",
    "cont_icon_cont_off": "Show container contents",
}
_ITEM_STATS = {
    "count": "count",
    "cost": "value",
    "weight": "weight",
    "health": "condition",
    "damage": "damage",
}
_SPELL_STATS = {"cost": "magicka_cost", "duration": "duration", "magnitude": "magnitude"}
# The menu tree contains unexpanded control tokens. Use the same sandbox bindings
# as P.KEY_DIK. Leave unknown tokens visible for follow-up instead of guessing.
_CONTROL_LABELS = {
    "&sUActnForward;": "push W",
    "&sUActnBack;": "push S",
    "&sUActnSldleft;": "push A",
    "&sUActnSldright;": "push D",
    "&sUActnRun;": "push L-Shift",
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


def _shown_number(tile: dict[str, Any]) -> int | float | None:
    value = str(tile.get("s", "")).strip()
    if not _shown(tile) or re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value) is None:
        return None
    return float(value) if "." in value else int(value)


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


def menu_of(
    obs: dict[str, Any], *, width: int = 640, height: int = 480, clean: bool = False
) -> dict[str, Any] | None:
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
    gear = _GEAR_MENUS.get(top) if clean else None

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

    # Some list rows are still marked visible outside their pane, even within the screen.
    # Retain their identity for selection, but require scrolling before we can click them.
    bars = {
        t["n"]: t for t in tiles
        if clean and not gear and str(t.get("n", "")).endswith("_list_scroll_bar")
        and t.get("v") and t.get("tg") and on_screen(t)
    }
    gear_headers = []
    gear_stat_names: dict[str, str] = {}
    used_text: set[int] = set()
    if gear:
        visible = {t.get("n"): t for t in tiles if _shown(t) and on_screen(t)}
        footer_y = visible.get(f"{gear}_encumberance_text", {}).get("y")
        current = _shown_number(visible.get(f"{gear}_encumberance_text", {}))
        capacity = _shown_number(visible.get(f"{gear}_encumberance_max", {}))
        if current is not None and capacity is not None:
            out["carry_weight"] = {"current": current, "max": capacity}
            for field in ("text", "max", "slash"):
                if tile := visible.get(f"{gear}_encumberance_{field}"):
                    used_text.add(int(tile["i"]))
        if top == 1008:
            showing_inventory = "cont_icon_cont_off" in visible
            if showing_inventory != ("cont_icon_inv_off" in visible):
                out["showing"] = "inventory" if showing_inventory else "container"
        gear_headers = sorted(
            (float(t.get("y", 0)), str(t["s"]).strip())
            for n, t in visible.items()
            if isinstance(n, str)
            and n.startswith(f"{gear}_")
            and (n.endswith("_header_text") or n == "magic_active_header_top")
            and t.get("s")
        )
        columns = _SPELL_STATS if top == 1022 else _ITEM_STATS
        gear_stat_names = {f"{gear}_item_{column}": label for column, label in columns.items()}

    seen_labels: set[str] = set()
    for t in tiles:
        if not t.get("v") or not t.get("tg") or int(t.get("id", -1)) <= 0 or t.get("n") in NOT_OPTIONS:
            continue
        # The message background and prompt are hit targets too. Only its button tiles select an answer.
        if clean and top == 1001 and not str(t.get("n", "")).startswith("button_"):
            continue
        lab = label_of(t)
        gear_children: list[dict[str, Any]] = []
        gear_category = ""
        if gear:
            n = str(t.get("n", ""))
            gear_children = [
                child for child in kids.get(int(t["i"]), ()) if _shown(child) and on_screen(child)
            ]
            item_name = next((c for c in gear_children if c.get("n") == f"{gear}_item_name"), None)
            if item_name is not None and item_name.get("s"):
                lab = str(item_name["s"]).strip()
                y = float(t.get("y", 0))
                gear_category = next(
                    (label for header_y, label in reversed(gear_headers) if header_y <= y), ""
                )
                if gear_category == "Active Effects":
                    continue
            elif n in _GEAR_BUTTONS:
                lab = _GEAR_BUTTONS[n]
            elif not n.startswith("cont_button_"):
                continue
        if clean and top == 1036 and t.get("n") == "race_name":
            lab = lab.strip(" |\x7f") or "Name (ready to type)"
        pane = by_i.get(int(t.get("p", -1)), {})
        pane_name = str(pane.get("n", ""))
        bar = None
        if bars and pane_name.endswith("_list_pane") and int(t.get("li", -1)) >= 0:
            bar = bars.get(pane_name.removesuffix("_pane") + "_scroll_bar")
        if not lab or (not on_screen(t) and not bar):
            continue
        x, y, w, h = (float(t.get(k, 0.0)) for k in ("x", "y", "w", "h"))
        # The name field is centered text. Its x is the anchor, unlike button rectangles.
        if clean and top == 1036 and t.get("n") == "race_name":
            x -= w / 2.0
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
        if bar:
            first = float(pane.get("y", 0))
            # The track is inset at both ends of the pane by the same amount.
            last = bar["y"] + bar["h"] + (bar["y"] - first)
            if not first <= y + h / 2 < last:
                marker = next(
                    (
                        c for c in kids.get(bar["i"], [])
                        if c.get("n") == "vertical_scroll_marker" and c.get("v")
                    ),
                    None,
                )
                if not marker or marker["h"] >= bar["h"]:
                    continue
                half = marker["h"] / 2
                end = bar["y"] + (bar["h"] - half if y + h / 2 >= last else half)
                opt["_scroll_px"] = [
                    (marker["x"] + marker["w"] / 2) * sx, (marker["y"] + half) * sy, end * sy
                ]
            elif not on_screen(t):
                continue
            opt["_list_row"] = (pane_name, int(t["li"]))
        if gear and gear_children:
            stats = {}
            for child in gear_children:
                stat = gear_stat_names.get(str(child.get("n", "")))
                if stat and (value := _shown_number(child)) is not None:
                    if stat == "damage" and gear_category != "Weapons":
                        stat = "armor" if gear_category in ("Apparel", "Armor") else "damage_or_armor"
                    stats[stat] = value
            if stats:
                opt["stats"] = stats
            if gear_category:
                opt["category"] = gear_category
                # The tile tree includes list entries behind the footer. A click there hits the
                # carry-weight display or a tab instead of the item. Resolve via category first.
                if footer_y and y + h / 2 >= footer_y:
                    opt["_clipped"] = True
            if top in (1002, 1022) and isinstance(t.get("equipped"), bool):
                opt["equipped"] = t["equipped"]
            det = " ".join(
                str(c["s"]).strip()
                for c in gear_children
                if c.get("s") and c.get("n") not in gear_stat_names and str(c["s"]).strip() != lab
            )[:DETAIL_MAX]
        else:
            det = detail_of(t, lab)
        if det:
            opt["detail"] = det
        out["options"].append(opt)
    for t in tiles:
        if not _shown(t) or not t.get("s") or int(t["i"]) in used_text:
            continue
        if gear and not on_screen(t):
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
        if clean and "&sUActn" in s:
            for token, label in _CONTROL_LABELS.items():
                s = s.replace(token, label)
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
        "options": [
            {k: o[k] for k in ("i", "label", "detail", "stats", "category", "equipped") if k in o}
            for o in menu["options"]
        ],
        **{k: menu[k] for k in ("carry_weight", "showing") if k in menu},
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


def _clean_nearby(obs: dict[str, Any]) -> list[dict[str, Any]]:
    """Keep actors with a sampled life state. The shim writes dead as the integer 0 or 1."""
    out = []
    for entry in obs.get("nearby") or []:
        dead = entry.get("dead")
        if entry.get("ft") in (35, 36) and not (isinstance(dead, int) and dead in (0, 1)):
            continue
        out.append(entry)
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
    clean: bool = False,
) -> dict[str, Any]:
    if clean:
        # Filter before v2 ranks and caps the list, so omitted actors don't crowd out usable targets.
        obs = {**obs, "nearby": _clean_nearby(obs) if int(obs.get("mode", 0)) == 1 else []}
    base = P.model_observation(
        obs, turn=turn, world0=world0, names=names, last=None, senses=2, name_of=name_of
    )
    out: dict[str, Any] = {"v": 3, **{k: base[k] for k in ("turn", "stop_reason", "t_ms", "mode")}}
    # Character creation already has a cell but can still report a placeholder swimming state.
    pregame = not P.parse_hex_id(obs.get("cell_id")) or obs.get("top_menu") == 1036
    if not (clean and out["mode"] == "menu" and pregame):
        for k in ("cell", "interior", "pos", "yaw_deg", "pitch_deg", "hp"):
            if k in base:
                out[k] = base[k]
        body = body_of(obs)
        if body is not None:
            out["body"] = body
            if clean:
                for key in ("equipment_icon", "spell_icon"):
                    if isinstance(path := obs.get(key), str) and path:
                        body[key] = re.split(r"[\\/]", path)[-1].removesuffix(".dds")
    menu = menu_of(obs, width=width, height=height, clean=clean)
    out["menu"] = public_menu(menu)
    if heard:
        # Everything the speaker said since the last action, in order (the session clicks through the lines).
        # Outside the dialogue too: a conversation can end on its last line.
        out["heard"] = list(heard)
        if out["menu"] is not None:
            out["menu"]["text"] = [t for t in out["menu"]["text"] if t not in heard]
    if out["mode"] == "game":
        target = base.get("target")
        if clean and target and target["type"] in ("NPC_", "CREA") and "dead" not in target:
            target = None
        out["target"] = target
        out["nearby"] = base.get("nearby", [])
        if clean:
            raw_hud = obs.get("hud")
            if isinstance(raw_hud, list):
                seen = {line.strip() for line in heard or []}
                hud = []
                for raw_line in raw_hud:
                    line = raw_line.strip() if isinstance(raw_line, str) else ""
                    if line and line not in seen:
                        hud.append(line)
                        seen.add(line)
                if hud:
                    out["hud"] = hud
        else:
            out["compass"] = compass_of(obs)
    if not clean:
        out["quest"] = quest_of(obs, quests)
        if items:
            out["inventory"] = inventory_of(obs, items)
    out["last"] = None if clean and last and "marker" in last else last
    return out


def marker_pos(obs: dict[str, Any], i: int) -> list[float] | None:
    ms = markers_raw(obs)
    return ms[i]["pos"] if 0 <= i < len(ms) else None


def dist_xy(a: list[float], b: list[float]) -> float:
    return math.dist(a[:2], b[:2])
