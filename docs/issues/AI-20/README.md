# AI-20 Typing a character name could leave the field empty

_Formerly H-209._

**Harness / QA Runner. Fixed locally on build 135, game revision 5a9f1a0.**

In fresh `NG_full_01`, the name option was present. The model tried typing without selecting it. The skill sent keys and reported completion, but the text remained “Enter character name.” The game rejected the empty field. Nine attempts with different names failed. There was no player checkpoint. Stopped after 29 decisions ($0.242571). The sandbox was removed.

![Unchanged field after typing](empty.png)

![Game rejects the empty field](rejected.png)

Make `name_character` a single verified interaction. Select the visible field if needed, require the empty cursor, type the driver's choice through normal input, then read it back. Avoid duplicating text or claiming success on a missed click. The model still selects Done and chooses whether to confirm the character.

On fresh `NG_full_02`, turn 2 requested Hero. The recorded click at physical turn 4 changed the field to the cursor. Keyboard input at physical turn 5 produced `Hero|`. The model chose Done and confirmed the character, reaching the Imperial Prison on model turn 4. `tests/test_play_new_game.py` checks the click and keys through the mailbox. `tests/test_play_vision.py` covers a failed focus, existing text and a duplicate request.

![Verified name before confirmation](verified.png)
