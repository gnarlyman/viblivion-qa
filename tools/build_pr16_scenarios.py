# ruff: noqa: E501
"""Builds the s_pr16_* scenario scripts (shared Retail/viblivion timeline) and prints index entries.

usage: python tools/build_pr16_scenarios.py <repo root> [--write-index]  (see docs/reports/pr16_change_coverage.md)
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

WT = Path(sys.argv[1])
sys.path.insert(0, str(WT / "src"))
from vibqa.script_paste import expand_paste, paste_events  # noqa: E402

PREAMBLE = [
    "400 mouse_move -400 400", "403 mouse_move -400 400", "406 mouse_move -400 400",
    "409 mouse_move -400 400", "412 mouse_move -400 400", "415 mouse_move -400 400",
    "428 mouse_move 118 -101", "439 mouse_button 0 down", "443 mouse_button 0 up",
    "597 mouse_move 203 -138", "618 mouse_button 0 down", "622 mouse_button 0 up",
]
KEY = {"W": "0x11", "A": "0x1E", "S": "0x1F", "D": "0x20", "E": "0x12", "R": "0x13", "F": "0x21",
       "C": "0x2E", "T": "0x14", "TAB": "0x0F", "ESC": "0x01", "F5": "0x3F", "F9": "0x43",
       "SPACE": "0x39", "CON": "0x29", "SHIFT": "0x2A"}


class S:
    def __init__(self, name, subsystem, header, intent, note):
        self.name, self.subsystem, self.header, self.intent, self.note = name, subsystem, header, intent, note
        self.ev: list[tuple[int, str]] = []
        self.shots: list[tuple[str, int]] = []
        self.cur = 770

    def add(self, f, line):
        self.ev.append((f, f"{f} {line}"))

    def key(self, k, hold=4, gap=4, at=None):
        f = self.cur if at is None else at
        self.add(f, f"key_down {KEY.get(k, k)}")
        self.add(f + hold, f"key_up {KEY.get(k, k)}")
        if at is None:
            self.cur = f + hold + gap
        return f

    def press(self, k, at=None):
        f = self.cur if at is None else at
        self.add(f, f"key_down {KEY.get(k, k)}")
        return f

    def release(self, k, at=None):
        f = self.cur if at is None else at
        self.add(f, f"key_up {KEY.get(k, k)}")
        return f

    def wait(self, n):
        self.cur += n

    def console(self, cmds, close=True, linger=0, load=False):
        """Open the console, paste the commands, optionally keep it open, close it.

        load=True: the last command is a coc (auto-closes the console on load); a redundant close
        follows 80 frames after the paste, as in the other scripts, then 230 frames for the load.
        """
        self.key("CON", gap=8)
        arg = "\\n".join(cmds)
        _ev, end = paste_events(self.cur, arg)
        self.add(self.cur, f"paste {arg}")
        self.cur = end + 8
        if load:
            self.cur = end + 80
            self.key("CON")
            self.cur += 230
            return
        self.cur += linger
        if close:
            self.key("CON", gap=2)

    def mouse(self, dx, dy, n=1, every=1, at=None):
        f = self.cur if at is None else at
        for i in range(n):
            self.add(f + i * every, f"mouse_move {dx} {dy}")
        if at is None:
            self.cur = f + n * every
        return f

    def click(self, at=None, hold=4):
        f = self.cur if at is None else at
        self.add(f, "mouse_button 0 down")
        self.add(f + hold, "mouse_button 0 up")
        if at is None:
            self.cur = f + hold + 4
        return f

    def shot(self, name, at=None):
        f = self.cur if at is None else at
        self.shots.append((name, f))
        return f

    def text(self):
        lines = [f"# {self.header}"]
        lines += [f"# {h}" for h in getattr(self, "extra", [])]
        lines += [f"# shot: {n} @{f}" for n, f in sorted(self.shots, key=lambda x: x[1])]
        lines += PREAMBLE
        lines += [ln for _f, ln in sorted(self.ev, key=lambda x: x[0])]
        return "\n".join(lines) + "\n"

    def exit_frame(self):
        last = max([f for f, _ in self.ev] + [f for _, f in self.shots])
        return last + 60

    def entry(self, sha):
        return {
            "name": self.name,
            "subsystem": self.subsystem,
            "intent": self.intent,
            "status": "unconfirmed",
            "exit_frame": self.exit_frame(),
            "shot_frames": sorted({f for _, f in self.shots}),
            "world_anchor_frame": 750,
            "owner_note": self.note,
            "source": "viblivion-qa",
            "source_sha256": sha,
        }


def pace(s, start, end, step=60):
    """Walk forward and back in turns (W then S, `step` frames each), so the player moves but stays put."""
    t, keys = start, ("W", "S")
    i = 0
    while t < end:
        k = keys[i % 2]
        s.add(t, f"key_down {KEY[k]}")
        s.add(min(t + step, end) - 1, f"key_up {KEY[k]}")
        t += step
        i += 1


def common_setup(s, cell, first_person=True, extra=()):
    if first_person:
        s.key("R", at=770)
    s.cur = 808
    s.console(["tgm", "tai", *extra, f"coc {cell}"], load=True)


SCEN: list[S] = []

# ---------------------------------------------------------------- S1 dusk lights + cell crossing (G-136 class)
s = S(
    "s_pr16_dusk_lights_cell_cross",
    "World & Cells",
    "PR #16 (#113 render thread x cell loading): walk across the Chorrol 084C->084B cell border three times. "
    "Pass A at noon (control). Pass B right after `set gamehour to 19.87`, the dusk light switch-on that "
    "found G-136, with a console setpos back into 084C. Pass C walks back south after the lights are on.",
    "PR #16 coverage (render-thread load attach, G-136 class) by walking instead of a console teleport. "
    "tgm, tai, coc ChorrolExterior14; fw clear. Each pass: setpos (-70126, 94190, 14480), 18 u south of the "
    "084C/084B border, then W walks north across it. Pass A at 12:00 (control). Pass B at 19.87: the lamps "
    "switch on in the first unpaused frame, just before the cell change. Pass C: turn south and walk back "
    "across at night. Shots 4/12/30/60/120 frames after each walk starts. Look for 'Loading area...' above "
    "the compass and a hitch frame in FPSPhases.csv. Retail and main show neither.",
    "PR #16 change-coverage (docs/reports/pr16_change_coverage.md). Expected on unfixed #113/#16: 'Loading "
    "area...' in pass B shots; fixed by fork #21 (0a8f24a).",
)
s.extra = ["Read 'Loading area...' above the compass in the B shots; A and C are controls."]
common_setup(s, "ChorrolExterior14")
pos = ["player.setpos x -70126", "player.setpos y 94190", "player.setpos z 14480"]
for tag, cmds, angle in (
    ("a_noon", ["fw 00038EEE 1", "set gamehour to 12", *pos], 0),
    ("b_dusk", ["set gamehour to 19.87", *pos], 0),
):
    s.console([*cmds, f"player.setangle z {angle}"], linger=120 if tag == "b_dusk" else 0)
    w = s.press("W")
    for d in (4, 12, 30, 60, 120):
        s.shot(f"{tag}_w{d}", at=w + d)
    s.release("W", at=w + 150)
    s.cur = w + 200
s.console(["player.setangle z 180"])
w = s.press("W")
for d in (4, 12, 30, 60, 120):
    s.shot(f"c_night_back_w{d}", at=w + d)
s.release("W", at=w + 150)
SCEN.append(s)

# ---------------------------------------------------------------- S2 night torch + light spell on terrain (LandFuse / PassCache)
s = S(
    "s_pr16_night_torch_terrain",
    "Rendering & Shaders",
    "PR #16 (#113 LandFuse/LandFuseA/LandFuseP + PassCache): point lights on landscape at night. WeyeExterior "
    "23:00 clear, torch in hand, first and third person, then Starlight on self; ground in every shot.",
    "PR #16 coverage (#113 fused land shader with point lights and alpha layers, pass/state cache): tgm, tai, "
    "coc WeyeExterior; fw clear, 23:00; add and equip Torch (0002CF9F). First person looking down at the "
    "road/grass blend, walk forward, third person (R), turn 90 degrees, then cast Starlight (000A9825) on self "
    "and look again. Compare the lit terrain against Retail: pool shape, falloff, texture-layer blend, seams.",
    "PR #16 change-coverage. Most exterior scenarios pin noon, so point-lit terrain had no direct coverage.",
)
common_setup(s, "WeyeExterior")
s.console(["fw 00038EEE 1", "set gamehour to 23", "player.additem 0002CF9F 1", "player.equipitem 0002CF9F"])
s.wait(60)
s.shot("fp_torch_level")
s.mouse(0, 30, n=10)
s.wait(40)
s.shot("fp_torch_look_down")
w = s.press("W")
s.release("W", at=w + 120)
s.cur = w + 160
s.shot("fp_torch_after_walk")
s.key("R")
s.wait(90)
s.shot("tp_torch")
s.mouse(40, 0, n=10)
s.wait(40)
s.shot("tp_torch_turned")
s.console(["player.cast 000A9825 player"])
s.wait(90)
s.shot("tp_starlight")
s.key("R")
s.wait(60)
s.shot("fp_starlight_look_down")
s.mouse(40, 0, n=10)
s.wait(30)
s.shot("fp_starlight_turned")
SCEN.append(s)

# ---------------------------------------------------------------- S3 menus mid-motion
s = S(
    "s_pr16_menu_midair_motion",
    "Physics & Havok",
    "PR #16 (#115 menu-exit step clamp + SimInterp reset, #113 render thread stop/start at menus): open menus "
    "mid-fall, mid-jump and with a Fire Ball in flight, then close them; motion should continue as in Retail.",
    "PR #16 coverage (fixed-tick menu-exit clamp, interpolation reset and render-thread hand-off around menus): "
    "third person, tgm, tai, coc WeyeExterior, fw clear, noon. (1) setpos z 2165 (1200 u above the road) and "
    "open the Tab menu 30 frames into the fall for 60 frames. (2) Run forward, jump (E) and open the pause menu "
    "(Esc) near the apex for 60 frames. (3) Walk, cast Fire Ball (000A97E7) ahead and open Tab 60 frames after C, with the ball in flight. "
    "Shots just before each menu, in it, and 1/5/15 frames after it closes; the state track compares the fall "
    "and the jump arc with Retail.",
    "PR #16 change-coverage. Run at --shim-fps 60/144/240 against the Retail golden.",
)
common_setup(s, "WeyeExterior", first_person=False)
s.console(["fw 00038EEE 1", "set gamehour to 12", "player.addspell 000A97E7", "SelectPlayerSpell 000A97E7",
           "player.setpos z 2165"])
s.wait(30)
s.shot("fall_before_menu")
s.key("TAB", gap=26)
s.shot("fall_in_menu")
s.wait(30)
k = s.key("TAB", gap=0)
for d in (1, 5, 15, 60):
    s.shot(f"fall_after_menu_{d}", at=k + 4 + d)
s.cur = k + 4 + 200
w = s.press("W")
s.key("E", at=w + 40)
s.shot("jump_before_menu", at=w + 54)
s.key("ESC", at=w + 56)
s.release("W", at=w + 60)
s.shot("jump_in_menu", at=w + 90)
k = s.key("ESC", at=w + 116)
for d in (1, 5, 15, 60):
    s.shot(f"jump_after_menu_{d}", at=k + 4 + d)
s.cur = k + 4 + 150
w = s.press("W")
c = s.key("C", hold=6, at=w + 10)
s.release("W", at=c + 70)
s.shot("fireball_cast_30", at=c + 30)
s.shot("fireball_cast_45", at=c + 45)
s.shot("fireball_before_menu", at=c + 59)
s.key("TAB", at=c + 60)
s.shot("fireball_in_menu", at=c + 90)
k = s.key("TAB", at=c + 120)
for d in (1, 5, 15, 30):
    s.shot(f"fireball_after_menu_{d}", at=k + 4 + d)
s.cur = k + 100
SCEN.append(s)

# ---------------------------------------------------------------- S4 quicksave / quickload mid-motion
s = S(
    "s_pr16_quicksave_motion",
    "Save & Load",
    "PR #16 (#113 render-thread sync on save, parked deletes; #115 world-replaced reset of the 60 Hz clock and "
    "interpolation): F5 while walking, F5 twice in quick succession, F5 with a Fire Ball in flight, then F9 "
    "twice, once with W held.",
    "PR #16 coverage (save during a render-thread frame, load resets of the fixed tick and SimInterp): third "
    "person, tgm, tai, coc WeyeExterior, fw clear, noon, Fire Ball selected. Hold W 600 frames: F5 at +60, F5 "
    "spam at +200/+215, cast Fire Ball at +320 and F5 at +365 (ball released and in flight). Release, F9 (loads the "
    "in-flight save), then W held through a second F9. Shots after each save and around each load.",
    "PR #16 change-coverage. The quicksave in flight also exercises parked temp effects (#113).",
)
common_setup(s, "WeyeExterior", first_person=False)
s.console(["fw 00038EEE 1", "set gamehour to 12", "player.addspell 000A97E7", "SelectPlayerSpell 000A97E7"])
s.wait(30)
w = s.press("W")
s.key("F5", at=w + 60)
s.shot("walk_after_f5", at=w + 90)
s.key("F5", at=w + 200)
s.key("F5", at=w + 215)
s.shot("walk_after_f5_spam", at=w + 245)
s.key("C", hold=6, at=w + 320)
s.key("F5", at=w + 365)
s.shot("fireball_after_f5", at=w + 380)
s.shot("walk_end", at=w + 598)
s.release("W", at=w + 600)
s.cur = w + 700
f9 = s.key("F9")
for d in (240, 250, 270, 330):
    s.shot(f"after_f9_a_{d}", at=f9 + d)
s.cur = f9 + 420
w = s.press("W")
f9 = s.key("F9", at=w + 60)
s.release("W", at=f9 + 330)
for d in (240, 250, 270, 330):
    s.shot(f"after_f9_b_{d}", at=f9 + d)
s.cur = f9 + 400
SCEN.append(s)

# ---------------------------------------------------------------- S5 first-person equip / view churn while moving
s = S(
    "s_pr16_fp_equip_view_churn",
    "Combat",
    "PR #16 (#113 first-person cull list held for the render thread, parked weapon/blend-controller frees, "
    "G-126 skin matrices): swing, switch views and swap weapons while walking, then let a Bound Sword expire "
    "mid-swing in first person.",
    "PR #16 coverage (render-thread first-person list and parked frees): first person, tgm, tai, coc "
    "WeyeExterior, fw clear, noon. Steel Longsword (000229BA) readied (F); walk forward and back (W/S, 60 frames each, so the player stays on the road) with swings every 40 frames and "
    "R view toggles; Steel Bow (000733D9) + 20 arrows (000CD542), draw and release while walking; then Bound "
    "Sword (000A97BD, 15 s) cast with C and swung while pacing until it expires (about frame +900). Shots "
    "after each change and around the expiry.",
    "PR #16 change-coverage. A crash, missing/duplicated weapon or stale arm pose shows here.",
)
common_setup(s, "WeyeExterior")
s.console(["fw 00038EEE 1", "set gamehour to 12", "player.additem 000229BA 1", "player.equipitem 000229BA",
           "player.additem 000733D9 1", "player.additem 000CD542 20", "player.addspell 000A97BD",
           "SelectPlayerSpell 000A97BD"])
s.wait(30)
s.key("F")
s.wait(60)
s.shot("sword_ready")
w = s.cur
pace(s, w, w + 340)
for i in range(8):
    s.click(at=w + 20 + i * 40)
s.key("R", at=w + 110)
s.shot("sword_walk_3p", at=w + 150)
s.key("R", at=w + 230)
s.shot("sword_walk_1p", at=w + 290)
s.cur = w + 360
s.console(["player.equipitem 000733D9", "player.equipitem 000CD542"])
s.wait(40)
w = s.cur
pace(s, w, w + 300)
s.add(w + 30, "mouse_button 0 down")
s.shot("bow_drawn_walk", at=w + 90)
s.add(w + 100, "mouse_button 0 up")
s.key("R", at=w + 120)
s.add(w + 160, "mouse_button 0 down")
s.shot("bow_drawn_walk_3p", at=w + 220)
s.add(w + 230, "mouse_button 0 up")
s.key("R", at=w + 260)
s.cur = w + 330
c = s.key("C", hold=6)
s.shot("bound_sword_cast", at=c + 80)
w = c + 100
pace(s, w, w + 900)
for i in range(22):
    s.click(at=w + 20 + i * 40)
s.key("R", at=w + 450)
s.key("R", at=w + 560)
for d in (840, 870, 900, 930, 960):
    s.shot(f"bound_expiry_{d}", at=c + d)
s.cur = c + 1020
s.shot("after_expiry")
SCEN.append(s)

# ---------------------------------------------------------------- S6 mouse look sub-tick
s = S(
    "s_pr16_mouselook_pan",
    "Physics & Havok",
    "PR #16 (#115 sub-tick look in controls.cpp + SimInterp camera): slow per-frame mouse pans in first and "
    "third person, standing and while strafing, and a POV-held 3rd-person zoom. Final headings must match "
    "Retail and the 60 FPS run at any --shim-fps.",
    "PR #16 coverage (input polled every render frame, look applied sub-tick, chase camera at display rate): "
    "first person, tgm, tai, coc WeyeExterior, fw clear, noon. 1P: yaw +4/frame x180, pitch +2 x60 and -2 x60; "
    "strafe A with yaw +6/frame x180; 3P: yaw -4/frame x180 while walking; R held with mouse +6 y for 60 "
    "frames (camera zoom). Shots at the end of each pan; heading is in the state track.",
    "PR #16 change-coverage. Compare the state-track yaw with Retail and across 60/144/240.",
)
common_setup(s, "WeyeExterior")
s.console(["fw 00038EEE 1", "set gamehour to 12"])
s.wait(30)
s.shot("start")
s.mouse(4, 0, n=180)
s.wait(10)
s.shot("fp_yaw_pan")
s.mouse(0, 2, n=60)
s.mouse(0, -2, n=60)
s.wait(10)
s.shot("fp_pitch_pan")
a = s.press("A")
s.mouse(6, 0, n=180)
s.release("A")
s.wait(10)
s.shot("fp_strafe_pan")
s.key("R")
s.wait(60)
w = s.press("W")
s.mouse(-4, 0, n=180)
s.release("W")
s.wait(10)
s.shot("tp_walk_pan")
r = s.press("R")
s.mouse(0, 6, n=60, at=r + 10)
s.release("R", at=r + 80)
s.cur = r + 120
s.shot("tp_zoom")
s.mouse(5, 0, n=90)
s.wait(10)
s.shot("tp_zoom_pan")
SCEN.append(s)

# ---------------------------------------------------------------- S7 dialogue exit head tracking
s = S(
    "s_pr16_dialogue_exit_head",
    "Dialogue & Services",
    "PR #16 (fork 2ae318e post-dialogue head tracking + DialogMenu zoom-out guard, #115 1st-person FOV "
    "interpolation): talk to Tertullian Verus, leave with Goodbye, and capture his head and the camera for 2 s "
    "after; twice.",
    "PR #16 coverage (dialogue zoom-in/out camera and NPC head/spine tracking after dialogue): first person, "
    "tgm, coc ICMarketDistrictThreeBrothersTradeGoods; Tertullian Verus (0001D20A) restrained and placed as in "
    "s_dialogue_barter; activate (Space), wait in dialogue, click to skip the greeting, then click Goodbye (as s_dialogue_barter). Shots in dialogue and 2/6/12/24/60/"
    "120 frames after the exit; repeated a second time. Look for the head snapping down or vibrating, and for a "
    "FOV jump.",
    "PR #16 change-coverage. Run at --shim-fps 60 and 240 (the bug class was frame-rate dependent).",
)
s.key("R", at=770)
s.cur = 808
s.console(["tgm", "set Tutorials.PersuasionHelp to 4", "coc ICMarketDistrictThreeBrothersTradeGoods"], load=True)
s.console(["prid 0001D20A", "SetRestrained 1", "SetPos x 210.3", "SetPos y 104.8", "SetAngle z 235.5",
           "player.moveto 0001D20A -43 -9 0"])
s.wait(60)
s.console(["player.setangle z 75.5", "player.setangle x 5"])
s.wait(30)
s.shot("facing_merchant")
for n in (1, 2):
    a = s.key("SPACE")
    s.shot(f"in_dialogue_{n}", at=a + 120)
    s.click(at=a + 130)  # skip the greeting line
    s.mouse(-400, 400, n=3, every=3, at=a + 170)
    s.mouse(145, -35, at=a + 182)
    x = s.click(at=a + 196) - 4  # Goodbye (same point as s_dialogue_barter's exit)
    for d in (2, 6, 12, 24, 60, 120):
        s.shot(f"exit{n}_{d}", at=x + 4 + d)
    s.cur = x + 200
SCEN.append(s)

# ---------------------------------------------------------------- S8 wait across dusk + high timescale
s = S(
    "s_pr16_wait_timescale_city",
    "World & Cells",
    "PR #16 (#115 calendar, scripts and AI moved into the 60 Hz tick; world-time jumps): Chorrol exterior, AI "
    "on, wait 8 h from 15:00 across dusk (lamps switch on during the wait), then timescale 600 for 10 s, back to "
    "30, and a second 8 h wait across midnight.",
    "PR #16 coverage (fixed-tick calendar and process lists across time jumps): first person, tgm, coc "
    "ChorrolExterior14 (AI on, so NPCs follow their schedules), fw clear, 15:00. T opens Rest/Wait, slider to 8 "
    "h, Wait (clicks as s_shop_wait). The slider keeps the last value, so the second wait is 8 h with no clicks. Then set timescale to 600 for 600 frames and back to 30, then a second 8 h "
    "wait. Shots right after each wait and during the fast clock; game_hour is in the state track. NPC positions "
    "differ from Retail (AI on); compare hour, lights and sky.",
    "PR #16 change-coverage. AI is live on purpose: positions are not a parity check, time is.",
)
s.key("R", at=770)
s.cur = 808
s.console(["tgm", "coc ChorrolExterior14"], load=True)
s.console(["fw 00038EEE 1", "set gamehour to 15"])
s.wait(60)
s.shot("before_wait_1")


def wait_menu(s, tag, clicks=7, settle=600):
    t = s.key("T")
    s.cur = t + 90
    s.mouse(-400, 400, n=3, every=3)
    s.mouse(418, -274, at=s.cur + 3)
    s.cur += 21
    for _ in range(clicks):  # the slider remembers the last wait: 1 h + 7 clicks the first time
        s.click(hold=4)
        s.wait(12)
    s.cur += 40
    s.mouse(-400, 400, n=3, every=3)
    s.mouse(340, -166, at=s.cur + 3)
    s.cur += 21
    s.click()
    s.wait(settle)
    s.shot(f"after_wait_{tag}")
    s.wait(30)
    s.shot(f"after_wait_{tag}_30")


wait_menu(s, "1")
s.console(["set timescale to 600"])
s.wait(300)
s.shot("fast_clock_300")
s.wait(300)
s.console(["set timescale to 30"])
s.wait(30)
s.shot("after_fast_clock")
wait_menu(s, "2", clicks=0, settle=700)
SCEN.append(s)


# ---------------------------------------------------------------- S9 skinned actor in refraction passes
s = S(
    "s_pr16_chameleon_swim_refraction",
    "Water & Weather",
    "PR #16 (G-126 snapshot skin matrices, #113 offscreen refraction / RenderNormals passes, wake list touch): "
    "third person swimming in Lake Rumare, then with Chameleon on self, while swimming and turning.",
    "PR #16 coverage (skinned actors drawn in later offscreen passes on the render thread): third person, tgm, "
    "tai, coc ICTalosBridge03, fw clear, noon; SetPos (6144, 63488, -20) into deep water. Swim forward with the "
    "camera turning (underwater body through the water refraction, wake ripples), then cast Chameleon "
    "(000A97CB, 30 s) on self and swim and turn again. Look for a body or arms frozen in an old pose, smeared or "
    "detached from the moving player, in the refraction or chameleon shader.",
    "PR #16 change-coverage. Most useful at --shim-fps 144/240, where G-126's stale case was seen.",
)
common_setup(s, "ICTalosBridge03", first_person=False)
s.console(["fw 00038EEE 1", "set gamehour to 12", "player.SetPos X 6144", "player.SetPos Y 63488",
           "player.SetPos Z -20"])
s.wait(90)
s.shot("swim_start")
w = s.press("W")
s.mouse(3, 0, n=90, at=w + 30)
s.shot("swim_turn_a", at=w + 75)
s.shot("swim_turn_b", at=w + 120)
s.release("W", at=w + 160)
s.cur = w + 180
s.console(["player.cast 000A97CB player"])
s.wait(60)
s.shot("chameleon_still")
w = s.press("W")
s.mouse(-3, 0, n=90, at=w + 30)
s.shot("chameleon_swim_a", at=w + 75)
s.shot("chameleon_swim_b", at=w + 120)
s.release("W", at=w + 160)
s.cur = w + 180
s.mouse(0, 25, n=6)
s.wait(20)
s.shot("chameleon_look_down")
SCEN.append(s)


def main():
    write_index = "--write-index" in sys.argv
    entries = []
    for s in SCEN:
        txt = s.text()
        expand_paste(txt, name=s.name)  # raises on overlapping pastes
        p = WT / "scenarios" / "scripts" / f"{s.name}.txt"
        p.write_bytes(txt.encode("utf-8"))
        sha = hashlib.sha256(txt.encode("utf-8")).hexdigest()
        entries.append(s.entry(sha))
        print(s.name, "exit", s.exit_frame(), "shots", len(s.shots), sha[:12])
    if write_index:
        ip = WT / "scenarios" / "index.json"
        raw = ip.read_bytes().replace(b"\r\n", b"\n").decode("utf-8")
        data = json.loads(raw)
        names = {e["name"] for e in entries}
        kept = [e for e in data["scenarios"] if e["name"] not in names]
        base = json.dumps({**data, "scenarios": kept}, indent=2, ensure_ascii=False) + "\n"
        data["scenarios"] = kept + entries
        out = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        if len(kept) == len(data["scenarios"]) - len(entries) and base != raw and not any(
            n in raw for n in names
        ):
            raise SystemExit("index.json does not round-trip; refusing to rewrite")
        ip.write_bytes(out.encode("utf-8"))


main()







