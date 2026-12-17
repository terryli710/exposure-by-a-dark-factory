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
.layout { display:grid; grid-template-columns:minmax(0,1fr) 340px; gap:14px;
          align-items:start; }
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
.empty { color:var(--muted); padding:16px 8px; }
.urgent { list-style:none; margin:0; padding:0; }
.urgent li { border:1px solid var(--line); border-left:4px solid var(--amber);
             border-radius:8px; padding:8px 10px; margin-bottom:8px; }
.urgent li.exploited { border-left-color:var(--red); }
.urgent .why { font-weight:600; font-size:13px; }
.urgent .what { font-size:13px; color:var(--muted); overflow-wrap:anywhere; }
.k { display:none; }
[hidden] { display:none !important; }
@media (max-width:900px) {
  .layout { grid-template-columns:minmax(0,1fr); }
  .urgent-panel { order:-1; }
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
  <p class="status" id="status" aria-live="polite"></p>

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
      <section class="panel">
        <h2>Open exposures</h2>
        <p class="sub" id="list-note">The first 50, by deployment and advisory.</p>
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
        <div class="head" aria-hidden="true"><span>Deployment</span><span>Advisory</span>
          <span>Package</span><span>Version</span><span>Due</span><span>State</span></div>
        <div data-testid="exposures" id="rows"></div>
        <p class="empty" id="rows-empty" hidden></p>
      </section>
      <section class="panel urgent-panel">
        <h2>Act first</h2>
        <p class="sub" id="urgent-note">Exploited and overdue exposures across the fleet.</p>
        <ul class="urgent" id="urgent"></ul>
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

  function hideFleet() {
    $("fleet").hidden = true;
    $("rows").textContent = "";
    $("urgent").textContent = "";
    ["s-day", "s-risk", "s-open", "s-overdue", "s-exploited"].forEach(function (id) {
      $(id).textContent = "";
    });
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
    v.setAttribute("data-testid", tid);
    v.textContent = text;
    s.appendChild(v);
    return s;
  }

  function showRows(list, eco, more) {
    var rows = $("rows");
    rows.textContent = "";
    list.forEach(function (e) {
      var id = "exposure-" + e.deployment_id + "/" + e.advisory_id;
      var row = document.createElement("div");
      row.className = "row";
      row.setAttribute("data-testid", id);
      row.id = "row-" + e.deployment_id + "/" + e.advisory_id;
      var dep = document.createElement("span");
      dep.className = "c-dep mono";
      dep.textContent = e.deployment_id;
      row.appendChild(dep);
      var adv = document.createElement("span");
      adv.className = "c-adv mono";
      adv.textContent = e.advisory_id;
      row.appendChild(adv);
      row.appendChild(cell("c-pkg", id + "-package", e.ecosystem + " " + e.package));
      row.appendChild(cell("c-ver mono", id + "-version", e.version, "version"));
      row.appendChild(cell("c-due", id + "-due", e.fix_by, "due day"));
      var st = document.createElement("span");
      st.className = "c-state";
      var b = document.createElement("span");
      var state = stateOf(e);
      b.className = "badge " + state;
      b.setAttribute("data-testid", id + "-state");
      b.textContent = state;
      st.appendChild(b);
      if (e.exploited && e.overdue) {
        var b2 = document.createElement("span");
        b2.className = "badge overdue";
        b2.textContent = "overdue";
        st.appendChild(document.createTextNode(" "));
        st.appendChild(b2);
      }
      row.appendChild(st);
      rows.appendChild(row);
    });
    var where = eco ? " in " + eco : "";
    $("rows-empty").hidden = list.length > 0;
    $("rows-empty").textContent = "No open exposures" + where + ".";
    // the empty state is said once, by rows-empty (outside the rows container)
    $("list-note").hidden = list.length === 0;
    $("list-note").textContent = list.length === 0 ? "" : (more ? "The first 50 open exposures" + where + ", by deployment and advisory." :
              "All " + list.length + " open exposures" + where + ", by deployment and advisory.");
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

  function rank(e) { return (e.exploited ? 0 : 2) + (e.overdue ? 0 : 1); }

  function showUrgent(res, day) {
    var ul = $("urgent");
    ul.textContent = "";
    var hot = res.list.filter(function (e) { return e.exploited || e.overdue; });
    hot.sort(function (a, b) {
      return rank(a) - rank(b) || cmp(a.fix_by, b.fix_by) ||
             (a.deployment_id < b.deployment_id ? -1 : a.deployment_id > b.deployment_id ? 1 : 0);
    });
    hot.slice(0, 8).forEach(function (e) {
      var li = document.createElement("li");
      li.className = e.exploited ? "exploited" : "overdue";
      var why = document.createElement("div");
      why.className = "why";
      var late = "";
      try {
        var n = BigInt(day) - BigInt(e.fix_by);
        late = " " + n.toString() + (n === BigInt(1) ? " day" : " days");
      } catch (x) {}
      why.textContent = e.exploited && e.overdue ? "Exploited and overdue" + late :
                        e.exploited ? "Exploited — due day " + e.fix_by :
                        "Overdue" + late + " (due day " + e.fix_by + ")";
      var what = document.createElement("div");
      what.className = "what";
      what.textContent = e.deployment_id + " · " + e.ecosystem + " " + e.package + " " +
                         e.version + " · " + e.advisory_id;
      li.appendChild(why);
      li.appendChild(what);
      ul.appendChild(li);
    });
    var note = hot.length === 0 ? "Nothing exploited or overdue. Keep to the daily plans." :
      hot.length > 8 ? "The 8 most urgent of " + hot.length +
                       " exploited or overdue exposures." :
      hot.length + " exploited or overdue exposure" + (hot.length === 1 ? "" : "s") + ".";
    if (!res.complete) { note += " (First " + res.list.length + " exposures read.)"; }
    $("urgent-note").textContent = note;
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
    $("problem").hidden = true;
    var summary, rows;
    read("/summary", token)
      .then(function (s) { summary = s; return loadRows(token); })
      .then(function (r) { rows = r; return readAll(token); })
      .then(function (all) {
        $("error").hidden = true;
        $("error").textContent = "";
        if (isOpen && openedToken !== token) { lastSummary = null; }
        openedToken = token;
        $("welcome").hidden = true;
        showSummary(summary);
        showRows(rows.r.exposures, rows.eco, rows.r.has_more);
        showUrgent(all, summary.day);
        $("fleet").hidden = false;
        $("status").textContent = "Read at " + new Date().toLocaleTimeString() +
                                  " · fleet day " + summary.day;
      })
      .catch(function (err) {
        if (err instanceof NotOps) {
          openedToken = null;
          lastSummary = null;
          hideFleet();
          $("welcome").hidden = false;
          $("error").textContent = "That token is not the operations token. " +
                                   "Check it and choose Open again.";
          $("error").hidden = false;
          $("status").textContent = "";
        } else {
          // no stale fleet under the problem (DESIGN.md "Other error / service down");
          // the opened token is kept, so Refresh can try again
          hideFleet();
          $("problem").textContent = "The fleet could not be read (" +
            (err && err.message ? err.message : "no answer from the service") +
            "). Try Refresh in a moment.";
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
      $("status").textContent = "";
    }).catch(function (err) {
      if (err instanceof NotOps) { load(token, false); return; }
      hideFleet();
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
