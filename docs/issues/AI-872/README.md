# Ran against the shut gate of Castle Kvatch for 20 minutes, and at archers on its wall

| Field | Value |
| --- | --- |
| **Domain** | AI Play Issue / Routes, gates, fights |
| **Status** | Fix written, tests pass; not merged yet |
| **Seen** | `batch1_knight_083` (Urzara, build 398, code `be6c1779b87e`), decisions 47â€“121, "The Battle for Castle Kvatch". Reported by the user from the WebUI. |

## What happened

- The guard house key in the pack, Urzara went for the "Trap Door to Castle Kvatch Passageway" `000260CF` and the "Gate Lever" `000277E4`. Both are **behind** the shut castle gate.
- The way in is the other end of the passage: Chapel Undercroft, door `00027A24`, then trap door `0005D0AB`. Urzara stood in that Undercroft at decision 21, but a survey for "Guard House" led to the one in the Imperial City.
- In between: 16 attacks on four Dremora on the wall, 900â€“1,100 units up. No blow landed. Longest: 57 s.

## Causes

1. **The gate was unknown.** `levers` files it under the map square of its path point (`0000DAE5`). Outdoors `levers.here` looked only at the square under her feet (`0000DB06`, `0000DAE6`), and `_floor` left out open land altogether. So no walk that ended at the gate told her that it is shut.
2. **Routes from door to door never asked about gates.** Even with the gate known, the chapel would have sent her back to the trap door behind it.
3. **Enemies of her companions were never let go.** The rule for enemies out of reach (`reach.py`) skipped everyone who is after a companion, and the archers were shooting at the soldiers.

## Fix

- `levers`: outdoors, the gates on the paths of the whole land count. The doors behind a gate that she found shut are kept with it, until it opens or she comes out on the other side.
- `world._spread_doors`, `vision._survey`: no way and no result leads through such a door.
- `reach._above_her`: an enemy of a companion, a storey above or below, to whom our map knows no way, is let go like any other.

## Checked on the recorded session

- After the first walk that ends at the gate, the survey leads through the chapel (`00026152`), and from the Undercroft through `00027A24`.
- Over its last 3,361 steps the four on the wall are let go in all but 40â€“92 each (the ones where they were on her own level or near).
- Two places in the game have such a gate in open land: Kvatch and the Realm of Boethia.

## How common are fights without a blow?

Last 45 career sessions, 684 attacks: 50 ended stuck, unreachable, lost or timed out without a swing, about 10 of 288 minutes; 11 of them here. Outside this session, 15 stretches of a chase led nowhere, nearly all with the enemy 180â€“300 units below an edge or far above. Two of those were calm people 1,600 and 2,600 units overhead (`batch1_knight_081`). Not fixed here.

## Merged

PR #139 (`dfc308fa`). Counted again: from decision 61 on 20 attacks on the four on the wall, without a swing (two of them died by other hands). On the recorded steps they are let go in all but 92, 0, 79 and 80 of the last 3,361.

### 2026-12-28, live check and two follow-ups

- `batch1_knight_084` (first session on PR #139): attacks on the archers on the wall were refused at once, the gate was recognised at decision 10, and at decision 35 Urzara had passed the chapel and the Undercroft and stood behind it.
- On the way the survey led back to the gate twice (decisions 15 to 19). Walking away from the gate had counted as walking through it, because the nearest path point there is one of a scrap of 7 points that hangs on the gate's point alone. Fixed in PR #142. Checked on the game's map from eight positions: walking away leaves the gate shut, walking through it opens it.
- The first survey after the gate is found shut still used the old doors. Fixed in PR #141.
- Not reached yet: the trap door `0005D0AB` and the lever. Urzara died outside the Undercroft against six Daedra (AI-871) and is on another quest now.
