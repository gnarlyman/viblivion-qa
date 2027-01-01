# A key in a chest is never named, and a way out of the ruin is given instead

**Class:** AI play (harness), locked doors and routes. Seen in `batch1_good_214` (Elara), Vilverin (Umbacano's statues), 2027-01-01 02:43-02:48 MST.

## What happened
In Vilverin Wendesel the way on leads through Gate `0006C2F9`, a very hard lock (key `0006C323`, Vilverin Chamber Key). Elara had met that lock on an earlier visit. The search for the next part of the ruin then led out of Wendesel, up through the whole ruin to the door at its top (`00049883`), which cannot be got at from there. Elara ran there twice, got stuck and left without the statue.

The key lies in the Ayleid Chest `0006C30C`, in Wendesel itself. Nothing said so.

## Causes
1. Only keys that lie about loose are known by place (17 keys). 22 more lie in one or two chests that stand somewhere. The text for those was "By the game data Ayleid Chest has it.", and only before the lock itself.
2. What is behind a known lock says "you have nothing that opens it", without the key.
3. When a far longer way round exists on the map, the locked gate on the short way is not mentioned at all.

## Fix
One rule for all keys: who lacks one is told where it lies, loose or in a chest, at the lock and at whatever is behind it; and a survey that leads round a known lock names the lock.

## Open
The path data has a way to `00049883` from inside upper Vilverin that nobody can walk.
