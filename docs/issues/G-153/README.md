# G-153 — Charmed disposition may not satisfy a dialogue disposition condition (candidate)

_Numbered G-136 locally until 2026-12-19; renumbered on merge because main already used G-136._
- **Domain:** Candidate game issue (`viblivion`), dialogue conditions, Charm and disposition.
- **Status:** Candidate, found 2026-12-18 during AI play (AI-251). Not yet compared with Retail. Could also be a Non-Issue if vanilla behaves the same way.
- **Build:** 135 (`main-5a9f1a0-play`).

## Observation

Session `20261218_024751_2c83` (Haiku v16l), Castle Chorrol, quest Canvas the Castle (`MS51`, QUST `0003151E`):

| Model turn | Action | Result |
| --- | --- | --- |
| 324 | `charm` Orok gro-Ghoth (`0002BA86`) with Voice of the Emperor | `cast_unconfirmed` after 7 steps (the cast happened) |
| 325 | Talk to Orok | "I hope I can help." |
| 326 | Persuasion | Persuasion screen shows "Disposition Maxed", **82** (it was 45 before the charm) |
| 327 | Gather Clues | "I don't trust you enough to reveal details about the castle to you." |

Without the charm, persuasion capped him at 59, and the same refusal is expected there.

## ESM conditions (decoded from `Oblivion.esm`)

Topic `GatherClues` (DIAL `000314F1`). In file order, Orok's account INFO comes before his refusal:

- **Account, INFO `00033954`:** GetIsID == OrokgroGhoth (`000234A8`); GetStage MS51 >= 10; **GetDisposition player >= 60**; GetQuestVariable MS51 `TalkedOrok` (var 19) < 1. Its result script sets `MS51.TalkedOrok` to 1 and adds 1 to `MS51.Talked`.
- **Refusal, INFO `00033955`:** GetIsID == OrokgroGhoth; GetStage MS51 >= 10; `TalkedOrok` < 1. It has no disposition condition, so it is the fallback when the account fails.

`TalkedOrok` is set only by the account INFO, so the flag was still 0 when the refusal played. With the account listed first, the refusal at a displayed 82 means `GetDisposition` returned less than 60 when the condition was checked. Other candidates: the Charm was not active at that moment, or the runtime INFO order (PNAM linking) differs from file order. A Terra run got the account at about 60 without Charm.

Decoder scripts (scratch): `orok/p.py` and `orok/q.py` under the session scratchpad.

## Next step

Standalone `Oblivion64.exe` repro, compared with Retail `Oblivion.exe` on the same save. Bring MS51 to stage 18, charm Orok, then `prid 0002BA86`, `GetDisposition player`, `ShowQuestVars MS51`, then ask Gather Clues. If Retail also refuses, close this as a Non-Issue (vanilla behaviour).
