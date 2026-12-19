# AI-1 First play hold captures a darker frame than the second

_Formerly H-190._

**Harness / QA Shim (turn gate). Open, cosmetic. Found by the AI play proof of concept (session 1).**

The first observation of a `vibqa play` session is taken after the settle check sees `cMenuMode` 1 and no fade lock. Its frame is still visibly darker than the frame 30 game frames later, with the same camera pose. The likely cause is the post-load fade-in or HDR eye adaptation, which the fade lock does not cover.

**Evidence.** Session `T2_a`, build 135: [hold 0](hold0-t0000.png) (world frame 14, settle 12 frames) and [hold 1](hold1-t0001.png) (world frame 45, after a 30-frame no-op). Pose identical apart from a 0.03-unit settle in z.

**Effect.** None on the text observation or the judge. A screenshot-based driver in session 2 would see a dark first frame.

**Fix direction.** Extend the settle step with a minimum frame count after load, or settle on image brightness. Measure how many frames the adaptation takes first.

**Also after a load door.** Session `T11_none_b`: the first hold after the Weye door ([black frame](after-load-black-t0002.png), world frame after 16 settle frames through the loading menu) is fully black; the next hold, 6 frames later, shows the exterior. The fade lock is not set during this fade-in.
