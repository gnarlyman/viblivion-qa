from types import SimpleNamespace

import pytest

from vibqa.play import danger, skills
from vibqa.play.nav.memory import fall_place
from vibqa.play.session import PlaySession


def enemy(ref="0x00000099", distance=900, *, dead=False, hostile=True):
    return {"ref": ref, "pos": [distance, 0, 0], "hostile": int(hostile), "dead": int(dead)}


def sample(frame, hp, *actors, mode=1, cell="0x00000042"):
    return {
        "world_frame": frame,
        "hp": hp,
        "mode": mode,
        "cell_id": cell,
        "pos": [0, 0, 0],
        "nearby": actors,
    }


def row(before, after, seq=1):
    return {"seq": seq, "before": before, "after": after}


def test_contact_sightings_are_historical_across_a_door_and_cleared_by_live_evidence():
    memory = danger.EncounterMemory()
    first = dict(enemy("99"), ft=35)
    second = dict(enemy("AA"), ft=36)
    start = sample(1, 30, first, second)
    inside = sample(2, 25, dict(second, dead=1), cell="44")
    old = dict(
        mode="game", cell="42", current_area="open world", target={"type": "DOOR", "name": "Door to inn"},
        nearby=[dict(ref="00000099", name="Ulf"), dict(ref="000000AA", name="Wolf")],
    )
    memory.remember(dict(row(start, inside), action={"type": "activate"},
                         model_obs=old, model_obs_after={"mode": "game", "cell": "44"}))
    hint = memory.missing(inside)
    assert hint["seen_dead"] == 1 and hint["last_seen_hostile"] == [
        {"name": "Ulf", "dead": False, "place": "open world", "near_exit": "Door to inn"},
    ]
    assert not memory.missing(start)
    death = sample(3, 30, dict(first, dead=1))
    memory.remember(dict(row(inside, death), model_obs_after={"mode": "game"}))
    assert not memory.missing(inside)


def test_contact_memory_expires_and_ignores_neutral_distant_and_unknown_actors():
    memory = danger.EncounterMemory()
    view = dict(mode="game", place="Hall", nearby=[dict(ref="00000099", name="Scout")])
    empty = sample(4, 100)
    for other in (enemy(hostile=False), enemy(distance=3000), enemy(dead=True)):
        memory.remember({"model_obs": view, "before": sample(1, 100, dict(other, ft=35))})
        assert not memory.missing(empty)
    start = sample(1, 100, dict(enemy(), ft=35))
    memory.remember({"model_obs": dict(view, nearby=[]), "before": start})
    assert not memory.missing(empty)
    memory.remember({"model_obs": view, "before": start})
    assert memory.missing(empty)
    memory.remember({"model_obs_after": {"heard": ["Quest updated: A new lead"]}})
    assert not memory.missing(empty)
    memory.remember({"model_obs": view, "before": start})
    assert memory.missing(empty)
    for _ in range(49):
        memory.remember({})
    assert not memory.missing(empty)


def test_pursuit_depends_on_nearby_live_hostiles_and_an_interior_door():
    guard = danger.Pursuit()
    arrival = dict(sample(150, 100, cell="0x00000043"), cflags=1)
    for actor in (enemy(dead=True), enemy(hostile=False), dict(enemy(), pos=[10, 20, 1600])):
        guard.crossed(dict(sample(140, 100, actor), cflags=1), arrival, 1500)
        assert not guard.pending(arrival)
    start = dict(sample(140, 100, enemy()), cflags=0)
    for no_door in (dict(arrival, cflags=0), dict(arrival, cell_id=start["cell_id"])):
        guard.crossed(start, no_door, 1500)
        assert not guard.pending(no_door)
    guard.crossed(start, arrival, 1500)
    assert guard.pending(arrival)
    assert [a["ref"] for a in guard.to_come(arrival)] == list(guard.refs)
    assert guard.to_come(dict(arrival, nearby=[enemy()])) == [] and guard.refs  # it is here now
    assert guard.pending(dict(arrival, world_frame=150 + 4 * danger.SHIM_FPS - 1))
    assert not guard.pending(dict(arrival, world_frame=150 + 4 * danger.SHIM_FPS))
    for frame in (None, 130):
        guard.crossed(start, arrival, 1500)
        assert not guard.pending(dict(arrival, world_frame=frame))
        assert not guard.pending(arrival)


def test_who_came_through_a_door_after_her_is_known_from_then_on():
    """batch1_knight_087 used two doors eleven times with the same two Spider Daedra behind (AI-873)."""
    guard = danger.Pursuit()
    here = dict(sample(140, 100, enemy(), enemy("00000098")), cflags=1)
    there = dict(sample(150, 100, cell="0x00000043"), cflags=1)
    refs = [a["ref"] for a in danger.nearby_raw(here)]
    assert len(refs) == 2 and not any(guard.followed(here, ref) for ref in refs)
    guard.crossed(here, there, 1500)
    assert guard.followed(there, refs[0])
    guard.crossed(there, here, 1500)  # back where the other one has stayed
    assert guard.followed(here, refs[0]) and not guard.followed(here, refs[1])
    assert not guard.followed(there, None) and not guard.followed(there, "000000EE")


@pytest.mark.parametrize(
    "update,reason",
    [
        (dict(nearby=[enemy(distance=700)]), "hostile_near"),
        (dict(nearby=[enemy("00000098", distance=100)]), "hostile_near"),
        (dict(hp=38), "hp_drop"), (dict(nearby_ok=False), "interrupted"),
        (dict(mode=2, stop_reason="menu_opened"), "menu_opened"),
        (dict(nearby=[enemy(dead=True), enemy(hostile=False)]), "completed"),
    ],
)
def test_pause_during_door_pursuit_checks_for_arrivals_within_a_quarter_second(update, reason):
    before = dict(sample(140, 39, enemy()), cflags=1)
    arrival = dict(sample(150, 39, cell="0x00000043"), cflags=1, nearby_ok=True)
    s = SimpleNamespace(cur=arrival, seq=0, new_game=True, pursuit=danger.Pursuit())
    wait = {"type": "wait", "ms": 5000}
    assert PlaySession._skill_for(s, {**wait, "ms": 500}) is None  # a longer one would listen (AI-425)
    s.pursuit.crossed(before, arrival, 1500)
    s.cur = dict(arrival, mode=2)
    assert PlaySession._skill_for(s, wait) is None
    s.cur = arrival

    def step(turn, kind):
        assert not turn.lines and kind == "watch_pursuit"
        assert 0 < turn.frames <= danger.SHIM_FPS // 4
        s.seq += 1
        s.cur = dict(s.cur, frames_run=turn.frames, world_frame=s.cur["world_frame"] + turn.frames)
        if s.seq == 2:
            s.cur.update(update)
        return s.cur

    s.step = step
    result = PlaySession._skill_for(s, wait)()
    assert result["outcome"] == reason
    assert result["frames"] == (5 * danger.SHIM_FPS if reason == "completed" else danger.SHIM_FPS // 2)
    assert result["steps"] == s.seq


def test_dead_followers_no_longer_defer_a_checkpoint():
    guard = danger.Pursuit()
    start = dict(sample(140, 100, enemy(), enemy("0x00000098")), cflags=1)
    arrival = dict(sample(150, 100, cell="0x00000043"), cflags=0)
    guard.crossed(start, arrival, 1500)
    assert guard.pending(dict(arrival, nearby=[enemy(dead=True)]))
    assert not guard.pending(dict(arrival, nearby=[enemy("0x00000098", dead=True)]))
    assert not guard.pending(arrival)


def test_distant_hostile_and_repeated_loss_override_proximity():
    witch = enemy()
    before = sample(43240, 33.895, witch)
    hit = sample(43541, 28.895, witch)
    again = sample(43842, 7.895, witch)
    now = sample(44039, 4.895, witch)

    result = danger.assess(now, [row(before, hit), row(hit, again), row(again, now)])

    assert result == {"in_danger": True, "priority": "get safe and heal if needed", "recent_damage_hp": 24.0}


def test_damage_remains_evidence_when_hostile_flag_clears():
    witch = enemy()
    before = sample(37461, 6.989, witch)
    now = sample(37708, 0.989, enemy(hostile=False))

    result = danger.assess(now, [row(before, now)])

    assert result["in_danger"] and result["recent_damage_hp"] == 6.0


def test_positive_gain_does_not_cancel_damage_or_double_count_a_wrapper():
    start, hit, healed, now = [sample(f, hp) for f, hp in ((0, 20), (60, 17), (120, 23), (180, 20))]
    result = danger.assess(
        now, [row(start, hit), row(hit, healed), row(healed, now), row(healed, now, seq=None)]
    )
    assert result["in_danger"] and result["recent_damage_hp"] == 6.0


def test_opening_inventory_preserves_evidence_of_pursuing_hostile():
    menu = dict(sample(50, 17, enemy(distance=157), mode=2), nearby_ok=True)
    assert danger.assess(menu, [])["in_danger"]
    assert not danger.assess(dict(menu, nearby_ok=False), [])["in_danger"]
    assert not danger.assess(dict(menu, nearby=[enemy(distance=157, dead=True)]), [])["in_danger"]


def test_health_loss_stops_guiding_after_quiet_gameplay_not_menu_time():
    start, hit = sample(0, 20), sample(60, 12)
    opened = sample(61, 12, mode=2)
    menu = sample(661, 12, mode=2)
    closed = sample(662, 12)
    history = [row(start, hit), row(hit, opened), row(opened, menu), row(menu, closed)]
    assert danger.assess(closed, history)["in_danger"]

    quiet = sample(962, 12)
    result = danger.assess(quiet, [*history, row(closed, quiet)])
    assert result["in_danger"] is False
    assert result["priority"] == "heal before advancing"


def test_confirmed_kill_resolves_prior_damage_but_new_damage_still_counts():
    hostile = enemy()
    corpse = enemy(dead=True, hostile=False)
    start, hit = sample(0, 20, hostile), sample(60, 12, hostile)
    killed = sample(120, 12, corpse)
    history = [row(start, hit), row(hit, killed)]
    assert danger.assess(killed, history)["in_danger"] is False

    hit_again = sample(180, 5, corpse)
    result = danger.assess(hit_again, [*history, row(killed, hit_again)])
    assert result["in_danger"] and result["recent_damage_hp"] == 7.0


def test_nearby_hostile_still_counts_and_previous_cell_damage_does_not():
    old, hurt = sample(0, 20), sample(60, 5)
    history = [row(old, hurt)]
    new = sample(120, 5, cell="0x00000043")
    assert danger.assess(new, [*history, row(hurt, new)])["in_danger"] is False
    assert danger.assess(sample(120, 5, enemy(distance=200)), [])["in_danger"] is True


def travel_sample(frame, hp=100, *, z=0, wet=0, swimming=0, **kwargs):
    return {
        **sample(frame, hp, **kwargs),
        "pos": [0, 0, z],
        "body": {"in_water": wet, "swimming": swimming, "underwater": 0},
    }


def test_travel_hazard_stops_the_archived_fall_before_health_loss():
    dry = travel_sample(13875, z=25.3)
    wet = travel_sample(13886, z=-36.5, wet=1)
    before_hit = travel_sample(13897, z=-100, wet=1, swimming=1)
    after_hit = travel_sample(13908, hp=94.167, z=-139, wet=1, swimming=1)
    assert danger.travel_hazard(dry, wet) is None
    assert danger.travel_hazard(wet, before_hit) == "entered_liquid"
    assert danger.travel_hazard(before_hit, after_hit) == "hp_drop"


def test_travel_hazard_leaves_normal_swimming_and_wading_available():
    dry = travel_sample(100, z=10)
    swimming = travel_sample(120, wet=1, swimming=1)
    assert danger.travel_hazard(dry, swimming) is None
    assert danger.travel_hazard(travel_sample(110, z=10, wet=1), swimming) is None
    assert danger.travel_hazard(swimming, travel_sample(131, z=-80, wet=1, swimming=1)) is None
    assert danger.travel_hazard(dry, travel_sample(111, z=-100, wet=1)) is None
    assert danger.travel_hazard(dry, travel_sample(200, z=-100, wet=1, swimming=1)) is None


def test_travel_hazard_handles_material_damage_at_low_health():
    assert danger.travel_hazard(travel_sample(100), travel_sample(111, hp=96)) is None
    assert danger.travel_hazard(travel_sample(100, hp=8), travel_sample(111, hp=6)) == "hp_drop"
    assert danger.travel_hazard(travel_sample(100, hp=1), travel_sample(111, hp=-2)) == "hp_drop"
    assert danger.travel_hazard(travel_sample(100, hp=2), travel_sample(111, hp=1.5)) is None


def test_travel_hazard_stops_a_walk_off_a_cliff():
    """AI-287: Haiku v17bj fell 440 then 1,600 units in one travel; steps dropped up to 223 units."""
    walking = travel_sample(100, z=8102)
    assert danger.travel_hazard(walking, travel_sample(111, z=8083)) is None  # 19 down: a slope
    assert danger.travel_hazard(travel_sample(100, z=7835), travel_sample(111, z=7729)) == "fell"
    assert danger.travel_hazard(travel_sample(100, z=7835), travel_sample(111, z=7729, wet=1)) is None


def test_travel_hazard_ignores_cell_and_menu_transitions():
    dry = travel_sample(100, z=100)
    assert danger.travel_hazard(dry, travel_sample(111, hp=10, mode=2, wet=1, swimming=1)) is None
    assert danger.travel_hazard(dry, travel_sample(111, hp=10, cell="0x00000043", wet=1, swimming=1)) is None
    assert danger.travel_hazard(dry, {**travel_sample(111, hp=None), "body": None}) is None


def test_a_ledge_walked_off_once_stays_out_of_later_routes(monkeypatch):
    """AI-345: DeepSeek 4b59 walked the same route off the same Grayrock Cave ledge five times."""
    plans = []

    class Grid:
        def route(self, start, goal, *, avoid=None, **_):
            plans.append([list(q) for q in avoid or ()])
            return [[100.0, 0.0, 0.0], goal]

    monkeypatch.setattr(skills, "nav_for", lambda *_: Grid())
    monkeypatch.setattr(skills.hazards, "prepare", lambda *_: None)
    monkeypatch.setattr(skills.hazards, "approaching", lambda *_: None)
    zs = iter([0.0, -8.0, -120.0, -300.0, -310.0])  # the walk ends in the air, and she waits until she lands

    def step(turn, kind):
        frame = s.cur["world_frame"] + 11
        s.cur = travel_sample(frame, z=next(zs), cell="0x00014986")
        s.cur["pos"][0] = 20.0 * (frame - 100) / 11
        return s.cur

    s = SimpleNamespace(new_game=True, seq=0, step=step,
                        cur=travel_sample(100, z=0.0, cell="0x00014986"))
    assert skills.travel(s, [500.0, 0.0, 0.0])["outcome"] == "fell"
    assert plans == [[]] and s.fall_spots["0x00014986"]
    s.cur = travel_sample(100, z=0.0, cell="0x00014986")
    zs = iter([0.0] * 400)
    skills.travel(s, [500.0, 0.0, 0.0])
    assert plans[1] == s.fall_spots["0x00014986"]


def test_outdoors_a_fall_is_remembered_in_the_whole_land():
    # batch1_neutral_189 fell down one hillside twice: the second walk there began in another cell.
    lands = {"0x0000D34F": "00009F18", "0x0000D31A": "00009F18", "0x00014986": None}
    s = SimpleNamespace(world=SimpleNamespace(worldspace=lands.get))
    assert fall_place(s, "0x0000D34F") == fall_place(s, "0x0000D31A") == "00009F18"
    assert fall_place(s, "0x00014986") == "0x00014986"
    assert fall_place(SimpleNamespace(), "0x1") == "0x1" and fall_place(s, None) is None


def test_a_drop_the_way_leads_over_is_no_fall(monkeypatch):
    # From the balcony in Scales of the Serpent to the hall below it: 221 units, and nothing to be hurt by.
    grid = SimpleNamespace(drops_here=lambda before, after: after[2] >= -230.0,
                           descent=lambda *_: [[100.0, 0.0, 0.0], [300.0, 0.0, -221.0]])
    monkeypatch.setattr(skills, "nav_for", lambda *_: grid)
    monkeypatch.setattr(skills.hazards, "prepare", lambda *_: None)
    monkeypatch.setattr(skills.hazards, "approaching", lambda *_: None)
    grid.near = lambda *_: []

    def walk(*heights):
        zs = iter(heights)

        def step(turn, kind):
            frame = s.cur["world_frame"] + 11
            s.cur = travel_sample(frame, z=next(zs, heights[-1]), cell="0x0003887C")
            s.cur["pos"][0] = 40.0 * (frame - 100) / 11
            return s.cur

        s = SimpleNamespace(new_game=True, seq=0, step=step,
                            cur=travel_sample(100, z=0.0, cell="0x0003887C"))
        return skills.travel(s, [600.0, 0.0, -221.0])["outcome"]

    assert walk(0.0, 0.0, -8.0, -110.0, -221.0) == "arrived"
    assert walk(0.0, 0.0, -8.0, -110.0, -300.0) == "fell"
