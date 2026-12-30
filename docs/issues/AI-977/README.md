**AI Play Issue.** `batch1_neutral_165`, Vitharn Bailey.

**Seen:** Veyra gave Hloval Dreth's Ghost (`00016825`) the dagger and he thanked her (turn 138). At turn 139 the game marked him hostile for a moment, and she attacked him (154, "killed"). At turn 1398 she attacked him again, with `hostile: 0` in that look and the looks before it.

**Harm so far:** none seen. The ghosts of this scene are set immune (`SetGhost 1`), and the scene brings them back to life every round. A mortal quest ally could be killed that way.

**To check:**
1. The first attack: whether one look with `hostile` should be enough against somebody who has just been helped or spoken to.
2. The second: why the attack was offered at all without the flag. A likely source is the record of earlier attackers (his frost spell hits an area). Not confirmed.
3. Whether "killed" was the script's doing: his script kills him when two Fanatics have struck.
