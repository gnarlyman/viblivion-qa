"""A barter probe proves exactly one item exchanged for gold, or unchanged omission."""

from copy import deepcopy

import pytest

from tests.test_probe_effects import BASE, _log
from vibqa import probe_effects as effects
from vibqa import probes
from vibqa.compare.state_diff import StateSample


def _spec(control=False, sheath=False, sale=True, clicks=5):
    inputs = list(effects._SHEATH_ACTIVATE if sheath else BASE["inputs"])
    for at in range(180, 180 + clicks * 120, 120):
        inputs.extend([f"{at - 5} mouse_move 1 -2", f"{at} mouse_button 0 down",
                       f"{at + 3} mouse_button 0 up"])
    return probes.make_spec({**BASE, "kind": "barter", "inputs": inputs,
                             "changes": {"0000000F": 12 if sale else -12,
                                         "0000004F": -1 if sale else 1}}, control=control)


@pytest.mark.parametrize("shim", [False, True])
@pytest.mark.parametrize("control", [False, True])
@pytest.mark.parametrize("sheath", [False, True])
@pytest.mark.parametrize("sale", [False, True])
def test_barter_saved_exchange_and_failing_controls(tmp_path, monkeypatch, shim, control, sheath, sale):
    spec = _spec(control, sheath, sale)
    assert probes.script(spec)
    seed = tmp_path / "seed.ess"
    seed.write_bytes(b"before")
    after = tmp_path / "probe_after.ess"
    after.write_bytes(b"after")
    log = tmp_path / "input.log"
    log.write_text(_log(spec, shim))
    old = {"0000000F": 100, "0000004F": 2}
    new = {k: n + (0 if control else spec["changes"][k]) for k, n in old.items()}
    monkeypatch.setattr(effects, "inventory_counts", lambda p: dict(old if p == seed else new))
    menu_start = 900 if sheath else 810
    stream = [StateSample(n, n - 742, 2 if not control and menu_start <= n < 1500 else 1,
                          BASE["source"], 1, (10, 20, 30), (0, 0)) for n in range(780, 2000)]

    def check():
        return probes.evaluate(spec, stream, shim=shim, input_log=log, trigger_frame=63,
                               seed=seed, output=tmp_path)

    evidence = check()
    assert evidence["passed"], evidence
    assert effects.barter_measured(evidence)
    new["0000005F"] = 1
    assert not check()["passed"]
    del new["0000005F"]
    new["0000000F"] += 1
    assert not check()["passed"]
    new["0000000F"] -= 1
    assert check()["passed"]
    assert not effects.barter_measured({**evidence, "menu_clicks": 1})
    assert not effects.barter_measured({**evidence, "menu_clicks": False})
    assert not effects.barter_measured({**evidence, "inventory_after": {}})
    malformed = deepcopy(evidence)
    malformed["inventory_after"]["0000004F"] = True
    assert not effects.barter_measured(malformed)
    assert not effects.barter_measured({**evidence, "snapshot_sha256": spec["save_sha256"]})
    log.write_text(_log(spec, shim) + _log(spec, shim))
    assert not check()["passed"]
    log.write_text(_log({**spec, "control": not control}, shim))
    assert not check()["passed"]
    log.write_text(_log(spec, shim))
    stream.pop(100)
    assert not check()["passed"]
    after.write_bytes(b"before")
    assert not check()["passed"]


@pytest.mark.parametrize("changes", [
    {"0000000F": True, "0000004F": -1}, {"0000000F": 0, "0000004F": -1},
    {"0000000F": 12, "0000004F": 1}, {"0000000F": 12, "0000004F": -2},
    {"0000000F": 12, "FF000001": -1}, {"0000000F": 12, "01000001": -1},
    {"0000000F": 12, "00000000": -1}, {"0000004F": -1},
])
def test_invalid_barter_contracts_rejected(changes):
    with pytest.raises(ValueError):
        probes.script({**_spec(), "changes": changes})


def test_shim_anchors_at_first_input_even_when_activation_is_later():
    def translate(line):
        return f"{int(line.split()[0]) - 742} key_down 57\n"

    spec = _spec(sheath=True)
    ready, activate = "63 key_down 0x21\n", "153 key_down 0x39\n"
    assert probes.mapped_trigger(spec, ready + activate, translate) == 63
    assert probes.mapped_trigger(spec, activate, translate) is None
    assert probes.mapped_trigger(spec, ready, translate) is None
    assert probes.mapped_trigger(_spec(), activate, translate) == 153
    assert probes.mapped_trigger(_spec(control=True, sheath=True), "", translate) == 63
    with pytest.raises(ValueError, match="Control"):
        probes.mapped_trigger(_spec(control=True), activate, translate)


def test_bounded_clicks_inputs_and_optional_sheath_shots():
    for n in (5, 10):
        assert probes.script(_spec(clicks=n))
    for n in (4, 11):
        with pytest.raises(ValueError):
            probes.script(_spec(clicks=n))
    spec = _spec(sheath=True)
    shots, _ = effects.schedule(spec)
    assert spec["action_frame"] + 135 in shots and spec["action_frame"] + 45 not in shots
    for change in ("key", "late", "extra_field"):
        altered = deepcopy(spec)
        if change == "key":
            altered["inputs"].append("2300 key_down 0x29")
        elif change == "late":
            altered["inputs"][-1] = "2301 mouse_button 0 up"
        else:
            altered["cost"] = 12
        with pytest.raises(ValueError):
            probes.script(altered)
    too_many = deepcopy(spec)
    too_many["inputs"][4:4] = ["100 mouse_move 0 0"] * 165
    with pytest.raises(ValueError):
        probes.script(too_many)
