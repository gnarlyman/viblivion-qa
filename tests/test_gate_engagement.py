"""AI-352: lead a single opponent back through the actual entrance."""

import math
from types import SimpleNamespace

import pytest

from vibqa.play import duel, engagement


def actor(ref, base, pos, *, alert=0, los=0):
    return {"ref": ref, "base": base, "ft": 36, "pos": pos, "hp": 80, "dead": 0,
            "hostile": alert, "los": los}


class Grid:
    pts = [[0, 600, 0], [0, 0, 0], [0, 1800, 0], [0, 600, 990]]
    adj = [[1, 2], [0], [0], []]

    def near(self, x, y, radius):
        return [(abs(y - p[1]), i) for i, p in enumerate(self.pts) if abs(y - p[1]) <= radius]

    def anchored_route(self, start, end):
        return [self.pts[0], end]


def room():
    grid = Grid()
    # The closest door goes deeper, and the high pivot of the actual exit is misleading.
    exits = [
        {"ref": "000000A1", "destination_ref": "00000011", "approach": [0, 750, 0, 0]},
        {"ref": "000000A2", "destination_ref": "00000012", "approach": [0, 0, 0, 0]},
    ]
    before = {"cell_id": "00001001", "pos": [0, 0, 0], "mode": 1,
              "target": {"ref": "0x00000012"}, "nearby": []}
    here = {"cell_id": "0x00001002", "cflags": 1, "pos": [0, 650, 0], "nearby": [
        actor("FF000001", "00000001", [0, 1800, 0], alert=1, los=1),
        actor("FF000002", "00000001", [20, 1800, 0]),
        actor("FF000003", "00000002", [0, 600, 990]),
        actor("FF000004", "00000003", [0, 700, 0]),
        actor("00000014", "00000001", [0, 650, 0]),
        {"ref": "000000A1", "ft": 24, "pos": [0, 750, 0]},
        {"ref": "000000A2", "ft": 24, "pos": [0, -50, 350]},
    ]}
    names = {"00000001": "Scamp", "00000002": "Dremora Caitiff", "00000003": "Ilend Vonius"}
    session = SimpleNamespace(
        turns=[{"action": {"type": "activate"}, "before": before, "after": {**here, "pos": [0, 0, 0]}}],
        nav=SimpleNamespace(for_cell=lambda cell: grid), name_of=lambda ref, base: names[base],
        world=SimpleNamespace(exits=lambda *args: exits), goal={"finish_targets": ["Sigil Stone"]},
    )
    return session, here


def flare_room(monkeypatch):
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
    monkeypatch.setenv("VIBQA_DUEL_FLARE_PULL", "1")
    session, obs = room()
    left = actor("FF00208B", "0002D802", [-890, 40, -240])
    right = actor("FF00208A", "0002D802", [810, 230, -249])
    obs.update(cell_id="0x0001D0C8", pos=[0, -1143, -234], mode=1, hp=176, mp=88,
               possessions={"spells": [{"id": "000A97DF"}]}, nearby=[left, right], rot=[0, 0])
    prev = {**obs, "pos": [0, -1202, -236], "nearby": [{**left, "pos": [-890, 55, -240]}, right]}
    monkeypatch.setattr(engagement, "_fallback", lambda *_: {"door": "0001D0E3"})
    session.cur, session.seq = obs, 1
    return session, prev


def test_lower_corridor_shot_requires_a_return_trail_and_a_clear_middle(monkeypatch):
    # c34 t6471: 20A0 is nearer but behind a pillar. Only 209F is in the gap.
    session, _ = flare_room(monkeypatch)
    obs = session.cur
    middle = actor("FF00209F", "0002D802", [184, 549, 2281])
    side = actor("FF0020A0", "0002D802", [430, 120, 2270])
    obs.update(cell_id="0x00085E4F", pos=[251, -798, 2219], nearby=[middle, side])
    prev = dict(obs, pos=[257, -842, 2195])
    start = dict(obs, pos=[251, -1298, 2019])
    session.turns = [dict(action={"type": "activate"}, before=dict(
        cell_id="0x0001D0C8", pos=[0, 0, 0], mode=1, target={"ref": "0001D581"},
    ), after=start)]
    session._trail = [(obs["cell_id"], [251, -1298 + 100 * i, 2019 + 40 * i]) for i in range(6)]
    session._flare_tried = "FF002001"  # earlier pull in the Blood Feast
    monkeypatch.delenv("VIBQA_DUEL_FLARE_CORRIDOR", raising=False)
    assert engagement.flare_target(session, obs, prev) is None
    monkeypatch.setenv("VIBQA_DUEL_FLARE_CORRIDOR", "1")
    assert engagement.flare_target(session, obs, prev) == middle["ref"]
    for change in (dict(mp=20), dict(hp=90), dict(pos=[250, -557, 2270]),
                   dict(nearby=[middle]), dict(nearby=[middle, dict(side, hostile=1)]),
                   dict(nearby=[middle, dict(side, pos=[210, 120, 2270])]),
                   dict(nearby=[middle, dict(side, base="00000003")])):
        assert engagement.flare_target(session, dict(obs, **change), prev) is None
    session.turns[0]["before"]["nearby"] = [dict(side, hostile=1, pos=[0, 0, 0])]
    assert engagement.flare_target(session, obs, prev) is None
    session.turns[0]["before"]["nearby"] = []
    session._trail.pop(3)
    assert engagement.flare_target(session, obs, prev) is None


def test_flare_requires_a_clear_line_pair_spell_and_verified_exit(monkeypatch):
    session, prev = flare_room(monkeypatch)
    obs = session.cur
    assert engagement.flare_target(session, obs, prev) == "FF00208A"
    for change in ({"cell_id": "123"}, {"mode": 2}, {"mp": None}, {"hp": 40}, {"possessions": {}},
                   {"pos": [0, -1000, -234]}, {"nearby": obs["nearby"][:1]},
                   {"nearby": [*obs["nearby"], actor("FF001000", "00000003", [50, -920, -230])]}):
        assert engagement.flare_target(session, {**obs, **change}, prev) is None
    assert engagement.flare_target(session, obs, obs) is None
    monkeypatch.delenv("VIBQA_DUEL_FLARE_PULL")
    assert engagement.flare_target(session, obs, prev) is None
    monkeypatch.setenv("VIBQA_DUEL_FLARE_PULL", "1")
    monkeypatch.setattr(engagement, "_fallback", lambda *_: None)
    assert engagement.flare_target(session, obs, prev) is None


@pytest.mark.parametrize("first_pull", ["spell", "proximity"])
def test_lead_the_second_scamp_out_only_after_its_partner_died_outside(monkeypatch, first_pull):
    from vibqa.play import attackers, combat_magic

    session, prev = flare_room(monkeypatch)
    obs = session.cur
    monkeypatch.setattr(combat_magic, "select", lambda *_: (False, 0, 0))
    if first_pull == "spell":
        assert engagement.flare_target(session, obs, prev) == "FF00208A"
        engagement.flare_pull(session, "FF00208A")
    else:
        assert engagement.flare_target(session, dict(obs, hp=132), prev) is None
    first = obs["nearby"].pop()
    outside = dict(obs, cell_id="0x00021072", pos=first["pos"])
    attackers.observe(session, dict(outside, nearby=[dict(first, hostile=1, act=2, los=1)]))
    assert engagement.flare_target(session, obs, prev) is None
    attackers.observe(session, dict(obs, nearby=[dict(first, dead=1)]))
    assert engagement.flare_target(session, obs, prev) is None
    attackers.observe(session, dict(outside, nearby=[dict(first, dead=1)]))
    stranger = dict(obs["nearby"][0], ref="FF009999")
    assert engagement.flare_target(session, dict(obs, nearby=[stranger]), prev) is None
    assert engagement.flare_target(session, obs, prev) == "FF00208B"
    engagement.flare_pull(session, "FF00208B")
    assert engagement.flare_target(session, obs, prev) is None


@pytest.mark.parametrize("stop", ["alert", "hp", "stalled", "refilled"])
def test_before_the_shot_regenerate_only_while_undisturbed(monkeypatch, stop):
    from vibqa.play import combat_magic

    session, prev = flare_room(monkeypatch)
    session.cur["mp"] = 33
    ref = engagement.flare_target(session, session.cur, prev)
    assert ref
    sent = []

    def step(tf, kind):
        sent.append(kind)
        if stop == "alert":
            session.cur["nearby"][1]["hostile"] = 1
        if stop == "hp":
            session.cur["hp"] -= 1
        if stop != "stalled":
            session.cur["mp"] += 1
        return {"frames_run": tf.frames}

    session.step = step
    monkeypatch.setattr(combat_magic, "select", lambda s, spell: (sent.append(spell), 1, 1))
    engagement.flare_pull(session, ref)
    assert sent == (["flare_regen", "flare_regen", "Flare"] if stop == "refilled" else ["flare_regen"])


@pytest.mark.parametrize("interrupt", [True, False])
def test_flare_waits_for_first_contact_and_never_shoots_after_alert(monkeypatch, interrupt):
    from vibqa.play import combat_magic

    session, prev = flare_room(monkeypatch)
    obs = session.cur
    monkeypatch.setattr(combat_magic, "select", lambda s, spell: (spell == "Flare", 3, 18))
    sent = []

    def step(tf, kind):
        sent.append(kind)
        pos = obs["nearby"][1]["pos"]
        rot = [math.atan2(70, math.dist(obs["pos"][:2], pos[:2])), math.atan2(810, 1373)]
        nearby = [dict(a) for a in obs["nearby"]]
        if (interrupt and kind == "flare_aim") or kind == "flare_flight":
            nearby[1]["hostile"] = 1
        session.cur = dict(obs, rot=obs["rot"] if kind == "flare_watch" else rot, frames_run=tf.frames,
                           nearby=nearby)
        return session.cur

    session.step = step
    steps, frames = engagement.flare_pull(session, "FF00208A")
    assert sent[:3] == ["flare_watch"] * 3
    assert sent[3:] == (["flare_aim"] if interrupt else ["flare_aim", "flare_cast", "flare_flight"])
    assert frames > 18 and steps == len(sent) + 3
    assert engagement.first_contact(session, session.cur, set(), obs) == "FF00208A"
    assert engagement.flare_target(session, obs, prev) is None


def test_a_pause_to_turn_or_motion_while_aiming_does_not_start_a_shot(monkeypatch):
    from vibqa.play import combat_magic

    session, _ = flare_room(monkeypatch)
    monkeypatch.setattr(combat_magic, "select", lambda *_: (True, 0, 0))
    sent = []
    obs = session.cur

    def step(tf, kind):
        sent.append(kind)
        left, right = obs["nearby"]
        left["pos"][0] += 4
        if kind == "flare_watch" and sent.count("flare_watch") == 2:
            right["pos"][0] += 8
        if kind == "flare_aim":
            assert sent.count("flare_watch") >= 5
            if sent.count("flare_aim") == 1:
                right["pos"][0] += 4
            obs["rot"] = [math.atan2(70, math.hypot(822, 1373)), math.atan2(822, 1373)]
        if kind == "flare_cast":
            right["hostile"] = 1
        return {"frames_run": tf.frames}

    session.step = step
    engagement.flare_pull(session, "FF00208A")
    assert sent == [*["flare_watch"] * 5, "flare_aim", *["flare_watch"] * 3, "flare_cast"]


@pytest.mark.parametrize("event", ["passes", "stays", "alerts", "late"])
def test_wait_for_the_overhead_patrol_and_keep_the_nearer_shot(monkeypatch, event):
    from vibqa.play import combat_magic

    session, prev = flare_room(monkeypatch)
    obs = session.cur
    obs["nearby"][0]["pos"] = [-1150, 260, -240]  # out of range
    above = actor("FF002090", "00000002", [20, -700, 752])
    obs["nearby"].append(above)
    obs["rot"] = [math.atan2(70, math.hypot(810, 1373)), math.atan2(810, 1373)]
    assert engagement.flare_target(session, obs, prev) == "FF00208A"
    monkeypatch.setattr(combat_magic, "select", lambda *_: (True, 0, 0))
    sent = []

    def step(tf, kind):
        sent.append(kind)
        if event == "passes" or (event == "late" and len(sent) == 40):
            above["pos"] = [-800, -400, 752]
        if event == "alerts":
            above["hostile"] = 1
        if kind == "flare_cast":
            obs["nearby"][1]["hostile"] = 1
        return {"frames_run": tf.frames}

    session.step = step
    engagement.flare_pull(session, "FF00208A")
    assert sent.count("flare_patrol") == {"stays": 120, "late": 40}.get(event, 1)
    assert sent.count("flare_cast") == (0 if event in ("alerts", "stays") else 1)


@pytest.mark.parametrize("miss", [False, True])
def test_back_partway_after_release_and_retry_only_one_clean_miss(monkeypatch, miss):
    from vibqa.play import combat_magic

    session, _ = flare_room(monkeypatch)
    monkeypatch.setenv("VIBQA_DUEL_FLARE_RETURN", "1")
    monkeypatch.setattr(combat_magic, "select", lambda *_: (True, 2, 30))
    session.cur["rot"] = [math.atan2(70, math.hypot(810, 1373)), math.atan2(810, 1373)]
    sent = []

    def step(tf, kind):
        sent.append(kind)
        if kind == "flare_cast":
            session.cur["mp"] -= 11
        if kind == "flare_back":
            session.cur["pos"] = [0, -1280, -235]
            if not miss:
                session.cur["nearby"][1]["hostile"] = 1
        return {"frames_run": tf.frames}

    session.step = step
    steps, frames = engagement.flare_pull(session, "FF00208A")
    assert sent[:8] == [*["flare_watch"] * 3, "flare_cast", *["flare_flight"] * 3, "flare_back"]
    assert sent.count("flare_back") == 1
    assert steps == len(sent) + 2 and frames > 90
    if miss:
        assert not session._flare_tried
        session.cur["pos"] = [0, -1143, -234]
        engagement.flare_pull(session, "FF00208A")
        assert session._flare_tried == "FF00208A"
    else:
        assert sent[-1] == "flare_back" and session._flare_tried == "FF00208A"


@pytest.mark.parametrize("event", ["miss", "hurt", "guard_hit", "alert", "second_alert", "lost_exit"])
def test_retry_a_missed_pull_without_advancing_into_the_room(monkeypatch, event):
    from vibqa.play import combat_magic

    session, _ = flare_room(monkeypatch)
    monkeypatch.setenv("VIBQA_DUEL_FLARE_RETURN", "0")
    monkeypatch.setattr(combat_magic, "select", lambda *_: (True, 0, 0))
    obs = session.cur
    obs.update(mp=35, rot=[math.atan2(70, math.hypot(810, 1373)), math.atan2(810, 1373)])
    obs["nearby"][0]["pos"] = [-1150, 260, -240]  # only one shot in range
    sent = []

    def step(tf, kind):
        sent.append(kind)
        if kind == "flare_cast":
            assert obs["mp"] >= 35
            obs["mp"] -= 11
        if kind == "flare_flight":
            if event == "hurt":
                obs["hp"] -= 1
            if event == "guard_hit":
                obs["nearby"][1]["hp"] -= 3
            if event == "alert":
                obs["nearby"][1]["hostile"] = 1
            if event == "lost_exit":
                monkeypatch.setattr(engagement, "_fallback", lambda *_: None)
        if kind == "flare_regen":
            obs["mp"] += 1
            if event == "second_alert":
                obs["nearby"][0]["hostile"] = 1
        return {"frames_run": tf.frames}

    session.step = step
    steps, _ = engagement.flare_pull(session, "FF00208A")
    assert steps == len(sent) and "flare_back" not in sent
    assert sent.count("flare_cast") == (2 if event == "miss" else 1)
    if event == "second_alert":
        assert sent[-1] == "flare_regen"
    if event in ("alert", "hurt"):
        assert sent.count("flare_flight") == 1


def test_try_the_other_stationary_scamp_after_a_clean_miss(monkeypatch):
    from vibqa.play import combat_magic

    session, _ = flare_room(monkeypatch)
    monkeypatch.setenv("VIBQA_DUEL_FLARE_RETURN", "0")
    monkeypatch.setattr(combat_magic, "select", lambda *_: (True, 0, 0))
    obs = session.cur
    obs.update(rot=[math.atan2(70, math.hypot(810, 1373)), math.atan2(810, 1373)])
    casts = []

    def step(tf, kind):
        if kind == "flare_cast":
            casts.append(session._flare_tried)
            obs["mp"] -= 11
        if kind == "flare_aim":
            obs["rot"] = [math.atan2(61, math.hypot(890, 1183)), math.atan2(-890, 1183)]
        return {"frames_run": tf.frames}

    session.step = step
    engagement.flare_pull(session, "FF00208A")
    assert casts == ["FF00208A", "FF00208B"]


def test_first_contact_draws_one_enemy_to_the_known_entrance():
    session, obs = room()
    assert engagement.contacts(obs) == {"FF000001"}
    plan = engagement.plan(session, obs, "0xFF000001")
    assert plan["door"] == "000000A2" and plan["walk"] == 650
    assert plan["crowd"] == [] and set(plan["quiet"]) == {"FF000002", "FF000003"}
    rows = {row["ref"]: row for row in plan["census"]}
    assert rows["FF000001"]["kind"] == "caster"
    assert rows["FF000003"]["connected"] is False and rows["FF000003"]["path"] is None
    assert set(rows) == {"FF000001", "FF000002", "FF000003"}
    assert engagement.plan(session, obs, "FF000002") is None  # never attack an idle actor
    obs["nearby"][1]["hostile"] = 1
    assert engagement.plan(session, obs, "FF000001") is None
    obs["nearby"][1]["hostile"] = 0
    session._duel_pulled = {"FF000001"}
    assert engagement.plan(session, obs, "FF000001") is None


def test_do_not_pull_immediately_after_another_pursuer_vanishes_at_a_door():
    session, obs = room()
    obs.update(mode=1, world_frame=500, target={"ref": "000000A2"})
    guard = actor("FF00208E", "00000002", [28, 685, 0], alert=1)
    last = dict(obs, world_frame=449, nearby=[guard])
    session.turns.append({"before": dict(last, world_frame=440), "after": last})
    assert not engagement.safe_to_cross(session, obs, "FF000001")
    assert engagement.plan(session, obs, "FF000001") is None
    assert engagement.safe_to_cross(session, dict(obs, world_frame=930), "FF000001")
    guard.update(dead=1)
    assert engagement.safe_to_cross(session, obs, "FF000001")
    guard.update(dead=0, pos=[28, 685, 980])
    assert engagement.safe_to_cross(session, obs, "FF000001")


@pytest.mark.parametrize(
    "case", ["hostile", "no_entry", "forced", "recovery", "destroyed", "locked", "long", "lost"]
)
def test_never_substitute_an_unexplored_exit(case):
    session, obs = room()
    if case == "hostile":
        session.turns[0]["before"]["nearby"] = [actor("00003478", "00000001", [0, 1037, 0], alert=1)]
    elif case == "no_entry":
        session.turns = []
    elif case == "forced":
        session.turns[0]["action"] = {"type": "skill_step", "kind": "escape_door"}
    elif case == "recovery":
        session.attempt = 1
    elif case == "destroyed":
        obs["nearby"][-1]["destroyed"] = 1
    elif case == "locked":
        session.names_index = SimpleNamespace(lock_keys={"000000A2": "00000001"})
    elif case == "long":
        session.nav.for_cell(0).anchored_route = lambda start, end: [[0, 2200, 0], end]
    elif case == "lost":
        session.nav.for_cell(0).anchored_route = lambda start, end: []
    assert engagement.exit_door(session, obs) is None
    assert engagement.plan(session, obs, "FF000001") is None


def test_the_far_side_of_a_pull_must_be_clear_even_if_no_one_is_marked_hostile():
    session, obs = room()
    before = session.turns[0]["before"]
    guard = actor("FF000023", "00000001", [0, 710, 0])
    before["nearby"] = [guard]
    assert engagement.exit_door(session, obs) is None
    guard["pos"][2] = 750
    assert engagement.exit_door(session, obs) == "000000A2"
    before["nearby"] = [actor("FF000024", "00000003", [0, 190, 0])]  # Ilend
    assert engagement.exit_door(session, obs) == "000000A2"
    session._attackers = {"FF000025": {"cell": "0x00001001", "pos": [0, 920, 0]}}
    assert engagement.exit_door(session, obs) is None
    session._attackers["FF000025"]["dead"] = True
    assert engagement.exit_door(session, obs) == "000000A2"


def test_key_notice_then_fade_wait_still_identifies_the_actual_door():
    session, obs = room()
    entry = session.turns[0]
    before = entry["before"]
    fading = {**before, "fade_lock": 1}
    session.turns = [
        {**entry, "after": {**before, "mode": 2}},
        {"action": {"type": "skill_step", "kind": "click"}, "before": before, "after": fading},
        {"actor": "harness", "action": {"type": "wait"}, "before": fading,
         "after": {**obs, "stop_reason": "cell_changed"}},
    ]
    assert engagement.exit_door(session, obs) == "000000A2"
    fading["target"] = {"ref": "00000011"}
    assert engagement.exit_door(session, obs) is None
    fading["target"] = before["target"]
    session.turns[1]["action"] = {"type": "move"}
    assert engagement.exit_door(session, obs) is None


@pytest.mark.parametrize("los,connected,distance,expected", [
    (1, True, 1680, "FF0020D8"), (0, True, 1680, None), (1, False, None, None), (1, True, 2900, None),
])
def test_stop_on_a_visible_guard_up_a_short_connected_ramp(monkeypatch, los, connected, distance, expected):
    session, obs = room()
    guard = actor("FF0020D8", "0002D802", [687, 85, 2280], alert=1, los=los)
    obs.update(pos=[404, -1110, 2032], nearby=[guard])
    monkeypatch.setattr(engagement, "plan", lambda *_: None)
    monkeypatch.setattr(engagement, "census", lambda *_: [
        dict(ref=guard["ref"], connected=connected, path=distance),
    ])
    before = dict(obs, nearby=[dict(guard, hostile=0)])
    assert engagement.first_contact(session, obs, set(), before) == expected
    assert engagement.first_contact(session, obs, set(), obs) is None


def test_break_contact_before_a_summoner_can_see_us_on_the_landing(monkeypatch):
    # c42 t4964. Four more walk steps exposed us to the first summon.
    session, obs = room()
    guard = actor("FF002097", "00092D9A", [0, 1534, 0], alert=1)
    obs["nearby"] = [guard]
    before = dict(obs, nearby=[dict(guard, hostile=0)])
    session._trail = [(obs["cell_id"], [0, y, 0]) for y in range(0, 651, 50)]
    monkeypatch.setattr(engagement, "plan", lambda *_: None)
    monkeypatch.setattr(engagement, "lure_path", lambda *_: None)
    monkeypatch.setattr(engagement, "census", lambda *_: [
        dict(ref=guard["ref"], connected=True, path=1166),
    ])
    monkeypatch.setenv("VIBQA_DUEL_EARLY_SUMMONER", "0")
    assert engagement.first_contact(session, obs, set(), before) is None
    monkeypatch.setenv("VIBQA_DUEL_EARLY_SUMMONER", "1")
    assert engagement.first_contact(session, obs, set(), before) == guard["ref"]
    assert engagement.first_contact(session, obs, set(), obs) is None
    guard["pos"][2] = 320
    assert engagement.first_contact(session, obs, set(), before) is None
    guard["pos"][2] = 0
    session._trail = session._trail[5:]
    assert engagement.first_contact(session, obs, set(), before) is None


@pytest.mark.parametrize("route,expected", [
    ([[-251, 633, 4340], [-105, 673, 4334], [44, 664, 4306]], "duel_chase"),
    ([[757, -300, 4272]], "duel_hold_ledge"),
    ([], "duel_hold_ledge"),
])
def test_visible_foe_across_the_blood_feast_shaft_needs_a_walkable_first_leg(monkeypatch, route, expected):
    # c41 t8117. Line of sight across the fire column before the fatal step.
    foe = actor("FF002099", "0002D802", [757, -300, 4272], alert=1, los=1)
    foe.update(strat=0, act=-1, hp_base=80)
    obs = dict(cell_id="0x0001D0C8", cflags=1, pos=[-246, 631, 4340], nearby=[foe], mode=1,
               hp=176, rot=[0, 2.32], body={"weapon_out": 1}, frames_run=10)
    actions = []
    session = SimpleNamespace(cur=obs, peak_hp=176, seq=0, opt=SimpleNamespace(width=640, height=480))

    def step(turn, kind):
        actions.append(kind)
        session.cur = dict(obs, nearby=[dict(foe, dead=1, hp=0)])
        return session.cur

    session.step = step
    monkeypatch.setattr(duel, "_route_to", lambda *_: list(route))
    duel.duel(session, foe["ref"])
    assert actions[0] == expected


def test_first_alert_on_a_winding_ramp_before_the_second_guard_wakes():
    # sig_c06 t7071. The first caster alerted 744 up, the second guard was still quiet.
    session, obs = room()
    grid = session.nav.for_cell(0)
    grid.pts = [[0, 650, 0], [0, 0, 0], [0, 1100, 744], [0, 2050, 1161]]
    grid.adj = [[1, 2], [0], [0, 3], [2]]
    grid.anchored_route = lambda a, b: [] if b[2] == 0 else [[2500, 500, 400], b]
    obs["nearby"][0].update(pos=grid.pts[2], los=0)
    obs["nearby"][1].update(pos=grid.pts[3])
    obs["nearby"][2]["dead"] = 1
    session._trail = [(obs["cell_id"], [0, y, 0]) for y in range(0, 651, 50)]
    prior = {**obs, "nearby": [{**obs["nearby"][0], "hostile": 0}]}
    assert not engagement.contacts(obs)
    assert engagement.first_contact(session, obs, set(), prior) == "FF000001"
    assert engagement.plan(session, obs, "FF000001")["walk"] == 650
    assert engagement.first_contact(session, obs, set(), obs) is None
    obs["nearby"][1]["hostile"] = 1
    assert engagement.first_contact(session, obs, set(), prior) is None
    obs["nearby"][1]["hostile"] = 0
    session._trail = session._trail[:2]
    assert engagement.first_contact(session, obs, set(), prior) is None


def test_allies_and_disconnected_idle_foes_do_not_trigger_a_pull():
    session, obs = room()
    obs["nearby"][1]["dead"] = 1
    assert engagement.plan(session, obs, "FF000001") is None
    obs["nearby"][2]["hostile"] = 1
    assert engagement.contacts(obs) == {"FF000001"}
    assert engagement.plan(session, obs, "FF000001") is None


def test_door_selection_requires_a_quiet_ingress_when_enabled(monkeypatch):
    session, obs = room()
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
    assert duel.pull_plan(session, obs, "FF000001")["door"] == "000000A2"
    assert duel.escape_door(session, obs) == "000000A2"
    session.turns.clear()
    assert duel.pull_plan(session, obs, "FF000001") is None
    assert duel.escape_door(session, obs) is None
    session.goal = {}
    assert not engagement.enabled(session)


@pytest.fixture
def pressured_door(monkeypatch):
    # c79 seq 2697. Door pivot well above the player, usable approach 22 units away.
    s, obs = room()
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
    monkeypatch.setenv("VIBQA_DUEL_PRESSURED_RETURN", "1")
    s.opt = SimpleNamespace(goal="kvatch_sigil")
    s.name_of = lambda ref, base: "Scamp" if base == "0002D802" else "Dremora Caitiff"
    guard = actor("FF00206F", "0002D802", [0, 1931, 68])
    before = s.turns[0]["before"]
    before.update(nearby=[guard], world_frame=25010, cflags=16, nearby_ok=1)
    obs.update(mode=1, pos=[0, 22, 0], nearby_ok=1, world_frame=25996)
    obs["nearby"][0].update(pos=[0, 1590, -97], los=0)
    obs["nearby"][1].update(pos=[0, 1830, -97], hostile=1, los=1)
    obs["nearby"][2].update(hostile=1)
    return s, obs, before, guard


def test_pressured_return_recovers_door_without_permission_to_cross(pressured_door, monkeypatch):
    s, obs, _, _ = pressured_door
    assert engagement._entry(s, "00001002") is None
    assert engagement._fallback(s, obs) == {"door": "000000A2", "entry": "00000012", "walk": 22}
    assert duel._kite_door(s, obs, engagement) == "000000A2"
    assert duel.escape_door(s, obs) is None
    assert not engagement.safe_to_cross(s, obs, "FF000001")
    monkeypatch.delenv("VIBQA_DUEL_PRESSURED_RETURN")
    assert duel._kite_door(s, obs, engagement) is None


@pytest.mark.parametrize("condition", [
    "single", "duplicate", "upstairs", "away", "stale", "unsampled", "other_goal", "interior",
    "near", "alert", "missing_flag", "second_guard", "ledger", "new_sighting", "missing_pursuer",
])
def test_pressured_return_stays_narrow(pressured_door, condition):
    s, obs, before, guard = pressured_door
    if condition == "single":
        obs["nearby"][1]["hostile"] = 0
    elif condition == "duplicate":
        obs["nearby"][1]["ref"] = obs["nearby"][0]["ref"]
    elif condition == "upstairs":
        obs["nearby"][1]["pos"][2] = 160
    elif condition == "away":
        obs["pos"][1] = 111
    elif condition == "stale":
        obs["world_frame"] = before["world_frame"] + 1201
    elif condition == "unsampled":
        before["nearby_ok"] = 0
    elif condition == "other_goal":
        s.opt.goal = "other"
    elif condition == "interior":
        before["cflags"] = 1
    elif condition == "near":
        guard["pos"] = [0, 1500, 0]
    elif condition == "alert":
        guard["hostile"] = 1
    elif condition == "missing_flag":
        del guard["hostile"]
    elif condition == "second_guard":
        before["nearby"].append(dict(guard, ref="FF002070"))
    elif condition == "ledger":
        s._attackers = {guard["ref"]: dict(cell="00001003", pos=[0, 3100, 0], dead=False)}
    elif condition == "new_sighting":
        obs["nearby"].append(dict(guard))
    elif condition == "missing_pursuer":
        prior = dict(obs, world_frame=25995, nearby=[actor("FF002011", "00000001", [0, 0, 0], alert=1)])
        s.turns.append(dict(before=prior, after=prior))
    assert engagement._fallback(s, obs) is None


def test_a_second_committed_foe_stops_both_pull_and_escape():
    session, obs = room()
    obs["nearby"][1].update(hostile=1, los=1)
    assert engagement.committed(session, obs) == ["FF000001", "FF000002"]
    assert engagement.plan(session, obs, "FF000001") is None
    assert engagement.exit_door(session, obs) is None
    obs["nearby"][1].update(hostile=0, los=0)
    # sig_p47: an alerted enemy on another floor can follow a door teleport.
    obs["nearby"][2]["hostile"] = 1
    assert engagement.committed(session, obs) == ["FF000001"]
    assert engagement.plan(session, obs, "FF000001") is None
    assert engagement.exit_door(session, obs) is None
    obs["nearby"][2].update(los=1, strat=4)
    assert set(engagement.committed(session, obs)) == {"FF000001", "FF000003"}


def test_retreat_retraces_walked_ground_for_at_most_three_legs():
    session, obs = room()
    grid = session.nav.for_cell(0)
    grid.pts = [[0, y, 0] for y in range(0, 1801, 300)]
    grid.adj = [[j for j in (i - 1, i + 1) if 0 <= j < len(grid.pts)] for i in range(len(grid.pts))]
    obs["pos"] = [0, 1400, 0]
    session._trail = [(obs["cell_id"], [0, y, 0]) for y in range(0, 1401, 50)]
    assert engagement.retreat_path(session, obs) == [[0, 1000, 0], [0, 600, 0], [0, 200, 0]]
    # Another enemy cuts off the route. Stop before its reach.
    obs["nearby"][1].update(hostile=1, pos=[0, 700, 0])
    assert engagement.retreat_path(session, obs) == [[0, 1000, 0]]
    obs["nearby"][1]["pos"] = [0, 1100, 0]
    assert engagement.retreat_path(session, obs) is None
    obs["nearby"][1]["dead"] = 1
    assert engagement.retreat_path(session, obs)[-1] == [0, 200, 0]


def test_retreat_can_open_a_gap_when_both_pursuers_are_already_close():
    session, obs = room()
    session._trail = [(obs["cell_id"], [0, y, 0]) for y in range(200, 651, 50)]
    lead, second = obs["nearby"][:2]
    lead.update(pos=[0, 750, 0])
    second.update(hostile=1, pos=[20, 810, 0])
    assert engagement.retreat_path(session, obs) == [[0, 250, 0], [0, 200, 0]]

    # Even a short first step towards a flanker must be rejected. The end
    # of a long segment can be farther away despite crossing its position.
    second.update(pos=[20, 490, 0])
    assert engagement.retreat_path(session, obs) is None
    second.update(pos=[20, 810, 0])
    lead.update(pos=[0, 610, 0])
    assert engagement.retreat_path(session, obs) is None


def test_retreat_also_retraces_the_open_plane(monkeypatch):
    # sig_p57 t2280: the Oblivion plane reports cflags 16, no interior bit; B never drew there and we died.
    from vibqa.play import skills

    session, obs = room()
    grid = session.nav.for_cell(0)
    monkeypatch.setattr(skills, "nav_for", lambda session, obs: grid)  # the plane's worldspace graph
    grid.pts = [[0, y, 0] for y in range(0, 1801, 300)]
    grid.adj = [[j for j in (i - 1, i + 1) if 0 <= j < len(grid.pts)] for i in range(len(grid.pts))]
    obs["pos"], obs["cflags"] = [0, 1400, 0], 16
    session._trail = [(obs["cell_id"], [0, y, 0]) for y in range(0, 1401, 50)]
    assert engagement.retreat_path(session, obs) == [[0, 1000, 0], [0, 600, 0], [0, 200, 0]]


@pytest.mark.parametrize("where,point", [
    ("00009999", [0, 550, 0]), ("0x00001002", [0, 550, -180]), ("0x00001002", [0, 20, 0]),
])
def test_retreat_never_bridges_a_transition_fall_or_jump(where, point):
    session, obs = room()
    session._trail = [(obs["cell_id"], [0, 450, 0]), (where, point), (obs["cell_id"], obs["pos"])]
    assert engagement.retreat_path(session, obs) is None


def test_retreat_follows_a_corner_without_cutting_across_it():
    session, obs = room()
    grid = session.nav.for_cell(0)
    grid.pts = [*grid.pts, [300, 600, 0]]
    grid.adj = [[*grid.adj[0], 4], *grid.adj[1:], [0]]
    obs["pos"] = [0, 800, 0]
    session._trail = [(obs["cell_id"], p) for p in (
        [300, 600, 0], [150, 600, 0], [0, 600, 0], [0, 700, 0], [0, 800, 0],
    )]
    assert engagement.retreat_path(session, obs) == [[0, 600, 0], [300, 600, 0]]


def test_hold_only_at_a_visited_door_front_or_passage_on_this_level():
    session, obs = room()
    session.names_index = SimpleNamespace(door_approach={"000000A2": [0, 0, 0]})
    session.turns = []
    obs["pos"] = [0, 225, 0]
    assert engagement.anchor(session, obs) is None
    at_door = {**obs, "pos": [0, 0, 0]}
    session.turns = [{"before": at_door}]
    assert engagement.anchor(session, obs) == [0, 0, 0]
    session.turns[0]["before"] = {**at_door, "cell_id": "00001001"}
    assert engagement.anchor(session, obs) is None
    obs["pos"] = [0, 600, 0]
    assert engagement.anchor(session, obs) == obs["pos"]


def test_impact_approach_stops_at_first_sight_and_uses_walked_ground(monkeypatch):
    from vibqa.play import hazards

    session, obs = room()
    obs.update(pos=[0, 600, 0], cflags=16, mode=1)
    session.world.worldspace = lambda cell: "0000003C"
    session.nav = session.nav.for_cell(0)
    session._trail = [(obs["cell_id"], [0, y, 0]) for y in range(0, 601, 50)]
    impact = dict(ref="trap", pos=[0, 0, 90], effect="impact", linked_trap="rocks")
    assert engagement.first_contact(session, obs, set(), obs) is None
    monkeypatch.setattr(hazards, "nearby", lambda *a, **k: [impact])
    assert engagement.first_contact(session, obs, set(), obs) == "FF000001"
    assert engagement.ramp_anchor(session, obs) == [0, 350, 0]
    session._trail[5] = ("other", [0, 250, 0])
    assert engagement.ramp_anchor(session, obs) is None


def test_rockfall_wait_is_bounded_and_aborts_on_approach(monkeypatch):
    from vibqa.play import hazards

    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
    session, obs = room()
    obs.update(pos=[0, 50, 0], cflags=16, mode=1, world_frame=20)
    impact = dict(ref="one", pos=[0, 0, 90], effect="impact", linked_trap="rocks")
    monkeypatch.setattr(hazards, "nearby", lambda *a, **k: [impact])
    assert engagement.ramp_pause(session, obs) == 15
    obs["world_frame"] += 299
    assert engagement.ramp_pause(session, obs) == 1
    obs["world_frame"] += 1
    assert engagement.ramp_pause(session, obs) == 0
    impact["ref"] = "two"
    assert engagement.ramp_pause(session, obs) == 15
    obs["nearby"][0]["pos"] = [0, 900, 0]
    assert engagement.ramp_pause(session, obs) == 0
    obs["nearby"][0]["dead"] = 1
    assert engagement.ramp_pause(session, obs) == 0


def test_a_charging_melee_foe_around_a_corner_gives_early_warning():
    session, obs = room()
    foe = obs["nearby"][0]
    foe.update(pos=[0, 1330, 0], los=0)
    assert engagement.contacts(obs) == {"FF000001"}
    assert engagement.committed(session, obs) == ["FF000001"]
    foe["pos"] = [0, 1330, 450]
    assert not engagement.contacts(obs)
    assert not engagement.committed(session, obs)


def test_approach_pauses_for_detection_and_ends_on_alert():
    session, obs = room()
    obs.update(mode=1, world_frame=100, pos=[0, 490, 0])
    obs["nearby"][0].update(hostile=0, los=None)
    obs["nearby"][2]["dead"] = 1
    assert engagement.approach_pause(session, obs) == 15
    obs["world_frame"] += 45
    assert engagement.approach_pause(session, obs) == 0
    obs["pos"] = [0, 600, 0]
    assert engagement.approach_pause(session, obs) == 15
    obs["nearby"][0].update(hostile=1, los=1)
    assert engagement.approach_pause(session, obs) == 0
    obs["nearby"][0].update(dead=1)
    assert engagement.approach_pause(session, obs) == 0  # Ilend does not count


def test_a_patrol_overhead_delays_the_approach_once_and_a_fresh_alert_ends_it():
    session, obs = room()
    obs.update(mode=1, world_frame=100, pos=[0, 490, 0])
    obs["nearby"][0].update(hostile=0, los=None)
    assert engagement.approach_pause(session, obs) == 15
    obs["world_frame"] += 120
    assert engagement.approach_pause(session, obs) == 15
    obs["world_frame"] += 480
    assert engagement.approach_pause(session, obs) == 15  # the ordinary approach check
    obs["world_frame"] += 45
    assert engagement.approach_pause(session, obs) == 0
    prior = dict(obs, nearby=[dict(a) for a in obs["nearby"]])
    obs["nearby"][0].update(hostile=1, los=0)
    assert engagement.approach_pause(session, obs) == 0
    assert engagement.first_contact(session, obs, set(), prior) == "FF000001"
    assert engagement.first_contact(session, obs, set(), obs) is None


def test_lure_draws_the_first_guard_away_from_its_idle_partner():
    session, obs = room()
    obs["pos"] = [0, 1000, 0]
    lead, partner = obs["nearby"][:2]
    lead.update(pos=[0, 1886, 0], los=0, strat=0)
    session._trail = [(obs["cell_id"], [0, y, 0]) for y in range(100, 1001, 100)]
    assert not engagement.contacts(obs)
    prior = dict(obs, nearby=[dict(lead, hostile=0), partner])
    assert engagement.first_contact(session, obs, set(), prior) == "FF000001"
    assert engagement.first_contact(session, obs, set(), obs) is None
    path = engagement.lure_path(session, obs, "0xFF000001")
    assert path and path[-1] == [0, 100, 0]
    assert not engagement.lure_path(session, obs, "FF000002")  # never lead the quiet guard
    partner.update(hostile=1)
    assert not engagement.lure_path(session, obs, "FF000001")
    partner.update(hostile=0, pos=[0, 50, 0])
    assert not engagement.lure_path(session, obs, "FF000001")  # would retreat into the other guard
    partner.update(pos=[0, 1850, 0])
    lead.update(strat=4, los=1)
    assert not engagement.lure_path(session, obs, "FF000001")
    lead.update(strat=0, los=0)
    session._trail = session._trail[-2:]
    assert not engagement.lure_path(session, obs, "FF000001")


def test_lure_recognizes_two_guards_on_the_same_landing_above_a_short_ramp():
    session, obs = room()
    grid = session.nav.for_cell(0)
    grid.pts[2][2] = 192
    grid.anchored_route = lambda a, b: [b]
    obs["pos"] = [0, 1000, 0]
    lead, partner = obs["nearby"][:2]
    lead.update(pos=[0, 1710, 192], los=0)
    partner.update(pos=[0, 2520, 202])
    session._trail = [(obs["cell_id"], [0, y, 0]) for y in range(100, 1001, 100)]
    prior = dict(obs, nearby=[dict(lead, hostile=0), partner])
    assert engagement.first_contact(session, obs, set(), prior) == "FF000001"
    assert engagement.lure_path(session, obs, "FF000001")
    grid.anchored_route = lambda a, b: [[3000, 0, 0], b]
    assert not engagement.lure_path(session, obs, "FF000001")


def test_second_foe_awakening_during_the_walk_cancels_the_crossing():
    # sig_c10 t1583: one alerted Scamp. At t1586 a Caitiff 989 above us wakes too.
    session, obs = room()
    first = "FF000001"
    assert engagement.plan(session, obs, first)["door"] == "000000A2"
    obs.update(pos=[0, 0, 0], target={"ref": "0x000000A2"}, mode=1)
    assert engagement.safe_to_cross(session, obs, first)
    obs["nearby"][2]["hostile"] = 1
    assert not engagement.safe_to_cross(session, obs, first)
    obs["nearby"][2]["dead"] = 1
    assert engagement.safe_to_cross(session, obs, first)
    obs["target"]["ref"] = "000000A1"
    assert not engagement.safe_to_cross(session, obs, first)


@pytest.mark.parametrize("landing", ["same", "lower", "far", "other_cell"])
def test_only_a_jump_back_to_its_start_is_removed_from_the_return_path(landing):
    from vibqa.play import navguide

    # c29 t4468–4476. A jump against a shut gate, followed by activating it.
    s = SimpleNamespace()
    cell = "0x0001D0C7"
    for point in [[756, 1235, 509], [733, 1249, 593], [756, 1263, 563]]:
        navguide.note_trail(s, dict(pos=point, cell_id=cell))
    pos = {"lower": [754, 1267, 350], "far": [850, 1267, 506]}.get(landing, [754, 1267, 506])
    navguide.note_trail(s, dict(pos=pos, cell_id="0x0001D0C8" if landing == "other_cell" else cell))
    assert (max(p[2] for _, p in s._trail) < 520) == (landing == "same")


def test_outdoor_boundary_does_not_send_us_back_to_a_phantom_door():
    other, cell = "0x00021079", "0x00021072"
    s = SimpleNamespace(_trail=[(other, [-10, 0, 0]), *[(cell, [x, 0, 0]) for x in range(0, 601, 100)]])
    obs = {"cell_id": cell, "cflags": 16}
    far = [[3093, 0, 0]]
    assert duel._kite_route(s, obs, [600, 0, 0], far) == ([], "")
    # A real nearby group still warrants leading one back to clear ground.
    route, end = duel._kite_route(s, obs, [600, 0, 0], [[1800, 0, 0]])
    assert end == "clear" and route[-1][0] <= 300
    assert duel._kite_route(s, dict(obs, cflags=1), [600, 0, 0], far)[1] == "entry"


def test_pull_a_caitiff_past_only_its_unengaged_distant_summon(monkeypatch):
    # c30 t3837. The other Caitiff was still idle and the summon had never attacked.
    session, obs = room()
    caster = actor("FF00209B", "00092D9A", [120, 1540, 240], alert=1)
    scamp = dict(actor("FF00209F", "000C8924", [90, 1470, 230], alert=1), act=-1)
    obs.update(pos=[0, 0, 0], target={"ref": "000000A2"}, mode=1, nearby=[caster, scamp])
    session._attackers = {"FF00209B": {"dead": False}}
    monkeypatch.setattr(engagement, "_fallback", lambda *_: {"door": "000000A2"})
    monkeypatch.setenv("VIBQA_DUEL_PULL_SUMMONER", "0")
    assert not engagement.safe_to_cross(session, obs, caster["ref"])
    monkeypatch.setenv("VIBQA_DUEL_PULL_SUMMONER", "1")
    assert engagement.safe_to_cross(session, obs, caster["ref"])
    assert not engagement.safe_to_cross(session, obs, scamp["ref"])
    for change in (dict(base="0002D802"), dict(los=1), dict(act=2), dict(pos=[0, 500, 0])):
        assert not engagement.safe_to_cross(session, dict(obs, nearby=[caster, dict(scamp, **change)]),
                                            caster["ref"])
    assert not engagement.safe_to_cross(
        session, dict(obs, nearby=[caster, scamp, dict(caster, ref="FF00209C")]), caster["ref"]
    )
    session._attackers["FF00209F"] = {"dead": False}
    assert not engagement.safe_to_cross(session, obs, caster["ref"])


def test_visible_clannfear_requires_a_witnessed_summoning_before_any_attack(monkeypatch):
    # c31 t4343–4344, then t4385 at the exit.
    monkeypatch.setenv("VIBQA_DUEL_PULL_SUMMONER", "1")
    session, obs = room()
    caster = actor("FF00209F", "00092D9A", [0, 662, 0], alert=1, los=1)
    beast = dict(actor("FF0020A2", "000C8BCD", [0, 753, 0], alert=1, los=1), act=-1)
    obs.update(pos=[0, 0, 0], target={"ref": "000000A2"}, mode=1, nearby=[caster, beast])
    session._attackers = {caster["ref"]: {"dead": False}}
    monkeypatch.setattr(engagement, "_fallback", lambda *_: {"door": "000000A2"})
    casting = dict(caster, act=3)
    session.turns = [{"after": dict(obs, nearby=[casting])},
                     {"after": dict(obs, nearby=[casting, beast])}]
    assert engagement.safe_to_cross(session, obs, caster["ref"])
    casting["act"] = -1
    assert not engagement.safe_to_cross(session, obs, caster["ref"])
    casting["act"] = 3
    beast["pos"] = [0, 552, 0]
    assert not engagement.safe_to_cross(session, obs, caster["ref"])
    beast["pos"] = [0, 753, 0]
    session._attackers[beast["ref"]] = {"dead": False}
    assert not engagement.safe_to_cross(session, obs, caster["ref"])


@pytest.mark.parametrize("event", [
    "expired", "vanished", "hurt", "near", "cast", "sight", "another", "timeout", "menu", "no_time",
    "initially_visible", "control",
])
def test_wait_for_a_solo_follower_at_the_door(monkeypatch, event):
    # c32 t6753. The summon followed despite being idle and out of sight 1420 away.
    from vibqa.play import skills

    session, obs = room()
    caster = dict(actor("FF00208E", "00092D9A", [0, 1280, 0], alert=1), act=-1)
    scamp = dict(actor("FF0020B1", "000C8924", [0, 1420, 0], alert=1), act=-1)
    if event == "initially_visible":
        caster["los"] = 1
    door = "000000A2"
    obs.update(pos=[0, 0, 0], target={"ref": door}, mode=1, hp=176, nearby=[caster, scamp])
    session.cur, session.seq = obs, 1
    monkeypatch.setattr(skills, "go_to", lambda *_: {"outcome": "arrived"})
    monkeypatch.setattr(engagement, "_fallback", lambda *_: {"door": door})
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
    monkeypatch.setenv("VIBQA_DUEL_PULL_SUMMONER", "0")
    monkeypatch.setenv("VIBQA_DUEL_WAIT_SUMMON", "0" if event == "control" else "1")
    actions = []

    def step(tf, kind):
        actions.append(kind)
        obs["frames_run"] = 15
        if kind == "escape_door":
            assert event == "expired"
            obs.update(cell_id="00001001", nearby=[caster])
        elif event == "expired" and len(actions) == 60:
            scamp.update(dead=1, hostile=0)
        elif event == "vanished":
            obs["nearby"].remove(scamp)
        elif event == "near":
            scamp["pos"][1] = 950
        elif event == "hurt":
            obs["hp"] -= 5
        elif event == "cast":
            caster["act"] = 2
        elif event == "sight":
            caster["los"] = 1
        elif event == "another":
            scamp.update(dead=1, hostile=0)
            obs["nearby"].append(dict(scamp, ref="FF0020B6", dead=0, hostile=1))
        elif event == "menu":
            obs["mode"] = 2
        elif event == "no_time":
            obs["frames_run"] = 0
        return obs

    session.step = step
    result = duel.escape(session, door, ref=caster["ref"])
    assert result["steps"] == len(actions)
    assert result["frames"] == (0 if event == "no_time" else len(actions) * 15)
    if event == "expired":
        assert actions == ["summon_wait"] * 60 + ["escape_door"]
        assert result["outcome"] == "pulled" and result["first"] == caster["ref"]
    else:
        n = 0 if event in ("control", "initially_visible") else 88 if event == "timeout" else 1
        assert actions == ["summon_wait"] * n
        assert result["outcome"] == "escape_aborted"


@pytest.fixture
def caitiff_at_exit(monkeypatch):
    session, obs = room()
    caster = dict(actor("FF002089", "00092D9A", [0, 1305, 0], alert=1), act=-1)
    beast = dict(actor("FF0020D2", "000C8BCD", [0, 1335, 0], alert=1), act=-1)
    door = "000000A2"
    obs.update(pos=[0, 0, 0], target={"ref": door}, mode=1, hp=176, nearby=[caster, beast])
    session.cur, session.seq = obs, 1
    monkeypatch.setattr(engagement, "_fallback", lambda *_: {"door": door})
    monkeypatch.setenv("VIBQA_DUEL_WAIT_SUMMON", "1")
    monkeypatch.setenv("VIBQA_DUEL_SUMMON_WAIT", "1")
    return session, obs, caster, beast


@pytest.mark.parametrize("base, seconds", [
    ("000C8924", 20), ("000C8BC9", 30), ("000C8BCD", 45), ("000C8BCE", 30),
    ("0018BA22", 20), ("000C8BCB", 40), ("0018BA25", 30),
    ("00034EA3", 0),  # ordinary Clannfear
    ("000C8BCA", 0),  # Frost Atronach is outside the Caitiff's summon list
])
def test_caitiff_summon_wait_has_a_per_base_deadline(caitiff_at_exit, base, seconds):
    session, obs, caster, beast = caitiff_at_exit
    beast["base"] = "0x" + base

    def step(tf, kind):
        assert kind == "summon_wait" and tf.frames == 15
        return dict(obs, frames_run=tf.frames)

    session.step = step
    budget = seconds + 2 if seconds else 0
    assert engagement.wait_out_summon(session, caster["ref"]) == (4 * budget, 60 * budget, not budget)


def test_clannfear_wait_uses_time_remaining_on_arrival(caitiff_at_exit):
    from vibqa.play import navguide

    session, obs, caster, _ = caitiff_at_exit
    navguide.note_summons(session, dict(obs, world_frame=100))
    obs["world_frame"] = 100 + 44 * 60 + 1

    def step(tf, kind):
        obs["world_frame"] += tf.frames
        return dict(obs, frames_run=tf.frames)

    session.step = step
    # 59 frames remain, plus 120 frames for the corpse to appear. No corpse, no crossing.
    assert engagement.wait_out_summon(session, caster["ref"]) == (12, 179, False)


def test_clannfear_wait_needs_cover_and_confirmed_death(monkeypatch, caitiff_at_exit):
    session, obs, caster, beast = caitiff_at_exit
    monkeypatch.delenv("VIBQA_DUEL_SUMMON_WAIT", raising=False)
    assert engagement.wait_out_summon(session, caster["ref"]) == (0, 0, True)
    monkeypatch.setenv("VIBQA_DUEL_SUMMON_WAIT", "1")
    # c49 seq 9024. The actual caster could see us at the door.
    caster["los"] = 1
    assert engagement.wait_out_summon(session, caster["ref"]) == (0, 0, True)
    caster["los"] = 0
    session.step = lambda *_: dict(obs, nearby=[caster], frames_run=15)
    assert engagement.wait_out_summon(session, caster["ref"]) == (1, 15, False)
    steps = 0

    def expire(*_):
        nonlocal steps
        steps += 1
        if steps == 180:
            beast.update(dead=1, hostile=0)
        return dict(obs, frames_run=15)

    session.step = expire
    assert engagement.wait_out_summon(session, caster["ref"]) == (180, 2700, True)


def test_an_interior_teleport_is_not_an_exit_to_cleared_ground():
    session, obs = room()
    session.world.exits()[1]["destination"] = "00001002"
    assert engagement.plan(session, obs, "FF000001") is None
    assert engagement.exit_door(session, obs) is None
