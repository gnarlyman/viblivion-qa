"""Guarded decisions report sampled health without attributing contact or recovery."""

from types import SimpleNamespace

import pytest

from vibqa.play import skills
from vibqa.play.protocol import KEY_DIK

REF = "0018AE5B"


def _sample(player, opponent, *, ref=REF, dead=0, frames=30):
    return {
        "mode": 1, "cell_id": "00003000", "cflags": 1, "hp": player, "mp": 80,
        "pos": [0, 0, 0], "rot": [0.7854, 0, 0], "body": {"weapon_out": 1}, "frames_run": frames,
        "nearby": [{"ref": ref, "ft": 36, "pos": [0, 90, 0], "dead": dead, "hostile": 1, "hp": opponent}],
        "target": {"ref": ref},
    }


def _fight(start, *changes, guarded=True):
    session = SimpleNamespace(cur=start, seq=0, new_game=True, peak_hp=100)
    sent = []

    def step(_, kind):
        sent.append(kind)
        assert len(sent) <= len(changes), "attack sent more input than expected"
        session.cur = changes[len(sent) - 1]
        return session.cur

    session.step = step
    return skills.attack(session, REF, guarded=guarded), sent


def test_guarded_exchange_returns_control_when_opponent_recovers():
    # Recorded health values from L5_terra_36 t1844, including the reversal at t1839.
    result, sent = _fight(_sample(47.135, 14.7), _sample(42.804, 7.3), _sample(42.804, 29.7))
    assert result["outcome"] == "exchange_reversed"
    assert sent == ["block", "swing"]
    assert result["block_attempts"] == 1
    assert result["exchange"] == {
        "player_hp": [47.13, 42.8], "opponent_hp": [14.7, 29.7], "opponent_recovered_hp": 22.4,
    }


def test_guarded_progress_is_measured_even_when_the_player_is_hit():
    # L5_terra_36 t1917, the opponent was still losing health on the timeout.
    end = _sample(19.674, 10.1, frames=skills.ATTACK_MAX_FRAMES)
    result, sent = _fight(_sample(33.996, 22.5), end)
    assert result["outcome"] == "timeout" and sent == ["block"]
    assert result["exchange"] == {"player_hp": [34, 19.67], "opponent_hp": [22.5, 10.1]}


def test_the_time_limit_counts_from_the_last_wound_while_she_is_healthy():
    long = skills.ATTACK_MAX_FRAMES
    result, _ = _fight(_sample(95, 22), _sample(90, 10, frames=long), _sample(88, 0, dead=1))
    assert result["outcome"] == "killed"
    result, _ = _fight(_sample(95, 22), _sample(90, 10, frames=long), _sample(88, 10, frames=long))
    assert result["outcome"] == "timeout"  # ten seconds without a wound


@pytest.mark.parametrize("control, expected", [
    ("low_hp", "hp_low"), ("kill", "killed"), ("different_ref", "lost"),
    ("safe_recovery", "timeout"), ("unmeasured", "timeout"), ("small_recovery", "timeout"),
    ("partial_recovery", "timeout"),
])
def test_guarded_reversal_preserves_observed_combat_outcomes(control, expected):
    before = _sample(47, 14.7)
    trough = _sample(42, 7.3)
    end = _sample(42, 29.7)
    if control == "low_hp":
        end["hp"] = 10
    elif control == "kill":
        end["nearby"][0].update(dead=1, hp=0)
    elif control == "different_ref":
        end = _sample(42, 29.7, ref="0018AE5C")
    else:
        if control == "safe_recovery":
            trough["hp"] = end["hp"] = 47
        elif control == "unmeasured":
            trough["nearby"][0]["hp"] = None
        elif control == "small_recovery":
            trough["nearby"][0]["hp"], end["nearby"][0]["hp"] = 14.4, 14.7
        else:
            end["nearby"][0]["hp"] = 12.7
        end["frames_run"] = skills.ATTACK_MAX_FRAMES - 31
    if expected == "timeout":
        result, sent = _fight(before, trough, end, {**end, "frames_run": 1})
        assert sent == ["block", "swing", "block"]
    else:
        result, sent = _fight(before, trough, end)
        assert sent == ["block", "swing"]
    assert result["outcome"] == expected
    if control in {"kill", "different_ref"}:
        assert "opponent_hp" not in result["exchange"]
    if control in {"different_ref", "unmeasured"}:
        assert "opponent_recovered_hp" not in result["exchange"]


def test_unguarded_results_do_not_claim_guarded_exchange_feedback():
    result, _ = _fight(_sample(47, 14.7), _sample(42, 29.7, frames=skills.ATTACK_MAX_FRAMES), guarded=False)
    assert result["outcome"] == "timeout" and "exchange" not in result


@pytest.mark.parametrize("control", [
    "guarded", "auto", "closing", "close", "water", "sneak", "legacy", "disabled",
])
def test_pursuit_uses_travel_speed_until_close(monkeypatch, control):
    monkeypatch.setattr(skills, "HOLD_RUN", control != "disabled")
    start = _sample(107, 50)
    start.update(pos=[0, 0, 0], rot=[0, 0], target=None)
    start["nearby"][0]["pos"][1] = {"close": 130, "closing": 247}.get(control, 406)
    start["body"].update(swimming=int(control == "water"), sneaking=int(control == "sneak"))
    s = SimpleNamespace(cur=start, seq=1, new_game=control != "legacy", peak_hp=113)
    sent = []

    def first(turn, kind):
        assert kind in ("close_in", "swing")
        sent.append(turn)
        return _sample(107, 0, dead=1)

    s.step = first
    skills.attack(s, REF, guarded=control == "guarded")
    turn, = sent
    run = f"0x{KEY_DIK['run']:02X}"
    assert f"0 key_down 0x{KEY_DIK['forward']:02X}" in turn.lines
    running = [line for line in turn.lines if line.endswith(run)]
    if control in ("guarded", "auto", "closing"):
        assert running == [f"0 key_down {run}", f"{turn.frames - 1} key_up {run}"]
    else:
        assert not running


@pytest.mark.parametrize("guarded, dist, shield", [
    (True, 200, True), (True, 406, False), (False, 200, False),
])
def test_guarded_approach_keeps_the_shield_up_near_a_hostile(guarded, dist, shield):
    """Haiku v17p took four 18 HP boar hits in approach steps between explicit blocks."""
    start = _sample(140, 100)
    start.update(pos=[0, 0, 0], rot=[0, 0], target=None)
    start["nearby"][0]["pos"][1] = dist
    s = SimpleNamespace(cur=start, seq=1, new_game=True, peak_hp=144)
    sent = []

    def first(turn, kind):
        sent.append(turn)
        return _sample(140, 0, dead=1)

    s.step = first
    skills.attack(s, REF, guarded=guarded)
    turn, = sent
    assert ("0 mouse_button 1 down" in turn.lines) is shield
    if shield:
        assert f"{turn.frames - 1} mouse_button 1 up" in turn.lines
        assert not any(line.endswith(f"0x{KEY_DIK['run']:02X}") for line in turn.lines)


def test_guarded_approach_runs_in_unshielded_while_a_foe_keeps_its_distance():
    """AI-319: DeepSeek 5538 walked behind a raised shield for 30 steps; a Marauder kept 200 away."""
    start = _sample(140, 100)
    start.update(pos=[0, 0, 0], rot=[0, 0], target=None)
    start["nearby"][0]["pos"][1] = 200
    s = SimpleNamespace(cur=start, seq=1, new_game=True, peak_hp=144)
    sent = []

    def step(turn, kind):
        sent.append(turn)
        if len(sent) == 1:
            nxt = _sample(140, 100)
            nxt.update(pos=[0, 0, 0], rot=[0, 0], target=None, body={"weapon_out": 1, "sneaking": 0})
            nxt["nearby"][0]["pos"][1] = 205  # backing off
            return nxt
        return _sample(140, 0, dead=1)

    s.step = step
    skills.attack(s, REF, guarded=True)
    first, second = sent[:2]
    assert "0 mouse_button 1 down" in first.lines
    assert "0 mouse_button 1 down" not in second.lines
    assert any(line.endswith(f"0x{KEY_DIK['run']:02X}") for line in second.lines)


def test_a_guarded_swing_lasts_until_its_blow_lands_before_the_next_block():
    """AI-324: a block cancels a swing still under way; DeepSeek 192d's blows landed 30+ frames in."""
    s = SimpleNamespace(cur=_sample(140, 100), seq=1, new_game=True, peak_hp=144)
    sent = []

    def step(turn, kind):
        sent.append((kind, turn))
        if len(sent) >= 3:
            return _sample(140, 0, dead=1)
        return _sample(140, 100)

    s.step = step
    skills.attack(s, REF, guarded=True)
    swings = [turn for kind, turn in sent if kind == "swing"]
    assert swings and all(turn.frames >= skills.GUARDED_SWING_FRAMES for turn in swings)


def test_indoors_a_wall_between_you_and_the_foe_hands_back_to_go_to():
    """AI-325: Haiku 0d7d pushed at a Fort Urasek wall twice while a goblin walked off."""
    def walled():
        obs = _sample(140, 100)
        obs.update(pos=[0, 0, 0], rot=[0, 0], target=None, body={"weapon_out": 1, "sneaking": 0})
        obs["nearby"][0]["pos"] = [0, 400, 0]
        return obs

    s = SimpleNamespace(cur=walled(), seq=1, new_game=True, peak_hp=144)
    kinds = []

    def step(turn, kind):
        kinds.append(kind)
        return walled()  # never moves: a wall in front

    s.step = step
    result = skills.attack(s, REF, guarded=True)
    assert result["outcome"] == "no_path" and f"go_to {REF}" in result["hint"]
    assert len(kinds) < 40
