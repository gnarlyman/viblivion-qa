"""The crash tool asks Windows for a function's name in the shape Windows declares (H-525)."""

import importlib.util
import sys
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[1] / "tools" / "symbolize_dmp.py"


@pytest.mark.skipif(sys.platform != "win32", reason="the tool loads dbghelp")
def test_the_symbol_record_has_the_size_windows_expects():
    spec = importlib.util.spec_from_file_location("symbolize_dmp", TOOL)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    info = tool._SymInfoW
    # SYMBOL_INFOW: the name starts at 84 and the whole record, one letter included, is 88 long.
    assert info.Value.size == 8
    assert (info.Address.offset, info.Name.offset) == (56, 84)
