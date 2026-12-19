"""Speaker disposition gates and costly choices come from the master file's dialogue data (AI-258)."""

import struct

from tests.test_play_world import _full, _group, _rec, _sub
from vibqa.play import dialogue_gates


def _cond(function: int, value: float, param: int = 0, op: int = 3, flags: int = 0) -> bytes:
    return _sub(b"CTDA", struct.pack("<B3xfIII", (op << 5) | flags, value, function, param, 0))


def _script(text: str) -> bytes:
    return _sub(b"SCTX", text.encode("cp1252"))


def _master(tmp_path, clues=(), accuse=(), npcs=((51, "Orgnolf Hairy-Legs"),)):
    path = tmp_path / "Gates.esm"
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"NPC_", *(_rec(b"NPC_", ref, _full(name)) for ref, name in npcs))
        + _group(
            0, b"DIAL",
            _rec(b"DIAL", 70, _full("Gather Clues")), _group(7, 70, *clues),
            _rec(b"DIAL", 71, _full("Yes, I accuse you of the crime.")), _group(7, 71, *accuse),
        )
    )
    dialogue_gates.catalog.cache_clear()
    return dialogue_gates.catalog(path)


def _orgnolf(tmp_path):
    return _master(
        tmp_path,
        clues=[
            _rec(b"INFO", 80, _cond(72, 1, 51, op=0) + _cond(76, 60)),
            _rec(b"INFO", 81, _cond(72, 1, 51, op=0) + _cond(76, 74, op=2)),  # > 74 means 75
        ],
        accuse=[
            _rec(b"INFO", 82, _cond(72, 1, 51, op=0) + _script("moddisposition player -10")),
            _rec(b"INFO", 83, _script("moddisposition player -30\r\nSetStage MS51 70")),
        ],
    )


def test_persuasion_names_the_topic_a_higher_disposition_opens(tmp_path):
    gates = _orgnolf(tmp_path)
    assert gates.opens == {"orgnolf hairy-legs": {"Gather Clues": 60}}
    seen: dict[str, int] = {}
    menu = dict(kind="persuasion", text=["Orgnolf Hairy-Legs", "59"], persuasion=dict(
        disposition=59, bribe=dict(gold=21, disposition_if_paid=65),
    ))
    dialogue_gates.annotate(menu, gates, seen)
    opens = menu["persuasion"]["opens_at_higher_disposition"]["topics"]
    assert opens == [{"topic": "Gather Clues", "needs_disposition": 60, "bribe_reaches_it": True}]
    assert seen == {"orgnolf hairy-legs": 59}
    assert "choose Gather Clues itself" in menu["persuasion"]["bribe"]["likely_worth_it"]
    short = dict(menu, persuasion=dict(disposition=50, bribe=dict(gold=21, disposition_if_paid=56)))
    dialogue_gates.annotate(short, gates, seen)
    assert "reaches only 56" in short["persuasion"]["bribe"]["likely_worth_it"]
    for changed in (dict(disposition=60), dict(disposition="59")):
        late = dict(menu, persuasion=dict(menu["persuasion"], **changed))
        late["persuasion"].pop("opens_at_higher_disposition")
        dialogue_gates.annotate(late, gates)
        assert "opens_at_higher_disposition" not in late["persuasion"]


def test_the_real_persuasion_screen_starts_with_wheel_labels_not_the_name(tmp_path):
    # v17e: ['Bribe', 'Orok gro-Ghoth', ...] made "Bribe" the speaker and hid the gate advice.
    gates = _orgnolf(tmp_path)
    seen: dict[str, int] = {}
    text = ["Bribe", "Orgnolf Hairy-Legs", "bonus.", "4", "gp for", "17", ":", "Disposition Maxed", "59"]
    menu = dict(kind="persuasion", text=text, persuasion=dict(
        disposition=59, free_round=False, bribe=dict(gold=17, disposition_if_paid=63),
    ))
    dialogue_gates.annotate(menu, gates, seen)
    assert menu["persuasion"]["opens_at_higher_disposition"]["topics"][0]["topic"] == "Gather Clues"
    assert seen == {"orgnolf hairy-legs": 59}
    # A speaker the data has no gates for is still read past the wheel labels.
    assert dialogue_gates._speaker(dict(text=["Bribe", "Chanel", "59"]), gates) == "Chanel"


def test_dialogue_marks_the_gated_topic_and_the_costly_accusation(tmp_path):
    gates = _orgnolf(tmp_path)
    seen = {"orgnolf hairy-legs": 65}
    options = [dict(i=0, label="Gather Clues"), dict(i=1, label="Investigation"),
               dict(i=2, label="Yes, I accuse you of the crime.")]
    menu = dict(kind="dialogue", text=["Orgnolf Hairy-Legs"], options=options)
    dialogue_gates.annotate(menu, gates, seen)
    gate = options[0]["disposition_gate"]
    assert gate["needs_disposition"] == 60 and gate["last_seen_disposition"] == 65 and gate["met"] is True
    assert "Ask Gather Clues now" in gate["hint"]
    # v15v: no persuasion screen remembered after a restart; another topic's history gives the score.
    fresh = [dict(label="Gather Clues", already_heard=True),
             dict(label="Investigation", disposition_since_reply=[56, 62])]
    dialogue_gates.annotate(dict(kind="dialogue", text=["Orgnolf Hairy-Legs"], options=fresh), gates, {})
    assert fresh[0]["disposition_gate"]["last_seen_disposition"] == 62 and fresh[0]["disposition_gate"]["met"]
    assert "disposition_gate" not in options[1] and "lowers_disposition" not in options[1]
    cost = options[2]["lowers_disposition"]
    assert cost["up_to"] == 30 and "quest to another stage" in cost["note"]
    # Another speaker: no speaker gate, but the generic response cost still applies.
    other = dict(kind="dialogue", text=["Chanel"], options=[dict(label="Gather Clues"),
                                                            dict(label="Yes, I accuse you of the crime.")])
    dialogue_gates.annotate(other, gates, seen)
    assert "disposition_gate" not in other["options"][0]
    assert other["options"][1]["lowers_disposition"]["up_to"] == 30


def test_or_conditions_other_functions_and_shared_names_are_not_gates(tmp_path):
    info = _cond(72, 1, 51, op=0) + _cond(76, 60)
    assert not _master(tmp_path, [_rec(b"INFO", 80, _cond(72, 1, 51, op=0, flags=1) + _cond(76, 60))]).opens
    assert not _master(tmp_path, [_rec(b"INFO", 80, _cond(72, 1, 51, op=0) + _cond(76, 60, op=4))]).opens
    assert not _master(tmp_path, [_rec(b"INFO", 80, _cond(76, 60))]).opens
    assert not _master(tmp_path, [_rec(b"INFO", 80, info)], npcs=((51, "Guard"), (52, "Guard"))).opens
    assert not _master(tmp_path, accuse=[_rec(b"INFO", 82, _script("moddisposition player 10"))]).costs
