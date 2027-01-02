Raw incident #773, Elara `batch1_good_235` steps 785-850, "Two Sides of the Coin": 25 decisions in Castle Bruma Dungeon to get arrested. Jorundr speaks only to a fellow prisoner.

- The guide says: `activate` a locked Prison Cell Door and let the jailor see it. Step 786-788: a walk met the locked gate `000517D2` and the lock was picked on the way, unseen. So the one chance was used up.
- The other cell doors stood open already. Nothing else in the guide leads to an arrest, and the harness refuses each lock with "To open this lock is a crime".

Ideas: a door of a `caught` step is not picked on the way while nobody sees it. And the guide names a second petty crime for when no cell door is locked.

### 2027-01-02: seen again (raw #775), session 235

- Elara went to the locked "Average" door `000834B3` in the Jerall View Inn for a witnessed lockpicking, three times. The walk only says "arrived": the step allows a lock to be picked in plain sight at five doors of the castle dungeon only, and those were all opened unseen before.
- Two halves: (1) a door named for being caught at must not be picked while nobody looks on, neither on the way nor by choice; (2) what is left when all five are open: the Evidence chest `00051803` beside the jailor, or any locked door in the town.

### 2027-01-02: fixed in #595

The step names only the Evidence chest `00051803` beside the jailor now: the five cells lie out of the jailor's sight. A lock to be caught at stays shut while nobody is near (`alignment.unwatched`, `locks.UNWATCHED`).

Lab from `batch1_good_235_t25974` (build 407): activate the chest, Auto Attempt, 69 frames later the jailor offered Go to Jail / Resist Arrest / Pay Gold, and after "Go to Jail" the quest was updated.

Open: `alignment.watcher` counts people behind walls too (1,500 units, no line of sight for peaceful people in the turn records).
