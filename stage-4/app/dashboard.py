"""GET /dashboard: the operations page (stage 2 "Dashboard").

One self-contained HTML document (inline CSS and script, nothing from another
host). The page reads the fleet through the public API with the ops token in
the Authorization header only. Integers are read from the response text as
strings, so the numbers shown are exact at any size.
"""


class Html(str):
    """Response text served as text/html."""


PAGE = Html(r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Exposure · Operations</title>
<style>
:root { --ink:#1b2430; --muted:#5b6777; --line:#dfe3e8; --bg:#f4f6f8; --card:#fff;
        --red:#b42318; --red-bg:#fee4e2; --amber:#8a4b00; --amber-bg:#fef0c7;
        --blue:#1d4ed8; --green:#067647; --green-bg:#dcfae6; }
* { box-sizing:border-box; }
body { margin:0; font:15px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
       color:var(--ink); background:var(--bg); }
header { background:#16202c; color:#fff; padding:10px 16px; }
.bar { max-width:1180px; margin:0 auto; display:flex; flex-wrap:wrap; gap:8px 16px;
       align-items:center; justify-content:space-between; }
.brand { font-weight:650; letter-spacing:.2px; white-space:nowrap; }
.brand small { font-weight:400; color:#aab6c4; margin-left:6px; }
form.signin { display:flex; gap:6px; flex:1 1 320px; max-width:520px; min-width:0; }
form.signin input { flex:1; min-width:0; padding:7px 10px; border-radius:6px;
       border:1px solid #3a4a5c; background:#0f1822; color:#fff; font:inherit; }
button { font:inherit; padding:7px 12px; border-radius:6px; border:1px solid transparent;
         cursor:pointer; white-space:nowrap; }
button.primary { background:var(--blue); color:#fff; }
button.ghost { background:transparent; color:#fff; border-color:#3a4a5c; }
button:disabled { opacity:.5; cursor:default; }
main { max-width:1180px; margin:0 auto; padding:14px 16px 40px; }
.notice { padding:10px 12px; border-radius:8px; margin:0 0 12px; }
.notice.error { background:var(--red-bg); color:var(--red); border:1px solid #fecdca; }
.notice.info { background:#eef4ff; color:#1e3a8a; border:1px solid #d1e0ff; }
.status { color:var(--muted); font-size:14px; margin:0 0 10px; min-height:20px; }
.welcome { background:var(--card); border:1px solid var(--line); border-radius:10px;
           padding:18px; }
.welcome h1 { font-size:20px; margin:0 0 6px; }
.welcome p { margin:6px 0; color:var(--muted); }
.cards { display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:10px;
         margin-bottom:14px; }
.card { background:var(--card); border:1px solid var(--line); border-radius:10px;
        padding:10px 12px; min-width:0; }
.card .label { color:var(--muted); font-size:12px; text-transform:uppercase;
               letter-spacing:.4px; }
.card .value { font-size:24px; font-weight:650; overflow-wrap:anywhere; }
.card .delta { font-size:12px; color:var(--muted); min-height:16px; }
.card.alert .value { color:var(--red); }
.card.warn .value { color:var(--amber); }
.layout { display:grid; grid-template-columns:minmax(0,1fr) 340px; column-gap:14px;
          row-gap:0; align-items:start;
          grid-template-areas:"trend trend" "filt urg" "list urg"; grid-template-rows:auto auto 1fr; }
.layout > .trend { grid-area:trend; }
.filterbar { grid-area:filt; border-bottom:0 !important; border-radius:10px 10px 0 0 !important;
             padding-bottom:4px !important; }
.listpanel { grid-area:list; border-top:0 !important; border-radius:0 0 10px 10px !important;
             padding-top:0 !important; }
.listpanel h2.phone { display:none; }
.urgent-panel { grid-area:urg; }
.counts { font-size:13px; color:var(--muted); margin:0; }
.counts b { color:var(--ink); }
.counts .x { color:var(--red); font-weight:600; } .counts .o { color:var(--amber); font-weight:600; }
.age { color:var(--muted); font-size:13px; }
.age.old { color:var(--amber); font-weight:600; }
.row.hl { background:#fff7d6; outline:2px solid var(--amber); outline-offset:-2px;
          border-radius:6px; }
.urgent li { cursor:pointer; }
.urgent li:hover, .urgent li:focus { background:#f8fafc; outline:2px solid var(--blue);
                                     outline-offset:1px; }
.urgent .pos { font-size:12px; color:var(--blue); margin-top:2px; }
.urgent .far { font-size:12px; color:var(--muted); margin-top:4px; }
section.panel { background:var(--card); border:1px solid var(--line); border-radius:10px;
                padding:12px; min-width:0; }
.panel h2 { font-size:16px; margin:0 0 4px; }
.panel .sub { color:var(--muted); font-size:13px; margin:0 0 10px; }
.tools { display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-bottom:8px; }
.tools label { font-size:13px; color:var(--muted); }
select { font:inherit; padding:6px 8px; border-radius:6px; border:1px solid var(--line);
         background:#fff; }
.head, .row { display:grid; grid-template-columns:1.1fr 1.1fr 1.3fr .9fr .6fr .8fr;
              gap:8px; align-items:center; padding:7px 8px; }
.head { font-size:12px; color:var(--muted); text-transform:uppercase;
        border-bottom:1px solid var(--line); }
.row { border-bottom:1px solid #eef0f3; font-size:14px; }
.row > span { overflow-wrap:anywhere; min-width:0; }
.mono { font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:13px; }
.badge { display:inline-block; padding:1px 8px; border-radius:999px; font-size:12px;
         font-weight:600; }
.badge.exploited { background:var(--red-bg); color:var(--red); }
.badge.overdue { background:var(--amber-bg); color:var(--amber); }
.badge.open { background:var(--green-bg); color:var(--green); }
.badge.accepted { background:#eef4ff; color:#1e3a8a; font-weight:500; }
.urgent li.accepted { border-left-color:#8da2c9; }
.more { margin-top:10px; display:flex; gap:10px; align-items:center; flex-wrap:wrap; }
.more .sub { margin:0; }
button.plain { background:#fff; color:var(--blue); border-color:var(--line); }
#more-rows .row { background:#fcfcfd; }
#fleet.stale .cards .value, #fleet.stale .rows-all, #fleet.stale .urgent, #fleet.stale .trend,
#fleet.stale .counts { opacity:.45; }
#fleet.stale .cards .delta { visibility:hidden; }
.age:not(:empty)::before { content:"\00a0· "; }
#status:empty + .age::before { content:""; }
#urgent-all { display:none; }
.trend { display:flex; align-items:center; gap:10px; flex-wrap:wrap; background:var(--card);
         border:1px solid var(--line); border-radius:10px; padding:8px 12px; margin:-4px 0 14px;
         min-width:0;
         font-size:13px; color:var(--muted); }
.trend svg { width:180px; height:30px; flex:0 0 auto; }
.trend polyline { fill:none; stroke:var(--blue); stroke-width:2; stroke-linejoin:round; }
.trend circle { fill:var(--blue); }
.trend b { color:var(--ink); font-weight:600; }
.trend .up { color:var(--red); font-weight:600; } .trend .down { color:var(--green); font-weight:600; }
.empty { color:var(--muted); padding:16px 8px; }
.urgent { list-style:none; margin:0; padding:0; }
.urgent li { border:1px solid var(--line); border-left:4px solid var(--amber);
             border-radius:8px; padding:8px 10px; margin-bottom:8px; }
.urgent li.exploited { border-left-color:var(--red); }
.urgent .why { font-weight:600; font-size:13px; }
.urgent .what { font-size:13px; color:var(--muted); overflow-wrap:anywhere; }
.urgent .act { font-size:13px; font-weight:600; color:var(--ink); }
.badge.amended { background:#eef2ff; color:#3730a3; }
.k { display:none; }
[hidden] { display:none !important; }
@media (max-width:900px) {
  /* the risk trend first; gaps as margins, so a hidden part leaves no gap */
  .layout { grid-template-columns:minmax(0,1fr); row-gap:0;
            grid-template-areas:"trend" "filt" "urg" "list"; grid-template-rows:auto; }
  .layout > * { margin:0 0 14px 0 !important; }
  .filterbar { border-bottom:1px solid var(--line) !important; border-radius:10px !important;
               padding-bottom:12px !important; }
  .listpanel { border-top:1px solid var(--line) !important; border-radius:10px !important;
               padding-top:12px !important; }
  .listpanel h2.phone { display:block; }
  .cards { grid-template-columns:repeat(2,minmax(0,1fr)); }
  .cards .card:first-child { grid-column:1 / -1; }
}
@media (max-width:640px) {
  .head { display:none; }
  .row { grid-template-columns:minmax(0,1fr) auto; gap:2px 8px; padding:9px 4px; }
  .row .c-dep { grid-column:1; font-weight:600; }
  .row .c-state { grid-column:2; grid-row:1; text-align:right; }
  .row .c-adv, .row .c-pkg, .row .c-ver, .row .c-due { font-size:13px; }
  .row .c-adv, .row .c-pkg { grid-column:1; }
  .row .c-due, .row .c-ver { grid-column:2; text-align:right; }
  .row .c-adv { grid-row:2; } .row .c-due { grid-row:2; }
  .row .c-pkg { grid-row:3; } .row .c-ver { grid-row:3; }
  .k { display:inline; color:var(--muted); }
  .cards { grid-template-columns:repeat(3,minmax(0,1fr)); gap:8px; }
  .cards .card:first-child { grid-column:auto; }
  .cards .card:nth-child(2) { grid-column:span 2; }
  .card { padding:8px 10px; }
  .card .label { font-size:11px; letter-spacing:.2px; }
  .card .delta.same { display:none; }
  .urgent.short li:nth-child(n+4) { display:none; }
  #urgent-all { display:inline-block; }
  #urgent-all[hidden] { display:none !important; }
  .card .value { font-size:20px; }
}
</style>
</head>
<body>
<header>
  <div class="bar">
    <div class="brand">Exposure <small>Operations dashboard</small></div>
    <form class="signin" id="signin" autocomplete="off">
      <input data-testid="dashboard-token" id="token" type="password"
             placeholder="Ops token" aria-label="Ops token">
      <button class="primary" data-testid="dashboard-open" id="open" type="submit">Open</button>
      <button class="ghost" data-testid="dashboard-refresh" id="refresh" type="button"
              disabled>Refresh</button>
    </form>
  </div>
</header>
<main>
  <div class="notice error" data-testid="dashboard-error" id="error" role="alert" hidden></div>
  <div class="notice error" id="problem" role="alert" hidden></div>
  <p class="status"><span id="status" aria-live="polite"></span><span class="age" id="age"></span></p>

  <div class="welcome" id="welcome">
    <h1>Fleet exposure at a glance</h1>
    <p>Enter the operations token and choose <b>Open</b> to see today's risk, the
       exposures to act on first, and every open exposure by ecosystem.</p>
    <p>Only the operations token opens this page. It is sent in the request header
       and is not stored.</p>
  </div>

  <div id="fleet" hidden>
    <div class="cards">
      <div class="card"><div class="label">Day</div>
        <div class="value" data-testid="summary-day" id="s-day"></div>
        <div class="delta" id="d-day"></div></div>
      <div class="card"><div class="label">Risk</div>
        <div class="value" data-testid="summary-risk" id="s-risk"></div>
        <div class="delta" id="d-risk"></div></div>
      <div class="card"><div class="label">Open exposures</div>
        <div class="value" data-testid="summary-open-exposures" id="s-open"></div>
        <div class="delta" id="d-open"></div></div>
      <div class="card warn"><div class="label">Overdue</div>
        <div class="value" data-testid="summary-overdue" id="s-overdue"></div>
        <div class="delta" id="d-overdue"></div></div>
      <div class="card alert"><div class="label">Exploited open</div>
        <div class="value" data-testid="summary-exploited-open" id="s-exploited"></div>
        <div class="delta" id="d-exploited"></div></div>
    </div>

    <div class="layout">
      <div class="trend" id="trend" hidden aria-live="polite"></div>
      <section class="panel filterbar">
        <h2>Open exposures</h2>
        <div class="tools">
          <label for="eco">Ecosystem</label>
          <select data-testid="exposures-ecosystem" id="eco">
            <option value="">All ecosystems</option>
            <option value="plain">plain</option>
            <option value="wren">wren</option>
            <option value="heron">heron</option>
            <option value="crane">crane</option>
          </select>
        </div>
        <p class="counts" id="counts" aria-live="polite"></p>
      </section>
      <section class="panel listpanel">
        <h2 class="phone">Exposure list</h2>
        <p class="sub" id="list-note">The first 50, by deployment and advisory.</p>
        <div class="rows-all">
        <div class="head" aria-hidden="true"><span>Deployment</span><span>Advisory</span>
          <span>Package</span><span>Version</span><span>Due</span><span>State</span></div>
        <div data-testid="exposures" id="rows"></div>
        <div id="more-rows"></div>
        </div>
        <p class="empty" id="rows-empty" hidden></p>
        <div class="more" id="more" hidden>
          <button class="plain" id="more-btn" type="button">Show the next 50</button>
          <p class="sub" id="more-note"></p>
        </div>
      </section>
      <section class="panel urgent-panel">
        <h2>Act first</h2>
        <p class="sub" id="urgent-note">Exploited and overdue exposures across the fleet.</p>
        <ul class="urgent short" id="urgent"></ul>
        <button class="plain" id="urgent-all" type="button" hidden>Show all</button>
      </section>
    </div>
  </div>
</main>
<script>
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var openedToken = null;   // the token of the last successful open (used by Refresh)
  var lastSummary = null;   // previous reading, to show how the figures moved
  var busy = false;
  var allRead = null;       // every exposure read for Act first: {list, complete}
  var notes = null;         // GET /dashboard/notes: amended days, withdrawn count, closing versions
  var readAt = null;        // when the figures on screen were read (Date)
  var failedAt = null;      // when the last read failed, if it did after readAt

  function ago(t) {
    var s = Math.max(0, Math.round((Date.now() - t.getTime()) / 1000));
    if (s < 45) { return "just now"; }
    var m = Math.round(s / 60);
    if (m < 60) { return m + " min ago"; }
    var h = Math.floor(m / 60);
    return h + " h " + (m % 60) + " min ago";
  }
  function showAge() {
    var el = $("age");
    if (!readAt) { el.textContent = ""; el.className = "age"; return; }
    var t = readAt.toLocaleTimeString();
    el.textContent = failedAt ? "Greyed figures are from the last good read, " + t + " (" +
                     ago(readAt) + "); the read at " + failedAt.toLocaleTimeString() + " failed." :
                     "Figures read " + t + " (" + ago(readAt) + ")";
    el.className = "age" + ((failedAt || Date.now() - readAt.getTime() > 600000) ? " old" : "");
  }
  setInterval(showAge, 15000);

  // Every integer value becomes a string before parsing: exact at any size.
  function parse(text) {
    return JSON.parse(text.replace(/(:\s*)(-?\d+)(?=\s*[,}\]])/g, '$1"$2"'));
  }

  function get(path, token) {
    return fetch(path, { headers: { "Authorization": "Bearer " + token },
                         cache: "no-store" })
      .then(function (r) {
        return r.text().then(function (t) { return { status: r.status, text: t }; });
      });
  }

  function NotOps() {}

  function read(path, token) {
    return get(path, token).then(function (r) {
      if (r.status === 401 || r.status === 403) { throw new NotOps(); }
      if (r.status !== 200) { throw new Error("The service answered " + r.status + "."); }
      return parse(r.text);
    });
  }

  function clearFleet() {
    $("rows").textContent = "";
    $("urgent").textContent = "";
    $("counts").textContent = "";
    ["s-day", "s-risk", "s-open", "s-overdue", "s-exploited"].forEach(function (id) {
      $(id).textContent = "";
      $("d" + id.slice(1)).textContent = "";
    });
  }

  // a failed read after a good one: the last good figures stay, greyed, with their age
  function failFleet() {
    $("fleet").classList.add("stale");
    $("more-btn").disabled = true;
  }

  function hideFleet() {
    $("fleet").hidden = true;
    readAt = failedAt = null;
    allRead = null;
    showAge();
    clearFleet();
    $("more").hidden = true;
    $("trend").hidden = true;
    trendSeq++;
    $("fleet").classList.remove("stale");
  }

  function cmp(a, b) {   // compare decimal integer strings
    if (a.length !== b.length) { return a.length < b.length ? -1 : 1; }
    return a < b ? -1 : a > b ? 1 : 0;
  }

  function diff(a, b) {  // a - b for decimal strings, as text with a sign
    try { var d = BigInt(a) - BigInt(b); } catch (e) { return ""; }
    if (d === 0n) { return "no change since last read"; }
    return (d > 0n ? "▲ +" : "▼ ") + d.toLocaleString("en-US") + " since last read";
  }

  function showSummary(s) {
    var map = { "s-day": "day", "s-risk": "risk", "s-open": "open_exposures",
                "s-overdue": "overdue", "s-exploited": "exploited_open" };
    Object.keys(map).forEach(function (id) {
      var now = s[map[id]];
      $(id).textContent = now;
      var d = $("d" + id.slice(1));
      d.className = "delta" + (lastSummary && lastSummary[map[id]] === now ? " same" : "");
      d.textContent = (lastSummary && id !== "s-day") ? diff(now, lastSummary[map[id]]) :
                      (id === "s-day" && lastSummary && lastSummary.day !== now ?
                       "was day " + lastSummary.day : "");
    });
    lastSummary = s;
  }

  function stateOf(e) { return e.exploited ? "exploited" : e.overdue ? "overdue" : "open"; }

  function cell(cls, tid, text, key) {
    var s = document.createElement("span");
    s.className = cls;
    if (key) {
      var k = document.createElement("span");
      k.className = "k";
      k.textContent = key + " ";
      s.appendChild(k);
    }
    var v = document.createElement("span");
    if (tid) { v.setAttribute("data-testid", tid); }
    v.textContent = text;
    s.appendChild(v);
    return s;
  }

  // tagged: the first 50 carry the page's fixed data-testid names; rows read with
  // "Show the next 50" are drawn the same way without them, outside `exposures`
  function rowOf(e, tagged) {
    var id = "exposure-" + e.deployment_id + "/" + e.advisory_id;
    var row = document.createElement("div");
    row.className = "row";
    if (tagged) { row.setAttribute("data-testid", id); }
    row.id = "row-" + e.deployment_id + "/" + e.advisory_id;
    row.tabIndex = -1;
    var dep = document.createElement("span");
    dep.className = "c-dep mono";
    dep.textContent = e.deployment_id;
    row.appendChild(dep);
    var adv = document.createElement("span");
    adv.className = "c-adv mono";
    adv.textContent = e.advisory_id;
    row.appendChild(adv);
    var t = tagged ? id : null;
    row.appendChild(cell("c-pkg", t && t + "-package", e.ecosystem + " " + e.package));
    row.appendChild(cell("c-ver mono", t && t + "-version", e.version, "version"));
    row.appendChild(cell("c-due", t && t + "-due", e.fix_by, "due day"));
    var st = document.createElement("span");
    st.className = "c-state";
    var b = document.createElement("span");
    var state = stateOf(e);
    b.className = "badge " + state;
    if (tagged) { b.setAttribute("data-testid", id + "-state"); }
    b.textContent = state;
    st.appendChild(b);
    if (e.exploited && e.overdue) {
      var b2 = document.createElement("span");
      b2.className = "badge overdue";
      b2.textContent = "overdue";
      st.appendChild(document.createTextNode(" "));
      st.appendChild(b2);
    }
    var amended = notes && notes.amended ? notes.amended[e.advisory_id] : undefined;
    if (amended !== undefined && amended !== null) {
      var b4 = document.createElement("span");
      b4.className = "badge amended";
      b4.title = "The advisory was amended on day " + amended + "; due day and ranges are the amended ones";
      b4.textContent = "amended day " + amended;
      st.appendChild(document.createTextNode(" "));
      st.appendChild(b4);
    }
    if (e.accepted_until !== null && e.accepted_until !== undefined) {
      var b3 = document.createElement("span");
      b3.className = "badge accepted";
      b3.title = "The team accepted this risk until day " + e.accepted_until;
      b3.textContent = "accepted to " + e.accepted_until;
      st.appendChild(document.createTextNode(" "));
      st.appendChild(b3);
    }
    row.appendChild(st);
    return row;
  }

  function showRows(list, eco, more) {
    var rows = $("rows");
    rows.textContent = "";
    $("more-rows").textContent = "";
    list.forEach(function (e) { rows.appendChild(rowOf(e, true)); });
    shown = { eco: eco, n: list.length, more: more,
              after: list.length ? list[list.length - 1] : null };
    showMore();
    var where = eco ? " in " + eco : "";
    $("rows-empty").hidden = list.length > 0;
    $("rows-empty").textContent = "No open exposures" + where + ".";
    // the empty state is said once, by rows-empty (outside the rows container)
    $("list-note").hidden = list.length === 0;
    $("list-note").textContent = list.length === 0 ? "" : (more ? "The first 50 open exposures" + where + ", by deployment and advisory." :
              "All " + list.length + " open exposures" + where + ", by deployment and advisory.");
  }

  var shown = null;         // what the list shows: {eco, n, more, after (last exposure)}
  function showMore() {
    $("more").hidden = !shown || !shown.more;
    $("more-btn").disabled = false;
    if (!shown) { return; }
    var total = allRead && allRead.complete ? allRead.list.filter(function (e) {
      return !shown.eco || e.ecosystem === shown.eco; }).length : null;
    $("more-note").textContent = "Rows 1–" + shown.n + (total !== null ? " of " + total : "") +
                                 " shown.";
  }
  $("more-btn").addEventListener("click", function () {
    if (!shown || !shown.after || openedToken === null || busy) { return; }
    var a = shown.after, eco = shown.eco, seq = rowSeq;
    $("more-btn").disabled = true;
    var q = "/exposures?limit=50&after=" + encodeURIComponent(a.deployment_id + "/" + a.advisory_id) +
            (eco ? "&ecosystem=" + encodeURIComponent(eco) : "");
    read(q, openedToken).then(function (r) {
      if (seq !== rowSeq) { return; }
      r.exposures.forEach(function (e) { $("more-rows").appendChild(rowOf(e, false)); });
      shown.n += r.exposures.length;
      shown.more = r.has_more;
      if (r.exposures.length) { shown.after = r.exposures[r.exposures.length - 1]; }
      showMore();
    }).catch(function () {
      $("more-btn").disabled = false;
      $("more-note").textContent = "The next rows could not be read. Try again.";
    });
  });

  function showCounts(eco) {
    var el = $("counts");
    el.textContent = "";
    if (!allRead) { return; }
    var n = 0, x = 0, o = 0, a = 0;
    allRead.list.forEach(function (e) {
      if (eco && e.ecosystem !== eco) { return; }
      n++; if (e.exploited) { x++; } if (e.overdue) { o++; }
      if (e.accepted_until !== null && e.accepted_until !== undefined) { a++; }
    });
    function part(cls, text) {
      var b = document.createElement(cls ? "span" : "b");
      if (cls) { b.className = cls; }
      b.textContent = text;
      el.appendChild(b);
    }
    part("", n.toLocaleString("en-US") + " open");
    el.appendChild(document.createTextNode(eco ? " in " + eco + " · " : " in all ecosystems · "));
    part("x", x.toLocaleString("en-US") + " exploited");
    el.appendChild(document.createTextNode(" · "));
    part("o", o.toLocaleString("en-US") + " overdue");
    if (a) { el.appendChild(document.createTextNode(" · " + a.toLocaleString("en-US") + " accepted")); }
    // read() hands every integer over as a string (exact at any size), so compare as text
    var wd = notes && notes.withdrawn !== null && notes.withdrawn !== undefined ?
             String(notes.withdrawn) : "0";
    if (/^[1-9][0-9]*$/.test(wd)) {
      el.appendChild(document.createTextNode(" · " + Number(wd).toLocaleString("en-US") +
        (wd === "1" ? " advisory" : " advisories") + " withdrawn (fleet)"));
    }
    if (!allRead.complete) {
      el.appendChild(document.createTextNode(" (of the first " + allRead.list.length + " read)"));
    }
  }

  // An Act-first item leads to its row: highlighted in place when the list shows it,
  // else the item says where the row stands in the full list.
  function jumpTo(e, li, pos, total) {
    var prev = document.querySelectorAll(".row.hl");
    for (var i = 0; i < prev.length; i++) { prev[i].classList.remove("hl"); }
    var row = document.getElementById("row-" + e.deployment_id + "/" + e.advisory_id);
    var old = li.querySelector(".far");
    if (old) { li.removeChild(old); }
    if (row && $("rows").contains(row)) {
      row.classList.add("hl");
      row.scrollIntoView({ block: "center", behavior: "smooth" });
      row.focus({ preventScroll: true });
      return;
    }
    var eco = $("eco").value;
    var far = document.createElement("div");
    far.className = "far";
    far.textContent = (eco && eco !== e.ecosystem) ?
      "Not in the list below: it is filtered to " + eco + ". Choose All ecosystems to see it." :
      "Not in the list below, which shows the first 50" + (eco ? " in " + eco : "") +
      " by deployment and advisory. It is row " + pos + " of " + total + ".";
    li.appendChild(far);
  }

  // The urgent list reads every page, so an exploited or overdue exposure far down
  // the fixed list is still shown first.
  var PAGE_CAP = 60;
  function readAll(token) {
    var all = [];
    function step(after, n) {
      var q = "/exposures?limit=500" + (after ? "&after=" + encodeURIComponent(after) : "");
      return read(q, token).then(function (r) {
        all = all.concat(r.exposures);
        if (r.has_more && n + 1 < PAGE_CAP) {
          var last = r.exposures[r.exposures.length - 1];
          return step(last.deployment_id + "/" + last.advisory_id, n + 1);
        }
        return { list: all, complete: !r.has_more };
      });
    }
    return step(null, 0);
  }

  function accepted(e) { return e.accepted_until !== null && e.accepted_until !== undefined; }
  // exploited and overdue first; an exploited exposure whose risk the team accepted last
  function rank(e) { return accepted(e) ? 4 : (e.exploited ? 0 : 2) + (e.overdue ? 0 : 1); }

  function showUrgent(res, day) {
    var ul = $("urgent");
    ul.textContent = "";
    var hot = res.list.filter(function (e) { return e.exploited || e.overdue; });
    hot.sort(function (a, b) {
      return rank(a) - rank(b) || cmp(a.fix_by, b.fix_by) ||
             (a.deployment_id < b.deployment_id ? -1 : a.deployment_id > b.deployment_id ? 1 : 0);
    });
    var at = {};
    res.list.forEach(function (e, i) { at[e.deployment_id + "/" + e.advisory_id] = i + 1; });
    var total = res.list.length;
    hot.slice(0, 8).forEach(function (e, k) {
      var li = document.createElement("li");
      var pos = at[e.deployment_id + "/" + e.advisory_id];
      li.tabIndex = 0;
      li.setAttribute("role", "button");
      li.className = accepted(e) ? "accepted" : e.exploited ? "exploited" : "overdue";
      var why = document.createElement("div");
      why.className = "why";
      var late = "", n = null;
      try {
        n = BigInt(day) - BigInt(e.fix_by);
        late = " " + n.toString() + (n === BigInt(1) ? " day" : " days");
      } catch (x) {}
      why.textContent = accepted(e) ? "Exploited — risk accepted until day " + e.accepted_until :
                        e.exploited && e.overdue ? "Exploited and" + late + " overdue" :
                        e.exploited ? "Exploited — due day " + e.fix_by :
                        (late ? late.trim() + " overdue" : "Overdue") + " (due day " + e.fix_by + ")";
      var what = document.createElement("div");
      what.className = "what";
      what.textContent = e.deployment_id + " · " + e.ecosystem + " " + e.package + " " +
                         e.version + " · " + e.advisory_id;
      // the action: the version that closes it (how late it is, the line above says)
      var act = document.createElement("div");
      act.className = "act";
      var to = notes && notes.closing ? notes.closing[e.deployment_id + "/" + e.advisory_id] : undefined;
      act.textContent = to ? "Move " + e.package + " to " + to :
                        to === null ? "No fixed release yet: watch the feed" :
                        "Move " + e.package + " out of the advisory's ranges";
      var where = document.createElement("div");
      where.className = "pos";
      where.textContent = (k + 1) + " of " + hot.length + " urgent · row " + pos + " of " +
                          total + (res.complete ? "" : "+") + " · show row →";
      li.appendChild(why);
      li.appendChild(what);
      li.appendChild(act);
      li.appendChild(where);
      li.addEventListener("click", function () { jumpTo(e, li, pos, total); });
      li.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); jumpTo(e, li, pos, total); }
      });
      ul.appendChild(li);
    });
    var note = hot.length === 0 ? "Nothing exploited or overdue. Keep to the daily plans." :
      hot.length > 8 ? "The 8 most urgent of " + hot.length +
                       " exploited or overdue exposures." :
      hot.length + " exploited or overdue exposure" + (hot.length === 1 ? "" : "s") + ".";
    if (!res.complete) { note += " (First " + res.list.length + " exposures read.)"; }
    $("urgent-note").textContent = note;
    // on a phone the first 3 stand above the list; the rest one tap away
    ul.className = "urgent short";
    var shownN = Math.min(8, hot.length);
    $("urgent-all").hidden = shownN <= 3;
    $("urgent-all").textContent = "Show all " + shownN;
  }

  // How risk moved over the last 14 days (GET /summary?as_of=...), drawn after the
  // fleet; only the newest read may draw, and a failed day is left out.
  var trendSeq = 0;
  function showTrend(token, day) {
    var seq = ++trendSeq, last;
    try { last = Number(day); } catch (x) { return; }
    if (!(last >= 1) || last > 9007199254740991) { $("trend").hidden = true; return; }
    var days = [];
    for (var d = Math.max(0, last - 13); d <= last; d++) { days.push(d); }
    Promise.all(days.map(function (d) {
      return read("/summary?as_of=" + d, token).then(function (s) { return [d, s.risk]; },
                                                     function () { return null; });
    })).then(function (pts) {
      if (seq !== trendSeq) { return; }
      pts = pts.filter(function (p) { return p; });
      var el = $("trend");
      el.textContent = "";
      if (pts.length < 2) { el.hidden = true; return; }
      var ys = pts.map(function (p) { return Number(p[1]); });
      var lo = Math.min.apply(null, ys), hi = Math.max.apply(null, ys);
      var W = 180, H = 30, n = pts.length;
      var xy = ys.map(function (y, i) {
        return [(4 + i * (W - 8) / (n - 1)).toFixed(1),
                (H - 4 - (hi === lo ? (H - 8) / 2 : (y - lo) * (H - 8) / (hi - lo))).toFixed(1)];
      });
      var ns = "http://www.w3.org/2000/svg";
      var svg = document.createElementNS(ns, "svg");
      svg.setAttribute("viewBox", "0 0 " + W + " " + H);
      svg.setAttribute("role", "img");
      svg.setAttribute("aria-label", "Risk by day, day " + pts[0][0] + " to day " + pts[n - 1][0]);
      var line = document.createElementNS(ns, "polyline");
      line.setAttribute("points", xy.map(function (p) { return p.join(","); }).join(" "));
      svg.appendChild(line);
      var dot = document.createElementNS(ns, "circle");
      dot.setAttribute("cx", xy[n - 1][0]); dot.setAttribute("cy", xy[n - 1][1]); dot.setAttribute("r", "3");
      svg.appendChild(dot);
      var t = document.createElement("span");
      t.appendChild(document.createTextNode("Risk, day " + pts[0][0] + " to " + pts[n - 1][0] + ": "));
      var a = document.createElement("b"); a.textContent = BigInt(pts[0][1]).toLocaleString("en-US");
      var b = document.createElement("b"); b.textContent = BigInt(pts[n - 1][1]).toLocaleString("en-US");
      t.appendChild(a); t.appendChild(document.createTextNode(" → ")); t.appendChild(b);
      var dd = BigInt(pts[n - 1][1]) - BigInt(pts[0][1]);
      var c = document.createElement("span");
      c.className = dd > 0n ? "up" : dd < 0n ? "down" : "";
      c.textContent = dd === 0n ? " (no change)" : " (" + (dd > 0n ? "▲ +" : "▼ ") + dd.toLocaleString("en-US") + ")";
      t.appendChild(c);
      el.appendChild(t);
      el.appendChild(svg);
      el.hidden = false;
    });
  }

  var rowSeq = 0;           // only the newest rows request may draw
  function loadRows(token) {
    var eco = $("eco").value;
    var seq = ++rowSeq;
    var q = "/exposures?limit=50" + (eco ? "&ecosystem=" + encodeURIComponent(eco) : "");
    return read(q, token).then(function (r) {
      return { r: r, eco: eco, stale: seq !== rowSeq };
    });
  }

  function load(token, isOpen) {
    if (busy) { return; }
    busy = true;
    $("open").disabled = $("refresh").disabled = true;
    $("status").textContent = isOpen ? "Opening the fleet…" : "Reading the fleet again…";
    showAge();
    var summary, rows;
    read("/summary", token)
      .then(function (s) { summary = s; return loadRows(token); })
      .then(function (r) { rows = r; return readAll(token); })
      .then(function (all) {
        // the notes only add to the screen: without them it is drawn as before
        return read("/dashboard/notes", token).then(function (n) { notes = n; return all; },
                                                    function () { notes = null; return all; });
      })
      .then(function (all) {
        $("error").hidden = true;
        $("error").textContent = "";
        $("problem").hidden = true;
        $("fleet").classList.remove("stale");
        if (isOpen && openedToken !== token) { lastSummary = null; }
        openedToken = token;
        $("welcome").hidden = true;
        showSummary(summary);
        showRows(rows.r.exposures, rows.eco, rows.r.has_more);
        allRead = all;
        showUrgent(all, summary.day);
        showCounts(rows.eco);
        showMore();
        $("fleet").hidden = false;
        readAt = new Date();
        failedAt = null;
        $("status").textContent = "Fleet day " + summary.day;
        showAge();
        showTrend(token, summary.day);
      })
      .catch(function (err) {
        if (err instanceof NotOps) {
          openedToken = null;
          lastSummary = null;
          $("problem").hidden = true;
          hideFleet();
          $("welcome").hidden = false;
          $("error").textContent = "That token is not the operations token. " +
                                   "Check it and choose Open again.";
          $("error").hidden = false;
          $("status").textContent = "";
        } else {
          // no stale figure under the problem (DESIGN.md "Other error / service down"),
          // but the layout stays; the opened token is kept, so Refresh can try again
          if (readAt && !$("fleet").hidden) { failedAt = new Date(); failFleet(); }
          else { hideFleet(); }
          showAge();
          // a network failure (fetch's TypeError) is told in plain words, not the browser's
          $("problem").textContent = "The fleet could not be read: " +
            (err && !(err instanceof TypeError) && err.message ? err.message :
             "the service did not answer.") + " Try Refresh in a moment.";
          $("problem").hidden = false;
          $("status").textContent = "";
        }
      })
      .then(function () {
        busy = false;
        $("open").disabled = false;
        $("refresh").disabled = openedToken === null;
      });
  }

  $("urgent-all").addEventListener("click", function () {
    $("urgent").className = "urgent";
    $("urgent-all").hidden = true;
  });
  $("signin").addEventListener("submit", function (ev) {
    ev.preventDefault();
    load($("token").value, true);
  });
  $("refresh").addEventListener("click", function () {
    if (openedToken !== null) { load(openedToken, false); }
  });
  $("eco").addEventListener("change", function () {
    if (openedToken === null || busy) { return; }
    var token = openedToken;
    $("status").textContent = "Loading exposures…";
    loadRows(token).then(function (r) {
      if (r.stale || openedToken === null) { return; }
      showRows(r.r.exposures, r.eco, r.r.has_more);
      showCounts(r.eco);
      if ($("fleet").classList.contains("stale")) { $("more-btn").disabled = true; }
      $("status").textContent = lastSummary ? "Fleet day " + lastSummary.day : "";
    }).catch(function (err) {
      if (err instanceof NotOps) { load(token, false); return; }
      failedAt = new Date();
      failFleet();
      showAge();
      $("status").textContent = "";
      $("problem").textContent = "The exposures could not be read. Try Refresh.";
      $("problem").hidden = false;
    });
  });
})();
</script>
</body>
</html>
""")
