from copy import deepcopy
from types import SimpleNamespace

import pytest

from vibqa.play import discovery

_SOURCE, _DESTINATION, _DOOR, _KEY = "0002898F", "00028993", "0002ACBB", "000242B2"
_MESSAGE = {"kind": "message", "text": ["Door opened with Chorrol Castle Private Area."],
            "options": [{"i": 0, "label": "Ok"}]}
_INPUTS = ["0 key_down 0x39", "3 key_up 0x39", "120 mouse_move 0 18",
           "123 mouse_button 0 down", "126 mouse_button 0 up"]


@pytest.fixture
def trace(monkeypatch):
    # Reduced L5_terra_45 with its initial pure survey, preaim confirm, and fade-settled arrival.
    menu = deepcopy(_MESSAGE)
    menu["options"][0].update(_px=[320.0, 257.8], _tile=1)
    monkeypatch.setattr(discovery.v3, "menu_of", lambda *_args, **_kwargs: deepcopy(menu))

    def build(*, fresh=False):
        rows = []
        initial = dict(
            seq=0, frame=143, cell_id=_SOURCE, mode=1, top_menu=0, fade_lock=0, cflags=1,
            pos=[-2666.4, -433.6, 92.1], rot=[0.0, 4.15], target=dict(ref=_DOOR, form_type=24),
            valid=dict.fromkeys(("player", "cell", "im", "target"), True),
            possessions=dict(items_complete=True, items=[dict(id=_KEY, ft=39, count=1)]),
        )

        def physical(actor, phase, action, *, inputs="", delivered=None, reason="completed", **state):
            before = deepcopy(rows[-1]["after"] if rows else initial)
            seq = before["seq"]
            counters = {**discovery._NO_INPUT, **(delivered or {})}
            after = dict(
                before, seq=seq + 1, frame=before["frame"] + 16, frames_run=15, delivered=counters, **state,
            )
            row = dict(
                turn=len(rows), seq=seq, actor=actor, phase=phase, action=action, before=before, after=after,
                compiled=f"turn {seq}\nframes 30\nstop_on_target 0\n{inputs}end\n",
                result=dict(delivered=counters, stop_reason=reason, frames_run=15),
            )
            rows.append(row)
            return row

        def logical(action, before, after, *, skills=(), reason="searched", shown=None):
            rows.append(dict(
                turn=len(rows), actor="model", phase="play", seq=None, model_turn=0, compiled=None,
                action=action, before=deepcopy(before), after=deepcopy(after), model_obs=shown or {},
                result=dict(stop_reason=reason, skill_turns=list(skills)),
            ))

        def checkpoint():
            return physical(
                "harness", "checkpoint", dict(type="press", key="quicksave"),
                inputs="0 key_down 0x3F\n3 key_up 0x3F\n", delivered={"key_down": 1, "key_up": 1},
            )

        if fresh:
            checkpoint()
            ready = physical("harness", "checkpoint", dict(type="wait", ms=500))["after"]
        else:
            ready = initial
        logical(dict(type="survey", query="living"), ready, ready)
        confirm = physical("skill", "go_to", dict(type="skill_step", kind="confirm"))
        t = confirm["turn"]
        logical(
            dict(type="go_to", ref=_DOOR), confirm["before"], confirm["after"],
            skills=(t, t), reason="arrived",
        )
        activate = physical(
            "model", "play", dict(type="activate"), inputs="0 key_down 0x39\n3 key_up 0x39\n",
            delivered={"key_down": 1, "forced_release": 1}, reason="menu_opened",
            mode=2, top_menu=1001, target=None,
        )
        activate.update(model_turn=2, model_obs=dict(
            target=dict(ref=_DOOR, type="DOOR", name="Private Quarters"),
            mapped_lock_key=dict(id=_KEY, name="Chorrol Castle Private Area", carried=True),
        ))
        click = physical(
            "skill", "menu_select", dict(type="skill_step", kind="click"),
            inputs="0 mouse_move 0 18\n3 mouse_button 0 down\n6 mouse_button 0 up\n",
            delivered={"mouse_dy": 18, "btn_down": 1, "btn_up": 1}, reason="menu_closed",
            mode=1, top_menu=0, fade_lock=1,
        )
        t = click["turn"]
        logical(dict(type="menu_select", option=0), click["before"], click["after"],
                skills=(t, t), reason="clicked", shown={"menu": deepcopy(_MESSAGE)})
        physical("harness", "settle", dict(type="wait", ms=100), reason="cell_changed",
                 cell_id=_DESTINATION, pos=[3.0, 4.0, 5.0])
        physical("harness", "settle", dict(type="wait", ms=100), fade_lock=0)
        checkpoint()
        physical("harness", "checkpoint", dict(type="wait", ms=500))
        return rows

    return build, menu


def test_keyed_trace_both_resumed_head_and_fresh_checkpoint(tmp_path, trace):
    build, _ = trace
    rows = build()
    case, landing = discovery._keyed_door(rows, 0, rows[0]["before"])
    assert case == {
        "kind": "keyed_door", "source": _SOURCE, "destination": _DESTINATION, "target": _DOOR,
        "key_id": _KEY, "position": rows[0]["before"]["pos"], "label": "Private Quarters",
        "turn": 3, "seq": 1, "model_turn": 2, "inputs": _INPUTS,
    }
    assert landing == 7
    found, seed_turn, _ = discovery._find(build(fresh=True), 0, tmp_path, "keyed_door")
    assert seed_turn == 1 and found["turn"] == 5
    assert found["inputs"] == _INPUTS and found["destination"] == _DESTINATION


@pytest.mark.parametrize("failure", [
    "changed_aim", "missing_key", "wrong_key_type", "partial_bag", "wrong_message", "extra_choice",
    "wrong_option", "other_input", "settle_input", "no_transition", "no_fade_clear", "unexpected_prefix",
])
def test_impure_or_unconfirmed_traces_not_qualified(trace, failure):
    build, menu = trace
    rows = build()
    if failure == "changed_aim":
        rows[3]["before"]["target"] = dict(ref="0002ACDF", form_type=24)
    elif failure == "missing_key":
        rows[3]["model_obs"]["mapped_lock_key"]["id"] = "000242B6"
    elif failure == "wrong_key_type":
        rows[3]["before"]["possessions"]["items"][0]["ft"] = 20
    elif failure == "partial_bag":
        rows[3]["before"]["possessions"]["items_complete"] = False
    elif failure == "wrong_message":
        menu["text"] = ["Door opened with Arriana Valga's Key."]
    elif failure == "extra_choice":
        menu["options"].append(dict(i=1, label="Cancel"))
    elif failure == "wrong_option":
        rows[5]["action"]["option"] = 1
    elif failure == "other_input":
        rows[4]["compiled"] = rows[4]["compiled"].replace("0 mouse_move", "0 key_down 0x11\n0 mouse_move")
    elif failure == "settle_input":
        rows[6]["compiled"] = rows[6]["compiled"].replace("end", "0 key_down 0x11\nend")
    elif failure == "no_transition":
        for i in (6, 7):
            rows[i]["after"]["cell_id"] = _SOURCE
        rows[7]["before"]["cell_id"] = _SOURCE
    elif failure == "no_fade_clear":
        rows[7]["after"]["fade_lock"] = 1
    else:
        rows[0]["action"] = dict(type="press", key="journal")
    assert discovery._keyed_door(rows, 0, rows[0]["before"]) is None


@pytest.mark.parametrize("failure", [None, "audit", "digest", "pose", "key", "receipt", "wrong_saved_cell"])
def test_resumed_discovery_requires_full_audit_and_authenticated_saves(tmp_path, monkeypatch, trace, failure):
    build, _ = trace
    rows = build()
    initial = rows[0]["before"]
    digest, sid, nid = "a" * 64, "child", "donor_t00480"
    parent = dict(node_id=nid, save_sha256=digest, cell_id=_SOURCE, pos=initial["pos"].copy(),
                  rot=initial["rot"].copy(), save=str(tmp_path / "seed.ess"))
    manifest = dict(session_id=sid, from_node=nid, seed_save_sha256=digest, goal="field_training",
                    build=dict(id=135, git_sha="b" * 40, label="build"))
    post = dict(node_id="child_t00008", turn=8, save_sha256="c" * 64, parent=nid, session_id=sid,
                goal=manifest["goal"], build=manifest["build"])
    receipts = [] if failure == "receipt" else [post]
    if failure == "digest":
        parent["save_sha256"] = "d" * 64
    if failure == "pose":
        parent["rot"][0] += 0.01
    audited = []

    def audit(*_args):
        audited.append(True)
        if failure == "audit":
            raise ValueError("independent verdict failed")

    def load(_root, node, *, verify):
        assert verify is True and node == nid and audited
        return parent

    monkeypatch.setattr(discovery.checkpoints, "_read_json", lambda _: manifest)
    monkeypatch.setattr(discovery.checkpoints, "load", load)
    monkeypatch.setattr(discovery.continuation_audit, "load_attempt",
                        lambda *_: ({}, {"nodes": receipts}, rows, "fresh_origin"))
    monkeypatch.setattr(discovery.continuation_audit, "verify_verdict", audit)
    monkeypatch.setattr(discovery, "inventory_count", lambda *_: 0 if failure == "key" else 1)
    monkeypatch.setattr(discovery, "_verify_save", lambda *_: tmp_path / "destination.ess")
    monkeypatch.setattr(discovery, "parse_ess", lambda _: SimpleNamespace(
        parse_complete=True, pc_pos=rows[9]["after"]["pos"], worldspaces=set(),
        pc_cell_id=int(_SOURCE if failure == "wrong_saved_cell" else _DESTINATION, 16),
    ))
    report = discovery.discover(tmp_path, [sid], 135, "keyed_door")
    assert audited
    if failure:
        assert report["rejected"] and not report["candidates"]
    else:
        candidate, = report["candidates"]
        assert candidate["session_id"] == sid and candidate["node_id"] == nid
        assert candidate["save_sha256"] == digest and candidate["inputs"] == _INPUTS
        assert not report["rejected"]
