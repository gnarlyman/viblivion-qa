# AI-402: Turning round on a walkway during a chase

**Status: FIXED on 2026-12-24 on recorded fights.** Not yet seen live.

## Seen

The user watched `life_01_023` chase a wizard along a narrow walkway in Fort Nikel. She turned round again and again, and got
nowhere for 5.5 seconds with the wizard straight ahead.

The chase plans a new route every second. A route begins at the nearest point of the path network, and that point may lie behind
her.

## Fix

A route drops the points already passed: on the line from one point to the next, the first is behind (`duel._ahead`). Beside
the line, or on another floor, it stays.

Of 722 recorded chase steps the next point lay behind her in 110. With the fix it does in 3.
