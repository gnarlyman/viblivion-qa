# AI-378: nothing notices that she is going in circles

**Status: OPEN.**

- **Seen:** `shara_kv_rt2` made the same round trip through two doors 46 times ([AI-377](../AI-377/README.md)). The model
  gave a sensible reason each time. No check stopped the run or told the model that it had been here before.
- **Why it matters:** the cause of one loop is fixed. The next one will have another cause.
- **Idea, for any goal:** count how often the same place is entered with the same goals, key items and living enemies as
  before. After a few times, tell the model plainly what it has repeated. If that does not help, end the run as stalled.
- `AI-368`, falling: the same check would show five decisions made in one fall.
