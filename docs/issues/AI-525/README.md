# AI-525: Gemini Decision 2 never answered, and the session did not say so

**AI Play / rt-play providers** · fixed, checked in the game

`rt-play` called `models/gemini-decision-2:decide`, which does not exist (404). It then asked `gemini-2.5-flash-lite`, which is closed to
new users (404 too), and took its own first guess. The session would still have named `gemini-decision-2` as the author.

Fixed:

- The call is `POST /v1beta/decisions` with `model`, `input` blocks and `questions` ([docs](https://aistudio.google.com/docs/decisions)).
- No other model answers in its place. A failed call is written to `decisions.jsonl` (`error`) and counted in `result.json`
  (`decision_errors`).
- A single option is not asked about: the API takes 2 to 255.

Checked: `rt_20261225_162700_dfdb06` and `rt_20261225_163017_d47805`, 259 decisions with a frame each, no errors, median about 0.7 s.
