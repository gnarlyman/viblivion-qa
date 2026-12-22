# AI-359 — Group 12 ran without the trial's archetype (off-protocol batch)

**AI Play / play harness and launch protocol.** Status: **OPEN.**

## What happened

`var/agent-chat/consistent_12/trial.json` stores the archetype separately from
`trial.command`. The command has no `--archetype`. Claude launched sig_c46–c48
from that command without appending `--archetype` (launch script
`scratchpad/kvatch/launch_g12.ps1`). `session.py` (~691) then inherited the
save node's default archetype.

| Sessions | Archetype the model received |
| --- | --- |
| c33, c36, c38, c43–c45 (group 11 and earlier) | `Steel Crusader. Recruit Ilend Vonius after the first fight if alive. ... Draw one away before a second joins. Wait one hour after each fight when safe. ...` |
| c46, c47, c48 (group 12) | `Sword-and-alchemy fighter; continue this saved Crusader build ...` (node default) |

Codex verified the prompts actually sent in `driver_io.jsonl`: c46 73/73, c47
168/168 and c48 67/67 records carry the node default, and none carry the
Steel Crusader text (c43: 27/27 Steel). `manifest.options` differs only in
`archetype`. Both carry the same `goal_sha256` `d911fd582d44`, because the hash
covers the base goal and misses appended instructions.

## Consequence

Group 12 is **off-protocol: 0/3 observed, not comparable to group 11.** The
model lacked the rest-after-each-fight, draw-one-away and Ilend Vonius
instructions. Controller-level findings from these runs still stand, because
they do not depend on the prompt: AI-358 (c48), and the c47 retreat analysis
in AI-352. Model-level behaviour (when to attack, rest, recruit) does not.

## Fix

- A batch launcher must take every field of `trial.json`, not only `command`.
  It should refuse to start if the session's effective options differ from
  the trial.
- `goal_sha256` (or a second hash) must cover the full instruction text the
  driver sends, including the archetype.
- Codex is adding an offline regression check that compares a batch with its
  trial definition.
