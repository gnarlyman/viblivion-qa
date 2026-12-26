# AI-583: The session page jumped up and down, and did not say who was playing

**AI Play / WebUI** · fixed, checked in the browser · asked for by the user

The text at the top of a session (what she is deciding, and why) grew and shrank with every decision and moved everything below it.

- The character's name and alignment stand at the top, with the level in gold to the left of the name.
- The decision text has a fixed height. Longer text is cut, opens with a click, and scrolls inside its box.
- Nothing below it moves any more.

Files: `src/vibqa/web/static/views/ai_watch.js`, `ai_panels.js`, `styles.css`. Tests: `tests/test_ai_web.py`, `tests/test_ai_viewer.py`.
