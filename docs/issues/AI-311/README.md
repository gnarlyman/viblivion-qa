# AI-311: Haiku died in a quest ambush with no potions, walking back to a door that needed a key

- **Domain:** AI Play Issue (`AI-*`), play harness (`src/vibqa/play/`).
- **Session:** Haiku v17cn, `20261219_124451_c08e`, build 323, goal `kvatch_gear`.

## What happened

- Haiku took the Fighters Guild contract *The Siren's Deception* in Anvil and followed Faustina to the Gweden farmhouse (t343-t354). Three gang members attacked (Faustina, Signy Home-Wrecker, Tsarrina).
- It had no healing potions. Its plan's "keep five healing potions" check was marked met by Heal Minor Wounds (the AI-251 rule), and Signy drained its Intelligence so its magicka went negative and the spell could not be cast.
- At 68/154 HP it tried to leave (t357). The door said "Needs a key" (t360); the observation showed `locked_door: 0003D4F9`. It still walked back to the same door at t362, t366 and t368, and to the locked basement door at t361 and t367, while being hit. It died at t373.

## Fix (harness)

- `PlaySession._locked_exit_in_fight`: a `go_to` to a door in `blocked_gates` (a lock prompt was seen and no key is carried) is refused while a hostile is within 1500 units. The hint says the player is trapped, and to drink a potion, put its back to a wall, block, attack the weakest enemy and search a defeated one for the key.
- `agenda.Agenda._rows`: when a heal spell meets the potion check, the note now adds that enemies can drain magicka and to carry at least two healing potions before a known fight such as a quest ambush.

## Follow-up (v17co, `20261219_133106_c6b4`)

- Resumed outside the farm (`c08e_t04276`), Haiku went straight back in with no potions and died at t23, walking to both doors again. The refusal never fired: `skills.remember_gate` skips load doors (`_locked_passage`), and both farmhouse doors lead to other cells, so `blocked_gates` stayed empty.
- The session now records every door seen with a lock prompt in `keyed_doors`, and the refusal checks it (unless the door's key is carried).

## Verification

- `tests/test_play_care.py::test_a_locked_exit_is_refused_while_enemies_are_close`. Live check pending.
