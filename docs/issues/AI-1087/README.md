**AI Play Issue** (`viblivion-qa` — Gathering, Readiness & Goal Tracking). Companion to **AI-1086** (PR #378).

## Summary & Live Soak Evidence
1. **Surplus foraging & `ground_outside` dungeon/worldspace ejections (`gather.py`, `tracker.py`, `preparation.py`, `wayside.py`):**
   - Across the **last 72 soak sessions** of all 6 active careers (`23,714` decisions, `59.8` sim-hours), `gather` ran **321 times (`150.0` sim-min)** and triggered **33 `ground_outside` interior/worldspace ejections (`228` exit decisions, `41.3` sim-min + return walks)** — where `onward.py` automatically surveyed `"exits"`, marched the character out of active quest caves or out of Shivering Isles (`A Strange Door`), and ran `"outside now, on to the herbs"`.
   - **60.1% of all `gather` calls (`193 / 321`, `84.5` sim-min — and `95.2%` on `batch1_knight/neutral/good`)** and **72.8% of all `brew` calls (`134 / 184`, `36.4` sim-min)** occurred when healing potions were **already stocked** (**median `151` home-brewed healing potions carried, `p90 = 181`, `max = 193`**; in `batch1_knight_195`, Urzara carried **`163` potions = `26,622` HP** and `Intelligence = 100`, yet called `gather` 13 times for `377.5s` and got ejected from Swampy Cave 3 times at `t=384, 463, 493`).
   - Root causes:
     - `load_goal("own_life")` has `'success': {'ready': True, 'endless': True}`, so `preparation.active(session.goal)` is `True` permanently.
     - `gather._next_ground()` (`gather.py:354`) unconditionally falls back to `[set()]` (Tamriel `"restore health"` grounds) even when `potions_met` is `True` and `mates == {}`.
     - `tracker._quests()` (`tracker.py:424`) appends `"and forage"` to the `quests` goal on every turn, priming the planner to insert explicit `{"type": "gather"}` steps into dungeon plans (`14 / 58` plans in `batch1_knight_195`) even though `wayside.py` already harvests passed plants (`5,195` items across 72 sessions) en route.
2. **Post-Kvatch `own_life` potion accounting & post-setback health bar (`readiness.py`, `prospects.py`):**
   - `readiness.report()` requires 20 `0xFF` home-brewed potions even in `own_life` (ignoring looted Strong Potions of Healing, unlike `LIFE_HAMMERS = 3` and `LIFE_WEIGHT = 50`), driving `52.4` sim-min of `own_life` gathering in `vanilla_new_knight/good`, and lacks a `potions_plenty` saturation ceiling and `prospects`-priced `loss_bar_health` scaling when `career.bar > 0`.
3. **`afoot` hiding live `QSTA`/spot guidance & `"done"`-chore stall evasion (`tracker.py`):**
   - `tracker.build()` (`tracker.py:780`) overwrites `_told()` with raw `step["entry"]` whenever `afoot.quest()` is active inside a dungeon, stripping live `ahead` guidance (`quest_targets.how` / `quest_spots.how` / `quest_things.how`), and `_told()` does not clarify when all live ESM quest targets lie outside the current interior.
   - `tracker.note_progress()` drops stall increments whenever an incidental `gather`/`repair`/`attack` resolves via `SERVES` to an already-`"done"` goal while `"quests"` is open.

## Scope
- `src/vibqa/play/readiness.py` (`healing_stock`, `potions_plenty`, `own_life` potion sufficiency, `loss_bar_health` integration, `need_signature`)
- `src/vibqa/play/prospects.py` (`loss_bar_health`, `area_clear_of_hostiles`)
- `src/vibqa/play/gather.py` (`_forage_budget`: `"quest_or_named"` / `"saturated"` 0-frame non-quest skip / `"opportunistic"` local-only non-ejecting sweep / `"campaign_stock"` `GATHER_TRIP_CAP = 3` & dungeon non-ejection)
- `src/vibqa/play/tracker.py` (drop surplus `"and forage"`, preserve `_told()` under `afoot`, explicit external-target interior completion hint, `"done"`-goal fallback in `note_progress`, `need_key` export for `rt_play`)
- `src/vibqa/play/preparation.py` & `src/vibqa/play/wayside.py` (gate `do_now` `forage` and wayside common-flora detours on `potions_plenty`)

## Resolution & Verification (PR #382, `f96e9a6f`)
- **Merged:** `https://github.com/gnarlyman/viblivion-qa/pull/382` (`f96e9a6f`)
- **Pytest:** `6,855 passed, 4 skipped` (`play` / `rt_play` / `situation_v1` / `test_play_architecture_guard`), `8,489 passed, 6 skipped` repo-wide.
- **Ruff:** `ruff check src tests` — `0` errors.
- **Replay Gate:** `python -m vibqa.play.replay_gate` — `32/32` seeds across `4/4` shards (`exit=0`).
- **Game Lab (`lab_ai1087_1`, `--from-node batch1_knight_195_t11353`, Build `#410`, 14 turns, `55.7` sim-s):**
  - `t=2`: `gather` inside `Swampy Cave Dry Rock Run` (holding `163` brewed + `73` looted = `236` healing potions) short-circuited in **`0` frames** via `saturated` (`outcome="no_plants"`, `SATURATED_HINT`, **`0` `ground_outside` ejections**).
  - `t=3..5`: Exited Swampy Cave cleanly once (`on to Drarana Thelis` -> `Wood Door to The Nibenay Basin`).
  - `t=6..10`: Reached **Drarana Thelis** (`000B6C02`) at Harlun's Watch and reported **`Disappearances`**.
  - `t=11..13`: Skipped foraging and fast-travelled directly to **Cheydinhal** on the way to **Burz gro-Khash**.
