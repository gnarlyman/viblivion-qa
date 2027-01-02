**Class:** AI Play issue (harness, `play/powers.py` `steady`).

**Seen:** `batch1_good_230` steps 210, 237, 252, 269 and 284. Elara stood at 489 health and healed for the "missing" 20 up to 509. Each time the result was `no_gain`.

**Cause:** the cuirass Aegis of the Apocalypse (`000CA117`) drains 20 health as long as it is worn. The shim reports the undrained maximum, 509. So `heal`, the heals on the run and every check for "healthy" saw health missing that nothing can restore.

**Checked on records** (`batch1_good`, last four days, every 20th step)
- With the cuirass on, health never went above 489 of 509, and it stood exactly there in most samples.
- Felldew Withdrawal also shows a lasting drain (10 or 15), but there health reached the reported maximum: that one is an ability and lowers the maximum itself. It comes without a source item.

**Fix:** a lasting drain that comes from something worn is taken off `max_hp` in every observation, in the place where the carrying limit is corrected already.
