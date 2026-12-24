# AI-393: live video, sound and recording of AI sessions

**Status: BUILT on 2026-12-24, tested in scripted sessions on build 359.** How it works: [Live video](../../AI_PLAY_DESIGN.md#live-video).

## Asked for

Watch a session as real-time video with sound taken from the game process, record it to a folder set in the WebUI while watching,
keep the AI pages fast, and do not disturb the games. Pictures may be 1080p or larger later.

## Measured

| | 640×480 | 1850×1041 |
|---|---|---|
| Present to browser screen, median | 65 to 80 ms | 27 ms (one short run with holds) |
| Capture in the game's present thread, mean | 18 to 26 µs | 19 µs |
| Sound mixing in the game, mean | 20 µs | not measured |
| Game frame rate, unwatched / watched | not measured | 41.5 / 40.5 fps, holds included; runs varied by more |
| Game CPU, unwatched / watched | not measured | 44 / 47 % of one core |

- **First picture:** 0.3 to 0.9 s after the first click, about 0.1 s while the streamer is up.
- **Overview page:** content after 130 to 240 ms, before 820 to 860 ms. Every poll looked at each finished session. The session page
  stayed at about 240 ms.
- **Picture and sound in a recording:** the silences of the holds start within about 20 ms of the still pictures.

The game window did not grow past 1850×1041 on this desktop, so larger sizes were tested in the encoder only, and scaling down in the
game only from 640×480 to 320×240.

## Tested failures

Streamer killed while recording, copy of a file being recorded, web server restarted while recording, game ended while recording, folder
missing, NAS host not answering, tab hidden, and a server without elevation reading a game started from an elevated shell.

## Found on the way

The first version accepted the video connection only under an IP address, `localhost` or the machine's name. Through a reverse proxy it
answered 403, and the page stayed at "Connecting…". The check is gone, also for starting and stopping runs, and the page now says when it
cannot connect.

Recordings first held H.264 in Annex B layout inside the MP4. FFmpeg plays that, other players may not. `test_live_video.py` now checks
the layout.
