**AI Play issue** (fleeing). Watchdog incident #242, `vanilla_new_evil_020`, Serpents Wake Mid Deck, t18â€“t41.

Two Spectral Sailors, a weapon that could no longer hurt them, 181 health. The one way out was the ladder `00094A12`, 38â€“52 m away, through which Veyrala had just come. In fourteen decisions they went to six other things first: the trap door to a dead end twice, and wooden doors between the rooms of the same deck (`00014B9D`, locked: `activate` refused; `00094A19`, `00014B98`, `00014B9E`). Health went from 181 to 39 before they climbed the ladder and were safe at once.

`withdraw_via_P1` ("Approach P1 (Wooden Door â€¦) to funnel or disengage") is offered for any door near, whether or not it leads out of the area. A door between two rooms stops no follower. The decision model gave the ladder 0.10â€“0.29 each time and chose a "P" door with 0.19â€“0.43.

**What the code should ask:** which door ends this chase? One that leads to another area and is not locked. A door inside the same area is a place to fight one at a time, which is of use only to somebody who can hurt them.

Also: the plan sent them back down to the sailors with a sword whose charge was nearly gone (compare AI-1041).
