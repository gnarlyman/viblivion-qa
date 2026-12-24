# AI-368: she should follow a known good path, not test the ground

**Status: OPEN. What the feature will do is written up in [Navigation](../../AI_PLAY_NAVIGATION.md), which replaces the plan
below. Step 1 of 5 is built (2026-12-24): one request is one trip. Three full Kvatch runs in a row passed on it, with about
100 decisions instead of 142 and 156, and 2 to 8 moves by hand instead of 26 and 28.**

The user, watching `shara_kv_01`: "i don't know why she needs to test if a slope is approachable or not, shouldn't that
be clear? Is it possible to provide a navigation path to the character? One that is always possible and the shortest
valid route? This is a larger change so we should be careful."

## What she has now

- `travel` and `go_to` already follow a route: A* on the game's own path network (`PGRD`), the graph its characters walk on.
- The network has gaps. It says nothing about ground between its nodes, about people in the way, or about a goal off it.

## What goes wrong, measured

1,358 decisions, `nat_01_zz*` and `shara_kv_*`, 2026-12-22 and 23. About 300 walks.

| End of the walk | Count | Is it the ground? |
|---|---:|---|
| Arrived | 188 | |
| An enemy came near, or she was hit | 48 | no |
| Cut off by the walk timer, still on the way | 27 | no |
| Stopped at a trap warning | 22 | no |
| Stuck, or the same blocked route again | 9 | yes, or a person |
| Arrived, but could not aim at the goal | 5 | partly |

- **Terrain stops about 4 percent of walks.** The slope testing seen on screen is mostly what she does after the timer or a
  trap warning hands control back: 50 blind `move` steps, 15 `inspect`, 5 `look`.
- **The trap warnings cost more than the traps.** 27 stops were checked. In the 20 inside Oblivion no health was lost in
  the next three decisions. The largest loss outside was 18, with an enemy about.

## Plan, smallest first

1. **Keep walking.** `travel` goes on through a trap warning while health is good, choosing the side of the path away from
   the trap, and stops only for one that has really hurt her. It goes on past the timer while it makes progress.
   *Test:* the same 27 places; health lost per walk, decisions per kilometre.
2. **Say that the path is good.** Each route states its length, that it is on the game's network all the way, and the one
   leg that is not, if any. Then there is nothing to probe.
   *Test:* blind `move` steps per walk go to nearly zero.
3. **Only if ground still stops her: know the ground.** Read land height (`LAND`) and slopes for the legs off the network,
   and drop legs steeper than the player can climb. Buildings and rocks need the collision meshes. That is the large part,
   and it should be decided on the numbers left after steps 1 and 2.

"Always possible and shortest" can be promised on the game's network. It cannot be promised across open ground without
step 3, and a person or a closed gate can still stand in the way.

## Also here: a straight line over an edge (`shara_kv_rt2`, step 4694)

- She was sent to a Scamp 8,200 units away, far below the tower (`go_to FF00186C`, to confirm a death). The path network
  has no way there from the walkway, so the walk went straight for it, off the edge: 219 to 47 health.
- Not the fault of real time: in six other runs she kept to the walkway at that spot, and no step ran longer than asked.
- The same kind of fall killed `c84` ([AI-363](../AI-363/README.md)). The hint after it ("this way goes over a cliff") comes
  too late.
- **For step 2 of the plan:** a walk that leaves the network must know the ground ahead, or not go. A target with no way to
  it is an answer to give the player, as it is for enemies ([AI-369](../AI-369/README.md)).
- While she falls, each skill gives up at once and the model is asked again in mid-air: five decisions in one fall. A skill
  should wait until she stands.
