/* Philibert's retro desktop (Full edition): icons, windows, taskbar, Start menu,
 * boot screen, screen saver, Control Panel, Trash and Shut Down.
 *
 * Apps are either pages (an iframe: Philibert Chat, Notes, ND Suite, apps in
 * <drive>/Apps) or built in here (Control Panel, Trash, the "coming soon" ones).
 * Settings live on the drive via /api/desktop, so both PCs share them.
 * The theme is CSS (win95.css today); this file is theme-neutral.
 */
(function () {
  "use strict";

  var $ = function (id) { return document.getElementById(id); };
  var I = window.PhilIcons, S = window.PhilSounds;
  var desk = $("desk"), winsEl = $("windows"), iconsEl = $("icons"), tasksEl = $("tasks");
  var st = { settings: {}, themes: [], apps: [], retro: false, installed: null, wins: {}, z: 10, active: null, sel: null };
  /* Every theme: its shell (taskbar / Program Manager / Mac menu bar / phone home
     screen / Commodore 64 screen), its name for Philibert, the boot screen and
     start-up sound. Wallpapers are in wallpapers.js; the look is the theme's CSS. */
  var THEMES = {
    win311:  { shell: "progman", family: "win", ver: "3.11", name: "Philibert for Workgroups 3.11", boot: "w311", sound: "startup_win311" },
    win95:   { shell: "taskbar", family: "win", ver: "95", name: "Philibert 95", boot: "clouds", sound: "startup" },
    winxp:   { shell: "taskbar", family: "win", ver: "xp", name: "Philibert XP", boot: "xp", sound: "startup_xp" },
    win11:   { shell: "taskbar", family: "win", ver: "11", name: "Philibert 11", boot: "w11", sound: "startup_win11" },
    os8:     { shell: "menubar", family: "mac", ver: "8", name: "Philibert OS 8", boot: "os8", sound: "startup_mac" },
    os9:     { shell: "menubar", family: "mac", ver: "9", name: "Philibert OS 9", boot: "os8", sound: "startup_mac" },
    macos:   { shell: "menubar", family: "mac", ver: "", name: "Philibert for macOS", boot: "macos", sound: "startup_mac", dock: true },
    ios:     { shell: "phone", family: "phone", ver: "", name: "Philibert for iOS", boot: "ios", sound: "startup_phone" },
    android: { shell: "phone", family: "phone", ver: "", name: "Philibert for Android", boot: "android", sound: "startup_phone" },
    c64:     { shell: "c64", family: "c64", ver: "64", name: "Philibert 64", boot: "c64", sound: "startup_c64" },
    redhat:  { shell: "taskbar", family: "linux", ver: "Linux", name: "Philibert Linux", boot: "redhat", sound: "startup_redhat" },
  };
  Object.keys(THEMES).forEach(function (k) { THEMES[k].wall = (window.PhilWalls.themes[k] || ["teal"]); });
  function T() { return THEMES[st.settings.theme] || THEMES.win95; }

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function api(path, body) {
    return fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .then(function (r) { return r.json(); });
  }
  function save(changes) {
    Object.assign(st.settings, changes);
    return api("/api/desktop", { op: "save", settings: changes }).then(function (d) {
      if (d.ok) st.settings = d.settings;
    }).catch(function () {});
  }

  /* ================= the apps ================= */
  // added from the App Store? (a drive set up before the Store has every app)
  function has(id) { return !st.installed || st.installed.indexOf(id) >= 0; }
  function builtins() {
    var list = [];
    // a Retro Vault only drive has no AI, so no Chat (the Store says how to add it)
    if (has("chat")) list.push({ id: "chat", name: "Philibert Chat", icon: "chat", url: "/live/", w: 1280, h: 800, max: true });
    list.push({ id: "store", name: "App Store", icon: "store", internal: storeWin, w: 640, h: 560, title: "Esteef.Ai App Store" });
    if (has("notes")) list.push({ id: "notes", name: "Notes", icon: "notes", url: "/notes?embed=1", w: 1100, h: 720, title: "Philibert Notes" });
    if (has("files")) list.push({ id: "files", name: "Files", icon: "files", url: "/files", w: 1080, h: 700, title: "Philibert Files" });
    if (has("models")) list.push({ id: "models", name: "Models", icon: "models", url: "/modelmgr", w: 940, h: 720, title: "Philibert Models" });
    if (has("images") && st.imagegen) list.push({ id: "images", name: "Image Generation", icon: "images", url: "/images", w: 1240, h: 800, title: "Philibert Image Generation" });
    if (has("vault") && st.retro) list.push({ id: "vault", name: "Retro Vault", icon: "vault", img: "/retro/lib/retrovault-icon.svg",
                                              url: "/retro/", w: 1240, h: 800, max: true });
    if (has("band")) list.push({ id: "band", name: "Band Manager", icon: "band", url: "/band?embed=1", w: 1180, h: 760, title: "Philibert Band Manager" });
    if (has("yoteach")) list.push({ id: "yoteach", name: "Yo Teach", icon: "yoteach", url: "/yoteach?embed=1", w: 1240, h: 800, title: "Philibert Yo Teach" });
    if (has("guitartab")) list.push({ id: "guitartab", name: "TabCrafter", icon: "guitartab", url: "/guitartab", w: 1240, h: 800, title: "Philibert TabCrafter" });
    if (has("tubeloader")) list.push({ id: "tubeloader", name: "Android Bully", icon: "tubeloader", url: "/tubeloader", w: 1180, h: 780, title: "Android Bully - APK Pusher" });
    if (has("spacemap")) list.push({ id: "spacemap", name: "SpaceMap", icon: "spacemap", url: "/spacemap", w: 1240, h: 800, title: "Philibert SpaceMap" });
    if (has("yeschef")) list.push({ id: "yeschef", name: "Yes Chef!", icon: "yeschef", url: "/yeschef", w: 1240, h: 820, title: "Yes Chef!" });
    if (has("board")) list.push({ id: "board", name: "Group Board", icon: "board", url: "/board", w: 1100, h: 760, title: "Group Board" });
    if (has("boof")) list.push({ id: "boof", name: "Boof Launcher", icon: "app", img: "/live/desktop/boof-launcher.svg",
                                 action: function () { api("/api/desktop", { op: "open_boof" }); } });
    if (has("feedback")) list.push({ id: "feedback", name: "Feedback Shooter", icon: "feedback", url: "/feedback", w: 900, h: 720, title: "Feedback Shooter" });
    if (st.code) list.push({ id: "code", name: "Philibert Code", icon: "app", img: "/live/desktop/philibert-code.svg",
                             action: openCode });
    var sh = THEMES[st.settings.theme] ? THEMES[st.settings.theme].shell : "taskbar";
    if (sh === "phone" || sh === "c64")          // no Start menu there: shutting down is an app
      list.push({ id: "power", name: "Shut Down", icon: "shutdown", action: function () { shutdownDialog(); } });
    list.push({ id: "control", name: "Control Panel", icon: "control", internal: controlPanel, w: 460, h: 470, fixed: true },
              { id: "trash", name: "Trash", icon: "trash", internal: trashWin, w: 560, h: 380 });
    return list;
  }
  function allApps() {
    return builtins().concat(st.apps.map(function (a) {
      return { id: "app:" + a.id, name: a.name, icon: "app", img: a.icon, url: a.url, w: 980, h: 680, published: true };
    }));
  }
  function appById(id) { return allApps().concat(folderApps()).find(function (a) { return a.id === id; }); }
  function iconHtml(app, size) {
    if (app.folder) return folderIcon(app.folder, size);
    return app.img ? '<img src="' + esc(app.img) + '" alt="" width="' + size + '" height="' + size + '">' : I.svg(app.icon, size);
  }

  /* ================= desktop icons ================= */
  var GRID_X = 78, GRID_Y = 76;
  // Control Panel > Themes > Icon size. Small is each theme's own look (32 px); bigger sizes
  // scale the icon, its label width and the grid with it.
  var ICON_PX = { small: 32, medium: 48, large: 64 };
  function iconPx() { return ICON_PX[st.settings.icon_size] || 32; }
  function applyIconSize() {
    var px = iconPx(), css = document.getElementById("icon-size-css");
    if (!css) { css = document.createElement("style"); css.id = "icon-size-css"; document.head.appendChild(css); }
    css.textContent = px === 32 ? "" :
      ".dicon{width:" + (px + 46) + "px}.dicon .lbl{max-width:" + (px + 46) + "px}" +
      ".dicon .img,.dicon .img img,.dicon .img svg{width:" + px + "px;height:" + px + "px}";
  }
  function gridX() { return GRID_X + (iconPx() - 32) * 1.25; }
  function gridY() { return GRID_Y + (iconPx() - 32) * 1.1; }
  function iconPos(i) {
    var sh = T().shell, GRID_X = gridX(), GRID_Y = gridY();
    if (sh === "progman") {                    // rows inside the Program Manager group
      var cols = Math.max(1, Math.floor((iconsEl.clientWidth - 8) / 84));
      return [8 + (i % cols) * 84, 8 + Math.floor(i / cols) * 70];
    }
    if (sh === "phone") {                      // a home-screen grid under the status bar
      var pc = Math.max(4, Math.min(8, Math.floor(desk.clientWidth / 110)));
      var pw = desk.clientWidth / pc;
      return [Math.round((i % pc) * pw + (pw - 84) / 2), 70 + Math.floor(i / pc) * 112];
    }
    var rows = Math.max(1, Math.floor((desk.clientHeight - 8) / GRID_Y));
    if (sh === "menubar")                      // the Mac way: down the right-hand side
      return [desk.clientWidth - 84 - Math.floor(i / rows) * GRID_X, 10 + (i % rows) * GRID_Y];
    return [8 + Math.floor(i / rows) * GRID_X, 6 + (i % rows) * GRID_Y];
  }
  function renderIcons() {
    // positions are per shell: a Mac layout is not a Windows one
    var saved = (st.settings.icons || {})[T().shell] || {};
    applyIconSize();
    iconsEl.innerHTML = deskApps().map(function (a, i) {
      var p = saved[a.id] || iconPos(i);
      return '<div class="dicon" role="listitem" tabindex="0" data-id="' + esc(a.id) + '" style="left:' + p[0] + "px;top:" + p[1] + 'px">' +
             '<div class="img tile t-' + esc(a.id.replace(/[^a-z0-9]/g, "")) + '">' + iconHtml(a, iconPx()) + '</div><div class="lbl">' + esc(a.name) + "</div></div>";
    }).join("");
  }
  function select(el) {
    iconsEl.querySelectorAll(".sel").forEach(function (e) { e.classList.remove("sel"); });
    if (el) { el.classList.add("sel"); el.focus({ preventScroll: true }); }
  }
  iconsEl.addEventListener("dblclick", function (ev) {
    var d = ev.target.closest(".dicon");
    if (d) open(d.dataset.id);
  });
  // apps ND publishes appear by themselves; right-click one to take it off the desktop
  function refreshApps() {
    api("/api/desktop", { op: "state" }).then(function (d) {
      if (d.ok && JSON.stringify(d.apps) !== JSON.stringify(st.apps)) { st.apps = d.apps; renderIcons(); }
    }).catch(function () {});
  }
  setInterval(refreshApps, 15000);
  addEventListener("focus", refreshApps);
  /* Philibert's desktop: select icons and take them off the desktop (dev/patching.py DESKTOP_REMOVE).
     This text replaces ND3's icon handlers (shared/desktop_remove.was.js) inside desktop.js.
     - right-click an icon > Remove from desktop, or drag it onto the Trash, or select it and press Delete
     - drag a box on an empty part of the desktop (left or right button) to select several icons;
       Ctrl+click adds or drops one; a right-button box opens the menu for what it selected
     An App Store app comes back from the App Store; an app Philibert published moves to Apps/.trash on
     the drive and shows in the Trash (DESKTOP_TRASH). Chat, the App Store, Control Panel and the Trash
     itself stay. */
  var KEEP_ICONS = ["chat", "store", "control", "trash", "code", "power"];
  function removable(id) {
    if (String(id).indexOf("folder:") === 0) return false;       // a folder is deleted, not removed (desktop_folders.js)
    var a = appById(id);
    return !!a && (a.published || KEEP_ICONS.indexOf(id) < 0);
  }
  function selectedIds() {
    return [].map.call(iconsEl.querySelectorAll(".dicon.sel"), function (e) { return e.dataset.id; });
  }
  (function () {
    var css = document.createElement("style");
    css.id = "desktop-remove-css";
    css.textContent =
      "#icons .selbox{position:absolute;z-index:5;pointer-events:none;border:1px dotted rgba(255,255,255,.95);" +
      "background:rgba(255,255,255,.14);box-shadow:0 0 0 1px rgba(0,0,0,.35)}" +
      ".dicon.drop-target .img{outline:2px dotted #ffff80;outline-offset:3px}" +
      ".dicon.drop-target .lbl{outline:1px dotted #ffff80}";
    document.head.appendChild(css);
  })();
  // one at a time: each App Store change rewrites the drive's settings
  function removeIcons(ids) {
    var go = ids.filter(removable), keep = ids.filter(function (id) { return !removable(id); });
    if (!go.length) {
      if (keep.length) msgbox("Remove from desktop", nameList(keep) + (keep.length === 1 ? " stays" : " stay") +
        " on the desktop: Philibert needs " + (keep.length === 1 ? "it." : "them."), "info");
      return Promise.resolve();
    }
    var failed = [], published = 0;
    return go.reduce(function (p, id) {
      return p.then(function () {
        var a = appById(id);
        close(id);
        if (a.published) published++;
        return api("/api/desktop", a.published ? { op: "app_remove", id: id.slice(4) } : { op: "store_remove", id: id })
          .then(function (r) { if (!r || !r.ok) failed.push(a.name + ((r && r.msg) ? " (" + r.msg + ")" : "")); })
          .catch(function () { failed.push(a.name); });
      });
    }, Promise.resolve()).then(function () {
      return api("/api/desktop", { op: "state" }).then(function (d) {
        if (d.ok) { st.installed = d.installed; st.apps = d.apps; }
      }).catch(function () {});
    }).then(function () {
      renderIcons(); renderTasks();
      var n = go.length - failed.length;
      if (failed.length) msgbox("Remove from desktop", "These could not be removed: " + failed.join(", ") + ".", "error");
      if (n > 0) {
        S.play("close");
        notify("Desktop", (n === 1 ? "1 icon" : n + " icons") + " removed. " +
          (published < n ? "Add App Store apps back from the App Store. " : "") +
          (published ? "Apps you published are in the Trash: Put back brings them back." : "") +
          (keep.length ? " " + nameList(keep) + (keep.length === 1 ? " stays." : " stay.") : ""));
      }
      if (published) updateTrashIcon();
    });
  }
  function nameList(ids) {
    return ids.map(function (id) { var a = appById(id); return a ? a.name : id; }).join(", ");
  }
  function iconMenu(ids, x, y, anchor) {
    var can = ids.filter(removable), items;
    var movable = ids.filter(function (i) { return PhilFolders.movable(i); });
    var moveItem = { label: "Move to folder...", off: !movable.length, run: function () { PhilFolders.moveDialog(movable); } };
    if (ids.length === 1 && String(ids[0]).indexOf("folder:") === 0) {
      items = PhilFolders.menu(ids[0].slice(7));
    } else if (ids.length === 1) {
      var id = ids[0];
      items = [{ label: "Open", run: function () { open(id); } }, "-"];
      if (id === "trash") items.push({ label: "Empty Trash", run: emptyTrash });
      else items.push(moveItem, { label: "Remove from desktop", off: !can.length, run: function () { removeIcons(ids); } });
    } else {
      items = [{ label: "Open " + ids.length + " items", run: function () { ids.forEach(function (i) { open(i); }); } }, "-", moveItem,
               { label: can.length === ids.length ? "Remove " + ids.length + " from desktop"
                   : "Remove " + can.length + " of " + ids.length + " from desktop", off: !can.length,
                 run: function () { removeIcons(ids); } }];
    }
    dropMenu(anchor, items);
    fly.style.left = Math.max(0, Math.min(x, innerWidth - fly.offsetWidth - 4)) + "px";
    fly.style.top = Math.max(0, Math.min(y, innerHeight - fly.offsetHeight - 4)) + "px";
  }
  var eatMenu = false;        // the browser's own contextmenu event after a right-button box
  iconsEl.addEventListener("contextmenu", function (ev) {
    if (eatMenu) { eatMenu = false; ev.preventDefault(); return; }
    var d = ev.target.closest(".dicon");
    if (!d) return;
    ev.preventDefault();
    if (!d.classList.contains("sel")) select(d);
    iconMenu(selectedIds(), ev.clientX, ev.clientY, d);
  });
  desk.addEventListener("contextmenu", function (ev) {
    if (eatMenu) { eatMenu = false; ev.preventDefault(); return; }
    // right-click an empty part of the desktop: New Folder
    var empty = ev.target === desk || ev.target === iconsEl || ev.target.id === "wallart";
    if (!empty) return;
    ev.preventDefault();
    dropMenu(document.createElement("span"), [{ label: "New Folder", run: function () { PhilFolders.create(ev.clientX, ev.clientY); } },
                       { label: "Line up icons", run: cleanUp }]);
    fly.style.left = Math.max(0, Math.min(ev.clientX, innerWidth - fly.offsetWidth - 4)) + "px";
    fly.style.top = Math.max(0, Math.min(ev.clientY, innerHeight - fly.offsetHeight - 4)) + "px";
  });
  iconsEl.addEventListener("keydown", function (ev) {
    var d = ev.target.closest(".dicon");
    if (d && ev.key === "Enter") open(d.dataset.id);
    if (d && ev.key === "Delete") { ev.preventDefault(); removeIcons(selectedIds()); }
  });
  // a box on an empty part of the desktop selects the icons it touches
  desk.addEventListener("pointerdown", function (ev) {
    closeMenus();
    var empty = ev.target === desk || ev.target === iconsEl || ev.target.id === "wallart";
    if (!empty || (ev.button !== 0 && ev.button !== 2)) return;
    var add = ev.ctrlKey || ev.metaKey, before = add ? selectedIds() : [];
    if (!add) select(null);
    var box = iconsEl.getBoundingClientRect(), sx = ev.clientX, sy = ev.clientY, band = null, right = ev.button === 2;
    function mv(e) {
      if (!band && Math.abs(e.clientX - sx) + Math.abs(e.clientY - sy) < 5) return;
      if (!band) { band = document.createElement("div"); band.className = "selbox"; iconsEl.appendChild(band); }
      var l = Math.min(sx, e.clientX), t = Math.min(sy, e.clientY), r = Math.max(sx, e.clientX), b = Math.max(sy, e.clientY);
      band.style.left = l - box.left + iconsEl.scrollLeft + "px"; band.style.top = t - box.top + iconsEl.scrollTop + "px";
      band.style.width = r - l + "px"; band.style.height = b - t + "px";
      iconsEl.querySelectorAll(".dicon").forEach(function (d) {
        var q = d.getBoundingClientRect();
        var hit = q.left < r && q.right > l && q.top < b && q.bottom > t;
        d.classList.toggle("sel", hit || before.indexOf(d.dataset.id) >= 0);
      });
    }
    function up(e) {
      removeEventListener("pointermove", mv); removeEventListener("pointerup", up);
      if (!band) return;
      band.remove();
      var ids = selectedIds();
      if (right) {
        eatMenu = true;
        setTimeout(function () { eatMenu = false; }, 400);
        if (ids.length) iconMenu(ids, e.clientX, e.clientY, iconsEl.querySelector('.dicon[data-id="' + ids[ids.length - 1] + '"]'));
      }
    }
    addEventListener("pointermove", mv); addEventListener("pointerup", up);
  });
  // drag icons around (every selected one moves together); they land on the grid and the place is
  // remembered. Dropped on the Trash, they come off the desktop.
  iconsEl.addEventListener("pointerdown", function (ev) {
    var d = ev.target.closest(".dicon");
    if (!d || ev.button !== 0) return;
    if (ev.ctrlKey || ev.metaKey) { d.classList.toggle("sel"); return; }
    if (!d.classList.contains("sel")) select(d);
    else d.focus({ preventScroll: true });
    var group = [].slice.call(iconsEl.querySelectorAll(".dicon.sel"));
    var from = group.map(function (e) { return [e.offsetLeft, e.offsetTop]; });
    var trash = iconsEl.querySelector('.dicon[data-id="trash"]');
    if (trash && group.indexOf(trash) >= 0) trash = null;        // the Trash can't go in itself
    var sx = ev.clientX, sy = ev.clientY, moved = false, over = false, into = null;
    function mv(e) {
      var dx = e.clientX - sx, dy = e.clientY - sy;
      if (!moved && Math.abs(dx) + Math.abs(dy) < 5) return;
      moved = true;
      group.forEach(function (g, i) {
        g.classList.add("dragging");
        g.style.left = from[i][0] + dx + "px"; g.style.top = from[i][1] + dy + "px";
      });
      if (trash) {
        var q = trash.getBoundingClientRect();
        over = e.clientX >= q.left && e.clientX <= q.right && e.clientY >= q.top && e.clientY <= q.bottom;
        trash.classList.toggle("drop-target", over);
      }
      into = over ? null : PhilFolders.dropTarget(e.clientX, e.clientY, group);     // a folder icon or window
    }
    function up() {
      removeEventListener("pointermove", mv); removeEventListener("pointerup", up);
      group.forEach(function (g) { g.classList.remove("dragging"); });
      PhilFolders.dropTarget(null);
      if (!moved) return;
      if (into) {                                       // dropped on a folder: the apps go in it
        group.forEach(function (g, i) { g.style.left = from[i][0] + "px"; g.style.top = from[i][1] + "px"; });
        PhilFolders.move(group.map(function (g) { return g.dataset.id; }), into);
        return;
      }
      if (over) {
        trash.classList.remove("drop-target");
        group.forEach(function (g, i) { g.style.left = from[i][0] + "px"; g.style.top = from[i][1] + "px"; });
        removeIcons(group.map(function (g) { return g.dataset.id; }));
        return;
      }
      var box = iconsEl.getBoundingClientRect(), GX = gridX(), GY = gridY();
      var icons = Object.assign({}, st.settings.icons || {}), sh = T().shell;
      icons[sh] = Object.assign({}, icons[sh] || {});
      group.forEach(function (g) {
        var x = Math.max(4, Math.min(box.width - 76, Math.round((g.offsetLeft - 8) / GX) * GX + 8));
        var y = Math.max(4, Math.min(box.height - 70, Math.round((g.offsetTop - 6) / GY) * GY + 6));
        g.style.left = x + "px"; g.style.top = y + "px";
        icons[sh][g.dataset.id] = [x, y];
      });
      save({ icons: icons });
    }
    addEventListener("pointermove", mv); addEventListener("pointerup", up);
  });

  /* ================= windows ================= */
  function open(id, opts) {
    var app = appById(id);
    if (!app) return;
    closeMenus();
    if (app.action) { app.action(); return; }
    var sh = T().shell;
    if (st.wins[id]) { restore(id); focus(id); return st.wins[id]; }
    S.play("open");
    var n = Object.keys(st.wins).length;
    var W = Math.min(app.w || 640, desk.clientWidth - 40), H = Math.min(app.h || 440, desk.clientHeight - 30);
    var x = Math.max(10, (desk.clientWidth - W) / 2 + (n % 6) * 24 - 60), y = Math.max(6, (desk.clientHeight - H) / 2 + (n % 6) * 22 - 50);
    var el = document.createElement("div");
    // phones and the 64 open every app full-screen
    el.className = "win raised" + (app.max || sh === "phone" || sh === "c64" ? " max" : "");
    el.dataset.id = id;
    el.style.cssText = "left:" + x + "px;top:" + y + "px;width:" + W + "px;height:" + H + "px";
    el.innerHTML =
      '<div class="titlebar">' + iconHtml(app, 16) + '<span class="tt">' + esc(app.title || app.name) + "</span>" +
      '<button class="btn tbtn" data-act="min" aria-label="Minimise">&#9601;</button>' +
      (app.fixed ? "" : '<button class="btn tbtn" data-act="max" aria-label="Maximise">&#9633;</button>') +
      '<button class="btn tbtn close" data-act="close" aria-label="Close">&#10005;</button></div>' +
      '<div class="wbody' + (app.internal ? " face" : "") + '"><div class="shield"></div></div>' +
      (app.fixed ? "" : '<div class="grip"></div>');
    winsEl.appendChild(el);
    var body = el.querySelector(".wbody");
    if (app.url) {
      var f = document.createElement("iframe");
      // Pass controllers (Retro Vault), fullscreen and sound down to the app and the frames it holds.
      // allow must be set before src - it's read when the frame starts loading.
      f.allow = "gamepad; fullscreen; autoplay; clipboard-write";
      f.src = app.url; f.title = app.name;
      body.appendChild(f);
      // C64: Esc is RUN/STOP - back to the BASIC screen even with the app focused. Keys
      // inside a frame never reach this page, so listen in the frame (same origin) and
      // in the frames it holds (Philibert Chat has one).
      var hookEsc = function (fr) {
        try {
          var w = fr.contentWindow;
          if (!w || w.__philEsc) return;
          w.__philEsc = true;
          w.addEventListener("keydown", function (ev) {
            if (ev.key === "Escape" && T().shell === "c64" && st.wins[id]) { minimize(id); renderC64(); }
          });
          var inner = function () { w.document.querySelectorAll("iframe").forEach(function (x) {
            x.addEventListener("load", function () { hookEsc(x); }); hookEsc(x); }); };
          if (w.document.readyState === "loading") w.addEventListener("DOMContentLoaded", inner); else inner();
        } catch (e) { /* another site's page: it keeps its own keys */ }
      };
      f.addEventListener("load", function () { hookEsc(f); });
    } else if (app.internal) {
      app.internal(body, el, opts || {});
      if (!body.querySelector(".shield")) {       // the app replaced the body: put the click shield back
        var sh = document.createElement("div");
        sh.className = "shield";
        body.prepend(sh);
      }
    }
    st.wins[id] = el;
    wireWindow(el, id);
    focus(id);
    renderTasks();
    return el;
  }

  function wireWindow(el, id) {
    var tb = el.querySelector(".titlebar");
    el.addEventListener("pointerdown", function () { focus(id); }, true);
    el.querySelector(".shield").addEventListener("pointerdown", function () { focus(id); });
    tb.addEventListener("dblclick", function (ev) { if (!ev.target.closest("button") && el.querySelector('[data-act="max"]')) toggleMax(id); });
    tb.addEventListener("click", function (ev) {
      var b = ev.target.closest("button");
      if (!b) return;
      if (b.dataset.act === "close") close(id);
      if (b.dataset.act === "min") minimize(id);
      if (b.dataset.act === "max") toggleMax(id);
    });
    tb.addEventListener("pointerdown", function (ev) {
      if (ev.target.closest("button") || el.classList.contains("max") || ev.button !== 0) return;
      var sx = ev.clientX, sy = ev.clientY, ox = el.offsetLeft, oy = el.offsetTop;
      document.body.classList.add("dragging");
      function mv(e) {
        el.style.left = Math.max(-el.offsetWidth + 60, Math.min(desk.clientWidth - 60, ox + e.clientX - sx)) + "px";
        el.style.top = Math.max(0, Math.min(desk.clientHeight - 20, oy + e.clientY - sy)) + "px";
      }
      function up() { removeEventListener("pointermove", mv); removeEventListener("pointerup", up); document.body.classList.remove("dragging"); }
      addEventListener("pointermove", mv); addEventListener("pointerup", up);
    });
    var grip = el.querySelector(".grip");
    if (grip) grip.addEventListener("pointerdown", function (ev) {
      ev.preventDefault();
      var sx = ev.clientX, sy = ev.clientY, ow = el.offsetWidth, oh = el.offsetHeight;
      document.body.classList.add("dragging");
      function mv(e) {
        el.style.width = Math.max(240, ow + e.clientX - sx) + "px";
        el.style.height = Math.max(140, oh + e.clientY - sy) + "px";
      }
      function up() { removeEventListener("pointermove", mv); removeEventListener("pointerup", up); document.body.classList.remove("dragging"); }
      addEventListener("pointermove", mv); addEventListener("pointerup", up);
    });
  }

  function focus(id) {
    var el = st.wins[id];
    if (!el) return;
    if (st.active !== id) {
      Object.keys(st.wins).forEach(function (k) { st.wins[k].classList.toggle("active", k === id); });
      el.style.zIndex = ++st.z;
      st.active = id;
      renderTasks();
    }
  }
  function close(id) {
    var el = st.wins[id];
    if (!el) return;
    S.play("close");
    el.remove();
    delete st.wins[id];
    if (st.active === id) {
      st.active = null;
      var top = Object.keys(st.wins).filter(function (k) { return !st.wins[k].classList.contains("min"); })
        .sort(function (a, b) { return st.wins[b].style.zIndex - st.wins[a].style.zIndex; })[0];
      if (top) focus(top);
    }
    renderTasks();
  }
  function minimize(id) {
    var el = st.wins[id];
    if (!el) return;
    S.play("minimize");
    if (T().shell === "menubar" && !T().dock) {   // classic Mac: roll the window up into its title bar
      el.classList.toggle("shade");
      return;
    }
    el.classList.add("min");                     // macOS: into the Dock; phones, the 64: back home
    el.classList.remove("active");
    if (st.active === id) st.active = null;
    renderTasks();
  }
  function restore(id) { var el = st.wins[id]; if (el) el.classList.remove("min"); }
  function toggleMax(id) { var el = st.wins[id]; if (el) el.classList.toggle("max"); }

  /* ================= taskbar ================= */
  function winInfo(id) {
    var tb = st.wins[id].querySelector(".titlebar");
    var ico = tb.querySelector(".ico, img");
    return { title: tb.querySelector(".tt").textContent, ico: ico ? ico.outerHTML : "" };
  }
  function renderTasks() {
    var sh = T().shell, ids = Object.keys(st.wins);
    if (sh === "taskbar") {
      tasksEl.innerHTML = ids.map(function (id) {
        var w = winInfo(id), down = st.active === id && !st.wins[id].classList.contains("min");
        return '<button class="btn task' + (down ? " down" : "") + '" data-id="' + esc(id) + '" title="' + esc(w.title) + '">' +
               w.ico + '<span class="tt">' + esc(w.title) + "</span></button>";
      }).join("");
    } else if (sh === "progman") {             // 3.11: minimised windows sit as icons along the bottom
      $("minicons").innerHTML = ids.filter(function (id) { return st.wins[id].classList.contains("min"); }).map(function (id) {
        var w = winInfo(id);
        return '<div class="dicon mini" data-id="' + esc(id) + '"><div class="img">' + w.ico.replace(/width="16" height="16"/, 'width="32" height="32"') +
               '</div><div class="lbl">' + esc(w.title) + "</div></div>";
      }).join("");
    } else if (sh === "menubar") {             // Mac: the window menu at the right of the menu bar
      var a = st.active && st.wins[st.active] ? winInfo(st.active) : null;
      $("mb-apps").innerHTML = a ? a.ico + "<span>" + esc(a.title) + "</span>" : I.svg("chat", 16) + "<span>Finder</span>";
      if (T().dock) renderDock();
    } else if (sh === "phone") {
      renderDock();
    } else if (sh === "c64" && !(st.active && st.wins[st.active] && !st.wins[st.active].classList.contains("min"))) {
      renderC64();
    }
  }
  $("minicons").addEventListener("dblclick", function (ev) {
    var d = ev.target.closest(".dicon");
    if (d) { restore(d.dataset.id); focus(d.dataset.id); renderTasks(); }
  });
  tasksEl.addEventListener("click", function (ev) {
    var b = ev.target.closest(".task");
    if (!b) return;
    var id = b.dataset.id, el = st.wins[id];
    if (el.classList.contains("min")) { restore(id); focus(id); }
    else if (st.active === id) minimize(id);
    else focus(id);
  });
  function tick() {
    var d = new Date();
    $("clock").textContent = d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
    $("clock").title = d.toLocaleDateString([], { weekday: "long", year: "numeric", month: "long", day: "numeric" });
    $("mb-clock").textContent = $("clock").textContent;
    $("mb-clock").title = $("clock").title;
  }
  setInterval(tick, 10000);

  /* ================= Start menu ================= */
  var sm = $("startmenu"), fly = $("flyout"), startBtn = $("start");
  function mi(icon, label, act, sub) {
    return '<li class="mi' + (sub ? " sub" : "") + '" data-act="' + act + '">' + I.svg(icon, 24) + "<span>" + label + "</span></li>";
  }
  function renderStart() {
    var old = sm.querySelector(".sm-right");
    if (old) old.remove();
    if (st.settings.theme === "winxp") {
      // XP: the boombox as the user tile, pinned apps left, places right, Turn Off below
      $("sm-head").innerHTML = '<span class="tile">' + I.p1(42, "#fff", "#2b6fd6") + "</span><b>Philibert</b>";
      $("sm-list").innerHTML = (has("chat") ? mi("chat", "<b>Philibert Chat</b>", "chat") : "") + mi("notes", "<b>Notes</b>", "notes") +
        '<li class="sep"></li>' + mi("programs", "All <u>P</u>rograms", "programs", true);
      var right = document.createElement("ul");
      right.className = "sm-right";
      right.innerHTML = mi("docs", "My <b>Notes</b>", "docs", true) + mi("control", "Control Panel", "control") +
        mi("help", "Help and Support", "help") + mi("find", "Search", "find");
      sm.querySelector(".sm-main").appendChild(right);
      $("sm-foot").innerHTML = '<button class="xpf" data-act="unload">' + I.svg("gpu", 22) + "Unload GPU</button>" +
        '<button class="xpf off" data-act="shutdown">' + I.svg("shutdown", 22) + "Turn Off Philibert</button>";
      return;
    }
    if (st.settings.theme === "win11") {
      // 11: a centred panel - search, pinned apps in a grid, recent notes, the user and power
      $("sm-head").innerHTML = '<input class="w11-search" placeholder="Search for apps, settings and notes" id="w11-q">';
      $("sm-list").innerHTML = '<li class="w11-h">Pinned</li><li class="w11-grid">' + allApps().map(function (a) {
        return '<button class="w11-app" data-app="' + esc(a.id) + '">' + iconHtml(a, 32) + "<span>" + esc(a.name) + "</span></button>";
      }).join("") + '</li><li class="w11-h">Recommended</li><li class="w11-rec" id="w11-rec"></li>';
      $("sm-foot").innerHTML = '<span class="w11-user">' + I.p1(26, "#fff", "#3c8cff") + "<b>Philibert</b></span>" +
        '<button class="w11-pow" data-act="shutdown" title="Power">' + I.svg("shutdown", 20) + "</button>";
      recentNotes().then(function (notes) {
        var r = $("w11-rec");
        if (r) r.innerHTML = notes.slice(0, 6).map(function (n) {
          return '<button class="w11-doc" data-note="' + esc(n.id) + '">' + I.svg("notes", 24) + "<span>" + esc(n.title) + "</span></button>";
        }).join("") || '<span class="none">Your recent notes show up here.</span>';
      });
      return;
    }
    $("sm-head").innerHTML = ""; $("sm-foot").innerHTML = "";
    $("sm-list").innerHTML =
      mi("programs", "<u>P</u>rograms", "programs", true) +
      mi("docs", "<u>D</u>ocuments", "docs", true) +
      mi("settings", "<u>S</u>ettings", "settings", true) +
      mi("find", "<u>F</u>ind", "find") +
      mi("help", "<u>H</u>elp", "help") +
      '<li class="sep"></li>' +
      mi("gpu", "<u>U</u>nload GPU", "unload") +
      mi("shutdown", "Sh<u>u</u>t Down...", "shutdown");
  }
  function closeMenus() {
    sm.hidden = true; fly.hidden = true;
    fly.classList.remove("drop");
    document.querySelectorAll(".mb.open, #mb-apps.open").forEach(function (e) { e.classList.remove("open"); });
    startBtn.classList.remove("down");
    startBtn.setAttribute("aria-expanded", "false");
    sm.querySelectorAll(".open").forEach(function (e) { e.classList.remove("open"); });
  }
  startBtn.addEventListener("click", function (ev) {
    ev.stopPropagation();
    if (!sm.hidden) { closeMenus(); return; }
    renderStart();
    sm.hidden = false;
    startBtn.classList.add("down");
    startBtn.setAttribute("aria-expanded", "true");
  });
  document.addEventListener("pointerdown", function (ev) {
    if (!sm.contains(ev.target) && !fly.contains(ev.target) && !startBtn.contains(ev.target) &&
        !ev.target.closest(".mb, #mb-apps")) closeMenus();
  });
  function showFly(li, items) {
    sm.querySelectorAll(".open").forEach(function (e) { e.classList.remove("open"); });
    li.classList.add("open");
    fly.innerHTML = "<ul>" + (items.length ? items.map(function (it, i) {
      return '<li class="mi" data-i="' + i + '">' + (it.html || I.svg(it.icon || "app", 16)) + "<span>" + esc(it.label) + "</span></li>";
    }).join("") : '<li class="none">(Empty)</li>') + "</ul>";
    fly.hidden = false;
    var r = li.getBoundingClientRect();
    fly.style.left = r.right - 3 + "px";
    fly.style.top = Math.min(r.top - 3, innerHeight - 30 - fly.offsetHeight) + "px";
    fly.onclick = function (ev) {
      var x = ev.target.closest("[data-i]");
      if (x) { closeMenus(); items[+x.dataset.i].run(); }
    };
  }
  sm.addEventListener("input", function (ev) {
    if (ev.target.id !== "w11-q") return;
    var q = ev.target.value.toLowerCase();
    sm.querySelectorAll(".w11-app").forEach(function (b) { b.hidden = q && b.textContent.toLowerCase().indexOf(q) < 0; });
  });
  sm.addEventListener("keydown", function (ev) {
    if (ev.target.id !== "w11-q" || ev.key !== "Enter") return;
    var first = [].find.call(sm.querySelectorAll(".w11-app"), function (b) { return !b.hidden; });
    if (first) first.click();
  });
  sm.addEventListener("mouseover", function (ev) {
    var li = ev.target.closest(".mi");
    if (!li || li.classList.contains("open")) return;
    var act = li.dataset.act;
    if (act === "programs") {
      showFly(li, allApps().map(function (a) {
        return { label: a.name, html: iconHtml(a, 16), run: function () { open(a.id); } };
      }));
    } else if (act === "docs") {
      api("/api/notes", { op: "tree" }).then(function (d) {
        var notes = (d.notes || []).slice().sort(function (a, b) { return b.mtime - a.mtime; }).slice(0, 10);
        if (!li.classList.contains("open") && sm.hidden) return;
        showFly(li, notes.map(function (n) {
          return { label: n.title, icon: "notes", run: function () { openNote(n.id); } };
        }));
      });
      li.classList.add("open");
    } else if (act === "settings") {
      showFly(li, [
        { label: "Control Panel", icon: "control", run: function () { open("control"); } },
        { label: "Wallpaper", icon: "settings", run: function () { open("control", { tab: "wallpaper" }); } },
        { label: "Screen Saver", icon: "settings", run: function () { open("control", { tab: "saver" }); } },
      ]);
    } else {
      fly.hidden = true;
      sm.querySelectorAll(".open").forEach(function (e) { e.classList.remove("open"); });
    }
  });
  sm.addEventListener("click", function (ev) {
    var w11a = ev.target.closest("[data-app]"), w11n = ev.target.closest("[data-note]");
    if (w11a) { closeMenus(); open(w11a.dataset.app); return; }
    if (w11n) { closeMenus(); openNote(w11n.dataset.note); return; }
    var li = ev.target.closest(".mi, .xpf, .w11-pow");
    if (!li) return;
    var act = li.dataset.act;
    if (act === "find") { closeMenus(); open("notes"); }
    if (act === "help") { closeMenus(); openNote("Philibert/Welcome to Philibert.md"); }
    if (act === "unload") { closeMenus(); unloadGpu(); }
    if (act === "control") { closeMenus(); open("control"); }
    if (act === "chat") { closeMenus(); open("chat"); }
    if (act === "notes") { closeMenus(); open("notes"); }
    if (act === "shutdown") { closeMenus(); shutdownDialog(); }
  });
  /* ---------- drop-down menus: the Mac menu bar and 3.11's Program Manager ---------- */
  function dropMenu(anchor, items) {
    closeMenus();
    anchor.classList.add("open");
    fly.innerHTML = "<ul>" + items.map(function (it, i) {
      if (it === "-") return '<li class="sep"></li>';
      return '<li class="mi' + (it.off ? " off" : "") + '" data-i="' + i + '">' + (it.icon ? I.svg(it.icon, 16) : "") +
             "<span>" + esc(it.label) + "</span>" + (it.key ? '<kbd>' + esc(it.key) + "</kbd>" : "") + "</li>";
    }).join("") + "</ul>";
    fly.hidden = false;
    fly.classList.add("drop");
    var r = anchor.getBoundingClientRect();
    fly.style.left = Math.min(r.left, innerWidth - fly.offsetWidth - 4) + "px";
    fly.style.top = r.bottom + "px";
    fly.onclick = function (ev) {
      var x = ev.target.closest("[data-i]");
      if (!x || x.classList.contains("off")) return;
      closeMenus();
      items[+x.dataset.i].run();
    };
  }
  function recentNotes() {
    return api("/api/notes", { op: "tree" }).then(function (d) {
      return (d.notes || []).slice().sort(function (a, b) { return b.mtime - a.mtime; }).slice(0, 8);
    }).catch(function () { return []; });
  }
  function closeActive() { if (st.active) close(st.active); }
  function cleanUp() {
    var icons = Object.assign({}, st.settings.icons || {});
    delete icons[T().shell];
    save({ icons: icons }).then(renderIcons);
  }
  function aboutItem() {
    return { label: (T().shell === "menubar" ? "About This Philibert…" : "About Philibert…"), icon: "help",
             run: function () { open("control", { tab: "about" }); } };
  }
  var MAC_MENUS = {
    philibert: function (cb) {
      recentNotes().then(function (notes) {
        cb([aboutItem(), "-"].concat(allApps().map(function (a) {
          return { label: a.name, icon: a.img ? "app" : a.icon, run: function () { open(a.id); } };
        }), ["-", { label: "Recent Notes", off: true }], notes.map(function (n) {
          return { label: "   " + n.title, icon: "notes", run: function () { openNote(n.id); } };
        }), ["-", { label: "Unload GPU", icon: "gpu", run: unloadGpu }]));
      });
    },
    File: function (cb) {
      cb([{ label: "New Chat", key: "", off: !has("chat"), run: function () { open("chat"); } },
          { label: "New Note", run: function () { open("notes"); } }, "-",
          { label: "Close Window", off: !st.active, run: closeActive }]);
    },
    View: function (cb) {
      cb([{ label: "Clean Up", run: cleanUp }, { label: "Control Panels", run: function () { open("control"); } }]);
    },
    Special: function (cb) {
      cb([{ label: "Open Trash", run: function () { open("trash"); } }, "-",
          { label: "Restart", run: function () { location.reload(); } },
          { label: "Shut Down", run: shutdownDialog }]);
    },
  };
  function renderMenubar() {
    $("mb-left").innerHTML = '<button class="mb" data-m="philibert" title="Philibert">' + I.p1(16, "#000", "#fff") + "</button>" +
      ["File", "View", "Special"].map(function (m) { return '<button class="mb" data-m="' + m + '">' + m + "</button>"; }).join("");
  }
  $("mb-left").addEventListener("pointerdown", function (ev) {
    var b = ev.target.closest(".mb");
    if (!b) return;
    ev.stopPropagation();
    if (b.classList.contains("open")) { closeMenus(); return; }
    MAC_MENUS[b.dataset.m](function (items) { dropMenu(b, items); });
  });
  $("mb-apps").addEventListener("pointerdown", function (ev) {
    ev.stopPropagation();
    var b = $("mb-apps");
    if (b.classList.contains("open")) { closeMenus(); return; }
    var ids = Object.keys(st.wins);
    dropMenu(b, (ids.length ? ids.map(function (id) {
      return { label: winInfo(id).title, run: function () { restore(id); st.wins[id].classList.remove("shade"); focus(id); } };
    }) : [{ label: "No windows open", off: true }]).concat(["-", { label: "Hide Others", run: function () {
      Object.keys(st.wins).forEach(function (id) { if (id !== st.active) st.wins[id].classList.add("min"); });
    } }, { label: "Show All", run: function () { Object.keys(st.wins).forEach(restore); } }]));
  });
  var PM_MENUS = {
    File: function () {
      return [{ label: "Open Philibert Chat", off: !has("chat"), run: function () { open("chat"); } },
              { label: "Open Notes", run: function () { open("notes"); } }, "-",
              { label: "Unload GPU", run: unloadGpu }, "-",
              { label: "Exit Philibert...", run: shutdownDialog }];
    },
    Options: function () { return [{ label: "Control Panel", run: function () { open("control"); } }, { label: "Arrange Icons", run: cleanUp }]; },
    Window: function () {
      var ids = Object.keys(st.wins);
      return ids.length ? ids.map(function (id, i) {
        return { label: (i + 1) + " " + winInfo(id).title, run: function () { restore(id); focus(id); renderTasks(); } };
      }) : [{ label: "(no windows open)", off: true }];
    },
    Help: function () { return [{ label: "Contents", run: function () { openNote("Philibert/Welcome to Philibert.md"); } }, aboutItem()]; },
  };
  $("pm-menu").innerHTML = Object.keys(PM_MENUS).map(function (m) { return '<button class="mb" data-m="' + m + '">' + m + "</button>"; }).join("");
  $("pm-menu").addEventListener("pointerdown", function (ev) {
    var b = ev.target.closest(".mb");
    if (!b) return;
    ev.stopPropagation();
    if (b.classList.contains("open")) { closeMenus(); return; }
    dropMenu(b, PM_MENUS[b.dataset.m]());
  });
  function unloadGpu() {
    api("/api/unload_gpu", { reason: "the desktop menu" }).then(function () {
      msgbox("Unload GPU", "The model is off the graphics card. It loads again the next time you ask Philibert something.", "info");
    }).catch(function () { msgbox("Unload GPU", "Could not reach Philibert.", "error"); });
  }

  // Philibert Chat's open_item: the app windows and notes it opened, picked up here
  setInterval(function () {
    api("/api/desktop", { op: "opens" }).then(function (d) {
      (d && d.open || []).forEach(function (x) { if (x.note) openNote(x.note); else if (appById(x.app)) open(x.app); });
    }).catch(function () {});
  }, 2000);

  function openNote(id) {
    var w = open("notes");
    var f = w && w.querySelector("iframe");
    if (f) {
      var go = function () { try { f.contentWindow.location.hash = encodeURIComponent(id); } catch (e) { /* not ready */ } };
      if (f.contentDocument && f.contentDocument.readyState === "complete") go();
      else f.addEventListener("load", go, { once: true });
    }
  }

  /* ================= small dialogs ================= */
  var dlgN = 0;
  function dialog(title, icon, html, w, h) {
    var id = "dlg" + (++dlgN);
    var el = document.createElement("div");
    el.className = "win raised";
    el.dataset.id = id;
    var W = w || 360, H = h || 170;
    el.style.cssText = "left:" + (desk.clientWidth - W) / 2 + "px;top:" + (desk.clientHeight - H) / 2.4 + "px;width:" + W + "px;height:" + H + "px;min-height:0";
    el.innerHTML = '<div class="titlebar">' + I.svg(icon || "app", 16) + '<span class="tt">' + esc(title) + '</span>' +
                   '<button class="btn tbtn close" data-act="close" aria-label="Close">&#10005;</button></div>' +
                   '<div class="wbody face"><div class="shield"></div>' + html + "</div>";
    winsEl.appendChild(el);
    st.wins[id] = el;
    wireWindow(el, id);
    focus(id);
    return { el: el, close: function () { el.remove(); delete st.wins[id]; if (st.active === id) st.active = null; renderTasks(); } };
  }
  function msgbox(title, text, kind) {
    S.play(kind === "error" ? "error" : "ding");
    var d = dialog(title, kind === "error" ? "shutdown" : "help",
      '<div class="msgbox"><div class="q">' + (kind === "error" ? "!" : "i") + "</div><div>" + esc(text) + "</div></div>" +
      '<div class="dlg-foot" style="justify-content:center"><button class="btn" data-ok>OK</button></div>', 380, 150);
    d.el.querySelector("[data-ok]").addEventListener("click", d.close);
    d.el.querySelector('[data-act="close"]').addEventListener("click", d.close);
    d.el.querySelector("[data-ok]").focus();
  }

  /* ================= Shut Down ================= */
  function shutdownDialog() {
    var d = dialog("Shut Down Philibert", "shutdown",
      '<div class="msgbox"><div style="flex:none">' + I.svg("shutdown", 32) + '</div><div>Are you sure you want to:' +
      '<div class="radio">' +
      '<label><input type="radio" name="sd" value="off" checked> Shut down Philibert?</label>' +
      '<label><input type="radio" name="sd" value="restart"> Restart the desktop?</label>' +
      '<label><input type="radio" name="sd" value="slim"> Switch to Philibert Chat (the simple view)?</label>' +
      "</div></div></div>" +
      '<div class="dlg-foot"><button class="btn" data-yes>Yes</button><button class="btn" data-no>No</button></div>', 380, 200);
    var done = d.close;
    d.el.querySelector("[data-no]").addEventListener("click", done);
    d.el.querySelector('[data-act="close"]').addEventListener("click", done);
    d.el.querySelector("[data-yes]").addEventListener("click", function () {
      var v = d.el.querySelector('input[name="sd"]:checked').value;
      done();
      if (v === "restart") { location.reload(); return; }
      if (v === "slim") { location.href = "/live/"; return; }
      S.play("shutdown");
      $("safe").hidden = false;
      setTimeout(function () { api("/api/desktop", { op: "shutdown" }).catch(function () {}); }, 1600);
    });
  }

  /* ================= built-in apps ================= */
  function trashWin(body) {
    body.innerHTML = '<div class="explorer"><div class="menubar"><span>File</span><span>Edit</span><span>View</span><span>Help</span>' +
      '<button class="btn" id="trash-empty" style="margin-left:auto;min-width:0;padding:2px 10px">Empty Trash</button></div>' +
      '<div class="rows well" style="margin:0 2px"><div class="row head"><span>Name</span><span>Was in</span><span>Deleted</span></div>' +
      '<div id="trash-rows"></div></div><div class="status sunk" id="trash-status">Loading...</div></div>';
    $("trash-empty").addEventListener("click", emptyTrash);
    loadTrash();
  }
  /* Philibert: apps taken off the desktop are in the Trash too (dev/patching.py DESKTOP_TRASH,
     shared/nd_desktop_trash.py): Put back returns the icon, Delete forever removes the app's files. */
  // Permanent: each source deletes for good what its trash holds (one item, or all)
  function purge(x) {
    return x.kind === "note" ? api("/api/notes", { op: "purge", name: x.key })
      : x.kind === "band" ? api("/api/band", Object.assign({ op: "purge" }, bandKey(x.key)))
      : x.kind === "file" ? api("/api/files", { op: "purge", id: x.key })
      : x.kind === "app" ? api("/api/desktop", { op: "app_purge", id: x.key })
      : api("/api/chats", { op: "purge", id: x.key });
  }
  function emptyTrash() {
    trashSources().then(function (r) {
      var n = (r[0].items || []).length + (r[1].chats || []).length + bandRows(r[2]).length + (r[3].items || []).length + (r[4].items || []).length;
      if (!n) { msgbox("Empty Trash", "The Trash is already empty.", "info"); return; }
      if (!confirm("Delete the " + n + " item" + (n === 1 ? "" : "s") + " in the Trash for good?\n\nThis can't be undone.")) return;
      Promise.all([api("/api/notes", { op: "purge" }), api("/api/chats", { op: "purge" }),
                   api("/api/band", { op: "purge", all_bands: true }), api("/api/files", { op: "purge" }),
                   api("/api/desktop", { op: "app_purge" })].map(function (p) { return p.catch(function () { return {}; }); }))
        .then(function () { S.play("ding"); loadTrash(); updateTrashIcon(); });
    });
  }
  // the Band Manager's deleted rows, as Trash rows: what it was, and which list it came from
  var BAND_LISTS = { gigs: "Gigs", tours: "Tours", venues: "Venues", contacts: "Contacts", suppliers: "Suppliers", songs: "Songs",
                     setlists: "Setlists", merch: "Merch", money: "Money", bills: "Bills", reminders: "Reminders", sales: "Sales" };
  function bandRows(d) {
    var out = [], bands = (d && d.bands) || (d && d.rows ? [{ id: "", name: "", rows: d.rows }] : []);
    bands.forEach(function (b) {
      Object.keys(b.rows || {}).forEach(function (t) {
        (b.rows[t] || []).forEach(function (r) {
          var name = r.name || r.title || r.text || r.what ||
                     (t === "gigs" ? "Gig on " + r.date : t === "money" ? (r.kind || "entry") + " " + (r.amount || "") + " " + (r.category || "") : "#" + r.id);
          out.push({ kind: "band", key: b.id + "|" + t + ":" + r.id, name: name,
                     from: "Band Manager \u203a " + (bands.length > 1 && b.name ? b.name + " \u203a " : "") + (BAND_LISTS[t] || t), at: r.updated || 0 });
        });
      });
    });
    return out;
  }
  function bandKey(k) { var b = k.split("|"), t = b[1].split(":"); return { band: b[0], table: t[0], id: +t[1] }; }
  function trashSources() {
    return Promise.all([api("/api/notes", { op: "trash_list" }).catch(function () { return {}; }),
                        api("/api/chats", { op: "trash_list" }).catch(function () { return {}; }),
                        api("/api/band", { op: "trash", all_bands: true }).catch(function () { return {}; }),
                        api("/api/files", { op: "trash_list" }).catch(function () { return {}; }),
                        api("/api/desktop", { op: "app_trash_list" }).catch(function () { return {}; })]);
  }
  function loadTrash() {
    trashSources().then(function (r) {
      var rows = (r[0].items || []).map(function (n) {
        return { kind: "note", key: n.name, name: n.title, from: (n.from || "").split("/").slice(0, -1).join("/") || "Notes", at: n.at };
      }).concat((r[1].chats || []).map(function (c) {
        return { kind: "chat", key: c.id, name: c.title, from: c.folder || "Chats", at: c.updated };
      })).concat(bandRows(r[2])).concat((r[3].items || []).map(function (f) {
        return { kind: "file", key: f.id, name: f.name, from: "Files \u203a " + (f.from || "Philibert"), at: f.at };
      })).concat((r[4].items || []).map(function (a) {
        return { kind: "app", key: a.id, name: a.name, from: "Desktop apps", at: a.at };
      })).sort(function (a, b) { return b.at - a.at; });
      var el = $("trash-rows");
      if (!el) return;
      el.innerHTML = rows.map(function (x, i) {
        return '<div class="row" data-i="' + i + '" title="Double-click to put it back"><span class="n">' +
               I.svg(x.kind === "note" ? "notes" : x.kind === "band" ? "band" : x.kind === "file" ? "files" : x.kind === "app" ? "app" : "chat", 16) + esc(x.name) + "</span><span>" + esc(x.from) +
               "</span><span>" + esc(new Date(x.at * 1000).toLocaleDateString()) + "</span></div>";
      }).join("");
      $("trash-status").textContent = rows.length + " object(s). Double-click one to put it back; right-click to delete it for good.";
      el.oncontextmenu = function (ev) {
        var row = ev.target.closest("[data-i]");
        if (!row) return;
        ev.preventDefault();
        var x = rows[+row.dataset.i];
        dropMenu(row, [{ label: "Put back", run: function () { row.dispatchEvent(new MouseEvent("dblclick", { bubbles: true })); } }, "-",
          { label: "Delete forever", run: function () {
            if (!confirm('Delete "' + x.name + '" for good? This can\'t be undone.')) return;
            purge(x).then(function () { loadTrash(); updateTrashIcon(); });
          } }]);
        fly.style.left = Math.min(ev.clientX, innerWidth - fly.offsetWidth - 4) + "px";
        fly.style.top = Math.min(ev.clientY, innerHeight - fly.offsetHeight - 4) + "px";
      };
      el.ondblclick = function (ev) {
        var row = ev.target.closest("[data-i]");
        if (!row) return;
        var x = rows[+row.dataset.i];
        (x.kind === "note" ? api("/api/notes", { op: "restore", name: x.key })
         : x.kind === "band" ? api("/api/band", Object.assign({ op: "restore" }, bandKey(x.key)))
         : x.kind === "file" ? api("/api/files", { op: "restore", id: x.key })
         : x.kind === "app" ? api("/api/desktop", { op: "app_restore", id: x.key })
         : api("/api/chats", { op: "restore", id: x.key }))
          .then(function (res) {
            if (x.kind === "app") {
              if (!res || !res.ok) { msgbox("Put back", (res && res.msg) || "That did not work.", "error"); return; }
              refreshApps();
            }
            S.play("ding"); loadTrash(); updateTrashIcon();
          });
      };
      setTrashIcon(rows.length > 0);
    });
  }
  function setTrashIcon(full) {
    var d = iconsEl.querySelector('[data-id="trash"] .img');
    if (d) d.innerHTML = I.svg(full ? "trash_full" : "trash", 32);
  }
  function updateTrashIcon() {
    trashSources().then(function (r) {
      setTrashIcon(((r[0].items || []).length + (r[1].chats || []).length + bandRows(r[2]).length + (r[3].items || []).length + (r[4].items || []).length) > 0);
    });
  }

  // plain ones come with every theme; the rest are the theme's "wallpapers" download
  var WALLPAPERS = window.PhilWalls.list;
  function themeWallpapers(themeId) {
    var t = THEMES[themeId || st.settings.theme] || THEMES.win95;
    return t.wall.map(function (id) { return Object.assign({ id: id }, WALLPAPERS[id]); });
  }
  function wallpapersAllowed(themeId) {
    var t = st.themes.find(function (x) { return x.id === (themeId || st.settings.theme); });
    return !t || t.wallpapers;
  }
  function applyWallpaper(id, target) {
    target = target || desk;
    var art = target.querySelector("#wallart") || target.querySelector(".wallart");
    var w = WALLPAPERS[id] || WALLPAPERS.teal;
    target.className = target.className.replace(/\bwp-\S+/g, "").trim() + " wp-" + id;
    target.style.setProperty("background", w.bg || "#008080", "important");
    if (art) art.innerHTML = w.art ? w.art(target.clientWidth, target.clientHeight) : "";
    st.wallpaper = id;
  }

  function controlPanel(body, el, opts) {
    var tabs = [["themes", "Themes"], ["wallpaper", "Wallpaper"], ["you", "You"], ["ask", "Ask First"], ["icon", "Icon"], ["saver", "Screen Saver"], ["sounds", "Sounds"], ["about", "About"]];
    var cur = opts.tab || "themes", draft = Object.assign({}, st.settings);
    // You: the name Philibert calls you, the Internet switch, and the band's currency and
    // measurements. They live with the app (config) and in the band file, not desktop.json.
    var you = null, youWas = null, UNITS = { imperial: "Imperial (feet and inches, pounds, miles)", metric: "Metric (metres, kilograms, kilometres)" };
    Promise.all([api("/api/desktop", { op: "you" }).catch(function () { return {}; }),
                 api("/api/band", { op: "settings" }).catch(function () { return {}; })]).then(function (r) {
      var bs = (r[1] && r[1].settings) || {};
      you = { user_name: r[0].user_name || "", online: !!r[0].online, currency: bs.currency || "USD", units: bs.units || "imperial",
              currencies: (r[1] && r[1].currencies) || ["USD"] };
      youWas = JSON.stringify(you);
      if (cur === "you") draw();
    });
    // Ask First: which kinds of action Philibert asks about before doing them (nd_asks on the server)
    var asks = null, asksWas = null;
    api("/api/asks", { op: "get" }).then(function (d) {
      asks = (d && d.kinds) || [];
      asksWas = JSON.stringify(asks);
      if (cur === "ask") draw();
    }).catch(function () { asks = []; if (cur === "ask") draw(); });
    // Icon: the picture Philibert's desktop shortcut wears (setup/assets/icons on the drive)
    var ico = null, icoPick = null, icoMake = false, icoMsg = "";
    api("/api/desktop", { op: "icons" }).then(function (d) {
      ico = d && d.icons ? d : { icons: [], current: "classic", shortcut: "error", windows: false };
      icoPick = ico.current;
      if (cur === "icon") draw();
    }).catch(function () { ico = { icons: [], current: "classic", shortcut: "error", windows: false }; if (cur === "icon") draw(); });
    body.innerHTML = '<div style="display:flex;flex-direction:column;height:100%"><div class="tabs">' +
      tabs.map(function (t) { return '<button class="tab' + (t[0] === cur ? " on" : "") + '" data-tab="' + t[0] + '">' + t[1] + "</button>"; }).join("") +
      '</div><div class="tabpanel" id="cp-panel"></div><div class="dlg-foot"><button class="btn" data-ok>OK</button>' +
      '<button class="btn" data-cancel>Cancel</button><button class="btn" data-apply>Apply</button></div></div>';
    var panel = body.querySelector("#cp-panel");
    function monitor(wp) {
      return '<div class="monitor raised"><div class="scr sunk"><div class="mini wp-' + wp + '"><div class="wallart" style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center"></div></div></div><div class="base raised"></div></div>';
    }
    function draw() {
      if (cur === "themes") {
        panel.innerHTML = monitor(draft.wallpaper) + "<div>Theme:</div><div class=\"listbox well\">" + st.themes.map(function (t) {
          return '<div data-theme="' + t.id + '" class="' + (t.id === draft.theme ? "on" : "") + (t.ready ? "" : " off") + '">' +
                 esc(t.name) + (t.ready ? "" : " (coming soon)") + "</div>";
        }).join("") + "</div>" + (draft.theme !== st.settings.theme ? "<div style=\"margin-top:6px\">Philibert restarts its desktop to change the theme.</div>" : "") +
          '<div class="field" style="margin-top:8px"><label>Icon size: <select data-k="icon_size">' +
          [["small", "Small"], ["medium", "Medium"], ["large", "Large"]].map(function (o) {
            return '<option value="' + o[0] + '"' + ((draft.icon_size || "small") === o[0] ? " selected" : "") + ">" + o[1] + "</option>";
          }).join("") + "</select></label></div>";
      } else if (cur === "wallpaper") {
        var allowed = wallpapersAllowed(draft.theme);
        panel.innerHTML = monitor(draft.wallpaper) + "<div>Wallpaper:</div><div class=\"listbox well\">" + themeWallpapers(draft.theme).map(function (w) {
          var ok = w.plain || allowed;
          return '<div data-wp="' + w.id + '" class="' + (w.id === draft.wallpaper ? "on" : "") + (ok ? "" : " off") + '">' + esc(w.name) +
                 (ok ? "" : " (not installed)") + "</div>";
        }).join("") + "</div>";
      } else if (cur === "you") {
        if (!you) { panel.innerHTML = "<div>Loading...</div>"; return; }
        var curs = you.currencies.indexOf(you.currency) < 0 ? [you.currency].concat(you.currencies) : you.currencies;
        panel.innerHTML =
          '<div class="field"><label>Your name: <input data-you="user_name" maxlength="40" style="width:170px" value="' + esc(you.user_name) + '"></label></div>' +
          '<div class="field" style="margin-top:-4px">Philibert calls you this in the chat.</div>' +
          '<div class="field"><label><input type="checkbox" data-you="online"' + (you.online ? " checked" : "") +
          "> Let Philibert use the Internet</label></div>" +
          '<div class="field" style="margin-top:-4px">Web search, web pages, box art and updates. Off, nothing leaves this computer.</div>' +
          '<div class="field"><label>Money in: <select data-you="currency">' + curs.map(function (c) {
            return "<option" + (c === you.currency ? " selected" : "") + ">" + c + "</option>"; }).join("") + "</select></label></div>" +
          '<div class="field"><label>Measurements: <select data-you="units">' + Object.keys(UNITS).map(function (u) {
            return '<option value="' + u + '"' + (u === you.units ? " selected" : "") + ">" + UNITS[u] + "</option>"; }).join("") + "</select></label></div>" +
          '<div class="field">The Band Manager and the chat use these.</div>';
      } else if (cur === "ask") {
        if (!asks) { panel.innerHTML = "<div>Loading...</div>"; return; }
        panel.innerHTML = '<div class="field">Ask me before Philibert:</div>' + asks.map(function (a) {
            return '<div class="field" style="margin-left:10px"><label><input type="checkbox" data-ask="' + esc(a.id) + '"' +
                   (a.on ? " checked" : "") + "> " + esc(a.label) + "</label></div>";
          }).join("") +
          '<div class="field" style="margin-top:10px">Unticked, Philibert goes ahead and tells you what it did.</div>' +
          '<div class="field">Either way it never deletes your files, publishing always asks, and anything that ' +
          "would harm this computer is refused.</div>";
      } else if (cur === "icon") {
        if (!ico) { panel.innerHTML = "<div>Loading...</div>"; return; }
        var sc = ico.shortcut, picked = ico.icons.filter(function (x) { return x.id === icoPick; })[0];
        panel.innerHTML = "<div>Philibert's icon: <b>" + esc(picked ? picked.name : "") + "</b></div>" +
          '<div class="listbox well" style="height:auto;display:grid;grid-template-columns:repeat(auto-fill,minmax(66px,1fr));gap:2px;padding:2px">' +
          ico.icons.map(function (x) {
            return '<div data-ico="' + esc(x.id) + '" title="' + esc(x.name) + '" class="' + (x.id === icoPick ? "on" : "") +
                   '" style="flex-direction:column;justify-content:flex-start;padding:4px 2px;gap:2px;text-align:center;font-size:10px;line-height:1.15">' +
                   '<img alt="" src="' + x.img + '" style="width:40px;height:40px">' + esc(x.name.replace(/ \(classic\)/, "")) + "</div>";
          }).join("") + "</div>" +
          '<div class="field" style="margin-top:8px">' + (!ico.windows ? "The icon is used by the Philibert shortcut on a Windows desktop."
            : sc === "ok" ? "The Philibert shortcut on this computer's desktop changes when you click Apply or OK."
            : sc === "other" ? "The Philibert shortcut on this desktop starts a different drive, so it stays as it is. The choice is saved for this drive."
            : sc === "none" ? '<label><input type="checkbox" data-icomake' + (icoMake ? " checked" : "") + "> Put a Philibert shortcut on this computer's desktop</label>"
            : "Couldn't check this computer's desktop shortcut. The choice is still saved for this drive.") + "</div>" +
          (icoMsg ? '<div class="field"><b>' + esc(icoMsg) + "</b></div>" : "");
      } else if (cur === "saver") {
        panel.innerHTML = '<div class="field"><b>Philibert Constellation</b> - your notes drawn as stars.</div>' +
          '<div class="field"><label><input type="checkbox" data-k="screensaver"' + (draft.screensaver ? " checked" : "") + "> Use the screen saver</label></div>" +
          '<div class="field"><label>Wait: <input type="number" min="1" max="60" style="width:52px" data-k="saver_minutes" value="' + draft.saver_minutes + '"> minutes</label></div>' +
          '<div class="field"><button class="btn" data-preview>Preview</button></div>';
      } else if (cur === "sounds") {
        var t = st.themes.find(function (x) { return x.id === draft.theme; }) || {};
        panel.innerHTML = '<div class="field"><label><input type="checkbox" data-k="sounds"' + (draft.sounds ? " checked" : "") + (t.sounds === false ? " disabled" : "") +
          "> Play sounds</label></div>" + (t.sounds === false ? '<div class="field">This theme was installed without its sounds.</div>' : "") +
          '<div class="field"><label><input type="checkbox" data-k="boot"' + (draft.boot ? " checked" : "") + "> Show the start-up screen</label></div>" +
          '<div class="field">Try them: ' + ["startup", "ding", "open", "close", "error", "shutdown"].map(function (s) {
            return '<button class="btn" style="min-width:0;margin:2px" data-try="' + s + '">' + s + "</button>";
          }).join("") + "</div>";
      } else {
        panel.innerHTML = '<div style="display:flex;gap:14px;align-items:center;margin-bottom:12px">' + I.p1(56, "#000080", "#c0c0c0") +
          '<div><div style="font:bold 20px Montserrat,var(--ui-font);font-style:italic">' + esc((THEMES[draft.theme] || THEMES.win95).name) + "</div>" +
          "<div>by Esteef.Ai</div></div></div>" +
          '<div class="field">Edition: <b>Full</b> (the desktop)</div>' +
          '<div class="field" id="about-ver">Version: ...</div>' +
          '<div class="field">Everything runs from this drive. Your notes, chats and settings stay on it.</div>' +
          '<div class="field"><img src="/live/esteef-ai-e3.svg" alt="Esteef.Ai" style="height:28px"></div>';
        api("/api/philibert/version", {}).then(function (v) { var e = $("about-ver"); if (e) e.textContent = "Version: " + (v.version || "?"); }).catch(function () {});
      }
      var mini = panel.querySelector(".mini");
      if (mini) { mini.style.width = desk.clientWidth + "px"; mini.style.height = desk.clientHeight + "px";
                  mini.style.transform = "scale(" + 150 / desk.clientWidth + "," + 110 / desk.clientHeight + ")";
                  applyWallpaper(draft.wallpaper, mini); }
    }
    body.addEventListener("click", function (ev) {
      var t = ev.target.closest("[data-tab]");
      if (t) { cur = t.dataset.tab; body.querySelectorAll(".tab").forEach(function (b) { b.classList.toggle("on", b === t); }); draw(); return; }
      var th = ev.target.closest("[data-theme]");
      if (th && !th.classList.contains("off")) {
        draft.theme = th.dataset.theme;
        draft.wallpaper = (themeWallpapers(draft.theme)[0] || { id: "teal" }).id;   // each theme starts on its own
        draw();
      }
      var wp = ev.target.closest("[data-wp]");
      if (wp && !wp.classList.contains("off")) { draft.wallpaper = wp.dataset.wp; draw(); }
      var ic = ev.target.closest("[data-ico]");
      if (ic) { icoPick = ic.dataset.ico; icoMsg = ""; draw(); }
      if (ev.target.closest("[data-icomake]")) icoMake = ev.target.checked;
      var tr = ev.target.closest("[data-try]");
      if (tr) { var was = S.enabled; S.enabled = true; S.play(tr.dataset.try); S.enabled = was; }
      if (ev.target.closest("[data-preview]")) startSaver();
      if (ev.target.closest("[data-ok]")) { apply(); close("control"); }
      if (ev.target.closest("[data-apply]")) apply();
      if (ev.target.closest("[data-cancel]")) close("control");
    });
    body.addEventListener("input", function (ev) {
      var y = ev.target.dataset.you;
      if (y && you) you[y] = ev.target.type === "checkbox" ? ev.target.checked : ev.target.value;
    });
    body.addEventListener("change", function (ev) {
      var y = ev.target.dataset.you;
      if (y && you) { you[y] = ev.target.type === "checkbox" ? ev.target.checked : ev.target.value; return; }
      var ak = ev.target.dataset.ask;
      if (ak && asks) { asks.forEach(function (a) { if (a.id === ak) a.on = ev.target.checked; }); return; }
      var k = ev.target.dataset.k;
      if (!k) return;
      draft[k] = ev.target.type === "checkbox" ? ev.target.checked : ev.target.value;
    });
    function apply() {
      var ch = { theme: draft.theme, wallpaper: draft.wallpaper, screensaver: !!draft.screensaver,
                 saver_minutes: +draft.saver_minutes || 10, sounds: !!draft.sounds, boot: !!draft.boot,
                 icon_size: draft.icon_size || "small" };
      var sizeChanged = ch.icon_size !== (st.settings.icon_size || "small");
      var newTheme = ch.theme !== st.settings.theme;
      if (newTheme) ch.parked = (st.settings.parked || []).concat(Object.keys(st.wins)).filter(function (id, i, a) {
        return id !== "control" && a.indexOf(id) === i;
      });
      var jobs = [save(ch)];
      if (you && JSON.stringify(you) !== youWas) {
        jobs.push(api("/api/set_config", { user_name: String(you.user_name || "").trim().slice(0, 40), online: !!you.online }));
        jobs.push(api("/api/band", { op: "settings_save", settings: { currency: you.currency, units: you.units } }));
        youWas = JSON.stringify(you);
      }
      if (asks && JSON.stringify(asks) !== asksWas) {
        var ab = {};
        asks.forEach(function (a) { ab[a.id] = !!a.on; });
        jobs.push(api("/api/asks", { op: "set", ask_before: ab }).then(function (r) {
          if (r && r.kinds) { asks = r.kinds; asksWas = JSON.stringify(asks); if (cur === "ask") draw(); }
        }));
      }
      if (ico && icoPick && (icoPick !== ico.current || icoMake)) {
        jobs.push(api("/api/desktop", { op: "icon_set", id: icoPick, create: icoMake }).then(function (r) {
          if (r && r.ok) { ico.current = r.current; ico.shortcut = r.shortcut; icoMake = false; }
          icoMsg = (r && r.message) || "";
          if (cur === "icon") draw();
        }));
      }
      Promise.all(jobs).then(function () {
        if (newTheme) location.reload();       // a new theme boots like the real thing
        else { applySettings(); if (sizeChanged) renderIcons(); }
      });
    }
    draw();
  }

  /* ================= the Esteef.Ai App Store ================= */
  // Adding an app puts its icon on the desktop; removing one only takes the icon away -
  // nothing made with it is deleted. The core (Chat, the Store, Control Panel, Trash) stays.
  function storeWin(body) {
    body.innerHTML = '<div class="store"><div class="st-head">' + I.svg("store", 32) +
      "<div><b>Esteef.Ai App Store</b><span>Add the apps you want on your desktop. Removing one only takes its icon away - " +
      "nothing you made with it is deleted, and you can add it back any time.</span></div></div>" +
      '<div class="st-list well" id="st-list">Loading...</div>' +
      '<div class="st-upd raised"><span class="ico-wrap">' + I.svg("settings", 24) + '</span><div class="msg"><b>Philibert updates</b>' +
      '<span id="st-ver">Checking which version this drive has...</span></div><button class="btn" id="st-update">Update...</button></div></div>';
    api("/api/philibert/version", {}).then(function (v) {
      var e = $("st-ver");
      if (e) e.textContent = "This drive has version " + (v.version || "?") + ". Updating uses the Internet; your chats, notes and models are kept.";
    }).catch(function () { var e = $("st-ver"); if (e) e.textContent = "Updating uses the Internet; your chats, notes and models are kept."; });
    $("st-update").addEventListener("click", function () { updatePhilibert(this); });
    drawStore();
  }
  function drawStore() {
    api("/api/desktop", { op: "store" }).then(function (d) {
      var el = $("st-list");
      if (!el) return;
      el.innerHTML = (d.apps || []).map(function (a) {
        var needs = a.id === "vault" && !st.retro;
        return '<div class="st-app"><div class="st-ico">' + I.svg(a.id, 32) + '</div><div><b>' + esc(a.name) + "</b>" +
          (a.installed ? ' <span class="on">&#10003; on your desktop</span>' : "") + '<div class="about">' + esc(a.about) +
          (needs ? " <i>Needs the Retro Vault option from Philibert Setup.</i>" : "") + "</div></div>" +
          (a.setup ? '<button class="btn" data-st-how="' + esc(a.id) + '">How to add</button>'    // Chat on a no-AI drive
           : a.installed ? '<button class="btn" data-st-rm="' + esc(a.id) + '">Remove</button>'
                       : '<button class="btn" data-st-add="' + esc(a.id) + '"' + (needs ? " disabled" : "") + ">Add</button>") + "</div>";
      }).join("");
      el.onclick = function (ev) {
        var add = ev.target.closest("[data-st-add]"), rm = ev.target.closest("[data-st-rm]"), how = ev.target.closest("[data-st-how]");
        if (how) {
          var app = (d.apps || []).filter(function (x) { return x.id === how.dataset.stHow; })[0];
          msgbox(app ? app.name : "App Store", app ? app.about : "", "info");
          return;
        }
        if (!add && !rm) return;
        var id = (add || rm).dataset[add ? "stAdd" : "stRm"];
        if (rm) close(id);
        api("/api/desktop", { op: add ? "store_add" : "store_remove", id: id }).then(function (r) {
          if (!r.ok) { msgbox("App Store", r.msg || "That did not work.", "error"); return; }
          st.installed = r.installed;
          if (add) S.play("ding");
          renderIcons(); renderTasks(); drawStore();
        });
      };
    });
  }
  // a private copy: GitHub's device sign-in, the code shown right in the Store
  function githubSignin(msg) {
    return api("/api/philibert/github_start", {}).then(function (s) {
      if (!s.ok) { msg.textContent = s.message || "Could not start signing in to GitHub."; return false; }
      msg.innerHTML = "This copy is shared privately, so updating needs your GitHub sign-in. A GitHub page has opened (if not, go to " +
        esc(s.uri) + ") - type this code there: <b class=\"st-code\">" + esc(s.user_code) + "</b>";
      var until = Date.now() + 15 * 60 * 1000, wait = (s.interval || 5) * 1000;
      return new Promise(function (done) {
        (function poll() {
          if (Date.now() > until) { msg.textContent = "The GitHub code expired. Press Update to try again."; done(false); return; }
          setTimeout(function () {
            api("/api/philibert/github_poll", {}).then(function (p) {
              if (p.state === "ok") done(true);
              else if (p.state === "slow_down") { wait += 5000; poll(); }
              else if (p.state === "pending") poll();
              else { msg.textContent = p.message || "GitHub sign-in did not finish."; done(false); }
            }).catch(poll);
          }, wait);
        })();
      });
    });
  }
  function updatePhilibert(b) {
    var msg = $("st-ver");
    if (!confirm("Check for a newer version of Philibert and install it?\n\nThis uses the Internet. Your chats, notes and models are not touched.")) return;
    b.disabled = true; msg.textContent = "Checking for a newer version...";
    var run = function () { return api("/api/philibert/update", {}).catch(function (e) { return { ok: false, message: String(e) }; }); };
    run().then(function (r) {
      if (!r.need_signin) return r;
      return githubSignin(msg).then(function (ok) { if (!ok) return null; msg.textContent = "Updating..."; return run(); });
    }).then(function (r) {
      b.disabled = false;
      if (!r) return;
      msg.textContent = r.message || (r.ok ? "Done." : "The update did not work.");
      if (r.ok) S.play("ding");
    });
  }

  /* ================= Group Board: news on the desktop ================= */
  // Once a minute (the board only answers while the Internet is on): a badge on the
  // board's icon with how many new posts and replies there are, and a pop-up by the tray
  // for ones not shown yet. Opening the board marks them read (it tells the server).
  var boardShown = 0;
  function boardNews() {
    if (!has("board")) return;
    api("/api/board", { op: "changes_all" }).then(function (d) {
      if (!d || !d.ok) return;
      var items = d.items || [];
      var ic = iconsEl.querySelector('[data-id="board"] .img');
      if (ic) {
        var b = ic.querySelector(".badge");
        if (!items.length) { if (b) b.remove(); }
        else { if (!b) { b = document.createElement("span"); b.className = "badge"; ic.appendChild(b); } b.textContent = items.length > 9 ? "9+" : items.length; }
      }
      var fresh = items.filter(function (i) { return i.at > boardShown; });
      if (!fresh.length) return;
      boardShown = Math.max.apply(null, fresh.map(function (i) { return i.at; }));
      var last = fresh[fresh.length - 1];
      notify("Group Board" + (last.group_name ? " \u00b7 " + last.group_name : ""), fresh.length === 1 ? last.by + " posted in \u201c" + last.title + "\u201d"
                                               : fresh.length + " new posts - latest from " + last.by, function () { open("board"); });
    }).catch(function () {});
  }
  function notify(title, text, onClick) {
    var n = document.createElement("div");
    n.className = "notify raised";
    n.innerHTML = "<b>" + esc(title) + "</b><span>" + esc(text) + "</span>";
    n.addEventListener("click", function () { n.remove(); if (onClick) onClick(); });
    document.body.appendChild(n);
    S.play("ding");
    setTimeout(function () { n.remove(); }, 9000);
  }
  setInterval(boardNews, 60000);
  setTimeout(boardNews, 8000);
  /* Feedback Shooter: the maker's replies (shared/nd_feedback_replies.py). The drive asks GitHub at most every
     20 minutes; a badge on the icon counts unread replies, and each new one pops up once. */
  function feedbackNews() {
    if (!has("feedback")) return;
    api("/api/feedback", { op: "check_replies" }).then(function (d) {
      if (!d || !d.ok) return;
      var ic = iconsEl.querySelector('[data-id="feedback"] .img');
      if (ic) {
        var b = ic.querySelector(".badge");
        if (!d.unread) { if (b) b.remove(); }
        else { if (!b) { b = document.createElement("span"); b.className = "badge"; ic.appendChild(b); } b.textContent = d.unread > 9 ? "9+" : d.unread; }
      }
      var fresh = d.new || [];
      if (!fresh.length) return;
      var last = fresh[fresh.length - 1];
      notify("Feedback Shooter", fresh.length === 1 ? (last.by || "The maker") + " replied to \u201c" + last.title + "\u201d"
                                                   : fresh.length + " new replies to your feedback", function () { open("feedback"); });
    }).catch(function () {});
  }
  setInterval(feedbackNews, 60000);
  setTimeout(feedbackNews, 12000);
  window.addEventListener("message", function (ev) {       // the Feedback Shooter page: "I've shown the replies"
    if (ev.origin === location.origin && ev.data === "feedback-seen") feedbackNews();
  });
  window.addEventListener("message", function (ev) {        // the board page: "I've shown everything"
    if (ev.origin === location.origin && ev.data === "board-seen") boardNews();
  });

  /* ================= parked windows ================= */
  // Changing the theme reloads the page (it boots like the real thing), so the windows that
  // were open wait in the tray by the clock, highlighted, until they are clicked.
  var parkedEl = $("parked");
  function renderParked() {
    var ids = (st.settings.parked || []).filter(function (id) { return appById(id); });
    parkedEl.innerHTML = ids.map(function (id) {
      var a = appById(id);
      return '<button type="button" data-id="' + esc(id) + '" title="' + esc(a.name) + ' - parked when the theme changed. Click to open it.">' +
             iconHtml(a, 16) + (parkedEl.classList.contains("float") ? "<span>" + esc(a.name) + "</span>" : "") + "</button>";
    }).join("");
  }
  parkedEl.addEventListener("click", function (ev) {
    var b = ev.target.closest("[data-id]");
    if (!b) return;
    var id = b.dataset.id;
    save({ parked: (st.settings.parked || []).filter(function (x) { return x !== id; }) }).then(renderParked);
    b.remove();
    open(id);
  });
  function placeParked(shell) {
    parkedEl.classList.toggle("float", shell !== "taskbar" && shell !== "menubar");
    if (shell === "taskbar") $("tray").insertBefore(parkedEl, $("clock"));
    else if (shell === "menubar") $("mb-right").insertBefore(parkedEl, $("mb-clock"));
    else document.body.appendChild(parkedEl);
  }

  /* ================= screen saver: Philibert Constellation ================= */
  var saver = $("saver"), idleAt = Date.now(), saverOn = false, saverRaf = 0;
  function startSaver() {
    if (saverOn) return;
    saverOn = true;
    saver.hidden = false;
    var ctx = saver.getContext("2d"), w, h, stars = [], links = [], t0 = performance.now(), armedAt = Date.now();
    function size() { w = saver.width = innerWidth; h = saver.height = innerHeight; }
    size();
    api("/api/notes", { op: "tree" }).then(function (d) {
      var notes = (d.notes || []).slice(0, 220);
      var byTitle = {};
      notes.forEach(function (n, i) { byTitle[n.title.toLowerCase()] = i; });
      notes.forEach(function (n) {
        stars.push({ x: (Math.random() - 0.5) * 2, y: (Math.random() - 0.5) * 2, z: Math.random() * 1 + 0.15,
                     t: n.title, hue: 180 + (n.folder.length * 37) % 140 });
      });
      for (var i = 0; i < 160; i++) stars.push({ x: (Math.random() - 0.5) * 2, y: (Math.random() - 0.5) * 2, z: Math.random() + 0.1, dust: true });
      for (var j = 1; j < notes.length; j++) if (notes[j].folder === notes[j - 1].folder) links.push([j - 1, j]);
    }).catch(function () {
      for (var i = 0; i < 200; i++) stars.push({ x: (Math.random() - 0.5) * 2, y: (Math.random() - 0.5) * 2, z: Math.random() + 0.1, dust: true });
    });
    function frame(now) {
      if (!saverOn) return;
      var dt = Math.min(0.05, (now - (frame.last || now)) / 1000);
      frame.last = now;
      ctx.fillStyle = "rgba(0,0,8,0.35)";
      ctx.fillRect(0, 0, w, h);
      var cx = w / 2, cy = h / 2, f = Math.min(w, h) * 0.55, pts = [];
      stars.forEach(function (s, i) {
        s.z -= dt * (s.dust ? 0.12 : 0.07);
        if (s.z < 0.08) { s.z = 1.15; s.x = (Math.random() - 0.5) * 2; s.y = (Math.random() - 0.5) * 2; }
        var px = cx + s.x / s.z * f, py = cy + s.y / s.z * f, a = Math.min(1, (1.15 - s.z) * 1.4);
        pts[i] = [px, py, a];
        if (s.dust) { ctx.fillStyle = "rgba(180,220,255," + a * 0.7 + ")"; ctx.fillRect(px, py, 1.5, 1.5); return; }
        var r = Math.min(5, Math.max(1.2, 3.2 / s.z));
        ctx.fillStyle = "hsla(" + s.hue + ",100%,70%," + a + ")";
        ctx.beginPath(); ctx.arc(px, py, r, 0, 6.283); ctx.fill();
        if (s.z < 0.45 && a > 0.4) {
          ctx.fillStyle = "rgba(220,240,255," + (a * 0.8) + ")";
          ctx.font = Math.round(Math.min(16, 9 + 2 / s.z)) + "px Montserrat, sans-serif";
          ctx.fillText(s.t, px + r + 4, py + 4);
        }
      });
      ctx.lineWidth = 1;
      links.forEach(function (l) {
        var a = pts[l[0]], b = pts[l[1]];
        if (!a || !b || Math.hypot(a[0] - b[0], a[1] - b[1]) > f * 0.5) return;
        ctx.strokeStyle = "rgba(0,242,254," + Math.min(a[2], b[2]) * 0.25 + ")";
        ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke();
      });
      // the boombox drifts by now and then
      var k = ((now - t0) / 1000 % 40) / 40;
      if (k < 0.3) {
        ctx.globalAlpha = Math.sin(k / 0.3 * Math.PI) * 0.5;
        ctx.drawImage(boomImg, w * (1.1 - k * 4), h * 0.7 - 40, 80, 80);
        ctx.globalAlpha = 1;
      }
      saverRaf = requestAnimationFrame(frame);
    }
    ctx.fillStyle = "#000"; ctx.fillRect(0, 0, w, h);
    saverRaf = requestAnimationFrame(frame);
    function stop(ev) {
      if (Date.now() - armedAt < 600) return;          // the click that started a preview
      if (ev.type === "pointermove" && Math.abs(ev.movementX) + Math.abs(ev.movementY) < 3) return;
      saverOn = false;
      cancelAnimationFrame(saverRaf);
      saver.hidden = true;
      idleAt = Date.now();
      ["pointermove", "pointerdown", "keydown"].forEach(function (t) { removeEventListener(t, stop, true); });
    }
    ["pointermove", "pointerdown", "keydown"].forEach(function (t) { addEventListener(t, stop, true); });
    addEventListener("resize", size, { once: true });
  }
  var boomImg = new Image();
  boomImg.src = "data:image/svg+xml;utf8," + encodeURIComponent(I.p1(80, "#00f2fe", "#000008").replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" '));
  ["pointermove", "pointerdown", "keydown", "wheel"].forEach(function (t) {
    addEventListener(t, function () { idleAt = Date.now(); }, { passive: true, capture: true });
  });
  setInterval(function () {
    // a window with a page in it does not report activity here; count focus inside it as activity
    if (document.activeElement && document.activeElement.tagName === "IFRAME" && document.hasFocus()) idleAt = Date.now();
    if (st.settings.screensaver && !saverOn && Date.now() - idleAt > (st.settings.saver_minutes || 10) * 60000) startSaver();
  }, 5000);

  /* ================= the Dock (macOS) and the phone home screen's dock ================= */
  var DOCK = ["chat", "notes", "band", "vault", "suite", "control", "trash"];
  function renderDock() {
    var t = T(), apps = DOCK.filter(function (id) { return appById(id); });
    if (t.shell === "phone") apps = apps.filter(function (id) { return ["chat", "notes", "band", "vault"].indexOf(id) >= 0; });
    var mins = t.dock ? Object.keys(st.wins).filter(function (id) { return st.wins[id].classList.contains("min"); }) : [];
    $("dock").innerHTML = apps.map(function (id) {
      var a = appById(id);
      return '<button class="dk' + (st.wins[id] ? " running" : "") + '" data-id="' + id + '" title="' + esc(a.name) + '"><span class="tile t-' + id + '">' +
             iconHtml(a, 40) + "</span>" + (t.shell === "phone" ? "" : '<i class="dot"></i>') + "</button>";
    }).join("") + (mins.length ? '<span class="dksep"></span>' + mins.map(function (id) {
      var w = winInfo(id);
      return '<button class="dk min" data-id="' + id + '" title="' + esc(w.title) + '"><span class="tile">' + w.ico.replace(/width="16" height="16"/, 'width="40" height="40"') + "</span></button>";
    }).join("") : "");
  }
  $("dock").addEventListener("click", function (ev) {
    var b = ev.target.closest(".dk");
    if (!b) return;
    var id = b.dataset.id;
    if (st.wins[id] && st.wins[id].classList.contains("min")) { restore(id); focus(id); }
    else if (st.wins[id] && st.active === id && T().shell !== "phone") minimize(id);
    else open(id);
    renderDock();
  });

  /* ================= phones: status bar, home, back, recent apps ================= */
  function goHome() { Object.keys(st.wins).forEach(function (id) { st.wins[id].classList.add("min"); }); st.active = null; renderTasks(); }
  function phoneTick() {
    $("ph-time").textContent = new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }).replace(/\s?[AP]M$/i, "");
  }
  setInterval(phoneTick, 15000);
  phoneTick();
  $("ph-home").addEventListener("click", goHome);
  $("ph-bar").addEventListener("click", goHome);
  $("ph-back").addEventListener("click", function () { if (st.active) { minimize(st.active); } });
  $("ph-recents").addEventListener("click", function () {
    var ids = Object.keys(st.wins), r = $("ph-cards");
    if (!r.hidden) { r.hidden = true; return; }
    r.innerHTML = (ids.length ? ids.map(function (id) {
      var w = winInfo(id);
      return '<div class="card" data-id="' + id + '"><div class="ct">' + w.ico + "<span>" + esc(w.title) + '</span><button data-x="' + id + '" aria-label="Close">&#10005;</button></div><div class="cb"></div></div>';
    }).join("") : '<p class="none">No recent apps</p>') + (ids.length ? '<button class="clearall">Clear all</button>' : "");
    r.hidden = false;
  });
  $("ph-cards").addEventListener("click", function (ev) {
    var x = ev.target.closest("[data-x]"), c = ev.target.closest(".card"), r = $("ph-cards");
    if (ev.target.closest(".clearall")) { Object.keys(st.wins).forEach(close); r.hidden = true; return; }
    if (x) { close(x.dataset.x); r.hidden = true; return; }
    if (c) { restore(c.dataset.id); focus(c.dataset.id); r.hidden = true; return; }
    r.hidden = true;
  });

  /* ================= the Commodore 64: load a program from the disk listing ================= */
  var c64sel = 0;
  function c64name(a) { return a.name.toUpperCase().replace(/[^A-Z0-9 .!-]/g, "").slice(0, 16); }
  function renderC64() {
    var apps = allApps();
    var blocks = function (i) { return String(12 + (i * 37) % 180).padEnd(5, " "); };
    $("c64-list").innerHTML = '<p>LOAD"$",8</p><p>SEARCHING FOR $</p><p>LOADING</p><p>READY.</p><p>LIST</p><p>&nbsp;</p>' +
      '<p class="inv">0 "PHILIBERT DISK  " ES 2A</p>' +
      apps.map(function (a, i) {
        return '<p class="prg' + (i === c64sel ? " sel" : "") + '" data-id="' + esc(a.id) + '" data-i="' + i + '">' + blocks(i) +
               '"' + esc(c64name(a)) + '"' + " ".repeat(Math.max(1, 17 - c64name(a).length)) + "PRG</p>";
      }).join("") + "<p>" + (664 - apps.length * 23) + " BLOCKS FREE.</p><p>READY.</p>" +
      '<p id="c64-type"></p><p class="c64-cur">&#9608;</p>' +
      '<p class="hint">CLICK A PROGRAM, OR USE THE ARROW KEYS AND RETURN. RUN/STOP (ESC) GOES BACK.</p>';
  }
  function c64run(id) {
    var a = appById(id);
    if (!a) return;
    var line = 'LOAD"' + c64name(a) + '",8,1', ty = $("c64-type"), n = 0;
    ty.textContent = "";
    var iv = setInterval(function () {
      n++;
      ty.textContent = line.slice(0, n);
      if (n >= line.length) {
        clearInterval(iv);
        ty.innerHTML = esc(line) + "<br>SEARCHING FOR " + esc(c64name(a)) + "<br>LOADING<br>READY.<br>RUN";
        $("c64").classList.add("loading");
        setTimeout(function () { $("c64").classList.remove("loading"); ty.textContent = ""; open(id); }, 700);
      }
    }, 28);
  }
  $("c64-list").addEventListener("click", function (ev) {
    var p = ev.target.closest(".prg");
    if (p) { c64sel = +p.dataset.i; renderC64(); c64run(p.dataset.id); }
  });
  addEventListener("keydown", function (ev) {
    if (T().shell !== "c64") return;
    if (st.active && !st.wins[st.active].classList.contains("min")) {
      if (ev.key === "Escape") { minimize(st.active); renderC64(); }
      return;
    }
    var n = allApps().length;
    if (ev.key === "ArrowDown") { c64sel = (c64sel + 1) % n; renderC64(); ev.preventDefault(); }
    if (ev.key === "ArrowUp") { c64sel = (c64sel + n - 1) % n; renderC64(); ev.preventDefault(); }
    if (ev.key === "Enter") c64run(allApps()[c64sel].id);
  });

  /* ================= settings & start ================= */
  function applySettings() {
    var s = st.settings;
    var t = st.themes.find(function (x) { return x.id === s.theme; }) || {};
    S.enabled = !!s.sounds && t.sounds !== false;
    var loaded = applyTheme();
    var wp = s.wallpaper, mine = themeWallpapers();
    if (!mine.some(function (w) { return w.id === wp && (w.plain || wallpapersAllowed()); })) {
      wp = (mine.find(function (w) { return w.plain || wallpapersAllowed(); }) || { id: "teal" }).id;
    }
    applyWallpaper(wp);
    renderTasks();
    return loaded;
  }

  /* Each theme's start-up screen, in its era's idiom - our own drawing every time. */
  var BOOTS = {
    clouds: function (t) {
      return '<div class="boot-sky"><i class="cl c1"></i><i class="cl c2"></i><i class="cl c3"></i><i class="cl c4"></i><i class="cl c5"></i></div>' +
        '<div class="boot-logo"><span class="boot-mark">' + I.p1(120, "#fff", "#2a6ad8") + '</span>' +
        '<div class="boot-word"><b>Philibert</b><span>' + t.ver + "</span></div></div>" +
        '<div class="boot-by">Esteef<b>.Ai</b></div><div class="boot-bar"><i></i></div>';
    },
    me: function (t) {
      return '<div class="boot-sky me"></div><div class="boot-logo"><span class="boot-mark">' + I.p1(120, "#fff", "#3a5a8a") + "</span>" +
        '<div class="boot-word"><b>Philibert</b><span>Me</span></div></div><div class="boot-by">Esteef<b>.Ai</b> · Millennium Edition</div>' +
        '<div class="boot-bar"><i></i></div>';
    },
    xp: function () {
      return '<div class="xp-boot"><div class="xp-logo">' + I.p1(70, "#fff", "#000") + '<div><span class="xp-e">Esteef.Ai</span>' +
        '<div class="xp-word"><i>philibert</i><sup>xp</sup></div></div></div><div class="xp-bar"><i></i><i></i><i></i></div>' +
        '<div class="xp-foot">Esteef.Ai</div></div>';
    },
    w311: function () {
      return '<div class="w311-boot"><div class="w311-box">' + I.p1(96, "#000080", "#fff") + '<div><div class="w311-a">Philibert</div>' +
        '<div class="w311-b">for Workgroups</div><div class="w311-c">Version 3.11</div></div></div>' +
        '<div class="w311-by">Esteef.Ai &nbsp;·&nbsp; Your assistant, on a drive</div></div>';
    },
    sys7: function () {
      return '<div class="mac-boot sys7"><div class="mac-happy">' + I.p1(64, "#000", "#fff") + '</div>' +
        '<div class="mac-welcome"><b>Welcome to Philibert</b><span>Esteef.Ai</span></div></div>';
    },
    os8: function (t) {
      return '<div class="mac-boot os8"><div class="mac-splash">' + I.p1(72, "#3a3a8a", "#fff") +
        '<div class="mac-name">Philibert OS ' + t.ver + '</div><div class="mac-by">Esteef.Ai</div>' +
        '<div class="mac-prog"><i></i></div><div class="mac-starting">Starting Up…</div></div></div>';
    },
    w11: function () {
      return '<div class="w11-boot">' + I.p1(110, "#3c8cff", "#000") + '<div class="w11-spin"><i></i><i></i><i></i><i></i><i></i></div>' +
        '<div class="w11-by">Philibert 11 &middot; Esteef.Ai</div></div>';
    },
    macos: function () {
      return '<div class="mod-boot">' + I.p1(110, "#fff", "#000") + '<div class="mod-bar"><i></i></div></div>';
    },
    ios: function () {
      return '<div class="mod-boot">' + I.p1(120, "#fff", "#000") + '<div class="mod-by">Philibert &middot; Esteef.Ai</div></div>';
    },
    android: function () {
      return '<div class="and-boot"><div class="and-dots"><i></i><i></i><i></i><i></i></div><div class="and-word">Philibert</div>' +
        '<div class="mod-by">by Esteef.Ai</div></div>';
    },
    redhat: function () {
      var steps = ["Mounting the Philibert drive", "Checking your notes vault", "Starting the model server", "Starting Philibert Chat",
                   "Bringing up the desktop"];
      return '<div class="rh-boot"><p class="rh-w">Welcome to <b>Philibert</b> Linux</p><p>Press \'I\' to enter interactive startup.</p>' +
        steps.map(function (s, i) {
          return '<p style="animation-delay:' + (0.35 + i * 0.38).toFixed(2) + 's">' + s + ':<span class="ok">[  <b>OK</b>  ]</span></p>';
        }).join("") + '<p class="rh-by" style="animation-delay:2.3s">Esteef.Ai</p></div>';
    },
    c64: function () {
      return '<div class="c64-boot"><div class="c64-scr"><p>    **** PHILIBERT 64 BASIC V2 ****</p><p> 64K RAM SYSTEM  38911 BASIC BYTES FREE</p>' +
        '<p>&nbsp;</p><p>READY.</p><p class="c64-cur">&#9608;</p></div></div>';
    },
  };
  function boot(show) {
    var t = T(), b = $("boot");
    if (!show) { S.play(t.sound); return; }
    b.innerHTML = BOOTS[t.boot](t);
    b.className = "boot-" + t.boot;
    b.hidden = false;
    b.style.opacity = "1";
    setTimeout(function () {
      b.style.transition = "opacity .5s"; b.style.opacity = "0";
      S.play(t.sound);
      setTimeout(function () { b.hidden = true; }, 520);
    }, 2800);
  }

  /* Put the chosen theme on: its stylesheet, shell, names and labels. */
  function applyTheme() {
    var id = st.settings.theme in THEMES ? st.settings.theme : "win95", t = THEMES[id];
    var css = $("theme-css"), href = "/live/desktop/" + id + ".css", loaded = Promise.resolve();
    if (css.getAttribute("href") !== href) {
      // icons are placed from the layout, so wait until the theme's CSS is in
      loaded = new Promise(function (ok) {
        css.addEventListener("load", ok, { once: true });
        css.addEventListener("error", ok, { once: true });
        setTimeout(ok, 1500);
      });
      css.setAttribute("href", href);
    }
    document.body.className = "theme-" + id + " shell-" + t.shell + " family-" + t.family + (t.dock ? " has-dock" : "");
    document.title = t.name;
    $("taskbar").hidden = t.shell !== "taskbar";
    $("menubar").hidden = t.shell !== "menubar";
    $("progman").hidden = t.shell !== "progman";
    $("phone").hidden = t.shell !== "phone";
    $("c64").hidden = t.shell !== "c64";
    $("dock").hidden = !t.dock && t.shell !== "phone";
    if (t.shell === "progman") document.querySelector("#progman .pm-body").appendChild(iconsEl);
    else desk.insertBefore(iconsEl, $("minicons"));
    if (t.shell === "menubar") renderMenubar();
    placeParked(t.shell);
    if (t.shell === "phone" || t.dock) renderDock();
    // the 64's screen sits in the desk's own layer, under the windows a program opens in
    if (t.shell === "c64") { desk.insertBefore($("c64"), winsEl); renderC64(); }
    $("start-label").textContent = id === "winxp" ? "philibert" : "Philibert";
    $("start-mark").innerHTML = id === "winxp" ? I.p1(20, "#fff", "#3c9a3c")
                              : id === "win11" ? I.p1(22, "#3c8cff", "#fff") : id === "redhat" ? I.p1(20, "#cc0000", "#f0f0f0")
                              : I.p1(18, "#000", "#c0c0c0");
    $("band-ver").textContent = t.ver;
    $("safe-text").textContent = t.family === "mac" ? "You may now unplug your Philibert drive safely."
                                                    : "It's now safe to unplug your Philibert drive.";
    return loaded;
  }

  $("start-mark").innerHTML = I.p1(18, "#000", "#c0c0c0");
  // the E3 wordmark is unreadable at tray size: a small badge from it - the E in its orbit, the node at bottom left
  $("tray-e3").innerHTML = '<svg viewBox="0 0 20 16" width="20" height="16" aria-label="Esteef.Ai">' +
    '<ellipse cx="10" cy="8" rx="8.5" ry="5.5" fill="none" stroke="#008080" stroke-width="1.6"/>' +
    '<text x="10" y="11.6" text-anchor="middle" font-family="Montserrat,Arial,sans-serif" font-weight="800" font-size="10" fill="#000">E</text>' +
    '<circle cx="3.6" cy="11.4" r="1.9" fill="#ff2e88" stroke="#000" stroke-width=".6"/></svg>';
  $("tray-e3").addEventListener("click", function () { open("control", { tab: "about" }); });
  tick();
  addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") closeMenus();
    if (ev.key === "Meta" || (ev.ctrlKey && ev.key === "Escape")) { ev.preventDefault(); startBtn.click(); }
  });
  addEventListener("resize", function () { if (!st.settings.icons || !Object.keys(st.settings.icons).length) renderIcons(); });

  api("/api/desktop", { op: "state" }).then(function (d) {
    st.settings = d.settings || {}; st.themes = d.themes || []; st.apps = d.apps || []; st.retro = !!d.retro_vault; st.imagegen = !!d.image_gen;
    st.installed = d.installed || null;
    // the modern themes get modern icons in their platform's shape; the rest stay 90s pixels
    I.style = { win11: "tile", macos: "squircle", ios: "squircle", android: "circle" }[st.settings.theme] || "pixel";
    boot(st.settings.boot !== false);
    applySettings().then(function () {
      applyWallpaper(desk.className.replace(/.*\bwp-(\S+).*/, "$1"));   // sized now the layout is final
      renderIcons();
      renderParked();
      updateTrashIcon();
    });
  }).catch(function () {
    renderIcons();
    boot(false);
  });

  /* Philibert Code, an add-on (open_code: shared/nd_codelaunch.py): its icon shows only when it is installed */
  function openCode() {
    notify("Philibert Code", "Opening Philibert Code - its own window appears in a moment.");
    api("/api/desktop", { op: "open_code" }).then(function (r) {
      if (!r || !r.ok) msgbox("Philibert Code", (r && r.msg) || "Philibert Code did not open.", "error");
    }).catch(function () { msgbox("Philibert Code", "Philibert Code did not open.", "error"); });
  }
  api("/api/desktop", { op: "code_status" }).then(function (r) {
    if (r && r.installed && !st.code) { st.code = true; renderIcons(); }
  }).catch(function () {});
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
  window.PhilDesktop = { open: open, close: close, msgbox: msgbox, startSaver: startSaver };
})();
