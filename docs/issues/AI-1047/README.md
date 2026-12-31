**AI Play issue** (navigation). Watchdog incident #245, `vanilla_new_good_015`, "The Path of Dawn", t272–t314.

Sunken Sewers is one area in two parts, with a locked gate between them, and three doors lead into it from The Elven Garden Sewers. Brienne came in by the upper door (`00022B88` side, meant for Baurus). From there the chair opposite Raven Camoran (`00022CCC`) lies behind the locked gate. `sit`, `ask`, `attack` and `go_to` answered `no_free_seat`, `locked_door`, `stuck`. No answer said that another door of the area next door leads to the other part. The planner tried keys, levers and the gate for five minutes, and found the third door (`00023D2D`) by going back and forth. Then `sit` worked at once.

**What the code should ask,** when a thing in this area is cut off by a locked gate: does another door from a neighboring area come out on its side? The map has all three doors and where each one leads, so the answer "it is on the other side: go back and take the door to Sunken Sewers at ..." can be read there. `travel` should take that way by itself.

`no_free_seat` is also the wrong word for a seat that is free and out of reach.
