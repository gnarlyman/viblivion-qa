# AI-375: the check after fights had its own repair limits

**Status: FIXED, seen in play (`shara_kv_rt7`, `rt8`): five visits, each mending every worn piece below 90.**

- The repair action mends worn gear below 90 percent. The automatic check after every fifth kill had older limits (sword
  75, armor 60) and stopped after one piece. In `shara_kv_full2` the sword was down to 53 percent before it was mended.
- With an enemy about, the game refuses repairs. The check counted that as done and waited for five more kills.
- **Now:** one limit in one place (`field_repair.WORN_DOWN`), every worn piece in one visit, and a refused check is due
  again after the next kill.
- The check runs only for the Kvatch goal. In preparation she chooses when to repair.
- Not a fault: the web page shows gear as of the last save, so a repair appears there with the next save.
