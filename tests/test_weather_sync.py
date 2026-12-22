"""Tests for deterministic weather/time sync, H-12 s_quest_stages fix, and new draft scenarios."""

from __future__ import annotations

import hashlib

from vibqa import probes
from vibqa.config import DEFAULT_REPO_ROOT
from vibqa.runners.viblivion_runner import (
    build_tier0_harness_overrides,
    extract_shim_script_from_retail_script,
    extract_tier0_actions_from_retail_script,
)
from vibqa.scenarios import (
    load_save_checkpoints_config,
    load_scenario_index,
    resolve_save_checkpoints,
)
from vibqa.weather_sync import (
    CLEAR_WEATHER_ID,
    DEFAULT_GAME_HOUR,
    DEFAULT_SETTLE_FRAMES,
    OBLIVION_PLANE_SCENARIOS,
    OBLIVION_WEATHER_ID,
    WEATHER_PIN_OPTOUT_SCENARIOS,
    _inject_weather_pins_core,
    apply_weather_pin_shifts,
    build_weather_pin_commands,
    inject_weather_pins_into_script,
    resolve_weather_policy,
)


def test_weather_policy_optouts_oblivion_and_gamehour_detection() -> None:
    assert CLEAR_WEATHER_ID == "00038EEE"
    assert OBLIVION_WEATHER_ID == "00032E15"
    assert DEFAULT_GAME_HOUR == 12.0
    assert DEFAULT_SETTLE_FRAMES == 45

    for opt_name in sorted(WEATHER_PIN_OPTOUT_SCENARIOS):
        pol = resolve_weather_policy(opt_name, "800 key_down 0x11\n")
        assert pol["pin_weather"] is False
        assert pol["weather_id"] is None
        assert pol["pin_game_hour"] is False
        assert pol["game_hour"] is None
        assert build_weather_pin_commands(opt_name, "800 key_down 0x11\n") == []
        sample = "# test\n800 key_down 0x11\n850 key_up 0x11\n"
        out_txt, pins = inject_weather_pins_into_script(sample, scenario_name=opt_name)
        assert out_txt == sample
        assert pins == []

    for obl_name in sorted(OBLIVION_PLANE_SCENARIOS):
        pol_default = resolve_weather_policy(obl_name, "800 key_down 0x11\n")
        assert pol_default["pin_weather"] is True
        assert pol_default["weather_id"] == OBLIVION_WEATHER_ID
        assert pol_default["pin_game_hour"] is True
        assert pol_default["game_hour"] == 12.0
        assert build_weather_pin_commands(obl_name, "800 key_down 0x11\n") == [
            "fw 00032E15 1",
            "set gamehour to 12",
        ]

    # Explicit `set gamehour` preserves time-of-day (e.g., night stealth), while comments do not
    night_script = "855 key_down 0x29\n982 text set gamehour to 23\n1030 key_down 0x1C\n"
    pol_night = resolve_weather_policy("s_wave2_crime_combat_havok", night_script)
    assert pol_night["pin_weather"] is True
    assert pol_night["weather_id"] == CLEAR_WEATHER_ID
    assert pol_night["pin_game_hour"] is False
    assert pol_night["game_hour"] is None
    assert build_weather_pin_commands("s_wave2_crime_combat_havok", night_script) == [
        "fw 00038EEE 1"
    ]

    comment_only = "# mentions set gamehour to 23 in comment\n800 key_down 0x11\n"
    pol_comment = resolve_weather_policy("s_walk", comment_only)
    assert pol_comment["pin_game_hour"] is True
    assert pol_comment["game_hour"] == 12.0


def test_inject_weather_pins_boot_teleports_settle_and_never_forbidden() -> None:
    # Tight script with boot + coc (no trailing 0x29) + cow + coe + moveto
    script = (
        "# shot: post_boot @800\n"
        "# shot: after_coc @950\n"
        "400 mouse_move -400 400\n"
        "770 key_down 0x13\n"
        "774 key_up 0x13\n"
        "790 key_down 0x11\n"
        "840 key_up 0x11\n"
        "860 key_down 0x29\n"
        "880 text coc WeyeExterior\n"
        "920 key_down 0x1C\n"
        "923 key_up 0x1C\n"
        "950 key_down 0x11\n"
        "990 key_up 0x11\n"
        "1020 key_down 0x29\n"
        "1040 text coe 0 0\n"
        "1070 key_down 0x1C\n"
        "1073 key_up 0x1C\n"
        "1115 key_down 0x29\n"
        "1119 key_up 0x29\n"
        "1140 key_down 0x29\n"
        "1160 text cow Tamriel -10 5\n"
        "1200 key_down 0x1C\n"
        "1203 key_up 0x1C\n"
        "1240 key_down 0x29\n"
        "1260 text player.moveto 0001D20A\n"
        "1305 key_down 0x1C\n"
        "1308 key_up 0x1C\n"
        "1340 key_down 0x11\n"
    )
    updated, pins = inject_weather_pins_into_script(
        script, scenario_name="s_custom_tour", world_anchor_frame=750, settle_frames=45
    )

    assert "0000015E" not in updated.upper()
    assert "timescale 0" not in updated.lower()
    assert len(pins) == 5  # 1 world_entry + 4 teleports (coc, coe, cow, player.moveto)
    assert pins[0]["kind"] == "world_entry"
    assert pins[0]["commands"] == ["fw 00038EEE 1", "set gamehour to 12"]
    for tp_pin in pins[1:]:
        assert tp_pin["kind"] == "teleport"
        assert tp_pin["commands"] == ["fw 00038EEE 1"]
        assert tp_pin["ready_frame"] - tp_pin["end_frame"] == 45

    # Ensure strictly monotonic event frames and >=45 settle frames after each injected pin
    event_frames = []
    for ln in updated.splitlines():
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        event_frames.append(int(s.split()[0]))
    assert event_frames == sorted(event_frames)

    # Verify the shifted walk after coc occurs at or after coc-pin ready_frame
    coc_pin = pins[1]
    assert "coc WeyeExterior" in coc_pin["trigger"]
    walk_after_coc = [
        int(ln.split()[0])
        for ln in updated.splitlines()
        if "key_down 0x11" in ln and int(ln.split()[0]) > coc_pin["start_frame"]
    ]
    assert walk_after_coc and walk_after_coc[0] >= coc_pin["end_frame"] + 45

    # Idempotency check: running again produces no duplicate pins
    updated_again, pins_again = inject_weather_pins_into_script(
        updated, scenario_name="s_custom_tour", world_anchor_frame=750, settle_frames=45
    )
    assert pins_again == []
    assert updated_again == updated


def test_short_gap_teleport_pin_starts_at_the_scripts_next_event_not_inside_the_load() -> None:
    """H-57: a `coc` followed by a short gap pinned 15 frames later, inside the load."""
    from vibqa.weather_sync import weather_pin_rule_changes_script

    # s_lockpick_sneak's shape: coc, Enter, a trailing backquote during the load, then the script
    # opens the console again 163 frames later for more commands.
    script = (
        "770 key_down 0x13\n"
        "774 key_up 0x13\n"
        "1090 text coc WarehouseLock\n"
        "1153 key_down 0x1C\n"
        "1157 key_up 0x1C\n"
        "1183 key_down 0x29\n"
        "1187 key_up 0x29\n"
        "1350 key_down 0x29\n"
        "1354 key_up 0x29\n"
        "1370 text SetGameSetting fLockPickAutoBase 105\n"
        "1450 key_down 0x1C\n"
        "1454 key_up 0x1C\n"
        "1470 key_down 0x29\n"
        "1474 key_up 0x29\n"
    )
    updated, pins = inject_weather_pins_into_script(script, scenario_name="s_custom_lock")
    coc_pin = next(p for p in pins if p["kind"] == "teleport")
    events = [ln.split(None, 2) for ln in updated.splitlines() if ln and not ln.startswith("#")]
    frames = [int(e[0]) for e in events]
    assert frames == sorted(frames)
    trailing_close = max(
        int(e[0]) for e in events if e[1:] == ["key_up", "0x29"] and int(e[0]) < coc_pin["start_frame"]
    )
    # Not 15 frames after the teleport's console block (legacy), but at the script's next event.
    assert coc_pin["start_frame"] - trailing_close == 1350 - 1187
    # The script's own console open follows the pin block and its settle time.
    setgs = next(int(e[0]) for e in events if len(e) > 2 and e[2].startswith("SetGameSetting"))
    assert setgs > coc_pin["ready_frame"]

    legacy = _inject_weather_pins_core(script, scenario_name="s_custom_lock", legacy_short_gap=True)[1]
    legacy_coc = next(p for p in legacy if p["kind"] == "teleport")
    assert legacy_coc["start_frame"] < coc_pin["start_frame"]
    assert weather_pin_rule_changes_script(script, "s_custom_lock")

    # A long gap was already placed at the next event: no change, so its goldens stay valid.
    long_gap = (
        "770 key_down 0x13\n"
        "774 key_up 0x13\n"
        "1090 text coc WarehouseLock\n"
        "1153 key_down 0x1C\n"
        "1157 key_up 0x1C\n"
        "1400 key_down 0x29\n"
        "1404 key_up 0x29\n"
        "1420 text SetGameSetting fLockPickAutoBase 105\n"
        "1500 key_down 0x1C\n"
        "1504 key_up 0x1C\n"
    )
    assert not weather_pin_rule_changes_script(long_gap, "s_custom_lock")


def test_capture_fingerprint_marks_only_scenarios_the_pin_rule_changes(tmp_path) -> None:
    from types import SimpleNamespace

    from vibqa.runners.retail_oracle import capture_inputs_fingerprint
    from vibqa.weather_sync import WEATHER_PIN_RULE

    cfg = SimpleNamespace(
        scenarios_dir=DEFAULT_REPO_ROOT / "scenarios", standins_dir=tmp_path, retail_frame_ms=16
    )
    # H-126: only H-57 changes s_lockpick_sneak, so it keeps rule 2 and its goldens stay valid.
    assert capture_inputs_fingerprint(cfg, "s_lockpick_sneak").get("weather_pin_rule") == 2
    fp = capture_inputs_fingerprint(cfg, "s_broadphase_transition_crash")
    assert fp.get("weather_pin_rule") == 3 < WEATHER_PIN_RULE  # H-142 (rule 4) leaves it as is
    assert "weather_pin_rule" not in capture_inputs_fingerprint(cfg, "s_walk")


def test_inject_weather_pins_preserves_explicit_gamehour_and_existing_scripts() -> None:
    scripts_dir = DEFAULT_REPO_ROOT / "scenarios" / "scripts"
    # Night script keeps explicit gamehour while getting fw 00038EEE 1
    w2_crime = (scripts_dir / "s_wave2_crime_combat_havok.txt").read_text(encoding="utf-8")
    out_crime, pins_crime = inject_weather_pins_into_script(
        w2_crime, scenario_name="s_wave2_crime_combat_havok"
    )
    assert len(pins_crime) >= 1
    assert "text set gamehour to 12" not in out_crime
    assert "text fw 00038EEE 1" in out_crime
    assert "0000015E" not in out_crime.upper()
    assert "timescale 0" not in out_crime.lower()

    # Oblivion plane gets 00032E15 and preserves gamehour=12.0 at world entry
    obl_txt = (scripts_dir / "s_oblivion_plane.txt").read_text(encoding="utf-8")
    out_obl, pins_obl = inject_weather_pins_into_script(obl_txt, scenario_name="s_oblivion_plane")
    assert len(pins_obl) == 2
    assert "text fw 00032E15 1" in out_obl
    assert "text set gamehour to 12" in out_obl
    assert "00038EEE" not in out_obl

    # Out-of-order `face` lines (s_fight.txt) sort cleanly without frame inversion
    fight_txt = (scripts_dir / "s_fight.txt").read_text(encoding="utf-8")
    out_fight, pins_fight = inject_weather_pins_into_script(fight_txt, scenario_name="s_fight")
    assert len(pins_fight) == 1
    fight_frames = [
        int(ln.split()[0])
        for ln in out_fight.splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    assert fight_frames == sorted(fight_frames)


def test_scenarios_index_checkpoints_quest_stages_fix_and_draft_scenarios() -> None:
    scenarios_dir = DEFAULT_REPO_ROOT / "scenarios"
    scripts_dir = scenarios_dir / "scripts"
    cp_cfg_path = scenarios_dir / "save_checkpoints.json"

    index_entries = load_scenario_index(scenarios_dir)
    by_name = {str(e["name"]): e for e in index_entries}
    cp_cfg = load_save_checkpoints_config(cp_cfg_path)

    # Strict preservation of s_alt_f4_quit_flash
    assert "s_alt_f4_quit_flash" in by_name
    assert by_name["s_alt_f4_quit_flash"]["status"] == "confirmed"
    assert "s_alt_f4_quit_flash" in cp_cfg["disable_end_save_scenarios"]
    assert resolve_save_checkpoints(by_name["s_alt_f4_quit_flash"], checkpoints_cfg=cp_cfg) == []

    # Verify all index entries have scripts, matching SHA-256s, and valid non-colliding checkpoints
    for name, entry in by_name.items():
        script_p = scripts_dir / f"{name}.txt"
        assert script_p.is_file(), f"Missing script {script_p}"
        raw = script_p.read_bytes()
        assert b"\r\n" not in raw, f"Expected LF line endings in {script_p}"
        expected_sha = hashlib.sha256(raw).hexdigest()
        assert entry["source_sha256"] == expected_sha, f"SHA mismatch for {name}"
        cps = resolve_save_checkpoints(entry, checkpoints_cfg=cp_cfg)
        if name.startswith(probes.PREFIX):
            # An automatic console save would change the recorded player input.
            assert entry["disable_end_save"] is True and cps == []
            assert probes.read_probe(scenarios_dir, name)["control"] is False
        elif entry.get("disable_end_save") or name in cp_cfg["disable_end_save_scenarios"]:
            assert not any(cp["name"] == "qa_end" for cp in cps), f"Unexpected qa_end for {name}"
        else:
            assert any(cp["name"] == "qa_end" for cp in cps), f"Missing qa_end for {name}"

    # Verify H-12 s_quest_stages fix keeps confirmed status & adds post-3181 Continue modal dismissal
    qs = by_name["s_quest_stages"]
    assert qs["status"] == "confirmed"
    assert int(qs["exit_frame"]) == 3380
    qs_txt = (scripts_dir / "s_quest_stages.txt").read_text(encoding="utf-8")
    qs_parsed = extract_tier0_actions_from_retail_script(qs_txt)
    assert len(qs_parsed["console_commands"]) == 13
    assert len(qs_parsed["popup_dismiss_frames"]) == 8
    post_shot_moves = [
        ln
        for ln in qs_txt.splitlines()
        if ln.strip() and not ln.strip().startswith("#") and int(ln.split()[0]) > 3181
    ]
    assert any("mouse_move 320 -171" in ln for ln in post_shot_moves)
    assert any("mouse_move 320 -167" in ln for ln in post_shot_moves)
    assert any("mouse_move 320 -174" in ln for ln in post_shot_moves)

    # Verify all 3 new high-yield scenarios (decal_zoo promoted after two build-53 runs, H-75)
    expected_statuses = {
        "s_progression_21skills_levelup": "confirmed",
        "s_combat_formulas_deterministic": "confirmed",
        "s_render_material_decal_zoo_locked": "confirmed",
    }
    for dname, expected_status in expected_statuses.items():
        assert dname in by_name
        entry = by_name[dname]
        assert entry["status"] == expected_status
        assert entry["source"] == "viblivion-qa"
        assert int(entry["world_anchor_frame"]) == 750
        txt = (scripts_dir / f"{dname}.txt").read_text(encoding="utf-8")
        assert "text fw 00038EEE 1" in txt
        assert "text set gamehour to 12" in txt
        assert "0000015E" not in txt.upper()
        assert "timescale 0" not in txt.lower()
        assert dname in cp_cfg["scenarios"]
        shim_txt = extract_shim_script_from_retail_script(
            txt, world_anchor_frame=750, scenario_name=dname
        )
        assert "text fw 00038EEE 1" in shim_txt
        # Idempotent under weather_sync
        _, extra_pins = inject_weather_pins_into_script(
            txt, scenario_name=dname, world_anchor_frame=750
        )
        assert extra_pins == []

    # Scenario-specific content assertions
    prog_txt = (scripts_dir / "s_progression_21skills_levelup.txt").read_text(encoding="utf-8")
    all_21_skills = (
        "Armorer",
        "Athletics",
        "Blade",
        "Block",
        "Blunt",
        "HandToHand",
        "HeavyArmor",
        "Alchemy",
        "Alteration",
        "Conjuration",
        "Destruction",
        "Illusion",
        "Mysticism",
        "Restoration",
        "Acrobatics",
        "LightArmor",
        "Marksman",
        "Mercantile",
        "Security",
        "Sneak",
        "Speechcraft",
    )
    for skill in all_21_skills:
        assert f"AdvSkill {skill} 1" in prog_txt
    assert "player.GetAV" in prog_txt
    assert "LogPlayerStats" in prog_txt
    prog_ov, _ = build_tier0_harness_overrides(
        by_name["s_progression_21skills_levelup"],
        script_text=prog_txt,
        save_checkpoints=resolve_save_checkpoints(
            by_name["s_progression_21skills_levelup"], checkpoints_cfg=cp_cfg
        ),
        harness_mode="shim",
    )
    prog_con = dict((f"{s}:{k}", v) for s, k, v in prog_ov)["General:sHarnessConsole"]
    assert "LogPlayerStats" in prog_con
    assert "save qa_end" in prog_con

    combat_txt = (scripts_dir / "s_combat_formulas_deterministic.txt").read_text(encoding="utf-8")
    assert "prid 00185fe1" in combat_txt and "text disable" in combat_txt
    assert "player.placeatme 0006E912 1 85 0" in combat_txt
    assert "text tai" in combat_txt
    assert "text GetAV Health" in combat_txt

    zoo_txt = (scripts_dir / "s_render_material_decal_zoo_locked.txt").read_text(encoding="utf-8")
    coc_line = next(ln for ln in zoo_txt.splitlines() if "text coc WeyeExterior" in ln)
    coc_fr = int(coc_line.split()[0])
    post_coc_fw = next(
        ln
        for ln in zoo_txt.splitlines()
        if "text fw 00038EEE 1" in ln and int(ln.split()[0]) > coc_fr
    )
    post_coc_tai = next(
        ln
        for ln in zoo_txt.splitlines()
        if "text tai" in ln and int(ln.split()[0]) > int(post_coc_fw.split()[0])
    )
    close_after_tai = next(
        ln
        for ln in zoo_txt.splitlines()
        if "key_up 0x29" in ln and int(ln.split()[0]) > int(post_coc_tai.split()[0])
    )
    ext_shot = int(by_name["s_render_material_decal_zoo_locked"]["shot_frames"][3])
    assert ext_shot - int(close_after_tai.split()[0]) >= 60


def test_apply_weather_pin_shifts_keeps_early_shots_and_teleports_clear() -> None:
    scenarios_dir = DEFAULT_REPO_ROOT / "scenarios"
    by_name = {str(e["name"]): e for e in load_scenario_index(scenarios_dir)}

    # 1. s_fight has early shot 775 before tgm@790 -> must shift >= ready_frame (968)
    fight_sc = by_name["s_fight"]
    fight_txt = (scenarios_dir / "scripts" / "s_fight.txt").read_text(encoding="utf-8")
    ws_fight = apply_weather_pin_shifts(
        fight_txt,
        scenario_name="s_fight",
        world_anchor_frame=int(fight_sc["world_anchor_frame"]),
        shot_frames=[int(f) for f in fight_sc["shot_frames"]],
        exit_frame=int(fight_sc["exit_frame"]),
        save_checkpoints=[{"name": "qa_mid", "frame": 1150, "kind": "situational"}],
    )
    assert len(ws_fight["pin_events"]) == 1
    assert ws_fight["shot_frames"][0] >= ws_fight["pin_events"][0]["ready_frame"]
    assert ws_fight["save_checkpoints"][0]["frame"] > 1150
    assert ws_fight["exit_frame"] > int(fight_sc["exit_frame"])

    # 2. s_city_chorrol shifts post-coc shots, events, and exit_frame synchronously
    ch_sc = by_name["s_city_chorrol"]
    ch_txt = (scenarios_dir / "scripts" / "s_city_chorrol.txt").read_text(encoding="utf-8")
    ws_ch = apply_weather_pin_shifts(
        ch_txt,
        scenario_name="s_city_chorrol",
        world_anchor_frame=int(ch_sc["world_anchor_frame"]),
        shot_frames=[int(f) for f in ch_sc["shot_frames"]],
        exit_frame=int(ch_sc["exit_frame"]),
        save_checkpoints=[{"name": "qa_end", "frame": None, "kind": "end"}],
    )
    assert len(ws_ch["pin_events"]) == 2
    tp_pin = ws_ch["pin_events"][1]
    assert tp_pin["kind"] == "teleport"
    assert ws_ch["shot_frames"][0] >= tp_pin["ready_frame"]
    assert ws_ch["save_checkpoints"][0]["frame"] is None
    assert ws_ch["exit_frame"] >= ws_ch["shot_frames"][-1] + 60


def test_weather_dawn_cloudy_overcast_audio_policy_opts_out() -> None:
    assert "s_weather_dawn_cloudy_overcast_audio" in WEATHER_PIN_OPTOUT_SCENARIOS
    assert "s_menus_tour" in WEATHER_PIN_OPTOUT_SCENARIOS
    assert resolve_weather_policy("s_menus_tour", "800 key_down 0x11\n")["pin_weather"] is False

    scenarios_dir = DEFAULT_REPO_ROOT / "scenarios"
    by_name = {str(e["name"]): e for e in load_scenario_index(scenarios_dir)}
    entry = by_name["s_weather_dawn_cloudy_overcast_audio"]
    assert entry["status"] == "confirmed"
    assert entry.get("weather_sync_opt_out") is True

    script_txt = (
        scenarios_dir / "scripts" / "s_weather_dawn_cloudy_overcast_audio.txt"
    ).read_text(encoding="utf-8")

    for sample in ("800 key_down 0x11\n", script_txt):
        policy = resolve_weather_policy("s_weather_dawn_cloudy_overcast_audio", sample)
        assert policy == {
            "pin_weather": False,
            "weather_id": None,
            "pin_game_hour": False,
            "game_hour": None,
            "reason": "opt_out:s_weather_dawn_cloudy_overcast_audio",
        }
        assert build_weather_pin_commands("s_weather_dawn_cloudy_overcast_audio", sample) == []

    cps = resolve_save_checkpoints(
        entry, config_path=scenarios_dir / "save_checkpoints.json"
    )
    res = apply_weather_pin_shifts(
        script_txt,
        scenario_name="s_weather_dawn_cloudy_overcast_audio",
        world_anchor_frame=int(entry["world_anchor_frame"]),
        shot_frames=[int(f) for f in entry["shot_frames"]],
        exit_frame=int(entry["exit_frame"]),
        save_checkpoints=cps,
    )
    assert res["pin_events"] == []
    assert res["shifts"] == []
    assert res["script_text"] == script_txt
    assert res["shot_frames"] == [int(f) for f in entry["shot_frames"]]
    assert res["exit_frame"] == int(entry["exit_frame"])
    assert res["save_checkpoints"] == cps
    assert "text fw 00038EEE 1" not in res["script_text"]
    assert "text set gamehour to 12" not in res["script_text"]
    assert "text fw 00038EF0 1" in res["script_text"]
    assert "text fw 00038EEC 1" in res["script_text"]



def test_boot_pin_does_not_type_into_a_console_the_script_opened() -> None:
    """H-23 layer 2: s_death_load opens its console at 770, before the boot pin's 775."""
    import re

    from vibqa.weather_sync import inject_weather_pins_into_script

    src = (DEFAULT_REPO_ROOT / "scenarios" / "scripts" / "s_death_load.txt").read_text(encoding="utf-8")
    out, pins = inject_weather_pins_into_script(src, scenario_name="s_death_load")
    assert pins[0]["kind"] == "world_entry" and pins[0]["start_frame"] == 770
    is_open = False
    for line in out.splitlines():
        m = re.match(r"(\d+) (\S+) ?(.*)", line)
        if not m:
            continue
        op, arg = m[2], m[3]
        if op == "key_down" and arg.lower() == "0x29":
            is_open = not is_open
        elif op == "text":
            assert is_open, f"typed into gameplay: {line}"
            if re.match(r"(coc|coe|cow|player\.moveto|moveto) ", arg, re.I):
                is_open = False


def test_bare_moveto_on_a_selected_ref_is_not_a_player_teleport() -> None:
    """H-118: `prid <creature>` + `moveto player ...` moves the creature, so no post-teleport pin."""
    from vibqa.weather_sync import _is_player_teleport

    ev = [
        (100, 0, "text", "prid 00066A0E"),
        (110, 1, "text", "moveto player 60 28 0"),
        (200, 2, "text", "prid player"),
        (210, 3, "text", "moveto 0002B5C7"),
        (300, 4, "text", "coc WeyeExterior"),
        (400, 5, "text", "player.moveto 0004E28E -120 0 0"),
    ]
    assert not _is_player_teleport(ev, 1)
    assert _is_player_teleport(ev, 3)
    assert _is_player_teleport(ev, 4)
    assert _is_player_teleport(ev, 5)
    # No `prid` at all: a bare moveto moves the player (legacy behaviour kept).
    assert _is_player_teleport([(10, 0, "text", "moveto 0002B5C7")], 0)
    assert not _is_player_teleport(ev, 0)


def _h126_script(fw_text_frame: int) -> str:
    """moveto Enter at 1060 (console auto-closes), then the script's own console block with `fw`."""
    open_fr = fw_text_frame - 27
    return (
        "1000 key_down 0x29\n"
        "1004 key_up 0x29\n"
        "1018 text player.moveto 0004E28E -120 0 0\n"
        "1060 key_down 0x1C\n"
        "1064 key_up 0x1C\n"
        f"{open_fr} key_down 0x29\n"
        f"{open_fr + 4} key_up 0x29\n"
        f"{fw_text_frame} text fw 00038EEE 1\n"
        f"{fw_text_frame + 38} key_down 0x1C\n"
        f"{fw_text_frame + 41} key_up 0x1C\n"
        f"{fw_text_frame + 53} key_down 0x29\n"
        f"{fw_text_frame + 57} key_up 0x29\n"
    )


def test_script_fw_after_a_post_teleport_shot_is_not_the_teleports_pin() -> None:
    """H-126 (a): moveto, a shot at +350, then the script's `fw` at +383: the shot saw the re-roll."""
    from vibqa.weather_sync import WEATHER_PIN_RULE, weather_pin_rule_for_script

    shot = 1064 + 350
    script = _h126_script(1064 + 383)
    out = apply_weather_pin_shifts(
        script, scenario_name="s_custom_h126", shot_frames=[shot], exit_frame=2000
    )
    tp = [p for p in out["pin_events"] if p["kind"] == "teleport"]
    assert len(tp) == 1
    assert tp[0]["start_frame"] <= shot
    assert out["shot_frames"][0] >= tp[0]["ready_frame"]
    # The script's own console block and `fw` follow the injected pin, still in order.
    events = [ln.split(None, 2) for ln in out["script_text"].splitlines() if ln and ln[0].isdigit()]
    frames = [int(e[0]) for e in events]
    assert frames == sorted(frames)
    script_fw = [int(e[0]) for e in events if len(e) > 2 and e[2] == "fw 00038EEE 1"][-1]
    assert script_fw > tp[0]["ready_frame"]

    # Rule 2 counted the late `fw` as the pin, so the shot compared a random weather.
    old = _inject_weather_pins_core(
        script, scenario_name="s_custom_h126", shot_frames=[shot], shot_aware_pins=False
    )
    assert not [p for p in old[1] if p["kind"] == "teleport"]
    assert old[3] == [shot]
    assert weather_pin_rule_for_script(script, "s_custom_h126", [shot]) == 3 < WEATHER_PIN_RULE


def test_script_fw_before_the_post_teleport_shot_still_pins_the_teleport() -> None:
    """H-126 (b): the script's `fw` takes effect before the shot, so nothing is injected or shifted."""
    from vibqa.weather_sync import weather_pin_rule_for_script

    shot = 1064 + 350
    script = _h126_script(1064 + 200)
    out = apply_weather_pin_shifts(
        script, scenario_name="s_custom_h126", shot_frames=[shot], exit_frame=2000
    )
    assert not [p for p in out["pin_events"] if p["kind"] == "teleport"]
    assert out["shot_frames"] == [shot]
    assert weather_pin_rule_for_script(script, "s_custom_h126", [shot]) is None


def test_pin_moved_ahead_of_an_early_shot_waits_out_the_teleport_load() -> None:
    """H-126: a shot 15 frames after a teleport (s_belgarr_drift_probe) can't pull its pin into the load."""
    from vibqa.weather_sync import _POST_MOVETO_PIN_GAP_FRAMES, _RETAIL_LOAD_GAP_THRESHOLD

    shot = 1064 + 15
    out = apply_weather_pin_shifts(
        _h126_script(1064 + 383), scenario_name="s_custom_h126", shot_frames=[shot], exit_frame=2000
    )
    tp = next(p for p in out["pin_events"] if p["kind"] == "teleport")
    assert tp["start_frame"] == 1064 + _POST_MOVETO_PIN_GAP_FRAMES
    assert out["shot_frames"][0] >= tp["ready_frame"]
    assert out["shifts"][-1][0] == shot  # the shift starts at the shot, so it moves too

    coc = _h126_script(1064 + 383).replace("player.moveto 0004E28E -120 0 0", "coc WeyeExterior")
    pins = apply_weather_pin_shifts(coc, scenario_name="s_custom_h126", shot_frames=[shot])["pin_events"]
    tp = next(p for p in pins if p["kind"] == "teleport")
    assert tp["start_frame"] == 1064 + _RETAIL_LOAD_GAP_THRESHOLD


def _h142_coc_script(tail: str = "") -> str:
    """s_gre_g51_coc_probe's shape: the script ends on a `coc` (Enter at 930); shots follow the load."""
    return (
        "770 key_down 0x13\n"
        "774 key_up 0x13\n"
        "795 key_down 0x29\n"
        "799 key_up 0x29\n"
        "820 text coc ICMarketDistrict01\n"
        "930 key_down 0x1C\n"
        "934 key_up 0x1C\n"
        f"{tail}"
    )


def test_pin_after_a_coc_that_ends_the_script_waits_out_the_retail_load() -> None:
    """H-142: with no event after the `coc`, the pin went in 15 frames after it, inside the load.

    R#5007 (s_gre_g51_coc_probe): the boot pin shifts the `coc` Enter to 1103; Retail's first
    gameplay frame after the load is 1213, and the old pin ran 1122-1207. Retail dropped it; the
    shim replayed it after the load into gameplay, so `fw 00038EEE 1` walked and jumped the player.
    """
    from vibqa.weather_sync import (
        _POST_CELL_LOAD_PIN_FLOOR_FRAMES,
        WEATHER_PIN_RULE,
        weather_pin_rule_for_script,
    )

    shots = [1150, 1153, 1300]
    script = _h142_coc_script()
    out = apply_weather_pin_shifts(script, scenario_name="s_custom_h142", shot_frames=shots, exit_frame=1360)
    events = [ln.split(None, 2) for ln in out["script_text"].splitlines() if ln and ln[0].isdigit()]
    coc_idx = next(i for i, e in enumerate(events) if len(e) > 2 and e[2].startswith("coc "))
    enter = _h142_enter_frame(out["script_text"])
    assert enter == 1103
    tp = next(p for p in out["pin_events"] if p["kind"] == "teleport")
    retail_load_end = 1213  # R#5007 state.log: mode 1 again at 1213
    assert tp["start_frame"] >= enter + _POST_CELL_LOAD_PIN_FLOOR_FRAMES > retail_load_end
    # The pin's backquote opens the console only after the load.
    assert all(int(e[0]) >= retail_load_end for e in events[coc_idx + 3 :])
    # The shots move past the pin's ready frame, in order.
    assert out["shot_frames"][0] >= tp["ready_frame"]
    assert out["shot_frames"] == sorted(out["shot_frames"])

    old = _inject_weather_pins_core(
        script, scenario_name="s_custom_h142", shot_frames=shots, load_safe_pins=False
    )
    old_tp = next(p for p in old[1] if p["kind"] == "teleport")
    assert (old_tp["start_frame"], old_tp["end_frame"]) == (1122, 1207)  # V#5027's manifest
    assert enter < old_tp["start_frame"] < retail_load_end
    assert weather_pin_rule_for_script(script, "s_custom_h142", shots) == WEATHER_PIN_RULE == 4


def _h142_enter_frame(script_text: str) -> int:
    events = [ln.split(None, 2) for ln in script_text.splitlines() if ln and ln[0].isdigit()]
    coc_idx = next(i for i, e in enumerate(events) if len(e) > 2 and e[2].startswith("coc "))
    return next(int(e[0]) for e in events[coc_idx:] if e[1:] == ["key_down", "0x1C"])


def test_pin_after_a_coc_never_starts_inside_the_load_even_at_the_scripts_next_event() -> None:
    """H-142: the script's next event (H-57) or an early shot (H-126) can't pull the pin into the load."""
    from vibqa.weather_sync import _POST_CELL_LOAD_PIN_FLOOR_FRAMES

    # The script's next input comes 40 frames after the Enter, during the load.
    script = _h142_coc_script("970 key_down 0x11\n1100 key_up 0x11\n")
    out = _inject_weather_pins_core(script, scenario_name="s_custom_h142")
    enter = _h142_enter_frame(out[0])
    tp = next(p for p in out[1] if p["kind"] == "teleport")
    assert tp["start_frame"] == enter + _POST_CELL_LOAD_PIN_FLOOR_FRAMES
    old = _inject_weather_pins_core(script, scenario_name="s_custom_h142", load_safe_pins=False)
    assert next(p for p in old[1] if p["kind"] == "teleport")["start_frame"] == enter + 40

    # A shot 20 frames after the Enter: H-126 already kept the pin 180 frames after the block.
    shot_out = apply_weather_pin_shifts(_h142_coc_script(), scenario_name="s_custom_h142", shot_frames=[950])
    enter = _h142_enter_frame(shot_out["script_text"])
    tp = next(p for p in shot_out["pin_events"] if p["kind"] == "teleport")
    assert tp["start_frame"] == enter + 4 + 180
    assert shot_out["shot_frames"][0] >= tp["ready_frame"]


# Confirmed scenarios added after H-142 (c05a3b4). Their goldens were always captured with the
# load-safe pins, so there is no older golden for this test to protect (H-186).
ADDED_AFTER_H142 = frozenset({"s_shadow_fade_gif", "s_g147_altar_interior"})


def test_load_safe_pins_change_no_confirmed_scenario() -> None:
    """H-142 changes no confirmed scenario's injected inputs, so their goldens stay valid."""
    from vibqa.weather_sync import WEATHER_PIN_RULE, weather_pin_rule_for_script

    index = load_scenario_index(DEFAULT_REPO_ROOT / "scenarios")
    scripts_dir = DEFAULT_REPO_ROOT / "scenarios" / "scripts"
    checked = 0
    for sc in index:
        if sc.get("status") != "confirmed" or not (scripts_dir / f"{sc['name']}.txt").is_file():
            continue
        if sc["name"] in ADDED_AFTER_H142:
            continue
        text = (scripts_dir / f"{sc['name']}.txt").read_text(encoding="utf-8")
        shots = sc.get("shot_frames") or []
        kw = {"scenario_name": sc["name"], "shot_frames": shots}
        new = _inject_weather_pins_core(text, **kw)
        old = _inject_weather_pins_core(text, load_safe_pins=False, **kw)
        assert (new[0], new[3]) == (old[0], old[3]), sc["name"]
        assert weather_pin_rule_for_script(text, sc["name"], shots) != WEATHER_PIN_RULE, sc["name"]
        checked += 1
    assert checked >= 60
