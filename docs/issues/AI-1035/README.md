**AI Play Issue.** Incident #232, `batch1_good_184`, "Stuck in Priory of the Nine for 18 decisions".

Elara wanted to go from the priory to the Great Chapel of Zenithar in Leyawiin. Every way out was refused: "shut off by the Knights of the Nine Symbol, and no switch for it is known", `no_route`. They walked out of that very door seven decisions later.

- The Symbol (`0100227D`, script `ND02PrioryDoorSCRIPT`) is a stair that Sir Amiel's Ring opens once and for all. The save says `open = 1`.
- `levers._state` finds the variable of a gate by the two places in its script that set it, once for open and once for shut. This one never shuts again and only asks `if open == 0` when the place loads. So it had no known state and counted as shut.

**Fix:** the condition under which a script shuts the path at loading counts as the other value. In all 615 gates of the game and its add-ons only this script changes (2 places).
