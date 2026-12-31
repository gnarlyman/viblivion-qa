# Quest discovery caps at 14 jobs.json leads (33-37% coverage); alignment and crime bans deadlock evil/stealth & MS29

**Classification:** AI Play Issue (`viblivion-qa`).

## Empirical Coverage Across All 6 Live Careers (`2026-12-31`, 260 `quest_guide` quests)
- Union completed: **87-97 / 260 (33.5-37%)**: Main Quest `17/17`, Side `25/38`, FG `13/22`, SI `15/34`, MG `10/23` (**0/13 Arcane University quests**), Daedric `1/15`, Dark Brotherhood **`0/34`**, Thieves Guild **`0/25`**, Master Trainers **`0/21`**, Houses **`0/9`**, Arena **`0/1`**.
- `vanilla_new_evil` (Chaotic Evil Dark Elf Assassin): 0 murders, 0 pickpockets, 0 trespasses, stuck outside Agarmir's `crime_warning` door in `s018` trying to run `MS29` (`Unfriendly Competition`), which is falsely tagged `EVIL`.

## Root Causes
1. **14-quest funnel (`opportunities.py:345-395`, `jobs.json`, `quest_guide.py:389`)**: `quest_guide` skips unstarted quests; `jobs.json` has only 14 leads (Arena carries an over-fearful deterrent warning); `town_exploration.py` skips non-shop civic hubs; `knights_of_the_nine.json` hardcodes mod index `01` instead of resolving `Knights.esp` dynamically.
2. **Stage-0 topic stripping (`opportunities.py:755-777`, `dialogue_gates.py:209-215`, `talk.py:249-250`)**: `_TOWN_TOPICS` strips `"thieves guild"`, `"dark brotherhood"`, `"arena"`, and city quest starters because `moves_to` ignores `stage is None`.
3. **Alignment & crime deadlocks (`alignment.py:63-87, 140-165`, `onward.py:888-908`, `rt_play/moves.py:263, 350, 411`, `goals/*.json`)**: `_load()` ignores `DIAL`/`INFO` scripts (`MS29` false `EVIL`, `118/260` `side=None` theft trap); `true_neutral` blocked from `EVIL`; global `crime_warning` and peaceful-NPC attack bans block DB/TG/SI quests; goal prompts hardcode `"Orc knight... heavy armor"`.
4. **Premature quest parking (`tracker.py:560-636`, `quest_spots.py:522-546`, `rt_play/pilot.py:110, 2177`)**: `tracker._score("quests")` ignores live `pending` updates (false `STALLED=25` park); `quest_spots.silent()` backs off to `358h+` on scripted scenes like `SE07` stage 130; single unverified LLM `engine_bug` guess calls `quest_spots.broken()`.
5. **Live slop contradictions (`ops.sqlite` `#210, #211, #219, #220/#221, #222, #233..#236`)**: `hearsay.how` emits quest-title travel without calling `rows()`; `sought.takers` short-circuits on `held` (`AI-1031` regression); `quest_guide.packed` regex-matches generic `"Shield"` in prose; `loot._walk_to` ignores crosshair when `risky=False` (`AI-1024`); `loot.wanted` misses container books and locks out quests for 72h; `readiness._spells` reads stale `saved_stats` skills; `stash.py` omits expected chest ref; `pilot.py` `#335` uses `why.startswith` + regex place scraping during escort fights.
