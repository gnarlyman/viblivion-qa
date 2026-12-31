**AI Play Issue.** Raw incident #294, `vanilla_new_good_024` (Brienne), The Hunter's Run (`00015E44`), model turns 146-175 and on until the session ended `stalled`.

## What happened
Brienne swims in a pool and comes to a low arch at `1622, 1106`. The way goes on behind it. Every walk ended `stuck` there, whatever it was to: 54 holds in one session (records 4891-5842). The pictures (`frames/t1585.webp` to `t1761.webp`) show the arch just over the water.

## Cause
`footing.opening` answers "how deep does a swimmer have to be to get on?" for the walker (`walker.dives`), which asks only when something holds her up. By the map of the game the underside of the arch is 119-123 above the feet of one who floats there. The rule wanted 112 (`solid.BODY`), so the answer was "nothing is in the way" and she never dived. The game does not let her through, although she is shorter than most (camera 108.9, height 0.95).

The margin `SPACE` (40) was used for how deep to go, not for whether she fits.

## Fix
A roof that clears her head by less than `SPACE` is in the way of a swimmer who is held up. On the real map the answer for that spot is now -152 to -168 (she floats at -122).

## How often
60 sessions of the six careers: 59 holds at the surface indoors, 54 of them at this arch.

## Lab, 2026-12-31 07:17 MST
`lab_arch3`, build 407, from `vanilla_new_good_024_t04367` (the same character, just before the pool). `go_to 0006E4D2`: held at `1622, 1106, -123` (record 265), "the way on is under water: dives", under the arch at -136 to -199 with 29 of 30 seconds of air left, `arrived` after 62 steps with no `unstuck` move. The same walk had ended `stuck` in the live session.

Live: Brienne was handed over (session 026) and came past the pool another way, so a dive in a live career has not been seen yet.
