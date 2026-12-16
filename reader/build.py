"""Build the static reading layer from registered settlements; never adjudicate."""
from pathlib import Path
from copy import deepcopy
import json
import os
import sys
import argparse
import hashlib
from html.parser import HTMLParser
import re
from html import escape
from urllib.parse import unquote, quote

import yaml

ROOT = Path(__file__).resolve().parents[1]
DETAILS_DIR = ROOT / "reader/data/people"
SECOND_ITEM_READER_SUMMARIES = "reader/second-item-summaries.json"
SOURCE_IDENTITY_PATH = ROOT / "reader/source-revision.json"
PERSON_NOTES_SOURCE = ROOT / "reader/person-reading-notes.json"
PERSON_NOTES_SNAPSHOT = ROOT / "reader/data/person-reading-notes.json"
READER_RUNTIME_SCRIPTS = (
    "fourth-item-reasons.js",
    "fourth-item-a-public.js",
    "fourth-item-b-public.js",
    "fourth-item-c-public.js",
    "third-item-c-public.js",
    "third-item-b-public.js",
    "third-item-a-public.js",
    "second-item-public-alias.js",
    "second-item-c-public.js",
    "second-item-a-public.js",
    "second-item-b1-public.js",
    "second-item-public-labels.js",
    "person-reading-notes.js",
)
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
from reader.presentation import period_label, prepare_collections
from emperor_v4.evaluation.composite_ranking import first_item_add_on
from emperor_v4.json_format import json_text
from emperor_v4.reader_scores import project as public_scores, metadata as public_score_metadata
from emperor_v4.evaluation.formal_json_store import load_json
from emperor_v4.evaluation.first_item_public_outcomes import (
    load_first_item_public_outcomes,
    public_outcome_for_name,
    SOURCE_MARKDOWN_PATH as FIRST_A_SOURCE,
    _parse_source_sections as parse_first_a_source,
)
from emperor_v4.evaluation.profile_parent_schema import parent_chains, representative_parent_chains
from emperor_v4.evaluation.profile_m1_evidence import verify_evidence_scope
from emperor_v4.evaluation.historical_impact import (
    SOURCE_DISPLAY, reading_causality, reading_source as impact_reading_source, reading_story_sources,
)
from emperor_v4.evaluation.first_item_c_public import (
    load_first_item_c_public, public_commander_for_name,
    SOURCE_MARKDOWN_PATH as FIRST_C_SOURCE,
)
from emperor_v4.evaluation.first_item_b1_cost_public import (
    load_first_item_b1_cost_public, B1_SOURCE as FIRST_B1_SOURCE, COST_SOURCE as FIRST_COST_SOURCE,
)
from emperor_v4.evaluation.first_item_b2_public import load_first_item_b2_public, SOURCE as FIRST_B2_SOURCE
from emperor_v4.evaluation.composite_details import load_detail_sources, SECOND
from emperor_v4.evaluation.third_item_d_settlement import FORMAL_SETTLEMENT_JSON_PATH as THIRD_D_PATH

NET_READER_EXTRA_SOURCES = {
    "D1": SECOND + "政权交接稳定/01-D1继任行政连续性方向卡.json",
    "D3": SECOND + "政权交接稳定/02-D3政权交接稳定方向卡.json",
    "ML": "config/third-item/third-item-military-net-loss-penalties.json",
    "THIRD_D": THIRD_D_PATH.as_posix(),
}
HANDOFF_PUBLIC_GRADE = {0: "E", 1: "D", 2: "C", 3: "B", 4: "A", 5: "S"}


def handoff_public_grade(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "未定"
    if not number.is_integer():
        return "未定"
    return HANDOFF_PUBLIC_GRADE.get(int(number), "未定")


def reader_source_identity(*, write=False):
    """Pin reader source links to the source commit that passed validation."""
    repository = os.environ.get("GITHUB_REPOSITORY", "").strip()
    revision = os.environ.get("GITHUB_SHA", "").strip().lower()
    if repository and revision:
        if not re.fullmatch(r"[^/\\s]+/[^/\\s]+", repository):
            raise ValueError("Invalid GITHUB_REPOSITORY for reader source identity")
        if not re.fullmatch(r"[0-9a-f]{40,64}", revision):
            raise ValueError("Invalid GITHUB_SHA for reader source identity")
        identity = {"repository": repository, "revision": revision}
        if write:
            SOURCE_IDENTITY_PATH.write_text(
                json_text(identity),
                encoding="utf-8",
                newline="\n",
            )
        return identity
    if SOURCE_IDENTITY_PATH.exists():
        identity = json.loads(SOURCE_IDENTITY_PATH.read_text(encoding="utf-8"))
        repository = str(identity.get("repository") or "").strip()
        revision = str(identity.get("revision") or "").strip().lower()
        if repository and revision:
            return {"repository": repository, "revision": revision}
    return {"repository": "", "revision": ""}


def write_generated_text(path, content):
    if path.exists() and path.read_bytes() == content.encode('utf-8'):
        return
    import tempfile
    temporary_dir = ROOT / '.tmp' / 'reader-writes'
    temporary_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='\n',
                                     dir=temporary_dir, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(content)
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def person_notes_snapshot(*, check=False, write=True):
    content = PERSON_NOTES_SOURCE.read_text(encoding="utf-8")
    expected = content if content.endswith("\n") else content + "\n"
    if check:
        if not PERSON_NOTES_SNAPSHOT.exists() or PERSON_NOTES_SNAPSHOT.read_text(encoding="utf-8") != expected:
            raise ValueError("Reader person-reading-notes snapshot is stale")
    elif write:
        PERSON_NOTES_SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
        write_generated_text(PERSON_NOTES_SNAPSHOT, expected)


def person_note_reference_issues(records, notes, *, require_home_intro=False):
    """Report missing editorial anchors against the actual public projection."""
    by_id = {record['ruler_id']: record for record in records}
    issues = []
    for rid in sorted(by_id.keys() ^ notes.get('records', {}).keys()):
        issues.append((rid, 'coverage', []))
    for rid, entry in notes.get('records', {}).items():
        record = by_id.get(rid, {})
        supplementary = record.get('supplementary')
        expected_sections = {'impact'} if supplementary else {'outcome', 'profile', 'impact'}
        overview = entry.get('overview', {})
        for section in sorted(expected_sections ^ overview.keys()):
            issues.append((rid, section, []))
        sections = dict(overview)
        if require_home_intro or 'home_intro' in entry:
            sections['home_intro'] = entry.get('home_intro', {})
        sections.update({f"net.{key}": block for key, block in entry.get("net", {}).items()})
        for axis, reason in entry.get('profile_grade_reasons', {}).items():
            path = ['axes', axis, 'grade_basis']
            source = record.get('axes', {}).get(axis, {}).get('grade_basis')
            if not source or reason.get('source') != source or not str(reason.get('text') or '').strip():
                issues.append((rid, f'profile_grade_reasons.{axis}', path))
        for system, chapters in entry.get('reading', {}).items():
            if system not in {'profile', 'impact', 'second', 'third', 'fourth'} or not isinstance(chapters, list) or not chapters:
                raise ValueError(f'Invalid reader narrative section: {rid}/{system}')
            for i, chapter in enumerate(chapters):
                if set(chapter) != {'title', 'text', 'evidence'} or not chapter['title']:
                    raise ValueError(f'Invalid reader narrative chapter: {rid}/{system}/{i}')
                groups = {'second': {'method', 'finance', 'handoff'}, 'third': {'strategic', 'military'}, 'fourth': {'civilization'}}
                for ref in chapter['evidence']:
                    path = ref.get('path', [])
                    allowed = (system == 'profile' and path[:1] == ['axes']) or (system == 'impact' and path[:1] == ['impact'])
                    if system in groups:
                        allowed = len(path) >= 5 and path[:2] == ['net', 'component_details'] and path[2] in groups[system]
                    if not allowed:
                        issues.append((rid, f'reading.{system}.{i}', path))
                sections[f'reading.{system}.{i}'] = chapter
        for section, block in sections.items():
            if not block.get('text') or not block.get('evidence'):
                issues.append((rid, section, []))
            for reference in block.get('evidence', []):
                if 'explanation' in reference and (not section.startswith('reading.') or
                        not isinstance(reference['explanation'], str) or not reference['explanation'].strip()):
                    raise ValueError(f'Invalid narrative evidence explanation: {rid}/{section}')
                if section == 'net.fourth' and reference.get('path', [])[:3] != ['net', 'component_details', 'civilization']:
                    issues.append((rid, section, reference.get('path', [])))
                    continue
                if section == 'net.third':
                    path = reference.get('path', [])
                    allowed = False
                    if len(path) >= 5 and path[:2] == ['net', 'component_details']:
                        group, position = path[2:4]
                        items = (record.get('net') or {}).get('component_details', {}).get(group, [])
                        if isinstance(position, int) and 0 <= position < len(items):
                            item = items[position]
                            allowed = (group == 'strategic' and item.get('label') in ('A1', 'A2', 'B1', 'B2', 'B4')) or (
                                group == 'military' and item.get('label') in ('普通成本扣分', 'ML扣分', '第三项合计'))
                    if not allowed:
                        issues.append((rid, section, path))
                        continue
                if supplementary and reference['path'][:1] != ['impact']:
                    issues.append((rid, section, reference['path']))
                    continue
                value = record
                for key in reference['path']:
                    if isinstance(value, dict):
                        value = value.get(key)
                    elif isinstance(value, list) and isinstance(key, int) and 0 <= key < len(value):
                        value = value[key]
                    else:
                        value = None
                        break
                if not isinstance(value, str) or reference['quote'] not in value:
                    issues.append((rid, section, reference['path']))
    return issues


def index(rows):
    result = {r["ruler_id"]: r for r in rows}
    if len(result) != len(rows):
        raise ValueError("Duplicate ruler_id")
    return result


def pick(row, fields):
    return {k: row[k] for k in fields if k in row}


def local_sources(value):
    """Resolve local reference availability without inventing replacement evidence."""
    if isinstance(value, dict):
        return {p for child in value.values() for p in local_sources(child)}
    if isinstance(value, list):
        return {p for child in value for p in local_sources(child)}
    if isinstance(value, str) and value.startswith(("docs/", "config/", "archive/")) and "\n" not in value:
        return {value}
    return set()


def source_file(ref):
    """Accept both Markdown fragments and existing path:line citations."""
    return re.sub(r":\d+(?:-\d+)?$", "", unquote(ref.split("#", 1)[0]))


def split_source_refs(ref):
    parts = [part.strip() for part in ref.split("；")]
    if all(part.startswith(("docs/", "config/", "archive/", "https://", "http://")) for part in parts):
        return parts
    return [ref]


FORMAL_CONTEXT_FIELDS = [
    "parent_id",
    "parent_ref",
    "title",
    "mechanism",
    "mechanisms",
    "cycle_basis",
    "process_narrative",
    "basis",
    "source_refs",
    "cycle_anchor_refs",
    "direct_process_refs",
    "direction",
    "consumption_status",
    "intensity",
    "material_intensity",
    "attribution",
    "attribution_basis",
    "role_attribution",
    "limitations",
    "limitation",
    "intensity_and_role_basis",
    "evidence_title",
    "evidence_detail",
    "lifecycle_narrative",
    "coalition_task",
    "group_structure",
    "interests_and_security_expectations",
    "personal_choice",
    "status_and_resource_configuration",
    "political_credit_and_delivery",
    "feedback_and_conflict_handling",
    "exit_result",
    "counterevidence",
    "lifecycle_reasoning",
    "boundary_review",
]

LEARNING_CONTEXT_FIELDS = [
    "cycle_type",
    "lifecycle_review",
    "secondary_projection_reason",
    "feedback_suppression_review",
    "source_review",
]

DESIGN_CONTEXT_FIELDS = [
    "architecture_magnitude", "consumption_status", "integrated_parent_id",
    "structural_problem", "constraints", "feasible_choice", "personal_choice",
    "interfaces", "operation", "feedback", "revision", "validation_boundary",
    "historical_source_descriptions", "source_review",
]

DIPLOMATIC_CONTEXT_FIELDS = [
    "relationship_phase", "political_membership_at_cycle_start",
    "membership_relative_to_evaluated_ruler", "counterparty_condition_authenticity",
    "identity_transition_point", "axis_out_reason", "source_adoption_note",
    "attribution_basis", "actual_window", "adversity_origin", "marriage_policy_review",
    "source_review",
]


def runtime_script_blocks(filenames=READER_RUNTIME_SCRIPTS):
    """Freeze validated runtime JS directly into the generated reader artifact."""
    blocks = []
    for filename in filenames:
        source = (ROOT / "reader" / filename).read_text(encoding="utf-8")
        source = source.replace("</script>", r"<\/script>")
        blocks.append(f"<script>\n{source}\n</script>")
    return "\n".join(blocks)


def _formal_context_projection(context, *, learning=False, design=False, diplomatic=False, organization=False, strategy=False):
    # Public reading may only expose fields that already exist in the formal
    # record. Never synthesize direction, strength, attribution or limits here.
    result = pick(context, FORMAL_CONTEXT_FIELDS + (LEARNING_CONTEXT_FIELDS if learning else [])
                + (DESIGN_CONTEXT_FIELDS if design else [])
                + (DIPLOMATIC_CONTEXT_FIELDS if diplomatic else [])
                + (["secondary_projection_reason"] if organization or strategy else []))
    if isinstance(context.get("source_review"), list):
        reviews = [review for review in context["source_review"] if isinstance(review, dict)]
        if reviews or "source_review" in result:
            result["source_review"] = reviews
    if organization:
        from emperor_v4.evaluation.profile_m5 import uses_shared_scope

        if uses_shared_scope(context):
            result["uses_m5_scope_guide"] = True
    return result


def axis_projection(row, fields, m1_archive_context=None):
    result = pick(row, fields)
    if row.get('axis_code') == 'C4':
        applicability = row.get('applicability', {})
        result.update(applicability_status=applicability.get('status'),
                      applicability_basis=applicability.get('basis'))
        if row.get('architecture_review'):
            result['architecture_review'] = pick(row['architecture_review'], ['magnitude', 'basis'])
        if row.get('horizontal_calibration'):
            result['horizontal_calibration'] = row['horizontal_calibration']
    if row.get('axis_code') == 'C2':
        result.update(pick(row, ['review_status', 'evidence_floor_review', 'non_scoring_observations']))
    if (row.get('public_reading') or {}).get('schema_version') == 'profile-m1-authored-reading-v1' and (row['public_reading'].get('career_review') or row['public_reading'].get('comparisons')):
        from emperor_v4.evaluation.profile_m1_public import archive_projection
        result['m1_archive_links'] = archive_projection(row, ROOT, m1_archive_context)
    chains = parent_chains(row)
    if row.get("axis_code") == "C3":
        from emperor_v4.evaluation.profile_c3_reading import additional_process_start

        result["reader_process_starts"] = {
            parent["parent_id"]: additional_process_start(parent)
            for parent in chains if parent.get("evidence_detail") and parent.get("lifecycle_narrative")
        }
    result["source_refs"] = list(dict.fromkeys(
        ref for owner in [row, *chains]
        for ref in owner.get("source_refs", []) if isinstance(ref, str)
    ))
    counter = row.get("counterpattern")
    if isinstance(counter, dict):
        ids = {ref for values in counter.values() if isinstance(values, list) for ref in values if isinstance(ref, str)}
        result["context_lookup"] = {
            p["parent_id"]: _formal_context_projection(
                p, learning=row.get('axis_code') == 'C2', strategy=row.get('axis_code') == 'C1')
            for p in chains if p.get("parent_id") in ids
        }
        missing = ids - result["context_lookup"].keys()
        if missing:
            raise ValueError(f"Unresolved context references: {sorted(missing)}")

    # Only project explicitly declared representative material. The helper can
    # fall back to all parent chains for legacy callers, so do not call it when
    # the formal record has not declared representatives.
    declared_representatives = (
        row.get("representative_parent_ids") is not None
        or isinstance(row.get("representative_parent_contexts"), list)
    )
    if declared_representatives:
        result["representative_contexts"] = [
            _formal_context_projection(context, learning=row.get('axis_code') == 'C2',
                                       design=row.get('axis_code') == 'C4',
                                       diplomatic=row.get('axis_code') == 'M2',
                                       organization=row.get('axis_code') == 'M5',
                                       strategy=row.get('axis_code') == 'C1')
            for context in (chains if row.get('axis_code') in {'C4', 'M2'} else representative_parent_chains(row))
            if isinstance(context, dict)
        ]

    if row.get("axis_code") == "C5" and isinstance(row.get("public_evidence_points"), list):
        result["public_evidence_points"] = [
            pick(point, ["title", "details", "source_review"])
            for point in row["public_evidence_points"] if isinstance(point, dict)
        ]
    if row.get("axis_code") == "C5":
        from emperor_v4.evaluation.profile_c5_reading import uses_shared_position_guide

        if uses_shared_position_guide(row):
            result["uses_shared_position_guide"] = True
    return result

def _clean_text(value):
    if not isinstance(value, str):
        return ""
    return re.sub(r"\s+", " ", value).strip()


def _first_text(*values):
    for value in values:
        text = _clean_text(value)
        if text:
            return text
    return ""


def _unique_texts(values, limit=4):
    result = []
    seen = set()
    for value in values:
        text = _clean_text(value)
        if not text or text in seen:
            continue
        seen.add(text)
        result.append(text)
        if limit is not None and len(result) >= limit:
            break
    return result


def _formal_source_refs(record, *extra):
    refs = []
    for ref in extra:
        if isinstance(ref, str) and ref.startswith(("docs/", "config/", "archive/")):
            refs.append(ref)
    if isinstance(record, dict):
        refs.extend(sorted(local_sources(record)))
    selected = list(dict.fromkeys(refs))[:8]
    return list(dict.fromkeys(part for ref in selected for part in split_source_refs(ref)))


def _attach_reader(item, *, kind, summary="", how="", boundary="", source_refs=(), highlights=()):
    """Attach explicitly supplied display fields; never infer prose from records."""
    result = dict(item)
    result["reader_kind"] = kind
    for key, value in (("reader_summary", summary), ("reader_boundary", boundary), ("reader_how", how)):
        if value:
            result[key] = value
    if highlights:
        result["reader_highlights"] = _unique_texts(highlights, limit=None)
    refs = _formal_source_refs(None, item.get("source"), item.get("applied_source"), *source_refs)
    if refs:
        result["reader_source_refs"] = refs
    return result


def _attach_quality_status(result, record):
    confidence = record.get("confidence")
    labels = {"LOW": "低", "MEDIUM": "中", "HIGH": "高"}
    if confidence not in labels:
        raise ValueError(f"Quality confidence missing: {record.get('ruler_name')}")
    result["reader_confidence"] = confidence
    result["reader_evidence_status"] = record.get("evidence_status")
    result["reader_grade_origin"] = record.get("grade_origin")
    result["reader_quality_status"] = "置信度：" + labels[confidence]
    if record.get("grade_origin") == "MISSING_EVIDENCE_DEFAULT":
        result["reader_quality_status"] += "；缺证默认，不代表已证良好表现"


def _b2_reader_rating(record):
    bands = {"G0": "E", "G1": "D", "G2": "C", "G3": "B", "G4": "A", "G5": "S"}
    positions = {
        "lower": ("-", "下位"), "lower-middle": ("-", "中下位"),
        "middle": ("", "中位"),
        "middle-upper": ("+", "中上位"), "upper": ("+", "上位"),
    }
    suffix, position = positions[record["position"]]
    return bands[record["grade"]] + suffix, position


def _attach_b2_public_reader(item, *, record, how="", source_refs=()):
    """Project B2's explicit public fields without semantic fallback guessing."""
    from emperor_v4.evaluation.second_item_b2_public import display_boundary, display_sources

    if not isinstance(record, dict):
        raise ValueError("B2 reader projection requires a formal record")
    summary = record.get("public_adjudication_summary")
    evidence = record.get("public_evidence_items")
    if not isinstance(summary, str) or not summary.strip():
        raise ValueError(f"B2 formal public summary is missing: {record.get('ruler_name')}")
    if not isinstance(evidence, list) or (not evidence and record.get("grade_origin") != "MISSING_EVIDENCE_DEFAULT"):
        raise ValueError(f"B2 formal public evidence is missing: {record.get('ruler_name')}")
    result = dict(item)
    result["reader_kind"] = "judgment"
    result["reader_summary"] = summary
    result["public_adjudication_summary"] = summary
    result["public_evidence_items"] = deepcopy(evidence)
    result["reader_public_evidence_items"] = [
        {**deepcopy(entry), 'source_refs': display_sources(entry['source_refs']),
         'display_boundary': display_boundary(entry['public_boundary'])}
        if 'source_refs' in entry else deepcopy(entry) for entry in evidence
    ]
    _attach_quality_status(result, record)
    result["reader_b2_grade"], result["reader_b2_position"] = _b2_reader_rating(record)
    result["reader_b2_collection_id"] = record["ruler_id"]
    result["reader_highlights"] = _unique_texts(
        [
            f"{entry.get('public_label')}：{entry.get('public_basis')}"
            for entry in evidence
            if isinstance(entry, dict)
        ],
        limit=None,
    )
    boundaries = _unique_texts(
        [entry.get("public_boundary") for entry in evidence if isinstance(entry, dict)],
        limit=None,
    )
    if boundaries:
        result["reader_boundary"] = "；".join(boundaries)
    if how:
        result["reader_how"] = how
    refs = _formal_source_refs(record, item.get("source"), item.get("applied_source"), *source_refs,
                               *(ref["path"] for entry in evidence for ref in entry.get("source_refs", [])))
    if refs:
        result["reader_source_refs"] = refs
    return result


def _attach_method_public_reader(item, *, axis, record, how=""):
    """A/B1 overviews consume the same declared public prose as detail cards."""
    summary = record.get("public_adjudication_summary")
    boundary = record.get("public_boundary")
    if not isinstance(summary, str) or not summary.strip():
        raise ValueError(f"{axis} formal public summary is missing: {record.get('ruler_name')}")
    if axis == "A":
        from emperor_v4.evaluation.second_item_a_public import (
            display_boundary, display_source_label, display_summary, public_evidence_items,
        )

        if not isinstance(record.get("public_story"), str) or not record["public_story"].strip():
            raise ValueError(f"A formal public story is missing: {record.get('ruler_name')}")
        evidence = public_evidence_items(record)
        summary = display_summary(summary)
        boundary = display_boundary(boundary) if boundary else ""
        for entry in evidence:
            for source in entry["public_sources"]:
                source["label"] = display_source_label(source)
    elif axis == "B1":
        evidence = record.get("public_evidence_items")
        if not isinstance(evidence, list) or not evidence:
            raise ValueError(f"B1 formal public evidence is missing: {record.get('ruler_name')}")
        evidence = deepcopy(evidence)
    else:
        raise ValueError(f"Unsupported method axis: {axis}")
    result = dict(item)
    result.update(reader_kind="judgment", reader_summary=summary,
                  public_adjudication_summary=summary, reader_public_evidence_items=evidence,
                  reader_how=how, reader_source_refs=_formal_source_refs(record, item.get("source"), item.get("applied_source")))
    if axis == "A":
        result["reader_story"] = record["public_story"]
    elif axis == "B1":
        from emperor_v4.evaluation.second_item_b1_settlement import display_index_calculation

        _attach_quality_status(result, record)
        for source_key, reader_key in (
            ("public_story", "reader_story"),
            ("public_responsibility", "reader_responsibility"),
            ("public_index_calculation", "reader_index_calculation"),
        ):
            value = record.get(source_key)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"B1 formal {source_key} is missing: {record.get('ruler_name')}")
            result[reader_key] = value
        result["reader_how"] = display_index_calculation(record["public_index_calculation"])
    if isinstance(boundary, str) and boundary.strip():
        result["reader_boundary"] = boundary
    elif axis == "B1":
        boundaries = _unique_texts([node.get("public_boundary") for node in evidence], limit=None)
        if boundaries:
            result["reader_boundary"] = "\n\n".join(boundaries)
    return result


def _attach_second_item_c_public_reader(item, *, axis, record, how="", source_refs=()):
    """Project C1-C4 explicit public fields without reader-side adjudication."""

    if not isinstance(record, dict):
        raise ValueError(f"{axis} reader projection requires a formal record")
    if axis == 'C4':
        from emperor_v4.evaluation.second_item_c_reading import recovery_public_record
        record = recovery_public_record(record)
    summary = record.get("public_adjudication_summary")
    evidence = record.get("public_evidence_items")
    if not isinstance(summary, str) or not summary.strip():
        raise ValueError(f"{axis} formal public summary is missing: {record.get('ruler_name')}")
    if not isinstance(evidence, list) or not evidence:
        raise ValueError(f"{axis} formal public evidence is missing: {record.get('ruler_name')}")
    result = dict(item)
    result["reader_kind"] = "judgment"
    result["public_component_label"] = {"C1":"民生", "C2":"经济财政", "C3":"社会安全", "C4":"恢复与额外代价"}[axis]
    if axis == 'C4':
        from emperor_v4.evaluation.civilian_harm import formal_net_line, mechanism_label
        result['civilian_harm_formula'] = formal_net_line(record)
        result['civilian_harm_status_label'] = mechanism_label(record)
    result["reader_public_c"] = {key: deepcopy(record[key]) for key in (
        "public_story", "public_adjudication_summary", "public_evidence_items",
        "public_boundary", "public_loss_label", "public_calculation",
        "public_related_source_refs", "public_source_note",
    )}
    from emperor_v4.evaluation.second_item_c_materials import material_groups
    from emperor_v4.evaluation.reading_layout import evidence_repeated_in_story
    from emperor_v4.evaluation.second_item_c_reading import (
        display_calculation, display_evidence_basis, display_state_finding, specific_public_boundary,
    )
    from emperor_v4.evaluation.second_item_c_source_display import material_excerpts, reading_source
    from emperor_v4.evaluation.second_item_c_source_notes import specific_source_note, uses_shared_collection_scope
    public = result["reader_public_c"]
    display_summary, display_loss = display_state_finding(axis, record)
    for name, value in (
        ("adjudication_summary", display_summary), ("loss_label", display_loss),
        ("calculation", display_calculation(record["public_calculation"])),
    ):
        if public["public_" + name] != value:
            public["display_" + name] = value
    public["specific_source_note"] = specific_source_note(record["public_source_note"])
    public["specific_boundary"] = specific_public_boundary(axis, record["public_boundary"])
    shared_scope_ids = [entry['id'] for entry in evidence if uses_shared_collection_scope(entry)]
    if shared_scope_ids:
        public["shared_collection_scope_ids"] = shared_scope_ids
    repeated = evidence_repeated_in_story(record)
    if repeated:
        public["story_evidence_ids"] = repeated
    refs = record["public_related_source_refs"]
    groups = material_groups(refs)
    public["related_material_groups"] = groups
    grouped_excerpts = {}
    for label, entries in groups.items():
        for position, group in enumerate(entries):
            if any(refs[index].get('public_source_passages') or refs[index].get('public_excerpt') for index in group[1:]):
                grouped_excerpts.setdefault(label, {})[position] = material_excerpts([refs[index] for index in group])
    if grouped_excerpts:
        public["related_material_excerpts"] = grouped_excerpts
    public["public_related_source_refs"] = [reading_source(ref) for ref in record["public_related_source_refs"]]
    for entry in public["public_evidence_items"]:
        basis = display_evidence_basis(axis, record, entry)
        if basis != entry['public_basis']:
            entry['display_basis'] = basis
        if 'source_refs' in entry:
            entry['source_refs'] = [reading_source(ref) for ref in entry['source_refs']]
    result["public_loss_label"] = record["public_loss_label"]
    if axis == 'C4':
        result['reader_public_c']['public_reading_sections'] = deepcopy(record['public_reading_sections'])
    result["reader_story"] = record["public_story"]
    result["reader_summary"] = summary
    result["public_adjudication_summary"] = summary
    result["reader_boundary"] = record["public_boundary"]
    result["reader_how"] = record["public_calculation"]
    refs = _formal_source_refs(record, item.get("source"), item.get("applied_source"), *source_refs)
    if refs:
        result["reader_source_refs"] = refs
    return result


def _attach_d1_d3_public_reader(item, *, record, axis, how="", source_refs=()):
    """Project D1/D3's explicit public fields without generic fallback guessing."""

    if not isinstance(record, dict):
        raise ValueError(f"{axis} reader projection requires a formal record")
    from emperor_v4.evaluation.reading_layout import evidence_repeated_in_story
    from emperor_v4.evaluation.second_item_d1_d3_public import display_reason, display_scope, display_source, public_record
    record = public_record(record)
    summary = record.get("public_adjudication_summary")
    evidence = record.get("public_evidence_items")
    if not isinstance(summary, str) or not summary.strip():
        raise ValueError(f"{axis} formal public summary is missing: {record.get('ruler_name')}")
    if not isinstance(evidence, list) or not evidence:
        raise ValueError(f"{axis} formal public evidence is missing: {record.get('ruler_name')}")
    result = dict(item)
    result["reader_kind"] = "judgment"
    result["public_component_label"] = {"D1": "行政连续性", "D3": "交接稳定"}[axis]
    result["reader_summary"] = summary
    result["public_adjudication_summary"] = summary
    result["reader_handoff_reason"] = display_reason(record)
    repeated = evidence_repeated_in_story(record)
    if repeated:
        result["reader_handoff_story_evidence_ids"] = repeated
    result["public_evidence_items"] = deepcopy(evidence)
    result["reader_public_evidence_items"] = deepcopy(evidence)
    result["reader_public_d"] = {
        "public_story": record["public_story"],
        "public_adjudication_summary": summary,
        **{key: display_scope(record[key], axis, key) for key in ("public_window", "public_responsibility", "public_boundary")},
        "public_evidence_items": deepcopy(evidence),
    }
    result["reader_handoff_scope_href"] = f"second-item-d.html#handoff-scope-{axis.lower()}"
    for entry in result["reader_public_d"]["public_evidence_items"]:
        entry['public_boundary'] = display_scope(entry['public_boundary'], axis, 'public_boundary')
        entry['source_refs'] = [display_source(ref) for ref in entry['source_refs']]
    result["reader_highlights"] = _unique_texts(
        [
            f"{entry.get('public_role')}：{entry.get('public_basis')}"
            for entry in evidence
            if isinstance(entry, dict)
        ],
        limit=None,
    )
    boundaries = _unique_texts(
        [entry.get("public_boundary") for entry in evidence if isinstance(entry, dict)],
        limit=None,
    )
    if boundaries:
        result["reader_boundary"] = "；".join(boundaries)
    if how:
        result["reader_how"] = how
    refs = _formal_source_refs(record, item.get("source"), item.get("applied_source"), *source_refs)
    if refs:
        result["reader_source_refs"] = refs
    return result


def _attach_formal_public_reader(item, *, record, axis="", how="", source_refs=(), public_label=""):
    """Consume an Item 3/4 public projection without translating formal codes."""

    if not isinstance(record, dict):
        raise ValueError(f"{axis or 'formal'} reader projection requires a formal record")
    projection = record
    projections = record.get("public_axis_projections")
    if axis and isinstance(record.get("axes"), dict):
        projection = record["axes"][axis]
    elif axis and isinstance(record.get("axis_results"), list):
        matches = [entry for entry in record["axis_results"] if entry.get("axis") == axis]
        if len(matches) != 1:
            raise ValueError(f"{axis} formal public axis must have one authoritative record")
        projection = matches[0]
    elif axis and isinstance(projections, dict) and isinstance(projections.get(axis), dict):
        projection = projections[axis]
    summary = projection.get("public_adjudication_summary")
    evidence = projection.get("public_evidence_items")
    if not isinstance(summary, str) or not summary.strip():
        raise ValueError(f"{axis or 'formal'} formal public summary is missing: {record.get('ruler_name')}" )
    if not isinstance(evidence, list) or not evidence:
        raise ValueError(f"{axis or 'formal'} formal public evidence is missing: {record.get('ruler_name')}" )
    result = dict(item)
    result["reader_kind"] = "judgment"
    result["reader_summary"] = summary
    result["public_adjudication_summary"] = summary
    result["public_evidence_items"] = deepcopy(evidence)
    result["reader_public_evidence_items"] = deepcopy(evidence)
    result["public_component_label"] = public_label or projection.get("public_component_label") or record.get("public_component_label")
    result["public_level_label"] = projection.get("public_level_label") or record.get("public_level_label")
    result["reader_highlights"] = _unique_texts(
        [
            f"{entry.get('public_label') or entry.get('public_role')}：{entry.get('public_basis')}"
            for entry in evidence
            if isinstance(entry, dict)
        ],
        limit=None,
    )
    boundaries = _unique_texts(
        [entry.get("public_boundary") for entry in evidence if isinstance(entry, dict)],
        limit=None,
    )
    boundary = projection.get("public_boundary") or record.get("public_boundary")
    if boundary:
        boundaries.insert(0, boundary)
    if boundaries:
        result["reader_boundary"] = "；".join(_unique_texts(boundaries, limit=None))
    if how:
        result["reader_how"] = how
    refs = _formal_source_refs(record, item.get("source"), item.get("applied_source"), *source_refs)
    if refs:
        result["reader_source_refs"] = refs
    return result


def load_net_reader_sources(root):
    """Load formal subitem evidence for reader-only explanations."""
    sources = load_detail_sources(root)
    from emperor_v4.evaluation.second_item_c_reading import calculation_record
    for axis in ('C1', 'C2', 'C3', 'C4'):
        sources[axis] = {rid: calculation_record(axis, row) for rid, row in sources[axis].items()}
    from emperor_v4.evaluation.third_item_c_contract_reading import load_context
    sources['C_review_context'] = load_context(root)
    from emperor_v4.evaluation.third_fourth_item_public import FOURTH_PATH
    sources['fourth_packages'] = {p['package_code']: p for p in load_json(root / FOURTH_PATH)['accepted_packages']}
    sources['first_c_public'] = load_first_item_c_public(root)
    sources['first_b1_public'], sources['first_cost_public'] = load_first_item_b1_cost_public(root)
    sources['first_b2_public'] = load_first_item_b2_public(root)
    for key, path in NET_READER_EXTRA_SOURCES.items():
        payload = load_json(root / path)
        rows = payload["records"]
        sources[key] = index(rows)
        sources[f"{key}_path"] = path
    return sources


def load_second_item_reader_summaries(root, allowed_ids, eligible_ids):
    """Load persisted reader-only conclusions without coupling them to composite rank."""

    path = root / SECOND_ITEM_READER_SUMMARIES
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"Missing reader-only Second Item summaries: {path}") from exc
    if not isinstance(payload, dict) or payload.get("schema_id") != "reader-second-item-conclusion-v1":
        raise ValueError("Invalid reader-only Second Item summary schema")
    summaries = payload.get("summaries")
    if not isinstance(summaries, dict):
        raise ValueError("Reader-only Second Item summaries must be an object")
    allowed = set(allowed_ids)
    eligible = set(eligible_ids)
    outside = sorted(set(summaries) - allowed)
    if outside:
        raise ValueError(f"Reader-only Second Item summaries reference rulers outside the formal pool: {outside}")
    result = {}
    for ruler_id, summary in summaries.items():
        if not isinstance(ruler_id, str) or not ruler_id:
            raise ValueError("Reader-only Second Item summary has an invalid ruler_id")
        if not isinstance(summary, str):
            raise ValueError(f"Reader-only Second Item summary is not text: {ruler_id}")
        summary = _clean_text(summary)
        if not 35 <= len(summary) <= 120:
            raise ValueError(f"Reader-only Second Item summary length is outside 35-120: {ruler_id}")
        if any(mark in summary for mark in ("<", ">")):
            raise ValueError(f"Reader-only Second Item summary must be plain text: {ruler_id}")
        if re.search(r"\d|\b(?:A|B1|B2|C[1-4]|D[13]|G[0-5]|DA[0-4])\b", summary):
            raise ValueError(f"Reader-only Second Item summary exposes internal scoring language: {ruler_id}")
        if re.search(r"推动|带来|因而|使(?:生产|财政|民生|社会|家庭|普通|秩序|行政)|让(?:生产|财政|民生|社会|家庭|普通|秩序|行政)|令(?:生产|财政|民生|社会|家庭|普通|秩序|行政)", summary):
            raise ValueError(f"Reader-only Second Item summary asserts an unqualified method-result causality: {ruler_id}")
        if re.search(r"缺少高风险检验|压力检验不足|风险检验不足|没有经历.*风险|缺乏高风险|评分门槛|相对最强|相对最弱|最强|最弱", summary):
            raise ValueError(f"Reader-only Second Item summary contains a forbidden reader conclusion: {ruler_id}")
        if re.search(r"军事|边疆|边防|统一功业|北伐|远征|军队|军费|军粮|兵变|战争|战乱|战后", summary):
            raise ValueError(f"Reader-only Second Item summary crosses into the military/unification item: {ruler_id}")
        result[ruler_id] = summary
    skipped = payload.get("skipped", [])
    if not isinstance(skipped, list):
        raise ValueError("Reader-only Second Item skipped must be a list")
    skipped_ids = set()
    for item in skipped:
        if not isinstance(item, dict) or not isinstance(item.get("ruler_id"), str) or not isinstance(item.get("reason"), str):
            raise ValueError("Reader-only Second Item skipped entries need ruler_id and reason")
        if not item["reason"].strip():
            raise ValueError(f"Reader-only Second Item skipped entry has an empty reason: {item['ruler_id']}")
        if item["ruler_id"] in result:
            raise ValueError(f"Reader-only Second Item ruler is both summarized and skipped: {item['ruler_id']}")
        if item["ruler_id"] in eligible:
            raise ValueError(f"Reader-only Second Item eligible ruler is skipped: {item['ruler_id']}")
        if item["ruler_id"] in skipped_ids:
            raise ValueError(f"Reader-only Second Item ruler is skipped more than once: {item['ruler_id']}")
        skipped_ids.add(item["ruler_id"])
    return result


def project_net_explanations(person, row, sources, first_item_public_outcomes=None):
    """Add reader-only explanation metadata without changing any scoring value."""
    details = deepcopy(row.get("component_details", {}))
    if not details:
        return details
    ids = person["source_item_ids"]
    name = row["ruler_name"]
    sid, tid, fid = (ids[k] for k in ("second_item", "third_item", "fourth_item"))

    first = {item["label"]: item for item in details.get("first", [])}
    for label, item in list(first.items()):
        if label == "A统一贡献":
            first[label] = _attach_reader(
                item, kind="judgment",
                summary="只评价本人在建国、复国或统一主链中最终留下的稳定控制成果；起点、对手强弱和完成速度不在这里重复计分。",
                how=f"{item.get('note') or '按正式A项控制信用与项目归属'}；单人项目按统一贡献曲线计算，共同项目先生成项目A池再按正式个人信用分账，最终为 {item.get('value')} 分。",
            )
            if item.get("value") is not None:
                if first_item_public_outcomes is None:
                    raise ValueError("第一项A缺少正式公开成果投影")
                first[label]["reader_public_outcome"] = public_outcome_for_name(
                    first_item_public_outcomes, name
                )
                outcome = first[label]["reader_public_outcome"]
                first[label]["reader_how"] = (
                    outcome["public_calculation_basis"]
                    + "\n本人的正式计算：" + outcome["public_calculation"]
                )
        elif label == "B1创业难度与效率":
            if item.get('value') is None:
                first[label] = _attach_reader(item, kind='judgment')
                continue
            public = public_commander_for_name(sources['first_b1_public'], name)
            first[label] = _attach_reader(
                item, kind="judgment",
                summary='\n\n'.join(public[key] for key in ('public_start_basis','public_opponent_basis','public_efficiency_basis')),
                how=public['public_calculation'],
                source_refs=(FIRST_B1_SOURCE.as_posix(),),
            )
            first[label]['reader_public_b1'] = deepcopy(public)
        elif label == "B2组织与整合":
            if item.get('value') is None:
                first[label] = _attach_reader(item, kind='judgment')
                continue
            public = public_commander_for_name(sources['first_b2_public'], name)
            if public['total_points'] != item['value']:
                raise ValueError(f'B2阅读投影与正式分数不同值：{name}')
            first[label] = _attach_reader(
                item, kind="judgment",
                summary=public['public_story'], boundary=public['public_window'],
                how=public['public_method'], source_refs=(FIRST_B2_SOURCE.as_posix(),),
            )
            first[label]['reader_public_b2'] = deepcopy(public)
        elif label == "C军事统帅与战争解题":
            if item.get('value') is None:
                first[label] = _attach_reader(item, kind='judgment')
                continue
            commander = public_commander_for_name(sources['first_c_public'], name)
            first[label] = _attach_reader(
                item, kind="judgment",
                summary=commander['public_story'],
                boundary=commander['public_boundary'],
                source_refs=tuple(commander['public_sources']),
                how=f"正式能力档与归责路线共同换算为 {item.get('value')} 分；{item.get('note', '')}",
            )
            first[label]['reader_public_commander'] = deepcopy(commander)
        elif label == "军事成本扣分":
            if item.get('value') is None:
                first[label] = _attach_reader(item, kind='judgment')
                continue
            cost = sources["first_cost"].get(name, {})
            public = public_commander_for_name(sources['first_cost_public'], name)
            first[label] = _attach_reader(
                item, kind="judgment", summary=public['public_basis'],
                how=f"正式军事成本档与档内位置按成本表换算为扣 {item.get('value')} 分。",
                boundary=public['public_responsibility_window'],
                source_refs=(FIRST_COST_SOURCE.as_posix(), *cost.get('source_refs',[])),
            )
            first[label]['reader_public_cost'] = deepcopy(public)
        else:
            first[label] = _attach_reader(item, kind="calculation")
    if first:
        values = {label: item.get("value") for label, item in first.items()}
        if "四轴合计" in first:
            first["四轴合计"]["reader_how"] = (
                f"A统一贡献 + B1创业难度与效率 + B2组织与整合 + C军事统帅与战争解题 = {values.get('四轴合计')} 分。"
            )
        if "第一项净分" in first:
            first["第一项净分"]["reader_how"] = (
                f"四轴合计 {values.get('四轴合计')} − 军事成本扣分 {values.get('军事成本扣分')}，最低按0计，得到 {values.get('第一项净分')} 分。"
            )
        if "附加F" in first:
            first["附加F"]["reader_how"] = (
                f"第一项净分再按总榜附加F曲线折算，得到 {values.get('附加F')} 分。"
            )
        details["first"] = [first[item["label"]] for item in details["first"]]

    method_records = {"A制度建设": "A", "B1官僚治理": "B1", "B2反馈与约束": "B2"}
    method = {item["label"]: item for item in details.get("method", [])}
    for label, key in method_records.items():
        if label in method:
            item = method[label]
            record = sources[key][sid]
            how = f"正式方向指数为 {item.get('value')}；该指数随后进入治理手段合成公式。"
            if key == "B2":
                method[label] = _attach_b2_public_reader(item, record=record, how=how)
            else:
                method[label] = _attach_method_public_reader(item, axis=key, record=record, how=how)
    if method:
        values = {label: item.get("value") for label, item in method.items()}
        for label in ("AB计分块", "B2折算", "治理手段"):
            if label in method:
                method[label] = _attach_reader(method[label], kind="calculation")
        if "AB计分块" in method:
            method["AB计分块"]["reader_how"] = (
                f"0.8 × [max(A制度建设, B1官僚治理) + 0.5 × min(A制度建设, B1官僚治理)] = {values.get('AB计分块')} 分。"
            )
        if "B2折算" in method:
            method["B2折算"]["reader_how"] = f"45 / 80 × B2反馈与约束指数 = {values.get('B2折算')} 分。"
        if "治理手段" in method:
            method["治理手段"]["reader_how"] = (
                f"AB计分块 {values.get('AB计分块')} + B2折算 {values.get('B2折算')} = {values.get('治理手段')} 分。"
            )
        details["method"] = [method[item["label"]] for item in details["method"]]

    finance_keys = {"C1民生": "C1", "C2经济财政": "C2", "C3社会安全": "C3", "C4恢复与成本": "C4"}
    finance = {item["label"]: item for item in details.get("finance", [])}
    for label, key in finance_keys.items():
        if label not in finance:
            continue
        item = finance[label]
        record = sources[key][sid]
        if key == "C4" and item.get("note"):
            from emperor_v4.evaluation.civilian_harm import formal_net_line
            how = formal_net_line(record)
        else:
            how = f"正式状态判断与损失修正按本轴合同换算为 {item.get('value')} 分。"
        finance[label] = _attach_second_item_c_public_reader(
            item, axis=key, record=record, how=how
        )
    if "治理结果" in finance:
        values = {label: item.get("value") for label, item in finance.items()}
        finance["治理结果"] = _attach_reader(
            finance["治理结果"], kind="calculation",
            how=(
                f"C1民生 {values.get('C1民生')} + C2经济财政 {values.get('C2经济财政')} + "
                f"C3社会安全 {values.get('C3社会安全')} + C4恢复与成本 {values.get('C4恢复与成本')} "
                f"= {values.get('治理结果')} 分。"
            ),
        )
    if finance:
        details["finance"] = [finance[item["label"]] for item in details["finance"]]

    handoff = {item["label"]: item for item in details.get("handoff", [])}
    for label, key in (("D1继任行政连续性", "D1"), ("D3政权交接稳定", "D3")):
        if label in handoff:
            item = handoff[label]
            record = sources[key][sid]
            handoff[label] = _attach_d1_d3_public_reader(
                item, record=record, axis=key,
                how=f"公开档位为 {handoff_public_grade(item.get('value'))}档；该档位参与政权交接得分计算，本项不会重复单独加分。",
                source_refs=(sources[f"{key}_path"],),
            )
    if handoff:
        values = {label: item.get("value") for label, item in handoff.items()}
        for label in ("低侧封顶", "交接得分", "第二项合计"):
            if label in handoff:
                handoff[label] = _attach_reader(handoff[label], kind="calculation")
        if "低侧封顶" in handoff:
            handoff["低侧封顶"]["reader_how"] = (
                f"交接短板决定本项最高可得 {values.get('低侧封顶')} 分；这是上限，不是额外得分。"
            )
        if "交接得分" in handoff:
            handoff["交接得分"]["reader_how"] = (
                f"行政连续性 {handoff_public_grade(values.get('D1继任行政连续性'))}档，"
                f"交接稳定 {handoff_public_grade(values.get('D3政权交接稳定'))}档；"
                f"两项按 E=0、D=1、C=2、B=3、A=4、S=5 换算后合计并乘2，"
                f"同时受交接短板上限 {values.get('低侧封顶')} 分约束，最终为 {values.get('交接得分')} 分。"
            )
        if "第二项合计" in handoff:
            method_score = next((x.get("value") for x in details.get("method", []) if x.get("label") == "治理手段"), None)
            result_score = next((x.get("value") for x in details.get("finance", []) if x.get("label") == "治理结果"), None)
            handoff["第二项合计"]["reader_how"] = (
                f"治理手段 {method_score} + 治理结果 {result_score} + 交接得分 {values.get('交接得分')} "
                f"= {values.get('第二项合计')} 分。"
            )
        details["handoff"] = [handoff[item["label"]] for item in details["handoff"]]

    credit = sources["credit"][tid]
    from emperor_v4.evaluation.third_fourth_item_public import ab_public_record
    ab = ab_public_record(sources["AB"][tid], credit)
    strategic = {item["label"]: item for item in details.get("strategic", [])}
    from emperor_v4.evaluation.third_item_a_public import display_reading as display_a_reading

    for key in ("A1", "A2"):
        if key in strategic:
            strategic[key] = _attach_formal_public_reader(
                strategic[key], record=credit, axis=key,
                how=f"起点、终点和本人责任共同换算为 {strategic[key].get('value')} 分。",
            )
            reading = deepcopy(credit['axes'][key]['public_reading'])
            strategic[key]['reader_public_a'] = display_a_reading(reading, battle_routes=sources.get('public_battle_routes'))
            strategic[key]['reader_how'] = reading['calculation']
            strategic[key]['reader_source_refs'] = [ref['path'] for ref in reading['sources']]
    from emperor_v4.evaluation.third_item_b_sources import display_reading
    for key in ("B1", "B2", "B4"):
        if key in strategic:
            rate = credit["B80_adjudication"][f"adjudicated_{key}_rate"]
            strategic[key] = _attach_formal_public_reader(
                strategic[key], record=ab, axis=key,
                how=f"当前结果先得到 {strategic[key].get('value')}% 的得分率，合成时采用 {rate:g}%。",
            )
            reading = ab['axes'][key]['public_reading']
            if reading['raw_rate'] != strategic[key]['value'] or reading['adopted_rate'] != strategic[key]['applied_value']:
                raise ValueError(f'{tid} {key}原始率或实际采用率与正式来源不一致')
            strategic[key]['reader_public_b'] = display_reading(reading, battle_routes=sources.get('public_battle_routes'))
            strategic[key]['reader_how'] = reading['calculation'] + '\n\n' + reading['combination']
            strategic[key]['reader_source_refs'] = list(dict.fromkeys(ref['path'] for ref in reading['sources']))
    for label in ("A120", "B80"):
        if label in strategic:
            strategic[label] = _attach_reader(strategic[label], kind="calculation")
            strategic[label]["public_component_label"] = {
                "A120": "战略安全成果合计",
                "B80": "控制成果合成",
            }[label]
    if "A120" in strategic:
        strategic["A120"]["reader_how"] = (
            f"两项战略安全状态结果 {strategic.get('A1', {}).get('value')} + {strategic.get('A2', {}).get('value')} = "
            f"{strategic['A120'].get('value')} 分。"
        )
    if "B80" in strategic:
        strategic['B80']['reader_how'] = ab['axes']['B1']['public_reading']['combination']
    if strategic:
        details["strategic"] = [strategic[item["label"]] for item in details["strategic"]]

    c_record = sources["C"][tid]
    from emperor_v4.evaluation.third_item_c_public import reading_projection as c_reading_projection
    from emperor_v4.evaluation.third_fourth_item_public import c_public_record, d_public_record, fourth_public_record
    c_reading = c_reading_projection(c_record, context=sources['C_review_context'])
    c_record = c_public_record(c_record, reading=c_reading)
    third = sources["third"][tid]
    military = {item["label"]: item for item in details.get("military", [])}
    specific_reason_keys = {
        "C1联合主评": ("joint_assessment",),
    }
    for label, keys in specific_reason_keys.items():
        if label in military:
            axis = label[:2]
            military[label] = _attach_formal_public_reader(
                military[label], record=c_record, axis=axis,
                how="以实战兑现为主评，保障、组织与恢复事实共同决定整体档位。",
            )
            if axis == 'C1':
                military[label]['reader_public_third_c'] = c_reading
                military[label]['public_component_label'] = '军事体系表现'
            else:
                military[label]['reader_kind'] = 'support'
    if "C50" in military:
        military["C50"] = _attach_formal_public_reader(
            military["C50"], record=c_record,
            how=c_reading['calculation']['grade_path'] + ' ' + c_reading['calculation']['formula'],
        )
        military["C50"]["reader_kind"] = "calculation"
    if "普通成本扣分" in military:
        from emperor_v4.evaluation.third_item_d_settlement import reading_sources

        cost_profile = third.get("global_cost_credit_profile", {})
        military["普通成本扣分"] = _attach_formal_public_reader(
            military["普通成本扣分"], record=cost_profile,
            how=f"普通军事代价按固定换算表折算为扣 {military['普通成本扣分'].get('value')} 分。",
        )
        d_sources = reading_sources(sources.get('THIRD_D', {}).get(tid, {}))
        if d_sources:
            military["普通成本扣分"]["reader_military_sources"] = d_sources
    if "ML扣分" in military:
        ml_record = sources["ML"].get(person["ruler_id"]) or third.get("public_military_net_loss", {})
        military["ML扣分"] = _attach_formal_public_reader(
            military["ML扣分"], record=ml_record,
            how=f"重大军事净毁损按固定换算表折算为扣 {military['ML扣分'].get('value')} 分。",
            source_refs=(sources["ML_path"],),
        )
    for label in ("实际扣分", "第三项合计"):
        if label in military:
            military[label] = _attach_reader(military[label], kind="calculation")
            military[label]["public_component_label"] = {
                "实际扣分": "实际军事代价",
                "第三项合计": "军事与边疆总分",
            }[label]
    if "实际扣分" in military:
        military["实际扣分"]["reader_how"] = (
            f"普通军事代价扣减 {military.get('普通成本扣分', {}).get('value')} 与重大军事净毁损扣减 "
            f"{military.get('ML扣分', {}).get('value')} 取较高值 = {military['实际扣分'].get('value')} 分。"
        )
    if "第三项合计" in military:
        d_record = sources.get('THIRD_D', {}).get(tid, {})
        if d_record:
            d_record = d_public_record(d_record)
        chains = d_record.get('external_strategic_chains', []) + d_record.get('strategic_internal_chains', [])
        military["第三项合计"]["reader_security_basis"] = "\n".join(
            [d_record.get('public_adjudication_summary', '')] +
            [str(chain.get(key) or '') for chain in chains
             for key in ('chain_name', 'final_control_result', 'headline')]
        ).strip()
        a120 = strategic.get("A120", {}).get("value")
        b80 = strategic.get("B80", {}).get("value")
        c50 = military.get("C50", {}).get("value")
        debit = military.get("实际扣分", {}).get("value")
        military["第三项合计"]["reader_how"] = (
            f"战略安全成果 {a120} + 控制成果合成 {b80} + 军事体系结果 {c50} − 实际军事代价 {debit} "
            f"= {military['第三项合计'].get('value')} 分。"
        )
    if military:
        details["military"] = [military[item["label"]] for item in details["military"]]

    fourth = fourth_public_record(sources["fourth"][fid])
    fourth_axes = {axis["axis"]: axis for axis in fourth.get("axis_results", [])}
    civilization = {item["label"]: item for item in details.get("civilization", [])}
    label_to_axis = {"A国家共同体": "A", "B教育与人才": "B", "C文化知识": "C"}
    civ_names = {"A": "国家共同体与社会整合", "B": "教育可及与人才流动", "C": "知识生产与文化生态"}
    for label, key in label_to_axis.items():
        if label not in civilization:
            continue
        item = civilization[label]
        axis = fourth_axes.get(key, {})
        civilization[label] = _attach_formal_public_reader(
            item, record=fourth, axis=key,
            how=f"按正式方向、影响幅度和本级位置换算为 {item.get('value')} 分调整。",
        )
        if key == 'A':
            from emperor_v4.evaluation.fourth_item_a_public import axis_reading
            reading = axis_reading(fourth, axis, sources['fourth_packages'])
            civilization[label]['reader_public_fourth_a'] = reading
            civilization[label]['reader_how'] = reading['calculation']
        if key == 'B':
            from emperor_v4.evaluation.fourth_item_b_public import axis_reading
            reading = axis_reading(fourth, axis, sources['fourth_packages'])
            civilization[label]['reader_public_fourth_b'] = reading
            civilization[label]['reader_how'] = reading['calculation']
        if key == 'C':
            from emperor_v4.evaluation.fourth_item_c_public import axis_reading
            reading = axis_reading(fourth, axis, sources['fourth_packages'])
            civilization[label]['reader_public_fourth_c'] = reading
            civilization[label]['reader_c_collection_id'] = fourth['ruler_id']
            civilization[label]['reader_how'] = reading['calculation']
    if "第四项调整" in civilization:
        values = [civilization[label].get("value") for label in label_to_axis if label in civilization]
        civilization["第四项调整"] = _attach_reader(
            civilization["第四项调整"], kind="calculation",
            how=f"国家共同体、教育与人才、知识与文化生态三轴调整相加：{' + '.join(str(v) for v in values)} = {civilization['第四项调整'].get('value')} 分。",
        )
        civilization["第四项调整"]["public_component_label"] = "第四项文明与国家整合调整"
        civilization["第四项调整"]["reader_signed_balance"] = {
            "positive_gross": fourth["positive_gross"],
            "negative_gross": fourth["negative_gross"],
            "result_count": sum(len(axis["results"]) for axis in fourth["axis_results"]),
        }
    if civilization:
        details["civilization"] = [civilization[item["label"]] for item in details["civilization"]]

    return details


def detail_ref(ruler_id):
    """Use stable ruler ids as deterministic static shard names."""
    if not ruler_id or any(x in ruler_id for x in ("/", "\\")) or ruler_id in {".", ".."}:
        raise ValueError(f"Unsafe ruler_id for reader detail shard: {ruler_id!r}")
    return f"data/people/{ruler_id}.json"


def axis_summary(axis):
    """Keep only fields needed by overview grade rendering before detail fetch."""
    summary = pick(axis, [
        "axis_grade", "position", "output_mode", "applicability_status",
        "adjudication_state", "display_point_only", "assessment_basis",
        "score_status", "formal_status",
    ])
    if axis.get('evidence_floor_review'):
        summary['evidence_floor_review'] = True
    return summary


def public_power_window(value):
    return period_label(value)


def public_governance_context(context):
    if not isinstance(context, dict):
        return context
    result = deepcopy(context)
    raw = result.get("actual_power_window")
    shown = public_power_window(raw)
    if raw is not None:
        result["actual_power_window"] = shown
    basis = result.get("basis")
    if isinstance(basis, str) and raw is not None and shown != str(raw):
        result["basis"] = basis.replace(str(raw), shown)
    return result


def governance_display(component_details):
    """Copy current formal display values; do not infer grades or rescore."""
    groups = {key: {item['label']: item for item in items}
              for key, items in component_details.items()}
    finance = groups.get('finance', {})
    return {
        'states': [pick(finance[label], ['label', 'grade', 'value'])
                   for label in ('C1民生', 'C2经济财政', 'C3社会安全') if label in finance],
        'recovery': finance.get('C4恢复与成本', {}).get('value'),
        'method': groups.get('method', {}).get('治理手段', {}).get('value'),
        'handoff': groups.get('handoff', {}).get('交接得分', {}).get('value'),
    }


def record_summary(record):
    """Project a small, self-sufficient overview row without evidence prose."""
    net = record.get("net")
    impact = record["impact"]
    summary_impact = pick(impact, [
        "identity_label", "public_grade", "impact_nature", "confidence", "reading_start_year",
    ])
    summary_impact["dimensions"] = {
        key: pick(value, ["grade"])
        for key, value in impact.get("dimensions", {}).items()
        if isinstance(value, dict)
    }
    summary = pick(record, [
        "ruler_id", "ruler_name", "polity", "actual_power_window",
        "settlement_readiness", "supplementary", "fourth_c_collection_ref", "reading_entries", "partial_military", "partial_governance_summary",
        "reader_home_intro", "partial_founder",
    ])
    summary["net"] = pick(net, [
        "rank", "total_score", "first_item_status", "first_item_raw_score", "first_item_add_on",
        "second_item_score", "third_item_score", "fourth_item_adjustment", "public_scores", "component_positions",
        "evidence_assessment", "prudent_score_interval", "prudent_rank_projection", "governance_context", "governance_display",
    ]) if net else None
    if summary["net"] and net.get('evidence_assessment'):
        summary["net"]['evidence_assessment'] = pick(net['evidence_assessment'],
            ['score_status','score_label','rank_status','rank_label'])
    summary["impact"] = summary_impact
    summary["axes"] = {code: axis_summary(axis) for code, axis in record.get("axes", {}).items()}
    summary["detail_ref"] = detail_ref(record["ruler_id"])
    summary["detail_loaded"] = False
    return summary


def source_availability(value):
    return {
        ref: (ROOT / source_file(ref)).exists()
        for ref in sorted({part for group in local_sources(value) for part in split_source_refs(group)
                           if part.startswith(("docs/", "config/", "archive/"))})
    }


def detail_payload(record):
    """Full per-person data fetched only when a person or comparison is opened."""
    impact = record.get("impact")
    if impact:
        display_sources = {key: [impact_reading_source(source) for source in impact.get(key, [])]
                           for key in ("source_refs", "related_fact_entries")}
        story_sources = reading_story_sources(impact)
        if story_sources:
            display_sources["reading_story_sources"] = story_sources
        record = {**record, "impact": {**impact, **display_sources, "reading_causality": reading_causality(impact)}}
    return {
        "record": record,
        "source_availability": source_availability(record),
    }


def serialized_json(value, *, html_safe=False):
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if html_safe:
        text = text.replace("<", "\\u003c")
    return text


def collection_source_link(ref, label):
    from emperor_v4.evaluation.second_item_c_source_display import _external_source, project_source_title

    if _external_source(ref):
        return f"<a href='{escape(ref)}' target='_blank' rel='noopener'>{escape(label)}</a>"
    title = label.rstrip(' ↗→') if label.startswith('《') else project_source_title(ref)
    return escape(title) if title.startswith('《') else ''


def first_collection_shared_rules(records, *fields):
    """Show a rule once when the current collection shares its exact wording."""
    shared = {}
    for field in fields:
        values = {record[field] for record in records.values()}
        if len(values) == 1 and (value := next(iter(values))):
            shared[field] = value
    paragraphs = ''.join(f"<p class='prose'>{escape(text)}</p>" for text in shared.values())
    html = f"<details class='first-common-rules'><summary>这个分怎么算？</summary>{paragraphs}</details>" if shared else ''
    return shared, html


def render_first_a_collection(outcomes):
    """Publish every formal A reading entry, including people without a total score."""
    sections = parse_first_a_source(ROOT / FIRST_A_SOURCE)
    cards = []
    rule_fields = ('public_scale_basis', 'public_calculation_basis')
    shared, rules = first_collection_shared_rules(outcomes, *rule_fields)
    for name, outcome in outcomes.items():
        result = sections[name].get("结算结果", "")
        match = re.search(r"A为\s*([\d.]+)/120", result)
        if not match:
            raise ValueError(f"第一项A缺少可展示的正式分值：{name}")
        fields = (("起点", "public_outcome_basis"), ("成果范围", "public_scope"), ("具体范围说明", "public_boundary"))
        facts = "".join(f"<dt>{label}</dt><dd><p class='prose'>{escape(outcome[key])}</p></dd>" for label, key in fields if outcome[key])
        project = f"<p class='first-a-project'>共同项目：{escape(outcome['public_project'])}</p>" if outcome["public_project"] else ""
        method = "".join(f"<p class='prose'>{escape(text)}</p>" for text in (
            f"本人成果规模：约{outcome['public_share_percent']:g}%全国核心统一尺度。",
            *(outcome[field] for field in rule_fields if field not in shared),
            outcome["public_calculation"],
        ))
        sources = first_organization_sources({
            'reading_sources': outcome['reading_sources'],
            'public_sources': [FIRST_A_SOURCE.as_posix()],
        })
        cards.append(
            f"<article id='{escape(name)}' class='first-a-reading'>"
            f"<div class='first-a-eyebrow'><a href='#{escape(name)}'>{escape(name)}</a> · 奠基与统一成果</div>"
            f"<div class='first-a-heading'><h3>{escape(outcome['public_question'])}</h3><span class='first-a-score'>{escape(match[1])}<small> / 120</small></span></div>"
            f"<div class='first-a-story'><p class='prose'>{escape(outcome['public_story'])}</p></div>"
            f"<details class='first-a-attribution'><summary>展开成果与归属</summary>{project}<dl>{facts}</dl>"
            f"<details class='first-a-method'><summary>查看尺度、计算与史料</summary>{method}"
            f"{sources}</details></details></article>"
        )
    template = (ROOT / "reader/first-item-a.template.html").read_text(encoding="utf-8")
    return template.replace("__A_COUNT__", str(len(cards))).replace("__A_ENTRIES__", "\n".join(cards)).replace("__SHARED_RULES__", rules)


def first_organization_sources(record):
    cards = []
    for source in record['reading_sources']:
        title = collection_source_link(source['url'], source['title'] + ' ↗') if source.get('url') else escape(source['title'])
        context = f"<p class='prose'>{escape(source['context'])}</p>" if source.get('context') else ''
        excerpt = f"<blockquote>{escape(source['quote'])}</blockquote>" if source.get('quote') else ''
        cards.append(f'<section><p>{title}</p>{context}{excerpt}</section>')
    return ''.join(cards)


def render_first_b1_collection(records):
    """Display every declared B1 reading entry; no judgment is made here."""
    cards = []
    shared, rules = first_collection_shared_rules(records, 'public_method')
    for name, record in records.items():
        facts = ''.join(f"<dt>{label}</dt><dd><p class='prose'>{escape(record[key])}</p></dd>" for label, key in (
            ('当时的家底', 'public_start_basis'), ('实际对手', 'public_opponent_basis'), ('计时范围', 'public_efficiency_basis')))
        components = ''.join(f"<span>{label} <b>{record[key]:g}</b><small> / {cap}</small></span>" for label, key, cap in (
            ('起点难度', 'start_points', 15), ('对手压力', 'opponent_points', 15), ('成果效率', 'efficiency_points', 20)))
        sources = first_organization_sources(record)
        method = '' if 'public_method' in shared else f"<p class='prose'>{escape(record['public_method'])}</p>"
        cards.append(
            f"<article id='{escape(name)}' class='first-a-reading first-b1-reading'>"
            f"<div class='first-a-eyebrow'><a href='#{escape(name)}'>{escape(name)}</a> · 条件与效率</div>"
            f"<div class='first-a-heading'><h3>{escape(record['public_question'])}</h3><span class='first-a-score'>{record['total_points']:g}<small> / 50</small></span></div>"
            f"<div class='first-a-story'><p class='prose'>{escape(record['public_story'])}</p></div><div class='first-b1-components'>{components}</div>"
            f"<details class='first-b1-facts'><summary>展开家底、实际对手与计时</summary><dl>{facts}</dl>"
            f"<details class='first-b1-method'><summary>查看分数计算与史料</summary>{method}"
            f"<p class='prose'>{escape(record['public_calculation'])}</p>{sources}</details></details></article>"
        )
    template = (ROOT / 'reader/first-item-b1.template.html').read_text(encoding='utf-8')
    return template.replace('__B1_COUNT__', str(len(cards))).replace('__B1_ENTRIES__', '\n'.join(cards)).replace('__SHARED_RULES__', rules)


def render_first_b2_collection(records):
    """Display the complete upstream B2 pool, including people without a total."""
    cards = []
    shared, rules = first_collection_shared_rules(records, 'public_method')
    for name, record in records.items():
        components = ''.join(f"<span>{escape(d['label'])} <b>{d['points']}</b><small> / 10</small></span>" for d in record['dimensions'])
        reasons = ''.join(f"<dt>{escape(d['label'])} · {d['points']}/10</dt><dd><p class='prose'>{escape(d['basis'])}</p></dd>" for d in record['dimensions'])
        sources = first_organization_sources(record)
        method = '' if 'public_method' in shared else f"<p class='prose'>{escape(record['public_method'])}</p>"
        cards.append(
            f"<article id='{escape(name)}' class='first-a-reading first-b2-reading'>"
            f"<div class='first-a-eyebrow'><a href='#{escape(name)}'>{escape(name)}</a> · 组织与协作</div>"
            f"<div class='first-a-heading'><h3>{escape(record['public_question'])}</h3><span class='first-a-score'>{record['total_points']}<small> / 30</small></span></div>"
            f"<div class='first-a-story'><p class='prose'>{escape(record['public_story'])}</p></div><div class='first-b1-components'>{components}</div>"
            f"<details class='first-b2-facts'><summary>展开当时的职责与本人作用</summary><dl><dt>评价时期</dt><dd><p class='prose'>{escape(record['public_window'])}</p></dd>"
            f"<dt>本人实际授权与调度</dt><dd><p class='prose'>{escape(record['public_control'])}</p></dd></dl>"
            f"<details class='first-b2-method'><summary>查看三项裁决、限制与史料</summary>{method}"
            f"<dl>{reasons}</dl>{sources}</details></details></article>"
        )
    template = (ROOT / 'reader/first-item-b2.template.html').read_text(encoding='utf-8')
    return template.replace('__B2_COUNT__', str(len(cards))).replace('__B2_ENTRIES__', '\n'.join(cards)).replace('__SHARED_RULES__', rules)


def render_first_c_collection(records):
    """Render every declared C story and its evidence without inventing prose."""
    cards = []
    shared, rules = first_collection_shared_rules(records, 'public_method')
    for name, record in records.items():
        evidence_sources = {row['public_source'] for row in record['public_evidence']}
        sources = ' '.join(collection_source_link(ref, '查看规则与补充依据 ↗')
                           for ref in record['public_sources'] if ref not in evidence_sources)
        covered = {sentence.strip() for key in ('public_cases', 'public_boundary')
                   for sentence in re.split(r'(?<=[。！？])', record[key])}
        basis = ''.join(sentence for sentence in re.split(r'(?<=[。！？])', record['public_basis'])
                        if sentence.strip() not in covered).strip()
        judgment = f"<h4>当前评价</h4><p class='prose'>{escape(basis)}</p>" if basis else ''
        battle_labels = {entry['archive_url']: entry['label'] for entry in record['public_evidence']
                         if entry['archive_url']}
        battles = ''.join(
            f"<li><strong>{escape(battle_labels.get(row.get('archive_url'), '所引战役') if row['name'].startswith('WAR-') else row['name'])}</strong> · "
            f"{escape(row['role'])} · 战役成果：{escape(row['result'])} · "
            f"{escape('任务难度：' + row['difficulty'] if row['difficulty'] else '任务难度：未单列')} "
            + (f"<a href='{escape(row['archive_url'])}'>查看战役档案 ↗</a></li>" if row.get('archive_url')
             else '</li>')
            for row in record['public_battles']
        )
        positive = f"<div class='first-c-positive'><h4>主要战果</h4><ul>{battles}</ul></div>" if battles else ''
        setbacks = ''.join(f"<div class='first-c-setback'><strong>{escape(row['name'])}</strong><span class='first-c-direction'>{escape(row['direction'])}</span><p class='prose'>{escape(row['process'])}</p>" + ' '.join(f"<a href='{escape(url)}'>查看战役档案 ↗</a>" for url in row['archive_urls']) + '</div>' for row in record['public_setbacks'])
        negative = f"<div class='first-c-setbacks'><h4>同时保留的受挫与损失</h4>{setbacks}</div>" if setbacks else ''
        evidence_rows = []
        for row in record['public_evidence']:
            facts = ''.join(f"<dt>{escape(label)}</dt><dd><p class='prose'>{escape(value)}</p></dd>" for label, value in row['public_facts'])
            citations = []
            for source in row['reading_citations']:
                body = ''
                if source.get('context'):
                    body += f"<p class='prose'>{escape(source['context'])}</p>"
                if source.get('quote'):
                    body += f"<blockquote>{escape(source['quote'])}</blockquote>"
                if source.get('locator_excerpt'):
                    body += f"<p class='meta'>定位摘句：{escape(source['locator_excerpt'])}</p>"
                citations.append(f"<section><p>{collection_source_link(source['url'], source['title'] + ' ↗')}</p>{body}</section>")
            archive = f"<p><a href='{escape(row['archive_url'])}'>查看战役档案 ↗</a></p>" if row['archive_url'] else ''
            materials = ''.join(citations) or '<p class="meta">此条尚未单列可直接打开的原典卷篇。</p>'
            evidence_rows.append(f"<article class='first-c-evidence-entry'><h4>{escape(row['label'])}</h4><span class='first-c-direction'>{escape(row['disposition'])}</span><p class='prose'>{escape(row['window_basis'])}</p><p class='prose'>{escape(row['reason'])}</p><dl>{facts}</dl>{materials}{archive}</article>")
        evidence = "<details class='first-c-registry'><summary>逐条事实、采用范围与史源</summary>" + ''.join(evidence_rows) + '</details>'
        method = '' if 'public_method' in shared else f"<p class='prose'>{escape(record['public_method'])}</p>"
        cards.append(
            f"<article id='{escape(name)}' class='first-a-reading first-c-reading'>"
            f"<div class='first-a-eyebrow'><a href='#{escape(name)}'>{escape(name)}</a> · 本人统帅</div>"
            f"<div class='first-a-heading'><h3>{escape(record['public_question'])}</h3><span class='first-a-score'>{record['total_points']:g}<small> / 40</small></span></div>"
            f"<div class='first-a-story'><p class='prose'>{escape(record['public_story'])}</p></div>"
            f"<details class='first-c-facts'><summary>展开战争范围与本人指挥</summary><dl><dt>评价时期</dt><dd><p class='prose'>{escape(record['public_window'])}</p></dd>"
            f"<dt>本人责任与独立任务</dt><dd><p class='prose'>{escape(record['public_cases'])}</p></dd></dl>"
            f"<details class='first-c-method'><summary>查看评价、胜败依据、规则与史料</summary>{judgment}"
            f"<h4>具体范围与责任边界</h4><p class='prose'>{escape(record['public_boundary'])}</p>{positive}{negative}{evidence}"
            f"{method}<p class='sources'>{sources}</p></details></details></article>"
        )
    template = (ROOT / 'reader/first-item-c.template.html').read_text(encoding='utf-8')
    return template.replace('__C_COUNT__', str(len(cards))).replace('__C_ENTRIES__', '\n'.join(cards)).replace('__SHARED_RULES__', rules)


def render_second_b2_collection(root, main, method):
    from emperor_v4.evaluation.second_item_b2_public import B2_PATH, SCOPE_GUIDE, display_boundary, display_sources, verify_public_projection
    payload = load_json(root / B2_PATH)
    verify_public_projection(root, payload)
    people = {}
    for person in main:
        sid = person['source_item_ids']['second_item']
        if sid is None:
            continue
        if sid in people:
            raise ValueError(f'Second-item B2 reader mapping is not unique: {sid}')
        people[sid] = person
    cards = []
    for row in payload['records']:
        rid = row['ruler_id']
        grade, position = _b2_reader_rating(row)
        quality = {}
        _attach_quality_status(quality, row)
        calculation = method[rid]
        if calculation['B2_direction_index'] != row['direction_index']:
            raise ValueError(f'Second-item B2 reader index disagrees with formal method settlement: {rid}')
        person = people.get(rid)
        if person:
            person_id = quote(person['ruler_id'], safe='')
            if person['settlement_readiness'] == 'COMPOSITE_READY':
                destination = f"<p><a href='index.html#net/{person_id}/second/feedback'>查看此人的治国成效 · 反馈与约束 →</a></p>"
            else:
                destination = f"<p class='meta'>尚未进入综合榜。<a href='index.html#person/{person_id}'>查看人物页 →</a></p>"
        else:
            destination = "<p class='meta'>保留的池外单项记录。</p>"
        window = period_label(row['reign_range'])
        items = []
        for item in row['public_evidence_items']:
            boundary = display_boundary(item['public_boundary'])
            boundary_html = f'<details><summary>范围与边界</summary><p>{escape(boundary)}</p></details>' if boundary else ''
            sources = []
            for ref in display_sources(item['source_refs']):
                source_links = ' '.join(collection_source_link(url, '查看所引史源 ↗') for url in ref['source_urls'])
                citation = ' · '.join(ref[k] for k in ('source_kind', 'source_title', 'source_locator') if ref[k]) or '所引材料'
                sources.append(f"<p>{escape(citation)} {source_links}</p>" +
                               (f"<p>{escape(ref['source_context'])}</p>" if ref['source_context'] else '') +
                               (f"<blockquote>{escape(ref['exact_quote'])}</blockquote>" if ref['exact_quote'] else ''))
            items.append(f"<li data-public-evidence-id='{escape(item['id'])}'><strong>{escape(item['public_label'])}</strong>"
                         f"<p class='meta'>{escape(item['public_direction'])} · {escape('、'.join(item['public_tags']))}</p>"
                         f"<p>{escape(item['public_basis'])}</p>{boundary_html}"
                         f"<details><summary>本条史料与归责依据</summary>{''.join(sources)}</details></li>")
        cards.append(f"<article id='{escape(row['ruler_id'])}'><h2>{escape(row['ruler_name'])}</h2>"
                     f"<p class='meta'>{escape(row['polity'])} · {escape(str(window))}</p>"
                     f"<p class='b2-rating'><strong>正式档位 <span class='b2-grade'>{escape(grade)}</span></strong>"
                     f" · 档内位置：<span class='b2-position'>{escape(position)}</span></p>"
                     f"<p class='quality-status'>{escape(quality['reader_quality_status'])}</p>"
                     f"<h3>为什么是这个等级</h3><p class='b2-adjudication-summary'>{escape(row['public_adjudication_summary'])}</p>"
                     f"<details><summary>逐条事实、方向、边界与史料</summary><ul>{''.join(items)}</ul></details>"
                     f"<details class='b2-calculation'><summary>查看表现指数与折算</summary>"
                     f"<p>原始表现指数 <span class='b2-index'>{row['direction_index']:.1f}</span> / 80。"
                     f"按 45 / 80 × 原始表现指数，四舍五入到一位小数，"
                     f"计入治理手段 <span class='b2-converted'>{calculation['B2_45']:.1f}</span> / 45 分。</p></details>"
                     f"{destination}</article>")
    template = (root / 'reader/second-item-b2.template.html').read_text(encoding='utf-8')
    return template.replace('__COUNT__', str(len(cards))).replace('__SCOPE__', escape(SCOPE_GUIDE)).replace('__ENTRIES__', '\n'.join(cards))


def render_second_c_collection(root):
    from emperor_v4.evaluation.second_item_c_materials import material_groups
    from emperor_v4.evaluation.second_item_c_source_display import material_excerpts, reading_source
    from emperor_v4.evaluation.second_item_c_public import FORMAL_PATHS, verify_public_projection
    verify_public_projection(root)
    payloads = {axis: load_json(root / path) for axis, path in FORMAL_PATHS.items()}
    from emperor_v4.evaluation.reading_layout import evidence_repeated_in_story
    from emperor_v4.evaluation.second_item_c_reading import (
        axis_scope_guide, calculation_record, display_calculation, display_evidence_basis, display_state_finding, specific_public_boundary,
    )
    from emperor_v4.evaluation.second_item_c_source_notes import (
        SOURCE_GUIDE, source_note_records, specific_source_note, uses_shared_collection_scope,
    )
    indexed = {axis: {row['ruler_id']: calculation_record(axis, row) for row in source_note_records(payload)} for axis, payload in payloads.items()}
    cards = []
    names = {'C1': '民生', 'C2': '经济财政', 'C3': '社会安全', 'C4': '恢复与额外代价'}
    def paragraphs(value):
        return ''.join(f"<p class='prose'>{escape(text)}</p>" for text in value.split('\n\n'))
    def render_excerpts(passages):
        sections = []
        for p in passages:
            title = collection_source_link(p['url'], p['title']) if p['url'] else escape(p['title'])
            heading = f'<p>{title}</p>' if title else ''
            context = paragraphs(p['context']) if p.get('context') else ''
            sections.append(f"<section>{heading}{context}<blockquote>{escape(p['text'])}</blockquote></section>")
        return ''.join(sections)

    def render_sources(refs, *, show_quotes=True):
        sections = []
        for raw in refs:
            ref = reading_source(raw)
            urls = ref['source_urls']
            original = ' '.join(collection_source_link(url, f'查看史源 {i} ↗' if len(urls) > 1 else '查看所引史源 ↗')
                                for i, url in enumerate(urls, 1))
            quote = render_excerpts(material_excerpts([raw])) if show_quotes else ''
            citation = ' · '.join(ref[key] for key in ('source_kind', 'source_title', 'source_locator') if ref[key])
            context = paragraphs(ref['source_context']) if ref['source_context'] else ''
            sections.append(f"<section><p>{escape(citation)}</p>{context}{quote}{original}</section>")
        return ''.join(sections)
    for person in payloads['C1']['scores']:
        sections = []
        for axis in FORMAL_PATHS:
            row = indexed[axis][person['ruler_id']]
            facts = []
            repeated = set(evidence_repeated_in_story(row))
            for item in row['public_evidence_items']:
                sources = render_sources(item['source_refs'])
                mode = {'DIRECT':'史料直接记载', 'INFERRED':'受约束推断', 'ASSESSMENT':'正式评价判断', 'BACKGROUND':'背景互证', 'EXCLUDED':'不采用的范围核对'}[item['evidence_mode']]
                basis = display_evidence_basis(axis, row, item)
                basis = paragraphs(basis) if basis and item['id'] not in repeated else ''
                direct = item['source_binding_kind'] == 'CLAIM_SUPPORT'
                relation = '逐条史源' if direct else '材料汇集'
                scope = '' if uses_shared_collection_scope(item) else paragraphs('采用范围：' + item['public_scope'])
                source_list = f"<details><summary>本条史料与评价依据</summary>{sources}</details>" if direct else ''
                facts.append(f"<li data-public-evidence-id='{escape(item['id'])}'><h4>{escape(item['public_label'])}</h4>"
                             f"<p class='meta'>{mode} · {relation}</p>{basis}{scope}"
                             f"{paragraphs(item['public_boundary']) if item['public_boundary'] else ''}"
                             f"{source_list}</li>")
            refs = row['public_related_source_refs']
            related = ''
            if refs:
                material_sections = []
                for label, groups in material_groups(refs).items():
                    entries = []
                    for group in groups:
                        quote = render_excerpts(material_excerpts([refs[index] for index in group]))
                        locations = render_sources([refs[index] for index in group], show_quotes=False)
                        entries.append(f'<section>{locations}{quote}</section>')
                    material_sections.append(f"<section><h4>{label}</h4>{''.join(entries)}</section>")
                related = f"<details><summary>相关材料汇集</summary>{''.join(material_sections)}</details>"
            story = (''.join(f"<section class='c-recovery-section' data-recovery-section='{escape(s['id'])}'>"
                             f"<h4>{escape(s['title'])}</h4>{paragraphs(s['body'])}</section>"
                             for s in row['public_reading_sections'])
                     if axis == 'C4' else paragraphs(row['public_story']))
            source_note = specific_source_note(row['public_source_note'])
            summary, loss_label = display_state_finding(axis, row)
            boundary = specific_public_boundary(axis, row['public_boundary'])
            limits = f"<details><summary>评价范围与限制</summary>{paragraphs(boundary)}</details>" if boundary else ''
            sections.append(
                f"<section class='c-axis' data-axis='{axis}'><h3>{names[axis]} · {row['score']:g}分</h3>"
                f"<div class='c-public-story'>{story}</div>"
                f"<details><summary>为什么这样评</summary>{paragraphs(summary)}{paragraphs(loss_label)}</details>"
                f"<details><summary>裁决叙述与来源</summary>{paragraphs(source_note) if source_note else ''}<ul>{''.join(facts)}</ul>{related}</details>"
                f"{limits}"
                f"<details><summary>这个分怎么算？</summary>{paragraphs(display_calculation(row['public_calculation']))}</details></section>"
            )
        cards.append(f"<article id='{escape(person['ruler_id'])}'><h2>{escape(person['ruler_name'])}</h2>"
                     f"<p class='meta'>{escape(person['polity'])}</p>{''.join(sections)}</article>")
    template = (root / 'reader/second-item-c.template.html').read_text(encoding='utf-8')
    axes = ''.join(f"<dt>{escape(item['label'])}</dt><dd>{escape(item['text'])}</dd>" for item in axis_scope_guide())
    return (template.replace('__COUNT__', str(len(cards))).replace('__SOURCE_GUIDE__', escape(SOURCE_GUIDE))
            .replace('__AXIS_GUIDE__', axes)
            .replace('__ENTRIES__', '\n'.join(cards)))


def _render_fourth_collection_page(root, axis_code, records):
    from emperor_v4.evaluation.fourth_item_results import AXIS_SCOPE, METHOD, SCALE, ZERO_SCOPE

    levels = ''.join(f'<li>{i}级 · {escape(text)}</li>' for i, text in enumerate(SCALE, 1))
    rules = (f'<details id="fourth-common-rules" class="fourth-common-rules"><summary>评价范围与计分规则</summary>'
             f'<p>{escape(AXIS_SCOPE[axis_code])}</p><p>{escape(METHOD)}</p><ul>{levels}</ul><p>{escape(ZERO_SCOPE)}</p></details>')
    template = (root / f'reader/fourth-item-{axis_code.lower()}.template.html').read_text(encoding='utf-8')
    return (template.replace('__COUNT__', str(len(records))).replace('__SHARED_RULES__', rules)
            .replace('__PAYLOAD__', serialized_json(records, html_safe=True)))


def _render_fourth_ab_collection(root, axis_code, axis_reading, verify_readings):
    from emperor_v4.evaluation.third_fourth_item_public import FOURTH_PATH

    payload = load_json(root / FOURTH_PATH)
    verify_readings(payload, root)
    packages = {p['package_code']: p for p in payload['accepted_packages']}
    pool = index(load_json(root / 'config/common/canonical-ruler-pool.json')['records'])
    records = []
    for row in sorted(payload['records'], key=lambda r: (r['ruler_name'], r['ruler_id'])):
        axis = next(a for a in row['axis_results'] if a['axis'] == axis_code)
        scope = pool[row['ruler_id']]
        note = ('已具综合结算' if scope['settlement_readiness'] == 'COMPOSITE_READY' else
                '保留的池外单项记录，不纳入综合评价池' if scope['pool_status'] == 'EXCLUDED' else '其他分项待补，暂不进入综合总榜')
        records.append(dict(ruler_id=row['ruler_id'], ruler_name=row['ruler_name'], polity=row['polity'], pool_note=note,
                            item={f'reader_public_fourth_{axis_code.lower()}': axis_reading(row, axis, packages)}))
    return _render_fourth_collection_page(root, axis_code, records)


def render_fourth_a_collection(root):
    from emperor_v4.evaluation.fourth_item_a_public import axis_reading, verify_readings

    return _render_fourth_ab_collection(root, 'A', axis_reading, verify_readings)


def render_fourth_b_collection(root):
    from emperor_v4.evaluation.fourth_item_b_public import axis_reading, verify_readings

    return _render_fourth_ab_collection(root, 'B', axis_reading, verify_readings)


def render_fourth_c_collection(root):
    from emperor_v4.evaluation.third_fourth_item_public import FOURTH_PATH
    from emperor_v4.evaluation.fourth_item_c_public import axis_reading, verify_readings
    payload = load_json(root / FOURTH_PATH)
    verify_readings(payload, root)
    packages = {p['package_code']: p for p in payload['accepted_packages']}
    pool = index(load_json(root / 'config/common/canonical-ruler-pool.json')['records'])
    included = {}
    for scope in pool.values():
        if scope['pool_status'] != 'INCLUDED':
            continue
        formal_id = scope.get('source_item_ids', {}).get('fourth_item', scope['ruler_id'])
        if formal_id in included:
            raise ValueError('Fourth-item C reader mapping is not unique')
        included[formal_id] = scope
    records = []
    for row in sorted(payload['records'], key=lambda r: (r['ruler_name'], r['ruler_id'])):
        axis = next(a for a in row['axis_results'] if a['axis'] == 'C')
        scope = included.get(row['ruler_id']) or pool[row['ruler_id']]
        available = row['ruler_id'] in included
        ready = available and scope['settlement_readiness'] == 'COMPOSITE_READY'
        person_id = quote(scope['ruler_id'], safe='')
        note = ('已具综合结算' if ready else '其他分项待补，暂不进入综合总榜' if available
                else '保留的池外单项记录，不纳入综合评价池')
        records.append(dict(ruler_id=row['ruler_id'], ruler_name=row['ruler_name'], polity=row['polity'], pool_note=note,
                            person_href=f'index.html#person/{person_id}' if available else '',
                            detail_href=f'index.html#net/{person_id}/fourth/c' if ready else '',
                            item=dict(reader_c_collection_id=row['ruler_id'], reader_public_fourth_c=axis_reading(row, axis, packages))))
    return _render_fourth_collection_page(root, 'C', records)


def collection_search_text(markup):
    """Index every displayed passage once without adding a second evidence copy to the page."""
    class Text(HTMLParser):
        def __init__(self):
            super().__init__()
            self.parts = []
        def handle_data(self, value):
            if value.strip():
                self.parts.append(value)
    parser = Text()
    parser.feed(markup)
    return '\n'.join(dict.fromkeys(parser.parts))


def third_c_grade_meaning(axis):
    """Read the existing axis scale; an unknown grade must never become grade zero."""
    return '证据不足，暂不定档' if axis['grade'] is None else axis['scale'][axis['grade']]


def render_third_c_grade_guide():
    from emperor_v4.evaluation.third_item_c_public import ASSESSMENT_SCOPE, SCALES, METHOD
    from emperor_v4.evaluation.third_item_c_joint import BANDS
    meanings=''.join('<li>'+escape(t)+'</li>' for t in SCALES[0])
    bands=''.join(f'<tr><th>{g}档</th><td>{lo}%—{hi}%</td></tr>' for g,(lo,hi) in enumerate(BANDS))
    return ('<section id="third-c-grade-guide" class="third-c-grade-guide"><h2>档位与分数怎么读</h2><p>'+escape(METHOD)+'</p>'
            '<p>'+escape(ASSESSMENT_SCOPE)+'</p><p>缺证时暂不计分。仅证实继承保有能力时，最高取三档。</p>'
            '<details><summary>0—5档含义</summary><ol start="0">'+meanings+'</ol></details>'
            '<details><summary>得分率区间</summary><table>'+bands+'</table></details></section>')


def build_third_c_collection(root):
    from emperor_v4.evaluation.third_item_c_commander_reading import commander_html
    from emperor_v4.evaluation.third_item_c_contract_reading import TASK_SCOPE_GUIDE, html_review, load_context
    from emperor_v4.evaluation.third_fourth_item_public import THIRD_C_PATH
    from emperor_v4.evaluation.third_item_c_public import reading_projection, verify_sources
    payload = load_json(root / THIRD_C_PATH)
    c_review_context = load_context(root)
    verify_sources(root, payload, context=c_review_context)
    def paragraphs(value):
        return ''.join(f"<p class='prose'>{escape(text)}</p>" for text in value.split('\n\n'))
    def c_material(e):
        excerpts = []
        for source in e.get('public_originals', []):
            excerpts.append(f"<p>{collection_source_link(source['url'], source['title'] + ' ↗')}</p>"
                            + paragraphs(source['context']) + f"<blockquote>{escape(source['quote'])}</blockquote>")
        for passage in e.get('source_passages', []):
            kind = escape(passage['reading_kind'])
            if passage.get('source_subject_phase'):
                excerpts.append(paragraphs(passage['source_subject_phase']))
            if volume := passage.get('reading_volume'):
                excerpts.append(f"<p>{collection_source_link(volume['url'], volume['title'] + ' ↗')}</p>")
            if passage['reading_quote'].strip() == e['text'].strip():
                excerpts.append(f'<p class="meta">上文依据（{kind}）</p>')
            elif passage['reading_quote']:
                excerpts.append(f'<p class="meta">来源摘录（{kind}）</p><blockquote>{escape(passage["reading_quote"])}</blockquote>')
        scope = e.get('display_scope', e['scope'])
        return (f"<li class='third-c-material' id='{escape(material_id(e['id']))}' tabindex='-1' data-c-evidence='{escape(e['id'])}'><details><summary>{escape(e['label'])}</summary>"
                + paragraphs(e['kind']) + paragraphs(e['text'])
                + (paragraphs('为什么影响判断：' + e['reason']) if e.get('reason') else '')
                + '<details><summary>本条的范围与所引材料</summary>' + (paragraphs(scope) if scope else '')
                + paragraphs('所引材料：' + '；'.join(e['reading_source_labels']))
                + ''.join(excerpts)
                + '</details></details></li>')
    cards, assets, search_rows = [], {}, {}
    for row in payload['records']:
        data = reading_projection(row, context=c_review_context)
        c = data['calculation']
        def material_id(evidence_id):
            return row['ruler_id'] + '--evidence--' + evidence_id
        evidence_by_id = {e['id']: e for e in data['evidence_items']}
        def material_link(ref):
            if ref not in evidence_by_id:
                raise ValueError(f'第三项C核查材料未绑定：{ref}')
            e = evidence_by_id[ref]
            return (f"<a href='#{quote(material_id(ref), safe='')}' data-c-material-ref='{escape(material_id(ref))}'>"
                    + escape(e['label'] + ' · ' + e['kind']) + '</a>')
        def argument(e):
            return (f"<li><a href='#{quote(material_id(e['id']), safe='')}' data-c-material-ref='{escape(material_id(e['id']))}'>{escape(e['label'])} ↗</a>"
                    + (paragraphs(e['reason']) if e.get('reason') else '') + '</li>')
        axes = paragraphs(c['grade_path']) + paragraphs(data['position_explanation'])
        evidence = ''.join(c_material(e) for e in data['evidence_items'])
        scope = ''.join(paragraphs(text) for name in ('responsibility', 'boundary')
                        if (text := data.get('display_' + name, data[name])))
        source_note = data.get('display_source_note', data['source_note'])
        overview = ''.join(f"<div><span>{escape(a['label'])}</span><strong>{escape(a['grade_label'])}</strong><span class='third-c-grade-meaning'>{escape(third_c_grade_meaning(a))}</span><small class='third-c-review-status' data-review-status='{escape(a['review_status'])}'>分界论证：{escape(a['review_label'])}</small></div>" for a in data['axes'].values())
        detail = (f"<div class='third-c-person-body'><p class='meta'>评价时期：{escape(data['window'])}</p>"
                     + f"<div class='component'><strong>军事体系表现</strong><b>{escape(c['total_label'])}</b></div>"
                     + paragraphs(data['story'])
                     + '<details class="third-c-reasons"><summary>档位与档内位置</summary>' + axes + '</details>'
                     + ('<details><summary>本人责任与评价范围</summary>' + scope + '</details>' if scope else '')
                     + commander_html(data['commander_profiles'])
                     + '<details class="third-c-evidence-list"><summary>战事摘要与来源</summary>' + (paragraphs(source_note) if source_note else '') + '<ul>' + evidence + '</ul></details>'
                     + '<details class="third-c-audit"><summary>任务范围、对手与关键阶段</summary>' + html_review(data['contract_review'], collection_source_link, evidence_link=material_link) + '</details>'
                     + '<details class="third-c-calculation"><summary>分数怎样计算</summary>'
                     + paragraphs(c['formula'])
                     + '<p class="sources"><a href="#third-c-grade-guide">查看共同档义与计分规则 ↗</a></p></details>'
                     + '</div>')
        detail_ref(row['ruler_id'])
        name = row['ruler_id'] + '.html'
        assets[name] = detail
        url = 'data/third-item-c/' + name + '?v=' + hashlib.sha256(detail.encode('utf-8')).hexdigest()[:16]
        overview_text = ' '.join((row['ruler_name'], row['polity'], data['window'], data['story']))
        cards.append(f"<article id='{escape(row['ruler_id'])}' data-formal-public-source data-detail-url='{escape(url)}' data-search='{escape(overview_text)}'><details class='third-c-person'>"
                     + f"<summary class='third-c-person-summary'><div class='third-c-person-title'><h2>{escape(row['ruler_name'])}</h2><span class='meta'>{escape(row['polity'])}</span></div>"
                     + f"<div class='third-c-overview' aria-label='整体正式判断'>{overview}</div></summary>"
                     + "<div class='third-c-detail-slot' aria-live='polite'><p>展开后加载完整正文与材料。</p></div></details></article>")
        search_rows[row['ruler_id']] = overview_text + '\n' + collection_search_text(detail)
    template = (root / 'reader/third-item-c.template.html').read_text(encoding='utf-8')
    template = template.replace('__TASK_SCOPE__', escape(TASK_SCOPE_GUIDE))
    assets['search.json'] = json_text(search_rows)
    search_url = 'data/third-item-c/search.json?v=' + hashlib.sha256(assets['search.json'].encode('utf-8')).hexdigest()[:16]
    script = (root / 'reader/third-item-c-collection.js').read_text(encoding='utf-8')
    page = template.replace('__COUNT__', str(len(cards))).replace('__ENTRIES__', '\n'.join(cards)).replace('__GRADE_GUIDE__', render_third_c_grade_guide())
    return page.replace('__SEARCH_URL__', escape(search_url)).replace('__COLLECTION_SCRIPT__', script), assets


def third_c_asset_paths(directory):
    return {p.name: p for p in directory.iterdir()
            if p.is_file() and (p.name == 'search.json' or re.fullmatch(r'RULER-[\w-]+\.html', p.name))} if directory.exists() else {}


def verify_third_c_assets(directory, expected):
    actual = third_c_asset_paths(directory)
    if set(actual) != set(expected):
        raise ValueError('Third-item C detail/search asset coverage is stale')
    for name, content in expected.items():
        if actual[name].read_bytes() != content.encode('utf-8'):
            raise ValueError(f'Third-item C detail/search asset is stale: {name}')


def write_third_c_assets(directory, expected):
    directory.mkdir(parents=True, exist_ok=True)
    for name, content in expected.items():
        write_generated_text(directory / name, content)
    for name, path in third_c_asset_paths(directory).items():
        if name not in expected:
            path.unlink()


def render_second_d_collection(root):
    from emperor_v4.evaluation.reading_layout import evidence_repeated_in_story
    from emperor_v4.evaluation.second_item_d1_d3_public import (
        D1_PATH, D3_PATH, MODES, SCOPE_GUIDE, display_reason, display_scope, display_source,
        public_record, verify_public_projection,
    )
    verify_public_projection(root)
    payloads = {axis: load_json(root / path) for axis, path in (("D1", D1_PATH), ("D3", D3_PATH))}
    indexed = {axis: {row['ruler_id']: row for row in payload['records']} for axis, payload in payloads.items()}
    totals = {row['ruler_id']: row for row in load_json(root / D1_PATH.with_name('03-交接质量20分正式结算.json'))['records']}

    def paragraphs(value):
        return ''.join(f'<p class="prose">{escape(part)}</p>' for part in value.split('\n\n'))

    def sources(refs, basis):
        blocks = []
        for raw in refs:
            ref = display_source(raw)
            links = ' · '.join(collection_source_link(url, '查看所引史源 ↗') for url in ref['source_urls'])
            citation = ' · '.join(ref[k] for k in ('source_kind', 'source_title', 'source_locator') if ref[k])
            blocks.append(f'<section><p class="meta">{escape(citation)}</p>'
                          + (paragraphs(ref['source_context']) if ref['source_context'] else '')
                          + (paragraphs(ref['support_role']) if ref.get('support_role') else '')
                          + (f'<blockquote>{escape(ref["public_excerpt"])}</blockquote>' if ref['public_excerpt'] != basis else '')
                          + (f'<p>{links}</p>' if links else '') + '</section>')
        return ''.join(blocks)

    cards = []
    for person in payloads['D1']['records']:
        sections = []
        for axis, title in (('D1', '行政连续性'), ('D3', '交接稳定')):
            row = public_record(indexed[axis][person['ruler_id']])
            level = row['handoff_level'] if axis == 'D1' else row['D3_grade']
            repeated = set(evidence_repeated_in_story(row))
            facts = []
            for item in row['public_evidence_items']:
                basis = '' if item['id'] in repeated else item['public_basis']
                boundary = display_scope(item['public_boundary'], axis, 'public_boundary')
                facts.append(f'<li data-public-evidence-id="{escape(item["id"])}"><h4>{escape(item["public_label"])}</h4>'
                             f'<p class="meta">{MODES[item["evidence_mode"]]}</p>{paragraphs(basis) if basis else ""}'
                             f'{paragraphs(boundary) if boundary else ""}<details><summary>本条史料与评价依据</summary>'
                             f'{sources(item["source_refs"], basis)}</details></li>')
            scope = ''.join(paragraphs(detail) for field in ('public_window', 'public_responsibility', 'public_boundary')
                            if (detail := display_scope(row[field], axis, field)))
            sections.append(f'<section class="d-axis" data-axis="{axis}" data-formal-public-source><h3>{title} · {handoff_public_grade(level[-1])}档</h3>'
                            f'{paragraphs(row["public_story"])}<details><summary>为什么这样评</summary>{paragraphs(display_reason(row))}</details>'
                            f'{scope}<p class="meta"><a href="#handoff-scope-{axis.lower()}">查看共同评价范围</a></p>'
                            f'<details><summary>逐条事实与史料</summary><ul>{"".join(facts)}</ul></details></section>')
        total = totals[person['ruler_id']]
        cards.append(f'<article id="{escape(person["ruler_id"])}"><h2>{escape(person["ruler_name"])}</h2>'
                     f'<p class="meta">{escape(person["polity"])} · 政权交接 {total["score"]:g} / 20</p>{"".join(sections)}</article>')
    template = (root / 'reader/second-item-d.template.html').read_text(encoding='utf-8')
    for axis, guide in SCOPE_GUIDE.items():
        template = template.replace(f'__{axis}_SCOPE__', ''.join(map(paragraphs, guide)))
    return template.replace('__COUNT__', str(len(cards))).replace('__ENTRIES__', '\n'.join(cards))


def person_search_data(pool, impact, titles):
    """Publish identity terms for search using existing labels and sourced additions."""
    people = index(pool['records'])
    labels = index([*impact['records'], *impact.get('supplementary_records', [])])
    first_item_names = pool.get('item_name_aliases', {}).get('first_item', {})
    search_ids = people.keys() | labels.keys()
    missing, unknown = search_ids - titles.keys(), titles.keys() - search_ids
    if missing or unknown:
        raise ValueError(f'Person-search title coverage mismatch: missing={sorted(missing)}, unknown={sorted(unknown)}')
    rows = []
    for rid in sorted(search_ids):
        person = people.get(rid, labels.get(rid))
        polity = person['polity']
        aliases = set()
        label = labels.get(rid, {}).get('identity_label', '')
        # Use named titles from the public label, excluding explanatory qualifiers.
        for bracket in re.findall(r'[（(]([^）)]+)[）)]', label):
            for title in re.split(r'[／/]', bracket):
                title = title.strip()
                if re.search(r'(?:帝|后|王|[祖宗]|后主|始皇|二世|大汗)$', title):
                    aliases.add(title)
                    if re.search(r'[祖宗]$', title) and len(title) > 2:
                        aliases.add(title[-2:])
                    for prefix in (polity, re.sub(r'^[东西南北前后]([汉晋宋魏齐周燕赵凉秦])$', r'\1', polity)):
                        if title.startswith(prefix) and len(title) > len(prefix) + 1:
                            aliases.add(title[len(prefix):])
        curated = titles[rid]
        if not curated.get('sources'):
            raise ValueError(f'Missing sources for person-search titles: {rid}')
        temple = curated['temple_names']
        posthumous = curated['posthumous_names']
        if not (temple or posthumous or curated['aliases']):
            raise ValueError(f'Missing person-search names: {rid}')
        short = [title[:-2] + '帝' for title in posthumous if title.endswith('皇帝') and len(title) > 2]
        pairs = curated.get('title_pairs')
        if pairs is None:
            pairs = [(temple[0], title) for title in posthumous if title.endswith('皇帝')] if len(temple) == 1 else []
        if any(a not in temple or b not in posthumous for a, b in pairs):
            raise ValueError(f'Unknown name in person-search title pair: {rid}')
        terms = [*temple, *posthumous, *short, *(a + b for a, b in pairs)]
        aliases.update(curated['aliases'])
        aliases.update(prefix + title for prefix in ['', *curated['dynasties']] for title in terms)
        name = person['ruler_name']
        former_names = {alias for alias, canonical in first_item_names.items() if canonical == name}
        source_ids = set(person.get('source_item_ids', {}).values()) - people.keys() - labels.keys()
        rows.append([rid, name, sorted(aliases | former_names), sorted(source_ids | former_names), sorted({polity, *curated['dynasties']})])
    return 'globalThis.READER_PERSON_IDENTITIES=' + serialized_json(rows) + ';\n'


def build(*, check=False, write=True):
    config = yaml.safe_load((ROOT / "config/project.yml").read_text(encoding="utf-8"))
    pool = load_json(ROOT / config["canonical_ruler_pool"]["json"])
    main = [r for r in pool["records"] if r["pool_status"] == "INCLUDED"]
    main_ids = set(index(main))
    scoring = config["scoring_contract"]
    ranking = load_json(ROOT / scoring["composite_ranking_json"])
    from emperor_v4.evaluation.composite_details import reading_records
    net = index(reading_records(ROOT, ranking["records"], pool["records"]))
    ready = {r["ruler_id"] for r in main if r["settlement_readiness"] == "COMPOSITE_READY"}
    if set(net) != ready:
        raise ValueError("Composite ranking does not match current ready pool")
    second_item_reader_summaries = load_second_item_reader_summaries(ROOT, main_ids, ready)
    net_reader_sources = load_net_reader_sources(ROOT)
    first_b1_collection = render_first_b1_collection(net_reader_sources['first_b1_public'])
    first_b1_output = ROOT / 'reader/first-item-b1.html'
    first_b2_collection = render_first_b2_collection(net_reader_sources['first_b2_public'])
    first_b2_output = ROOT / 'reader/first-item-b2.html'
    second_b2_collection = render_second_b2_collection(ROOT, main, net_reader_sources['method'])
    second_b2_output = ROOT / 'reader/second-item-b2.html'
    second_c_collection = render_second_c_collection(ROOT)
    second_c_output = ROOT / 'reader/second-item-c.html'
    third_c_collection, third_c_assets = build_third_c_collection(ROOT)
    third_c_output = ROOT / 'reader/third-item-c.html'
    third_c_dir = ROOT / 'reader/data/third-item-c'
    fourth_a_collection = render_fourth_a_collection(ROOT)
    fourth_a_output = ROOT / 'reader/fourth-item-a.html'
    fourth_b_collection = render_fourth_b_collection(ROOT)
    fourth_b_output = ROOT / 'reader/fourth-item-b.html'
    fourth_c_collection = render_fourth_c_collection(ROOT)
    fourth_c_output = ROOT / 'reader/fourth-item-c.html'
    second_d_collection = render_second_d_collection(ROOT)
    second_d_output = ROOT / 'reader/second-item-d.html'
    first_c_collection = render_first_c_collection(net_reader_sources['first_c_public'])
    first_c_output = ROOT / 'reader/first-item-c.html'
    first_item_public_outcomes = load_first_item_public_outcomes(ROOT)
    first_a_collection = render_first_a_collection(first_item_public_outcomes)
    first_a_output = ROOT / "reader/first-item-a.html"
    impact_config = config["historical_impact_assessment"]
    impact = load_json(ROOT / impact_config["json"])
    search_titles = json.loads((ROOT / 'reader/person-search-titles.json').read_text(encoding='utf-8'))
    search_asset = person_search_data(pool, impact, search_titles)
    search_output = ROOT / 'reader/data/person-search.js'
    history = index(impact["records"])
    if set(history) != main_ids:
        raise ValueError("Historical impact coverage differs from included pool")
    collections, reading_entries = prepare_collections({
        'first-item-a.html': ('奠基与统一成果', first_a_collection),
        'first-item-b1.html': ('创业条件与效率', first_b1_collection),
        'first-item-b2.html': ('组织整合', first_b2_collection),
        'first-item-c.html': ('本人统帅', first_c_collection),
        'second-item-b2.html': ('反馈与约束', second_b2_collection),
        'second-item-c.html': ('民生与社会', second_c_collection),
        'second-item-d.html': ('政权交接', second_d_collection),
        'third-item-c.html': ('军事体系', third_c_collection),
        'fourth-item-a.html': ('国家共同体与社会整合', fourth_a_collection),
        'fourth-item-b.html': ('教育与人才', fourth_b_collection),
        'fourth-item-c.html': ('知识与文化', fourth_c_collection),
    }, pool, impact)
    first_a_collection, first_b1_collection, first_b2_collection, first_c_collection = (
        collections[name] for name in ('first-item-a.html','first-item-b1.html','first-item-b2.html','first-item-c.html'))
    second_b2_collection, second_c_collection, second_d_collection, third_c_collection = (
        collections[name] for name in ('second-item-b2.html','second-item-c.html','second-item-d.html','third-item-c.html'))
    fourth_a_collection, fourth_b_collection, fourth_c_collection = (
        collections[name] for name in ('fourth-item-a.html','fourth-item-b.html','fourth-item-c.html'))
    profile = config["profile_assessment"]
    groups = profile["capability_axes"] + profile["independent_profile_axes"]
    if len(groups) != len(set(groups)) or set(groups) != set(profile["axis_order"]):
        raise ValueError("Profile display groups must partition the registered axes")
    axes = {}
    for code in profile["axis_order"]:
        spec = profile["settled_axes"][code]
        rows = index(load_json(ROOT / spec["json"])["records"])
        if set(rows) != main_ids:
            raise ValueError(f"{code}: coverage differs from included pool")
        if code == "M1":
            from emperor_v4.evaluation.profile_m1_public import validate_public_reading
            for row in rows.values():
                verify_evidence_scope(row)
                if not row.get('public_reading'):
                    raise ValueError('M1正式对象缺少直接维护的公开正文')
                validate_public_reading(row)
        axes[code] = rows
    axis_fields = ["axis_grade", "position", "radar_value", "output_mode", "confidence",
                   "applicability_status", "not_applicable_reason", "grade_basis", "typical_pattern",
                   "counterpattern", "limitations", "person_type", "score_status", "axis_evidence_level",
                   "adjudication_state", "display_point_only", "formal_status", "no_grade_closure",
                   "position_basis", "applicability_basis", "evidence_assessment_basis",
                   "assessment_basis", "final_capability_review", "evidence_scope", "m1_stability_review", "public_reading"]
    net_fields = ["rank", "total_score", "first_item_status", "first_item_raw_score", "first_item_add_on",
                  "second_item_score", "third_item_score", "fourth_item_adjustment", "component_details",
                  "weight_sensitivity", "evidence_assessment", "prudent_score_interval",
                  "prudent_rank_projection", "governance_context"]
    from emperor_v4.evaluation.profile_m1_public import load_archive_context
    from emperor_v4.evaluation.third_item_b_sources import battle_source_routes
    m1_archive_context = load_archive_context(ROOT)
    net_reader_sources['public_battle_routes'] = battle_source_routes(m1_archive_context)
    partial_military_text = json.loads((ROOT / 'reader/partial-military-readings.json').read_text(encoding='utf-8'))
    partial_fourth_text = json.loads((ROOT / 'reader/partial-fourth-readings.json').read_text(encoding='utf-8'))
    records = []
    for person in main:
        rid = person["ruler_id"]
        record = pick(person, ["ruler_id", "ruler_name", "polity", "actual_power_window", "settlement_readiness"])
        fourth_id = person.get('source_item_ids', {}).get('fourth_item', rid)
        if fourth_id in net_reader_sources['fourth']:
            record['fourth_c_collection_ref'] = fourth_id
            fourth = net_reader_sources['fourth'][fourth_id]
            record['fourth_breakdown'] = {
                'total': fourth['fourth_item_signed_adjustment'],
                'positive': fourth['positive_gross'],
                'negative': fourth['negative_gross'],
                'axes': {axis['axis'].lower(): pick(axis, ['signed_adjustment', 'positive_gross', 'negative_gross'])
                         for axis in fourth['axis_results']},
            }
        record["actual_power_window"] = public_power_window(record.get("actual_power_window"))
        projected_net = pick(net[rid], net_fields) if rid in net else None
        if projected_net:
            projected_net['evidence_assessment'] = net[rid]['evidence_assessment']['public_projection']
            projected_net["governance_context"] = public_governance_context(projected_net.get("governance_context"))
            projected_net["component_details"] = project_net_explanations(
                person,
                net[rid],
                net_reader_sources,
                first_item_public_outcomes,
            )
            projected_net['governance_display'] = governance_display(projected_net['component_details'])
            reader_summary = second_item_reader_summaries.get(rid)
            if reader_summary:
                projected_net["reader_governance_summary"] = reader_summary
        if not projected_net:
            if person['first_item_readiness'] == 'FORMAL_RECORD_PRESENT':
                name = person['ruler_name']
                first = net_reader_sources['first'][name]
                outcome = public_outcome_for_name(first_item_public_outcomes, name)
                record['partial_founder'] = dict(score=round(first_item_add_on(first['total']), 2),
                                                 outcome=outcome['public_scope'])
            elif person['first_item_readiness'] == 'EXPLICIT_NOT_APPLICABLE_F0':
                record['partial_founder'] = dict(state='NOT_APPLICABLE')
            balance = record.get('fourth_breakdown')
            if balance and (balance['positive'] or balance['negative']):
                balance['summary'] = partial_fourth_text[rid]
            if rid in second_item_reader_summaries:
                record['partial_governance_summary'] = second_item_reader_summaries[rid]
            partial = net_reader_sources['third'].get(person['source_item_ids'].get('third_item'))
            if partial:
                record['partial_military'] = dict(
                    text=partial_military_text[rid], total=partial['third_item_score_points'],
                    security=partial['A120_score_points'], control=partial['B80_score_points'],
                    system=partial['C50_score_points'], cost=partial['applied_military_debit_points'],
                    source=config['formal_settlements']['third_item']['markdown'],
                )
        record["reading_entries"] = reading_entries.get(rid, [])
        record.update(net=projected_net,
                      impact=history[rid], axes={code: axis_projection(rows[rid], axis_fields, m1_archive_context) for code, rows in axes.items()},
                      supplementary=False)
        records.append(record)
    for row in impact.get("supplementary_records", []):
        if row["ruler_id"] in main_ids:
            raise ValueError("Supplementary sample overlaps main pool")
        records.append(dict(ruler_id=row["ruler_id"], ruler_name=row["ruler_name"], polity=row["polity"],
                            actual_power_window=public_power_window(row.get("reference_power_window", "")),
                            settlement_readiness="SUPPLEMENTARY", net=None, axes={}, impact=row, supplementary=True))
    index(records)

    source_identity = reader_source_identity(write=write and not check)
    person_notes = json.loads(PERSON_NOTES_SOURCE.read_text(encoding='utf-8'))
    note_issues = person_note_reference_issues(records, person_notes, require_home_intro=True)
    if note_issues:
        affected = sorted({rid for rid, _, _ in note_issues})
        sample = '; '.join(f'{rid}/{section}/{path}' for rid, section, path in note_issues[:6])
        raise ValueError(f"Reader overview references need review: {len(note_issues)} issues / {len(affected)} people: {sample}")
    for record in records:
        entry = person_notes['records'][record['ruler_id']]
        record['reader_overviews'] = entry['overview']
        record['reader_home_intro'] = entry['home_intro']['text']
        narrative = entry.get('reading')
        if narrative:
            record['reader_narratives'] = narrative
        if reasons := entry.get('profile_grade_reasons'):
            record['reader_profile_grade_reasons'] = {axis: reason['text'] for axis, reason in reasons.items()}
        if not record.get('net'):
            continue
        for key, field in [('third', 'reader_military_summary'), ('fourth', 'reader_civilization_summary')]:
            conclusion = entry.get('net', {}).get(key)
            if not conclusion or not conclusion.get('text') or not conclusion.get('evidence'):
                raise ValueError(f"Missing {key} overview: {record['ruler_id']}")
            record['net'][field] = conclusion['text']
        record['net']['public_scores'] = public_scores(record['net'])
    ranked_nets = [person['net'] for person in records if person.get('net')]
    for key, field in [('second', 'second_item_score'), ('third', 'third_item_score'),
                       ('first', 'first_item_add_on'), ('fourth', 'fourth_item_adjustment')]:
        eligible = [n for n in ranked_nets if key != 'first' or n['first_item_status'] == 'APPLICABLE']
        ordered = sorted(n[field] for n in eligible)
        positions = {value: len(ordered) - i for i, value in enumerate(ordered)}
        for n in eligible:
            n.setdefault('component_positions', {})[key] = dict(rank=positions[n[field]], count=len(eligible))
    # Compare neighbouring distinct scores and include everyone sharing those places.
    military_groups = {}
    source_people = index(main)
    for person in sorted((r for r in records if r['net']), key=lambda r: r['ruler_id']):
        rid = person['ruler_id']
        n = person['net']
        source = net_reader_sources['third'][source_people[rid]['source_item_ids']['third_item']]
        row = dict(id=rid, name=person['ruler_name'], rank=n['component_positions']['third']['rank'],
                   security=source['A120_score_points'], control=source['B80_score_points'],
                   system=source['C50_score_points'], cost=source['applied_military_debit_points'],
                   total=source['third_item_score_points'], summary=n['reader_military_summary'])
        military_groups.setdefault(row['rank'], []).append(row)
    groups = [military_groups[rank] for rank in sorted(military_groups)]
    people = index(records)
    for i, group in enumerate(groups):
        nearby = [row for neighbours in groups[max(0, i - 1):i + 2] for row in neighbours]
        for row in group:
            people[row['id']]['net']['military_peer_reading'] = nearby
    person_notes_snapshot(check=check, write=write)
    from emperor_v4.evaluation.profile_c2_reading import SCOPE_GUIDE as C2_SCOPE_GUIDE
    from emperor_v4.evaluation.profile_c4 import SCOPE_GUIDE as C4_SCOPE_GUIDE
    from emperor_v4.evaluation.profile_c5_reading import POSITION_GUIDE as C5_POSITION_GUIDE
    from emperor_v4.evaluation.profile_m1_public import M1_REVIEW_GUIDE
    from emperor_v4.evaluation.profile_markdown import C1_SCOPE_GUIDE
    from emperor_v4.evaluation.profile_m2_reading import SCOPE_GUIDE as M2_SCOPE_GUIDE
    from emperor_v4.evaluation.profile_m4_reading import SCOPE_GUIDE as M4_SCOPE_GUIDE
    from emperor_v4.evaluation.profile_m5 import SCOPE_GUIDE as M5_SCOPE_GUIDE
    from emperor_v4.evaluation.rank_reading import metadata as rank_reading_metadata
    from emperor_v4.evaluation.second_item_a_public import SCOPE_GUIDE as INSTITUTION_SCOPE_GUIDE
    from emperor_v4.evaluation.second_item_b1_settlement import B1_SCOPE_GUIDE, B1_SHARED_MATERIAL_BOUNDARIES
    from emperor_v4.evaluation.second_item_c_reading import axis_scope_guide
    from emperor_v4.evaluation.second_item_c_source_notes import SOURCE_GUIDE
    from emperor_v4.evaluation.third_item_a_public import scope_guide as third_a_scope_guide

    common = dict(main_count=len(main), ranked_count=len(net), public_score_scale=public_score_metadata(),
                  rank_reading=rank_reading_metadata(),
                  institution_scope_guide=INSTITUTION_SCOPE_GUIDE,
                  b1_scope_guide={"text": B1_SCOPE_GUIDE, "shared_material_boundaries": B1_SHARED_MATERIAL_BOUNDARIES},
                  finance_source_guide=SOURCE_GUIDE,
                  third_a_scope_guide=third_a_scope_guide(),
                  finance_axis_scope=axis_scope_guide(),
                  m5_scope_guide=M5_SCOPE_GUIDE,
                  c2_scope_guide=C2_SCOPE_GUIDE,
                  c4_scope_guide=C4_SCOPE_GUIDE,
                  c5_position_guide=C5_POSITION_GUIDE,
                  m1_review_guide=M1_REVIEW_GUIDE,
                  c1_scope_guide=C1_SCOPE_GUIDE,
                  m2_scope_guide=M2_SCOPE_GUIDE,
                  m4_scope_guide=M4_SCOPE_GUIDE,
                  source_repository=source_identity["repository"],
                  source_revision=source_identity["revision"],
                  weight_sensitivity=ranking.get("weight_sensitivity", {}),
                  supplementary_count=len(records)-len(main), formula=ranking["formula"],
                  capability_axes=profile["capability_axes"], independent_axes=profile["independent_profile_axes"],
                  axis_order=profile["axis_order"],
                  axis_specs={k: pick(v, ["name", "json", "markdown", "contract"]) for k,v in profile["settled_axes"].items()},
                  impact_grades=impact_config["public_grade_order"],
                  impact_dimension_grades=impact_config["dimension_grade_order"],
                  impact_labels=impact["public_label_mapping"],
                  impact_source_display=SOURCE_DISPLAY,
                  sources=dict(net=scoring["composite_ranking_json"], impact=impact_config["json"],
                               net_reader=scoring["composite_ranking_markdown"], impact_reader=impact_config["markdown"]))

    # Full return value preserves build/test semantics. Only the browser bootstrap is slimmed.
    data = dict(records=records, **common)
    data["source_availability"] = source_availability(data)

    index_data = dict(records=[record_summary(record) for record in records], **common)
    index_data["detail_schema_version"] = "reader-person-detail-v1"
    index_data["source_availability"] = source_availability(common)
    source_documents = ROOT / "docs/评分结算/净收益/第一项政权奠基与统一贡献及能力"
    first_documents = [path for path in sorted(source_documents.glob('0[1-4]-*.md'))
                       if re.match(r'0[1-4]-第一项(?:A|B[12]|C)', path.name)]
    if len(first_documents) != 4:
        raise ValueError('Expected the four first-item source documents')
    index_data["first_source_version"] = hashlib.sha256(''.join(
        path.read_text(encoding='utf-8') for path in first_documents
    ).encode('utf-8')).hexdigest()
    index_data['first_document_versions'] = {
        path.name: hashlib.sha256(path.read_text(encoding='utf-8').encode('utf-8')).hexdigest()
        for path in first_documents
    }
    notes_text = PERSON_NOTES_SOURCE.read_text(encoding='utf-8')
    index_data["notes_version"] = hashlib.sha256((notes_text if notes_text.endswith('\n') else notes_text + '\n').encode('utf-8')).hexdigest()

    detail_files = {}
    for record, summary in zip(records, index_data['records']):
        relative = detail_ref(record["ruler_id"])
        detail = detail_payload(record)
        version = hashlib.sha256(json_text(detail).encode('utf-8')).hexdigest()
        detail['detail_version'] = summary['detail_version'] = version
        detail_files[Path(relative).name] = json_text(detail)

    payload = serialized_json(index_data, html_safe=True)
    template = (ROOT / "reader/index.template.html").read_text(encoding="utf-8")
    template = template.replace('/*__PERSON_NARRATIVES__*/', (ROOT / 'reader/person-narratives.js').read_text(encoding='utf-8'))
    source_links_version = hashlib.sha256((ROOT / 'reader/source-links.js').read_bytes()).hexdigest()
    template = template.replace('src="source-links.js"', f'src="source-links.js?v={source_links_version}"')
    link_effects = (ROOT / "reader/link-effects.css").read_text(encoding="utf-8").strip()
    readability_css = (ROOT / "reader/readability.css").read_text(encoding="utf-8").strip()
    runtime_scripts = runtime_script_blocks()
    lazy_details = (ROOT / "reader/lazy-details.js").read_text(encoding="utf-8").strip()
    second_item_reading_js = (ROOT / "reader/second-item-reading.js").read_text(encoding="utf-8").strip()
    home_interactions = (ROOT / "reader/home-interactions.js").read_text(encoding="utf-8").strip()
    readability_js = (ROOT / "reader/readability.js").read_text(encoding="utf-8").strip()
    person_readability_js = (ROOT / "reader/person-readability.js").read_text(encoding="utf-8").strip()
    reading_state_js = (ROOT / "reader/reading-state.js").read_text(encoding="utf-8").strip()
    if "</style>" not in template:
        raise ValueError("Reader template must contain a style block")
    template = template.replace("</style>", f"\n{link_effects}\n{readability_css}\n</style>", 1)
    if "</body>" not in template:
        raise ValueError("Reader template must contain a body close tag")
    template = template.replace(
        "</body>",
        f"{runtime_scripts}\n<script>\n{lazy_details}\n</script>\n<script>\n{second_item_reading_js}\n</script>\n<script>\n{home_interactions}\n</script>\n<script>\n{readability_js}\n</script>\n<script>\n{person_readability_js}\n</script>\n<script>\n{reading_state_js}\n</script>\n</body>",
        1,
    )
    output = ROOT / "reader/index.html"
    if template.count("__READER_DATA__") != 1:
        raise ValueError("Reader template must contain exactly one data placeholder")
    rendered = template.replace("__READER_DATA__", payload).replace(
        "__SECOND_ITEM_DISPLAY__", runtime_script_blocks(("second-item-display.js",)), 1
    )

    expected_detail_names = set(detail_files)
    actual_detail_names = {p.name for p in DETAILS_DIR.glob("*.json")} if DETAILS_DIR.exists() else set()
    if check:
        if not search_output.is_file() or search_output.read_text(encoding='utf-8') != search_asset:
            raise ValueError('Person search data is stale; run python reader/build.py')
        verify_third_c_assets(third_c_dir, third_c_assets)
        if not fourth_c_output.exists() or fourth_c_output.read_bytes() != fourth_c_collection.encode('utf-8'):
            raise ValueError('Fourth-item C full-pool reading collection is stale')
        if not fourth_b_output.exists() or fourth_b_output.read_bytes() != fourth_b_collection.encode('utf-8'):
            raise ValueError('Fourth-item B full-pool reading collection is stale')
        if not fourth_a_output.exists() or fourth_a_output.read_bytes() != fourth_a_collection.encode('utf-8'):
            raise ValueError('Fourth-item A full-pool reading collection is stale')
        if not third_c_output.exists() or third_c_output.read_bytes() != third_c_collection.encode('utf-8'):
            raise ValueError('Third-item C full-pool reading collection is stale')
        if not second_d_output.exists() or second_d_output.read_bytes() != second_d_collection.encode('utf-8'):
            raise ValueError('Second-item D full-pool reading collection is stale')
        if not second_b2_output.exists() or second_b2_output.read_bytes() != second_b2_collection.encode('utf-8'):
            raise ValueError('Second-item B2 full-pool reading collection is stale')
        if not second_c_output.exists() or second_c_output.read_bytes() != second_c_collection.encode('utf-8'):
            raise ValueError('Second-item C full-pool reading collection is stale')
        if not first_c_output.exists() or first_c_output.read_bytes() != first_c_collection.encode('utf-8'):
            raise ValueError('C collection is stale; run python reader/build.py')
        if not first_b2_output.exists() or first_b2_output.read_bytes() != first_b2_collection.encode('utf-8'):
            raise ValueError('B2 collection is stale')
        if not first_b1_output.exists() or first_b1_output.read_bytes() != first_b1_collection.encode('utf-8'):
            raise ValueError('First-item B1 reading collection is stale; run python reader/build.py')
        if not first_a_output.exists() or first_a_output.read_bytes() != first_a_collection.encode("utf-8"):
            raise ValueError("First-item A reading collection is stale; run python reader/build.py")
        if not output.exists() or output.read_bytes() != rendered.encode("utf-8"):
            raise ValueError("Reader is stale; run python reader/build.py")
        if actual_detail_names != expected_detail_names:
            missing = sorted(expected_detail_names - actual_detail_names)
            extra = sorted(actual_detail_names - expected_detail_names)
            raise ValueError(f"Reader detail shards are stale: missing={missing}, extra={extra}")
        for name, content in detail_files.items():
            if (DETAILS_DIR / name).read_bytes() != content.encode("utf-8"):
                raise ValueError(f"Reader detail shard is stale: {name}")
    elif write:
        write_generated_text(search_output, search_asset)
        write_third_c_assets(third_c_dir, third_c_assets)
        write_generated_text(fourth_a_output, fourth_a_collection)
        write_generated_text(fourth_b_output, fourth_b_collection)
        write_generated_text(fourth_c_output, fourth_c_collection)
        write_generated_text(third_c_output, third_c_collection)
        write_generated_text(second_d_output, second_d_collection)
        write_generated_text(second_b2_output, second_b2_collection)
        write_generated_text(second_c_output, second_c_collection)
        write_generated_text(first_c_output, first_c_collection)
        write_generated_text(first_b1_output, first_b1_collection)
        write_generated_text(first_b2_output, first_b2_collection)
        write_generated_text(first_a_output, first_a_collection)
        write_generated_text(output, rendered)
        DETAILS_DIR.mkdir(parents=True, exist_ok=True)
        for stale in DETAILS_DIR.glob("*.json"):
            if stale.name not in expected_detail_names:
                stale.unlink()
        for name, content in detail_files.items():
            write_generated_text(DETAILS_DIR / name, content)

    index_kib = len(rendered.encode("utf-8")) / 1024
    detail_mib = sum(len(content.encode("utf-8")) for content in detail_files.values()) / (1024 * 1024)
    print(
        f"Reader built: main={len(main)}, ranked={len(net)}, supplementary={len(records)-len(main)}, "
        f"index={index_kib:.0f}KiB, details={len(detail_files)} files/{detail_mib:.1f}MiB"
    )
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check current data/template/detail parity without writing")
    build(check=parser.parse_args().check)
