"""Read current historical-impact decisions; never infer grades from evidence text."""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import posixpath
import re
from typing import Any

import yaml
from urllib.parse import quote, urlparse
from emperor_v4.evaluation.formal_json_store import load_json, json_read_session

PUBLIC_GRADES = ("S+", "S", "A", "B", "C", "D", "E")
DIMENSION_GRADES = ("S+", "S", "S-", "A+", "A", "B", "C")
LABEL_MAPPING = dict(zip(DIMENSION_GRADES, PUBLIC_GRADES))
DIMENSIONS = {"scope": "范围", "depth_duration": "深度/持续", "personal_causality": "个人因果", "paradigm": "范式"}
PUBLIC_MEANINGS = dict(zip(PUBLIC_GRADES, ("最高量级历史影响", "超重大历史影响", "重大长期历史影响", "重大历史影响", "显著历史影响", "有限但真实影响", "弱历史影响")))
PUBLIC_FIELD_SCHEMA_VERSION = "historical-impact-public-v1"
STANDARD_IMPORTED_LIMIT = "仅采纳可定位的事实与论证段落，旧档位文字不作为当前裁决。"
IMPORTED_SCOPE_NOTE = "旧裁决摘录用于回查所采用的事实和论证。现行档位及理由见本页裁决。"
SOURCE_DISPLAY = {
    "kind": {
        "IMPORTED_ADJUDICATION": "项目采纳段落（非古籍原文）",
        "HISTORICAL_WEB_SOURCE": "外部史料或研究材料",
        "LOCAL_FORMAL_RECORD": "项目正式人物记录（非古籍原文）",
        "LOCAL_FORMAL_DOCUMENT": "项目正式材料（非古籍原文）",
    },
    "use_scope": {
        "SPATIAL_FACT_CHECK_ONLY": "仅用于空间事实核对",
        "CAUSAL_ALTERNATIVE_CHECK": "用于本人作用与替代路径核对",
        "PERSONAL_CAUSALITY_CHECK": "用于本人作用核对",
        "STRUCTURAL_CONTINUITY_CHECK": "用于结构延续核对",
        "PARADIGM_RECEPTION": "用于后世人物借鉴核对",
    },
    "verification_mode": {
        "PRIMARY_TEXT_DIGITAL_TRANSCRIPTION_READ": "原典数字转录文本核对",
        "PRIMARY_TEXT_DIGITAL_TRANSCRIPTION_SCOPED_REVIEW": "原典数字转录文本定向核对",
        "IMPERIAL_EDUCATION_PROGRAM_SCOPED_REVIEW": "帝王教育材料定向核对",
        "SCOPED_WEB_TEXT_REVIEW": "网页正文定向核对",
        "SCOPED_SOURCE_REVIEW": "所列材料定向核对",
        "SEARCH_RETURNED_TEXT_SCOPED_REVIEW": "搜索返回文字定向核对",
        "DOMESTIC_RESEARCH_SCOPED_REVIEW": "国内研究材料定向核对",
        "DOMESTIC_JOURNAL_SCOPED_REVIEW": "国内期刊材料定向核对",
        "RETRIEVED_CATALOGUE_OR_ABSTRACT_OFFLINE_NOTE": "仅核对目录或摘要的离线记录",
        "SCOPED_WEB_TEXT_OR_SEARCH_BODY_REVIEW": "网页或搜索返回正文定向核对",
        "WEB_TEXT_SCOPED_REVIEW": "网页文本定向核对",
        "PRIMARY_TEXT_WEB_SCOPED_REVIEW": "原典网页文本定向核对",
        "SEARCH_RETURNED_BODY_SCOPED_REVIEW": "搜索返回正文定向核对",
        "IMPERIAL_COLLECTION_SCOPED_REVIEW": "帝王文集定向核对",
        "INSTITUTIONAL_HISTORY_SCOPED_REVIEW": "机构史料定向核对",
        "CONTEMPORARY_PRESS_DIGITAL_TRANSCRIPTION_SCOPED_REVIEW": "同期报刊数字转录定向核对",
    },
}
PUBLIC_INTERNAL_PATTERNS = (
    r"项目(?:底账|重审|第三项|第一项A|B2|D|M[1-5]|C[1-5])",
    r"(?:项目底账|项目正式战役群|当前第三项控制账)",
    r"回填|分账|消费|公众总档",
    r"内部(?:基础|裁判|[SABCDE](?:[+−-])?)",
    r"(?<![A-Za-z])O[1-6](?![A-Za-z0-9])",
)


def source_review_text(text):
    return text.replace('HISTORICAL_WEB_SOURCE', '外部史料或研究材料')


def reading_source(source):
    from .second_item_c_source_display import is_machine_source, project_source_title

    result = dict(source)
    kind = source['kind']
    if kind == 'IMPORTED_ADJUDICATION':
        section = re.sub(r'^\d+\.\s*', '', source['section'])
        result['reading_title'] = ' · '.join(filter(None, (section, source.get('subsection'))))
        result['reading_adopted_excerpt'] = (source.get('adopted_excerpt', '')
                                             .replace('MAJOR_NEGATIVE_RESTRUCTURE / M3', '重大负向制度变化')
                                             .replace('DECISIVE_DRIVER', '决定性推动者'))
        if source.get('adoption_limit') == STANDARD_IMPORTED_LIMIT:
            result['shared_adoption_limit'] = True
    elif kind == 'HISTORICAL_WEB_SOURCE':
        result['reading_title'] = source.get('title') or '外部史料或研究材料'
        result['reading_url'] = source['url'] if not is_machine_source(source['url']) else ''
    else:
        result['reading_title'] = project_source_title(source.get('path', '')) or '项目正式材料'
    return result


def _source_label(source: dict, *, document_path: str = "", share_imported_scope: bool = False) -> str:
    source = reading_source(source)
    kind = source["kind"]
    title = source['reading_title']
    if kind == "IMPORTED_ADJUDICATION":
        head = f"**{SOURCE_DISPLAY['kind'][kind]}**：{title}"
        passage = source['reading_adopted_excerpt'].replace('\n', '\n  > ')
        note = source.get('adoption_limit', '核对范围限于项目采纳的段落。')
        limit = "" if share_imported_scope and source.get('shared_adoption_limit') else f"\n\n  采纳边界：{note}"
        return head + f"\n\n  > {passage}" + limit
    if url := source.get('reading_url'):
        title = f"[{title}]({url})"
    elif document_path and kind in {"LOCAL_FORMAL_DOCUMENT", "LOCAL_FORMAL_RECORD"}:
        if path := source.get('path'):
            target = quote(posixpath.relpath(path, posixpath.dirname(document_path)))
            if kind == "LOCAL_FORMAL_RECORD" and source.get('ruler_id'):
                target += '#ruler_id=' + quote(source['ruler_id'])
            title = f"[{title}]({target})"
    parts = [f"**{SOURCE_DISPLAY['kind'].get(kind, '未识别的来源类型')}**：{title}"]
    if kind == 'HISTORICAL_WEB_SOURCE' and not source.get('reading_url'):
        parts.append('此条项目依据未单列阅读入口。')
    for passage in source.get('public_passages', []):
        parts.extend([f"**{passage['locator']}**", passage['context'],
                      '> ' + passage['quote'].replace('\n', '\n  > ')])
    if source.get('evidence_note'):
        parts.append('本条采用说明：' + source['evidence_note'])
    if source.get('adopted_excerpt'):
        parts.append('采用段落\n\n  > ' + source['adopted_excerpt'].replace('\n', '\n  > '))
    if source.get('adoption_limit'):
        parts.append('采用限制：' + source['adoption_limit'])
    for key, label in (("use_scope", "使用范围"), ("verification_mode", "记录中的核对方式")):
        if source.get(key):
            parts.append(label + '：' + SOURCE_DISPLAY[key].get(source[key], "记录中的说明待核对"))
    return '\n\n  '.join(parts)


def _source_collection(source: dict[str, Any]) -> str:
    collection = source.get("collection", "records")
    if not isinstance(collection, str) or collection not in {"records", "scores"}:
        raise ValueError("历史影响来源使用未支持的正式记录集合")
    return collection


def _source_records(payload: dict[str, Any], source: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Resolve an explicitly named formal collection, without inferring from prose."""
    collection = _source_collection(source)
    rows = payload.get(collection)
    if not isinstance(rows, list) or any(not isinstance(row, dict) or not row.get("ruler_id") for row in rows):
        raise ValueError(f"历史影响来源缺少有效{collection}集合")
    result = {row["ruler_id"]: row for row in rows}
    if len(result) != len(rows):
        raise ValueError("历史影响来源人物ID重复")
    return result


def _entry(root: Path) -> dict[str, Any]:
    return yaml.safe_load((root / "config/project.yml").read_text(encoding="utf-8"))["historical_impact_assessment"]


def _dimension(row: dict, key: str) -> str:
    value = row["dimensions"][key]
    return value["grade"] + (f"（{value['boundary_note']}）" if value["boundary_note"] else "")


def _validate_public_text(value: Any, label: str, ruler_id: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"历史影响公开字段缺失: {ruler_id}/{label}")
    for pattern in PUBLIC_INTERNAL_PATTERNS:
        if re.search(pattern, value):
            raise ValueError(f"历史影响公开字段含内部话术: {ruler_id}/{label}")


def _validate_source_indices(indices: Any, count: int, label: str, *, required: bool = False) -> None:
    if (not isinstance(indices, list) or (required and not indices)
            or any(type(i) is not int or not 0 <= i < count for i in indices)):
        raise ValueError(f"历史影响来源索引无效: {label}")


def reading_causality(row: dict[str, Any]) -> dict[str, str]:
    """Project the personal-causality prose in display order without repeating sentences."""
    entry = row.get("counterfactual_entry") or {}
    counterfactual = (row.get("nearest_feasible_counterfactual")
                      or entry.get("functional_alternative")
                      or (row.get("causal_review") or {}).get("strongest_alternative"))
    fields = {
        "public_basis": row["dimensions"]["personal_causality"].get("public_basis"),
        "counterfactual": counterfactual,
        "anchor": entry.get("anchor"),
        "retained_conditions": entry.get("retained_conditions"),
        "functional_alternative": entry.get("functional_alternative"),
        "identity_exclusion": entry.get("identity_exclusion"),
        "boundary": row.get("personal_causal_boundary"),
        "public_boundary": row.get("public_boundary"),
    }
    seen = set()
    reading = {}
    for key, value in fields.items():
        paragraphs = []
        for paragraph in re.split(r"\n\s*\n", value or ""):
            prefix = ""
            if key == "public_boundary":
                prefix = "个人因果边界：" if paragraph.startswith("个人因果边界：") else ""
                paragraph = paragraph.removeprefix(prefix)
            sentences = []
            for sentence in re.findall(r"[^。！？\n]+[。！？]?|[。！？]|\n", paragraph):
                normalized = sentence.strip().removesuffix("。")
                if not normalized or normalized not in seen:
                    sentences.append(sentence)
                    if normalized and key != "public_boundary":
                        seen.add(normalized)
            if text := "".join(sentences).strip():
                paragraphs.append(prefix + text)
        reading[key] = "\n\n".join(paragraphs)
    return reading


def reading_story_sources(row: dict[str, Any]) -> dict[str, Any] | None:
    """Reuse the registered catalogue, retaining every declared adoption in order."""
    chains = row.get("macro_chains")
    if not chains or not all(chain.get("public_events") for chain in chains):
        return None
    reviews = {
        "scope": "scope_assessment", "depth_duration": "depth_review",
        "personal_causality": "causal_review", "paradigm": "paradigm_review",
    }
    shared = any(ref['kind'] == 'IMPORTED_ADJUDICATION' and ref.get('adoption_limit') == STANDARD_IMPORTED_LIMIT
                 for ref in row['source_refs'])
    return {
        "chains": [list(chain["source_ref_indices"]) for chain in chains],
        "events": [[list(event["source_ref_indices"]) for event in chain["public_events"]] for chain in chains],
        "dimensions": {key: list(row["dimensions"][key].get(
            "public_source_ref_indices", row.get(review, {}).get("source_ref_indices", [])
        ))
                       for key, review in reviews.items()},
        "imported_scope_note": IMPORTED_SCOPE_NOTE if shared else "",
    }


def _render_public_story(row, sources, document_path):
    def anchor(index):
        return f'impact-source-{row["ruler_id"].lower()}-{index + 1}'

    def references(indices):
        if not indices:
            return []
        return ["史源　" + " · ".join(f"[〔{i + 1}〕](#{quote(anchor(i))})" for i in indices), ""]

    lines = ["**主要影响轨迹**", ""]
    for chain, indices, links in zip(row["macro_chains"], sources["chains"], sources["events"], strict=True):
        lines.extend([f"**{chain['title']}**", "", chain["narrative"], "", *references(indices)])
        for event, event_links in zip(chain["public_events"], links, strict=True):
            lines.extend([f"**{event['title']}**", "", event["text"], "", *references(event_links)])
    lines.extend(["**为什么是这个档位**", "", row["public_total_basis"], ""])
    for key, label in DIMENSIONS.items():
        lines.extend([f"**{label} · {row['dimensions'][key]['grade']}**", "",
                      row["dimensions"][key]["public_basis"], "", *references(sources["dimensions"][key])])
    lines.extend(["**评价时期与把握**", "", row["public_boundary"], "", row["confidence_basis"], ""])
    if row['source_refs']:
        lines.extend(['<details><summary>登记史源与采用范围</summary>', ''])
        if sources['imported_scope_note']:
            lines.extend([sources['imported_scope_note'], ''])
        for i, ref in enumerate(row['source_refs']):
            label = _source_label(ref, document_path=document_path, share_imported_scope=True)
            lines.extend([f'<a id="{anchor(i)}"></a>', '', f'〔{i + 1}〕{label}', ''])
        lines.extend(['</details>', ''])
    if row.get('related_fact_entries'):
        lines.extend(['<details><summary>延伸阅读</summary>', ''])
        lines.extend('- ' + _source_label(ref, document_path=document_path) for ref in row['related_fact_entries'])
        lines.extend(['', '</details>', ''])
    return lines


def render(payload: dict[str, Any], *, document_path: str = "") -> str:
    from .reading_layout import person_start, PERSON_END
    def source_label(source):
        return _source_label(source)
    lines = ["# 历史影响量级正式结算", "",
        "> 正式JSON保存当前裁决，本页为同值阅读视图。", "",
        "总档表示改变历史的量级，影响性质说明主要后果的方向。范围与深度共同确定基础档，再按本人作用调整，后世借鉴只作有限修正。四维各用独立的七档标尺。", "",
        "[主池总表](#main-table) · [主池逐人依据](#main-records) · [补充样本](#supplementary-table)", "",
        "总表按时代排列。点击人物可查看定档理由、判断把握和所用史源。项目采纳段落供回查所用事实和论证，核对范围以所列段落为限。仅用于定位人物的资料列在延伸阅读。", "",
        "## 主池覆盖", "",
        f"规范人物池已覆盖{payload['record_count']}人；另列{payload['supplementary_record_count']}个既有补充样本，不计入主池分布。", "",
        "| 总档 | 主池人数 |", "|---|---:|"]
    counts = Counter(r["public_grade"] for r in payload["records"])
    lines.extend(f"| {g}·{PUBLIC_MEANINGS[g]} | {counts[g]} |" for g in PUBLIC_GRADES)
    for key, title in (("records", "主池"), ("supplementary_records", "补充样本")):
        section = "main" if key == "records" else "supplementary"
        lines.extend(["", f'<a id="{section}-table"></a>', "", f"## {title}总表", "", "| 人物及身份 | 政权 | 总档 | 性质 | 范围 | 深度/持续 | 个人因果 | 范式 |", "|---|---|---|---|---|---|---|---|"])
        for row in payload[key]:
            cells = [f"[{row['identity_label']}](#person-{row['ruler_id'].lower()})", row["polity"], row["public_grade"], row["impact_nature"], *(row["dimensions"][d]["grade"] for d in DIMENSIONS)]
            lines.append("| " + " | ".join(cells) + " |")
        lines.extend(["", f'<a id="{section}-records"></a>', "", f"## {title}逐人依据", ""])
        for row in payload[key]:
            confidence = {"HIGH": "高", "MEDIUM": "中", "LOW": "低"}[row["confidence"]]
            causality = reading_causality(row)
            lines.extend([person_start(row['ruler_id']), f'<a id="person-{row["ruler_id"].lower()}"></a>', "", f"### {row['identity_label']}", "",
                f"**总档：{row['public_grade']}·{PUBLIC_MEANINGS[row['public_grade']]}｜{row['impact_nature']}｜置信度：{confidence}**", "",
                "；".join(f"{label}：{_dimension(row, d)}" for d, label in DIMENSIONS.items()) + "。", ""])
            story_sources = reading_story_sources(row)
            if row.get("impact_nature_basis"):
                lines.extend(["**影响性质依据：**" + row["impact_nature_basis"], ""])
                indices = row.get("impact_nature_source_ref_indices", [])
                if indices and story_sources:
                    prefix = f'impact-source-{row["ruler_id"].lower()}-'
                    links = [f'[〔{i + 1}〕](#{quote(prefix + str(i + 1))})' for i in indices]
                    lines.extend(["施政依据　" + " · ".join(links), ""])
                elif indices:
                    lines.extend("- " + _source_label(row["source_refs"][i], document_path=document_path) for i in indices)
                    lines.append("")
            if story_sources:
                lines.extend(_render_public_story(row, story_sources, document_path))
                lines.extend([f"[返回{title}总表](#{section}-table)", "", PERSON_END, ""])
                continue
            lines.extend(["**公开总档依据：**" + row["public_total_basis"], "",
                "**公开维度说明：**", "",
                *[f"{label}：{causality['public_basis'] if d == 'personal_causality' else row['dimensions'][d]['public_basis']}"
                  for d, label in DIMENSIONS.items()], ""])
            if causality["public_boundary"]:
                lines.extend(["**公开边界：**" + causality["public_boundary"], ""])
            lines.extend(["**核心足迹：**" + "；".join(c["title"] for c in row["macro_chains"]), ""])
            scope = row.get("scope_assessment")
            if scope:
                lines.extend(["**范围为何取此档：**" + scope["actual_changes"], "",
                    "**继承与排除：**" + scope["baseline_and_exclusions"], ""])
            depth = row.get("depth_review", {})
            if depth.get("basis"):
                lines.extend(["**深度与持续：**" + depth["basis"], "", "**持续性边界：**" + depth["limits"], ""])
            foundation = row.get("foundation")
            if foundation:
                lines.extend([f"**总档依据：**基础{foundation['base_band']}。{foundation['joint_footprint_basis']}", ""])
            lines.extend([f"[返回{title}总表](#{section}-table)", "", "<details>", "<summary>展开完整裁决、反事实与来源</summary>", "",
                f"**参考掌权/活动窗口：**{row['reference_power_window']}。反事实起点以关键行动主链为准。", ""])
            if row.get("scope_assessment", {}).get("observation_window") and row["scope_assessment"]["observation_window"] != row.get("counterfactual_entry", {}).get("anchor"):
                lines.extend(["**范围观察窗口：**" + row["scope_assessment"]["observation_window"], ""])
            foundation = row.get("foundation")
            if foundation:
                lines.extend([f"**归责与修正：**{foundation['causal_adjustment']}{foundation['paradigm_adjustment']}最终按已裁边界落内部{foundation['decided_internal_band']}，对应公众{foundation['decided_public_grade']}。", ""])
            displayed = {p.strip() for c in row["macro_chains"] for p in c["narrative"].split("\n\n")}
            displayed.update((scope or {}).get(k, "") for k in ("actual_changes", "baseline_and_exclusions"))
            displayed.add((foundation or {}).get("joint_footprint_basis", ""))
            displayed.update((foundation or {}).get(k, "") for k in ("causal_adjustment", "paradigm_adjustment"))
            displayed.update(p.strip() for p in row["personal_causal_boundary"].split("\n\n"))
            displayed.update(depth.get(k, "") for k in ("basis", "limits"))
            additional = [p for p in row["grade_basis"].split("\n\n") if p.strip() and p.strip() not in displayed]
            if additional:
                lines.extend(["**补充裁决依据：**", "", "\n\n".join(additional), ""])
            for chain in row["macro_chains"]:
                lines.extend([f"**影响主链：{chain['title']}**", "", chain["narrative"], ""])
                if not any(row['source_refs'][i]['kind'] == 'HISTORICAL_WEB_SOURCE' for i in chain['source_ref_indices']):
                    lines.extend(["本链尚未直接绑定外部原典或研究链接；项目采纳段落和正式事实记录不等于古籍原文复核。", ""])
                lines.extend("- " + source_label(row["source_refs"][i]) for i in chain["source_ref_indices"])
                lines.append("")
            if row.get("contextual_evidence"):
                lines.extend(["**非独立计档的过程事实：**", ""])
                for entry in row["contextual_evidence"]:
                    lines.extend([entry["basis"], ""])
                    if entry.get("source_scope"):
                        lines.extend([entry["source_scope"], ""])
                    lines.extend("- " + source_label(row["source_refs"][i]) for i in entry.get("source_ref_indices", []))
                    lines.append("")
            if causality["counterfactual"]:
                lines.extend(["**最近可行反事实：**", "", causality["counterfactual"], ""])
            for field, label in (("anchor", "反事实起点"), ("retained_conditions", "保留条件"),
                                 ("functional_alternative", "替代路径"), ("identity_exclusion", "身份与结果边界")):
                if causality[field]:
                    lines.extend([f"**{label}：**" + causality[field], ""])
            if causality["boundary"]:
                lines.extend(["**个人因果边界：**", "", causality["boundary"], ""])
            shown_refs = {i for c in row["macro_chains"] for i in c["source_ref_indices"]}
            shown_refs.update(i for entry in row.get("contextual_evidence", []) for i in entry.get("source_ref_indices", []))
            shown_refs.update(row.get("paradigm_review", {}).get("source_ref_indices", []))
            for key, label in (("scope_assessment", "范围核对来源"), ("depth_review", "持续性核对来源"), ("causal_review", "归责核对来源")):
                indices = row.get(key, {}).get('source_ref_indices', [])
                shown_refs.update(indices)
                lines.extend([f"**{label}：**", ""])
                if indices:
                    lines.extend("- " + source_label(row['source_refs'][i]) for i in indices)
                else:
                    lines.append('当前正式记录未为本节单独绑定来源。可查看本人物的核心历史主链及“来源与核对范围”；各条材料按其登记的采用范围阅读。')
                lines.append("")
            lines.extend(["**范式与示范：**", "", row["paradigm_analysis"], "", "**来源与核对范围：**", "",
                          source_review_text(row.get('source_review_scope', '')), "", source_review_text(row.get('source_trace', {}).get('limit', '')), "",
                          "以下核对方式为正式记录已有说明，不表示本次重新通读全部原史；未注明核对方式的材料不补认已核验。", "", *row["historical_source_notes"]])
            review = row.get("paradigm_review")
            if review:
                statuses = {"LOCATED_RECEPTION": "已定位接收", "IMAGE_ONLY": "目前仅有形象传播", "NOT_LOCATED": "当前未定位接收"}
                lines.extend([statuses[review["evidence_status"]] + "。" + review["limitation"], ""])
                for reception in review["receptions"]:
                    lines.append(f"- {reception['receiver']}｜{reception['carrier']}｜{reception['actual_use']}")
                for i in review.get("source_ref_indices", []):
                    lines.append("- " + source_label(row["source_refs"][i]))
            unassigned = [i for i in range(len(row['source_refs'])) if i not in shown_refs]
            if unassigned:
                lines.extend(["", "**未另分配到上述段落的登记来源（不自动证明其他论断）：**", ""])
                lines.extend('- ' + source_label(row['source_refs'][i]) for i in unassigned)
            lines.extend(["", "**置信度边界：**" + row.get("confidence_basis", "仅表示当前量级判断稳定性，不保证替代年表唯一。"), ""])
            if row.get("related_fact_entries"):
                lines.extend(["<details>", "<summary>相关事实入口（不自动充当本主链证据）</summary>", ""])
                lines.extend("- " + source_label(s) for s in row["related_fact_entries"])
                lines.extend(["", "</details>"])
            lines.extend(["", "</details>", "", PERSON_END, ""])
    return "\n".join(line.rstrip() for line in "\n".join(lines).splitlines()).rstrip() + "\n"


def write_views(root: Path) -> dict[str, Any]:
    verify(root, check_reader=False)
    entry = _entry(root)
    payload = load_json(root / entry["json"])
    from .reading_layout import write_reading
    write_reading(root, entry['markdown'], render(payload, document_path=entry['markdown']))
    return {"status": "WRITTEN", "markdown": entry["markdown"]}


@json_read_session()
def verify(root: Path, *, check_reader: bool = True) -> dict[str, Any]:
    entry = _entry(root)
    payload = load_json(root / entry["json"])
    public_fields = entry.get("public_fields") or {}
    if public_fields.get("schema_version", PUBLIC_FIELD_SCHEMA_VERSION) != PUBLIC_FIELD_SCHEMA_VERSION:
        raise ValueError("历史影响公开字段版本与注册不一致")
    if payload["schema_version"] != entry["payload_schema_version"] or payload["contract_version"] != entry["contract_version"]:
        raise ValueError("历史影响版本与注册不一致")
    if payload["public_label_mapping"] != LABEL_MAPPING:
        raise ValueError("历史影响标签映射与合同不一致")
    for obj in (entry, payload):
        if any(obj[k] for k in ("numerical_scoring_enabled", "composite_ranking_write", "profile_radar_write")):
            raise ValueError("历史影响不得写入数值评分、综合榜或画像雷达")
    pool = {r["ruler_id"]: r for r in load_json(root / entry["canonical_pool"])["records"] if r["pool_status"] == "INCLUDED"}
    main, extra = payload["records"], payload["supplementary_records"]
    ids = [r["ruler_id"] for r in main + extra]
    if len(ids) != len(set(ids)) or {r["ruler_id"] for r in main} != set(pool):
        raise ValueError("历史影响主池覆盖或跨池ID冲突")
    if len(main) != payload["record_count"] or len(extra) != payload["supplementary_record_count"]:
        raise ValueError("历史影响记录数声明不一致")
    sources: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}
    for rows, scope in ((main, "MAIN_POOL"), (extra, "SUPPLEMENTARY")):
        if rows != sorted(rows, key=lambda r: (r["reading_start_year"], r["ruler_id"])):
            raise ValueError("历史影响时代阅读顺序不一致")
        for row in rows:
            rid = row["ruler_id"]
            if row["pool_relation"] != scope or row["formal_status"] != "FORMAL_CURRENT" or row["task_code"] != f"HISTORICAL-IMPACT-{rid}":
                raise ValueError(f"历史影响范围、身份或状态错误: {rid}")
            if scope == "MAIN_POOL":
                person = pool[rid]
                if any(row[k] != person[k] for k in ("ruler_name", "polity")) or row["reference_power_window"] != person["actual_power_window"]:
                    raise ValueError(f"历史影响规范身份/参考窗口不一致: {rid}")
            if LABEL_MAPPING.get(row["internal_band"]) != row["public_grade"]:
                raise ValueError(f"历史影响公众标签错误: {rid}")
            if set(row["dimensions"]) != set(DIMENSIONS) or any(v["grade"] not in DIMENSION_GRADES for v in row["dimensions"].values()):
                raise ValueError(f"历史影响四维不完整: {rid}")
            _validate_public_text(row.get("public_total_basis"), "public_total_basis", rid)
            _validate_public_text(row.get("public_boundary"), "public_boundary", rid)
            if "impact_nature_basis" in row:
                _validate_public_text(row["impact_nature_basis"], "impact_nature_basis", rid)
            if "impact_nature_source_ref_indices" in row:
                _validate_source_indices(row["impact_nature_source_ref_indices"], len(row["source_refs"]), "impact_nature_source_ref_indices", required=True)
            for dimension_key in DIMENSIONS:
                dimension = row["dimensions"][dimension_key]
                _validate_public_text(dimension.get("public_basis"), f"dimensions.{dimension_key}.public_basis", rid)
                if "public_source_ref_indices" in dimension:
                    _validate_source_indices(dimension["public_source_ref_indices"], len(row["source_refs"]), f"{rid}/{dimension_key}")
            if row["dimensions"]["scope"]["boundary_note"]:
                raise ValueError(f"范围只发布主档，边界须写为事实说明: {rid}")
            if "scope_assessment" in row and not all(row["scope_assessment"].get(k) for k in ("actual_changes", "baseline_and_exclusions", "overall_grade_reasoning", "method")):
                raise ValueError(f"范围复核未闭合实际变化、基线或总档: {rid}")
            if row["confidence"] not in {"HIGH", "MEDIUM", "LOW"} or (row["public_grade"] == "S+" and row["confidence"] == "LOW"):
                raise ValueError(f"历史影响置信度不符合合同: {rid}")
            for key in ("nearest_feasible_counterfactual", "personal_causal_boundary", "paradigm_analysis", "grade_basis", "source_refs", "impact_nature", "counterfactual_entry", "foundation", "paradigm_review", "confidence_basis", "source_trace"):
                if not row.get(key):
                    raise ValueError(f"历史影响必要依据缺失: {rid}/{key}")
            if not all(row["counterfactual_entry"].get(k) for k in ("anchor", "retained_conditions", "functional_alternative", "identity_exclusion")):
                raise ValueError(f"反事实删除点或保留条件不完整: {rid}")
            chains = row["macro_chains"]
            if not 1 <= len(chains) <= 3 or len({c["chain_id"] for c in chains}) != len(chains):
                raise ValueError(f"历史影响宏观主链不符合合同: {rid}")
            for chain in chains:
                _validate_source_indices(chain.get('source_ref_indices'), len(row['source_refs']), f"{rid}/{chain['chain_id']}", required=True)
                if not chain["title"] or not chain["narrative"]:
                    raise ValueError(f"历史影响主链来源错误: {rid}")
                if chain.get("chain_kind") != "MACRO_TRANSFORMATION":
                    raise ValueError(f"工程或其他非宏观事实不能独立作为主链: {rid}")
            if any("public_events" in chain for chain in chains):
                for chain in chains:
                    label = f"{rid}/{chain['chain_id']}"
                    events = chain.get("public_events")
                    if not isinstance(events, list) or not events:
                        raise ValueError(f"历史影响公开事件缺失: {label}")
                    _validate_public_text(chain["title"], "title", label)
                    _validate_public_text(chain["narrative"], "narrative", label)
                    for event in events:
                        _validate_public_text(event.get("title"), "public_events.title", label)
                        _validate_public_text(event.get("text"), "public_events.text", label)
                        indices = event.get("source_ref_indices")
                        _validate_source_indices(indices, len(row["source_refs"]), label, required=True)
                        if any(i not in chain["source_ref_indices"] or not reading_source(row["source_refs"][i]).get("reading_url")
                               for i in indices):
                            raise ValueError(f"历史影响公开事件缺少对应轨迹的可读出处: {label}")
            foundation = row["foundation"]
            if foundation.get("base_band") not in DIMENSION_GRADES or not foundation.get("chain_ids") or not set(foundation["chain_ids"]) <= {c["chain_id"] for c in chains}:
                raise ValueError(f"基础档缺少有效宏观主链: {rid}")
            if not all(foundation.get(k) for k in ("joint_footprint_basis", "causal_adjustment", "causal_application", "paradigm_adjustment")):
                raise ValueError(f"基础档或修正理由不完整: {rid}")
            if foundation.get("decided_internal_band") != row["internal_band"] or foundation.get("decided_public_grade") != row["public_grade"]:
                raise ValueError(f"基础档记录与当前总档声明不同值: {rid}")
            review = row["paradigm_review"]
            if review.get("evidence_status") not in {"LOCATED_RECEPTION", "IMAGE_ONLY", "NOT_LOCATED"} or not review.get("limitation") or not review.get("depth_separation"):
                raise ValueError(f"范式证据状态或去重说明缺失: {rid}")
            receptions = review.get("receptions", [])
            if any(not all(c.get(k) for k in ("receiver", "carrier", "actual_use", "source_basis")) for c in receptions):
                raise ValueError(f"范式接收闭环不完整: {rid}")
            pgrade = row["dimensions"]["paradigm"]["grade"]
            if pgrade in {"A", "A+", "S-", "S", "S+"} and not receptions:
                raise ValueError(f"已发布范式档缺少接收案例: {rid}")
            if pgrade in {"S-", "S", "S+"} and len({c["receiver"] for c in receptions}) < 2:
                raise ValueError(f"高范式缺少独立接收者: {rid}")
            for key in ("paradigm_review", "scope_assessment", "depth_review", "causal_review"):
                _validate_source_indices(row.get(key, {}).get('source_ref_indices', []), len(row['source_refs']), f"{rid}/{key}")
            if any(s["kind"] not in {"LOCAL_FORMAL_RECORD", "LOCAL_FORMAL_DOCUMENT"} for s in row.get("related_fact_entries", [])):
                raise ValueError(f"相关事实入口类型错误: {rid}")
            for source in row["source_refs"] + row.get("related_fact_entries", []):
                if source["kind"] == "LOCAL_FORMAL_RECORD":
                    path = (root / source["path"]).resolve()
                    if not path.is_relative_to(root.resolve()) or source["ruler_id"] != rid:
                        raise ValueError(f"历史影响来源路径或归人错误: {rid}")
                    source_key = (source["path"], _source_collection(source))
                    if source_key not in sources:
                        sources[source_key] = _source_records(load_json(path), source)
                    if rid not in sources[source_key]:
                        raise ValueError(f"历史影响来源人物不存在: {rid}")
                    source_row = sources[source_key][rid]
                    if not set(source.get("parent_ids", [])) <= {p["parent_id"] for p in source_row.get("parent_chains", [])}:
                        raise ValueError(f"历史影响引用的正式父链不存在: {rid}")
                    if any(k not in source_row for k in source.get("field_paths", [])):
                        raise ValueError(f"历史影响引用的事实字段不存在: {rid}")
                elif source["kind"] == "LOCAL_FORMAL_DOCUMENT":
                    path = (root / source["path"]).resolve()
                    if not path.is_relative_to(root.resolve()) or source.get("ruler_name") != row["ruler_name"] or row["ruler_name"] not in path.read_text(encoding="utf-8"):
                        raise ValueError(f"历史影响文档来源归人错误: {rid}")
                elif source["kind"] == "HISTORICAL_WEB_SOURCE":
                    if urlparse(source.get("url", "")).scheme != "https" or not all(source.get(k) for k in ("title", "evidence_note", "verification_mode")):
                        raise ValueError(f"历史影响外部来源缺少离线证据说明: {rid}")
                    passages = source.get('public_passages', [])
                    if not isinstance(passages, list) or any(
                        not isinstance(passage, dict) or set(passage) != {'locator', 'context', 'quote'}
                        or any(not isinstance(text, str) or not text.strip() for text in passage.values())
                        for passage in passages
                    ):
                        raise ValueError(f"历史影响公开原典摘录缺少定位、语境或正文: {rid}")
                elif source["kind"] != "IMPORTED_ADJUDICATION" or not all(source.get(k) for k in ("document", "section", "subsection", "adopted_excerpt", "evidence_role")):
                    raise ValueError(f"历史影响导入段落定位不完整: {rid}")
    if check_reader:
        from .reading_layout import check_reading
        check_reading(root, entry['markdown'], render(payload, document_path=entry['markdown']))
    return {"status": "PASS", "validation_scope": "IDENTITY_COVERAGE_LABELS_LINEAGE_AND_READER_NOT_HISTORICAL_READJUDICATION", "main_pool_count": len(main), "supplementary_count": len(extra)}
