# AudioManager::UpdateAudio orphans FADE_OUT/FADE_IN SoundMessage* nodes when target sound is already deleted

- **Classification:** Game Issue (`viblivion`) — Original Vanilla 1.2 Audio / Memory & CPU Leak
- **Severity:** **LOW–MEDIUM** (`~0.26 MiB` at 30h + `O(N)` per-tick hash-lookup overhead every ~30 ms audio tick)
- **Affected Builds:** ALL builds (`#408`, `#410`, `#411`, `#413`, and `new-coke/viblivion:main`)
- **Audit Evidence:** `E:\ViblivionQA\reviews\pid25408-health\report.md` (live read-only `PID 25408` @ 30.02h + offline `#408` dump `Oblivion64.exe.19352.dmp` @ 29.28h)

## Root Cause
In `AudioManager::UpdateAudio` (`src/Oblivion/Audio/AudioManager.cpp:3824-3827` `case 7:` `FADE_OUT`, and `3852-3855` `case 8:` `FADE_IN`):

```cpp
TESGameSound* ptesSound = GetTESGameSoundByID(pMessage->iID);
if (!ptesSound)
    break;
```

When a fading sound is deleted before its fade finishes, `UpdateAudio` breaks out without calling `pMessages->RemovePos(pItem); delete pMessage;`, leaving the node permanently in `pMessages` and re-running `GetTESGameSoundByID(pMessage->iID)` on every ~30 ms audio tick forever.

## Live & Offline Dump Proof
- **`PID 25408` (`batch1_good`, `#408`, 30.02h):** `pMessages = 4,469` orphaned nodes (`2,412` `FADE_OUT` + `2,057` `FADE_IN`, `0` holding `spData`; `~149 msgs/h`, `~0.26 MiB`).
- **`Oblivion64.exe.19352.dmp` (`batch1_neutral`, `#408`, 29.28h):** `pMessages = 2,842` orphaned nodes.

## Fix
Under `#ifdef VIBLIVION` in both `case 7:` and `case 8:` when `!ptesSound`, unlink and delete `pMessage` before continuing the loop:

```cpp
if (!ptesSound)
{
    pMessages->RemovePos(pItem);
    delete pMessage;
    pItem = pPrev ? pPrev->m_pkNext : pMessages->GetHeadPos();
    break; // or continue if skipping trailing update (match surrounding loop step)
}
```
Verify loop advancement carefully against `AudioManager::UpdateAudio` (`pItem = pItem->m_pkNext` after the `switch`).

## Standalone Reproduction (`Oblivion64.exe` only)
Trigger overlapping fading sounds (combat/music/ambient transitions or rapid `coc` cell transitions) during extended play. Inspect `m_pAudioManager->pMessages` length: orphaned `msg == 7`/`8` entries whose `iID` no longer resolves via `GetTESGameSoundByID` accumulate indefinitely (`~149/h`).
