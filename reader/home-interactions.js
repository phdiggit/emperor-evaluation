"use strict";

// A narratives are authored in the formal public companion, never assembled here.
function firstAReadingMarkup(item, record) {
  const outcome = item?.reader_public_outcome;
  if (!outcome?.public_question || !outcome?.public_story) {
    return '<p class="notice">本人成果的阅读说明尚未同步。</p>';
  }
  const refs = [...new Set([item.source, item.applied_source, ...(item.reader_source_refs || [])].filter(Boolean))];
  const sources = refs.map(ref => link(ref, "查看正式裁决与史料 ↗", record)).join(" ");
  const percent = Number(outcome.public_share_percent);
  const scale = Number.isFinite(percent) ? `本人成果规模：约${percent}%全国核心统一尺度。` : "";
  const facts = [["起点", outcome.public_outcome_basis], ["成果范围", outcome.public_scope], ["具体范围说明", outcome.public_boundary]]
    .filter(([, value]) => value)
    .map(([label, value]) => `<dt>${esc(label)}</dt><dd>${prose(value)}</dd>`).join("");
  const evidence = firstOrganizationSources({reading_sources: outcome.reading_sources}, record);
  const method = `<details class="first-a-method"><summary>查看尺度、计算与史料</summary>${scale ? prose(scale) : ""}${prose(outcome.public_scale_basis)}${prose(item.reader_how || "")}${evidence}${sources ? `<p class="sources">${sources}</p>` : ""}</details>`;
  return `<div class="first-a-eyebrow">奠基与统一 · 成果</div><div class="first-a-heading"><h3>${esc(outcome.public_question)}</h3><span class="first-a-score">${esc(item.value)}<small> / 120</small></span></div><div class="first-a-story">${prose(outcome.public_story)}</div><details class="first-a-attribution"><summary>展开成果与归属</summary>${outcome.public_project ? `<p class="first-a-project">共同项目：${esc(outcome.public_project)}</p>` : ""}<dl>${facts}</dl>${method}</details><p class="first-a-directory-link"><a href="first-item-a.html">浏览其他人物的统一成果 →</a></p>`;
}

function firstOrganizationSources(data, record) {
  const cards = (data.reading_sources || []).map(source => {
    const title = source.url ? link(source.url, source.title + " ↗", record) : esc(source.title);
    return `<section><p>${title}</p>${source.context ? prose(source.context) : ""}${source.quote ? `<blockquote>${esc(source.quote)}</blockquote>` : ""}</section>`;
  }).join("");
  const formal = data.public_sources?.[0];
  return cards + (formal ? `<p class="sources">${link(formal, "查看本轴正式结算 ↗", record)}</p>` : "");
}

function firstB2ReadingMarkup(item, record) {
  const data = item?.reader_public_b2;
  if (!data?.public_question || !data?.public_story || !Array.isArray(data.dimensions)) return '<p class="notice">本人的组织与协作说明尚未同步。</p>';
  const components = data.dimensions.map(d=>`<span>${esc(d.label)} <b>${esc(d.points)}</b><small> / 10</small></span>`).join("");
  const reasons = data.dimensions.map(d=>`<dt>${esc(d.label)} · ${esc(d.points)}/10</dt><dd>${prose(d.basis)}</dd>`).join("");
  const method = `<details class="first-b2-method"><summary>查看三项裁决、限制与史料</summary>${prose(data.public_method)}<dl>${reasons}</dl>${firstOrganizationSources(data, record)}</details>`;
  return `<div class="first-a-eyebrow">奠基与统一 · 组织与协作</div><div class="first-a-heading"><h3>${esc(data.public_question)}</h3><span class="first-a-score">${esc(data.total_points)}<small> / 30</small></span></div><div class="first-a-story">${prose(data.public_story)}</div><div class="first-b1-components">${components}</div><details class="first-b2-facts"><summary>展开当时的职责与本人作用</summary><dl><dt>评价时期</dt><dd>${prose(data.public_window)}</dd><dt>本人实际授权与调度</dt><dd>${prose(data.public_control)}</dd></dl>${method}</details><p class="first-a-directory-link"><a href="first-item-b2.html">浏览其他人物的组织与协作 →</a></p>`;
}

function firstB1ReadingMarkup(item, record) {
  const data = item?.reader_public_b1;
  if (!data?.public_question || !data?.public_story) return '<p class="notice">本人的条件与效率说明尚未同步。</p>';
  const components = [["起点难度",data.start_points,15],["对手压力",data.opponent_points,15],["成果效率",data.efficiency_points,20]]
    .map(([label,value,cap])=>`<span>${label} <b>${esc(value)}</b><small> / ${cap}</small></span>`).join("");
  const facts = firstB1Markup(item);
  const method = `<details class="first-b1-method"><summary>查看分数计算与史料</summary>${prose(data.public_method)}${prose(data.public_calculation)}${firstOrganizationSources(data, record)}</details>`;
  return `<div class="first-a-eyebrow">奠基与统一 · 条件与效率</div><div class="first-a-heading"><h3>${esc(data.public_question)}</h3><span class="first-a-score">${esc(item.value)}<small> / 50</small></span></div><div class="first-a-story">${prose(data.public_story)}</div><div class="first-b1-components">${components}</div><details class="first-b1-facts"><summary>展开家底、实际对手与计时</summary>${facts}${method}</details><p class="first-a-directory-link"><a href="first-item-b1.html">浏览其他人物的创业条件与效率 →</a></p>`;
}

// Formal public fields are shared by the overview and both detail renderers.
// No battle inference, narrative filtering, sorting or truncation belongs here.
function secondMethodDetailsMarkup(item, record) {
  const block = (title, text, className = "") => text
    ? `<details class="${className}"><summary>${esc(title)}</summary>${prose(text)}</details>` : "";
  const refs = [...new Set([item.source, item.applied_source, ...(item.reader_source_refs || [])].filter(Boolean))];
  const sources = refs.map(ref => link(ref, "正式记录与史料 ↗", record)).join(" ");
  return block("范围与边界", item.reader_boundary)
    + block("这个分数怎么算？", item.reader_how)
    + block("正式裁决原文（未改写）", item.reader_full_basis, "net-formal-basis-raw")
    + (sources ? `<details class="net-audit-sources"><summary>正式记录与史料</summary><p class="sources">${sources}</p></details>` : "");
}

function firstB1Markup(item) {
  const data = item?.reader_public_b1 || {};
  return [["起点", data.public_start_basis], ["主要对手", data.public_opponent_basis], ["完成速度", data.public_efficiency_basis]]
    .filter(([, value]) => value)
    .map(([label, value]) => `<div class="label">${esc(label)}</div>${prose(value)}`).join("");
}

function firstCostPublicText(value) {
  const severity = ["无显著代价","很低成本","较低成本","中等成本","较高成本","高成本","极高成本","灾难级成本"];
  const chinese = {"零":0,"一":1,"二":2,"三":3,"四":4,"五":5,"六":6,"七":7};
  return String(value || "")
    .replace(/现行第三项仍有相关计入，必须同步退出后才启用净分。?/g, "相关战争若已在军事与边疆项计入，本项不重复计算；当前按正式去重后的结果结算。")
    .replace(/跨项证实：/g, "跨项去重：")
    .replace(/由第一项计入/g, "由奠基与统一项计入")
    .replace(/留第三项/g, "留在军事与边疆项")
    .replace(/第([0-7一二三四五六七])级(?:成本)?(?![／/])/g, (_, level) => {
      const index = chinese[level] != null ? chinese[level] : Number(level);
      return severity[index] || level;
    });
}

function firstCostMarkup(item, record) {
  const data = item?.reader_public_cost || {};
  const publicLevel = firstCostPublicText(data.public_level_label);
  const fields = [["成本程度", publicLevel], ["责任时期", data.public_responsibility_window]];
  const facts = fields.filter(([, value]) => value).map(([label, value]) => `<div class="label">${esc(label)}</div>${prose(value)}`).join("");
  const gaps = (data.public_unresolved_gaps || []).map(value => `<li>${esc(firstCostPublicText(value))}</li>`).join("");
  const sources = (data.public_source_links || []).map(source => link(source.url, source.label + " ↗")).filter(Boolean).join(" ");
  const sections = (data.public_sections || []).map(section => `<section class="first-cost-section"><h4>${esc(section.title)}</h4>${prose(section.text)}</section>`).join("");
  const records = (data.public_source_records || []).map(source => {
    const reference = link(source.source_url, source.label + " ↗") || link(source.path, source.label, record);
    return reference ? `<li>${reference}</li>` : "";
  }).join("");
  const excerpts = firstOrganizationSources({reading_sources: data.reading_sources}, record);
  const formalRef = item.reader_source_refs?.find(ref => ref.includes("06-军事成本正式裁决.json"));
  const formal = formalRef ? `<p class="sources">${link(formalRef, "查看军事成本正式裁决 ↗", record)}</p>` : "";
  const evidence = `<details class="first-cost-sources"><summary>核对所据材料与原书入口</summary>${excerpts}${prose(data.display_source_note ?? data.public_source_note ?? "")}${records ? `<ul class="sources">${records}</ul>` : ""}${sources ? `<div class="label">逐事补充史源</div><p class="sources">${sources}</p>` : ""}${formal}</details>`;
  return `${facts}<details class="first-cost-evidence"><summary>完整成本依据与史料</summary>${sections}${data.public_status_label ? prose(data.public_status_label) : ""}${gaps ? `<div class="label">证据缺口</div><ul>${gaps}</ul>` : ""}${evidence}</details>`;
}

function firstCostRuleMarkup(item, calculation) {
  const data = item.reader_public_cost || {};
  return `<details class="first-item-rule-box"><summary>这个分怎么算？</summary>${prose(data.public_scale_note)}${prose(data.public_position_note)}${prose(calculation)}</details>`;
}

function firstCommanderMarkup(item, record) {
  const source = item?.reader_public_commander;
  if (!source?.public_question || !source?.public_story || !source?.public_basis || !source?.public_boundary || !Array.isArray(source.public_battles) || !Array.isArray(source.public_setbacks)) {
    return '<p class="notice">本人统帅的公开说明尚未同步。</p>';
  }
  const battleLabels = new Map((source.public_evidence || []).filter(row => row.archive_url).map(row => [row.archive_url, row.label]));
  const battles = source.public_battles.length
    ? `<div class="first-c-positive"><h4>主要战果</h4><ul class="first-item-battles">${source.public_battles.map(battle => {
      const name = battle.name.startsWith("WAR-") ? battleLabels.get(battle.archive_url) || "所引战役" : battle.name;
      return `<li><strong>${esc(name)}</strong> · ${esc(battle.role)} · 战役成果：${esc(battle.result)} · ${esc(battle.difficulty ? `任务难度：${battle.difficulty}` : '任务难度：未单列')} ${battle.archive_url ? `<a href="${esc(battle.archive_url)}">查看战役档案 ↗</a>` : ""}</li>`;
    }).join('')}</ul></div>`
    : '';
  const setbacks = source.public_setbacks.length ? `<div class="first-c-setbacks"><h4>同时保留的受挫与损失</h4>${source.public_setbacks.map(row=>`<div class="first-c-setback"><strong>${esc(row.name)}</strong><span class="first-c-direction">${esc(row.direction)}</span>${prose(row.process)}${(row.archive_urls || []).map(url=>`<a href="${esc(url)}">查看战役档案 ↗</a>`).join(" ")}</div>`).join("")}</div>` : "";
  const evidenceSources = new Set((source.public_evidence || []).map(row => row.public_source));
  const sources = (source.public_sources || []).filter(ref => !evidenceSources.has(ref))
    .map(ref => link(ref, "查看规则与补充依据 ↗", record)).join(" ");
  const sentences = value => String(value || "").split(/(?<=[。！？])/);
  const covered = new Set([...sentences(source.public_cases), ...sentences(source.public_boundary)].map(sentence => sentence.trim()));
  const basis = sentences(source.public_basis).filter(sentence => !covered.has(sentence.trim())).join("").trim();
  const judgment = basis ? `<div class="label">当前评价</div>${prose(basis)}` : "";
  const citations = row => (row.reading_citations || []).map(ref => `<section><p>${link(ref.url, ref.title + " ↗", record)}</p>${ref.context ? prose(ref.context) : ""}${ref.quote ? `<blockquote>${esc(ref.quote)}</blockquote>` : ""}${ref.locator_excerpt ? `<p class="meta">定位摘句：${esc(ref.locator_excerpt)}</p>` : ""}</section>`).join("")
    || '<p class="meta">此条尚未单列可直接打开的原典卷篇。</p>';
  const evidence = (source.public_evidence || []).length ? `<details class="first-c-registry"><summary>逐条事实、采用范围与史源</summary>${source.public_evidence.map(row=>`<article class="first-c-evidence-entry"><h4>${esc(row.label)}</h4><span class="first-c-direction">${esc(row.disposition)}</span>${prose(row.window_basis)}${prose(row.reason)}<dl>${(row.public_facts || []).map(([label,value])=>`<dt>${esc(label)}</dt><dd>${prose(value)}</dd>`).join("")}</dl>${citations(row)}${row.archive_url ? `<p><a href="${esc(row.archive_url)}">查看战役档案 ↗</a></p>` : ""}</article>`).join("")}</details>` : "";
  const method = `<details class="first-c-method"><summary>查看评价、胜败依据、规则与史料</summary>${judgment}<div class="label">具体范围与责任边界</div>${prose(source.public_boundary)}${battles}${setbacks}${evidence}${prose(source.public_method)}<p class="sources">${sources}</p></details>`;
  return `<div class="first-item-commander-public"><div class="first-a-eyebrow">奠基与统一 · 本人统帅</div><div class="first-a-heading"><h3>${esc(source.public_question)}</h3><span class="first-a-score">${esc(source.total_points)}<small> / 40</small></span></div><div class="first-a-story">${prose(source.public_story)}</div><details class="first-c-facts"><summary>展开战争范围与本人指挥</summary><dl><dt>评价时期</dt><dd>${prose(source.public_window)}</dd><dt>本人责任与独立任务</dt><dd>${prose(source.public_cases)}</dd></dl>${method}</details><p class="first-a-directory-link"><a href="first-item-c.html">浏览其他人物的战争解题 →</a></p></div>`;
}


(() => {
  const sectionByCell = {
    1: "person-outcome",
    2: "person-capability",
    3: "person-impact",
  };
  const interactiveSelector = "button,a,input,select,textarea,summary,label,[role=button]";

  const netMajorSpecs = {
    all: {
      title: "统治绩效总览",
      description: "四个大项分别展开；先看单人结算逻辑，再看公式，最后才进入原始正式文档。",
      groups: [],
    },
    first: {
      title: "政权奠基与统一",
      scoreCap: 127.4,
      scoreMeaning: "建国、复国或统一贡献折算成的加分。",
      description: "先看本人在建国、复国或统一主链里实际做成了什么、面对什么难题、怎样组织与统帅，再看规则怎样把这些事实换成分数。",
      groups: ["first"],
    },
    second: {
      title: "治国成效",
      scoreCap: 387,
      scoreMeaning: "合计制度与行政、民生与社会、政权交接的表现。",
      description: "制度与行政、民生与社会、政权交接共同构成治国成效。",
      groups: ["method", "finance", "handoff"],
    },
    third: {
      title: "军事与边疆",
      scoreCap: 250,
      scoreMeaning: "合计战略安全、疆域控制与军队表现，再扣军事代价。",
      description: "战略安全收益、军事体系兑现与军事成本在同一项内结算。",
      groups: ["strategic", "military"],
    },
    fourth: {
      title: "文明与国家整合",
      scoreMeaning: "合计共同体、教育和知识文化的收益与损害。",
      description: "看本人窗口在共同体、教育人才与知识文化三方面形成的可归责净变化；这是有符号调整，不是文明程度或时代先进程度排名。",
      groups: ["civilization"],
    },
  };

  const netGroupNames = {
    first: "奠基与统一",
    method: "制度与行政",
    finance: "民生与社会",
    handoff: "政权交接",
    strategic: "战略收益与国防",
    military: "军事体系与成本",
    civilization: "文明与国家整合 · 分项结算",
  };

  const netGroupMajor = {
    first: "first",
    method: "second",
    finance: "second",
    handoff: "second",
    strategic: "third",
    military: "third",
    civilization: "fourth",
  };

  const overviewMajorByLabel = {
    "治国成效": "second",
    "治国净收益": "second", // 旧页面/缓存兼容
    "军事与边疆": "third",
    "政权奠基与统一": "first",
    "奠基与统一附加": "first",
    "文明与国家整合": "fourth",
  };

  const netPublicIntro = {
    "A制度建设": "看本人是否建立了真正运行、能够延续的制度，同时把制度性副作用一起计入净效果。",
    "B1官僚治理": "看选任、奖惩、职责问责和命令落实，是否形成稳定有效的官僚执行。",
    "B2反馈与约束": "看真实信息能否上达、错误能否纠正，以及监察和复核能否实际约束权力。",
    "C1民生": "看普通家庭在本人统治主要阶段的基本生计状态，并对严重低谷作独立修正。",
    "C2经济财政": "看财政、生产、流通与国家汲取之间的净状态，而不是只看国库或单项政策。",
    "C3社会安全": "看社会秩序、人身安全和大范围破坏的实际结果，并区分局部事件与主要阶段。",
    "C4恢复与成本": "看危机后的恢复成果，同时扣除本人造成或放大的民力与治理成本。",
    "D1继任行政连续性": "看权力交接后行政机器、政策执行和基本治理能否继续运转。",
    "D3政权交接稳定": "看交接本身是否造成中枢失控、内战或严重继承危机。",
    "主要安全威胁与战略主动": "看安全与控制状态相对接手时发生了什么变化，并只计本人责任范围内的部分。",
    "防线协同与战略纵深": "看重要方向的防线和战略纵深最终取得、维持或丧失了多少实际安全收益。",
    "实际控制范围": "看本人新增或稳住了多少有效控制范围，避免把继承存量重复算作成果。",
    "战略成果价值": "看取得的控制与军事成果有多大战略价值，而不是只按面积或战役数量计分。",
    "控制成果稳定性": "看这些安全成果能否稳定交付，而不是在本人离场前后迅速失效。",
    "实战任务交付": "看军事体系在真实高压任务中能否把国家资源转化为可兑现的战场结果。",
    "持续作战与任务承载": "看军事体系能否跨阶段持续动员、补充和完成任务。",
    "军事体系可靠性": "看体系在不同战区和压力下是否稳定，还是频繁出现结构性失灵。",
    "国家共同体与社会整合": "看本人窗口对不同区域、群体与身份之间的参与、接纳和排斥造成了什么净变化。",
    "教育可及与人才流动": "看教育供给、学习机会和跨地域跨身份流动是否出现可归责的真实变化。",
    "知识生产、传播与文化生态": "看知识生产、保存、传播和文化生态是否出现可归责的真实变化。",
  };

  const firstItemDocs = {
    "A统一贡献": "docs/评分结算/净收益/第一项政权奠基与统一贡献及能力/01-第一项A统一主链客观贡献正式结算.md",
    "B1创业难度与效率": "docs/评分结算/净收益/第一项政权奠基与统一贡献及能力/02-第一项B1创业难度与战略效率正式结算.md",
    "B2组织与整合": "docs/评分结算/净收益/第一项政权奠基与统一贡献及能力/03-第一项B2创业组织与政治整合正式结算.md",
    "C军事统帅与战争解题": "docs/评分结算/净收益/第一项政权奠基与统一贡献及能力/04-第一项C本人军事统帅与战争解题能力正式结算.md",
  };
  const firstItemFormalNames = {"完颜晟": "完颜吴乞买"};

  const firstItemDocCache = new Map();
  const pendingNetRecords = new Map();
  let netRenderGeneration = 0;

  function recordForRow(row) {
    const id = row.querySelector("[data-person]")?.dataset.person;
    return id ? byId.get(id) : null;
  }

  function scrollWhenReady(section, attempt = 0) {
    if (!section) return;
    requestAnimationFrame(() => {
      const target = document.getElementById(section);
      if (target) {
        target.scrollIntoView({behavior: "smooth", block: "start"});
        return;
      }
      if (attempt < 80) setTimeout(() => scrollWhenReady(section, attempt + 1), 50);
    });
  }

  function openPersonSection(id, section) {
    const encoded = encodeURIComponent(id);
    if (section === "person-outcome") {
      go(`#net/${encoded}/all`);
      return;
    }
    if (section === "person-capability") {
      go(`#person/${encoded}/profile`);
      return;
    }
    if (section === "person-impact") {
      go(`#person/${encoded}/impact`);
      return;
    }
    go("#person/" + encoded);
  }

  function applyPolityFilter(polity) {
    state.polity = polity;
    const select = document.getElementById("polity");
    if (select) select.value = polity;
    renderRows();
  }

  function applyImpactFilter(grade) {
    state.grade = grade;
    const select = document.getElementById("impact-filter");
    if (select) select.value = grade;
    renderRows();
  }

  function enhanceHomeRows() {
    const container = document.getElementById("rows");
    if (!container) return;

    for (const row of container.querySelectorAll("tbody tr")) {
      if (row.closest('.performance-table')) continue;
      const record = recordForRow(row);
      if (!record) continue;

      row.classList.add("home-click-row");
      row.dataset.homePerson = record.ruler_id;
      const cells = row.cells || row.querySelectorAll("td");

      for (const [index, section] of Object.entries(sectionByCell)) {
        const cell = cells[Number(index)];
        if (!cell) continue;
        if (section === "person-outcome" && !record.net) continue;
        if (section === "person-capability" && record.supplementary) continue;
        cell.classList.add("home-jump-cell");
        cell.dataset.homeSection = section;
        cell.tabIndex = 0;
        cell.setAttribute("role", "link");
        const label = section === "person-outcome" ? "统治绩效" : section === "person-capability" ? "人物画像" : "历史影响";
        cell.setAttribute("aria-label", `查看${personLabel(record)}的${label}`);
      }

      const identityCell = cells[0];
      identityCell?.classList.add("home-person-cell");
      const meta = identityCell?.querySelector("small");
      if (meta && !meta.querySelector("[data-home-polity]")) {
        meta.textContent = "";
        const polity = document.createElement("button");
        polity.type = "button";
        polity.className = "inline-table-filter";
        polity.dataset.homePolity = record.polity;
        polity.textContent = record.polity;
        polity.title = `只看${record.polity}`;
        meta.append(polity, document.createTextNode(` · 掌权背景：${record.actual_power_window || "未列"}`));
      }

      const grade = cells[3]?.querySelector(".impact-grade");
      if (grade && !grade.hasAttribute("data-home-grade")) {
        grade.dataset.homeGrade = record.impact.public_grade;
        grade.setAttribute("role", "button");
        grade.tabIndex = 0;
        grade.title = `只看历史影响 ${record.impact.public_grade}`;
      }
    }
  }

  function ensureNetStyles() {
    if (document.getElementById("net-detail-interactions-style")) return;
    const style = document.createElement("style");
    style.id = "net-detail-interactions-style";
    style.textContent = `
      .net-overview-jump{display:flex;align-items:center;justify-content:space-between;gap:12px;width:100%;color:inherit;text-decoration:none}
      .net-overview-jump:hover strong,.net-overview-jump:hover span:first-child{color:var(--green)}
      .net-overview-jump small{display:block;margin-top:2px;font-size:11px;color:var(--green)}
      .net-detail-page{max-width:none;margin:12px 0 0}.net-detail-page>.panel{margin-bottom:16px}
      .net-detail-head{margin:8px 0 18px}
      .net-major-nav{position:sticky;top:0;z-index:6;display:flex;gap:8px;padding:4px 0 7px;margin:0 0 14px;background:var(--paper);border-bottom:1px solid var(--line);overflow-x:auto;white-space:nowrap}
      .net-major-nav a{padding:5px 8px;border-radius:4px;text-decoration:none}
      .net-major-nav a.active{background:var(--ink);color:white}
      .net-major-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
      .net-major-card{display:block;color:inherit;text-decoration:none}
      .net-major-card h2{margin:0 0 8px}
      .net-total-overview{display:flex;flex-wrap:wrap;align-items:end;gap:12px 32px}
      .net-total-overview h2,.net-total-overview p{margin:0}
      .net-total-overview .big{display:block;font-size:44px}
      .net-breakdown-heading{font-size:19px;margin:16px 0 10px}
      .net-card-score{display:flex;align-items:baseline;flex-wrap:wrap;gap:4px 12px}
      .net-card-score strong{font-size:25px}
      .net-card-reference{margin:4px 0 8px;font-weight:600;color:var(--green)}
      .net-metric-detail{border:1px solid var(--line);border-radius:6px;padding:0;margin:12px 0;background:#fcfbf7}
      .net-metric-detail>summary{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:14px;padding:14px 38px 14px 14px;margin:0}
      .net-metric-detail>summary small{display:block;margin-top:3px;font-weight:400}
      .net-metric-detail>summary b{font:20px Georgia,serif;color:var(--green)}
      .net-metric-body{padding:0 16px 16px}
      .net-formal-level{color:var(--green)!important;font-weight:600!important}
      .net-material-list{list-style:none;margin:8px 0 12px;padding:0;display:grid;gap:8px}
      .net-material-card{margin:0;padding:11px 12px;border:1px solid var(--line);border-radius:5px;background:#fff}
      .net-material-head{display:flex;align-items:flex-start;justify-content:space-between;gap:8px;flex-wrap:wrap}
      .net-material-head>strong{font-size:14px;line-height:1.55}
      .net-material-meta{display:flex;align-items:center;justify-content:flex-end;gap:5px;flex-wrap:wrap}
      .net-material-chip{display:inline-block;padding:1px 6px;border:1px solid var(--line);border-radius:999px;font-size:10px;line-height:1.6;color:var(--muted);font-weight:700;background:#f4f5ef}
      .net-material-body{margin:7px 0 0!important;font-size:12px!important;line-height:1.78!important}
      .net-material-boundary{margin-top:7px!important;padding-top:6px!important}
      .net-material-boundary>summary{font-size:11px!important;color:var(--muted)}
      .net-material-boundary>p{margin:5px 0 0;font-size:11px;line-height:1.7}\n      .net-source-coverage-note{margin:3px 0 8px!important}\n      .net-material-summary{margin:10px 0 0}\n      .net-material-summary>summary{font-size:12px;color:var(--muted)}
      .net-overall-boundary{margin:10px 0 0}
      .net-overall-boundary>summary{font-size:12px;color:var(--muted)}
      .net-overall-boundary>.prose{margin-top:7px}
      .net-audit-sources{margin-top:14px}
      .net-audit-sources>.subline{margin-top:6px}
      .net-detail-group{margin:0 0 20px}.net-detail-group>h2{margin-top:0}
      .net-detail-total{border-left:3px solid var(--green);padding:12px 16px;background:#eef1ea;margin-top:18px}
      .first-item-overview{border:1px solid var(--line);border-left:4px solid var(--green);border-radius:7px;padding:18px;margin-bottom:16px;background:#f6f7f1}
      .first-item-scoreline{margin-top:12px;padding-top:11px;border-top:1px solid var(--line);font-size:14px;line-height:1.75;overflow-wrap:anywhere}.first-item-scoreline strong{color:var(--green)}
      .first-item-scope{margin:12px 0 16px;padding:10px 0}.first-item-rule-box{margin-top:14px}
      .first-item-rule-box>summary{font-size:13px;color:var(--muted)}
      .net-material-card,.net-material-head>strong,.net-material-body,.net-material-boundary>p{overflow-wrap:anywhere}
      .net-third-basis-list{margin:8px 0 0;padding-left:18px;font-size:12px;line-height:1.75}
      .net-third-basis-list li{margin:4px 0}
      .net-third-subgroup{margin:18px 0 0}
      .net-third-subgroup+.net-third-subgroup{margin-top:24px;padding-top:20px;border-top:1px solid var(--line)}
      .net-third-subgroup>h3{margin:0 0 4px;font-size:17px}
      .net-third-subgroup-note{margin:0 0 10px}
      .net-third-total{margin-top:24px;padding-top:16px;border-top:1px solid var(--line)}
      .net-score-how{margin-top:12px}
      .net-score-how>summary{font-size:12px;color:var(--muted)}
      .net-score-how dl{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:5px 10px;margin:8px 0 0;font-size:12px;line-height:1.7}
      .net-score-how dt{color:var(--muted);font-weight:700}
      .net-score-how dd{margin:0}
      @media(max-width:700px){
        .net-major-grid{grid-template-columns:1fr}
        .net-major-nav{gap:5px}
        .net-metric-detail>summary{grid-template-columns:minmax(0,1fr);gap:5px}
        .net-metric-detail>summary b{justify-self:start}
        .net-material-card{padding:10px}
        .net-material-head{display:block}
        .net-material-meta{justify-content:flex-start;margin-top:6px}
        .net-material-chip{white-space:normal;overflow-wrap:anywhere}
      }
    `;
    document.head.append(style);
  }

  function netValue(item, groupKey = "") {
    if (item?.value == null) return item?.unit === "不单独计分" ? "参与合成，不单列分值" : "—";
    if (groupKey === "strategic" && item.unit === "%" && ["B1","B2","B4"].includes(item.label)) {
      return item.applied_value == null ? '实际采用率尚未发布' : `合成采用 ${Number(item.applied_value)}%`;
    }
    if (groupKey === "military" && item.label === "普通成本扣分") return `折算 ${item.value} 分`;
    if (groupKey === "military" && item.label === "ML扣分") return `扣分下限 ${item.value} 分`;
    const signed = item.value > 0 && groupKey === "civilization" ? `+${item.value}` : String(item.value);
    return `${signed}${item.unit ? ` ${item.unit}` : ""}`;
  }

  function majorValue(record, major) {
    const net = record.net || {};
    if (major === "first") return net.first_item_status === "APPLICABLE" ? net.first_item_add_on : null;
    if (major === "second") return net.second_item_score;
    if (major === "third") return net.third_item_score;
    if (major === "fourth") return net.fourth_item_adjustment;
    return net.total_score;
  }

  function finiteNetNumber(value) {
    if (value == null || value === "") return null;
    const n = Number(value);
    return Number.isFinite(n) ? n : null;
  }

  function fourthBreakdown(record) {
    const {total, positive, negative, axes} = record.fourth_breakdown;
    const signed = value => value > 0 ? "+" + value : String(value);
    const noResults = positive === 0 && negative === 0;
    const balance = noResults ? "现有材料尚未确认居民身份与去留、求学机会或知识传承有可计入的变化。"
      : positive && negative ? `各项合计加 ${positive} 分、扣 ${negative} 分。` : "";
    const summary = record.net ? majorCardReading(record, "fourth").paragraphs
      : [record.fourth_breakdown.summary].filter(Boolean);
    const links = netContents.fourth.map(([key, label]) => {
      const axis = axes[key];
      const href = record.net ? netHref(record, "fourth", key)
        : `fourth-item-${key}.html#${encodeURIComponent(record.fourth_c_collection_ref)}`;
      const offset = axis.positive_gross && axis.negative_gross
        ? `<small>加 ${axis.positive_gross}，扣 ${axis.negative_gross}</small>` : "";
      return `<a href="${esc(href)}"><span>${esc(label)}</span> <b>${signed(axis.signed_adjustment)}</b>${offset}</a>`;
    }).join("");
    return `<section class="panel net-major-intro fourth-breakdown"><h2>文明与国家整合 · 净额 ${signed(total)} 分</h2>
      ${balance ? `<p>${balance}</p>` : ""}
      <nav class="net-page-contents fourth-axis-scores" aria-label="三项得分与依据">${links}</nav>
      ${summary.map(text => `<p>${esc(text)}</p>`).join("")}</section>`;
  }

  function netHref(record, major = "all", focus = "") {
    const suffix = focus ? `/${encodeURIComponent(focus)}` : "";
    return `#net/${encodeURIComponent(record.ruler_id)}/${major}${suffix}`;
  }

  function currentPersonRecord() {
    const match = location.hash.match(/^#person\/([^/?#]+)/);
    if (!match) return null;
    return byId.get(decodeURIComponent(match[1])) || null;
  }

  function enhanceNetOverview(record) {
    const panel = document.getElementById("person-outcome");
    if (!panel || !record?.net || panel.dataset.netLinks === "done") return;

    for (const row of panel.querySelectorAll(":scope > .component")) {
      const span = row.querySelector("span");
      const label = span?.textContent.trim() || "";
      const major = Object.entries(overviewMajorByLabel)
        .find(([publicLabel]) => label === publicLabel || label.startsWith(publicLabel + " "))?.[1];
      if (!major) continue;
      const anchor = document.createElement("a");
      anchor.className = "net-overview-jump";
      anchor.href = netHref(record, major);
      anchor.setAttribute("aria-label", `查看${record.ruler_name}的${label}计分逻辑`);
      while (row.firstChild) anchor.append(row.firstChild);
      const text = anchor.querySelector("span");
      if (text && !text.querySelector("small")) {
        const hint = document.createElement("small");
        const a = record.net?.component_details?.first?.find(item => item.label === "A统一贡献")?.reader_public_outcome;
        hint.textContent = major === "first" && a?.public_question ? `${a.public_question} →` : "查看计分逻辑 →";
        text.append(hint);
      }
      row.append(anchor);
    }

    const sourceLink = panel.querySelector(":scope > p.sources a");
    if (sourceLink) {
      sourceLink.href = netHref(record, "all");
      sourceLink.textContent = "查看完整统治绩效详情 →";
    }
    panel.dataset.netLinks = "done";
  }

  function enhancePersonNet() {
    const record = currentPersonRecord();
    if (!record?.detail_loaded) return;
    enhanceNetOverview(record);
  }

  function cleanNetText(value) {
    return String(value ?? "").replace(/\s+/g, " ").trim();
  }

  function uniqueSourceRefs(item) {
    const refs = Array.isArray(item.reader_source_refs) ? item.reader_source_refs : [];
    return [...new Set([item.source, item.applied_source, ...refs].filter(Boolean))];
  }

  function auditSourceBlock(item, record) {
    const refs = uniqueSourceRefs(item);
    if (!refs.length) return "";
    const links = [...new Set(refs.map(ref => link(ref, "查看所引史源 ↗", record)).filter(Boolean))];
    return links.length ? `<details class="net-audit-sources"><summary>出处</summary><ul class="sources">${links.map(citation => `<li>${citation}</li>`).join("")}</ul></details>` : "";
  }

  function militarySourceCards(sources, record) {
    if (!sources?.length) return "";
    const cards = sources.map(source => {
      const title = source.title || "查看所引史源";
      const citation = source.url ? link(source.url, title + " ↗", record) : esc(source.title);
      const excerpt = !source.text ? "" : source.summary ? prose(source.text) : `<blockquote>${esc(source.text)}</blockquote>`;
      return `<section><h4>${esc(source.label)}</h4><p class="meta">${esc(source.kind)} ${citation}</p>${source.context ? prose(source.context) : ""}${excerpt}${source.boundary ? prose("采用范围：" + source.boundary) : ""}</section>`;
    }).join("");
    return `<details class="net-military-source-cards"><summary>所引史料与采用范围</summary>${cards}</details>`;
  }

  const MATERIAL_CARD_GROUPS = new Set(["strategic", "military", "civilization"]);
  const THIRD_PUBLIC_GRADE = {0:"E",1:"D",2:"C",3:"B",4:"A",5:"S"};
  const THIRD_COST_SEVERITY = {
    0:"无实质军事成本",
    1:"局部常规军事成本",
    2:"有限军事成本",
    3:"明显军事成本",
    4:"大规模或持续显著军事成本",
    5:"严重军事成本",
    6:"极端军事成本",
    7:"灾难性军事耗竭",
  };
  const THIRD_CN_LEVEL = {"零":0,"一":1,"二":2,"三":3,"四":4,"五":5,"六":6,"七":7};

  function thirdGradeText(level) {
    const n = Number(level);
    return Number.isInteger(n) && THIRD_PUBLIC_GRADE[n] ? `${THIRD_PUBLIC_GRADE[n]}档` : String(level);
  }

  function thirdCostText(level) {
    const n = typeof level === "string" && THIRD_CN_LEVEL[level] != null ? THIRD_CN_LEVEL[level] : Number(level);
    return Number.isInteger(n) && THIRD_COST_SEVERITY[n] ? THIRD_COST_SEVERITY[n] : String(level);
  }

  function thirdPublicText(value, itemLabel = "") {
    if (["C1实战交付", "C2持续作战", "C3体系可靠性", "C50"].includes(itemLabel)) return String(value ?? "");
    let text = cleanNetText(value);
    if (!text) return "";
    const isCost = itemLabel === "普通成本扣分" || itemLabel === "ML扣分";
    text = text
      .replace(/父周期仅完成边界证实，任务成员与独立父周期结构未变；没有产生新的升降档理由。?/g, "")
      .replace(/\d+票(?:降至|升至)\d+票/g, "相关任务按统一边界重新归并")
      .replace(/父级重新裁任务回报类别/g, "在合并后的任务周期重新判断整体回报")
      .replace(/正式横校档/g, "当前等级")
      .replace(/正式横校/g, "交叉核对")
      .replace(/战略链化/g, "按战略主链归并")
      .replace(/本次重做撤销上一版近1:1链化；以\d+条战略链为评分单元，父任务只作证据下钻；三轴与整体水平经复核不变。?/g, "多个具体任务按战略主链归并，避免把同一主链拆成重复计分。")
      .replace(/复裁撤销前166\/162\/158过度合并：三轮均已各自证实，前162还以再和亲形成明确周期终点；仅将前162年汉匈战争重绑至其战役群。?/g, "前166、前162、前158三轮边患分别有独立材料；前162另有再和亲作为阶段终点。")
      .replace(/规模与控制强度：西北0\.8继承；统一后北方边郡0\.8仅作客观库存；河南地—朔方新增0\.6、岭南新增0\.8；删除旧西南0\.5与1\.05非标准草原包。?/g, "河南地—朔方与岭南的新增控制计入本项；继承存量及未达到正式标准的控制包不重复计算。")
      .replace(/规模与控制强度：废止‘1206—1227新增整链一律归第一项’的形式节点切法；只排除灭夏终局0\.8及攻金遗留控制0\.5，花剌子模—中亚—西亚4\.25保留在第三项，机械落实际控制范围第4级 中位。?/g, "统一主链中已由第一项承担的灭夏终局与攻金遗留控制不重复计入；花剌子模—中亚—西亚的控制成果保留在本项。")
      .replace(/规模与控制强度：旧账把东北等后期新增预埋进起点值，同时把本土海岸1\.0误计实际控制范围；重建后仅保留可独立证实的松外增量。?/g, "只计本人窗口内可独立证实的松外新增控制；后期新增与本土海岸存量不重复算作本人控制增量。")
      .replace(/规模与控制强度：实际控制范围全量复核已确认最终同级率。?/g, "当前正式材料支持维持这一控制范围等级。")
      .replace(/终点值由-?\d+(?:\.\d+)?修正为-?\d+(?:\.\d+)?，净变化由-?\d+(?:\.\d+)?修正为-?\d+(?:\.\d+)?，加权值由-?\d+(?:\.\d+)?修正为-?\d+(?:\.\d+)?；实际控制范围由第([一二三四五0-5])级(高位|中位|低位)的\d+(?:\.\d+)?调整为第([一二三四五0-5])级(高位|中位|低位)的\d+(?:\.\d+)?。?/g, (_, from, fromPos, to, toPos) => `重新核对本人窗口内的实际控制范围后，当前判断由${thirdGradeText(THIRD_CN_LEVEL[from] ?? from)}${fromPos}调整为${thirdGradeText(THIRD_CN_LEVEL[to] ?? to)}${toPos}。`)
      .replace(/规模与控制强度：数值不变；旧标识规范化。?/g, "当前正式材料支持维持这一控制范围等级。")
      .replace(/承接北方边郡遗漏修正：起点值\s*5\.8→6\.6，加权值\s*-3\.48→-3\.96；终局门下档位与得分率不变。?/g, "补齐北方边郡材料后，政权终结这一结论不变，因此控制范围等级仍维持当前判断。")
      .replace(/终局门覆盖任内阶段性占领或扩域尝试。?/g, "政权终结后，任内阶段性占领或扩域尝试不作为可移交成果。")
      .replace(/终局门命中；?/g, "政权终结，因此")
      .replace(/规模与控制强度：数值不变；北方边疆规范化。?/g, "北方边疆作为本项主要控制范围依据。")
      .replace(/规模与控制强度：数值不变；补齐逐区域账。?/g, "按各区域实际控制情况核对。")
      .replace(/规模与控制强度：数值不变；交趾、河西陇右、北方边郡均改为规范锚。?/g, "交趾、河西陇右与北方边郡作为本项主要控制范围依据。")
      .replace(/规模与控制强度：数值与得分率不变；旧唐代河西—陇右规范化为河西—陇右走廊。?/g, "河西—陇右走廊作为本项主要控制范围依据。")
      .replace(/原正式控制规模值为\d+(?:\.\d+)?，实际采用值为\d+(?:\.\d+)?；统一参照点后，客观加权值为\d+(?:\.\d+)?，对应正式值应为\d+(?:\.\d+)?，但第三项有效采用比例仍为0。?/g, "相关控制成果已在奠基与统一项计入，本项不再重复计入。")
      .replace(/旧1\.3→1\.3混淆西南与交州，并漏记北方边郡和启民属部。重建客观库存为2\.4→4\.2；其中602交州0\.8作为统一尾链由第一项计入，第三项有效加权值=2\.76-0\.8=1\.96，实际控制范围率44→60。?/g, "重新核对西南、交州、北方边郡与启民部后，本人窗口内实际控制范围有明显扩大；602年交州属于统一尾链，已由奠基与统一项计入，本项不重复计算。")
      .replace(/旧账错误按靖康覆亡把赵佶终点值直接清零，采用比例29；修正终局时点并保留西北真实扩张后升至60。?/g, "按赵佶实际退位时点判断，不把1127年的靖康覆亡倒推到1126年；退位前已经形成的西北控制成果仍计入。")
      .replace(/有效率仍0，但旧0→0改为0\.725→0，真实表达终局退控。?/g, "任期内实际控制继续收缩，并在政权终结时归零。")
      .replace(/仍为0，但从错误0→0重建为真实\d+(?:\.\d+)?→0的大规模边疆退控。?/g, "重新核对后，确认任内发生大规模边疆退控并最终归零。")
      .replace(/旧0\.65→2\.1使用安南临时0\.5尺度；规范后0\.8→2\.4，加权值\s*1\.71→1\.92，得分率仍60。?/g, "按统一口径重新核对安南及相关边疆控制后，当前控制范围等级不变。")
      .replace(/规模与控制强度：旧账仅以1\.3→0并启用按终局崩溃强制清零。现改为从杨坚真实4\.2交班库存逐区域核退出；吐谷浑、伊吾阶段新增另存峰值但不进入618终点。最终实际控制范围率仍0，但不是由终局标签强制清零。?/g, "按杨坚交班时的实际控制存量逐区域核对；吐谷浑、伊吾虽有阶段新增，但至618年均未形成可保留的终点控制，因此实际控制范围归零。")
      .replace(/执行终局门后/g, "按政权终结时的实际控制结果判断后")
      .replace(/依终局门归零/g, "因政权终结且无可移交成果而归零")
      .replace(/本人可本人责任主干/g, "本人可归责的主干成果")
      .replace(/跨阶梯变化/g, "跨公开等级变化")
      .replace(/真实\d+(?:\.\d+)?边疆库存/g, "既有边疆控制存量")
      .replace(/不使用终局\s*强制修正/g, "按政权终结时的实际控制结果判断")
      .replace(/统一执行终局门/g, "按政权终结时的实际控制结果判断")
      .replace(/依全包及主要方向封顶维持/g, "综合全部方向后维持")
      .replace(/按用户冻结规则/g, "按当前固定口径")
      .replace(/按军事体系整体第([0-5])级重大胜绩硬门封顶军事体系整体第([0-5])级。?/g, (_, ceiling, actual) => `尚未达到${thirdGradeText(ceiling)}所需的重大体系胜绩条件，军事体系整体维持${thirdGradeText(actual)}。`)
      .replace(/正式军事体系按\d+条当前任务与\d+条仅作能力证据支撑三轴([0-5])档/g, (_, level) => `现有正式任务与补充能力证据共同支持三方面均为${thirdGradeText(level)}`)
      .replace(/当前第三项成本清单将其标记为不适用。?/g, "当前本项不单独结算军事代价。")
      .replace(/故客观变动[+-]?\d+档，第三项可本人责任变动取0档。?/g, "客观状态确有改善，但相关创业统一主链已由奠基与统一项计入，本项不再重复计算本人收益。")
      .replace(/得分率不变；删除长江内线伪实际控制范围对象，改用淮河、荆湖北缘、川陕三个真实外部边疆扇区。?/g, "重新核对后，只把淮河、荆湖北缘和川陕三个真实外部边疆方向计入实际控制范围。")
      .replace(/固定父卡将/g, "正式任务记录将")
      .replace(/战略安全净变化链亦裁定/g, "相关正式材料也认定")
      .replace(/战略安全净变化底账/g, "相关正式记录")
      .replace(/当前军事体系项无独立体系压力父周期；本人物现档来自能力专用\/完整任期无压力等既有路由，父周期归并没有新增输入。?/g, "当前没有可与创业统一主链分离的独立体系压力任务；现有等级主要依据能力证据与完整任期表现，任务归并未改变判断。")
      .replace(/同链安全态势\/控制成果\/战略安全净变化退出，仅留军事体系\s*仅作能力证据/g, "同一主链的安全态势和控制成果不在本项重复计入；相关战事只保留为军事体系能力证据")
      .replace(/按当前评定用户指定范围，不重新审查该状态的跨项来源；只确认没有独立军事体系档需要重新定级。?/g, "相关战争成本已按评价边界在其他项目处理，本项不重复结算。")
      .replace(/父卡/g, "正式任务记录")
      .replace(/不生成本人改善信用/g, "不计为本人改善成果")
      .replace(/战略安全净变化链亦记皇帝具体成果责任未建立/g, "现有材料也未能确认皇帝本人对这一改善承担明确成果责任")
      .replace(/剥离创业统一重复计分后/g, "扣除已经由奠基与统一项承担的创业统一成果后")
      .replace(/并通过军事体系整体第([0-5])级条件/g, (_, level) => `并达到军事体系整体${thirdGradeText(level)}所需条件`)
      .replace(/早期\d+条仅保留能力证据/g, "早期相关任务只作为能力证据")
      .replace(/回灌/g, "重复计入")
      .replace(/关键证据仍有缺口缺口保留/g, "关键证据仍有缺口")
      .replace(/轴5必须由第三项本体重大体系胜绩复验/g, "S档必须由本项自身的重大体系胜绩再次验证")
      .replace(/第三项军事体系军事体系正证/g, "本项军事体系的正向证据")
      .replace(/军事体系军事体系/g, "军事体系")
      .replace(/第三项本体/g, "本项自身")
      .replace(/第三项(?!现期)/g, "本项")
      .replace(/第一项/g, "奠基与统一项")
      .replace(/最终([0-5])\/\1\/\1、军事体系整体第\1级。?/g, (_, level) => `三方面均为${thirdGradeText(level)}。`)
      .replace(/军事体系整体第([0-5])级维持\d+/g, (_, level) => `军事体系整体维持${thirdGradeText(level)}`)
      .replace(/重大失败不是独立倍增计票/g, "重大失败不会因事件拆分而重复加重判断")
      .replace(/不重复计算安全态势项宏观边疆态势/g, "不重复计算已经在安全态势中判断的宏观边疆变化")
      .replace(/正式摘要明确本方兵团对象、分母和(\d{4})本人重大决策责任已证实，核心兵团毁损分母仍缺/g, "现有材料已能确认本方兵团对象与$1年的本人重大决策责任，但核心兵团总量及毁损比例仍缺直接证据")
      .replace(/两路径复核/g, "升级条件核对")
      .replace(/内部链覆盖缺口/g, "材料覆盖缺口")
      .replace(/已过([^；。]{1,28})门/g, "已达到$1所需条件")
      .replace(/补门/g, "补足该条件")
      .replace(/不上推/g, "不提高到")
      .replace(/底账/g, "正式记录")
      .replace(/现行贡献类型为/g, "当前成果类型为")
      .replace(/本包事实/g, "本项已经确认的事实")
      .replace(/控制包/g, "控制成果")
      .replace(/重复交付与恢复/g, "多次维持并在受压后恢复")
      .replace(/按压力保全上限裁/g, "受重大压力下保全的等级上限约束，")
      .replace(/。[^。]{0,16}\s+主要安全威胁与战略主动（主要威胁能力与战略主动）本人责任判断：/g, "。")
      .replace(/。[^。]{0,16}\s+防线协同与战略纵深（边界、门户、纵深与缓冲体系）本人责任判断：/g, "。")
      .replace(/维持主要本人责任0\.75/g, "维持本人主要责任")
      .replace(/本人对后续(恶化|改善)主要本人责任[+-]?\d+(?:\.\d+)?档。?/g, (_, direction) => `本人对后续${direction}承担主要责任。`)
      .replace(/主导国家层面的网络建设，取1；/g, "主导国家层面的网络建设，按本人主要责任计入；")
      .replace(/当前结果先得到\s*[\d.]+%\s*的得分率，合成时采用\s*([\d.]+)%。?/g, "当前等级进入合成时采用 $1%。")
      .replace(/档位(?:和|与)得分率不变/g, "档位和合成比例不变")
      .replace(/得分率/g, "合成比例")
      .replace(/不把([^，。；]+?)损失回填十万或核心门/g, "不把$1任内损失计入本人，也不据此补足更高成本条件")
      .replace(/不回填([^，。；]+)/g, "不把$1重复计入本人")
      .replace(/核心门/g, "更高成本条件")
      .replace(/回填/g, "重复计入")
      .replace(/[，；,;]?故客观变动[+-]?\d+档中取[+-]?\d+(?:\.\d+)?档。?/g, "。")
      .replace(/军事成本为第([0-7一二三四五六七])级(高位|中位|低位|极端上沿)/g, (_, level, position) => `军事成本为${thirdCostText(level)}、${position}`)
      .replace(/军事成本(?:达到)?第([0-7一二三四五六七])级/g, (_, level) => thirdCostText(level))
      .replace(/军事成本第([0-7一二三四五六七])级/g, (_, level) => thirdCostText(level));
    if (isCost) {
      text = text.replace(/第([0-7一二三四五六七])级/g, (_, level) => thirdCostText(level));
    } else {
      text = text
        .replace(/第([0-5])级/g, (_, level) => thirdGradeText(level))
        .replace(/第([一二三四五])级/g, (_, level) => thirdGradeText(THIRD_CN_LEVEL[level]));
    }
    text = text
      .replace(/由([0-5])档升至([0-5])档/g, (_, from, to) => `由${thirdGradeText(from)}升至${thirdGradeText(to)}`)
      .replace(/(?<![\d.])([0-5])→([0-5])档/g, (_, from, to) => `${thirdGradeText(from)}→${thirdGradeText(to)}`)
      .replace(/(?<![\d.])([0-5])→([0-5])(?![\d.])/g, (_, from, to) => `${thirdGradeText(from)}→${thirdGradeText(to)}`)
      .replace(/三轴(?:维持)?([0-5])\/\1\/\1/g, (_, level) => `三方面均为${thirdGradeText(level)}`)
      .replace(/(支持|阻断|维持|压至|达到)([0-5])档/g, (_, verb, level) => `${verb}${thirdGradeText(level)}`)
      .replace(/([0-5])档(高位|中位|低位)/g, (_, level, position) => `${thirdGradeText(level)}${position}`)
      .replace(/([一二三四五六七])档本人改善/g, (_, count) => `${count}个等级的本人改善`)
      .replace(/(实战任务交付|持续作战与任务承载|军事体系可靠性)=([0-5])/g, (_, label, level) => `${label}为${thirdGradeText(level)}`)
      .replace(/(实战任务交付|持续作战与任务承载|军事体系可靠性)维持([0-5])/g, (_, label, level) => `${label}维持${thirdGradeText(level)}`)
      .replace(/故?客观变动[+-]?\d+档按[+-]?\d+档本人责任/g, "相应状态变化按本人责任计入")
      .replace(/第三项独立计入/g, "本项计入")
      .replace(/第三项独立方向/g, "本项")
      .replace(/第三项只读/g, "本项只计")
      .replace(/(实际控制范围|战略成果价值|控制成果稳定性)为当前结果为/g, "$1当前为")
      .replace(/\bA1主要安全威胁与战略主动/g, "主要安全威胁与战略主动")
      .replace(/\bA2防线协同与战略纵深/g, "防线协同与战略纵深")
      .replace(/\bB1实际控制范围/g, "实际控制范围")
      .replace(/\bB1控制规模/g, "控制范围")
      .replace(/\bB2战略成果价值/g, "战略成果价值")
      .replace(/\bB2战略价值/g, "战略价值")
      .replace(/\bB4控制成果稳定性/g, "控制成果稳定性")
      .replace(/\bB4交班成熟度/g, "成果稳定性")
      .replace(/\bA1\b/g, "主要安全威胁")
      .replace(/\bA2\b/g, "防线与纵深")
      .replace(/\bB1\b/g, "控制范围")
      .replace(/\bB2\b/g, "战略价值")
      .replace(/\bB4\b/g, "成果稳定性")
      .replace(/三轴/g, "三方面")
      .replace(/父周期仅完成边界证实，任务成员与独立父周期结构未变；没有产生新的升降档理由。?/g, "复核后，既有任务边界与独立任务划分不变；没有新增升降档依据。")
      .replace(/父周期/g, "独立任务周期")
      .replace(/([0-5])\/\1\/\1维持/g, (_, level) => `三方面维持${thirdGradeText(level)}`)
      .replace(/(?:三方面)?([0-5])\/([0-5])\/([0-5])(?:维持|不变)/g, (_, delivery, endurance, reliability) => `实战任务交付${thirdGradeText(delivery)}、持续作战${thirdGradeText(endurance)}、体系可靠性${thirdGradeText(reliability)}`)
      .replace(/(^|[^\d])([0-5])\/([0-5])\/([0-5])(?=$|[^\d])/g, (_, prefix, delivery, endurance, reliability) => `${prefix}实战任务交付${thirdGradeText(delivery)}、持续作战${thirdGradeText(endurance)}、体系可靠性${thirdGradeText(reliability)}`)
      .replace(/实际控制范围全量复核已确认最终同级率/g, "现有正式复核维持当前控制范围判断")
      .replace(/只作仅作能力证据能力证据/g, "只作能力证据")
      .replace(/能力证据能力证据/g, "能力证据")
      .replace(/旧起点值/g, "此前接手时控制存量")
      .replace(/旧终点值/g, "此前结束时控制存量")
      .replace(/旧加权值/g, "此前综合控制量")
      .replace(/起点值/g, "接手时控制存量")
      .replace(/终点值/g, "结束时控制存量")
      .replace(/(?:第三项有效|客观|有效)?加权值/g, "综合控制量")
      .replace(/实际采用值/g, "本项实际采用值")
      .replace(/采用比例/g, "合成比例")
      .replace(/实际控制范围率/g, "控制范围合成比例")
      .replace(/重建客观库存/g, "重新核对控制存量")
      .replace(/客观起终库存/g, "接手与结束时的控制存量")
      .replace(/交班库存/g, "任期结束时可移交的控制存量")
      .replace(/继承库存/g, "继承控制存量")
      .replace(/真实库存/g, "实际控制存量")
      .replace(/控制范围合成比例\s*(\d+(?:\.\d+)?)→(\d+(?:\.\d+)?)/g, "控制范围合成比例由 $1% 调整为 $2%")
      .replace(/合成比例\s*(\d+(?:\.\d+)?)→(\d+(?:\.\d+)?)/g, "合成比例由 $1% 调整为 $2%")
      .replace(/合成比例仍\s*(\d+(?:\.\d+)?)(?![%\d.])/g, "合成比例仍为$1%")
      .replace(/合成比例\s*(\d+(?:\.\d+)?)(?![%\d.])/g, "合成比例 $1%")
      .replace(/机械落/g, "据此定为")
      .replace(/第三项现期/g, "本项当前窗口")
      .replace(/仅按军事体系规定作为能力专用证据/g, "只作为军事体系判断的补充证据")
      .replace(/军事体系整体([SABCDE]档)稀缺条件成立/g, "军事体系整体满足$1的高档条件")
      .replace(/封顶([0-5])档/g, (_, level) => `最高计至${thirdGradeText(level)}`)
      .replace(/([SABCDE]档)\s+(高位|中位|低位)/g, "$1$2")
      .replace(/受([SABCDE]档)上限约束/g, "最高不超过$1")
      .replace(/本轴客观([SABCDE]档)→\1，无正向跨档/g, "本轴从接手到结束均为$1，未发生正向跨档")
      .replace(/不生成变化分\s+没有确认本人造成的状态变化/g, "不产生变化分；现有材料没有确认本人造成状态变化")
      .replace(/结果\/成本/g, "结果与成本")
      .replace(/普通军事代价为不适用或尚未定级。当前本项不单独结算军事代价。/g, "本项不单独结算军事代价。")
      .replace(/改善成果\s+本人责任按现有材料区分/g, "改善成果。本人责任按现有材料区分")
      .replace(/。。+/g, "。");
    if (!isCost) {
      text = text
        .replace(/(^|[^A-Za-z0-9_.])([0-5])档/g, (_, prefix, level) => `${prefix}${thirdGradeText(level)}`)
        .replace(/规模与控制强度：/g, "");
    }
    return cleanNetText(text);
  }

  function thirdItemPublicText(item, value) {
    let text = thirdPublicText(value, item?.label || "");
    if (!item || !["A1","A2"].includes(item.label)) return text;
    const transition = String(item.grade || "").match(/([0-5])\s*→\s*([0-5])档/);
    if (!transition) return text;
    const endGrade = thirdGradeText(transition[2]);
    return text
      .replace(/结束时未单列等级安全水平/g, `结束时${endGrade}安全水平`)
      .replace(/结束时为未单列等级/g, `结束时为${endGrade}`);
  }
  const SECOND_PUBLIC_GROUPS = new Set(["method", "finance", "handoff"]);
  const CIV_PUBLIC_DIRECTION = {POSITIVE:"正向",NEGATIVE:"负向",BALANCED:"正负相抵"};
  const CIV_PUBLIC_POSITION = {HIGH:"高位",MID:"中位",LOW:"低位",HIGHEST:"极端上沿"};
  const CIV_PUBLIC_MAGNITUDE = {
    1:"局部、短期或低强度变化",
    2:"清晰但有限的变化",
    3:"主要领域的稳定改变",
    4:"跨场景或系统性改变",
  };
  const CIV_PUBLIC_POINTS = {
    1:{LOW:1,MID:1.5,HIGH:2},
    2:{LOW:3,MID:4,HIGH:5},
    3:{LOW:8,MID:10,HIGH:12},
    4:{LOW:16,MID:20,HIGH:24},
  };
  const THIRD_COST_FACTOR = {
    0:{LOW:1.0,MID:1.0,HIGH:1.0},
    1:{LOW:1.0,MID:0.995,HIGH:0.99},
    2:{LOW:0.985,MID:0.98,HIGH:0.975},
    3:{LOW:0.965,MID:0.95,HIGH:0.935},
    4:{LOW:0.90625,MID:0.875,HIGH:0.84375},
    5:{LOW:0.7975,MID:0.745,HIGH:0.6925},
    6:{LOW:0.62375,MID:0.545,HIGH:0.44875},
    7:{LOW:0.35,MID:0.24,HIGH:0.12,HIGHEST:0.0},
  };

  function thirdBasisParts(value, itemLabel = "") {
    const text = thirdPublicText(value, itemLabel);
    if (!text) return [];
    return (text.match(/[^。！？；]+[。！？；]?/g) || [text]).map(part => part.trim()).filter(Boolean);
  }

  function thirdBasisMarkup(value, itemLabel = "") {
    const parts = thirdBasisParts(value, itemLabel);
    if (!parts.length) return "";
    if (parts.length === 1) return `<p class="net-material-body">${esc(parts[0])}</p>`;
    return `<div class="label">裁决说明</div><ul class="net-third-basis-list">${parts.map(part => `<li>${esc(part)}</li>`).join("")}</ul>`;
  }

  function civilizationMagnitudeText(level, direction = "") {
    const n = typeof level === "string" && THIRD_CN_LEVEL[level] != null ? THIRD_CN_LEVEL[level] : Number(level);
    if (!Number.isInteger(n) || !CIV_PUBLIC_MAGNITUDE[n]) return String(level || "");
    if (n === 4 && direction === "POSITIVE") return "跨场景的新范式变化";
    if (n === 4 && direction === "NEGATIVE") return "系统性破坏";
    return CIV_PUBLIC_MAGNITUDE[n];
  }

  function civilizationPublicText(value) {
    let text = cleanNetText(value);
    if (!text) return "";
    const magnitude = (level, direction = "") => civilizationMagnitudeText(level, direction);
    return text
      .replace(/净文明影响幅度第0级/g, "正负相抵，净调整为0")
      .replace(/原理由中的相对变化第3级与文明影响幅度第3级为过期表述。?/g, "此前较高等级表述已不再采用。")
      .replace(/补强为负向变化第2(?:级\.5|\.5级)/g, "共同使负向变化在清晰但有限基础上进一步强化")
      .replace(/负向变化第2(?:级\.5|\.5级)/g, "负向变化在清晰但有限基础上进一步强化")
      .replace(/正向变化第2(?:级\.5|\.5级)/g, "正向变化在清晰但有限基础上进一步强化")
      .replace(/文明影响幅度第0级/g, "正负相抵，净调整为0")
      .replace(/不进相对变化第([1-4一二三四])级/g, (_, level) => `不足以达到${magnitude(level)}`)
      .replace(/不能升相对变化第([1-4一二三四])级/g, (_, level) => `不足以达到${magnitude(level)}`)
      .replace(/不构成相对变化第([1-4一二三四])级禁入/g, (_, level) => `本身不会自动排除${magnitude(level)}`)
      .replace(/重大负向限制第([1-4一二三四])级/g, (_, level) => `重大负向限制达到${magnitude(level, "NEGATIVE")}`)
      .replace(/正向变化第([1-4一二三四])级/g, (_, level) => `正向变化达到${magnitude(level, "POSITIVE")}`)
      .replace(/负向变化第([1-4一二三四])级/g, (_, level) => `负向变化达到${magnitude(level, "NEGATIVE")}`)
      .replace(/净文明影响幅度第([1-4一二三四])级/g, (_, level) => `净影响为${magnitude(level)}`)
      .replace(/影响幅度第([1-4一二三四])级/g, (_, level) => `影响幅度为${magnitude(level)}`)
      .replace(/第([1-4一二三四])级影响幅度/g, (_, level) => magnitude(level))
      .replace(/相对变化第([1-4一二三四])级/g, (_, level) => magnitude(level))
      .replace(/结果方向未单列[：:]?/g, "正负变化并存：")
      .replace(/相对既有状态[：:]/g, "比较起点：")
      .replace(/责任范围按现有材料区分。?/g, "")
      .replace(/本人窗口内的责任按事实区分。?/g, "")
      .replace(/本人直接委托并提供支持。?/g, "本人直接委托并提供支持。")
      .replace(/补充限制[：:]/g, "限制：")
      .replace(/故本知识包按轴边界撤资格，保留史实。?/g, "因此该材料保留为背景，但不再单独形成本轴调整。")
      .replace(/撤销本包计分资格/g, "该材料不再单独形成调整")
      .replace(/撤销本包/g, "该材料不再单独计入")
      .replace(/本包未证成/g, "该项材料尚未证明")
      .replace(/本包/g, "该项材料")
      .replace(/现包/g, "当前材料")
      .replace(/原包/g, "原有材料")
      .replace(/旧包/g, "原有材料")
      .replace(/新包/g, "新增材料")
      .replace(/另包/g, "另一项材料")
      .replace(/不作为该项材料普通限制吞并/g, "不与该项材料的普通限制合并")
      .replace(/变化另一项材料共同使/g, "变化与另一项材料共同使")
      .replace(/扩搜新证/g, "新增材料")
      .replace(/计分资格/g, "单独调整依据")
      .replace(/同轴禁毁负包/g, "同一维度中的禁毁负向材料")
      .replace(/同一正包/g, "同一组正向材料")
      .replace(/同包/g, "同组材料")
      .replace(/负包/g, "负向材料")
      .replace(/正包/g, "正向材料")
      .replace(/独立增强包/g, "独立加成")
      .replace(/独立负(?=清晰|主要|广泛|根本性|相对变化)/g, "独立负向")
      .replace(/不在第四项复制军事损益/g, "不在文明与国家整合项重复计算军事得失")
      .replace(/退出第四项/g, "不在文明与国家整合项重复计入")
      .replace(/退出本轴/g, "不在本轴重复计入")
      .replace(/废诽谤妖言罪的法源及受理边界归第二项制度共同体与社会整合；?/g, "废除诽谤、妖言罪的制度与受理边界变化已由相关治理材料承担；")
      .replace(/诏令目的涉及来谏，但不能单靠诏令再算战略成果价值反馈结果，更不独证知识文本或教学网络变化。?/g, "诏令虽有鼓励进谏的目的，但仅凭诏令本身不能证明已经形成实际反馈效果，也不能证明知识文本或教学网络发生独立变化。")
      .replace(/归第二项制度共同体与社会整合/g, "归入相关制度与社会治理材料")
      .replace(/战略成果价值反馈结果/g, "已经形成实际反馈效果")
      .replace(/归第二项社会安全/g, "归入治国成效中的社会安全")
      .replace(/归第二项反馈纠错与权力约束/g, "归入治国成效中的反馈与约束")
      .replace(/轴净/g, "本轴综合")
      .replace(/净轴复核为/g, "综合判断为")
      .replace(/净轴/g, "综合判断")
      .replace(/压低净带位/g, "降低综合档位")
      .replace(/净带位/g, "综合档位")
      .replace(/取中位，撤去原高位/g, "取中位，不再维持此前高位")
      .replace(/撤去普通反证负向变化达到/g, "普通反证不足以另列")
      .replace(/撤去原高位/g, "不再维持此前高位")
      .replace(/原高位持续性不足/g, "此前高位所需的持续性不足")
      .replace(/硬门/g, "强约束")
      .replace(/硬负记录/g, "明确负向记录")
      .replace(/硬负向/g, "强负向")
      .replace(/定文明影响幅度为/g, "综合判断为")
      .replace(/保文明影响幅度为/g, "综合保留为")
      .replace(/本人出口无据/g, "缺少本人任内实际结果依据")
      .replace(/不得以未知写成/g, "不能在证据不足时写成")
      .replace(/共同限制带位/g, "共同限制档内位置")
      .replace(/限制带位/g, "限制档内位置")
      .replace(/保有限正向变化/g, "形成有限正向变化")
      .replace(/保强迁强负向/g, "强迁仍属强负向")
      .replace(/同窗文字标准化/g, "同轴文字标准化")
      .replace(/同账/g, "在同一维度合并判断")
      .replace(/作净算/g, "合并判断")
      .replace(/回填/g, "重复计入本人")
      .replace(/倒算本人/g, "追溯计入本人")
      .replace(/倒算给/g, "追溯计入")
      .replace(/另定整数负向变化/g, "另定为独立负向变化")
      .replace(/轴级/g, "本轴")
      .replace(/轴正负相抵/g, "本轴综合正负相抵")
      .replace(/不足以洗掉/g, "不足以抵消")
      .replace(/\s+；/g, "；")
      .replace(/。；/g, "；")
      .replace(/。。+/g, "。")
      .replace(/\s+/g, " ")
      .trim();
  }

  function civilizationBasisMarkup(value) {
    const text = civilizationPublicText(value);
    if (!text) return "";
    const parts = (text.match(/[^。！？；]+[。！？；]?/g) || [text]).map(part => part.trim()).filter(Boolean);
    if (parts.length === 1) return `<p class="net-material-body">${esc(parts[0])}</p>`;
    return `<div class="label">裁决说明</div><ul class="net-third-basis-list">${parts.map(part => `<li>${esc(part)}</li>`).join("")}</ul>`;
  }

  function civilizationPublicStatus(item, formalLevel = "") {
    const parts = String(item?.grade || "").split("/").map(value => value.trim());
    const direction = CIV_PUBLIC_DIRECTION[parts[0]] || "";
    if (parts[0] === "BALANCED" || parts[1] === "CIV0") return "正负相抵 · 净调整为0";
    const magnitude = parts[1]?.match(/^CIV([1-4])$/);
    const level = magnitude ? civilizationMagnitudeText(magnitude[1], parts[0]) : civilizationPublicText(formalLevel);
    const position = CIV_PUBLIC_POSITION[parts[2]] || "";
    return [direction, level, position].filter(Boolean).join(" · ");
  }

  function civilizationExactHow(item, fallback) {
    const parts = String(item?.grade || "").split("/").map(value => value.trim());
    if (parts[0] === "BALANCED" || parts[1] === "CIV0") {
      return "正向与负向材料在本轴净算后相抵，因此本轴调整为0分。";
    }
    const magnitude = parts[1]?.match(/^CIV([1-4])$/);
    const position = parts[2];
    const points = magnitude ? CIV_PUBLIC_POINTS[Number(magnitude[1])]?.[position] : null;
    const direction = CIV_PUBLIC_DIRECTION[parts[0]] || "";
    if (points == null || !direction) return fallback;
    const signed = parts[0] === "NEGATIVE" ? -points : points;
    const label = civilizationMagnitudeText(magnitude[1], parts[0]);
    return `“${label}”的${CIV_PUBLIC_POSITION[position] || position}固定对应${points}分；方向为${direction}，所以当前调整为${signed > 0 ? "+" : ""}${signed}分。`;
  }

  function thirdCostExactHow(item, fallback) {
    const match = String(item?.grade || "").match(/\bC([0-7])\s*\/\s*(LOW|MID|HIGH|HIGHEST)\b/i);
    if (!match) return fallback;
    const level = Number(match[1]);
    const position = match[2].toUpperCase();
    const factor = THIRD_COST_FACTOR[level]?.[position];
    if (factor == null) return fallback;
    const debit = 80 * (1 - factor);
    const shown = Number(debit.toFixed(1));
    return `固定成本系数为${factor}。扣分 = 80 × (1 − ${factor}) = ${shown}分。`;
  }

  function strategicAxisExactHow(item, groupItems) {
    const grade = String(item?.grade || "").match(/([0-5])\s*→\s*([0-5])档/);
    const current = grade
      ? `当前状态是接手${thirdGradeText(grade[1])} → 结束${thirdGradeText(grade[2])}`
      : "";
    const formalCurrent = thirdPublicText(item?.reader_how || "", item?.label || "");
    const subtotal = thirdPublicText(groupItems.get("A120")?.reader_how || "", "A120");
    return `“轨迹值”只是计分中间值，不是另一项评价。计算时 E=0、D=1、C=2、B=3、A=4、S=5；0—5只是在公式中的档位权重，公开裁决仍使用 E—S，并不是另一套数字档位。轨迹值 = 10 × 结束档位数值 + 14 × 本人可归责档差 + 专项信用 − 负向调整，并限制在0—100；本轴分数 = 0.6 × 轨迹值。专项信用、负向调整和最终分数均直接读取正式裁决，不由阅读层反推中间值。${current ? " " + current + "。" : ""}${formalCurrent ? " 当前人物正式结算记录：" + formalCurrent : ""}${subtotal ? " 两个战略安全轴最后直接相加；两轴小计正式记录：" + subtotal : ""}`;
  }

  function detailedHowText(item, groupKey, how, record) {
    const groupItems = new Map((record?.net?.component_details?.[groupKey] || []).map(entry => [entry.label, entry]));
    if (groupKey === "strategic" && ["A1","A2"].includes(item.label)) {
      return strategicAxisExactHow(item, groupItems);
    }
    if (groupKey === "strategic" && ["B1","B2","B4"].includes(item.label)) {
      const b1 = groupItems.get("B1");
      const b2 = groupItems.get("B2");
      const b4 = groupItems.get("B4");
      const total = groupItems.get("B80");
      const current = [b1?.applied_value, b2?.applied_value, b4?.applied_value, total?.value].every(value => value != null)
        ? `当前三项实际采用率为控制范围 ${b1.applied_value}%、战略价值 ${b2.applied_value}%、交班成熟度 ${b4.applied_value}%；正式合成结果为 ${total.value}分。`
        : "";
      return `三项先各自形成得分率；控制范围与战略价值按55%/45%合成，再由成果稳定性修正。${current ? " " + current : ""} 当前本项：${how}`;
    }
    if (groupKey === "civilization") return civilizationExactHow(item, how);
    return how;
  }

  function scoreHowDetails(item, groupKey, how, formalLevel, record) {
    if (groupKey === "military" && item.label === "普通成本扣分") {
      const formula = thirdCostExactHow(item, "");
      return formula ? `<details class="net-score-how"><summary>普通军事代价怎样换算</summary>${prose(formula)}</details>` : "";
    }
    if (groupKey === "military" && item.label === "ML扣分") return "";
    if (!how && !formalLevel) return "";
    const status = groupKey === "civilization" ? civilizationPublicStatus(item, formalLevel) : formalLevel;
    const result = netValue(item, groupKey);
    const detailed = detailedHowText(item, groupKey, how, record);
    const rows = [
      status ? ["当前裁决", status] : null,
      detailed ? ["换算规则", detailed] : null,
      result ? ["当前结果", result] : null,
    ].filter(Boolean);
    return `<details class="net-score-how"><summary>这个分怎么算？</summary><dl>${rows.map(([label,value]) => `<dt>${esc(label)}</dt><dd>${esc(value)}</dd>`).join("")}</dl></details>`;
  }

  function metricMaterialCards(item, groupKey) {
    if (!MATERIAL_CARD_GROUPS.has(groupKey)) return "";
    const evidence = Array.isArray(item.reader_public_evidence_items) ? item.reader_public_evidence_items : [];
    if (!evidence.length) return "";
    const thirdItem = groupKey === "strategic" || groupKey === "military";
    const fourthItem = groupKey === "civilization";
    const militaryCost = groupKey === "military" && ["普通成本扣分", "ML扣分"].includes(item.label);
    const repeatedLevel = militaryCost && item.public_level_label ? item.public_level_label + "。" : "";
    const format = value => thirdItem ? thirdItemPublicText(item, value) : fourthItem ? civilizationPublicText(value) : cleanNetText(value);
    const cards = evidence.map(entry => {
      const title = format(entry?.public_label || entry?.public_role || "正式裁决材料");
      const role = format(entry?.public_role || "");
      const direction = format(entry?.public_direction || "");
      const coverage = format(entry?.public_source_coverage || "");
      const tags = Array.isArray(entry?.public_tags) ? entry.public_tags.map(format).filter(Boolean) : [];
      const chips = [...new Set([role, direction, coverage, ...tags].filter(Boolean))]
        .map(value => `<span class="net-material-chip">${esc(value)}</span>`).join("");
      const rawBasis = String(entry?.public_basis || "");
      const basis = format(repeatedLevel && rawBasis.startsWith(repeatedLevel) ? rawBasis.slice(repeatedLevel.length) : rawBasis);
      const boundary = format(entry?.public_boundary || "");
      const basisMarkup = thirdItem
        ? thirdBasisMarkup(basis, "")
        : fourthItem
          ? civilizationBasisMarkup(entry?.public_basis || "")
          : (basis ? `<p class="net-material-body">${esc(basis)}</p>` : "");
      return `<li class="net-material-card"><div class="net-material-head"><strong>${esc(title)}</strong>${chips ? `<span class="net-material-meta">${chips}</span>` : ""}</div>${basisMarkup}${boundary ? `<details class="net-material-boundary"><summary>该材料的范围与边界</summary><p>${esc(boundary)}</p></details>` : ""}</li>`;
    }).join("");
    const hasSourceCoverage = evidence.some(entry => format(entry?.public_source_coverage || ""));
    const coverageNote = hasSourceCoverage
      ? '<p class="subline net-source-coverage-note">“来源覆盖”只表示当前公开证据包的来源是否足够，不表示材料强度、结果方向或得分高低。</p>'
      : "";
    return cards ? `<div class="label">正式裁决材料</div>${coverageNote}<ul class="net-material-list">${cards}</ul>` : "";
  }

  function metricDetail(item, record, groupKey = "", sharedResponsibility = "", sharedBRules = false) {
    if (item.reader_public_fourth_c) {
      return `<article id="net-group-c" class="fourth-c-authored">${globalThis.FourthItemCReading.heading(item)}${globalThis.FourthItemCReading.html(item, record)}</article>`;
    }
    if (item.reader_public_fourth_b) {
      return `<article id="net-group-b" class="fourth-b-authored">${globalThis.FourthItemBReading.heading(item)}${globalThis.FourthItemBReading.html(item, record)}</article>`;
    }
    if (item.reader_public_fourth_a) {
      return `<article id="net-group-a" class="fourth-a-authored">${globalThis.FourthItemAReading.heading(item)}${globalThis.FourthItemAReading.html(item, record)}</article>`;
    }
    if (item.reader_public_third_c) {
      return `<article class="third-c-authored">${globalThis.ThirdItemCReading.heading(item)}${globalThis.ThirdItemCReading.html(item, record)}</article>`;
    }
    if (item.reader_public_b && globalThis.ThirdItemBReading) {
      return `<article class="third-b-authored">${globalThis.ThirdItemBReading.heading(item)}${globalThis.ThirdItemBReading.html(item, record, {sharedRules: sharedBRules})}</article>`;
    }
    if (item.reader_public_a && globalThis.ThirdItemAReading) {
      return `<article class="third-a-authored"><div class="component"><strong>${esc(item.public_component_label)}</strong><b>${esc(item.value)} / 60 分</b></div>${globalThis.ThirdItemAReading.html(item, record, sharedResponsibility)}</article>`;
    }
    if (item.reader_public_c && globalThis.SecondItemCReading) {
      const title = {"C1民生":"民生", "C2经济财政":"经济财政", "C3社会安全":"社会安全", "C4恢复与成本":"恢复与额外代价"}[item.label];
      const grade = String(item.grade || "").match(/C[123]-([1-6])/);
      const display = grade ? `${["E","D","C","B","A","S"][Number(grade[1])-1]}档` : `${Number(item.value)>0 ? "+" : ""}${item.value} 分（净调整）`;
      return `<details class="net-metric-detail net-c-authored" data-second-source-label="${esc(item.label)}"><summary><span><strong>${esc(title)}</strong></span><b>${esc(display)}</b></summary><div class="net-metric-body">${globalThis.SecondItemCReading.html(item)}</div></details>`;
    }
    const displayLabel = item.public_component_label || item.label;
    const intro = netPublicIntro[displayLabel] || netPublicIntro[item.label] || "";
    if (SECOND_PUBLIC_GROUPS.has(groupKey) && item.reader_kind === "judgment") {
      const audit = ["A制度建设", "B1官僚治理"].includes(item.label) ? "" : auditSourceBlock(item, record);
      const anchor = item.label === "B2反馈与约束" ? ' id="net-group-feedback"' : "";
      return `<details${anchor} class="net-metric-detail" data-second-source-label="${esc(item.label)}"><summary><span><strong>${esc(displayLabel)}</strong>${intro ? `<small>${esc(intro)}</small>` : ""}</span><b>${esc(netValue(item, groupKey))}</b></summary><div class="net-metric-body">${audit}</div></details>`;
    }
    const thirdItem = groupKey === "strategic" || groupKey === "military";
    const fourthItem = groupKey === "civilization";
    const formatPublic = value => ["A制度建设", "B1官僚治理"].includes(item.label) ? String(value || "") : thirdItem ? thirdItemPublicText(item, value) : fourthItem ? civilizationPublicText(value) : cleanNetText(value);
    const summary = formatPublic(item.reader_summary || "");
    const fullBasis = cleanNetText(item.reader_full_basis || "");
    const publicEvidence = Array.isArray(item.reader_public_evidence_items) ? item.reader_public_evidence_items : [];
    const highlights = publicEvidence.length
      ? publicEvidence.map(entry => {
        const label = formatPublic(entry?.public_label || entry?.public_role || "公开依据");
        const basis = formatPublic(entry?.public_basis || "");
        return basis ? `${label}：${basis}` : "";
      }).filter(Boolean)
      : (Array.isArray(item.reader_highlights) ? item.reader_highlights : [])
        .map(cleanNetText).filter(Boolean);
    const boundary = formatPublic(item.reader_boundary || "");
    const how = formatPublic(item.reader_how || "");
    const structuredMaterials = MATERIAL_CARD_GROUPS.has(groupKey) && publicEvidence.length > 0;
    const logic = structuredMaterials ? "" : summary;
    const formalLevel = MATERIAL_CARD_GROUPS.has(groupKey) ? formatPublic(item.public_level_label || "") : "";
    const formalLevelBase = formalLevel.replace(/^当前结果为\s*/, "");
    const repeatedPrefix = displayLabel + "为";
    const formalLevelDisplay = formalLevelBase.startsWith(repeatedPrefix)
      ? formalLevelBase.slice(repeatedPrefix.length)
      : formalLevelBase;
    const full = fullBasis && fullBasis !== summary
      ? `<details><summary>当前人物的完整裁决原文</summary>${prose(fullBasis)}</details>`
      : "";
    const materialCards = metricMaterialCards(item, groupKey);
    const summaryFold = structuredMaterials && summary && !publicEvidence.some(entry => formatPublic(entry?.public_basis || "") === summary)
      ? `<details class="net-material-summary"><summary>总体裁决摘要</summary>${prose(summary)}</details>`
      : "";
    const facts = materialCards || (highlights.length
      ? `<div class="label">关键事实</div><ul>${highlights.map(text => `<li>${esc(text)}</li>`).join("")}</ul>`
      : "");
    const limit = boundary && !(structuredMaterials && publicEvidence.some(entry => formatPublic(entry?.public_boundary || "") === boundary))
      ? materialCards
        ? `<details class="net-overall-boundary"><summary>总体范围与边界</summary>${prose(boundary)}</details>`
        : `<div class="label">限制与边界</div>${prose(boundary)}`
      : "";
    const formula = scoreHowDetails(item, groupKey, how, formalLevel, record);
    const secondSource = SECOND_PUBLIC_GROUPS.has(groupKey) ? ` data-second-source-label="${esc(item.label)}"` : "";
    return `<details class="net-metric-detail"${secondSource}><summary><span><strong>${esc(displayLabel)}</strong>${intro ? `<small>${esc(intro)}</small>` : ""}${formalLevelDisplay ? `<small class="net-formal-level">当前判断：${esc(formalLevelDisplay)}</small>` : ""}</span><b>${esc(netValue(item, groupKey))}</b></summary><div class="net-metric-body">${logic ? `<div class="label">当前人物结算逻辑</div>${prose(logic)}` : ""}${facts}${summaryFold}${limit}${formula}${full}${militarySourceCards(item.reader_military_sources, record)}${auditSourceBlock(item, record)}</div></details>`;
  }

  const PUBLIC_CALCULATION_KEEP = {
    method:new Set(["治理手段"]),
    finance:new Set(["治理结果"]),
    handoff:new Set(["交接得分"]),
    strategic:new Set(["A120","B80"]),
    military:new Set(["C50","实际扣分","第三项合计"]),
    civilization:new Set(["第四项调整"]),
  };

  function calculationBlock(items, groupKey = "") {
    const keep = PUBLIC_CALCULATION_KEEP[groupKey];
    const calculations = items.filter(item =>
      item.reader_kind === "calculation"
      && item.value != null
      && (!keep || keep.has(item.label))
    );
    if (!calculations.length) return "";
    const thirdItem = groupKey === "strategic" || groupKey === "military";
    return `<details class="net-calculations"><summary>本组小计怎么形成？</summary>${calculations.map(item => {
      const how = thirdItem ? thirdPublicText(item.reader_how || "按正式公式换算。", item.label) : cleanNetText(item.reader_how || "按正式公式换算。");
      return `<div class="component"><span><strong>${esc(item.public_component_label || item.label)}</strong><small>${esc(how)}</small></span><b>${esc(netValue(item, groupKey))}</b></div>`;
    }).join("")}</details>`;
  }

  function genericNetGroup(record, key, items) {
    const judgments = items.filter(item =>
      item.reader_kind === "judgment"
      && (item.value != null || item.unit === "不单独计分" || item.public_level_label)
    );
    const sourceGuide = key === "finance" && judgments.some(item => item.reader_public_c)
      ? globalThis.SecondItemCReading?.guide?.(DATA.finance_source_guide, DATA.finance_axis_scope) || "" : "";
    return `<section id="net-group-${esc(key)}" class="panel net-detail-group"><h2>${esc(netGroupNames[key] || key)}</h2>${sourceGuide}${judgments.map(item => metricDetail(item, record, key)).join("")}${calculationBlock(items, key)}</section>`;
  }

  function firstItemRawUrl(ref) {
    const path = String(ref || "").split("#", 1)[0];
    return typeof validatedRawUrl === "function" ? validatedRawUrl(path) : `../${path}?raw=1`;
  }

  async function loadFirstItemDoc(ref, record) {
    if (!ref) return "";
    const rulerId = record?.ruler_id || "";
    const cacheKey = `${rulerId}\u0000${ref}`;
    if (firstItemDocCache.has(cacheKey)) return firstItemDocCache.get(cacheKey);
    const pending = fetch(firstItemRawUrl(ref), {cache: "no-cache"})
      .then(response => response.ok ? response.text() : "")
      .catch(error => { firstItemDocCache.delete(cacheKey); throw error; });
    firstItemDocCache.set(cacheKey, pending);
    return pending;
  }

  function firstItemBulletsForName(markdown, rulerName) {
    if (!markdown || !rulerName) return {};
    const escaped = rulerName.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const heading = new RegExp(`^###\\s+\\d+\\.\\s+${escaped}\\s*$`, "m");
    const match = heading.exec(markdown);
    if (!match) return {};
    const tail = markdown.slice(match.index + match[0].length);
    const next = tail.search(/^###\s+\d+\./m);
    const section = next >= 0 ? tail.slice(0, next) : tail;
    const result = {};
    for (const line of section.split(/\r?\n/)) {
      const bullet = line.match(/^-\s+\*\*(.+?)\*\*：\s*(.*)$/);
      if (!bullet) continue;
      result[bullet[1].trim()] = bullet[2].replace(/\*\*/g, "").replace(/`/g, "").trim();
    }
    return result;
  }

  function firstItemBullets(markdown, rulerNames) {
    const names = Array.isArray(rulerNames) ? rulerNames : [rulerNames];
    for (const rulerName of [...new Set(names.filter(Boolean))]) {
      const result = firstItemBulletsForName(markdown, rulerName);
      if (Object.keys(result).length) return result;
    }
    return {};
  }

  const FIRST_PUBLIC_R_GRADES = ["E","D","C","B","A","S","S+"];
  const FIRST_PUBLIC_O_GRADES = [null,"E","D","C","B","A","S"];
  const FIRST_PUBLIC_L_GRADES = ["E","D","C","B","A","S"];
  const FIRST_PUBLIC_D_GRADES = ["D","C","B","A","S"];
  const FIRST_PUBLIC_C_GRADES = {0:"E",1:"D",2:"C",3:"B",4:"A",5:"S"};
  const FIRST_PUBLIC_POSITION = {LOW:"低位",MID:"中位",HIGH:"高位"};

  function firstItemPublicText(value) {
    return String(value ?? "")
      .replace(/\bR([0-6])\b/g, (_, n) => `起点${FIRST_PUBLIC_R_GRADES[Number(n)] || n}档`)
      .replace(/\bO([1-6])\b/g, (_, n) => `对手${FIRST_PUBLIC_O_GRADES[Number(n)] || n}档`)
      .replace(/\bL([0-5])\b/g, (_, n) => `${FIRST_PUBLIC_L_GRADES[Number(n)] || n}档`)
      .replace(/\bD([0-4])\b/g, (_, n) => `${FIRST_PUBLIC_D_GRADES[Number(n)] || n}档难度`)
      .replace(/\bHYBRID\b/g, "战略统筹与本人主帅／临阵并存")
      .replace(/\bSTRATEGIC_COMMAND\b/g, "战略统筹路线")
      .replace(/\bNONE\b/g, "未形成可计的本人统帅责任")
      .replace(/\bC-([0-5])-(LOW|MID|HIGH)\b/g, (_, n, p) => `${FIRST_PUBLIC_C_GRADES[Number(n)] || n}档·${FIRST_PUBLIC_POSITION[p] || p}`)
      .replace(/\bC-0\b/g, `${FIRST_PUBLIC_C_GRADES[0]}档`)
      .replace(/\s+/g, " ")
      .trim();
  }

  const FIRST_COST_DEBIT = {
    0:{LOW:0,MID:0,HIGH:0},
    1:{LOW:0.5,MID:1,HIGH:1.5},
    2:{LOW:2,MID:2.5,HIGH:3},
    3:{LOW:4,MID:5,HIGH:6},
    4:{LOW:8.8,MID:10,HIGH:12.5},
    5:{LOW:18,MID:22.5,HIGH:27},
    6:{LOW:35,MID:42,HIGH:49},
    7:{LOW:60,MID:68,HIGH:76,HIGHEST:80},
  };
  const FIRST_COST_POSITION = {LOW:"低位",MID:"中位",HIGH:"高位",HIGHEST:"极端上沿"};

  function firstCostExactHow(item) {
    const match = String(item?.grade || "").match(/\bC([0-7])\s*\/\s*(LOW|MID|HIGH|HIGHEST)\b/i);
    if (!match) return firstCostPublicText(item?.reader_how || "");
    const level = Number(match[1]);
    const position = match[2].toUpperCase();
    const debit = FIRST_COST_DEBIT[level]?.[position];
    if (debit == null) return firstCostPublicText(item?.reader_how || "");
    const severity = firstCostPublicText(`第${level}级成本`);
    return `当前裁决为${severity}、${FIRST_COST_POSITION[position] || position}；固定扣分表直接对应${debit}分，所以本项扣${debit}分。`;
  }

  function firstB1ScoreText(item) {
    return item?.reader_public_b1?.public_calculation || "";
  }

  function firstFactText(value) {
    return firstItemPublicText(value)
      .replace(/^(?:S\+?|A|B|C|D|E)档[。；：]?\s*/, "")
      .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
      .trim();
  }

  function firstPublicOutcomeText(value) {
    return String(value ?? "").replace(/\s+/g, " ").trim();
  }

  function firstPublicOutcomeParts(outcome) {
    if (!outcome || typeof outcome !== "object") return [];
    return [
      ["起点与继承背景", outcome.public_outcome_basis],
      ["本人实际成果范围", outcome.public_scope],
      ["哪些成果不算在本人名下", outcome.public_boundary],
    ].filter(([, value]) => firstPublicOutcomeText(value));
  }

  function firstPublicSharePercent(outcome) {
    const value = Number(outcome?.public_share_percent);
    if (!Number.isFinite(value)) return "";
    return Number.isInteger(value) ? String(value) : value.toFixed(1);
  }

  function firstMetricDetail(id, title, subtitle, item, body, record, valueText = "") {
    const shown = valueText || netValue(item);
    return `<details id="${id}" data-ruler="${esc(personLabel(record))}" class="net-metric-detail"><summary><span><strong>${title}</strong><small>${subtitle}</small></span><b>${esc(shown)}</b></summary><div class="net-metric-body">${body}${auditSourceBlock(item, record)}</div></details>`;
  }

  function renderFirstA(item, data, record) {
    return `<article id="net-first-a" class="context-story net-public-item first-item-card first-a-reading">${firstAReadingMarkup(item, record)}</article>`;
  }

  function renderFirstB1(item, data, record) {
    return `<article id="net-first-b1" class="context-story net-public-item first-item-card first-a-reading first-b1-reading">${firstB1ReadingMarkup(item, record)}</article>`;
  }


  function renderFirstB2(item, data, record) {
    return `<article id="net-first-b2" class="context-story net-public-item first-item-card first-a-reading first-b2-reading">${firstB2ReadingMarkup(item, record)}</article>`;
  }

  function renderFirstC(item, bullets, record) {
    return `<article id="net-first-c" class="context-story net-public-item first-item-card first-a-reading first-c-reading">${firstCommanderMarkup(item, record)}</article>`;
  }

  function renderFirstCost(item, record) {
    const rule = firstCostRuleMarkup(item, firstCostExactHow(item));
    return firstMetricDetail("net-first-cost", "军事成本 · 战争代价", "从四轴毛分中扣除", item, `${firstCostMarkup(item, record)}${rule}`, record, `扣 ${item.value} 分`);
  }


  function firstTotals(items) {
    const byLabel = Object.fromEntries(items.map(item => [item.label, item]));
    const a = byLabel["A统一贡献"]?.value;
    const b1 = byLabel["B1创业难度与效率"]?.value;
    const b2 = byLabel["B2组织与整合"]?.value;
    const c = byLabel["C军事统帅与战争解题"]?.value;
    const gross = byLabel["四轴合计"]?.value;
    const cost = byLabel["军事成本扣分"]?.value;
    const net = byLabel["第一项净分"]?.value;
    const addOn = byLabel["附加F"]?.value;
    if ([a, b1, b2, c, gross, cost, net, addOn].some(value => value == null)) return "";
    return `<div class="net-detail-total"><details><summary>查看第一项完整折算公式</summary>${prose(`四轴毛分 = 统一成果 + 创业难度与效率 + 创业组织与整合 + 本人统帅 = ${a} + ${b1} + ${b2} + ${c} = ${gross}。\n军事代价扣减 = ${cost}。\n奠基与统一结算分 = max(0, ${gross} − ${cost}) = ${net} / 240。\n总榜附加 = 0.20 × 637 × (奠基与统一结算分 / 240)^1.25 = ${addOn}。`)}</details></div>`;
  }

  function firstItemOverview(record) {
    const items = record.net?.component_details?.first || [];
    const parts = Object.fromEntries(items.map(item => [item.label, item.value]));
    const score = [parts["A统一贡献"], parts["B1创业难度与效率"], parts["B2组织与整合"], parts["C军事统帅与战争解题"], parts["军事成本扣分"], parts["第一项净分"], parts["附加F"]];
    return `<section class="first-item-overview">${majorContents(record, "first")}${score.every(value => value != null) ? `<div class="first-item-scoreline">统一成果 ${score[0]} + 创业难度与效率 ${score[1]} + 创业组织 ${score[2]} + 本人统帅 ${score[3]} − 战争代价 ${score[4]}${score[4] > score[0] + score[1] + score[2] + score[3] ? "（扣减后按零分下限结算）" : " ="} <strong>奠基与统一结算分 ${score[5]}</strong> → 总榜附加 <strong>+${score[6]}</strong></div>` : ""}</section>`;
  }

  async function renderFirstMajor(record, focus = "") {
    const items = record.net?.component_details?.first || [];
    const container = document.getElementById("net-major-body");
    if (!container) return;
    const firstStatus = record.net?.first_item_status;
    if (firstStatus === "NOT_APPLICABLE") {
      container.innerHTML = `<section class="panel"><h2>${esc(netMajorSpecs.first.title)}</h2><p class="notice">奠基评价限于建国、复国或统一的主链。本人不在评价范围内，综合计分的奠基附加项为零。</p><p class="sources">${link('docs/分项规则/第一项政权奠基与统一贡献及能力/00-规则与计分合同.md','查看适用范围与规则 ↗',record)}</p></section>`;
      return;
    }
    if (firstStatus !== "APPLICABLE") {
      container.innerHTML = `<section class="panel"><h2>${esc(netMajorSpecs.first.title)}</h2><p class="notice">奠基与统一的正式适用状态尚未发布；阅读层不根据分项空值或现有材料自行判断是否适用。</p></section>`;
      return;
    }

    const labels = ["B1创业难度与效率"];
    const bulletsByLabel = {};
    const names = [record.ruler_name, firstItemFormalNames[record.ruler_name]];
    await Promise.all(labels.map(async label => {
      bulletsByLabel[label] = firstItemBullets(await loadFirstItemDoc(firstItemDocs[label], record), names);
    }));
    if (!location.hash.startsWith(`#net/${encodeURIComponent(record.ruler_id)}/first`)) return;

    const byLabel = Object.fromEntries(items.map(item => [item.label, item]));
    const ownA = byLabel["A统一贡献"]?.reader_public_outcome || {};
    if (!container.isConnected) return;

    const cards = [];
    if (byLabel["A统一贡献"]) cards.push(renderFirstA(byLabel["A统一贡献"], bulletsByLabel["A统一贡献"], record));
    if (byLabel["B1创业难度与效率"]) cards.push(renderFirstB1(byLabel["B1创业难度与效率"], bulletsByLabel["B1创业难度与效率"], record));
    if (byLabel["B2组织与整合"]) cards.push(renderFirstB2(byLabel["B2组织与整合"], bulletsByLabel["B2组织与整合"], record));
    if (byLabel["C军事统帅与战争解题"]) cards.push(renderFirstC(byLabel["C军事统帅与战争解题"], bulletsByLabel["C军事统帅与战争解题"], record));
    if (byLabel["军事成本扣分"]?.value != null) cards.push(renderFirstCost(byLabel["军事成本扣分"], record));

    const windowText = bulletsByLabel["B1创业难度与效率"]["效率"] || "";
    const zeroNote = record.net?.first_item_status === "APPLICABLE" && finiteNetNumber(record.net?.first_item_raw_score) === 0
      ? '<p class="notice"><strong>本项适用，但奠基与统一结算分归零。</strong>这与“不适用”不同：本项已经进入结算，成果与能力分在扣除本人责任窗口内军事代价后归零，因此总榜附加为0。</p>'
      : "";
    const scope = `<details class="first-item-scope"><summary>本项采用的时间与责任范围</summary><dl>${ownA.public_project ? `<dt>共同项目</dt><dd>${esc(firstPublicOutcomeText(ownA.public_project))}</dd>` : ""}${firstPublicOutcomeParts(ownA).map(([label, value]) => `<dt>${esc(label)}</dt><dd>${esc(firstPublicOutcomeText(value))}</dd>`).join("")}${windowText ? `<dt>完成效率计时</dt><dd>${esc(firstFactText(windowText))}</dd>` : ""}${byLabel["军事成本扣分"]?.reader_boundary ? `<dt>军事成本责任范围</dt><dd>${esc(byLabel["军事成本扣分"].reader_boundary)}</dd>` : ""}</dl><p class="sources">${link('docs/分项规则/第一项政权奠基与统一贡献及能力/00-规则与计分合同.md','查看完整规则合同 ↗',record)}</p></details>`;

    container.innerHTML = `<section class="panel net-detail-group"><p>${esc(firstPublicOutcomeText(ownA.public_scope || ""))}</p>${firstItemOverview(record)}${zeroNote}${scope}${cards.join("")}${firstTotals(items)}</section>`;
    if (focus) requestAnimationFrame(() => document.getElementById(`net-first-${focus}`)?.scrollIntoView({behavior: "smooth", block: "start"}));
  }


  function thirdJudgmentCards(record, items, labels, groupKey, sharedResponsibility = "", sharedBRules = false) {
    const wanted = new Set(labels);
    return items
      .filter(item => wanted.has(item.label) && item.reader_kind === "judgment")
      .map(item => metricDetail(item, record, groupKey, sharedResponsibility, sharedBRules)).join("");
  }

  function thirdCalculationRows(items, labels, groupKey, summary) {
    const wanted = new Set(labels);
    const subset = items.filter(item => wanted.has(item.label));
    if (!subset.length) return "";
    const block = calculationBlock(subset, groupKey);
    return block ? block.replace("<summary>本组小计怎么形成？</summary>", `<summary>${esc(summary)}</summary>`) : "";
  }

  function thirdMajorGroups(record, details) {
    const strategic = details.strategic || [];
    const military = details.military || [];
    const aReadings = ["A1", "A2"].map(label => strategic.find(item => item.label === label)?.reader_public_a);
    const aReader = globalThis.ThirdItemAReading;
    const shared = aReader?.sharedResponsibility(aReadings) || "";
    const bCombination = globalThis.ThirdItemBReading?.combinationHtml(strategic) || "";
    const strategicSection = `<section id="net-group-strategic" class="panel net-detail-group"><h2>战略收益与国防</h2>
      <div id="net-group-safety" class="net-third-subgroup"><h3>战略安全成果（满分120分）</h3>
        ${thirdJudgmentCards(record, strategic, ["A1","A2"], "strategic", shared)}
        ${shared ? aReader.responsibilitySection("两轴共用的本人归责", shared) : ""}
        ${aReadings.some(Boolean) ? aReader?.guide(DATA.third_a_scope_guide) || "" : ""}
        ${thirdCalculationRows(strategic, ["A120"], "strategic", "安全状态小计怎么形成？")}
      </div>
      <div id="net-group-control" class="net-third-subgroup"><h3>控制成果质量（合成满分80分）</h3><p class="subline net-third-subgroup-note">看本人任内控制了哪些地区、成果有多重要，以及交班时能否维持。待复核的评价会注明。</p>
        ${thirdJudgmentCards(record, strategic, ["B1","B2","B4"], "strategic", "", Boolean(bCombination))}
        ${bCombination || thirdCalculationRows(strategic, ["B80"], "strategic", "控制成果小计怎么形成？")}
      </div>
    </section>`;
    const militarySection = `<section id="net-group-military" class="panel net-detail-group"><h2>军事体系与成本</h2>
      <div id="net-group-system" class="net-third-subgroup"><h3>军事体系表现</h3>
        ${thirdJudgmentCards(record, military, ["C1实战交付","C2持续作战","C3体系可靠性"], "military")}
        ${thirdCalculationRows(military, ["C50"], "military", "军事体系结果怎么形成？")}
      </div>
      <div id="net-group-cost" class="net-third-subgroup"><h3>军事代价</h3>
        ${thirdJudgmentCards(record, military, ["普通成本扣分","ML扣分"], "military")}
        ${thirdCalculationRows(military, ["实际扣分"], "military", "实际军事代价怎么形成？")}
      </div>
      <div class="net-third-total">${thirdCalculationRows(military, ["第三项合计"], "military", "军事与边疆总分怎么形成？")}</div>
    </section>`;
    return strategicSection + militarySection;
  }

  function renderGenericMajor(record, major, focus = "") {
    const spec = netMajorSpecs[major];
    const details = record.net?.component_details || {};
    const content = major === "third"
      ? thirdMajorGroups(record, details)
      : spec.groups.map(key => genericNetGroup(record, key, details[key] || [])).join("");
    const container = document.getElementById("net-major-body");
    if (container) container.innerHTML = (record.reader_narratives?.[major] ? narrativeEvidence(record, major, content) : content) || `<section class="panel"><p class="notice">这一项暂未形成可展示的完整分项记录。</p></section>`;
    if (focus === "feedback") scheduleReaderSurfaceEnhancement();
    if (focus) requestAnimationFrame(() => {
      const target = netFocusTarget(major, focus);
      const detail = target?.tagName === "DETAILS";
      for(let parent=target;parent;parent=parent.parentElement)if(parent.tagName==='DETAILS')parent.open=true;
      target?.scrollIntoView({behavior: detail ? "auto" : "smooth", block: "start"});
    });
  }

  const netContents = {
    first: [["a","统一成果"],["b1","条件与效率"],["b2","组织与协作"],["c","本人统帅"],["cost","战争代价"]],
    second: [["method","制度与行政"],["feedback","反馈与约束"],["finance","民生与社会"],["handoff","政权交接"]],
    third: [["safety","战略安全"],["control","控制成果"],["system","军事体系"],["cost","军事代价"]],
    fourth: [["a","共同体整合"],["b","教育与人才"],["c","知识与文化"]],
  };

  function majorContents(record, major) {
    const entries = netContents[major] || [];
    return `<nav class="net-page-contents" aria-label="本页目录">${entries.map(([id,label]) =>
      `<a href="${netHref(record, major, id)}">${esc(label)}</a>`).join("")}</nav>`;
  }

  function majorNav(record, active) {
    const links = ["all", "first", "second", "third", "fourth"].map(key => {
      const label = key === "all" ? "总览" : netMajorSpecs[key].title.replace(/^第[一二三四]项 · /, "");
      return `<a class="${active === key ? "active" : ""}" href="${netHref(record, key)}">${esc(label)}</a>`;
    }).join("");
    return `<nav class="net-major-nav" aria-label="统治绩效详情">${links}</nav>`;
  }

  function majorCard(record, major) {
    const {title} = netMajorSpecs[major];
    const score = performanceScore(record.net, major);
    const reading = majorCardReading(record, major);
    const paragraphs = reading.paragraphs.map(text => `<p>${esc(text)}</p>`).join("");
    const note = major === "fourth" || record.net?.public_scores?.[major]?.state === "NOT_APPLICABLE"
      ? scoreReadingNote(record.net, major) : "";
    return `<a class="panel net-major-card" href="${netHref(record, major)}"><h2>${esc(title)}</h2><div class="net-card-score"><strong>${score}</strong>${note ? `<p class="score-reading-note">${esc(note)}</p>` : ""}</div><div class="net-card-reading" data-card-reading="${esc(major)}">${paragraphs}</div><span class="sources">${esc(reading.linkLabel)} →</span></a>`;
  }


  function renderNetShell(record, active, body) {
    nav("");
    const systemNav = typeof personSystemNav === "function" ? personSystemNav(record, "net") : "";
    const overview = active === "all";
    const note = overview ? "" : scoreReadingNote(record.net, active);
    screen.innerHTML = `<div class="person-head net-detail-head"><div><div class="eyebrow">${esc(record.polity)} / 统治绩效</div><h1>${esc(personLabel(record))} · ${esc(netMajorSpecs[active]?.title || "统治绩效")}</h1><p class="muted">掌权时期 ${esc(record.actual_power_window || "未列")}${overview ? "" : ` · 统治绩效 ${performanceScore(record.net)}`}</p></div></div>${governanceScope(record.net)}${systemNav}${overview ? "" : `<div class="net-detail-public-score">${active === "first" ? "奠基与统一" : "本项表现"} <strong>${performanceScore(record.net, active)}</strong>${note ? `<small>${esc(note)}</small>` : ""}</div>`}${overview ? "" : majorNav(record, active)}<section class="net-detail-page" data-net-person="${esc(record.ruler_id)}" data-net-major="${esc(active)}" data-net-score-mode="${meritTierPreview ? "merit" : "letter"}">${overview ? "" : performanceScaleHelp(record.net)}${body}</section>`;
  }

  function renderNetLanding(record) {
    const {rank} = record.net;
    const uncertainty = rankUncertaintyText(record.net);
    const total = `<section class="panel net-total-overview"><div><h2>统治绩效 · 展示分</h2><strong class="big">${performanceScore(record.net)}</strong><p class="score-reading-note">${esc(scoreReadingNote(record.net))}</p></div><div><strong>第 ${esc(rank)} 名</strong><p class="subline">共 ${esc(DATA.ranked_count)} 人上榜</p>${uncertainty ? `<p class="subline">考虑史料分歧，${esc(uncertainty)}</p>` : ""}</div></section>`;
    renderNetShell(record, "all", `${total}${performanceScaleHelp(record.net)}<h2 class="net-breakdown-heading">分项表现</h2><div class="net-major-grid">${["first", "second", "third", "fourth"].map(major => majorCard(record, major)).join("")}</div>`);
  }

  function militaryDifference(leader, other) {
    const categories = [
      ['security', '边境和腹地的安全'], ['control', '实际控制的地区'],
      ['system', '军队的组织与作战表现'], ['cost', '用兵代价']
    ];
    const changes = categories.map(([key, label]) => ({
      key, label, cents: (key === 'cost' ? -1 : 1) * (Math.round(leader[key] * 100) - Math.round(other[key] * 100))
    })).filter(item => item.cents).sort((a,b) => b.cents - a.cents);
    if (!changes.length) return '战略安全、控制成果、军事体系和用兵代价四项都同分。';
    function gain(person, item) {
      const value = (Math.abs(item.cents) / 100).toFixed(2);
      return item.key === 'cost' ? `${person}的用兵代价少扣 ${value} 分`
        : `${person}在“${item.label}”上多得 ${value} 分`;
    }
    const first = changes[0], last = changes[changes.length-1];
    const advantage = gain(leader.name, first);
    if (last.cents < 0) {
      const rest = changes.slice(1, -1).reduce((sum, item) => sum + item.cents, 0);
      const balance = rest ? `其余两栏合计，${rest > 0 ? leader.name : other.name}多得 ${(Math.abs(rest)/100).toFixed(2)} 分。` : '';
      return `${advantage}；${gain(other.name, last)}。${balance}`;
    }
    if (changes.length === 1) return `${advantage}，其余三栏相同。`;
    return `${advantage}，这一栏的差距最大。`;
  }

  function militaryPeerReading(record) {
    const rows = record.net.military_peer_reading;
    if (!rows) return "";
    const own = rows.find(row => row.id === record.ruler_id);
    const rid = encodeURIComponent(own.id);
    const tied = rows.filter(row => row.rank === own.rank && row !== own);
    const groups = new Map();
    for (const peer of rows) {
      if (peer === own) continue;
      const scores = [peer.security, peer.control, peer.system, peer.cost].join('|');
      if (!groups.has(scores)) groups.set(scores, []);
      groups.get(scores).push(peer);
    }
    const comparisons = [...groups.values()].map(peers => {
      const peer = peers[0], names = peers.map(p => p.name).join('、');
      const tiedScore = own.total === peer.total;
      const higher = peer.total > own.total;
      const gap = (Math.abs(Math.round(peer.total * 100) - Math.round(own.total * 100)) / 100).toFixed(2);
      const title = tiedScore ? `与${names}并列第 ${own.rank} 名` : higher
        ? `${names}领先${own.name} ${gap} 分` : `${own.name}领先${names} ${gap} 分`;
      const namedPeer = {...peer, name:names};
      let reason = higher ? militaryDifference(namedPeer, own) : militaryDifference(own, namedPeer);
      if (own.name === '刘秀' && peer.name === '高湛' && higher && own.cost > peer.cost) {
        const advantage = own.security + own.control + own.system - peer.security - peer.control - peer.system;
        if (advantage > 0) reason = `刘秀在安全、控制和军事体系三项合计多得 ${advantage.toFixed(2)} 分，但用兵代价多扣 ${(own.cost-peer.cost).toFixed(2)} 分，高湛由此排在前面。`;
      }
      if (own.name === '刘秀' && peer.name === '杨行密' && own.control > peer.control && peer.security > own.security && own.cost > peer.cost && peer.system === own.system) {
        reason = `刘秀在恢复控制上多得 ${(own.control-peer.control).toFixed(2)} 分，但用兵代价多扣 ${(own.cost-peer.cost).toFixed(2)} 分，战略安全又少得 ${(peer.security-own.security).toFixed(2)} 分。两人的军事体系同分，最后只差 ${gap} 分。`;
      }
      const histories = peers.map(p => p.summary.startsWith(p.name) ? `<p>${esc(p.summary)}</p>`
        : `<p><strong>${esc(p.name)}</strong>　${esc(p.summary)}</p>`).join('');
      const context = peers.length === 1 ? histories : `<details><summary>这些同分人物各自经历了什么？</summary>${histories}</details>`;
      const links = peers.map(p => `<a href="#net/${encodeURIComponent(p.id)}/third">查看${esc(p.name)}的军事依据 →</a>`).join('　');
      return `<h3>${esc(title)}</h3>${context}<p>${esc(reason)} ${links}</p>`;
    }).join("");
    const table = rows.map(row => `<tr><td>${row.rank}</td><th scope="row">${esc(row.name)}</th>
      <td>${row.security.toFixed(2)}</td><td>${row.control.toFixed(2)}</td><td>${row.system.toFixed(2)}</td>
      <td>${row.cost ? '−' : ''}${row.cost.toFixed(2)}</td><td><b>${row.total.toFixed(2)}</b></td></tr>`).join("");
    const founder = record.net.component_positions.first;
    const outcome = record.net.component_details.first?.find(item => item.reader_public_outcome)?.reader_public_outcome;
    const founderLink = founder ? `建国、复国或统一的贡献另见<a href="#net/${rid}/first">奠基与统一（第 ${founder.rank} 名）</a>。` : '';
    const scope = own.id === 'RULER-HAN-LIUXIU' && founder ? `平定关东、陇右和蜀地的战功计入<a href="#net/${rid}/first">奠基与统一（第 ${founder.rank} 名）</a>。要看刘秀在昆阳怎样指挥，可读<a href="#person/${rid}/profile/M1">军事统帅画像</a>。` : '';
    const founderScope = founder && outcome?.public_question ? `<a href="#net/${rid}/first">${esc(outcome.public_question)}</a> 这部分贡献另计入奠基与统一（第 ${founder.rank} 名）。` : founderLink;
    return `<section class="panel military-peer-reading"><h2>${esc(own.name)}为什么${tied.length?'并列':'排在'}军事第 ${own.rank} 名？</h2>
      <p>${esc(own.summary)}</p>
      <p class="subline">${scope || `${founderScope}这里评的是国家用兵所得与付出的代价。要看本人如何指挥作战，可读<a href="#person/${rid}/profile/M1">军事统帅画像</a>。`}</p>
      <h2>相邻名次差在哪里？</h2><p class="subline">以下分差按实际计入军事排名的原分计算。</p>${comparisons}
      <details><summary>查看逐项得分（共 ${rows.length} 人）</summary><div class="table-wrap"><table><thead><tr><th>军事名次</th><th>人物</th><th>战略安全</th><th>控制成果</th><th>军事体系</th><th>军事代价</th><th>扣除代价后的得分</th></tr></thead><tbody>${table}</tbody></table></div></details></section>`;
  }

  function renderNetMajor(record, major, focus) {
    const spec = netMajorSpecs[major];
    if (!spec || major === "all") {
      renderNetLanding(record);
      return;
    }
    const value = majorValue(record, major);
    if (major === "first") {
      renderNetShell(record, major, `<div id="net-major-body"><div class="empty">正在整理当前人物的主链事实…</div></div>`);
      const firstContainer = document.getElementById('net-major-body');
      void renderFirstMajor(record, focus).catch(error => {
        if (firstContainer?.isConnected) firstContainer.innerHTML = `<p class="notice">${error.readerVersionMismatch ? '阅读资料已更新，请刷新页面后继续。' : '来源加载失败，请重试。'}</p><button onclick="location.reload()">刷新页面</button>`;
      });
      return;
    }
    if (major === "fourth") {
      renderNetShell(record, major, `${fourthBreakdown(record)}${personNarrative(record, major)}<div id="net-major-body"></div>`);
      renderGenericMajor(record, major, focus);
      return;
    }
    if (major === "second") {
      const conclusion = majorCardReading(record, major).paragraphs.map(text =>
        `<p class="second-item-person-conclusion">${esc(text)}</p>`).join("");
      renderNetShell(record, major, `<section class="panel net-major-intro" aria-label="治国成效与依据">${conclusion}${majorContents(record, major)}</section>${personNarrative(record, major)}<div id="net-major-body"></div>`);
      renderGenericMajor(record, major, focus);
      return;
    }
    const shownValue = value == null ? "—" : scoreNumber(value);
    const scoreNote = major === "third"
      ? `本项计分原分：${shownValue} / 250；已扣实际军事代价。`
      : `本项计分原分：${shownValue}。`;
    const introduction = majorCardReading(record, major).paragraphs;
    const peerReading = major === "third" ? militaryPeerReading(record) : "";
    const opening = peerReading || record.reader_narratives?.[major] ? ""
      : introduction.map(text => `<p class="subline">${esc(text)}</p>`).join("");
    renderNetShell(record, major, `${peerReading}<section class="panel net-major-intro" aria-label="分项结果与目录"><p class="net-major-score-note">${esc(scoreNote)}</p>${opening}${majorContents(record, major)}</section>${personNarrative(record,major)}<div id="net-major-body"><div class="empty">正在整理当前人物的逐项结算逻辑…</div></div>`);
    renderGenericMajor(record, major, focus);
  }

  function parseNetRoute(hash = location.hash) {
    const match = hash.match(/^#net\/([^/?#]+)(?:\/(all|first|second|third|fourth)(?:\/([^/?#]+))?)?$/);
    if (!match) return null;
    try {
      const rulerId = decodeURIComponent(match[1]);
      const major = match[2] || "all";
      const focus = match[3] ? decodeURIComponent(match[3]) : "";
      if (focus && !netContents[major]?.some(([id]) => id === focus) &&
          !(major !== "first" && netMajorSpecs[major].groups.includes(focus)) &&
          !narrativeSourceId(major, focus) && !netEntryFocus(major, focus)) return null;
      return {rulerId, major, focus};
    } catch {
      return null;
    }
  }

  async function loadNetRecord(record) {
    if (!record || record.detail_loaded) return record;
    const id = record.ruler_id;
    if (pendingNetRecords.has(id)) return pendingNetRecords.get(id);
    if (!record.detail_ref) throw new Error(`Missing detail_ref for ${id}`);
    const pending = (async () => {
      const response = await fetch(record.detail_ref, {cache: "no-cache"});
      if (!response.ok) throw new Error(`Failed to load ${record.detail_ref}: HTTP ${response.status}`);
      const payload = await response.json();
      if (!payload?.record || payload.record.ruler_id !== id) throw new Error(`Detail payload ruler_id mismatch for ${id}`);
      if (!record.detail_version || payload.detail_version !== record.detail_version) {
        throw Object.assign(new Error('阅读资料已更新，请刷新页面后继续。'), {readerVersionMismatch: true});
      }
      const full = {...payload.record, detail_ref: record.detail_ref, detail_version: record.detail_version, detail_loaded: true};
      byId.set(id, full);
      Object.assign(DATA.source_availability, payload.source_availability || {});
      return full;
    })().finally(() => pendingNetRecords.delete(id));
    pendingNetRecords.set(id, pending);
    return pending;
  }

  async function renderNetRoute() {
    const generation = ++netRenderGeneration;
    const parsed = parseNetRoute();
    const summary = parsed && byId.get(parsed.rulerId);
    if (!summary) {
      nav("");
      screen.innerHTML = `<div class="empty"><p>统治绩效详情地址无效。</p><a href="#overview">返回人物总览</a></div>`;
      window.scrollTo(0, 0);
      return true;
    }
    const current = screen.querySelector(".net-detail-page");
    if (current?.dataset.netPerson === parsed.rulerId && current.dataset.netMajor === parsed.major &&
        current.dataset.netScoreMode === (meritTierPreview ? "merit" : "letter")) {
      const target = parsed.focus && netFocusTarget(parsed.major, parsed.focus);
      if (target && current.contains(target)) {
        openReadingAncestors(target);
        target.scrollIntoView({behavior: "auto", block: "start"});
        return true;
      }
      if (!parsed.focus) {
        window.scrollTo(0, 0);
        return true;
      }
    }
    nav("");
    screen.innerHTML = `<div class="empty" role="status">正在加载${esc(summary.ruler_name)}的统治绩效详情…</div>`;
    try {
      const record = await loadNetRecord(summary);
      if (generation !== netRenderGeneration || !location.hash.startsWith("#net/")) return true;
      if (!record.net && parsed.major === "fourth" && record.fourth_breakdown) {
        screen.innerHTML = personSubpageHead(record, "文明与国家整合", "net") + fourthBreakdown(record);
        window.scrollTo(0, 0);
        return true;
      }
      if (!record.net && parsed.major === 'third' && record.partial_military) {
        const military = record.partial_military;
        const hasTotal = Number.isFinite(military.total);
        const status = hasTotal ? `军事原分 ${military.total.toFixed(2)}。尚未进入综合榜，因此没有榜内军事名次。`
          : Number.isFinite(military.system) ? '军事分项尚无总分，暂无法列出名次。' : '军事体系还没有得分，暂时算不出军事总分和名次。';
        const components = [['战略安全',military.security],['控制成果',military.control],['军事体系',military.system],['扣除用兵代价',military.cost]];
        const entries = record.reading_entries.filter(entry => ['军事体系','奠基与统一成果'].includes(entry.label));
        screen.innerHTML = `${personSubpageHead(record, "军事与边疆", "net")}<section class="panel military-peer-reading">
          <h2>${esc(record.ruler_name)}在位时的战事与边防</h2><p>${esc(military.text)}</p><p>${status}</p>
          <details><summary>查看已有分项得分</summary>${components.map(([label,value])=>`<p>${label}：${Number.isFinite(value)?value.toFixed(2)+' 分':'尚无得分'}</p>`).join('')}${link(military.source,'军事与边疆结算依据')}</details>
          <p>${entries.map(entry=>`<a href="${esc(entry.href)}">${esc(entry.label)} →</a>`).join('　')}　<a href="#person/${encodeURIComponent(record.ruler_id)}/profile/M1">军事统帅画像 →</a></p></section>`;
        window.scrollTo(0, 0);
        return true;
      }
      if (!record.net) {
        screen.innerHTML = `${personSubpageHead(record, "统治绩效", "net")}<section class="panel partial-net-reading"><p>${esc(missingNetStatus(record))}</p>${availableReadingEntries(record)}</section>`;
        window.scrollTo(0, 0);
        return true;
      }
      renderNetMajor(record, parsed.major, parsed.focus);
      window.scrollTo(0, 0);
    } catch (error) {
      console.error(error);
      if (generation === netRenderGeneration) {
        if (error.readerVersionMismatch) {
          screen.innerHTML = '<div class="empty"><p>阅读资料已更新，请刷新页面后继续。</p><button onclick="location.reload()">刷新页面</button></div>';
          return true;
        }
        screen.innerHTML = `<div class="empty"><p>统治绩效详情加载失败。</p><p class="subline">人物总览与人物主页仍可正常使用。</p><button type="button" data-reader-retry onclick="route()">重新加载本页</button><a href="#person/${encodeURIComponent(summary.ruler_id)}">返回人物页</a></div>`;
      }
    }
    return true;
  }

  function runReaderEnhancer(name) {
    const enhancer = window[name];
    if (enhancer && typeof enhancer.enhance === "function") enhancer.enhance();
  }

  let readerEnhancementQueued = false;
  function enhanceReaderSurface() {
    readerEnhancementQueued = false;
    readerSurfaceObserver.disconnect();
    try {
      enhanceHomeRows();
      enhancePersonNet();
      for (const name of ["SecondItemReading", "ReaderReadability", "PersonReadability", "PersonReadingNotes"]) {
        runReaderEnhancer(name);
      }
      globalThis.SecondItemPublicLabels?.patch();
    } finally {
      readerSurfaceObserver.observe(screen, {childList: true, subtree: true, characterData: true});
    }
  }

  function scheduleReaderSurfaceEnhancement() {
    if (readerEnhancementQueued) return;
    readerEnhancementQueued = true;
    requestAnimationFrame(enhanceReaderSurface);
  }

  window.ReaderSurfaceEnhancer = Object.freeze({schedule: scheduleReaderSurfaceEnhancement});
  const readerSurfaceObserver = new MutationObserver(scheduleReaderSurfaceEnhancement);
  ensureNetStyles();
  enhanceReaderSurface();

  screen.addEventListener("click", event => {
    const contentsLink = event.target.closest(".net-page-contents a");
    if (contentsLink?.getAttribute("href") === location.hash && event.button === 0 &&
        !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) {
      event.preventDefault();
      go(location.hash);
      return;
    }

    const quickOpen = event.target.closest("[data-home-open]");
    if (quickOpen) {
      event.preventDefault();
      openPersonSection(quickOpen.dataset.homeOpen, quickOpen.dataset.homeSection || "");
      return;
    }

    const polity = event.target.closest("[data-home-polity]");
    if (polity) {
      event.preventDefault();
      applyPolityFilter(polity.dataset.homePolity);
      return;
    }

    const grade = event.target.closest("[data-home-grade]");
    if (grade) {
      event.preventDefault();
      applyImpactFilter(grade.dataset.homeGrade);
      return;
    }

    if (event.target.closest(interactiveSelector)) return;
    const row = event.target.closest("tr[data-home-person]");
    if (!row) return;
    const cell = event.target.closest("td");
    openPersonSection(row.dataset.homePerson, cell?.dataset.homeSection || "");
  });

  screen.addEventListener("keydown", event => {
    if (event.key !== "Enter" && event.key !== " ") return;

    const grade = event.target.closest("[data-home-grade]");
    if (grade) {
      event.preventDefault();
      applyImpactFilter(grade.dataset.homeGrade);
      return;
    }

    const cell = event.target.closest("td[data-home-section]");
    const row = cell?.closest("tr[data-home-person]");
    if (!cell || !row) return;
    event.preventDefault();
    openPersonSection(row.dataset.homePerson, cell.dataset.homeSection);
  });

  const baseRoute = route;
  const isNetRoute = () => location.hash === "#net" || location.hash.startsWith("#net/");
  window.removeEventListener("hashchange", baseRoute);
  route = function() {
    if (isNetRoute()) {
      void renderNetRoute();
      return;
    }
    netRenderGeneration += 1;
    baseRoute();
  };
  window.addEventListener("hashchange", route);

  if (isNetRoute()) void renderNetRoute();
})();
