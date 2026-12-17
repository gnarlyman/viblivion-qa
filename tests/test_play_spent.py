"""A spent scroll is past inventory evidence, never evidence of a successful effect."""

from copy import deepcopy
from types import SimpleNamespace

import pytest

from vibqa.play import belongings, progress


def _record():
    before = dict(seq=7, mode=1, cell_id="0x123", world_frame=100,
                  valid=dict(player=True, cell=True),
                  possessions=dict(items_complete=True, items=[dict(id="00000002", count=1, ft=21)]))
    after = deepcopy(before)
    after.update(seq=8, world_frame=131, delivered=dict(key_down=1))
    after["possessions"]["items"] = []
    return dict(action=dict(type="press", key="cast"), seq=7, before=before, after=after,
                compiled="turn 7\nframes 30\nstop_on_target 0\n0 key_down 0x2E\n3 key_up 0x2E\nend\n")


def _session(record):
    memory = progress.Progress()
    memory.remember_visit(record, source_session="branch_a")
    catalog = SimpleNamespace(describe=lambda fid: dict(
        kind="scroll", name="Gentle Words", effects=[dict(effect="Charm", range="target")]
    ) if fid == "00000002" else {})
    return SimpleNamespace(cur=record["after"], progress=memory, magic=catalog,
                           training=None, name_of=lambda *_: "Gentle Words")


@pytest.mark.parametrize("term", ["charm", "Gentle Words", "scrolls", "00000002"])
def test_later_inventory_query_recalls_verified_spent_scroll(term):
    reply = belongings.query(_session(_record()), dict(topic="inventory", query=term))
    row, = reply["spent_consumables"]
    assert row["id"] == "00000002" and row["delta"] == -1
    assert row["source_session"] == "branch_a"
    assert "unconfirmed" in row["check"]
    assert reply["rows"] == []


@pytest.mark.parametrize("change", [
    "no_input", "wrong_action", "incomplete", "no_debit", "bad_count", "seq", "frame", "valid", "delivered",
])
def test_unverified_or_unrelated_input_creates_no_spent_memory(change):
    rec = _record()
    if change == "no_input":
        rec["compiled"] = ""
    elif change == "wrong_action":
        rec["action"]["key"] = "activate"
    elif change == "incomplete":
        rec["before"]["possessions"]["items_complete"] = False
    elif change == "no_debit":
        rec["after"]["possessions"] = deepcopy(rec["before"]["possessions"])
    elif change == "bad_count":
        rec["before"]["possessions"]["items"][0]["count"] = True
    elif change == "seq":
        rec["after"]["seq"] = 99
    elif change == "frame":
        rec["after"]["world_frame"] = 100
    elif change == "valid":
        rec["after"]["valid"]["player"] = False
    else:
        rec["after"]["delivered"]["key_down"] = 0
    rec["result"] = {"inventory_change": {"items": [dict(id="00000002", delta=-1)]}}
    assert "spent_consumables" not in belongings.query(_session(rec), dict(topic="inventory", query="charm"))


def test_current_supply_or_incomplete_sample_cannot_claim_absence():
    session = _session(_record())
    session.cur = deepcopy(session.cur)
    session.cur["possessions"]["items_complete"] = False
    assert "spent_consumables" not in belongings.query(session, dict(topic="inventory", query="scrolls"))
    session.cur["possessions"] = dict(items_complete=True, items=[dict(id="00000002", count=1, ft=21)])
    assert "spent_consumables" not in belongings.query(session, dict(topic="inventory", query="scrolls"))
    session.cur["possessions"]["items"] = []
    session.progress = progress.Progress()
    assert "spent_consumables" not in belongings.query(session, dict(topic="inventory", query="scrolls"))


def test_debit_memory_is_bounded_and_requires_exact_scroll_catalog_entry():
    memory = progress.Progress()
    for fid in range(1, 30):
        rec = _record()
        rec["before"]["possessions"]["items"][0]["id"] = f"{fid:08X}"
        memory.remember_visit(rec)
    assert len(memory.consumable_debits) == 24
    assert "00000001" not in memory.consumable_debits
    session = _session(_record())
    session.magic = SimpleNamespace(describe=lambda _: dict(kind="book", name="Gentle Words"))
    assert "spent_consumables" not in belongings.query(session, dict(topic="inventory", query="Gentle Words"))
    session.magic = SimpleNamespace(describe=lambda _: {})
    assert "spent_consumables" not in belongings.query(session, dict(topic="inventory", query="scrolls"))
