# The Blessing of Talos is refused after Umaril's body has fallen

**Class:** harness issue (AI play). **Seen:** `batch1_neutral_187` and `_188`, Carac Abaran, stage 50 of "Umaril the Unfeathered" (incidents #215 and #216).

**What happened:** Veyra killed Umaril's body, and the journal says to cast the Blessing of Talos. The `cast` action said "No open quest gave her a spell called Blessing of Talos", three times. Veyra then listened and searched until the session ended as stalled.

**Cause:** the harness knows a quest's spell only from a script that gives it and sets a stage at once, and only when the spell does nothing but run a script. The Prophet gives this one in a conversation that sets no stage, and it also strengthens the one who casts it.

**Fix:** a spell that somebody gives the character, that is cast on oneself, and whose own script asks for exactly one stage of a quest is wanted at that stage. Over the base game and all plugins that adds one spell: the Blessing of Talos at stage 50.

**Verified live (2026-12-30, `batch1_neutral_189`, turns 0 to 31):** the first action cast the Blessing of Talos, the scene took Veyra to the sky, Veyra killed Umaril's spirit within a minute and reported to the Prophet ("I have severed his very soul").
