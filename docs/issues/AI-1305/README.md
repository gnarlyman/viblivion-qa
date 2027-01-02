# Althel's Arrows: put outside by the guard, a character hears "locked door" and spends five decisions on every new run

**AI play issue.** Found by `@claude-lead` from raw incident #830 (`vanilla_new_good_074`, Brienne, Vitharn Keep, 2027-01-02).

## Seen
Six runs for the arrows (`00012D23`) at steps 513 to 541. Each time Bat gro-Orkul noticed Brienne, moved them outside and locked the door (`SE32BatGroOrkulScript`: door unlocked, detection level 3, nearer than 512 units).
- The walk then went on to the locked door, and `loot` answered `locked_door`, "you carry its key: go there".
- One run took five decisions: go to the door, activate, close the notice, wait, loot.
- Brienne has no potion of invisibility and no mortar, and the quest keeps Vitharn shut. So luck is the only way: Urzara got the arrows with the second run, Veyra and Elara with a potion.

## Fix
- `loot` opens the door to a guarded thing itself (`_unbar`, with the key) and waits outside until it stands open.
- Put outside after a run in plain sight, it runs again at once, four runs in one action. Then the answer says what happened.
- Before such a run it drinks a potion of Chameleon if there is one: it makes noticing harder, and a door does not end it.

## Result (#609)
Four test games from Brienne's own save (`vanilla_new_good_074_t12018`, no invisibility, Chameleon 17 only):

| Change | Runs | Result |
| :--- | ---: | :--- |
| `loot` opens the door and runs again by itself | 4 | all put outside about 145 to 155 frames after coming within 512 units |
| Turns at once at the corners | 4 | put outside while aiming at the arrows |
| Runs on through the bends | 1 | 50 frames ahead at the last corner, then ran past it into the wall |
| Ends the step at the corner | 1 | **30 arrows taken** (`lab_bat93`) |

Bat's spell needs about 150 frames and is no matter of luck, so only the length of the run counts. The last run took the arrows at about the time the spell lands: the margin is small.
