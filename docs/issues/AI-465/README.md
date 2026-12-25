# AI-465: live video stutters and jumps back and forth on a phone

**Status: OPEN, cause unknown.** A first fix (#58) made no difference on the real phone and was taken back. Part of
[AI-393](../AI-393/README.md).

## Seen

On a phone the live video stutters and "rubberbands", in the mobile and the desktop view. A laptop on the same Wi-Fi plays it well.

## Tried and ruled out

#58 kept more video in hand, on two assumptions: that the phone gets its data in bursts, and that its decoder holds pictures back.
Both were only imitated in desktop Chromium, where the new player was much better. On the real phone it looked as bad as before.

With #58 the page reported from the real phone, for its first 10 s: 252 pictures shown, 0 dropped, 1 stall over 0.1 s, 2 jumps, and nothing
held back by the decoder. After a reload it reported no jump and no stall over 0.1 s, and the video still looked bad. So:

- The decoder does not hold pictures back.
- Gaps over 0.1 s and the player's jumps are not what is seen.
- Stalls under 0.1 s were not reported and are not ruled out. Nor is the order or the timing in which the phone shows the pictures.

An emulated phone in desktop Chromium does not show this problem. It uses the PC's decoder and display.

## Next

Measure on the real phone: when each picture appears and which one it is. Change the player only after that.

## Worth keeping from #58

On a connection with gaps of 0.5 to 1 s, today's player is frozen for almost half of the time and jumps forward; the one in #58 did not. Nobody
has reported such a connection.
