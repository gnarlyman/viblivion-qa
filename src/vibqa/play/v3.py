"""Senses v3 (docs/AI_PLAY_POC_SPEC.md section 16): compass markers, menus, body state, journal and the
goal's inventory items, and the actions that use them (`go_to` a marker, `attack`, `menu_select`,
`surface`).

Pure functions over the shim observation, like protocol.py. What the model sees is what the HUD and the
menus show a player:

* `compass`: the active quest's markers as bearings relative to the heading, `through_door` when the
  marker stands on a load door (the HUD's door arrow); no distance, as on the HUD.
* `menu`: the top menu's visible text (`text`) and its clickable entries (`options`), read from the menu's
  own tile tree. Pixel positions stay in the session; the model picks an option index.
* `body`: swimming, under water, breath left (the breath meter), weapon out and sneak stance.
* `quest`: the active quest's name and its latest journal entry (Oblivion.esm), as the journal shows it.
* `inventory`: the counts of the goal's listed items, as the inventory screen shows them.

Clean sessions use actual menu, HUD and dialogue text in place of the compass, inferred journal and
goal inventory. They use the same gameplay sensors, with actor life state required for each actor shown.
"""

from __future__ import annotations

import math
import re
from itertools import permutations
from typing import Any

from vibqa.play import agenda
from vibqa.play import protocol as P


def quest_notice(line: str) -> bool:
    """A transient journal change, distinct from dialogue or an instruction."""
    return line.strip().casefold().startswith(("quest updated:", "quest added:", "quest completed:"))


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
    "drink",
    "protect",
    "charm",
    "recover_magicka",
    "wait_hour",
    "plan",
    "consult",
    "survey",
    "travel",
    "fast_travel",
    "set_hours",
    "set_quantity",
    "drop",
    "wear",
    "cast",
    "follow",
    "yield",
    "retreat",
    "inspect",
    "evade",
    "rejoin_path",
    "snap_pathgrid",
    "bind_hotkey",
    "console",
    "gather",
    "loot",
    "brew",
    "repair",
    "enchant",
    "ask",
    "practice",
    "sell",
    "buy",
    "spar",
    "stash",
    "sit",
    "carry",
)
CHARACTER_CREATION_MENU = "character_creation"
# Fight-lab setup commands (AI-276). The session refuses them unless it was started with `lab`.
LAB_COMMAND = re.compile(
    r"player\.placeatme [0-9A-Fa-f]{6,8} [1-3]|player\.restoreav (health|magicka|fatigue) \d{1,4}"
    r"|player\.additem [0-9A-Fa-f]{6,8} [1-9]\d?|player\.removeitem [0-9A-Fa-f]{6,8} [1-9]\d?"
    r"|player\.equipitem [0-9A-Fa-f]{6,8}"
    # AI-352 lab: a foe spawned in a quiet arena may not attack until told to.
    r"|[0-9A-Fa-f]{8}\.startcombat player"
    # AI-308 lab: select a reference and run its OnActivate as the player, to tell a pick failure
    # from a script that does not run.
    r"|prid [0-9A-Fa-f]{5,8}|activate player( 1)?|player\.moveto [0-9A-Fa-f]{5,8}|coc [A-Za-z]{3,40}"
)
_CHARACTER_NAME = r"[A-Za-z]{1,16}"
_KEYS_V3: dict[str, dict[str, bool]] = {
    **{k: v for k, v in P._ACTION_KEYS.items() if k != "go_to"},
    "go_to": {"type": True, "ref": False, "marker": False},
    "attack": {"type": True, "ref": True},
    "menu_select": {"type": True, "option": True},
    "name_character": {"type": True, "name": True},
    "listen": {"type": True},
    "heal": {"type": True},
    "drink": {"type": True, "query": True},
    "protect": {"type": True},
    "charm": {"type": True, "ref": True},
    "recover_magicka": {"type": True},
    "wait_hour": {"type": True, "until": False},
    "plan": {"type": True, "goals": True},
    "consult": {"type": True, "topic": True, "query": False, "page": False},
    "retreat": {"type": True, "ref": True},
    "follow": {"type": True, "ref": True},
    "yield": {"type": True, "ref": True},
    "inspect": {"type": True, "yaw_deg": False, "pitch_deg": False},
    "survey": {"type": True, "query": True},
    "travel": {"type": True, "option": False, "query": False, "on_foot": False, "past_enemies": False,
               "outside": False},
    "fast_travel": {"type": True, "query": True},
    "set_hours": {"type": True, "hours": True},
    "set_quantity": {"type": True, "count": True},
    "drop": {"type": True, "option": False, "item": False},
    "wear": {"type": True, "item": True},
    "cast": {"type": True, "item": True, "ref": False},  # on whom, for what a quest gave her to use on others
    "surface": {"type": True},
    "evade": {"type": True, "option": True},
    "rejoin_path": {"type": True},
    "snap_pathgrid": {"type": True},
    "bind_hotkey": {"type": True, "option": True, "slot": True},
    "console": {"type": True, "command": True},
    "gather": {"type": True, "query": False},
    "loot": {"type": True, "ref": False},
    "brew": {"type": True, "query": False},
    "repair": {"type": True},
    "enchant": {"type": True},
    "ask": {"type": True, "ref": False, "topic": False},
    "sit": {"type": True, "ref": False},
    "carry": {"type": True, "ref": True},
    "practice": {"type": True},
    "sell": {"type": True},
    "buy": {"type": True, "item": False, "count": False},
    "spar": {"type": True, "ref": False},  # without one: a creature she summons herself
    "stash": {"type": True, "direction": True, "item": False, "count": False},
}
# tab closes the inventory, journal and container menus; map (F4) opens the map, whose tabs hold the journal.
PRESS_KEYS_V3 = (*P.PRESS_KEYS, "tab", "map")
TOPICS = (
    "guide", "inventory", "equipment", "spells", "effects", "body", "destinations", "skills",
    "alchemy", "supplies", "attributes", "completed", "opportunities", "briefings", "journal", "jobs",
    "curiosity", "goals", "trade",
)
PRESS_KEYS_CLEAN = (
    *PRESS_KEYS_V3, "inventory", "magic", "cast", "wait_menu",
    "quick1", "quick2", "quick3", "quick4", "quick5", "quick6", "quick7", "quick8",
)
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
    1014: "lockpick",
    1016: "quantity",
    1022: "magic",
    1023: "map",
    1025: "negotiate",
    1026: "book",
    1027: "level_up",
    1028: "training",
    1029: "birthsign",
    1030: "class",
    1031: "attributes",
    1032: "birthsign",
    1033: "specialization",
    1034: "persuasion",
    1035: "item_selection",
    1036: CHARACTER_CREATION_MENU,
    1040: "alchemy",
    1044: "title",
    1048: "sigil_stone",
    1051: "text_entry",  # the custom class name, filled in already (AI-364)
}
# The history of a career is keyed to the names above, so a screen that it never reads is added here.
SCREENS = {**MENU_NAMES, 1037: "spell_shop"}


def nearby_refs(view: dict[str, Any]) -> set[str]:
    """Resolve the same disclosed live references during play and subsequent audit."""
    if "nearby" not in view:
        return set()
    live = list(view.get("nearby") or [])
    live.extend(n for n in view.get("survey") or [] if n.get("static") is False)
    result = (view.get("last") or {}).get("result") or {}
    if result.get("topic") == "curiosity":
        live.extend(
            n for n in result.get("people", []) if n.get("dead") is False and n.get("hostile") is False
        )
    if result.get("topic") == "jobs" and (lead := (result.get("curiosity") or {}).get("person")):
        if lead.get("dead") is False and lead.get("hostile") is False:
            live.append(lead)
    if book := (view.get("local_training") or {}).get("book"):
        live.append(book)
    return {str(n["ref"]) for n in live if n.get("ref")}


def resolve_survey_door(reply: Any, view: dict, manifest: dict) -> Any:
    """A disclosed route entrance can name a travel leg. It grants no live target or activation."""
    if manifest.get("survey_door_refs") is not True or view.get("mode") != "game" or view.get("menu"):
        return reply
    action = reply.get("action") if isinstance(reply, dict) else None
    if (
        not isinstance(action, dict) or action.get("type") != "go_to" or set(action) != {"type", "ref"}
        or not isinstance(action["ref"], str)
    ):
        return reply
    ref = P.fmt_id(P.parse_hex_id(action["ref"]))
    if not ref or ref == "00000000" or ref in nearby_refs(view):
        return reply
    for i, hit in enumerate(view.get("survey") or []):
        if hit.get("i") == i and hit.get("via_ref") == ref and not hit.get("no_route"):
            return {**reply, "action": {"type": "travel", "option": i}}
    return reply


# How she goes: not by the map, with no stop for a fight, and only as far as the door.
WALKS = ("on_foot", "past_enemies", "outside")


def _walks(action: dict[str, Any]) -> dict[str, bool]:
    for k in WALKS:
        if type(action.get(k, False)) is not bool:
            raise P.ActionError(f"{action['type']} {k} must be true or false")
    return {k: True for k in WALKS if action.get(k)}


def action_keys(kind: str, *, clean: bool) -> dict[str, bool]:
    """Required and optional fields shared by validation and structured-output drivers."""
    if clean and kind == "go_to":
        return {**P._ACTION_KEYS[kind], "past_enemies": False}
    if clean and kind == "attack":
        return {**_KEYS_V3[kind], "style": False}
    if clean and kind == "retreat":
        return {**_KEYS_V3[kind], "heal": False}
    if clean and kind == "press":
        return {**_KEYS_V3[kind], "count": False}
    if clean and kind == "listen":
        return {**_KEYS_V3[kind], "unseen": False, "endure": False}
    return _KEYS_V3[kind]


# Keys a model uses for a fast_travel destination instead of `query`.
FAST_TRAVEL_ALIASES = ("name", "destination", "target", "claim", "place", "to")

# Keys a model adds that restate what the action already does; dropped, not rejected (AI-281).
_HARMLESS_ACTION_KEYS: dict[str, tuple[str, ...]] = {
    "go_to": ("stop_on_target",),
    "plan": ("page",),  # AI-297: copied from consult goals paging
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
    # Some otherwise-valid replies put the explanation inside the action
    # (for example {"action":{"type":"plan","goals":[...],"why":"..."}}).
    # These are reply metadata, never action fields: lift them to the reply
    # envelope instead of burning a turn on a wording mistake. Keep explicit
    # top-level values authoritative when both are present.
    action_obj = reply.get("action")
    lift_reason = (
        isinstance(action_obj, dict) and "reason" in action_obj
        and "why" not in reply and "reason" not in reply
    )
    if isinstance(action_obj, dict) and (any(k in action_obj for k in ("why", "note")) or lift_reason):
        action_obj = dict(action_obj)
        reply = dict(reply)
        reply["action"] = action_obj
        if "why" not in reply:
            for alias in ("why", "reason") if lift_reason else ("why",):
                if isinstance(action_obj.get(alias), str) and action_obj[alias].strip():
                    reply["why"] = action_obj[alias]
                    break
        if "note" not in reply and isinstance(action_obj.get("note"), str):
            reply["note"] = action_obj["note"]
        for alias in (("why", "reason", "note") if lift_reason else ("why", "note")):
            action_obj.pop(alias, None)
    if "why" not in reply and isinstance(reply.get("reason"), str):
        # Models sometimes use the naturally named field instead of `why`.
        # Accept the synonym rather than burning all repair attempts on it.
        reply = {**{k: v for k, v in reply.items() if k != "reason"}, "why": reply["reason"]}
    if "why" not in reply and isinstance(reply.get("note"), str) and reply["note"].strip():
        # AI-351: DeepSeek a9aa sent the same plan with a note and no `why` three times and the
        # session ended on its first turn. The note says what it is doing; let it stand for why.
        reply["why"] = reply["note"]
    extra = set(reply) - set(P._REPLY_KEYS)
    if extra:
        raise P.ActionError(f"unknown reply keys {sorted(extra)}")
    if "action" not in reply or "why" not in reply:
        raise P.ActionError("reply.action and reply.why are required")
    why, note = reply.get("why", ""), reply.get("note", "")
    if not isinstance(why, str) or not isinstance(note, str):
        raise P.ActionError("why and note must be strings")
    if P._words(why) > P.WHY_MAX_WORDS or len(why) > P.TEXT_MAX_CHARS:
        # An over-long reason does not make a valid action wrong: keep the first words, so a wordy
        # model is not stopped for it (v16b Haiku: three long reasons in a row ended the session).
        why = " ".join(why.split()[: P.WHY_MAX_WORDS])[: P.TEXT_MAX_CHARS]
    if P._words(note) > P.NOTE_MAX_WORDS or len(note) > P.TEXT_MAX_CHARS:
        # Same for a wordy note: keep its first words (AI-281: Haiku ended driver_invalid on it).
        note = " ".join(note.split()[: P.NOTE_MAX_WORDS])[: P.TEXT_MAX_CHARS]
    action = reply["action"]
    if not isinstance(action, dict):
        raise P.ActionError("action must be an object")
    typ = action.get("type")
    if typ not in (ACTION_TYPES_CLEAN if clean else ACTION_TYPES_V3):
        raise P.ActionError(f"unknown action type {typ!r}")
    harmless = [k for k in _HARMLESS_ACTION_KEYS.get(typ, ()) if k in action]
    if typ != "give_up" and "reason" in action:
        harmless.append("reason")
    if harmless:
        # Commentary, or a flag that only restates what the action already does, is not a
        # different action: drop it instead of rejecting the reply (AI-281).
        action = {k: v for k, v in action.items() if k not in harmless}
    if typ == "fast_travel":
        action = dict(action)
        # `query` is the canonical field, but a destination name is an obvious
        # synonym. A stray reason inside the action is harmless justification;
        # keep validation strict for every other action type.
        if "query" not in action:
            # AI-300: DeepSeek v15cy wrote {"claim": "Anvil"} three times and the run ended.
            for alias in FAST_TRAVEL_ALIASES:
                if isinstance(action.get(alias), str) and action[alias].strip():
                    action["query"] = action[alias]
                    break
        for alias in (*FAST_TRAVEL_ALIASES, "reason"):
            action.pop(alias, None)
    if typ in ("look", "inspect"):
        action = P.plain_turn(action)
    spec = action_keys(typ, clean=clean)
    bad = set(action) - set(spec)
    if bad:
        raise P.ActionError(P.action_key_error(typ, bad, spec))
    for k, req in spec.items():
        if req and k not in action:
            raise P.ActionError(f"action.{k} is required for {typ}")
    if typ == "press":
        keys = PRESS_KEYS_CLEAN if clean else PRESS_KEYS_V3
        if action["key"] not in keys:
            raise P.ActionError(f"action.key must be one of {list(keys)}")
        if action["key"] == "wait_menu" and menu_kind:
            raise P.ActionError("wait_menu requires game mode")
        out_press: dict[str, Any] = {"type": "press", "key": action["key"]}
        if "count" in action:
            count = action["count"]
            top = P.MAX_REPEAT.get(action["key"])
            if top is None:
                raise P.ActionError("action.count repeats jump or cast only")
            if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= top:
                raise P.ActionError(f"action.count must be an integer 1..{top} for {action['key']}")
            if menu_kind:
                raise P.ActionError(f"repeated {action['key']} requires game mode")
            if count > 1:
                out_press["count"] = count
        return {"action": out_press, "why": why, "note": note}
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
        out.update(_walks(action))
    elif typ in ("attack", "retreat", "follow", "charm", "yield"):
        out["ref"] = _ref(action["ref"], nearby_refs)
        if "heal" in action:
            if type(action["heal"]) is not bool:
                raise P.ActionError("retreat heal must be a boolean")
            out["heal"] = action["heal"]
        if "style" in action:
            if action["style"] not in ("auto", "melee", "guarded", "backpedal", "tactical", "duel"):
                raise P.ActionError("attack style must be auto, melee, guarded, backpedal, tactical or duel")
            out["style"] = action["style"]
    elif typ == "inspect" and ("yaw_deg" in action or "pitch_deg" in action):
        if menu_kind:
            raise P.ActionError("turning to inspect requires game mode")
        out["yaw_deg"] = P._num(action, "yaw_deg", -180, 180) if "yaw_deg" in action else 0.0
        out["pitch_deg"] = P._pitch(action) if "pitch_deg" in action else 0.0
    elif typ == "fast_travel":
        if menu_kind != "map":
            # AI-286: DeepSeek v15cj sent fast_travel from the game twice after this bare message.
            raise P.ActionError(
                'fast_travel works only on the open map. Send {"type":"press","key":"map"} now, '
                "pick the World map tab, then send fast_travel"
            )
        query = action["query"]
        if not isinstance(query, str) or not query.strip() or len(query) > 90:
            raise P.ActionError("fast_travel requires a destination name up to 90 characters")
        out["query"] = query.strip()
    elif typ == "plan":
        out["goals"] = agenda.validate(action["goals"])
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
    elif typ == "wait_hour" and "until" in action:
        if menu_kind:
            raise P.ActionError("wait_hour requires game mode")
        if type(action["until"]) is not int or not 0 <= action["until"] <= 23:
            raise P.ActionError("wait_hour until must be an hour of the day, 0 to 23")
        out["until"] = action["until"]
    elif typ in ("listen", "survey", "travel", "heal", "drink", "protect", "recover_magicka", "wait_hour"):
        if menu_kind and not (typ == "listen" and menu_kind == "dialogue"):
            raise P.ActionError(f"{typ} requires game mode")
        for how in ("unseen", "endure") if typ == "listen" else ():
            if type(action.get(how, False)) is not bool:
                raise P.ActionError(f"listen {how} must be true or false")
            out.update({how: True} if action.get(how) and not menu_kind else {})
        if typ in ("survey", "drink"):
            query = action["query"]
            if not isinstance(query, str) or not query.strip() or len(query) > 90:
                raise P.ActionError(f"{typ} requires a query of 1 to 90 characters")
            out["query"] = query.strip()
        elif typ == "travel":
            foot = _walks(action)
            if clean and (query := action.get("query")) and "option" not in action:
                if not isinstance(query, str) or not query.strip() or len(query) > 90:
                    raise P.ActionError("travel by name takes a query of 1 to 90 characters")
                return {"action": {"type": typ, "query": query.strip(), **foot}, "why": why, "note": note}
            if "query" in action or "option" not in action:
                raise P.ActionError("travel takes either the option of a survey result or a query")
            if n_results == 0:
                raise P.ActionError("No current route. Use survey with a query before travel.")
            out.update(option=_index(action["option"], n_results, "option", "survey"), **foot)
    elif typ == "evade":
        if menu_kind:
            raise P.ActionError("evade requires game mode")
        out["option"] = _index(action["option"], None, "option", "cover_candidates")
    elif typ == "rejoin_path":
        if menu_kind:
            raise P.ActionError("rejoin_path requires game mode")
    elif typ == "snap_pathgrid":
        if menu_kind:
            raise P.ActionError("snap_pathgrid requires game mode")
    elif typ in ("loot", "sit", "carry"):
        if menu_kind:
            raise P.ActionError(f"{typ} requires game mode; close this menu first")
        if "ref" in action:
            out["ref"] = _ref(action["ref"], nearby_refs)
    elif typ == "stash":
        direction = action["direction"]
        if menu_kind or direction not in ("deposit", "withdraw"):
            raise P.ActionError("stash requires game mode and a direction of deposit or withdraw")
        count = action.get("count", 1)
        if type(count) is not int or not 1 <= count <= 999999:
            raise P.ActionError("Use a positive count up to 999999")
        out["direction"] = direction
        if "count" in action:
            out["count"] = count
        if direction == "withdraw" or "item" in action:  # a deposit without an item stores all spare gear
            item = action.get("item")
            if not isinstance(item, str) or not re.fullmatch(r"[0-9a-fA-F]{8}", item) or not int(item, 16):
                raise P.ActionError("Use the eight-digit item ID from the pack or stash")
            out["item"] = item.upper()
    elif typ == "spar":
        if menu_kind:
            raise P.ActionError("spar requires game mode")
        if "ref" in action:
            out["ref"] = _ref(action["ref"], nearby_refs)
    elif typ == "ask":
        if menu_kind and menu_kind != "dialogue":
            raise P.ActionError("ask works in a conversation, or in the world with a ref")
        if not menu_kind:
            out["ref"] = _ref(action.get("ref"), nearby_refs)
        if "topic" in action:
            if not isinstance(action["topic"], str) or not 1 <= len(action["topic"].strip()) <= 60:
                raise P.ActionError("ask topic must be one line of their list")
            out["topic"] = " ".join(action["topic"].split())
    elif typ == "buy":
        if menu_kind not in ("container", "spell_shop"):
            raise P.ActionError("buy works in a merchant's open trade menu: choose Barter first, or "
                                "\"Buy spells\" for a spell")
        if menu_kind == "spell_shop" and "item" not in action:
            raise P.ActionError("buy needs the name of the spell here, as item")
        if "item" in action:
            if not isinstance(action["item"], str) or not 1 <= len(action["item"].strip()) <= 60:
                raise P.ActionError("buy item must be the name of one thing they sell")
            out["item"] = action["item"].strip()
        if "count" in action:
            if type(action["count"]) is not int or not 1 <= action["count"] <= 20 or "item" not in action:
                raise P.ActionError("buy count must be 1 to 20, with an item")
            out["count"] = action["count"]
    elif typ == "sell":
        if menu_kind != "container":
            raise P.ActionError("sell works in a merchant's open trade menu: choose Barter first")
    elif typ in ("repair", "practice", "enchant"):
        if menu_kind and not (typ == "repair" and menu_kind == "item_selection"):
            raise P.ActionError(f"{typ} requires game mode; close this menu first")
    elif typ in ("gather", "brew"):
        if menu_kind:
            raise P.ActionError(f"{typ} requires game mode")
        if "query" in action:
            query = action["query"]
            if not isinstance(query, str) or not 1 <= len(query.strip()) <= 90:
                what = "a plant name" if typ == "gather" else "an effect"
                raise P.ActionError(f"{typ} query must be {what} of 1 to 90 characters")
            out["query"] = query.strip()
    elif typ == "bind_hotkey":
        if menu_kind != "magic":
            raise P.ActionError("bind_hotkey requires the Magic menu; press magic first")
        out["option"] = _index(action["option"], n_options, "option", "menu.options")
        slot = action["slot"]
        if type(slot) is not int or not 1 <= slot <= 8:
            raise P.ActionError("hotkey slot must be an integer from 1 to 8")
        out["slot"] = slot
    elif typ == "console":
        if menu_kind or not clean:
            raise P.ActionError("console requires game mode with the console-enabled play option")
        command = action["command"]
        if command != "tcl" and not LAB_COMMAND.fullmatch(str(command)):
            raise P.ActionError("console action is restricted to tcl (toggle collision)")
        out["command"] = command
    elif typ == "set_quantity":
        if menu_kind != "quantity" or type(action["count"]) is not int or not 1 <= action["count"] <= 999999:
            raise P.ActionError("set_quantity requires a quantity menu and positive count up to 999999")
        out["count"] = action["count"]
    elif typ == "set_hours":
        if menu_kind != "sleep_wait":
            raise P.ActionError("set_hours requires the sleep or wait menu")
        hours = action["hours"]
        if type(hours) is not int or not 1 <= hours <= 24:
            raise P.ActionError("hours must be an integer from 1 to 24")
        out["hours"] = hours
    elif typ in ("wear", "cast"):
        if menu_kind is not None:
            raise P.ActionError(f"{typ} works in the world, with no menu open")
        out["item"] = _thing(action["item"], typ)
        if "ref" in action:
            out["ref"] = _ref(action["ref"], nearby_refs)
    elif typ == "drop" and action.get("option") is None:
        if menu_kind not in (None, "inventory"):
            raise P.ActionError("drop without an option works in the world and in the inventory")
        if "item" in action:
            out["item"] = _thing(action["item"], typ)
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


def _thing(raw: Any, typ: str) -> str:
    if not isinstance(raw, str) or not 1 <= len(raw.strip()) <= 60:
        raise P.ActionError(f"{typ} item must be the name of one thing you carry")
    return raw.strip()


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
        act["goals"] = agenda.schema()
        act["page"] = {"type": "integer", "minimum": 1, "maximum": 100000}
        act["hours"] = {"type": "integer", "minimum": 1, "maximum": 24}
        act["count"] = {"type": "integer", "minimum": 1, "maximum": 999999}
        act["direction"] = {"type": "string", "enum": ["deposit", "withdraw"]}
        act["item"] = {"type": "string", "pattern": "^[0-9a-fA-F]{8}$"}
        act["style"] = {
            "type": "string", "enum": ["auto", "melee", "guarded", "backpedal", "tactical", "duel"]
        }
        act["heal"] = {"type": "boolean"}
        act |= dict.fromkeys(("unseen", "endure"), {"type": "boolean"})
        act.update({k: {"type": "boolean"} for k in WALKS})
        act["until"] = {"type": "integer", "minimum": 0, "maximum": 23}
        act["query"] = {"type": "string", "minLength": 1, "maxLength": 90}
        act["name"] = {"type": "string", "pattern": f"^{_CHARACTER_NAME}$"}
        act["slot"] = {"type": "integer", "minimum": 1, "maximum": 8}
        act["command"] = {"type": "string", "enum": ["tcl"]}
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
        "underwater": b.get("underwater") == 1 or b.get("submerged") == 1,
        "weapon_out": b.get("weapon_out") == 1,
    }
    if type(b.get("sneaking")) is int and b["sneaking"] in (0, 1):
        out["sneaking"] = bool(b["sneaking"])
    if b.get("sit") == P.SIT_SLEEP_SITTING:
        out["sitting"] = True
    if out["underwater"] and isinstance(b.get("breath"), (int, float)) and b["breath"] >= 0:
        bmax = float(b.get("breath_max") or BREATH_MAX_S)
        out["breath_pct"] = int(round(100.0 * max(0.0, min(1.0, float(b["breath"]) / bmax))))
        if b.get("underwater") == 0:
            out["water_breathing"] = True  # her air does not go down
    return out


def _px_scale(width: int, height: int) -> tuple[float, float]:
    """Menu units -> screen pixels. The menu canvas is 960 units high (and 960 * aspect wide) at UI scale
    100 (InterfaceManager::GetScreenWidth/Height); so one unit is height / 960 pixels on both axes."""
    s = float(height) / 960.0
    return s, s


# Icon buttons with no text of their own.
_DIALOG_SERVICES = {
    "dialog_training": "Training",
    "dialog_barter": "Barter",
    "dialog_persuade": "Persuasion",
    "dialog_repair": "Repair",
    "dialog_recharge": "Recharge",
    "dialog_spell_buy": "Buy spells",
}
BUTTON_LABELS = {
    "dialog_goodbye": "Goodbye",
    # MapMenu's tab strip (menus/map/map_menu.xml); the journal is the quest tabs of the map.
    "map_tab_page_1_target": "Local map tab",
    "map_tab_page_2_target": "World map tab",
    "map_tab_page_3_target": "Active quest tab",
    "map_tab_page_4_target": "Current quests tab",
    "map_tab_page_5_target": "Completed quests tab",
    "sigil_item_enchant_rect": "Choose the item to enchant",
    "sigil_name_background": "Name of the enchanted item",
}
# Clickable covers on the HUD behind an open main menu. Their tile ids are the
# interface callback ids, not the icon image ids.
_HUD_TARGET_LABELS = {
    9: "Status bars",
    10: "Inventory icon",
    11: "Spell icon",
    12: "Map icon",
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
    "&sUActnActivate;": "push Space",
    "&sUActnRdyitem;": "push F",
    "&sUActnUse;": "click the left mouse button",
    "&sUActnBlock;": "hold the right mouse button",
    "&sUActnCast;": "push C",
    "&sUActnCrouch;": "push L-Ctrl",
    "&sUActnMenumode;": "push Tab",
}


def keys_named(text: str) -> str:
    """The game's text with its keys in words. These are all the tokens Oblivion.esm has."""
    if "&sUActn" in text:
        for token, label in _CONTROL_LABELS.items():
            text = text.replace(token, label)
    return text


DETAIL_MAX = 300
# Click targets that are not choices (the dialogue's full-screen "continue" layout; the session clicks it).
NOT_OPTIONS = {"dialog_text_layout", "map_background"}
_SLEEP_BUTTONS = {"sleep_button_sleep_wait", "sleep_button_cancel"}
_SLEEP_DURATION_TILES = ("rest_time_text", "rest_time_text2", "rest_time_text3")


def _shown(t: dict[str, Any]) -> bool:
    """Drawn: no `visible` = false on it or an ancestor (shim "v"), and its own alpha (if any) above 0.
    Alpha is per tile: a layout tile with alpha 0 still draws its text children."""
    if not t.get("v"):
        return False
    a = t.get("a")
    return a is None or float(a) > 0


def quest_popup(obs: dict) -> dict[str, str]:
    if (obs.get("menu_class") or obs.get("top_menu")) != 1011:
        return {}
    return {
        tile["n"]: tile["s"].strip() for tile in obs.get("menu_tiles") or []
        if tile.get("n") in ("qadd_quest_message", "qadd_quest_name", "map_item_body")
        and tile.get("s") and _shown(tile)
    }


def last_read_quest(previous: dict | None, obs: dict, menu: dict, heard: list[str]) -> dict | None:
    """Keep one journal entry from visible text. A later notice retires stale instructions."""
    if menu.get("kind") == "map" and "Active Quest" in menu.get("text", []):
        return next((
            {"name": row["label"], "entry": row["detail"]}
            for row in menu.get("options", []) if row.get("label") and row.get("detail")
        ), None)
    if popup := quest_popup(obs):
        # A quest popup can interrupt a skill with no matching HUD notice.
        shown = {
            key: value for key, value in popup.items() if value in menu.get("text", [])
        }
        if "qadd_quest_name" in shown or "qadd_quest_message" in shown:
            if shown.get("qadd_quest_name") and shown.get("map_item_body"):
                return {"name": shown["qadd_quest_name"], "entry": shown["map_item_body"][:DETAIL_MAX]}
            return None
    return None if any(quest_notice(s) for s in heard) else previous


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


SCENE = ("A scene of the game plays and holds you. No key moves you, gets you up or opens a menu until it is "
         "over. Use wait and listen.")
LIST_INSET = 40.0  # a list's rows start at most this far above its scroll track


def _inventory_scroll(track, marker, tiles, by_i, scale, gear):
    """A sampled window may end before the next section. Preview off-pane items without clicking them."""
    start, stop = track["y"], track["y"] + track["h"]
    half = marker["h"] / 2
    x, y = marker["x"] + marker["w"] / 2, marker["y"] + half
    if not (0 < half and start + half <= y <= stop - half):
        return [], None
    contents = [
        tile["y"] for tile in tiles if tile.get("n") == f"{gear}_list_contents" and tile.get("v")
        and type(tile.get("y")) in (int, float) and math.isfinite(tile["y"])
    ]
    geometry = None
    if len(contents) == 1:
        geometry = {
            "content_y": contents[0], "page": track["h"], "thumb": (x * scale, y * scale),
            "bounds": ((start + half) * scale, (stop - half) * scale),
        }
    previews = []
    for tile in tiles:
        if not _shown(tile) or not tile.get("s"):
            continue
        name = str(tile.get("n", ""))
        if name == f"{gear}_item_name":
            row = by_i.get(tile.get("p"), {})
            if by_i.get(row.get("p"), {}).get("n") != f"{gear}_list_contents":
                continue
            center = row["y"] + row["h"] / 2
        elif name.startswith(f"{gear}_") and name.endswith("_header_text"):
            center = tile["y"]
        else:
            continue
        previews.append((center, str(tile["s"]).strip()))
    options = []
    # The thumb is fixed-size. Its height does not tell us the number of pages.
    for sign, label in ((-1, "Scroll up"), (1, "Scroll down")):
        end = min(stop - half, max(start + half, y + sign * (track["h"] / 4)))
        if abs(end - y) * scale < 1:
            continue
        opt = {
            "label": label, "_tile": marker["i"], "_px": [x * scale, y * scale],
            "_scroll_px": [x * scale, y * scale, end * scale], "_scroll_only": True,
        }
        if sign > 0:
            names = [s for pos, s in sorted(previews) if pos >= stop]
            if names:
                opt["detail"] = ("More below · " + ", ".join(names[:5]))[:DETAIL_MAX]
        options.append(opt)
    return options, geometry


def annotate_click(last: dict, menu: dict) -> None:
    """Option indices are local to a menu. Preserve the displayed choice in recent turns."""
    index = last.get("option")
    if (
        last.get("action") != "menu_select" or type(index) is not int
        or (last.get("result") or {}).get("outcome") != "clicked"
    ):
        return
    labels = [row.get("label") for row in menu.get("options", []) if row.get("i") == index]
    if len(labels) == 1 and isinstance(labels[0], str) and labels[0].strip():
        last["clicked_label"] = labels[0].strip()[:80]


def persuasion_result(before: dict, option: int, after: dict, obs: dict) -> dict:
    """Report the net round change only after the final wedge returns to Done."""
    if before.get("kind") != "persuasion" or after.get("kind") != "persuasion" or "wheel" in after:
        return {}
    wheel = before.get("wheel", {})
    wedges = [o for o in before["options"] if "reaction" in o]
    if (
        len(wedges) != 1 or wedges[0]["i"] != option or "change_since_start" not in wheel
        or not any(o["label"] == "Done" for o in after["options"])
    ):
        return {}
    shown = [t for t in obs.get("menu_tiles", []) if _shown(t)]
    scores = [_shown_number(t) for t in shown if t.get("n") == "persuasion_disposition_text"]
    names = [str(t.get("s", "")).strip() for t in shown if t.get("n") == "persuasion_NPC_name"]
    if (
        len(scores) != 1 or type(scores[0]) is not int or not 0 <= scores[0] <= 100
        or len(names) != 1 or not names[0] or names[0] not in before["text"] or names[0] not in after["text"]
    ):
        return {}
    start = wheel["disposition"] - wheel["change_since_start"]
    change = scores[0] - start
    return {
        "start": start, "end": scores[0], "net": change,
        **({"check": "No improvement. Consider Done and another approach."} if change <= 0 else {}),
    }


def _wedge_details(raw: Any, score: int, picked: list[bool]) -> dict[int, dict]:
    """Require one consistent reading for the active wheel. Never carry sizes across clicks."""
    if not isinstance(raw, dict) or type(raw.get("disposition")) is not int or raw["disposition"] != score:
        return {}
    rows = raw.get("wedges")
    if not isinstance(rows, list) or len(rows) != 4:
        return {}
    labels = {1: "loves", 2: "likes", 3: "dislikes", 4: "hates"}
    details = {}
    for row in rows:
        if not isinstance(row, dict) or any(
            type(row.get(k)) is not int for k in ("quadrant", "action", "reaction", "size_pct")
        ):
            return {}
        q = row["quadrant"]
        if (
            q not in range(1, 5) or row["action"] != q - 1 or row.get("picked") is not picked[q - 1]
            or row["reaction"] not in labels or row["size_pct"] not in (25, 50, 75, 100)
        ):
            return {}
        details[q] = {"reaction": labels[row["reaction"]], "size_pct": row["size_pct"]}
    if any(len({v[k] for v in details.values()}) != 4 for k in ("reaction", "size_pct")):
        return {}
    return details


def _wheel_openings(details: dict[int, dict], picked: list[bool]) -> list[int]:
    """Compare up to 24 remaining orders by reaction and size, without predicting points."""
    remaining = [q for q in range(1, 5) if not picked[q - 1]]
    if not details or len(remaining) < 2:
        return []
    weights = {"loves": 2, "likes": 1, "dislikes": -1, "hates": -2}
    best = {}
    for order in permutations(remaining):
        # Reactions stay in their positions. All four sizes rotate clockwise,
        # including those beneath a previously selected response.
        score = sum(
            weights[details[q]["reaction"]] * details[(q - 1 - step) % 4 + 1]["size_pct"]
            for step, q in enumerate(order)
        )
        first = order[0]
        best[first] = max(best.get(first, score), score)
    if len(set(best.values())) == 1:
        return []
    return [q for q, score in best.items() if score == max(best.values())]


BRIBE_WORTH = (
    "A bribe raises disposition by the bonus shown, to disposition_if_paid. Many people hold back an "
    "answer or service until disposition reaches a threshold, often 60, 70 or 80; a bribe that gets "
    "past it unlocks the answer. Pay when someone you need still gives the same refusal after free "
    "persuasion, free persuasion is maxed, and the gold is not needed for training or supplies. Do not "
    "pay when they already answered or nothing you need is being held back."
)


def _persuasion_wheel(out: dict, tiles: list[dict], sx: float, sy: float, raw: Any = None) -> None:
    """The four pie slices share a zero-size image. Anchor them to the centered disposition."""
    by_name = {t["n"]: t for t in tiles if t.get("n") and t.get("v")}
    center = by_name.get("persuasion_disposition_text", {})
    done = by_name.get("persuasion_exit_button", {})
    image = by_name.get("Gradient_image", {})
    score = _shown_number(center)
    labels = {row["label"] for row in out["options"]}

    def enabled(button: dict, label: str) -> bool:
        if not button.get("v") or button.get("tg") != 1 or label not in labels:
            return False
        if _shown(button):
            return True
        # Hover can hide a button's image while its enabled hit target and label remain live.
        return any(
            row.get("label") == label and row.get("_tile") == button.get("i")
            for row in out["options"]
        ) and any(
            child.get("p") == button.get("i") and _shown(child) and child.get("s") == label
            for child in tiles
        )

    capped = by_name.get("persuasion_no_play_text", {})
    maxed = _shown(capped) and capped.get("s") == "Disposition Maxed" and "Start" not in labels
    if (
        type(score) is int and 0 <= score <= 100 and "Done" in labels and ("Start" in labels or maxed)
        and enabled(done, "Done")
    ):
        offer = out["persuasion"] = {
            "disposition": score, "free_round": not maxed,
            "choices": (
                "Free persuasion is maxed. Done returns to dialogue without increasing disposition."
                if maxed else "Start opens a free four-choice round. Check reactions and sizes. "
                "Disposition can fall. Done returns to dialogue."
            ),
        }
        button = by_name.get("persuasion_bribe_button", {})
        cost = _shown_number(by_name.get("persuasion_bribe_amount", {}))
        gain = _shown_number(by_name.get("persuasion_bribe_disposition_amount", {}))
        if (
            enabled(button, "Bribe")
            and type(cost) is int and cost > 0 and type(gain) is int and 0 < gain <= 100
        ):
            offer["bribe"] = {
                "gold": cost, "disposition_bonus": gain, "disposition_if_paid": min(100, score + gain),
                "worth_it": BRIBE_WORTH,
            }
            offer["choices"] += " Bribe is available separately. Weigh the price against your reserves."
        return
    if (
        type(score) is not int or not 0 <= score <= 100 or not image.get("tg")
        or not done or done.get("tg") != 0 or not _shown(image)
        or not all(f"Dimmer_{i}" in by_name and f"Gradient_{25 * i}" in by_name for i in range(1, 5))
    ):
        return
    cx, cy = center.get("x", 0), center.get("y", 0) + center.get("h", 0) / 2
    if cx < 100 or cy < 100:
        return
    choices = [("Admire", 0, -1), ("Joke", 1, 0), ("Coerce", 0, 1), ("Boast", -1, 0)]
    picked = [_shown(by_name[f"Dimmer_{i}"]) for i in range(1, 5)]
    details = _wedge_details(raw, score, picked)
    for i, (label, dx, dy) in enumerate(choices, 1):
        if picked[i - 1]:
            continue
        out["options"].append({
            "label": label, "_tile": image["i"],
            **details.get(i, {}),
            "_px": [round((cx + dx * 76) * sx, 1), round((cy + dy * 76) * sy, 1)],
        })
    out["wheel"] = {
        "disposition": score,
        "round": "Select each remaining wedge once to enable Done. Bribe costs gold.",
    }
    # The bribe label's numbers arrive as loose text fragments ("4", "gp for", "21"); a model read
    # "4 gp" when the price was 21 gold for +4. Give the parsed terms, as on the Start/Done screen.
    cost = _shown_number(by_name.get("persuasion_bribe_amount", {}))
    gain = _shown_number(by_name.get("persuasion_bribe_disposition_amount", {}))
    if "Bribe" in labels and type(cost) is int and cost > 0 and type(gain) is int and 0 < gain <= 100:
        out["wheel"]["bribe"] = {
            "gold": cost, "disposition_bonus": gain, "disposition_if_paid": min(100, score + gain),
            "worth_it": BRIBE_WORTH,
        }
    if details:
        out["wheel"]["strategy"] = (
            "Sizes rotate clockwise after each pick. Save small wedges for bad reactions, "
            "large for good ones. Check the net change before playing another round."
        )
        if openings := _wheel_openings(details, picked):
            out["wheel"]["best_next_by_rotation"] = [choices[q - 1][0] for q in openings]
            out["wheel"]["strategy"] = (
                "Compared all remaining orders by reaction and clockwise wedge size. "
                "Best next choices are estimates. Check the net change after the round."
            )
        start = raw.get("round_start")
        if type(start) is int and 0 <= start <= 100:
            out["wheel"]["change_since_start"] = score - start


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
    if clean and top == 1023 and any(t.get("n") == "map_world_map" and t.get("v") for t in tiles):
        out["world_map"] = True
    elif clean and top == 1023:
        # AI-330: Haiku d6c1 (t71-t72) pressed map to fast travel out of a cave, saw the quest tab's
        # text, called it the journal and closed it.
        out["hint"] = ("This is the map menu, showing another tab (quests or the local map). To fast "
                       "travel, select the World map tab first, then send fast_travel.")

    def label_of(t: dict[str, Any]) -> str:
        if clean and top == 1009 and t.get("n") in _DIALOG_SERVICES:
            return _DIALOG_SERVICES[t["n"]] if _shown(t) else ""
        if clean and top == 1040 and str(t.get("n", "")).startswith("ingredient_"):
            # The hit target's own string is an invisible identifier.
            for child in kids.get(int(t["i"]), ()):
                if child.get("n") == t["n"] + "_text" and _shown(child) and child.get("s"):
                    return str(child["s"]).strip()
            return ""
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
        if clean and not gear and t.get("v") and on_screen(t)
        and (
            (str(t.get("n", "")).endswith("_list_scroll_bar") and t.get("tg"))
            or (top == 1009 and t.get("n") == "dialog_scroll_bar" and _shown(t))
            or (top == 1035 and t.get("n") == "rep_scroll_bar" and _shown(t))
        )
    }
    gear_headers = []
    inventory_scroll = []
    gear_stat_names: dict[str, str] = {}
    used_text: set[int] = set()
    spell_shop = clean and top == 1037
    if spell_shop:
        out["kind"] = "spell_shop"
        for tile in tiles:
            if tile.get("n") == "player_money_text" and type(gold := _shown_number(tile)) is int:
                out["your_gold"] = gold
                used_text.add(tile["i"])
    if clean and top == 1014:
        # The lockpick background is a hit target whose first text child is the skill value.
        # Equal values for skill and remaining picks are distinct readings.
        fields = {
            "lockpick_playerlevel": "skill_shown", "lockpick_picks_left": "picks_left",
            "lockpick_level_levelText": "difficulty",
        }
        lock = {}
        for key, name in fields.items():
            matches = [t for t in tiles if t.get("n") == key and _shown(t)]
            if len(matches) != 1:
                continue
            t = matches[0]
            if name == "difficulty":
                if text := str(t.get("s", "")).strip():
                    lock[name] = text
            elif type(value := _shown_number(t)) is int and value >= 0:
                lock[name] = value
        if lock:
            out["lock"] = lock
            used_text.update(t["i"] for t in tiles if t.get("n") == "lockpick_background")
    if clean and top == 1035 and any(
        t.get("n") == "rep_title" and _shown(t) and t.get("s") == "Repair" for t in tiles
    ):
        # The same footer tile counts gold at a smith and hammers on personal repairs.
        service = any(
            t.get("n") in {"rep_button_repair_all", "rep_item_cost"} and _shown(t) for t in tiles
        )
        if service:
            out["repair_service"] = {"personal_practice": False}
        for tile in tiles:
            if tile.get("n") == "hammer_number_text" and type(count := _shown_number(tile)) is int:
                if service:
                    out["repair_service"]["gold"] = count
                else:
                    out["repair_hammers"] = count
                used_text.add(tile["i"])
                break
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
            # Barter uses the same list, with gold balances instead of carry weight.
            if money := visible.get("cont_player_money_text"):
                footer_y = money.get("y", footer_y)
                player_gold = _shown_number(money)
                # A merchant without any gold shows none: Candice Corgine's shop was not taken for one, and
                # the visit pressed on in her drinks (nat_01_zzl).
                merchant_gold = _shown_number(visible.get("cont_npc_money_text", {}))
                if merchant_gold is None and "cont_button_haggle" in visible and not any(
                        t.get("n") == "cont_npc_money_text" and t.get("s") for t in tiles):
                    merchant_gold = 0
                if player_gold is not None and merchant_gold is not None:
                    out["barter"] = {"your_gold": player_gold, "merchant_gold": merchant_gold}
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
        # AI-347: a plain container (a body, a chest) scrolls the same list as a shop. DeepSeek 4b24
        # (t160-t165) chose a clipped Steel Helmet six times on a Vampire Knight with no Scroll down offered.
        # AI-669: and the list of spells, of which the sample holds the first nine.
        if (top == 1002 or "barter" in out or gear in ("cont", "magic")) and (
            track := visible.get(f"{gear}_scroll_bar")
        ):
            markers = [
                t for t in kids.get(track["i"], [])
                if t.get("n") == "vertical_scroll_marker" and t.get("tg") and _shown(t) and on_screen(t)
            ]
            if len(markers) == 1:
                inventory_scroll, geometry = _inventory_scroll(track, markers[0], tiles, by_i, sy, gear)
                if geometry:
                    out["_scroll_state"] = geometry
    # What the whole list holds, as (place, name), where the shim tells it. The sample has the rows in view.
    # Up to AI-881 it named no row of a chest or a merchant and called that the whole list: nobody
    # stored a thing.
    if clean and obs.get("menu_rows_all") is True and (obs.get("menu_rows") or not any(
            t.get("v") and str(t.get("n")).endswith("_item_name") for t in tiles)):
        out["_rows"] = sorted((int(li), str(name)) for li, _, name in obs.get("menu_rows") or ())

    seen_labels: set[str] = set()
    ingredient_list = clean and top == 1035 and any(
        t.get("n") == "rep_button_filter" and t.get("v") and t.get("tg") for t in tiles
    )
    for t in tiles:
        if not t.get("v") or not t.get("tg") or int(t.get("id", -1)) <= 0 or t.get("n") in NOT_OPTIONS:
            continue
        # The message background and prompt are hit targets too. Only its button tiles select an answer.
        if clean and top == 1001 and not str(t.get("n", "")).startswith("button_"):
            continue
        if clean and top == 1012 and t.get("n") not in _SLEEP_BUTTONS:
            continue
        if clean and top == 1016 and t.get("n") not in {"quantity_button_okay", "quantity_button_cancel"}:
            continue
        if clean and top == 1028 and t.get("n") not in {"train_button_train", "train_button_exit"}:
            continue
        if clean and top == 1014 and t.get("n") not in {"lockpick_auto_attempt", "lockpick_exit"}:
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
                # Legacy shims can fill the entire tile budget from the bottom
                # of an inventory before reaching the footer and tabs (AI-44).
                # Screen coordinates alone cannot distinguish a row from a tab.
                if top in (1002, 1008) and len(tiles) >= 160 and footer_y is None:
                    continue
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
        spell_offer = spell_shop and pane_name == "spell_buy_list" and int(t.get("li", -1)) >= 0
        if spell_shop and not spell_offer and t.get("n") not in ("spell_button_exit", "spell_button_haggle"):
            continue
        if spell_offer:
            fields = {c["n"]: c for c in kids.get(t["i"], []) if _shown(c) and c.get("s")}
            lab = str(fields.get("effect_text", {}).get("s", "")).strip()
            cost = _shown_number(fields.get("spell_gold_cost", {}))
            magicka = _shown_number(fields.get("spell_cost", {}))
            if not lab or type(cost) is not int or type(magicka) is not int or not pane.get("v"):
                continue
        if ingredient_list and pane_name == "rep_list_pane" and lab and on_screen(t):
            children = kids.get(int(t["i"]), [])
            # The row still receives hover input when the ingredient is greyed out.
            if any(
                c.get("n") == "rep_item_name" and _shown(c) and c.get("a") == 128 for c in children
            ):
                out.setdefault("dimmed", []).append(lab)
                used_text.update(c["i"] for c in children)
                continue
        bar = None
        if bars and pane_name.endswith("_list_pane") and int(t.get("li", -1)) >= 0:
            bar = bars.get(pane_name.removesuffix("_pane") + "_scroll_bar")
            if pane_name == "rep_list_pane":
                # This pane extends behind the footer. The track and its two
                # equal insets span the actual list of accessible rows.
                bar = bars.get("rep_scroll_bar") or bar
        if pane_name == "dialog_topics_scroll_pane" and int(t.get("li", -1)) >= 0:
            # The pane includes topics hidden behind the service buttons. Only the thumb is draggable.
            bar = bars.get("dialog_scroll_bar")
        if gear and pane_name == "cont_list_contents" and "barter" in out and int(t.get("li", -1)) >= 0:
            bar = visible.get("cont_scroll_bar")
        if gear == "magic" and pane_name == "magic_list_contents" and int(t.get("li", -1)) >= 0:
            # A spell can overlap the screen while entirely outside the spell list.
            # Its track and thumb are separate tiles. Only the thumb is draggable.
            bar = visible.get("magic_scroll_bar")
        if spell_offer:
            bar = bars.get("spell_buy_list_scroll_bar")
            if not bar:
                # Some short lists have no thumb. Require the actual list bounds.
                footer = next((k for k in tiles if k.get("n") == "spell_button_exit" and _shown(k)), None)
                if not footer or not pane["y"] <= t["y"] + t["h"] / 2 < footer["y"]:
                    continue
        if not lab or (not on_screen(t) and not bar):
            continue
        x, y, w, h = (float(t.get(k, 0.0)) for k in ("x", "y", "w", "h"))
        if (
            inventory_scroll and pane_name == "inv_list_contents"
            and not track["y"] <= y + h / 2 < track["y"] + track["h"]
        ):
            continue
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
        if gear and pane_name == f"{gear}_list_contents" and int(t.get("li", -1)) >= 0:
            opt["_place"] = int(t["li"])
        if bar:
            # The pane moves with its rows once scrolled, so its own y is the list's top only at rest.
            # nat_01_d clicked Conjuration above the skill list, nat_01_h Flour below the ingredients.
            first = float(bar["y"] if gear or top == 1009 or spell_offer
                          else max(pane.get("y", 0), bar["y"] - LIST_INSET))
            # The track is inset at both ends of the pane by the same amount.
            last = bar["y"] + bar["h"] + (bar["y"] - first)
            if not first <= y + h / 2 < last:
                marker = next(
                    (
                        c for c in kids.get(bar["i"], [])
                        if c.get("n") == "vertical_scroll_marker" and c.get("v") and c.get("tg")
                    ),
                    None,
                )
                if not marker or marker["h"] >= bar["h"]:
                    continue
                half = marker["h"] / 2
                end = bar["y"] + (bar["h"] - half if y + h / 2 >= last else half)
                # Aim for the row itself where the whole list is known. The end of the track can pass it by.
                rows = [k for k in kids.get(int(pane.get("i", -1)), ()) if int(k.get("li", -1)) >= 0]
                content = max(k["y"] + k["h"] for k in rows) - min(k["y"] for k in rows) if rows else 0
                long_list = content > bar["h"]
                if gear or top == 1009 or spell_offer or long_list:
                    # Move toward the row, then recheck the topic or offer before clicking.
                    opt["_scroll_edge_y"] = end * sy
                    offset = y + h / 2 - (first + last) / 2
                    opt["_scroll_off"] = offset * sy
                    ratio = marker["h"] / bar["h"]
                    if spell_offer and pane.get("h", 0) > bar["h"]:
                        ratio = (bar["h"] - marker["h"]) / (pane["h"] - bar["h"])
                    if long_list and not (gear or spell_offer):
                        # Topics as well: Emfrid had nine, and each try moved them by one row (AI-379).
                        ratio = (bar["h"] - marker["h"]) / (content - bar["h"])
                    desired = marker["y"] + half + offset * ratio
                    end = max(first + half, min(last - half, desired))
                opt["_scroll_px"] = [
                    (marker["x"] + marker["w"] / 2) * sx, (marker["y"] + half) * sy, end * sy
                ]
            elif not on_screen(t):
                continue
            opt["_list_row"] = (pane_name, int(t["li"]))
        if isinstance(t.get("topic_is_new"), bool):
            opt["topic_is_new"] = t["topic_is_new"]
        if spell_offer:
            opt["stats"] = {"gold": cost, "magicka": magicka}
            det = ""
        elif gear and gear_children:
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
        elif ("repair_hammers" in out or "repair_service" in out) and pane_name == "rep_list_pane":
            det = ""
            for child in kids.get(t["i"], []):
                if child.get("n") == "rep_item_name" and _shown(child) and child.get("s"):
                    opt["label"] = str(child["s"]).strip()
                if child.get("n") == "rep_item_health" and (health := _shown_number(child)) is not None:
                    opt.setdefault("stats", {})["condition"] = health
                if child.get("n") == "rep_item_cost" and (cost := _shown_number(child)) is not None:
                    opt.setdefault("stats", {})["repair_gold"] = cost
        else:
            det = detail_of(t, lab)
        if det:
            opt["detail"] = det
        out["options"].append(opt)
    if clean and top == 1008 and any(o["label"] == "All items tab" for o in out["options"]):
        # Two bodies with only their gold on the open tab: "Take All" left her 92 over her limit (AI-513).
        for opt in out["options"]:
            if opt["label"] == "Take All":
                opt["detail"] = "everything it holds, on the other tabs too"
    if clean and top == 1012:
        duration = {
            t["n"]: t for t in tiles if t.get("n") in _SLEEP_DURATION_TILES and _shown(t) and t.get("s")
        }
        count, unit, suffix = (str(duration.get(n, {}).get("s", "")).strip() for n in _SLEEP_DURATION_TILES)
        if count and unit:
            out["text"].append(f"{count} {unit}{suffix}")
            used_text.update(int(t["i"]) for t in duration.values())
    for t in tiles:
        if not _shown(t) or not t.get("s") or int(t["i"]) in used_text:
            continue
        if spell_shop and t.get("n") in ("effect_text", "spell_cost", "spell_gold_cost", "spell_menu_title"):
            continue
        if gear and not on_screen(t):
            continue
        if inventory_scroll and str(t.get("n", "")).startswith("inv_item_"):
            # Unselectable rows beyond the pane can overlap other on-screen UI.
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
        if clean:
            s = keys_named(s)
        if s and s not in out["text"]:
            out["text"].append(s)
    if clean and top == 1012:
        clock = [
            str(t["s"]).strip() for t in tiles
            if t.get("n") == "game_info_1" and _shown(t) and t.get("s")
        ]
        if len(clock) == 1 and clock[0] in out["text"]:
            out["_clock"] = clock[0]
    if clean and top == 1034:
        _persuasion_wheel(out, tiles, sx, sy, obs.get("persuasion_wheel"))
    if clean and top in (1002, 1003, 1022, 1023):
        # The bottom HUD icons stay clickable while the journal or another main
        # menu is open. The tutorial's "click the spell icon" step uses this
        # path, which keyboard shortcuts do not satisfy.
        seen_hud: set[int] = set()
        for target in obs.get("hud_targets") or []:
            if not isinstance(target, dict):
                continue
            target_id = target.get("id")
            label = _HUD_TARGET_LABELS.get(target_id)
            if not label or target_id in seen_hud:
                continue
            try:
                x, y, w, h = (float(target[k]) for k in ("x", "y", "w", "h"))
            except (KeyError, TypeError, ValueError):
                continue
            if w <= 0 or h <= 0:
                continue
            px, py = round((x + w / 2.0) * sx, 1), round((y + h / 2.0) * sy, 1)
            if not (0 <= px < width and 0 <= py < height):
                continue
            seen_hud.add(target_id)
            out["options"].append({
                "i": 0, "label": label, "_px": [px, py], "_hud_target": target_id,
            })
    # Keep physical rows in reading order, with list navigation last.
    out["options"].sort(key=lambda o: (o["_px"][1], o["_px"][0]))
    out["options"].extend(inventory_scroll)
    for i, o in enumerate(out["options"]):
        o["i"] = i
    if top == 1040:
        # Create is a button tile, not an option row. When the current pair
        # yields no effect it is greyed (tg=0) and was omitted entirely, so
        # the model saw "Create" in text and could not tell it was disabled.
        create = next((t for t in tiles if t.get("n") == "alchemy_button_create"), None)
        if create is not None:
            enabled = bool(create.get("tg")) and int(create.get("a", 255)) > 128
            out["alchemy_create"] = {
                "enabled": enabled,
                **({} if enabled else {
                    "note": "Create is unavailable for this mixture; try a different ingredient pair.",
                }),
            }
    _note_empty_repair(out)
    return out


# A quest that wants her in a bed: "I need to rent a bed for the night"
NIGHT = re.compile(r"\b(?:bed|sleep\w*|spen[dt] the night)\b", re.IGNORECASE)
PAID_REPAIR = (
    "The smith repairs your gear for gold. It never trains your Armorer skill; only your own "
    "Repair Hammer on worn gear does."
)


def _note_empty_repair(menu: dict[str, Any]) -> None:
    """AI-251 v15p and v16p reopened an empty hammer list again and again for Armorer practice."""
    if menu.get("kind") == "dialogue":
        # AI-251 v17c walked back to a smith for "Armorer practice" after reading the note below.
        for o in menu.get("options", []):
            if o.get("label") == "Repair" and "detail" not in o:
                o["detail"] = PAID_REPAIR
        return
    if [o["label"] for o in menu.get("options", [])] != ["Exit"]:
        return
    if "repair_hammers" in menu:
        menu["nothing_to_repair"] = (
            "Every item you carry is at full condition, so the hammer has nothing to repair and Armorer "
            "cannot be practiced this way now. Gear wears in combat; choose another skill or task."
        )
    elif "repair_service" in menu:
        # AI-251 v16q reopened a smith's empty list as "the Armorer training route".
        menu["nothing_to_repair"] = (
            "Every item you carry is at full condition. A smith's paid repair never trains your Armorer "
            "skill; only your own Repair Hammer on worn gear does. Choose another skill or task."
        )


def public_menu(menu: dict[str, Any] | None) -> dict[str, Any] | None:
    if menu is None:
        return None
    return {
        "kind": menu["kind"],
        "text": menu["text"],
        "options": [
            {k: o[k] for k in (
                "i", "label", "detail", "stats", "category", "equipped", "reaction", "size_pct",
                "topic_is_new",
            ) if k in o}
            for o in menu["options"]
        ],
        **{
            k: menu[k] for k in (
                "carry_weight", "showing", "world_map", "barter", "your_gold",
                "repair_hammers", "repair_service", "dimmed", "wheel", "persuasion", "lock",
                "alchemy_create", "nothing_to_repair", "hint",  # AI-336: the AI-330 map hint was dropped here
            )
            if k in menu
        },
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


def _social_stance(obs: dict, target: dict, body: dict, last: dict) -> str:
    """Explain social consequences at an interaction, without changing the player's stance."""
    if (
        target.get("type") != "NPC_" or target.get("dead") is not False
        or target.get("hostile") is not False or obs.get("fade_lock")
        or any(r.get("hostile") and not r.get("dead") for r in obs["nearby"])
    ):
        return ""
    hints = []
    if body.get("sneaking"):
        hints.append("Sneaking can pickpocket. Press sneak to stand for conversation.")
    if body.get("weapon_out"):
        if last.get("action") == "press" and last.get("key") == "ready":
            hints.append("Stance may still be changing. Try wait 1250 ms and recheck weapon_out.")
        else:
            hints.append("Drawn equipment can lower disposition. Press ready to put it away before talking "
                         "(go_to a person does it for you); attack draws it again.")
    return " ".join(hints)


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
    preferred_refs: set[str] | None = None,
    quest_things: set[str] | None = None,
) -> dict[str, Any]:
    if clean:
        # Filter before v2 ranks and caps the list, so omitted actors don't crowd out usable targets.
        obs = {**obs, "nearby": _clean_nearby(obs) if int(obs.get("mode", 0)) == 1 else []}
    base = P.model_observation(
        obs, turn=turn, world0=world0, names=names, last=None, senses=2, name_of=name_of,
        preferred_refs=preferred_refs, quest_things=quest_things,
    )
    out: dict[str, Any] = {"v": 3, **{k: base[k] for k in ("turn", "stop_reason", "t_ms", "mode")}}
    # Character creation already has a cell but can still report a placeholder swimming state.
    pregame = not P.parse_hex_id(obs.get("cell_id")) or obs.get("top_menu") == 1036
    if clean and not pregame and out["mode"] == "game" and not obs.get("fade_lock"):
        hour = obs.get("game_hour")
        if type(hour) in (float, int) and 0 <= hour < 24:
            hh, mm = divmod(int(hour * 60), 60)
            out["game_clock"] = f"{hh:02d}:{mm:02d}"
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
        if clean and target and type(obs.get("crime_warning")) is bool:
            target["crime_warning"] = obs["crime_warning"]
        if clean and target and (hint := _social_stance(obs, target, out.get("body", {}), last or {})):
            target["before_talking"] = hint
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
                    if target and target["type"] in ("CONT", "DOOR"):
                        for line in hud:
                            if line.casefold() in P.LOCK_PROMPTS:
                                target["lock_prompt"] = line
                                break
        else:
            out["compass"] = compass_of(obs)
    if not clean:
        out["quest"] = quest_of(obs, quests)
        if items:
            out["inventory"] = inventory_of(obs, items)
    if clean and out["mode"] == "game" and obs.get("fade_lock"):
        out["busy"] = (
            "Controls are still locked while a dialogue or menu transition finishes. Use wait "
            "with ms 250 to 1000 before follow or movement; follow can reject with invalid_sample "
            "until this clears. After waiting, act on the instruction you heard. If activate repeats "
            "the same line already in heard, do not reopen the conversation: follow or go_to instead."
        )
    if clean and out["mode"] == "game" and obs.get("controls_off"):
        out["busy"] = SCENE
    out["last"] = None if clean and last and "marker" in last else last
    return out


def marker_pos(obs: dict[str, Any], i: int) -> list[float] | None:
    ms = markers_raw(obs)
    return ms[i]["pos"] if 0 <= i < len(ms) else None


def dist_xy(a: list[float], b: list[float]) -> float:
    return math.dist(a[:2], b[:2])
