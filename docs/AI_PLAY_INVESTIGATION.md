# From autonomous play to a sweep scenario

`vibqa play investigate` looks through recorded play for an interaction that it can isolate, tests that interaction on Retail and Viblivion, and optionally registers the positive case. A caller supplies session IDs and a build. The tool chooses the checkpoint, target, input and expected outcome. It needs no new model calls.

## Functional parity

Test whether the port lets the player perform the interaction and preserves the game rule. Retail supplies the reference. Record exact input, image, timing, trajectory and save comparisons as evidence. A different path or image alone does not establish that a feature failed. The effect matters. A missed animation that hides a necessary prompt, an unusable door or an incorrect inventory count can be consequential even at high overall similarity.

The investigator reports the **recorded effect**, **comparison scores** and **follow-up priority** separately. Only a verified effect with clean controls on every requested build is eligible for promotion. A successful replay establishes the tested behavior under those conditions. It does not certify the whole system.

| Investigation outcome | Priority | Meaning and handling |
| --- | --- | --- |
| `verified` | `none` | Both engines produced the effect twice. Both omission trials per engine lacked it. Preserve any differences in appearance or movement. |
| `replay_variation` | `low` | The same target entered a dying or dead state in both positive trials on one side and survived both on the other. All controls survived. Identical player inputs cannot establish equivalent contact. Keep the evidence without opening a game defect. |
| `repeatable_difference` | `high` | A measured rule such as the signed change in inventory agreed within each engine and differed across engines. Check equivalent prerequisites, the actual transfer and player impact before assigning a cause. |
| `inconclusive` | `review` | Examples include shared failure to reproduce, mixed repeats, missing evidence, a failed control or an independent system failure. Check the underlying reasons. Crashes, corruption and blocked progress demand investigation even if the replay is inconclusive. |

The comparison for one pair exposes `probe.status`. A measured survival difference is `replay_variation` with a `DIVERGED` comparison. Survival on both sides is `unreproduced` with an `INCONCLUSIVE` comparison. Both keep `probe.passed=false`. Invalid evidence and failed omissions still block verification, and other system checks retain their original force. A discrepancy in a screenshot score alone is listed under `similarity_differences`. `comparisons_for_review` identifies comparisons that need additional checks. A hard gate signals a failed QA check and does not assign blame to an engine.

In live play, the driver can reorient, choose another route and try the interaction again from a checkpoint. Keep any such follow-up separate from the identical-input experiment. If an encounter consistently blocks normal play, or if independent evidence establishes incorrect damage under equivalent contact, escalate on that evidence. [G-123](issues/G-123/README.md) illustrates why replaying the same fight can leave the underlying question open.

## Run an investigation

To collect short replay opportunities during clean play, add `--sample-interactions` to `vibqa play start`. After a quiet approach to a door, person, body or container the harness can archive a quicksave while the intended reference is under the crosshair. It samples at most eight distinct references per session. The next decision remains with the model. A moving actor, a missed target, a different choice or a failed eligibility check can leave a sample unusable. Check the resulting trace with `--discover-only` before reserving host capacity.

Use an idle host with the normal sweep shim and ready builds. Run from the QA checkout in PowerShell. The examples use the original six recordings on this host.

```powershell
$python = '.\.venv\Scripts\python.exe'
$plays = @('NG_full_03', 'NG_v3_01', 'NG_v3_02', 'NG_v3_03', 'NG_models_terra_01', 'NG_models_sol_01')
& $python -m vibqa.cli play investigate --build-id 135 --discover-only @plays
```

Discovery reads only the session data and registry. It lists the eligible traces, rejection reasons and first unregistered case. For example, with the Sanctum transition registered, adding `--kind cell_change` to this search selects Natural Caverns. An empty selection exits with code 1 and launches no games.

```powershell
# Verify the selected case in a private workspace and keep the results there.
& $python -m vibqa.cli play investigate --build-id 135 --compare-build-id 151 @plays

# For an investigation that should also register its verified case, use this form.
& $python -m vibqa.cli play investigate --build-id 135 --compare-build-id 151 --promote @plays
```

Choose one verification command. Each invocation runs its own experiment. Omit `--compare-build-id` for a single Viblivion build. The first build must match the recorded game executable and revision. A second build reuses exactly the same four Retail captures. A missing or substituted baseline prevents promotion.

If another workload fills the host after the primary sweep and before the second sweep starts, repeat the original command with `--resume-comparison ID`. The ID is the 32-character directory name above `investigation.json`. Use the same builds, source sessions and interaction kind. The harness [checks the original evidence](issues/AI-87/README.md), including the staged fixture, scripts, settings and pinned Retail captures. It can run just the pending comparison. Include `--promote` to register a case that passes on both builds. A partially captured or completed comparison cannot be resumed this way.

Add `--kind barter`, `--kind inventory`, `--kind dialogue`, `--kind combat`, `--kind skill_book`, `--kind level_up`, `--kind greeting_reward`, `--kind keyed_door`, `--kind journal_update`, `--kind training` or `--kind cell_change` to narrow the search. Without a filter the highest ranked unregistered case wins. Only one case is investigated per invocation. Changing the pool of source sessions can expose more cases. A low-priority replay moves behind fresh candidates for the same build selection. The local hint under `ai_investigations/priorities/` includes the investigation ID and is keyed by source revision, builds, checkpoint digest and full replay specification. The two builds must agree on which side reproduced the effect to defer a paired test. A new save, different actions or another build gets fresh consideration. A deferred case can still be selected when it is the only candidate. The hint changes ordering alone.

Level-up discovery needs a [quiet bed checkpoint](issues/AI-122/README.md) with ten major gains, a legal live pick and the recorded Rest, three distinct attribute choices and Exit. The following save must show exactly one promotion, those three base increases, unchanged other attributes, readiness cleared and zero major advances. A focus, estimate or menu preview alone cannot pass. A second banked level requires different controls and is outside this probe. The omission skips Activate and all five clicks, then takes the same fresh quicksave. On both engines compare all eight base attributes and advancement state against the fixture independently. A correct +2 selection can test the game even though it falls short of this campaign's target.

The [Leyawiin bed replay](issues/AI-238/README.md) covers the second promotion, from level 2 to 3. Run `s_probe_level_up_0003904e_00030534_49700fb370` to exercise the saved Speed +5, Willpower +4 and Endurance +4 gains. Discovery now leaves another 60 frames for the transition after Rest. Check actual input delivery before interpreting a missed choice as an engine difference.

The command prints the report path under `<artifacts_root>\ai_investigations\<id>\`. Each investigation has its own scenario registry, database, sandboxes, screenshots and logs. Local build and run IDs belong to that investigation. Use `investigation.json` to map the build IDs and see the selection, verification, comparisons needing review and promotion. `sweep.json` and optional `comparison.json` contain each pair's run IDs, input and state evidence, and visual scores. The normal shared database receives only the confirmed scenario and runs made through regular sweeps.

## What makes an interaction eligible

1. [Audit the history](../src/vibqa/play/discovery.py). Accept English New Game attempts and [earned continuations](../src/vibqa/play/continuation_audit.py) with verifiable model decisions, complete observations and a clean exit. A continuation must match its physical parent save and its recorded goal. Verify the parent branch, all subsequent inputs and the independent outcome, including turns beyond the candidate checkpoint. The attempt can end short of its goal. Steered, seeded, damaged and operator-stopped traces cannot supply a case. Siblings sharing one title start count as one source of independent evidence. Learning tutorial breadcrumbs still requires fresh starts.

   [Automatic recovery](issues/AI-195/README.md) can supply evidence after a recorded failure. Walk the entire chain in order. Recompute each predecessor's failure and remaining budget and check the [shared retry policy](issues/AI-198/README.md), selected save, build and failure memory. Reject a cycle, changed goal revision, missing evidence or mismatched checkpoint. All retries still belong to one campaign. A discovery audit grants no validation credit.
2. Check the checkpoint receipt, ancestry, recorded state, save size, digest and parseability. For a door, require stable position, aim and target through the save and quiet wait, then one physical model activation with a delivered press and release followed by a cell change. Read the actual cell IDs from the game. Quest markers and the model's description play no part in the verdict.
3. Group matching effects by revision, interaction type, reference, source and any destination or item delta. Rank by independent starts, then the shortest observed interval. Give lower priority to a recorded death accompanied by positive health. Skip registered cases. A single observation may propose a test. The paired replays decide whether it is repeatable.
4. [Replay the experiment](../src/vibqa/play/investigation.py). Stage identical, digest-checked save bytes in each private sandbox. Run two fresh pairs with the interaction and two with it omitted. The control uses the same load and waiting period. Disable console weather changes and automatic end saves. Inventory and combat record one explicit F5 snapshot on each side for measurement. Neither the shared seed nor any session save changes.
5. [Measure the effect](../src/vibqa/probes.py). Check the delivered input logs and ten consecutive gameplay frames in the source cell immediately before the action, within 12 game units of the checkpoint. Door transitions require ten consecutive gameplay frames in the destination after the action. Reject an unexpected intervening cell. The door control must stay in the source with at least 60 continuous gameplay frames from the equivalent input time. The press is mapped to the shim's own clock. Key release may be polled late during a load.

   [H-225](issues/H-225/README.md) distinguishes the scheduled input from the first state that can reflect it. Retail input at `F` first affects a state at `F+1` or later. The shim can reflect it on the same tick. The probe records `first_post_frame` in the state log's clock (absolute Retail frame or shim world frame). A prior load can pause the shim script clock, so the probe looks up that clock in telemetry and measures the window in elapsed world frames. Missing or repeated trigger ticks in a clocked trace prevent verification.
6. Require distinct, clean, complete captures and a passing comparison gate for every pair. Each engine must satisfy the expected outcome independently. A missing input, a transition without Activate, or two engines failing in the same way all block promotion. A partial image or state match stays visible even when the specific interaction passes.

The permanent scenario includes the normal input script, its SHA-256, a content-addressed save in `scenarios/fixtures/` and a confirmed `scenarios/index.json` entry with the source session and turn. The promotion path refuses conflicting files or a duplicate name. Only the positive case enters routine sweeps. The controls stay in the investigation. Ordinary 60 Hz shim sweeps validate the fixture, delivered inputs and interaction outcome again. Tier-0 default selections skip these cases because they require physical input. A later checkout only needs the normal registry sync and the fixture.

## First verified scenario

On 15 December 2026, six source attempts yielded three eligible traces for two doors. Two independent attempts used the same door to The Sanctum, `NG_full_03_t01970` and `NG_v3_03_t02149`. The selected trigger came from `NG_full_03`, decision 153, turn 1972. The [permanent script](../scenarios/scripts/s_probe_cell_000226a2_00022282.txt) activates door `000226A2` from `00022288` and checks for sustained play in `00022282`.

```powershell
.\.venv\Scripts\python.exe -m vibqa.cli sweep --build-id 151 --shim --weather-sync --scenarios s_probe_cell_000226a2_00022282
```

| Interaction | Retail | Build 135 | Build 151 | Result |
| --- | --- | --- | --- | --- |
| Sanctum | 2/2 entered, 0/2 without input | 2/2, 0/2 | 2/2, 0/2 | Promoted. Shared sweep pairs R#9436 / V#9437 and R#9438 / V#9439 reproduced the transition. [G-122](issues/G-122/README.md) tracks the visible difference after entry. |
| Natural Caverns | 2/2 entered, 0/2 without input | 2/2, 0/2 | 2/2, 0/2 | Separate verification only. Both activation pairs on each build scored 99.99% visual and 100% state similarity. |

The second investigation selected `NG_v3_03_t01085`, decision 114, turn 1087, using the same six histories after promotion. In private workspace `23af97a5b13643bfbdc10f0cc0bb25cc`, R3 and R4 are activation runs paired with V7 and V5 on 135, V12 and V11 on 151. R2 and R1 are controls paired with V6 and V8, then V10 and V9. Both builds used the pinned Retail results. No second scenario was registered.

## Other interaction types

The [tutorial investigation report](reports/tutorial_interactions/README.md) records the search, trials, permanent scenarios and remaining differences. The same CLI runs these checks without quest markers or hand-authored targets.

- **Inventory transfers.** A delivered Activate opens a container or message. A linked model menu selection closes it with a single click. Require complete player item lists on both sides of the source interaction. Replay the bundled interaction with a short pause for menu animation, or omit both steps. Compare the signed count change for each affected base form in the starting save and a new `probe_after.ess`. Each expected change must be zero in the control. This covers acquisitions and consumption. It does not establish which side of the bundle caused each change or assert container ownership.
- **Dialogue.** Require a living, nonhostile NPC under the crosshair and an actual dialogue menu (1009) in the source trace. [Match the speaker](../src/vibqa/probe_dialogue.py) using the rendered name in an audited dialogue frame. A replay must open a sustained menu within 60 frames and show the same name with speech or topics and no normal HUD in at least two of three later captures. Both sides require complete telemetry. The omission must have no menu in the entry window and no matching dialogue in any shot. A later unrelated tutorial message is allowed. See [AI-35](issues/AI-35/README.md). This verifies conversation entry with a displayed name at the standard English 640 by 480 layout. It cannot distinguish two actors sharing a name, verify exact spoken lines or validate a branch choice.
- **Combat.** [Extract a bounded fight](../src/vibqa/play/combat_discovery.py) with a visible hostile, a delivered attack and a later observation confirming the same reference stayed dead. Reject unexplained earlier damage. Replay at most 550 frames and 240 events of motion, aim and attack. Remove just the attack button events in the control. Independently parse the same actor's life state in the initial save and after F5. Require a transition from alive to dying or dead (saved life state 1 or 2) with attacks and survival without them. An identical input timeline can produce different positions and hits. It cannot identify the cause of a difference.

[Save checks](../src/vibqa/probe_saves.py) support the observed version 0x7D player and actor layouts. Missing, unreadable or ambiguous records prevent verification. Post-action snapshots are archived separately from normal end-save comparisons. The physical event whitelist excludes console commands and text injection.

### Reading a skill book

Check [theft and bounty](issues/AI-222/README.md) alongside the skill gain and inventory. Items Stolen, Current Bounty and Largest Bounty must stay unchanged on reads and omissions. Each starting value must match across repeats and engines. Recheck the archived saves or capture a fresh golden if the report predates these measurements.

`play investigate --build-id 135 --compare-build-id 151 --kind skill_book --discover-only L5_terra_21 L5_terra_27` identifies [The Armorer's Challenge](issues/AI-101/README.md). The registered scenario remains in the candidate list and is skipped for selection. Discovery needs a stable book activation between two verified saves. An [owned book](issues/AI-220/README.md) is eligible when the live and displayed warnings agree. A red pick allows reading in place. Reject missing or inconsistent ownership evidence. Only a single base skill may rise by one. The level must stay the same. The menu must be closed with Exit, keeping the book in place.

A sample taken during the transition can miss the visible page. If so the case must borrow an actual Exit click from another audited trace of the same copy on the same executable and at the same resolution. Its source is recorded separately. A witness contributes no repetition to the activation. The paired replay still has to open the menu, close it, write a fresh save and verify the resulting rank and inventory. The omission control skips the entire interaction and requires unchanged ranks. Failure to measure the result prevents promotion.

The [second reading case](issues/AI-173/README.md) combines `L5_terra_91` and `L5_terra_87` on build 135. [Bounded settling](issues/AI-172/README.md) captured the pre-read save. Reading must increment Books Read, Skill Books Read, Skill Increases and only the governing attribute's skill credit by one. Require all four unchanged for omissions. Compare starting counts across repeats and engines. Older reports missing those measurements need their saved evidence rechecked before promotion.

An explicit second-build comparison also runs for a repeatable difference or replay variation. The original Retail captures stay pinned. Inventory repeats must agree on the actual counts for every tracked item, even when both fail. Such a case stays outside the registry. Inspect actor positions, timing and raw evidence before attributing a difference. Shared failures and incomplete evidence are inconclusive. Function-level coverage and a full all-scenario sweep remain separate checks.

### Updating a quest journal

`play investigate --build-id 135 --compare-build-id 151 --kind journal_update --discover-only L5_terra_69` finds the [painting inspection](issues/AI-161/README.md). Require an earned save facing the activator, a delivered activation, a quest update and one Continue click, then a fresh isolated save. Only one new entry may be prepended. Infer the quest, stage and entry ordinal from those saves. Both engines must save that exact addition after the interaction and preserve the prior entries for that quest on omission. The recorded source identifies the popup. Replay checks that a menu is open before the click and closed before saving. The registered probe covers a journal transition even when the inventory stays unchanged.

### Asking about a quest in dialogue

`play investigate --build-id 135 --compare-build-id 151 --kind journal_update --discover-only L5_terra_118` finds an [NPC agreement](issues/AI-207/README.md). Require a stationary speaker interaction, one observed topic selected with a verified cursor movement, a new notice and automatic closure. An earned save after leaving the conversation can identify a possible change. Replay excludes the departure. Capture the speaker before the click, wait through the recorded dialogue duration and check the entire saved journal and inventory. Each engine runs two repetitions of asking, two of leaving via Goodbye and two without opening dialogue. Only asking may add the expected entry. Both dialogue branches require the same speaker and click timing.

### Paying for a lesson

`play investigate --build-id 135 --compare-build-id 151 --kind training --discover-only L5_terra_76` checks the posted price against both saved gold counts. An initial visit to check the price may precede a single purchase. Discovery preserves the actual menu clicks, requires a return to gameplay and checks the next save for exactly one rank in the advertised skill. Class, level and all other base ranks and item counts must stay unchanged. The omission control requires unchanged gold and skill ranks. A dialogue line alone cannot verify training.

[General records](issues/AI-168/README.md) provide an independent check. Training Sessions and Skill Increases must each advance once. Omission leaves both unchanged. A historical result without these values needs a fresh read of the digest-matched saves before it can satisfy this check.

### Trading one item

Use `play investigate --build-id 135 --compare-build-id 151 --kind barter --discover-only L5_terra_112` to check [the ring sale](issues/AI-197/README.md). Require a verified checkpoint, optional Ready to put gear away, a living merchant and a sequence of five to ten measured clicks. The driver must accept one direct, priced purchase or sale, exit the shop and end dialogue. Check the quoted item and price, cursor destinations, complete live inventory and all saved changes. Reject bundles, quantity menus and an additional trade. An opened shop alone cannot establish a purchase.

Both engines replay the same timed input. Verify delivery starting with the first physical action, including Ready where present. Check menu timing, the return to gameplay and the new saved inventory. Require one unit of the item and the exact payment in opposite directions. Require unchanged inventory for each omission. Only the source recording proves the words on the confirmation button. The replay verdict tests the transaction.
