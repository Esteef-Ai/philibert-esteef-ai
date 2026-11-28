/* SpaceMap: where the space went, on this computer or on a phone on a USB cable (nd_spacemap.py).
 * A drive or folder is scanned once; then a WizTree-style map of any folder, its contents biggest first,
 * the largest files, the file types, likely leftovers, a phone's apps - and Philibert explaining things. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return "&#" + c.charCodeAt(0) + ";"; }); }
  function api(op, data) {
    return fetch("/api/spacemap", { method: "POST", headers: { "Content-Type": "application/json" },
                                    body: JSON.stringify(Object.assign({ op: op }, data || {})) }).then(function (r) { return r.json(); })
      .catch(function (e) { return { ok: false, msg: "Philibert could not do that (" + e.message + ")." }; });
  }
  function toast(m) { var t = $("toast"); t.textContent = m; t.classList.add("on"); clearTimeout(toast.t); toast.t = setTimeout(function () { t.classList.remove("on"); }, 3800); }
  function status(m, cls) { var s = $("status"); s.textContent = m; s.className = cls || ""; }
  function size(b) {
    b = +b || 0;
    if (b >= 1099511627776) return (b / 1099511627776).toFixed(2) + " TB";
    if (b >= 1073741824) return (b / 1073741824).toFixed(1) + " GB";
    if (b >= 1048576) return (b / 1048576).toFixed(1) + " MB";
    if (b >= 1024) return Math.round(b / 1024) + " KB";
    return b + " B";
  }
  function n(x) { return (+x || 0).toLocaleString(); }
  function when(t) {
    if (!t) return "";
    var d = (Date.now() / 1000 - t) / 86400;
    if (d < 1) return "today";
    if (d < 31) return Math.round(d) + " d ago";
    if (d < 365) return Math.round(d / 30) + " mo ago";
    return (d / 365).toFixed(1) + " yr ago";
  }
  var KIND_COLOR = { video: "#e0457b", picture: "#f59e0b", music: "#a78bfa", document: "#38bdf8", archive: "#94a3b8",
                     installer: "#f97316", game: "#22c55e", "disk image": "#64748b", "AI model": "#00f2fe", code: "#84cc16", other: "#475569" };
  var DIR_COLORS = ["#2563eb", "#0891b2", "#7c3aed", "#0d9488", "#4f46e5", "#0369a1", "#9333ea", "#0f766e"];

  var st = { src: null, scan: null, tab: "map", path: "", data: null, sel: null, help: {}, poll: null, sources: null, model: "" };

  /* ---------------- the sources ---------------- */
  function loadSources() {
    return api("sources").then(function (r) {
      st.sources = r; st.model = r.model || "";
      $("model").textContent = st.model ? "Philibert is helping · " + st.model : "No chat model - Philibert's help is off";
      drawNav();
    });
  }
  function drawNav() {
    var r = st.sources || { drives: [], phones: [] }, h = "<h3>This computer</h3>";
    (r.drives || []).forEach(function (d) {
      var pct = d.total ? Math.round(100 * d.used / d.total) : 0;
      h += '<button class="item' + (st.scan && st.scan.src === "pc" && st.scan.path === d.path ? " on" : "") + '" type="button" data-pc="' + esc(d.path) + '" data-label="' + esc(d.name) + '">'
        + "<b>" + esc(d.name) + "</b><small>" + size(d.free) + " free of " + size(d.total) + '</small><div class="usage"><i class="' + (pct > 90 ? "full" : "") + '" style="width:' + pct + '%"></i></div></button>';
    });
    if (r.home) h += '<button class="item" type="button" data-pc="' + esc(r.home) + '" data-label="Your user folder"><b>Your user folder</b><small>' + esc(r.home) + "</small></button>";
    h += "<h3>Phone on a USB cable</h3>";
    if (!r.adb) {
      h += '<p class="navnote">To look inside an Android phone, SpaceMap uses Google\'s ADB tool (about 13 MB, shared with Android Bully).</p>'
        + '<button class="btn" id="adbGet" type="button" style="margin:0 10px">SET UP PHONE ACCESS</button><p class="navnote" id="adbMsg"></p>';
    } else if (!(r.phones || []).length) {
      h += '<p class="navnote">Plug a phone in with a USB cable, turn on USB debugging (Settings → Developer options), then <a href="#" id="phRe" style="color:var(--cyan)">look again</a>.</p>';
    } else {
      r.phones.forEach(function (p) {
        h += '<button class="item' + (st.scan && st.scan.src === p.serial ? " on" : "") + '" type="button" data-ph="' + esc(p.serial) + '" data-label="' + esc(p.name) + '"' + (p.status === "ready" ? "" : " disabled") + ">"
          + "<b>📱 " + esc(p.name) + "</b><small>" + esc(p.status === "ready" ? "ready" : p.note) + "</small></button>";
      });
      h += '<p class="navnote"><a href="#" id="phRe" style="color:var(--cyan)">Look again</a></p>';
    }
    $("nav").innerHTML = h;
    $("nav").querySelectorAll("[data-pc]").forEach(function (b) { b.onclick = function () { startScan("pc", b.dataset.pc, b.dataset.label); }; });
    $("nav").querySelectorAll("[data-ph]").forEach(function (b) { b.onclick = function () { startScan(b.dataset.ph, "", b.dataset.label); }; });
    if ($("phRe")) $("phRe").onclick = function (e) { e.preventDefault(); loadSources(); };
    if ($("adbGet")) $("adbGet").onclick = function () {
      this.disabled = true;
      api("adb_get").then(function adbPoll() {
        api("adb_progress").then(function (p) {
          if ($("adbMsg")) $("adbMsg").textContent = p.msg + (p.state === "running" ? " " + p.pct + "%" : "");
          if (p.state === "running") setTimeout(adbPoll, 600); else loadSources();
        });
      });
    };
  }

  /* ---------------- scanning ---------------- */
  function startScan(src, path, label) {
    api("start", { src: src, path: path, label: label }).then(function (r) {
      if (!r.ok) return toast(r.msg);
      st.help = {}; st.sel = null; st.path = ""; st.tab = "map"; st.data = null;
      poll();
    });
  }
  function poll() {
    clearTimeout(st.poll);
    api("status").then(function (s) {
      st.scan = s;
      if (s.state === "running") { drawScanning(s); st.poll = setTimeout(poll, 500); return; }
      drawNav();
      $("rescan").hidden = s.state === "none";
      if (s.state === "none") return drawWelcome();
      if (s.state === "error") toast(s.msg);
      openPath(st.path || s.path);
    });
  }
  function drawScanning(s) {
    var d = s.disk || {}, pct = d.used ? Math.min(99, Math.round(100 * s.bytes / d.used)) : 0;
    $("view").innerHTML = '<h1>Scanning ' + esc(s.label) + "</h1>"
      + '<p class="lead">' + (s.src === "pc" ? "Reading every folder - a whole drive takes a minute or two." : "Reading the phone's storage over the cable - this can take a few minutes.") + "</p>"
      + '<div class="card"><div class="bar"><i style="width:' + pct + '%"></i></div><div class="stats">'
      + "<div><small>Files</small><b>" + n(s.files) + "</b></div><div><small>Found</small><b>" + size(s.bytes) + "</b></div>"
      + (d.used ? "<div><small>In use on it</small><b>" + size(d.used) + "</b></div>" : "") + "<div><small>Time</small><b>" + Math.round(s.secs) + " s</b></div></div>"
      + '<div class="cur">' + esc(s.current) + '</div><div style="margin-top:12px"><button class="btn danger" id="stop" type="button">STOP</button></div></div>';
    $("stop").onclick = function () { api("stop"); };
    status("Scanning " + s.label + "… " + n(s.files) + " files", "warn");
  }
  function drawWelcome() {
    var r = st.sources || { drives: [] };
    $("view").innerHTML = "<h1>SpaceMap</h1><p class=\"lead\">See what's filling a drive - or an Android phone on a USB cable - as a map you can click into, "
      + "biggest things first. Ask Philibert what anything is and whether it's safe to delete. Nothing is deleted unless you say so, "
      + "and on this computer it only goes to the Recycle Bin.</p><div class=\"drives\">"
      + (r.drives || []).map(function (d) {
          var pct = d.total ? Math.round(100 * d.used / d.total) : 0;
          return '<button class="drive" type="button" data-pc="' + esc(d.path) + '" data-label="' + esc(d.name) + '"><b>' + esc(d.name) + "</b><small>"
            + size(d.used) + " used · " + size(d.free) + " free</small><div class=\"usage\" style=\"margin-top:10px;height:6px\"><i class=\"" + (pct > 90 ? "full" : "")
            + '" style="width:' + pct + '%"></i></div></button>';
        }).join("") + "</div>";
    $("view").querySelectorAll("[data-pc]").forEach(function (b) { b.onclick = function () { startScan("pc", b.dataset.pc, b.dataset.label); }; });
    status("Pick a drive, a folder or a phone", "");
  }

  /* ---------------- the scanned thing ---------------- */
  function openPath(path) {
    api("view", { path: path }).then(function (r) {
      if (!r.ok) { if (path !== st.scan.path) return openPath(st.scan.path); return toast(r.msg); }
      st.path = r.path; st.data = r; st.sel = null;
      draw();
    });
  }
  function head() {
    var s = st.scan, d = s.disk || {}, gap = d.used && s.src === "pc" && st.path === s.path ? d.used - s.bytes : 0;
    var h = "<h1>" + esc(s.label) + "</h1><div class=\"stats\" style=\"margin-bottom:14px\">"
      + "<div><small>Scanned</small><b>" + size(s.bytes) + "</b></div><div><small>Files</small><b>" + n(s.files) + "</b></div>"
      + (d.total ? "<div><small>Free</small><b>" + size(d.free) + "</b></div><div><small>Drive size</small><b>" + size(d.total) + "</b></div>" : "")
      + "<div><small>Took</small><b>" + s.secs + " s</b></div></div>";
    if (s.state === "cancelled") h += '<p class="note" style="margin-bottom:10px">The scan was stopped early - these numbers are only what it read so far.</p>';
    if (gap > 2 * 1073741824 && s.path.length <= 3)
      h += '<p class="note" style="margin-bottom:10px">' + size(gap) + " in use on this drive is in places Windows doesn't let SpaceMap read (system folders) - it isn't shown.</p>";
    var tabs = [["map", "Map"], ["largest", "Largest files"], ["types", "File types"], ["free", "Space to free"], ["ask", "Ask Philibert"]];
    if (s.apps) tabs.splice(4, 0, ["apps", "Apps"]);
    h += '<div class="tabs" role="tablist">' + tabs.map(function (t) {
      return '<button class="tab' + (st.tab === t[0] ? " on" : "") + '" type="button" role="tab" data-tab="' + t[0] + '">' + t[1] + "</button>"; }).join("") + "</div>";
    return h;
  }
  function draw() {
    var v = $("view");
    v.innerHTML = head() + '<div id="body"></div>';
    v.querySelectorAll("[data-tab]").forEach(function (b) { b.onclick = function () { st.tab = b.dataset.tab; draw(); }; });
    ({ map: drawMap, largest: drawLargest, types: drawTypes, free: drawFree, apps: drawApps, ask: drawAsk })[st.tab]();
    status(st.scan.label + " · " + size(st.scan.bytes) + " in " + n(st.scan.files) + " files", "ok");
  }

  /* the map: squarified treemap of the folder's contents */
  function squarify(items, x, y, w, h) {
    var out = [], total = items.reduce(function (a, b) { return a + b.v; }, 0);
    if (!total || w <= 0 || h <= 0) return out;
    var scale = (w * h) / total, rest = items.map(function (it) { return { it: it, a: it.v * scale }; });
    function worst(row, side) {
      var s = row.reduce(function (a, b) { return a + b.a; }, 0), mx = 0, mn = Infinity;
      row.forEach(function (r) { mx = Math.max(mx, r.a); mn = Math.min(mn, r.a); });
      return Math.max(side * side * mx / (s * s), (s * s) / (side * side * mn));
    }
    while (rest.length) {
      var side = Math.min(w, h), row = [rest[0]], i = 1;
      while (i < rest.length && worst(row.concat([rest[i]]), side) <= worst(row, side)) { row.push(rest[i]); i++; }
      rest = rest.slice(i);
      var s = row.reduce(function (a, b) { return a + b.a; }, 0), thick = s / side, off = 0;
      row.forEach(function (r) {
        var len = r.a / thick;
        if (w >= h) out.push({ it: r.it, x: x, y: y + off, w: thick, h: len });
        else out.push({ it: r.it, x: x + off, y: y, w: len, h: thick });
        off += len;
      });
      if (w >= h) { x += thick; w -= thick; } else { y += thick; h -= thick; }
    }
    return out;
  }
  function colorOf(it, i) { return it.dir ? DIR_COLORS[i % DIR_COLORS.length] : it.rest ? "#334155" : (KIND_COLOR[it.kind] || KIND_COLOR.other); }
  function crumbs() {
    return '<div class="crumbs">' + st.data.crumbs.map(function (c, i) {
      return (i ? "<span>›</span>" : "") + (i === st.data.crumbs.length - 1 ? "<b>" + esc(c.name) + "</b>" : '<a data-go="' + esc(c.path) + '">' + esc(c.name) + "</a>");
    }).join("") + "</div>";
  }
  function drawMap() {
    var d = st.data, items = d.items.filter(function (x) { return x.size > 0; });
    var h = crumbs() + '<div class="map" id="map"></div><div class="legend">'
      + Object.keys(KIND_COLOR).map(function (k) { return '<span><i style="background:' + KIND_COLOR[k] + '"></i>' + k + "</span>"; }).join("")
      + '<span><i style="background:' + DIR_COLORS[0] + '"></i>folders (click to go in)</span></div>'
      + '<div class="card" style="margin-top:14px"><h2>' + esc(d.crumbs[d.crumbs.length - 1].name) + " · " + size(d.size) + " · " + n(d.files) + " files"
      + '<span class="right">' + (d.crumbs.length > 1 ? '<button class="btn sm" id="up" type="button">↑ UP</button>' : "") + "</span></h2>"
      + table(items, d.size, false) + (d.more ? '<p class="note" style="margin-top:8px">… and ' + n(d.more) + " smaller items.</p>" : "") + "</div>";
    $("body").innerHTML = h;
    var m = $("map"), W = m.clientWidth, H = m.clientHeight;
    var boxes = squarify(items.slice(0, 150).map(function (it, i) { return { v: it.size, it: it, i: i }; }), 0, 0, W, H);
    m.innerHTML = boxes.map(function (b) {
      var it = b.it.it, big = b.w > 70 && b.h > 34;
      return '<div class="t' + (st.sel === it.path ? " sel" : "") + '" data-i="' + b.it.i + '" style="left:' + b.x + "px;top:" + b.y + "px;width:" + b.w + "px;height:" + b.h
        + "px;background:" + colorOf(it, b.it.i) + '" title="' + esc(it.name + " - " + size(it.size)) + '">'
        + (big ? "<b>" + (it.dir ? "📁 " : "") + esc(it.name) + "</b><small>" + size(it.size) + "</small>" : "") + "</div>";
    }).join("");
    m.querySelectorAll(".t").forEach(function (el) {
      var it = items[+el.dataset.i];
      el.onclick = function () { if (it.dir) openPath(it.path); else select(it); };
    });
    if ($("up")) $("up").onclick = function () { openPath(d.crumbs[d.crumbs.length - 2].path); };
    wire($("body"), items);
  }
  function table(items, whole, withPath) {
    return "<table><thead><tr><th>Name</th><th style=\"text-align:right\">Size</th><th>Share</th><th style=\"text-align:right\">Files</th><th style=\"text-align:right\">Changed</th><th></th></tr></thead><tbody>"
      + items.map(function (it, i) {
          var pct = whole ? 100 * it.size / whole : 0, sel = st.sel === it.path && it.path;
          return '<tr class="row' + (sel ? " sel" : "") + '" data-i="' + i + '"><td class="name"><span class="ic">' + (it.dir ? "📁" : it.rest ? "…" : "") + "</span>" + esc(it.name)
            + (withPath ? '<span class="path">' + esc(it.path) + "</span>" : "") + '</td><td class="num">' + size(it.size) + '</td><td class="share"><div class="bar"><i style="width:'
            + pct.toFixed(1) + '%"></i></div></td><td class="num">' + (it.dir || it.rest ? n(it.files) : "") + '</td><td class="num">' + when(it.newest) + '</td><td class="act">'
            + (it.rest ? "" : '<button class="btn sm" data-ex="' + i + '" type="button" title="What is this?">?</button> '
              + (st.scan.src === "pc" ? '<button class="btn sm" data-rv="' + i + '" type="button" title="Show in its folder">↗</button> ' : "")
              + '<button class="btn sm danger" data-del="' + i + '" type="button" title="Delete">🗑</button>') + "</td></tr>"
            + (sel && st.help[it.path] ? '<tr><td colspan="6">' + helpBox(it) + "</td></tr>" : "");
        }).join("") + "</tbody></table>";
  }
  function wire(root, items) {
    root.querySelectorAll("[data-go]").forEach(function (a) { a.onclick = function () { openPath(a.dataset.go); }; });
    root.querySelectorAll("tr.row").forEach(function (tr) {
      var it = items[+tr.dataset.i];
      tr.onclick = function (e) { if (e.target.closest("button")) return; if (it.dir && st.tab === "map") openPath(it.path); else if (!it.rest) select(it); };
    });
    root.querySelectorAll("[data-ex]").forEach(function (b) { b.onclick = function () { explain(items[+b.dataset.ex]); }; });
    root.querySelectorAll("[data-rv]").forEach(function (b) { b.onclick = function () { api("reveal", { path: items[+b.dataset.rv].path }).then(function (r) { if (!r.ok) toast(r.msg); }); }; });
    root.querySelectorAll("[data-del]").forEach(function (b) { b.onclick = function () { del(items[+b.dataset.del]); }; });
    root.querySelectorAll("[data-del-help]").forEach(function (b) { b.onclick = function () { del({ path: b.dataset.delHelp, size: +b.dataset.size, name: b.dataset.name }); }; });
  }
  function select(it) { st.sel = it.path; if (!st.help[it.path]) explain(it); else draw(); }

  /* Philibert's help */
  function explain(it) {
    st.sel = it.path;
    st.help[it.path] = { busy: true };
    draw();
    api("explain", { path: it.path }).then(function (r) { st.help[it.path] = r; if (st.sel === it.path) draw(); });
  }
  function helpBox(it) {
    var r = st.help[it.path];
    if (r.busy) return '<div class="help"><p>Philibert is looking at ' + esc(it.name) + "…</p></div>";
    if (!r.ok) return '<div class="help"><p>' + esc(r.msg) + "</p></div>";
    var label = { safe: "Safe to delete", careful: "Be careful", dont: "Don't delete" }[r.verdict];
    return '<div class="help"><h3>' + esc(it.name) + ' <span class="pill ' + r.verdict + '">' + label + '</span><span class="who">Philibert · ' + esc(r.model) + "</span></h3>"
      + "<p>" + esc(r.what) + " " + esc(r.why_big) + "</p><p><b>What to do:</b> " + esc(r.advice) + "</p>"
      + (r.verdict !== "dont" ? '<button class="btn sm danger" type="button" data-del-help="' + esc(it.path) + '" data-size="' + it.size + '" data-name="' + esc(it.name) + '">'
        + (st.scan.src === "pc" ? "MOVE TO THE RECYCLE BIN" : "DELETE FROM THE PHONE") + "</button> " : "")
      + '<span class="note">Philibert can be wrong - it only sees names and sizes, not what\'s inside.</span></div>';
  }
  function del(it) {
    var phone = st.scan.src !== "pc";
    var q = phone ? "Delete “" + it.name + "” (" + size(it.size) + ") from the phone?\n\nPhones have no recycle bin: this can't be undone."
                  : "Move “" + it.name + "” (" + size(it.size) + ") to the Recycle Bin?\n\nYou can put it back from the Recycle Bin. The space is only freed once the bin is emptied.";
    if (!confirm(q)) return;
    status("Deleting " + it.name + "…", "warn");
    api("delete", { path: it.path }).then(function (r) {
      toast(r.msg);
      if (!r.ok) return status(r.msg, "warn");
      delete st.help[it.path]; st.sel = null;
      api("status").then(function (s) { st.scan = s; if (st.tab === "map") openPath(st.path); else draw(); });
    });
  }

  /* the other tabs */
  function drawLargest() {
    $("body").innerHTML = '<div class="chips" id="kinds"><button type="button" data-k="">All</button>'
      + Object.keys(KIND_COLOR).map(function (k) { return '<button type="button" data-k="' + k + '">' + k + "</button>"; }).join("") + '</div><div class="card" id="list">Loading…</div>';
    function load(k) {
      api("largest", { kind: k }).then(function (r) {
        var items = (r.files || []).map(function (f) { return Object.assign({ dir: false }, f); });
        $("list").innerHTML = items.length ? table(items, st.scan.bytes, true) : '<p class="note">No files of that kind (only files of 1 MB and up are listed).</p>';
        wire($("list"), items);
      });
    }
    $("kinds").querySelectorAll("button").forEach(function (b) { b.onclick = function () { load(b.dataset.k); }; });
    load("");
  }
  function drawTypes() {
    api("types").then(function (r) {
      var whole = st.scan.bytes || 1;
      $("body").innerHTML = '<div class="card"><table><thead><tr><th>Kind</th><th style="text-align:right">Size</th><th>Share</th><th style="text-align:right">Files</th><th>Mostly</th></tr></thead><tbody>'
        + (r.kinds || []).map(function (k) {
            return '<tr><td><i style="display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:8px;background:' + (KIND_COLOR[k.kind] || KIND_COLOR.other) + '"></i>' + esc(k.kind)
              + '</td><td class="num">' + size(k.size) + '</td><td class="share"><div class="bar"><i style="width:' + (100 * k.size / whole).toFixed(1) + '%"></i></div></td><td class="num">'
              + n(k.files) + '</td><td class="note">' + k.exts.slice(0, 5).map(function (e) { return "." + esc(e.ext) + " " + size(e.size); }).join(" · ") + "</td></tr>";
          }).join("") + "</tbody></table></div>";
    });
  }
  function drawFree() {
    $("body").innerHTML = '<div class="card">Looking for leftovers…</div>';
    api("leftovers").then(function (r) {
      var items = (r.items || []).map(function (x) { return Object.assign({ name: x.path.replace(/\\/g, "/").split("/").pop() }, x); });
      $("body").innerHTML = '<p class="lead">Things that are usually leftovers: caches, temporary files, old installers. Click one and Philibert says what it is '
        + "and whether it's safe to delete. Together: <b>" + size(r.total) + "</b>.</p>"
        + (items.length ? '<div class="card"><table><tbody>' + items.map(function (it, i) {
            var sel = st.sel === it.path;
            return '<tr class="row' + (sel ? " sel" : "") + '" data-i="' + i + '"><td class="name"><span class="ic">' + (it.dir ? "📁" : "") + "</span>" + esc(it.what)
              + '<span class="path">' + esc(it.path) + '</span></td><td class="num">' + size(it.size) + '</td><td><span class="pill ' + it.safety + '">' + (it.safety === "safe" ? "usually safe" : "be careful")
              + '</span></td><td class="act"><button class="btn sm" data-ex="' + i + '" type="button">ASK PHILIBERT</button></td></tr>'
              + (sel && st.help[it.path] ? '<tr><td colspan="4">' + helpBox(it) + "</td></tr>" : "");
          }).join("") + "</tbody></table></div>" : '<div class="card"><p class="note">Nothing obvious - this looks tidy.</p></div>');
      wire($("body"), items);
    });
  }
  function drawApps() {
    api("apps").then(function (r) {
      var apps = r.apps || [], whole = apps.reduce(function (a, b) { return a + b.size; }, 0) || 1;
      $("body").innerHTML = '<p class="lead">Apps on the phone by size, from Android\'s own storage report: the app itself plus its data. '
        + "To free space, clear an app's cache or data in the phone's Settings → Apps, or uninstall it there.</p>"
        + '<div class="card"><table><thead><tr><th>App</th><th style="text-align:right">Total</th><th>Share</th><th style="text-align:right">App</th><th style="text-align:right">Data</th><th style="text-align:right">Cache</th></tr></thead><tbody>'
        + apps.map(function (a) {
            return '<tr><td class="name">' + esc(a.package) + '</td><td class="num">' + size(a.size) + '</td><td class="share"><div class="bar"><i style="width:' + (100 * a.size / whole).toFixed(1)
              + '%"></i></div></td><td class="num">' + size(a.app) + '</td><td class="num">' + size(a.data) + '</td><td class="num">' + size(a.cache) + "</td></tr>";
          }).join("") + "</tbody></table></div>";
    });
  }
  function drawAsk() {
    var ex = st.scan.src === "pc" ? ["videos over 1 GB I haven't touched in a year", "installers in Downloads", "disk images bigger than 4 GB", "music files over 50 MB"]
                                  : ["videos over 500 MB", "photos older than 2 years", "WhatsApp videos", "downloaded APK files"];
    $("body").innerHTML = '<p class="lead">Say what you\'re looking for in your own words - Philibert turns it into a search of this scan\'s files (1 MB and up).</p>'
      + '<div class="ask"><input id="q" placeholder="e.g. ' + esc(ex[0]) + '" value="' + esc(st.lastQ || "") + '"><button class="btn primary" id="go" type="button">SEARCH</button></div>'
      + '<div class="chips">' + ex.map(function (e) { return '<button type="button">' + esc(e) + "</button>"; }).join("") + '</div><div id="res"></div>';
    function go(q) {
      if (!q) return;
      st.lastQ = q; $("q").value = q;
      $("res").innerHTML = '<div class="help"><p>Philibert is reading that…</p></div>';
      api("search", { q: q }).then(function (r) {
        if (!r.ok) { $("res").innerHTML = '<p class="err">' + esc(r.msg) + "</p>"; return; }
        var items = r.files.map(function (f) { return Object.assign({ dir: false }, f); });
        $("res").innerHTML = '<div class="help"><p><b>' + n(r.count) + " files, " + size(r.total) + "</b> - " + esc(r.summary) + ' <span class="who">· ' + esc(r.model) + "</span></p></div>"
          + '<div class="card" style="margin-top:12px">' + (items.length ? table(items, r.total, true) : '<p class="note">Nothing matched.</p>') + "</div>";
        wire($("res"), items);
      });
    }
    $("go").onclick = function () { go($("q").value.trim()); };
    $("q").onkeydown = function (e) { if (e.key === "Enter") go(this.value.trim()); };
    $("body").querySelectorAll(".chips button").forEach(function (b) { b.onclick = function () { go(b.textContent); }; });
  }

  /* ---------------- start ---------------- */
  $("folder").onclick = function () {
    api("pick_folder", { start: st.scan && st.scan.src === "pc" ? st.path : "" }).then(function (r) { if (r.ok) startScan("pc", r.path, r.path); });
  };
  $("rescan").onclick = function () { if (st.scan) startScan(st.scan.src, st.scan.src === "pc" ? st.scan.path : "", st.scan.label); };
  window.addEventListener("resize", function () { if (st.tab === "map" && st.data) { clearTimeout(st.rt); st.rt = setTimeout(draw, 150); } });
  loadSources().then(poll);
})();
