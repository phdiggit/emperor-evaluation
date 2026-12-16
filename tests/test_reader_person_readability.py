from pathlib import Path

import pytest

from reader.build import (
    _attach_b2_public_reader,
    _attach_reader,
    _attach_second_item_c_public_reader,
    axis_projection,
)


def test_home_profile_graphic_preserves_grades_bounds_and_unrated_axes(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const template=fs.readFileSync('reader/index.template.html','utf8');
const codes=Array.from({length:8},(_,i)=>'axis'+i);
const ctx={DATA:{capability_axes:codes},shortNames:Object.fromEntries(codes.map((c,i)=>[c,'方向'+i])),esc:String};
vm.createContext(ctx);
vm.runInContext(template.slice(template.indexOf('const letters='),template.indexOf('// Public identity')),ctx);
vm.runInContext(template.slice(template.indexOf('function profileGradeScope('),template.indexOf('function profileGradeScopeMarkup(')),ctx);
vm.runInContext(template.slice(template.indexOf('function homeProfileGraphic('),template.indexOf('function renderRows(')),ctx);
ctx.r={axes:Object.fromEntries(codes.map(c=>[c,{axis_grade:'G4',position:'MID'}]))};
const original=JSON.stringify(ctx.r);
let html=vm.runInContext('homeProfileGraphic(r)',ctx);
assert.equal((html.match(/class="home-result-axis"/g)||[]).length,codes.length);
assert.equal((html.match(/<b>A<\/b>/g)||[]).length,codes.length);
assert.ok(html.includes('home-radar-shape'));
assert.equal(JSON.stringify(ctx.r),original);
ctx.r.axes.axis0={axis_grade:'G0',position:'LOW',evidence_floor_review:true};
ctx.r.axes.axis1.output_mode='BOUNDED_PROFILE';
ctx.r.axes.axis2.assessment_basis='NO_DEMONSTRATED_CAPABILITY';
html=vm.runInContext('homeProfileGraphic(r)',ctx);
assert.ok(html.includes('†证据下限')&&html.includes('＊结论有范围')&&html.includes('‡未显示外交能力'));
assert.ok(html.includes('cx="170" cy="86"'));
for(const flags of [{adjudication_state:'REASSESSMENT_REQUIRED'},
 {adjudication_state:'UNRESOLVED_EVIDENCE_GAP'},
 {adjudication_state:'EVIDENCE_INSUFFICIENT_CLOSED'},
 {applicability_status:'NOT_APPLICABLE'}]){
 ctx.r.axes.axis0={axis_grade:'G0',position:'LOW',...flags};
 html=vm.runInContext('homeProfileGraphic(r)',ctx);
 assert.ok(!html.includes('class="home-radar-shape"'));
 assert.equal((html.match(/class="home-radar-point"/g)||[]).length,codes.length-1);
 assert.ok(html.includes('home-axis-status'));
}
ctx.r.supplementary=true;
html=vm.runInContext('homeProfileGraphic(r)',ctx);
assert.ok(html.includes('不在人物画像正式评价范围')&&!html.includes('<svg'));
''')


def test_military_conclusion_rejects_capability_only_source_even_when_quote_matches():
    from reader.build import person_note_reference_issues

    reference = dict(path=['net', 'component_details', 'military', 0, 'reader_summary'], quote='合成事实')
    overview = {key: dict(text='合成提要', evidence=[dict(path=['impact', 'public_boundary'], quote='范围')])
                for key in ('outcome', 'profile', 'impact')}
    record = dict(ruler_id='synthetic', supplementary=False, impact=dict(public_boundary='范围'),
                  net=dict(component_details=dict(military=[dict(label='C1联合主评', reader_summary='合成事实')])))
    notes = dict(records={'synthetic': dict(overview=overview, net=dict(third=dict(text='合成综述', evidence=[reference])))})
    assert person_note_reference_issues([record], notes) == [('synthetic', 'net.third', reference['path'])]
    record['net']['component_details']['military'][0]['label'] = '普通成本扣分'
    assert not person_note_reference_issues([record], notes)
    record['net']['component_details']['military'][0]['reader_summary'] = '依据已修改'
    assert person_note_reference_issues([record], notes)


def test_fourth_reader_uses_unique_axis_record_without_duplicate_projection():
    from reader.build import _attach_formal_public_reader

    axis = dict(axis='B', public_adjudication_summary='本轴完整裁决与限制。',
                public_evidence_items=[dict(public_label='事实', public_basis='本人采用的材料。', public_boundary='不含后任。')],
                public_boundary='只限本人窗口。')
    row = dict(axis_results=[axis], public_adjudication_summary='总体概述不能代替本轴。',
               public_axis_projections={'B': dict(public_adjudication_summary='过期副本。')})
    projected = _attach_formal_public_reader({}, record=row, axis='B')
    assert projected['reader_summary'] == axis['public_adjudication_summary']
    assert projected['reader_public_evidence_items'] == axis['public_evidence_items']
    projected['reader_public_evidence_items'][0]['public_basis'] = '消费端修改。'
    assert axis['public_evidence_items'][0]['public_basis'] == '本人采用的材料。'
    with pytest.raises(ValueError, match='one authoritative'):
        _attach_formal_public_reader({}, record=row, axis='A')
    row['axis_results'].append(dict(axis))
    with pytest.raises(ValueError, match='one authoritative'):
        _attach_formal_public_reader({}, record=row, axis='B')


def test_net_explanation_projection_uses_formal_text():
    item = {
        "label": "测试判断项",
        "value": 12.5,
        "unit": "分",
        "source": "docs/评分结算/测试.json",
    }
    formal = {
        "grade_basis": "第一句正式裁决。第二句继续说明。第三句属于完整原文。",
        "M_positive_profile": [{"mechanism": "已闭合的正向机制"}],
        "material_limitations": ["现有材料仍有明确边界"],
        "source_refs": ["docs/史料通读产物/测试.md#L10"],
    }
    projected = _attach_reader(
        item,
        kind="judgment",
        summary=formal["grade_basis"],
        highlights=[node["mechanism"] for node in formal["M_positive_profile"]],
        boundary="\n\n".join(formal["material_limitations"]),
        source_refs=formal["source_refs"],
        how="固定公式换算为12.5分。",
    )
    assert projected["reader_kind"] == "judgment"
    assert projected["reader_summary"] == formal["grade_basis"]
    assert "reader_full_basis" not in projected
    assert projected["reader_highlights"] == ["已闭合的正向机制"]
    assert projected["reader_boundary"] == "现有材料仍有明确边界"
    assert projected["reader_how"] == "固定公式换算为12.5分。"
    assert projected["reader_source_refs"] == [
        "docs/评分结算/测试.json",
        "docs/史料通读产物/测试.md#L10",
    ]


def test_grouped_source_paths_are_linked_separately(tmp_path, monkeypatch):
    from reader import build

    local = "docs/source.md#L2"
    external = "https://example.org/source"
    missing = "docs/missing.md"
    record = {"source_refs": [f"{local}；{external}；{missing}"]}
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/source.md").touch()
    monkeypatch.setattr(build, "ROOT", tmp_path)

    assert build._formal_source_refs(record) == [local, external, missing]
    assert build.source_availability(record) == {local: True, missing: False}


def test_b2_reader_projection_consumes_all_explicit_public_evidence():
    evidence = [
        {
            "id": f"B2-PUBLIC-{index}",
            "public_label": f"机制{index}",
            "public_direction": "正向",
            "public_tags": ["反馈与纠错"],
            "public_basis": f"机制{index}形成实际结果。",
            "public_boundary": "同一机制只作一次判断。",
        }
        for index in range(4)
    ]
    projected = _attach_b2_public_reader(
        {"label": "B2反馈与约束", "value": 38.0, "source": "docs/评分结算/测试.json"},
        record={
            "ruler_id": "SYNTHETIC-B2",
            "ruler_name": "合成甲",
            "grade": "G2",
            "position": "middle",
            "confidence": "MEDIUM",
            "public_adjudication_summary": "主要反馈机制能够改变决策，整体判断为中档（中位）。",
            "public_evidence_items": evidence,
        },
    )

    assert projected["reader_summary"].startswith("主要反馈机制")
    assert projected["reader_public_evidence_items"] == evidence
    assert len(projected["reader_highlights"]) == 4
    assert "reader_full_basis" not in projected


def test_c_reader_projection_consumes_all_explicit_public_evidence():
    evidence = [
        {
            "id": f"C1-PUBLIC-{index}",
            "public_label": label,
            "public_role": role,
            "public_basis": f"{label}的正式公开依据。",
            "public_boundary": "本轴只展示本轴结果，不重复计算其他结果。",
        }
        for index, (label, role) in enumerate(
            [("主要状态", "主要状态"), ("低谷与损失", "低谷"), ("评价边界", "边界")]
        )
    ]
    projected = _attach_second_item_c_public_reader(
        {"label": "C1民生", "value": 32.0, "source": "docs/评分结算/测试.json"},
        axis="C1",
        record={
            "ruler_name": "合成甲",
            "public_story": "主要阶段出现有据可查的实际结果。",
            "public_boundary": "只采用本人时期材料。",
            "public_loss_label": "已证损害，程度范围仍有限定。",
            "public_calculation": "合成用例的换算说明。",
            "public_related_source_refs": [],
            "public_source_note": "本合成用例只检验上游字段逐字投影。",
            "public_adjudication_summary": "当前主要状态与低谷均有独立公开说明。",
            "public_evidence_items": evidence,
        },
    )

    assert projected["reader_public_c"]["public_evidence_items"] == evidence
    assert "reader_full_basis" not in projected
    assert projected['reader_public_c']['public_story'] == projected['reader_story']
    assert projected['reader_how'] == '合成用例的换算说明。'


def _run_reading_notes_node(tmp_path, body):
    import shutil
    import subprocess
    from pathlib import Path
    import pytest

    node = shutil.which('node')
    if not node:
        pytest.skip('Node.js required for reader behavior')
    root = Path(__file__).resolve().parents[1]
    script = tmp_path / 'person-notes.cjs'
    script.write_text("const assert=require('node:assert/strict');\n"
                      "const api=require(process.cwd()+'/reader/person-reading-notes.js');\n"
                      "function runReaderScript(source, context) {\n"
                      "  const vm=require('node:vm');\n"
                      "  context.URL ??= URL;\n"
                      "  source=source.replace('/*__PERSON_NARRATIVES__*/',()=>require('node:fs').readFileSync('reader/person-narratives.js','utf8'));\n"
                      "  vm.runInContext(require('node:fs').readFileSync('reader/source-links.js','utf8'),context);\n"
                      "  return vm.runInContext(source,context);\n"
                      "}\n" + body,
                      encoding='utf-8')
    result = subprocess.run([node, str(script)], cwd=root, capture_output=True,
                            text=True, encoding='utf-8')
    assert result.returncode == 0, result.stderr


def test_person_home_links_route_to_full_evidence_without_duplicate_bodies(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const template=fs.readFileSync('reader/index.template.html','utf8');
const source=template.split('<script>')[1].split("document.getElementById('home-nav').onclick")[0];
const element={addEventListener(){},classList:{toggle(){}}};
const ctx={URL,document:{getElementById(id){return id==='reader-data'?{textContent:JSON.stringify({records:[],source_availability:{}})}:element}},location:{hostname:'localhost',hash:'#person/SYNTHETIC'},window:{}};
vm.createContext(ctx);runReaderScript(source,ctx);
ctx.r={ruler_id:'SYNTHETIC',ruler_name:'合成人物',polity:'合成',actual_power_window:'合成时期'};
ctx.fragment='<a href="#reason-M1" data-reason="M1">能力</a><a href="#profile-evidence" data-section="profile-evidence">全部依据</a>';
let html=vm.runInContext("personDetailLinks(fragment,r,'profile')",ctx);
assert.ok(html.includes('href="#person/SYNTHETIC/profile/M1"'));
assert.ok(html.includes('href="#person/SYNTHETIC/profile"'));
assert.ok(!html.includes('data-reason')&&!html.includes('data-section'));
ctx.fragment='<a href="#history-dimension-range" data-section="history-dimension-range">范围</a>';
html=vm.runInContext("personDetailLinks(fragment,r,'impact')",ctx);
assert.ok(html.includes('href="#person/SYNTHETIC/impact/history-dimension-range"'));
ctx.r.ruler_id='SYNTHETIC / 人物';
html=vm.runInContext("personDetailLinks(fragment,r,'impact')",ctx);
assert.ok(html.includes('#person/'+encodeURIComponent(ctx.r.ruler_id)+'/impact/'));
// A home render uses overview cards only; the three full systems remain routes.
ctx.r.ruler_id='SYNTHETIC';ctx.rendered=[];
vm.runInContext(`
 nav=()=>{};netPanel=()=>'<section id="person-outcome">结论</section>';
 profilePanel=(r,overview)=>{rendered.push(['profile',overview]);return '<section id="person-capability">能力结论</section>'};
 impactPanel=(r,overview)=>{rendered.push(['impact',overview]);return '<section id="person-impact">影响结论</section>'};
 person(r);
`,ctx);
html=vm.runInContext('screen.innerHTML',ctx);
assert.ok(html.includes('overview-panels'));
assert.ok(!html.includes('person-evidence')&&!html.includes('person-nav'));
assert.ok(ctx.rendered.every(([,overview])=>overview===true));
ctx.r.supplementary=true;ctx.rendered=[];vm.runInContext('person(r)',ctx);
html=vm.runInContext('screen.innerHTML',ctx);
assert.ok(!html.includes('person-capability')&&!html.includes('person-outcome'));
assert.equal(ctx.rendered.length,1);assert.equal(ctx.rendered[0][0],'impact');
''')


def test_second_enhancement_preserves_public_scores_on_home_and_compare(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const publicMarkup='<b>83.2 <span class="performance-grade">C+</span></b>';
const score={innerHTML:publicMarkup,textContent:'83.2 C+',dataset:{}};
const label={textContent:'治国成效',dataset:{}};
const pendingCell={textContent:'未结算',dataset:{}};
const row={cells:[label,score,pendingCell]};
const screen={querySelectorAll(selector){return selector==='.comparison tbody tr'?[row]:[];}};
const personRow={querySelector(selector){return selector==='b'?score:{childNodes:[{nodeType:3,nodeValue:'治国成效'}]};}};
const panel={querySelectorAll(){return [personRow];}};
const ctx={document:{getElementById(id){return id==='screen'?screen:panel;}},
 window:{},location:{hash:'#person/SYNTHETIC'},Node:{TEXT_NODE:3},SecondItemDisplay:{}};
vm.createContext(ctx);
let source=fs.readFileSync('reader/second-item-reading.js','utf8');
source=source.replace('Object.freeze({enhance})','Object.freeze({enhance,enhancePersonOverview,enhanceCompare})');
vm.runInContext(source,ctx);
const secondApi=ctx.window.SecondItemReading;
const record={detail_loaded:true,net:{second_item_score:173.7,component_details:{}}};
const pending={detail_loaded:true,settlement_readiness:'PENDING_SECOND_ITEM_FORMAL_SETTLEMENT'};
for(let pass=0;pass<2;pass++){
 secondApi.enhancePersonOverview(record);secondApi.enhanceCompare([record,pending]);
 assert.equal(score.innerHTML,publicMarkup);assert.equal(score.textContent,'83.2 C+');
 assert.equal(pendingCell.textContent,'待正式结算');
}
// A new template render must also remain intact on the next enhancement pass.
score.innerHTML='<b>91.0 <span class="performance-grade">A</span></b>';
secondApi.enhanceCompare([record,pending]);assert.ok(score.innerHTML.includes('91.0'));
''')


def test_home_profile_meanings_follow_current_grades_and_respect_unrated_states(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('reader/index.template.html','utf8').split('<script>')[1].split("document.getElementById('home-nav').onclick")[0];
const element={addEventListener(){},classList:{toggle(){}}};
const data={records:[],source_availability:{},capability_axes:['C1','C2']};
const ctx={document:{getElementById(id){return id==='reader-data'?{textContent:JSON.stringify(data)}:element;}},window:{},location:{hostname:'localhost',hash:''}};
vm.createContext(ctx);runReaderScript(source,ctx);
ctx.r={axes:{C1:{axis_grade:'G4',position:'MID'},C2:{axis_grade:'G2',position:'LOW'},C5:{axis_grade:'G5',position:'LOW'}}};
const original=JSON.stringify(ctx.r);
let html=vm.runInContext('powerOverview(r)',ctx);
assert.ok(html.includes('S−')&&html.includes('历史级长板')&&html.includes('href="#reason-C5"'));
let lead=vm.runInContext('profileOverviewLead(r)',ctx);
assert.ok(lead.includes('长处：战略判断')&&lead.includes('短板：学习纠错'));
assert.ok(!lead.includes('权力运用'));
assert.equal(JSON.stringify(ctx.r),original);
for(const state of ['REASSESSMENT_REQUIRED','UNRESOLVED_EVIDENCE_GAP','EVIDENCE_INSUFFICIENT_CLOSED']){
 ctx.r.axes.C5.adjudication_state=state;ctx.r.axes.C1.adjudication_state=state;
 html=vm.runInContext('powerOverview(r)',ctx);lead=vm.runInContext('profileOverviewLead(r)',ctx);
 assert.ok(!html.includes('历史级长板'));assert.ok(!lead.includes('战略判断'));
}
ctx.r.axes.C5={axis_grade:'G5',position:'HIGH',applicability_status:'NOT_APPLICABLE'};
html=vm.runInContext('powerOverview(r)',ctx);assert.ok(html.includes('不适用')&&!html.includes('历史级长板'));
''')


def test_merit_trial_toggle_preserves_data_and_distinguishes_component_indices(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const template=fs.readFileSync('reader/index.template.html','utf8');
const source=template.slice(template.indexOf('function performanceScore('),template.indexOf('function performanceScaleHelp('));
const ctx={esc:String,DATA:{records:[]}};vm.createContext(ctx);vm.runInContext(template.slice(template.indexOf('function profileGradeScope('),template.indexOf('function profileGradeScopeMarkup('))+source,ctx);
ctx.net={public_scores:{total:{state:'SCORED',score:88.5,grade:'B',trial_tier:{code:'ming',label:'明',display_label:'明上',position:'上',score:87.5,boundary_neighbor:null}},second:{state:'SCORED',score:91.5,grade:'A',trial_rating:{kind:'performance',score:81.5,grade:'突出'}},first:{state:'NOT_APPLICABLE'},fourth:{state:'NO_CONFIRMED_CHANGE'}}};
const before=JSON.stringify(ctx.net);
let output=vm.runInContext('performanceScore(net)',ctx);
assert.ok(output.includes('明上')&&output.includes('87.5'));
const second=vm.runInContext("performanceScore(net,'second')",ctx);
assert.ok(second.includes('81.5')&&second.includes('突出')&&!second.includes('91.5')&&!second.includes('>A<')&&!second.includes('明上'));
vm.runInContext('meritTierPreview=false',ctx);
output=vm.runInContext('performanceScore(net)',ctx);
assert.ok(output.includes('88.5')&&output.includes('>B<')&&!output.includes('明上'));
const originalSecond=vm.runInContext("performanceScore(net,'second')",ctx);
assert.ok(originalSecond.includes('91.5')&&originalSecond.includes('>A<'));
assert.equal(vm.runInContext("performanceScore(net,'first')",ctx),'不适用');
assert.equal(vm.runInContext("performanceScore(net,'fourth')",ctx),'未确认独立变化');
assert.equal(JSON.stringify(ctx.net),before);
vm.runInContext('meritTierPreview=true',ctx);
ctx.DATA.public_score_scale={merit_trial:{bands:[{label:'庸',minimum_score:40}]}};
ctx.net.public_scores.total.trial_tier={code:'hun',label:'昏',display_label:'昏上',score:39.5,position:'上',boundary_neighbor:'庸'};
output=vm.runInContext('performanceScore(net)',ctx);
assert.ok(output.includes('昏上')&&output.includes('40 分起评为「庸」')&&!output.includes('高位'));
delete ctx.net.public_scores.total.trial_tier;
delete ctx.net.public_scores.second.trial_rating;
for(const key of ['total','second']){
 ctx.key=key;output=vm.runInContext('performanceScore(net,key)',ctx);
 assert.ok(output.includes('展示数据待同步'));
 assert.ok(!output.includes('88.5')&&!output.includes('91.5'));
}
vm.runInContext('meritTierPreview=false',ctx);
assert.ok(vm.runInContext("performanceScore(net,'second')",ctx).includes('91.5'));
''')


def test_scale_help_explains_the_selected_zero_point_and_active_anchors(tmp_path):
    import json
    from emperor_v4.reader_scores import metadata
    script=r'''
const fs=require('node:fs'),vm=require('node:vm');
const template=fs.readFileSync('reader/index.template.html','utf8');
const source=template.slice(template.indexOf('function performanceScore('),template.indexOf('const conf='));
const ctx={esc:String,DATA:{records:[],public_score_scale:__META__}};
vm.createContext(ctx);vm.runInContext(template.slice(template.indexOf('function profileGradeScope('),template.indexOf('function profileGradeScopeMarkup('))+source,ctx);
let html=vm.runInContext('performanceScaleHelp()',ctx);
assert.equal((html.match(/<summary>分数怎么算？<\/summary>/g)||[]).length,1);
assert.ok(html.includes('先合计计分原分并排出名次，再换算综合展示分'));
ctx.net={public_scores:{total:{state:'SCORED'},first:{state:'NOT_APPLICABLE'},second:{state:'SCORED'},fourth:{state:'SCORED'}}};
assert.ok(vm.runInContext("scoreReadingNote(net)",ctx).includes('名次按原分排序'));
assert.ok(vm.runInContext("scoreReadingNote(net,'first')",ctx).includes('建国、复国或统一'));
assert.ok(vm.runInContext("scoreReadingNote(net,'second')",ctx).includes('不能与其他展示分相加'));
assert.ok(vm.runInContext("scoreReadingNote(net,'fourth')",ctx).includes('净增量＝'));
ctx.net.public_scores.fourth.state='NO_CONFIRMED_CHANGE';
assert.equal(vm.runInContext("scoreReadingNote(net,'fourth')",ctx),'');
assert.equal(vm.runInContext("performanceScore(net,'fourth')",ctx),'未确认独立变化');
assert.equal(vm.runInContext("scoreReadingNote(null,'second')",ctx),'');
assert.ok(html.includes('适用奠基评价且扣除成本后净分为零的人物显示0分'));
assert.ok(html.includes('文明净增量不经过这条曲线'));
assert.ok(!html.includes('综合绩效（原方案对照）'));
vm.runInContext('meritTierPreview=false',ctx);
html=vm.runInContext('performanceScaleHelp()',ctx);
ctx.net.public_scores.fourth.state='SCORED';
assert.ok(!vm.runInContext("scoreReadingNote(net,'fourth')",ctx).includes('净增量＝'));
const meta=ctx.DATA.public_score_scale;
assert.ok(html.includes('文明的原分零点对应'+meta.scales.fourth.anchors[0][1]));
assert.ok(!html.includes('适用奠基评价且扣除成本后净分为零的人物显示0分'));
assert.ok(!html.includes('文明净增量不经过这条曲线'));
assert.ok(html.includes('综合绩效（原方案对照）'));
assert.ok(!html.includes('综合绩效（五档十五级试读）'));
'''
    _run_reading_notes_node(tmp_path, script.replace('__META__', json.dumps(metadata(), ensure_ascii=False)))


def test_net_detail_cache_rerenders_when_score_mode_changes(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const home=fs.readFileSync('reader/home-interactions.js','utf8');
const template=fs.readFileSync('reader/index.template.html','utf8');
const helpers=template.slice(template.indexOf('function performanceScore('),template.indexOf('function performanceScaleHelp('));
const shell=home.slice(home.indexOf('  function renderNetShell('),home.indexOf('  function renderNetLanding('));
const route=home.slice(home.indexOf('  async function renderNetRoute('),home.indexOf('  function runReaderEnhancer('));
const record={ruler_id:'synthetic',ruler_name:'合成人物',net:{public_scores:{
 total:{state:'SCORED',score:88,grade:'B',trial_tier:{code:'ming',display_label:'明中',score:84}},
 second:{state:'SCORED',score:85,grade:'B',trial_rating:{kind:'performance',score:65,grade:'中等'}}}}};
let current=null,renders=0;
const ctx={esc:String,personLabel:r=>r.ruler_name,nav(){},governanceScope(){return '';},majorNav(){return '';},performanceScaleHelp(){return '';},
 netMajorSpecs:{second:{title:'治国'}},netRenderGeneration:0,byId:new Map([['synthetic',record]]),
 parseNetRoute:()=>({rulerId:'synthetic',major:'second',focus:null}),location:{hash:'#net/synthetic/second'},
 screen:{innerHTML:'',querySelector:()=>current},window:{scrollTo(){}},document:{getElementById(){return null;}},
 loadNetRecord:async r=>r,console};
vm.createContext(ctx);vm.runInContext(helpers+shell+route,ctx);
ctx.renderNetMajor=(r,major)=>{
 renders++;ctx.activeRecord=r;ctx.activeMajor=major;
 vm.runInContext("renderNetShell(activeRecord,activeMajor,'合成正文')",ctx);
 const html=ctx.screen.innerHTML;
 current={dataset:{netPerson:html.match(/data-net-person="([^"]+)"/)[1],netMajor:html.match(/data-net-major="([^"]+)"/)[1],netScoreMode:html.match(/data-net-score-mode="([^"]+)"/)[1]}};
};
(async()=>{
 await vm.runInContext('renderNetRoute()',ctx);
 assert.equal(renders,1);assert.ok(ctx.screen.innerHTML.includes('65.0'));
 await vm.runInContext('renderNetRoute()',ctx);assert.equal(renders,1);
 vm.runInContext('meritTierPreview=false',ctx);
 await vm.runInContext('renderNetRoute()',ctx);
 assert.equal(renders,2);assert.equal(current.dataset.netScoreMode,'letter');assert.ok(ctx.screen.innerHTML.includes('85.0'));
 vm.runInContext('meritTierPreview=true',ctx);
 await vm.runInContext('renderNetRoute()',ctx);
 assert.equal(renders,3);assert.equal(current.dataset.netScoreMode,'merit');assert.ok(ctx.screen.innerHTML.includes('65.0'));
})().catch(error=>{console.error(error);process.exitCode=1;});
''')


def test_impact_detail_focus_opens_fold_and_reports_invalid_targets(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('reader/index.template.html','utf8');
const focus=source.slice(source.indexOf('function focusPersonDetail('),source.indexOf('function profilePage('));
let target=null,frames=[],scrolled=0;
const note={hidden:true,scrollIntoView(){this.scrolled=true;}};
const ctx={dimNames:{range:'范围'},location:{hash:'#person/SYNTHETIC/impact/history-dimension-range'},document:{getElementById:id=>id==='person-detail-location-note'?note:target?.id===id?target:null},requestAnimationFrame:fn=>frames.push(fn)};
vm.createContext(ctx);runReaderScript(focus,ctx);
vm.runInContext("focusPersonDetail('impact')",ctx);
assert.equal(frames.length,0);assert.ok(!note.hidden&&note.scrolled&&note.textContent.includes('未找到链接指定的历史影响章节'));
note.hidden=true;
target={id:'history-dimension-range',tagName:'DETAILS',open:false,scrollIntoView(){scrolled++}};
vm.runInContext("focusPersonDetail('impact')",ctx);assert.equal(target.open,true);frames.shift()();assert.equal(scrolled,1);assert.ok(note.hidden);
vm.runInContext("focusPersonDetail('impact')",ctx);target={id:'history-dimension-range'};frames.shift()();assert.equal(scrolled,1);
ctx.location.hash='#person/SYNTHETIC/impact';vm.runInContext("focusPersonDetail('impact')",ctx);assert.ok(note.hidden);
ctx.location.hash='#person/SYNTHETIC/impact/reading-impact-source-1';
const sourceFold={tagName:'DETAILS',open:false};
target={id:'reading-impact-source-1',parentElement:sourceFold,scrollIntoView(){scrolled++}};
vm.runInContext("focusPersonDetail('impact')",ctx);frames.shift()();
assert.ok(sourceFold.open);assert.equal(scrolled,2);
for(const part of ['unknown','%E0%A4%A','history-dimension-range/extra']){
 note.hidden=true;
 ctx.location.hash='#person/SYNTHETIC/impact/'+part;
 vm.runInContext("focusPersonDetail('impact')",ctx);
 assert.equal(frames.length,0);assert.ok(!note.hidden);
}
''')


def test_detail_pages_use_one_structure_view_and_open_total_reason(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('reader/index.template.html','utf8').split('<script>')[1].split("document.getElementById('home-nav').onclick")[0];
const element={addEventListener(){},classList:{toggle(){}}};
const ctx={URL,document:{getElementById(id){return id==='reader-data'?{textContent:JSON.stringify({records:[],axis_order:[],source_availability:{}})}:element}},location:{hostname:'localhost',hash:'#person/SYNTHETIC/profile'},window:{}};
vm.createContext(ctx);runReaderScript(source,ctx);
ctx.r={ruler_id:'SYNTHETIC',ruler_name:'合成人物',impact:{public_grade:'B',impact_nature:'合成影响',confidence:'LOW'}};
ctx.historyArgs=[];
vm.runInContext(`
 nav=()=>{};radar=()=>'<svg class="test-radar"></svg>';gradeHelp=()=>'';
 DATA.capability_axes=['M1'];DATA.independent_axes=['C5'];
 axisRows=(r,codes)=>codes.map(code=>'<a href="#reason-'+code+'" data-reason="'+code+'">'+code+'</a>').join('');
 profileEvidencePanel=(r,showRadar)=>'<section id="full-profile-evidence">'+(showRadar?radar(r):'')+'</section>';
 historySections=(...args)=>{historyArgs=args;return '<details id="full-history-evidence">完整依据</details>'};
 profilePage(r);
`,ctx);
let html=vm.runInContext('screen.innerHTML',ctx);
assert.equal((html.match(/test-radar/g)||[]).length,1);
assert.ok(html.indexOf('test-radar')<html.indexOf('full-profile-evidence'));
assert.ok(html.includes('#person/SYNTHETIC/profile/M1'));
assert.ok(html.includes('#person/SYNTHETIC/profile/C5'));
ctx.location.hash='#person/SYNTHETIC/impact';vm.runInContext('impactPage(r)',ctx);
html=vm.runInContext('screen.innerHTML',ctx);
assert.ok(html.includes('impact-detail-result')&&html.includes('full-history-evidence'));
assert.ok(html.includes('#person/SYNTHETIC/impact/history-dimension-scope'));
assert.equal(ctx.historyArgs[3],true,'the total-grade reason opens by default on the detail page');
''')


def test_net_major_card_uses_public_scale_and_keeps_states_and_authored_reading(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('reader/home-interactions.js','utf8');
const template=fs.readFileSync('reader/index.template.html','utf8');
const helper=template.slice(template.indexOf('function performanceScore('),template.indexOf('function performanceScaleHelp('));
const fn=source.slice(source.indexOf('  function majorCard('),source.indexOf('  function renderNetShell('));
const readingHelpers=template.slice(template.indexOf('function majorCardReading('),template.indexOf('function compare(){'));
const ctx={esc:String,netHref:(r,k)=>'#net/'+r.ruler_id+'/'+k,netMajorSpecs:{first:{title:'奠基'},second:{title:'治国'},third:{title:'军事'},fourth:{title:'文明'}}};
vm.createContext(ctx);vm.runInContext(helper+readingHelpers+fn,ctx);
ctx.r={ruler_id:'SYNTHETIC',net:{first_item_status:'NOT_APPLICABLE',second_item_score:200,
 public_scores:{first:{state:'NOT_APPLICABLE'},second:{state:'SCORED',score:85,grade:'B',trial_rating:{kind:'performance',score:74,grade:'中等'}},third:{state:'SCORED',score:30,grade:'E−',trial_rating:{kind:'performance',score:10,grade:'很差'}},fourth:{state:'SCORED',score:60,grade:'D−',trial_rating:{kind:'signed_increment',score:0,positive_gross:3,negative_gross:3}}},
 reader_governance_summary:'制度延续，交接平稳。',reader_military_summary:'北境退敌修城，南方远征失利。',reader_civilization_summary:'放归受拘者；同时限制另一群体的居留。',
 component_details:{military:[{reader_public_third_c:{story:'创业战争能力旁证'}}]}}};
let html=vm.runInContext("majorCard(r,'second')",ctx);
assert.ok(html.includes('74.0')&&html.includes('中等')&&html.includes('制度延续'));
assert.ok(!html.includes('200')&&!html.includes('中位数')&&!html.includes('上限'));
html=vm.runInContext("majorCard(r,'first')",ctx);assert.ok(html.includes('不适用')&&!html.includes('0.0'));
html=vm.runInContext("majorCard(r,'third')",ctx);assert.ok(html.includes('10.0')&&html.includes('很差')&&html.includes('远征失利')&&!html.includes('创业战争能力旁证'));
const compared=vm.runInContext("compareMajorReading(r,'third')",ctx);
assert.ok(compared.includes('北境退敌修城，南方远征失利。'));
assert.ok(compared.includes('href="#net/SYNTHETIC/third"'));
assert.ok(!compared.includes('创业战争能力旁证'));
html=vm.runInContext("majorCard(r,'fourth')",ctx);assert.ok(html.includes('0.0')&&html.includes('正负相抵')&&html.includes('正向 +3.0')&&html.includes('负向 −3.0')&&html.includes('放归受拘者；同时限制另一群体的居留。'));
ctx.r.net.public_scores.fourth={state:'NO_CONFIRMED_CHANGE'};
assert.ok(vm.runInContext("majorCard(r,'fourth')",ctx).includes('未确认独立变化'));
ctx.r.net.reader_civilization_summary='现有记录未确认独立的社会接纳、教育或知识文化变化。';
for(const render of ["majorCard(r,'fourth')","compareMajorReading(r,'fourth')"]){
 const result=vm.runInContext(render,ctx);
 assert.equal(result.split('未确认独立变化').length-1,1);
 assert.ok(!result.includes('暂无分项摘要')&&!result.includes('社会接纳、教育或知识文化'));
}
ctx.r.net.first_item_status='APPLICABLE';ctx.r.net.public_scores.first={state:'SCORED',score:40,grade:'E',trial_rating:{kind:'founder_add_on',score:12.34}};
assert.ok(vm.runInContext("majorCard(r,'first')",ctx).includes('净加分 +12.34'));
delete ctx.r.net.reader_military_summary;
assert.ok(!vm.runInContext("majorCard(r,'third')",ctx).includes('创业战争能力旁证'));
''')


def test_impact_dimensions_use_distinct_meanings_and_rank_range_adds_information(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('reader/index.template.html','utf8').split('<script>')[1].split("document.getElementById('home-nav').onclick")[0];
const element={addEventListener(){},classList:{toggle(){}}};
const ctx={URL,document:{getElementById(id){return id==='reader-data'?{textContent:JSON.stringify({records:[],source_availability:{}})}:element}},location:{hostname:'localhost',hash:''},window:{}};
vm.createContext(ctx);runReaderScript(source,ctx);
const labels=['scope','depth_duration','personal_causality','paradigm'].map(key=>{
 ctx.key=key;return vm.runInContext("impactDimensionLabel(key,'A+')",ctx);
});
assert.equal(new Set(labels).size,labels.length,'the same letter has different meanings on different dimensions');
for(const label of labels)assert.ok(label&&!label.includes('A+'));
ctx.n={rank:3,prudent_rank_projection:{best:3,worst:3}};
const before=JSON.stringify(ctx.n);let html=vm.runInContext('netPositionSummary(n)',ctx);
assert.ok(html.includes('当前排名 第 3 名'));
assert.ok(!html.includes('按不同史料解释估算的名次'));
assert.equal(vm.runInContext('rankIfRescored(n)',ctx),'仍为第 3 名');
assert.equal(JSON.stringify(ctx.n),before);
ctx.n.prudent_rank_projection={best:2,worst:5};
html=vm.runInContext('netPositionSummary(n)',ctx);
assert.ok(html.includes('当前排名 第 3 名')&&html.includes('按不同史料解释估算的名次：第 2—5 名'));
assert.ok(!html.includes('还有史料疑点，暂时算不出对名次的影响'));
ctx.n.prudent_rank_projection.coverage_status='QUANTIFIED_PART_ONLY';
assert.ok(vm.runInContext('netPositionSummary(n)',ctx).includes('第 2—5 名（还有史料疑点，暂时算不出对名次的影响）'));
ctx.n.prudent_rank_projection.best=ctx.n.prudent_rank_projection.worst=ctx.n.rank;
assert.ok(vm.runInContext('netPositionSummary(n)',ctx).includes('仍为第 3 名（还有史料疑点，暂时算不出对名次的影响）'));
delete ctx.n.prudent_rank_projection;
assert.equal(vm.runInContext('rankIfRescored(n)',ctx),'暂无测算');
assert.ok(!/审慎位置|规则点位|点估计/.test(html));
''')


def test_person_note_locators_are_local_and_never_pin_scores(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const record={axes:{C5:{typical_pattern:'合成事项：复核改变了一项决定。',axis_grade:'G3'}},net:{total_score:10}};
const block={text:'一段根据明确事件撰写的提要。',evidence:[{path:['axes','C5','typical_pattern'],quote:'复核改变了一项决定'}]};
api.validateBlock(block);
const before=JSON.stringify(record);
assert.equal(api.assessBlock(block,record).status,'current');
assert.equal(JSON.stringify(record),before);
record.axes.C5.axis_grade='G4';record.net.total_score=20;
assert.equal(api.assessBlock(block,record).status,'current','a lawful regrade must not freeze a factual note');
record.axes.C5.typical_pattern='这项材料已撤回。';
record.axes.C1={typical_pattern:'复核改变了一项决定'};
assert.equal(api.assessBlock(block,record).status,'needs_review','same words on another axis are not a valid source');
assert.equal(api.assessBlock(block,{}).status,'needs_review');
for(const path of [['axes','C5','axis_grade'],['net','total_score'],['__proto__','anything'],
 ['impact','constructor','name'],['axes','C5'],['net','reader_governance_summary']])assert.equal(api.validPath(path),false);
assert.equal(api.resolve({},['constructor']),undefined);
''')


def test_person_notes_require_complete_sections_and_plain_prose(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const b=()=>({text:'合成的事实与边界。',evidence:[{path:['impact','public_boundary'],quote:'合成来源'}]});
const payload={schema_id:'reader-person-overviews-v2',records:{'RULER-SYNTHETIC':{
 overview:{outcome:b(),profile:b(),impact:b()}}}};
api.validateNotes(payload);
const withNet=JSON.parse(JSON.stringify(payload));
withNet.records['RULER-SYNTHETIC'].net={third:{text:'北境退敌，远征失利。',evidence:[{path:['net','component_details','strategic',0,'reader_public_a','handover'],quote:'合成来源'}]}};
api.validateNotes(withNet);
withNet.records['RULER-SYNTHETIC'].net.fourth={text:'放免人口，也限制居留。',evidence:[{path:['net','component_details','civilization',0,'reader_public_fourth_a','story'],quote:'合成来源'}]};
api.validateNotes(withNet);
withNet.records['RULER-SYNTHETIC'].net.fourth.evidence[0].path=['impact','public_boundary'];
assert.throws(()=>api.validateNotes(withNet),/own outcome evidence/);
delete withNet.records['RULER-SYNTHETIC'].net.fourth;
withNet.records['RULER-SYNTHETIC'].net.third.evidence[0].path=['net','component_details','military',0,'reader_public_third_c','story'];
assert.throws(()=>api.validateNotes(withNet),/current strategic and cost evidence/);
const copy=JSON.parse(JSON.stringify(payload));delete copy.records['RULER-SYNTHETIC'].overview.impact;
assert.throws(()=>api.validateNotes(copy),/three overview/);
const supplementary={...payload,records:{'HIMPACT-SYNTHETIC':{overview:{impact:b()}}}};
api.validateNotes(supplementary);
supplementary.records['HIMPACT-SYNTHETIC'].overview.impact.evidence[0].path=['axes','C5','typical_pattern'];
assert.throws(()=>api.validateNotes(supplementary),/historical impact evidence/);
for(const extra of ['axes','strength','weight','role','limits']){
 const invalid=JSON.parse(JSON.stringify(payload));invalid.records['RULER-SYNTHETIC'][extra]={};
 assert.throws(()=>api.validateNotes(invalid),/Invalid reading-note sections/);
 assert.throws(()=>api.validateBlock({...b(),[extra]:'自行分类'}),/prose/);
}
assert.throws(()=>api.validateBlock({...b(),evidence:[{...b().evidence[0],strength:'强'}]}),/locator/);
assert.throws(()=>api.validateBlock({...b(),evidence:[]}),/needs evidence/);
assert.throws(()=>api.validateBlock({...b(),text:'<img src=x>'}),/prose/);
assert.throws(()=>api.validateBlock({...b(),text:'使用MI3替代事实。'}),/prose/);
for(const code of ['C5','C1','M1','M2','M4','M5'])assert.throws(()=>api.validateBlock({...b(),text:code+'是内部编号。'}),/prose/);
// Locator quotations remain the unmodified source wording, including internal codes.
api.validateBlock({text:'使用中文名称。',evidence:[{path:['axes','C5','typical_pattern'],quote:'C5原始记录'}]});
assert.throws(()=>api.validateNotes({...payload,schema_id:'unknown'}),/schema/);
''')


def test_person_notes_use_current_sources_without_snapshot_expectations(tmp_path):
    """Check typed sources/identity. A withdrawn anchor marks only its prose stale."""
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs');
const payload=api.validateNotes(JSON.parse(fs.readFileSync('reader/person-reading-notes.json','utf8')));
let current=0,needsReview=0;
for(const file of fs.readdirSync('reader/data/people').filter(file=>file.endsWith('.json'))){
 const record=JSON.parse(fs.readFileSync('reader/data/people/'+file,'utf8')).record;
 const notes=payload.records[record.ruler_id];
 assert.deepEqual(Object.keys(notes?.overview||{}).sort(),
   record.supplementary?['impact']:['impact','outcome','profile'],record.ruler_id);
}
for(const [id,notes] of Object.entries(payload.records)){
 const record=JSON.parse(fs.readFileSync('reader/data/people/'+id+'.json','utf8')).record;
 assert.equal(record.ruler_id,id);
 const before=JSON.stringify(record);
 for(const block of [...Object.values(notes.overview),notes.home_intro]){
  const result=api.assessBlock(block,record);
  assert.equal(result.status,'current',id+': overview reference is stale');
  if(result.status==='current')current++;else needsReview++;
  for(const ref of block.evidence){
   if(ref.path[0]==='net'){
    const item=record.net?.component_details?.[ref.path[2]]?.[ref.path[3]];
    if(item){
     assert.ok(typeof item.source==='string' && /^(docs|config)\//.test(item.source));
     assert.ok(fs.existsSync(item.source.split('#')[0]),'current formal source must exist');
    }
   }
  }
 }
 assert.equal(JSON.stringify(record),before);
}
// Counts are reported, not fixed against a historical editorial batch.
console.log(JSON.stringify({current,needsReview}));
const build=fs.readFileSync('reader/build.py','utf8');
assert.ok(build.includes('"person-reading-notes.js"'));
assert.ok(build.includes('runtime_script_blocks()'));
''')


def test_c5_projection_passes_formal_strength_without_filling_missing_values():
    from copy import deepcopy
    row = {
        "axis_code": "C5", "source_refs": [],
        "counterpattern": {"negative_parent_refs": ["P1", "P2", "P3"]},
        "parent_chains": [
            {"parent_id": "P1", "intensity": "MI2_LIFECYCLE", "direction": "NEGATIVE", "basis": "合成记录甲。"},
            {"parent_id": "P2", "material_intensity": "FUTURE_CODE", "basis": "合成记录乙。"},
            {"parent_id": "P3", "basis": "叙述包含多年、跨阶段甚至MI4，但未裁定强度。"},
        ],
    }
    before = deepcopy(row)
    lookup = axis_projection(row, [])['context_lookup']
    for source in row['parent_chains']:
        projected = lookup[source['parent_id']]
        for key in ('intensity', 'material_intensity', 'direction', 'basis'):
            assert (key in projected) == (key in source)
            if key in source:
                assert projected[key] == source[key]
    assert row == before


def test_representative_projection_passes_existing_formal_fields_without_inference():
    from copy import deepcopy
    row = {
        "axis_code": "C2",
        "source_refs": [],
        "representative_parent_ids": ["P1"],
        "parent_chains": [
            {
                "parent_id": "P1",
                "direction": "MIXED_POSITIVE",
                "intensity": "MI2_LIFECYCLE",
                "attribution": "共享归责，以正式记录为准。",
                "limitations": ["不外推未观察阶段。"],
                "cycle_anchor_refs": ["docs/example.md#L1"],
                "basis": "合成代表情境。",
            }
        ],
    }
    before = deepcopy(row)
    projected = axis_projection(row, [])["representative_contexts"][0]
    source = row["parent_chains"][0]
    for key in ("direction", "intensity", "attribution", "limitations", "cycle_anchor_refs", "basis"):
        assert projected[key] == source[key]
    assert "material_intensity" not in projected
    assert row == before


def test_representative_projection_keeps_authored_lifecycle():
    row = {
        'representative_parent_ids': ['P1'],
        'parent_chains': [{'parent_id': 'P1', 'evidence_title': '受任与反馈',
                           'lifecycle_narrative': '先授实权，后来军情未能上达。',
                           'source_refs': ['docs/synthetic.md']}],
    }
    projected = axis_projection(row, [])['representative_contexts'][0]
    for key in ('evidence_title', 'lifecycle_narrative', 'source_refs'):
        assert projected[key] == row['parent_chains'][0][key]
    assert 'direction' not in projected


def test_talent_reading_merges_only_a_complete_repeated_counterexample():
    from emperor_v4.evaluation.profile_c3_reading import counter_repeated_in_grade

    counter = '原任务负责人卸任，此后职责由他人承接。'
    assert counter_repeated_in_grade(counter, f'本人先有明确授权；但{counter}')
    assert not counter_repeated_in_grade(counter, f'没有证据表明{counter}')
    assert not counter_repeated_in_grade(counter + '偏远地区的后续尚不明确。', counter)


def test_talent_context_uses_authored_items_and_compact_metadata(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('reader/index.template.html','utf8').split('<script>')[1].split("document.getElementById('home-nav').onclick")[0];
const element={addEventListener(){},classList:{toggle(){}}};
const ctx={URL,document:{getElementById(id){return id==='reader-data'?{textContent:JSON.stringify({records:[],source_availability:{}})}:element}},location:{hostname:'localhost',hash:''},window:{}};
vm.createContext(ctx);runReaderScript(source,ctx);
ctx.c={parent_id:'synthetic',evidence_title:'用人经历',direction:'MIXED',evidence_detail:['行政分工：负责人按专业分任。','军事任用：反馈后调整权限。','<script>：必须转义。'],lifecycle_narrative:'完整过程中的额外限制仍需保留。',boundary_review:{c5_excluded:'处罚比例另行判断。'},source_refs:['docs/synthetic.md']};
const original=JSON.stringify(ctx.c);
let html=vm.runInContext("formalContextStory(c,'synthetic',{axisCode:'C3'})",ctx);
assert.equal((html.match(/class="talent-evidence-item"/g)||[]).length,ctx.c.evidence_detail.length);
assert.ok(html.includes('<h5>行政分工</h5>'));
assert.ok(html.includes('负责人按专业分任。'));
assert.ok(html.includes('&lt;script&gt;'));
assert.ok(!html.includes('<script>'));
assert.equal((html.match(/<summary>/g)||[]).length,1);
const footer=html.indexOf('<details class="metadata talent-context-sources">');
assert.ok(footer>html.indexOf('军事任用'));
assert.ok(html.indexOf('正负混合')>footer);
assert.ok(html.indexOf('处罚比例另行判断。')>footer);
assert.ok(html.includes(ctx.c.lifecycle_narrative));
assert.ok(html.includes('项目依据'));
assert.equal(JSON.stringify(ctx.c),original);
delete ctx.c.evidence_detail;
html=vm.runInContext("formalContextStory(c,'synthetic',{axisCode:'C3'})",ctx);
assert.ok(html.includes(ctx.c.lifecycle_narrative));
''')


def test_talent_layout_preserves_all_current_cases_and_keeps_metadata_secondary(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const template=fs.readFileSync('reader/index.template.html','utf8');
const source=template.split('<script>')[1].split("document.getElementById('home-nav').onclick")[0];
const artifact=fs.readFileSync('reader/index.html','utf8');
const data=JSON.parse(artifact.match(/<script[^>]*id="reader-data"[^>]*>([\s\S]*?)<\/script>/)[1]);
const element={addEventListener(){},classList:{toggle(){}}};
const ctx={URL,document:{getElementById(id){return id==='reader-data'?{textContent:JSON.stringify(data)}:element}},location:{hostname:'localhost',hash:''},window:{}};
vm.createContext(ctx);runReaderScript(source,ctx);
for(const record of data.records.filter(r=>!r.supplementary)){
 const r=JSON.parse(fs.readFileSync('reader/data/people/'+record.ruler_id+'.json','utf8')).record;
 for(const c of r.axes.C3.representative_contexts||[]){
  ctx.c=c;
  ctx.processStart=r.axes.C3.reader_process_starts?.[c.parent_id];
  const html=vm.runInContext("formalContextStory(c,c.parent_id,{axisCode:'C3',processStart})",ctx);
  const footer=html.indexOf('<details class="metadata talent-context-sources">');
  assert.ok(footer>=0,record.ruler_id);
  if(Number.isInteger(ctx.processStart)){
   const remaining=Array.from(c.lifecycle_narrative).slice(ctx.processStart).join('').trim();
   assert.equal(html.includes('补充过程说明'),Boolean(remaining),c.parent_id);
  }
  assert.ok(!html.slice(0,footer).includes('context-direction'),record.ruler_id);
  assert.equal((html.match(/class="talent-evidence-item"/g)||[]).length,(c.evidence_detail||[]).length,record.ruler_id);
  const plain=html.replace(/<[^>]*>/g,'');
  for(const item of c.evidence_detail||[]){
   ctx.item=item;
   const body=vm.runInContext("(()=>{const t=profilePublicPattern(item),i=t.indexOf('：');return esc(i>0&&i<=48?t.slice(i+1):t)})()",ctx);
   assert.ok(plain.includes(body),record.ruler_id+': missing authored evidence');
  }
 }
 ctx.r=r;
 const axis=vm.runInContext("axisEvidence(r,'C3')",ctx);
 if(r.axes.C3.counterpattern){
  const judgment=axis.indexOf('<details class="metadata adjudication">');
  assert.ok(judgment>=0,record.ruler_id);
  assert.ok(!axis.slice(0,judgment).includes('<div class="label">反例与限制</div>'),record.ruler_id);
 }
}
''')


def test_power_position_guide_requires_an_exact_matching_convention():
    from emperor_v4.evaluation.profile_c5_reading import uses_shared_position_guide

    generic = '按逐案覆盖、复发强度、程序与反馈后收束综合定位为C档中位。'
    row = {'axis_grade': 'G2', 'position': 'MID', 'position_basis': generic}
    assert uses_shared_position_guide(row)
    assert not uses_shared_position_guide({**row, 'position': 'HIGH'})
    assert not uses_shared_position_guide({**row, 'position_basis': generic + '后期未再出现同类处分。'})


def test_power_style_cases_are_readable_without_an_extra_disclosure(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('reader/index.template.html','utf8').split('<script>')[1].split("document.getElementById('home-nav').onclick")[0];
const artifact=fs.readFileSync('reader/index.html','utf8');
const data=JSON.parse(artifact.match(/<script[^>]*id="reader-data"[^>]*>([\s\S]*?)<\/script>/)[1]);
const element={addEventListener(){},classList:{toggle(){}}};
const ctx={URL,document:{getElementById(id){return id==='reader-data'?{textContent:JSON.stringify(data)}:element}},location:{hostname:'localhost',hash:''},window:{}};
vm.createContext(ctx);runReaderScript(source,ctx);
const help=vm.runInContext("gradeHelp('profile')",ctx);
assert.ok(data.c5_position_guide&&help.includes(data.c5_position_guide));
for(const entry of data.records.filter(r=>!r.supplementary)){
 ctx.r=JSON.parse(fs.readFileSync('reader/data/people/'+entry.ruler_id+'.json','utf8')).record;
 const before=JSON.stringify(ctx.r);
 const html=vm.runInContext("axisEvidence(r,'C5')",ctx);
 const a=ctx.r.axes.C5;
 ctx.a=a;
 const position=a.uses_shared_position_guide?'':vm.runInContext("profileDistinctPositionBasis(a.position_basis,a.typical_pattern,a.grade_basis)",ctx);
 assert.equal(html.includes('<div class="label">档内定位</div>'),Boolean(position),entry.ruler_id);
 const points=a.public_evidence_points;
 assert.equal((html.match(/class="power-evidence-case"/g)||[]).length,points.length,entry.ruler_id);
 assert.ok(!html.includes('<details class="public-evidence-points">'),entry.ruler_id);
 const footer=html.indexOf('<details class="metadata power-context-index">');
 assert.ok(footer>html.indexOf('power-evidence-points'),entry.ruler_id);
 const readable=html.slice(0,footer).replace(/<[^>]*>/g,'');
 for(const point of points){
  ctx.title=point.title;
  assert.ok(readable.includes(vm.runInContext('esc(profilePublicPattern(title))',ctx)),entry.ruler_id);
  for(const detail of point.details){
   ctx.detail=detail;
   assert.ok(readable.includes(vm.runInContext('esc(profilePublicPattern(detail))',ctx)),entry.ruler_id);
  }
 }
 assert.equal(JSON.stringify(ctx.r),before);
}
''')


@pytest.mark.parametrize('axis', ['C1', 'C2', 'C3', 'C4', 'M2', 'M4', 'M5'])
def test_formal_context_process_matches_current_source_for_entire_axis(axis):
    import json
    import yaml
    from reader.build import ROOT, FORMAL_CONTEXT_FIELDS, LEARNING_CONTEXT_FIELDS, DESIGN_CONTEXT_FIELDS, DIPLOMATIC_CONTEXT_FIELDS, load_json
    from emperor_v4.evaluation.profile_m5 import uses_shared_scope
    from emperor_v4.evaluation.profile_parent_schema import representative_parent_chains

    project = yaml.safe_load((ROOT / 'config/project.yml').read_text(encoding='utf-8'))
    spec = project['profile_assessment']['settled_axes'][axis]
    for row in load_json(ROOT / spec['json'])['records']:
        projected = axis_projection(row, [])
        context_fields = FORMAL_CONTEXT_FIELDS + (LEARNING_CONTEXT_FIELDS if axis == 'C2' else []) + (DESIGN_CONTEXT_FIELDS if axis == 'C4' else []) + (DIPLOMATIC_CONTEXT_FIELDS if axis == 'M2' else [])
        if axis == 'C1':
            context_fields += ['secondary_projection_reason']
        contexts = row['parent_chains'] if axis in {'C4', 'M2'} else representative_parent_chains(row)
        expected = []
        for context in contexts:
            public = {key: context[key] for key in context_fields if key in context}
            if axis == 'M5':
                public['secondary_projection_reason'] = context['secondary_projection_reason']
                if uses_shared_scope(context):
                    public['uses_m5_scope_guide'] = True
            reviews = context.get('source_review')
            if isinstance(reviews, list):
                structured = [review for review in reviews if isinstance(review, dict)]
                if structured or 'source_review' in public:
                    public['source_review'] = structured
            expected.append(public)
        assert projected['representative_contexts'] == expected, row['ruler_id']
        record = json.loads((ROOT / 'reader/data/people' / (row['ruler_id'] + '.json')).read_text(encoding='utf-8'))['record']
        assert record['axes'][axis]['representative_contexts'] == expected, row['ruler_id']
        for context in expected:
            if axis == 'C2':
                assert context.get('basis') and context.get('lifecycle_review'), (row['ruler_id'], context['parent_id'])
            elif axis == 'C3':
                assert context.get('lifecycle_narrative'), (row['ruler_id'], context['parent_id'])
            elif axis == 'M4':
                assert context.get('coalition_task') and context.get('exit_result'), (row['ruler_id'], context['parent_id'])
            elif axis == 'M5':
                assert context.get('process_narrative'), (row['ruler_id'], context['parent_id'])
            elif axis == 'C4':
                assert context.get('mechanism'), (row['ruler_id'], context['parent_id'])
            else:
                assert context.get('cycle_basis'), (row['ruler_id'], context['parent_id'])


def test_strategy_context_preserves_process_and_separates_non_scoring_material(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('reader/index.template.html','utf8').split('<script>')[1].split("document.getElementById('home-nav').onclick")[0];
const element={addEventListener(){},classList:{toggle(){}}};
const ctx={URL,document:{getElementById(id){return id==='reader-data'?{textContent:JSON.stringify({records:[],source_availability:{}})}:element}},location:{hostname:'localhost',hash:''},window:{}};
vm.createContext(ctx);runReaderScript(source,ctx);
ctx.c={parent_id:'positive',direction:'POSITIVE',consumption_status:'SCORING_PARENT',evidence_title:'选择 <与> 反馈',cycle_basis:'先确定可执行目标。\n\n反馈到达后收缩投入。',secondary_projection_reason:'此处采用本人对边境目标的调整。',boundary_review:{归责:'执行由臣下承担。'},source_refs:['docs/synthetic.md']};
const before=JSON.stringify(ctx.c);
let html=vm.runInContext("formalContextStory(c,c.parent_id,{axisCode:'C1'})",ctx);
assert.ok(html.includes('<h4 class="public-context-title">选择 &lt;与&gt; 反馈</h4>'));
const footer=html.indexOf('<details class="metadata strategy-context-sources">');
for(const sentence of ['先确定可执行目标。','反馈到达后收缩投入。'])assert.ok(html.indexOf(sentence)<footer);
assert.ok(html.indexOf('context-direction')>footer);
assert.ok(html.indexOf('计分情境')>footer);
assert.ok(html.indexOf('执行由臣下承担。')>footer);
assert.ok(html.indexOf('此处采用本人对边境目标的调整。')>footer);
assert.ok(html.includes('项目依据'));
assert.equal(JSON.stringify(ctx.c),before);
ctx.a={counterpattern:{positive_parent_refs:['positive'],counter_parent_refs:[]},context_lookup:{positive:ctx.c},representative_contexts:[ctx.c,{parent_id:'boundary',consumption_status:'BACKGROUND_VALIDATION',direction:'LIMITATION',cycle_basis:'此事有共享归责，不能认定独立周期。'}]};
html=vm.runInContext("contexts(a,true,'C1')",ctx);
const boundary=html.indexOf('<details class="metadata strategy-boundary-contexts">');
assert.ok(boundary>0);
assert.ok(html.indexOf('此事有共享归责')>boundary);
assert.equal((html.match(/先确定可执行目标/g)||[]).length,1);
assert.ok(!html.slice(0,boundary).includes('此事有共享归责'));
ctx.a.representative_contexts.push({parent_id:'additional',consumption_status:'SCORING_PARENT',direction:'POSITIVE',cycle_basis:'另一计分过程仍须显示。'});
html=vm.runInContext("contexts(a,true,'C1')",ctx);
assert.ok(html.includes('其他计分代表情境'));
assert.ok(html.indexOf('另一计分过程')<html.indexOf('strategy-boundary-contexts'));
''')


def test_strategy_layout_keeps_every_current_representative_process(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const template=fs.readFileSync('reader/index.template.html','utf8');
const source=template.split('<script>')[1].split("document.getElementById('home-nav').onclick")[0];
const artifact=fs.readFileSync('reader/index.html','utf8');
const data=JSON.parse(artifact.match(/<script[^>]*id="reader-data"[^>]*>([\s\S]*?)<\/script>/)[1]);
const element={addEventListener(){},classList:{toggle(){}}};
const ctx={URL,document:{getElementById(id){return id==='reader-data'?{textContent:JSON.stringify(data)}:element}},location:{hostname:'localhost',hash:''},window:{}};
vm.createContext(ctx);runReaderScript(source,ctx);
for(const entry of data.records.filter(r=>!r.supplementary)){
 const record=JSON.parse(fs.readFileSync('reader/data/people/'+entry.ruler_id+'.json','utf8')).record;
 ctx.a=record.axes.C1;
 const before=JSON.stringify(ctx.a);
 const html=vm.runInContext("contexts(a,true,'C1')",ctx);
 for(const c of ctx.a.representative_contexts||[]){
  assert.ok(!html.includes('情境记录编号：'+c.parent_id),entry.ruler_id+': '+c.parent_id);
  ctx.c=c;
  const own=vm.runInContext("formalContextStory(c,c.parent_id,{axisCode:'C1'})",ctx);
  const footer=own.indexOf('<details class="metadata strategy-context-sources">');
  assert.ok(footer>=0,entry.ruler_id);
  const plain=own.slice(0,footer).replace(/<[^>]*>/g,'');
  for(const sentence of c.cycle_basis.split(/[。；\n]/).filter(s=>s.trim())){
   ctx.s=sentence.trim();
   const expected=vm.runInContext('esc(profilePublicPattern(s))',ctx);
   assert.ok(plain.includes(expected),entry.ruler_id+': missing '+c.parent_id+': '+expected);
  }
 }
 assert.equal(JSON.stringify(ctx.a),before);
}
''')


def test_organization_context_uses_authored_sections_and_compact_metadata(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('reader/index.template.html','utf8').split('<script>')[1].split("document.getElementById('home-nav').onclick")[0];
const element={addEventListener(){},classList:{toggle(){}}};
const ctx={URL,document:{getElementById(id){return id==='reader-data'?{textContent:JSON.stringify({records:[],source_availability:{}})}:element}},location:{hostname:'localhost',hash:''},window:{}};
vm.createContext(ctx);runReaderScript(source,ctx);
ctx.c={parent_id:'synthetic-organization',title:'运输 <与> 前线',process_narrative:'任务分解：运输与前线分别负责。\n故障后重配权限，后续恢复交付。',attribution_basis:'方案由专业人员提出，本人实际授权。',secondary_projection_reason:'不把战果直接计入组织能力。',source_refs:['docs/synthetic.md']};
const before=JSON.stringify(ctx.c);
const html=vm.runInContext("formalContextStory(c,c.parent_id,{axisCode:'M5'})",ctx);
assert.ok(html.includes('<h4 class="public-context-title">运输 &lt;与&gt; 前线</h4>'));
assert.ok(html.includes('<h5>任务分解</h5>'));
assert.ok(html.includes('运输与前线分别负责。'));
assert.ok(html.includes('故障后重配权限，后续恢复交付。'));
const footer=html.indexOf('<details class="metadata organization-context-sources">');
assert.ok(footer>html.indexOf('后续恢复交付'));
assert.ok(html.indexOf(ctx.c.attribution_basis)>footer);
assert.ok(html.indexOf(ctx.c.secondary_projection_reason)>footer);
assert.ok(!html.includes('context-direction'));
assert.equal(JSON.stringify(ctx.c),before);
''')


def test_organization_layout_preserves_current_processes_and_separates_counter_summary(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const template=fs.readFileSync('reader/index.template.html','utf8');
const source=template.split('<script>')[1].split("document.getElementById('home-nav').onclick")[0];
const artifact=fs.readFileSync('reader/index.html','utf8');
const data=JSON.parse(artifact.match(/<script[^>]*id="reader-data"[^>]*>([\s\S]*?)<\/script>/)[1]);
const element={addEventListener(){},classList:{toggle(){}}};
const ctx={URL,document:{getElementById(id){return id==='reader-data'?{textContent:JSON.stringify(data)}:element}},location:{hostname:'localhost',hash:''},window:{}};
vm.createContext(ctx);runReaderScript(source,ctx);
const normalize=s=>s.replace(/[\s：]/g,'');
for(const entry of data.records.filter(r=>!r.supplementary)){
 ctx.r=JSON.parse(fs.readFileSync('reader/data/people/'+entry.ruler_id+'.json','utf8')).record;
 const a=ctx.r.axes.M5,before=JSON.stringify(a);
 const axis=vm.runInContext("axisEvidence(r,'M5')",ctx);
 assert.equal((axis.match(/class="context-story formal-context-story organization-context-story"/g)||[]).length,a.representative_contexts.length,entry.ruler_id);
 const judgment=axis.indexOf('<details class="metadata adjudication">');
 assert.ok(judgment>0,entry.ruler_id);
 assert.ok(axis.indexOf('<div class="label">反例与判断边界</div>')>judgment,entry.ruler_id);
 for(const c of a.representative_contexts){
  ctx.c=c;
  const html=vm.runInContext("formalContextStory(c,c.parent_id,{axisCode:'M5'})",ctx);
  const footer=html.indexOf('<details class="metadata organization-context-sources">');
  assert.ok(footer>=0,entry.ruler_id);
  const plain=normalize(html.slice(0,footer).replace(/<[^>]*>/g,''));
  for(const line of c.process_narrative.split(/\n+/).filter(s=>s.trim())){
   ctx.line=line.trim();
   assert.ok(plain.includes(normalize(vm.runInContext('esc(profilePublicPattern(line))',ctx))),entry.ruler_id+': '+c.parent_id);
  }
  if(!c.direction)assert.ok(!html.includes('context-direction'),entry.ruler_id);
 }
 assert.equal(JSON.stringify(a),before);
}
''')


def test_coalition_context_renders_complete_formal_process_and_limits(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('reader/index.template.html','utf8').split('<script>')[1].split("document.getElementById('home-nav').onclick")[0];
const data=JSON.parse(fs.readFileSync('reader/index.html','utf8').match(/<script[^>]*id="reader-data"[^>]*>([\s\S]*?)<\/script>/)[1]);
const element={addEventListener(){},classList:{toggle(){}}};
const ctx={URL,document:{getElementById(id){return id==='reader-data'?{textContent:JSON.stringify(data)}:element}},location:{hostname:'localhost',hash:''},window:{}};
vm.createContext(ctx);runReaderScript(source,ctx);
const fields=['coalition_task','group_structure','interests_and_security_expectations','personal_choice','status_and_resource_configuration','political_credit_and_delivery','feedback_and_conflict_handling','exit_result','counterevidence','lifecycle_reasoning'];
ctx.c={parent_id:'synthetic',direction:'MIXED',source_refs:['docs/synthetic.md'],boundary_review:{c3:'集团合作不代替个人识别判断。'}};
for(const key of fields)ctx.c[key]=key+'：<合成> & 正式原文。';
const before=JSON.stringify(ctx.c);
let html=vm.runInContext("formalContextStory(c,'synthetic')",ctx);
for(const key of fields)assert.ok(html.includes(key+'：&lt;合成&gt; &amp; 正式原文。'),key);
assert.ok(html.includes(ctx.c.boundary_review.c3));
assert.ok(html.includes('该情境的来源'));
assert.ok(!html.includes('未提供可展示的过程正文'));
assert.equal(JSON.stringify(ctx.c),before);
ctx.c={parent_id:'empty',direction:'POSITIVE'};
html=vm.runInContext("formalContextStory(c,'empty')",ctx);
assert.ok(html.includes('未提供可展示的过程正文'));
// Empty optional reasoning does not suppress an otherwise complete process.
ctx.c={coalition_task:'共同承担任务。',exit_result:'合作终止。',lifecycle_reasoning:''};
html=vm.runInContext("formalContextStory(c)",ctx);
assert.ok(html.includes(ctx.c.coalition_task)&&html.includes(ctx.c.exit_result));
assert.ok(!html.includes('完整过程的判断依据'));
// Every published coalition field, including counterevidence, reaches the same
// renderer used by person and comparison views. No historical counts are fixed.
const guide=data.m4_scope_guide;
for(const file of fs.readdirSync('reader/data/people').filter(f=>f.startsWith('RULER-')&&f.endsWith('.json'))){
 const r=JSON.parse(fs.readFileSync('reader/data/people/'+file,'utf8')).record;
 const a=r.axes?.M4;if(!a)continue;
 ctx.r=r;
 const axis=vm.runInContext("axisEvidence(r,'M4')",ctx);
 const shared=a.representative_contexts.some(c=>Object.entries(c.boundary_review).some(([key,value])=>guide.common[key]===value));
 assert.equal(axis.split('class="metadata m4-scope-guide"').length-1,shared?1:0,file);
 if(shared)assert.ok(axis.includes(guide.text),file);
 for(const c of a.representative_contexts||[]){
  ctx.c=c;html=vm.runInContext("formalContextStory(c,c.parent_id,{axisCode:'M4'})",ctx);
  for(const key of fields)if(c[key]){
   ctx.value=c[key];
   const expected=key==='coalition_task'?vm.runInContext('esc(profilePublicPattern(value))',ctx):vm.runInContext('powerProse(value)',ctx);
   assert.ok(html.includes(expected),file+': '+c.parent_id+': '+key);
  }
  const metadata=html.slice(html.indexOf('coalition-context-sources'));
  for(const [key,value] of Object.entries(c.boundary_review)){
   ctx.value=value;
   assert.equal(metadata.includes(vm.runInContext('prose(value)',ctx)),guide.common[key]!==value,file+': '+c.parent_id+': '+key);
  }
 }
}
''')


def test_coalition_prose_keeps_position_and_places_metadata_after_process(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('reader/index.template.html','utf8').split('<script>')[1].split("document.getElementById('home-nav').onclick")[0];
const element={addEventListener(){},classList:{toggle(){}}};
const ctx={URL,document:{getElementById(id){return id==='reader-data'?{textContent:JSON.stringify({records:[],source_availability:{}})}:element}},location:{hostname:'localhost',hash:''},window:{}};
vm.createContext(ctx);runReaderScript(source,ctx);
// In prose, a comparison must retain its position; badges use grade() separately.
for(let g=0;g<=5;g++)for(const [p,label] of [['LOW','低位'],['MID','中位'],['HIGH','高位']]){
 ctx.input=`尚不足以支持G${g}-${p}。`;
 assert.ok(vm.runInContext('profilePublicPattern(input)',ctx).includes('档'+label));
}
ctx.c={parent_id:'synthetic',coalition_task:'重组 <旧集团>',group_structure:'旧臣与新核心。',personal_choice:'保留参与并分配权限。',exit_result:'合作延续。',counterevidence:'交接尚缺验证。',direction:'MIXED',material_intensity:'MI2',source_refs:['docs/synthetic.md'],boundary_review:{c3:'此处只评价集团合作。'}};
const before=JSON.stringify(ctx.c);
let html=vm.runInContext("formalContextStory(c,c.parent_id,{axisCode:'M4'})",ctx);
const footer=html.indexOf('<details class="metadata coalition-context-sources">');
assert.ok(html.includes('<h4 class="public-context-title">重组 &lt;旧集团&gt;</h4>'));
assert.equal((html.match(/重组 &lt;旧集团&gt;/g)||[]).length,1);
for(const text of ['旧臣与新核心。','保留参与并分配权限。','合作延续。','交接尚缺验证。'])assert.ok(html.indexOf(text)<footer);
for(const text of ['context-direction','此处只评价集团合作。','项目依据'])assert.ok(html.indexOf(text)>footer);
assert.equal(JSON.stringify(ctx.c),before);
''')


def test_coalition_markdown_preserves_structured_process_and_boundary():
    from emperor_v4.evaluation.profile_markdown import _parent_lines
    from emperor_v4.evaluation.profile_m4_reading import SCOPE_GUIDE

    parent = dict(parent_id='synthetic', coalition_task='处理旧新集团合作。',
                  group_structure='两类集团。', personal_choice='保留并重配。',
                  exit_result='延续至交接。', counterevidence='局部冲突仍存。',
                  lifecycle_reasoning='经过反馈后恢复。',
                  boundary_review={'c3': '不替代个人用人评价。'}, source_refs=['docs/synthetic.md'])
    text = '\n'.join(_parent_lines(parent))
    for key in ('coalition_task', 'group_structure', 'personal_choice', 'exit_result', 'counterevidence', 'lifecycle_reasoning'):
        assert parent[key] in text
    assert parent['boundary_review']['c3'] in text
    assert '项目依据' in text
    assert parent['source_refs'][0] not in text
    common = SCOPE_GUIDE['common']
    near_match = common['c3'] + '此案的授权只限京城。'
    parent['boundary_review'] = {'m2': common['m2'], 'c3': near_match}
    text = '\n'.join(_parent_lines(parent, shared_coalition_boundaries=common))
    assert common['m2'] not in text and near_match in text


def test_learning_context_preserves_process_boundaries_and_non_scoring_material(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('reader/index.template.html','utf8').split('<script>')[1].split("document.getElementById('home-nav').onclick")[0];
const artifact=fs.readFileSync('reader/index.html','utf8');
const data=JSON.parse(artifact.match(/<script[^>]*id="reader-data"[^>]*>([\s\S]*?)<\/script>/)[1]);
const element={addEventListener(){},classList:{toggle(){}}};
const ctx={URL,document:{getElementById(id){return id==='reader-data'?{textContent:JSON.stringify(data)}:element}},location:{hostname:'localhost',hash:''},window:{}};
vm.createContext(ctx);runReaderScript(source,ctx);
ctx.c={parent_id:'synthetic',cycle_type:'TRUTH_ACQUISITION',direction:'POSITIVE',basis:'先比较两份矛盾报告。\n\n后来根据实测改变处置。',lifecycle_review:'先比较两份矛盾报告。\n\n后来根据实测改变处置。',secondary_projection_reason:'这里不评价处罚比例。',cycle_anchor_refs:['docs/synthetic.md']};
const before=JSON.stringify(ctx.c);
let html=vm.runInContext("formalContextStory(c,c.parent_id,{axisCode:'C2'})",ctx);
const footer=html.indexOf('<details class="metadata learning-context-sources">');
for(const sentence of ['先比较两份矛盾报告。','后来根据实测改变处置。']){
 assert.ok(html.indexOf(sentence)<footer);
 assert.equal((html.split(sentence).length-1),1);
}
assert.ok(html.indexOf('这里不评价处罚比例。')>footer);
assert.ok(html.indexOf('项目依据')>footer);
assert.equal(JSON.stringify(ctx.c),before);
ctx.a={axis_evidence_level:'E1',evidence_floor_review:{basis:'当前只观察到局部核验。',reopen_condition:'需补本人理解与后续验证。'},non_scoring_observations:[{basis:'另一事只有结果。',reason:'本人更新尚未证实。',source_refs:['docs/boundary.md']}]};
const floor=vm.runInContext("axisEvidenceScope(a,'C2')",ctx);
assert.ok(floor.modeLabel.includes('证据下限'));
assert.ok(floor.detail.includes(ctx.a.evidence_floor_review.reopen_condition));
html=vm.runInContext('learningNonScoring(a)',ctx);
for(const text of ['不计分材料','另一事只有结果。','本人更新尚未证实。'])assert.ok(html.includes(text));
assert.ok(!html.includes('docs/boundary.md'));
// Cover every currently published learning process without fixing counts or grades.
const guide=data.c2_scope_guide;
for(const file of fs.readdirSync('reader/data/people').filter(f=>f.startsWith('RULER-')&&f.endsWith('.json'))){
 const record=JSON.parse(fs.readFileSync('reader/data/people/'+file,'utf8')).record;
 const a=record.axes?.C2;if(!a)continue;
 ctx.r=record;
 const axis=vm.runInContext("axisEvidence(r,'C2')",ctx);
 const shared=a.representative_contexts.some(c=>guide.reason_texts.includes(c.secondary_projection_reason));
 const notes=a.limitations.filter(value=>Object.hasOwn(guide.coverage,value));
 assert.equal(axis.split('class="metadata c2-scope-guide"').length-1,shared||notes.length?1:0,file);
 for(const value of notes){
  const note=guide.coverage[value];
  assert.ok(note.label.startsWith(a.axis_evidence_level),file+': coverage guidance must match evidence level');
  assert.ok(axis.includes(note.text),file);
 }
 for(const c of a.representative_contexts||[]){
  ctx.c=c;ctx.value=c.basis;
  html=vm.runInContext("formalContextStory(c,c.parent_id,{axisCode:'C2'})",ctx);
  assert.ok(html.includes(vm.runInContext('powerProse(value)',ctx)),file+': '+c.parent_id);
  if(c.secondary_projection_reason){
   const scope=vm.runInContext('powerProse(c.secondary_projection_reason)',ctx);
   assert.equal(html.includes(scope),!guide.reason_texts.includes(c.secondary_projection_reason),file+': '+c.parent_id);
  }
 }
 ctx.a=a;
 html=vm.runInContext('learningNonScoring(a)',ctx);
 for(const item of a.non_scoring_observations||[]){
  ctx.value=item.reason;assert.ok(html.includes(vm.runInContext('powerProse(value)',ctx)));
 }
}
''')


def test_learning_markdown_keeps_current_reason_process_and_non_scoring_limits():
    import yaml
    from reader.build import ROOT, load_json
    from emperor_v4.evaluation.profile_c2_reading import SCOPE_GUIDE
    from emperor_v4.evaluation.profile_markdown import render_profile_markdown

    project = yaml.safe_load((ROOT / 'config/project.yml').read_text(encoding='utf-8'))
    spec = project['profile_assessment']['settled_axes']['C2']
    data = load_json(ROOT / spec['json'])
    text = render_profile_markdown(data)
    assert text.count('id="c2-scope-guide"') == 1
    assert all(f'- 跨轴投影边界：{reason}' not in text for reason in SCOPE_GUIDE['reason_texts'])
    for row in data['records']:
        assert row['typical_pattern'] in text
        assert row['grade_basis'] in text
        assert row['position_basis'] in text
        for parent in row['parent_chains']:
            assert parent['basis'] in text
            assert parent['lifecycle_review'] in text
            reason = parent.get('secondary_projection_reason')
            if reason and reason not in SCOPE_GUIDE['reason_texts']:
                assert f'- 跨轴投影边界：{reason}' in text
            for review in parent.get('source_review', []):
                assert review['source_url'] in text
                assert review['limitation'] in text
        for observation in row.get('non_scoring_observations', []):
            assert observation['reason'] in text


def test_overview_reference_report_tracks_projection_changes():
    from reader.build import person_note_reference_issues
    records = [{'ruler_id': 'synthetic', 'net': {'component_details': {
        'finance': [{'reader_public_c': {'public_story': '民生逐步恢复。'}}]}}}]
    path = ['net', 'component_details', 'finance', 0, 'reader_public_c', 'public_story']
    block = {'text': '民生有所恢复。', 'evidence': [{'path': path, 'quote': '逐步恢复'}]}
    notes = {'records': {'synthetic': {'overview': {key: dict(block) for key in ('outcome', 'profile', 'impact')}}}}
    assert not person_note_reference_issues(records, notes)
    records[0]['net']['component_details']['finance'][0]['reader_public_c']['public_story'] = '材料已撤回。'
    assert person_note_reference_issues(records, notes) == [('synthetic', key, path) for key in ('outcome', 'profile', 'impact')]
    path[3] = 5
    assert person_note_reference_issues(records, notes)


def test_home_intro_requires_current_evidence_and_respects_supplementary_scope():
    from copy import deepcopy
    from reader.build import person_note_reference_issues, record_summary

    record = {'ruler_id': 'synthetic', 'supplementary': True,
              'impact': {'public_total_basis': '合成政权迁都，后继沿用。'}, 'axes': {}, 'net': None}
    block = {'text': '迁都后由继任者沿用。', 'evidence': [
        {'path': ['impact', 'public_total_basis'], 'quote': '迁都，后继沿用'}]}
    notes = {'records': {'synthetic': {'overview': {'impact': deepcopy(block)}}}}
    assert ('synthetic', 'home_intro', []) in person_note_reference_issues(
        [record], notes, require_home_intro=True)
    notes['records']['synthetic']['home_intro'] = deepcopy(block)
    assert not person_note_reference_issues([record], notes, require_home_intro=True)
    record['reader_home_intro'] = block['text']
    assert record_summary(record)['reader_home_intro'] == block['text']
    notes['records']['synthetic']['home_intro']['evidence'][0]['quote'] = '已撤回的材料'
    assert ('synthetic', 'home_intro', ['impact', 'public_total_basis']) in person_note_reference_issues(
        [record], notes, require_home_intro=True)
    record['net'] = {'basis': '迁都，后继沿用'}
    notes['records']['synthetic']['home_intro']['evidence'] = [
        {'path': ['net', 'basis'], 'quote': '迁都，后继沿用'}]
    assert ('synthetic', 'home_intro', ['net', 'basis']) in person_note_reference_issues(
        [record], notes, require_home_intro=True)


def test_axis_grade_explanation_is_visible_before_nested_evidence_for_current_pool(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const template=fs.readFileSync('reader/index.template.html','utf8');
const source=template.split('<script>')[1].split("document.getElementById('home-nav').onclick")[0];
const artifact=fs.readFileSync('reader/index.html','utf8');
const data=JSON.parse(artifact.match(/<script[^>]*id="reader-data"[^>]*>([\s\S]*?)<\/script>/)[1]);
const element={addEventListener(){},classList:{toggle(){}}};
const ctx={URL,document:{getElementById(id){return id==='reader-data'?{textContent:JSON.stringify(data)}:element}},location:{hostname:'localhost',hash:''},window:{}};
vm.createContext(ctx);runReaderScript(source,ctx);
ctx.primary='局部任务中曾经授予负责人真实的执行权限，并取得阶段性交付。';
ctx.basis='整体仍反复出现信息受阻与责任失配，局部成功不足以改变全期判断。'+ctx.primary;
assert.equal(vm.runInContext('profileDistinctGradeBasis(primary,primary)',ctx),'');
assert.ok(vm.runInContext('profileDistinctGradeBasis(basis,primary)',ctx),'unique prefix must survive repeated factual ending');
assert.equal(vm.runInContext('powerGradeBasisCoversPattern("臣子坚持按律量刑；皇帝接受。另一案中，进谏者获免。", "臣子坚持按律量刑；皇帝接受。")',ctx),true);
assert.equal(vm.runInContext('powerGradeBasisCoversPattern("臣子坚持按律量刑；皇帝拒绝。", "臣子坚持按律量刑；皇帝接受。")',ctx),false);
ctx.r={ruler_id:'synthetic',axes:{M5:{axis_grade:'G1',position:'MID',typical_pattern:ctx.primary,grade_basis:ctx.basis,position_basis:'仍有正常负责人继续工作。',limitations:['只限已观察任务。'],source_refs:[]}}};
ctx.code='M5';
const original=JSON.stringify(ctx.r);
for(const suffix of ['', '-compare-0']){
 ctx.suffix=suffix;
 const html=vm.runInContext('axisEvidence(r,code,suffix)',ctx);
 const at=html.indexOf('<section class="axis-grade-explanation">');
 const further=html.indexOf('<details class="axis-further-check">');
 assert.ok(at>=0&&at<further,'grade reason must precede further evidence');
 assert.ok(html.indexOf(vm.runInContext('prose(profilePublicPattern(basis))',ctx))<further);
 assert.ok(html.includes(ctx.r.axes.M5.position_basis));
}
assert.equal(JSON.stringify(ctx.r),original);
for(const state of ['EVIDENCE_INSUFFICIENT_CLOSED','REASSESSMENT_REQUIRED']){
 ctx.r.axes.M5.adjudication_state=state;
 const html=vm.runInContext('axisEvidence(r,code)',ctx);
 assert.ok(html.includes('<div class="label">当前状态的依据</div>'));
 assert.ok(!html.includes('<div class="label">当前等级的整体依据</div>'));
}
delete ctx.r.axes.M5.adjudication_state;
ctx.r.axes.M5.grade_basis=ctx.primary;
assert.ok(!vm.runInContext('axisEvidence(r,code)',ctx).includes('axis-grade-explanation'));
delete ctx.r.axes.M5.grade_basis;
assert.ok(!vm.runInContext('axisEvidence(r,code)',ctx).includes('axis-grade-explanation'));
let checked=0;
for(const file of fs.readdirSync('reader/data/people').filter(f=>f.startsWith('RULER-')&&f.endsWith('.json'))){
 ctx.r=JSON.parse(fs.readFileSync('reader/data/people/'+file,'utf8')).record;
 if(!ctx.r.axes)continue;
 const before=JSON.stringify(ctx.r);
 for(const [code,a] of Object.entries(ctx.r.axes)){
  if(code==='M1'&&a.public_reading)continue;
  ctx.code=code;ctx.a=a;
  const combined=vm.runInContext("code==='C5'&&a.public_evidence_points?.length>0&&powerGradeBasisCoversPattern(a.grade_basis,a.typical_pattern||a.not_applicable_reason||'')",ctx);
  const authored=ctx.r.reader_profile_grade_reasons?.[code];
  const expected=authored||(combined?a.grade_basis:vm.runInContext("profileDistinctGradeBasis(a.grade_basis,a.typical_pattern||a.not_applicable_reason||'')",ctx));
  for(const suffix of ['', '-compare-0']){
   ctx.suffix=suffix;
   const html=vm.runInContext('axisEvidence(r,code,suffix)',ctx);
   if(code==='M5'){
    const contexts=a.representative_contexts||[];
    const guideCount=html.split('class="metadata m5-scope-guide"').length-1;
    assert.equal(guideCount,contexts.some(c=>c.uses_m5_scope_guide)?1:0,file);
    for(const context of contexts){
     assert.ok(context.secondary_projection_reason,file+': '+context.parent_id);
     ctx.contextCase=context;
     const card=vm.runInContext('organizationContextStory(contextCase)',ctx);
     const boundary=vm.runInContext("formalMetaField('跨轴边界',contextCase.secondary_projection_reason)",ctx);
     assert.equal(card.includes(boundary),!context.uses_m5_scope_guide,file+': '+context.parent_id);
     assert.ok(html.includes(card),file+': '+context.parent_id);
    }
   }
   if(expected){
    ctx.expected=expected;
    const content=vm.runInContext(authored?'prose(expected)':"['C1','C2','C5','M4','M5'].includes(code)?powerProse(expected):prose(expected)",ctx);
    const label=authored?'为什么这样评':combined?'典型表现与定档理由':vm.runInContext("ungraded(a)||pending(a)||a.applicability_status==='NOT_APPLICABLE'||a.output_mode==='NOT_APPLICABLE'?'当前状态的依据':'当前等级的整体依据'",ctx);
    assert.ok(html.includes('<section class="axis-grade-explanation"><div class="label">'+label+'</div>'+content),file+': '+code);
    if(combined)assert.ok(!html.includes('<div class="label">这个判断主要依据什么表现？</div>'),file+': repeated pattern');
    assert.ok(html.indexOf('axis-grade-explanation')<html.indexOf('<details class="axis-further-check">'),file+': '+code);
   }
   const featured=html.indexOf('axis-representative-story');
   if(featured>=0){
    assert.ok(featured<html.indexOf('<details class="axis-further-check">'),file+': '+code);
   }
  }
  checked++;
 }
 assert.equal(JSON.stringify(ctx.r),before);
}
assert.ok(checked>0);
console.log(JSON.stringify({axisRecordsChecked:checked}));
''')


def test_reader_keeps_authored_total_and_labels_adopted_sources(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const template=fs.readFileSync('reader/index.template.html','utf8');
const source=template.split('<script>')[1].split("document.getElementById('home-nav').onclick")[0];
const element={addEventListener(){},classList:{toggle(){}}};
const ctx={URL,document:{getElementById(id){return id==='reader-data'?{textContent:JSON.stringify({records:[],source_availability:{}})}:element}},location:{hostname:'localhost',hash:''},window:{}};
vm.createContext(ctx);runReaderScript(source,ctx);
ctx.h={public_total_basis:'合成对象的独立定档理由：旧国家终结，但后继重建不归本人。',public_grade:'B',dimensions:{scope:{grade:'S'}}};
assert.equal(vm.runInContext('impactTotalPublicText(h)',ctx),ctx.h.public_total_basis);
ctx.c={parent_id:'P1',evidence_title:'授职与反馈',lifecycle_narrative:'一度取得交付，后来反馈受阻。',source_refs:['docs/史料通读产物/synthetic.md']};
const contextHtml=vm.runInContext("formalContextStory(c,'P1')",ctx);
assert.ok(contextHtml.includes(ctx.c.evidence_title));
assert.ok(contextHtml.includes(ctx.c.lifecycle_narrative));
assert.ok(contextHtml.includes('项目依据'));
assert.ok(!contextHtml.includes('来源原文'));
ctx.r={ruler_id:'synthetic',impact:{source_refs:[{kind:'IMPORTED_ADJUDICATION',document:'旧裁决清单.md',section:'合成对象',adopted_excerpt:'保留下来的项目判断。',adoption_limit:'原史未逐句复核。'}],source_trace:{limit:'原文件无法恢复。'}}};
const sourceHtml=vm.runInContext('impactSourceList(r,[0])',ctx);
assert.ok(sourceHtml.includes('采用的评价依据'));
assert.ok(sourceHtml.includes('保留下来的项目判断。'));
assert.ok(sourceHtml.includes('原史未逐句复核。'));
assert.ok(!sourceHtml.includes('href='));
''')


def test_impact_source_cards_expose_scoped_evidence_and_failures_for_current_pool(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const template=fs.readFileSync('reader/index.template.html','utf8');
const source=template.split('<script>')[1].split("document.getElementById('home-nav').onclick")[0];
const artifact=fs.readFileSync('reader/index.html','utf8');
const data=JSON.parse(artifact.match(/<script[^>]*id="reader-data"[^>]*>([\s\S]*?)<\/script>/)[1]);
const element={addEventListener(){},classList:{toggle(){}}};
const ctx={URL,document:{getElementById(id){return id==='reader-data'?{textContent:JSON.stringify(data)}:element}},location:{hostname:'localhost',hash:''},window:{}};
vm.createContext(ctx);runReaderScript(source,ctx);
ctx.r={ruler_id:'SYNTHETIC',ruler_name:'合成对象',impact:{source_refs:[
 {kind:'LOCAL_FORMAL_RECORD',path:'docs/历史审计合成.json',ruler_id:'SYNTHETIC',collection:'scores',field_paths:['state_anchors'],parent_ids:['P1'],evidence_note:'只核对这一事实。',use_scope:'SPATIAL_FACT_CHECK_ONLY'},
 {kind:'HISTORICAL_WEB_SOURCE',title:'目录材料',url:'https://example.org/catalogue',evidence_note:'只有目录，未读正文。',verification_mode:'RETRIEVED_CATALOGUE_OR_ABSTRACT_OFFLINE_NOTE',adopted_excerpt:'合成目录所载：甲 < 乙。',adoption_limit:'只证明目录条目，不证明正文事实。'},
],related_fact_entries:[{kind:'LOCAL_FORMAL_RECORD',path:'docs/unbound.json',ruler_id:'SYNTHETIC'}]}};
let html=vm.runInContext('impactSourceList(r,[0])',ctx);
for(const text of ['只核对这一事实。','仅用于空间事实核对','相关人物评价'])assert.ok(html.includes(text),text);
assert.ok(!html.includes('历史审计合成'));
assert.ok(!html.includes('unbound.json'),'person-level related source must not leak into chain evidence');
html=vm.runInContext('impactSourceList(r,[1])',ctx);
assert.ok(html.includes('只有目录，未读正文。'));
 assert.ok(html.includes('合成目录所载：甲 &lt; 乙。'));
 assert.ok(html.includes('只证明目录条目，不证明正文事实。'));
assert.ok(html.includes('仅核对目录或摘要的离线记录'));
html=vm.runInContext('impactSourceList(r,[])',ctx);
assert.ok(html.includes('本节未单列出处'));
assert.ok(!html.includes('历史审计合成.json'));
for(const indices of [[-1],[9],['0'],null,'bad']){
 ctx.indices=indices;html=vm.runInContext('impactSourceList(r,indices)',ctx);
 if(indices===null)assert.ok(html.includes('本节未单列出处'));
 else assert.ok(html.includes('部分出处暂不可用'));
}
ctx.r.impact.source_refs[1].verification_mode='FUTURE_MODE';
html=vm.runInContext('impactSourceList(r,[1])',ctx);
assert.ok(!html.includes('FUTURE_MODE'));
html=vm.runInContext('impactSourceOverview(r)',ctx);
assert.ok(html.includes('延伸阅读'));
assert.ok(!html.includes('unbound'));
ctx.r.impact.depth_review={source_ref_indices:[1]};
html=vm.runInContext('historySections(r,"-compare-0",true)',ctx);
const scope=html.slice(html.indexOf('id="history-dimension-scope-compare-0"'),html.indexOf('id="history-dimension-depth_duration-compare-0"'));
const depth=html.slice(html.indexOf('id="history-dimension-depth_duration-compare-0"'),html.indexOf('id="history-dimension-personal_causality-compare-0"'));
assert.ok(scope.includes('本节未单列出处'));
for(const id of ['history-core-chains-compare-0','history-source-overview-compare-0']){
 assert.ok(html.includes('id="'+id+'"'));
}
assert.ok(!scope.includes('目录材料'));
assert.ok(depth.includes('目录材料')&&!depth.includes('尚未单独绑定来源'));
const overview=html.slice(html.indexOf('id="history-source-overview-compare-0"'));
assert.ok(overview.includes('data-section="history-dimension-depth_duration-compare-0"'));
assert.ok(!overview.includes('合成目录所载'));
// Full-pool parity uses live authored fields, with no frozen source counts.
let sources=0,chains=0;
for(const file of fs.readdirSync('reader/data/people').filter(f=>f.startsWith('RULER-')||f.startsWith('HIMPACT-'))){
 if(!file.endsWith('.json'))continue;
 ctx.r=JSON.parse(fs.readFileSync('reader/data/people/'+file,'utf8')).record;
 const h=ctx.r.impact;if(!h)continue;
 const before=JSON.stringify(h);
 html=vm.runInContext('impactSourceOverview(r)',ctx);
 for(const s of h.source_refs||[]){
  ctx.s=s;const card=vm.runInContext('impactSourceCard(s,r)',ctx);
  for(const key of ['evidence_note','adopted_excerpt'])if(s[key]){
   ctx.value=key==='adopted_excerpt'?(s.reading_adopted_excerpt??s[key]):s[key];const expected=vm.runInContext(key==='adopted_excerpt'?'esc(value)':'prose(value)',ctx);
   assert.ok(card.includes(expected),file+': '+key);
  }
  for(const key of ['verification_mode','use_scope'])if(s[key]){
   assert.ok(data.impact_source_display[key][s[key]],file+': unknown '+key);
   assert.ok(card.includes(data.impact_source_display[key][s[key]]));
  }
  sources++;
 }
 for(const c of h.macro_chains||[]){
  ctx.indices=c.source_ref_indices;
  const card=vm.runInContext('impactSourceList(r,indices)',ctx);
  assert.ok(!card.includes('部分出处暂不可用'),file+': '+c.chain_id);
  assert.equal(card.includes('本节未单列出处'),!c.source_ref_indices.length);
  chains++;
 }
 if(h.reading_story_sources){
  const story=vm.runInContext('historySections(r,"-compare-0",true)',ctx);
  const adopted=[];
  for(const chain of h.macro_chains){
   adopted.push(...chain.source_ref_indices);
   for(const event of chain.public_events)adopted.push(...event.source_ref_indices);
  }
  for(const [axis,review] of [['scope','scope_assessment'],['depth_duration','depth_review'],['personal_causality','causal_review'],['paradigm','paradigm_review']]){
   adopted.push(...(h.dimensions[axis].public_source_ref_indices??h[review]?.source_ref_indices??[]));
  }
  const jumps=Array.from(story.matchAll(/data-section="impact-source-(\d+)-compare-0"/g),m=>Number(m[1])-1);
  assert.deepEqual(jumps,adopted,file+': ordered adoption');
  for(let i=0;i<h.source_refs.length;i++) assert.equal(story.split('id="impact-source-'+(i+1)+'-compare-0"').length-1,1,file);
 }
 assert.equal(JSON.stringify(h),before);
}
assert.ok(sources>0&&chains>0);
''')


def test_pending_overview_can_cite_pool_status_without_allowing_scores(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const record={ruler_id:'synthetic',settlement_readiness:'PENDING_TEST',detail_ref:'data/people/synthetic.json'};
const block={text:'当前分项尚未齐备，未入榜不能按零分理解。',evidence:[{path:['settlement_readiness'],quote:record.settlement_readiness}]};
api.validateBlock(block);
assert.equal(api.assessBlock(block,record).status,'current');
assert.equal(api.sourceFor(record,['settlement_readiness']).href,'#net/synthetic/all');
assert.equal(api.validPath(['total_score']),false);
assert.equal(api.validPath(['ruler_id']),false);
''')


def test_overview_evidence_links_target_person_detail_routes(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const record={ruler_id:'RULER-synthetic'};
const sample={ruler_id:'HIMPACT-synthetic'};
assert.equal(api.sourceFor(record,['axes','C2','typical_pattern']).href,'#person/RULER-synthetic/profile/C2');
assert.equal(api.sourceFor(record,['net','component_details','finance',0,'summary']).href,'#net/RULER-synthetic/second/finance');
assert.equal(api.sourceFor(sample,['impact','macro_chains',0,'narrative']).href,'#person/HIMPACT-synthetic/impact/history-evidence');
assert.equal(api.sourceFor(sample,['impact','scope_assessment','baseline_and_exclusions']).href,'#person/HIMPACT-synthetic/impact/history-dimension-scope');
''')


def test_note_coverage_includes_supplementary_samples():
    from reader.build import person_note_reference_issues
    records = [{'ruler_id': 'main'}, {'ruler_id': 'extra', 'supplementary': True}]
    assert person_note_reference_issues(records, {'records': {}}) == [
        ('extra', 'coverage', []), ('main', 'coverage', []),
    ]


def test_design_context_keeps_rules_before_metadata_and_all_current_processes(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('reader/index.template.html','utf8').split('<script>')[1].split("document.getElementById('home-nav').onclick")[0];
const artifact=fs.readFileSync('reader/index.html','utf8');
const data=JSON.parse(artifact.match(/<script[^>]*id="reader-data"[^>]*>([\s\S]*?)<\/script>/)[1]);
const element={addEventListener(){},classList:{toggle(){}}};
const ctx={URL,document:{getElementById(id){return id==='reader-data'?{textContent:JSON.stringify(data)}:element}},location:{hostname:'localhost',hash:''},window:{}};
vm.createContext(ctx);runReaderScript(source,ctx);
ctx.c={parent_id:'synthetic',title:'规则 <与> 反馈',mechanism:'正式安排有明确分工。',direction:'MIXED',interfaces:['资源核算','人员归属'],validation_boundary:'未观察长期结果。',attribution:'本人选择，专业官员执行。',source_refs:['docs/synthetic.md']};
const original=JSON.stringify(ctx.c);
let html=vm.runInContext("formalContextStory(c,c.parent_id,{axisCode:'C4'})",ctx);
assert.ok(html.includes('<h4 class="public-context-title">规则 &lt;与&gt; 反馈</h4>'));
assert.ok(html.indexOf('正式安排有明确分工。')<html.indexOf('design-context-sources'));
for(const text of ['资源核算','人员归属','未观察长期结果。','本人选择，专业官员执行。'])assert.ok(html.includes(text));
assert.ok(html.indexOf('context-direction')>html.indexOf('design-context-sources'));
assert.equal(JSON.stringify(ctx.c),original);
let processes=0;
const guide=data.c4_scope_guide;
for(const file of fs.readdirSync('reader/data/people').filter(f=>f.startsWith('RULER-')&&f.endsWith('.json'))){
 ctx.r=JSON.parse(fs.readFileSync('reader/data/people/'+file,'utf8')).record;
 const a=ctx.r.axes?.C4;if(!a)continue;
 const before=JSON.stringify(ctx.r);
 const html=vm.runInContext("axisEvidence(r,'C4')",ctx);
 assert.ok(html.includes('design-context-story'),file);
 const usesGuide=a.applicability_basis===guide.applicability||a.evidence_assessment_basis===guide.coverage||a.limitations.some(value=>guide.limitations.includes(value))
    ||a.representative_contexts.some(c=>c.attribution===guide.attribution);
 assert.equal(html.split('class="metadata c4-scope-guide"').length-1,usesGuide?1:0,file);
 if(a.applicability_basis===guide.applicability)assert.ok(!html.includes(guide.applicability),file);
 assert.ok(html.indexOf('反例与判断边界')>html.indexOf('metadata adjudication'),file);
 if(a.horizontal_calibration){
  assert.ok(html.includes('同轴比较'),file);
  ctx.calibration=a.horizontal_calibration;
  assert.ok(html.includes(vm.runInContext('powerProse(calibration.decision_basis)',ctx)),file);
  for(const item of a.horizontal_calibration.comparators){
   ctx.comparison=item.comparison;
   assert.ok(html.includes(vm.runInContext('powerProse(comparison)',ctx)),file);
  }
 }
 for(const c of a.representative_contexts){
  ctx.c=c;
  const card=vm.runInContext("formalContextStory(c,c.parent_id,{axisCode:'C4'})",ctx);
  assert.ok(html.includes(card),file+': '+c.parent_id);
  assert.ok(card.includes(vm.runInContext('powerProse(c.mechanism)',ctx)),file+': truncated process');
  if(c.attribution){
   const attribution=vm.runInContext("formalMetaField('归责',c.attribution)",ctx);
   assert.equal(card.includes(attribution),c.attribution!==guide.attribution,file+': '+c.parent_id);
  }
  processes++;
 }
 if(a.architecture_review?.basis){ctx.basis=a.architecture_review.basis;assert.ok(html.includes(vm.runInContext('powerProse(basis)',ctx)));}
 assert.equal(JSON.stringify(ctx.r),before);
}
assert.ok(processes>0);
''')


def test_design_projection_keeps_current_joint_judgment_and_comparators():
    from copy import deepcopy

    row = {
        'axis_code': 'C4', 'ruler_id': 'synthetic-a',
        'applicability': {'status': 'APPLICABLE', 'basis': '有真实结构选择。'},
        'architecture_review': {'magnitude': 'AM3', 'basis': '独立设计有复验，接口仍有冲突。'},
        'parent_chains': [], 'source_refs': [],
        'horizontal_calibration': {
            'decision_basis': '综合设计、运行与反馈强度和厚度。',
            'scores_used_as_formula': False,
            'comparators': [
                {'ruler_id': 'synthetic-b', 'comparison': '复验更宽，但适配有缺陷。'},
                {'ruler_id': 'synthetic-c', 'comparison': '整合更深，持续运行有限。'},
            ],
        },
    }
    before = deepcopy(row)
    projected = axis_projection(row, ['ruler_id'])
    assert projected['architecture_review']['basis'] == row['architecture_review']['basis']
    assert projected['horizontal_calibration'] == row['horizontal_calibration']
    assert row == before


def test_diplomatic_reader_separates_all_current_adopted_and_boundary_material(tmp_path):
    _run_reading_notes_node(tmp_path, r'''
const fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('reader/index.template.html','utf8').split('<script>')[1].split("document.getElementById('home-nav').onclick")[0];
const data=JSON.parse(fs.readFileSync('reader/index.html','utf8').match(/<script[^>]*id="reader-data"[^>]*>([\s\S]*?)<\/script>/)[1]);
const element={addEventListener(){},classList:{toggle(){}}};
const ctx={URL,document:{getElementById(id){return id==='reader-data'?{textContent:JSON.stringify(data)}:element}},location:{hostname:'localhost',hash:''},window:{}};
vm.createContext(ctx);runReaderScript(source,ctx);
let checked=0;
const guide=data.m2_scope_guide;
for(const file of fs.readdirSync('reader/data/people').filter(f=>f.startsWith('RULER-')&&f.endsWith('.json'))){
 ctx.r=JSON.parse(fs.readFileSync('reader/data/people/'+file,'utf8')).record;
 const a=ctx.r.axes?.M2;if(!a)continue;
 const before=JSON.stringify(ctx.r);
 const html=vm.runInContext("axisEvidence(r,'M2')",ctx);
 const boundary=html.indexOf('diplomatic-boundary-contexts');
 const scoring=a.representative_contexts.filter(c=>c.consumption_status==='SCORING_PARENT');
 const excluded=a.representative_contexts.filter(c=>c.consumption_status!=='SCORING_PARENT');
 const terminal=a.assessment_basis==='NO_DEMONSTRATED_CAPABILITY';
 const notes=(a.limitations||[]).filter(value=>Object.hasOwn(guide.limits,value));
 const usesSourceNote=a.representative_contexts.some(c=>c.source_adoption_note===guide.source_note);
 assert.equal(html.split('class="metadata m2-scope-guide"').length-1,terminal||usesSourceNote||notes.length?1:0,file);
 for(const value of notes)assert.ok(html.includes(guide.limits[value].text),file);
 if(terminal){
  assert.equal(scoring.length,0,file);
  assert.ok(html.includes('未显示外交能力')&&html.includes(guide.terminal_text),file);
  assert.ok(!html.includes('本轴E为终局证据认定'),file);
 }
 if(usesSourceNote)assert.ok(html.includes(guide.source_text),file);
 assert.equal(html.includes('<div class="label">计分外交过程</div>'),scoring.length>0,file);
 assert.equal(boundary>=0,excluded.length>0,file);
 for(const c of a.representative_contexts){
  ctx.c=c;
  const card=vm.runInContext("formalContextStory(c,c.parent_id,{axisCode:'M2'})",ctx);
  const at=html.indexOf(card);assert.ok(at>=0,file+': missing '+c.parent_id);
  const footer=card.indexOf('diplomatic-context-sources');
  const body=vm.runInContext('powerProse(c.cycle_basis)',ctx);
  assert.ok(card.includes(body),file+': truncated body');
  assert.ok(card.indexOf(body)<footer,file+': process must precede metadata');
  if(c.source_adoption_note){
   const adoption=vm.runInContext('powerProse(c.source_adoption_note)',ctx);
   assert.equal(card.includes(adoption),c.source_adoption_note!==guide.source_note,file+': '+c.parent_id);
  }
  if(c.consumption_status==='SCORING_PARENT')assert.ok(boundary<0||at<boundary,file);
  else assert.ok(at>boundary,file+': excluded evidence leaked into scoring section');
  for(const review of c.source_review||[]){ctx.review=review;assert.ok(card.includes(review.source_url),file);assert.ok(card.includes(vm.runInContext('powerProse(review.limitation)',ctx)),file);}
  checked++;
 }
 assert.equal(JSON.stringify(ctx.r),before);
}
assert.ok(checked>0);
''')
