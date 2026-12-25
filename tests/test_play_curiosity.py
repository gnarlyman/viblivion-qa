from types import SimpleNamespace

import pytest

from vibqa.play import curiosity, progress, session, v3, vision, world


def _obs(mode=1, seq=1, cell="000000A0"):
    return dict(
        seq=seq, frame=seq * 10, frames_run=10, mode=mode, cell_id="0x" + cell,
        valid=dict(player=True, cell=True, im=True, target=True), pos=[0, 0, 0],
        target=dict(ref="0x00000001", form_type=35), top_menu=1009 if mode == 2 else 0,
        delivered=dict(key_down=1, forced_release=1),
    )


def _talk():
    cell = "000000A0"
    return dict(
        seq=1, actor="model", phase="play", model_turn=1, action=dict(type="activate"),
        compiled="turn 1\nframes 10\nstop_on_target 0\n0 key_down 0x39\n1 key_up 0x39\nend",
        before=_obs(), after=_obs(2, 2),
        result=dict(delivered=dict(key_down=1, forced_release=1), stop_reason="menu_opened", frames_run=10,
                    dialogue=dict(outcome="topics", lines=["Hello."])),
        model_obs=dict(mode="game", place="Inn", cell=cell, interior=True,
                       target=dict(name="Pat", ref="00000001", type="NPC_", dead=False, hostile=False)),
        model_obs_after=dict(mode="menu", cell=cell, heard=["Hello."],
                             menu=dict(kind="dialogue", text=["Pat"],
                                       options=[dict(i=0, label="Rumors"), dict(i=1, label="Goodbye")])),
    )


def _session():
    cur = _obs()
    cur["nearby"] = [
        dict(ft=35, ref=f"{i:08X}", pos=[i, 0, 0], dead=d, hostile=h)
        for i, (d, h) in enumerate([(0, 0), (0, 0), (1, 0), (0, 1), (None, 0), (0, None)], 1)
    ]
    return SimpleNamespace(progress=progress.Progress(), cur=cur, world=None, name_of=lambda *_: "Pat")


def _ask(s, **kwargs):
    action = v3.validate_reply_v3(
        dict(action=dict(type="consult", topic="curiosity", **kwargs), why="Look around."), clean=True,
    )["action"]
    answer = session.PlaySession._skill_for(s, action)()
    assert answer["frames"] == answer["steps"] == 0
    return answer


def test_curiosity_uses_live_refs_not_names_and_never_limits_direct_search():
    s = _session()
    assert {p["ref"] for p in _ask(s)["people"]} == {"00000001", "00000002"}
    s.progress.remember_visit(_talk())
    s.cur["cell_id"] = "0x000000B0"
    answer = _ask(s)
    assert [p["ref"] for p in answer["people"]] == ["00000002"]
    assert answer["people"][0]["dead"] is False
    assert answer["people"][0]["hostile"] is False
    # Contact can move. An explicit quest or service search must still be able to reach either Pat.
    assert "00000001" in {h["ref"] for h in vision.survey(s, "living Pat")}
    view = dict(nearby=[], last=dict(result=answer))
    assert v3.nearby_refs(view) == {"00000002"}
    memory = _ask(s, query="Pat")
    assert memory["history"][0]["outcome"] == "topics offered"
    assert not v3.nearby_refs(dict(nearby=[], last=dict(result=memory)))
    assert _ask(s, query="Inn")["count"] == 2  # conversation plus real entry


def test_when_no_local_job_is_listed_preview_one_new_contact_and_keep_past_contacts_available():
    s = _session()
    s.progress.remember_visit(_talk())
    s.cur["nearby"] = s.cur["nearby"][:2]
    s.world = world.World({160: world._Cell("Inn", None, None)}, {}, [])
    s.world._regions = {(False, 160): "Rivertown"}
    s.completed_quests = []
    action = dict(type="consult", topic="jobs", query="Rivertown")
    result = session.PlaySession._skill_for(s, action)()
    assert not result["jobs"] and result["curiosity"]["person"]["ref"] == "00000002"
    view = dict(nearby=[], last=dict(result=result))
    assert v3.nearby_refs(view) == {"00000002"}
    s.cur["nearby"].append(dict(ft=35, ref="00000007", pos=[3, 0, 0], hostile=1, dead=0))
    assert "curiosity" not in session.PlaySession._skill_for(s, action)()
    # Even after older short-term contacts have dropped out, show history, never veto.
    s.progress.contacts.clear()
    view.update(cell="000000B0", target=dict(type="NPC_", ref="00000001", dead=False))
    s.progress.annotate_searches(view)
    assert view["target"]["past_conversation"] == "topics offered"
    assert "00000001" in {h["ref"] for h in vision.survey(s, "living Pat")}


def test_incoming_speaker_change_does_not_assign_a_reply_to_the_previous_person():
    s = _session()
    r = _talk()
    s.progress.remember_visit(r)
    s.progress.remember_visit(dict(
        before=_obs(2), after=_obs(2), model_obs=r["model_obs_after"],
        result=dict(stop_reason="clicked", dialogue=dict(lines=["Not Pat."])),
        action=dict(type="menu_select", option=0),
        model_obs_after=dict(mode="menu", menu=dict(kind="dialogue", text=["Someone else"]),
                             heard=["Not Pat.", "Quest added: Other"]),
    ))
    assert not _ask(s, query="Other")["history"]


@pytest.mark.parametrize("error", ["click", "speaker", "dead", "hostile", "target", "menu", "invalid"])
def test_curiosity_does_not_invent_a_contact_from_aim_or_interruption(error):
    s = _session()
    r = _talk()
    if error == "click":
        r["result"]["delivered"] = {}
    elif error == "speaker":
        r["model_obs_after"]["menu"]["text"] = ["Other"]
    elif error in ("dead", "hostile"):
        r["model_obs"]["target"][error] = True
    elif error == "target":
        r["before"]["target"]["ref"] = "00000002"
    elif error == "menu":
        r["after"]["top_menu"] = 1008
    else:
        r["before"]["valid"]["cell"] = False
    r["decision"] = dict(why="Spoke with Pat and got a quest")
    s.progress.remember_visit(r)
    assert len(_ask(s)["people"]) == 2
    assert not _ask(s, query="Pat")["history"]


def test_remember_only_actual_answer_and_new_notice_during_conversation():
    s = _session()
    r = _talk()
    s.progress.remember_visit(r)
    reply = dict(
        actor="model", phase="play", model_turn=2, before=_obs(2), after=_obs(2),
        model_obs=r["model_obs_after"], action=dict(type="menu_select", option=0),
        result=dict(stop_reason="clicked", dialogue=dict(lines=["Ask the innkeeper."])),
        model_obs_after={**r["model_obs_after"], "heard": ["Ask the innkeeper.", "Quest added: Lost"]},
    )
    s.progress.remember_visit(reply)
    contact = _ask(s, query="Lost")["history"][0]
    assert contact["quest_notice"] == "Quest added: Lost"
    assert contact["topic"] == "Rumors" and contact["reply"] == "Ask the innkeeper."
    reply["model_obs_after"] = dict(cell="000000A0", mode="game", heard=[])
    s.progress.remember_visit(reply)
    reply["model_obs_after"] = {**r["model_obs_after"], "heard": ["Quest added: Other"]}
    s.progress.remember_visit(reply)
    assert not _ask(s, query="Other")["history"]
    # Loading an earlier checkpoint replays only the earlier prefix.
    branch = _session()
    branch.progress.remember_visit(r)
    assert not _ask(branch, query="Lost")["history"]
    assert "quest_notice" not in _ask(branch, query="Pat")["history"][0]


def test_a_confirmed_short_greeting_counts_but_a_stale_notice_does_not():
    s = _session()
    r = _talk()
    r["result"]["dialogue"]["outcome"] = "closed"
    r["model_obs"]["heard"] = ["Quest updated: Old"]
    r["model_obs_after"] = dict(cell="000000A0", mode="game", heard=["Hello.", "Quest updated: Old"])
    s.progress.remember_visit(r)
    assert len(_ask(s)["people"]) == 1
    contact = _ask(s, query="Pat")["history"][0]
    assert contact["outcome"] == "greeting only" and "quest_notice" not in contact
    r["model_obs_after"]["heard"] = []
    other = _session()
    other.progress.remember_visit(r)
    assert len(_ask(other)["people"]) == 2


def test_notice_during_continued_speech_stays_with_the_selected_topic_only():
    r = _talk()
    menu = r["model_obs_after"]
    reply = dict(
        model_obs=menu, action=dict(type="menu_select", option=0),
        result=dict(stop_reason="clicked", dialogue=dict(lines=["A story."], outcome="max_lines")),
        model_obs_after={**menu, "heard": ["A story."]},
    )
    heard = ["Quest updated: Mystery", "Go to the shore."]
    more = dict(
        model_obs=reply["model_obs_after"], action=dict(type="listen"),
        result=dict(dialogue=dict(lines=heard[1:], outcome="topics")),
        model_obs_after={**menu, "heard": heard},
    )
    for finish in (True, False):
        p = progress.Progress()
        p.remember_visit(r)
        if finish:
            p.remember_visit(reply)
        p.remember_visit(more)
        contact = p.curiosity.contacts["00000001"]
        if finish:
            assert contact["quest_notice"] == heard[0] and contact["reply"].endswith(heard[1])
            assert p.recent_briefing()["topic"] == "Rumors" and heard[1] in p.recent_briefing()["reply"]
            for _ in range(4):
                p.remember_visit(dict(action=dict(type="consult"), before=_obs(), after=_obs()))
            p.remember_visit(dict(model_obs_after=dict(heard=heard[:1])))
            assert p.recent_briefing()["topic"] == "Rumors"
        else:
            assert not p.recent_briefing() and "quest_notice" not in contact


def test_repeated_subtitle_at_listen_boundary_is_one_reply():
    p = progress.Progress()
    r = _talk()
    p.remember_visit(r)
    menu = r["model_obs_after"]
    for action in (dict(type="menu_select", option=0), dict(type="listen")):
        p.remember_visit(dict(
            model_obs=menu, action=action,
            result=dict(stop_reason="clicked", dialogue=dict(lines=["One line."], outcome="max_lines")),
            model_obs_after={**menu, "heard": ["One line."]},
        ))
    assert p.curiosity.contacts["00000001"]["reply"] == "One line."


@pytest.mark.parametrize("round_result", [False, True])
def test_repeated_reply_retested_only_after_a_verified_improvement(round_result):
    r = _talk()
    p = progress.Progress()
    p.remember_visit(r)
    view = r["model_obs_after"]
    refusal = dict(
        action=dict(type="menu_select", option=0), model_obs=view,
        result=dict(stop_reason="clicked", dialogue=dict(lines=["No."], outcome="topics")),
        model_obs_after=dict(view, heard=["No."]),
    )

    def topic():
        menu = dict(view["menu"], options=[dict(o) for o in view["menu"]["options"]])
        p.annotate_answers(menu)
        return menu["options"][0]

    def disposition(start, end, name="Pat", delivered=True):
        menu = dict(kind="persuasion", text=["Pat"], options=[dict(i=0, label="Bribe")],
                    persuasion=dict(disposition=start))
        after = dict(menu, text=[name], persuasion=dict(disposition=end))
        result = dict(outcome="clicked")
        if round_result:
            menu.pop("persuasion")
            menu.update(wheel=dict(disposition=start), options=[dict(i=0, reaction="likes", label="Boast")])
            result.update(persuasion_round=dict(start=start, end=end, net=end-start))
        p.remember_visit(dict(
            before=dict(_obs(2), top_menu=1034), after=dict(_obs(2, 2), top_menu=1034),
            action=dict(type="menu_select", option=0), model_obs=dict(menu=menu),
            result=dict(stop_reason="clicked" if delivered else "timeout", go_to=result),
            model_obs_after=dict(menu=after),
        ))

    for _ in range(2):
        p.remember_visit(refusal)
    disposition(47, 47)
    disposition(47, 51, delivered=False)
    disposition(47, 51, name="Other")
    assert topic()["same_reply_count"] == 2
    disposition(47, 51)
    p.remember_visit(r)
    assert topic()["disposition_since_reply"] == [47, 51]
    assert "same_reply_count" not in topic()
    p.remember_visit(refusal)
    assert "disposition_since_reply" not in topic()
    assert "same_reply_count" not in topic()
    assert topic()["same_reply_after_gain"] == [47, 51]
    assert topic()["last_reply"] == "No."

    def history(score, name="Pat"):
        menu = dict(kind="persuasion", text=[name], persuasion=dict(disposition=score))
        p.annotate_answers(menu)
        return menu["persuasion"].get("same_reply_after_gain")

    assert history(51) == {"topic": "Rumors", "from": 47, "to": 51, "reply": "No."}
    assert history(50) is None and history(51, name="Other") is None
    # AI-258: a maxed, still-refused topic marks the bribe as the remaining way past the threshold.
    maxed = dict(kind="persuasion", text=["Pat"], persuasion=dict(
        disposition=51, free_round=False, bribe=dict(gold=21, disposition_bonus=6, disposition_if_paid=57),
    ))
    p.annotate_answers(maxed)
    assert "to 57" in maxed["persuasion"]["bribe"]["likely_worth_it"]
    free = dict(maxed, persuasion=dict(maxed["persuasion"], free_round=True, bribe=dict(gold=21)))
    p.annotate_answers(free)
    assert "likely_worth_it" not in free["persuasion"]["bribe"]
    p.remember_visit(refusal)
    assert topic()["same_reply_count"] == 2
    assert history(51)
    disposition(51, 60)
    assert history(51) is None and "same_reply_after_gain" not in topic()
    p.remember_visit(dict(
        refusal, result=dict(stop_reason="clicked", dialogue=dict(lines=["Sure."], outcome="topics")),
        model_obs_after=dict(view, heard=["Sure."]),
    ))
    assert not history(60) and "same_reply_after_gain" not in topic()
    disposition(60, 65)
    assert "disposition_since_reply" in topic()
    disposition(65, 50)
    assert "disposition_since_reply" not in topic()


def test_already_heard_topics_are_marked_for_a_new_speaker_too():
    """Some shared dialogue topics are greyed after an earlier NPC answered them."""
    memory = curiosity.Memory()
    memory.contacts.update({
        "00000001": {"person": "Tsavi"},
        "00000002": {"person": "Dagail"},
    })
    memory._answers["00000001", "Rumors"] = curiosity._Answer(
        "The Emperor and his sons are dead.", closed=False, count=1
    )
    memory._speaker = "00000002"
    menu = {"kind": "dialogue", "text": ["Dagail"], "options": [
        {"i": 0, "label": "Rumors"}, {"i": 1, "label": "Visions"}, {"i": 2, "label": "Goodbye"},
    ]}
    memory.annotate(menu)
    rumors, visions, goodbye = menu["options"]
    assert rumors["already_heard"] is True and rumors["heard_before"] == 1
    assert rumors["heard_from"] == ["Tsavi"]
    assert "heard_from_this_npc" not in rumors
    assert visions == {"i": 1, "label": "Visions"} and goodbye == {"i": 2, "label": "Goodbye"}
    memory._speaker = "00000001"
    same = {"kind": "dialogue", "text": ["Tsavi"], "options": [{"i": 0, "label": "Rumors"}]}
    memory.annotate(same)
    assert same["options"][0]["already_heard"] is True
    assert same["options"][0]["heard_from_this_npc"] is True


def test_repeated_topic_is_visible_at_the_same_living_speaker_after_goodbye():
    p = progress.Progress()
    meeting = _talk()
    view = meeting["model_obs_after"]
    p.remember_visit(meeting)
    reply = dict(
        action=dict(type="menu_select", option=0), model_obs=view,
        result=dict(stop_reason="clicked", dialogue=dict(lines=["No."], outcome="topics")),
        model_obs_after=dict(view, heard=["No."]),
    )

    def report(**changes):
        target = dict(meeting["model_obs"]["target"], **changes)
        p.annotate_searches(dict(mode="game", target=target))
        return target.get("repeated_topic")

    p.remember_visit(reply)
    assert not report()
    p.remember_visit(reply)
    p.remember_visit(dict(model_obs_after=dict(mode="game")))
    assert report() == {"topic": "Rumors", "reply": "No.", "count": 2}
    assert not report(ref="00000002") and not report(name="Alex")
    assert not report(dead=True) and not report(hostile=True) and not report(hostile=None)
    p.remember_visit(dict(model_obs_after=dict(mode="game", heard=["Quest updated: Mystery"])))
    assert not report()


def test_past_persuasion_is_a_quote_for_the_same_speaker_and_never_a_live_balance():
    p = progress.Progress()
    meeting = _talk()
    view = meeting["model_obs_after"]
    p.remember_visit(meeting)
    reply = dict(
        action=dict(type="menu_select", option=0), model_obs=view,
        result=dict(stop_reason="clicked", dialogue=dict(lines=["No."], outcome="topics")),
        model_obs_after=dict(view, heard=["No."]),
    )
    p.remember_visit(reply)
    p.remember_visit(reply)
    person = meeting["model_obs"]["target"]

    def recalled():
        return p.curiosity.repeated_topic(person).get("previous_persuasion")

    offer = dict(disposition=51, free_round=False, bribe=dict(gold=12, disposition_bonus=8, gold_if_paid=3))
    menu = dict(kind="persuasion", text=["Pat"], persuasion=offer, options=[dict(i=1, label="Bribe")])
    quote = dict(model_obs=dict(menu=menu), before=dict(_obs(2), top_menu=1034), model_obs_after=view,
                 action=dict(type="menu_select", option=0))
    for invalid in [dict(text=["Other"]), dict(options=[]), dict(persuasion=dict(offer, disposition=200)),
                    dict(persuasion=dict(offer, bribe=dict(gold=False, disposition_bonus=9)))]:
        p.remember_visit(dict(quote, model_obs=dict(menu=dict(menu, **invalid))))
        assert not recalled()
    p.remember_visit(dict(quote, before=_obs(2)))
    assert not recalled()
    p.remember_visit(quote)
    p.remember_visit(meeting)
    assert recalled() == {"disposition": 51, "free_round": False, "bribe_gold": 12, "offered_bonus": 8}
    assert p.curiosity.meeting("living Pat")["previous_persuasion"] == recalled()
    assert not p.curiosity.meeting("living Pa")
    assert not p.curiosity.repeated_topic(dict(person, name="Alex"))
    assert not p.curiosity.repeated_topic(dict(person, dead=True))
    p.remember_visit(dict(quote, model_obs=dict(menu=dict(menu, persuasion=dict(offer, disposition=55)))))
    assert recalled()["disposition"] == 55


def test_only_a_live_bribe_quote_and_complete_purse_show_the_projected_balance():
    def offer(coins, complete=True, price=17):
        option = {"gold": price, "disposition_bonus": 7}
        menu = dict(kind="persuasion", persuasion=dict(bribe=option))
        items = dict(items_complete=complete, items=[dict(id="0000000F", count=coins)])
        progress.Progress().annotate_answers(menu, items)
        return option

    assert offer(23)["gold_if_paid"] == 6
    assert offer(17)["gold_if_paid"] == 0
    assert "gold_if_paid" not in offer(16)
    assert "gold_if_paid" not in offer(23, complete=False)
    assert "gold_if_paid" not in offer(23, price=None)


def test_disposition_feedback_preserves_a_closed_topic_across_an_intervening_answer():
    p = progress.Progress()
    greeting = _talk()
    view = greeting["model_obs_after"]
    view["menu"]["options"].append(dict(i=2, label="Town"))
    p.remember_visit(greeting)
    p.remember_visit(dict(
        model_obs=view, action=dict(type="menu_select", option=0),
        result=dict(stop_reason="clicked", dialogue=dict(outcome="closed", lines=["I won't tell you."])),
        model_obs_after=dict(mode="game", heard=["I won't tell you."]),
    ))
    p.remember_visit(greeting)
    p.remember_visit(dict(
        model_obs=view, action=dict(type="menu_select", option=2),
        result=dict(stop_reason="clicked", dialogue=dict(outcome="topics", lines=["It's a pleasant town."])),
        model_obs_after=dict(view, heard=["It's a pleasant town."]),
    ))
    menu = dict(kind="persuasion", text=["Pat"], options=[dict(i=0, label="Bribe")])
    p.remember_visit(dict(
        before=dict(_obs(2), top_menu=1034), after=dict(_obs(2, 2), top_menu=1034),
        action=dict(type="menu_select", option=0),
        result=dict(stop_reason="clicked", go_to={"outcome": "clicked"}),
        model_obs=dict(menu=dict(menu, persuasion=dict(disposition=40))),
        model_obs_after=dict(menu=dict(menu, persuasion=dict(disposition=50))),
    ))
    shown = dict(view["menu"], options=[dict(o) for o in view["menu"]["options"]])
    p.annotate_answers(shown)
    topic, _, town = shown["options"]
    assert topic["disposition_since_reply"] == [40, 50] and topic["last_reply"] == "I won't tell you."
    assert "disposition_since_reply" not in town


@pytest.mark.parametrize("closed", [False, True])
def test_persuasion_is_an_option_when_the_same_answer_repeats_or_ends_the_exchange(closed):
    p = progress.Progress()
    greeting = _talk()
    view = greeting["model_obs_after"]
    view["menu"]["options"].append(dict(i=2, label="Persuasion"))
    response = dict(
        model_obs=view, action=dict(type="menu_select", option=0),
        result=dict(stop_reason="clicked", dialogue=dict(
            lines=["No."], outcome="closed" if closed else "topics",
        )),
        model_obs_after=dict(mode="game", heard=["No."]) if closed else dict(view, heard=["No."]),
    )

    def dialogue():
        shown = dict(view["menu"], options=[dict(o) for o in view["menu"]["options"]])
        p.annotate_answers(shown)
        return shown

    p.remember_visit(greeting)
    assert "persuasion_option" not in dialogue()
    p.remember_visit(response)
    if closed:
        p.remember_visit(greeting)
    else:
        assert "persuasion_option" not in dialogue()
        p.remember_visit(response)
    shown = dialogue()
    assert shown["options"][0]["last_reply"] == "No."
    option = shown["persuasion_option"]
    assert "for_topic" not in option and option["option"] == 2
    assert "free" in option["check"] and "can fall" in option["check"]
    view["menu"]["options"].pop()
    assert "persuasion_option" not in dialogue()
    view["menu"]["options"].append(dict(i=2, label="Persuasion"))
    p.remember_visit(dict(model_obs_after=dict(mode="game", heard=["Quest updated: Mystery"])))
    p.remember_visit(greeting)
    assert "persuasion_option" not in dialogue()


def test_heard_hours_survive_without_a_quest_notice_and_qualify_a_schedule_miss():
    s = _session()
    r = _talk()
    r["model_obs_after"]["menu"]["options"][0]["label"] = "Captain Holt"
    r["model_obs_after"]["menu"]["options"].append(dict(i=2, label="Persuasion"))
    hours = "The captain receives visitors from 8 in the morning until 5 in the evening."
    lines = [hours, "You may wait here."]
    response = dict(
        model_obs=r["model_obs_after"], action=dict(type="menu_select", option=0),
        result=dict(stop_reason="clicked", dialogue=dict(lines=lines, outcome="topics")),
        model_obs_after=dict(r["model_obs_after"], heard=lines),
    )
    s.cur.update(nearby=[])
    s.turns = []
    s.world = SimpleNamespace(schedule=lambda *a: {
        "name": "Captain Joan Holt", "possible_places": [{"place": "Inn", "hours": "20:00-00:00"}],
    })
    check = session.PlaySession._skill_for(s, dict(type="survey", query="living Captain Holt"))
    ask = session.PlaySession._skill_for(s, dict(type="consult", topic="briefings", query="Pat"))
    p = s.progress
    p.remember_visit(response)  # no authenticated greeting
    p.remember_visit(r)
    p.remember_visit(dict(response, model_obs_after={**r["model_obs_after"], "heard": lines[1:]}))
    assert not ask()["count"] and "reported_hours" not in check()["schedule_leads"]
    p.remember_visit(response)
    p.remember_visit(response)
    p.annotate_answers(r["model_obs_after"]["menu"])
    assert "persuasion_option" not in r["model_obs_after"]["menu"]
    report = {"speaker": "Pat", "topic": "Captain Holt", "reply": hours}
    assert ask()["briefings"] == [report] and "quest" not in ask()["source"]
    assert p.briefings("captain holt", 1)["briefings"] == [report]
    assert not p.briefings("", 1)["count"] and not p.recent_briefing()
    leads = check()["schedule_leads"]
    assert leads["reported_hours"] == report and "20:00" in leads["possible_places"][0]["hours"]
    assert "wait_hour" in leads["check"]
    s.world.schedule = lambda *a: {"name": "Captain Holtson"}
    assert "reported_hours" not in check()["schedule_leads"]
    s.world.schedule = lambda *a: {"name": "Captain Joan Holt"}
    p.remember_visit(dict(response, model_obs_after={**r["model_obs_after"], "heard": ["Try tomorrow."]},
                          result=dict(stop_reason="clicked", dialogue=dict(lines=["Try tomorrow."]))))
    assert "reported_hours" not in check()["schedule_leads"] and not ask()["count"]


def test_repeated_topic_closing_dialogue_survives_reopening_without_blocking_a_new_quest():
    s = _session()
    p = s.progress
    r = _talk()
    menu = r["model_obs_after"]["menu"]
    refusal = dict(
        model_obs=r["model_obs_after"], action=dict(type="menu_select", option=0),
        result=dict(stop_reason="clicked", dialogue=dict(lines=["No."], outcome="closed")),
        model_obs_after=dict(mode="game", cell="000000A0", heard=["No."]),
    )
    for _ in range(2):
        p.remember_visit(r)
        p.remember_visit(refusal)
    p.remember_visit(r)
    shown = {**menu, "options": [dict(o) for o in menu["options"]]}
    p.annotate_answers(shown)
    assert shown["options"][0]["same_reply_then_closed"] == 2
    assert shown["options"][0]["last_reply"] == "No."
    assert len(shown["options"]) == 2
    p.remember_visit(dict(model_obs_after=dict(mode="game", heard=["Quest updated: Mystery"])))
    p.remember_visit(r)
    p.annotate_answers(menu)
    assert "same_reply_then_closed" not in menu["options"][0]


def test_curiosity_tracks_cells_not_door_targets_or_names_and_limits_results():
    s = _session()
    for i in range(10):
        r = _talk()
        cell = f"{160 + i:08X}"
        r["model_obs"].update(cell=cell, target=dict(type="DOOR", leads_to="Bank"))
        r["before"] = _obs(cell=cell)
        s.progress.remember_visit(r)
    assert len(s.progress.curiosity.visited) == 10
    assert not _ask(s, query="Bank")["history"]
    result = _ask(s, query="Inn")
    assert result["count"] == 10 and len(result["history"]) == 4
    assert len(_ask(s, query="Inn", page=3)["history"]) == 2
    s.cur["mode"] = 2
    assert not _ask(s).get("people")


def test_prior_meeting_can_fill_gaps_in_a_daily_schedule_but_is_not_a_live_target():
    s = _session()
    r = _talk()
    r["model_obs"]["game_clock"] = "12:42"
    s.progress.remember_visit(r)
    s.cur.update(nearby=[], cell_id="0x000000C0")
    s.turns = []
    s.world = SimpleNamespace(schedule=lambda *a: {"possible_places": [{"place": "Inn", "hours": "00-02"}]})
    read = session.PlaySession._skill_for(s, dict(type="survey", query="living Pat"))
    result = read()
    assert not s.survey and result["schedule_leads"]
    assert result["previous_meeting"] == {"person": "Pat", "place": "Inn", "game_clock": "12:42"}
    partial = session.PlaySession._skill_for(s, dict(type="survey", query="living P"))
    assert "previous_meeting" not in partial()
    # Two distinct actors with the same name do not resolve to either.
    r["model_obs"]["target"]["ref"] = r["before"]["target"]["ref"] = "00000002"
    s.progress.remember_visit(r)
    assert "previous_meeting" not in read()


def test_towns_require_live_map_access_and_prioritize_unvisited(monkeypatch):
    from vibqa.play import world_map

    s = _session()
    places = [("Here", dict(map_icon_row=2)), ("New East Gate", dict(map_icon_row=2)),
              ("Far", dict(map_icon_row=1)), ("Newish", dict(map_icon_row=2))]
    cells = {k: world._Cell("Inn", None, None) for k in range(160, 166)}
    providers = {f"{k:08X}": {} for k in cells}
    records = [world._Record(k, k, "NPC_", "Pat", (0, 0, 0)) for k in cells]
    s.world = world.World(cells, {}, records, providers=providers)
    s.world._regions = {(False, k): ["Here", "New", "Far"][(k - 160) // 2] for k in cells}
    s.progress.remember_visit(_talk())
    assert _ask(s, query="towns")["outcome"] == "open_world_map"
    monkeypatch.setattr(world_map, "_destinations", lambda _: ({}, places))
    towns = _ask(s, query="towns")["towns"]
    assert [t["destination"] for t in towns] == ["New East Gate", "Here"]
    assert towns[0]["interiors_seen"] == 0 and towns[1]["interiors_seen"] == 1


def test_a_step_of_a_quest_makes_what_was_heard_worth_asking_again():
    # onward_try_010: "Mountain Lions" had been heard before Quill-Weave was seen with the meat.
    memory = curiosity.Memory()
    memory.contacts["00000001"], memory._speaker = {"person": "Pat"}, "00000001"
    options = [dict(i=0, label="Mountain Lions")]
    for box in (False, True):
        memory._answers["00000001", "Mountain Lions"] = curiosity._Answer("I know nothing.", False, 1)
        after = {**_obs(2, 2), "top_menu": 1011, "menu_tiles": [
            dict(n="qadd_quest_message", s="Quest updated", v=1)]} if box else _obs()
        memory.observe(dict(action=dict(type="loot"), before=_obs(), after=after))
        memory._speaker = "00000001"
        menu = dict(kind="dialogue", text=["Pat"], options=[dict(o) for o in options])
        memory.annotate(menu)
        assert menu["options"][0].get("already_heard") is (None if box else True)


def test_a_topic_that_ends_in_a_choice_is_not_over():
    # life_01_035 asked Chanel "Accuse", said no for now, and the harness ended the talk for her.
    s = _session()
    talk = _talk()
    talk["model_obs_after"]["menu"]["options"].insert(0, dict(i=2, label="Accuse"))
    s.progress.remember_visit(talk)
    memory = s.progress.curiosity
    yes_no = dict(kind="dialogue", text=["Pat"], options=[dict(i=0, label="Yes."), dict(i=1, label="No.")])

    def click(topic, option, menu, following):
        memory.observe(dict(
            seq=2, actor="model", action=dict(type="menu_select", option=option),
            before=_obs(2), after=_obs(2, 2),
            result=dict(stop_reason="clicked", dialogue=dict(outcome="topics", lines=[f"{topic}?"])),
            model_obs=dict(mode="menu", menu=menu),
            model_obs_after=dict(mode="menu", heard=[f"{topic}?"], menu=following)))

    list_ = talk["model_obs_after"]["menu"]
    click("Accuse", 2, list_, yes_no)
    assert memory.choices == {("00000001", "Accuse")} and ("00000001", "Accuse") not in memory._answers
    click("Rumors", 0, list_, list_)
    assert ("00000001", "Rumors") in memory._answers and len(memory.choices) == 1
