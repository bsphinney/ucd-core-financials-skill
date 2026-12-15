// Driven by tests/test_explorer_browser.py: appended to a built dashboard and run in headless Chrome. It clicks through the
// Explore panel and the navigation, and writes what it saw as JSON into a pre element at the end of the page.
window.__errs = [];
window.addEventListener("error", e => window.__errs.push(e.message));
window.addEventListener("load", () => setTimeout(async () => {
  const r = {};
  const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
  const sleep = ms => new Promise(f => setTimeout(f, ms));
  const click = el => el.dispatchEvent(new MouseEvent("click", { bubbles: true }));
  const input = (el, v) => { el.value = v; el.dispatchEvent(new Event("input", { bubbles: true })); };
  const change = (el, v) => { if (v !== undefined) el.value = v; el.dispatchEvent(new Event("change", { bubbles: true })); };
  const sel = () => $('[role=tab][aria-selected=true]').textContent;
  try {
    r.groups = $$("#nav .ngroup").map(g => g.querySelector("h3").textContent + ":" + g.querySelectorAll("a").length);
    r.firstGroupTop = Math.round($("#nav .ngroup").getBoundingClientRect().top);
    r.exploreTop = Math.round($("#explore").getBoundingClientRect().top + scrollY);
    r.checksBeforeExplore = !!($("#checks-banner").compareDocumentPosition($("#explore")) & 4);
    r.exploreBeforeContent = !!($("#explore").compareDocumentPosition($("#content")) & 4);
    r.badLinks = $$("#nav a").filter(a => !document.getElementById(a.getAttribute("href").slice(1))).map(a => a.getAttribute("href"));
    r.sectionIds = $$("#content > section").map(s => s.id);
    r.navIds = $$("#nav a:not([data-tab])").map(a => a.getAttribute("href").slice(1));
    r.sticky = getComputedStyle($("#x-bar")).position;
    r.tabs = $$("[role=tab]").map(t => t.textContent);
    r.cards = $$(".fcard").map(c => c.textContent.replace(/\s+/g, " ").trim());
    r.tab = {};
    for (const t of $$("[role=tab]")) {
      click(t); await sleep(200);
      const id = t.dataset.tab, p = $("#tp-" + id);
      r.tab[id] = { visible: !p.hidden, openPanels: $$("[role=tabpanel]").filter(x => !x.hidden).length, text: p.textContent.length, rows: p.querySelectorAll("tbody tr").length, canvas: p.querySelectorAll("canvas").length, hash: location.hash.slice(0, 40), sel: t.getAttribute("aria-selected") };
    }
    click($("[data-tab=statement]")); await sleep(250);
    const cv = $("#st-chartbox canvas"), ch = cv && Chart.getChart(cv);
    r.chart = ch ? { datasets: ch.data.datasets.map(d => d.label), labels: ch.data.labels.length } : null;
    const mrow = $("#st-out tr[data-kind=month]"); r.monthRow = mrow.dataset.key;
    click(mrow); await sleep(300);
    r.afterMonth = { tab: sel(), chip: ($(".chip") || {}).textContent, rows: $$("#gr-body tr").length, count: $("#gr-count").textContent.slice(0, 80), allInMonth: $$("#gr-body tr td:first-child").every(td => td.textContent.startsWith(mrow.dataset.key)) };
    click($(".chipx")); await sleep(100);
    r.afterClear = { chip: !!$(".chip"), count: $("#gr-count").textContent.slice(0, 60) };
    click($("[data-tab=statement]")); await sleep(1500);
    const cv2 = $("#st-chartbox canvas"), ch2 = Chart.getChart(cv2);
    ch2.options.animation = false; ch2.update("none"); ch2.draw();
    const bar = ch2.getDatasetMeta(0).data[2], rect = cv2.getBoundingClientRect();
    const ev2 = new MouseEvent("click", { bubbles: true, clientX: rect.left + bar.x, clientY: rect.top + bar.y + 4 });
    Object.defineProperty(ev2, "offsetX", { value: bar.x }); Object.defineProperty(ev2, "offsetY", { value: bar.y + 4 });
    
    cv2.dispatchEvent(ev2); await sleep(300);
    r.afterBar = { tab: sel(), chip: ($(".chip") || {}).textContent };
    if ($(".chipx")) click($(".chipx"));
    click($("[data-tab=statement]")); await sleep(250);
    click($("#st-out tr[data-kind=out]")); await sleep(250);
    r.afterCategory = { tab: sel(), chip: ($(".chip") || {}).textContent, rows: $$("#gr-body tr").length };
    if ($(".chipx")) click($(".chipx"));
    const before = $("#x-cards .fcard.on").textContent.replace(/\s+/g, " ");
    click($$(".fcard")[1]); await sleep(250);
    r.fundClick = { before, on: $("#x-cards .fcard.on").textContent.replace(/\s+/g, " "), pressed: $$(".fcard").map(c => c.getAttribute("aria-pressed")), hash: location.hash.slice(0, 90) };
    click($$(".fcard")[0]); await sleep(100);
    click($("[data-tab=analyze]")); await sleep(250);
    r.analyze = { rows: $$("#pv-out tbody tr.click").length, spark: $$("#pv-out svg.spark").length, sbar: $$("#pv-out .sbar").length, lc: $$("#pv-out .lc").length, recurring: $$("#pv-lists tr[data-list=rc]").length, largest: $$("#pv-lists tr[data-list=lg]").length, lists: $$("#pv-lists h4").map(h => h.textContent) };
    click($$("#pv-out input.pv-sel")[0]); await sleep(50); click($$("#pv-out input.pv-sel")[1]); await sleep(50);
    r.selbar = $("#pv-selbar").hidden ? null : $("#pv-selbar").textContent.replace(/\s+/g, " ").slice(0, 130);
    click($("#pv-sel-list")); await sleep(250);
    r.selList = { tab: sel(), chip: ($(".chip") || {}).textContent, count: $("#gr-count").textContent.slice(0, 90) };
    click($(".chipx")); click($("[data-tab=analyze]")); await sleep(200);
    click($("#pv-out tr.click td:nth-child(2)")); await sleep(100);
    r.expanded = $$("#pv-out tr.detail tbody tr").length;
    click($("#pv-out button.showtx")); await sleep(250);
    r.showtx = { tab: sel(), chip: ($(".chip") || {}).textContent };
    click($(".chipx")); click($("[data-tab=analyze]")); await sleep(200);
    if ($("#pv-lists tr[data-list=rc]")) { click($("#pv-lists tr[data-list=rc]")); await sleep(100); r.recExpanded = $$("#pv-lists tr.detail").length; }
    click($$("#pv-presets button").find(b => /year earlier/.test(b.textContent))); await sleep(300);
    r.yoy = { cols: $$("#pv-out thead th").map(t => t.textContent.trim()).filter(Boolean).slice(0, 8), news: $$("#pv-out .newtag").length, colored: $$("#pv-out td.pos, #pv-out td.neg").length, hash: location.hash.slice(0, 120) };
    change($("#pv-dim"), "account"); await sleep(150);
    r.dim = { first: ($("#pv-out tbody tr.click td:nth-child(2)") || {}).textContent, hashHasDim: location.hash.includes("dim=account") };
    $("#pv-pct").checked = true; change($("#pv-pct")); await sleep(150);
    r.pct = { dollar: /\$/.test($("#tp-analyze").textContent), selbar: $("#pv-selbar").hidden, lists: $("#pv-lists").innerHTML.length, clickRows: $$("#pv-out tr.click").length, boxes: $$("#pv-out input").length };
    $("#pv-pct").checked = false; change($("#pv-pct"));
    click($("[data-tab=statement]")); await sleep(150);
    input($("#x-q"), "lab supplies"); await sleep(450);
    r.search = { tab: sel(), count: $("#gr-count").textContent.slice(0, 70) };
    const bars = id => { const c = $(id + " canvas"), ch = c && Chart.getChart(c); return ch ? { title: $(id + " .rb-title").textContent, n: ch.data.labels.length, sets: ch.data.datasets.map(d => d.label), sum: ch.data.datasets.reduce((a, d) => a + d.data.reduce((x, y) => x + y, 0), 0) } : null; };
    r.txBars = bars("#gr-bars");
    let saved = null; const make = URL.createObjectURL; URL.createObjectURL = b => { saved = b; return make.call(URL, b); };
    $("#x-agent-q").value = "What changed?"; click($("#x-agent-save")); await sleep(50);
    r.agent = { text: saved ? await saved.text() : "", msg: $("#x-agent-msg").textContent }; URL.createObjectURL = make;
    input($("#x-q"), ""); await sleep(300);
    if ($("[data-tab=purchases]")) {
      click($("[data-tab=purchases]")); await sleep(250);
      const n0 = $("#px-count").textContent.slice(0, 50);
      const strip = () => $$("#px-strip .kpi .v").pop().textContent, month = bars("#px-bars"), total = strip();
      change($("#px-bars .rb-step"), "fy"); await sleep(100);
      r.pxBars = { month, fy: bars("#px-bars"), total };
      change($("#px-view"), "groups"); await sleep(100);
      click($("#px-body tr.drow")); await sleep(50);
      r.pxGroups = { names: $$("#px-body tr.drow td:first-child").map(t => t.textContent), bars: bars("#px-bars"), detail: $$("#px-body tr.detail tbody tr").length };
      r.pxChecks = { hidden: $("#px-checks").hidden, text: $("#px-checks summary").textContent, kinds: $$("#px-checks h4").map(h => h.textContent) };
      const tick = $("#px-checks input");
      if (tick) { tick.checked = true; change(tick); r.pxChecks.after = $("#px-checks summary").textContent; r.pxChecks.kept = Object.values(localStorage).some(v => v.includes("check|")); }
      change($("#px-view"), "lines"); await sleep(50);
      input($("#x-q"), "acetonitrile"); await sleep(450);
      r.purchases = { n0, n1: $("#px-count").textContent.slice(0, 50), strip: $$("#px-strip .kpi").length };
      input($("#x-q"), "");
    }
    const first = $$("[role=tab]")[0]; first.focus(); click(first); await sleep(100);
    first.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowRight", bubbles: true })); await sleep(150);
    r.arrow = sel();
    click($("#nav a[data-tab=analyze]")); await sleep(250);
    r.navTab = sel();
    r.stored = Object.keys(localStorage).filter(k => k.startsWith("ucdcf-ui"));
    r.errors = window.__errs;
  } catch (e) { r.error = String((e && e.stack) || e); }
  document.body.insertAdjacentHTML("beforeend", "<pre id=__result></pre>");
  document.getElementById("__result").textContent = JSON.stringify(r);
}, 800));
