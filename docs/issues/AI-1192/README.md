# AI-1192: A gate that opens from behind counts as open beside its middle, and the way over the rail is unknown

**Domain:** AI play (harness). **Found in:** `batch1_neutral_219`, raw incident #596 (Fanacas, statue for "The Collector").

## What happened

Veyra pressed against the south-eastern Iron Gate `0004F39F` of Fanacas four times (turns 562-581) and gave the statue up. The game says "This gate is opened remotely". Our note said "it opens by itself for whoever walks up to it". Its floor plate lies on the far side, 258 units behind it.

## Causes

1. **Only one link of the path was closed.** Three links of the path grid meet under this gate. The map closed the one nearest to it, so every route led through the two others. The same held for 30 gates in 28 ruins and mines; ten of them did not close anything that way (Fanacas, Moranda, Belda, Bawn, Nornalhorst, Nenalata, Wendelbek, Wenyandawik, Wendir, Fort Rayles).
2. **The width of these gates was unknown.** The links beside the middle are found by the width of the leaf. For 127 Iron Gates the model had "no shape": its solid box has a weight of 100, and the reader of the model files skips all that has a weight, as loose things do. What hangs on an animated part is no loose thing.
3. **The real way was unknown.** It goes through the two northern gates, along the northern gallery, and over its rail into the hall 150 below. Hops are looked for only between parts that nothing joins, "as if every gate stood open".

## Fixed in #494

- Every link of the path that runs through the leaf of a gate is closed, also for gates that the path data does not name; gates with a weight have a shape.
- Hops are looked for between the parts that one-sided gates leave. New ways in ten ruins, none lost there, none through a gate.
- Lab `lab_fan1` from the save in front of gate `0004F39F`: `survey "Ayleid Statue"`, one `travel` (3,586 frames) ended beside the statue, `loot` took it, and the way back led out through the gate by its plate.
- Suite: 8,929 passed, only the two known failures of `test_runners.py`.

Open: unverified in a live career.
