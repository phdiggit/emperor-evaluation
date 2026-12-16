from copy import deepcopy
from math import isclose
import pytest
from emperor_v4.evaluation.talent_registry_store import talent_profiles_by_ref

from emperor_v4.evaluation.military_talent_value import (
    validate_career_coverage, display_entries, episode_anchors, net_value, refresh_values, result_value, stability_counts, validate_mixed_result, validate_operational_role, validate_adverse_result, outcome_rows, display_net,
)


def result(ref, tier="A", difficulty="D3", direction="positive", **fields):
    row = {"campaign_ref": ref, "capability_episode_ref": ref, "campaign_tier": tier,
            "combat_difficulty": difficulty, "result_direction": direction,
            "consumption_mode": "person_result", "capability_mode": "integrated_command",
            "decisive_relation": "decisive_creator", **fields}
    if direction == "negative":
        row["adverse_result_review"] = {"effect_tier": tier, "basis": "独立构造的本人败果",
            "personal_scope": "本人控制方向", "source_refs": ["synthetic-source"],
            "responsibility_coefficient": {"co_decisive": 0.85, "stage_executor": 0.35,
                "terminal_finisher": 0.5}.get(row["decisive_relation"], 1.0)}
    return row


def mixed_review():
    return {"decision": "mixed_review", "positive_result": "解围目标实际完成",
            "adverse_result": "同周期另一方向失守", "retention": "解围结果保持，失地未恢复",
            "personal_scope": "本人实际指挥的两个阶段", "source_refs": ["synthetic-source"],
            "components": [
                {"direction": "positive", "effect_tier": "A", "combat_difficulty": "D3",
                 "decisive_relation": "decisive_creator", "basis": "实际解围", "source_refs": ["synthetic-source"]},
                {"direction": "negative", "effect_tier": "A", "combat_difficulty": "D3",
                 "basis": "实际失守", "source_refs": ["synthetic-source"],
                 "adverse_result_review": {"effect_tier": "A", "basis": "实际失守",
                     "personal_scope": "本人指挥范围", "source_refs": ["synthetic-source"],
                     "responsibility_coefficient": 1.0}}]}


def operational_review(**overrides):
    return {"status": "QUALIFIED", "constraint": "两路援军无法同时到达",
            "operation": "优先保留渡口预备队并配置两路会合时机", "implementation": "命令采纳后两路按指定时机展开",
            "result_link": "预备队保持渡口并使两路安全会合", "personal_scope": "仅分路与预备队设计",
            "source_refs": ["synthetic-source"], "implemented": True, "outcome_established": True,
            "major_result": True, "failure_established": False, "failure_effect_tier": None, **overrides}


@pytest.mark.parametrize("field", ["operation", "implementation", "result_link", "personal_scope", "source_refs", "implemented", "outcome_established"])
def test_operational_admission_requires_an_implemented_personal_chain(field):
    review = operational_review()
    review.pop(field)
    with pytest.raises(ValueError):
        validate_operational_role(result("synthetic", consumption_mode="operational_result", capability_mode="operational_design",
                                         difficulty=None, operational_role_review=review))


def test_operational_authorization_has_no_credit_and_difficulty_is_not_inherited():
    row = result("synthetic", consumption_mode="operational_result", capability_mode="operational_design", difficulty=None,
                 operational_role_review=operational_review(status="AUTHORIZATION_ONLY"))
    assert result_value(row) == 0
    with pytest.raises(ValueError):
        validate_operational_role(row)
    with pytest.raises(ValueError):
        validate_operational_role({**row, "combat_difficulty": "D3", "operational_role_review": operational_review()})
    assert result_value({**row, "operational_role_review": operational_review(implemented=False)}) == 0
    assert result_value({**row, "operational_role_review": operational_review(outcome_established=False)}) == 0
    with pytest.raises(ValueError):
        validate_operational_role({**row, "operational_role_review": operational_review(major_result=False)})


def test_operational_major_failures_do_not_require_frontline_difficulty():
    positive = result("positive", consumption_mode="operational_result", capability_mode="operational_design", difficulty=None,
                      operational_role_review=operational_review())
    failure = result("failure", direction="negative", consumption_mode="operational_result", capability_mode="operational_design", difficulty=None,
                     role_code="not_in_command_chain", causal_fault="SUPPORTED_DECISION_RESPONSIBILITY",
                     operational_role_review=operational_review(major_result=False, failure_established=True, failure_effect_tier="A"))
    validate_operational_role(positive)
    validate_operational_role(failure)
    counts = stability_counts({"consumed_achievements": [positive], "negative_or_mixed_command_records": [failure]})
    assert counts["major_positive_context_count"] == counts["major_adverse_context_count"] == 1
    assert counts["operational_responsibility_major_failure_count"] == 1
    assert counts["frontline_major_adverse_context_count"] == 0
    assert counts["combined_major_adverse_episode_refs"] == counts["operational_major_adverse_episode_refs"] == ["failure"]
    cost_only = {**failure, "operational_role_review": operational_review(failure_established=False, failure_effect_tier=None)}
    assert stability_counts({"negative_or_mixed_command_records": [cost_only]})["major_adverse_context_count"] == 0


def test_frontline_and_operational_views_of_one_episode_are_not_double_counted():
    front = result("shared", role_code="commander_in_chief")
    op = result("shared", consumption_mode="operational_result", capability_mode="operational_design", difficulty=None,
                operational_role_review=operational_review())
    assert stability_counts({"consumed_achievements": [front, op]})["major_positive_context_count"] == 1


@pytest.mark.parametrize("field", ["positive_result", "adverse_result", "retention", "personal_scope", "source_refs"])
def test_closed_mixed_result_requires_independently_recorded_sides(field):
    review = mixed_review()
    review.pop(field)
    with pytest.raises(ValueError):
        validate_mixed_result(result("synthetic", direction="mixed_review", mixed_result_review=review))


def test_mixed_result_direction_and_pending_boundary():
    row = result("synthetic", direction="mixed_review", mixed_result_review=mixed_review())
    validate_mixed_result(row)
    with pytest.raises(ValueError):
        validate_mixed_result({**row, "mixed_result_review": {**mixed_review(), "decision": "negative"}})
    validate_mixed_result(result("synthetic", direction="mixed_review", detail_status="person_result_required"))


def test_positive_diminishing_and_episode_deduplication():
    rows = [result(str(i)) for i in range(4)]
    p = {"consumed_achievements": rows, "negative_or_mixed_command_records": []}
    assert net_value(p)["net"] == round(sum(.83**i + .4 * .9**i for i in range(4)), 8)
    assert net_value({**p, "consumed_achievements": rows + [deepcopy(rows[0])]}) == net_value(p)
    assert net_value({**p, "consumed_achievements": list(reversed(rows))}) == net_value(p)


def test_operational_does_not_inherit_frontline_difficulty():
    row = result("org", tier="S", consumption_mode="operational_result", decisive_relation="none")
    assert result_value(row) == result_value({**row, "combat_difficulty": "D4"})
    assert isclose(result_value(row), 1.44)


def test_splus_premium_and_shared_positive_queue():
    assert result_value(result("peak", tier="S+", difficulty="D2")) == 4.5
    front = result("front", difficulty="D2")
    operational = result("org", consumption_mode="operational_result")
    value = net_value({"consumed_achievements": [operational, front]})
    assert value["frontline_positive"] == 1
    assert value["operational_positive"] == .3735
    assert value["command_adverse"] == 0
    assert value["net"] == 1.3735


def test_same_episode_uses_strongest_value_without_two_role_credits():
    front = result("shared", difficulty="D2")
    operational = result("shared", tier="S", consumption_mode="operational_result")
    expected = net_value({"consumed_achievements": [operational]})
    assert net_value({"consumed_achievements": [front, operational]}) == expected
    assert net_value({"consumed_achievements": [operational, front]}) == expected


def test_positive_floor_is_value_dependent_in_shared_queue():
    head = [result(str(i), difficulty="D2") for i in range(4)]
    tail = [result(str(i), difficulty="D2") for i in range(4, 9)]
    tail += [result(str(i), consumption_mode="operational_result") for i in range(9, 14)]
    profile = {"consumed_achievements": head + tail}
    value = net_value(profile)
    assert value["frontline_positive"] == round(sum(.83**i for i in range(8)) + .25, 9)
    assert value["operational_positive"] == round(.45 * sum(.83**i for i in range(9, 14)), 9)
    assert net_value({"consumed_achievements": list(reversed(head + tail))}) == value
    extra = net_value({"consumed_achievements": head + tail + [result("extra", difficulty="D2")]})
    assert extra["frontline_positive"] == round(value["frontline_positive"] + .25, 9)
    assert extra["operational_positive"] < value["operational_positive"]


def test_empty_positive_and_uncapped_tail():
    assert not any(net_value({}).values())
    rows = [result(str(i), difficulty="D2") for i in range(5)]
    assert net_value({"consumed_achievements": rows})["net"] == 3.56527021


def test_major_credit_is_limited_and_cannot_cross_domains():
    loss = result("loss", direction="negative")
    rows = [result(str(i), difficulty="D2") for i in range(5)]
    def account(wins):
        return net_value({"consumed_achievements": wins, "negative_or_mixed_command_records": [loss]})
    assert account(rows[:1])["frontline_credit"] == 0
    assert account(rows[:2])["frontline_credit"] == .085
    assert account(rows)["command_adverse"] == -.75
    for change in (dict(consumption_mode="operational_result"), dict(campaign_tier="B"),
                   dict(decisive_relation="stage_executor")):
        assert account([{**row, **change} for row in rows])["command_adverse"] == -1


def test_ordinary_queue_is_independent_of_major_and_advantage():
    big = result("major", direction="negative")
    big["adverse_result_review"]["advantage_review"] = {"basis": "有据的优势"}
    losses = [big, result("a", tier="C", direction="negative"), result("b", tier="B", direction="negative")]
    value = net_value({"negative_or_mixed_command_records": losses})
    assert value["frontline_major"] == 1.25
    assert value["ordinary_adverse"] == .523
    assert value["net"] == -1.773


def test_competition_rank_distinguishes_zero_from_no_evidence():
    def profile(key, positive=True, negative=False, joint=False):
        return dict(profile_ref=key, stability_status="not_reviewed",
                    joint_profile=joint, consumed_achievements=[result(key, difficulty="D2")] if positive else [],
                    negative_or_mixed_command_records=[result(key, direction="negative")] if negative else [])
    people = [profile("a"), profile("b"), profile("zero", negative=True),
              profile("none", False), profile("pair", joint=True)]
    assert [p["military_rank"] for p in refresh_values({"profiles": people})["profiles"]] == [1, 1, 3, None, None]


def test_independent_difficulty_and_loss_prices():
    assert result_value(result("win", tier="S", difficulty="D4")) == 4.8
    assert result_value(result("loss", tier="S", direction="negative")) == -3.6
    assert result_value(result("op", direction="negative", consumption_mode="operational_result")) == -.45


def test_source_conflict_is_neither_positive_nor_a_certain_debit():
    row = result("conflict", direction="mixed_review", causal_fault="NOT_APPLICABLE_SOURCE_CONFLICT")
    assert result_value(row) == 0
    assert episode_anchors([row]) == []
    assert result_value({**row, "result_direction": "positive"}) == 0


def test_objective_shortfall_is_visible_without_inventing_a_loss():
    shortfall = result("shortfall", direction="objective_shortfall", canonical_label="Synthetic unmet objective")
    profile = {"objective_shortfalls": [shortfall]}
    assert net_value(profile)["net"] == 0
    assert stability_counts(profile)["major_adverse_context_count"] == 0
    entries = display_entries(profile)
    assert len(entries) == 1
    assert "目标未成" in entries[0][0]
    assert "不计净值或稳定性败责" in entries[0][1]


def test_positive_and_adverse_phases_keep_both_without_extra_positive_thickness():
    p = {"consumed_achievements": [result("cycle")],
         "negative_or_mixed_command_records": [result("cycle", direction="negative")]}
    value = net_value(p)
    assert value["frontline_positive"] == 1.4
    assert value["operational_positive"] == 0
    assert value["command_adverse"] == -1
    assert value["net"] == .4


def test_refresh_preserves_source_and_stable_identity():
    original = {"profiles": [{"profile_ref": "PROFILE-SYNTHETIC", "person_ref": "PERSON-SYNTHETIC",
        "stability_status": "no_failure",
        "name_aliases": ["example"], "actor_ref_aliases": ["ACTOR-ONE", "ACTOR-ALIAS"],
        "consumed_achievements": [result("e")], "negative_or_mixed_command_records": []}]}
    before = deepcopy(original)
    refreshed = refresh_values(original)
    assert original == before
    assert refreshed["profiles"][0]["person_ref"] == "PERSON-SYNTHETIC"
    assert refreshed["profile_count"] == len(refreshed["profiles"])
    assert "grade_counts" not in refreshed
    assert refreshed["identity_alias_group_count"] == len(refreshed["profiles"])


def test_stability_counts_shared_episode_once_and_excludes_exempt_faults():
    failure = result("loss", direction="negative", role_code="commander_in_chief")
    duplicate = {**failure, "campaign_ref": "parent-alias"}
    exempt = result("exempt", direction="negative", role_code="commander_in_chief", causal_fault="NO_FAULT_EXTERNAL_DISASTER")
    p = {"consumed_achievements": [], "failure_accountability": [failure, duplicate, exempt]}
    counts = stability_counts(p)
    assert counts["major_adverse_context_count"] == counts["commander_responsibility_major_failure_count"] == 1


def test_identity_alias_resolves_to_one_canonical_person_and_fails_on_cycles():
    p = {"profile_ref": "CANONICAL", "person_ref": "PERSON"}
    payload = {"profiles": [p], "identity_aliases": [{"profile_ref": "OLD", "canonical_profile_ref": "CANONICAL"}]}
    index = talent_profiles_by_ref(payload)
    assert index["OLD"] is index["CANONICAL"]
    assert len(payload["profiles"]) == 1
    with pytest.raises(ValueError, match="循环"):
        talent_profiles_by_ref({"profiles": [p], "identity_aliases": [{"profile_ref": "A", "canonical_profile_ref": "B"}, {"profile_ref": "B", "canonical_profile_ref": "A"}]})


def test_mixed_and_split_representations_have_identical_values_and_stability():
    mixed = result("cycle", direction="mixed_review", mixed_result_review=mixed_review(),
                   role_code="commander_in_chief", causal_fault="SUPPORTED_COMMAND_ERROR")
    positive, negative = outcome_rows(mixed)
    single = {"negative_or_mixed_command_records": [mixed]}
    split = {"consumed_achievements": [positive], "negative_or_mixed_command_records": [negative]}
    assert net_value(single) == net_value(split)
    assert stability_counts(single) == stability_counts(split)
    # An explicit projection of the same positive side cannot award another credit.
    assert net_value({**single, "consumed_achievements": [positive]}) == net_value(single)


def test_negative_difficulty_does_not_change_loss_or_responsibility_count():
    rows = [result("loss", difficulty=d, direction="negative", role_code="commander_in_chief")
            for d in (None, "D0", "D1", "D2", "D3", "D4")]
    assert {result_value(row) for row in rows} == {-1}
    assert {stability_counts({"negative_or_mixed_command_records": [row]})[
        "commander_responsibility_major_failure_count"] for row in rows} == {1}


def test_worst_actual_loss_per_episode_is_kept_and_missing_consequence_fails():
    small = result("shared", tier="B", direction="negative", difficulty="D4")
    large = result("shared", tier="S-", direction="negative", difficulty="D0")
    assert net_value({"negative_or_mixed_command_records": [small, large]}) == net_value(
        {"negative_or_mixed_command_records": [large]})
    unknown = {**large, "adverse_result_review": {}}
    with pytest.raises(ValueError):
        result_value(unknown)
    with pytest.raises(ValueError):
        validate_adverse_result(unknown)


@pytest.mark.parametrize("value,expected", [(1.005, "1.00"), (1.015, "1.02"), (-1.015, "-1.02"),
                                             (-.001, "0.00"), (0, "0.00"), (2, "2.00")])
def test_display_net_rounds_decimal_only_for_reading(value, expected):
    assert display_net(value) == expected


def test_display_ties_do_not_replace_exact_ranks():
    from emperor_v4.evaluation.military_talent_value import _assign_ranks
    people = [dict(net_strategic_value=x, consumed_achievements=[result("a")])
              for x in (1.121, 1.124, 1.124)]
    _assign_ranks(people)
    assert {display_net(p["net_strategic_value"]) for p in people} == {"1.12"}
    assert [p["military_rank"] for p in people] == [3, 1, 1]


def test_refresh_updates_major_adverse_presence_without_regrading():
    profile = {"profile_ref": "SYNTHETIC", "person_ref": "PERSON-SYNTHETIC", "person": "合成人物",
               "stability_status": "no_comparable_major_failure_established",
               "negative_or_mixed_command_records": [result("loss", direction="negative", difficulty="D1",
                                                              role_code="commander_in_chief")]}
    current = refresh_values({"profiles": [profile]})["profiles"][0]
    assert current["stability_status"] == "major_adverse_established"
    assert "military_grade" not in current


def test_career_review_requires_evidence_and_distinguishes_missing_review():
    validate_career_coverage({})
    review = {"basis": "已查守城记录", "source_refs": ["本传"]}
    for status in ("SPECIFIC_GAP", "SOURCE_LIMITED"):
        validate_career_coverage({"career_coverage_review": dict(review, status=status)})
        with pytest.raises(ValueError):
            validate_career_coverage({"career_coverage_review": dict(review, status=status, source_refs=[])})
    complete = dict(review, status="COMPLETE")
    with pytest.raises(ValueError):
        validate_career_coverage({"career_coverage_review": complete})
    validate_career_coverage({"career_coverage_review": dict(complete, reviewed_periods=["守城", "撤防"])})


@pytest.mark.parametrize("tier,difficulty,price", [
    ("A", "D3", 1.4), ("A", "D4", 2), ("S-", "D3", 3), ("S-", "D4", 3.65),
])
def test_frontline_price_before_contribution(tier, difficulty, price):
    row = result("win", tier, difficulty, decisive_relation="co_decisive")
    assert result_value(row) == pytest.approx(price * .85)
    assert net_value({"consumed_achievements": [row]})["difficulty_repeat"] == 0


def test_repeat_uses_independent_increments_instead_of_full_result_order():
    wins = [result("a", "S-", "D3"), result("b", "A", "D4"),
            result("c", "A", "D3", decisive_relation="co_decisive"),
            result("a", "A", "D4"), result("d", "B", "D4"),
            result("e", "S", "D4", decisive_relation="stage_executor"),
            result("f", "S", "D4", consumption_mode="operational_result")]
    # Increment order is 1, .8, .34 even though the S- win has the largest raw price.
    expected = .8 * (.90 - .83) + .34 * (.90**2 - .83**2)
    value = net_value({"consumed_achievements": wins})
    assert value["difficulty_repeat"] == pytest.approx(expected)
    assert value == net_value({"consumed_achievements": wins[::-1]})
    assert value["net"] == pytest.approx(value["frontline_positive"] + value["operational_positive"] + expected)
