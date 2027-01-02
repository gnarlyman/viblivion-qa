# Refused at an open door: three early tries counted against it although the scene had moved on

**Class:** AI play (harness). **Seen:** `vanilla_new_good_070` steps 335-353 (Brienne at the strange door in Niben Bay, `000133BD`), session ended "stalled". `vanilla_new_knight_058` has three refusals at a "Door" too (not looked at closer).

## What happened
The door's script says "This door will not yet open to you." until `SE01Door.GatespeechVAR` is 4, that is until the voice has spoken four times. Brienne used the door three times meanwhile. Then the voice said "Really, do come in. It's lovely in the Isles right now." and the door was open. But `_inert_activation` refused the next two tries without pressing the key ("Door has failed 6 times. It cannot be used from here"), and the run stalled. The next session, with a fresh count, walked through at once.

## Cause
A use for nothing was forgotten only when a quest moved on. Here no quest stage changes. The refusal also never told the planner what the game itself had said.

## Fix
The check is a module of its own now, `play/inert.py`:
- A new line that somebody speaks (`Overheard.speech`, the game's own spoken lines without small talk) is good for one more try.
- The refusal repeats the words of the game ("Each time the game said: ...") and says to listen until a scene is over.

## Checked
On the recorded session: refused at 15903, 15908 and 15919, while the voice was speaking, and allowed at 15930, right after "Really, do come in".
