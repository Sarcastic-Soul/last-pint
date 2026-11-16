from lastpint import planner


def pool(n, yes=0.5, tired_every=0):
    return [{"id": f"d{i}", "yes_rate": yes, "show_rate": 0.9, "reply_minutes": 30 + i,
             "asks_30d": 2 if tired_every and i % tired_every == 0 else 0} for i in range(n)]


def sit(slots=12, hours=100.0, prev=None, p=None):
    return planner.build_situation("12 O- donors", slots, hours, 1, prev or [], p if p is not None else pool(60))


def test_select_reaches_target():
    chosen, expected = planner.select_donors(pool(60), 12, {"priority": "balanced", "safety_factor": 1.3,
                                                             "allow_recently_asked": False})
    assert expected >= 12 * 1.3
    assert len(chosen) == 32  # 0.5 each, need 15.6


def test_select_respects_max_size():
    chosen, _ = planner.select_donors(pool(200, yes=0.1), 20, {"priority": "balanced", "safety_factor": 2.5,
                                                                "allow_recently_asked": True}, max_size=40)
    assert len(chosen) == 40


def test_tired_donors_excluded_unless_allowed():
    p = pool(60, tired_every=2)
    chosen, _ = planner.select_donors(p, 12, {"priority": "balanced", "safety_factor": 1.3, "allow_recently_asked": False})
    assert all(c["asks_30d"] < 2 for c in chosen)


def test_guard_clamps_and_forces_widening():
    s = sit(p=pool(10))  # fresh expected 5, far below 12 * 1.3
    policy, notes = planner.guard_policy({"safety_factor": 9, "allow_recently_asked": False, "priority": "zzz",
                                          "wait_minutes": 99999, "reasoning": "x" * 500}, s)
    assert policy["safety_factor"] == 2.5
    assert policy["allow_recently_asked"] is True
    assert policy["priority"] == "balanced"
    assert policy["wait_minutes"] == 50 * 60
    assert len(policy["reasoning"]) <= 240 and policy["reasoning"].endswith("...")
    assert len(notes) == 3


def test_guard_handles_garbage():
    policy, notes = planner.guard_policy({}, sit())
    assert policy["safety_factor"] == 1.3 and policy["wait_minutes"] >= 15 and notes


def test_rule_policy_raises_factor_after_bad_wave():
    prev = [{"invited": 30, "expected_yes": 15.6, "actual_yes": 6}]
    good = planner.rule_policy(sit())
    bad = planner.rule_policy(sit(prev=prev))
    assert bad["safety_factor"] > good["safety_factor"]


def test_reasoning_cut_at_sentence():
    text = "First sentence is here and it is long enough to matter. " * 6
    policy, _ = planner.guard_policy({"reasoning": text}, sit())
    assert policy["reasoning"].endswith(".") and len(policy["reasoning"]) <= 240


def test_guard_turns_flag_off_when_fresh_covers_target():
    # The video's wave 2: fresh pool covers 4 slots x 1.8, yet the model asked to include recently asked donors.
    s = sit(slots=4, p=pool(40))  # fresh expected 20 >= 7.2
    policy, notes = planner.guard_policy({"safety_factor": 1.8, "allow_recently_asked": True, "priority": "balanced",
                                          "wait_minutes": 60, "reasoning": "x"}, s)
    assert policy["allow_recently_asked"] is False
    assert any("already cover" in n for n in notes)
