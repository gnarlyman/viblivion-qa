**Class:** AI play issue (route planner). Not a game bug.

### What is wrong
The two sides of a load door are two objects, and often only one of them has the lock. The game (`TESObjectREFR::GetLock`) then uses the lock of the door behind. The planner did not:
- `World` never set `mapped_lock` for doors at all, only for containers.
- The game data hook reports `locked: 0` for the side without the lock, and the planner took that as proof that the door is open.

So characters were sent to a hard-locked door again and again. Seen at the outer door of Vitharn Keep, `000150CF`: its lock (level 20, with a key) is on `00018B18`. Sessions `batch1_good_187`, `188`, `191`.

### How common
In `Oblivion.esm`: 6,665 load doors, 1,082 with a lock, 541 of those with the lock on the far side only.

### Fix
- The map reads door locks, and marks a door whose lock is on the far side (`lock_beyond`).
- "Not locked" from the hook no longer counts as open for such a door.
- A door is still open for a character who carries its key or has seen it open.
- With the new map, the route from the bailey wall to the keep takes the free door `0001A3BF`.

### Still to see
The new route in a live career.
