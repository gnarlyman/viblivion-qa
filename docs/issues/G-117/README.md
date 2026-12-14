# G-117: Sound Does Not Follow a Change of Audio Output Device While the Game Is Running

| Field | Value |
|---|---|
| **ID** | `G-117` |
| **Domain** | Game Issue (candidate) / Audio (OpenAL output device, hardware change) |
| **Category / Title** | Sound Does Not Follow a Change of Audio Output Device While the Game Is Running |
| **Status** | **OPEN — user-reported; likely cause found by code reading (device opened once, never reopened); needs standalone repro** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |
| **Related** | [`G-115`](../G-115/README.md), [`G-116`](../G-116/README.md) — same "hardware changes while running" family |

## Summary

User-reported 2026-12-13: switching to a new sound device while `Oblivion64.exe` is running (changing the Windows default output, plugging in headphones / a headset, connecting Bluetooth or HDMI audio) does not move the game's sound to the new device properly.

## Likely cause (`origin/main` @ `24f31ba`, not yet confirmed by a run)

- `src/Port/SDL/AudioOpenAL.cpp:701-706`: `AudioCreateDevice` opens the output once with `alcOpenDevice(0)` (the default device at startup). The file has no check of `ALC_CONNECTED` (`ALC_EXT_disconnect`) and no use of `alcReopenDeviceSOFT` (`ALC_SOFT_reopen_device`) or any default-device-change notification, so the game stays on the device it started with, and goes silent if that device is removed.
- Possible fix direction: watch for default-device changes / disconnects and reopen with `alcReopenDeviceSOFT(device, nullptr, attrs)`, which keeps existing contexts, buffers and sources alive. Note: OpenAL Soft can follow the default device by itself on some backends (WASAPI with an unnamed device); check the bundled OpenAL Soft version and `alsoft.ini` options.

## To do

1. Standalone repro on `Oblivion64.exe`: start with speakers, switch the Windows default output to headphones mid-game; also unplug the active device. Note whether sound stays on the old device, goes silent, or distorts.
2. Retail `1.2.0416` comparison (DirectSound on Retail usually also stays on the startup device, so this may be an improvement over Retail rather than a regression).

## Evidence & References

Reported 2026-12-13. No upstream PR found (`gh pr list --repo new-coke/viblivion --state all`, 2026-12-13; related merged audio PR [#84](https://github.com/new-coke/viblivion/pull/84) is unrelated — hit-sound crash).
