import subprocess
import sys

import pytest

from vibqa.runners import freeze_dump


@pytest.mark.skipif(sys.platform != "win32", reason="Windows dumps")
def test_a_running_process_is_dumped_and_a_missing_one_is_not(tmp_path):
    child = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
    try:
        assert freeze_dump.write(child.pid, tmp_path / "freeze.dmp")
        assert (tmp_path / "freeze.dmp").read_bytes()[:4] == b"MDMP"
        assert child.poll() is None
    finally:
        child.kill()
        child.communicate()
    assert not freeze_dump.write(0, tmp_path / "none.dmp")
