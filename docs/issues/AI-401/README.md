# AI-401: Unarmed, with a dagger in front of her

**Status: FIXED on 2026-12-24.** Taking the dagger is seen live. How the shrine goes with her gear on is open.

## Seen

At the shrine of the Mythic Dawn `shara_after` gave all her things to Harrow, as the quest asks. She then stood in the shrine
with bare hands, and a dagger lay on the altar. She did not take it, and died there. The user asked why she had no weapon out,
and why she did not take the dagger.

- Nothing told her that a weapon lay free: things lying about were taken only when a list asked for them.
- Nothing remembered who had her things.

## Fix

- **Arm herself:** without a weapon in the pack she takes the nearest one that nobody owns, without a question
  (`onward._arm`, `preparation.arm_offers`). Also in a fight, when the weapon is nearer than the enemy. A trap or an enemy on the
  way does not end that walk, a pit does.
- **Three tries count only when they failed at the weapon itself.** An interruption is a quarter of a try. Three of them had used
  the tries up, and the dagger lay 34 units away.
- **Who holds her things:** when nearly everything leaves the pack in one conversation, that person is noted (`keeper.py`). The
  goal "own things" names them, and once they are dead their body is searched first.
- **When to take them back by force:** to attack someone whose factions are all outside the law is no crime. The game asks the
  same (`IsInEvilFactionsOnly`), and 770 people in the master file are like that, Harrow among them. She is told so, and the
  moment is when none of their friends is near.
- **Whom the first blow brings:** everyone who shares a faction with the one attacked, within 3,000 units (`keeper.friends`).
  When that is more than she can stand, by what one of them cost her before, the attack is refused and she is told why
  (`session._too_many`).
- **A loss without armor** says nothing about the same enemy once she wears three more pieces (`session._still_too_strong`).
- **Going back far enough:** after two deaths without her things the career goes back to the last save in which she had them, and
  tells her how she lost them (`career._after_loss`, `career._robbed`). After two losses each in two halls it goes back to before
  both. Until now it took saves in one hall after a death in the other.

## Live

| Session | What happened |
|---|---|
| `shara_after_035` | Took and drew the Silver Dagger in her first decision, and played along with the cult. Nobody was hostile. The way out needs a key, and Harrow walked behind her |
| `shara_after_036` | Attacked Harrow with the next guard 1,120 units off. He came within two seconds. She hid from Harrow's spells by running down the hall to two more guards, and died with Harrow at 3 of 62 health at one point |
| `shara_after_037` | "Too strong for you" stopped the next attack, though he was alone: he bore the blame for all four |
| `shara_after_038` | Read that the others would help him, and attacked him all the same. Four guards turned on her at the first blow, the farthest 2,740 units off. She died |
| `shara_after_039` | Wanted to leave and rearm, but the door was locked. Stopped |
| `shara_after_040` | From the save before the handover. First words: "Do not surrender gear to Harrow." Killed him and three guards in her own gear, with 139 of 238 health after Harrow. Then she turned to leave, because she had been told of two deaths "with no enemy near": at her death the game no longer calls anyone hostile |
| `shara_after_041` | With the true record. Opened the gate, killed Ruma Camoran and a guard, healed, and took the Mysterium Xarxes in decision 27, with 198 of 238 health |

From that:

- Distance alone does not keep a fight between two. The first blow on Harrow sets stage 41 of the quest, and that sets the whole
  Mythic Dawn against her.
- Nobody hides toward people outside the law who have not noticed her (`duel._bystanders`). In 90 sessions a step toward such a
  one within 1,000 units woke them in 121 of 1,000 cases, and standing still in 27.
- In a lost fight against several each bears a share (`session._watch_fight`).

## Changed by hand

- The saves `shara_after_031_t00297` and `shara_after_035_t00302` were made before this. Their record of who holds her things
  (Harrow, 102 kinds) was worked out by replaying `shara_after_030` through `keeper.note`, and added to `node.json`. The
  originals are beside them as `node.before_keeper.json`.
- The verdict on Harrow in Shara's `fight_memory.json` was changed from 238 lost health to his share, 77. Both entries there were
  marked as fought without armor.
- Her four deaths in the shrine were marked in `career.jsonl` as deaths without her things, and the enemies near her in each were
  corrected from the last moment she was alive.
