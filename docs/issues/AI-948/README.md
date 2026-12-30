# Locked in for the night: nothing says why there is no way out

**Class:** AI Play Issue (harness), not a game issue. From the soak watchdog, `raw_incidents` #71.

**Seen:** `batch1_good_140` (Elara) t13-53, Fighters Guild of Chorrol `000235DE`, 01:50 to 07:06 game time. All three doors
to the street (`0001048D`, `0001DBFB`, `00010490`) are locked at night (level 90). `fast_travel` was refused indoors three
times, `travel` gave `no_route` four times, without a reason. 18 decisions until the planner guessed it and waited until 9;
then Elara walked out.

**Is she really locked in?** Yes. By `TESObjectDOOR::Activate` a locked door lets the player out only if it is hers or if she
is trespassing. The guild hall is a public place, so she is not.

**Fix:** `levers.locked_in` looks whether every way outside is behind a door found locked, from every room of the
building. `travel` gives it as the reason for `no_route`, and a `fast_travel` step is not tried but answered with it. At
night it says to wait until 9.

**Left for later, not seen yet:** in a private house at night she IS trespassing, and there the game opens a locked
door to the street (unless its level is 100). The walks take such a door for shut.
