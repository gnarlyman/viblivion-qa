import pytest

from tests.test_probe_effects import _spec
from vibqa import probe_effects, probes
from vibqa.compare.orchestrator import _probe_gate


@pytest.mark.parametrize("control", [False, True])
def test_level_probe_requires_three_choices_and_saved_changes(control):
    spec = _spec("level_up", control)
    assert "0x3F" in probes.script(spec)
    assert ("mouse_button" in "\n".join(probe_effects.timeline(spec))) is not control
    for field in ({"gains": {"Speed": 5}}, {"inputs": spec["inputs"][:-2]}, {"from_level": True}):
        with pytest.raises(ValueError):
            probes.script({**spec, **field})
    before = dict(level=2, attributes=spec["attributes"], ready_to_level_up=True, skill_advance_count=10)
    attrs = {k: v + spec["gains"].get(k, 0) for k, v in spec["attributes"].items()}
    after = before if control else dict(
        level=3, attributes=attrs, ready_to_level_up=False, skill_advance_count=0,
    )
    check = dict(spec=spec, passed=True, reason="verified", activate_delivered=not control,
                 snapshot_sha256="f" * 64, progression_before=before, progression_after=after)
    assert not _probe_gate(check, check)[1]
    for bad in ({"level": 4}, {"attributes": {**after["attributes"], "Luck": 41}},
                {"skill_advance_count": None}, {"ready_to_level_up": not control}):
        wrong = {**check, "progression_after": {**after, **bad}}
        assert _probe_gate(wrong, wrong)[1]
    assert _probe_gate(check, {**check, "activate_delivered": control})[1]
