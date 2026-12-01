/* Reminders and alerts that pop up on their own (nd_reminders.py, POST /api/alerts).
   Loaded by the desktop (desktop.html) and the chat page (elena_ui.html). Polls every 30 s; each alert is a card
   in the bottom-right corner with Done (reminders), Snooze, Open (the app it belongs to) and a close button.
   Dismissing or snoozing is kept on the drive, so a second open window drops the card on its next poll. */
(function () {
  if (window.PhilAlerts) return;
  var shown = {};                 // key -> card element
  var box = null;
  var KIND = { reminder: "Reminder", "band-reminder": "Band Manager", gig: "Gig", bill: "Bill", disk: "Drive space" };
  var ICON = { reminder: "⏰", "band-reminder": "🎸", gig: "🎤", bill: "🧾", disk: "💾" };
  var URL = { band: "/band", spacemap: "/spacemap" };

  function css() {
    var s = document.createElement("style");
    s.textContent =
      ".phal-box{position:fixed;right:14px;bottom:48px;z-index:2147483000;display:flex;flex-direction:column;gap:8px;" +
      "max-width:min(340px,calc(100vw - 28px));font:14px/1.35 system-ui,-apple-system,Segoe UI,sans-serif}" +
      ".phal{background:#1f1b16;color:#efe6d6;border:1px solid #6b5636;border-left:4px solid #b08a4a;border-radius:8px;" +
      "box-shadow:0 6px 24px rgba(0,0,0,.45);padding:10px 12px 9px;animation:phal-in .25s ease-out}" +
      ".phal h4{margin:0 0 4px;font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:#d2b27a;" +
      "display:flex;align-items:center;gap:6px}" +
      ".phal h4 .x{margin-left:auto;background:none;border:0;color:#a89880;font-size:16px;cursor:pointer;padding:0 2px}" +
      ".phal p{margin:0 0 8px;word-wrap:break-word}" +
      ".phal .row{display:flex;flex-wrap:wrap;gap:6px}" +
      ".phal button.b{background:#2d2720;color:#efe6d6;border:1px solid #6b5636;border-radius:5px;padding:4px 10px;" +
      "font:inherit;font-size:13px;cursor:pointer}" +
      ".phal button.b:hover,.phal button.b:focus{background:#3b3228;outline:1px solid #b08a4a}" +
      ".phal button.main{background:#6b5636;border-color:#b08a4a}" +
      "@keyframes phal-in{from{transform:translateY(10px);opacity:0}to{transform:none;opacity:1}}" +
      "@media (prefers-reduced-motion:reduce){.phal{animation:none}}";
    document.head.appendChild(s);
  }

  function esc(t) {
    return String(t == null ? "" : t).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function post(body) {
    return fetch("/api/alerts", { method: "POST", headers: { "Content-Type": "application/json" },
                                  body: JSON.stringify(body) }).then(function (r) { return r.json(); });
  }

  function gone(key) {
    var el = shown[key];
    if (el && el.parentNode) el.parentNode.removeChild(el);
    delete shown[key];
  }

  function act(a, op, minutes) {
    gone(a.key);
    post({ op: op, key: a.key, minutes: minutes }).catch(function () {});
  }

  function openApp(a) {
    if (window.PhilDesktop && window.PhilDesktop.open) {
      try { window.PhilDesktop.open(a.app); return; } catch (e) { /* fall through to a new tab */ }
    }
    if (URL[a.app]) window.open(URL[a.app], "_blank");
  }

  function card(a) {
    var el = document.createElement("div");
    el.className = "phal";
    el.setAttribute("role", "alert");
    el.innerHTML =
      "<h4><span aria-hidden=true>" + (ICON[a.kind] || "•") + "</span>" + esc(KIND[a.kind] || "Philibert") +
      '<button class="x" title="Close" aria-label="Close">×</button></h4>' +
      "<p>" + esc(a.text) + "</p><div class=row>" +
      (a.done ? '<button class="b main" data-op=done>Done</button>' : "") +
      '<button class="b" data-op=snooze data-m=10>Snooze 10 min</button>' +
      '<button class="b" data-op=snooze data-m=60>1 hour</button>' +
      (a.app ? '<button class="b" data-op=open>Open</button>' : "") + "</div>";
    el.querySelector(".x").onclick = function () { act(a, "dismiss"); };
    Array.prototype.forEach.call(el.querySelectorAll("[data-op]"), function (b) {
      b.onclick = function () {
        var op = b.getAttribute("data-op");
        if (op === "open") { openApp(a); act(a, "dismiss"); return; }
        act(a, op, +b.getAttribute("data-m") || undefined);
      };
    });
    return el;
  }

  function poll() {
    post({ op: "list" }).then(function (r) {
      if (!r || !r.ok) return;
      var now = {};
      var fresh = false;
      (r.alerts || []).forEach(function (a) {
        now[a.key] = true;
        if (shown[a.key]) return;
        if (!box) { css(); box = document.createElement("div"); box.className = "phal-box"; document.body.appendChild(box); }
        shown[a.key] = card(a);
        box.appendChild(shown[a.key]);
        fresh = true;
      });
      Object.keys(shown).forEach(function (k) { if (!now[k]) gone(k); });   // handled in another window
      if (fresh && window.PhilSounds) window.PhilSounds.play("ding");
    }).catch(function () { /* Philibert restarting: try again next time */ });
  }

  window.PhilAlerts = { poll: poll };
  setTimeout(poll, 4000);
  setInterval(poll, 30000);
})();
