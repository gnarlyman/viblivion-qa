"""H-500: runtime weather pins are skipped for in-engine `@repro` runs."""

from __future__ import annotations

from vibqa.weather_sync import repro_weather_pin_skip_reason


def test_repro_console_override_skips_pins() -> None:
    ov = [("General", "sHarnessConsole", r"0.5:repro E:\QA\g127v2_60.txt")]
    assert repro_weather_pin_skip_reason(ov) == "repro"


def test_repro_detection_is_case_insensitive_and_finds_any_command() -> None:
    ov = [
        ("general", "SHARNESSCONSOLE", "0.2:tgm;1.5:Repro"),
        ("General", "fHarnessQuitAfter", "40"),
    ]
    assert repro_weather_pin_skip_reason(ov) == "repro"
    assert repro_weather_pin_skip_reason([("General", "sHarnessConsole", "repro stop")]) == "repro"


def test_non_repro_overrides_keep_pins() -> None:
    assert repro_weather_pin_skip_reason([]) is None
    assert repro_weather_pin_skip_reason([("General", "sHarnessConsole", "0.5:tgm;1:reproduce")]) is None
    assert repro_weather_pin_skip_reason([("General", "sHarnessShots", "0.5:repro")]) is None
    assert repro_weather_pin_skip_reason([("Display", "iMaxFPS", "60")]) is None
