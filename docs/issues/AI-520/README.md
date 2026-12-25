# AI-520: Putting spare weight down takes a decision for each thing

**AI Play / Inventory** · open

`shara_after_070` took the Ring of Burden, which weighs 150, from a body in the well at Cheydinhal (decision 12). That made 439.65 of
350, and over the limit she cannot move. She spent the next 47 decisions in her pack, scrolling and dropping seven things for 40.4
in all. She was still 49.25 over when the session was stopped.

To do:
- One action that puts down what she never uses, the least valuable for its weight first, until she can walk. `market.unused` and
  `market._spare` already know these things.
- Before she takes a heavy thing, say that it will pin her. Check in the game's data whether the quest needs the ring at all.
