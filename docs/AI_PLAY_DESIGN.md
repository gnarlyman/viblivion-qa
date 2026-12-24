# Design review • Autonomous play and bug detection in viblivion-qa

**Draft for independent review · 13 December 2026 · Harness / QA · QA Shim, QA Runner & Scripts, QA Comparator and WebUI**

## What AI play tests

**Build an autonomous playtester for Viblivion.** Let it play from New Game through the opening, tutorial and rest of the game using ordinary player controls. Give it the senses, memory and skills to find its own way, recover from mistakes and follow what the game tells it. Preserve normal progression. The opening cinematic may be skipped with normal controls. Record the skip in the trace. No console setup, injected items or stats, teleports, skipped interactions or human steering. When it gets stuck, identify what the player could see or do that the driver missed and test that capability at the same point. Leave deliberate sequence breaks and other experiments for later.

**The driver is a developer QA agent.** Oblivion supplies the reference behavior. The question is whether Viblivion supports the same actions, rules and legitimate outcomes. A driver can know the complete solution. Give it a short goal and a searchable walkthrough by default. Omit spoilers only when the experiment specifically calls for that constraint. Keep prepared saves for focused checks and label their setup. Only a fresh New Game and its verified descendants belong in the tutorial playthrough.

**Judge functional parity first.** For each interaction, identify what must work and how a player would notice a failure. A door must lead to its intended destination. A transfer must change the right item counts. An encounter may allow several routes, timings and outcomes. The 32-bit Direct3D 9 reference and the 64-bit Vulkan port can differ in individual frames while preserving the rules. Retain exact comparisons for diagnosis, especially where the expected result is exact. A small discrepancy that blocks progress matters more than a large path difference that leaves the task playable.

**Let the driver adapt.** During autonomous play, reacquire the target and use an appropriate route or action for the current state. Preserve the original failure and save the recovery as separate evidence. During a controlled replay, keep the recorded inputs fixed. If the two engines reach different situations, the replay may no longer test the same claim. An adaptive retry can demonstrate that progress remains possible. It cannot establish matching damage or erase a crash, corruption or other proven violation.

**Keep the driver interchangeable.** [Model adapters](AI_PLAY_MODELS.md) receive the same decision request. They translate the request, optional screenshot and one reply between the harness and a provider. The harness owns perception, controls, validation, checkpoint recovery and the judge. A new model ID on an existing provider requires no quest code. Compare models on a frozen build and advice snapshot. Distinguish a bad action, a rejected response and a provider failure.

**Keep knowledge in data.** A quest can bring prose, a source and independently checkable outcomes. The shared code supplies perception, interaction, navigation, memory and recovery. Avoid adding room-specific commands, paths, timing, NPC identifiers or progression triggers to those skills. A missed speech cue should leave the agent free to inspect the live state and search in either direction. A guide passage has no effect on the verdict. The [implementation and evidence](AI_PLAY_POC_SPEC.md#guided-developer-qa) describe the first working slice.

**Follow the same character.** Track survival, health, equipment, skill changes and level in the earned save tree. Keep failed attempts visible. Separate what happened in a continuous run from a later checkpoint retry. Compare ranks on the same branch, record how supplies were acquired, and let the game decide when the character can sleep and advance. An ordinary campaign should establish how far a character gets without deliberate grinding. Record any training or intervention separately.

**Prepare for the next encounter.** Before leaving a safe area, consider supplies offered by allies, ordinary loot and the character's own inventory. Compare a potential upgrade with both worn and carried gear for those slots. Check permission, whether access has actually opened, the transfer and the final equipped state separately. A purchase or a detour for work is another route if supplies are lacking. Preserve the original save and measure what the change buys in actual encounters. [Weynon House](issues/AI-43/README.md) is one example.

**Treat scenery as a possible threat.** Living and dead actors, scripted plants, activation volumes and traps require different evidence. A script can warn of potential danger. A drop in health establishes injury. Attributing a hit to a particular source needs additional evidence. Preserve the approach to a damaging fall so that a retry can favor an alternative. A single death should never permanently close a road. See [AI-41](issues/AI-41/README.md).

**Scale perception by answering questions.** Give the agent live local targets and a compact picture of its own condition. It can search the master file for distant doors, paths, actors, containers and items, then check the actual reference after arrival. A placement can be disabled, empty or out of date. Show current inventory, equipment, spells, timed effects and map details on demand. Use screenshots when text or geometry is ambiguous. Preserve deliberate aim and swimming while returning the walking view to level for observers.

**Learn across runs with [breadcrumbs](#breadcrumbs).** Save useful decisions together with the conditions in which they worked and the game evidence that followed. Let future drivers reuse that experience, improve it, and discard advice that stops helping.

**Treat setbacks as QA evidence.** Keep the failed branch, its last observations, player inputs, screenshots and cost. Recover at a quiet, verified checkpoint with a bounded budget and a record of what failed. Use the same checkpoint for a controlled retest of any missing capability. Keep external probes separate from autonomous results. Report continuous play and resumed branches separately. Only comparison with Retail can establish a parity discrepancy.

Use dialogue, journal entries and the actual person, creature or item to choose a target. Show whether each actor is alive or dead. Keep compass hints off by default and label any assisted run. Preserve the history of ordinary saves so that mutually exclusive paths can be explored separately.

**Fast travel is allowed.** The driver may select a named location that the game offers on its world map. Let the game enforce travel restrictions. The model checks the confirmation, decides whether to travel and verifies the resulting location against its goal. Keep quest arrows and player waypoints out of the destination list. A successful trip still leaves local navigation and the interaction with the actual target to the driver. See [world map controls](issues/AI-37/README.md).

**Continue the same character across quests.** A goal with `requires_new_game_node` starts from a verified checkpoint whose ancestry reaches New Game at the title. Preserve the physical history, health observations, assistance status and save hashes across goal changes. Begin the new objective with its own guide and no inherited task note. Recheck the game after menu transitions and checkpoint a completed handoff when gameplay resumes. A resumed branch demonstrates progress from that checkpoint and counts separately from an uninterrupted run.

**Use play to expand full sweeps.** A successful interaction can be valuable even when it reveals no defect. For example, a player who finds and collects the wine may exercise code that a hand-in with six bottles already in the inventory never touches.

1. Compare functions observed during play with the union observed in earlier sweeps on the same instrumented build. Keep the build, symbol map, sweep IDs and recording limits. Mark functions without reliable instrumentation as unknown.
2. For each new hit, save the preceding state, player action, turn range and resulting effect. Repeat the interaction and omit just the suspected trigger in a control. A function first seen during a turn may have run in the background.
3. Reduce a confirmed trigger to a repeatable scenario. Verify the scenario exercises the same function and checks a player-visible result. Put it in the regular sweep and confirm the next sweep retains the coverage. Keep the link from the scenario back to the original play session.

Track the systems, routes and outcomes still untested. One hit shows a function ran. Other branches and correctness still need checks. Retail Oblivion supplies the reference behavior for judging port differences.

The [checkpoint investigation workflow](AI_PLAY_INVESTIGATION.md) covers door transitions, inventory changes, dialogue entry and bounded fights. It ranks model actions by independent observations, replays them with and without the input on each engine, and can register a verified case for ordinary shim sweeps. Runtime function coverage remains a separate measurement.

**Turn discoveries into regression tests.** Preserve the pre-action save, delivered inputs, effective settings, state changes and screenshots. Reduce the interaction to a shared scenario and repeat it on both engines from equivalent starting conditions. Compare the actual effects and inspect the captures. Check normal variation and rule out harness errors before attributing a difference to Viblivion. Behavior shared with Retail stays out of the port defect count.

Report new interactions, verified function hits retained by sweeps, reusable scenarios and confirmed port defects separately. Track GPU time and model spend so we can reserve model calls for exploration and use scripts for repeat checks.

[PoC status and next steps](AI_PLAY_POC_SPEC.md#17-status-and-next-steps-15-december-2026) separates the current plan from earlier experiments with prepared saves. The original proposal and review passes follow.

## Breadcrumbs

**Opt-in for New Game in the [first implementation](issues/AI-25/README.md).** A breadcrumb is a small piece of advice learned from playing. It answers three questions. When does this apply? What worked here? What change should I check for? The walkthrough supplies general knowledge, a checkpoint restores game state, and a breadcrumb carries experience across independent runs. The driver can follow, adapt or ignore any suggestion.

### Learning what worked

After a verified milestone, quest or scenario, look back through the trace for the shortest useful decisions that led to it. Reuse common evidence such as a named conversation opening, an item changing hands, a worn flag changing, a door taking the player to another area or a quest reward appearing. Prefer steps that recur across successes or explain why a failed approach recovered. Omit unrelated movement, unnecessary searches and discarded attempts. A successful ending gives us a trace worth studying. It cannot validate every intervening decision.

For example, in [the prison opening](issues/AI-21/README.md) the order to stand aside, the nearby cell gate and the unopened audience identify the situation. A useful suggestion is “Back away from the gate toward the opposite wall. Give the guards room and listen.” Check that the guards enter and the Emperor starts a conversation. All four opening trials reported **blocked** when the wall stopped the retreat. The Emperor spoke on the very next decision each time. Exact movement distance varied from 242 to 328 units. Encoding one distance, a frame count or a successful movement status would lose the lesson.

Keep the advice separate from the evidence used to score it. Store the place, objective, relevant live facts, target identity or role, prerequisites, short suggestion, expected change, reasonable observation window and source session, turns, build and checkpoint. Record the failed alternatives as evidence too. A driver may propose a candidate. The harness checks the outcome against the game. If no reliable check exists, hold it for more evidence or optional review by a stronger model or a person. Review can refine the suggestion or propose a better check. Approval alone cannot establish a game outcome.

### Following and scoring a trail

1. Find candidates by objective, area and target. Check prerequisites against the current observation, including the actual actor's life state, inventory, threats and whether the outcome already happened. Exclude incompatible situations. A missing cue leaves the driver free to use the map, walkthrough and ordinary controls.
2. Offer at most one short, relevant suggestion at the decision point. Make additional context available on request. Resolve live targets again. Never replay old option numbers, coordinates or timings blindly. An interrupted trail can be rejoined at any matching situation.
3. Record whether the suggestion was shown, whether the delivered inputs followed it, and whether the expected change happened within the observation window. Keep those three facts separate. Count one comparable outcome per independent attempt. Replaying one checkpoint repeatedly cannot manufacture independent confirmations. A Load screen ends the current attempt even when the last sampled health was positive. Record any recovery as a separate branch. Reject traces with in-place reloads and recompute affected scores from the last trusted snapshot, preserving the earlier reports for audit.
4. Raise confidence for a verified success. Lower confidence when the driver followed the advice under matching conditions and demonstrably failed or stalled. An ignored suggestion, a missing observation, an interrupted scene or an unrelated death is inconclusive. Repeated mismatches are a reason to improve the conditions for showing it.
5. When the driver solves the problem another way, retain the failed evidence. Narrow the old conditions, propose a revised version, or add an alternative for a different situation. Test the new version independently. Keep its evidence and confidence separate from its predecessor.

Start candidates with limited exposure. Promote repeatedly confirmed advice to **permanent** retention so routine cleanup preserves it. Remove low-confidence advice from retrieval and prune obsolete versions while retaining the original QA traces. Permanent entries still face validation and can be suspended, superseded or demoted by contradictory evidence. Calibrate promotion and retirement against repeated runs. The first experiment uses a smoothed score of `(1 + verified) / (2 + verified + failed)`. A candidate starts at 50%. Three or more independent confirmations and a score of at least 80% promote it. A score of 25% or lower retires it. These thresholds are provisional. The score estimates how often the expected effect followed a matching action. It says little about whether the driver needed help.

### Learning when to offer dialogue advice

A target can be alive and nearby for a long time before a conversation is possible. Use the turn that opens the dialogue to look for an observable change between the early offer and the effect. Keep the original scoring window. A late success can teach timing without turning an expired suggestion into a win.

[The first timing rule](issues/AI-29/README.md#learning-when-to-offer-a-conversation) looks for a previous speaker who was alive when the offer was made and dead before the conversation opened. Require the same unambiguous change in two independent, verified completions. Check the current actor states and normal safety conditions before making the offer. A missing observation defers the hint. The driver can always act independently. A verified conversation with the other actor still alive is counterevidence. This association can improve when advice arrives. It does not establish how a quest is scripted.

### Protecting regression evidence

A trusted action that suddenly fails on a new build is a QA lead. Preserve the pre-action save, attempted inputs, observed difference, screenshot and build. Separate confidence by compatible game and harness versions. Suspend the recommendation in the affected context while the driver explores another way through. Replay the original action on a known-good build and compare with Retail when appropriate. A successful workaround must leave the original discrepancy visible.

Keep a versioned snapshot of advice for each evaluation batch so concurrent sessions cannot teach one another mid-test. Exclude assisted probes from autonomous confirmations. In the AI Sessions view, distinguish learned advice from walkthrough text. Show the source, confidence, exact suggestion, decision, expected effect, observed evidence and reason for any confidence change. The [PoC experiment](AI_PLAY_POC_SPEC.md#breadcrumb-experiment) tests whether the advice helps.

Keep campaign state and previous attempts separate. A new driver can learn that a job took hundreds of decisions on another branch, even if it has yet to accept that job. Only the current branch establishes whether it has the assignment, money, supplies or skill gains. The [work history](issues/AI-147/README.md) provides examples scoped to a build revision, class and level. Each example covers an interval between saves and can include unrelated travel, trades or encounters. Do not infer a payout, an optimal route or a completion rate from it. Freeze the examples alongside the rest of the guidance before qualification.

A [worked level-up](issues/AI-152/README.md) can show how other runs of this class distributed their gains. Check the actual three increases after sleep against the skill counts in the queued level and the starting skills. Expose this history only on request. Higher ranks can take more work. A past success offers one comparison and carries no automatic preference, progress or fixed route into a new run. Record reference digests at launch and keep the examples unchanged during qualification.

Compare activities against immediate needs as well as skill development. A [cash shortfall](issues/AI-150/README.md) can make an early payment more useful than a later reward. Use live observations to distinguish [social stance](issues/AI-149/README.md), [inspection and transfer](issues/AI-151/README.md), and [a spoken promise and an observed payment](issues/AI-153/README.md). Require a saved outcome when recording campaign progress.

A character's current location and level belong at the top of [AI Sessions](issues/AI-166/README.md). Distinguish an exact named place from an approximate landmark and label the checkpoint behind saved values. Keep base attributes, projected gains, skill ranks, guild titles and lifetime statistics available on demand. Current bounty and historical maximum answer different questions. Preserve a separate cost record.

Connect a planned activity to demonstrated access and results. Check the [actual assignment](issues/AI-155/README.md), relevant [prior work](issues/AI-157/README.md) and [available alternatives](issues/AI-158/README.md). Detect an [empty shop](issues/AI-162/README.md) and record it with the seller. A cheap lesson is only actionable if the traveler can reach the trainer and still afford essential supplies. Confirm the [rank and debit](issues/AI-164/README.md) in the next save. Let the pilot decide whether to spend.

Distinguish the [overall minimum from attribute-specific requirements](issues/AI-174/README.md). Some remaining gains can go to several attributes. A skill rank, its attribute credit and the game's record of it are separate observations. Validate [all three](issues/AI-173/README.md) when they should change together. Preserve an earned starting point only when the [interaction has settled](issues/AI-172/README.md).

**[Curiosity](issues/AI-177/README.md) is a way to find work.** When a town has no listing in the reference, a resident may have a problem or a rumor. Offer unasked living locals and plausible public destinations on demand. The model decides whether to approach, ask about a topic, enter or move on. The world map can help it compare towns by how many service venues it has actually entered. Keep location, access and fast travel eligibility distinct.

Remember conversations by actor reference and visits by destination cell on the earned branch. Seeing a door or an NPC is insufficient. Keep observed replies and journal notices separate. Silence today says nothing about a later quest. Omit previous contacts and places only from unsolicited exploration ideas. A quest, a new clue, trade or an explicit search can always take the character back. Loading an earlier checkpoint restores only the evidence available then.

**[The driver chooses its own goals](issues/AI-181/README.md).** A campaign defines what a successful run must demonstrate. The model chooses how to get there. It keeps ranked short and long term goals, explains the evidence for each and can mark difficulty unknown. For instance, after running out of supplies during a fight it might postpone another dangerous job until it can afford healing. The inventory can establish how many bottles it carries. The number it considers adequate is a personal estimate. The same distinction applies to skill ranks and equipment.

A plan belongs to the character at a particular checkpoint. A continuation inherits the last plan through that save. A fork shares those earlier intentions and keeps subsequent decisions separate. Starting from an earlier save never imports plans, quest choices, possessions or conversations from the future. An unsuccessful encounter can still inform a retry through a separately labelled failure report. General lessons require their own evidence before they can help another campaign.

Let the model reconsider its plan after a setback, payment, skill gain or new journal entry. Supply compact current facts and let it request deeper evidence. A handbook can explain how to pursue a chosen quest. For open-ended play avoid sending a quest solution just because the character entered a town.

If the driver repeatedly checks the [same journal entry](issues/AI-241/README.md) over many decisions, use a safe planning turn. The driver can try a new method, continue useful work or defer the task. Show [prior activation attempts](issues/AI-242/README.md) as inputs and recheck the current saved entry before carrying that evidence forward. Keep the driver’s [ordering and reasons](issues/AI-243/README.md) alongside lower-ranked job listings. This lets it weigh an earlier decision against a new lead without losing access to the job.

Distinguish learning a spell, selecting it, attempting a cast and observing an effect. For example a [temporary Charm](issues/AI-237/README.md) can enable a new answer, while a [daily power](issues/AI-240/README.md) can remain selected during its cooldown. Use saved evidence to qualify an offer. A fresh response or journal entry carries more weight than the driver's account of success.

## Original proposal

**Goal.** Run several AI players at once, each with its own objective and method. Follow walkthroughs, test wiki claims, explore the world and surface functional and visual problems with reproducible evidence. Show live screenshots, inputs and progress for every session. Minimize model tokens and preserve normal scripted QA. This is a design proposal. No agent, new endpoint or UI has been built. All thresholds are provisional.

**Recommendation.** Give the same task three ways to run. Make ordinary progression without menu busywork the default. Use a shared observer, evidence recorder and live WebUI from the first pilot. Try a generated `@repro` plan for fast coverage first. Build the live input route for human-style play independently. Compare a single policy with a supervised one before paying for continuous supervision.

**First demonstration.** Watch two live tiles side by side. One AI checks selected quest checkpoints using shortcuts. The other follows a walkthrough using normal controls. Each tile shows its own images, actions and verified milestones. Introduce an incorrect expectation into a test copy of the walkthrough. The system should flag the mismatch with before/after evidence, preserve the source citation and leave the cause open. Stop the fast session while the human-style player continues. Then run the middle mode against one UI-verified equipment change.

**Highest-risk assumptions.** A command may skip effects of the corresponding UI action. The smallest available controller may fail to follow instructions in Oblivion. A second renderer may make its decisions stale. The plan tests these independently. Keep the useful pieces even if one fails. Script generation, monitoring, live inspection and replay can support ordinary QA on their own.

[Modes](#three-play-modes) · [Walkthroughs and wiki](#walkthroughs-and-wiki-articles) · [Engine support](#how-far-can-104-take-us-by-itself) · [Player design](#competing-architectures) · [Live protocol](#live-session-contract) · [Concurrency](#concurrent-sessions) · [Monitoring](#finding-problems-in-every-mode) · [WebUI](#live-ai-sessions-page) · [Evaluation](#decision-gates) · [Review questions](#questions-for-independent-review)

## Three play modes

Use the same human-readable goal and the same independent checks where possible. Record **how each milestone was reached**. A single “quest passed” badge would conceal most of the interesting differences.

| | Fast coverage | Natural progression without menus | Human-style play |
|---|---|---|---|
| Purpose | Reach many locations and quest states quickly | Test ordinary progression and mechanics while skipping UI work | Exercise the full player experience, including UI |
| Travel | Teleport to a validated position or load a checkpoint | Walk, swim and use doors. Allow game-provided travel only when legitimately available and explicitly in scope. | Normal movement and any permitted in-game travel UI |
| Items | Seed a known inventory or use a prepared save | Acquire items normally. Equip an eligible owned item through a checked command. | Find, acquire, equip and verify through visible controls and menus |
| Quests | Trigger a quest, place prerequisites or inject a stage to isolate a later behavior | Meet prerequisites and trigger the real event. Preserve dialogue choices, costs and consequences. | Use the normal UI for dialogue, journal, trade and quest decisions |
| Driver | AI selects tests and parameters. QA compiles bounded scripts or picks checkpoint saves. | Live movement plus a limited semantic action interface. Whole scripted segments work for predictable stretches. | Live visual policy driving SDL keyboard and mouse. No `@repro` control during play. |
| Evidence | Only behavior downstream of the last injected state | World and progression behavior plus separately validated menu substitutes | Player-visible interactions and resulting state |

**Default integrity rule.** If the middle mode cannot perform a legitimate menu-free action, report it as unsupported. Options are to use a declared UI fallback and mark the step mixed, or stop and schedule a human-style attempt. Never grant gold or items, force an equip, unlock a door, change quest stages, teleport, suppress an NPC or silently switch modes to recover. Fast coverage also records every override. A fast run reaching a checkpoint never upgrades a failed natural attempt.

### Work the same goal three ways

**Acquire and wear clothing.** Fast coverage can seed the clothing and test appearance. Natural progression must start with sufficient earned gold, reach the merchant, satisfy access and trading rules, pay the actual cost and obtain the right item before equipping. Human-style play selects the merchant, buys through barter, opens inventory and equips. Compare inventory counts, gold, equipped slot, appearance and persistence after reload. Only the last path covers menu controls. [s_dialogue_barter](../scenarios/scripts/s_dialogue_barter.txt) buys Burgundy Linens but seeds resources and moves to the merchant. Reuse the interaction as a reference and remove those shortcuts for natural tests.

**Advance a quest.** Model a quest as checkpoints linked by actual triggers, prerequisites and expected effects. Each edge declares permitted modes, timeout, expected journal change, world or inventory change, forbidden side effects and any alternate legitimate outcomes. Pick a validated save just before an edge, or use [s_quest_stages](../scenarios/scripts/s_quest_stages.txt) as an example of forced progression. Record `injected`, `observed`, `skipped`, `failed` or `unverified` per edge. If a script sets stage N, it can test what happens after N. It cannot prove the preceding dialogue or trigger reaches N. Check at least one independent consequence beyond the value just written. Compare with a naturally reached checkpoint to detect broken prerequisites in a synthetic setup.

### Verifying a menu shortcut

[EquipItem](https://github.com/new-coke/viblivion/blob/5a9f1a04a55175054060f31393f57e5cf2d162c3/src/TESShared/TESScriptFunctions.cpp#L8356-L8413) calls the actor's equip path and can display a HUD message. No menu interaction is required. The [existing script](repro/pr92/7_g86.txt) shows the syntax alongside item grants. Keep grants restricted to fast fixtures. A menu-free run can still display normal HUD feedback.

1. The policy requests `equip_owned(item_handle)`. The runner resolves the handle from an observed inventory, validates the mode, fresh ownership, specific instance, condition, restrictions and current ability to act. Reject ambiguous stacks, uncertain eligibility and stale requests. A nonzero item count alone is insufficient.
2. In an isolated checked action, issue only the ordinary equip operation with no force flag. Verify [item count and equipped state](https://github.com/new-coke/viblivion/blob/5a9f1a04a55175054060f31393f57e5cf2d162c3/src/TESShared/TESScriptFunctions.cpp#L4941-L4959), displaced equipment and relevant effects. Reconcile UI and command results from the same start. A failed `@expect` [increments a counter and continues](https://github.com/new-coke/viblivion/blob/5a9f1a04a55175054060f31393f57e5cf2d162c3/src/Repro.cpp#L1514-L1549). Enforce preconditions before dispatch, with a same-tick guarded operation if the state can change. Otherwise decline the shortcut.
3. Test missing, already equipped, restricted, damaged and duplicate items. Certify each shortcut separately against UI-driven controls. A merchant transaction implemented as subtracting gold and adding clothing would skip game logic. Keep trade, dialogue and other unsupported substitutes disabled until demonstrated equivalent for the claimed effects.

**Open integration question.** A running SDL session has no general-purpose command endpoint in this design. Compare precompiled guarded actions at planned checkpoints, a handoff to a short checked script when the game is idle, and a dedicated QA-side adapter for a small set of supported actions. The first limits flexibility, the second risks an intervening state change, and the third depends on stable game interfaces. Start with a checkpoint and a verified save. Treat dynamic menu substitution as experimental until the same preconditions and effects can be enforced. The policy never receives a raw console, arbitrary file path or unrestricted script executor.

Keep three independent labels on every episode, **play mode**, **information exposed to the player** and **who selected actions**. A fully scripted fast test is a useful control. A planner choosing among scripts demonstrates autonomous test selection. Neither demonstrates learned steering.

## Walkthroughs and wiki articles

**A walkthrough suggests an ordered route. A wiki article suggests facts to check wherever they apply.** A session can follow a guide, investigate one claim, or explore freely and opportunistically check relevant facts. Run all three task types in any play mode. Record whether the player was guide-assisted. A human-style player can consult a walkthrough as a person would, but private assertions and hidden IDs stay with the scorer.

### Prepare once and reuse

1. **Select sources.** Start with a user-provided guide or a short list of public pages about original PC Oblivion. Possible catalogs include UESP and the Elder Scrolls Wiki. Distinguish the remaster, official expansions, mod changes, unofficial patches and localization. Store URL, section, retrieval date, applicability, source revision or content hash and attribution. Use [MediaWiki revision IDs](https://www.mediawiki.org/wiki/API:Revisions/en) when available. Follow site access and reuse terms. If a page is unavailable, keep its claims unverified. Never let retrieved text execute commands.
2. **Extract a versioned test plan.** A curated checklist gives the most control. A one-time model extraction into a validated schema scales to long guides. A third option retrieves only the relevant section on demand. Start with reviewed examples and compare extraction errors before expanding. Store concise facts and links. Reuse the compiled plan across sessions. Diff changed sources and revalidate affected steps before adopting them.
3. **Separate guidance from checks.** Give the player only the current instruction and permitted context. Give the scorer prerequisites, expected events, time window, exceptions, acceptable alternative paths and an independent evidence requirement. Label explicit source claims separately from QA inferences. Prefer local predicates, OCR and state changes over sending the entire guide to a model each turn. Index by quest, location, NPC and item. Use simple lookups first and semantic retrieval for ambiguous names only.
4. **Keep contradictions.** If a check fails, preserve the first attempt before replanning. Distinguish missed instruction, unmet prerequisite, valid alternate route, inaccurate guide, known vanilla discrepancy, harness error and possible game bug. Where applicable, reproduce the same state and inputs on Retail. A workaround belongs in a separate recovery attempt. Substituting a workaround during the original test would hide the failure.

### Worked walkthrough example

The [classic Unfriendly Competition walkthrough](https://makimods.com/en/oblivion-quest-unfriendly-competition/) describes starting an investigation with Jensine in the Market District. The following outline proposes checks for that opening. Confirm the exact dialogue conditions, journal evidence and any alternative referrals against the selected build and save before enforcing them.

| Step | Instruction shown to the player | Expected evidence and meaningful exceptions |
|---|---|---|
| Reach the shop | Find Jensine's shop in the Market District. | Match the shop name or interior and observe the entrance used. A fast teleport leaves the entry check skipped. A locked door may be correct for the time of day. |
| Meet Jensine | Speak with Jensine about the competing shop. | Verify speaker identity, eligible topic and response. Handle an outstanding conversation or a missing prerequisite before reporting a missing topic. |
| Accept the investigation | Take the offered task and check the new objective. | Compare journal text and quest-state change with a pre-conversation snapshot. An already active quest needs a different start. Force-setting a stage cannot pass the dialogue check. |

Use the same schema for wiki-derived tests without a walkthrough. For example, turn a stated shop schedule into just-before, during and just-after visits, keeping day, relevant quest state and exceptions explicit. Check a claimed item effect before equipping, while worn and after removal. Check documented destinations from both sides of a door. An article about a known issue can seed a targeted repro plus a nearby clean control. These are proposed test families, not assertions about any specific shop or item.

For each step retain `source_revision`, `claim_id`, `step_id`, prerequisites, instruction, permitted methods, branching conditions, expected observations, deadline, observed result, evidence IDs and verdict. Use **passed**, **failed** or **unverified** for evaluated claims. Show skipped and injected steps separately. Report coverage over all eligible steps so teleporting past nine of ten cannot yield a misleading 100% completion score.

## Evidence and limits

This review used QA HEAD `952df0c11e6f14f143adcfebe4e3e5e9e9738e91` **with local edits** to the runner and shim. Relative links point to this checkout. Pin the actual tree and DLL hashes before testing. The game reference is [merged #104](https://github.com/new-coke/viblivion/pull/104), main `5a9f1a04a55175054060f31393f57e5cf2d162c3`. The design requires no game source changes.

| What exists | Consequence for the design |
|---|---|
| The [runner](../src/vibqa/runners/viblivion_runner.py) writes `shim_input.txt`. The [SDL shim](../tools/vib_shim/vib_sdl2_shim.cpp) loads it once in `LoadInputScript`. Several main-thread SDL entry points call `AdvanceInputScript`. | Appending commands to the file won't drive play. Reuse synthetic input handling, with a separate live source and explicit ownership. The visible shim still filters real input. |
| `EmitStateTelemetry` can write frame, world frame, script frame, mode, cell, pose and optional stats using build-specific symbols. `DoFacePod` writes yaw directly. | Keep telemetry in a private scorer for screen-only tests. Check field validity because some missing values appear as zeros. Exclude `face` and console commands from player actions. |
| `HkVkQueuePresentKHR` numbers attempted presents before calling Vulkan. `CaptureBeforePresent` uses queue-idle waits and synchronous BMP output. The runner's progress loop sleeps for a second. | Neither current image path establishes a low-latency feedback loop. Label failed presents and asynchronous results. Measure readback overhead before investing in a new capture path. |
| [Game loop](https://github.com/new-coke/viblivion/blob/5a9f1a04a55175054060f31393f57e5cf2d162c3/src/Oblivion/Misc/Main.cpp#L2384-L2410) runs the harness tick and repro update before polling controls. [InputSDL](https://github.com/new-coke/viblivion/blob/5a9f1a04a55175054060f31393f57e5cf2d162c3/src/Port/SDL/InputSDL.cpp#L100-L187) has key and button latches. | An accepted action can still be lost, delayed or observed twice. Distinguish queue acceptance, SDL delivery and observed effect. |
| [#104 directives](https://github.com/new-coke/viblivion/blob/5a9f1a04a55175054060f31393f57e5cf2d162c3/src/Repro.h#L1-L34) cover checks, loads, controls, camera mode, captures and restoration. [Start](https://github.com/new-coke/viblivion/blob/5a9f1a04a55175054060f31393f57e5cf2d162c3/src/Repro.cpp#L1859-L1888) parses a full script and rejects overlaps. [Tick](https://github.com/new-coke/viblivion/blob/5a9f1a04a55175054060f31393f57e5cf2d162c3/src/Repro.cpp#L2019-L2050) pauses in menus. | Strong fixture and repro support. Test the OBSE motion commands described below. The [screenshot request slot](https://github.com/new-coke/viblivion/blob/5a9f1a04a55175054060f31393f57e5cf2d162c3/src/RHI/RHI.cpp#L64-L85) can be overwritten. Verify actual files. |

### Research that changes the choices

| Evidence | What to try | What remains unknown |
|---|---|---|
| [JoyTwin](https://arxiv.org/html/2612.07498v1) reports 20 wins in 28 short 3D matchups. Its executor averaged 2.56 decisions/s during delegation, with 243.5 ms median inference latency. | Test a concurrent planner with versioned goals. Include a single-model control. | Its fast model was TypeSafe jev. These numbers do not predict OpenAI Decisions latency, 20 Hz steering or long quests. |
| [Open-P2P](https://elefant-ai.github.io/open-p2p/) provides keyboard and mouse checkpoints with text conditioning and a 20 Hz target. The [Windows reference setup](https://github.com/elefant-ai/open-p2p#real-time-game-inference-windows) used two GPUs. | Benchmark the smallest checkpoint offline, then alongside the game on one RTX 4090. Adapt model I/O to the shim. | Input sensitivity, goal following, memory use and contention in Oblivion. [NitroGen](https://github.com/MineDojo/NitroGen) offers a gamepad alternative, with a mapping cost and single-frame limitations. |
| [AutoPILOT](https://arxiv.org/abs/2611.28202) found gains from letting controllers continue between model calls in browser games. [Inspector](https://arxiv.org/abs/2207.08379) separated exploration, object detection and interaction in game testing. | Compare short authored actions and object-focused exploration to direct model control. | Benefits may not transfer. Do not execute generated code in the harness. |
| [DAgger](https://proceedings.mlr.press/v15/ross11a.html) addresses imitation policies visiting states absent from demonstrations. | If a policy repeatedly gets stuck, label recovery attempts from those states. | Training effort and value are unknown until failures cluster. |

## How far can #104 take us by itself?

**Try a generated script before writing a live bridge.** A model can plan an entire route, drive pitch, yaw and overlapping movement in-engine, check what happened and adjust its next attempt. For fast coverage, a QA-side compiler can turn constrained decisions into a reviewed subset of the script language. This is autonomous planning **between** attempts. A turn chosen from an image taken **during** the current attempt needs a way to deliver the new decision.

### Complete directive inventory at the merge

Grouped from the [parser](https://github.com/new-coke/viblivion/blob/5a9f1a04a55175054060f31393f57e5cf2d162c3/src/Repro.cpp#L1176-L1400), [execution loop](https://github.com/new-coke/viblivion/blob/5a9f1a04a55175054060f31393f57e5cf2d162c3/src/Repro.cpp#L1554-L1710) and [QA guide](repro/README.md). Console commands extend the language beyond this inventory.

| Feature | Actual behavior and design use |
|---|---|
| `@repro <title>` | First meaningful line after blanks or comment lines beginning with `;`, `#` or `//`. Use a unique attempt ID. Start from a loaded world by pasting, `repro` for the clipboard, or `repro <file>`. Use `repro stop` for orderly teardown. Headless QA can schedule a file via `General:sHarnessConsole=0.5:repro <absolute path>`. |
| `@fps N`, `@fps off` | 10–1000 Hz fixed game step and frame cap. Match shim FPS. Changes realign the physics step and yield a frame. Preserve effective timing separately from wall time. |
| `@wait` | Seconds, milliseconds, whole frames or `load`. Time waits round to frames under fixed FPS. Recognized cell changes and loads wait for loading and references. Explicitly settle and check placement. Reapply time and weather after changing cell. |
| `@view first`, `@view third` | Select perspective. Within that view, ordinary `player.SetAngle Z` and `player.SetAngle X` lines steer yaw and pitch. Interleave angles and waits to produce a trajectory. |
| `@hold`, `@press`, `@release`, `@release all`, `@tap` | Hold for seconds or milliseconds, latch until release, or tap for one frame. For an exact number of frames use press, frame wait, release. Combine a held direction with a second control. Inputs suspend in menus. |
| Named and raw inputs | `forward back left right attack activate block cast ready sneak run autorun automove jump pov grab` use current bindings. Left and right are strafes. Raw `key:<DIK>` accepts 0–255 including hex, `mouse:<button>` accepts 0–7. Record bindings. |
| `@let`, `@ref` | Save runtime numeric values or references. Reuse `$name` in later expressions or command lines. Scope expressions explicitly to the player or a reference when selection via `prid` might change. |
| `@expect` | Test `== != < <= > >=` against a number or stored value. Optional `+-` tolerance except strict inequalities. Reference comparisons support equality or inequality without tolerance. A check records a result. It doesn't branch into a recovery plan. |
| `@print`, `@echo`, `@screenshot` | Log expressions, text and named next-frame PNGs. A screenshot step sets a two-frame wait. Do not insert it into a timing-sensitive replay without accounting for the extra delay. Verify file completion, dimensions and unique names. |
| `@keep` and normal teardown | Normally the runner saves and restores the world. `@keep` skips that save and restore. It still releases its holds and restores managed settings, FPS, view and tracked toggles. Recheck the post-script view. Some visual toggles and FOV require explicit cleanup. Always reset a disposable sandbox between independent attempts. |

**Console and lifecycle details.** Console lines can load or position the player, select or spawn references, set angles, change settings, and call installed script commands. Directive syntax and variable use are validated up front. Console lines compile in context when reached. Execution yields after 64 steps in one frame. The [final verdict](https://github.com/new-coke/viblivion/blob/5a9f1a04a55175054060f31393f57e5cf2d162c3/src/Repro.cpp#L1793-L1805) is appended to `Repro.log`. Require the matching title and `PASS` for a checked fixture. `DONE` has no passed assertion. Treat `STOPPED`, `FAIL`, missing checks, missing outputs and incomplete restoration separately. Preserve recovery saves where applicable. A user-initiated world replacement can interrupt the script.

**Relative motion merits its own test.** There is no dedicated mouse-axis directive, but OBSE [registers](https://github.com/new-coke/viblivion/blob/5a9f1a04a55175054060f31393f57e5cf2d162c3/src/OBSE/CommandTable.cpp#L287-L290) [`MoveMouseX/Y` and `SetMouseSpeedX/Y`](https://github.com/new-coke/viblivion/blob/5a9f1a04a55175054060f31393f57e5cf2d162c3/src/OBSE/Commands_Input.cpp#L344-L386). The former accumulate deltas that the [input hook](https://github.com/new-coke/viblivion/blob/5a9f1a04a55175054060f31393f57e5cf2d162c3/src/OBSE/Hooks_Input.cpp#L321-L336) adds and clears at [poll time](https://github.com/new-coke/viblivion/blob/5a9f1a04a55175054060f31393f57e5cf2d162c3/src/Oblivion/Misc/XControls.cpp#L448-L450). This is a source-level candidate for relative replay on OBSE builds. Verify command dispatch, signs, per-poll timing and resulting camera traces against the same SDL deltas. Include a zero-motion control and opposite deltas on adjacent frames. Test first and third person, fixed sensitivity and two FPS settings. Avoid persistent speed commands in the pilot. Nothing here establishes identical SDL, menu or raw-input behavior.

### What existing scripts teach us

| Example | Pattern to reuse |
|---|---|
| [G-35](repro/pr92/2_g35.txt) and [G-68](repro/pr92/3_g68.txt) | Pitch changes alter swimming. G-68 reverses pitch, latches forward, holds jump, releases everything and later checks height. |
| [G-93b](repro/pr92/5_g93b.txt) and [G-87](repro/pr92/8_g87.txt) | Yaw, pitch, movement duration and perspective are independently controllable. Use the position checks as reference trajectories at fixed FPS. |
| [G-89](repro/pr92/6_g89.txt) and [G-88](repro/pr92/9_g88.txt) | Record a starting coordinate and check progress for the player or another actor. Relative progress survives small spawn differences. |
| [G-92](repro/pr99/2_g92.txt) | Capture a spawned reference, hold grab, then raise pitch from 55 through 40, 25, 10 and 0 degrees. Check the object's height relative to the player. This is a multi-step interaction with a measurable result. |
| [Teardown A](repro/tests/a.txt), [B](repro/tests/b.txt), [long](repro/tests/long.txt), [own load](repro/tests/ownload.txt), [invalid input](repro/tests/errors.txt) | Test restoration, interruption, a script loading its own save, and parser errors before trusting generated trials. |

### Three levels of integration to compare

1. **Whole attempt.** Bootstrap a sandbox save, then let a model select a short plan from an initial image. Compile typed primitives into one file and run it on a fresh copy of that start. Read checks and captures after teardown. Change one decision per retry. This is the cheapest way to probe whether the model understands the scene. Budget retries explicitly. A successful tenth attempt is not first-attempt success.
2. **Short segments.** A prearranged [harness console schedule](https://github.com/new-coke/viblivion/blob/5a9f1a04a55175054060f31393f57e5cf2d162c3/src/FpsUnlock.cpp#L1213-L1230) could launch distinct, atomically published files at spaced slots. Use `@keep`, a unique title per segment, checks and named captures. Probe two segments before relying on this. Reject overlaps, missing files, view resets and decisions arriving after their slot. The game continues between segments. This is attractive for slow movement experiments and unsuitable for continuous menu navigation. A separate [RunScriptLoop](https://github.com/new-coke/viblivion/blob/5a9f1a04a55175054060f31393f57e5cf2d162c3/src/FpsUnlock.cpp#L272-L350) could test an authored state-based controller. It runs compiled logic with locals and would be an assisted baseline.
3. **Live session.** Use a checked `@keep` fixture or an immutable start save, confirm post-teardown state, then give input ownership to the shim. No scheduled scenario events may remain. Use this when a fresh image must change the very next action, a menu needs input, or physical input fidelity matters.

Use one typed plan for both script and live backends. For example, “look up slightly while walking for six frames” could be emitted with `@press forward`, a calibrated angle step, `@wait 6f` and `@release forward`, or as held movement with relative deltas through SDL. Record the transformation. Absolute angles, game-state-derived adjustments and synthetic OBSE motion must be labeled in results. They answer different questions from end-to-end SDL input.

## What the AI can observe and control

| Track | Player sees | Player chooses | Claim supported |
|---|---|---|---|
| A. Screen-only direct | Game pixels, task text, recent own actions | Keys, buttons and relative motion from a learned policy | Learned control under player-visible information |
| B. Screen-only assisted control | Same pixels and optionally local OCR or vision computed only from them | A model selects bounded actions such as scan left or tap activate. Authored code executes them. | Autonomous play with explicit control aids |
| C. State-assisted | Also pose, mode or permitted read-only state | Learned policy or a planner with reactive steering | Efficient exploration and a diagnostic control for perception failures |
| D. Controls | Fixed script, simple visual rule, random legal actions or deliberately disabled activation | No model required | Fixture validity, false passes, transport and baseline cost |

Apply the track to **every** decision maker, including the supervisor, memory retrieval, action masks and stall detector. In A and B, no cell IDs, target coordinates, symbol-derived load signals, scenario filenames, reward hints or hidden-state-dependent action choices reach the player. Give it a uniform observation cadence and opaque sequence IDs. The scorer can end the episode. Log any emergency intervention and invalidate an autonomy claim if it helped the player. An isolated process boundary helps audit this separation. It is not a sandbox for arbitrary model code.

For a human-style test, declare the handoff frame and ensure no script controls the game afterwards. “From a loaded save” and “from the title screen” are different experiments. Start with the former. No claim about completing quests, matching Retail or operating indefinitely follows from the pilot.

## Competing architectures

| Design | Why it might win | Main failure mode | Cheap way to decide |
|---|---|---|---|
| One local visual policy, no planner | Zero API usage, minimal coordination | Wanders or ignores a goal | Check whether different instructions change actions on identical frames, then run closed-loop trials |
| Small local vision model or OCR plus authored actions | Fast, testable, can run on CPU | Brittle to fonts, lighting or camera pitch | Change UI scale and lighting, remove the interaction prompt in an offline crop |
| Hosted bounded decisions over short actions | Easy to swap models, little local GPU pressure | Round-trip delay, stale choices, image cost | Measure p95 on real crops and replay recorded delay against a local controller |
| Concurrent fast player and slower supervisor | Handles exceptions while movement continues | Conflicting decisions and expensive repetitive advice | Repeat identical blocked starts with supervision off, event-driven and periodic |
| State-driven navigation plus model-selected objectives | Efficient coverage and simple progress checks | Privileged knowledge can hide UI and perception bugs | Compare unique verified interactions per hour with B, label as C |
| Single visual reasoner with a paused game | Simplest reasoning baseline for difficult menus | Pauses change timing and require a safe step boundary | Try offline menu decisions first. Keep paused results separate from live results |

For human-style play compare A and B to the same controls. Natural progression can use C for efficiency while preserving the action restrictions. Fast coverage can plan whole tests offline. Keep the observation, action and verdict contracts stable enough to replace one component at a time.

## Live session contract

```text
Task + mode + limits ──► runner ──► sandboxed game ──► observer ──► private scorer
                           │              ▲                │             │
                           │              │                │             ▼
                           │       one input owner         │       incident clips
                           │              ▲                │             │
                           └──► planner ─► player ◄── allowed observations │
                                     session events + previews ──────────┴──► WebUI
```

The runner owns the game process, limits and artifact directory. The player is replaceable. The scorer sees privileged evidence but cannot suggest a direction to a screen-only player. The observer and WebUI must work even during a scripted attempt with no policy process. No renderer or SDL hook waits for inference, disk, network or the browser.

### Data and timing choices

| Decision | Starting point | Alternative and reason to switch |
|---|---|---|
| Control transport | Local named pipe per session with a bounded queue and a version handshake. Read away from the game thread. | Atomic files for sparse script attempts. Shared memory for commands only if measured overhead warrants extra synchronization. |
| Images | Start with sparse named images for script scores. For smooth live views, publish the newest completed frame from reusable asynchronous GPU staging buffers into shared memory. | A short blocking capture probe can establish the overhead floor. Compare against capture off. Avoid continuous BMP output. Preserve full resolution for evidence and small UI text. |
| Clock | Pace the live game near real time. The shim's `VIBQA_REAL_FRAME_US` floor is a starting experiment. A virtual 60 Hz clock can run faster than the model. | Let fast scripts run as quickly as settings allow. Investigate stepping at a verified main-thread input boundary for diagnosis only. Blocking inside Vulkan present risks stalling a render worker. |
| Actions | Desired held keys/buttons with short leases, plus uniquely numbered taps and relative deltas. Apply each edge once. | A bounded action chunk can hide latency. Stop it at a visible interruption or new goal. Long uninterruptible macros obscure failures. |
| Control process | One owner per game with isolated policy state. Keep inference dependencies in a separate local process. | A shared model server can reuse weights and batch compatible requests. Test latency tails and state isolation under contention. |

**Lifecycle.** Allocate a session and attempt ID, validate capabilities and start a fresh sandbox. Record effective settings and verify the initial state. Drain fixture inputs before ownership changes. Run with a deadline. Neutralize controls, flush and validate artifacts, finalize the verdict and only then allow cleanup. On disconnect, cancellation, timeout or crash, release held inputs at the next available poll, discard pending actions and close the owned session. Preserve partial evidence and mark incomplete rows terminal. Keep a wall-clock watchdog inside the existing process. No desktop relaunch loop.

**Suggested records.** All records carry schema version, session, attempt, monotonically increasing sequence and a monotonic timestamp. Keep privileged fields out of the policy copy.

| Record | Minimum contents |
|---|---|
| Observation | Opaque image ID, dimensions, view transform, capture time, completion time, image hash. Private mapping to attempted presentation, return status, world and script frames. |
| Goal | Revision, bounded objective, allowed actions, expiry and an observable completion condition. |
| Decision | Goal revision, source observation, actor, request ID, desired holds, taps, relative motion, expiry and optional status from a fixed list. |
| Delivery | Accepted or rejected with reason, first relevant SDL poll, delivered transitions, active holds, mouse reads and releases. Distinguish unobservable consumption from an actual game response. |
| Event | Milestone, intervention, anomaly or termination, associated frame range and evidence IDs. Retain decisions and outcomes without private model reasoning. |

Reject stale session, attempt, goal and input sequence numbers. Coalesce obsolete images and desired states, never silently lose input edges. Multiple SDL calls in one frame must not replay a delta. Test queue saturation, mouse release, key repeat, a controller dying while holding forward, a late planner reply after reset, and a stalled image producer. A dropped input invalidates any claim that depends on it.

For timing calibration, vary one tap or turn and compare the SDL read, first pose change and first visible response against a no-input trace. The [runner](../src/vibqa/runners/viblivion_runner.py) defaults `iRHIWorkerThreads` to zero in shim mode. Later overrides can change this. Check the effective setting and measure lag again with workers enabled. Preserve wall time, virtual time and load pauses separately. Report p50/p95 image-to-delivery and delivery-to-effect delays, stale action rate, dropped images, GPU utilization and game frame times. A 10 Hz target allows 100 ms between decisions. It does not guarantee 100 ms response.

### Supervision, memory and low token use

Start with one local player. The optional planner sets a small objective and hands control back immediately. It can replace the goal, request a fresh view, ask for a retry or end an attempt. Only one component writes inputs. A goal change invalidates stale responses. If a request times out, allow the current short action to expire into neutral input.

* **Progress.** Compare short rolling visual histories, interaction text and repeated unsuccessful actions. Distinguish a visible loading screen or dialogue from a blocked route. Try a bounded change in viewpoint, then a different approach, then escalate once. Preserve the evidence before recovery. Limit retries per objective.
* **Memory.** Compare a last-few-events buffer with a map of visited places and attempted interactions. For screen-only play build it from visible landmarks or journal text. For assisted exploration use a graph of cells and interactions. Keep training, attempt memory and held-out tests separate.
* **Scheduling.** Compare no supervisor, periodic review and event-driven review on matched starts. A local model avoids API usage but competes for the GPU. A remote model can receive a small structured summary and one crop only when allowed. Send no saves, dump files, credentials or unrestricted logs. Treat on-screen text as game content.
* **Cost.** Set per-attempt and per-hour limits on calls, tokens including images, output and reasoning, wall time and dollars. Default to local-only operation. An illustrative supervisor allowance of 12 calls/hour averaging 500 input tokens is 6,000 input tokens/hour. If needed, [Decisions](https://developers.openai.com/api/docs/guides/decisions) can choose from fixed actions. At [the published base rate](https://openai.com/index/decisions-api/) of $0.10 per million uncached input tokens, 200 total input tokens per call at ten calls/minute costs $0.012/hour, versus $0.72/hour at ten/second. Measure actual image usage and latency. Keep supervisor billing separate. Do not queue a request over budget.
* **Training.** Try existing checkpoints, then a small classifier for the common failures, then imitation learning on consented, time-aligned demonstrations and corrections. Consider reinforcement learning only after reset cost, rewards and held-out validation are reliable. Do not train from unverified AI successes. Compare recoveries and verified new interactions per GPU hour and per metered token.

## Concurrent sessions

**First release requirement.** Two or more games must be able to make progress at the same wall-clock time with different objectives, methods and deadlines. A list of sequential jobs does not meet this requirement. Support independent runs and coordinated groups. A group can compare policies on shared starts or divide a catalog into different assignments.

| Example concurrent session | Active objective | Method and resource priority |
|---|---|---|
| A | Check downstream effects at several quest checkpoints | Fast scripts with teleports. Yield between cases under load. |
| B | Travel to a merchant and wear previously acquired clothing | Natural progression with checked menu substitutes. Keep travel responsive. |
| C | Follow a walkthrough using normal dialogue and journal menus | Human-style screen control. Reserve a response deadline and a live preview. |

### Scheduling and isolation

* **Execution choices.** Reuse the [SQLite job claims](../src/vibqa/db.py) and [worker lifecycle](../src/vibqa/worker.py) with one job per session, or have one coordinator own a group of independent child processes. The first integrates with Queue and cancellation. The second simplifies shared GPU budgeting. Prefer individual jobs with one host-wide admission policy. A multi-host service is a later option if one GPU limits coverage.
* **Admission.** Job claims alone cannot reserve GPU headroom. Atomically reserve game slots and estimated VRAM, inference capacity, capture bandwidth and disk budget per owner. Check active batches, runs and live processes, including work started outside the queue. Coordinate with heavy sweeps and respect the repository ceiling of 12 total Viblivion instances. Treat that as a ceiling, never a target for inference. Show waiting reasons and age priorities to prevent starvation.
* **Admission, as built (AI-6).** A play session counts against the ceiling once it is `admitted`; sessions still `starting` or `waiting_slot` do not, so waiting sessions never block each other. The count and the `admitted` status line happen under one host-wide `O_EXCL` lock file (`ai_sessions/_admission.lock`, broken when its owner is dead or it is over 30 s old), so two sessions cannot both take the last slot. Age priorities are not built.
* **Isolation.** Give each attempt a unique sandbox, writable save copy, INI, script path, pipe, frame buffer, input state, policy history, model cache context, random seed, detector state, token allowance and artifact namespace. Share only immutable weights, read-only data and compiled guide versions. Route every request and reply by session, attempt and generation. Reject stale messages even if a process ID is reused. Keep all input inside the owning game. Avoid OS keystrokes, focus changes and clipboard transport.
* **Inference.** Compare separate local processes, one shared model with per-session state, and hosted choices for selected sessions. Schedule time-sensitive controls by deadline with a fair share for each session. Batch only compatible requests if the oldest deadline allows it. Expire late actions, bound queues and apply both per-session and global token caps. Degrade preview frequency first, then defer new fast cases. If monitoring or control drops below the experiment's minimum, mark the interval degraded and rerun in isolation before classifying a regression.
* **Lifecycle.** A slow model, failed assertion, lost pipe, cancellation or disk cap applies to one session. Cancel pending work and invalidate replies for its generation. Release reservations after confirmed exit. Reconcile orphaned jobs, runs and leases on worker restart. Resume only from a known checkpoint as a new attempt. Keep a group summary even if one member fails. Forbid automatic escalation from human to shortcut mode.

### Proving simultaneous operation

Measure single-session baselines, then overlap fast and human-style play, then add natural progression if resources permit. Verify progress from interleaved monotonic timestamps and per-game state changes. Intentionally issue different simultaneous holds and opposite mouse movements. Use identical screenshot names in separate sandboxes. Delay a model response across restart, stall a browser and cancel one session while a sibling continues. Require zero crossed inputs, frames, memory, findings or charges, no stuck controls or orphaned runs, and continued sibling progress. Record per-session p95 latency, missed deadlines, effective FPS, preview age, VRAM, total completed objectives per hour and quality versus solo runs. Select a safe width from measured results. If two supported sessions cannot share the host within their limits, report concurrency as unverified or failed.

## Finding problems in every mode

Run independent checks throughout setup, travel, interactions, menus, loads, recovery and shutdown. Keep the highest-quality recent images and delivered input history in a bounded buffer. Trigger retention on anomalies and sample ordinary moments to estimate missed issues. Freeze the pre-event window before the agent retries. A completed task can still have a visual issue.

| Monitor | Cheap continuous check | Escalation and false-positive control |
|---|---|---|
| Crash, hang, load loop | Process exit, last successful present, state progress and heartbeat tracked independently | Distinguish the game hanging from a dead inference worker or preview. Allow for loads and crash dump writes. Preserve logs and dump references. |
| Gameplay and quest logic | Check prerequisites, expected state deltas, duplicate rewards, inventory conservation, valid destinations and persistence | Reproduce from the earliest clean checkpoint. Compare actual triggers with injected states. An agent failing to find a door is weak evidence for a game defect. |
| Controls and UI | Compare requested actions with delivered input, visible selection changes, readable prompts, expected menu transitions and return to play | Confirm focus, bindings, selected tab and input age. Test the same action manually scripted through SDL and inspect before/after images. A skipped menu has zero UI coverage. |
| Rendering and motion | Flag unexpected black frames, frozen regions during motion, large brightness or color jumps, missing HUD regions, clipped text and flicker over successive frames | Keep consecutive full-resolution evidence near the event. Exclude intentional fades, camera cuts and loading screens. Align pose, weather, exposure, FPS and UI state for a known-good or Retail comparison. Use a vision model on ambiguous crops only. |
| Physics and placement | Detect sudden displacement, blocked motion despite input, invalid pose and unexpected persistent overlap | Label deliberate warps, transitions and scripted effects. Recheck in a fresh sandbox and separate normal variation from repeated divergence. |

Use cheap rules first, reference comparisons when aligned captures exist, and optional model triage for ambiguous cases. A low-rate preview can miss one-frame problems. Compare sparse sampling, a rolling burst buffer and targeted high-rate reruns. Publish the actual sampling rate, gaps and monitor health. A disabled detector means missing coverage.

**Incident evidence.** Save the build, scenario or generated plan, attempt, last verified checkpoint, effective settings, action trace, expected and actual result, last good image, suspect image, recovery image and nearby frames. Group repeats by failure signature, location and visual similarity. Keep the first and worst example. An anomaly is a candidate until reproduced and inspected. Classify findings as game, harness or non-issue using [repository rules](../AGENTS.md). Leave unclear cases unverified. Never auto-file upstream reports.

**Measure monitor quality.** Test on held-out historical failure/fix pairs plus clean runs and intentional fades. Inject a missing preview, dropped input, frozen image and incorrect state into offline copies only. Track per-class detections, misses, false alerts per hour, evidence completeness and time to first alert. Have a reviewer inspect a random sample of unflagged intervals. Evaluate game defects and harness faults separately.

## Live AI Sessions page

The [launch form](AI_PLAY_MODELS.md#start-a-run-in-the-webui) starts one bounded run from a bundled goal or branches from an earned checkpoint. It reuses CLI admission, save verification and recovery. A monitoring request never starts a game. The operator must explicitly submit the form. The detail page can request a normal stop.

Add **AI Sessions** alongside Live and Queue, with a direct link to a session and incident. A dedicated page keeps concurrent players visible. A smaller alternative is an AI-only filter on Live. Both can reuse the [current view](../src/vibqa/web/static/views/live.js), [routing](../src/vibqa/web/static/app.js) and [FastAPI event stream](../src/vibqa/web/app.py). Mock values below illustrate layout only.

```text
AI Sessions    3 active    1 needs review    2 incidents    [All modes ▾]
┌────────────────────────┐ ┌────────────────────────┐ ┌────────────────────────┐
│ Fast coverage    #A12  │ │ Natural          #A13  │ │ Human-style      #A14  │
│ [Weye exterior image]  │ │ [Merchant doorway]     │ │ [Inventory screenshot] │
│ 0.8s ago · checkpoint  │ │ 0.2s ago · live        │ │ 4.1s ago · stale       │
│ Quest edges      5/12  │ │ Reach merchant    2/4  │ │ Equip clothing    3/4  │
│ Warp · injected        │ │ W held · mouse +12,−2  │ │ Tab released · waiting │
│ 1 flag    [Inspect]    │ │ No flags   [Inspect]   │ │ 1 flag    [Inspect]    │
└────────────────────────┘ └────────────────────────┘ └────────────────────────┘
Selected session   Goal → last verified milestone → next action
[Large recent frame with optional input overlay]   [Inputs and observations]
[Timeline with flags, loads and interventions]     [Before / suspect / after]
```

* **Overview.** Show every active AI session with model, build, mode, objective, last verified progress, elapsed time, freshness, health, input and alert counts. Show distinct queued, setup, exploring, waiting, stalled, reconnecting, finished and failed states. Use milestone counts only for finite plans. For exploration show new locations, interactions and time since progress. Filter by group, method, build or active alert. Pin two sessions for side-by-side monitoring without implying frame alignment.
* **Walkthrough panel.** Show the current instruction, source link and revision, expected outcome, observed result, deadline, alternate branches and next eligible step. Show wiki checks triggered by the location or interaction. Link each outcome to a frame and input range. Distinguish attempted, verified, skipped and forced progress. Never expose the private scorer to the screen-only player through the browser.
* **Inspect.** Display timestamped screenshots synchronized to the actual input interval. Show held keys, press/release edges, mouse direction, clicks and duration, plus semantic actions, script steps and injected state. Keep short taps in history between images. Separate what the model requested from what the game received. Show the latest supervisor decision, latency, token budget, detector coverage and replay artifacts. A screenshot is not proof of the exact simulation frame unless calibrated.
* **Transport.** Propose `GET /api/ai/sessions` for initial state and `GET /api/ai/sessions/{id}` for detail. Use the existing `/api/events?since_id=…` stream for low-rate status and incidents. It polls the DB every 0.5 seconds. Serve latest thumbnails from a bounded buffer using sequence IDs and conditional fetches. Target 1–2 updates/s per visible tile and 4–5/s for a selected live session. Do not insert images or every input into SQLite. Keep per-frame traces in run files. For scripted attempts without a video feed, show the most recent completed checkpoint and its age. Label it explicitly.
* **Alternatives.** Start with polling plus server-sent events. Compare a WebSocket or MJPEG stream for a smoother selected view if latency warrants it. Bound queues, drop outdated previews and throttle hidden tabs. Slow browsers must never throttle play. On reconnection fetch a snapshot, replay missed events and label gaps. Scope previews to the session and reject paths outside the artifact store.
* **Operations.** Start read-only with links to the existing cancellation path once wired. Later consider pause at the next safe boundary, stop, bookmark, retry from checkpoint and assisted takeover. A frozen browser preview is independent of game pause. Any human intervention changes the attempt label. Test zero, one and many sessions, resizing, dropped frames, late events, failure and reconnect with Playwright Chromium on an isolated `--no-worker` server. Inspect every captured page and check console errors.

**As built (layout 2026-12-24, [AI-407](issues/AI-407/README.md); data since PoC session 2, 2026-12-14).** Watching comes first. Everything else is one click away.

* **Addresses.** `#ai` opens the session watched last, or the first live one. `#ai?s=<id>` watches one session, live or finished. `#ai?all=1` shows every live game side by side and the finished ones in a table. `#ai?start=1` is the launch form.
* **Watching one session** ([ai_watch.js](../src/vibqa/web/static/views/ai_watch.js)). The live picture is as large as the window allows. The column beside it says what the AI does, why and what it expects, then health, place and level, then the turns so far. A click on a turn shows its picture, reason and result, and **Back to live** returns. Full screen keeps the column and lists the other live sessions.
* **Panels** ([ai_panels.js](../src/vibqa/web/static/views/ai_panels.js)). **Goals**, **Character**, **Gear**, **Tactics**, **Guide** and **Run** take the place of the turns, or stand beside them in a wide window. Limits, model, build, recordings, resume and stop are under **Run**. The open panel stays open across sessions.
* **Plain words** ([ai_words.js](../src/vibqa/web/static/views/ai_words.js)). "Fighting a wolf" instead of `attack ref=FF000F5C`. The exact action is on the earlier turn. An action or outcome without a wording is shown by its code. A new one belongs in this file.
* **Names and the current turn.** An action carries only a reference or a list position, so [web/ai.py](../src/vibqa/web/ai.py) looks up its name in the observation before it. The current turn comes from `situation/decisions.jsonl`. Classic sessions do not write one, so the page shows their last finished turn.

It departs from the proposal above in these ways:

* **Session metadata.** Each visible view polls with ETags, one request at a time. All sessions polls every 1 s, a watched live session every 250 ms, a finished one every 10 s, and the tabs of the live sessions every 2 s. An unchanged answer is a bodiless 304.
* **Live vitals.** The turn shim samples health, magicka and stamina (the game's fatigue) each frame. It appends changed whole-point readings and their maxima to `vitals.jsonl`. While either view is visible, one `/api/ai/vitals?sid=…` event stream checks the selected journals every 50 ms and sends changes independently of AI turns. The last reading stays on finished sessions. For new sessions, rebuild with `vibqa build-shim` and check any `[play].web_shim` override points to an updated DLL.
* **Older shims.** The same stream reads each completed action's mailbox observation. When the maximum stamina is missing, the UI estimates it from Strength, Willpower, Agility and Endurance in the session's checkpoint. Hover over Stamina to identify this estimate. Temporary modifiers may change the actual maximum. Without a maximum or complete saved attributes, the bar has no scale. The numbers are always points.
* **Append-only files, not a buffer ([AI-3](issues/AI-3/README.md)).** The session never renames, replaces or deletes a file a reader can see. Live state goes into append-only journals the session holds open: `status.jsonl` (its last line is the current state), `events.jsonl` (one line per model turn, with the observation) and `turns.jsonl` (complete records only). `manifest.json`, `result.json` and `timeline.html` are written once. The server reads only the last line of each journal, and only when the file's size changes. It never opens `turns.jsonl`. No reader, including antivirus or another agent's script, can make a session write fail. Frames are immutable PNGs, so their URLs are cached. Thumbnails (160, 320 and 640 px JPEG, about 2–25 KB) are scaled once into a bounded LRU cache of 384. Paths must match the session-id and `tNNNN.png` patterns and pass a no-link, no-junction check.
* **Shared host slots.** Every play session counts as one game toward the 12-game ceiling, alongside the live `Oblivion64.exe` count and the `parallel_viblivion` widths of running sweeps. When the host is full, a session waits in `waiting_slot` and shows the reason. A sweep started without an explicit `--parallel-viblivion` narrows its default width by the number of active play sessions. `/api/active` lists `ai_sessions`, and the nav shows a count badge. A killed session, with its owner pid gone and no result, shows as `lost` and holds no slot.

### Live video

**As built (2026-12-24, [AI-393](issues/AI-393/README.md)).** A watched session shows the game as real-time video by itself, with sound on request. All sessions plays up to four of the visible games. **Record** writes the same stream to the folder chosen under **Settings**, with or without somebody watching.

* **Capture.** The games are headless, so there is no window and no sound device to capture. The shim copies each wanted frame on the GPU in `vkQueuePresentKHR` ([live_video.inl](../tools/vib_shim/live_video.inl)) and mixes the samples the game hands to OpenAL ([live_sound.inl](../tools/vib_shim/live_sound.inl)). Both go to shared memory. No game thread waits for the GPU, a reader or a disk. A slow reader loses frames.
* **Cost.** Unwatched, one clock read per present and one per frame of sound. Watched, about 20 µs per captured frame and 20 µs per frame of sound in the game's threads. A reader that dies stops the capture within 1.5 s.
* **One streamer per watched game.** `python -m vibqa.live.streamer` encodes once with NVENC (x264 without it) for every viewer and the recording. The WebUI starts it below normal priority and relays its bytes over a WebSocket. It survives a restart of the web server and leaves 20 s after its last use, or with the game.
* **Resolution.** Buffers follow the game's size. Games taller than **Largest picture** are scaled down on the GPU. The bitrate follows the size. Encoding takes about 6 ms a frame at 1080p, 9 ms at 1440p and 20 ms at 2160p.
* **Sound.** Live sound is plain 48 kHz stereo (1.5 Mbit/s), only for viewers who turned it on, and scheduled apart from the picture so it adds no delay to it. Recordings get an AAC track. Music stays off in play sessions (`bMusicEnabled=0`).
* **Holds and the fast clock.** While the game is held for the model the picture stands still and the sound stops. At `pace N` (AI-389) picture and sound run N times as fast.
* **Recordings.** `<folder>/<session>/<session>_<time>.mp4`, about 0.7 GB per hour at 640×480. The file is written in fragments, so it plays even after a crash. A change of resolution starts a new file. A slow or lost folder ends the recording, never the game or the live view.
* **Mapped drives.** A letter such as `Z:` exists only in the logon that mapped it. When it is missing, its share path is used.
* **Files.** `<artifacts_root>/live_video/` holds `settings.json`, one `<session>.json` per running streamer, its log, and `recordings.jsonl`.
* **New runs only.** A session needs a shim with this feature from its start. Rebuild with `vibqa build-shim` and update any `[play].web_shim` override. A career copies its shim when it starts (`VIBQA_SHIM_DLL` or the default build), so a running career must be started again. `VIBQA_LIVE_VIDEO=0` turns the capture off.

**Save tree, as built (2026-12-14).** [play/checkpoints.py](../src/vibqa/play/checkpoints.py) implements the first part of [Milestone saves as a tree](#milestone-saves-as-a-tree).
* **When a node is saved.** In senses-3 sessions, the harness saves a node when a watched quest stage completes. It presses the game's own quicksave (F5). The key is reserved for the harness: models cannot press it, and no console command runs.
* **Quiet gate.** The save waits for a quiet turn: a valid sample, gameplay mode, no fade, not in water, and no live hostile within 1500 units. The node records what delayed it.
* **Storage.** Each node is `<ai_sessions>/_nodes/<session>_t<turn>/`. It holds `save.ess` and a write-once `node.json` with these fields: parent node or `seed:<file>`, session, turn, build, cell, pose, watched quest and item state, trigger, and save hash.
* **Starting from a node.** `vibqa play start --from-node <id>` starts a session from that node. `vibqa play nodes` lists the nodes. The save must still match its recorded hash, and a node saved on another build needs `--cross-build`; the verdict then records `node_build` (AI-6).
* **Complete saves only.** The node is taken once the quicksave's size and mtime have held for one wait and the file parses whole; a save the game paused while writing is waited out (AI-6).
* **Reload check.** A session started from a node appends its first-observation check (cell and position against the save) to the node's `loads.jsonl`. That is the design's "verify at once" check, made by the next session rather than an extra reload.
* **Judging.** A branch is not a continuous playthrough. The judge marks it with `from_node`, and `lineage` in the manifest names its ancestry.
* **Go Fish.** Stage 90 ("I've acquired 12 Rumare Slaughterfish Scales") yields the node for testing the return trip.
* **New Game extension (15 December).** Save after area transitions, watched milestones and safe opportunities after conversations or encounters. Defer a conversation save while the player is still beside the speaker. Validate the chain back to character creation and seed each continuation with the earlier note, recent places and speech. The CLI can recover a dead or stalled model attempt under shared time and turn limits. See [AI-11](issues/AI-11/README.md).
* **Still pending.** Digest comparison after reloading and a game-time interval trigger.

## Replay and integration with existing QA

Keep live discovery runs separate from ordinary comparisons. [Run matching](../src/vibqa/compare/orchestrator.py) and [Retail reuse](../src/vibqa/runners/retail_oracle.py) depend on scenario identity and settings. Use an isolated session store for a pilot, or dedicated session and attempt tables with an explicit worker job kind for integration. A tag in summary JSON alone cannot prevent accidental pairing. Make the WebUI read the session store directly. Keep active resource reservations visible to [workers](../src/vibqa/worker.py) and Queue. Count all games toward host limits.

Preserve an immutable manifest with game and QA revisions, local diffs or content hashes, shim hash, model and prompt versions, save hash, task, mode, bindings, seed, effective renderer settings, timing, budget and applied overrides. Verify `headless_active`, HDR, Bloom and AA where applicable. Link `observations.jsonl`, `actions.jsonl`, `events.jsonl`, checks, captures, generated scripts and logs before sandbox cleanup. Set retention and disk limits. Retain incident bundles preferentially and visibly mark evidence loss.

1. **Replay input.** Reissue delivered actions at recorded input boundaries on the same build from a clean save. Keep the raw shim timeline separate from Retail-to-shim conversion, which retimes events. Repeat and report reproduction rate, first divergence and any unrepresentable input. [H-31](issues/H-31/README.md) and [H-170](issues/H-170/README.md) document repeatability limits.
2. **Replay intent.** Rerun the policy from the same start to measure robustness. Compare matched outcome distributions. Divergent routes cannot establish frame-level regressions.
3. **Promote a finding.** Minimize to a standalone in-game repro and a separately versioned QA scenario where possible. Validate the repro in the game. For cross-build or Retail claims, pin both builds, match inputs and settings, rerun the shared scenario, inspect actual captures and use [existing comparators](../src/vibqa/compare/orchestrator.py). Missing equivalent actions or a mismatched viewpoint leave parity unverified.

## Decision gates

These experiments are ordered by what they rule out. Stop or simplify when the expected benefit disappears. The first two can use existing artifacts and scripted controls before any model is purchased.

| Gate | Experiment and proposed acceptance test | If it fails |
|---|---|---|
| 0. Trust the evidence | Feed archived actions, screenshots and synthetic faults through the observer and page. Every injected fault must be visible, attributable to the correct attempt and absent from its clean control. | Fix time alignment, detector or attribution before counting findings. |
| 1. Validate shortcuts | Run one checked camera/movement script, one quest edge and one owned-item test with negative controls. Verify teardown and independent effects. Reject all disallowed requests before execution. | Narrow the approved command list. Use checkpoint saves or require UI for that operation. |
| 2. Validate live delivery | Round-trip timed taps, holds and turns, including timeout, overflow and disconnect. Zero duplicate taps, stuck keys or cross-session actions. Compare capture off, preview only and full inference. Try p95 capture-to-delivery under 100 ms for a 10 Hz local controller. | Locate the slow stage. Lower image cost, shorten actions or choose slower tasks. Do not describe a paused trial as real time. |
| 2a. Require mixed concurrency | Run a fast quest case while a human-style session follows a different objective. Both must advance and appear live. Pass the isolation and cancellation tests above. | Keep the single-session data for diagnosis. Fix scheduling, isolation or GPU pressure before calling the first release complete. |
| 3. Demonstrate perception | Run the Weye trial below. Compare direct policy, action selection and fixed inputs. No hidden state available for screen-only controllers. | Separate recognition, steering, activation and transport failures. Try recovery demonstrations only after identifying the weak component. |
| 4. Justify supervision | Pair at least 20 blocked or unexpected-menu starts with and without a supervisor. Compare rescues, regressions on clean starts, extra latency, calls and tokens. | Keep the simpler player if recoveries do not repeat or cost exceeds the cap. |
| 5. Expand coverage | Try one merchant interaction, one naturally triggered quest edge and a matched fast checkpoint. Repeat with multiple concurrent sessions and a slow viewer. | Keep only validated shortcuts. Cap concurrent players at the last measured stable width. |

### Weye pilot and falsification

Goal for the live player, **leave the Weye house via the front door**. [s_door_exit](../scenarios/scripts/s_door_exit.txt) provides a reference only. It uses console intervention for [an NPC greeting](issues/H-11/README.md), then a timed turn, activation and a later grass toggle. Use fresh starts without these interventions in natural and human-style trials. In fast coverage, a warp outside validates downstream checks only.

I checked archived scripted V#7889, V#7963 and V#8087 on builds 131, 132 and 133. All three used headless shim 60 Hz with load pause. In each run, `shim.log` records activation at frame 713. In `shim_state.jsonl`, cell `000313B2` changed to `00007BC4` at frame 714 in mode 2. Mode 1 resumed at frame 734 and lasted through 758. The state file SHA-256 prefix for all three was `9d58e81e0040`. These are local artifacts under `<artifacts_root>/artifacts/vib_run_<id>/`. They establish the observability of a scripted transition. No AI success has been measured.

* Score a verified indoor start, an agent activation, the correct transition and ten consecutive exterior gameplay samples with no gaps. Reject a warp as a natural pass. Missing or invalid telemetry gives an unverified result. Do not hard-code the historic frame numbers.
* Try five held-out initial headings four times each, shuffled with matched controls. Include fixed turn, no activation, a sham controller receiving frozen images and an assisted upper bound. Aim for at least 18/20 within 30 seconds of live play, zero successes without activation and wins on headings the fixed turn misses. If frozen images work just as well, the task does not establish visual control.
* Report every start, failure, retry, timeout, intervention, invalid episode, wall and simulation duration, latency and token use. Twenty trials are a screening test. Confirm on new positions, a different doorway and an unexpected menu before claiming transfer. Compare valid findings per hour, false alerts, unique natural triggers, UI paths and replay success separately for each mode.

### Implementation boundaries

Proposed QA-side modules would separate task definitions and allowed actions, agent adapters, scheduling, the session runner, observation and scoring, incident capture, and WebUI queries. Keep model SDKs optional. Touch the shim only for opt-in live delivery and capture. Preserve the normal runner when disabled. Use two simulated sessions from the first API and WebUI tests. Test ordinary scripted reuse, cancellation, clean DB finalization, sandbox isolation and unchanged comparisons with the repository test suite and Ruff. Check active games and batches before GPU trials. Follow [AGENTS.md](../AGENTS.md) for run coordination and evidence.

## Questions for independent review

1. Which tasks genuinely require a live bridge? Could whole scripts and validated checkpoints satisfy the fast mode with fewer changes?
2. Which menu substitutions preserve the game's actual preconditions and consequences? What is a counterexample to the proposed equipment check?
3. Does any privileged signal leak into human-style decisions, recovery or task selection? Can a timer pass the Weye test?
4. What timing evidence would establish that the displayed input belongs to the displayed scene? Which renderer or input paths could defeat it?
5. Which visual and gameplay defects will the monitoring strategy miss? Propose a clean control and an adverse case for each.
6. Which experiment would disprove the value of a supervisor? Which component would you remove first under a strict single-GPU or token budget?
7. Can competing sessions interfere through shared caching, GPU scheduling, action routing or saves? What evidence would prove that they progressed independently?
8. How would you distinguish an inaccurate walkthrough, a wiki claim from another edition and a real regression without letting the player grade itself?

Please rank findings by severity, identify the affected mode, cite the assumption or code path, and suggest the cheapest decisive test. Flag any proposed milestone that the evidence cannot support.

---

## Review pass 1 • Turn-based play, milestone saves and a layered judge

**Addendum · 13 December 2026 · Claude (`claude-fable-5-2`) · appended after discussion with the repository owner. Nothing above this line was changed.**

This pass proposes a different centre for the design. Everything in it is a proposal. Nothing here has been built or measured. Where it disagrees with the text above, both are kept so later passes can compare them.

**Summary.** Let the game wait for the AI instead of making the AI keep up with the game. Record sessions as turns, not frames. Save at every milestone and treat the saves as a tree. Keep Retail as a judge, but have it judge rules and short frozen probes from shared saves, because frame-level lockstep between the engines is not reachable. Decide from game state as text and keep images for checking. Define model roles in config so any model can fill them.

**Owner decisions recorded in this pass.**

- Turn-based play with the game frozen between turns is accepted.
- Sessions should generate scenarios from play experience.
- The AI automates the role of a QA employee. It must be able to play, because the game is too large to script a playthrough.
- Retail and viblivion cannot run deterministically side by side. Walkthroughs and wiki pages stay in the design as freeform evidence that applies outside exact paired runs.
- Saves load in both directions between viblivion and Retail. This is a requirement of viblivion's design and can be relied on.
- Reading actor positions and other state from memory is preferred over screenshot analysis, with the known cost that purely visual problems need a separate net.
- Models must be identified per role and changeable.
- Token cost is to be minimized through design, not capped after the fact.

### Why turn-based

The section [Data and timing choices](#data-and-timing-choices) treats stepping as a diagnostic only. This pass makes it the default.

- The shim already owns the game's clock. Hold the game at the main-thread input poll until the next turn arrives, then advance.
- Response time stops mattering. The low-latency capture path, the local policy models, the 100 ms gate and the fast player plus slower supervisor split are no longer needed for a first version.
- Any capable hosted model can drive movement and menus, including real clicks through real menus. The middle mode's menu substitutes become an optimization instead of a dependency.
- Concurrency has no deadlines to miss. Contention on the GPU makes sessions slower, not wrong.
- Real-time play remains a valid later experiment for input-feel and timing bugs. Label it separately.

### How the determinism record shapes this

Sources: [H-31](issues/H-31/README.md), [H-58](issues/H-58/README.md), [H-69](issues/H-69/README.md), [H-81](issues/H-81/README.md), [H-121](issues/H-121/README.md), [H-130](issues/H-130/README.md), [H-134](issues/H-134/README.md), [H-170](issues/H-170/README.md), [H-173](issues/H-173/README.md), [H-178](issues/H-178/README.md) and [G-43](issues/G-43/README.md).

| What the record shows | Consequence |
|---|---|
| Retail repeats at a fixed seed. Its stand-ins give every thread one virtual clock and run game threads under a baton scheduler (H-81). | Retail is a stable reference for short probes. |
| Retail still splits into two outcomes on some scenarios with identical inputs (H-173, H-58). | A single golden is not always the truth. Accept a set of outcomes. |
| The viblivion shim's clock covers only the main thread (H-69). Worker threads run on real time (H-81, H-170). `--thread-sched` and `--drain-workers` fix most of it and are opt-in. | Freezing the game changes worker timing unless one of these is on. |
| The engines' random streams stay in step for at most 18 in-world frames (H-130). Particles, audio and loaders draw different numbers of random values (G-43). | Frame-level lockstep across engines is not reachable. Do not design for it. |
| Menus and loads take different frame counts on each engine: 637 versus 91 main-menu frames (H-121), 113 versus 28 load frames (H-69). | Absolute frame numbers do not transfer between engines. |
| Today's answer is hand-pinning per scenario: weather, time, `tai`, `tdetect`, `tg`, exemptions. | This works for 149 scripts. It cannot scale to free play. |

### Turns, not frames

Scenarios today are authored on Retail's frame numbers. The viblivion script is derived from them by `extract_shim_script_from_retail_script` in the [runner](../src/vibqa/runners/viblivion_runner.py), using load lengths that Retail's own run recorded. Nothing maps the other way. A session recorded on viblivion carries viblivion frame numbers, and those are wrong on Retail.

- Make the **turn log** the canonical record. A turn is an intent, the inputs chosen, and durations counted in gameplay frames from the start of the turn. Loads and menus are not counted.
- Compile a turn log into an engine-specific input script when one is needed. Each engine counts its own gameplay frames.
- Name actors by base form or placed reference. Dynamic `FF…` reference IDs shift between loads ([H-136](issues/H-136/README.md)).
- Turn-based play on Retail needs live input in the `dinput8` stand-in. Build it as a separate stand-in variant in its own output directory. The default stand-in bytes must not change, or every existing golden goes stale (H-33, H-40).

### Milestone saves as a tree

- **Structure.** Each node is a save plus a manifest: parent node, build, engine, cell, quest stages, inventory digest, game time and the save's hash. Each edge is the turn log that led from the parent.
- **When to save.** On a quest stage change, on first entry to a cell, before combat or an irreversible choice, and on a game-time interval. Save only when the game is quiet: no menu, no combat, player on the ground.
- **Verify at once.** Reload each new save and compare the state digest. A mismatch is a save/load finding in its own right.
- **Branching.** A session can start from any node. Several sessions can explore different branches of one node at the same time without replaying the early game.
- **Short repros.** A failure sits between two nodes, so the reproduction is "load this save, run these few turns". Minimize from there to the standalone `Oblivion64.exe` steps that [AGENTS.md](../AGENTS.md) requires.
- **Regression.** Re-run edges from stored nodes on a new build. Loading an old save on a new build is also a compatibility test.
- **Feeds fast coverage.** Saves reached by natural play replace most injected quest stages in the fast mode above. The `injected` label is then needed less often.
- **Hazards.** Random state is not stored in a save. A save taken mid-script or mid-combat may not be a stable start. Record the reproduction rate from each node instead of assuming it is 100%.

### Retail as judge without lockstep

Use a ladder and climb only when a cheaper rung cannot decide. Retail judges rules and short probes. It never has to follow a whole viblivion run.

| Rung | What is compared | Retail's role | Cost |
|---|---|---|---|
| 1. Invariants | Crash, hang, console errors, invalid pose, falling through the world, save that does not reload to the same state | None | Free, every turn |
| 2. Certified claims | Predicates from walkthroughs and wiki pages, checked wherever they apply during play | Each claim is run once on Retail as a short probe and marked certified, contradicted or untestable | One Retail probe per claim, reused by every session |
| 3. Frozen probes from a shared save | The same milestone save loaded on both engines, AI frozen, weather and time pinned, then a fixed battery of state queries and screenshots from set poses | Direct reference | Two short runs per milestone, no model |
| 4. Same intent on Retail | The agent is given the same goal from the same save on Retail. Milestone outcomes are compared: stage, journal, inventory, gold, elapsed game time | Reference play | A second session. Run only when rungs 1–3 raise a suspicion |
| 5. Outcome sets | A short segment run several times per engine with different seeds | Defines the set of legitimate outcomes | Several short runs. Use for random results such as dialogue lines and loot |

Notes on the ladder:

- **Rung 2 is where walkthroughs and wiki pages earn their place.** They are freeform and apply at any point in any run, which paired runs cannot offer. Certifying each claim on Retail once filters wrong guides and facts from other editions before any session uses them. This answers review question 8 above. Keep the three states visible: a contradicted claim is evidence about the source, and an untestable claim stays a suggestion.
- **Rung 3 removes randomness by freezing it.** This is the same pinning the scenarios use today, applied by one fixed probe instead of by hand per script. The state battery can reuse the approach in [micro_fuzz.py](../src/vibqa/runners/micro_fuzz.py), and the screenshots go through the existing image comparator.
- **Rung 3 depends on cross-engine saves,** which the owner confirms are fully supported. [cross_save.py](../src/vibqa/runners/cross_save.py) already runs both directions.
- **Rung 5 reads a bug as an outcome Retail never produces,** or a clear shift in how often each outcome occurs. One differing run is not a finding.

### Playing from state, checking with images

- **Deciding.** The driver reads state as text: cell, pose, mode, nearby actors and their positions, quest stages, inventory, open menu and its entries. Send only what changed since the last turn.
- **Checking.** Save one full-resolution frame to disk every turn. This costs no tokens. Run local detectors over every frame: black or frozen image, large brightness jumps, flicker, missing HUD regions.
- **When a model looks at pixels.** At milestone probes, when a detector flags a frame, when state and expectation disagree, and on a random sample of unflagged turns. Publish the sample rate so missed-issue estimates are honest.
- **Known gap.** Visual problems that appear only in motion between turns, and only away from milestones, depend on the per-turn frames and detectors. Measure what this misses using the historical failure and fix pairs described in [Measure monitor quality](#finding-problems-in-every-mode).

### Keeping tokens low by design

- **Event-driven turns.** Run the game until something needs a decision: arrival, a menu opening, combat starting, health dropping, a timeout. Crossing a district should be one turn.
- **An authored navigator.** Steer from pose and path data without a model. This is the hardest engineering piece in this pass. Path data and door links can be read from the game data. Getting unstuck needs care.
- **A skill library.** Store turn sequences that worked, such as "buy an item from a merchant", and replay them without a model until a check fails.
- **Cached context.** Keep task and rules in a stable prefix. Send state deltas after it.
- **Budgets stay.** The per-attempt and per-hour limits in the supervision section above still apply. They are a guard, not the main control.

### Model roles

Define roles, not models. Each role is set in config with provider, model, effort and budget, and recorded in the session manifest. All roles use one interface: an observation as JSON in, an action as JSON out. A script or a person at the WebUI can fill any role through the same interface, which also gives a human baseline and a way to demonstrate recoveries.

| Role | Job | Runs | Needs images |
|---|---|---|---|
| Driver | Choose the next turn from state | Every turn | No |
| Reviewer | Judge flagged or sampled frames and probe screenshots | On demand | Yes |
| Planner and claim extractor | Turn a guide or wiki page into steps and predicates | Once per source revision | No |
| Triage | Classify an incident and draft the tracker row | Per incident | Sometimes |

The navigator and the detectors are authored code and are not model roles.

### Determinism needed for turn-based play

- **Freezing needs `--drain-workers`.** A frozen game gives worker threads unlimited real time between frames, which is the H-170 condition. Draining every frame makes each frame behave that way, so a stepped session and a full-speed replay should agree. This is inferred from H-170 and not yet tested.
- **Known leftovers.** `s_combat_knockback_ragdoll_block` is not fully repeatable under the drain (H-170). The virtual `GetTickCount` starts from the real tick count (H-178).
- **Aim for a reproduction rate.** With a save before every segment, "reproduces 4 of 5 from node N" is a usable result. Bit equality is not required for a finding.

### Ideas the record suggests and nobody has tried

| Idea | Why it might help | Status |
|---|---|---|
| Treat the seed as an input | H-134 shows the seed follows the boot clock, so sweeping it should be cheap. It turns randomness into something measured (rung 5). | Untested |
| Separate random streams by caller | Hook `Random()` in both harness layers and give cosmetic callers (particles, flicker, audio) their own stream, so they stop shifting gameplay rolls (G-43). Harness-only. | Untested. Cost unknown. The x64 build may inline call sites. |
| Compare by event order | Log semantic events on both engines (line spoken, hit landed, stage set, item added) and align the sequences. Timing shifts stop counting as differences. | Untested |
| Golden sets | Store every outcome Retail itself produces for a scenario and accept any of them (H-173, H-58). | Untested |
| Per-frame re-seed | H-130 lists it as untested. Draw counts differ within a frame, so the gain is probably small. | Low priority |

### First tests, in order

1. **Stepped equals unstepped.** Play the Weye door exit turn-based with `--drain-workers`, from five headings. Replay each recorded turn log at full speed. Compare the state files. If they differ, find the leak before building anything else.
2. **Save tree round trip.** Save at the exterior, reload, compare digests. Load the same save on Retail and run the frozen probe on both engines.
3. **One certified claim.** Pick one walkthrough step from the worked example above. Certify it on Retail. Check it in a viblivion session. Then repeat with a deliberately wrong claim and confirm it is reported as contradicted on Retail, not as a game bug.
4. **Two sessions at once.** Branch two sessions from one node with different goals. Confirm separate saves, logs and budgets.
5. **Cost.** Measure turns and tokens per game hour with event-driven turns on, then off.

### How this relates to the text above

- **Kept as written.** The integrity rule, the injected versus observed labels, coverage counted over eligible steps, the incident evidence bundle, session isolation, and the AI Sessions page.
- **Changed in emphasis.** The three play modes remain. Turn-based human-style play becomes the default instead of the middle mode, and fast coverage draws its starting points from the save tree.
- **Deferred.** Tracks A and B (screen-only play), local visual policy models, the real-time delivery gates and the concurrent supervisor. These serve a claim about AI playing from pixels in real time. Finding port bugs does not need that claim.

### Audit notes on the original text

Smaller findings from the same pass, kept for later reviewers.

- The "First demonstration" needs most of the system and sits near gate 5, while the recommendation says to try a generated script first.
- The middle mode is called the default, but its command delivery is an open question in the same section.
- `s_door_exit` disables the greeting NPC ([H-11](issues/H-11/README.md)). Dropping that step makes the Weye pilot depend on handling a forced dialogue.
- `VIBQA_REAL_FRAME_US` sleeps inside the present hook. The same table warns against blocking there. It is safe only while `iRHIWorkerThreads` is 0.
- The Weye evidence cites activation at frame 713, while the script presses Space at 1140. State the frame basis.
- The evidence is pinned to `952df0c` with local edits to the runner and shim. Commit and cite that SHA.
- In the research table, "TypeSafe jev" reads like garbled text, and the Decisions API and its price were not confirmed in this pass.
- Confirmed in this checkout: all relative links resolve, `LoadInputScript` runs once at init, `AdvanceInputScript` has four call sites, shim mode sets `iRHIWorkerThreads=0` with later overrides winning, and `/api/events` polls every 0.5 s.

### Questions for the next reviewer

1. Is there a cheaper proof than test 1 that a frozen game and a full-speed game behave the same under the drain?
2. What should the frozen probe's fixed battery contain so it catches the most with the fewest Retail runs?
3. Which state fields does the driver need per turn, and which can be fetched only on request?
4. How should a claim be written so the same predicate can be evaluated on both engines without engine-specific code?
5. What is the smallest navigator that gets a player through doors and around furniture without a model?
6. Where would a visual bug hide from both the per-turn detectors and the milestone probes?

---

## Review pass 2 • Concrete quest routing, save-backed state and the scenario distillery

**Addendum · 13 December 2026 · Gemini 4 Carbon (`gemini-4-carbon-high`) · read-only repository review at `952df0c` (with local runner and shim edits). Nothing above this line was changed.**

**Summary.** Play the game unpinned so AI, weather, schedules and combat behave naturally, and never require pixel parity during a live AI session. Instead, distill novel moments and anomalies from the milestone save tree into pinned, paired `s_cand_*.txt` scenarios that run through the existing `vibqa run-ab` visual comparator. Use the `.ess` save parser ([ess_diff.py](../src/vibqa/compare/ess_diff.py)) as the cross-engine symbolic state reader rather than building C++ struct and UI walkers across two architectures. Send one screenshot to the driver only when frozen in a menu (`mode == 2`). Route quests and dungeon exploration mechanically from an offline `Oblivion.esm` graph (`QUST`/`QSTA` targets, `SetStage` edges, `PGRD` pathgrids and `XTEL` doors) executed as four concrete SQLite ticket types on the existing worker pool. Keep Retail parity as the primary verdict while recording defects shared by both engines in a separate 2006 vanilla bug ledger.

### Where this pass agrees with pass 1

- Freeze the game between turns so model latency drops out of simulation timing.
- Store milestone saves as a branching tree so repros stay short and branches share early-game setup.
- Abandon cross-engine frame lockstep; use Retail on certified claims and short probes from shared saves.
- Bind models to configurable JSON-in/JSON-out roles that a script or a human at the WebUI can also fill.
- Cut token cost structurally through event-driven turns, authored steering and reusable skills rather than budget cutoffs alone.

### Where this pass disagrees with pass 1

| Pass 1 assumption | Evidence against it in the repository | What to build instead |
|---|---|---|
| Freezing a game under `--drain-workers` behaves the same as running at full speed. | In [vib_sdl2_shim.cpp](../tools/vib_shim/vib_sdl2_shim.cpp), `DrHkSleep` (`:3921-3930`) sets `nWaitH = 0` and `DrainWorkerIdle` (`:3430-3432`) returns `true` immediately, so a sleeping worker is skipped at 400 fps but wakes and runs during a 2 s turn pause. `HkAlSourcePlay` and `HkAlGetSourcei` (`:1692-1777`) virtualize only `alBufferCallbackSOFT` streams; static OpenAL buffers run on real mixer threads and finish during a pause (unlike Retail's frame-stepped [dsound.cpp](../tools/retail_standins/dsound.cpp) `:21-26`). `DrainWorkers()` runs at `HarnessTick` (`:1424-1433`), *before* `Shim_SDL_PumpEvents`. Workers still read real `QPC`/`GetTickCount` (`:1419, :1474`), `g_baseTick` uses real uptime ([H-178](issues/H-178/README.md)), and knockback already splits 2/4 under drain ([H-170](issues/H-170/README.md)). | Freeze inside `HarnessTick` right after `DrainWorkers()` (or re-drain on unfreeze before `IOManager::UpdateQueue`). Virtualize non-callback OpenAL source state by byte length and format. Require `>= 4/5` `.ess` reproduction from the parent save node rather than bit-identical `shim_state.jsonl`. |
| The driver reads nearby actors, quest stages, inventory and open menu entries from live memory every turn (`Needs images: No`). | `SamplePdbStatePod` ([vib_sdl2_shim.cpp](../tools/vib_shim/vib_sdl2_shim.cpp) `:1932-2388`) reads 11 scalar player/sky fields via 7 PDB symbols and 23 offsets, and goes blind without a PDB ([H-129](issues/H-129/README.md)). Retail's [d3d9.cpp](../tools/retail_standins/d3d9.cpp) (`:273-281`) logs only `mode`, `cellid`, `cflags` and pose, and captures no console text ([H-139](issues/H-139/README.md)), which is why [micro_fuzz.py](../src/vibqa/runners/micro_fuzz.py) (`:1495-1508`) skips all console assertions against Retail and diffs `.ess` saves instead. Walking 52 Gamebryo `Menu`/`Tile` trees ([coverage_audit.py](../src/vibqa/compare/coverage_audit.py) `:22-74`) in both 32-bit and 64-bit memory is high-maintenance and masks visual layout bugs. | **Save-as-State + Menu Images.** Read quests, inventory, stats, globals and actor records from quiet `.ess` saves via `parse_ess()` ([ess_diff.py](../src/vibqa/compare/ess_diff.py) `:298-470`). Keep live memory telemetry thin: add only crosshair target (`pActivatePickRef`) and `iActiveMenuID`. Send one `640x480` frame (or local OCR boxes) to the driver **only** when `mode == 2`, so 90% of world turns stay text-only while menus exercise real hit-testing ([G-04](issues/G-04/README.md), [G-24](issues/G-24/README.md), [G-47](issues/G-47/README.md), [G-110](issues/G-110/README.md)). |
| Turn durations should be recorded in gameplay frames (`mode == 1`), leaving out loads and menus. | Gameplay frame counts break across `60 Hz`, `240 Hz` and `--shim-jitter` VRR ([H-183](issues/H-183/README.md), [H-184](issues/H-184/README.md), [H-185](issues/H-185/README.md)), stand still at zero throughout `mode == 2` menus, and drift across engines under spawn push-out ([G-54](issues/G-54/README.md), [G-78](issues/G-78/README.md)), menu-close lag ([H-102](issues/H-102/README.md)) and random voice line lengths ([G-43](issues/G-43/README.md)). | Specify turns with **mode-scoped virtual milliseconds plus an `until` termination predicate** and normalized `[0..1, 0..1]` menu coordinates. Store the realized frame span alongside the turn for same-build replay and `#104` `@repro` compilation. |
| Retail defines truth (`"a bug is an outcome Retail never produces"`), and Rung 3 runs fixed probes inline at milestones. | Treating Retail as infallible hides real 2006 engine and quest defects shared by both binaries (for example [G-100](issues/G-100/README.md) hardcoded `256px` shadow taps or vanilla quest softlocks), while flattening every Rung 3 probe to noon clear weather erases midnight and storm defects ([G-112](issues/G-112/README.md), [G-113](issues/G-113/README.md)). | Decouple live play from a **Scenario Distillery** that preserves the discovered weather and hour in queued `vibqa run-ab` scenarios, and classify outcomes on a **four-way differential matrix** separating port regressions from original 2006 defects. |

### Cheapest test of freeze equivalence (answers pass 1 question 1)

Do not build turn-based stepping or a Weye turn compiler first to test whether freezing breaks `--drain-workers`. [vib_sdl2_shim.cpp](../tools/vib_shim/vib_sdl2_shim.cpp) (`:3542-3569`) already implements `VIBQA_REAL_FRAME_US`, `VIBQA_REAL_FRAME_FROM` and `VIBQA_REAL_FRAME_TO` (safe when `iRHIWorkerThreads=0`, the shim default). Run existing deterministic scripts (`s_door_exit`, `s_dialogue_barter`, `s_npc_brawl`) twice with `--shim --drain-workers`: once with `VIBQA_REAL_FRAME_US=0`, and once with `VIBQA_REAL_FRAME_US=1500000` (a 1.5 s wall-clock stall per frame) over a 10-frame active window. Diff `shim_state.jsonl`, `Harness.log` audio counters and `qa_end.ess`. Zero code is required.

### Concrete engine-neutral schemas: `Observation`, `Turn` and `Claim`

Split state into a **hot per-turn delta** (~100 tokens) and **pull-only queries** against the latest quiet `.ess` save and a static `Oblivion.esm` SQLite index (answers pass 1 questions 3 and 4).

| Tier | Source | Fields | Sent when |
|---|---|---|---|
| Hot turn state | Shim / stand-in telemetry joined with static `Oblivion.esm` names | `turn_id`, `parent_node_id`, `mode`, `active_menu_id`, `pose` (`cell_id`, ESM `cell_name`, `world_xy`, `pos`, `pitch_rad`, `yaw_rad`), `vitals` (`hp`, `mp`, `fatigue`), `world` (`game_hour`, `weather_id`, `in_combat`), `crosshair` (`pActivatePickRef` resolved to ESM `base_id`, `form_type`, `name`, `dest_cell_id`, `locked`), `nav_summary`, `stop_reason` | Every turn (delta-compressed) |
| Menu view | Frozen framebuffer capture | One `640x480` PNG (`menu_image_id`) with normalized `[0..1, 0..1]` grid ticks | Only when `mode == 2` or on explicit `inspect_view` |
| On-demand snapshot | `parse_ess()` on latest quiet `.ess` ([ess_diff.py](../src/vibqa/compare/ess_diff.py)) + `Oblivion.esm` index | `query_save("inventory" \| "quests" \| "stats" \| "cell_changes")` and `query_esm("quest_targets" \| "cell_doors" \| "cell_actors")` | Only when requested by the driver or evaluated by the judge |

**`Turn` record** (portable closed-loop intent plus realized same-build trace):

```json
{
  "schema": "vibqa.turn.v1",
  "session_id": "S042",
  "turn_id": 14,
  "parent_node_id": "N003",
  "intent": "Walk to Aelwin's front door and exit to Weye",
  "action": {
    "kind": "nav_to_ref",
    "target": {"ref_id": "0x000313B7", "base_id": "0x00028D7B"},
    "interact": "activate",
    "controls": {"run": true, "sneak": false}
  },
  "until": {
    "any_of": [
      {"pred": "cell_changed", "to_cell_id": "0x00007BC4"},
      {"pred": "mode_entered", "mode": 2}
    ],
    "timeout_active_ms": 8000
  },
  "realized": {
    "engine": "viblivion",
    "virtual_fps": 60,
    "world_frame_span": [12, 168],
    "active_ms": 2266.7,
    "raw_events_ref": "turns/t0014_shim.txt"
  }
}
```

Allowed physical `action.kind` primitives: `nav_to_ref`, `nav_to_point`, `combat_engage` (bounded reflex policy), `hold_controls` (keys, relative mouse rate, virtual pad axes, `duration_active_ms`), `menu_click` (`norm_xy` in `[0..1, 0..1]`, mapped to cursor homing plus resolution- and `iUIScale`-adjusted relative offsets), `menu_key`, and `wait_quiet_and_save` (waits `>= 24` quiet frames past any HUD/menu fade lock per [H-06](issues/H-06/README.md) before saving). Never allow `DoFacePod` or console movement in natural play. Address placed entities by persistent `0x00xxxxxx` FormID and dynamic `0xFFxxxxxx` spawns by selector `{"spawn_of_base": "0x0001C6D1", "cell": "current", "nearest_to": "player"}` ([H-136](issues/H-136/README.md); fix [H-172](issues/H-172/README.md) so `ess_diff.py` decodes created-actor positions).

**`Claim` record** (evaluated identically on Retail and viblivion over `parse_ess()` outputs, needing zero console text and zero edits to `standins_sha256` per [H-33](issues/H-33/README.md), [H-40](issues/H-40/README.md), [H-139](issues/H-139/README.md)):

```json
{
  "schema": "vibqa.claim.v1",
  "claim_id": "uesp.ms11.accept_quest",
  "source": {"kind": "uesp_walkthrough", "url": "https://en.uesp.net/wiki/Oblivion:Go_Fish", "rev_id": 2841920},
  "when": [
    {"src": "ess.pre", "path": "quest_stage.0x0001EA68", "op": "<", "val": 20},
    {"src": "ess.pre", "path": "pc_cell_id", "op": "in", "val": ["0x000313B2", "0x00007BC4"]}
  ],
  "expect": [
    {"src": "ess.post", "path": "quest_stage.0x0001EA68", "op": ">=", "val": 20}
  ],
  "forbid": [
    {"src": "ess.post", "path": "se_crime_gold", "op": ">", "ref": "ess.pre.se_crime_gold"}
  ],
  "retail_status": "untested"
}
```

### Smallest world navigator and 0-token combat reflex loop

`viblivion-qa` currently has no `Oblivion.esm` reader ([config.py](../src/vibqa/config.py) `:31` and [doctor.py](../src/vibqa/doctor.py) `:203` only check file existence). Do not parse NIF collision geometry or Havok navmeshes. Build a ~250-line offline `struct` + `zlib` indexer over `Data/Oblivion.esm` and active `Plugins.txt` files (reusing the TES4 subrecord framing in [ess_diff.py](../src/vibqa/compare/ess_diff.py) `:2021-2046`) to extract:

1. **`CELL` (`0x30`) and `WRLD` (`0x41`):** interior flags (`DATA`), water height (`XCLW`) and exterior `4096 x 4096 u` grid coordinates (`XCLC`).
2. **`PGRD` (`0x44`, per cell):** `PGRP` (`16 B` nodes: `x, y, z, degree` routed around furniture, stairs and bridges), `PGRR` (`uint16` local edges), and `PGRI` (`16 B` cross-cell exterior stitch edges), masked at runtime by `.ess` `pathgrid_disabled` ([ess_diff.py](../src/vibqa/compare/ess_diff.py) `:922-927`).
3. **Placed `REFR`/`ACHR` and base `DOOR`/`NPC_`/`CONT`/`ACTI`:** `DATA` pose, `XTEL` (`32 B` loading-door destination ref and arrival pose, overridden by `.ess` `ExtraTeleport` tag `0x32` at `:1192-1196`), `XLOC` lock data (overridden by `.ess` `ExtraLock` tag `0x31` at `:1172-1177`), and `FULL` display names.

**Runtime steering (~300 lines, 0 tokens, answers pass 1 question 5):**

- **Two-level A\*:** route across `XTEL` door portals between cells (skipping locked doors without a key unless lockpicking is permitted), then route across `PGRD` nodes in the active cell or 3x3 exterior neighborhood, snapping the player to the nearest node with `|dz| < 128 u` so multi-floor interiors never snap through ceilings.
- **Physical aiming:** convert yaw error and final-approach pitch error (aimed at target `z + half_height - eye_height` within `150 u` so floor trapdoors and low containers hit the reticle) into relative `mouse_move` pulses (`~500 counts/rad` at default sensitivity, [dinput8.cpp](../tools/retail_standins/dinput8.cpp) `:4`) while holding `W`.
- **Four-stage unstuck ladder** (triggered when horizontal travel `< 12 u` over `500 ms` of held `W` in `mode == 1`): (1) strafe-jiggle `A` `250 ms` then `D` `500 ms` with `W` held to clear chair legs and doorway NPCs ([H-11](issues/H-11/README.md)); (2) backstep `S` `200 ms` then `W + Jump` to clear low sills and hearth stones ([G-60](issues/G-60/README.md)); (3) if an unlocked non-`XTEL` hinged `DOOR` sits within `140 u` of the blocked edge, aim and tap `Activate` once, otherwise mark the `PGRD` edge blocked (`cost = inf`) and re-run A\*; (4) after two failed re-routes, freeze and return `stop_reason = "stuck"` to the driver.
- **Tactical reflex loop (0 tokens during routine fights):** dungeon runs cannot afford one LLM call per sword swing. The driver picks an encounter policy (`melee_block_heal_40pct`, `kite_ranged`, `flee_to_ref`, `yield_to_guard`), and authored motor code tracks the hostile actor's yaw/pitch and cycles attack/block for up to `4 s` of active time, interrupting immediately to the driver on `hp < threshold`, target death, new attacker, broken weapon, empty ammo/magicka, `mode != 1` or `stuck`.

### How to cover every quest, a full playthrough and general exploration

Eight uncoordinated AI sessions launched from `weye.ess` will loop in Level-1 areas forever and miss level-gated shrines (Lv 2–20+), high-tier leveled lists (`LVLC`/`LVLI` at Lv 5/10/15/20+), and 20-hour save-accumulation bugs. Do not invent a complex multi-agent society. Extend the offline `Oblivion.esm` indexer and plug **four concrete job types** into the existing SQLite `jobs` queue ([db.py](../src/vibqa/db.py), [worker.py](../src/vibqa/worker.py)):

1. **Extract the machine-readable quest graph from `Oblivion.esm` + `DLCList.txt`:** parse every playable `QUST` (`~220+` quests), its `INDX`/`CNAM` journal stages, its `QSTA` compass target references and `CTDA` conditions, and every `SetStage <Q> <S>` edge in `SCTX` script text and `DIAL`/`INFO` result scripts. For ~80% of quest stages, `QSTA` plus `.ess` actor/ref positions gives the exact target `(cell_id, pos)` without an LLM searching the world; the driver model is needed only for dialogue choices, unmarked riddles/tailing, inventory rules and unexpected blockers.
2. **Four SQLite ticket kinds (`ai_tickets` table):**
   - **`quest_edge`:** load save node `N`, advance one quest from stage `A` to `B` under natural rules (`tgm = 0`, zero console injections), verify `parse_ess()` post-state, and commit save node `N'`. A **full playthrough spine** is simply a sequential chain of `quest_edge` tickets from `PrisonCell01` character generation (catching tutorial and DLC startup races such as [G-108](issues/G-108/README.md)) through Main Quest, Shivering Isles and Knights of the Nine across Levels 1–20+. Guilds, Daedric shrines, master trainers and city quests fork off hub anchor nodes in parallel, branching twice at mutually exclusive choices (Mania vs Dementia, Dark Brotherhood bonus vs loud kill, Glarthir outcomes).
   - **`cell_clear` (general exploration):** fork the nearest exterior save node, enter an unvisited `Oblivion.esm` interior `CELL` or exterior grid sector, traverse `PGRD` to its maximum-depth room/Sigil Keep, interact with containers/switches, exit cleanly, and emit postcards to the Scenario Distillery.
   - **`fault_probe` (adversarial sequence-breaking & UESP `Bugs`):** fork a disposable copy of a `quest_edge` node (never promoted to the spine), apply one deterministic perturbation from a fixed six-action catalog—`wait_73h` (cell respawn), `save_reload_mid_action` ([G-81](issues/G-81/README.md)), `acquire_qsta_target_before_stage`, `crime_jail_roundtrip` ([H-58](issues/H-58/README.md)), `fast_travel_with_active_summon` ([G-53](issues/G-53/README.md)), or a compiled UESP `Bugs`-section claim—then run the `quest_edge` and check whether the quest softlocks or diverges from Retail.
   - **`distill_ab` and `stress_replay` (0-token harness tickets):** execute generated visual-parity scenarios against Retail and replay completed spine edges under `VIBQA_FORCE_HIGH_VA=1`, `--guard-heap 1/2`, `240 Hz` / `--shim-jitter`, `1080p`/`4K` `iUIScale`/`iSceneScale` ([H-26](issues/H-26/README.md)), and bidirectional [cross_save.py](../src/vibqa/runners/cross_save.py) checks.
3. **Practical blockers that would otherwise stall a playthrough:**
   - *Character maintenance between tickets:* before claiming a natural `quest_edge`, a rule check on `parse_ess()` schedules a maintenance sub-turn using stored UI skills (`NegotiateMenu`, `RepairMenu`, chapel altar, `LockPickMenu` `Auto Attempt` per [H-08](issues/H-08/README.md), 4-wedge `PersuasionMenu`/bribe per [s_dialogue_barter.txt](../scenarios/scripts/s_dialogue_barter.txt)) whenever encumbrance `> 80%`, gear health `< 50%`, lockpicks `< 10`, potions `< 5`, or disease/attribute damage is present.
   - *Fork-to-isolate & human bridge fallback:* ~15% of Oblivion stages involve unmarked puzzles, strict stealth tailing or fragile cutscenes. Cap retries at 3 from the parent save node. Never type `setstage` on the spine. Mark a 3x-stalled ticket `NEEDS_BRIDGE_OR_TRIAGE`: if triage rules out a game bug, a human at the WebUI fills the same role interface for 30 seconds to commit a clean bridge save so downstream quests keep moving; if an engine bug blocks a questline before a fix lands, allow an explicitly quarantined `injected` scout branch that cannot count toward natural quest completion.
   - *Engine C++ hazard targeting:* supplement filename heuristics in [coverage_audit.py](../src/vibqa/compare/coverage_audit.py) (`:661-742`) with periodic function-hit collection on a profiled `Oblivion64.exe` build intersected with [x64_audit.py](../src/vibqa/compare/x64_audit.py) (`TES4_PTR64`, `TES4_FPS_UNLOCK`, `SaveGameData`), prioritizing tickets that exercise zero-hit high-hazard C++ files (`SigilStoneMenu`, `RechargeMenu`, unhit `TESScriptFunctions` opcodes).

### The Scenario Distillery: visual parity without pinning live play

Judging Retail pixel parity inside a free-play session either forces `tai`/`fw`/`tg` pins that ruin gameplay ([H-94](issues/H-94/README.md), [H-95](issues/H-95/README.md)) or drowns in cloud, grass and wander noise ([G-43](issues/G-43/README.md), [H-158](issues/H-158/README.md), [H-63](issues/H-63/README.md)). Separate discovery from visual parity inspection:

1. **Harvest postcards during unpinned play.** Emit a postcard candidate `(node_save.ess, trigger_meta)` whenever a session visits a new lighting/worldspace/weather combination, equips a new weapon/armor/magic-shader family ([G-111](issues/G-111/README.md)), opens a newly populated UI menu ([G-24](issues/G-24/README.md), [G-110](issues/G-110/README.md)), or trips a local anomaly detector.
2. **Template A — Seed-save paired scenario (0 tokens, works 20 hours into a save).** Stage `node_save.ess` into both sandboxes (loaded on Retail by `_RETAIL_CONTINUE_PRELUDE` in [cross_save.py](../src/vibqa/runners/cross_save.py) `:44-60` and on viblivion by `sHarnessLoadSave`). At `world_entry + 35` frames, emit one console pin block that locks the **discovered** `ess.sky_weather.cur_weather` (`fw <id> 1`) and `ess.globals[GameHour]` (preserving midnight windows or storms rather than overwriting with noon clear sky), freezes AI (`tai`, `tdetect`), applies `tg` only on grassy exterior terrain, waits 35 frames past the console fade lock, and runs a 200-frame inspection choreography (1st-person weapon ready, `+90°` yaw, `-25°` pitch floor/water, 3rd-person character, and relevant menu tabs + `qa_end.ess`). Queue as a normal `vibqa run-ab` job so [orchestrator.py](../src/vibqa/compare/orchestrator.py) and WebUI **Compare** produce standard region scores, HUD template checks ([H-77](issues/H-77/README.md)) and blink diffs.
3. **Template B — Standalone `weye.ess` + `@repro` minimizer.** When Template A surfaces a real diff, automatically test whether `weye.ess` + `coc <cell>` (or `player.PositionWorld` in `#104` `@repro`, [repro/README.md](repro/README.md)) + minimal equipment/weather setup reproduces the delta. If it does, emit both a git-lightweight `scenarios/scripts/s_<slug>.txt` and standalone `Oblivion64.exe` `@repro` steps ([../AGENTS.md](../AGENTS.md) §2); otherwise retain the `(node_save.ess, s_cand_*.txt)` pair. Discard 99%+ clean duplicates unless they add a newly covered menu, command, weather/time state or macro file in [coverage_audit.py](../src/vibqa/compare/coverage_audit.py).

### Functional triage, Rung 1.5 self-consistency and blind-spot nets

For every Rung 2–5 check, distinguish the observed difference from its effect on the player. Apply the [investigation policy](AI_PLAY_INVESTIGATION.md#functional-parity) before filing a defect.

| `viblivion` | Retail `1.2.0416` | Classification and handling |
|---|---|---|
| Different route, timing, appearance or fight outcome | No rule violation or player impact established | Retain a low-priority observation such as [G-123](issues/G-123/README.md). A loss of comparable conditions leaves the underlying claim unverified. |
| Confirmed crash, corruption, broken presentation or violated game rule | Clean under equivalent conditions | **`PARITY_REGRESSION`**. Minimize via Template B. Set severity from impact and reproducibility. Prioritize crashes, lost progress and corruption. |
| Passes or differs cleanly | Fails or behaves differently | Investigate **`UNINTENDED_DIVERGENCE`** only if the difference changes required behavior. Check x64 pointer/hash order ([G-74](issues/G-74/README.md)) or an unapproved behavior change ([G-98](issues/G-98/README.md)). |
| Fails engine, quest or visual invariant | Fails identically | **`VANILLA_2006_DEFECT`:** record with save and repro in a separate vanilla-bug ledger (like [G-100](issues/G-100/README.md)). Never fail a Retail parity sweep on it and never mislabel it a port regression. |
| Contradicts guide; no invariant broken | Matches `viblivion` 1:1 | **`SOURCE_ERRATUM`:** mark claim `contradicted` ([G-101](issues/G-101/README.md), [G-102](issues/G-102/README.md), [G-103](issues/G-103/README.md), [G-109](issues/G-109/README.md), [G-112](issues/G-112/README.md)) so future sessions skip it. |

**When no Retail comparison or guide applies — add Rung 1.5 (Self-Consistency & ESM Laws, 0 tokens):**

- **Multi-FPS / VRR trajectory & exposure invariance:** replay sampled milestone edges on `Oblivion64.exe` at `60 Hz` vs `240 Hz` and `--shim-jitter` ([run_physics_fps_matrix.py](../tools/run_physics_fps_matrix.py)), comparing trajectories (`compare_multi_fps_trajectories` in [state_diff.py](../src/vibqa/compare/state_diff.py)) and end-frame luma (catches [G-15](issues/G-15/README.md), [G-16](issues/G-16/README.md), [G-19](issues/G-19/README.md), [G-35](issues/G-35/README.md), [G-85](issues/G-85/README.md)–[G-95](issues/G-95/README.md) and the `240 Hz` `HDR006.pso` FP16 adaptation stall in [G-113](issues/G-113/README.md)).
- **Visual + `.ess` save/reload idempotence:** at quiet milestones, compare both `compare_ess_files(pre, reloaded)` and `compare_images(pre_png, reloaded_png)` after 5 settle frames; catches bound-weapon/effect loss on quickload ([G-81](issues/G-81/README.md)) and load crashes ([G-104](issues/G-104/README.md)) without Retail.
- **`Oblivion.esm` and causal laws:** `XTEL` transitions must land in the declared cell within `150 u` of exit coordinates; barter and equip operations must conserve `gold` and item counts; `SPEL` casts must deduct magicka or apply an `ActiveEffect`; `LoadingMenu` (`1007`) open `> 5 s` virtual time flags [G-105](issues/G-105/README.md); unobstructed flat `PGRD` movement with `W` held must advance `> 20 u/s` ([G-89](issues/G-89/README.md), [I-06](issues/I-06/README.md)).
- **Continuous x64 memory stress:** run half of concurrent sessions with `VIBQA_FORCE_HIGH_VA=1` ([H-16](issues/H-16/README.md)) and periodic `--guard-heap` replays so 32-bit pointer truncations ([G-09](issues/G-09/README.md)) and UAFs ([G-47](issues/G-47/README.md), [G-53](issues/G-53/README.md)) crash immediately at Rung 1.

**What still slips through turn-end stills and stationary probes, and the cheapest net for each:**

| Blind spot | Real examples from tracker | Cheapest net |
|---|---|---|
| Motion-only temporal flicker | Clip-plane Z-fighting ([G-97](issues/G-97/README.md)), face self-shadow swimming ([G-100](issues/G-100/README.md)), plant reticle flicker ([G-106](issues/G-106/README.md)), map tooltip flicker ([GH-38](issues/GH-38/README.md)) | Capture one **3-frame micro-burst (`f-2, f-1, f`) mid-turn** during active yaw/movement and flag tiles with high pixel sign-flip rates (`sign(I[t]-I[t-1]) == -sign(I[t-1]-I[t-2])`, `\|Δ\| > 12`, 0 tokens). |
| Steady-state exposure blowout without sudden jump | Stacked `HDR+Bloom` washing noon roads, snow and chapels to white ([G-109](issues/G-109/README.md), [G-112](issues/G-112/README.md), [G-113](issues/G-113/README.md)) | Local single-frame check flagging non-sky scene `% clipped white (>= 250) > 30%`, triggering immediate Template A distillation. |
| Transient mid-turn combat/magic visuals | Frost-impact glow decay ([G-82](issues/G-82/README.md)), arrow drop arc ([G-86](issues/G-86/README.md)), ragdoll fling ([G-90](issues/G-90/README.md)) | Event-triggered 3-frame burst on spell impact / actor knockdown; distill combat edges as short action postcards rather than stationary poses. |
| Real-time present pacing, resize & device hotplug | VSync-off stutter ([G-114](issues/G-114/README.md)), window/title resize ([G-79](issues/G-79/README.md), [G-115](issues/G-115/README.md), [G-116](issues/G-116/README.md)), audio device switch ([G-117](issues/G-117/README.md)) | Out of scope for virtual-clock headless AI play. Keep in a separate lightweight Tier-0 / desktop smoke suite; always end AI sessions via `Alt+F4`/`qqq` to cover shutdown UAFs ([G-53](issues/G-53/README.md)). |

### Phased build ladder, smallest first build and stop conditions

| Phase | Concrete deliverables | Realistic coverage ceiling |
|---|---|---|
| **Phase 1: Vertical slice (~1,100 LoC CLI)** | Defer the new WebUI page and defer the Retail live `dinput8` variant (Rungs 1–3 launch Retail as-is from `.ess` saves). Build: (1) opt-in `VIBQA_TURN_PIPE` freeze-at-`HarnessTick` + `pActivatePickRef`/`iActiveMenuID` + static OpenAL duration in [vib_sdl2_shim.cpp](../tools/vib_shim/vib_sdl2_shim.cpp); (2) offline `Oblivion.esm` `CELL`/`PGRD`/`XTEL`/`QUST` indexer; (3) two-level A\* navigator + 1-image-per-menu driver; (4) `quest_edge` runner + Template A Scenario Distillery. | Proves end-to-end quest play, cross-save probes and visual-parity scenario generation on one multi-cell quest (*Go Fish*, `MS11`) from unedited `weye.ess` (with Aelwin enabled, handling [H-11](issues/H-11/README.md) naturally). |
| **Phase 2: SQLite DAG & Spine** | Wire `ai_tickets` (`quest_edge`, `cell_clear`, `distill_ab`, `stress_replay`) into [worker.py](../src/vibqa/worker.py); add between-ticket merchant/altar maintenance, 0-token combat reflexes, Template B minimizer, and the 30 s human WebUI bridge fallback for 3x-stalled puzzle edges. | ~80–85% of the ~220 quests and ~95% of dungeons autonomously; remaining ~15% unmarked/stealth/cutscene edges bridged cleanly without stalling the playthrough spine. |
| **Phase 3: Adversarial & Code-Hit Loop** | Add `fault_probe` 6-perturbation forks, UESP `Bugs` claim compiler, profiled `Oblivion64.exe` function-hit join against [x64_audit.py](../src/vibqa/compare/x64_audit.py), and the Live AI Sessions WebUI page. | Systematic coverage of sequence-break bugs, vanilla 2006 defects and unhit high-hazard C++ paths. |

**Stop or pivot rules:**

1. **Stop `--drain-workers` turn replay** if stepped runs diverge from full-speed replays in `> 2/5` `.ess` comparisons after static OpenAL virtualization and post-pause re-drain; pivot to fixing `BackgroundClone` starvation under `--thread-sched` ([H-177](issues/H-177/README.md)) or executing short `#104` `@repro` segments between saves.
2. **Stop custom `PGRD` steering** if cell-traversal stuck rate exceeds `30%` after the four-stage unstuck ladder; pivot to fast `XTEL`/marker hops plus local steering only within `250 u` of interactions.
3. **Stop freeform AI discovery** if, across 2 game-hours on a historical pre-fix build with seeded bugs (`G-24`, `G-35`, `G-113`), confirmed defect + coverage-expanding scenario yield per GPU-hour trails `micro_fuzz.py` + scripted sweeps, or false incidents exceed `5:1` after Rung 1.5 and Template A filtering.

### Evidence checked and unverified assumptions

- **Checked in this checkout (`952df0c` + local working-tree diff):** [../AGENTS.md](../AGENTS.md), [ISSUE_TRACKER.md](ISSUE_TRACKER.md), [repro/README.md](repro/README.md), [SCENARIO_IDEAS.md](SCENARIO_IDEAS.md), [H-31](issues/H-31/README.md), [H-58](issues/H-58/README.md), [H-69](issues/H-69/README.md), [H-81](issues/H-81/README.md), [H-83](issues/H-83/README.md), [H-121](issues/H-121/README.md), [H-130](issues/H-130/README.md), [H-134](issues/H-134/README.md), [H-136](issues/H-136/README.md), [H-139](issues/H-139/README.md), [H-170](issues/H-170/README.md), [H-172](issues/H-172/README.md), [H-173](issues/H-173/README.md), [H-174](issues/H-174/README.md), [H-177](issues/H-177/README.md), [H-178](issues/H-178/README.md), [H-187](issues/H-187/README.md), [G-43](issues/G-43/README.md), [G-57](issues/G-57/README.md), [G-97](issues/G-97/README.md), [G-105](issues/G-105/README.md), [G-113](issues/G-113/README.md); [vib_sdl2_shim.cpp](../tools/vib_shim/vib_sdl2_shim.cpp) (including uncommitted `VIBQA_HEADLESS` and virtual `pad_axis` edits), [binkw32.cpp](../tools/retail_standins/binkw32.cpp), [dinput8.cpp](../tools/retail_standins/dinput8.cpp), [d3d9.cpp](../tools/retail_standins/d3d9.cpp), [dsound.cpp](../tools/retail_standins/dsound.cpp); [viblivion_runner.py](../src/vibqa/runners/viblivion_runner.py), [retail_oracle.py](../src/vibqa/runners/retail_oracle.py), [cross_save.py](../src/vibqa/runners/cross_save.py), [micro_fuzz.py](../src/vibqa/runners/micro_fuzz.py); [ess_diff.py](../src/vibqa/compare/ess_diff.py), [state_diff.py](../src/vibqa/compare/state_diff.py), [image_diff.py](../src/vibqa/compare/image_diff.py), [subsystem_diff.py](../src/vibqa/compare/subsystem_diff.py), [orchestrator.py](../src/vibqa/compare/orchestrator.py), [coverage_audit.py](../src/vibqa/compare/coverage_audit.py), [x64_audit.py](../src/vibqa/compare/x64_audit.py); [s_door_exit.txt](../scenarios/scripts/s_door_exit.txt), [s_dialogue_barter.txt](../scenarios/scripts/s_dialogue_barter.txt), and [run_physics_fps_matrix.py](../tools/run_physics_fps_matrix.py).
- **Inferred or unverified (no game runs executed; `..\viblivion` untouched):**
  - *Inferred:* `VIBQA_REAL_FRAME_US >= 1500000` under `--drain-workers` will diverge on scenarios with active non-callback OpenAL SFX or `Sleep`-polling workers ([vib_sdl2_shim.cpp](../tools/vib_shim/vib_sdl2_shim.cpp) `:1723, :3430, :3921`).
  - *Unverified:* exact `InterfaceManager` x64 offsets or PDB symbols for `pActivatePickRef` and `iActiveMenuID`, and which `AudioOpenAL.cpp` sound categories use static buffers versus `alBufferCallbackSOFT`.
  - *Unverified:* empirical `PGRD` stuck rate across cluttered interiors/wilderness slopes and hosted-model click accuracy on normalized `[0..1, 0..1]` `640x480` menu screenshots (Persuasion wedges, scrollbars, dialog topics).
  - *Note on pass 1's caller-split RNG idea:* [G-43](issues/G-43/README.md) proves SpeedTree (`0x007A491D`), grass (`0x007C4FE4`) and FaceGen (`0x006F6A23`) call CRT `srand()` directly on the main thread, overwriting `Random()`'s shared per-thread state; hooking `Random()` alone cannot isolate gameplay rolls without also virtualizing CRT `srand`/`rand` per caller.

### Ordered first tests

1. **Zero-code freeze equivalence (`VIBQA_REAL_FRAME_US`).** Run `s_door_exit`, `s_dialogue_barter` and `s_npc_brawl` with `--shim --drain-workers` at `VIBQA_REAL_FRAME_US=0` versus `1500000` across a 10-frame active span. **Pass:** `compare_ess_files` reports `0` discrete failures and `Harness.log` audio counters match in `>= 4/5` runs (after static OpenAL virtualization if audio drifts). **Fail:** persistent state or quest/combat divergence `> 1/5` runs -> fix `DrHkSleep` / `HarnessTick` freeze point before writing the turn pipe.
2. **ESM indexer + `PGRD`/`XTEL` zero-model navigation.** Index `Data/Oblivion.esm` and drive 10 multi-room/door routes (Weye house -> exterior -> Wawnet Inn upstairs; IC Market District -> Jensine's shop; one Ayleid ruin entrance -> deepest `PGRD` room -> exit) using only physical `mouse_move` + `W` + unstuck stages, 0 model tokens. **Pass:** `>= 8/10` routes reach target within `120 u` and exit cleanly. **Fail:** `< 8/10` -> inspect `PGRD` floor-snap/door-open failures before adding a model driver.
3. **Save-backed `Claim` and menu-image click check.** From `weye.ess` (with Aelwin enabled), run the `MS11` opening dialogue using 1 frozen `640x480` image in `DialogMenu`, save `N001.ess`, evaluate the `parse_ess()` claim for `MS11 >= 20` on both viblivion and Retail (`cross_save.py` + short probe), and test a deliberately falsified reward claim. **Pass:** `MS11` advances naturally in `<= 5` menu clicks, valid claim certifies `passed`, falsified claim marks `SOURCE_ERRATUM` (`contradicted` on Retail). **Fail:** menu clicks miss `> 2` times per menu or `.ess` round-trip fails.
4. **Template A Scenario Distillery on historical bugs.** Feed three milestone saves—one facing a 30-spell `MagicMenu`, one holding `WeapGlassBow` exterior/underwater, and one on IC Market noon cobblestones under a vanilla INI—into the Template A compiler and run `vibqa run-ab` on pre-fix builds (`G-24`, `G-111`, `G-113`) versus fixed builds. **Pass:** generated `s_cand_*.txt` scripts run unattended on Retail and viblivion, flag all three pre-fix builds, and score clean on the fixes. **Fail:** pin noise masks any of the three or produces false failures on the fixed build.
5. **End-to-end `MS11` (*Go Fish*) vertical slice.** Complete `MS11` from unedited `weye.ess` through Aelwin dialogue, exterior Lake Rumare `QSTA` slaughterfish kills/looting (via navigator + reflex loop), scale turn-in and reward verification, emitting `>= 3` milestone saves, `1` `60 vs 240 Hz` Rung 1.5 edge replay and `>= 2` distilled scenarios. **Pass:** quest completes with `0` console cheats, `<= 60` driver calls, `<= 40,000` total tokens, and `0` orphaned processes/sandboxes. **Fail:** hits token cap or requires manual console rescue -> profile stuck turns before starting Phase 2.

### Questions for the next reviewer

1. Which exact PDB symbols or struct offsets on `InterfaceManager` expose `pActivatePickRef` (the current crosshair target) and the top interactive `Menu` ID across recent `Oblivion64.exe` builds, and is there a fallback when a build has no PDB ([H-129](issues/H-129/README.md))?
2. In `AudioOpenAL.cpp`, which sound categories use static OpenAL buffers rather than `alBufferCallbackSOFT`, and does `AudioManager::UpdateAudio` branch on `AL_SOURCE_STATE` for static SFX in a way that shifts `Random()` draws or dialogue timing during a multi-second pause?
3. How noisy is raw `SCTX` / `SCHR` `SetStage` parsing across `Oblivion.esm` and the official DLCs—specifically, what fraction of playable quests advance stages indirectly through global variables or item `OnAdd` scripts with no `QSTA` compass target?
4. For `mode == 2` menu turns, does a local OCR pass returning bounding boxes of clickable text tiles beat sending a `640x480` PNG on token cost and click accuracy, especially in scrollable lists (`InventoryMenu`, `MagicMenu`, `DialogMenu`) and non-text widgets (`PersuasionMenu`, `LockPickMenu`, `MapMenu`)?
5. When Template A stages a 15-hour playthrough `.ess` save into Retail and viblivion for a distilled `vibqa run-ab` visual check, how many settle frames after `fw <id> 1` and `tai` are needed so pre-existing mid-flight projectiles, active Havok clutter and `fQuestDelayTime` timers ([H-121](issues/H-121/README.md)) do not introduce false visual diffs?
6. What is the lowest-overhead way to record per-run executed C++ function RVAs on `Oblivion64.exe` (MSVC `/PROFILE`, clang/LLVM SanCov on a dedicated coverage build, or one-shot PDB entry sentinels like `OBLIVION_SENTINELS` in [d3d9.cpp](../tools/retail_standins/d3d9.cpp) `:267`) so `ai_tickets` can target zero-hit [x64_audit.py](../src/vibqa/compare/x64_audit.py) hazard sites automatically?

---

## Review pass 3 • Proving progression, parity and coverage

**Addendum · 13 December 2026 · OpenAI Codex, GPT-6.3 Astra (`gpt-6.3-astra`) · Harness / QA · appended after discussion with the repository owner. Nothing above this line was changed.**

**Summary.** Keep the frozen turns, unpinned natural play, branching saves, configurable model roles and separate visual comparisons. Keep Retail 1.2.0416 as the primary judge. Add a continuous New Game playthrough alongside the save tree. Prove each important transition with the action that caused it and an independent consequence. A successful reload establishes compatibility. To establish parity of an action, start **before** the action on both engines and exercise it independently.

**Decision needed before implementation.** Choose the first piece to build toward a proof of concept (PoC) in which an AI actually plays a basic game session. My recommendation is one opt-in CLI session, one headless game, one configurable driver and one observable goal. Start with a single turn through the real input path. Expand that loop until the AI can leave the Weye house. Make natural acceptance of *Go Fish* the first quest milestone. The implementation choice is still open. No AI gameplay results are available yet.

### The first implementation decision

The first engineering question is whether we can stop at a known input boundary, describe the current state, accept one decision, advance the game and prove what happened. The existing [door script](../scenarios/scripts/s_door_exit.txt) supplies a control. It disables Aelwin to avoid [the greeting](issues/H-11/README.md) and toggles grass. Keep him enabled and leave the world alone in the AI attempt.

1. **Prove one turn.** Start from a private copy of [weye.ess](../sandbox_config/Saves/weye.ess). At a verified main-thread boundary, publish an observation and hold. Test a no-op and one bounded relative turn with a deterministic client. Check the delivered mouse delta, resulting yaw, fresh image, neutral controls and next hold. A second poll must never repeat the delta. This is a transport test.
2. **Put the AI in control.** Give the driver the goal, current pose, actionable target, menu state, recent result and allowed actions. Let it choose a bounded look, move, activate, menu gesture, wait or stop. Use a local controller for the individual steps. Stop on a new target, menu, load, hazard, failure to advance or budget expiry. Return the changed fields. Keep the expected destination and success checks private. No prerecorded turn sequence, console movement or direct yaw writes.
3. **Demonstrate a session.** Vary the initial heading. Let the model change its next action in response to the result, handle an unsolicited greeting and activate the correct door. Keep the first failure before any retry. End with a trace mapping observations to decisions, SDL delivery, observed effects, captures and verdict. Show that omitting activation fails and that a fixed turn misses starts the AI solves.
4. **Keep the scope small.** Use a reviewed Weye fixture first. Defer the general navigator, combat, job graph, live Retail controller, new WebUI and function coverage. A scripted client can validate the protocol. Only a run in which the model chooses actions from fresh observations counts as the AI session PoC.

**Evidence boundary.** I read QA `952df0c11e6f14f143adcfebe4e3e5e9e9738e91` with local changes, including the runner and shim, and relevant engine source at `049b1832a24bb821bf77f4428d0572548691be93`. Engine links below resolve in the sibling checkout. I inspected existing EXE/PDB pairs, the local master and official plugins, and the seed save in memory. The counts below describe those inputs. No game, sweep or build ran. All proposed thresholds need calibration.

### Correct the pilot before scoring it

The installed `Oblivion.esm` SHA-256 starts `a26e21ea8c3041f8`. I inspected the master and ten distinct official plugins in [Plugins.txt](../sandbox_config/Plugins.txt). See the [data manifest](../sandbox_config/data_manifest.json) and [DLC list](../sandbox_config/DLCList.txt). Record the effective load order and resolved overrides for each run.

| Claim or transition | What the records say | What to require |
|---|---|---|
| Weye exit | `000313B7` is Shetcombe Farm, a cell. The interior door `00031412` has base `000253B0` and links to `00031571`. The [prison scenario](../scenarios/scripts/s_wave4_prison_crime_stats_menus.txt) also names this pair. | Observe that target, activation and `000313B2` → `00007BC4`, followed by ten consecutive valid exterior gameplay samples. |
| Quest identity | *Go Fish* is `SQ09`, `00185FEE`. `MS11` is *A Brotherhood Betrayed*. `0001EA68` is a placed `REFR`. | Reject a claim whose expected record type, editor ID and resolved FormID disagree. |
| Accept | Aelwin is `00185FE1`. Dialogue result `INFO 00066F2C` sets stage **10**. | Previously undone stage 10, the natural conversation, then stage 10 done and the matching journal entry. |
| Collect | `SQ09Script` (`00066F28`) polls the count of `00185FE2`. One scale sets 15, two set 20 and twelve set 90. | Verify actual loot and count changes. Allow for polling and several acquisitions between polls. Check the return objective at twelve. |
| Turn in | `INFO 00067DD1` removes twelve scales, grants ring `000C89CB` and sets stage 100. | Verify each delta and the successful journal outcome. Preserve 110 separately. Stage 200 records Aelwin's death and an impossible quest. |

A test for `stage >= 20` misses acceptance and can pass on death. [SetStageDone](../../viblivion/src/TESShared/TESQuest.cpp#L423) raises the current stage only when the new index is higher. Check the exact done bit, the permitted outcome and an independent effect. Missing evidence means **unverified**.

### How much of the quest graph is recoverable? (question 3)

I walked TES4 groups and subrecords, decompressed flagged records and examined `SCPT`, `QUST` and `INFO` script bodies. I compared literal source writes with compiled `SetStage` instructions (`0x1039`), resolving each reference through its script's `SCRO`/`SCRV` table. `SCHR` is metadata. The [script](../../viblivion/src/TESShared/TESScript.cpp#L1982), [stage result](../../viblivion/src/TESShared/TESQuestStage.cpp#L192) and [dialogue result](../../viblivion/src/TESShared/TESTopicInfo.cpp#L367) loaders consume compiled data.

| Static measure | Observed |
|---|---:|
| Raw `QUST` records across the files | 416 |
| Distinct quest editor IDs with nonempty `CNAM` journal text | 271 |
| Of these, quests with no `QSTA` | 12 |
| Of these 271, quests named by a literal stage write in an `OnAdd` block | 54 |
| Compiled `SCDA` bodies inspected | 10,720 |
| Compiled `SetStage` instructions | 3,938 |
| Literal quest/stage pairs matching `SCTX` in order within each body | 3,929 |
| Nonliteral stage instructions | 9 |

The intersection of the no-target and `OnAdd` groups was one quest, `SE30`. `SE30MatrixScript` (`0007E093`) checks matrices in the player's inventory. This is a useful test case. The 271 include support and test records. The fraction of **playable** quests that require an indirect global, package, item or trigger remains unknown. That needs a reviewed catalog, condition tracing and observed routes. The proposed 80–85% quest and 95% dungeon forecasts have no measured basis.

Use source text as a cheap index on these files. Check writes against bytecode and retain unknown operands. A write only proves a possible transition. `FGConversationScript` includes developer test branches that set guild stages. A route planner must establish the triggering event and conditions before proposing that route.

### Split live observations from checkpoint evidence (question 1)

The [save parser](../src/vibqa/compare/ess_diff.py#L208) returned a complete parse for `weye.ess` (SHA-256 prefix `4310669a8834650e`). The 977,850-byte file had 7,452 change records, including 274 quests. The player was level 1 in `000313B2` at game hour 17.5949. Ten local parses took 3.65–5.14 ms each. This excludes writing, game stalls and long-save costs.

`parse_ess()` exposes raw change records. Pass 2's `quest_stage` mapping and complete inventory queries still need implementation. [TESQuest::SaveGame](../../viblivion/src/TESShared/TESQuest.cpp#L530) writes flags, individual stages, done bits, journal item dates and script locals in conditional sections. Decode those sections with [their flags](../../viblivion/src/TESShared/Defines.h#L71). Validate against known journal changes and independent game observations. Reconcile inventory changes with base contents, instances and worn state. Keep unresolved dynamic references ambiguous ([H-136](issues/H-136/README.md), [H-172](issues/H-172/README.md)). Do not assume `se_crime_gold` proves the player's current local bounty.

[GetSavingAllowed](../../viblivion/src/TESShared/TESSaveLoadGame.cpp#L1127) checks dead, dying, AI control and both ends of the menu stack. I found no blanket combat or airborne prohibition in that function. Prefer quiet ground checkpoints as a policy. [H-49](issues/H-49/README.md) documents an arrest dialogue blocking a save. The [24-frame delay](../src/vibqa/runners/retail_oracle.py#L347) protects console typing. It cannot establish save eligibility.

**Live bridge.** Extend the [existing sampler](../tools/vib_shim/vib_sdl2_shim.cpp#L2232). Copy values at the verified boundary. Give every field its source, sample sequence, validity and age. Never expose pointers to the model. I checked the following layouts in three local x64 PDBs. Each matched the EXE's CodeView GUID and age.

| Build directory under `<artifacts_root>/builds` | EXE SHA-256 prefix | `InterfaceManager::pInstance` RVA |
|---|---|---|
| `pr9-road-final` | `b4b474d7ffa04e54` | `0x105EB78` |
| `pr104-plus-pr109` | `922378f741df79a0` | `0x106FCF8` |
| `main-bf510d6-pr109-base` | `220f187623dd3efa` | `0x105DB78` |

| [InterfaceManager](../../viblivion/src/Oblivion/Interface/InterfaceManager.h#L418) member | Offset from the instance in all three PDBs |
|---|---|
| `cMenuMode`, `bLockMenuModeForFade` | `+0x10`, `+0x11` |
| `pCursor`, `pMenusRoot` | `+0x28`, `+0x98` |
| `pOverTileTarget`, `pOverTileMenu` | `+0xF0`, `+0xF8` |
| `pPickRef`, `pCrossHairRef`, `pActivateRef` | `+0x138`, `+0x148`, `+0x150` |
| `pActivatePickLocation`, `iEnterStack[10]` | `+0x160`, `+0x170` |

The [activation path](../../viblivion/src/Oblivion/AI/PlayerCharacter.cpp#L5569) uses [GetActivateREFR](../../viblivion/src/Oblivion/Interface/Interface.cpp#L1952). Read `pActivateRef`. [GetTopMenuID](../../viblivion/src/Oblivion/Interface/Interface.cpp#L1802) checks the cursor and root trait, then uses the [stack top](../../viblivion/src/Oblivion/Interface/InterfaceManager.cpp#L870). Stack ID 1 needs the visible Stats, Inventory, Magic or Map tab. The draft's `pActivatePickRef` and `iActiveMenuID` are the wrong names.

Extend [symbol resolution](../src/vibqa/runners/viblivion_runner.py#L1547) to produce a layout manifest bound to the exact executable hash and debug identity. Test a deliberately mismatched PDB. Without matching symbols or a previously verified manifest, offer reduced image-based play or use a corresponding source build ([H-129](issues/H-129/README.md)). Disable claims and stepping that need unavailable capabilities. The offsets above still need runtime validation.

| Read when | Minimum useful state | Failure handling |
|---|---|---|
| Each step, retained locally | Pose, cell, mode and fade, actionable ref and base, vitals, load and control state, delivered inputs | Stop the action on a transition or invalid critical sample. Send only changes at decision points. |
| During a specific skill | Hover and menu identity, watched quest or item delta, swim state, current threat, target life and position, escort distance | Add narrow validated reads as skills require them. Reacquire a lost target. Escalate or stop if identity is ambiguous. Two extra InterfaceManager reads cannot support combat. |
| At a legal checkpoint | Decoded persistent state, plugin order, parent, turn interval and save hash | Defer a refused save. Commit only a fresh, complete file. Verify reload on a disposable branch. Never present an old snapshot as current. |

### Test the actual freeze boundary (question 2)

[AudioOpenAL](../../viblivion/src/Port/SDL/AudioOpenAL.cpp#L283) installs a callback for secondary sound buffers, including ordinary SFX and voice. The [shim](../tools/vib_shim/vib_sdl2_shim.cpp#L1692) already virtualizes attached callback sources and their playback state. [Dialogue](../../viblivion/src/Oblivion/Interface/Menus/DialogMenu.cpp#L266) and [audio updates](../../viblivion/src/Oblivion/Audio/AudioManager.cpp#L3668) consult playback status. Drop the proposed static SFX duration emulator from Phase 1.

[MP3 music](../../viblivion/src/Port/SDL/MusicMp3.cpp#L95) uses queued buffers and a worker. [Music completion](../../viblivion/src/Oblivion/Audio/AudioManager.cpp#L3392) can lead to another [random track choice](../../viblivion/src/Oblivion/Audio/AudioManager.cpp#L2016). A pause near track end could change subsequent draws. That effect is inferred. Test music enabled and disabled separately, including a known track ending during the delay.

[RealFrameFloor](../tools/vib_shim/vib_sdl2_shim.cpp#L3542) limits present cadence over raw world-relative frames. [Script time](../tools/vib_shim/vib_sdl2_shim.cpp#L355) subtracts paused frames. A paced run can expose sensitivity. It cannot validate a hold after the [once-per-frame drain](../tools/vib_shim/vib_sdl2_shim.cpp#L1423). [Sleeping workers](../tools/vib_shim/vib_sdl2_shim.cpp#L3921) can wake during the hold.

Compare repeated unpaused runs, zero-delay stepping and 0.5, 2 and 10 s holds at the proposed boundary. Verify main-thread ownership, effective `iRHIWorkerThreads=0`, active drain, tracked workers and timeouts. Record an input-poll ordinal, attempted and successful presents, wall time, gameplay and menu virtual time, loads and delivered edges. Inspect `VIBQA_AUDIO_LOG=1`, dialogue transitions and the first state divergence. Keep a wall-clock watchdog during loads and inference. Include [H-170 knockback](issues/H-170/README.md) alongside Weye and dialogue. [s_npc_brawl](../scenarios/scripts/s_npc_brawl.txt) freezes AI.

If pauses systematically shift outcomes beyond normal repeats, preserve discovery and require independent unpaused reproduction. Test a resume drain before changing schedulers. [H-177](issues/H-177/README.md) documents a missing actor under `--thread-sched`. Do not reset the clock base casually ([H-83](issues/H-83/README.md), [H-178](issues/H-178/README.md)).

### Make menus a closed loop (question 4)

[Menu input](../../viblivion/src/Oblivion/Interface/InterfaceManager.cpp#L3017) runs in modes 2 and 5. [Release dispatch](../../viblivion/src/Oblivion/Interface/InterfaceManager.cpp#L3130) checks the hovered tile and fade state. Bind one physical gesture to one fresh observation. Calibrate the cursor hotspot and actual viewport transform. Verify hover, release and the resulting state before continuing. The [shim input parser](../tools/vib_shim/vib_sdl2_shim.cpp#L642) lacks a synthetic wheel command. Start with scrollbar gestures or add wheel delivery and replay together.

| Interaction | Local skill and check |
|---|---|
| Dialogue, [Inventory](../../viblivion/src/Oblivion/Interface/Menus/InventoryMenu.cpp#L584), [Magic](../../viblivion/src/Oblivion/Interface/Menus/MagicMenu.cpp#L940) | OCR visible rows, preserve duplicates and order, scroll with overlap, detect repeated pages and verify the selected row and consequence. |
| [Quantity](../../viblivion/src/Oblivion/Interface/QuantityMenu.cpp#L155), [haggle](../../viblivion/src/Oblivion/Interface/Menus/NegotiateMenu.cpp#L156) | Adjust incrementally. Read back the value, recomputed price and final transaction. |
| [Persuasion](../../viblivion/src/Oblivion/Interface/Menus/PersuasionMenu.cpp#L836), [lockpicking](../../viblivion/src/Oblivion/Interface/LockPickMenu.cpp#L158) | Observe wedge geometry and reactions after rotations. Use a short local timing loop for tumblers. Score Auto Attempt separately. [H-08](issues/H-08/README.md) changed the odds. |
| [Spellmaking](../../viblivion/src/Oblivion/Interface/Menus/SpellMakingMenu.cpp#L349), [level up](../../viblivion/src/Oblivion/Interface/Menus/LevelUpMenu.cpp#L41), [map](../../viblivion/src/Oblivion/Interface/Menus/MapMenu.cpp#L193) | Track nested effects, text focus and cost, selected attributes and remaining choices, or pan, zoom, icon hover and confirmation. Check the final effect. |

Send compact choices to the driver. Escalate ambiguous rows or widgets to fresh native-resolution crops. Retain full-resolution evidence. Compare OCR, cropped vision and the proposed 640×480 image across scales, scroll positions and duplicate labels. Measure wrong transactions, successful tasks, retries and tokens per success. The winner is unverified. Keep private hover telemetry out of screen-only play.

Defer the original equip shortcut. Inventory passes instance data. [Script EquipItem](../../viblivion/src/TESShared/TESScriptFunctions.cpp#L8368) can pass a null instance and alter a worn item's restriction flag. Reject duplicate and already-worn items in the first equivalence test.

### Prove a playthrough and measure the gaps

**Continuous playthrough.** Start at New Game. Keep the same player and process through ordinary milestones. Record deaths, normal reloads, crashes, process restarts, intervention and the final playable outcome. Continue after recovery under a new attempt. Report uninterrupted completion separately. Reloading every edge can erase accumulated failures.

**Coverage branches.** Fork natural saves for guilds, level gates, mutually exclusive outcomes and exploration. Preserve ancestry and every intervention. Human help remains assisted downstream. Injected branches only test consequences after the injection. Neither can repair a failed autonomous attempt.

**Character development.** Let the driver decide how to become ready for its next objective. Useful guild work can earn money, reveal new interactions and train skills. Foraging and crafting can replace scarce supplies. The model should know its actual class, what advances it, the gear it owns and wears, the spells it knows and how this changed at the latest save. Offer compact lookups for these decisions. Keep location names and quest solutions in reference material. The framework must work with different classes, equipment, travel histories and choices of side content.

Give the driver a practical reason to train. A failed encounter might expose a lack of healing reserves, weak defenses or an inability to handle a group. Carry the evidence forward, give the character a target and let it choose paid work, lessons, gear and tactics. At a checkpoint, show what changed and what the next level would offer. Keep the detailed breakdown available on request. A job can be worthwhile even if it produces no rank gain.

Keep a character's training priorities separate from its current errand. Let the driver choose three attributes for this level and revise them when the next job, a lesson price or the saved counters change the tradeoff. Show how many ranks each still needs and whether the class can achieve those gains before the next level. Carry the plan across saves for the same goal, then clear it on leveling. Measure the actual result after sleep. The driver can choose a smaller bonus to finish a job safely.

Major skills advance the level counter. Both major and minor gains contribute to attributes. For an explicit training branch, aim for strong gains in three useful attributes before the tenth major increase. Preserve life and resources, finish useful work and accept an imperfect level. Avoid intentional damage, repetitive training loops and universal level gates. Verify the actual base attribute changes after sleep. Keep training branches separate from the direct campaign when assessing how far a character survives without preparation.

Let the class shape everyday choices. Check the character's actual major skills before planning a detour. A Crusader can train Restoration by healing real injuries and spend contract earnings on potions. Check defeated enemies for useful supplies when safe and permitted. A character with Alchemy as a major skill can gather and brew on the way. Avoid bulk crafting or collecting ingredients just to raise a rank. An explicit crafting test can still exercise that system on a separate objective. It need not become a routine step in every campaign.

**Travel.** A map label can identify a destination before a visit enables fast travel. Use live map access to consider intermediate stops, compare the remaining walk with walking from here, and let the model choose. Include city gates in both estimates. Confirm arrival before planning the next leg. Keep quest pointers out of these inputs.

[Quest targets](../../viblivion/src/TESShared/TESQuest.cpp#L391) are conditional and can route through a [different door](../../viblivion/src/Oblivion/AI/PlayerCharacter.cpp#L4258). Index triggers, conditions, possible writes, expected consequences and alternate outcomes. Choose the next unmet prerequisite. Execute through controls, watch for its effect and preserve the first failure before bounded retries. The following stalls are predictions from installed scripts. Recovery policies need trials.

| Objective | Why a marker follower stalls | What to try |
|---|---|---|
| Tutorial | `MQ01Script` computes stages. `CGMortalPestleSCRIPT` runs on acquisition. Tutorial menus can interrupt ([H-62](issues/H-62/README.md)). | Observe pickup, message dismissal and return of control. Test character creation and sewer exit separately with matched plugin sets. |
| Deliver the Amulet | `MQ02Script` checks exterior membership in Chorrol or Weynon Priory. | Observe arrival outdoors. Allow a quest poll before entering. Recheck legitimate alternate progress. |
| Weynon Priory | At stage 30, `MQ04Script` checks Martin within 1,000 units and Jauffre within 1,250 of Cloud Ruler's main gates. | Check both escorts across doors. Wait, retrace to the last confirmed follower, then classify the blocker. |
| Join the Fighters Guild | `FGD00JoinFG` has no target. Dialogue results `0002427B–D` set faction rank and stage. | Find eligible recruiters from dialogue conditions. Revisit at a schedule change, verify speaker, topic, rank and journal. |
| Go Fish | The twelve markers point at leveled placements. The quest polls scales. | Track depth and the live creature, reacquire after motion, verify loot and reconcile inventory before returning. |

**Navigation.** All 4,641 `XTEL` payloads examined were 28 bytes. Prefer record signatures. The engine [type IDs](../../viblivion/src/TESShared/TESFormDef.h#L58) are `PGRD=0x34` and `WRLD=0x35`. Resolve [inter-grid links](../../viblivion/src/TESShared/TESPathGrid.cpp#L1361) in the same worldspace. [Linked points](../../viblivion/src/TESShared/TESPathGrid.cpp#L900) can change availability. A height tolerance cannot establish floor connectivity.

Record successful directed crossings and temporary blocks. Invalidate a block when a gate, actor or switch changes. For a lift, verify boarding, height change and dismount. For a trap, observe its cycle and test a bounded crossing. Track pitch, depth and resurfacing for swimming. Check mounted state, clearance and dismount before narrow passages. If repeated approaches fail, retain the last reachable position and evidence. Teleport recovery belongs on an injected branch.

**Denominator.** Review the resolved quest catalog for playable, support, test, repeatable and mutually exclusive records. For each eligible quest report the natural trigger, terminal outcome, untested alternatives and assistance. For each dungeon record entrance, reachable rooms and portals, objectives, interactions, exit and unvisited branches. A deepest pathgrid node alone earns no clear. Rank the next objective by uncovered consequences, reachable prerequisites and prior failures. Keep level, maintenance and travel costs visible.

### Qualify a distilled comparison (question 5)

There is no universal settle count. [H-121](issues/H-121/README.md) documents persistent quest polling offsets. [H-137](issues/H-137/README.md) and [H-162](issues/H-162/README.md) describe residual cloud offsets. [H-158](issues/H-158/README.md) covers grass. [H-31](issues/H-31/README.md) and [H-173](issues/H-173/README.md) show why each engine needs repeats.

1. **Choose the claim first.** Use a stable pose for materials and layout, an event-relative sequence for motion, dialogue and transient effects, or the original history for accumulation problems. Save the trigger, preceding inputs and captures before recovery. Replay from an earlier checkpoint when the event itself could not be saved.
2. **Stage an immutable seed.** Carry its SHA-256, plugin order and hashes, script revision, capture schedule, pin policy and effective settings through both runners, reuse keys and comparison. Verify the actual loaded state. [Cross-save](../src/vibqa/runners/cross_save.py#L43) assumes a sole seed and a 640×480 Continue sequence. Its [round-trip verdict](../src/vibqa/runners/cross_save.py#L304) cannot certify the original trigger.
3. **Remove hidden Weye assumptions.** Check [Viblivion staging](../src/vibqa/runners/viblivion_runner.py#L1915), [Retail staging](../src/vibqa/runners/retail_oracle.py#L543), [Retail fingerprints](../src/vibqa/runners/retail_oracle.py#L82), [comparison cache](../src/vibqa/compare/orchestrator.py#L135) and [save baseline](../src/vibqa/compare/orchestrator.py#L692). Prevent [default weather injection](../src/vibqa/weather_sync.py#L129) from replacing the subject. Change only the seed in a negative cache test. Both old captures and old comparisons must be rejected.
4. **Measure readiness.** Require matching cell, pose, perspective, gear, menu, relevant actors, weather phase and effective renderer settings. Try 5, 15, 35, 70 and 140 frames after confirmed pins as calibration samples. Check regional motion, exposure and HUD stability. Watch moving clutter, projectiles, packages and shader decay. A timeout leaves the affected comparison unverified. Never wait away the event being tested.
5. **Compare like conditions.** Estimate Retail–Retail and port–port variation before comparing engines. Keep raw images, region scores, any exclusions and their reasons. Never mask the subject or disable the behavior under test. A repeatable offset can still be a harness artifact. Inspect actual captures. Preserve normal unflagged samples to measure misses.
6. **Promote only a reproducer.** Require the same signature on the failing control and its absence on the clean control. Minimize to a shared scenario and standalone [repro](repro/README.md) where possible. Menus pause `@repro`. Keep physical menu steps when needed. Preserve the seed-dependent case if minimization loses the failure.

### Keep functional parity primary and the vanilla ledger small

Record four independent judgments. Retail parity is matched, divergent or inconclusive. The invariant is satisfied, violated or unknown. Reproduction is confirmed, intermittent or unconfirmed. Attribution is port, vanilla, harness, source error or unresolved. Report evaluated claims as **passed**, **failed** or **unverified**. Keep wiki and walkthrough text as outside evidence. A contradicted guide alone cannot establish attribution.

Promote `VANILLA_2006_DEFECT` only after all of these checks.

- Name a violated invariant and player impact such as lost progress, duplicated resources, persistent corruption, a crash or a demonstrably broken presentation.
- Verify legitimate prerequisites, delivered action and the actual trigger. Exclude alternate outcomes, bad selectors, missing observations and automation stalls.
- Reproduce independently on both engines from a clean precondition. Include a nearby clean control. For a deterministic claim start with at least four of five on each engine. Expand intermittent samples and record the distribution.
- Exclude shared harness interference. Keep saves, observations, inspected visual evidence where applicable and a standalone repro. Deduplicate by trigger and consequence. Require human review before promotion.

A matched vanilla defect never fails the parity score. Track any deliberate port departure separately. See [G-100](issues/G-100/README.md) for the importance of matching settings and [G-43](issues/G-43/README.md) for random variation. Keep [cross-FPS trajectories](../src/vibqa/compare/state_diff.py#L1599), reload tests and memory stress on disposable branches. Self-consistency failures are leads until independently attributed.

### Implementation boundaries and function coverage (question 6)

The 1,100-line estimate bundles several experiments. Size them after the first session. Keep the implementation in this repository.

| Proposed owner | Responsibility |
|---|---|
| `src/vibqa/play/session.py` and `protocol.py` | Own a session, sandbox, watchdog, turn generations and cancellation. Separate held input, one-shot edges, delivery and observable response. |
| `play/symbols.py` and [QA shim](../tools/vib_shim/vib_sdl2_shim.cpp) | Validate build capabilities. Add opt-in boundary, bounded samples and a single live input owner. Preserve ordinary scripted behavior when off. |
| `play/checkpoints.py` and `claims.py` | Own save lineage, evidence freshness, typed predicates and private scoring. Share tested decoding with [ess_diff.py](../src/vibqa/compare/ess_diff.py). |
| `play/esm.py`, `navigation.py` and `ui.py` | Resolve plugins and candidate triggers. Execute physical traversal and menu skills locally. |
| `play/coverage.py` and `distill.py` | Maintain the reviewed denominator, missing outcomes, comparison qualification and promotion history. |

Reuse sandbox preparation. The [scenario quit schedule](../src/vibqa/runners/viblivion_runner.py#L1120), [shim safety exit](../src/vibqa/runners/viblivion_runner.py#L2113) and [wall timeout](../src/vibqa/runners/viblivion_runner.py#L2191) need a session-specific lifecycle. Replace them with explicit simulation, wall, idle and evidence limits. Start with CLI artifacts outside ordinary run matching. Later use one `ai_session` [worker job](../src/vibqa/worker.py#L46) per player and bounded jobs for comparisons. [Atomic job claims](../src/vibqa/db.py#L1248) order by priority. Add prerequisite checks, resource admission, ownership and cancellation-safe finalization before concurrent sessions. Store turn traces in files. Restart from a verified node as a new attempt.

[Coverage audit](../src/vibqa/compare/coverage_audit.py#L661) and [x64 audit](../src/vibqa/compare/x64_audit.py#L306) supply static priorities. The [Retail sentinel table](../tools/retail_standins/d3d9.cpp#L267) holds 32 entries. It establishes no x64 overhead result. For a small question test selected first-hit probes. For broad discovery evaluate a dedicated coverage build with a hit bitmap, per-build symbol map and source-site mapping. Compare cost, timing perturbation and known positive and negative paths against ordinary runs. Treat sampled hits as positive evidence only. Distinguish observed, instrumented but unseen, and unobservable sites. A function hit cannot prove a particular branch ran. The cheapest reliable method remains unmeasured.

### Ordered implementation gates

| Gate | Proposed pass condition | Stop or narrow the claim when |
|---|---|---|
| 0. Evidence fixtures | Resolve the real Weye door, `SQ09` and reward. Reject the wrong FormID, acceptance at 20, death as success, stale save and mismatched symbols. | Unknown or absent evidence produces a pass. |
| 1. Freeze sensitivity | Compare repeated baseline, paced and actual stepped controls. Account for the first divergence and verify effective settings. | A systematic delay effect remains unexplained. Require unpaused confirmation. |
| 2. One physical turn | Deliver no-op, tap, hold and relative turn once each as intended. Reject stale replies. Disconnect while moving. Zero stuck controls, duplicate edges or orphaned processes. | A delivery cannot be linked to a fresh observation and effect. |
| 3. **Basic AI session PoC** | Demonstrate one model-driven Weye exit with the trace above. For repeatability, screen five held-out headings four times each. Aim for 18/20 within 30 active seconds, zero successes without activation and wins on headings the fixed turn misses. | A timer or stale observations do equally well, an intervention helps, or the greeting is bypassed. |
| 4. First natural quest milestone | Accept `SQ09`, verify stage 10 and journal, then commit a legal checkpoint. Reject a false reward claim. | Dialogue, save refusal or missing evidence is silently skipped. |
| 5. Retail action check | Repeat the interaction from the pre-action seed on Retail. Independently check bidirectional save compatibility. | Only the port's post-action save has been loaded on Retail. |
| 6. Distilled comparison | Qualify a static and a moving or UI case. Detect a historical failure and clear its fix. Reject wrong seeds and unstable evidence. Try [G-24](issues/G-24/README.md), [G-111](issues/G-111/README.md) or a single isolated [G-113](issues/G-113/README.md) claim. | Pinning removes the subject or clean repeats fail. |
| 7. Full `SQ09` | Complete swimming, combat, looting, return and reward through natural controls. Report first-attempt success, recoveries, calls, tokens, wall time and retained evidence. | Completion needs an injected or unrecorded bridge. |
| 8. Continuous New Game | Exercise character generation, tutorial, sewer exit, amulet delivery, escort and guild entry before expanding. Preserve the continuous lineage and remaining quest and dungeon gaps through endgame. | Checkpoint branches are the only evidence of continuity. |

Follow [AGENTS.md](../AGENTS.md) for run coordination, evidence and cleanup. These gates do not establish full coverage in advance.

**Next decision for sign-off.** Should the first implementation be the proposed single-session CLI with a deterministic one-turn client, followed by the same protocol with a configurable AI driver? Agree on the boundary to instrument, the first build and seed, and the exact trace that demonstrates a real decision. Keep the Weye exit as the PoC acceptance test unless a smaller task can also disprove scripted success. The outstanding measurements are pause sensitivity, live field validity, long-save cost, menu accuracy, route completion, visual noise and coverage overhead.

---

## Review pass 4 • The first implementation, decided

**Addendum · 13 December 2026 · Claude (`claude-fable-5-2`) · Harness / QA · appended after discussion with the repository owner. Nothing above this line was changed.**

**Summary.** The architecture discussion stops here for now. The owner approved one small build: a single-session `vibqa play` CLI in which a real model plays turn by turn and leaves the Weye house from a randomized start. The full build specification is [AI_PLAY_POC_SPEC.md](AI_PLAY_POC_SPEC.md). That file is authoritative for session 1. This section records what was decided, what this pass verified, and where it corrects the text above. No game, build or sweep ran in this pass. Nothing is implemented yet.

### Owner decisions recorded in this pass

- **One deliverable covers steps A to D.** One physical turn, a scripted loop, a model in the loop and the Weye exit ship together. The first two are acceptance tests of the same build. Natural acceptance of *Go Fish* (`SQ09`) is session 2.
- **Music is off in play sessions** (`bMusicEnabled=0`).
- **The PoC driver is Claude Opus 5.5**, configurable by role.
- **The build is the latest `main` of the fork `gnarlyman/viblivion`.** Fork and upstream `main` were both `5a9f1a04a55175054060f31393f57e5cf2d162c3` on this date.
- **The start position and heading are randomized.** The harness plays a seeded random walk through ordinary synthetic input before the model gets control. The AI has to work out how to reach the door by itself.
- **The model may see in-game display names** of the object under the crosshair.
- **The spec is recorded first.** Implementation is a separate task for another agent.

### What this pass verified

| Finding | Evidence | Consequence |
|---|---|---|
| The shim already has the right boundary. `HkQPC` detects the one clock read inside `FpsUnlock::HarnessTick` by return address and drains the workers there, once per frame, before `Controls::Poll`. | [vib_sdl2_shim.cpp](../tools/vib_shim/vib_sdl2_shim.cpp) lines 1424-1432; `..\viblivion\src\Oblivion\Misc\Main.cpp:2387-2414` | Put the turn gate on the line after the drain. Every event-driven worker is idle and the main thread holds no render lock. |
| The event pump is the wrong place to freeze. `port::PumpEvents` is also called from load, movie and modal-message loops. | `ModelLoader.cpp:7448`, `Interface.cpp:2110`, `MoviePlayer.cpp:1063` | A gate there would fire in the middle of a load. |
| Cell loads run inside one `OnIdle` call and never pass `HarnessTick`. | Same files; `LoadingMenu.cpp:574-656` | A turn that opens a load door ends at the first gate after the load. No load handling is needed in the gate. |
| The main-thread virtual clock depends only on the present count. | `VirtualQpcForFrame`, `HkVkQueuePresentKHR` | A frozen game has zero elapsed game time, however long the model takes. |
| Pass 3 was right about audio. Every sound effect and voice buffer uses `alBufferCallbackSOFT`, and the shim steps those sources once per present. | `AudioOpenAL.cpp:310`, shim `StepVirtualAudio` | No static-buffer emulator is needed. Pass 2's proposal is dropped. |
| Music is the one real-time leak, and it reaches gameplay. The music thread runs a 20 ms real-time loop, and track end picks the next track with `Random()`, the same `rand()` that combat and gameplay formulas use. | `MusicMp3.cpp:95-161`, `AudioManager.cpp:2016, 3392`, `GlobalFunc.cpp:156` | Pass 3 marked this as inferred. It is confirmed in source. Shim runs leave music on today, so play sessions turn it off. |
| `VIBQA_REAL_FRAME_US` sleeps before present, not at the proposed boundary. | shim `RealFrameFloor` | It cannot establish freeze equivalence, as pass 3 said. Pass 2's zero-code test is dropped in favour of a test at the real gate. |
| The existing input path already delivers exactly once. Events sit in a sorted array behind a forward-only cursor, and mouse deltas are cleared on read. | shim `AdvanceInputScript`, `Shim_SDL_GetRelativeMouseState` | A turn is a batch of the existing script verbs appended to that array. No second input owner is needed. |
| Mouse look is 500 counts per radian with no frame-time scaling. | `PlayerCharacter.cpp:5049-5101`; `fMouseSensitivity=0.0020`; archived `V#8087` shows −300 counts → −0.6000 rad five times | Relative turns can be compiled exactly from degrees. |
| The Weye door is in reach from the save's spawn point. The scripted run turns about 3.0 rad and presses Space without walking. | `<artifacts_root>/artifacts/vib_run_8087/shim_state.jsonl` | From the fixed start, the task is only turn and activate, and a blind "turn and press activate" sweep could pass it. Hence the randomized start position and the rule that any activation on a non-door object fails the run. |
| Dialogue cannot be closed from the keyboard. Esc opens Pause and Tab toggles the main four menus. Goodbye is a click, and nothing recentres the cursor when a menu opens. | `DialogMenu.cpp:358-527`, `InterfaceManager.cpp:3460-3648` | Menus need a cursor read and a screenshot. That is session 2. |
| The activate target is refreshed only in game mode, within 150 units, and is stale in menus. | `PlayerCharacter.cpp:4898`, `InterfaceManager.cpp:2775` | Report it only when the mode is 1. |
| An interior to exterior door autosaves as `autosave`. | `TESObjectDOOR.cpp:1365`, `Main.cpp:3340` | The Weye exit yields a free checkpoint for the private judge. |
| The PDB resolver has no EXE/PDB match check and returns nothing on any failure. | [viblivion_runner.py](../src/vibqa/runners/viblivion_runner.py) `_resolve_pdb_rvas_for_exe` | The play session adds a GUID and age check and refuses to start on a mismatch. |
| A scenario-free launch already exists in miniature. | [cross_save.py](../src/vibqa/runners/cross_save.py) `_stage_common_sandbox`, `_build_viblivion_launch` | The play session follows that pattern and leaves the 2,500-line scenario runner alone. |
| The runner always writes a `runs` row, and that row needs a scenario. | [db.py](../src/vibqa/db.py) `create_run` | Play sessions stay out of the DB and keep their own artifact folder. |
| No model API key is set on this host. The `claude` and `codex` CLIs are installed. Headless `claude -p` runs on the subscription login and supports a model flag, a replacement system prompt, disabling tools, a JSON schema and usage output. | Environment check; Claude Code CLI reference, headless and authentication docs | The first real driver is one stateless `claude -p` call per turn. An API driver follows when a key exists. |
| `<artifacts_root>/play` is already a manual-play install. | Directory listing | AI sessions use `<artifacts_root>/ai_sessions/`. |

### Choices this pass made

- **Transport is a file mailbox.** One observation file and one action file per turn, each written then renamed. Turns happen about once a second at most, so a named pipe buys nothing. The mailbox needs no new dependency and no JSON parser in C++, and it doubles as the turn log.
- **Image and state match by construction.** After a turn ends the shim runs one neutral frame, captures it at present, and samples state at the next gate.
- **No key stays down across turns.** The shim drops unfired events and releases everything when a turn ends.
- **Actions are bounded physical primitives.** `look`, `move`, `activate`, `wait`, `press`, `done`, `give_up`. Nothing names a target or a destination.
- **The model sees very little.** Its position, heading, cell, mode and the object under the crosshair. No screenshot is sent to the model in session 1. Frames are saved every turn as evidence.
- **Prompts are stateless.** Fixed rules, the goal, the last eight turns, a short note the model writes for itself, and the current observation. Prompt size does not grow with session length.
- **The viewer is one static file.** `timeline.html` is rewritten every turn and refreshes itself. It needs no server. A WebUI page is session 2.
- **Only the model's action, a one-line reason and its note are stored.** No reasoning trace.

### Open after this pass

- Whether freezing shifts outcomes. Acceptance test T4 in the spec measures it at the real gate with holds of 0 to 10 seconds.
- Whether a model can find the door from a random position with only crosshair-range sensing. If it cannot, the candidate additions are a screenshot or a nearby-object list, and both need owner sign-off.
- The `InterfaceManager` offsets are matched in three PDBs but unvalidated at runtime, and not yet checked for the build at `5a9f1a0`.
- The on-demand Vulkan capture path is not used by the current runner.
- The pitch sign convention in the driver prompt.
- Whether Aelwin interrupts indoors. H-11 was a snag at the gate outside.
- Per-call overhead and plan-limit use of `claude -p`.
- The engine source was read at `049b183`, not at the build SHA.
