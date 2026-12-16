"""Current-record net-value calculation and same-value reading view.

This module never discovers people, compiles battle facts, or adjudicates grades.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from emperor_v4.evaluation.talent_registry_store import load_talent_registry, write_talent_registry, talent_profiles_by_ref
from emperor_v4.evaluation.profile_m1_stability import verify_failure_aliases
from emperor_v4.evaluation.military_public_text import registered_military_display

TIER_VALUE = {"C": 0.15, "B": 0.4, "A": 1.0, "S-": 2.2, "S": 3.6, "S+": 4.5}
TIER_ORDER = {tier: i for i, tier in enumerate(TIER_VALUE)}
DIFFICULTY = {"D0": 0.55, "D1": 0.75, "D2": 1.0, "D3": 1.25, "D4": 1.5}
CONTRIBUTION = {"decisive_creator": 1.0, "decisive_successor": 1.0, "co_decisive": 0.85,
                "terminal_finisher": 0.5, "stage_executor": 0.35}
CAPABILITY_MODES = {"integrated_command", "independent_direction", "operational_design",
                    "tactical_execution", "authorization_only", "nominal_only", "unresolved"}
PENDING_STATUSES = {"person_result_required", "failure_review_required", "source_conflict_unresolved"}
POSITIVE_PRICE = {**TIER_VALUE, "S": 3.2}
FRONTLINE_PRICES = {("A", "D3"): 1.40, ("A", "D4"): 2.00,
                    ("S-", "D3"): 3.00, ("S-", "D4"): 3.65}
DECISIVE_ROLES = {"decisive_creator", "decisive_successor", "co_decisive"}
VALUE_VERSION = "MILITARY-VALUE-V3.1"
VALUE_POLICY = {"positive": "shared_0.83_with_value_floor", "negative": "major_by_domain_minor_0.82",
                "difficulty_repeat": "frontline_decisive_A_or_higher_D3_D4_increment_0.90_minus_0.83",
                "mixed": "separate_adjudicated_sides_one_episode", "comparison": "competition_rank_8_decimals",
                "reliability": "independent_adjudication_not_net_value"}
ROLE_LABELS = {"commander_in_chief": "主帅", "principal_commander": "主将",
               "supporting_commander": "从攻", "participant": "参与者",
               "not_in_command_chain": "非前线指挥链", "command_unresolved": "指挥未决"}
ABILITY_LABELS = {"high_ceiling_with_major_adverse": "高峰伴重大败绩",
                  "high_peak_with_major_failure": "高峰伴重大败绩",
                  "single_strategic_peak": "单一战略高峰",
                  "sustained_multi_campaign_command": "持续多战役统帅",
                  "multi_campaign_validation": "多战役复验",
                  "multi_campaign_validated": "多战役复验",
                  "operational_architect": "战争统筹型",
                  "single_major_command_result": "单项重大成果",
                  "limited_realized_evidence": "已实现证据有限"}


def source_conflict(row: Mapping[str, Any]) -> bool:
    return "SOURCE_CONFLICT" in str(row.get("causal_fault") or "").upper()


def is_pending(row: Mapping[str, Any]) -> bool:
    review = row.get("operational_role_review")
    if review is not None and row.get("result_direction") in {"positive", "negative", "mixed_review"}:
        if review.get("status") != "QUALIFIED" or review.get("implemented") is not True or review.get("outcome_established") is not True:
            return True
        if row.get("result_direction") in {"negative", "mixed_review"} and review.get("failure_established") is not True:
            return True
    return str(row.get("detail_status") or "") in PENDING_STATUSES or source_conflict(row)


def episode_ref(row: Mapping[str, Any]) -> str:
    value = row.get("capability_episode_ref") or row.get("achievement_group_ref") or row.get("campaign_ref")
    if not value:
        raise ValueError("军事人才结果缺少能力情境和战役引用")
    return str(value)


def adverse_responsibility(row: Mapping[str, Any]) -> float:
    explicit = CONTRIBUTION.get(str(row.get("decisive_relation")), 0.0)
    if explicit:
        return explicit
    return {"integrated_command": 1.0, "independent_direction": 0.85,
            "operational_design": 1.0, "tactical_execution": 0.35,
            "authorization_only": 0.0, "nominal_only": 0.0, "unresolved": 0.0}.get(
                str(row.get("capability_mode")), 0.0)


def outcome_rows(row: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Project adjudicated sides; mixed is a description, never a discount."""
    if row.get("result_direction") != "mixed_review" or is_pending(row):
        return [dict(row)]
    validate_mixed_result(row)
    result = []
    for component in row["mixed_result_review"]["components"]:
        item = {**row, **component}
        item["campaign_tier"] = component["effect_tier"]
        item["result_direction"] = component["direction"]
        if item["consumption_mode"] == "operational_result":
            review = dict(item["operational_role_review"])
            review["major_result"] = component["direction"] == "positive" and TIER_ORDER[component["effect_tier"]] >= TIER_ORDER["A"]
            review["failure_effect_tier"] = component["effect_tier"] if component["direction"] == "negative" else None
            item["operational_role_review"] = review
        result.append(item)
    return result


def positive_results(profile: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [item for row in [*profile.get("consumed_achievements", []),
                            *profile.get("negative_or_mixed_command_records", [])]
            for item in outcome_rows(row) if item.get("result_direction") == "positive"]


def adverse_results(profile: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [item for row in profile.get("negative_or_mixed_command_records", profile.get("failure_accountability", []))
            for item in outcome_rows(row) if item.get("result_direction") == "negative"]


def result_value(row: Mapping[str, Any]) -> float:
    if is_pending(row):
        return 0.0
    tier = POSITIVE_PRICE.get(str(row.get("campaign_tier")), 0.0)
    direction = row.get("result_direction")
    if direction == "mixed_review":
        return float(sum(Decimal(str(result_value(item))) for item in outcome_rows(row)))
    if direction == "negative":
        review = row.get("adverse_result_review") or {}
        if review.get("effect_tier") not in TIER_VALUE:
            raise ValueError("已闭败果缺少本人实际后果档")
        tier = TIER_VALUE[review["effect_tier"]]
        responsibility = review.get("responsibility_coefficient")
        if responsibility not in CONTRIBUTION.values():
            raise ValueError("已闭败果缺少已裁结果责任系数")
        return _product(tier, 0.45 if row.get("consumption_mode") == "operational_result" else 1,
                        responsibility, -1.25 if review.get("advantage_review") else -1)
    if row.get("consumption_mode") == "operational_result":
        return _product(tier, 0.45, 1.0 if direction == "positive" else 0.0)
    # An ungraded difficulty is not a D2 capability gate; the existing net-value
    # convention only applies the unmodified result base, without a difficulty premium.
    multiplier = DIFFICULTY.get(str(row.get("combat_difficulty")), 1.0)
    if direction == "positive":
        price = FRONTLINE_PRICES.get((row.get("campaign_tier"), row.get("combat_difficulty")))
        contribution = CONTRIBUTION.get(str(row.get("decisive_relation")), 0.0)
        return _product(price, contribution) if price is not None else _product(tier, multiplier, contribution)
    return 0.0


def _product(*factors: float) -> float:
    value = Decimal(1)
    for factor in factors:
        value *= Decimal(str(factor))
    return float(value)


def episode_anchors(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        if not is_pending(row):
            groups[episode_ref(row)].append(row)
    anchors = []
    for ref, group in groups.items():
        def key(row: Mapping[str, Any]) -> tuple:
            if row.get("result_direction") == "negative":
                return (abs(result_value(row)), 0, 0, 0, str(row.get("campaign_ref")))
            primary = row.get("decisive_relation") in {"decisive_creator", "decisive_successor", "co_decisive"} and row.get("capability_mode") not in {"operational_design", "authorization_only", "nominal_only", "unresolved"}
            return (primary, TIER_ORDER.get(str(row.get("campaign_tier")), -1),
                    list(DIFFICULTY).index(row["combat_difficulty"]) if row.get("combat_difficulty") in DIFFICULTY else -1,
                    result_value(row), str(row.get("campaign_ref")))
        anchor = dict(max(group, key=key))
        anchor.update(capability_episode_ref=ref, episode_result_count=len(group))
        anchors.append(anchor)
    return sorted(anchors, key=episode_ref)


def _positive_queue(rows: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """One strongest result per episode, one queue and one shared ranking."""
    groups: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        if not is_pending(row) and row.get("result_direction") == "positive":
            groups[episode_ref(row)].append(row)
    def representative_key(row: Mapping[str, Any]) -> tuple:
        return (result_value(row), str(row.get("campaign_ref")), str(row.get("consumption_mode")))
    representatives = [max(group, key=representative_key) for group in groups.values()]
    representatives.sort(key=lambda row: (-result_value(row), episode_ref(row), str(row.get("campaign_ref"))))
    return representatives


def _operational(row: Mapping[str, Any]) -> bool:
    return row.get("consumption_mode") == "operational_result"


def _credit(values: list[float], loss: float) -> float:
    """Share the debit across qualifying wins, filling small wins first."""
    amounts = []
    for i, value in enumerate(sorted(values)):
        amount = min(value, loss / (len(values) - i))
        amounts.append(amount)
        loss -= amount
    allocated = sum(amounts)
    weighted = sum(x * .83**i for i, x in enumerate(reversed(amounts)))
    return min(.25 * allocated, allocated - weighted)


def _weighted(queue: Sequence[Mapping[str, Any]]) -> list[float]:
    return [x * max(.83**i, min(.25, .625 * (x - .60)))
            for i, x in enumerate(map(result_value, queue))]


def _difficulty_repeat(queue: Sequence[Mapping[str, Any]]) -> float:
    """Reweight only difficulty increments of independent frontline wins."""
    increments = sorted((
        result_value(r) - _product(POSITIVE_PRICE[r["campaign_tier"]], CONTRIBUTION[r["decisive_relation"]])
        for r in queue if not _operational(r) and r.get("decisive_relation") in DECISIVE_ROLES
        and r.get("campaign_tier") in {"A", "S-", "S", "S+"}
        and r.get("combat_difficulty") in {"D3", "D4"}
    ), reverse=True)
    return sum(delta * (.90**i - .83**i) for i, delta in enumerate(increments))


def net_value(profile: Mapping[str, Any]) -> dict[str, float]:
    queue = _positive_queue(positive_results(profile))
    amounts = _weighted(queue)
    positive = round(sum(amounts), 9)
    frontline = sum(x for r, x in zip(queue, amounts) if not _operational(r))
    major = [0., 0.]
    minor = []
    for row in episode_anchors(adverse_results(profile)):
        cost = -result_value(row)
        if row["adverse_result_review"]["effect_tier"] in ("B", "C"):
            minor.append(cost)
        else:
            major[_operational(row)] += cost
    ordinary = sum(x * .82**i for i, x in enumerate(sorted(minor, reverse=True)))
    gross = round(sum(major) + ordinary, 8)
    credits = []
    for op in (False, True):
        wins = [result_value(r) for r in queue if _operational(r) == op
                and r["campaign_tier"] not in ("B", "C")
                and (op or r.get("decisive_relation") in DECISIVE_ROLES)]
        credits.append(_credit(wins, round(major[op], 8)))
    repeat = _difficulty_repeat(queue)
    base_net = round(positive - gross + credits[0] + credits[1], 8)
    return {"frontline_positive": round(frontline, 9),
            "operational_positive": round(sum(amounts) - frontline, 9),
            "command_adverse": round(sum(credits) - gross, 8),
            "frontline_major": round(major[0], 8), "operational_major": round(major[1], 8),
            "ordinary_adverse": round(ordinary, 8), "frontline_credit": round(credits[0], 9),
            "operational_credit": round(credits[1], 9),
            "difficulty_repeat": round(repeat, 9),
            "net": round(base_net + repeat, 8)}


def _assign_ranks(profiles: Sequence[dict[str, Any]]) -> None:
    eligible = []
    for p in profiles:
        p["military_rank"] = None
        if not p.get("joint_profile") and any(not is_pending(r) for r in positive_results(p) + adverse_results(p)):
            eligible.append(p)
    last = None
    for index, p in enumerate(sorted(eligible, key=lambda p: -p["net_strategic_value"]), 1):
        if p["net_strategic_value"] != last:
            rank, last = index, p["net_strategic_value"]
        p["military_rank"] = rank


def stability_counts(profile: Mapping[str, Any]) -> dict[str, Any]:
    """Count declared independent major contexts, without adjudicating a grade."""
    def major(row: Mapping[str, Any]) -> bool:
        return TIER_ORDER.get(str(row.get("campaign_tier")), -1) >= TIER_ORDER["A"] and row.get("combat_difficulty") in {"D2", "D3", "D4"}
    front_positive = episode_anchors([r for r in positive_results(profile)
        if major(r) and r.get("decisive_relation") in {"decisive_creator", "decisive_successor", "co_decisive"}
        and r.get("capability_mode") not in {"operational_design", "authorization_only", "nominal_only", "unresolved"}])
    front_adverse = episode_anchors([r for r in adverse_results(profile)
        if TIER_ORDER.get(str(r.get("adverse_result_review", {}).get("effect_tier")), -1) >= TIER_ORDER["A"]
        and r.get("consumption_mode") != "operational_result"
        and r.get("role_code") in {"commander_in_chief", "principal_commander"}
        and r.get("adverse_result_review", {}).get("responsibility_coefficient", 0) >= 0.85
        and not str(r.get("causal_fault") or "").upper().startswith("NO_FAULT")
        and r.get("causal_fault") != "NOT_RESPONSIBLE"])
    def operational(row: Mapping[str, Any], adverse: bool = False) -> bool:
        review = row.get("operational_role_review") or {}
        if row.get("consumption_mode") != "operational_result" or review.get("status") != "QUALIFIED" or is_pending(row):
            return False
        if adverse:
            return (row.get("result_direction") in {"negative", "mixed_review"}
                    and review.get("failure_established") is True
                    and TIER_ORDER.get(str(review.get("failure_effect_tier")), -1) >= TIER_ORDER["A"]
                    and not str(row.get("causal_fault") or "").upper().startswith("NO_FAULT")
                    and row.get("causal_fault") != "NOT_RESPONSIBLE")
        return review.get("major_result") is True and TIER_ORDER.get(str(row.get("campaign_tier")), -1) >= TIER_ORDER["A"]
    op_positive = episode_anchors([r for r in positive_results(profile) if operational(r)])
    op_adverse = episode_anchors([r for r in adverse_results(profile) if operational(r, True)
        and r.get("adverse_result_review", {}).get("responsibility_coefficient", 0) >= 0.85])
    positive = episode_anchors([*front_positive, *op_positive])
    adverse = episode_anchors([*front_adverse, *op_adverse])
    hard = sum(r.get("result_direction") == "negative" for r in adverse)
    peaks = sum(TIER_ORDER.get(str(r.get("campaign_tier")), -1) >= TIER_ORDER["S"] and r.get("combat_difficulty") in {"D3", "D4"} for r in front_positive)
    counts = {"major_positive_context_count": len(positive), "major_adverse_context_count": len(adverse),
            "commander_responsibility_major_failure_count": hard, "high_peak_count": peaks}
    if any(row.get("operational_role_review") for field in ("consumed_achievements", "negative_or_mixed_command_records", "pending_person_command_results", "objective_shortfalls", "excluded_command_records") for row in profile.get(field, [])):
        counts.update({"frontline_major_positive_context_count": len(front_positive),
            "frontline_major_adverse_context_count": len(front_adverse),
            "operational_major_positive_context_count": len(op_positive),
            "operational_major_adverse_context_count": len(op_adverse),
            "operational_major_adverse_episode_refs": [episode_ref(r) for r in op_adverse],
            "combined_major_adverse_episode_refs": [episode_ref(r) for r in adverse],
            "operational_responsibility_major_failure_count": sum(r.get("result_direction") == "negative" for r in op_adverse)})
    return counts


def display_net(value: float) -> str:
    """Format only after competition ranking, including values close to zero."""
    rounded = round(Decimal(str(value)), 2)
    return format(rounded or Decimal(0), ".2f")


def refresh_values(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Refresh derived values from already adjudicated records, preserving identities."""
    result = deepcopy(dict(payload))
    profiles = result["profiles"]
    for p in profiles:
        p["net_strategic_value_breakdown"] = net_value(p)
        p["net_strategic_value"] = p["net_strategic_value_breakdown"]["net"]
        p["capability_episode_anchors"] = episode_anchors(positive_results(p))
        p["capability_episode_count"] = len(p["capability_episode_anchors"])
        counts = stability_counts(p)
        p["stability_gate"] = {**p.get("stability_gate", {}), **counts}
        if p.get("stability_status") in {"no_comparable_major_failure_established", "major_adverse_established"}:
            p["stability_status"] = ("major_adverse_established" if counts["major_adverse_context_count"]
                                     else "no_comparable_major_failure_established")
        if "combined_major_adverse_episode_refs" in counts:
            p["major_adverse_episode_refs"] = counts["combined_major_adverse_episode_refs"]
    _assign_ranks(profiles)
    result.update(value_contract_version=VALUE_VERSION, net_value_policy=deepcopy(VALUE_POLICY))
    result["profile_count"] = len(profiles)
    result["stability_status_counts"] = dict(Counter(p["stability_status"] for p in profiles))
    result["identity_alias_group_count"] = sum(len(p.get("actor_ref_aliases") or []) > 1 for p in profiles)
    return result


def _cell(value: Any) -> str:
    return str(value or "—").replace("|", "\\|").replace("\n", " ")


def display_entries(profile: Mapping[str, Any]) -> list[tuple[str, str]]:
    entries = []
    rows = [*profile.get("consumed_achievements", []), *profile.get("negative_or_mixed_command_records", []),
            *profile.get("failure_accountability", [])]
    rows.extend(profile.get("pending_person_command_results") or [])
    rows.extend(profile.get("objective_shortfalls") or [])
    rows.extend(profile.get("excluded_command_records") or [])
    rows = [item for row in rows for item in outcome_rows(row)]
    seen = set()
    for row in rows:
        identity = (row.get("campaign_ref"), row.get("result_direction"))
        if identity in seen:
            continue
        seen.add(identity)
        operational = row.get("consumption_mode") == "operational_result"
        kind = "统筹" if operational else "前线"
        direction = row.get("result_direction")
        if direction == "objective_shortfall":
            marker = "目标未成"
        elif direction == "not_applicable":
            marker = "不计军事"
        elif is_pending(row) or direction not in {"positive", "negative", "mixed_review"}:
            marker = "待核"
        else:
            marker = {"positive": "+", "negative": "−", "mixed_review": "±"}[direction]
        role = "统筹" if operational else ROLE_LABELS.get(str(row.get("role_code")), str(row.get("role_code") or "—"))
        text = f"{_cell(row.get('canonical_label') or row.get('campaign_ref'))}／{role}"
        if direction in {"negative", "mixed_review"}:
            text += f"／结果责任={_cell(row.get('outcome_responsibility'))}／致败责任={_cell(row.get('causal_fault'))}"
        if direction == "negative" and row.get("adverse_result_review"):
            text += f"／本人败果={row['adverse_result_review']['effect_tier']}（难度不作扣减乘数）"
            if row["adverse_result_review"].get("advantage_review"):
                text += "／优势败绩加重25%"
        if is_pending(row):
            text += "／史源或本人结果未决，不计净值"
        if direction == "objective_shortfall":
            text += "／仅目标短缺，未闭本人损害，不计净值或稳定性败责"
        if direction == "not_applicable":
            text += "／非军事结果，不计净值或稳定性败责"
        entries.append((f"{kind}{marker} `{row.get('campaign_tier') or '—'}/{row.get('combat_difficulty') or '—'}`", registered_military_display(text)))
    return entries


CAREER_LABELS = {"COMPLETE": "已充分复核", "SPECIFIC_GAP": "存在明确缺漏", "SOURCE_LIMITED": "史料有限"}


def validate_career_coverage(profile: Mapping[str, Any]) -> None:
    review = profile.get("career_coverage_review")
    if review is None:
        return
    if not isinstance(review, dict) or review.get("status") not in CAREER_LABELS:
        raise ValueError("履历复核状态无效")
    if not review.get("basis") or not review.get("source_refs"):
        raise ValueError("履历复核须说明依据并列出史源")
    if review["status"] == "COMPLETE" and not review.get("reviewed_periods"):
        raise ValueError("充分复核须列出已核生涯阶段")


def render_markdown(payload: Mapping[str, Any]) -> str:
    lines = ["# 武将战绩净值", "",
             "按战绩净值降序，同分并列，下一名跳号。合名和没有已计胜败的档案列在末尾。净值显示两位小数，名次按完整精度计算。“未系统复核”表示尚无完整履历复核记录，不能据此断定全胜。",
             "同一情境的胜败分别去重。正绩按原值排序递减，多次独立完成高难度重大前线战果另计难度增量复验。重大败绩按前线和统筹分别有限减扣，普通损失另计。详见[成果净值](../../证据规则/公共成果登记与人物画像规则.md#成果净值)。", "",
             f"共 {payload['profile_count']} 份档案，{sum(p['military_rank'] is not None for p in payload['profiles'])} 人入榜。", "",
             "| 名次 | 朝代 | 人物 | 履历覆盖 | 履历结构 | 净值 | 战役成果等级/难度组合 | 战役群名称/武将角色 |",
             "| ---: | --- | --- | --- | --- | ---: | --- | --- |"]
    profiles = sorted(payload["profiles"], key=lambda p: (p["military_rank"] or len(payload["profiles"]) + 1, p["dynasty"], p["person"], p["profile_ref"]))
    for p in profiles:
        entries = display_entries(p)
        combinations = "<br>".join(f"<nobr>{i}) {a}</nobr>" for i, (a, _) in enumerate(entries, 1)) or "—"
        campaigns = "<br>".join(f"{i}) {b}" for i, (_, b) in enumerate(entries, 1)) or "—"
        ability = ABILITY_LABELS.get(p["ability_profile"], p["ability_profile"])
        coverage = CAREER_LABELS.get(p.get("career_coverage_review", {}).get("status"), "未系统复核")
        rank = p["military_rank"] or ("合名" if p.get("joint_profile") else "未计")
        score = display_net(p["net_strategic_value"]) if p["military_rank"] else "—"
        lines.append(f"| {rank} | {_cell(p['dynasty'])} | {_cell(p['person'])} | {coverage} | {ability} | {score} | {combinations} | {campaigns} |")
    return "\n".join(lines) + "\n"


def validate_mixed_result(row: Mapping[str, Any]) -> None:
    if row.get("result_direction") != "mixed_review" or is_pending(row):
        return
    review = row.get("mixed_result_review") or {}
    if review.get("decision") != "mixed_review":
        raise ValueError("已裁混合结果缺少同方向的正负结果审查")
    for field in ("positive_result", "adverse_result", "retention", "personal_scope"):
        if not isinstance(review.get(field), str) or not review[field].strip():
            raise ValueError(f"已裁混合结果缺少 {field}")
    if not review.get("source_refs"):
        raise ValueError("已裁混合结果缺少史源")
    components = review.get("components", [])
    if len(components) != 2 or {c.get("direction") for c in components} != {"positive", "negative"}:
        raise ValueError("已裁混合结果必须分别核定一份正果与败果")
    for component in components:
        if component.get("effect_tier") not in TIER_VALUE or not component.get("basis") or not component.get("source_refs"):
            raise ValueError("混合单边缺少本人结果尺度或史源")
        if component.get("direction") == "positive" and (component.get("combat_difficulty") not in {None, *DIFFICULTY}
                or component.get("decisive_relation") not in CONTRIBUTION):
            raise ValueError("混合正果缺少本人难度与贡献")
        if component.get("direction") == "negative":
            if component.get("adverse_result_review", {}).get("effect_tier") != component["effect_tier"]:
                raise ValueError("混合败果尺度与后果审查不同值")
            validate_adverse_result({**row, **component, "result_direction": "negative"})


def validate_adverse_result(row: Mapping[str, Any]) -> None:
    if row.get("result_direction") != "negative" or is_pending(row):
        return
    review = row.get("adverse_result_review") or {}
    if (review.get("effect_tier") not in TIER_VALUE or not review.get("basis")
            or not review.get("personal_scope") or not review.get("source_refs")
            or type(review.get("responsibility_coefficient")) not in {int, float}
            or review.get("responsibility_coefficient") not in CONTRIBUTION.values()):
        raise ValueError("已闭败果缺少本人后果、控制范围、结果责任或史源")


def validate_operational_role(row: Mapping[str, Any]) -> None:
    if row.get("consumption_mode") != "operational_result" and row.get("capability_mode") != "operational_design":
        return
    if str(row.get("detail_status") or "") in PENDING_STATUSES or source_conflict(row) or row.get("result_direction") not in {"positive", "negative", "mixed_review"}:
        return
    review = row.get("operational_role_review") or {}
    if review.get("status") != "QUALIFIED":
        raise ValueError("已消费统筹缺少合格操作链")
    if review.get("implemented") is not True or review.get("outcome_established") is not True:
        raise ValueError("统筹操作尚未实施或本人结果未闭")
    for key in ("constraint", "operation", "implementation", "result_link", "personal_scope"):
        if not isinstance(review.get(key), str) or not review[key].strip():
            raise ValueError(f"已消费统筹缺少 {key}")
    if not review.get("source_refs"):
        raise ValueError("已消费统筹缺少史源")
    if row.get("combat_difficulty") is not None:
        raise ValueError("统筹不得继承前线难度")
    if row.get("result_direction") == "positive" and TIER_ORDER.get(str(row.get("campaign_tier")), -1) >= TIER_ORDER["A"] and review.get("major_result") is not True:
        raise ValueError("A级以上统筹必须闭合本人重大成果，不得仅复制国家结果")
    if row.get("result_direction") in {"negative", "mixed_review"}:
        if review.get("failure_established") is not True or review.get("failure_effect_tier") not in TIER_ORDER:
            raise ValueError("统筹不利结果缺少本人实际败果及后果档")


def _validate_records(payload: Mapping[str, Any]) -> None:
    talent_profiles_by_ref(payload)
    if {"grade_counts", "grade_status_counts", "evidence_lower_bound_profile_count"} & payload.keys():
        raise ValueError("武将战绩不再统计人物档位")
    ids = [p["person_ref"] for p in payload["profiles"]]
    if len(ids) != len(set(ids)):
        raise ValueError("军事人才存在重复稳定person_ref")
    for p in payload["profiles"]:
        if {"military_grade", "grade_status", "military_grade_interval", "military_grade_boundary",
                "rule_path", "positive_evidence_paths", "grade_basis", "operational_grade_review",
                "blocked_historic_path", "domain_grades"} & p.keys():
            raise ValueError("武将档案不再接受人物分档字段")
        validate_career_coverage(p)
        for rows in (p.get("consumed_achievements") or [], p.get("negative_or_mixed_command_records") or []):
            for row in rows:
                validate_mixed_result(row)
                validate_adverse_result(row)
                for side in outcome_rows(row):
                    adj = (side.get("adverse_result_review") or {}).get("advantage_review")
                    if adj is not None and (side.get("result_direction") != "negative"
                            or adj.get("profile_ref") != p["profile_ref"]
                            or adj.get("campaign_ref") != side["campaign_ref"]
                            or not adj.get("basis") or not adj.get("source_refs")):
                        raise ValueError("优势败绩加重缺少对应本人、败果或证据")
                validate_operational_role(row)
                if row.get("capability_mode") not in CAPABILITY_MODES:
                    raise ValueError(f"{p['person']}: 未定义能力模式 {row.get('capability_mode')}")
                if row.get("combat_difficulty") not in {None, *DIFFICULTY}:
                    raise ValueError(f"{p['person']}: 未定义难度 {row.get('combat_difficulty')}")
                if row.get("result_direction") == "positive" and not is_pending(row) and result_value(row) <= 0:
                    raise ValueError(f"{p['person']}: 已消费正向结果没有本人能力信用")
        try:
            verify_failure_aliases(p.get("failure_accountability") or [])
        except AssertionError as exc:
            raise ValueError(f"{p['person']}: 失败别名重复计数或包含自身引用") from exc


def verify(root: Path) -> dict[str, int]:
    path = root / "docs/公共成果/军事/02-武将人才等级.json"
    payload = load_talent_registry(path)
    _validate_records(payload)
    for p in payload["profiles"]:
        value = net_value(p)
        if p["net_strategic_value"] != value["net"] or p["net_strategic_value_breakdown"] != value:
            raise ValueError(f"{p['person']}: 当前记录与净值分解不同值")
        if any(p.get("stability_gate", {}).get(k) != value for k, value in stability_counts(p).items()):
            raise ValueError(f"{p['person']}: 稳定性独立情境计数不同值")
    refreshed = refresh_values(payload)
    for old, new in zip(payload["profiles"], refreshed["profiles"]):
        if old["military_rank"] != new["military_rank"]:
            raise ValueError(f"{old['person']}: 战绩名次不同值")
    for field in ["value_contract_version", "net_value_policy", "profile_count", "stability_status_counts", "identity_alias_group_count"]:
        if payload[field] != refreshed[field]:
            raise ValueError(f"军事人才统计不同值: {field}")
    if path.with_suffix(".md").read_text(encoding="utf-8") != render_markdown(payload):
        raise ValueError("军事人才JSON与Markdown阅读视图不同值")
    return {"profiles": len(payload["profiles"]), "net_mismatches": 0, "reading_view_mismatches": 0}


def write_views(root: Path) -> dict[str, Any]:
    """Refresh current-record arithmetic and views; never generate people or grades."""
    path = root / "docs/公共成果/军事/02-武将人才等级.json"
    before = load_talent_registry(path)
    _validate_records(before)
    payload = refresh_values(before)
    episode_path = root / str(payload.get("capability_episode_registry_ref") or "config/military/military-capability-episodes.json")
    if episode_path.is_file():
        payload["capability_episode_count"] = len(json.loads(episode_path.read_text(encoding="utf-8")).get("episodes") or [])
    identities_before = [(p["profile_ref"], p["person_ref"]) for p in before["profiles"]]
    identities_after = [(p["profile_ref"], p["person_ref"]) for p in payload["profiles"]]
    if identities_before != identities_after:
        raise ValueError("净值刷新不得改变稳定身份")
    markdown = render_markdown(payload)
    write_talent_registry(path, payload)
    reading_path = path.with_suffix(".md")
    temporary = reading_path.with_name(f".{reading_path.name}.write-tmp")
    temporary.write_bytes(markdown.encode("utf-8"))
    temporary.replace(reading_path)
    return {**verify(root), "identity_changes": 0}
