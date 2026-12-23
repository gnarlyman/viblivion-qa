# AI-367: Play checkpoints do not keep the OBSE co-save

**AI Play / checkpoints. OPEN, no effect seen.** Found 2026-12-22, when the user asked about crashes and save damage.

The game writes `quicksave.obse` beside each `quicksave.ess`. A checkpoint copies only the `.ess`, so every resumed
session logs `HandleLoadGame: couldn't open file (.\Saves\weye.obse), probably doesn't exist`.

**Effect now: none.** In `nat_01_zj` each co-save is 309 bytes: the header and the plugin list. No mod with OBSE data is
loaded. With one, its stored variables would be lost at every resume.

**Fix.** Copy the `.obse` with the `.ess`, hash both, and put it back as `weye.obse`.

## Health check of the AI-364 campaign

| Check | Result |
|---|---|
| Crashes in Shara's sessions (`nat_01_*`, 36) | none |
| Crashes on build 357 (clean main, 47 finished sessions and one running) | none |
| Crashes in her test sessions | 7 on 2026-12-21 from 22:40 to 22:45, at startup, on builds 323 and 135. A run at 22:52 was fine. |
| Checkpoints (426) | all read by `ess_diff.parse_ess`, none below 80% of the one before |
| Checkpoint hashes (424 checked) | all match the hash taken when saved |
| Save size | 0.84 MB at the start, 1.2 MB now: 5,530 change records to 10,567 with more places visited |

The seven startup crashes fall in the evening of the game-data outage [H-511](../H-511/README.md). That is the likely
cause, not a confirmed one. Two sessions ended on harness errors (`nat_01_f`, `nat_01_l`), not on game crashes.

Other `Oblivion64.exe` crashes in the Windows log on these days come from `D:\StaticAudit` and `vib_run_*` sandboxes.
They were not looked into here.

**Not checked:** memory use over long sessions, and graphics faults that do not stop the game.
