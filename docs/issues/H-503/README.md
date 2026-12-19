# H-503: Retail's "Continue?" click reaches message-box scripts after a save load

- **Domain:** Harness / Retail Oracle (save loading). Not a game defect.
- **Status:** OPEN, found 2026-12-16 during the save-file audit (`E:\ViblivionQA\scratch\essaudit\NOTES.md`, local).
- **Finding:**
  - When the harness loads a save in Retail, it clicks "Yes" on the "Continue from your last saved game?" box. Viblivion skips that menu, so no click happens there.
  - Scripts that check which message-box button was pressed in menu mode, such as the Spell Tomes DLC book scripts, pick up Retail's click. In WarehouseCreatures, Retail then adds spell `000A97B8` (Bound Gauntlets) and its effect to the player after a load-then-save. Viblivion never does.
  - It depends on the cell, not on the actions taken: R#11192 (only a spell cast plus the move to WarehouseCreatures) and R#11191 (everything except that spell) both gain the spell. The full scenario is `s_essaudit_mix`: R#11183 vs V#11184.
- **Effect:** false Retail-vs-viblivion differences in any scenario that loads a save near such a script.
- **Next:** make the Retail load path dismiss the box without a button event that scripts can see (for example, load through the console or skip the prompt), or exempt those spell and effect deltas after Retail loads.