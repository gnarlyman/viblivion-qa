**Class:** AI Play Issue (gates and switches). Seen live, Phase 6 soak, build 406, `batch1_neutral_129`, turns 8318-8611 (frames of 8316-8335).

Veyra came back to Xedilian. The first gate (`0003B9BB`) stood open, one sees through the doorway. The walk took it for shut, pressed the button `0003B9CA`, and that **shut** it. The harness noted "Push Button opened Metal Gate" and walked at the bars for 250 steps (`timeout`, then `shut_gate`). Veyra gave Xedilian up for the third time.

**Cause:** these buttons turn a gate over. What the harness knows of a gate is what it saw itself; when that is missing or old, `levers.is_open` says "not known", and a gate that is shut at first counts as shut.

**Fact:** the game keeps the state in a variable of the gate's script, and the save has it. In the saves of this session `0003B9BB` is `open = 1` before the press and no longer after it. 472 of the 552 known gates have a script with the variable `open`.

**Rule wanted:** the save says which gates stand open; what was seen since then comes on top.
