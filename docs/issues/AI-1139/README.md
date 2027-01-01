**AI Play Issue** Â· seen in `batch1_neutral_210` (turns 20â€“222, raw incident #438)

## What happens
"Two Sides of the Coin": Jorundr talks to fellow prisoners only. The journal says so, and so does the plan: get arrested without hurting anybody.
No action of hers can do that:

- Taking a thing that belongs to somebody is refused while anybody watches. To be arrested, somebody has to watch.
- Trespassing was tried instead: the Great Hall at night, the barracks, the Lord's Manor (locked), Ongar's house. No warning came, `listen` was quiet every time, and every guard only talked.

So she goes from house to house, asks guards, and asks Jorundr again through the locked gate.

## What is missing
One way to be arrested when, and only when, a quest needs her in jail:

1. The talk data tell which quest needs it: lines that are only said to somebody in jail.
2. Take the cheapest thing that belongs to somebody, in sight of a guard. No blow, no lock, nobody harmed.
3. Answer the guard with "Go to jail", never with "Resist arrest".
4. In the cell: speak to the one the quest names **before** sleeping in the bed, which serves the sentence.

It costs a few gold of bounty and a day in jail (a skill may drop by a point). Good characters steal for a quest of their side only as a last resort; this is one.

## Also seen
- "Watch for changes at the obstacle" four times in a row at a locked door, three times over.
- `listen` is offered again after it was quiet three times.

## What the game asks for (read from the master file)
The quest's own script (`MS09Script`) only asks: `IsPlayerInJail == 1` while she is in `BrumaCastleDungeon`. It sets `BeenJailed`, and from then on the quest can go on.
So it has to be the jail of **Bruma**, once; a theft in another city is no use. This is the only quest in the game that cannot go on without jail. For `TG00FindThievesGuild` it is one way of several.
