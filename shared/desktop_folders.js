  /* ================= folders (Philibert: dev/patching.py DESKTOP_FOLDERS) =================
     Folders on Philibert's desktop: each one an icon that opens a window of the apps kept in it.
     - three to start with (the person's choice, 2026-11-29): Utilities, Band Manager, Misc Apps
     - right-click the desktop > New Folder; right-click a folder > Open, Rename, Change icon, Delete
       (deleting puts its apps back on the desktop - nothing is removed)
     - move apps: drag them onto a folder's icon or into its open window, drag them out of a window
       onto the desktop, or right-click > Move to folder...
     Kept in desktop.json as "folders": [{id, name, color, emblem, apps: [icon ids]}] (nd_retro_desktop.py).
     An app is in one folder at most; an app that is not installed stays listed and simply isn't shown. */
  var FOLDER_COLORS = {
    manila: ["#d8b56c", "#a9853f"], slate: ["#7d8794", "#525a66"], navy: ["#41567f", "#2a3a5c"],
    oxblood: ["#8e4040", "#652a2a"], forest: ["#56774f", "#3a5435"], ochre: ["#c38c3f", "#946629"],
    plum: ["#755170", "#523751"]
  };
  // the person's own layout (2026-11-29 screenshot): what a new desktop starts with
  var FOLDER_DEFAULTS = [
    { id: "utilities", name: "Utilities", color: "slate", emblem: "control",
      apps: ["notes", "models", "feedback", "code", "spacemap", "tubeloader", "files", "vault"] },
    { id: "band", name: "Band Manager", color: "oxblood", emblem: "band", apps: ["band", "guitartab", "board"] },
    { id: "misc", name: "Misc Apps", color: "manila", emblem: "", apps: ["yeschef", "yoteach", "boof"] }
  ];
  // the desktop, top to bottom: these first, then the folders, then Control Panel, then anything else
  var DESK_FIRST = ["trash", "chat", "images", "store"], DESK_AFTER_FOLDERS = ["control"];
  var NOT_IN_FOLDERS = ["trash", "power"];
  function folders() {
    if (!Array.isArray(st.settings.folders)) {
      if (!st.settings.theme) return [];                    // the settings haven't come yet
      st.settings.folders = JSON.parse(JSON.stringify(FOLDER_DEFAULTS));
      save({ folders: st.settings.folders });               // the first time this drive's desktop opens
    }
    return st.settings.folders;
  }
  function folderById(fid) { return folders().filter(function (f) { return f.id === fid; })[0] || null; }
  function folderOf(appId) {
    return folders().filter(function (f) { return f.apps.indexOf(appId) >= 0; })[0] || null;
  }
  function folderApps() {
    return folders().map(function (f) {
      return { id: "folder:" + f.id, name: f.name, folder: f, internal: folderWin, w: 460, h: 320, title: f.name };
    });
  }
  // what the desktop shows: the apps not in a folder, with the folders after Chat and the App Store
  function deskApps() {
    var rest = allApps().filter(function (a) { return !folderOf(a.id); });
    function pick(ids) {
      return ids.map(function (id) { return rest.filter(function (a) { return a.id === id; })[0]; }).filter(Boolean);
    }
    var placed = DESK_FIRST.concat(DESK_AFTER_FOLDERS);
    var out = pick(DESK_FIRST).concat(folderApps(), pick(DESK_AFTER_FOLDERS),
                                      rest.filter(function (a) { return placed.indexOf(a.id) < 0; }));
    setTimeout(refreshFolderWins, 0);                     // open folder windows follow every redraw
    return out;
  }
  function folderIcon(f, size) {
    var c = FOLDER_COLORS[f.color] || FOLDER_COLORS.manila, em = f.emblem ? appById(f.emblem) : null;
    var svg = '<svg viewBox="0 0 32 32" width="' + size + '" height="' + size + '" aria-hidden="true">' +
      '<path d="M2 8.5V26a2 2 0 0 0 2 2h24a2 2 0 0 0 2-2V11a2 2 0 0 0-2-2H15l-3-3.5H4a2 2 0 0 0-2 2z" fill="' + c[1] + '"/>' +
      '<path d="M2 12.5h28V26a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2z" fill="' + c[0] + '"/>' +
      '<path d="M2 12.5h28" stroke="rgba(255,255,255,.35)" stroke-width="1"/></svg>';
    if (!em || em.folder || size < 24) return svg;
    var e = Math.round(size * 0.46);
    return '<span style="position:relative;display:inline-block;width:' + size + "px;height:" + size + 'px">' + svg +
           '<span style="position:absolute;right:' + Math.round(size * 0.1) + "px;bottom:" + Math.round(size * 0.08) +
           "px;width:" + e + "px;height:" + e + 'px;display:flex">' + iconHtml(em, e) + "</span></span>";
  }
  function movable(id) {
    var a = appById(id);
    return !!a && !a.folder && NOT_IN_FOLDERS.indexOf(id) < 0;
  }
  function changed(extra) {
    save(Object.assign({ folders: folders() }, extra || {}));        // one write: two at once race on the drive
    renderIcons();
    refreshFolderWins();
  }
  // ids into folder fid, or onto the desktop (fid null). at: [x, y] on the desktop for the first one.
  function moveApps(ids, fid, at) {
    ids = ids.filter(movable);
    if (!ids.length) return;
    folders().forEach(function (f) { f.apps = f.apps.filter(function (a) { return ids.indexOf(a) < 0; }); });
    var f = fid ? folderById(fid) : null;
    if (f) f.apps = f.apps.concat(ids);
    if (!f && at) {
      var icons = Object.assign({}, st.settings.icons || {}), sh = T().shell, GX = gridX(), GY = gridY();
      icons[sh] = Object.assign({}, icons[sh] || {});
      var box = iconsEl.getBoundingClientRect();
      ids.forEach(function (id, i) {
        var x = Math.max(4, Math.min(box.width - 76, Math.round((at[0] - box.left - 8) / GX) * GX + 8));
        var y = Math.max(4, Math.min(box.height - 70, Math.round((at[1] - box.top - 6 + i * GY) / GY) * GY + 6));
        icons[sh][id] = [x, y];
      });
      st.settings.icons = icons;
    }
    S.play("ding");
    changed(!f && at ? { icons: st.settings.icons } : null);
  }
  // the folder under the pointer while icons are dragged: an icon on the desktop or an open folder window
  var lit = null;
  function dropTarget(x, y, dragged) {
    if (lit) { lit.classList.remove("drop-target"); lit = null; }
    if (x == null) return null;
    var fid = null;
    var ws = document.elementsFromPoint(x, y);
    for (var i = 0; i < ws.length; i++) {
      var w = ws[i].closest && ws[i].closest(".win");
      if (w && String(w.dataset.id).indexOf("folder:") === 0) { fid = w.dataset.id.slice(7); lit = w.querySelector(".fwin"); break; }
      if (w) return null;                                    // some other window is in the way
    }
    if (!fid) {
      [].forEach.call(iconsEl.querySelectorAll('.dicon[data-id^="folder:"]'), function (d) {
        if (fid || (dragged || []).indexOf(d) >= 0) return;
        var q = d.getBoundingClientRect();
        if (x >= q.left && x <= q.right && y >= q.top && y <= q.bottom) { fid = d.dataset.id.slice(7); lit = d; }
      });
    }
    if (lit) lit.classList.add("drop-target");
    return fid;
  }

  /* ---------- a folder's window ---------- */
  function folderWin(body, el) {
    body.innerHTML = '<div class="fwin well" tabindex="0"></div><div class="fbar"></div>';
    drawFolderWin(el);
    var pane = body.querySelector(".fwin");
    pane.addEventListener("dblclick", function (ev) {
      var d = ev.target.closest(".ficon");
      if (d) open(d.dataset.id);
    });
    pane.addEventListener("keydown", function (ev) {
      var d = ev.target.closest(".ficon");
      if (d && ev.key === "Enter") open(d.dataset.id);
    });
    pane.addEventListener("contextmenu", function (ev) {
      ev.preventDefault();
      var d = ev.target.closest(".ficon");
      if (!d) return;
      selectIn(pane, d);
      iconMenu([d.dataset.id], ev.clientX, ev.clientY, d);
    });
    // drag an app out: onto the desktop, onto another folder, or into another folder's window
    pane.addEventListener("pointerdown", function (ev) {
      var d = ev.target.closest(".ficon");
      if (!d || ev.button !== 0) return;
      selectIn(pane, d);
      var sx = ev.clientX, sy = ev.clientY, ghost = null, to = null, mine = el.dataset.id.slice(7);
      function mv(e) {
        if (!ghost && Math.abs(e.clientX - sx) + Math.abs(e.clientY - sy) < 5) return;
        if (!ghost) {
          ghost = d.cloneNode(true);
          ghost.className = "ficon fghost";
          document.body.appendChild(ghost);
        }
        ghost.style.left = e.clientX - 38 + "px"; ghost.style.top = e.clientY - 20 + "px";
        ghost.style.display = "none";                       // not itself under the pointer
        to = dropTarget(e.clientX, e.clientY, []);
        ghost.style.display = "";
      }
      function up(e) {
        removeEventListener("pointermove", mv); removeEventListener("pointerup", up);
        if (!ghost) return;
        ghost.remove();
        dropTarget(null);
        if (to && to !== mine) return moveApps([d.dataset.id], to);
        if (to === mine) return;
        var r = el.getBoundingClientRect();
        var inside = e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom;
        var hit = document.elementFromPoint(e.clientX, e.clientY);
        if (!inside && hit && !hit.closest(".win") && !hit.closest("#tasks"))       // the desktop itself
          moveApps([d.dataset.id], null, [e.clientX, e.clientY]);
      }
      addEventListener("pointermove", mv); addEventListener("pointerup", up);
    });
  }
  function selectIn(pane, d) {
    pane.querySelectorAll(".sel").forEach(function (e) { e.classList.remove("sel"); });
    d.classList.add("sel");
    d.focus({ preventScroll: true });
  }
  function drawFolderWin(el) {
    var f = folderById(el.dataset.id.slice(7));
    if (!f) { close(el.dataset.id); return; }
    var tt = el.querySelector(".titlebar .tt");
    if (tt) tt.textContent = f.name;
    var ti = el.querySelector(".titlebar");
    if (ti && ti.firstElementChild && ti.firstElementChild !== tt) ti.firstElementChild.outerHTML = folderIcon(f, 16);
    var apps = f.apps.map(appById).filter(Boolean), px = Math.max(32, iconPx());
    el.querySelector(".fwin").innerHTML = apps.length ? apps.map(function (a) {
      return '<div class="ficon" tabindex="0" data-id="' + esc(a.id) + '"><div class="img">' + iconHtml(a, px) +
             '</div><div class="lbl">' + esc(a.name) + "</div></div>";
    }).join("") : '<div class="fempty">This folder is empty. Drag apps here from the desktop, or right-click an app ' +
                  "and choose Move to folder.</div>";
    el.querySelector(".fbar").textContent = apps.length + (apps.length === 1 ? " app" : " apps");
  }
  function refreshFolderWins() {
    Object.keys(st.wins).forEach(function (id) {
      if (id.indexOf("folder:") === 0 && st.wins[id].querySelector(".fwin")) drawFolderWin(st.wins[id]);
    });
  }

  /* ---------- making, naming and dressing folders ---------- */
  function askName(title, value, done) {
    var d = dialog(title, "files",
      '<div class="field" style="padding:10px 12px"><label>Name: <input data-name maxlength="40" style="width:210px"></label></div>' +
      '<div class="dlg-foot"><button class="btn" data-ok>OK</button><button class="btn" data-no>Cancel</button></div>', 340, 140);
    var inp = d.el.querySelector("[data-name]");
    inp.value = value;
    function ok() {
      var v = inp.value.trim().slice(0, 40);
      if (!v) { inp.focus(); return; }
      d.close();
      done(v);
    }
    d.el.querySelector("[data-ok]").addEventListener("click", ok);
    d.el.querySelector("[data-no]").addEventListener("click", d.close);
    d.el.querySelector('[data-act="close"]').addEventListener("click", d.close);
    inp.addEventListener("keydown", function (ev) { if (ev.key === "Enter") ok(); if (ev.key === "Escape") d.close(); });
    setTimeout(function () { inp.focus(); inp.select(); }, 0);
  }
  function createFolder(x, y) {
    var names = folders().map(function (f) { return f.name.toLowerCase(); }), n = 1, name = "New Folder";
    while (names.indexOf(name.toLowerCase()) >= 0) name = "New Folder " + ++n;
    askName("New Folder", name, function (v) {
      var f = { id: "f" + Date.now().toString(36), name: v, color: "manila", emblem: "", apps: [] };
      folders().push(f);
      if (x != null) {
        var icons = Object.assign({}, st.settings.icons || {}), sh = T().shell, GX = gridX(), GY = gridY(),
            box = iconsEl.getBoundingClientRect();
        icons[sh] = Object.assign({}, icons[sh] || {});
        icons[sh]["folder:" + f.id] = [Math.max(4, Math.round((x - box.left - 8) / GX) * GX + 8),
                                       Math.max(4, Math.round((y - box.top - 6) / GY) * GY + 6)];
        st.settings.icons = icons;
      }
      changed(x != null ? { icons: st.settings.icons } : null);
    });
  }
  function renameFolder(fid) {
    var f = folderById(fid);
    if (f) askName("Rename Folder", f.name, function (v) { f.name = v; changed(); renderTasks(); });
  }
  function deleteFolder(fid) {
    var f = folderById(fid);
    if (!f) return;
    var d = dialog("Delete Folder", "files",
      '<div class="msgbox"><div class="q">?</div><div>Delete the folder <b>' + esc(f.name) + "</b>?" +
      (f.apps.length ? " The apps in it go back on the desktop." : "") + "</div></div>" +
      '<div class="dlg-foot"><button class="btn" data-yes>Delete</button><button class="btn" data-no>Cancel</button></div>', 380, 150);
    d.el.querySelector("[data-yes]").addEventListener("click", function () {
      d.close();
      close("folder:" + fid);
      st.settings.folders = folders().filter(function (x) { return x.id !== fid; });
      changed();
    });
    d.el.querySelector("[data-no]").addEventListener("click", d.close);
    d.el.querySelector('[data-act="close"]').addEventListener("click", d.close);
  }
  function iconDialog(fid) {
    var f = folderById(fid);
    if (!f) return;
    var pick = { color: f.color, emblem: f.emblem || "" };
    var emblems = allApps().filter(function (a) { return NOT_IN_FOLDERS.indexOf(a.id) < 0; });
    var d = dialog("Change Icon - " + f.name, "files",
      '<div style="padding:8px 10px;display:flex;flex-direction:column;gap:6px;height:calc(100% - 44px);box-sizing:border-box">' +
      '<div class="fprev" style="display:flex;align-items:center;gap:10px"></div><div>Colour:</div>' +
      '<div class="fcolors" style="display:flex;gap:4px;flex-wrap:wrap"></div><div>Picture on it:</div>' +
      '<div class="listbox well femb" style="flex:1;height:auto;display:grid;grid-template-columns:repeat(auto-fill,minmax(64px,1fr));gap:2px;padding:2px;overflow:auto"></div></div>' +
      '<div class="dlg-foot"><button class="btn" data-ok>OK</button><button class="btn" data-no>Cancel</button></div>', 420, 400);
    function draw() {
      var tmp = { color: pick.color, emblem: pick.emblem };
      d.el.querySelector(".fprev").innerHTML = folderIcon(tmp, 48) + "<b>" + esc(f.name) + "</b>";
      d.el.querySelector(".fcolors").innerHTML = Object.keys(FOLDER_COLORS).map(function (c) {
        return '<button class="btn fcol' + (c === pick.color ? " on" : "") + '" data-col="' + c + '" title="' + c +
               '" style="min-width:0;padding:3px">' + folderIcon({ color: c }, 28) + "</button>";
      }).join("");
      d.el.querySelector(".femb").innerHTML = [{ id: "", name: "None" }].concat(emblems).map(function (a) {
        return '<div data-emb="' + esc(a.id) + '" class="' + (a.id === pick.emblem ? "on" : "") +
               '" style="flex-direction:column;justify-content:flex-start;padding:4px 2px;gap:2px;text-align:center;font-size:10px;line-height:1.15">' +
               (a.id ? iconHtml(a, 28) : '<span style="width:28px;height:28px;display:inline-block"></span>') + esc(a.name) + "</div>";
      }).join("");
    }
    draw();
    d.el.addEventListener("click", function (ev) {
      var c = ev.target.closest("[data-col]"), e = ev.target.closest("[data-emb]");
      if (c) { pick.color = c.dataset.col; draw(); }
      if (e) { pick.emblem = e.dataset.emb; draw(); }
    });
    d.el.querySelector("[data-ok]").addEventListener("click", function () {
      f.color = pick.color; f.emblem = pick.emblem;
      d.close();
      changed();
      renderTasks();
    });
    d.el.querySelector("[data-no]").addEventListener("click", d.close);
    d.el.querySelector('[data-act="close"]').addEventListener("click", d.close);
  }
  function moveDialog(ids) {
    ids = ids.filter(movable);
    if (!ids.length) return;
    var cur = folderOf(ids[0]);
    var d = dialog("Move to Folder", "files",
      '<div style="padding:8px 10px">Move <b>' + esc(nameList(ids)) + "</b> to:</div>" +
      '<div class="listbox well fmove" style="margin:0 10px;height:150px"></div>' +
      '<div class="dlg-foot"><button class="btn" data-new>New Folder...</button><button class="btn" data-ok>Move</button>' +
      '<button class="btn" data-no>Cancel</button></div>', 360, 290);
    var pick = cur ? cur.id : "";
    function draw() {
      d.el.querySelector(".fmove").innerHTML = [{ id: "", name: "The desktop" }].concat(folders()).map(function (f) {
        return '<div data-to="' + esc(f.id) + '" class="' + (f.id === pick ? "on" : "") + '">' +
               (f.id ? folderIcon(f, 16) : I.svg("files", 16)) + " " + esc(f.name) + "</div>";
      }).join("");
    }
    draw();
    d.el.addEventListener("click", function (ev) {
      var t = ev.target.closest("[data-to]");
      if (t) { pick = t.dataset.to; draw(); }
    });
    d.el.addEventListener("dblclick", function (ev) {
      if (ev.target.closest("[data-to]")) d.el.querySelector("[data-ok]").click();
    });
    d.el.querySelector("[data-ok]").addEventListener("click", function () { d.close(); moveApps(ids, pick || null); });
    d.el.querySelector("[data-new]").addEventListener("click", function () {
      d.close();
      askName("New Folder", "New Folder", function (v) {
        var f = { id: "f" + Date.now().toString(36), name: v, color: "manila", emblem: "", apps: [] };
        folders().push(f);
        moveApps(ids, f.id);
      });
    });
    d.el.querySelector("[data-no]").addEventListener("click", d.close);
    d.el.querySelector('[data-act="close"]').addEventListener("click", d.close);
  }
  function folderMenu(fid) {
    return [{ label: "Open", run: function () { open("folder:" + fid); } }, "-",
            { label: "Rename...", run: function () { renameFolder(fid); } },
            { label: "Change icon...", run: function () { iconDialog(fid); } }, "-",
            { label: "Delete folder", run: function () { deleteFolder(fid); } }];
  }
  (function () {
    var css = document.createElement("style");
    css.id = "desktop-folders-css";
    css.textContent =
      ".fwin{position:absolute;inset:4px 4px 24px 4px;overflow:auto;display:flex;flex-wrap:wrap;align-content:flex-start;" +
      "gap:6px;padding:8px;outline:none}" +
      ".fwin.drop-target{outline:2px dotted #ffff80;outline-offset:-4px}" +
      ".fbar{position:absolute;left:6px;right:6px;bottom:3px;font-size:11px;opacity:.75}" +
      ".ficon{width:78px;display:flex;flex-direction:column;align-items:center;gap:4px;padding:4px 2px;cursor:default;" +
      "text-align:center;font-size:11px;line-height:1.2;user-select:none;outline:none}" +
      ".ficon .lbl{padding:1px 2px;word-break:break-word}" +
      ".ficon.sel .lbl{background:var(--sel, #000080);color:#fff}" +
      ".ficon.sel .img{filter:brightness(.8)}" +
      ".fghost{position:fixed;z-index:9999;pointer-events:none;opacity:.8}" +
      ".fempty{opacity:.7;padding:10px;font-size:12px}";
    document.head.appendChild(css);
  })();
  var PhilFolders = { movable: movable, move: moveApps, moveDialog: moveDialog, dropTarget: dropTarget,
                      menu: folderMenu, create: createFolder, open: function (fid) { open("folder:" + fid); } };
  window.PhilFolders = PhilFolders;
