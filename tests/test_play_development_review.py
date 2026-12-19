from vibqa.play import advancement, practice


def _stats():
    return dict(level=2, ready_to_level_up=False, skills=dict.fromkeys(advancement.SKILL_NAMES, 12))


def test_different_jobs_still_prompt_a_review_after_two_full_windows_without_a_rank():
    stats = _stats()
    review = practice.DevelopmentReview()
    for i in range(96):
        assert not review.view(stats)
        rec = _action(i)
        rec["action"] = {"type": "activate"}
        review.observe(rec, stats)
    result = review.view(stats)
    assert result["decisions_without_new_saved_rank"] == 96
    assert result["decisions"] == 48 and "most_repeated_lookup" not in result
    stats["skills"]["Armorer"] += 1
    review.observe(_action(96), stats)
    assert not review.view(stats)


def _action(i):
    action = (
        {"type": "consult", "topic": "alchemy", "query": "Restore Health"} if i % 4 == 0
        else {"type": "go_to", "ref": "00001234"} if i % 4 == 1
        else {"type": "wait", "ms": 5000}
    )
    return {"model_turn": i, "action": action, "result": {"go_to": {"outcome": "timeout"}},
            "before": {"watch": {"i0000000F": 54}}, "after": {"watch": {"i0000000F": 54}}}


def test_cost_of_repeated_searches_survives_movement_but_not_a_verified_rank():
    review = practice.DevelopmentReview()
    stats = _stats()
    for i in range(48):
        assert not review.view(stats)
        review.observe(_action(i), stats)
    result = review.view(stats)
    assert result["decisions"] == 48 and result["gold_change"] == 0
    assert result["most_repeated_lookup"] == {"query": "alchemy restore health", "count": 12}
    assert result["walk_timeouts"] == 12 and result["short_waits"] == 24
    assert review.view(stats) == result  # repeated observation is free
    assert not review.view(dict(stats, ready_to_level_up=True))
    assert not review.view({})
    assert not review.view(dict(stats, skills={**stats["skills"], "Block": 13}))
    stats["skills"]["Block"] += 1
    review.observe(_action(48), stats)
    assert not review.view(stats)


def test_no_income_or_rank_assertion_from_missing_evidence_or_an_interrupted_window():
    stats = _stats()
    for fault in ("gap", "no_skills", "no_money", "job"):
        review = practice.DevelopmentReview()
        for i in range(48):
            rec = _action(i + int(fault == "gap" and i > 20))
            if fault == "job":
                rec["after"]["watch"]["i0000000F"] = 104
            if fault == "no_money":
                rec["before"] = {}
            review.observe(rec, {} if fault == "no_skills" else stats)
        result = review.view(stats)
        if fault == "no_money":
            assert result and "gold_change" not in result
        elif fault == "job":
            assert result["gold_change"] == 50
        else:
            assert not result
