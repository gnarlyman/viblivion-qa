import hashlib
from types import SimpleNamespace

import pytest

from vibqa import probe_effects, probes
from vibqa.compare.orchestrator import _probe_gate


def _spec(control=False):
    return probes.make_spec({
        "source": "00000010", "destination": "00000020", "target": "00000011",
        "save_sha256": hashlib.sha256(b"seed").hexdigest(), "position": [0, 0, 0],
        "kind": "keyed_door", "key_id": "00000041",
        "inputs": ["0 key_down 0x39", "3 key_up 0x39", "120 mouse_move 0 18",
                   "123 mouse_button 0 down", "126 mouse_button 0 up"],
    }, control=control)


def test_door_notice_uses_a_bounded_acknowledgement_and_omits_every_input_for_control():
    spec = _spec()
    assert probes.schedule(spec) == probes.schedule(_spec(True))
    assert not probe_effects.timeline(_spec(True))
    assert len(probe_effects.timeline(spec)) == 5
    probes.script(spec)
    for change in (dict(destination=spec["source"]), dict(key_id="00000000"),
                   dict(inputs=spec["inputs"][:-1]), dict(inputs=spec["inputs"] + ["190 mouse_move 0 1"])):
        with pytest.raises(ValueError):
            probes.script({**spec, **change})


@pytest.mark.parametrize("control", [True, False])
def test_keyed_door_requires_menu_before_click_and_sustained_gameplay(tmp_path, monkeypatch, control):
    spec = _spec(control)
    seed = tmp_path / "save.ess"
    seed.write_bytes(b"seed")
    monkeypatch.setattr(probe_effects, "inventory_count", lambda path, key: int(key == "00000041"))
    stream = [
        (n, SimpleNamespace(mode=2 if not control and 64 <= n <= 190 else 1,
                            cell_id=spec["destination"] if not control and n >= 200 else spec["source"]))
        for n in range(60, 414)
    ]

    def evaluate():
        return probe_effects.verify(spec, stream, 60, seed=seed, output=tmp_path, shim=True)

    got = evaluate()
    assert got["passed"]
    row = dict(spec=spec, activate_delivered=not control, **got)
    assert _probe_gate(row, row)[0]["passed"]
    for bad in ({"key_count": 0}, {"observed": None}, {"consecutive": 1},
                {"confirmation_seen": control}, {"activate_delivered": control}):
        assert not _probe_gate(row, {**row, **bad})[0]["passed"]
    stream[76][1].mode = 2 if control else 1
    assert not evaluate()["passed"]
    stream[76][1].mode = 1 if control else 2
    stream[0][1].cell_id = "12345678"
    assert not evaluate()["passed"]
    stream[0][1].cell_id = spec["source"]
    if not control:
        del stream[144:]
        assert not evaluate()["passed"]
    seed.write_bytes(b"other")
    assert not evaluate()["passed"]
