**Class:** AI Play Issue (gates and switches). Seen live, Phase 6 soak, build 406, `batch1_neutral_129`, turns 8318-8611 (frames of 8316-8335).

Veyra came back to Xedilian. The first gate (`0003B9BB`) stood open, one sees through the doorway. The walk took it for shut, pressed the button `0003B9CA`, and that **shut** it. The harness noted "Push Button opened Metal Gate" and walked at the bars for 250 steps (`timeout`, then `shut_gate`). Veyra gave Xedilian up for the third time.

**Cause:** these buttons turn a gate over. What the harness knows of a gate is what it saw itself; when that is missing or old, `levers.is_open` says "not known", and a gate that is shut at first counts as shut.

**Fact:** the game keeps the state in a variable of the gate's script, and the save has it. In the saves of this session `0003B9BB` is `open = 1` before the press and no longer after it. 472 of the 552 known gates have a script with the variable `open`.

**Rule wanted:** the save says which gates stand open; what was seen since then comes on top.

## 2026-12-29: fixed in the PR above, not yet seen in the game

`levers._state` finds the variable that keeps how a gate stands by what the script does with it. Each save tells it (`quest_log`), and `levers.learn` takes it over. In the saves of `batch1_neutral_129` the gate reads open before the press and shut after it. 460 of 552 gates have such a variable. To watch: the next time Veyra enters Xedilian.

Seen live: `batch1_neutral_131` turn 4968 and `_132` turn 194 walk through gate `0003B9BB` without pressing its button; the search shows it as `stands_open`.
