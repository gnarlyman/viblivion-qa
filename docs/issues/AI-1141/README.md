# `loot` never uses a key on a chest

**Classification:** AI play issue (harness). **Found by:** incident #434, `vanilla_new_evil_057`, decisions 438, 439, 446.

Veyrala carried Arnora's Chest Key (`00093555`) and stood at the chest `00093554` ("Needs a key"). `loot` crouched, was unseen, never pressed activate, and said: "It is locked and stays shut. Its key is Arnora's Chest Key." Three times.

**Cause:** `loot` asks `skills.key_held`, which goes through `locked_target`, and that knows doors only (`form_type` 24). A chest (23) never has a key there. `locks._has_key` is the right question and is already used for "worth another look", so the chest is offered again and again.

**Fix:** `loot` asks `locks.has_key`.
