# G-108: Certain Official DLC Quests Trigger Immediately After Class Selection in Tutorial Instead of Sewer Exit

| Field | Value |
|---|---|
| **ID** | `G-108` |
| **Domain** | Game Issue (candidate) / Quests & Scripting (CharGen / DLC Startup Gating) |
| **Category / Title** | Certain Official DLC Quests Trigger Immediately After Class Selection in Tutorial Instead of Sewer Exit |
| **Status** | **OPEN — user-reported; needs Retail `1.2.0416` DLC parity check & DLC `SCPT` / `TESCondition` audit** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

User-reported 2026-12-12: during the `MQ01` tutorial quest in the Imperial Dungeon / Sewers, certain DLC startup quests trigger the moment after the player selects their class (Baurus class selection / `ClassMenu`), whereas normally they do not trigger until exiting the sewers into the exterior world.

### Investigation & Parity Checklist

1. **Inspect Official DLC Startup `SCPT` Bytecode & Quest Conditions (`DLC*.esp`, `Knights.esp`, `DLCShiveringIsles.esp`):**
   - Decode the startup quest scripts and `TESQuest` conditions for each official DLC (`DLCOrrery`, `DLCHorseArmor`, `DLCFrostcrag`, `DLCThievesDen`, `DLCVileLair`, `DLCMehrunes`, `DLCBattlehornCastle`, `Knights`, `DLCShiveringIsles`) to verify their exact vanilla gating expressions (e.g., `GetStage MQ01 >= 70` vs `>= 85`/`90`, `Player.IsInInterior == 0`, `CharGen` quest stage/local variables, `fQuestDelayTime`).
2. **Differential Retail `1.2.0416` vs `viblivion` Check (Identical `Plugins.txt` Load Order):**
   - Run the tutorial Baurus class-selection step with the exact same DLC plugin list enabled on Retail `1.2.0416` and `viblivion` (`Oblivion64.exe`).
   - Confirm which specific DLC quests fire at `MQ01` class selection vs sewer exit on each engine:
     - If `viblivion` fires quests that remain dormant on Retail until sewer exit, inspect `ClassMenu` closure flags, `TESConditionItem` / `Script::Run` condition evaluation (`GetStage`, `GetQuestVariable`, `IsInInterior`), and `TESQuest` delay-timer initialization (`fQuestDelayTime`).
     - If Retail `1.2.0416` with the same unpatched official DLCs exhibits identical `MQ01` stage-70 triggers (vanilla vs Unofficial Oblivion DLC Patches behavior), document the exact vanilla script conditions and classify accordingly.

## Evidence & References

Reported 2026-12-12.
