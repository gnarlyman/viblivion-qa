from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from vibqa.play.nav.memory import DoorMemory, door_memory
from vibqa.play.ui.memory import UiMemory, ledger, ui_memory


@pytest.mark.parametrize("make", [SimpleNamespace, MagicMock, lambda: type("Session", (), {})()])
def test_each_session_has_one_memory_of_its_own(make):
    s, other = make(), make()
    memory, doors = ui_memory(s), door_memory(s)
    memory.sold_out["Calindil", "Yarn"] = 3.0
    doors.barred["0001"] = "0002"
    assert isinstance(memory, UiMemory) and ui_memory(s) is memory
    assert isinstance(doors, DoorMemory) and door_memory(s) is doors
    assert not ui_memory(other).sold_out and not door_memory(other).barred


def test_what_is_kept_goes_with_the_storage_state():
    s = SimpleNamespace(_stash={"hours": 4.0})
    ledger(s)["searched"] = {"0001": 4.0}
    assert s._stash["searched"] == {"0001": 4.0} and not ui_memory(s).unsaved
    bare = SimpleNamespace(_stash=None)
    ledger(bare)["searched"] = {"0001": 4.0}
    assert ledger(bare) is ui_memory(bare).unsaved and "searched" in ledger(bare)


def test_modules_that_know_only_the_session_share_its_sets():
    s = SimpleNamespace(_run_down={"0003"})
    memory = ui_memory(s)
    assert memory.run_down is s._run_down
    memory.run_down.add("0004")
    assert s._run_down == {"0003", "0004"}


def test_a_prompt_dropped_by_the_session_is_forgotten():
    s = SimpleNamespace()
    ui_memory(s).no_prompt["0001"] = 100
    assert ui_memory(s).no_prompt == {"0001": 100}
    del s._no_prompt
    assert not ui_memory(s).no_prompt
