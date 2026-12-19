import pytest

from vibqa.play import v3


def _read(hour, **fields):
    obs = dict(mode=1, cell_id="00032000", top_menu=0, world_frame=123, game_hour=hour)
    return v3.model_observation_v3(
        {**obs, **fields}, turn=1, world0=100, names={}, last=None, name_of=None, clean=True,
    ).get("game_clock")


def test_live_play_time_uses_world_hour_and_never_rounds_into_next_day():
    assert _read(21.1016655) == "21:06"
    assert _read(23.9999) == "23:59"
    assert _read(0) == "00:00"


@pytest.mark.parametrize("hour", [None, "12", True, -1, float("nan"), 24, 25])
def test_no_clock_when_missing_or_during_menu_or_fade(hour):
    assert _read(hour) is None
    assert _read(12, fade_lock=1) is None
    assert _read(12, mode=2, top_menu=1012) is None
    assert _read(12, cell_id=None) is None
