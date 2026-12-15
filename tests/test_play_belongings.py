from types import SimpleNamespace

import pytest

from vibqa.play import belongings, protocol, v3


def _player():
    heal = dict(
        name="Small heal", kind="spell", effects=[dict(effect="Restore Health", range="self", magnitude=8)]
    )
    return SimpleNamespace(
        cur=dict(
            hp=56,
            mp=40,
            possessions=dict(
                items=[dict(id=f"{i:08X}", count=i, equipped=i == 4, ft=20) for i in range(10)],
                spells=[dict(id="136", selected=True)],
                items_complete=False,
                spells_complete=True,
                carry_weight=87,
            ),
        ),
        magic=SimpleNamespace(describe=lambda fid: heal if fid == "00000136" else {}),
        name_of=lambda ref, fid: "Iron " + fid,
    )


def test_live_lookup_is_bounded_searchable_and_distinguishes_unknown():
    s = _player()
    first = belongings.query(s, dict(topic="inventory", query="armor"))
    assert not first["complete"] and first["matches"] == 9 and first["more"] and len(first["rows"]) == 6
    assert len(belongings.query(s, dict(topic="inventory", page=2))["rows"]) == 3
    selected = belongings.query(s, dict(topic="equipment"))
    assert [r["id"] for r in selected["rows"]] == ["00000004", "00000136"]
    heal = belongings.query(s, dict(topic="spells", query="Restore Health"))
    assert heal["complete"] and heal["rows"][0]["effects"][0]["magnitude"] == 8
    assert belongings.query(s, dict(topic="body"))["carry_weight"] == 87
    s.cur = {}
    assert belongings.query(s, dict(topic="inventory"))["outcome"] == "unavailable"


def test_consult_validation_is_scoped_and_pages_are_bounded():
    def validate(**fields):
        return v3.validate_reply_v3({"action": {"type": "consult", **fields}, "why": "read"}, clean=True)

    assert validate(topic="guide", page=2)["action"]["page"] == 2
    assert validate(topic="spells", query="fire", page=2)["action"]["query"] == "fire"
    for invalid in [
        dict(topic="quest"),
        dict(topic="guide", page=0),
        dict(topic="guide", page=True),
        dict(topic="guide", query="  "),
        dict(topic="guide", page=3, query="crypt"),
    ]:
        with pytest.raises(protocol.ActionError):
            validate(**invalid)
    with pytest.raises(protocol.ActionError):
        v3.validate_reply_v3({"action": {"type": "consult", "topic": "guide"}, "why": "read"})


def test_active_effects_have_their_own_lifetime_and_provenance():
    s = _player()
    s.magic.effect_name = lambda code: "Chameleon"
    q = dict(topic="effects", query="chameleon")
    assert belongings.query(s, q)["outcome"] == "unavailable"
    rows = [
        dict(code="CHML", active=True, state="timed", remaining_s=25.45),
        dict(code="CHML", active=False, state="retired", remaining_s=None),
    ]
    s.cur["possessions"].update(effects_valid=True, effects_complete=True, effects=rows)
    result = belongings.query(s, q)
    assert result["matches"] == 1 and result["rows"][0]["remaining_s"] == 25.45 and result["complete"]
    assert belongings.query(s, dict(topic="effects", query="unknown"))["matches"] == 0


def test_unarmed_reminder_requires_positive_counts_and_complete_unequipped_state():
    def carried(rows, complete=True):
        return belongings.unarmed_choices(
            {"items": rows, "items_complete": complete}, lambda _, fid: "Test " + fid
        )

    item = dict(ft=33, count=1, id="00001234", equipped=False)
    assert carried([item]) == ["Test 00001234"]
    assert not carried([item], complete=False)
    assert not carried([{**item, "count": 0}, {**item, "ft": 22}])
    for worn in (None, True):
        assert not carried([item] * 3 + [{**item, "equipped": worn}])


def test_unarmed_loot_only_highlights_available_container_items_until_transferred():
    menu = {
        "kind": "container", "showing": "container",
        "options": [
            {"i": 0, "category": "Weapons", "stats": {"condition": 100}},
            {"i": 1, "category": "Misc"},
            {"i": 2, "category": "Weapons", "stats": {"condition": 0}},
        ],
    }

    def sample(items, showing="container", complete=True):
        view = {"mode": "menu", "menu": {**menu, "showing": showing}}
        source = {"items": items, "items_complete": complete}
        belongings.annotate_unarmed(view, source, lambda _, fid: fid)
        return {key: value for key, value in view.items() if key.startswith("unarmed")}

    assert sample([]) == {"unarmed_loot_options": [0]}
    assert not sample([], complete=False)
    assert not sample([], showing="inventory")
    assert not sample([], showing=None)
    transfer = dict(ft=33, count=1, id="00001234", equipped=False)
    assert sample([transfer]) == {"unarmed_carrying": ["00001234"]}
    assert not sample([{**transfer, "equipped": True}])
