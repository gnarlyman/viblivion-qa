# AI-364 · Leveling review

**The frozen run gets the row arithmetic right. The player can still spend the last major gain too early.** See the [recheck](#working-tree-recheck) for fixes since that run and [gear feedback](#follow-up--intentional-weapon-swaps-reported-as-breakage) for a live false warning during training.

Reviewed the frozen `natural_15` campaign `01495e06c9f5` (139/139 files matched, `leveling.py` SHA-256 prefix `896306da0a4c`). The save fixture is Shara’s `nat_01_n_t01603` on build 323. I read the game sources, replayed recorded observations and tested constructed rows in memory. I did not change the saves, start a game or play through a level-up. The integrated suite passed 3,895 tests, including all 309 in `test_play_leveling.py`. Ruff passed. The suite demonstrates what happens when its simulated player obeys the plan one gain at a time.

## What the game counts

Source links below use build [971ad24775](https://github.com/new-coke/viblivion/commit/971ad24775ba5aec0ea50b803b9e0c61d0278d68). The relevant player functions and health and bonus formulas also match upstream main `4928a2d8a`.

- [AdvanceSkill](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/AI/PlayerCharacter.cpp#L8287-L8349) increments the skill’s attribute on the **first** row before incrementing the major count. [CheckIncrementedSkillAdvanceCount](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/AI/PlayerCharacter.cpp#L6163-L6171) inserts an empty row at the front at each multiple of ten. Gain ten belongs to the row it finishes. A minor earned after that goes to the new row.
- The save writes rows in list order and loads them with `AddTail` (`PlayerCharacter.cpp` 2554, 3235). [GetAttributeSkillCount](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/AI/PlayerCharacter.cpp#L6903-L6939) reads the **last** row. [ResetAttributeSkillCount and LevelUp](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/AI/PlayerCharacter.cpp#L6370-L6449) remove the oldest row, subtract ten and keep the ready flag set if another ten remain.
- The [multipliers](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/TESShared/GamePlayFormulas.cpp#L663-L703) give +1 for zero, +2 for 1–4, +3 for 5–7, +4 for 8–9 and +5 for 10 or more. Each attribute caps at 100. [Base health](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/TESShared/GamePlayFormulas.cpp#L1675-L1679) is twice Endurance. Each level also banks the integer part of 10% of Endurance **after** the selection. From 65 Endurance and 130 unmodified HP, three +5s project 147, 164 and 182 HP. Earlier missed increments stay missed. Temporary effects can distort a projection from live maximum HP.

## Queued levels and choices

**Use `10 - used % 10` for the open row.** I checked every value 10–19 by finishing a row at 9 majors with Blade and adding zero to nine more Blade gains. Each oldest row stayed fixed. Simulating one sleep left 0–9 used and 10–1 available. The planner uses the right formula in the building state. Its waiting branch returns before computing that budget.

| Total major gains | Open row | Next sleep | Observed in the planner |
|---|---|---|---|
| 9 | One slot left | None | Hold if a target still needs training |
| 10 | Ten slots left | First completed row | Sleep advice, no open-row budget |
| 19 | One slot left | First completed row | Same sleep advice, no hold |
| 20 | Ten slots left | First, then second | Two completed rows, oldest first |

**Counterexample.** Finish the first row with ten gains each in Endurance, Strength and Willpower. Add nine Blade gains, then Security. At 19 the next gain is decisive. At 20 the first sleep still awards +5/+5/+5. After it, the second row already awards only +1/+4/+1 for those attributes. Sleep should remain the priority. Keep the open-row budget and weapon advice active en route to a safe bed. Show how many levels are queued. The forecast assumes perfect levels even for a completed poor row. With five Endurance gains already fixed at 65 Endurance, the next maximum is 142 HP, while the projection gives 147.

**Choice counterexample.** In a finished row with Endurance 10, Strength 3, Willpower 10 and Speed 10, `best_three` values Strength +2 at 6 and Speed +5 at 5. `preparation._level_choice` actually refuses Exit with Endurance, Willpower and Speed selected. Under the +4 minimum and +5 target, first honor Endurance and the best feasible bonuses up to the cap, then break ties by usefulness. Share that ordering between plan and menu. Never prevent sleep because a completed row cannot be improved.

## What a HUD estimate can prove

I replayed the 95 checkpoint intervals in `nat_01_e` through `nat_01_n` with recorded steps. For each segment I decoded its actual parent save, took delivered observations with a sequence number outside the checkpoint phase, fed skill notices to `advancement.fresh_gains`, and reconciled `leveling.current` against the next node. I skipped aggregate model records, retained the notice history within a session and cleared pending gains at each successful checkpoint.

**94/95 intervals matched** on skill deltas, major count and attribute rows. Of 31 actual rank gains, 26 were recovered. All eight Block gains matched. At `nat_01_n_t01060` there were nine Endurance gains. In the [bowman replay](first_days.md#what-practice-cost-shara), sparring was offered at decision 33 and withdrawn at 34 and 35. The three actual spars yielded three Block notices. The next save confirmed Block 28→31 and Endurance gains 9→12.

The single discrepancy was `nat_01_i_t00022`. Ten potions gave seven Alchemy ranks, 5→12. Before the save, messages appeared at world frames 357, 699, 738 and 755. The filter retained two. Even counting all four would fall short. This is a demonstrated miss. I found no double charge in the 95 intervals.

| Case | Result | Implication |
|---|---|---|
| Ordinary Blade notice at frame 100, another at 399 or 400 | One at a gap of 299, two at 300 | Distinct gains can collapse. A repeated notice after the gap can count again. |
| Rest-suffixed Blade line alone | One Blade gain | Whitespace normalization handles the game’s double space. |
| Ordinary Blade at 100, Blade plus the rest message at 200 | One total | The deduplication key is the skill. The second message can mark a real tenth gain. At eight previously used the estimate stops at nine. |
| Gain seen before save, same notice repeated shortly afterward | Suppressed if the same notice history survives | Clearing pending gains on a successful save is correct. Keep the notice history across that boundary. |
| Save includes a gain before its queued text first appears | A late first notice can add it again | Synthetic Blade case gives 11 estimated on a save showing 10. This timing remains unverified live. |

There are two notice filters. `advancement.skill_notice` already separates a rest-suffixed message from an ordinary gain of the same skill. It can request a checkpoint while `fresh_gains` still omits the rank from the live plan. Keep the threshold signal consistent between the two. The checkpoint itself may have to wait until combat ends. The game appends the reminder when a major has reached or exceeded ten and the level-up icon is hidden. Once that icon is visible, later major gains can have ordinary text. A missing suffix cannot prove the next row is still open.

**Live duplicate control.** In `nat_01_s`, the same Heavy Armor increase appears in `hud_since` at world frames 23319, 23480 and 23495. That spans a [club fight](file:///E:/ViblivionQA/ai_sessions/nat_01_s/frames/t1637.png), [opening the spell menu](file:///E:/ViblivionQA/ai_sessions/nat_01_s/frames/t1658.png) and closing it. Saves `t00004` and `t01676` show one rank, 42→43, and five→six majors. The current filter credited it once. Shortening the gap to 150 frames would double-count this example.

The [HUD queue](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/Interface/Menus/HUDSubtitleMenu.cpp#L252-L310) can delay or suppress text. The shim samples visible changes, at most 12 lines per turn (`tools/vib_shim/vib_sdl2_shim.cpp` 5382–5408, 5843). It does not identify the original gain time. [Skill books](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/TESShared/TESObjectBOOK.cpp#L218-L226) and [paid training](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/Interface/Menus/TrainingMenu.cpp#L131-L140) both reach `AdvanceSkill` with messages enabled (`TrainPlayer` at 7127). Their gain can be delayed too. Do not add a second credit for the click. Preserve the distinct rest signal, reconcile at the next safe checkpoint and pause optional major training on ambiguous threshold evidence. A shorter debounce cannot recover an unseen gain.

## Why hold is advisory

**Live example after the replay sample.** In `nat_01_o`, decision 13 against the bowman used the Mace of Embers. At log turn 477, sequence 469, [frame 470](file:///E:/ViblivionQA/ai_sessions/nat_01_o/frames/t0470.png) shows the Heavy Armor increase while `duel_kite` was backing away. HP fell from 73.1 to 67.6 that step. Between `nat_01_o_t00181` and `nat_01_o_t00785`, Heavy Armor went from 41 to 42 and used majors from four to five. This happened before hold. It confirms that choosing Blunt still leaves a major gain possible in a fight. The last-slot failure below is a constructed test.

There was advance warning in the save. `Training.rank_progress`, using the class and `Oblivion.esm` settings, put Heavy Armor at 91% of the way to 42 at `t00181`. It was 15% of the way to 43 at `t00785`. Show the latest saved progress for at-risk majors alongside the remaining slots. Label these percentages as estimates at the checkpoint. They can change before the next choice. All six checkpoint intervals in this follow-up session matched the two observed rank gains in total.

Shara’s save confirms seven majors. Besides Blade and Heavy Armor they are Conjuration, Illusion, Mysticism, Security and Speechcraft. The frozen `situation_v1/context.py` preparation prompt names only two and recommends 10/8/8. Align it with the active 10/10/10 plan and disclose the other five.

I supplied a synthetic row with nine majors and Endurance/Strength/Willpower progress 8/10/8. The plan said `hold=True`, `safe=0`. With a lone weak foe, the preparation options still offered sparring. The refusal check allowed sparring, attacking and Auto Attempt. With no usable mace, `ready_weapon` returned no replacement. Each of the seven possible tenth majors, tried separately, fixed +4/+5/+4. Heavy Armor raised Endurance progress to nine, still one short.

- [Actor.cpp 7092–7103](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/AI/Actor.cpp#L7092-L7103) awards armor use on positive armor damage with no reported block. The randomly selected worn piece determines Heavy versus Light Armor. A clean block alone does not trigger this path. Spar startup, a missed block and an attacking exchange remain exposed.
- [LockPickMenu.cpp 857](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/Interface/LockPickMenu.cpp#L851-L860) awards Security use before returning whether Auto Attempt succeeded. [PersuasionMenu.cpp 872](https://github.com/new-coke/viblivion/blob/971ad24775ba5aec0ea50b803b9e0c61d0278d68/src/Oblivion/Interface/Menus/PersuasionMenu.cpp#L866-L876) awards Speechcraft use. Books, trainers and casting a major-school spell are additional routes. A training action can grant a rank when the skill is near its threshold.
- The 300 simulated careers in `tests/test_play_leveling.py` choose one gain at a time and respect `safe`. A real fight can grant two majors before the player can choose again. Starting from eight used and 8/10/8, Blade then Heavy Armor crosses the limit in one fight. There is no opportunity for a weapon swap between those notices.

**Recommended order.** At one slot left, suspend optional sparring and actions known to train a major. Prefer repairs, Restoration practice and other needed minors. Confirm the equipped weapon before an optional fight. Keep defense, retreat, healing and safe sleep available. At two slots, warn when both a worn armor skill and the equipped weapon could advance in one action. Recheck the plan at each delivered gain. Add queue, menu-choice, repeated-notice and multi-gain tests alongside the successful single-gain simulations.

## Follow-up · intentional weapon swaps reported as breakage

**AI Play / training feedback.** The planned switch to Blunt can tell the model that its previous weapon broke. `PlaySession._watch_fight` records worn items before calling the function that invokes `chores.ready_weapon`. The post-fight check treats any previously equipped item still carried but now unequipped as broken. The inventory click alone meets that condition.

| Attack | Observed switch | What the saves show |
|---|---|---|
| `nat_01_o` t171 | [Frame 109](file:///E:/ViblivionQA/ai_sessions/nat_01_o/frames/t0109.png) shows the Silver Shortsword at 69% as Shara equips the Mace of Embers. The result says the sword broke. | `00025220` has one copy with raw health 138.3192 in both `nat_01_n_t01603` and `nat_01_o_t00172`. |
| `nat_01_p` t288, frozen `natural_16` | [Frame 7](file:///E:/ViblivionQA/ai_sessions/nat_01_p/frames/t0007.png) shows the mace at 92% as Shara equips the Club. Zero swings and zero blows taken. The result reports the mace broken. | `0003DAED` has one copy with raw health 129.9921 in both `nat_01_o_t01372` and `nat_01_p_t00525`. The equipped flag cleared. The model still received the warning at t541, after the checkpoint. |
| `nat_01_t` t3671, frozen `natural_20` | Shara [equipped the mace](file:///E:/ViblivionQA/ai_sessions/nat_01_t/frames/t3383.png) and [removed the heavy armor](file:///E:/ViblivionQA/ai_sessions/nat_01_t/frames/t3390.png). The report named three broken items. At decision 85 she cited broken gear as the reason to leave Fort Wooden Hand for a spare sword. | `t03439` and `t03672` each hold one Silver Shortsword (138.3192), Rusty Iron Greaves (105.4156) and Rusty Iron Cuirass (40.6171). All three lost their worn flags. Their health was unchanged. |
| `nat_01_t` t4087 | The [boots](file:///E:/ViblivionQA/ai_sessions/nat_01_t/frames/t3918.png) and [cuirass](file:///E:/ViblivionQA/ai_sessions/nat_01_t/frames/t3920.png) both show 100% during the next training swap. The warning grew to five supposedly broken items. | Even after the save at `t04745`, the prompt at t4755 named the Iron Cuirass as broken. Shara stored it and later the greaves at t5204. She withdrew the cuirass at t5213 and [re-equipped both 100% pieces](file:///E:/ViblivionQA/ai_sessions/nat_01_t/frames/t5015.png) without repairs. Reconcile the reminder with verified wear at each checkpoint. |

I compared each stack’s `ExtraHealth` tag 0x2B and worn tag 0x1B with the inventory parser in `probe_saves.py`. The second case isolates the cause without combat damage. Measure worn gear **after** the deliberate equipment change and before the approach or first blow. Test that a deliberate swap alone generates no warning, and that a shield or newly equipped weapon breaking during the same encounter still does. Keep the existing Fur Shield control in `test_play_retreat_chase.py`.

**Armor follow-up after `natural_19`.** I replayed `tests/test_play_chores.py::_dressed` in memory, applying the returned outfit to the observation. With a Rough Leather Cuirass put on and Rusty Iron Greaves removed, `_note_broken_gear` reported both the Rusty Iron Cuirass and Greaves broken even with no combat. Take the comparison snapshot after **both** training swaps.

A separate case leaves the torso bare despite a spare light cuirass. Add an unequipped heavy Iron Cuirass (mask 4, rating 10) to that fixture. The spare selection discards the rating-4 light cuirass before considering weight class. The result takes off the rusty cuirass and greaves, and puts on nothing. Filter the spare pieces by the desired weight class before taking the highest rating per mask. Check both directions of the switch.

**Live, separate cause.** In `natural_20` (`945cddab0ab3`), `nat_01_t` decision 5 was a full-health Blunt training fight against a lone 20 HP wolf at 403. The game opened the inventory at [t979](file:///E:/ViblivionQA/ai_sessions/nat_01_t/frames/t0974.png), closed it, opened it again at [t981](file:///E:/ViblivionQA/ai_sessions/nat_01_t/frames/t0975.png) and closed it again. There were no inventory clicks. Both rusty iron pieces stayed equipped. The result had no `outfit`.

Both observations show Apparel already active. The parser offers `Scroll down` and omits the active `Armor and clothing tab`. The rusty pieces are below the visible rows. Both `loot._Search.wear` and `take_off` try the tab first, find no matching option and stop. Use the tab if offered, otherwise scroll the active list. Include a control for a list that opens scrolled below the desired row. Verify the equipped flags before counting a successful switch.

## Working tree recheck

I reran the examples against `natural_17` (`cdfdb6f4990c`, 139/139 entries verified). At recheck the seven relevant shared files matched that snapshot byte for byte, including `leveling.py` SHA-256 prefix `f3e61eb5c5a6` and `preparation.py` prefix `b9836d25ca12`. The full suite passed 3,906 tests with one Starlette deprecation warning. Ruff passed.

**Passed in replay.** The open row now reports the right remaining count at 10–19, the menu accepts Endurance/Willpower/Speed at +5 each, and the first fixed +3 Endurance level forecasts 142 HP. The new hold covers eight and nine majors. Both explicit spar and Auto Attempt are refused there. Ordinary Blade followed by the rest-suffixed line 100 frames later now gives two. Identical repeated gains and late first notices remain ambiguous.

**Remaining issues in that revision**

- **Defending against archers.** I replayed the [bowman observation](file:///E:/ViblivionQA/ai_sessions/nat_01_o/frames/t0291.png) before decision 13 with a synthetic eight majors and 10/4/10 progress. FF000A2E was hostile, visible and drawing a bow (`strat=2`, `act=4`, `los=1`) at 852 units. The 700-unit check barred the attack. Its repair and practice advice cannot raise the missing Strength. Preserve a response against a shooter already attacking. The actual run had four majors here, so it could respond.
- **Contradictory offers.** With eight or nine used, 8/10/8 and a lone weak foe at 120, `do_now` offered spar, but dispatch refused it. Suppress the offer during hold. Clamp `safe` at zero instead of −1 at nine.
- **While waiting.** At 19, the open plan holds internally, but `_level_card` still returns only earned, choose and bonuses. Surface the open budget and warning, especially if reaching a safe bed may involve a fight.
- **Two queued levels.** In the example above at 20, the second level is locked to +1 Endurance. From 147 HP at 70 Endurance, the next maximum is 156 (142 base plus 14 banked). The forecast shows 164 because it applies only the first fixed row. Use every completed row, oldest first, before projecting perfect future levels.

### One remaining major gain as a reserve

In the subsequent working tree (`leveling.py` SHA-256 prefix `c8a199c48e9d`), the 300-seed test assumes one major gain at most per fight whenever only Strength is short. The planner relaxes its reserve before checking whether Shara can actually take off her heavy gear.

I replayed `test_play_chores._dressed` with eight majors used, Endurance/Strength/Willpower at 15/5/10, all other counts zero, full health, a Club and a Sword. Against one 150 HP foe at 852, the plan reports one safe gain. Dispatch allows the fight, draws the Sword and keeps the heavy armor on. Giving Blade and Heavy Armor one gain apiece closes the row at +5/+3/+5. With the two-gain reserve the optional attack is refused. Keep the larger reserve for general planning. Allow the exception after verifying a lone weak opponent and successful equipment changes. Preserve defense under attack.

This is a synthetic failure. Shara's actual fight between `nat_01_t_t03439` and `t03672` raised Blunt, Block and Light Armor, leaving six major gains used and Strength progress at six.

## Follow-up · skipping a lock still records a search

Shara avoided training Security. At `nat_01_q` t969, [frame 921](file:///E:/ViblivionQA/ai_sessions/nat_01_q/frames/t0921.png) shows the Easy lock on `0005804A`. The skill closed the menu. At t972 the result recorded `skipped.locked=1`, no searched containers and no loot. The checkpoint `nat_01_q_t01079` nevertheless records it as searched at hour 82.0164. After resuming this save in `natural_18` (`64fce82ebf1b`), `nat_01_r` t34 refused the same ref in zero steps and told the player it had already taken what was useful.

I also replayed the one-body `_world` fixture in `test_play_loot.py`. An automatic search that stopped for a trap or could not reach the body blocked the subsequent explicit search with `already_searched`. Neither attempt opened the inventory. The same test after `hostile_near` or `hp_drop` successfully opened the body and took the gold.

Track attempts within a single action separately from successful searches. Keep an explicit lock warning if a second request should be discouraged. The 73-hour retry interval is a planner rule. It gives no evidence that a particular container refills. For example, the unowned barrel `000CB070` in the same room has no respawn flag and now holds Shara’s [one-gold Alkanet Flower](file:///E:/ViblivionQA/ai_sessions/nat_01_q/frames/t1018.png) as a storage test. [Frame 1019](file:///E:/ViblivionQA/ai_sessions/nat_01_q/frames/t1019.png) and the next save confirm the transfer. On resume both the barrel and the Fighters Guild sack were still testing.

**Storage control passed in `natural_20`.** Shara’s Guild rank 0 met the requirement for sack `00024B4B` in the Chorrol Fighters Guild Tower. Compare her [pack before](file:///E:/ViblivionQA/ai_sessions/nat_01_g/frames/t0071.png) and [after](file:///E:/ViblivionQA/ai_sessions/nat_01_g/frames/t0072.png) depositing one Wisp Stalk Caps. On the return trip, `nat_01_t_t01437` showed 74.676 hours away. The ledger still said testing upon entry. At t1499 the [sack menu](file:///E:/ViblivionQA/ai_sessions/nat_01_t/frames/t1467.png) showed the item alongside Rice. The action at t1502 returned trusted. Reloading the ledger from `nat_01_t_t01616` reproduced trusted, and reloading `nat_01_s_t04170` restored testing at 71.499 hours. The two Crumbling Mine barrels have separate trials.

**AI Play / storage receipts.** `nat_01_t` t1700 and t1705 each moved one item by a manual click. The menu presented separate rows for copies in different condition ([Clubs](file:///E:/ViblivionQA/ai_sessions/nat_01_t/frames/t1637.png), [after storing one Fur Shield](file:///E:/ViblivionQA/ai_sessions/nat_01_t/frames/t1641.png)). The frozen ledger at `t01725` undercounts Clubs `00159829` by one and omits the Fur Shield `00025056`. The recorded clicks and the player’s saved inventory at `t01688` and `t01725` show two Clubs, one Fur Shield, one Rough Leather Shield and one Iron Mace left the pack in this interval.

I fixed `stash._transfer` in the shared tree for trusted containers only. It requires an unambiguous physical click on a visible matching row plus one exact form ID change across complete inventories. An automated choice and the original cheap-item test still require a unique row. Replaying the interval with the original ledger and revised observer matched all five transfers. The comparison verifies counts by form ID. It cannot establish an individual copy’s condition. Existing session files are unchanged. A direct resume from the original `t01725` ledger will still lack those two receipts.

## Training time lost at a closed door

In `nat_01_r`, decision 8 targeted bowman `FF000A85` through Wood Door `0008D76D` in Crumbling Mine. **All 356 steps** from t87 through t442 still had the same door under the crosshair. [Frame 81](file:///E:/ViblivionQA/ai_sessions/nat_01_r/frames/t0081.png), [frame 131](file:///E:/ViblivionQA/ai_sessions/nat_01_r/frames/t0131.png) and [frame 374](file:///E:/ViblivionQA/ai_sessions/nat_01_r/frames/t0374.png) show the obstruction. There were 208 charge and 148 chase steps, no swings and no HP change. The t443 result said `stuck` after 263 steps and 4,150 frames. Summing delivered `frames_run` gives 5,080 frames. `chores.run_down` sums the charges but keeps only the final fight’s counters.

At t444 Shara activated the door. Decision 10 reached the [same shooter](file:///E:/ViblivionQA/ai_sessions/nat_01_r/frames/t0458.png) in 22 charge steps and killed it in five swings. The full action cost 20.6 HP (130→109.4), of which 16.4 was lost before the reported melee exchange started. Count the approach when weighing training risk. When repeated charges make no progress against the same door, return its ref to the model for an explicit decision. Preserve the legality and lock checks.

**Live multi-gain check.** The next attack, decision 19 in `nat_01_r`, spanned 861 delivered steps. [Blunt rose at t897](file:///E:/ViblivionQA/ai_sessions/nat_01_r/frames/t0882.png), [Athletics at t1175](file:///E:/ViblivionQA/ai_sessions/nat_01_r/frames/t1160.png) and [Light Armor at t1349](file:///E:/ViblivionQA/ai_sessions/nat_01_r/frames/t1334.png). `nat_01_r_t01535` confirmed all three. Blunt went from 20 to 21 and Strength gains from three to four, with five majors still used. This was a successful minor-skill gain. The weapon alone did not eliminate risk. Heavy Armor progressed from 62% to 86% of the next rank. Across the 20 additional checkpoint intervals from `nat_01_o` through `nat_01_r_t01645`, the recheck matched all eight rank gains.

## Which fights count as practice

In `natural_19`, two live hostiles were already 562 and 734 units from Shara at t2600. The plant activation ran 180 frames and ended with both within 170. She was down to 91.8/130 HP after attempting to disengage. At [the first duel step](file:///E:/ViblivionQA/ai_sessions/nat_01_s/frames/t2574.png), `chores.spar_foe` correctly returned no training opponent. `ready_weapon` looked only at the chosen target’s maximum HP and Shara’s health. It kept the Club (rating 6.3) over two usable one-handed Blunt weapons rated 9.0. Require a single eligible foe matching the target before deliberately choosing the weakest weapon. That would preserve the Blunt training option against lone enemies. The replay does not predict damage with another weapon.

Decision 39 ended in a kill plus four other reported kills. All 1,100 steps had the Club equipped. Shara reached a low of 29.1 HP and finished at 33.1. Three healing potions restored 75 HP. She took them at 29.1, 36.9 and 39.3 out of 130 HP. Each was above the near-death threshold of 26 and below the at-risk threshold of 52. The frozen code requires a negative predicted margin at those values. The trace lacks the exact margin at each click. The next save confirmed Block, Blunt and Light Armor each rose once. Heavy Armor stayed at 43, but its progress rose from 13% to 86%.

**Prevention.** I replayed `skills._hostiles(before, 900)` on each of 223 delivered `gather_activate` steps in `nat_01_e` through `nat_01_s` t2601. Exactly three were positive, also the only three with net HP loss during activation.

| Session and log turn | Nearest before → after | HP lost |
|---|---|---|
| [n t718](file:///E:/ViblivionQA/ai_sessions/nat_01_n/frames/t0700.png) | 534 → 65 | 7.5 |
| [o t1646](file:///E:/ViblivionQA/ai_sessions/nat_01_o/frames/t1623.png) | 774 → 86 | 5.4 |
| [s t2601](file:///E:/ViblivionQA/ai_sessions/nat_01_s/frames/t2560.png) | 562 → 105 | 17.4 |

Try a final check **after** the approach and just before activating a plant. Return `hostile_near` so the player can react. Keep the ordinary travel radius. This is an in-sample screen with only three damaging events. At `n` t1081 an enemy appeared at 272 with no prior warning and no immediate damage, which this check would miss.
