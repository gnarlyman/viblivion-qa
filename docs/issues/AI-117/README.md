# AI-117 · Combined skill and rest message delayed the advancement checkpoint

_Formerly H-311._

**Harness / QA Runner · fixed locally** in `advancement.skill_notice`. Build 135, `field_training`.

At `L5_terra_36` record 1962 the HUD combined “Your Restoration skill increased.” and “You should rest and meditate on what you've learned.” The exact skill-line detector discarded the combined form. The pilot still saw nine major gains until the area transition at `t02244`. The save confirms Restoration 26 → 27 and ten major gains.

Normalize whitespace and recognize that specific suffix independently of a recently seen ordinary message. Only request a safe checkpoint. Continue deriving ranks and readiness from the save. The original record now triggers the sample. `tests/test_play_advancement.py` covers the original miss, repeats and unrelated text.

[Combined notice at frame 1741](rest.png)
