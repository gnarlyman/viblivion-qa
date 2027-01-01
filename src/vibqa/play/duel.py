"""Reactive melee duel controller (AI-352).

The game is held between harness steps, so the controller can look at the fight every few frames and
decide the way a careful player does. It works from what the engine itself uses to settle a blow
(viblivion `CombatController::GetFacingTarget`, `Actor::AttackHandling`):

* a blow lands only on an actor inside the attacker's 20 degree strike cone (`fCombatHitConeAngle`,
  heading only) and within weapon reach measured edge to edge;
* a melee blow that meets a raised shield makes the attacker recoil (`Actor::Recoil`), and an attack made
  while blocking is a shield bash that staggers whoever stands in front;
* every actor's current action is in its process (`HighProcess::sAnimAction`): attack, follow-through,
  block, recoil, stagger. The shim reports it as `act` with VIBQA_OBS_EXT=1, together with `yaw`.

The rhythm: close in behind the shield, take its blow on the shield, punish the recoil, shield up again.
A foe that waits is bashed. A blow that would land on an unguarded player (mid-swing) is stepped out of.
Reach is learned during the fight from blows that land and miss.
"""

from __future__ import annotations

import json
import math
import os
from collections.abc import Callable, Iterable
from typing import Any

from vibqa.play import (
    bestiary,
    bodies,
    breath,
    companions,
    disarmed,
    immunity,
    kinds,
    lava,
    levers,
    poisons,
    powers,
    prospects,
)
from vibqa.play import protocol as P
from vibqa.play import reach as out_of_play
from vibqa.play import shed as ballast
from vibqa.play.combat.healing import exchange, outweighed
from vibqa.play.combat.memory import combat_memory
from vibqa.play.nav import near, traps

RESUME_PROMOTION = os.environ.get("VIBQA_DUEL_RESUME_PROMOTION", "1") == "1"

ACT_NONE = -1
ACT_ATTACK = 2
ACT_FOLLOW = 3
ACT_BOW = (4, 5)
ACT_BLOCK = 6
ACT_RECOIL = 7
ACT_STAGGER = 8
ACT_DODGE = 9
STRAT_HAND_TO_HAND = 0
STRAT_MELEE_WEAPON = 1
STRAT_RANGED_WEAPON = 2
STRAT_RANGED_MAGIC = 4
STRAT_FLEE = 7
STRAT_NONE = 13

TICK = 4  # frames per decision while engaged (about 67 ms)
FAR_TICK = 10  # frames per decision while closing from afar
HIT_CONE = 20.0  # fCombatHitConeAngle
AIM_OK = 9.0  # our own heading error that still lands comfortably inside the cone
OUR_REACH0 = 150.0  # feet-to-feet distance at which a longsword blow is first assumed to land
# A blow is learned from where she stood just before it, and she may have run on: rt_life_12 hit a skeleton
# with a lunge from 225, took that for her reach, and missed it 20 times from 205 to 213 (AI-618). The game's
# own rule says 163. In 1,100 blows of 14 runs 97 of 100 landed below that, 72 up to 10 beyond, 35 up to 20,
# and then one in five or fewer.
REACH_SPARE = 8.0
REACH_MOST = 230.0  # where the rule is not known
FOE_REACH0 = 175.0  # assumed until a blow on us is measured
STEP_IN = 70.0  # a staggered foe this far past a short weapon's reach is stepped up to
ENGAGE_SLACK = 20.0  # close to this much inside our reach before swinging at a waiting foe
BASH_IDLE_FRAMES = 40  # a foe that stands in reach this long without attacking is bashed
MAX_FRAMES = 45 * P.SHIM_FPS
STALL_FRAMES = 20 * P.SHIM_FPS  # past MAX_FRAMES, the fight goes on while some foe lost health this recently
POWER_HOLD = 22  # frames the attack button is held for a power attack
# While the button is held the game first starts a plain swing, and turns it into a power attack after 0.3 s
# (`fPowerAttackDelay`). In four of ten the arm had set out by then: the plain blow falls at frame 25 to 35,
# and a power attack is wound up after it. A follow-through this soon after the press is not the last blow.
HELD_BLOW = 45
# She stays with a foe while her blow is on its way, up to this much inside her reach. Of 4,156 held attacks
# eight to nine in ten landed from there, half of them just past her reach and one in ten from 40 past it. One
# in five ended out of reach: the foe stepped back in the 0.8 s a blow takes, and often she did, too (AI-787).
BLOW_IN = 40.0
CLOSES_IN = 150.0  # units a run covers until a blow has come down
SWING_THROUGH = os.environ.get("VIBQA_DUEL_SWING_THROUGH", "1") != "0"
# Not while a second foe strikes at her: in 26 test fights that cost 44 health a minute instead of 25.
SECOND_STRIKES = os.environ.get("VIBQA_DUEL_SECOND_STRIKES", "1") != "0"
# Once her blow has come down she cannot block for half a second. She steps out of reach at once.
STEP_OUT = os.environ.get("VIBQA_DUEL_STEP_OUT", "1") != "0"
POWER_FATIGUE = 60.0
# One fatigue multiplier scales our block share, our weapon damage and our stagger resistance
# (CombatFormulas.cpp), and a power attack costs about a quarter of the bar. Power attacks and lunges
# only while the bar is at least this share of its rested peak; below it, tap and let it recover.
FATIGUE_SHARE = float(os.environ.get("VIBQA_DUEL_FATIGUE_SHARE", "0.65"))
# Into a recoil it is worth the last of the bar (AI-507): of 394 four missed, for 15.1 damage and 3.4 health
# lost, where a tap does 5.0. A lunge costs 8 to 9 health, so it keeps the higher share.
SURE_SHARE = float(os.environ.get("VIBQA_DUEL_SURE_SHARE", "0.3"))
LAST_FLOOR = 0.15  # below this share of health even a nearly dead foe is not worth staying for (rh9 died)
# Power attacks issued within 125 land 20 of 22 times, farther about half (rh3/rh4/k4 traces); half of a power
# attack is still twice a tap. pn A/B, two batches: Clannfear 89 vs 120.5 lost at 165 vs 125.
POWER_NEAR = float(os.environ.get("VIBQA_DUEL_POWER_NEAR", "165"))
# ... or this much short of where her blows are known to land. A claymore struck the minotaurs at 200 to 250,
# and 11 of its 14 taps were taken for 165 (clay_lab_2). From 150 to 225 all of 62 power attacks landed.
POWER_SHORT = 20.0
# Per foe kind, keep the damage each class of strike dealt against the health lost while it was committed,
# and use only the classes that pay. Priors per strike from the jittered lab traces (ab34/ab35, about 900
# strikes): dealt, lost.
LEDGER = os.environ.get("VIBQA_DUEL_LEDGER", "1") == "1"
STRIKE_PRIOR = {
    "spell_open": (10.8, 3.5),  # Cold Touch into a recoil or stagger (q42: 21 casts, 23 magicka each)
    "tap_recoil": (4.0, 1.2),
    "tap_idle": (3.0, 1.5),  # practice only (see jab), never weighed
    "power_recoil": (10.0, 3.0),
    "lunge_follow": (7.5, 4.0),
    "lunge_idle": (6.0, 6.5),  # Scamp 10.8 for 12.3, Runt 10 for 13.8, Caitiff 4.3 for 5.8, Churl 7.1 for 4.9
    "power_follow": (9.0, 3.0),
    "power_idle": (8.5, 6.5),  # Clannfear 11.7 for 13.9, Scamp 9.4 for 2.6
    "bash": (2.8, 6.0),  # Clannfear 2.7 for 8.0, Caitiff 2.9 for 4.1
    # An archer with its bow up stands still and cannot block: about power_idle on the Scout 00033478
    # (sig_p33-p44: 32 strikes, 9.6 dealt for 2.5 lost each).
    "power_bow": (9.0, 3.0),
    "tap_bow": (4.0, 1.5),
}
PRIOR_WEIGHT = 2.0  # the prior counts as this many strikes
EXPLORE = 2  # strikes of a class tried against a new kind before its ledger can rule the class out
STRIKE_MIN = 1.3  # a class must deal this much per health it costs
# Blow for blow with a foe for this long without a strike of ours, any class will do: guarding alone wins no
# fight. rt_life_03 stood 150 s before a shaman, healing what it took from her (AI-582).
DRY_FRAMES = 6 * P.SHIM_FPS
# What a turn of blows costs besides the strike itself. Over 4,477 recorded strikes she lost 5.2 health for
# each, 2.2 of it while striking, so a blow that does the work of four saves three such turns. Without it a
# tap that cost nothing yet ruled every power attack out: 661 of 1,032 taps, with a power attack two to
# thirteen times as good against 21 of 22 kinds of enemy (AI-497).
TURN_COST = 3.0
STRIKE_FRAMES = 96  # a strike's account stays open this long: wind-up, swing, follow-through, the reply
PUNISH_SMART = os.environ.get("VIBQA_DUEL_PUNISH_SMART", "0") == "1"  # taps on a blocker or in a crowd
DODGE_FRAMES = 48  # a sidestep against a cast runs this long: the wind-up plus the bolt's flight
# How a blow in reach is met: "block" (shield), "backblock" (shield while stepping back), "back" (run back).
EVADE = os.environ.get("VIBQA_DUEL_EVADE", "block")
# Strike into a foe's follow-through too (not only its recoil or stagger).
PUNISH_FOLLOW = os.environ.get("VIBQA_DUEL_FOLLOW", "0") == "1"
ARCHER_OPEN = os.environ.get("VIBQA_DUEL_ARCHER_OPEN", "1") != "0"  # strike an archer while its bow is up
# Strike only into a recoil or stagger. Over sig_p16-p20 a lunge started in a foe's follow-through was caught
# by its next wind-up 19 of 27 times (4.7 HP lost a strike), a power attack there 15 of 16 (5.3), a lunge at
# an idle foe 18 of 22 (3.7); a power attack into a recoil 17 of 34 (1.7), a tap 5 of 15 (1.3).
RECOIL_ONLY = os.environ.get("VIBQA_DUEL_RECOIL_ONLY", "0") == "1"
# Shield against arrows (sig_p20: 5 arrows, 17.5 each, every one 1-2 ticks after the bow left act 5, its
# drawn aim). "release": raise it when the arrow is loosed and hold it through the flight, so the chase runs
# at full speed while the archer aims. "draw": also while it aims. "off": the chase never raises it.
BOW_SHIELD = os.environ.get("VIBQA_DUEL_BOW_SHIELD", "release")
ACT_AIMED = 5
# Never follow a foe down a drop: more than CLIFF_DROP below and closer across the floor than CLIFF_RUN
# times the drop (steeper than about 34 degrees). Off: VIBQA_DUEL_CLIFF=0.
CLIFF_GUARD = os.environ.get("VIBQA_DUEL_CLIFF", "1") != "0"
CLIFF_DROP = 150.0
CLIFF_RUN = 1.5
# Against a caster, close in instead of stepping back. A Scamp cast 9 of its 212 spells at us from under 120,
# though most of its wind-ups came there (it claws up close); 193 came from 120-300, after we stepped back.
# A shield does not stop them: 10.0 a fireball with it up, 9.9 down.
PRESS = os.environ.get("VIBQA_DUEL_PRESS", "0") == "1"
PRESS_MIN = 70.0  # closer than this, back off as before
PRESS_D = 110.0  # beyond this, step in
# Star of the West (the knight's daily power): Absorb Fatigue 100 on touch. A foe at no fatigue collapses.
# Cast once, into the recoil of a foe with this much full health or more (Clannfear, Churl, the sigil keeper).
STAR = os.environ.get("VIBQA_DUEL_STAR", "0") == "1"
STAR_HP = float(os.environ.get("VIBQA_DUEL_STAR_HP", "100"))
# The day's power that makes her stronger for a minute (an Orc's Berserk), in a fight worth it: powers.py.
POWERS = os.environ.get("VIBQA_DUEL_POWERS", "1") != "0"
POWER_WAIT = 110  # frames from the key until it must show among her effects
# Power attack a foe that stands in reach without attacking or blocking ("idle"), not only an opened one.
POWER_IDLE = os.environ.get("VIBQA_DUEL_POWER", "idle") == "idle"
POWER_IDLE_FRAMES = int(os.environ.get("VIBQA_DUEL_POWER_WAIT", "8"))
# Sidestep a cast aimed at us ("1"), or run straight in and shorten the time under fire ("0").
DODGE = os.environ.get("VIBQA_DUEL_DODGE", "1") == "1"
# Forward power attack at a foe up to this far past our reach (0 = off).
LUNGE = float(os.environ.get("VIBQA_DUEL_LUNGE", "60"))
# Break a caster's line of sight behind geometry, then wait for it out of sight ("1"; needs shim los/strat).
HIDE = os.environ.get("VIBQA_DUEL_HIDE", "1") == "1"
# Wait this long out of sight before going back out. In 200 recorded waits of up to 27 seconds ten came round,
# the last of them after 3.8 seconds (AI-625).
AMBUSH_FRAMES = 3 * P.SHIM_FPS
# Circle a foe in reach (shield up) and strike when its shield is down or we are off its heading.
FLANK = os.environ.get("VIBQA_DUEL_FLANK", "0") == "1"
# Hold a door passage against two or more foes (funnel) instead of meeting them in the open.
HOLD = os.environ.get("VIBQA_DUEL_HOLD", "0") == "1"
# With several foes, strike whichever one is open (recoil or stagger) in reach.
SWITCH_OPEN = os.environ.get("VIBQA_DUEL_SWITCH", "1") == "1"
# Punish an opening with a power attack ("power") or a quick tap that lands before its shield is back ("tap").
PUNISH = os.environ.get("VIBQA_DUEL_PUNISH", "power")
# Power-attack a blocker in its first recoil tick (rh11: a tap there does 3.7, a power attack 15.2).
BLOCKER_POWER = os.environ.get("VIBQA_DUEL_BLOCKER_POWER", "1") == "1"
FUNNEL = os.environ.get("VIBQA_DUEL_FUNNEL", "1") == "1"
LEDGE = os.environ.get("VIBQA_DUEL_LEDGE", "1") == "1"
LUNGE_GATE = os.environ.get("VIBQA_DUEL_LUNGE_GATE", "1") == "1"
CLEAR = os.environ.get("VIBQA_DUEL_CLEAR", "0") == "1"  # ab23: gating left the pair 116 vs 51 HP
FUNNEL_MODE = os.environ.get("VIBQA_DUEL_FUNNEL_MODE", "old")  # old: back + strafe (ab23 best); vec: away
# Heal mid-fight when no foe can reach us before the cast lands (rh17: two Caitiffs left at 28% each when
# we fell to 30%; 88 magicka of Heal Minor Wounds is about 80 health).
MEND = os.environ.get("VIBQA_DUEL_MEND", "1") == "1"
MEND_BELOW = 0.6
MEND_URGENT = float(os.environ.get("VIBQA_DUEL_MEND_URGENT", "0.5"))  # below this a recoil goes to the heal
MEND_ARCHER_D = 600.0  # below MEND_URGENT, an archer drawing on us beyond this does not stop a heal
# sig_p48 t2090: closing on Scout 3478 at 275 with 52.7 of 176, a heal froze the run; through the cast's
# follow-through we walked and it backed off 292 -> 444 (+2.9 HP net). 92 ticks, 279-452 away, 0 dealt.
# Running an archer down: no heal within MEND_CHASE_D above MEND_CHASE_FLOOR, and run through our own
# follow-through instead of walking.
ARCHER_CHASE = os.environ.get("VIBQA_DUEL_ARCHER_CHASE", "1") != "0"
MEND_CHASE_D = 500.0
MEND_CHASE_FLOOR = 0.2
CORNERED = os.environ.get("VIBQA_DUEL_CORNERED", "1") != "0"
CORNERED_D = 250.0  # a foe this close keeps pace with a retreat: hp_low does not walk away from it
CORNERED_RANGED_D = 1500.0  # nor from a ranged foe in sight within this
# Missing this much with magicka near full: heal instead of wasting regeneration.
MEND_DEFICIT = float(os.environ.get("VIBQA_DUEL_MEND_DEFICIT", "20"))
MEND_FULL = 0.9
# The reach a heal must keep clear of, at most (a typical blade blow lands within 175).
MEND_REACH = float(os.environ.get("VIBQA_DUEL_MEND_REACH", "200"))
# Finish before healing (sig_c06, Sigillum): 10 heals went into the recoil or stagger of a foe under 30
# health, and each one cost a kill window. Against 20B0 it sat at 37 and then 29 health for hundreds of
# frames while the summoner hit us. A foe this close to death is struck, not healed against, unless we are
# near death. Nor is a heal begun while a blade within its reach is mid-attack (4 such casts lost 3-11 each).
FINISH_FIRST = os.environ.get("VIBQA_DUEL_FINISH_FIRST", "1") != "0"
FINISH_HP = 30.0  # health at or below which a foe counts as nearly dead
FINISH_STRIKES = 3.0  # ... or this many of our average strikes against its kind
MEND_DIRE = 0.12  # below this share of our health the heal still comes first
# AI-363 sig_c55 (Scamp 20C1, alone): all 6 of its recoil windows below half health went to a heal (+7), none
# to a blow, and it died with the Scamp at 31.5 of 80 (48.5 dealt, 244.2 lost, 11 heals). Across 214 solo
# Scamp duels in sig_c*, kills averaged 2.3 heals and 0.1 windows healed; the worst losses had 11-22 heals
# (c09, c17, c35, c55). MEND_RACE: a window below half health goes to the blow, not the heal, when this fight
# has cost us more per window than a heal gives back (heals cannot keep up). VIBQA_DUEL_MEND_RACE=1 on.
MEND_RACE = os.environ.get("VIBQA_DUEL_MEND_RACE") == "1"
MEND_RACE_MIN = 2  # windows seen before their cost is trusted
MEND_SWING_REACH = 260.0  # cap on the reach a mid-attack blade must be beyond for a heal
# Not into a foe coming in (sig_c35 vs Scamp 20D7, 893 ticks, dealt 28.4, lost 221.1): 22 heals, 12 of them
# with it following in at 196-235 (act 3), each -3 to -11 over the next 25 ticks as it clawed us through the
# cast; the 9 cast in its recoil were +7 each. The heals' committed casts were 433 of the 893 ticks.
# MEND_CLOSING: no heal while a foe follows in within its reach + MEND_CLOSING_SLACK, unless below
# MEND_CLOSING_FLOOR of our health (we heal in its recoil instead). The floor is above dire: refusing every
# heal to a hovering Scamp took sig_p55 from 67 to 0. Narrower than RECOIL_ONLY (strikes stay as they are).
# VIBQA_DUEL_MEND_CLOSING=0 turns it off.
MEND_CLOSING = os.environ.get("VIBQA_DUEL_MEND_CLOSING", "1") != "0"
MEND_CLOSING_SLACK = 100.0  # c35's losing heals were at 196-235; p55's case (300 off) still heals
MEND_CLOSING_FLOOR = 0.25
# Heal while it is safe (sig_c17 seq 6000-6020: in the ambush at 113 of 176, magicka 73-78, the lone Scamp
# 577-758 away out of sight; no heal, since we were above MEND_BELOW and magicka was not near full. It then
# killed us). Across c06, c13-c18 a heal with every foe beyond 500 netted +3.7 to +8.9 (n 32); at 150-500
# with a foe winding up or casting, -1.3 to -6.3. So: one foe, none within MEND_SAFE_D, none able to close to
# its reach within the cast, magicka for MEND_SAFE_CASTS heals, and MEND_SAFE_MISSING health to gain.
MEND_SAFE = os.environ.get("VIBQA_DUEL_MEND_SAFE", "1") != "0"
MEND_SAFE_D = 500.0
MEND_SAFE_MISSING = 10.0
MEND_SAFE_CASTS = 3
MEND_CAST_FRAMES = 90  # a heal holds us about 1.5 s
# A foe that heals itself gains by every heal of ours. Veyra stood at 220 to 280 of 488 through 2,000 steps
# with Mankar Camoran, cast 27 heals and struck 44 times, and he got back 910 health (AI-899). Once such a foe
# has got back HEALER of its own, we heal below HEALER_MEND of ours only.
HEALER, HEALER_MEND = 0.5, 0.35
# Stop hiding from a caster that never comes round (sig_c18 vs FF0020A9: 610 ambush and 180 hide ticks over
# three duel timeouts, it at full health 300-965 off). After HIDE_CYCLES ambushes run out with no contact,
# the duel stops hiding from that foe and closes in. Counted per foe across duels; contact resets it.
HIDE_CYCLES = int(os.environ.get("VIBQA_DUEL_HIDE_CYCLES", "2"))
HIDE_KIND = 3  # after so many waits in vain for one kind of creature she hides from none of them (AI-625)
# Under fire (sig_c34 seq 6749-6863, Corridors of Dark Salvation): Scamps 209F and 20A0 kept 560-780 off in
# sight, and `hold` kept us at the anchor for 8 of their bolts, 80 HP, before the 2v1 that killed us. A hold
# only works on foes that must come to us. HOLD_UNSEEN: no hold while a shooter sees us; we close in, as the
# spent hide cycles meant. HIDE_TRAIL: with no cover point, the hide goes back along the ground we walked,
# away from them (a corridor turn breaks their sight). VIBQA_DUEL_HOLD_UNSEEN=0 / VIBQA_DUEL_HIDE_TRAIL=0 off.
HOLD_UNSEEN = os.environ.get("VIBQA_DUEL_HOLD_UNSEEN", "1") != "0"
HIDE_TRAIL = os.environ.get("VIBQA_DUEL_HIDE_TRAIL", "1") != "0"
# Draw one away (AI-352 sig_c06 Sigillum): the summoner 20B1 alerted first and the Dremora 20B0 joined; the
# duel stood its ground 2v1 from 156 to 46 HP. When a second foe commits, back off along the way we came,
# shield toward the nearest, so the one that keeps contact follows alone and the other loses sight of us
# round the passage. Strike its openings on the way. Up to DRAW_LEGS routes (engagement.retreat_path:
# grounded trail points clear of the other foes, 1200 at most); then fight on. On with the planner, or
# VIBQA_DUEL_DRAW=1; VIBQA_DUEL_DRAW=0 turns it off.
DRAW = os.environ.get("VIBQA_DUEL_DRAW", "")
DRAW_LEGS = 3
DRAW_CELL_MAX = 8  # routes per cell across duels: the model's next attack must not back us off forever
DRAW_SECOND_D = 1200.0  # a second foe this close that sees us, or within DRAW_NEAR at all, has committed
DRAW_NEAR = 600.0
DRAW_LEAD_D = 250.0  # the nearest must be this close (in melee with us; p62: a Scamp casting from 341 is not)
DRAW_ARRIVE = 50.0
DRAW_RETRY = 90  # frames before asking for a route again after none was found
DRAW_STUCK = 40  # frames without moving that end a leg
# Keep a draw route fresh (sig_c51 seq 297-351): a two-point route planned at 297 stayed queued through ~50
# ticks of swing_follow/mend, walked only at 320-328 while the lead stayed ~300 off and the second closed
# 1193 -> 454, then both were on us at 351. With VIBQA_DUEL_DRAW_FRESH=1 a route is dropped once it has gone
# unwalked for DRAW_STALE frames, or when a second foe stands nearer its next point than we do (backing off
# would take us toward it); the latter also blocks a new route for DRAW_RETRY, and a fresh route whose first
# point is nearer a second is refused the same way.
DRAW_FRESH = os.environ.get("VIBQA_DUEL_DRAW_FRESH", "0") == "1"
DRAW_STALE = 120
# Lure (sig_c13 t3364-3372, c14 Rending Halls): Dremora 2092 alert out of sight 886 off, 2093 idle at 1535;
# the model attacked, the chase ran up to them and 2093 joined: both runs died there. At the start of a duel
# the planner may hand us a way back (engagement.lure_path) where the alerted one follows alone. Walk it
# first: run while the nearest is beyond LURE_RUN_D, then back off facing it with the shield up, and fight
# once one is within LURE_END_D or the route ends. On with the planner; VIBQA_DUEL_LURE=0 turns it off.
LURE_ON = os.environ.get("VIBQA_DUEL_LURE", "1") != "0"
LURE_END_D = 220.0
LURE_RUN_D = 500.0
LURE_FRAMES = 30 * P.SHIM_FPS
# Kite to cleared ground (AI-352; the user, after c22-c24: "i still don't see it pulling enemies away to
# already cleared areas"). Fighting one foe within reach of its kin wakes them (c15/c16/c19-c24 all died in
# the Blood Feast to two or three at once). Ground we walked to get here is cleared ground. While the foe we
# fight is out of its reach and others (alert, or unaware of a kind we have met) are within KITE_OTHERS_R,
# lead it back along our own trail to the first point KITE_CLEAR from every other one, never past a point
# nearer one of them than where we stand. It must keep following: run while it sees us, wait up to
# KITE_WAIT where it lost us, and when the trail runs out at the door we came in by, take it through once it
# is within KITE_CROSS_D (escape(): the planner's safe_to_cross still has the last word). Replaces the door
# pull's dash (bait6b: out the door 17 frames after the alert, the Scamp 1600 behind never followed).
# Live (sig_bait7a-c): a Scamp led back toward the door stops about 1000 short and hovers by its kin, but
# through the door it follows from 1675 (bait5b). So a door within KITE_WALK is the end even past clear
# ground, no wait on the way, and an alert pursuer within KITE_CROSS_FAR is taken through at once.
# VIBQA_DUEL_KITE=0 turns it off.
# Off since 2026-12-23. The user, on shara_kv_a1: "are they hostile? are they targeting us?" Seven duels led
# one Clannfear back to the entry door for idle ones about, without a swing. Then all 1,470 recorded fights
# were compared, same enemy, company and health: standing and fighting killed more in 7 of 9 groups and cost
# less in 8 of 9. 26 of 331 retreats were the last fight before a death, 27 of 813 plain fights.
# A losing fight is still left (see PROJECT). VIBQA_DUEL_RETREAT_FIRST=1 brings back this, the door pull and
# the wait at a ramp for idle guards (61 fights: 74 percent killed, 78 without).
RETREAT_FIRST = os.environ.get("VIBQA_DUEL_RETREAT_FIRST") == "1"
KITE = RETREAT_FIRST and os.environ.get("VIBQA_DUEL_KITE", "1") != "0"
KITE_OTHERS_R = 2500.0
BESIDE_US = 300.0  # and this near it cannot be left for a decision
ON_US_D = 600.0  # a foe this near counts among those of the fight
KITE_CLEAR = 1500.0
KITE_WALK = 5000.0  # trail walked back at most (c29: the door was 2800 back, up two ramps)
KITE_MIN = 250.0  # a route shorter than this separates nothing
KITE_RUN_D = 500.0  # beyond this the pursuer is far enough to turn our back and run
KITE_WAIT = 3 * P.SHIM_FPS  # where it lost sight of us, how long to wait for it to come round
KITE_CROSS_D = 500.0  # take it through the door only this close behind us
KITE_DOOR_WAIT = 8 * P.SHIM_FPS
KITE_FRAMES = 60 * P.SHIM_FPS
KITE_REPLAN = 3 * P.SHIM_FPS
# Unaware actors by these names are foes (as engagement.census): idle NPCs include companions and prisoners.
DAEDRA_NAMES = ("scamp", "clannfear", "dremora", "sigil keeper", "daedroth", "atronach", "spider daedra")
KITE_LEASH_D = 700.0  # farther behind than this and out of sight, it may have lost us
KITE_CROSS_FAR = 2500.0  # an alert pursuer this near is taken through the door at once
KITE_FOLLOW_WAIT = 15 * P.SHIM_FPS  # beyond the door: from 1675 it took 5.75 s (sig_bait5b)
# In contact too (sig_c29 seq 4401-5422): the kite only ran while the pursuer was out of its reach, so once
# Caitiff 20C2 was on us we stood and fought it and 20C3 for 1000 ticks, 176 -> 0, with the cleared way to the
# door behind us. Now we back along the kite route facing it, shield up; a punish still takes its recoil.
# VIBQA_DUEL_KITE_CONTACT=0 turns it off.
KITE_CONTACT = os.environ.get("VIBQA_DUEL_KITE_CONTACT", "1") != "0"
# AI-363 sig_c54 seq 3517-4277: Scamp 209B on us for 288 of 442 kite ticks while Scamp 209C kept pace 550-980
# behind the whole way: nobody was shed, 89 of the duel's 246.6 lost went in the kite and it dealt nothing
# (57.9 dealt in 66 s; dead). In contact, backing off cost 36.9 per 100 ticks across sig_c*, fighting 20.1.
# KITE_FUTILE: after KITE_FUTILE_FRAMES in contact, if the nearest other has not dropped KITE_SHED_GAIN
# further back than when contact began, stop the kite and fight the one on us. VIBQA_DUEL_KITE_FUTILE=1 on.
KITE_FUTILE = os.environ.get("VIBQA_DUEL_KITE_FUTILE") == "1"
# KITE_STUCK: a kite leg that has not moved for DRAW_STUCK frames ends. Bound for the entry, it counts
# as arrived (the door branch walks the rest and crosses or holds); otherwise we fight where we stand.
# AI-363 sig_c71 seq 7308-7404: 174 short of the ring's tower door the last point lay off the pathgrid,
# so the ledge probe refused forward every tick. We stood still with one point left for 96 ticks, and
# the kite (move and shield only) went on in contact with Caitiff 2095, alone, for 100 more: 0 dealt.
# Then 2094 joined. VIBQA_DUEL_KITE_STUCK=1 turns it on.
KITE_STUCK = os.environ.get("VIBQA_DUEL_KITE_STUCK") == "1"
# CROSS_PELTED: a door hold vetoed for a second foe that ends HOLD_PELTED (casting at us from range, nobody
# in reach) crosses that door once anyway, if it leads to another cell, and fights whoever follows alone. Off
# a same-cell portal: no foe has been seen following down one. AI-363 sig_c76 t50-t53: Caitiffs 2092 and
# 2094 cast at us at 0001D0E3 from 535-880 and would not come; the veto held us three times; the model
# walked in on the third and died in the 2v1, 152 -> 0. VIBQA_DUEL_CROSS_PELTED=1 turns it on.
CROSS_PELTED = os.environ.get("VIBQA_DUEL_CROSS_PELTED") == "1"
# KITE_CARRY: AI-363 sig_c75 seq 8599-8949, Sigillum (1D4D5). We kited summon 20C6 back toward the entry
# door; it expired 6 route points short (duel `killed`, nothing dealt). The next duel, on its Caitiff 20C3,
# began with no route and held where we stood. 20C3 came alone, but it summoned Scamp 20CB, and 20C2 (84 HP)
# came from 2052: three on us from seq 8814, 176 -> 35. When a kite toward the entry ends in a kill, the rest
# of the route is kept, and the next duel in this cell within KITE_CARRY_FRAMES walks it to the door first.
# VIBQA_DUEL_KITE_CARRY=1 on.
KITE_CARRY = os.environ.get("VIBQA_DUEL_KITE_CARRY") == "1"
KITE_CARRY_FRAMES = 10 * P.SHIM_FPS
# KITE_OWN_SUMMON: plan no kite from a summoning Caitiff within KITE_OWN_D, in sight on our floor, when the
# only others are timed weak summons. Its Scamp is its own: it follows or is cast again (AI-363 Part R).
# sig_c81 seq 10557-10902 (Sigillum): Caitiff 20D2 at 246, its partner dead; Scamp 20F4 started a 21-point
# kite to the entry: no swing, 30 lost, and 20D2 ended 876 above us with a new Scamp. Over sig_c58-c82 15
# such kites cost 234 health for no damage, 222 of it in the 5 begun within 400; the longer ones cost 12 and
# are in the wins c74, c77 and c78, so they stay (Codex). VIBQA_DUEL_KITE_OWN_SUMMON=1 on.
KITE_OWN_SUMMON = os.environ.get("VIBQA_DUEL_KITE_OWN_SUMMON") == "1"
KITE_OWN_D = 400.0
KITE_FUTILE_FRAMES = 4 * P.SHIM_FPS
KITE_SHED_GAIN = 300.0
# AI-363 sig_c61 seq 3506-3640: Caitiff 2090 at 17/84 stepped back to 204-218 after each recoil, just past the
# weak window (reach.ours + 60 = 211), so Scamp 208E (80/80, 181 off) took the target three times; 2090 died
# 130 ticks later and we went 78 -> 28, then died. Across sig_* 36 such swaps (weak foe alive, under 300 off)
# cost a median 33 health before the duel ended, c59's opening 134. FINISH_WEAK: the one already engaged stays
# the target while it is at or under 30% health and within FINISH_WEAK_R. VIBQA_DUEL_FINISH_WEAK=1 on.
FINISH_WEAK = os.environ.get("VIBQA_DUEL_FINISH_WEAK") == "1"
FINISH_WEAK_R = 300.0
# Chased (sig_c31 seq 4279-4580, Rending Halls): the kite led Scamp 209F 2800 back to door 0001D118, but
# Dremora 20A2 chased too (from [1080,1281] to [-53,413]). The planner's veto (an alert other near the door)
# held us at the door mouth, 2v1 there, 176 -> 0. The veto keeps a crossing from waking another; one already
# after us comes either way. So a kite crossing goes ahead when every other alert foe within KITE_CROSS_FAR
# has come KITE_CHASED_MOVE toward us since we first saw it alert. VIBQA_DUEL_KITE_CHASED=0 turns it off.
KITE_CHASED = os.environ.get("VIBQA_DUEL_KITE_CHASED", "1") != "0"
KITE_CHASED_MOVE = 300.0
# Same-cell entry (AI-360 sig_c47 seq 9142-9300): we came up onto the Blood Feast ring by the Runed Portal
# 000C529F (a door within the cell, +1268). Scamp 209B came for us at once with Caitiff 209C idle 1386 off.
# The trail back ended at the teleport's jump, so the kite led 209B round the open ring; 209C woke, joined,
# and pinned us at the edge, 176 -> 0. A door hop that set us down on this trail is the entry too: the kite
# ends there and takes the pursuer through (navguide.note_door_hop). VIBQA_DUEL_SAME_CELL_ENTRY=1 turns it on.
SAME_CELL_ENTRY = os.environ.get("VIBQA_DUEL_SAME_CELL_ENTRY", "0") == "1"
DOOR_HOP_R = 200.0  # a trail point this near a hop's landing is where the hop set us down
# AI-361 sig_c49 seq 8999-9047: Caitiff 2089 backed off and summoned Clannfear 20D2 (180 HP) beside it.
# The Clannfear stood idle 1,212 off while close_in walked us toward the Caitiff. It woke at 330 and killed
# us 31.7 s after it appeared, 13 s before it would have vanished (see navguide.SUMMON_S). While a strong
# summon that has not engaged us still has time left, do not walk toward the fight: guard until it expires.
# On: VIBQA_DUEL_SUMMON_WAIT=1.
SUMMON_WAIT = os.environ.get("VIBQA_DUEL_SUMMON_WAIT", "0") == "1"
SUMMON_WAIT_MOST = 45.0  # seconds: one that stays longer is fought
SUMMON_WAIT_HP = 100.0  # a summon with this much health is waited out; a 16 HP summoned Scamp is fought
SUMMON_ENGAGED_D = 500.0  # nearer than this it is on us: fight it
# AI-363 sig_c64 t117-118: summoned Clannfear 20C0 (166.8, blows of 20-29 against our ~11) on us, its
# Caitiff 950 off (CASTER_FIRST reaches 400): 153 -> 0, dead 27.4 s into its 45; the third such death (c31,
# c49: AI-361). Across sig_* six summons 285-1478 off when we crossed a load door, two of them chasing us,
# never came through in the 3.5-10.8 s we stayed; Scamps and Caitiffs do follow (c61, c63). SUMMON_SHED: a
# strong summon (SUMMON_WAIT_HP) with SUMMON_SHED_S or more left, within its reach + SUMMON_SHED_R, and the
# door we came in by (else the nearest exit) within SUMMON_SHED_DOOR: through it once per duel. Whoever
# follows (its caster) is fought there alone; with none, the model gets the seconds left.
# VIBQA_DUEL_SUMMON_SHED=1 turns it on.
SUMMON_SHED = os.environ.get("VIBQA_DUEL_SUMMON_SHED") == "1"
SUMMON_SHED_S = 8.0
SUMMON_SHED_R = 300.0
SUMMON_SHED_DOOR = 1200.0
# AI-361 sig_c31 seq 4358-4582: Caitiff 209F (74 HP) and its Clannfear 20A2 (180 HP) both on us. Most
# blows went to the Clannfear (180 -> 146) while the Caitiff, 100-210 off, ended at 59.5; we died. A summon
# dies with its caster, so with a summon on us strike the caster first. On: VIBQA_DUEL_CASTER_FIRST=1.
CASTER_FIRST = os.environ.get("VIBQA_DUEL_CASTER_FIRST", "0") == "1"
CASTER_FIRST_D = 400.0
# The user, of Mazgra: "it just gets resummoned. Going after the one casting it is more beneficial" (AI-639).
# So also one farther off, while it is in sight on her floor. She gives up one she cannot get at.
CASTER_FAR = 1500.0
CASTER_FLOOR = 100.0  # units up or down that count as her floor
FRIEND_MOST = 90  # frames of stepping round a friend before a narrower gap will do
FRIEND_STILL = 12  # frames without getting anywhere: the other way round
CASTER_RUN = 10 * P.SHIM_FPS  # frames after one without getting at it
HELP_HEALTH = 0.5  # share of her health from which she turns to those who attack a friend, see _at_friend
HELP_D = 900.0  # and how far away they may be
NEARLY_DEAD = 0.3  # share of its health: the one before her goes down first
TRAIL_HOP_XY = 150.0  # a rise with level ground this near on both sides is a hop, not a ledge (_trail_back)
TRAIL_LOOP_R = 100.0  # this near (xy, same level) an earlier trail point is the same place (_trail_back)
# Frontier (sig_c30 seq 4910-4964, Rending Halls): with 209B hovering at 800-1000 and casting, `chase` ran
# after it 650 past the ground we had walked and up onto its level, into 20BE, 209C and Dremora 20C3; we
# died there. While other foes are known near, a foe beyond its reach and off the ground walked before the
# duel is not followed: we hold at the edge of that ground (back to it if we have left it), shield up, and
# let it come. VIBQA_DUEL_FRONTIER=0 turns it off.
FRONTIER = os.environ.get("VIBQA_DUEL_FRONTIER", "1") != "0"
FRONTIER_R = 350.0  # this near (xy, and within FRONTIER_DZ in height) a walked point is walked ground
FRONTIER_DZ = 150.0
FRONTIER_SLACK = 150.0  # a foe this much further off it is still in reach of the edge
# Leash (sig_p57 t1504-2032): the duel chased Runt 2057, idle and out of sight, from 2400 to 7000 away by the
# pathgrid. On the way it met Runt 2058 and the Scout, the walk into new foes the planner's travel stops at.
# Beyond CHASE_LEASH, unseen and not attacking, with no other foe near: hand back to the model, also when it
# attacked before: the quest comes first (AI-377). On with the
# planner, or VIBQA_DUEL_LEASH=1; 0 turns it off.
CHASE_LEASH_ON = os.environ.get("VIBQA_DUEL_LEASH", "")
CHASE_LEASH = float(os.environ.get("VIBQA_DUEL_LEASH_D", "2000"))
CHASE_LEASH_CLEAR = 1500.0
GATE_LOOK = 60  # frames between two looks for a shut gate on the way to one she cannot see (AI-601)
# Tether (AI-352 p52/c02/c07: the rockfall in 0x00021083 knocked us off the ramp mid-fight). Near a known
# rockfall the planner gives a staging point above the trigger on the side we came from
# (engagement.ramp_anchor). Fight from there: walk back to it, let the foe come, and no lunge, sidestep or
# strafe that carries us toward the lip. A ranged foe in sight is still chased; the tether lapses after
# TETHER_FRAMES with nothing in reach.
TETHER_R = 150.0
TETHER_FRAMES = 900
# Door hold (AI-352 c19, c20: after a pull aborted at the Blood Feast entry, with two Scamps 900-1200 off on
# our floor, the duel walked about 1100 into the open hall and they caught us there together). While at
# least two foes on our floor are beyond DOOR_HOLD_D and none is in reach, wait at the door where the pull
# stopped (the staging point of TETHER_R, even under fire): they come down the passage to us, and the door is
# behind us. On with the planner; VIBQA_DUEL_DOOR_HOLD=0 turns it off. A marked spot holds for at most
# DOOR_HOLD_FRAMES in all (Scamps that only cast from range, or stay put, would keep us there for good), and
# it is dropped once we leave its cell or a foe reaches us.
DOOR_HOLD = os.environ.get("VIBQA_DUEL_DOOR_HOLD", "1") != "0"
DOOR_HOLD_D = 500.0
DOOR_HOLD_DZ = 150.0  # within this height of us a foe is on our floor
DOOR_HOLD_FRAMES = 600
# sig_bait5a: one Scamp alerted, the other idle on our floor (not yet in the duel's views); the hold did not
# start, and the hide went 450 back into the hall. One far foe on our floor and another hostile still alive
# on it also holds. A caster that sees us at the door is hidden from behind cover no farther than
# DOOR_COVER_R from the door and no nearer any foe than we stand.
DOOR_COVER_R = 350.0
DOOR_IDLE_R = 2500.0  # an idle hostile on our floor within this counts
# AI-363 sig_c63 seq 5890-5989: a vetoed kite held door 00085FA0 while Scamp 20A3 cast from 800-1000 (119
# above), 176 -> 137 with no swing and 0 dealt; the full 600 frames ran. No cover was found in any of 17 door
# holds across sig_* (the pathgrid detour test finds none near most doors). HOLD_PELTED: once a hold has cost
# HOLD_PELT_LOSS with nobody in reach and no cover route, it ends (a vetoed one hands the model the door).
# VIBQA_DUEL_HOLD_PELTED=1 turns it on.
HOLD_PELTED = os.environ.get("VIBQA_DUEL_HOLD_PELTED") == "1"
HOLD_PELT_LOSS = 15.0
# AI-363 sig_c53 seq 4190-4489: Caitiff 20A6 kited 1480 back to door 0001D118 at full health. The planner
# vetoed the crossing (second_alert: three more Caitiffs alert 1300-1600 off) and marked the door hold, but
# only a new duel reads that mark. One of them saw us from 1150 (`hunted`), the plain tether lapsed, hide
# found no route, and close_in walked 1000 back down the corridor into all four: 176 -> 0, 120 of it with
# no foe in blade reach (spells). sig_bait7b died the same way. VETO_HOLD: take the hold in this duel at
# once; if it runs out with nobody in reach, end `held_door` and leave the door or the wait to the model.
# VIBQA_DUEL_VETO_HOLD=1 on.
VETO_HOLD = os.environ.get("VIBQA_DUEL_VETO_HOLD") == "1"
# Codex, sig_c57 seq 5786-5804 (m78, door 85FA0): the veto marked the hold, but the tether only binds while
# a foe stands on our floor (|dz| < DOOR_HOLD_DZ). Both Scamps were 165-355 above or below, so close_in walked
# seven steps toward them first. The hold then lasted three ticks while 20B6 crossed 150 and back, and
# toggled the tether off again. VETO_STICKY keeps a vetoed hold bound to the door until its own ends: someone
# in reach, a cell change, the frame budget or HOLD_PELTED. VIBQA_DUEL_VETO_STICKY=1 on.
VETO_STICKY = os.environ.get("VIBQA_DUEL_VETO_STICKY") == "1"
# Cast the strongest learned touch damage spell into a foe's recoil while magicka allows (one heal kept).
ZAP = os.environ.get("VIBQA_DUEL_ZAP", "1") == "1"
ZAP_EDGE = 1.0  # cast while its exchange is at least the sword's
ZAP_SURPLUS = os.environ.get("VIBQA_DUEL_ZAP_SURPLUS", "1") != "0"  # ... or instead of a tap, two heals kept
MEND_GAP = 50  # frames between presses: the cast animation, then whether magicka was spent
# Silence (SLNC, a Dremora Caitiff's 30 s spell) stops every cast: while it lasts no heal, zap, bolt or
# power is counted on or pressed, and the sword fights on. sig_c31 t4455-4644: Silenced by Caitiff 209F,
# 21 duel_zap and 1 duel_mend went nowhere while it and its Clannfear 20A2 killed us.
SILENCE = os.environ.get("VIBQA_DUEL_SILENCE", "1") != "0"
# Last hit (AI-352 sig_c18 seq 9599-9750: Dremora 207A sat at 1.4 health for about 150 steps, often 42-72 off,
# while we guarded, hid from it and healed; then it fled through load door 0001D4F0 alive, and every attacker
# must die). A foe one blow from death is struck at once in reach whatever it is doing (unless its shield
# is up in front of us), never hidden from, and run down; in sight beyond reach it is finished with a
# target damage spell (Flare) when there is the magicka. VIBQA_DUEL_LAST_HIT=0 turns it off.
LAST_HIT = os.environ.get("VIBQA_DUEL_LAST_HIT", "1") != "0"
DEAD_TAPS = 6  # taps in a row that start no blow: her arm hangs in one that a hit cut off (AI-660)
REARM_AWAY, REARM_FRAMES = 35, 75  # frames to put the weapon away, and with drawing it again
REARMS = 2  # times a fight she puts the weapon away for that and draws it again
LAST_HP = 3.0  # health at or below which one tap kills ...
LAST_SHARE = 0.5  # ... or this share of our average strike against its kind
# AI-363 sig_c65 seq 3443-3697: Caitiff 2093 sat at 6.8/84 for 250 ticks. Each of our five landed blows in
# that duel took 9.6-10.8, but per_strike (misses and weak bashes in, 6.6) made the last-hit line 3.3, so no
# tap was thrown; Scamp 2092 arrived and we died, 2093 at 2.7. LAST_LANDED: also last_one once its health is
# at most LANDED_SHARE of the smallest of our last LANDED_N landed blows on its kind in this duel (two or
# more seen). VIBQA_DUEL_LAST_LANDED=1 turns it on.
LAST_LANDED = os.environ.get("VIBQA_DUEL_LAST_LANDED") == "1"
# Same duel, seq 3520-3627: with 2093 hovering 139-145 and the engage line at reach.ours - ENGAGE_SLACK =
# 142, each tick flipped guard -> close_in -> guard; close_in zeroes idle_frames, so neither the power (8
# idle frames, about two guard ticks) nor the bash (40) ever came. 2619 such in-reach flips across sig_*, 29
# sessions with a streak of 10+, the c-run opening (seq ~1045) among them. GUARD_HYST: once guarding a foe,
# close in again only when it is GUARD_HYST_D further off than the engage line. VIBQA_DUEL_GUARD_HYST=1
# turns it on.
GUARD_HYST = os.environ.get("VIBQA_DUEL_GUARD_HYST") == "1"
GUARD_HYST_D = 20.0
LANDED_SHARE = 0.8
LANDED_N = 4
# AI-363 sig_c68 seq 7374-7418: Caitiff 208E at 2.5 HP within reach for 23 ticks while we were at 12.1
# (dire, under MEND_DIRE). Dire barred the last hit, and the heal was barred too (a melee threat each
# tick). The one heal came at 3.4; we died with 208E alive. sig_c65 seq 3600-3697: the same 26 ticks,
# 2093 at 2.7, dead at 1.1. LAST_DIRE: when dire, still take the last hit or bolt in a tick with no heal
# ready. VIBQA_DUEL_LAST_DIRE=1 turns it on.
LAST_DIRE = os.environ.get("VIBQA_DUEL_LAST_DIRE") == "1"
BOLT_SHARE = 0.6  # a bolt finishes a foe at or below this share of its magnitude (resistances)
BOLT_D = 2000.0
BOLT_CODES = {"FIDG", "FRDG", "SHDG", "DGHE"}
# Leave at low health only when finishing the fight projects to cost more than we have. Every death of
# sig_p12/p14/p15/p16 followed an hp_low exit with the foe at 11-39 health: walking away from a foe that
# chases as fast as we run heals nothing, and the next attack started below the floor and left at once.
PROJECT = os.environ.get("VIBQA_DUEL_PROJECT", "1") == "1"
PROJECT_MARGIN = float(os.environ.get("VIBQA_DUEL_PROJECT_MARGIN", "0"))
# Blows in a row from the first one on that took nothing. Of 2,652 recorded fights nine began with ten such,
# and one of them still got through later. Two wisps at Azura's shrine took 172 blows from Veyra: the game had
# never brought them to life (no `act`). Of all who stood near anybody in 16 sessions that was so with these
# two only (AI-889).
DRY, DRY_LIFELESS = 10, 3
DRY_HINT = ("{} blows took nothing off it. Try another weapon or a spell, or fight it from somewhere else, "
            "or leave it.")
LIFELESS_HINT = ("Nothing can hurt it: it only stands there, the game has not brought it to life. Leave it "
                 "and take another one. If it has to be this one, go far away or through a door first, and "
                 "come back.")
HOPELESS_FRAMES, HOPELESS_SWINGS = 25 * P.SHIM_FPS, 6  # so long and so often before that is said (AI-753)
PROJECT_HEAL_SHARE = 0.5  # of the heals magicka still buys, the share a fight leaves windows for
HEAL_PER = 7.0  # Heal Minor Wounds: +5 to +10 a cast
# Drink carried restore potions mid-fight: the inventory pauses the game (the steel knight carries Restore
# Magicka x3, about 39 over 13 s each, and Restore Fatigue x4).
DRINK = os.environ.get("VIBQA_DUEL_DRINK", "1") == "1"
POISON = True  # what is in the pack goes on the blade, see poisons.py
POISON_GAP = 30  # frames between two tries
POISON_NEAR = 1200.0  # units: it is coming, and nothing is wasted on one that never does
DRINK_GAP = 900  # frames: one potion's effect runs about 13 s
DRINK_FATIGUE = 0.35  # of her full fatigue
# DRINK_HEALTH (AI-364): healing potions as a last resort. They are brewed from scarce plants, so magic does
# the ordinary healing (the user: "when you're nearly dead or predicted to die"). Drink only
#   nearly dead: below DRINK_NEAR_DEATH of our health, or
#   predicted to die: finish_margin, which already counts the heals magicka still buys, is below zero and we
#   are under DRINK_AT_RISK. A forecast alone, at good health, is too early to be sure of.
# and only as many as that takes, up to DRINK_MAX at once (iMagicMaxPotions*: four). Home-brewed ones restore
# over seconds, so what is still coming counts. VIBQA_DUEL_DRINK_HEALTH=1 on.
DRINK_HEALTH = os.environ.get("VIBQA_DUEL_DRINK_HEALTH") == "1"
DRINK_NEAR_DEATH = 0.2
DRINK_AT_RISK = 0.4
DRINK_CLEAR = 0.35  # nearly dead: enough once this much is in hand or on its way
DRINK_MAX = 4
DRINK_FULL = 240  # frames until she tries again, when the game allows no more at once (AI-840)
DRINK_FAILS = 3  # one miss used to stop it: onward_try died with 31 healing potions in the pack (AI-504)
SHED_TRIES = 3  # times she puts down spare weight in one fight
UNARMED_AGAIN, UNARMED_TRIES = 3 * P.SHIM_FPS, 4  # frames, times: the game can refuse to change weapons
DISARMED = ("Your weapon was struck out of your hand, and nothing else in your pack hurts this enemy. It "
            "lies on the floor near you and is whole. Pick it up, or get away.")
BROKE = ("Your weapon broke, and nothing else in your pack hurts this enemy. Bare hands do one or two health "
         "a blow. Get away: a door, higher ground, far off. Then repair it with a hammer or at a smith.")
POTION_MP = 39.0  # magicka a carried Restore Magicka potion is counted as, for the projection
# Meet a wind-up with our own power attack instead of the shield (it cannot block while it swings).
TRADE = os.environ.get("VIBQA_DUEL_TRADE", "0") == "1"
TRADE_BELOW = float(os.environ.get("VIBQA_DUEL_TRADE_BELOW", "1.0"))  # only once it is below this health
RMB = 1
LMB = 0
EYE_HEIGHT = 110.0
AIM_RISE = {"CREA": 45.0, "NPC_": 90.0}


def _over_the_edge(ledges: Any, opp: Any, ppos: list[float]) -> bool:
    """Whether a step forward leaves the walkway for a foe that is not on it.

    rt_shara_20 healed herself on the way to a Dremora below and walked on during the spell, over the edge and
    into a hollow by the lava that she never got out of (AI-619)."""
    down = float(ppos[2]) - float(opp.e["pos"][2])
    return "forward" in ledges and (down > LEDGE_DZ or (down > -30.0 and opp.d > EDGE_NEAR))


EDGE_NEAR = 250.0  # a foe nearer than this, and level with her, stands on something


class _Keys:
    """Turn-file lines for keys and buttons held from `start` to `end` (default: the whole tick)."""

    def __init__(self, lines: list[str], tick: int, unsafe: frozenset[str] = frozenset()):
        self.lines, self.tick, self.unsafe = lines, tick, unsafe

    def __call__(self, key: str, start: int = 0, end: int | None = None) -> None:
        if key in self.unsafe:
            return  # a drop that way: no step off the ledge
        dik = P.KEY_DIK[key]
        stop = (end if end is not None else self.tick) - 1
        self.lines.extend([f"{start} key_down 0x{dik:02X}", f"{stop} key_up 0x{dik:02X}"])

    def button(self, btn: int, start: int = 0, end: int | None = None) -> None:
        stop = (end if end is not None else self.tick) - 1
        self.lines.extend([f"{start} mouse_button {btn} down", f"{stop} mouse_button {btn} up"])


LEDGE_PROBE = 120.0  # how far ahead a step is checked for ground at our level
LEDGE_NEAR = 200.0  # a point this close to a pathgrid node or edge at our level is on the walkway
LEDGE_DZ = 90.0
LEDGE_PERCH = os.environ.get("VIBQA_DUEL_LEDGE_PERCH", "1") != "0"
PERCH_DROP = 150.0  # off the walkway, a mapped floor this far below us within PERCH_REACH: a drop is near
PERCH_REACH = 400.0


def _ground_at(grid: Any, x: float, y: float, z: float) -> bool | None:
    """Whether the pathgrid has walkable ground near (x, y) at about height z: a node or an edge within
    120 units. None when no part of the grid is near (unmapped ground: no opinion)."""
    try:
        cands = grid.near(x, y, 450.0)
    except Exception:
        return None
    if not cands:
        return None
    pts, adj = grid.pts, getattr(grid, "adj", None) or []
    for d, i in cands:
        a = pts[i]
        if d <= LEDGE_NEAR and abs(float(a[2]) - z) < LEDGE_DZ:
            return True
        for j in (adj[i] if i < len(adj) else ()):
            b = pts[j]
            ax, ay, bx, by = float(a[0]), float(a[1]), float(b[0]), float(b[1])
            vx, vy = bx - ax, by - ay
            n2 = vx * vx + vy * vy
            t = 0.0 if n2 <= 0 else max(0.0, min(1.0, ((x - ax) * vx + (y - ay) * vy) / n2))
            cx, cy = ax + t * vx, ay + t * vy
            cz = float(a[2]) + t * (float(b[2]) - float(a[2]))
            if math.hypot(x - cx, y - cy) <= LEDGE_NEAR and abs(cz - z) < LEDGE_DZ:
                return True
    return False


def _ledges(grid: Any, ppos: list[float], yaw: float) -> frozenset[str]:
    """Movement keys that would step off mapped ground at our level (sig_p3 t30: a fight with a Runt
    ended 485 units below the walkway, and travel never found the way back up). Only on mapped ground:
    off the grid nothing is known, and nothing is refused."""
    if grid is None or not hasattr(grid, "near"):
        return frozenset()
    x, y, z = float(ppos[0]), float(ppos[1]), float(ppos[2])
    here = _ground_at(grid, x, y, z)
    if not here and not (here is False and LEDGE_PERCH):
        return frozenset()
    r = math.radians(yaw)
    hx, hy = math.sin(r), math.cos(r)
    dirs = {"forward": (hx, hy), "back": (-hx, -hy), "right": (hy, -hx), "left": (-hy, hx)}
    ground = {
        key: _ground_at(grid, x + ux * LEDGE_PROBE, y + uy * LEDGE_PROBE, z) for key, (ux, uy) in dirs.items()
    }
    if here:
        return frozenset(key for key, g in ground.items() if g is False)
    # Off the walkway but beside it (sig_p43 t1207-t1223: dodges had carried us 550 units down a slope
    # to z 463, mapped ground 120 ahead only; one recovery backstep slid 383 units down). Only a step
    # toward mapped ground is known to be safe. With none in reach, nothing is known or refused.
    # Only with a mapped floor well below: an unmapped yard beside a path is no drop. Forward stays with
    # the chase's own cliff guard.
    if not any(g is True for g in ground.values()) or not any(
        z - float(grid.pts[i][2]) >= PERCH_DROP for _, i in grid.near(x, y, PERCH_REACH)
    ):
        return frozenset()
    return frozenset(key for key, g in ground.items() if g is False and key != "forward")


# EDGE_GUARD: no back or side step that takes us farther off the mapped path, to more than EDGE_OFF from it,
# with a mapped floor EDGE_DROP or more below. _ledges allows LEDGE_NEAR (200). AI-363 sig_c80 seq 6959-7118,
# Reapers Sprawl (33B5E): `recover` backed 110 units away from the Sigil Keeper, from 67 to 97 off the path,
# onto a slope, with ledges [] throughout; we slid into the shaft and fell from z 1861 to -975, 148 -> 0.
# Forward is not covered: a blow and a chase need it. Only in EDGE_CELLS: replayed over sig_c58-c82, 88 of the
# 91 refusals with two foes within 300 were in the Blood Feast, 69 of the 91 left no move at all (c69 seq
# 8846-52: seven kite steps with both 119-195 away). Each key is judged alone, so a diagonal can be missed or
# refused wrongly. VIBQA_DUEL_EDGE_GUARD=1 on.
EDGE_GUARD = os.environ.get("VIBQA_DUEL_EDGE_GUARD") == "1"
EDGE_OFF = 90.0
EDGE_STEP = 60.0
EDGE_DROP = 300.0
EDGE_CELLS = (0x33B5E,)  # Reapers Sprawl


def _off_path(grid: Any, x: float, y: float, z: float) -> float:
    """Distance from (x, y) to the nearest pathgrid node or edge at about height z; inf when none is near."""
    best = math.inf
    adj = getattr(grid, "adj", None) or []
    for _, i in grid.near(x, y, 450.0):
        a = grid.pts[i]
        ax, ay, az = float(a[0]), float(a[1]), float(a[2])
        if abs(az - z) < LEDGE_DZ:
            best = min(best, math.hypot(x - ax, y - ay))
        for j in (adj[i] if i < len(adj) else ()):
            b = grid.pts[j]
            vx, vy = float(b[0]) - ax, float(b[1]) - ay
            n2 = vx * vx + vy * vy
            t = 0.0 if n2 <= 0 else max(0.0, min(1.0, ((x - ax) * vx + (y - ay) * vy) / n2))
            if abs(az + t * (float(b[2]) - az) - z) < LEDGE_DZ:
                best = min(best, math.hypot(x - ax - t * vx, y - ay - t * vy))
    return best


def _edge_keys(grid: Any, ppos: list[float], yaw: float) -> frozenset[str]:
    """Back and side keys whose step leaves the path above a deep drop (see EDGE_GUARD)."""
    if grid is None or not hasattr(grid, "near") or len(ppos) < 3:
        return frozenset()
    x, y, z = float(ppos[0]), float(ppos[1]), float(ppos[2])
    here = _off_path(grid, x, y, z)
    if here == math.inf:
        return frozenset()  # unmapped at our height: nothing is known, nothing is refused
    r = math.radians(yaw)
    hx, hy = math.sin(r), math.cos(r)
    out = set()
    for key, (ux, uy) in {"back": (-hx, -hy), "right": (hy, -hx), "left": (-hy, hx)}.items():
        nx, ny = x + ux * EDGE_STEP, y + uy * EDGE_STEP
        off = _off_path(grid, nx, ny, z)
        if off > EDGE_OFF and off > here + 10.0 and any(
                z - float(grid.pts[i][2]) >= EDGE_DROP for _, i in grid.near(nx, ny, PERCH_REACH)):
            out.add(key)
    return frozenset(out)


# CORNER (AI-509): a stagger pushes her back about CORNER_BACK, out of the enemy's reach. With something in
# the way she stays in reach, and each blow can stagger her again: 19 health lost per such stagger against 3
# with room, and most of the deaths in 496 staggers. With a mapped path within CORNER_PATH of the spot behind
# her none of 196 was stopped, with walked ground within CORNER_WALKED 4 of 278, with neither about half.
CORNER = os.environ.get("VIBQA_DUEL_CORNER", "0") != "0"  # no gain measured in 16 replays: off
CORNER_BACK = 100.0
CORNER_PATH, CORNER_WALKED = 60.0, 50.0
CORNER_STAND = 130.0  # this near a path she can stand
CORNER_NEAR = 300.0  # an enemy this close can use it
CORNER_TURN = tuple(range(20, 181, 20))  # degrees round the enemy: out of a corner it is the half circle
CORNER_STILL, CORNER_SHUT = 24, 180  # frames without moving: that side is shut, for this long


def _footing(spots: dict[tuple, list[float]], *points: Any) -> None:
    """Note where somebody stood, one point for each patch of ground."""
    for p in points:
        if isinstance(p, (list, tuple)) and len(p) >= 3:
            x, y, z = (float(v) for v in p[:3])
            spots.setdefault((round(x / 25.0), round(y / 25.0), round(z / 60.0)), [x, y, z])


def _known_ground(grid: Any, walked: Any, at: list[float], path: float) -> bool | None:
    """Whether `at` is free ground: near a path or where somebody walked. None where nothing is mapped."""
    x, y, z = at
    if any(abs(float(p[2]) - z) < LEDGE_DZ and math.hypot(float(p[0]) - x, float(p[1]) - y) <= CORNER_WALKED
           for p in walked):
        return True
    if grid is None or not hasattr(grid, "near"):
        return None
    off = _off_path(grid, x, y, z)
    return None if off == math.inf else off <= path


def _way_round(grid: Any, walked: Any, ppos: list[float], foe: list[float], shut: Any = ()) -> str | None:
    """The side to circle `foe` to when a stagger would push her into something (see CORNER), else None."""
    x, y, z = (float(v) for v in ppos[:3])
    fx, fy = float(foe[0]), float(foe[1])
    d = math.hypot(x - fx, y - fy)
    if d < 1.0:
        return None

    # In a corner she may already be farther off the paths than CORNER_STAND: a step no farther off is free.
    here = _off_path(grid, x, y, z) if grid is not None and hasattr(grid, "near") else math.inf
    limit = CORNER_STAND if here == math.inf else max(CORNER_STAND, here)

    def free(angle: float) -> tuple[bool, bool]:
        """Whether she can stand there, and whether there is room behind."""
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        ux, uy = ((x - fx) * c - (y - fy) * s) / d, ((x - fx) * s + (y - fy) * c) / d
        out = d + CORNER_BACK
        stand = _known_ground(grid, walked, [fx + ux * d, fy + uy * d, z], limit)
        room = _known_ground(grid, walked, [fx + ux * out, fy + uy * out, z], CORNER_PATH)
        return stand is True, room is True

    behind = [x + (x - fx) / d * CORNER_BACK, y + (y - fy) / d * CORNER_BACK, z]
    if _known_ground(grid, walked, behind, CORNER_PATH) is not False:
        return None
    best: tuple[int, str] | None = None
    for key, sign in (("right", 1), ("left", -1)):  # she faces it: her right is counterclockwise round it
        if key in shut:
            continue
        for turn in CORNER_TURN:
            stand, room = free(sign * turn)
            if not stand:
                break
            if room:
                if best is None or turn < best[0]:
                    best = (turn, key)
                break
    return best[1] if best else None


# SHAFT_GUARD: no move key, forward included, whose step would cross the open center of the upper Blood
# Feast ring (navguide.crosses_shaft). sig_c67 seq 7991-8021: a power attack and its swing_follow held
# forward at z 4299 beside the lip; the pathgrid probe saw ground (ledges [] on 2 of 3 ticks), and we fell
# to z 2463, 123.7 -> 67.2 and later 23.3 HP, with the Sigil key in hand. Only close_in and the chase
# checked the shaft. VIBQA_DUEL_SHAFT_GUARD=1 on.
SHAFT_GUARD = os.environ.get("VIBQA_DUEL_SHAFT_GUARD") == "1"
BLOCKED_FRAMES, BLOCKED_NEAR = 360, 160.0  # six seconds of standing face to face out of sight
RIGHT_DOWN = 4  # the shield button in `buttons` (SDL's mask), as the shim reports what is down
DOOR_NEAR = 200.0  # from the middle of the door: near enough to open it
DOOR_FRAMES = 30  # a shut door between us for this long, and no sight past it: open it (chores.around)
SHAFT_PROBE = 160.0  # a power attack's lunge plus a tick of running


def _shaft_keys(obs: dict[str, Any], ppos: list[float], yaw: float) -> frozenset[str]:
    """Movement keys whose SHAFT_PROBE step would cross the upper ring's open center (see SHAFT_GUARD)."""
    from vibqa.play import navguide

    if len(ppos) < 3:
        return frozenset()
    x, y, z = float(ppos[0]), float(ppos[1]), float(ppos[2])
    r = math.radians(yaw)
    hx, hy = math.sin(r), math.cos(r)
    dirs = {"forward": (hx, hy), "back": (-hx, -hy), "right": (hy, -hx), "left": (-hy, hx)}
    return frozenset(
        key for key, (ux, uy) in dirs.items()
        if navguide.crosses_shaft(obs, [x, y, z], [x + ux * SHAFT_PROBE, y + uy * SHAFT_PROBE, z]))


# RIM_GUARD: on the upper ring's walkway band (cell 1D0C8, z RIM_Z), no move key whose SHAFT_PROBE step
# would end farther out than RIM_R. The walkway's grid nodes lie at radius 655-778 (navguide.crosses_shaft).
# AI-363 sig_c70 seq 10030-10368: a power lunge carried us from radius 775 to 884, z 4322 -> 4264, onto the
# slope toward the outer wall. The duel stayed there (z down to 4227), and after the kill we slid to radius
# 781, z 4188, wedged: 40 turns, no input moved us. VIBQA_DUEL_RIM_GUARD=1 turns it on.
RIM_GUARD = os.environ.get("VIBQA_DUEL_RIM_GUARD") == "1"
RIM_R = 820.0
RIM_Z = (4150.0, 4400.0)
# The storey above, sig_c84 log turn 9385: a power attack held forward from radius 671, and we slid off the
# outside to a bare ledge 300 below. That ring is flat out to radius 840-900 (positions of 22 runs), except
# over this arc: there it is a narrow bridge, stood on out to 740, and a slope past 760.
BRIDGE_R = 740.0
BRIDGE_Z = (5120.0, 5400.0)
BRIDGE_ARC = (40.0, 110.0)  # degrees from +x


def _rim_keys(obs: dict[str, Any], ppos: list[float], yaw: float) -> frozenset[str]:
    """Movement keys whose step would leave the upper ring's walkway outward (see RIM_GUARD)."""
    if len(ppos) < 3 or P.parse_hex_id(obs.get("cell_id")) != 0x1D0C8:
        return frozenset()
    x, y, z = float(ppos[0]), float(ppos[1]), float(ppos[2])
    if RIM_Z[0] <= z <= RIM_Z[1]:
        rim = RIM_R
    elif BRIDGE_Z[0] <= z <= BRIDGE_Z[1] and BRIDGE_ARC[0] <= math.degrees(math.atan2(y, x)) <= BRIDGE_ARC[1]:
        rim = BRIDGE_R
    else:
        return frozenset()
    here = math.hypot(x, y)
    r = math.radians(yaw)
    hx, hy = math.sin(r), math.cos(r)
    dirs = {"forward": (hx, hy), "back": (-hx, -hy), "right": (hy, -hx), "left": (-hy, hx)}
    out = set()
    for key, (ux, uy) in dirs.items():
        there = math.hypot(x + ux * SHAFT_PROBE, y + uy * SHAFT_PROBE)
        if there > rim and there > here:  # outward past the rim; a step back in is always allowed
            out.add(key)
    return frozenset(out)


def arm_reach(session: Any, obs: dict[str, Any]) -> float:
    """The reach of the weapon in hand, 1.0 for a longsword or when it is not known."""
    gear = getattr(session, "apparel", None)
    for item in ((obs.get("possessions") or {}).get("items") or ()) if gear is not None else ():
        if item.get("equipped") is True and (
                held := gear.weapons.get(P.fmt_id(P.parse_hex_id(item.get("id"))) or "")):
            return min(1.3, held.reach) or 1.0  # a claymore's
    return 1.0


FOLLOW_NEAR = 45.0  # nearer than this there is no need to run after a foe that reels back


def stay_with(opp: Any, *, faced: bool, hp: Any, bites: list[float]) -> bool:
    """Whether to keep up with this foe until her blow has come down, instead of stepping out of its reach.

    Not when two more bites could kill her: then getting away comes first. Nor for one out of reach of this
    blow: fall_lab_3 had killed its foe with it, ran on at the next one 840 away, and off the platform."""
    return bool(SWING_THROUGH and faced and abs(opp.b) < HIT_CONE - 4
                and opp.d <= opp.reach.ours + CLOSES_IN
                and not (isinstance(hp, (int, float)) and hp <= 2.0 * max(bites, default=PRESSED_BITE)))


CAST_HELD = 102  # frames until her hands are free again: the middle of 463 heals
CAST_ROOM = 100.0  # past its reach: nearer than that it strikes her before they are
CAST_CLOSES = 6.0  # units a frame at a run


def while_casting(near: float, theirs: float, opp_d: float, opp_theirs: float, since: int) -> str:
    """Where to go while a spell on herself holds her hands: "back", "forward" or "" to stand.

    The game shows a cast as it shows a blow, wind-up and follow-through. So she stayed with the foe "until
    her blow has come down", ran in with nothing to strike with, and took its blow: in 192 of 221 heals with
    a blade 200 to 350 off, for 12.0 health each. The 29 where she kept off cost 4.2, and a heal gives about
    23 (AI-869). She only closes in as far as it takes to be there when her hands are free."""
    if near <= theirs + CAST_ROOM:
        return "back"
    left = max(0, CAST_HELD - since)
    return "forward" if opp_d > opp_theirs + CAST_ROOM + CAST_CLOSES * left else ""


def run_with(opp: Any, arm: float, *, faced: bool, clear: bool) -> bool:
    """Keep up with a foe thrown back from the shield, or a short weapon lands behind it.

    A Rat went from 65 to 200 away in a quarter second, before the stab came down, and a dagger reaches 150:
    four of six missed (nat_01_zu). A run covers some 85 in that time."""
    return bool(arm < 1.0 and faced and clear and opp.act in (ACT_RECOIL, ACT_STAGGER)
                and opp.d > FOLLOW_NEAR and abs(opp.b) < HIT_CONE - 4)


JAB_IDLE_FRAMES = 12  # a practice blow at a foe that waits this long. One that has just struck is hit at once


def jab(session: Any, opp: Any, arm: float, *, clear: bool, faced: bool, idle: int) -> bool:
    """Strike a foe that stands in reach, without waiting for it to reel.

    nat_01_zm stood 18 s before an Imp with a dagger, 84 to 99 away and in reach throughout, and struck twice:
    an Imp does not recoil from a shield, and power attacks are off in practice. Each blow trains."""
    return bool(
        (arm < 1.0 or getattr(session, "_practice_fight", False)) and clear and faced
        and opp.act in (ACT_FOLLOW, ACT_NONE) and abs(opp.b) < HIT_CONE - 4
        and opp.d <= opp.reach.ours - 6.0 and (opp.act == ACT_FOLLOW or idle >= JAB_IDLE_FRAMES))


def fight_heal(spells: Any, magic: Any, selected: str | None) -> tuple[str | None, str | None]:
    """(ID, name) of the self heal for a fight: the smallest on purpose, not whichever is listed first.

    Heal Major Wounds takes 64 of Shara's 80 magicka for 25 health (nat_01_zd). That is less for each point
    than Heal Minor Wounds, and then nothing is left."""
    from vibqa.play import care

    best = None
    for item in spells or ():
        sid = _spell_id(item.get("id"))
        spell = magic.describe(sid) if sid and magic else {}
        if spell.get("kind") == "spell" and spell.get("name") and care.restores_health(spell.get("effects")):
            key = max(e.get("magnitude") or 0 for e in spell["effects"]), sid != selected
            if best is None or key < best[0]:
                best = key, sid, spell["name"]
    return best[1:] if best else (None, None)


PRESSED_GAIN = 1.5  # a heal with a foe at our heels has to give this many times what the bites meanwhile take
PRESSED_BITE = 8.0  # health a blow takes, until this fight has shown it


def heal_gain(spell: dict[str, Any]) -> float:
    """The health a cast of this spell gives back."""
    return float(sum((e.get("magnitude") or 0) * max(1, e.get("duration") or 0)
                     for e in spell.get("effects") or () if e.get("effect") == "Restore Health"))


def strong_heal(session: Any, spells: Any, magic: Any) -> dict[str, Any] | None:
    """The self heal that gives most a cast, with an estimate of its cost. None when it is the only one.

    The small one gives more for its magicka, the strong one three times as much a second. nat_01_zzzc went
    from 78 to 28 of 200 with a wolf at its heels and full magicka, and drank two potions."""
    from vibqa.play import care

    found = []
    for item in spells or ():
        sid = _spell_id(item.get("id"))
        spell = magic.describe(sid) if sid and magic else {}
        if spell.get("kind") == "spell" and spell.get("name") and care.restores_health(spell.get("effects")):
            found.append((heal_gain(spell), sid, spell["name"]))
    if len({g for g, _, _ in found}) < 2:
        return None
    gain, sid, name = max(found)
    skill = ((getattr(session, "saved_stats", None) or {}).get("skills") or {}).get("Restoration")
    ease = 1.4 - 0.012 * min(100.0, float(skill)) if isinstance(skill, (int, float)) else 1.4
    return {"id": sid, "name": name, "gain": gain, "cost": gain ** 1.28 * ease}


def strong_first(hp: Any, full: float, mp: float, heal: dict[str, Any], used: bool) -> bool:
    """The strong heal above half health too, if all of it is needed: both hold us for 1.5 s (AI-666). It is
    taken up again (`used`: it was the last one) with magicka for two, or she would keep changing spells."""
    return (isinstance(hp, (int, float)) and full - hp >= heal["gain"]
            and mp >= heal["cost"] * (1 if used else 2))


def heal_pressed(gain: float, bites: list[float], near: int) -> bool:
    """Whether a cast of about 1.5 s with `near` foes in reach is worth what they take meanwhile."""
    bite = sum(bites) / len(bites) if bites else PRESSED_BITE
    return near <= 2 and gain >= PRESSED_GAIN * bite * max(1, near)


def _full_fatigue(session: Any, obs: dict[str, Any]) -> float:
    """Her full fatigue as she is now: the highest seen under the same passing effects (AI-502). A power
    like Berserk lifts it for a minute. What it reached then is no measure for the rest of the session."""
    effects = [e for e in (obs.get("possessions") or {}).get("effects") or () if isinstance(e, dict)]
    lifted = frozenset(str(e.get("spell_id") or e.get("source_id")) for e in effects
                       if e.get("code") in ("FOFA", "FOAT") and e.get("active") and e.get("remaining_s"))
    tops: dict[frozenset[str], float] | None = getattr(session, "_fatigue_tops", None)
    if tops is None:
        tops = session._fatigue_tops = {}
    tops[lifted] = max(tops.get(lifted, 0.0), float(obs.get("fatigue") or 0.0))
    return tops[lifted]


def _power_floor(session: Any, obs: dict[str, Any], sure: bool = False) -> float:
    """The fatigue a power attack needs now: POWER_FATIGUE, or FATIGUE_SHARE of her full fatigue. For a `sure`
    one, into a recoil, SURE_SHARE of it."""
    full = _full_fatigue(session, obs)
    if getattr(session, "_practice_fight", False):
        return math.inf  # it does the work of four blows and trains like one
    return max(POWER_FATIGUE, (SURE_SHARE if sure else FATIGUE_SHARE) * full)


def finish_margin(hp: float, foes_hp: float, dealt: float, lost: float, heals: float) -> float:
    """Health projected to be left after finishing foes with `foes_hp` health between them, at this
    fight's exchange so far, with a share of the `heals` (health) magicka still buys."""
    return hp + PROJECT_HEAL_SHARE * heals - foes_hp / exchange(dealt, lost)


def _never(foe_hp: float | None, net: float, frames: int) -> bool:
    """At this pace the one she fights stands for minutes to come: it gets back about what she takes off it.
    rt_shara_60 struck a Dread Zombie 59 times in 200 s, until the time was up (AI-753)."""
    return foe_hp is not None and foe_hp * frames > prospects.LONG_S * P.SHIM_FPS * max(net, 0.0)


def _potions(session: Any, obs: dict[str, Any]) -> dict[str, int]:
    """Carried potions by their single restore effect ("Restore Magicka", "Restore Fatigue", ...)."""
    out: dict[str, int] = {}
    magic = getattr(session, "magic", None)
    if magic is None:
        return out
    for item in (obs.get("possessions") or {}).get("items") or ():
        if item.get("ft") != 40 or not item.get("count"):
            continue
        try:
            effects = magic.describe(P.fmt_id(P.parse_hex_id(item.get("id")))).get("effects") or []
        except Exception:
            continue
        names = {e.get("effect") for e in effects if isinstance(e, dict)}
        if len(names) == 1 and all(
            e.get("range") == "self" and e.get("detrimental") is False for e in effects
        ):
            name = names.pop()
            out[name] = out.get(name, 0) + int(item["count"])
    return out


def _spell_id(raw: Any) -> str | None:
    return P.fmt_id(P.parse_hex_id(raw)) if raw else None


def _select_spell(session: Any, obs: dict[str, Any], sid: str | None, name: str | None,
                  counts: dict[str, int], *, power: bool = False) -> bool:
    """Whether spell `sid` is (now) the one the cast key casts; selects it through the Magic menu, which
    pauses the game, when another is selected. `counts` collects the steps and frames spent."""
    if sid is None or _dead_now(obs):
        return False
    if _spell_id((obs.get("possessions") or {}).get("selected_spell")) == sid:
        return True
    if not name or counts.get("select_fail", 0) >= 3:
        return False
    from vibqa.play import combat_magic

    ok, steps, frames = combat_magic.select(session, name, power=power)
    counts["steps"] = counts.get("steps", 0) + steps
    counts["frames"] = counts.get("frames", 0) + frames
    counts["selects"] = counts.get("selects", 0) + 1
    if not ok:
        counts["select_fail"] = counts.get("select_fail", 0) + 1
    return ok and not _dead_now(getattr(session, "cur", None) or {})


def _dead_now(obs: dict[str, Any]) -> bool:
    """We are dead: no further input of any kind (sig_c15 seq 3314-3354 and c16 kept healing and walking)."""
    hp = obs.get("hp")
    return isinstance(hp, (int, float)) and hp <= 0


def _raw(obs: dict[str, Any], ref: str) -> dict[str, Any] | None:
    want = P.parse_hex_id(ref)
    for e in obs.get("nearby") or ():
        if P.parse_hex_id(e.get("ref")) == want:
            return e
    return None


def lifeless(e: dict[str, Any]) -> bool:
    """The game runs no mind for it, though it is near. `mid` is there with every shim that tells `act`."""
    return "mid" in e and "act" not in e and e.get("dead") == 0


def refusal(session: Any, ref: str) -> dict[str, Any] | None:
    """What cannot be fought: a body, and one that nothing hurts."""
    e = _raw(session.cur or {}, ref)
    if e is None:
        return None
    if e.get("dead") == 1:  # Elara attacked three dead Dremora in a row, each "killed" once more (AI-888)
        return {"outcome": "already_dead", "steps": 0, "frames": 0, "hint": "It is dead already."}
    if lifeless(e) and P.fmt_id(P.parse_hex_id(ref)) in combat_memory(session).lifeless:
        return {"outcome": "no_hit", "steps": 0, "frames": 0, "hint": LIFELESS_HINT}
    return None


def _body_act(obs: dict[str, Any]) -> int | None:
    act = (obs.get("body") or {}).get("act")
    return act if isinstance(act, int) else None


def _hp(e: dict[str, Any] | None) -> float | None:
    v = (e or {}).get("hp")
    return float(v) if isinstance(v, (int, float)) and math.isfinite(v) else None


def _d3(a: list[float], b: list[float]) -> float:
    return math.dist(a[:3], b[:3])


def cone_err(src_pos: list[float], src_yaw_deg: float, dst_pos: list[float]) -> float:
    """How far (degrees) `dst` is from the heading of an actor at `src`."""
    return abs(P.bearing_deg(src_pos, src_yaw_deg, dst_pos))


def foe_yaw_deg(e: dict[str, Any]) -> float | None:
    y = e.get("yaw")
    return math.degrees(float(y)) % 360.0 if isinstance(y, (int, float)) else None


def hostiles(obs: dict[str, Any], radius: float) -> list[dict[str, Any]]:
    ppos = obs.get("pos") or [0, 0, 0]
    out = []
    for e in obs.get("nearby") or ():
        if e.get("hostile") == 1 and e.get("dead") == 0 and e.get("pos"):
            if P.parse_hex_id(e.get("ref")) == P.PLAYER_REF:
                continue
            if _d3(ppos, e["pos"]) <= radius:
                out.append(e)
    return out


class Reach:
    """Feet-to-feet distances at which blows landed or missed, per attacker base."""

    def __init__(self, ours: float = OUR_REACH0, theirs: float = FOE_REACH0, slack: float = 25.0,
                 floor: float = 110.0, most: float = REACH_MOST):
        self.most = most  # no hit teaches a longer reach than this
        self.ours = min(ours, most)
        self._slack = slack
        self.floor = floor  # misses never teach a shorter reach than this
        self.theirs = theirs
        self.our_hits: list[float] = []
        self.our_misses: list[float] = []
        self.their_hits: list[float] = []
        self.casts = 0  # spells this kind has cast at us (a wind-up that cost it magicka)
        self.block_ticks = 0  # ticks this kind was seen with a shield (or blade) raised
        self.ledger: dict[str, list[float]] = {}  # strike class -> [strikes, damage dealt, health lost]
        self.dodges = 0  # sidesteps from this kind's casts
        self.dodge_hits = 0  # ... that the spell hit anyway
        self.waits: list[bool] = []  # behind a corner for one of this kind: whether it came
        self.fresh: list[tuple[str, float, float]] = []  # strikes not yet written down, see kinds
        self.noted = {name: 0 for name in ("their_hits", "waits", *kinds.FIELDS)}

    @property
    def slack(self) -> float:
        """How far past our reach a staggered foe is still struck at."""
        return max(0.0, min(self._slack, self.most - self.ours))

    @property
    def dodge_worth(self) -> bool:
        """Sidestep its casts only while that works: a Scamp's bolt hit 94% of sidesteps, a Caitiff's 42%."""
        return not LEDGER or self.dodges < 3 or self.dodge_hits < 0.7 * self.dodges

    def exchange(self, cls: str, turn: float = 0.0) -> float:
        """Damage dealt per health lost for this strike class against this kind, the lab prior blended in.
        `turn`: health that goes with each strike besides."""
        pd, pl = STRIKE_PRIOR[cls]
        n, dealt, lost = self.ledger.get(cls, (0, 0.0, 0.0))
        return (PRIOR_WEIGHT * pd + dealt) / (PRIOR_WEIGHT * pl + lost + turn * (PRIOR_WEIGHT + n))

    def worth(self, cls: str, dry: int = 0) -> bool:
        """Whether a strike of this class is worth what this kind takes back for it. `dry`: frames within its
        reach since our last strike."""
        if not LEDGER or dry >= DRY_FRAMES:
            return True
        tried = self.ledger.get(cls, (0, 0.0, 0.0))[0]
        return tried < EXPLORE or self.exchange(cls) >= STRIKE_MIN

    @property
    def per_strike(self) -> float:
        """Average health one of our strikes has taken from this kind (misses included), 0 before any."""
        n = sum(int(v[0]) for v in self.ledger.values())
        return sum(float(v[1]) for v in self.ledger.values()) / n if n else 0.0

    def power_on_recoil(self) -> bool:
        """Whether a power attack into a recoil does more than a tap for all that this turn costs."""
        if not LEDGER or self.ledger.get("power_recoil", (0,))[0] < EXPLORE:
            return True
        return self.exchange("power_recoil", TURN_COST) >= self.exchange("tap_recoil", TURN_COST)

    def book(self, cls: str, dealt: float, lost: float) -> None:
        row = self.ledger.setdefault(cls, [0, 0.0, 0.0])
        row[0] += 1
        row[1] += dealt
        row[2] += lost
        self.fresh.append((cls, dealt, lost))

    @property
    def blocker(self) -> bool:
        """It raises a guard at times. That alone rules no strike out: over 3,536 recorded fights a lunge at
        such a kind dealt 8.6 for 4.7 lost, at one that never guards 10.8 for 6.2. Kept from striking for it,
        she dealt half as much from then on, 0.56 for each health lost instead of 1.19 (AI-582)."""
        return self.block_ticks >= 3

    def holds(self, most: float) -> None:
        self.most, self.ours = most, min(self.ours, most)

    def landed(self, d: float) -> None:
        self.our_hits.append(d)
        self.ours = max(self.ours, min(d, self.most))

    def missed(self, d: float) -> None:
        self.our_misses.append(d)
        # A miss with good aim beyond the best hit says the reach is shorter than assumed.
        best = max(self.our_hits, default=0.0)
        if d > best:
            self.ours = max(self.floor, min(self.ours, d - 8.0))

    @property
    def melee_max(self) -> float:
        """The farthest a melee blow of this kind has reached us (the assumed reach before one lands)."""
        return max(self.their_hits, default=FOE_REACH0)

    def struck(self, d: float) -> None:
        self.their_hits.append(d)
        self.theirs = max(self.theirs, min(d + 15.0, 320.0))

    def to_json(self) -> dict[str, Any]:
        return {
            "ours": round(self.ours),
            "theirs": round(self.theirs),
            "ledger": {k: [v[0], round(v[1], 1), round(v[2], 1)] for k, v in self.ledger.items()},
            "dodges": [self.dodges, self.dodge_hits],
            "our_hits": [round(x) for x in self.our_hits[-8:]],
            "our_misses": [round(x) for x in self.our_misses[-8:]],
            "their_hits": [round(x) for x in self.their_hits[-8:]],
        }


def short_reach(session: Any, arm: float, base: Any) -> Reach:
    """The reach of a weapon other than a longsword at this foe: the game's own rule. Neither a miss nor a hit
    teaches another, since the hits from farther away were blows she ran in with. After one from 216
    batch1_neutral_080 struck at an ogre with a dagger from 167 for a whole fight, never hit it, and died.
    Over 1,407 recorded fights the cap leaves out 115 of 581 blows that missed, and 9 of 6,108 that landed
    (AI-865).
    """
    lands = bodies.strike(session, arm, base)
    return Reach(ours=lands, slack=0.0, floor=lands, most=lands)


def _reach_memory(session: Any) -> dict[str, Reach]:
    mem = getattr(session, "_duel_reach", None)
    if mem is None:
        mem = {}
        session._duel_reach = mem
    return mem


def _trace_file(session: Any):
    d = getattr(session, "dir", None)
    if d is None:
        return None
    try:
        return open(d / "duel_trace.jsonl", "a", encoding="utf-8")
    except OSError:
        return None



class _View:
    """One live foe as seen from the player this tick."""

    __slots__ = (
        "e", "ref", "d", "b", "ferr", "act", "hp", "frac", "ranged", "ranged_kind", "reach", "type", "mp",
        "los", "strat", "base", "magic_only", "takes_back", "magic_blow",
    )

    def __init__(
        self, e: dict[str, Any], ppos: list[float], yaw: float, ranged_refs: set[str], reach: Reach
    ):
        self.e = e
        self.ref = P.fmt_id(P.parse_hex_id(e.get("ref")))
        self.d = _d3(ppos, e["pos"])
        self.b = P.bearing_deg(ppos, yaw, e["pos"])
        fy = foe_yaw_deg(e)
        self.ferr = cone_err(e["pos"], fy, ppos) if fy is not None else 0.0
        self.act = e.get("act") if isinstance(e.get("act"), int) else None
        self.hp = _hp(e)
        base = e.get("hp_base")
        known = self.hp is not None and isinstance(base, (int, float)) and base > 0
        self.frac = self.hp / base if known else 1.0
        mp = e.get("mp")
        has_mp = isinstance(mp, (int, float)) and mp >= 20.0
        self.mp = float(mp) if isinstance(mp, (int, float)) else None
        self.ranged_kind = reach.casts > 0 and has_mp  # its kind has cast at us and it still has magicka
        self.ranged = self.ref in ranged_refs or (has_mp and self.d > 250.0) or self.ranged_kind
        self.reach = reach
        self.type = P.FORM_TYPES.get(e.get("ft")) or ""
        # Engine combat package (shim, AI-352): does it see its target, and its strategy (4 = ranged magic).
        self.los = e.get("los") if isinstance(e.get("los"), int) else None
        self.strat = e.get("strat") if isinstance(e.get("strat"), int) else None
        if self.strat in (STRAT_RANGED_WEAPON, STRAT_RANGED_MAGIC):
            self.ranged = True
        self.base = P.fmt_id(P.parse_hex_id(e.get("base"))) or ""
        # What it does goes through a shield (see bestiary): always, or just now.
        known = bestiary.kind(self.base)
        self.magic_only, self.takes_back = known.magic_only, known.takes_back
        self.magic_blow = bestiary.magic(self.base, self.strat)

    @property
    def aimed_at_us(self) -> bool:
        return self.ferr < HIT_CONE + 15.0

    @property
    def cast_threat(self) -> bool:
        """A wind-up beyond its blade's reach, or beyond its measured melee reach for a known caster."""
        if not (self.act == ACT_ATTACK and self.aimed_at_us) or self.strat == STRAT_MELEE_WEAPON:
            return False
        beyond_melee = self.ranged_kind and self.d > self.reach.melee_max + 30.0
        return self.d >= self.reach.theirs + 40.0 or beyond_melee

    @property
    def melee_threat(self) -> bool:
        return self.act == ACT_ATTACK and self.aimed_at_us and not self.cast_threat

    @property
    def bow_up(self) -> bool:
        """An archer drawing or holding its shot cannot block or swing (the Scout 00033478 never recoils
        from a blade it never meets: its only open moment)."""
        return ARCHER_OPEN and self.strat == STRAT_RANGED_WEAPON and self.act in ACT_BOW

    @property
    def open(self) -> bool:
        follow = PUNISH_FOLLOW and self.act == ACT_FOLLOW
        return self.act in (ACT_RECOIL, ACT_STAGGER) or follow or self.bow_up


def _near_door(obs: dict[str, Any], radius: float) -> bool:
    ppos = obs.get("pos") or [0.0, 0.0, 0.0]
    return any(
        e.get("ft") == 24 and isinstance(e.get("pos"), list) and _d3(ppos, e["pos"]) <= radius
        for e in obs.get("nearby") or ()
    )


def _xy(a: list[float], b: list[float]) -> float:
    return math.hypot(float(a[0]) - float(b[0]), float(a[1]) - float(b[1]))


def _shut_door(session: Any, obs: dict[str, Any], foe: dict[str, Any]) -> str | None:
    from vibqa.play import skills

    if foe.get("los") == 1 or not foe.get("pos"):  # an idle foe has no sight reading at all
        return None
    return skills.shut_door_between(session, obs, foe["pos"], reach=DOOR_NEAR)


def _separate_level(grid: Any, start: list[float], goal: list[float]) -> bool:
    """Reject an uphill shortcut only when the pathgrid places us on disconnected levels."""
    from vibqa.play import floorroute

    if not hasattr(grid, "anchored_route") or goal[2] - start[2] <= 2 * floorroute.PART_DZ:
        return False
    here = floorroute.part_at(grid, start)
    there = floorroute.part_at(grid, goal)
    if here is None or there is None or here == there:
        return False
    # The nearest node may belong to an isolated patch beside a usable path. Allow a route
    # that finds level anchors at both ends. Exterior route() also permits jumping up a cliff.
    return not grid.anchored_route(start, goal, off_factor=near.OFF_GRID_LAND)


def _route_to(session: Any, obs: dict[str, Any], ppos: list[float], goal: list[float]) -> list[list[float]]:
    """Pathgrid waypoints from us to a point (the opponent), or [] when there is no grid."""
    from vibqa.play import navguide, skills

    try:
        grid = skills.nav_for(session, obs)
        if grid is None:
            return []
        at = near.from_level(grid, {**obs, "pos": list(ppos)})
        return _ahead(navguide._path_points(grid, at, [float(v) for v in goal]), at)
    except Exception:
        return []


HELD, LOOK_ROUND, MOVED = 20, 120, 150.0  # frames held up, frames between two looks, units a foe went on
CORNER_R, NEAR_WAY = 40.0, 25.0  # so near a corner she turns; so near the line of the way she is on it


def _round_to(session: Any, obs: dict[str, Any], ppos: list[float], goal: list[float]) -> list[list[float]]:
    """The way round what stands between us and a foe, by the map of solid things (AI-696). The paths of the
    game know nothing of it: rt_life_41 ran against a bridge for 40 s, and Kathutet against its other side."""
    from vibqa.play import footing

    try:
        return footing.around(session, {**obs, "pos": list(ppos)}, goal)
    except (OSError, ValueError, KeyError, IndexError):
        return []


ON_WAY = 60.0  # this near the line between two waypoints she is on it


def _ahead(route: list[list[float]], ppos: list[float], on_way: float = ON_WAY) -> list[list[float]]:
    """The route without the points already passed (AI-402).

    A route begins at the nearest node, and that may lie behind. The chase made a new one every second:
    life_01 ran along a walkway after a wizard straight ahead, turned round for the node behind, turned again,
    and got nowhere for 5.5 s (`life_01_023`, Fort Nikel). On the line from one point to the next, the first
    is behind."""
    while len(route) >= 2:
        a, b = route[0], route[1]
        dx, dy = float(b[0]) - float(a[0]), float(b[1]) - float(a[1])
        px, py = float(ppos[0]) - float(a[0]), float(ppos[1]) - float(a[1])
        long = math.hypot(dx, dy)
        if long < 1.0:
            route = route[1:]
            continue
        along, off = (px * dx + py * dy) / long, abs(px * dy - py * dx) / long
        level = float(a[2]) + (float(b[2]) - float(a[2])) * min(1.0, max(0.0, along / long))
        if not 0.0 < along or off > on_way or along > long + on_way or abs(float(ppos[2]) - level) > 100.0:
            break
        route = route[1:]
        if along < long:
            break  # between these two: the next one is ahead
    return route


def _cover_route(session: Any, obs: dict[str, Any], ppos: list[float], *, near: list[float] | None = None,
                 radius: float = 0.0, foes: list[list[float]] | None = None) -> list[list[float]]:
    """Pathgrid waypoints to the nearest likely-hidden node (navguide detour heuristic; the shim's LOS flag
    then tells whether it worked). Only a node no nearer any of `foes` than we stand, and with `near`, within
    `radius` of it (see DOOR_COVER_R)."""
    from vibqa.play import navguide, skills

    try:
        limit = 10 if near is not None or foes else navguide.COVER_LIMIT
        cands = navguide.cover_candidates(session, obs, limit=limit)
        cands = [
            c for c in cands
            if (near is None or _xy(c["node"], near) <= radius)
            and all(_xy(c["node"], f) >= _xy(ppos, f) - 50.0 for f in foes or ())
        ]
        if not cands:
            return []
        goal = [float(v) for v in cands[0]["node"]]
        grid = skills.nav_for(session, obs)
        path = navguide._path_points(grid, list(ppos), goal) if grid is not None else []
    except Exception:
        return []
    return [*path, goal]


def _engagement(session: Any) -> Any:
    """The engagement planner (AI-352) when it is switched on for this session, else None."""
    try:
        from vibqa.play import engagement
    except ImportError:
        return None
    try:
        return engagement if engagement.enabled(session) else None
    except Exception:
        return None


def _eng_call(eng: Any, name: str, *args: Any) -> Any:
    fn = getattr(eng, name, None) if eng is not None else None
    if fn is None:
        return None
    try:
        return fn(*args)
    except Exception:
        return None


def _finishable(opp: _View, blows: list[float]) -> bool:
    """One more blow ends it: at or under LAST_HP or LAST_SHARE of our average strike on its kind, or (see
    LAST_LANDED) under LANDED_SHARE of the least of our last LANDED_N landed blows on its kind this duel."""
    if opp.hp is None:
        return False
    if opp.hp <= max(LAST_HP, LAST_SHARE * opp.reach.per_strike):
        return True
    recent = blows[-LANDED_N:]
    return LAST_LANDED and len(recent) >= 2 and opp.hp <= LANDED_SHARE * min(recent)


def _shared(obs: dict[str, Any], views: list[_View]) -> set[str]:
    """Foes that somebody on our side is after, going by the combat target the shim reports. In the Great
    Hall of Castle Kvatch shara_after_026 hid from the casters for the first 240 steps, while Savlian Matius
    fought them alone. He went down, and all five turned to her."""
    foes = {v.ref for v in views}
    return {ref for n in obs.get("nearby") or ()
            if n.get("ft") in (35, 36) and not n.get("hostile") and not n.get("dead")
            and (ref := P.fmt_id(P.parse_hex_id(n.get("after")))) in foes}


def _pick_opponent(views: list[_View], target: _View, current: str | None, focus: bool = False,
                   shared: set[str] | frozenset[str] = frozenset(),
                   lasts: Callable[[_View], float | None] | None = None) -> _View:
    """Who to fight this tick. Keep the one already engaged until it dies or is well away (a wounded foe that
    backs off is chased, not swapped for a caster 800 units off); otherwise the one in your face first, then
    the requested target."""
    by_ref = {v.ref: v for v in views}
    weak = [v for v in views if v.frac <= NEARLY_DEAD and (
        v.d <= v.reach.ours + 60.0 or (FINISH_WEAK and v.ref == current and v.d <= FINISH_WEAK_R))]
    if weak:
        return min(weak, key=lambda v: (v.frac, v.d))  # finish it: one fewer blade on us
    first = by_ref.get(current) if current else target
    if first is not None and first.takes_back and lasts is not None:
        # Gable the Traitor drains her health into his own. batch1_knight_032 struck at him for 170 seconds
        # with two Ancient Ghosts at her sides, never at them, and he had back 296 of the 516 health that it
        # cost him (AI-803). Whoever falls sooner, with what they get back, goes first.
        mine = lasts(first)
        sooner = [(s, v.d, v.ref) for v in views if v is not first and v.d <= v.reach.ours + 40.0
                  and (s := lasts(v)) is not None and (mine is None or s < mine)]
        if sooner:
            return by_ref[min(sooner)[2]]
    if focus:
        # Two or more in reach (AI-352 c01 t2290-t2540: 4 swings spread over a Caitiff and two Scamps, none
        # killed): the one with least health left dies first, and stays the target while it is in reach.
        in_reach = [v for v in views if v.d <= v.reach.ours + 40.0 and v.hp is not None]
        cur = by_ref.get(current) if current else None
        if len(in_reach) >= 2 and not (cur is not None and cur in in_reach):
            return min(in_reach, key=lambda v: (v.hp, v.d))
    cur = by_ref.get(current) if current else None
    close = sorted((v for v in views if v.d <= v.reach.ours + 40.0), key=lambda v: v.d)
    if cur is not None:
        hurt = cur.frac < 0.5
        if cur.d <= (900.0 if hurt else 450.0) or not close:
            # Leave it only for a foe already swinging at us from close by.
            pressing = [v for v in close if v is not cur and v.melee_threat]
            if not pressing or cur.d <= cur.reach.ours + 60.0:
                return cur
            return pressing[0]
    if not close and (both := [v for v in views if v.ref in shared and v.d <= max(900.0, target.d)]):
        return min(both, key=lambda v: v.d)  # two on one, and it looks the other way
    if target.d <= target.reach.ours + 60.0 or not close:
        return target
    return close[0]


def _who_called(views: list[_View], z: float, given_up: set[str]) -> _View | None:
    """Who to go for while a summoned creature is on her: the nearest who can summon one of that kind: near,
    in sight on her floor, or with a way between them as the game has it. What it summoned goes with it, and
    killed alone it is summoned again. She turns her back on nobody for one far off: with an enemy near that
    nobody summoned, only a summoner as near as that will do (AI-713)."""
    brought = [v for v in views if bestiary.lasts(v.base) is not None]
    others = [v for v in views if bestiary.lasts(v.base) is None and v.d <= CASTER_FIRST_D]
    able = [v for v in views if (v.ref not in given_up or v.d <= v.reach.ours + LUNGE)
            and any(b is not v and b.base in bestiary.summons(v.base) for b in brought)
            and (v.d <= CASTER_FIRST_D or v.d <= CASTER_FAR and not others and (
                v.e.get("can_reach") or v.los == 1 and abs(float(v.e["pos"][2]) - z) < CASTER_FLOOR))]
    return min(able, default=None, key=lambda v: (bestiary.lasts(v.base) is not None, v.d))


def _at_friend(obs: dict[str, Any], views: list[_View], hers: float, current: str | None,
               given_up: set[str]) -> _View | None:
    """Who to go for while somebody who goes with her is attacked: one of those after them, a real one before
    a summoned one, until it is dead. She does it as long as she has health to spare and they are worse off
    than she is. Whoever fights a friend looks the other way, too (AI-717)."""
    if hers < HELP_HEALTH:
        return None
    share = {P.parse_hex_id(r.get("ref")): r["hp"] / r["hp_base"] for r in obs.get("nearby") or ()
             if r.get("hp") is not None and r.get("hp_base")}
    after = [v for v in views if v.e.get("at_companion") and v.d <= HELP_D
             and share.get(P.parse_hex_id(v.e["at_companion"]), 0.0) <= hers
             and (v.e.get("can_reach") or v.los == 1)
             and (v.ref not in given_up or v.d <= v.reach.ours + LUNGE)]
    return min(after, default=None, key=lambda v: (bestiary.lasts(v.base) is not None, v.ref != current, v.d))


def _rearm(session: Any, shield_held: bool) -> dict[str, Any]:
    """Weapon away and out again: the arm lets go of the blow it hangs in."""
    obs, dik = session.cur, P.KEY_DIK["ready"]
    for n, frames in enumerate((REARM_AWAY, REARM_FRAMES - REARM_AWAY)):
        lines = [f"0 key_down 0x{dik:02X}", f"3 key_up 0x{dik:02X}"]
        if shield_held and not n:
            lines.insert(0, "0 mouse_button 1 up")
        obs = session.step(P.TurnFile(seq=session.seq, frames=frames, stop_on_target=False, lines=lines),
                           "duel_rearm")
        if _dead_now(obs) or obs.get("mode") != 1:
            break
    return obs


def duel(session: Any, ref: str, *, finish_below: float = 0.25, hp_floor: float = 0.3) -> dict[str, Any]:
    """Fight `ref` (and whoever presses in beside it) in melee until `ref` dies. Ends `killed`, `hp_low`
    (below `hp_floor` of max health while the foe is above `finish_below` of its own), `lost`,
    `cell_changed`, `menu_opened`, `stuck` or `timeout`."""
    from vibqa.play import navguide, skills

    obs = session.cur
    start_cell = obs.get("cell_id")
    start_interior = P.is_interior(obs)
    hp_start = obs.get("hp")
    max_hp = (obs.get("possessions") or {}).get("max_hp") or getattr(session, "peak_hp", 0) or hp_start or 100
    memory = _reach_memory(session)
    want = P.parse_hex_id(ref)
    first = _raw(obs, ref)
    foe_hp0 = _hp(first)
    trace = _trace_file(session)
    frames = steps = swings = blocks = bashes = dodges = 0
    blows_taken = blows_blocked = 0
    idle_frames = 0  # opponent in our reach, neither attacking nor recovering
    prev: dict[str, Any] | None = None
    swing_ref: str | None = None
    swing_hp: float | None = None
    strike: dict[str, Any] | None = None  # the open account of our last strike (see LEDGER)
    booked: list[list[Any]] = []
    stuck_frames = 0
    short_frames = 0  # held up a few units short of the line she strikes from (AI-723)
    approach_only = True
    level_check_t = -60
    dodge_left = 0  # frames of a committed sidestep still to run
    dodge_from: Reach | None = None  # whose cast the open sidestep is from, until it is hit or runs out
    dodge_t = 0
    dodge_dir = 1
    strafe = 1
    footing: dict[tuple, list[float]] = {}  # see CORNER: where she walked here, and stood or saw them stand
    aside_still = cornered = 0  # frames pressed against something, and ticks with nowhere to go
    aside_shut: dict[str, int] = {}  # the sides found shut, until which frame
    shield_held = False
    kills: list[str] = []
    engaged: str | None = None  # the foe we are fighting now
    windup_mp: dict[str, float] = {}  # a foe's magicka when its wind-up began
    last_cast: dict[str, bool] = {}  # whether its last wind-up was a spell
    ranged_refs: set[str] = getattr(session, "_duel_ranged", None) or set()
    session._duel_ranged = ranged_refs
    last_pos = list(obs.get("pos") or [0, 0, 0])
    hide_route: list[list[float]] = []  # waypoints to a spot out of a caster's sight
    hide_t = -10**9  # frame the hide route was planned
    hide_fail_t = -10**9  # frame no cover was found
    ambush_frames = 0  # frames spent out of sight, waiting for it to come round
    gate_t, gated = -10**9, False  # when she looked for a shut gate on the way to it, and whether one may be
    hides = 0
    near_ticks, near_foes = 0, 0  # how many were on us, on average: `foes` of the result
    draw_route: list[list[float]] = []  # trail points back the way we came (see DRAW)
    draw_legs = 0
    draw_fail_t = -10**9
    draw_still = 0  # frames of the current leg without moving
    draw_seen_t = 0  # frame the queued draw route was last planned or walked (see DRAW_FRESH)
    flank_frames = 0
    chase_route: list[list[float]] = []  # pathgrid waypoints to the opponent round an obstacle
    chase_t = -10**9
    round_to: list[float] | None = None  # where the foe stood when `chase_route` led round a solid thing
    round_t = -10**9
    last_opp_d: float | None = None
    progress_t = 0  # frame a foe last lost health
    dry = 0  # frames within its reach since our last strike (see DRY_FRAMES)
    foe_hp_seen: dict[str, float] = {}
    act_seen: dict[str, int | None] = {}  # each foe's action last tick
    act_age: dict[str, int] = {}  # ticks it has been in that action
    released: dict[str, int] = {}  # frame each archer last loosed an arrow

    def bow_flight(vs: list[_View]) -> bool:
        """An arrow loosed at us may still be in the air (sig_p20: hits 4-8 frames after the release)."""
        return any(
            v.ref in released and v.los and frames - released[v.ref] < min(30.0, 8.0 + v.d / 60.0)
            for v in vs
        )
    # Funnel anchor: where we started, when that is near a door (an entry passage). With two or more foes
    # coming, hold it so they arrive single file instead of meeting them together in the open.
    anchor: list[float] | None = None
    if HOLD and _near_door(obs, 450.0):
        anchor = list(obs.get("pos") or []) or None
    eng = _engagement(session)
    drawing_on = DRAW != "0" and (eng is not None or DRAW == "1")
    leash = CHASE_LEASH_ON != "0" and (eng is not None or CHASE_LEASH_ON == "1")
    tether: list[float] | None = None
    if eng is not None and RETREAT_FIRST:
        planned_tether = _eng_call(eng, "ramp_anchor", session, obs)
        if isinstance(planned_tether, (list, tuple)) and len(planned_tether) >= 3:
            tether = [float(v) for v in planned_tether[:3]]
    tethered = 0  # frames held at the tether
    tether_idle = 0  # frames tethered with nothing in reach
    lure_route: list[list[float]] = []  # see LURE: asked for once, before the first blow
    if eng is not None and LURE_ON:
        lure_route = _route_pts(_eng_call(eng, "lure_path", session, obs, ref), obs.get("pos"))
    lured = 0  # frames spent on the lure
    kite_route: list[list[float]] = []  # see KITE
    kite_end = ""  # what the route ends at: "clear", "entry" (the door we came in by) or "better"
    kite_t = -10**9  # frame of the last kite plan
    kite_contact = 0  # see KITE_FUTILE: kite frames with the pursuer on us
    kite_shed0: float | None = None  # the nearest other's distance when that contact began
    kite_first: dict[str, list[float]] = {}  # see KITE_CHASED: where each other foe first stood alert
    kited = kite_waited = kite_door_waited = 0
    kite_still = 0  # see KITE_STUCK
    own_fight = ""  # see KITE_OWN_SUMMON: the summoner we stay and fight
    caster_off: set[str] = set()  # summoners she could not get at, see CASTER_FAR
    caster_run = caster_t = 0
    friend_side = friend_t = friend_still = 0  # the way round a friend, and frames spent on it
    summon_waited = 0  # frames spent waiting out a summon (SUMMON_WAIT)
    # Not while a lure leads (the plan waits for `not lure_route`), but once it ends: sig_kite10b seq 671-971,
    # the lure for 2098 ended with it 1000 off, Dremora 209C (280 health) came to us, and with the kite off
    # for the whole duel we stood and fought it there, 176 -> 0.
    combat = combat_memory(session)
    kite_off = not KITE or bool(combat.kite_nested)
    kite_info: dict[str, Any] = {}
    carry = combat.take_carry()
    if (KITE_CARRY and not kite_off and isinstance(carry, dict)
            and carry.get("cell") == str(obs.get("cell_id")) and carry.get("route")
            and _age_frames(obs, carry.get("wf")) <= KITE_CARRY_FRAMES):
        # See KITE_CARRY: the last pursuer fell short of the door; go on to it before taking the next one.
        kite_route, kite_end = [list(p) for p in carry["route"]], "entry"
        kite_info["carried"] = len(kite_route)
    # See FRONTIER: the ground walked before this duel (its own steps extend the trail as they go).
    cell0 = str(obs.get("cell_id"))
    walked0 = [list(p[:3]) for c, p in combat.trail if c == cell0
               and isinstance(p, (list, tuple)) and len(p) >= 3] if FRONTIER else []
    if CORNER:
        _footing(footing, *(p for c, p in combat.trail if c == cell0))
    frontier_t = 0
    lure_still = 0  # frames pressing a move key without moving
    lure_landed = False  # the anchor has moved to where the lure ended
    door_hold: list[float] | None = None  # see DOOR_HOLD
    hold_spot = combat.door_hold
    if (eng is not None and DOOR_HOLD and isinstance(hold_spot, dict)
            and hold_spot.get("cell") == str(obs.get("cell_id")) and len(hold_spot.get("pos") or ()) >= 3
            and hold_spot.get("held", 0) < DOOR_HOLD_FRAMES):
        door_hold = [float(v) for v in hold_spot["pos"][:3]]
        lure_route = []  # we are at the door already
    saved_tether = tether
    door_held = 0  # frames spent holding the door
    door_home = list(door_hold) if door_hold is not None else None  # where the pull stopped
    door_cover: list[list[float]] = []  # waypoints to cover near the door (see DOOR_COVER_R)
    door_cover_t = door_cover_fail = -10**9
    door_covers = 0
    hold_lost0 = 0.0  # lost_total when this door hold began (see HOLD_PELTED)
    landed_dmg: dict[int, list[float]] = {}  # health each landed blow took, by foe kind (see LAST_LANDED)
    last_kind, last_kind_ref = "", ""  # the kind sent last tick and at whom (see GUARD_HYST)
    shed_tried = False  # see SUMMON_SHED: one crossing per duel
    hold_pelted: float | None = None
    veto_door: str | None = None  # see VETO_HOLD: the door whose crossing was vetoed, held in this duel
    # Foes that have cast at us or struck us this session: the leash never hands one back (sig_c18: Scamp
    # 2059 cast from 845 above, the chase up its long route reached 4463 off and the leash let it go).
    # Our own record, apart from attackers.observe's session._attackers (ref -> dict), which it also honours.
    attackers: dict[str, str] = combat.attackers
    if eng is not None:
        # AI-352: the planner picks the chokepoint on cleared ground; hold there when two come at us.
        planned = _eng_call(eng, "anchor", session, obs)
        if isinstance(planned, (list, tuple)) and len(planned) >= 3:
            anchor = [float(v) for v in planned[:3]]

    mend_spell: str | None = None  # the selected spell, when it is a known self-heal
    mend_cost = float(getattr(session, "heal_cost", 0.0) or 0.0) or 20.0
    mend_t = -10**9
    casting = False  # the arm is up for a spell on herself, not for a blow
    mend_mp: float | None = None
    mends = mended = 0
    blow_first = 0  # ticks at which a blow was worth more than the heal at hand
    airs: list[str] = []  # how each rise for air ended
    choking = False  # her air was gone with the last frame she was seen alive
    counts: dict[str, int] = {}  # steps and frames spent in the Magic menu (paused) selecting spells
    mend_why = "off"
    mend_name: str | None = None
    blocked_scene: tuple | None = None
    blocked_from = 0
    door_since: tuple[str, int] | None = None  # the shut door between us, and since which frame
    hurts: list[dict[str, Any]] = []  # the damage spells she knows
    zap: dict[str, Any] | None = None  # the touch spell that does this enemy the most harm (Cold Touch: 15)
    zap_cost = 15.0
    zap_t = -10**9
    zap_mp: float | None = None
    zaps = zapped = 0
    dealt_total = lost_total = 0.0  # health this fight took off foes, and off us (see PROJECT)
    regrown = 0.0  # and what the foes got back (AI-753)
    healed: dict[str, float] = {}  # each of them, while it lives
    windows, was_window, race_struck, race_window = 0, False, 0, False  # see MEND_RACE
    potions = _potions(session, obs) if DRINK else {}
    drink_t: dict[str, int] = {}
    drinks: list[str] = []
    smeared: list[str] = []  # poisons put on the weapon
    laid_down: list[str] = []  # spare weight, see shed.py
    held, drew = immunity.in_hand(obs), []  # the weapon in hand, and those drawn after one broke
    lost, unarmed_t, unarmed_n = None, 0, 0  # what left her hand, when to draw another, tries (AI-807)
    shed_tries = drink_fails = 0
    drink_full = 0  # the frame until which the game allows no more potions
    taps = rearms = 0  # see DEAD_TAPS
    smear_fails, smear_t = 0, -10**9
    poison_due = 0.0  # health a poison is still going to cost them: no work of the blade
    from vibqa.play import combat_magic

    health_potions = len(combat_magic.healing_potions(session, obs)) if DRINK_HEALTH else 0
    healing: list[tuple[float, float]] = []  # (frame it ends, health per frame) of each potion at work
    drunk_health = 0.0
    margin: float | None = None
    star: dict[str, Any] | None = None  # the learned Absorb Fatigue power, while it is unspent
    star_cast: list[dict[str, Any]] = []
    boost: dict[str, Any] | None = None  # see POWERS
    boost_t: int | None = None
    boosts: list[dict[str, Any]] = []
    boost_tries = 0
    bolt: dict[str, Any] | None = None  # see LAST_HIT: the strongest target damage spell
    bolt_cost, bolt_mp, bolt_t, bolts = 10.0, None, -10**9, 0
    big_heal: dict[str, Any] | None = None  # see strong_heal
    small_gain = 0.0
    mend_big, bites = False, []
    held_t = -10**9  # when she last pressed for a power attack
    if MEND or ZAP or LAST_HIT:
        try:

            sel = _spell_id((obs.get("possessions") or {}).get("selected_spell"))
            magic = getattr(session, "magic", None)
            # retreat_spells() answers only when hurt; the duel starts at any health. The Magic menu pauses
            # the game, so a heal need not be the selected spell: it is selected when it is needed.
            if MEND:
                known = (obs.get("possessions") or {}).get("spells")
                mend_spell, mend_name = fight_heal(known, magic, sel)
                big_heal = strong_heal(session, known, magic)
                small_gain = heal_gain(magic.describe(mend_spell)) if mend_spell else 0.0
            for item in (obs.get("possessions") or {}).get("spells") or []:
                sid = _spell_id(item.get("id"))
                spell = magic.describe(sid) if sid and magic else {}
                if spell.get("kind") not in ("spell", "power") or not spell.get("name"):
                    continue
                is_spell = spell.get("kind") == "spell"
                if STAR and spell.get("kind") == "power" and any(
                    e.get("effect") == "Absorb Fatigue" for e in spell.get("effects") or ()
                ):
                    star = {"id": sid, "name": spell["name"]}
                effects = (spell.get("effects") or []) if is_spell else []
                hit, far = combat_magic._damage(effects) * ZAP, _bolt_damage(effects) * LAST_HIT
                if hit or far:
                    hurts.append({"id": sid, "name": spell["name"], "code": effects[0]["code"],
                                  "touch": hit, "far": far})
            boost = powers.for_a_fight(session, obs) if POWERS else None
        except Exception as exc:
            mend_spell, hurts = None, []
            mend_why = f"error: {exc!r}"[:120]
        else:
            mend_why = "ok" if mend_spell else "no heal spell"
    if getattr(session, "_practice_fight", False):
        boost, hurts = None, []  # each blow of the weapon is wanted (chores.practice_fight)
    spells0 = (mend_spell, star)  # see SILENCE
    silenced_ticks = 0

    arm = arm_reach(session, obs)

    def reach_of(e: dict[str, Any]) -> Reach:
        base = str(e.get("base") or "")
        if arm != 1.0:
            # Its own distances: with a dagger all ten misses of nat_01_zk came at 120 to 144, and all eight
            # hits within 115. It swung from where a longsword lands, after each stagger (the user saw it).
            base = f"{base}@{arm:g}"
            if base not in memory:
                memory[base] = kinds.seed(session, str(e.get("base") or ""), arm,
                                          short_reach(session, arm, e.get("base")), STRIKE_PRIOR)
            return memory[base]
        if base not in memory:
            memory[base] = kinds.seed(session, base, arm, Reach(), STRIKE_PRIOR)
            if getattr(session, "bodies", None):
                memory[base].holds(bodies.strike(session, arm, e.get("base")) + REACH_SPARE)
        return memory[base]

    def book_strike() -> None:
        nonlocal strike
        if strike is not None:
            strike["reach"].book(strike["cls"], strike["dealt"], strike["lost"])
            booked.append([strike["cls"], round(strike["dealt"], 1), round(strike["lost"], 1)])
            strike = None

    def note_death(r: str, dead: dict[str, Any]) -> None:
        """A corpse can lack HP. Only add what was left after earlier damage (nat_01_zf t3831)."""
        nonlocal dealt_total
        if prev is None or r not in prev["alive"]:
            return
        released = (swing_ref == r and swing_hp is not None and prev["our_act"] == ACT_ATTACK
                    and _body_act(obs) == ACT_FOLLOW)
        if strike is not None and strike["ref"] == r:
            strike["dealt"] += max(0.0, strike["fhp"] or 0.0)
            poisons.spent(session)
        elif not released:
            return  # e.g. a summon expiring while chased
        remaining = max(0.0, foe_hp_seen.pop(r, 0.0))
        dealt_total += remaining
        if remaining and released:
            reach_of(dead).landed(prev["dist"][r])

    if (obs.get("body") or {}).get("weapon_out") != 1:
        dik = P.KEY_DIK["ready"]
        obs = session.step(
            P.TurnFile(seq=session.seq, frames=40, stop_on_target=False,
                       lines=[f"0 key_down 0x{dik:02X}", f"3 key_up 0x{dik:02X}"]),
            "ready",
        )
        steps += 1
        frames += int(obs.get("frames_run", 0))

    def done(outcome: str, **extra: Any) -> dict[str, Any]:
        nonlocal obs, steps, frames
        steps += counts.pop("steps", 0)
        frames += counts.pop("frames", 0)
        if shield_held and obs.get("mode") == 1 and not _dead_now(obs):
            obs = session.step(
                P.TurnFile(seq=session.seq, frames=2, stop_on_target=False, lines=["0 mouse_button 1 up"]),
                "duel_lower_shield",
            )
            steps += 1
            frames += int(obs.get("frames_run", 0))
        e = _raw(obs, ref)
        if KITE_CARRY and outcome == "killed" and kite_route and kite_end == "entry":
            combat.kite_carry = {"cell": str(obs.get("cell_id")), "route": list(kite_route),
                                               "wf": obs.get("world_frame")}
        out: dict[str, Any] = {
            "outcome": outcome, "steps": steps, "frames": frames, "swings": swings,
            "block_attempts": blocks, "bashes": bashes, "dodges": dodges, "blows_taken": blows_taken,
            "blows_blocked": blows_blocked, "style": "duel", "hides": hides, "mends": [mends, mended],
            "zaps": [zaps, zapped],
            "reach": reach_of(first or {}).to_json(),
        }
        if near_foes > near_ticks:
            out["foes"] = round(near_foes / near_ticks, 1)
        if swings:
            prospects.note(session, dealt_total, lost_total, frames / P.SHIM_FPS,
                           near_foes / near_ticks if near_ticks else 1.0, (first or {}).get("base"))
        if kills:
            out["also_killed"] = kills
        if draw_legs:
            out["draws"] = draw_legs
        if tethered:
            out["tethered"] = tethered
        if lured:
            out["lured"] = lured
        if door_held:
            out["door_held"] = door_held
        if door_covers:
            out["door_covers"] = door_covers
        if hold_pelted is not None:
            out["hold_pelted"] = hold_pelted
        if kited or kite_info:
            out["kite"] = {**kite_info, "frames": kited, "waited": kite_waited,
                           "door_waited": kite_door_waited, "contact": kite_contact}
        if frontier_t:
            out["frontier"] = frontier_t
        if summon_waited:
            out["summon_waited"] = summon_waited
        if race_struck:
            out["race_struck"] = race_struck  # see MEND_RACE
        if bolts:
            out["bolts"] = bolts
        if drinks:
            out["drank"] = drinks
        if laid_down:
            out["put_down"] = laid_down
        if drew:
            out["drew_after_break"] = drew
        if cornered:
            out["cornered"] = cornered
        if smeared:
            out["poisoned_with"] = {n: smeared.count(n) for n in dict.fromkeys(smeared)}
        if drunk_health:
            out["drank_health"] = round(drunk_health)
        if star_cast:
            out["star"] = star_cast
        if airs:
            out["up_for_air"] = airs
        if boosts:
            out["power_used"] = [b["name"] for b in boosts]
        hp_now = obs.get("hp")
        if isinstance(hp_start, (int, float)) and isinstance(hp_now, (int, float)):
            out["exchange"] = {"player_hp": [round(hp_start, 1), round(hp_now, 1)]}
            if foe_hp0 is not None and _hp(e) is not None:
                out["exchange"]["opponent_hp"] = [round(foe_hp0, 1), round(_hp(e) or 0.0, 1)]
                if regrown >= 1.0:
                    out["exchange"]["opponent_recovered_hp"] = round(regrown, 1)
        if e is not None and obs.get("pos"):
            out["dist"] = round(_d3(obs["pos"], e["pos"]))
        left = [P.fmt_id(P.parse_hex_id(h.get("ref"))) for h in hostiles(obs, 1500.0)]
        if left:
            out["hostiles_left"] = left
        out.update(extra)
        for kind, reach in memory.items():
            base, _, far = kind.partition("@")
            kinds.note(session, base, float(far or 1.0), reach)
        if trace:
            trace.write(json.dumps({"end": outcome, "ref": ref, "swings": swings, "frames": frames,
                                    "mend": [mend_why, mends, mended, round(mend_cost, 1)],
                                    "blow_first": blow_first,
                                    "silenced": silenced_ticks,
                                    "strikes": booked, "zap": [zaps, zapped, round(zap_cost, 1)],
                                    "drank": drinks, "star": star_cast, "boost": boosts,
                                    "dealt_lost": [round(dealt_total, 1), round(lost_total, 1)],
                                    "regrown": round(regrown, 1),
                                    "margin": None if margin is None else round(margin, 1)}) + "\n")
            trace.close()
        return out

    def afresh() -> None:
        """After a gap. Never infer a hit, a recoil or a release across it. Keep learned reach, opponent
        commitment and spell cooldowns, then reassess health and threats."""
        nonlocal prev, strike, swing_ref, swing_hp, dodge_from
        nonlocal dodge_left, idle_frames, stuck_frames, last_opp_d
        prev = strike = swing_ref = swing_hp = dodge_from = None
        dodge_left = idle_frames = stuck_frames = 0
        windup_mp.clear()
        released.clear()
        act_seen.clear()
        act_age.clear()
        last_opp_d = None

    while True:
        sr = str(obs.get("stop_reason", ""))
        if steps and skills._entered_other_space(obs, start_cell, start_interior):
            return done("cell_changed")
        if RESUME_PROMOTION and steps and obs.get("mode") == 2:  # also with the last frame of a step (AI-749)
            from vibqa.play.duel_notice import dismiss_promotion

            dismissed = dismiss_promotion(session, shield_held)
            if dismissed is not None:
                n, paused, active, damage = dismissed
                steps += n
                counts["frames"] = counts.get("frames", 0) + paused
                frames += active
                lost_total += damage
                prior_hp = (prev or {}).get("hp")
                if isinstance(prior_hp, (int, float)) and isinstance(obs.get("hp"), (int, float)):
                    lost_total += max(0.0, prior_hp - obs["hp"])
                resumed = session.cur
                for r in (prev or {}).get("alive", ()):
                    if r != P.fmt_id(want) and any(
                        (_raw(sample, r) or {}).get("dead") == 1 for sample in (obs, resumed)
                    ):
                        kills.append(r)
                obs = resumed
                shield_held = False
                hp = obs.get("hp")
                if isinstance(hp, (int, float)) and hp <= 0:
                    return done("hp_low")
                if obs.get("mode") != 1 or obs.get("fade_lock") or obs.get("top_menu"):
                    return done("menu_opened")
                afresh()
                continue
        if steps and sr.startswith(("menu_opened", "invalid_sample")):
            return done(sr.split("+")[0])
        if obs.get("mode") not in (1, None):
            return done("menu_opened")
        if _dead_now(obs):
            return done("hp_low", dead=True, **({"drowned": True} if choking else {}))
        choking = breath.drowning(obs)
        e = _raw(obs, ref)
        if e is None:
            return done("lost")
        if e.get("dead") == 1:
            killed = P.fmt_id(want)
            note_death(killed, e)
            if prev is not None:
                before_hp, after_hp = _hp(prev), _hp(obs)
                lost = max(0.0, before_hp - after_hp) if None not in (before_hp, after_hp) else 0.0
                if lost > 0.5:
                    lost_total += lost
                if strike is not None and strike["ref"] == killed:
                    strike["lost"] += lost
                    book_strike()
            return done("killed")
        ppos = obs.get("pos")
        if not ppos:
            return done("invalid_sample")
        if breath.must_rise(session, obs):
            # Up for air, and on with the fight from there. batch1_neutral_043 fought on until she had drowned
            # (AI-817).
            hp = obs.get("hp")
            if shield_held:
                lower = P.TurnFile(session.seq, 2, False, ["0 mouse_button 1 up"])
                obs = session.step(lower, "duel_lower_shield")
                steps, frames, shield_held = steps + 1, frames + int(obs.get("frames_run", 0)), False
            rose = breath.rise(session)
            airs.append(rose["outcome"])
            steps, frames, obs = steps + rose["steps"], frames + rose["frames"], session.cur
            if isinstance(hp, (int, float)) and isinstance(obs.get("hp"), (int, float)):
                lost_total += max(0.0, hp - obs["hp"])
            choking = choking or breath.drowning(obs)
            afresh()
            if obs.get("mode") == 1 and not _dead_now(obs) and rose["outcome"] not in breath.AIR:
                return done("low_breath")
            continue
        if companions.turned(session, obs):
            return done("friend_hit")  # her blow hit a friend, who fights her now (AI-614)
        if lava.inside(session, obs):
            return done(lava.NAME, hint=lava.HINT)  # out of it first (AI-616)
        if traps.firing(session):
            return done(traps.NAME, hint=traps.HINT)
        # A post, a crate or a door frame between us: nobody moves and no blow lands. nat_01_zg swung at one
        # for 2,500 steps, 75 units from a bowman. Farther off, standing out of sight is cover.
        # Steps to and fro do not count: nat_01_zzg swung 13 times at a bandit pushed behind a cave's door.
        # It lost its way to us, or turned on someone else (reach.py). With another one on her she fights on:
        # in 7 of 27 such ends she was asked what to do with a foe at her throat.
        gone = e.get("away")
        if gone and gone != out_of_play.FRIEND and not hostiles(obs, BESIDE_US):
            for r in (prev or {}).get("alive", ()):
                if (body := _raw(obs, r)) is not None and body.get("dead") == 1:
                    note_death(r, body)
                    kills.append(r)
            return done("unreachable", hint=out_of_play.HINTS[gone])
        # Behind a shut door no blow lands either way (shara_kv_set2 t2345: 24 s of swinging at one).
        shut = _shut_door(session, obs, e)
        if shut is None:
            door_since = None
        elif door_since is None or door_since[0] != shut:
            door_since = shut, frames
        elif frames - door_since[1] >= DOOR_FRAMES:
            return done("door_shut", blocked_by=shut)
        if shield_held and isinstance(obs.get("buttons"), int) and not obs["buttons"] & RIGHT_DOWN:
            shield_held = False  # something let go of it: raise it again, do not stand there without
        scene = e.get("hp"), obs.get("hp")
        apart = math.dist(ppos, e["pos"]) if e.get("pos") else math.inf
        if e.get("los") != 0 or apart > BLOCKED_NEAR or scene != blocked_scene:
            blocked_scene, blocked_from = scene, frames
        elif frames - blocked_from > BLOCKED_FRAMES:
            return done("blocked_view")
        # Time out only when the fight has stalled: a foe losing health is progress (sig_p5: the 45 s limit
        # handed back a fight with both Caitiffs at a third of their health, and the run fled to its death).
        if frames >= MAX_FRAMES and (frames - progress_t > STALL_FRAMES or frames >= 4 * MAX_FRAMES):
            return done("timeout")
        if regrown and frames >= HOPELESS_FRAMES and swings >= HOPELESS_SWINGS and _never(
                _hp(e), dealt_total - regrown, frames):
            return done("hopeless")
        hp = obs.get("hp")
        if swings and immunity.unfelt(obs):
            return done("no_effect")  # another weapon, or none at all: session `fight`
        if dealt_total <= 0 and len(booked) >= (DRY_LIFELESS if lifeless(e) else DRY):
            if lifeless(e):
                combat.lifeless.add(P.fmt_id(want))
            return done("no_hit", hint=LIFELESS_HINT if lifeless(e) else DRY_HINT.format(len(booked)))
        stop = getattr(session, "_practice_over", None)
        if stop is not None and (why := stop(obs)):
            return done("practice_over", why=why)  # armor and sword back on, then go on (session `fight`)
        silenced = SILENCE and combat_magic.silenced(obs)
        mend_spell, star = (None, None) if silenced else spells0
        silenced_ticks += int(silenced)
        yaw = P.yaw_deg_of(obs) or 0.0
        try:
            grid = skills.nav_for(session, obs) if LEDGE else None
        except Exception:
            grid = None
        target = _View(e, ppos, yaw, ranged_refs, reach_of(e))
        views = [target] + [
            _View(h, ppos, yaw, ranged_refs, reach_of(h))
            for h in hostiles(obs, 2500.0)
            if P.parse_hex_id(h.get("ref")) != want
        ]
        # Low on health: leave, unless a foe close by is nearly dead (rh8: one Caitiff left at 10 of 84).
        dying = any(v.frac <= finish_below and v.d < 400.0 for v in views) and (
            not isinstance(hp, (int, float)) or hp >= max_hp * LAST_FLOOR)
        # A heal still in hand keeps us in the fight: walking away from a foe as fast as us heals nothing
        # (rh14: retreat-and-rest against two Caitiffs, 36 -> 13 HP, never out of their reach).
        can_mend = (
            mend_spell is not None and isinstance(obs.get("mp"), (int, float)) and obs["mp"] >= mend_cost
            and isinstance(hp, (int, float)) and hp >= max_hp * LAST_FLOOR
        )
        if PROJECT and isinstance(hp, (int, float)):
            near_hp = sum(v.hp for v in views if v.hp is not None and (v is target or v.d < 800.0))
            heal_mp = float(obs.get("mp") or 0.0) + POTION_MP * potions.get("Restore Magicka", 0)
            heals = (heal_mp // max(mend_cost, 1.0)) * HEAL_PER if mend_spell else 0.0
            margin = finish_margin(hp, near_hp, max(0.0, dealt_total - regrown), lost_total, heals)
        stay = PROJECT and margin is not None and margin >= PROJECT_MARGIN
        leave = isinstance(hp, (int, float)) and hp < max_hp * hp_floor
        # AI-352 sig_p33 t3970: hp_low at 19.5 with 78 magicka, Scamp 2089 recoiling 110 away. The walk to a
        # door stuck twice with the Scamp at its back, and it died at t3982. A foe this close keeps pace and
        # hits our back: stay, guard, strike its recoils and heal in the gaps. Off: VIBQA_DUEL_CORNERED=0.
        # sig_p34 t4006: hp_low at 9.4, then a walk away from Dremora 2094 (it casts as well as fights). A
        # spell from 695 behind ended it at t4025. A ranged foe that sees us hits a back as surely as a face.
        cornered = CORNERED and any(
            v.d < CORNERED_D or (v.ranged and v.los and v.d < CORNERED_RANGED_D) for v in views)
        on_us = [v for v in views if v.d < 300.0 or (v.los and v.d < ESCAPE_ENGAGED)]
        # AI-352 c01/p44/p47: followers through a door arrive 4-50 frames apart and every gate foe outruns
        # plate (400-460 against 300 units/s). Once two are on us an escape separates nothing: the planner
        # holds the fight instead, and leaves only before the second commits (hp_low below).
        if (
            ESCAPE and eng is None and len(on_us) >= 2 and margin is not None and margin < ESCAPE_MARGIN
            and isinstance(hp, (int, float)) and hp >= ESCAPE_HP * max_hp and not dying
            and combat.escapes.get(str(obs.get("cell_id")), 0) < ESCAPE_MAX
            and not any(_followed(session, obs, v.ref) for v in on_us)
            and (door := escape_door(session, obs)) is not None
        ):
            return done("outnumbered", door=door, engaged=[v.ref for v in on_us][:4],
                        projected_left=round(margin, 1))
        if leave and not dying and not can_mend and not stay and not cornered:
            extra = {}
            if eng is not None and (door := _eng_call(eng, "exit_door", session, obs)):
                extra["door"] = door  # not cornered: no foe at our back on the way to cleared ground
            return done("hp_low", projected_left=None if margin is None else round(margin, 1), **extra)
        low = isinstance(hp, (int, float)) and hp < MEND_BELOW * max_hp and can_mend  # back off to cast
        # sig_p24/p25: a lone idle Runt on a disconnected platform appeared hostile from below.
        # Once an exchange is possible, let the regular controller finish it even if sight is lost.
        dz = float(e["pos"][2]) - float(ppos[2])
        # On cell entry a newly loaded creature may have no combat package yet. Wait for
        # positive idle evidence before yielding, but remember any earlier attack or shot.
        approach_only = (
            approach_only and len(views) == 1 and target.act not in (ACT_ATTACK, ACT_FOLLOW, *ACT_BOW)
            and target.strat in (None, STRAT_NONE, STRAT_HAND_TO_HAND) and dz > 250
            and not swings and not zaps and not star_cast
            and target.hp == foe_hp0
        )
        if (
            approach_only and target.act == ACT_NONE and target.strat == STRAT_HAND_TO_HAND
            and target.los == 0 and frames - level_check_t >= 60
        ):
            level_check_t = frames
            if _separate_level(grid, ppos, e["pos"]):
                return done(
                    "stuck", foe_dz=round(dz), foe_sees_us=False, disconnected_above=True,
                    hint=f"The idle foe is {round(dz)} above you on a separate path. Continue toward "
                         "your goal and defend yourself if it reaches you.",
                )
        if target.los != 1 and frames - gate_t >= GATE_LOOK and not any(
                v is not target and v.d < CHASE_LEASH_CLEAR for v in views):
            gate_t = frames
            gated, shut = levers.between(session, e["pos"], stuck_frames >= GATE_LOOK)
            if shut:
                return done("stuck", foe_dz=round(dz), foe_sees_us=False, **shut)
        elif target.los == 1:
            gated = False
        if (
            leash and target.d > CHASE_LEASH and target.los != 1
            and target.act not in (ACT_ATTACK, *ACT_BOW)
            and not any(v is not target and v.d < CHASE_LEASH_CLEAR for v in views)
        ):
            return done(
                "stuck", far=round(target.d), foe_sees_us=False, leash=True,
                hint=f"It is {round(target.d)} away and out of sight. go_to toward it (travel stops at the "
                     "first new contact) or continue toward your goal; fight it when it comes to you.",
            )
        by_ref = {v.ref: v for v in views}
        our_act = _body_act(obs)
        taps = 0 if our_act != ACT_NONE else taps
        casting = casting and our_act in (ACT_ATTACK, ACT_FOLLOW)

        # ---- learn from what just happened ----
        for v in views:
            if v.act == ACT_BLOCK and v.d < 600.0:
                v.reach.block_ticks += 1
            was = act_seen.get(v.ref)
            act_age[v.ref] = act_age.get(v.ref, 0) + 1 if was == v.act else 0
            act_seen[v.ref] = v.act
            if was == ACT_AIMED and v.act != ACT_AIMED:
                released[v.ref] = frames  # the arrow is loosed
        for v in views:
            if v.hp is not None:
                if v.hp < foe_hp_seen.get(v.ref, v.hp) - 0.5:
                    progress_t = frames
                    dealt_total += foe_hp_seen[v.ref] - v.hp
                elif (more := v.hp - foe_hp_seen.get(v.ref, v.hp)) > 0:
                    regrown += more
                    if foe_hp_seen[v.ref] > 0:  # not one that was raised from the dead
                        healed[v.ref] = healed.get(v.ref, 0.0) + more
                foe_hp_seen[v.ref] = v.hp
        for v in views:
            if v.act == ACT_ATTACK and v.ref not in windup_mp and v.mp is not None:
                windup_mp[v.ref] = v.mp
            elif v.act != ACT_ATTACK and v.ref in windup_mp:
                was = windup_mp.pop(v.ref)
                cast = v.mp is not None and v.mp < was - 3.0
                last_cast[v.ref] = cast
                if cast:
                    v.reach.casts += 1
                    if v.aimed_at_us:
                        attackers[v.ref] = "cast"
                    ranged_refs.add(v.ref)
                    v.ranged = v.ranged_kind = True
        if prev is not None:
            for r in prev["alive"]:
                v = by_ref.get(r)
                if v is None and r != P.fmt_id(want):
                    dead = _raw(obs, r)
                    if dead is not None and dead.get("dead") == 1:
                        note_death(r, dead)
                        kills.append(r)
            hp_prev = prev["hp"]
            our_blow = prev["our_act"] == ACT_ATTACK and our_act != ACT_ATTACK
            if isinstance(hp_prev, (int, float)) and isinstance(hp, (int, float)) and hp < hp_prev - 0.5:
                lost_total += hp_prev - hp
                if hp_prev - hp >= 2.0:
                    bites.append(hp_prev - hp)
                # Who struck: a foe that was winding up last tick (or is now in follow-through / recoil).
                strikers = [
                    by_ref[r] for r in prev["winding"] if r in by_ref
                ] or [v for v in views if v.act in (ACT_FOLLOW, ACT_RECOIL) and v.aimed_at_us]
                if dodge_from is not None and frames - dodge_t <= DODGE_FRAMES + 24:
                    dodge_from.dodge_hits += 1
                    dodge_from = None
                if strikers or not our_blow:
                    if prev["our_act"] == ACT_BLOCK:
                        blows_blocked += 1
                    else:
                        blows_taken += 1
                    for s in strikers[:1]:
                        attackers[s.ref] = "hit"
                        d_then = prev["dist"].get(s.ref, s.d)
                        if last_cast.get(s.ref) or d_then > 250.0:
                            ranged_refs.add(s.ref)  # hurt from beyond any blade's reach: it casts or shoots
                        else:
                            s.reach.struck(d_then)
            if our_blow and swing_ref is not None and swing_hp is not None:
                v = by_ref.get(swing_ref)
                now_hp = v.hp if v is not None else None
                d_then = prev["dist"].get(swing_ref)
                if d_then is not None and v is not None:
                    if now_hp is not None and now_hp < swing_hp - 0.5:
                        v.reach.landed(d_then)
                        poison_due = poisons.spent(session, v.base)
                        landed_dmg.setdefault(id(v.reach), []).append(
                            max(1.0, swing_hp - now_hp - poison_due))
                    elif prev["aim"] < AIM_OK:
                        v.reach.missed(d_then)
                swing_hp = None

        if strike is not None and prev is not None:
            if isinstance(prev["hp"], (int, float)) and isinstance(hp, (int, float)) and hp < prev["hp"]:
                strike["lost"] += prev["hp"] - hp
            sv = by_ref.get(strike["ref"])
            now_f = sv.hp if sv is not None else None  # a missing view alone does not prove death
            if isinstance(now_f, (int, float)) and isinstance(strike["fhp"], (int, float)):
                fell = max(0.0, strike["fhp"] - now_f)
                by_poison = min(poison_due, fell)
                poison_due -= by_poison
                strike["dealt"] += fell - by_poison
                strike["fhp"] = now_f
            if frames - strike["t"] > STRIKE_FRAMES or sv is None:
                book_strike()
        moved = _d3(last_pos, ppos)
        last_pos = list(ppos)
        mp_now = obs.get("mp") if isinstance(obs.get("mp"), (int, float)) else None
        if mend_mp is not None and mp_now is not None and mp_now < mend_mp - 3.0:
            mended += 1
            if mend_big and big_heal:
                big_heal["cost"] = max(5.0, mend_mp - mp_now)
            else:
                mend_cost = max(5.0, mend_mp - mp_now)
            mend_mp = None
        elif mend_mp is not None and frames - mend_t > MEND_GAP:
            mend_mp = None  # it never left the hand
        if boost and boost_t is not None:
            if powers.on(obs, boost["id"]):
                powers.used(session, boost["id"])
                boosts.append({"name": boost["name"], "frame": frames, "fhp": _hp(e)})
                boost = boost_t = None
            elif frames - boost_t > POWER_WAIT:
                boost_t, boost_tries = None, boost_tries + 1
                boost = boost if boost_tries < 2 else None
        if zap_mp is not None and mp_now is not None and mp_now < zap_mp - 3.0:
            zapped += 1
            zap_cost = max(5.0, zap_mp - mp_now)
            zap_mp = None
        elif zap_mp is not None and frames - zap_t > MEND_GAP:
            zap_mp = None
        if bolt_mp is not None and mp_now is not None and mp_now < bolt_mp - 3.0:
            bolt_cost = max(5.0, bolt_mp - mp_now)
            bolt_mp = None
        elif bolt_mp is not None and frames - bolt_t > MEND_GAP:
            bolt_mp = None

        # ---- decide ----
        shared = _shared(obs, views)
        opp = _pick_opponent(views, target, engaged, focus=eng is not None, shared=shared, lasts=lambda v: (
            None if v.hp is None else prospects.takes(session, v.base, v.hp)))
        if pressing_n := sum(1 for v in views if v.d <= ON_US_D):
            near_ticks, near_foes = near_ticks + 1, near_foes + pressing_n
        if SWITCH_OPEN and not opp.open:
            # Two at once: whichever just recoiled off our shield (or is staggered) is the one to hit now.
            opened = [v for v in views if v.open and v.d <= POWER_NEAR and abs(v.b) < 45.0]
            if opened:
                opp = min(opened, key=lambda v: v.d)
        # See CASTER_FIRST: one kill ends both.
        going = _who_called(views, float(ppos[2]), caster_off) if CASTER_FIRST else None
        if not (opp.frac <= NEARLY_DEAD and opp.d <= opp.reach.ours + LUNGE) and isinstance(
                hp, (int, float)) and (need := _at_friend(obs, views, hp / max_hp, engaged, caster_off)) and (
                going is None or bestiary.lasts(need.base) is None):
            going = need
        if going is not None:
            opp = going
            caster_run = 0 if opp.d <= opp.reach.ours + LUNGE else caster_run + max(1, frames - caster_t)
            if caster_run > CASTER_RUN:
                caster_off.add(opp.ref)
        else:
            caster_run = 0
        caster_t = frames
        if (SUMMON_SHED and eng is not None and not shed_tried and not combat.kite_nested
                and not (going is not None and isinstance(hp, (int, float)) and hp >= 0.5 * max_hp)):
            shed = _summon_to_shed(session, obs, views)
            if shed is not None:
                shed_tried = True
                door = _shed_door(session, obs, eng)
                if door:
                    sv, left = shed
                    info: dict[str, Any] = {"summon": sv.ref, "left": round(left, 1)}
                    crossed = _kite_cross(session, door, done, counts, info, None, True)
                    if crossed is not None:
                        crossed["summon_shed"] = info
                        if crossed.get("outcome") == "kited_away":
                            crossed["hint"] = (
                                # Summons can follow through a door (AI-361 doors.md: c32, c33 within 5 s).
                                f"The summoned {sv.ref} did not follow through in 15 s. It may still come; "
                                f"it had about {round(left)} s left when we crossed. Wait here, out of its "
                                "caster's sight, shield ready; fight whoever comes through alone.")
                        return crossed
                    obs = session.cur  # the crossing failed: fight on here
        engaged = opp.ref
        zap, bolt = (None, None) if silenced else (
            _fitting(hurts, "touch", opp.base), _fitting(hurts, "far", opp.base))
        # Blows that a shield stops or a step back avoids. Against magic at arm's length neither pays: over
        # seven fights with ghosts she stood 403 looks behind her shield and lost what she lost without it.
        melee_threats = sorted((v for v in views if v.melee_threat and not v.magic_blow), key=lambda v: v.d)
        cast_threats = [v for v in views if v.cast_threat]
        shooters = (STRAT_RANGED_MAGIC, STRAT_RANGED_WEAPON)  # casters and archers out-range a sword
        seeing = [v for v in views if v.strat in shooters and v.los == 1
                  and v.d > v.reach.melee_max + 60.0]
        hidden = not seeing and any(v.strat in shooters and v.los == 0 for v in views)
        # An archer drawing on us: a raised shield takes arrows too (Actor.cpp blockMult applies to arrows).
        drawing = [v for v in views if v.act in ACT_BOW and v.aimed_at_us and v.d > 250.0]
        if seeing:
            ambush_frames = min(ambush_frames, AMBUSH_FRAMES // 2)
        casters = [v for v in views if v.ranged and v is not opp]
        # Close to a foe that is not casting: a sidestep would only open us to its blade.
        in_melee = any(v.d < v.reach.melee_max + 20.0 and not v.cast_threat for v in views)
        mid_swing = our_act in (ACT_ATTACK, ACT_FOLLOW)
        # An archer is run down all the same: it backs off while she stands (sig_p48).
        off_hand = casting and opp.strat != STRAT_RANGED_WEAPON
        face = opp
        if melee_threats and not mid_swing and not (opp.open and opp.d <= opp.reach.ours + 25.0):
            face = melee_threats[0]  # a blow is coming from it: the shield must face it
        aim_good = abs(face.b) < AIM_OK
        # Draw one away (see DRAW): a second foe has committed while we fight the nearest.
        lead = min(views, key=lambda v: v.d)
        second = [v for v in views if v is not lead and (v.d < DRAW_NEAR or (v.los and v.d < DRAW_SECOND_D))]
        # Only with the nearest in melee with us, and not one about to die (sig_p59/p60 t41-140: drawing from
        # Scamps that keep 300-760 off and cast handed them free bolts; one at 25 health was left unfinished.
        # sig_p63 seq 130-208: a Scamp hovering at 225-260 kept starting draws; a blade in the fight is
        # within its reach).
        lead_low = lead.hp is not None and lead.hp <= max(FINISH_HP, FINISH_STRIKES * lead.reach.per_strike)
        lead_fights = lead.d < min(DRAW_LEAD_D, lead.reach.theirs + 40.0) and not lead_low
        nearly_dead = lead.d < DRAW_LEAD_D and lead_low
        if draw_route and (not second or lead.d > DRAW_LEAD_D + 150.0 or nearly_dead):
            draw_route = []  # separated, it stopped following, or it is ours to finish: fight
            draw_legs += 1
        if DRAW_FRESH and draw_route:
            # Check the point we walk to next, not one we already stand on. Pruned only after the check, the
            # route would walk a tick toward an unchecked second point (Codex review; a synthetic case, not
            # seen in c51, which was still 289 short of its first point at seq 325).
            while draw_route and _xy(draw_route[0], ppos) < DRAW_ARRIVE:
                draw_route.pop(0)
                if not draw_route:
                    draw_legs += 1
            if not draw_route:
                pass
            elif frames - draw_seen_t > DRAW_STALE:
                draw_route = []  # planned from where we stood long ago: plan again from here
                draw_legs += 1
            elif _draw_into_second(draw_route, ppos, second):
                draw_route, draw_fail_t = [], frames  # backing off would take us toward the other one
                draw_legs += 1
        cell_draws = combat.draws
        cell_key = str(obs.get("cell_id"))
        if (
            drawing_on and second and lead_fights and not draw_route and draw_legs < DRAW_LEGS and not dying
            and frames - draw_fail_t > DRAW_RETRY and cell_draws.get(cell_key, 0) < DRAW_CELL_MAX
        ):
            draw_route = _retreat_route(session, obs, eng)
            draw_still, draw_seen_t = 0, frames
            if DRAW_FRESH and _draw_into_second(draw_route, ppos, second):
                draw_route = []
            if draw_route:
                cell_draws[cell_key] = cell_draws.get(cell_key, 0) + 1
            else:
                draw_fail_t = frames
        while draw_route and _xy(draw_route[0], ppos) < DRAW_ARRIVE:
            draw_route.pop(0)
            if not draw_route:
                draw_legs += 1
        while lure_route and _xy(lure_route[0], ppos) < DRAW_ARRIVE:
            lure_route.pop(0)
        if lure_route and (lead.d < LURE_END_D or lured > LURE_FRAMES or lure_still > DRAW_STUCK):
            lure_route = []  # it came to us, or it will not: fight
        if lured and not lure_route and anchor is not None and not lure_landed:
            # Fight where the lure brought it, not back at the old anchor by the others (sig_c18 t3448-3670:
            # the hold walked us from [3222,1115] back to [1925,1213] and the idle guard joined).
            anchor, lure_landed = list(ppos), True
        for ref_o, pos_o in _alert_others(obs, opp.ref).items():
            kite_first.setdefault(ref_o, pos_o)
        # See KITE: plan a way back to cleared ground while the fight would wake others.
        if not kite_off and not lure_route and door_hold is None:
            kite_others = _kite_others(obs, ppos, opp.ref, memory, getattr(session, "name_of", None))
            # On us, back off only while another is near enough to join (see KITE_CONTACT).
            on_us = opp.d < opp.reach.theirs + 30.0 and (
                not KITE_CONTACT or min((_d3(ppos, o) for o in kite_others), default=math.inf) >= KITE_CLEAR)
            if own_fight and _lasting_other(obs, ppos, own_fight, memory, getattr(session, "name_of", None)):
                own_fight = ""  # see KITE_OWN_SUMMON: judge it afresh, even once that foe has gone
            if not kite_others or on_us or opp.e.get("hostile") != 1:
                pass  # nobody to separate from, it is on us, or it is not coming for us: fight
            elif KITE_OWN_SUMMON and not kite_route and kite_end != "entry" and _own_summons_only(
                    obs, ppos, opp, memory, getattr(session, "name_of", None), latched=own_fight == opp.ref):
                own_fight = opp.ref  # see KITE_OWN_SUMMON: fight it, also once it steps out of range or sight
                kite_info["own_summon"] = kite_info.get("own_summon", 0) + 1
            elif not kite_route and kite_end != "entry" and frames - kite_t > KITE_REPLAN:
                # (At the door the plan is done: a replan there dropped "entry", sig_bait7b seq 221.)
                kite_t = frames
                kite_route, kite_end = _kite_route(session, obs, ppos, kite_others)
                if kite_route:
                    kite_info.setdefault("plans", 0)
                    kite_info["plans"] += 1
                    kite_info["end"] = kite_end
            if kited > KITE_FRAMES:
                kite_off, kite_route = True, []
            if KITE_FUTILE and kite_route and opp.d < opp.reach.theirs + 30.0:
                nearest = min((_d3(ppos, o) for o in kite_others), default=math.inf)
                if kite_shed0 is None:
                    kite_shed0 = nearest
                elif kite_contact >= KITE_FUTILE_FRAMES and nearest < kite_shed0 + KITE_SHED_GAIN:
                    kite_off, kite_route, kite_end = True, [], ""  # it sheds nobody: fight the one on us
                    kite_info["futile"] = round(nearest)
        # Commit to a swing or a cast only when no other foe can strike us during it (rh22: 59 of 80 HP lost
        # in our own swings came from the second Caitiff).
        others_clear = not CLEAR or all(
            v is opp or v.magic_only or v.d > v.reach.theirs + 60.0 or v.act in (ACT_RECOIL, ACT_STAGGER)
            for v in views
        )

        def alone_before_her(foe: str = opp.ref, now: dict[str, Any] = obs) -> bool:
            return not companions.in_the_way(session, now, foe, heavy=True)

        tick = TICK if min(v.d for v in views) < 600 else FAR_TICK
        lines: list[str] = []
        aim_z = float(face.e["pos"][2]) + bodies.middle(session, face.e, AIM_RISE.get(face.type, 50.0))
        fpos = face.e["pos"]
        flat = max(math.hypot(float(fpos[0]) - float(ppos[0]), float(fpos[1]) - float(ppos[1])), 1.0)
        want_p = max(bodies.LOOK_UP, min(
            bodies.LOOK_DOWN, math.degrees(math.atan2(float(ppos[2]) + EYE_HEIGHT - aim_z, flat))))
        dp = want_p - (P.pitch_deg_of(obs) or 0.0)
        dx, dy = P.look_counts(max(-60.0, min(60.0, face.b)), max(-30.0, min(30.0, dp)))
        mlines, n = skills._mouse_lines(dx, dy)
        lines += mlines
        tick = max(tick, n)
        ledges = _ledges(grid, ppos, yaw) if LEDGE else frozenset()
        # Forward is refused on the way in (below). A blow and a chase step need it, but not over the edge
        # after a foe that is out of reach or down there.
        on_way = ((ledges - {"forward"})
                  | (_shaft_keys(obs, ppos, yaw) if SHAFT_GUARD else frozenset())
                  | (_rim_keys(obs, ppos, yaw) if RIM_GUARD else frozenset())
                  | (_edge_keys(grid, ppos, yaw)
                     if EDGE_GUARD and P.parse_hex_id(obs.get("cell_id")) in EDGE_CELLS else frozenset()))
        hold = _Keys(lines, tick, on_way | ledges if _over_the_edge(ledges, opp, ppos) else on_way)
        # Stay on a caster instead of stepping back (see PRESS): a step back hands it the range it casts from.
        press = PRESS and (opp.reach.casts >= 1 or opp.strat == 4) and opp.d < 600.0

        if door_hold is not None:  # see DOOR_HOLD
            reached = any(v.d < v.reach.theirs + 30.0 for v in views)
            pelted = (HOLD_PELTED and not reached and not door_cover
                      and lost_total - hold_lost0 >= HOLD_PELT_LOSS)
            if pelted:
                hold_pelted = round(lost_total - hold_lost0, 1)
            if (reached or pelted or str(obs.get("cell_id")) != hold_spot.get("cell")
                    or hold_spot.get("held", 0) >= DOOR_HOLD_FRAMES):
                if combat.door_hold is hold_spot:
                    combat.door_hold = None  # spent: this spot holds no more
                if tether is door_hold:
                    tether = saved_tether
                door_hold = None
                if veto_door and not reached and str(obs.get("cell_id")) == hold_spot.get("cell"):
                    # See VETO_HOLD: nobody came. Walking in to them was the c53 death; the model decides.
                    near = sorted(round(v.d) for v in views)
                    hint = (f"You held door {veto_door} and none of them came: they stay together "
                            f"{near[0] if near else '?'}+ away and cast. Walking in means fighting them "
                            "at once in their sight. Go through the door to leave them, or wait out of "
                            "their sight for one to come alone.")
                    if (CROSS_PELTED and hold_pelted is not None and not combat.kite_nested
                            and _other_cell_door(session, obs, veto_door)):
                        # See CROSS_PELTED: through it, out of their sight; fight whoever follows, alone.
                        kite_info["cross_pelted"] = hold_pelted
                        crossed = _kite_cross(session, veto_door, done, counts, kite_info, opp.ref, True)
                        if crossed is not None:
                            return crossed
                        obs = session.cur  # the crossing failed: the model decides, as before
                    if hold_pelted is not None:
                        hint = (f"At door {veto_door} they cast at you from {near[0] if near else '?'}+ "
                                f"away and will not come; {hold_pelted:g} health lost with no cover in "
                                "reach of the door. Go through it to break their sight, or wait out of "
                                "their sight for one to come alone.")
                    return done(
                        "held_door", door=veto_door, held=hold_spot.get("held", 0), foes_at=near[:5],
                        **({"pelted": hold_pelted} if hold_pelted is not None else {}), hint=hint)
        if door_hold is not None:
            ground_far = [v for v in views if v.d > DOOR_HOLD_D
                          and abs(float(v.e["pos"][2]) - float(ppos[2])) < DOOR_HOLD_DZ]
            far_refs = {v.ref for v in ground_far}
            ground_idle = [
                e for e in obs.get("nearby") or []
                # An unaware one reads hostile 0 (sig_bait5a FF00208F): the kind of a foe we have met counts.
                if e.get("ft") in (35, 36) and not e.get("dead")
                and (e.get("hostile") == 1 or (e.get("base") and str(e["base"]) in memory))
                and isinstance(e.get("pos"), list) and len(e["pos"]) >= 3
                and P.fmt_id(P.parse_hex_id(e.get("ref"))) not in far_refs
                and abs(float(e["pos"][2]) - float(ppos[2])) < DOOR_HOLD_DZ
                and _d3(ppos, e["pos"]) < DOOR_IDLE_R
                and e.get("act", ACT_NONE) in (ACT_NONE, 0, None)  # idle: not yet coming for us
            ]
            # See VETO_HOLD: the veto already found a second alert foe. sig_c57 seq 5801-5804: the hold lasted
            # 3 ticks, then hide/close_in walked in to both Scamps (176 -> 36), the second likely just over
            # DOOR_HOLD_DZ. A vetoed door is held while the one we lead stays far.
            # See VETO_STICKY: a vetoed door is held whatever height they stand at.
            if (len(ground_far) >= 2 or (ground_far and ground_idle)
                    or (veto_door and (ground_far or VETO_STICKY))):
                if tether is not door_hold:
                    saved_tether = tether
                tether, tether_idle = door_hold, 0
            elif tether is door_hold:
                tether = saved_tether
        # Tether (see TETHER_R): it lapses after TETHER_FRAMES with nothing in reach.
        if tether is not None:
            if any(v.d < v.reach.theirs + 30.0 for v in views):
                tether_idle = 0
            if tether_idle >= TETHER_FRAMES:
                tether = None
        # c11: deliberate backsteps away from the staging point began the fall off the ramp.
        off_tether = tether is not None and _xy(tether, ppos) > TETHER_R and abs(
            P.bearing_deg(ppos, yaw, tether)) < 90.0

        def back(
            press: bool = press, opp: _View = opp, hold: _Keys = hold, off_tether: bool = off_tether
        ) -> None:
            if press and opp.d > PRESS_MIN:
                if opp.d > PRESS_D:
                    hold("forward")
                return
            if off_tether:
                return
            hold("back")

        button = hold.button
        struck_at = SECOND_STRIKES and any(
            v is not opp and v.d < v.reach.theirs + 10.0 for v in melee_threats)
        staying = tether is None and not struck_at and stay_with(opp, faced=face is opp, hp=hp, bites=bites)

        def close_on(opp: _View = opp, hold: _Keys = hold) -> None:
            if opp.d > opp.reach.ours - BLOW_IN:
                hold("forward")
                if opp.d > opp.reach.ours:
                    hold("run")

        lineup: str | None = None  # strafe key that lines the foes up in front of the shield
        funnel = False  # a second blade off our shield: back off so both come at us down one line
        side = [v for v in views if v is not face and v.d < 350.0 and abs(P.wrap180(v.b - face.b)) > HIT_CONE]
        if FUNNEL and side and face.d < 350.0:
            # Two at once, one off our shield (rh15: 65-80 degrees off, every blow landed in full; sig_p5:
            # the second Caitiff 70-145 degrees off, behind us). Step away from both together, so that
            # they come at us from one side and the shield covers the line.
            # Casters count too: a Caitiff casts touch spells and fights with its blade.
            if FUNNEL_MODE == "old":
                side = [v for v in side if not v.ranged]
            near2 = [face, *side]
            ex = -sum(math.sin(math.radians(v.b)) for v in near2)
            ey = -sum(math.cos(math.radians(v.b)) for v in near2)
            norm = math.hypot(ex, ey) or 1.0
            ex, ey = ex / norm, ey / norm
            if ex > 0.38:
                lineup = "right"
            elif ex < -0.38:
                lineup = "left"
            funnel = ey < -0.38  # back off
            if FUNNEL_MODE == "old":
                if side:
                    gap = P.wrap180(min(side, key=lambda v: v.d).b - face.b)
                    lineup, funnel = ("left" if gap > 0 else "right"), True
                else:
                    lineup, funnel = None, False
        elif casters and opp.d < 260.0:
            # Body-block: keep the melee opponent between us and a caster behind it.
            c = min(casters, key=lambda v: v.d)
            gap = P.wrap180(c.b - opp.b)
            if abs(gap) > 12.0:
                lineup = "left" if gap > 0 else "right"
        if tether is not None:
            lineup = None  # no strafing toward the lip
        aside: str | None = None  # see CORNER
        if CORNER:
            _footing(footing, ppos, *(v.e["pos"] for v in views))
            if (lineup is None and not funnel and tether is None and face.d < CORNER_NEAR
                    and our_act not in (ACT_RECOIL, ACT_STAGGER)):
                aside = _way_round(grid, footing.values(), ppos, face.e["pos"],
                                   {k for k, t in aside_shut.items() if frames < t} | set(ledges))
            if aside:
                cornered += 1
                strafe = -1 if aside == "left" else 1
                aside_still = aside_still + tick if moved < 1.0 else 0
                if aside_still > CORNER_STILL:
                    aside_shut[aside], aside_still, aside = frames + CORNER_SHUT, 0, None
        hunted = any(v.ranged and v.los and v.d < 1500.0 for v in views)  # holding only gets us shot
        hide_cycles = combat.hide_cycles  # see HIDE_CYCLES
        if opp.d < opp.reach.theirs + 60.0 and last_kind in ("ambush", "hide"):
            hide_cycles.pop(opp.ref, None)  # it came to us: hiding works on this one
            if last_kind == "ambush":
                opp.reach.waits.append(True)
        last_one = LAST_HIT and _finishable(opp, landed_dmg.get(id(opp.reach), []))
        # AI-364: a lone weak shooter is run down (chores.charge). Hiding from one only gives it more shots.
        run_down = opp.ref in getattr(session, "_run_down", ())
        # An archer does not come round the corner: in 27 waits of two seconds and more it did twice, while a
        # caster did in nine of 38 (life_01_018 stood behind a post for 24 of 33 seconds with two bowmen).
        # One who summons sends another creature round the corner instead of coming: rt_shara_46 (327 health)
        # hid from a Necromancer (70) and fought seven of them (AI-691).
        hide_ok = (HIDE and hide_cycles.get(opp.ref, 0) < HIDE_CYCLES and not last_one and not run_down
                   and not bestiary.summons(opp.base)
                   and not kinds.in_vain(opp.reach, HIDE_KIND)
                   and opp.strat != STRAT_RANGED_WEAPON and not shared)
        # See SUMMON_WAIT: a strong summon, not on us yet, with time left.
        summon_hold: tuple[_View, float] | None = None
        if SUMMON_WAIT and going is None:
            for v in views:
                left = navguide.summon_left(session, obs, v.e)
                strong = max(float(v.e.get("hp_base") or 0.0), v.hp or 0.0) >= SUMMON_WAIT_HP
                if (left is not None and 0.5 < left <= SUMMON_WAIT_MOST and strong and v.d > SUMMON_ENGAGED_D
                        and v.act != ACT_ATTACK and not _attacked_us(session, attackers, v.ref)):
                    summon_hold = (v, left)
                    break

        kind: str
        shield_want = False
        strike_cls: str | None = None
        # Heal (see MEND): when hurt, or before regeneration would be wasted at full magicka. A foe that
        # recoils or staggers cannot strike before the cast lands. Reach is the typical blow, not the
        # longest one ever booked (Reach.theirs only grows: one misread hit shut the window, sig_p13).
        peak_mp = max(float(getattr(session, "_mp_peak", 0.0) or 0.0), float(mp_now or 0.0))
        session._mp_peak = peak_mp
        hurt = isinstance(hp, (int, float)) and (
            hp < MEND_BELOW * max_hp
            or (max_hp - hp >= MEND_DEFICIT and mp_now is not None and mp_now >= MEND_FULL * peak_mp)
        )
        # See HEALER: strike on instead.
        race = isinstance(hp, (int, float)) and hp >= HEALER_MEND * max_hp and healed.get(
            opp.ref, 0.0) >= HEALER * (opp.e.get("hp_base") or math.inf)
        low = low and not race
        # See MEND_SAFE: no foe can reach us before the cast lands.
        step_frames = max(1, int(obs.get("frames_run") or tick))
        prev_d = (prev or {}).get("dist") or {}
        safe_rest = bool(
            MEND_SAFE and isinstance(hp, (int, float)) and max_hp - hp >= MEND_SAFE_MISSING
            and mp_now is not None and mp_now >= MEND_SAFE_CASTS * mend_cost
            and len([v for v in views if v.d < 1500.0]) <= 1
            and all(
                v.d > MEND_SAFE_D and v.d - MEND_CAST_FRAMES * max(
                    0.0, (prev_d.get(v.ref, v.d) - v.d) / step_frames) > v.reach.theirs + 20.0
                for v in views)
        )
        hp_frac_low = isinstance(hp, (int, float)) and hp < MEND_URGENT * max_hp
        dire = isinstance(hp, (int, float)) and hp < MEND_DIRE * max_hp
        big = bool(big_heal and mend_spell and mp_now is not None and mp_now >= big_heal["cost"] and (
            hp_frac_low or strong_first(hp, max_hp, mp_now, big_heal, mend_big)))
        # The small heal gives less than a blow is worth: strike on. Not near death, where she does not strike
        # either, nor while nobody can reach her. The strong one is never put off (see combat/healing.py).
        if mend_spell and hurt and not (big or safe_rest or dire) and outweighed(
                small_gain, opp.reach.per_strike, max(0.0, dealt_total - regrown), lost_total):
            blow_first += 1
            race, low = True, False
        hurt = (hurt or safe_rest) and not race
        # Only a kill window now: it recoils or staggers within our reach. sig_p55 seq 2171-2433: Scamp 206C
        # at 6-30 health kept 200-300 off for 260 ticks; refusing every heal while it lived took us 67 -> 0.
        finish_now = bool(
            FINISH_FIRST and not dire and opp.hp is not None
            and opp.act in (ACT_RECOIL, ACT_STAGGER) and opp.d <= opp.reach.ours + 25.0
            and opp.hp <= max(FINISH_HP, FINISH_STRIKES * opp.reach.per_strike)
        )
        mend_ready = bool(
            mend_spell and others_clear and hurt
            and mp_now is not None and mp_now >= mend_cost and frames - mend_t > MEND_GAP
            and not melee_threats
            and all(v.d > min(v.reach.theirs, MEND_REACH) + 20.0
                    or v.act in (ACT_BLOCK, ACT_RECOIL, ACT_STAGGER) for v in views)
            # A cast holds us about 1.5 s. Not while an archer draws on us in sight (sig_p20: 17 heals against
            # Scout 3478, 0 dealt for 87.6 lost; each stopped the chase), nor with a blade that is mid-attack
            # close enough to step in (28 heals into a follow-through: 13 caught, 3.3 HP each).
            # Below half health a heal (8) outweighs an arrow (about 4) from an archer kept at a distance
            # (sig_p33: Scout 3478 drew on us 790 away while a Scamp clawed us from 19.5 to 0).
            and not any(v.los and (not hp_frac_low or v.d < MEND_ARCHER_D) for v in drawing)
            # Nor with an archer in sight at all, unless below half health: between its shots the cast still
            # stops the chase (sig_p20 and sig_p25 against Scout 3478: 17 and 7 heals, 0 dealt).
            and (hp_frac_low or not any(
                v.strat == 2 and v.los and v.d < 1500.0 for v in views))
            and not (RECOIL_ONLY and any(
                v.act in (ACT_ATTACK, ACT_FOLLOW) and not v.ranged and v.d < v.reach.theirs + 150.0
                for v in views))
            and not (MEND_CLOSING and isinstance(hp, (int, float)) and hp >= MEND_CLOSING_FLOOR * max_hp
                     and any(v.act == ACT_FOLLOW and v.d < v.reach.theirs + MEND_CLOSING_SLACK
                             for v in views))
            and not (ARCHER_CHASE and opp.strat == STRAT_RANGED_WEAPON and opp.los
                     and opp.d < MEND_CHASE_D and isinstance(hp, (int, float))
                     and hp >= MEND_CHASE_FLOOR * max_hp)
            and not finish_now
            # Nor into a spell being wound up at us: the bolt lands either way (no shield or sidestep stops
            # it in plate), so heal just after the release instead (c06, c13-c21: 9 heals begun mid-cast
            # netted -1.7 each, 41 just after a release +2.2).
            and (dire or not cast_threats)
            and not (FINISH_FIRST and any(
                v.act == ACT_ATTACK and not v.ranged
                and v.d < min(v.reach.theirs + 60.0, MEND_SWING_REACH) for v in views))
        )
        # It holds her as long as a heal does. A blow meanwhile costs less than a day's power is worth.
        boost_ready = bool(
            boost and boost_t is None and not silenced and others_clear and not melee_threats
            and not cast_threats and not drawing and frames - mend_t > MEND_GAP
            and all(v.d > v.reach.theirs + 20.0 or v.act in (ACT_RECOIL, ACT_STAGGER) for v in views)
            and not (opp.hp is not None and opp.hp <= 2 * opp.reach.per_strike and len(views) == 1)
            and powers.worth_it([(v.hp, v.d) for v in views], margin)
        )
        if big and hp_frac_low and not mend_ready and not race:
            close = [v for v in views if v.d < min(v.reach.theirs, MEND_REACH) + 120.0]
            mend_ready = bool(
                others_clear and frames - mend_t > MEND_GAP and close and not cast_threats and not drawing
                and heal_pressed(big_heal["gain"], bites, len(close))
                and not any(v.act == ACT_ATTACK for v in close)
                and not (opp.hp is not None and opp.hp <= opp.reach.per_strike)  # one blow ends it
            )
        heal_id, heal_name = (big_heal["id"], big_heal["name"]) if big else (mend_spell, mend_name)
        mend_urgent = mend_ready and isinstance(hp, (int, float)) and hp < MEND_URGENT * max_hp
        finish_dire = not dire or (LAST_DIRE and not mend_ready)  # see LAST_DIRE
        window = opp.act in (ACT_RECOIL, ACT_STAGGER) and opp.d <= opp.reach.ours + 25.0
        if window and not was_window:
            windows += 1
            race_window = False
        was_window = window
        if (MEND_RACE and mend_urgent and window and not dire and windows >= MEND_RACE_MIN
                and lost_total / windows > HEAL_PER):
            mend_urgent = mend_ready = False  # see MEND_RACE: the window is for the blow, not the heal
            if not race_window:
                race_struck += 1  # windows taken from the heal, not ticks (Codex, group 16 audit)
            race_window = True
        if (POISON and smear_fails < 2 and frames - smear_t > POISON_GAP and opp.d < POISON_NEAR
                and not getattr(session, "_practice_fight", False)
                and (vial := poisons.ready(session, obs, opp.e.get("base"), opp.hp))):
            smear_t = frames
            name, d_steps, d_frames = poisons.smear(session, vial)
            counts["steps"] = counts.get("steps", 0) + d_steps
            counts["frames"] = counts.get("frames", 0) + d_frames
            if name:
                smeared.append(name)
                smear_fails = 0
            else:
                smear_fails += 1
            obs = session.cur
            if _dead_now(obs):
                return done("hp_low", dead=True)
        if (now_held := immunity.in_hand(obs)) != held:
            if not now_held:
                lost, unarmed_t, unarmed_n = held, frames, 0
            held = now_held
        if not held and unarmed_n < UNARMED_TRIES and frames >= unarmed_t and (
                obs.get("possessions") or {}).get("items_complete"):
            unarmed_t, unarmed_n = frames + UNARMED_AGAIN, unarmed_n + 1
            left_over = immunity.spare(session, opp.e.get("base"), lost)
            if left_over or lost:
                name, d_steps, d_frames = immunity.another(session, opp.e.get("base"), lost)
                counts["steps"] = counts.get("steps", 0) + d_steps
                counts["frames"] = counts.get("frames", 0) + d_frames
                obs = session.cur
                if _dead_now(obs):
                    return done("hp_low", dead=True)
                if name:
                    drew.append(name)
                    held = immunity.in_hand(obs)
                elif not left_over and (opp.hp is None or opp.hp > LAST_HP):
                    if disarmed.weapon(session):
                        return done("disarmed", hint=DISARMED)
                    return done("weapon_broke", hint=BROKE)
        if (shed_tries < SHED_TRIES and not getattr(session, "_practice_fight", False)
                and ballast.over(obs) > 0.0):
            shed_tries += 1
            names, d_steps, d_frames = ballast.put_down(session)
            laid_down += names
            counts["steps"] = counts.get("steps", 0) + d_steps
            counts["frames"] = counts.get("frames", 0) + d_frames
            obs = session.cur
            if _dead_now(obs):
                return done("hp_low", dead=True)
        if DRINK and potions:
            # A potion is drunk with the game paused: no window is needed. Magicka for heals once the
            # heals run dry; fatigue before the block, the blow and power attacks fade with it.
            fat_now = obs.get("fatigue")
            want_drink = None
            if (
                mend_spell and hurt and mp_now is not None and mp_now < mend_cost
                and potions.get("Restore Magicka", 0) > 0
            ):
                want_drink = "Restore Magicka"
            elif (
                isinstance(fat_now, (int, float)) and potions.get("Restore Fatigue", 0) > 0
                and fat_now < DRINK_FATIGUE * _full_fatigue(session, obs)
            ):
                want_drink = "Restore Fatigue"
            if want_drink and frames - drink_t.get(want_drink, -10**9) > DRINK_GAP:
                drink_t[want_drink] = frames
                name, d_steps, d_frames = combat_magic.drink(session, want_drink)
                counts["steps"] = counts.get("steps", 0) + d_steps
                counts["frames"] = counts.get("frames", 0) + d_frames
                if name:
                    drinks.append(name)
                    potions[want_drink] -= 1
                else:
                    potions[want_drink] = 0
                obs = session.cur
                if _dead_now(obs):
                    return done("hp_low", dead=True)
        if health_potions and isinstance(hp, (int, float)) and 0 < hp < DRINK_AT_RISK * max_hp:
            healing = [(end, rate) for end, rate in healing if end > frames]
            coming = sum((end - frames) * rate for end, rate in healing)
            near_death = hp < DRINK_NEAR_DEATH * max_hp and hp + coming < DRINK_CLEAR * max_hp
            doomed = margin is not None and margin + coming < 0.0
            if len(healing) < DRINK_MAX and frames >= drink_full and (near_death or doomed):
                # See DRINK_HEALTH. The game is paused, so this needs no opening either.
                drunk, d_steps, d_frames = combat_magic.drink_health(session)
                counts["steps"] = counts.get("steps", 0) + d_steps
                counts["frames"] = counts.get("frames", 0) + d_frames
                if drunk:
                    lasts = max(1.0, drunk["seconds"]) * P.SHIM_FPS
                    healing.append((frames + lasts, drunk["total"] / lasts))
                    drinks.append(drunk["name"])
                    drunk_health += drunk["total"]
                    health_potions = len(combat_magic.healing_potions(session, session.cur))
                elif combat_magic.full(session):
                    drink_full = frames + d_frames + DRINK_FULL
                else:
                    drink_fails += 1
                    if drink_fails >= DRINK_FAILS:
                        health_potions = 0  # the menu gives none: do not open it again this fight
                obs = session.cur
                if _dead_now(obs):
                    return done("hp_low", dead=True)
        if taps >= DEAD_TAPS and rearms < REARMS:
            # A Clannfear with 3 health left struck rt_shara_40 out of her own blow. After that 48 taps in a
            # row did nothing, and it killed her in the meantime (AI-660).
            obs = _rearm(session, shield_held)
            steps, frames = steps + 2, frames + REARM_FRAMES
            shield_held, taps, rearms = False, 0, rearms + 1
            if _dead_now(obs):
                return done("hp_low", dead=True)
        if our_act in (ACT_RECOIL, ACT_STAGGER):
            # We are knocked off balance: no input lands until it ends (0 of 38 strikes in rh3/rh4/k4), and
            # we cannot block. Back out of its reach instead of standing in its swing.
            kind = "recover"
            threat = min(views, key=lambda v: v.d)
            if threat.d < threat.reach.theirs + 40.0:
                back()
            idle_frames = 0
        elif off_hand:
            kind = "casting"
            close = min(views, key=lambda v: v.d - v.reach.theirs)
            way = while_casting(close.d, close.reach.theirs, opp.d, opp.reach.theirs, frames - mend_t)
            if way == "back" and not off_tether:
                hold("back")
                hold("run")
            elif way == "forward" and tether is None:
                hold("forward")
                hold("run")
            if lineup or aside:
                hold(lineup or aside)
            idle_frames = 0
        elif mid_swing:
            # Committed to a blow: keep facing, and stay with the foe until it has come down. Then step back
            # out of a blow we cannot block.
            kind = "swing_follow"
            if (staying and (our_act == ACT_ATTACK or frames - held_t < HELD_BLOW)
                    and not run_with(opp, arm, faced=face is opp, clear=others_clear)):
                close_on()
            elif melee_threats and melee_threats[0].d < melee_threats[0].reach.theirs + 10.0:
                back()
            elif run_with(opp, arm, faced=face is opp, clear=others_clear):
                hold("forward")
                hold("run")
            elif (STEP_OUT and our_act == ACT_FOLLOW and opp.act in (ACT_NONE, ACT_ATTACK, ACT_FOLLOW)
                    and not opp.magic_only and opp.strat != STRAT_RANGED_WEAPON
                    and opp.d < opp.reach.theirs + 10.0):
                back()
            elif opp.d > opp.reach.ours - 10.0 and not melee_threats:
                hold("forward")
                if ((ARCHER_CHASE and opp.strat == STRAT_RANGED_WEAPON) or last_one) and (
                        opp.d > opp.reach.ours + 60.0):
                    hold("run")  # a cast or a missed blow must not let a backing archer open the gap
            if lineup or aside:
                hold(lineup or aside)
        elif not mend_urgent and opp.d <= opp.reach.ours + LUNGE and (
                beside := companions.in_the_way(session, obs, opp.ref, tired=friend_t > FRIEND_MOST)):
            # A friend is where the blow would go: round to a clear line, behind the shield. One way until it
            # is clear: rt_life_15 changed sides at each look, 811 units of steps for 71 of ground, and lost
            # more health at that than at anything else.
            kind = "friend_near"
            shield_want = True
            friend_side = friend_side or beside
            friend_still = friend_still + tick if moved < 2.0 else 0
            if friend_still > FRIEND_STILL:
                friend_side, friend_still = -friend_side, 0
            friend_t += tick
            hold("right" if friend_side > 0 else "left")
            idle_frames = 0
        elif (
            last_one and finish_dire and opp.d <= opp.reach.ours + 25.0 and abs(opp.b) < HIT_CONE - 4
            and face is opp and others_clear and (opp.act != ACT_BLOCK or opp.ferr >= HIT_CONE + 4.0)
        ):
            # See LAST_HIT: one tap ends it, whatever it is doing.
            kind = "last_hit"
            button(LMB, 1, min(tick, 7))
            if opp.d > opp.reach.ours - 15.0:
                hold("forward")
            swings += 1
            swing_ref, swing_hp = opp.ref, opp.hp
            idle_frames = 0
        elif (
            last_one and finish_dire and bolt is not None and opp.los == 1
            and opp.reach.ours + 25.0 < opp.d <= BOLT_D and opp.hp <= BOLT_SHARE * bolt["hit"]
            and face is opp and aim_good and not melee_threats
            and mp_now is not None and mp_now >= bolt_cost and frames - bolt_t > MEND_GAP
            and _select_spell(session, obs, bolt["id"], bolt["name"], counts)
        ):
            # See LAST_HIT: out of reach and in sight, a bolt finishes it before it gets away.
            kind = "bolt"
            hold("cast", 0, 3)
            bolts += 1
            bolt_t, bolt_mp = frames, mp_now
            idle_frames = 0
        elif boost_ready and _select_spell(session, obs, boost["id"], boost["name"], counts, power=True):
            kind = "power_up"
            hold("cast", 0, 3)
            boost_t = mend_t = frames
            if opp.d < opp.reach.theirs + 120.0:
                hold("back")
            idle_frames = 0
        elif mend_urgent and _select_spell(session, obs, heal_id, heal_name, counts):
            # Below half health a recoil window buys a heal before it buys a blow (sig_p13: 165 -> 27 HP
            # against one Caitiff without a single heal attempt; every window went to the sword).
            kind = "mend"
            mends += 1
            mend_t, mend_mp = frames, mp_now
            mend_big = big
            hold("cast", 0, 3)
            if opp.d < min(opp.reach.theirs, MEND_REACH) + 120.0:
                hold("back")
            idle_frames = 0
        elif (
            opp.open and opp.d <= opp.reach.ours + opp.reach.slack and abs(opp.b) < HIT_CONE - 4
            and face is opp and others_clear
            and not (opp.reach.blocker and opp.act == ACT_RECOIL and act_age.get(opp.ref, 0) > 1)
        ):
            # Its blow met the shield (recoil) or it is staggered: strike now.
            fat = obs.get("fatigue")
            bow = opp.bow_up
            power = (opp.act in (ACT_RECOIL, ACT_STAGGER) or bow) and isinstance(fat, (int, float))
            power = power and fat >= _power_floor(session, obs, sure=True) and (
                opp.d <= max(POWER_NEAR, opp.reach.ours - POWER_SHORT))
            # A blocker is out of its recoil and behind its shield before a power attack lands: tap it.
            power = power and (BLOCKER_POWER or not (opp.reach.blocker and opp.act == ACT_RECOIL))
            power = power and (bow or opp.reach.power_on_recoil()) and alone_before_her()
            if PUNISH_SMART:
                # A power attack commits us for about 1.3 s. A guard-raiser is behind its shield first, and
                # a second foe in reach gets free blows (ab34, 4 reps: Caitiff 38 HP lost with taps vs 70 with
                # power, two Runts 3 of 4 won vs 1). A lone creature that never blocks pays for it (Clannfear
                # 95 vs 134 and four timeouts with taps).
                crowded = any(v is not opp and v.d < v.reach.theirs + 150.0 for v in views)
                power = power and not opp.reach.blocker and not crowded
            if bow:
                # p44: against the kiting Scout every blow was an edge-of-reach lunge or power attack; 0 of 5
                # landed in its second duel. Its draw holds it still in reach.
                power = power and opp.reach.worth("power_bow")
                strike_cls = "power_bow" if power else "tap_bow"
            else:
                strike_cls = "power_recoil" if power else "tap_recoil"
            melee_ex = opp.reach.exchange(strike_cls) if LEDGER else 0.0
            if (
                star is not None and not getattr(session, "_star_used", False)
                and opp.d <= opp.reach.ours and float(opp.e.get("hp_base") or 0.0) >= STAR_HP
                and _select_spell(session, obs, star["id"], star["name"], counts, power=True)
            ):
                kind = "star"  # Star of the West: Absorb Fatigue 100 on touch, once a day
                strike_cls = None
                hold("cast", 0, 3)
                session._star_used = True
                star_cast.append({"ref": opp.ref, "frame": frames, "fhp": opp.hp})
            elif (
                zap is not None and mp_now is not None
                and mp_now >= zap_cost + (mend_cost if mend_spell else 0.0)  # keep one heal in hand
                and opp.d <= opp.reach.ours and opp.reach.worth("spell_open")
                and (not LEDGER or opp.reach.exchange("spell_open") >= ZAP_EDGE * melee_ex or (
                    # Magicka to spare and only a tap on offer: the spell's damage, not its exchange
                    # (sig_p55/p58 died to Scamps with 60-83 magicka unspent; c06: tap 3.5, Cold Touch 10).
                    ZAP_SURPLUS and strike_cls in ("tap_recoil", "tap_bow")
                    and mp_now >= zap_cost + 2.0 * (mend_cost if mend_spell else 0.0)))
                and _select_spell(session, obs, zap["id"], zap["name"], counts)
            ):
                kind = "zap"  # Cold Touch: 15 a cast against 3-5 a sword tap
                strike_cls = "spell_open"
                hold("cast", 0, 3)
                zaps += 1
                zap_t, zap_mp = frames, mp_now
            elif power:
                kind = "power"  # a held attack does about four times a tap; a recoil lasts about 0.9 s
                tick = max(tick, POWER_HOLD + 2)
                hold.tick = tick
                button(LMB, 1, POWER_HOLD + 1)
                held_t = frames
                if opp.d > opp.reach.ours - 30.0:
                    hold("forward")  # its recoil carries it back out of reach
            else:
                kind = "punish"
                button(LMB, 1, min(tick, 7))
                if run_with(opp, arm, faced=face is opp, clear=others_clear):
                    hold("forward")
                    hold("run")
                elif opp.d > opp.reach.ours - 15.0:
                    hold("forward")
            swings += 1
            swing_ref, swing_hp = opp.ref, opp.hp
            idle_frames = 0
        elif (
            arm < 1.0 and opp.open and opp.d <= opp.reach.ours + STEP_IN and face is opp and others_clear
            and abs(opp.b) < HIT_CONE - 4
        ):
            # Reeling back, out of a short weapon's reach: step in first, the blow comes next.
            kind = "step_in"
            hold("forward")
            hold("run")
            idle_frames = 0
        elif mend_ready and _select_spell(session, obs, heal_id, heal_name, counts):
            # Nothing can reach us before the cast lands: heal now rather than after the fight.
            kind = "mend"
            mends += 1
            mend_t, mend_mp = frames, mp_now
            mend_big = big
            hold("cast", 0, 3)
            if melee_threats or opp.d < opp.reach.theirs + 120.0:
                hold("back")
            idle_frames = 0
        elif (
            TRADE and opp.reach.blocker and melee_threats and melee_threats[0] is opp
            and opp.d <= POWER_NEAR
            and abs(opp.b) < HIT_CONE - 4 and isinstance(obs.get("fatigue"), (int, float))
            and obs["fatigue"] >= _power_floor(session, obs) and opp.frac <= TRADE_BELOW
        ):
            # It is swinging, so it cannot block: put a power attack into it and take its blow.
            kind = "trade"
            tick = max(tick, POWER_HOLD + 2)
            hold.tick = tick
            button(LMB, 1, POWER_HOLD + 1)
            held_t = frames
            swings += 1
            swing_ref, swing_hp = opp.ref, opp.hp
            idle_frames = 0
        elif lure_route:
            # See LURE: lead the alerted one back to where it meets us alone.
            kind = "lure"
            lured += tick
            wb = P.bearing_deg(ppos, yaw, lure_route[0])
            keys = []
            if lead.d > LURE_RUN_D:
                lines.clear()  # far off: turn our back and run for it
                mlines, n = skills._mouse_lines(*P.look_counts(max(-60.0, min(60.0, wb)), 0.0))
                lines += mlines
                tick = max(tick, n)
                hold.tick = tick
                shield_want = False
                if abs(wb) < 70.0 and "forward" not in ledges:
                    keys = ["forward", "run"]
            else:
                shield_want = True  # near: face it and back away, shield up
                keys = _keys_toward(wb, ledges)
            for key in keys:
                hold(key)
            lure_still = lure_still + tick if keys and moved < 2.0 else 0
            idle_frames = 0
        elif (kite_route or kite_end == "entry") and not dire and (
                KITE_CONTACT or opp.d > opp.reach.theirs + 30.0):
            # See KITE: lead it back to cleared ground.
            kited += tick
            if opp.d < opp.reach.theirs + 30.0:
                kite_contact += tick  # see KITE_FUTILE
            while kite_route and _xy(kite_route[0], ppos) < DRAW_ARRIVE:
                kite_route.pop(0)
            if not kite_route and kite_end == "entry":
                # The trail ends at the door we came in by: take it through once it is close behind us.
                kind = "kite_door"
                shield_want = True
                kite_door_waited += tick
                # It is after us: cross now. Beyond the door it follows from far off (sig_bait5b: from 1675,
                # through in 5.75 s); in here it stops 1000 short and hovers by the others (sig_bait7a-c).
                chasing = opp.e.get("hostile") == 1 and opp.d <= KITE_CROSS_FAR
                if chasing or opp.d <= KITE_CROSS_D or kite_door_waited > KITE_DOOR_WAIT:
                    door = _kite_door(session, obs, eng)
                    kite_end = ""
                    if door and (chasing or opp.d <= KITE_CROSS_D):
                        chased = KITE_CHASED and _all_chasing(obs, ppos, opp.ref, kite_first)
                        crossed = _kite_cross(session, door, done, counts, kite_info, opp.ref, chased)
                        if crossed is not None:
                            return crossed
                        obs = session.cur  # vetoed at the door: fight here
                        spot = combat.door_hold
                        if (VETO_HOLD and door_hold is None and eng is not None and DOOR_HOLD
                                and isinstance(spot, dict) and spot.get("cell") == str(obs.get("cell_id"))
                                and len(spot.get("pos") or ()) >= 3
                                and spot.get("held", 0) < DOOR_HOLD_FRAMES):
                            # See VETO_HOLD: hold this door now, not only in the next duel.
                            hold_spot, veto_door = spot, door
                            door_hold = [float(v) for v in spot["pos"][:3]]
                            door_home = list(door_hold)
                            hold_lost0 = lost_total
                            kite_info["veto_hold"] = True
                    tether = list(ppos)  # hold the door mouth
                    kite_off = True
            elif not kite_route:
                kind = "kite"  # arrived: fight here, and do not walk back to them
                tether, tether_idle = list(ppos), 0
                kite_end, kite_off = "", True
            elif opp.d > KITE_LEASH_D and opp.los != 1 and kite_end != "entry":
                # (Bound for the door, keep going: sig_bait7c waited 450 short of it and was never followed.)
                # It lost sight of us: wait for it to come round, facing back, shield up.
                kind = "kite_wait"
                shield_want = True
                kite_waited += tick
                if kite_waited > KITE_WAIT:
                    tether, tether_idle = list(ppos), 0  # it does not follow: hold here
                    kite_route, kite_end, kite_off = [], "", True
            else:
                kind = "kite"
                kite_waited = 0
                wb = P.bearing_deg(ppos, yaw, kite_route[0])
                keys = []
                if opp.d > KITE_RUN_D:
                    lines.clear()  # far behind: turn our back and run for it
                    mlines, n = skills._mouse_lines(*P.look_counts(max(-60.0, min(60.0, wb)), 0.0))
                    lines += mlines
                    tick = max(tick, n)
                    hold.tick = tick
                    shield_want = False
                    if abs(wb) < 70.0 and "forward" not in ledges:
                        keys = ["forward", "run"]
                else:
                    shield_want = True  # near: face it and back away, shield up
                    keys = _keys_toward(wb, ledges)
                for key in keys:
                    hold(key)
                if KITE_STUCK:
                    kite_still = kite_still + tick if moved < 2.0 else 0
                    if kite_still > DRAW_STUCK:
                        kite_still = 0
                        kite_info["stuck"] = kite_info.get("stuck", 0) + 1
                        if kite_end == "entry":
                            kite_route = []  # as good as there: the door branch takes over next tick
                        else:
                            tether, tether_idle = list(ppos), 0  # walled in short of clear ground
                            kite_route, kite_end, kite_off = [], "", True
            idle_frames = 0
        elif draw_route:
            # Back off the way we came, shield toward whoever is closest, so one follows and the other is
            # left behind the passage (sig_c06: two on us at the top of the Sigil tower, 156 -> 46 HP).
            kind = "draw"
            draw_seen_t = frames
            wb = P.bearing_deg(ppos, yaw, draw_route[0])
            shield_want = True
            for key in _keys_toward(wb, ledges):
                hold(key)
            draw_still = draw_still + tick if moved < 2.0 else 0
            if draw_still > DRAW_STUCK:
                draw_route = []  # walled in on this leg: fight here
                draw_legs += 1
            idle_frames = 0
        elif melee_threats:
            # A blow is coming and we are in its cone: take it on the shield, facing the striker.
            kind = "block"
            blocks += 1
            shield_want = EVADE in ("block", "backblock")
            if aside is None and (
                    EVADE in ("back", "backblock", "side") or melee_threats[0].d < 70.0 or funnel or low):
                back()
                if EVADE in ("back", "side"):
                    hold("run")
            if lineup or aside:
                hold(lineup or aside)
            elif FLANK and melee_threats[0].d > 70.0 and tether is None:
                hold("left" if strafe < 0 else "right")  # keep circling behind the shield
            elif EVADE == "side" and tether is None:
                # Step out of its 20-degree strike cone while it is committed to the swing.
                hold("left" if strafe < 0 else "right")
            idle_frames = 0
        elif (tether is not None and (not hunted or tether is door_hold)
              and opp.d > opp.reach.ours - ENGAGE_SLACK):
            # Near the rockfall: fight from the staging point. Back to it, then let the foe come. At the door
            # (see DOOR_HOLD) even a caster in sight does not draw us out.
            kind = "door_hold" if tether is door_hold else "tether"
            if tether is door_hold:
                door_held += tick
                hold_spot["held"] = hold_spot.get("held", 0) + tick
                if seeing and not in_melee and (door_cover or frames - door_cover_fail > 90):
                    if not door_cover or frames - door_cover_t > 120:
                        door_cover = _cover_route(session, obs, ppos, near=door_home, radius=DOOR_COVER_R,
                                                  foes=[v.e["pos"] for v in views])
                        door_cover_t = frames
                        if door_cover:
                            door_covers += 1
                        else:
                            door_cover_fail = frames
                while door_cover and _xy(door_cover[0], ppos) < 60.0:
                    door_cover.pop(0)
                    if not door_cover:
                        door_hold[:] = [float(v) for v in ppos[:3]]  # hold here, out of its sight
            tethered += tick
            tether_idle += tick
            shield_want = opp.d < 600.0
            if tether is door_hold and door_cover:
                kind = "door_cover"
                wp = door_cover[0]
                lines.clear()
                tb = P.bearing_deg(ppos, yaw, wp)
                mlines, n = skills._mouse_lines(*P.look_counts(max(-60.0, min(60.0, tb)), 0.0))
                lines += mlines
                tick = max(tick, n)
                hold.tick = tick
                shield_want = False
                if abs(tb) < 70.0:
                    hold("forward")
            elif _xy(tether, ppos) > TETHER_R:
                lines.clear()
                tb = P.bearing_deg(ppos, yaw, tether)
                mlines, n = skills._mouse_lines(*P.look_counts(max(-60.0, min(60.0, tb)), 0.0))
                lines += mlines
                tick = max(tick, n)
                hold.tick = tick
                shield_want = False
                if abs(tb) < 70.0:
                    hold("forward")
                    if opp.d > 400.0:
                        hold("run")
            idle_frames = 0
        elif hide_ok and seeing and not in_melee and (hide_route or frames - hide_fail_t > 90):
            # A caster in ranged-magic mode sees us: each second in the open costs a bolt
            # Go round geometry so it must come to us (to melee, or to see us again).
            kind = "hide"
            if not hide_route or frames - hide_t > 120:
                # Never toward any of them: sig_bait7a seq 173-237 hid its way 1600 back into the hall from
                # the door it had kited to, into all three Scamps (died); bait7b the same from 281.
                kin = _bystanders(session, obs, ppos, opp.ref, memory)
                hide_route = _cover_route(session, obs, ppos, foes=[*(v.e["pos"] for v in views), *kin])
                if not hide_route and HIDE_TRAIL and not any(v.strat == STRAT_RANGED_WEAPON for v in seeing):
                    # No cover point: back along the ground we walked, away from them, out of their sight.
                    # Not from an archer: it follows and shoots our back (sig_c37/c39 vs Scout 00033478 on
                    # add93194: three timeouts, then 168.7 -> 0; it died for 58-85 in c31-c36).
                    hide_route, _ = _kite_route(session, obs, ppos, [v.e["pos"] for v in seeing] + kin)
                hide_t = frames
                if hide_route:
                    hides += 1
                else:
                    hide_fail_t = frames
            while hide_route and math.hypot(hide_route[0][0] - ppos[0], hide_route[0][1] - ppos[1]) < 60.0:
                hide_route.pop(0)
            if hide_route:
                wp = hide_route[0]
                lines.clear()
                dx, dy = P.look_counts(max(-60.0, min(60.0, P.bearing_deg(ppos, yaw, wp))), 0.0)
                mlines, n = skills._mouse_lines(dx, dy)
                lines += mlines
                tick = max(tick, n)
                hold.tick = tick
                if abs(P.bearing_deg(ppos, yaw, wp)) < 70.0:
                    hold("forward")
                    hold("run")
            ambush_frames = 0
            idle_frames = 0
        elif (hide_ok and hidden and opp.los == 0 and not gated  # through a gate nobody comes round
              and not any(v.los == 1 and v.strat in shooters for v in views)
              and opp.d > opp.reach.ours + 30.0 and ambush_frames < AMBUSH_FRAMES):
            # Out of its sight: wait at the corner with the shield up for it to come round into reach. Only
            # when no shooter sees us (sig_p68, sig_p58: a Scamp in sight at 213-314 hit us waiting).
            kind = "ambush"
            hide_route = []
            ambush_frames += tick
            if ambush_frames >= AMBUSH_FRAMES:  # it did not come round: one cycle spent
                hide_cycles[opp.ref] = hide_cycles.get(opp.ref, 0) + 1
                opp.reach.waits.append(False)
            shield_want = True
            idle_frames = 0
        elif DODGE and tether is None and (
            dodge_left > 0 or (cast_threats and not in_melee and cast_threats[0].reach.dodge_worth)
        ):
            # A wind-up beyond blade reach is a spell or an arrow aimed where we stand. Step across its line
            # and keep going one way until it has flown; a shield does not stop a spell.
            kind = "dodge"
            if dodge_left <= 0:
                dodge_left = DODGE_FRAMES
                dodge_dir = -dodge_dir
                if cast_threats:
                    dodge_from, dodge_t = cast_threats[0].reach, frames
                    dodge_from.dodges += 1
                dodges += 1
                for v in cast_threats:
                    ranged_refs.add(v.ref)
            elif cast_threats:
                dodge_left = max(dodge_left, DODGE_FRAMES // 2)
            if moved < 2.0 and dodge_left < DODGE_FRAMES - tick:
                dodge_dir = -dodge_dir  # a wall on that side
            dodge_left -= tick
            hold("left" if dodge_dir < 0 else "right")
            hold("run")
            if opp.d > 260.0:
                hold("forward")
        elif summon_hold is not None and opp.d > opp.reach.ours + 25.0:
            # See SUMMON_WAIT: guard where we stand; it vanishes on its own. Hiding from a caster, the tether
            # and the door hold above still run; lunges, holds and close_in below do not walk us toward it.
            kind = "summon_wait"
            shield_want = True
            summon_waited += tick
            progress_t = frames  # waiting it out is the plan, not a stalled fight
            idle_frames = 0
        elif (
            LUNGE > 0 and tether is None and face is opp and abs(opp.b) < AIM_OK
            and (opp.act not in (ACT_ATTACK, ACT_BLOCK) or opp.act == ACT_ATTACK and opp.magic_blow)
            and (not RECOIL_ONLY or opp.act in (ACT_RECOIL, ACT_STAGGER))
            and opp.reach.worth(
                "lunge_follow" if opp.act in (ACT_FOLLOW, ACT_RECOIL, ACT_STAGGER) else "lunge_idle", dry)
            and others_clear
            and opp.reach.ours - ENGAGE_SLACK < opp.d <= opp.reach.ours + LUNGE
            and (not LUNGE_GATE
                 or (abs(float(opp.e["pos"][2]) - float(ppos[2])) < 100.0 and stuck_frames == 0))
            and isinstance(obs.get("fatigue"), (int, float))
            and obs["fatigue"] >= _power_floor(session, obs)
            and alone_before_her()
        ):
            # It hovers just past our reach (Caitiffs keep 150-250 away and cast): a forward power attack
            # carries the body into it while the blow lands.
            kind = "lunge"
            strike_cls = "lunge_follow" if opp.act in (ACT_FOLLOW, ACT_RECOIL, ACT_STAGGER) else "lunge_idle"
            tick = max(tick, POWER_HOLD + 2)
            hold.tick = tick
            hold("forward")
            button(LMB, 1, POWER_HOLD + 1)
            held_t = frames
            swings += 1
            swing_ref, swing_hp = opp.ref, opp.hp
            idle_frames = 0
        elif (
            anchor is not None and len(views) >= 2 and opp.d > opp.reach.theirs + 30.0
            and not any(v.d < v.reach.theirs + 30.0 for v in views)
            and (not lured or second)  # after a lure, only a second foe that has committed is held for
            and not (HOLD_UNSEEN and seeing)  # see HOLD_UNSEEN
        ):
            # Hold the passage: let them come to us one at a time.
            kind = "hold"
            shield_want = opp.d < 600.0
            if _xy(anchor, ppos) > 70.0:
                lines.clear()
                ab = P.bearing_deg(ppos, yaw, anchor)
                mlines, n = skills._mouse_lines(*P.look_counts(max(-60.0, min(60.0, ab)), 0.0))
                lines += mlines
                tick = max(tick, n)
                hold.tick = tick
                if abs(ab) < 70.0:
                    hold("forward")
                    if opp.d > 500.0:
                        hold("run")
                shield_want = False
            idle_frames = 0
        elif (walked0 and opp.d > opp.reach.theirs + 30.0
              and _off_walked(walked0, opp.e["pos"]) > FRONTIER_R + FRONTIER_SLACK
              and _kite_others(obs, ppos, opp.ref, memory, getattr(session, "name_of", None))):
            # See FRONTIER: it waits off the ground we walked, with others near: let it come to the edge.
            kind = "frontier"
            frontier_t += tick
            shield_want = True
            edge = min(walked0, key=lambda p: _xy(p, ppos))
            if _off_walked(walked0, ppos) > FRONTIER_R:
                lines.clear()  # left it (a dodge, a hide): back onto walked ground first
                eb = P.bearing_deg(ppos, yaw, edge)
                mlines, n = skills._mouse_lines(*P.look_counts(max(-60.0, min(60.0, eb)), 0.0))
                lines += mlines
                tick = max(tick, n)
                hold.tick = tick
                shield_want = False
                if abs(eb) < 70.0:
                    hold("forward")
            idle_frames = 0
        elif opp.d > opp.reach.ours - (0.0 if short_frames > HELD else ENGAGE_SLACK) + (
                GUARD_HYST_D if GUARD_HYST and last_kind in ("guard", "flank") and last_kind_ref == opp.ref
                else 0.0) or not aim_good:
            # Close in. Shield up once inside its reach band so a lunge meets the guard; a caster backs away
            # as fast as a guarded walk, so it is run down with the shield down (lab d5).
            kind = "close_in"
            near = opp.d < (opp.reach.ours + 10.0 if opp.ranged else opp.reach.theirs + 60.0)
            # A raised shield slows us to a walk: an archer that backs off and shoots is never caught that way
            # (sig_p6: Scout 00033478 kept 450-600 off for 45 s). Run it down; raise the shield only for
            # another archer, or once close.
            shield_want = near or any(v is not opp or opp.d < 250.0 for v in drawing)
            if BOW_SHIELD in ("draw", "release"):
                shield_want = shield_want or bow_flight(views) or (
                    BOW_SHIELD == "draw" and any(v.act == ACT_AIMED and v.los for v in drawing))
            # Walled off (we do not move, or it cannot see us): follow the pathgrid round the obstacle.
            # A step toward a foe above us climbs to it: the ledge guard is for drops (sig_p25: Scout 3478 on
            # an off-grid rock 50-100 above us, 51 of 235 advance ticks refused at 200-300 while it shot).
            uphill = float(opp.e["pos"][2]) - float(ppos[2]) > 30.0 and opp.d < 500.0
            # AI-352 sig_p32/p31: Runt 204D dropped off the tower ramp and the chase followed it 300 down to
            # ground with no way back up; both runs stalled there at full health. We were already off the
            # grid at the ramp's edge, where the ledge guard knows nothing. Never follow a foe down a drop
            # steeper than a ramp: hold the guard and let it climb back to us.
            drop = float(ppos[2]) - float(opp.e["pos"][2])
            cliff = CLIFF_GUARD and drop > CLIFF_DROP and _xy(opp.e["pos"], ppos) < CLIFF_RUN * drop
            cliff = cliff or lava.swims(session, obs, opp.e)  # it may come out (AI-616)
            across = navguide.crosses_shaft(obs, ppos, opp.e["pos"]) or lava.between(
                session, obs, opp.e["pos"])
            blocked = across or stuck_frames > 20 or opp.los == 0 or (
                "forward" in ledges and abs(face.b) < 50 and not uphill)
            # Stuck short of it too (so28: a Scout on a rock 223 away, lunges into the air while it shot).
            perched = abs(float(opp.e["pos"][2]) - float(ppos[2])) > 60.0 and stuck_frames > 20
            if round_to and (not chase_route or math.dist(round_to[:3], opp.e["pos"][:3]) > MOVED):
                round_to, chase_route = None, []
            if (stuck_frames > HELD and not cliff and opp.d > opp.reach.ours
                    and frames - round_t > LOOK_ROUND):
                round_t = frames
                if way := _round_to(session, obs, ppos, opp.e["pos"]):
                    round_to, chase_route = list(opp.e["pos"]), way
            if round_to:
                chase_route = _ahead(chase_route, ppos, NEAR_WAY)
                while chase_route and _xy(chase_route[0], ppos) < CORNER_R:
                    chase_route.pop(0)
            elif not cliff and (opp.d > 250.0 or perched) and (blocked or chase_route):
                if not chase_route or frames - chase_t > 60:
                    chase_route = _route_to(session, obs, ppos, opp.e["pos"])
                    chase_t = frames
                while chase_route and _xy(chase_route[0], ppos) < 60.0:
                    chase_route.pop(0)
            else:
                chase_route = []
            # A direct route fallback or a skipped waypoint can cut across the opening.
            if chase_route and (navguide.crosses_shaft(obs, ppos, chase_route[0])
                                or lava.between(session, obs, chase_route[0])):
                chase_route = []
                cliff = True
            elif across and not chase_route:
                cliff = True
            if cliff:  # sig_p32: the guard held from t846 on the ramp, 18 ticks before the fall at t864
                kind = "hold_ledge"
                shield_want = True
            if chase_route:
                kind = "chase"
                hold.unsafe = on_way  # the way itself is known
                wp = chase_route[0]
                wb = P.bearing_deg(ppos, yaw, wp)
                lines.clear()
                mlines, n = skills._mouse_lines(*P.look_counts(max(-60.0, min(60.0, wb)), 0.0))
                lines += mlines
                tick = max(tick, n)
                hold.tick = tick
                if abs(wb) < 70.0:
                    hold("forward")
                    hold("run")
            elif abs(face.b) < 50 and ("forward" not in ledges or uphill) and not cliff:
                hold("forward")
                if not near:
                    hold("run")
            if chase_route or cliff:
                pass
            elif lineup or (aside and near):
                hold(lineup or aside)
            elif len(views) > 1 and near:
                hold("left" if strafe < 0 else "right")
            closing = last_opp_d is not None and opp.d < last_opp_d - 4.0
            if moved < 3.0 and opp.d <= opp.reach.ours:
                short_frames += tick
            if moved < 3.0 and opp.d > opp.reach.ours and not closing:
                stuck_frames += tick
            else:
                stuck_frames = 0 if moved >= 3.0 or closing else stuck_frames
            if stuck_frames > 240:
                # sig_p18/p19: twice each the model attacked a Dremora 540 above it on a tower ramp, out of
                # sight and not fighting. Say so: one that never comes into range may be left.
                dz = round(float(opp.e["pos"][2]) - float(ppos[2]))
                extra: dict[str, Any] = {"foe_dz": dz, "foe_sees_us": bool(opp.e.get("los"))}
                if abs(dz) > 250.0 and not opp.e.get("los") and not opp.e.get("strat"):
                    extra["hint"] = (
                        f"It is {abs(dz)} {'above' if dz > 0 else 'below'} you, out of sight and not "
                        "fighting. No path from here reaches it: leave it and go on. If it comes for you, "
                        "fight it then."
                    )
                elif cliff and dz < -CLIFF_DROP and not opp.e.get("los"):
                    # AI-358 sig_c48: Scamp 2039 stood 264 below the ledge, off the pathgrid by the lava,
                    # out of sight. It has a combat style, so the hint above never showed, and the model
                    # sent the same attack seven times until the run stalled at full health.
                    extra["unreachable_below"] = True
                    extra["hint"] = (
                        f"It is {abs(dz)} below you, past a drop the sword will not follow, and it cannot "
                        "see you. Attacking again from here ends the same way. To fight it: hit it with a "
                        "ranged spell from the edge, or find a walkable way down first. Otherwise go on."
                    )
                return done("stuck", **extra)
            idle_frames = 0
        else:
            # In reach, aimed, and it is not attacking: guard, then bash a foe that waits.
            idle_frames += tick
            fat = obs.get("fatigue")
            # A raised shield stops only a blow from inside its 20-degree cone, and the blocked attacker
            # recoils (Actor.cpp: IsTargetWithinStrikeAngle before CalcBlock): strike past it, not into it.
            flanked = opp.ferr >= HIT_CONE + 4.0
            shield_clear = opp.act != ACT_BLOCK or flanked
            idle_cls = "power_follow" if opp.act == ACT_FOLLOW else "power_idle"
            can_power = (POWER_IDLE and others_clear and isinstance(fat, (int, float))
                         and (opp.magic_blow or opp.reach.worth(idle_cls, dry))
                         and fat >= _power_floor(session, obs) and shield_clear and abs(opp.b) < HIT_CONE - 4
                         and face is opp
                         and opp.d <= opp.reach.ours + 10.0 and alone_before_her())
            if RECOIL_ONLY:
                # Into its follow-through the next wind-up catches us (15 of 16); a foe that only waits gets
                # one only after a long stand-off, so a blocker that never swings still dies.
                can_power = can_power and opp.act == ACT_NONE
                idle_need = 3 * POWER_IDLE_FRAMES
            else:
                idle_need = 0 if opp.magic_blow else POWER_IDLE_FRAMES
            if jab(session, opp, arm, clear=others_clear and shield_clear, faced=face is opp,
                   idle=idle_frames):
                kind = "jab"
                strike_cls = "tap_idle"
                button(LMB, 1, min(tick, 7))
                if staying:
                    close_on()
                swings += 1
                swing_ref, swing_hp = opp.ref, opp.hp
                idle_frames = 0
            elif can_power and idle_frames >= idle_need:
                kind = "power"
                strike_cls = idle_cls
                tick = max(tick, POWER_HOLD + 2)
                hold.tick = tick
                button(LMB, 1, POWER_HOLD + 1)
                held_t = frames
                if staying:
                    close_on()
                swings += 1
                swing_ref, swing_hp = opp.ref, opp.hp
                idle_frames = 0
            elif (opp.magic_blow and others_clear and shield_clear and face is opp
                    and abs(opp.b) < HIT_CONE - 4):
                kind = "press"  # too tired for more: a tap does more than a shield that stops nothing
                strike_cls = "tap_idle"
                button(LMB, 1, min(tick, 7))
                swings += 1
                swing_ref, swing_hp = opp.ref, opp.hp
                idle_frames = 0
            elif (idle_frames >= BASH_IDLE_FRAMES and abs(opp.b) < HIT_CONE - 4
                  and (shield_clear or not FLANK) and opp.reach.worth("bash", dry)):
                kind = "bash"
                strike_cls = "bash"
                bashes += 1
                shield_want = True
                button(LMB, 1, min(tick, 7))
                idle_frames = 0
                swing_ref, swing_hp = None, None
            else:
                kind = "guard"
                blocks += 1
                shield_want = True
                if aside is None and (opp.d < 60.0 or funnel or low):
                    back()
                if lineup or aside:
                    hold(lineup or aside)
                elif FLANK:
                    # Circle it, shield up: off its heading its blows miss and its shield does not cover.
                    kind = "flank"
                    if moved < 1.0 and flank_frames > 12:
                        strafe = -strafe  # a wall on that side
                        flank_frames = 0
                    hold("left" if strafe < 0 else "right")
                    flank_frames += tick
        taps += strike_cls is not None or kind == "last_hit"
        if strike_cls is not None or kind in ("last_hit", "bolt", "star"):
            dry = 0
        elif opp.d <= opp.reach.theirs + 20.0:
            dry += tick
        if strike_cls is not None and LEDGER:
            book_strike()  # a new blow before the last one's account closed: book what it has
            strike = {"cls": strike_cls, "ref": opp.ref, "reach": opp.reach, "t": frames, "fhp": opp.hp,
                      "dealt": 0.0, "lost": 0.0}
        if all(v.magic_only for v in views):
            shield_want = False  # it stops nothing they do, and slows her to a walk
        if kind != "friend_near":
            friend_side = friend_t = friend_still = 0
        if shield_want and not shield_held:
            lines.append("0 mouse_button 1 down")
        elif shield_held and not shield_want:
            lines.append("0 mouse_button 1 up")
        shield_held = shield_want
        last_opp_d = opp.d
        last_kind, last_kind_ref = kind, opp.ref
        casting = casting and kind == "casting" or kind in ("mend", "power_up")
        if trace:
            trace.write(json.dumps({
                "seq": session.seq, "k": kind, "opp": opp.ref, "d": round(opp.d), "b": round(opp.b),
                "ferr": round(opp.ferr), "fact": opp.act, "act": our_act, "los": opp.los, "strat": opp.strat,
                "fmp": opp.mp,
                "hp": None if hp is None else round(hp, 1),
                "fhp": None if opp.hp is None else round(opp.hp, 1),
                "fat": obs.get("fatigue"), "mp": mp_now,
                "reach": [round(opp.reach.ours), round(opp.reach.theirs)],
                "n_other": len(views) - 1, "lineup": lineup, "aside": aside, "funnel": int(funnel),
                "pz": round(float(ppos[2])), "ledges": sorted(ledges),
                # c67/c68: a fall down the shaft and a kite that never reached its door could not be placed.
                "pxy": [round(float(ppos[0])), round(float(ppos[1]))], "yaw": round(yaw),
                "kr": len(kite_route),
                # c61 t35 / c69 seq ~10154: a Caitiff's Drain Strength 20 put capacity under our weight (15
                # Dremora arrows shot into us add 15), and we stood frozen. [carried, capacity].
                "cap": [(obs.get("possessions") or {}).get("carry_weight"),
                        (obs.get("possessions") or {}).get("carry_capacity")],
                "fdz": round(float(opp.e["pos"][2]) - float(ppos[2])),
                "others": [[v.ref[-4:], round(v.d), v.act, v.los, v.strat, round(v.b), round(v.ferr),
                            int(v.melee_threat), int(v.cast_threat)]
                           for v in views if v is not opp][:3],
                "face": face.ref[-4:],
                # Why a draw did or did not start (c15/c19: two or three on us, 0 draw legs, cause unknown):
                # route points left, second foes committed, lead in melee, no route found lately, legs used.
                "draw": [len(draw_route), len(second), int(lead_fights),
                         int(frames - draw_fail_t <= DRAW_RETRY), draw_legs, cell_draws.get(cell_key, 0),
                         int(dying)],
                # AI-361: the summon being waited out and its seconds left.
                "summon": None if summon_hold is None else [summon_hold[0].ref[-4:],
                                                            round(summon_hold[1], 1)],
            }) + "\n")
        prev = {
            "hp": hp, "our_act": our_act, "aim": abs(opp.b),
            "winding": [v.ref for v in views if v.act == ACT_ATTACK and v.aimed_at_us],
            "dist": {v.ref: v.d for v in views}, "alive": [v.ref for v in views],
        }
        if _dead_now(getattr(session, "cur", None) or {}):
            return done("hp_low", dead=True)  # a spell select or a drink this tick ended it
        obs = session.step(
            P.TurnFile(seq=session.seq, frames=tick, stop_on_target=False,
                       lines=sorted(lines, key=lambda ln: int(ln.split()[0])),
                       keep_buttons=2 if shield_held else 0),
            "duel_" + kind,
        )
        steps += 1
        frames += int(obs.get("frames_run", 0))


PULL = os.environ.get("VIBQA_DUEL_PULL", "1") == "1"
# Outnumbered and losing: leave through a load door (AI-352). sig_p35 died to Scamp 2086 and 2087 together,
# 166 -> 0 with 88 magicka never used after its first heal (one of them was always in reach); sig_p36 to
# 209C/D/E, 190 lost for 87.7 dealt. Beyond the door they arrive one at a time, or not at all and we rest.
ESCAPE = os.environ.get("VIBQA_DUEL_ESCAPE", "1") != "0"
ESCAPE_MARGIN = 30.0  # projected health left below this, with two or more on us
ESCAPE_HP = 0.2  # not below this share of health: the walk to the door is under fire
# sig_p47 t3114: the door picked 240 away stood 250 up a ramp; the walk wandered to 793 away under fire
# and lost 58 HP before timing out. An escape door must be close and level with us.
ESCAPE_DOOR = float(os.environ.get("VIBQA_DUEL_ESCAPE_DOOR", "1200"))
ESCAPE_DZ = 150.0
ESCAPE_MAX = 3  # escapes per cell
ESCAPE_ENGAGED = 900.0  # a foe this close in sight (or within 300 unseen) is on us
PULL_DOOR = 600.0  # a load door this close (xy) is a way to take the fight elsewhere
PULL_QUIET = float(os.environ.get("VIBQA_DUEL_PULL_QUIET", "2000"))  # an unalerted foe this close would join
PULL_WAIT_FRAMES = 8 * P.SHIM_FPS  # how long to wait beyond the door for the pursuer
# Outnumbered with the foes still some way off: take them through a load door, where they arrive one by
# one and the casters lose their range (sig_p12 died to two Scamps casting from 800-1100 while a third
# fought at the blade, 1000 from the Blood Feast entrance).
PULL_CROWD = os.environ.get("VIBQA_DUEL_PULL_CROWD", "1") == "1"
# sig_p12: the Blood Feast entrance was 1075 from the fight. sig_p36 (t2444) met 209C/209D/209E there with
# the entrance about 1470 away, just past the old 1400: no pull, all three at once, 190 lost for 87.7 dealt.
PULL_CROWD_DOOR = float(os.environ.get("VIBQA_DUEL_PULL_CROWD_DOOR", "2500"))
PULL_CROWD_GAP = 250.0  # every foe at least this far: the walk to the door is not under their blades


def _retreat_route(session: Any, obs: dict[str, Any], eng: Any) -> list[list[float]]:
    """The planner's way back along our trail (see DRAW), without the point we stand on; [] if none."""
    mod = eng
    if mod is None:
        try:
            from vibqa.play import engagement as mod
        except Exception:
            return []
    return _route_pts(_eng_call(mod, "retreat_path", session, obs), obs.get("pos"))


def _age_frames(obs: dict[str, Any], wf: Any) -> float:
    """World frames since `wf`; infinite when either frame is unknown."""
    now = obs.get("world_frame")
    if not isinstance(now, (int, float)) or not isinstance(wf, (int, float)):
        return math.inf
    return float(now) - float(wf)


def _draw_into_second(route: list[list[float]], ppos: Any, second: list[Any]) -> bool:
    """Whether a second foe stands nearer the draw route's next point than we do (see DRAW_FRESH)."""
    if not route or not second:
        return False
    ours = _xy(route[0], ppos)
    return any(_xy(route[0], v.e["pos"]) < ours for v in second if v.e.get("pos"))


def _route_pts(route: Any, ppos: Any) -> list[list[float]]:
    """A planner route as [x, y, z] points, without those we already stand on; [] if none."""
    if not isinstance(route, (list, tuple)):
        return []
    pts = [[float(c) for c in p[:3]] for p in route if isinstance(p, (list, tuple)) and len(p) >= 3]
    ppos = ppos or [0.0, 0.0, 0.0]
    while pts and _xy(pts[0], ppos) < DRAW_ARRIVE:
        pts.pop(0)
    return pts


def _keys_toward(wb: float, ledges: Any) -> list[str]:
    """Move keys toward a point wb degrees off our facing, without turning (a ledge ahead refuses forward)."""
    fwd, right = math.cos(math.radians(wb)), math.sin(math.radians(wb))
    keys = []
    if fwd > 0.38 and "forward" not in ledges:
        keys.append("forward")
    elif fwd < -0.38:
        keys.append("back")
    if right > 0.38:
        keys.append("right")
    elif right < -0.38:
        keys.append("left")
    return keys


def pull_plan(session: Any, obs: dict[str, Any], ref: str) -> dict[str, Any] | None:
    """A load door to lead `ref` through, when fighting here would wake another foe.

    sig_p4 (t152-t154) and sig_p5 (t155-t157): a Caitiff saw us by the Rending Halls door while a second
    one, 950-1300 away, was still unalerted. Both duels drew the second one in and both runs died to the
    pair. Through the door the first follows alone and the second never hears the fight."""
    from vibqa.play import engagement, skills

    if not PULL:
        return None
    if engagement.enabled(session):
        return engagement.plan(session, obs, ref)
    rows = P.nearby_raw(obs)
    want = P.fmt_id(P.parse_hex_id(ref))
    if want in combat_memory(session).pulled:
        return None  # once: beyond the door there may be sleepers too, and it must not bounce back
    target = next((r for r in rows if r["ref"] == want), None)
    if target is None or target.get("hostile") != 1 or target.get("dead"):
        return None
    actors = [r for r in rows if r.get("type") in ("NPC_", "CREA") and not r.get("dead") and r["ref"] != want]
    ppos = obs.get("pos")

    def gap(r: dict[str, Any]) -> float:
        # `dist` is across the floor only. sig_p26 died in the Rending Halls: a Dremora 194 away across the
        # floor but a storey (1000) above read as "already on us", so no crowd pull was made, and it came
        # down into the fight with two others.
        if ppos and r.get("pos"):
            return _d3(ppos, r["pos"])
        return float(r["dist"])

    near = [r for r in actors if r.get("hostile") == 1 and gap(r) < 1500.0]
    # sig_c06. A door can bring an unseen upstairs foe down to join an isolated fight.
    if (
        os.environ.get("VIBQA_DUEL_FLOOR_PULL") == "1" and near and ppos and target.get("pos")
        and abs(target["pos"][2] - ppos[2]) < 150.0
        and all(
            r.get("pos") and r["pos"][2] - ppos[2] > 450.0 and (_raw(obs, r["ref"]) or {}).get("los") == 0
            for r in near
        )
    ):
        return None
    crowd = PULL_CROWD and bool(near) and all(gap(r) >= PULL_CROWD_GAP for r in (*near, target))
    if near and not crowd:
        return None  # a second foe is already on us: walking to a door would take its blows in the back
    quiet = [r for r in actors if r.get("hostile") != 1 and gap(r) < PULL_QUIET]
    if not crowd and (not quiet or gap(target) < 200.0):
        return None
    reach = PULL_CROWD_DOOR if crowd else PULL_DOOR
    doors = sorted(
        (r for r in rows if r.get("type") == "DOOR" and r["dist"] < reach
         and not r.get("destroyed") and _refuge(session, r["ref"])
         and not skills.shut_to_her(session, obs, r["ref"]) and _same_floor(session, obs, r, escape=True)),
        key=lambda r: r["dist"],
    )
    if not doors:
        return None
    return {"door": doors[0]["ref"], "quiet": [r["ref"] for r in quiet][:3],
            "crowd": [r["ref"] for r in near][:4], "target_dist": round(gap(target))}


def escape_door(session: Any, obs: dict[str, Any]) -> str | None:
    """The nearest load door within ESCAPE_DOOR that opens for us and that we can walk to on this floor."""
    from vibqa.play import engagement, skills

    if engagement.enabled(session):
        return engagement.exit_door(session, obs)
    doors = sorted(
        (r for r in P.nearby_raw(obs) if r.get("type") == "DOOR" and r["dist"] < ESCAPE_DOOR
         and not r.get("destroyed") and _refuge(session, r["ref"])
         and not skills.shut_to_her(session, obs, r["ref"]) and _same_floor(session, obs, r, escape=True)),
        key=lambda r: r["dist"],
    )
    return doors[0]["ref"] if doors else None


def space(obs: dict[str, Any]) -> str:
    """The room, or the open land: its squares are one place to whoever walks."""
    return str(obs.get("cell_id")) if P.is_interior(obs) else "outside"


def leave_behind(session: Any, refs: Iterable[str], where: str) -> None:
    """She takes a door away from these, who are here with her."""
    combat_memory(session).left_at.update(dict.fromkeys(refs, where))


def _followed(session: Any, obs: dict[str, Any], ref: str) -> bool:
    """Whether a door does not shake this one off: it is somewhere else than where she left it. All four that
    were on batch1_knight_084 counted, though one had followed. Outside again the door was 133 units away, and
    the fight went on against the other three until the end (AI-871)."""
    followers = combat_memory(session).door_followers
    if combat_memory(session).left_at.get(ref, here := space(obs)) != here:
        followers.add(ref)
    return ref in followers


def _alert_others(obs: dict[str, Any], pursuer: str) -> dict[str, list[float]]:
    """Alert, live foes other than `pursuer` and the player: ref -> pos."""
    out = {}
    for e in obs.get("nearby") or ():
        if e.get("hostile") != 1 or e.get("dead") or not isinstance(e.get("pos"), list):
            continue
        ref = P.fmt_id(P.parse_hex_id(e.get("ref")))
        if ref and ref not in (pursuer, P.fmt_id(P.PLAYER_REF)):
            out[ref] = [float(v) for v in e["pos"][:3]]
    return out


def _all_chasing(obs: dict[str, Any], ppos: list[float], pursuer: str,
                 first: dict[str, list[float]]) -> bool:
    """See KITE_CHASED: every other alert foe within KITE_CROSS_FAR has come KITE_CHASED_MOVE toward us since
    `first` saw it alert, and there is at least one (with none, the planner's check stands)."""
    n = 0
    for ref, pos in _alert_others(obs, pursuer).items():
        if _d3(pos, ppos) > KITE_CROSS_FAR:
            continue
        was = first.get(ref)
        if was is None or _xy(was, pos) < KITE_CHASED_MOVE or _xy(pos, ppos) >= _xy(was, ppos):
            return False
        n += 1
    return n > 0


def _off_walked(walked: list[list[float]], pos: Any) -> float:
    """How far `pos` is from the ground we walked (see FRONTIER): xy to the nearest walked point within
    FRONTIER_DZ in height; inf when none is on its level."""
    best = math.inf
    for p in walked:
        if abs(float(pos[2]) - float(p[2])) < FRONTIER_DZ:
            best = min(best, _xy(p, pos))
    return best


def _bystanders(session: Any, obs: dict[str, Any], ppos: list[float], pursuer: str,
                memory: dict[str, Any]) -> list[list[float]]:
    """Where those stand who would join in: _kite_others, and everyone outside the law, alert or not. Shara
    hid from Harrow's spells by running 1,200 units down the hall, up to two guards who had not noticed. A
    step toward an unaware one within 1,000 wakes them four times as often as standing still (121 and 27 of
    1,000 recorded steps)."""
    out = _kite_others(obs, ppos, pursuer, memory, getattr(session, "name_of", None))
    outlaws = getattr(session, "outlaws", None) or ()
    return out + [
        [float(v) for v in e["pos"][:3]] for e in obs.get("nearby") or ()
        if e.get("ft") == 35 and not e.get("dead") and e.get("hostile") != 1
        and isinstance(e.get("pos"), list)
        and P.fmt_id(P.parse_hex_id(e.get("base"))) in outlaws
        and P.fmt_id(P.parse_hex_id(e.get("ref"))) != pursuer and _d3(ppos, e["pos"]) < KITE_OTHERS_R]


def _kite_others(obs: dict[str, Any], ppos: list[float], pursuer: str, memory: dict[str, Any],
                 names: Any = None) -> list[list[float]]:
    """Where the foes other than `pursuer` stand within KITE_OTHERS_R (see _kite_other_actors)."""
    return [[float(v) for v in e["pos"][:3]] for e in _kite_other_actors(obs, ppos, pursuer, memory, names)]


def _own_summons_only(obs: dict[str, Any], ppos: list[float], opp: _View, memory: dict[str, Any],
                      names: Any = None, latched: bool = False) -> bool:
    """See KITE_OWN_SUMMON: a summoner whose only company is weak timed summons, close and in sight on our
    floor. `latched`: this duel already stayed to fight it, so where it stands no longer matters."""
    if not bestiary.summons(opp.e.get("base")):
        return False
    if not latched and (opp.d > KITE_OWN_D or opp.los != 1
                        or abs(float(opp.e["pos"][2]) - float(ppos[2])) >= DOOR_HOLD_DZ):
        return False
    return bool(_kite_other_actors(obs, ppos, opp.ref, memory, names)) and not _lasting_other(
        obs, ppos, opp.ref, memory, names)


def _lasting_other(obs: dict[str, Any], ppos: list[float], ref: str, memory: dict[str, Any],
                   names: Any = None) -> bool:
    """Whether a foe other than `ref` near us is anything but a weak timed summon (see KITE_OWN_SUMMON)."""
    return any(
        bestiary.lasts(e.get("base")) is None
        or max(float(e.get("hp_base") or 0.0), _hp(e) or 0.0) >= SUMMON_WAIT_HP
        for e in _kite_other_actors(obs, ppos, ref, memory, names))


def _kite_other_actors(obs: dict[str, Any], ppos: list[float], pursuer: str, memory: dict[str, Any],
                       names: Any = None) -> list[dict[str, Any]]:
    """The foes other than `pursuer` within KITE_OTHERS_R: alert ones, and unaware ones of a kind we have met
    or a Daedra by name (sig_bait5a: an unaware Scamp reads hostile 0)."""
    out = []
    for e in obs.get("nearby") or ():
        if e.get("ft") not in (35, 36) or e.get("dead") or not isinstance(e.get("pos"), list):
            continue
        ref = P.fmt_id(P.parse_hex_id(e.get("ref")))
        if not ref or ref in (pursuer, P.fmt_id(P.PLAYER_REF)):
            continue
        known = e.get("hostile") == 1 or (e.get("base") and str(e["base"]) in memory)
        if not known and names is not None:
            name = (names(ref, P.fmt_id(P.parse_hex_id(e.get("base")))) or "").casefold()
            known = any(k in name for k in DAEDRA_NAMES)
        if not known:
            continue
        if _d3(ppos, e["pos"]) < KITE_OTHERS_R:
            out.append(e)
    return out


def _trail_back(trail: Any, cell: str, ppos: list[float]) -> tuple[list[list[float]], bool]:
    """The way we walked into `cell`, newest first, from where we stand (see KITE): jump apexes dropped and
    loops cut out, so the fight's own back-and-forth and a hop on the way in do not end it. True when the
    trail came in from another cell.

    sig_c29 seq 4401-4413 (Rending Halls): a hop at [755,1257] rose 81 over 10 and read as a ledge, and the
    walk back to the Blood Feast door, 2800 of cleared ground, ended 60 along it; the 2v1 took 176 -> 0."""
    seg: list[list[float]] = []
    entered = False
    for c, p in reversed(list(trail)):
        if c != cell:
            entered = True
            break
        if isinstance(p, (list, tuple)) and len(p) >= 3:
            seg.append([float(v) for v in p[:3]])
    seg.reverse()  # oldest first
    # A hop: a point above the ground on both sides of it, the two sides level and close.
    for _ in range(2):
        keep = []
        for i, p in enumerate(seg):
            lo, hi = seg[max(0, i - 3):i], seg[i + 1:i + 4]
            if any(_xy(a, b) < TRAIL_HOP_XY and abs(a[2] - b[2]) < 30.0
                   and p[2] > max(a[2], b[2]) + 30.0 for a in lo for b in hi):
                continue
            keep.append(p)
        seg = keep

    def near(a: list[float], b: list[float]) -> bool:
        return _xy(a, b) < TRAIL_LOOP_R and abs(a[2] - b[2]) < 60.0

    # Start at the earliest visit to where we stand, then always jump to the earliest visit of each point.
    i = next((k for k, p in enumerate(seg) if near(p, ppos)), len(seg) - 1)
    out: list[list[float]] = []
    while i >= 0:
        j = next(k for k in range(i + 1) if near(seg[k], seg[i]))
        out.append(seg[j])
        i = j - 1
    return out, entered


def _kite_route(session: Any, obs: dict[str, Any], ppos: list[float],
                others: list[list[float]]) -> tuple[list[list[float]], str]:
    """Our own trail back (see KITE) to the first point KITE_CLEAR from every one of `others`, never past a
    point nearer one of them than where we stand. ([], "") when it gains nothing. The end is "clear",
    "entry" (it reached where we came into this cell, short of clear) or "better"."""
    trail = combat_memory(session).trail
    cell = str(obs.get("cell_id"))

    def gap(p: list[float]) -> float:
        return min(_d3(p, o) for o in others)

    here = gap(ppos)
    pts: list[list[float]] = []
    prev, walked, best, end = [float(v) for v in ppos[:3]], 0.0, here, ""
    clear_at = 0  # len(pts) where the trail first got KITE_CLEAR from them all
    back, entered = _trail_back(trail, cell, ppos)

    def hopped(at: list[float]) -> bool:
        """See SAME_CELL_ENTRY: a same-cell door set us down here; remember it for _kite_door."""
        from vibqa.play import navguide

        hop = navguide.door_hop_at(session, cell, at, DOOR_HOP_R) if SAME_CELL_ENTRY else None
        combat_memory(session).kite_hop = hop
        return hop is not None

    combat_memory(session).kite_hop = None
    for p in back + ([None] if entered else []):
        if walked >= KITE_WALK:
            break
        if p is None:
            # c28 t2138 crossed a map boundary on open ground. Only an
            # interior entrance can lead back through a verified door.
            if P.is_interior(obs):
                end = "entry"
            break
        step = _d3(prev, p)
        if step < 1.0:
            continue
        if step > 250.0 or (p[2] - prev[2]) > _xy(p, prev) + 30.0:
            if step > 250.0 and hopped(prev):
                end = "entry"  # the jump is the door that brought us in
            break  # a jump in the record, or a drop we came down: no walking back up it
        g = gap(p)
        if g < here - 50.0:
            break  # never past a point nearer the others
        walked += step
        prev = [float(v) for v in p[:3]]
        if not pts or _xy(pts[-1], prev) >= 120.0:
            pts.append(prev)
        best = max(best, g)
        if g >= KITE_CLEAR and not clear_at:
            clear_at = len(pts)
    else:
        if not entered and hopped(prev):
            end = "entry"  # the trail starts where the door set us down (older points were dropped)
    if pts and pts[-1] is not prev and _xy(pts[-1], prev) >= 1.0:
        pts.append(prev)
    if end != "entry":
        # A Scamp let go of 1000 short of the door stops there and hovers by its kin (sig_bait7a-c); through
        # the door it follows from 1675 (sig_bait5b). Clear ground is the fallback when the door is too far.
        if here >= KITE_CLEAR:
            return [], ""
        if clear_at:
            pts, end = pts[:clear_at], "clear"
    if end != "entry" and walked < KITE_MIN:
        return [], ""
    if not end:
        if best < here + 300.0:
            return [], ""
        end = "better"
    return pts, end


def _summon_to_shed(session: Any, obs: dict[str, Any], views: list[_View]) -> tuple[_View, float] | None:
    """A strong summon on us or coming, with SUMMON_SHED_S or more of its life left (see SUMMON_SHED)."""
    from vibqa.play import navguide

    for v in views:
        left = navguide.summon_left(session, obs, v.e)
        strong = max(float(v.e.get("hp_base") or 0.0), v.hp or 0.0) >= SUMMON_WAIT_HP
        if left is not None and left >= SUMMON_SHED_S and strong and v.d <= v.reach.theirs + SUMMON_SHED_R:
            return v, left
    return None


def _shed_door(session: Any, obs: dict[str, Any], eng: Any) -> str | None:
    """The door to shed a summon by (see SUMMON_SHED): the one we came in by, else the nearest exit, within
    SUMMON_SHED_DOOR of us."""
    dist = {P.fmt_id(P.parse_hex_id(r.get("ref"))): r.get("dist", math.inf) for r in P.nearby_raw(obs)}
    for door in (_kite_door(session, obs, eng), escape_door(session, obs)):
        if door and dist.get(P.fmt_id(P.parse_hex_id(door)), math.inf) <= SUMMON_SHED_DOOR:
            return door
    return None


def _kite_door(session: Any, obs: dict[str, Any], eng: Any) -> str | None:
    """The door we came into this cell by, to take the pursuer through (see KITE)."""
    hop = combat_memory(session).kite_hop if SAME_CELL_ENTRY else None
    if hop and hop.get("cell") == str(obs.get("cell_id")):
        return str(hop["door"])  # see SAME_CELL_ENTRY: back through the door that set us down here
    back = _eng_call(eng, "_fallback", session, obs) if eng is not None else None
    if isinstance(back, dict) and back.get("door"):
        return str(back["door"])
    return escape_door(session, obs)


def _other_cell_door(session: Any, obs: dict[str, Any], door: str) -> bool:
    """Whether `door` leads to another cell (a same-cell portal such as the ring's 000C6C2F does not)."""
    world = getattr(session, "world", None)
    try:
        dest = world.door_destination(door) if world is not None else None
    except Exception:
        return False
    return bool(dest) and P.parse_hex_id(dest) != P.parse_hex_id(obs.get("cell_id"))


def _kite_cross(session: Any, door: str, done: Any, counts: dict[str, int],
                info: dict[str, Any], ref: str | None = None, chased: bool = False) -> dict[str, Any] | None:
    """Through `door` with the pursuer `ref` after us, then fight whoever follows, alone (see KITE). None when
    the crossing was vetoed or failed: the duel goes on here. `chased`: see KITE_CHASED."""
    res = escape(session, door, ref=ref, wait=KITE_FOLLOW_WAIT, chased=chased)
    if chased:
        info["chased"] = True
    counts["steps"] = counts.get("steps", 0) + int(res.get("steps", 0))
    counts["frames"] = counts.get("frames", 0) + int(res.get("frames", 0))
    info["door"] = {"ref": door, "outcome": res.get("outcome")}
    if res.get("outcome") == "pulled" and res.get("first"):
        out = done("kited")
        combat_memory(session).kite_nested = True  # fight followers at the door
        try:
            follow = duel(session, res["first"])
        finally:
            combat_memory(session).kite_nested = False
        follow["kited_from"] = {k: out.get(k) for k in ("kite", "exchange")}
        for key in ("steps", "frames"):
            follow[key] = int(follow.get(key, 0)) + int(out.get(key, 0))
        return follow
    if res.get("outcome") == "escaped":
        return done("kited_away")  # nobody followed: rest, then go back for them
    return None


def _fitting(hurts: list[dict[str, Any]], where: str, base: str) -> dict[str, Any] | None:
    """Of her damage spells the one that does this kind the most harm: frost does a Ghost none, fire a Troll
    half as much again. `hit`: what reaches it."""
    rows = [{**h, "hit": h[where] * bestiary.through(base, h["code"])} for h in hurts if h[where]]
    best = max(rows, default=None, key=lambda h: h["hit"])
    return best if best and best["hit"] >= 1.0 else None


def _bolt_damage(effects: list[dict]) -> int:
    """A spell's damage if it is one immediate single-target bolt (Flare), else 0."""
    if len(effects) != 1:
        return 0
    e = effects[0]
    if (e.get("range") == "target" and e.get("hostile") and e.get("detrimental")
            and e.get("code") in BOLT_CODES and e.get("area") == 0 and e.get("duration") == 0):
        return int(e.get("magnitude", 0))
    return 0


def _attacked_us(session: Any, ours: dict[str, str], ref: str) -> bool:
    """Whether this foe has tried to hit us: in our duel record, or in attackers.observe's (which also sees
    aimed releases outside a duel)."""
    if ref in ours:
        return True
    try:
        from vibqa.play import attackers as A

        return P.fmt_id(P.parse_hex_id(ref)) in A.outstanding(session)
    except Exception:
        return False


def _mark_door_hold(session: Any) -> None:
    """Remember where a pull stopped at its door: the duel holds there (see DOOR_HOLD)."""
    pos = list(session.cur.get("pos") or [])
    if len(pos) >= 3:
        cell = str(session.cur.get("cell_id"))
        old = combat_memory(session).door_hold
        if (isinstance(old, dict) and old.get("cell") == cell and len(old.get("pos") or ()) >= 3
                and math.dist(old["pos"][:2], pos[:2]) <= TETHER_R):
            return  # the same door: its frames already spent still count
        combat_memory(session).door_hold = {"pos": pos, "cell": cell}


def escape(session: Any, door: str, *, ref: str | None = None, wait: int | None = None,
           chased: bool = False) -> dict[str, Any]:
    """Walk through `door` under fire, then fight the first foe to follow, alone. With none following in
    `wait` frames (PULL_WAIT_FRAMES), `escaped`: the caller rests. `ref`: the one we lead, for the planner's
    last check at the door; `chased` (see KITE_CHASED) skips it. Outcomes as pull(), plus `escaped`."""
    wait = PULL_WAIT_FRAMES if wait is None else int(wait)
    from vibqa.play import skills

    start_cell = str(session.cur.get("cell_id"))
    counts = combat_memory(session).escapes
    counts[start_cell] = counts.get(start_cell, 0) + 1
    # Another one of the pack in sight is no reason to stop: that ended 18 of 88 escapes (AI-871).
    before = getattr(session, "_past_enemies", False)
    session._walk_under_fire = session._past_enemies = True
    try:
        res = skills.go_to(session, door)
    finally:
        session._walk_under_fire, session._past_enemies = False, before
    out: dict[str, Any] = {
        "escape": door, "steps": int(res.get("steps", 0)), "frames": int(res.get("frames", 0))}
    if res.get("outcome") != "arrived" or str(session.cur.get("cell_id")) != start_cell:
        return {**out, "outcome": f"escape_{res.get('outcome')}"}
    if skills.shut_to_her(session, session.cur, door):  # the prompt shows it only from here
        combat_memory(session).keyed_doors.add(door)
        return {**out, "outcome": "escape_locked"}
    if ref and not chased and (eng := _engagement(session)) is not None:
        steps, elapsed, ready = eng.wait_out_summon(session, ref)
        out["steps"] += steps
        out["frames"] += elapsed
        if not ready:
            return {**out, "outcome": "escape_aborted", "abort": "summon_wait"}
    if not chased and _cross_vetoed(session, ref):
        _mark_door_hold(session)
        return {**out, "outcome": "escape_aborted", "abort": "second_alert"}  # care fights on, here
    at_door = list(session.cur.get("pos") or [])
    obs = session.step(P.compile_action({"type": "activate"}, session.seq), "escape_door")
    out["steps"] += 1
    out["frames"] += int(obs.get("frames_run", 0))
    if str(obs.get("cell_id")) == start_cell and not _teleported(at_door, obs):
        return {**out, "outcome": "escape_door_failed"}
    waited = 0
    while waited < wait:
        if first := hostiles(obs, 1500.0):
            return {**out, "outcome": "pulled", "first": P.fmt_id(P.parse_hex_id(first[0]["ref"]))}
        if obs.get("mode") not in (1, None):
            return {**out, "outcome": "menu_opened"}
        obs = session.step(P.TurnFile(session.seq, P.SHIM_FPS // 4, False), "escape_wait")
        out["steps"] += 1
        ran = int(obs.get("frames_run", 0))
        out["frames"] += ran
        waited += max(ran, 1)
    return {**out, "outcome": "escaped"}


def _same_floor(session: Any, obs: dict[str, Any], door: dict[str, Any], escape: bool = False) -> bool:
    """Whether we can walk to the door's front from here (q38: the nearest door was a floor up)."""
    from vibqa.play import floorroute, skills

    front = skills.door_approach(session, door["ref"]) or door.get("pos")
    ppos = obs.get("pos")
    if not front or not ppos:
        return False
    if escape and abs(float(front[2]) - float(ppos[2])) >= ESCAPE_DZ:
        return False  # one pathgrid part can still mean a long ramp to climb under fire
    nav = getattr(session, "nav", None)
    grid = None
    if nav is not None and P.is_interior(obs):
        grid = nav.for_cell(P.parse_hex_id(obs.get("cell_id")))
    if grid is not None:
        here, there = floorroute.part_at(grid, ppos), floorroute.part_at(grid, front)
        if here is not None and there is not None:
            return here == there
    return abs(float(front[2]) - float(ppos[2])) < 150.0


def _refuge(session: Any, ref: str) -> bool:
    from vibqa.play import skills

    idx = getattr(session, "names_index", None)
    if idx is None or not hasattr(idx, "load_doors"):
        return False  # unknown: never walk through a door we cannot classify to pull a foe
    return skills.refuge(session, ref)


TELEPORT_JUMP = 500.0


def _teleported(before: list[float], obs: dict[str, Any]) -> bool:
    """A door that moves us within the same cell (c06 t6032: 000C529F lifted us 1267 inside Blood Feast) is a
    crossing too, not a door that failed to open."""
    after = obs.get("pos")
    return bool(before and after and _d3(before, after) > TELEPORT_JUMP)


def _cross_vetoed(session: Any, ref: str | None) -> bool:
    """At the door, just before activating: the planner's last word on whether crossing still separates
    (engagement.safe_to_cross). Without the planner nothing is vetoed; under it, a check that is missing or
    fails vetoes too: crossing blind can take a pack through with us."""
    eng = _engagement(session)
    return eng is not None and _eng_call(eng, "safe_to_cross", session, session.cur, ref) is not True


def pull(session: Any, ref: str) -> dict[str, Any] | None:
    """Lead `ref` through a load door (see pull_plan), then wait for it on the other side. None when no
    pull applies; otherwise a result whose outcome is `pulled` (it came through alone), `pull_alone` (it did
    not follow in time), or the walk's own outcome when the door was not reached."""
    from vibqa.play import skills

    if not RETREAT_FIRST:
        return None
    plan = pull_plan(session, session.cur, ref)
    if plan is None:
        return None
    if KITE and combat_memory(session).trail:
        return None  # see KITE: the duel leads it back at its pace and takes it through the door itself
    start_cell = session.cur.get("cell_id")
    pulled = combat_memory(session).pulled
    pulled.add(P.fmt_id(P.parse_hex_id(ref)))
    pulled.update(plan["crowd"])  # never lead the same pack back through
    # The pack is already shooting: a bolt in the back is the price of the door, not a reason to stop
    # short of it (sig_p13: the walk ended `hp_drop` 300 short, and the pair fought us in the open).
    session._walk_under_fire = bool(plan["crowd"] or plan.get("entry"))
    try:
        res = skills.go_to(session, plan["door"])
    finally:
        session._walk_under_fire = False
    steps, frames = int(res.get("steps", 0)), int(res.get("frames", 0))
    out = {"pull": plan, "steps": steps, "frames": frames}
    if res.get("outcome") != "arrived" or session.cur.get("cell_id") != start_cell:
        return {**out, "outcome": f"pull_{res.get('outcome')}"}
    if _cross_vetoed(session, ref):
        # AI-352 c10 t1582-t2093: while we walked the first foe back to the entry door, a second woke
        # upstairs; we crossed and both arrived 25 frames apart. Through the door they come together:
        # fight the first here at the frame instead, without handing the turn back.
        _mark_door_hold(session)
        return {**out, "outcome": "pulled", "first": P.fmt_id(P.parse_hex_id(ref)), "abort": "second_alert"}
    at_door = list(session.cur.get("pos") or [])
    obs = session.step(P.compile_action({"type": "activate"}, session.seq), "pull_door")
    out["steps"] += 1
    out["frames"] += int(obs.get("frames_run", 0))
    if obs.get("cell_id") == start_cell and not _teleported(at_door, obs):
        return {**out, "outcome": "pull_door_failed"}
    waited = 0
    while waited < PULL_WAIT_FRAMES:
        e = _raw(obs, ref)
        if e is not None and not e.get("dead"):
            return {**out, "outcome": "pulled", "first": P.fmt_id(P.parse_hex_id(ref))}
        if (plan["crowd"] or plan.get("entry")) and (first := hostiles(obs, 1500.0)):
            # Whichever of the pack comes through first is the one to fight.
            return {**out, "outcome": "pulled", "first": P.fmt_id(P.parse_hex_id(first[0]["ref"]))}
        if obs.get("mode") not in (1, None):
            return {**out, "outcome": "menu_opened"}
        obs = session.step(P.TurnFile(session.seq, P.SHIM_FPS // 4, False), "pull_wait")
        out["steps"] += 1
        ran = int(obs.get("frames_run", 0))
        out["frames"] += ran
        waited += max(ran, 1)
    return {**out, "outcome": "pull_alone"}
