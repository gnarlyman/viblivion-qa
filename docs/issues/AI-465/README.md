# AI-465: live video stutters and jumps back and forth on a phone

**Status: FIXED on 2026-12-24 in simulation and on an emulated phone. Not yet confirmed on a real phone.** Part of
[AI-393](../AI-393/README.md).

## Seen

On a phone the live video stuttered and "rubberbanded", in the mobile and the desktop view. A laptop on the same Wi-Fi played it well.

## Cause

The player kept about 80 ms in hand and judged its delay right after new pictures had come. Two things that phones do break that:

- **Data comes in bursts.** The radio sleeps in between. The player ignored waits over 0.4 s, took each burst for a delay, jumped forward,
  ran dry in the next gap, and jumped again.
- **The decoder keeps pictures back**, although the stream says that none is out of order. With three or six of them held, 80 ms is less
  than the decoder needs: the player stalled all the time, on an even network too. Desktop browsers hold none.

Whether the phone in question does the second is an assumption. Both are imitated in the tests, not measured on the phone.

## Fix (`static/views/ai_video.js`)

- What counts is the **reserve**: what was left to play when the next picture came, at the worst moment of the last 8 s.
- What is still in the buffer when the video stalls is the decoder's share. It is kept on top, for the sound too.
- A stall over 0.1 s raises the reserve by its length. Half of that is forgotten in 30 s.
- Too much reserve is played off at 3 % more speed. The player jumps only when it was 0.5 s too much for 8 s, or 1.5 s for 2 s.
- Sound that comes in a burst is no longer thrown away.
- When a viewer's video ran unevenly, the page tells the server, which writes a line to `web.err`: "Live video of … was uneven".

## Measured

Chromium as a Galaxy phone, processor slowed down four times, the same running session for both players, 25 to 45 s each:

| | Before | After |
|---|---|---|
| Even network, decoder holds 6: stalls | 203 | 3 |
| Network gaps of 0.5 to 1 s, decoder holds 3: time frozen | 47 % | 0 % |
| The same: jumps forward | 33 | 0 |
| Network gaps: pieces of sound thrown away | 403 of 1671 | 0 of 1624 |
| Desktop, even network: behind the game | 70 to 90 ms | about 75 ms, up to 250 ms after a stall over 0.1 s |

On a connection with such gaps the video is now about 1 s behind the game, because it has to be.

`tests/test_ai_video_player.py` runs the player against a simulated network and decoder. The old player fails there.
