import struct
import zlib
from dataclasses import FrozenInstanceError

import pytest

from vibqa.play import replay_gate
from vibqa.play.quests import DialogueCursor, DialogueOwner, QuestIndex
from vibqa.play.results import ActionCause, ActionStatus, Retry
from vibqa.play.state import WorldSnapshot


def field(tag, payload):
    return struct.pack("<4sH", tag, len(payload)) + payload


def record(tag, fid, payload, flags=0):
    if flags & 0x40000:
        payload = struct.pack("<I", len(payload)) + zlib.compress(payload)
    return struct.pack("<4sIII4x", tag, len(payload), flags, fid) + payload


def file(*quests, masters=()):
    header = record(b"TES4", 0, b"".join(field(b"MAST", m.encode() + b"\0") for m in masters))
    body = b"".join(quests)
    return header + struct.pack("<4sI4s8x", b"GRUP", 20 + len(body), b"QUST") + body


def quest(fid, name, flags=0):
    return record(
        b"QUST",
        fid,
        b"".join(
            [
                field(b"EDID", b"Example\0"),
                field(b"FULL", name + b"\0"),
                field(b"INDX", b"\x0a\0"),
                field(b"QSDT", b"\0"),
                field(b"CNAM", b"One\0"),
                field(b"QSDT", b"\0"),
                field(b"CNAM", b"Two\0"),
                field(b"INDX", b"\x64\0"),
                field(b"QSDT", b"\0"),
                field(b"QSDT", b"\x01"),
            ]
        ),
        flags,
    )


def test_quest_index_multiple_logs_and_completion_without_text(tmp_path):
    path = tmp_path / "Oblivion.esm"
    path.write_bytes(file(quest(0xAB, b"Caf\xe9", 0x40000), quest(0xBC, b"Deleted", 0x20)))
    index = QuestIndex.load(path)
    q = index.get("0xab")
    assert (q.name, q.editor_id, q.form_id) == ("Café", "Example", "000000AB")
    assert [s.number for s in q.stages] == [10, 100]
    assert q.stages[0].logs == ("One", "Two") and not q.stages[0].completes
    assert index.stage("ab", 100).completes and not index.stage("ab", 100).has_log
    assert index.stage("ab", 42) is None and index.get("bc") is None
    with pytest.raises(TypeError):
        index.records["000000AB"] = q
    with pytest.raises(FrozenInstanceError):
        q.name = "mutated"
    path.write_bytes(path.read_bytes()[:-1])
    with pytest.raises(ValueError):
        QuestIndex.load(path)


def test_dlc_remaps_local_and_master_slots_and_applies_deletions(tmp_path):
    (tmp_path / "Oblivion.esm").write_bytes(file(quest(1, b"Original"), quest(2, b"Old")))
    (tmp_path / "Knights.esp").write_bytes(file(quest(0x01000001, b"First"), masters=("Oblivion.esm",)))
    (tmp_path / "DLCOrrery.esp").write_bytes(
        file(
            quest(1, b"Revised"),
            quest(2, b"Removed", 0x20),
            quest(0x01000001, b"Second"),
            masters=("Oblivion.esm",),
        )
    )
    index = QuestIndex.load_data_dir(tmp_path, ["Knights.esp", "DLCOrrery.esp"])
    assert {k: v.name for k, v in index.records.items()} == {
        "00000001": "Revised",
        "01000001": "First",
        "02000001": "Second",
    }
    (tmp_path / "DLCOrrery.esp").write_bytes(file(masters=("Missing.esm",)))
    with pytest.raises(ValueError, match="master"):
        QuestIndex.load_data_dir(tmp_path, ["DLCOrrery.esp"])


def world(stage=10, completed=False):
    return WorldSnapshot.from_obs(
        {"active_quest": "AB", "active_quests": [dict(id="AB", stage=stage, completed=completed)]}
    )


def talk(**extra):
    return dict(mode=2, top_menu=1009, **extra)


def test_topic_priority_stable_across_id_churn_and_closes():
    obs = talk(
        topics=[
            dict(label="Weather"),
            dict(label="News", new=True),
            dict(label="Rumors", asked=True),
            dict(label="Other", quest_relevant=True),
            dict(label="The gates", quest="AB", tile=3),
            dict(label=" THE  GATES ", tile=7),
        ]
    )
    owner = DialogueOwner()
    cursor = DialogueCursor()
    for label in ("The gates", "Other", "News", "Weather"):
        step = owner.plan(obs, world(), cursor)
        assert step.kind == "ask" and step.topic == label
        cursor = step.cursor
    close = owner.plan(obs, world(), cursor)
    assert close.kind == "close"
    assert owner.plan(obs, world(), close.cursor).kind == "cancel"
    assert not owner.settle(obs, world(), world(), close).goal_met
    assert owner.settle({"top_menu": 0}, world(), world(), close).goal_met
    assert owner.plan(dict(obs, greeting_only=True), world()).kind == "close"


def test_recorded_stuck_dialogue_is_bounded():
    cases, _ = replay_gate.load(replay_gate.DEFAULT)
    owner = DialogueOwner()
    cursor = DialogueCursor()
    steps = []
    for turn in (474, 475, 476):
        row = cases[f"menu/batch1_good_003/{turn}"]["inputs"]
        state = WorldSnapshot.from_obs(row["before"])
        step = owner.plan(row["before"], state, cursor)
        steps.append(step)
        cursor = step.cursor
    assert {s.tile for s in steps[:2]} == {2, 4}
    assert steps[-1].kind == "close"


def test_settle_requires_evidence_and_checks_requested_quest():
    owner = DialogueOwner()
    obs = talk(topics=[dict(label="Gates", quest="AB")])
    step = owner.plan(obs, world())
    assert not owner.settle(obs, world(), world(), step).goal_met
    result = owner.settle(obs, world(), world(20), step)
    assert result.goal_met and result.effect.quest == ("000000AB", 10, 20)
    assert owner.settle(obs, world(), world(completed=True), step).goal_met
    assert owner.settle(dict(obs, last_topic="Gates"), world(), world(), step).goal_met
    speaking = talk(menu_tiles=[dict(n="dialog_topics", vt=1)])
    assert owner.settle(speaking, world(), world(), step).goal_met
    advance = DialogueOwner(max_advances=1).plan(speaking, world())
    assert advance.kind == "advance"
    assert DialogueOwner(max_advances=1).plan(speaking, world(), advance.cursor).kind == "close"


def test_disposition_gates_only_free_bounded_persuasion():
    owner = DialogueOwner(max_persuasion=1)
    obs = talk(topics=[dict(label="Help", min_disposition=60)], disposition=40, can_persuade=True)
    step = owner.plan(obs, world())
    assert step.kind == "persuade"
    assert not owner.settle(obs, world(), world(), step).goal_met
    assert owner.plan(obs, world(), step.cursor).kind == "close"
    wheel = dict(top_menu=1034, free_round=True, disposition=40)
    play = owner.plan(wheel, world(), step.cursor)
    assert play.kind == "persuade"
    done = owner.plan(wheel, world(), play.cursor)
    assert done.kind == "return_dialogue"
    assert owner.plan(wheel, world(), done.cursor).kind == "cancel"
    better = dict(obs, disposition=65)
    assert owner.settle(better, world(), world(), play).goal_met
    assert owner.plan(better, world(), done.cursor).topic == "Help"
    assert (
        owner.plan(dict(wheel, free_round=False, bribe=True), world(), step.cursor).kind == "return_dialogue"
    )


@pytest.mark.parametrize(
    "obs",
    [
        dict(top_menu=1038),
        dict(top_menu=1001),
        dict(top_menu=1008),
        talk(modal=True),
        talk(load_confirm=True),
        talk(menu_tiles=[dict(n="message_text", s="Load game?")]),
    ],
)
def test_hijacks_preempt_progress(obs):
    owner = DialogueOwner()
    step = owner.plan(obs, world())
    assert step.kind == "cancel" and step.tile is None
    for result in (step.result, owner.settle(obs, world(), world(20))):
        assert (result.status, result.cause, result.goal_met, result.retry) == (
            ActionStatus.INTERRUPTED,
            ActionCause.MENU,
            False,
            Retry.NOW,
        )
