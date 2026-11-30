/* Philibert Chat — the one-stop page around Elena Live's board and vault.
 *
 * Unload GPU, the brand spark, the Notes button, the note card (click a star in
 * the vault: its title, and OPEN takes it to the Notes app), and fitting the
 * live board into the small panel under the vault. The chat history is chats.js.
 */
(function () {
  "use strict";

  var toastEl = document.getElementById("toast");
  function toast(msg) {
    toastEl.textContent = msg;
    toastEl.classList.add("on");
    clearTimeout(toast.t);
    toast.t = setTimeout(function () { toastEl.classList.remove("on"); }, 2800);
  }
  window.philToast = toast;
  function stem(id) { return String(id).replace(/\.md$/i, "").split("/").pop(); }

  /* ---------- unload the GPU ---------- */
  var unloadBtn = document.getElementById("btn-unload");
  unloadBtn.addEventListener("click", function () {
    unloadBtn.classList.add("busy");
    unloadBtn.textContent = "UNLOADING…";
    fetch("/api/unload_gpu", { method: "POST", headers: { "Content-Type": "application/json" },
                               body: JSON.stringify({ reason: "the Unload GPU button" }) })
      .then(function (r) { return r.json(); })
      .then(function () { toast("The model is off the graphics card. It loads again on your next message."); })
      .catch(function () { toast("Could not unload the GPU."); })
      .then(function () { unloadBtn.classList.remove("busy"); unloadBtn.textContent = "UNLOAD GPU"; });
  });

  /* ---------- the Notes app, in its own window so the chat keeps going ---------- */
  function openNotesApp(id) {
    window.open("/notes" + (id ? "#" + encodeURIComponent(id) : ""), "philibert-notes", "popup,width=1320,height=880");
  }
  document.getElementById("btn-notes").addEventListener("click", function (ev) { ev.preventDefault(); openNotesApp(); });

  /* ---------- a star clicked in the vault ---------- */
  var card = document.getElementById("vault-card"), cardId = null;
  window.addEventListener("vault-focus", function (ev) {
    if (!ev.detail) { card.classList.remove("on"); return; }
    cardId = ev.detail;
    document.getElementById("vault-card-t").textContent = (window.vizNoteTitle && window.vizNoteTitle(cardId)) || stem(cardId);
    card.classList.add("on");
  });
  document.getElementById("vault-card-open").addEventListener("click", function () { if (cardId) openNotesApp(cardId); });
  document.getElementById("vault-card-x").addEventListener("click", function () { card.classList.remove("on"); });

  /* ---------- the live board, scaled into its panel ---------- */
  var stage = document.getElementById("mini-stage"), board = document.getElementById("board-wrap");
  var miniPanel = document.querySelector("section.mini-board"), expandBtn = document.getElementById("board-expand");
  var BW = 760, BH = 470;
  function fit() {
    var w = stage.clientWidth, h = stage.clientHeight;
    if (!w || !h) return;
    if (miniPanel && miniPanel.classList.contains("expanded")) {
      board.style.width = w + "px";
      board.style.height = h + "px";
      board.style.transform = "none";
      return;
    }
    board.style.width = BW + "px";
    board.style.height = BH + "px";
    var k = Math.min(w / BW, h / BH);
    board.style.transform = "translate(" + ((w - BW * k) / 2) + "px," + ((h - BH * k) / 2) + "px) scale(" + k + ")";
  }
  function setBoardExpanded(on) {
    if (!miniPanel || !expandBtn) return;
    miniPanel.classList.toggle("expanded", !!on);
    expandBtn.setAttribute("aria-pressed", on ? "true" : "false");
    fit();
    requestAnimationFrame(function () { window.dispatchEvent(new Event("resize")); });
  }
  if (expandBtn) expandBtn.addEventListener("click", function () { setBoardExpanded(!miniPanel.classList.contains("expanded")); });
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape" && miniPanel && miniPanel.classList.contains("expanded")) setBoardExpanded(false);
  });
  if (window.ResizeObserver) new ResizeObserver(fit).observe(stage);
  window.addEventListener("resize", fit);
  fit();

  /* ---------- the brand spark follows the task ---------- */
  var spark = document.getElementById("brand-spark");
  var taskEl = document.getElementById("system-task");
  window.addEventListener("viz-state", function (ev) {
    var st = ev.detail || null;
    var kind = (st && st.task && st.task.kind) || "idle";
    if (spark) spark.className = "spark" + (kind === "idle" ? "" : " " + kind);
    if (taskEl) {
      var text;
      if (kind === "idle") {
        text = "idle";
      } else {
        var label = (st && st.task && st.task.label) || kind;
        text = label;
        if (st && st.model && st.model.name) {
          text += " · " + String(st.model.name).split("/").pop();
        }
      }
      taskEl.textContent = text;
      taskEl.title = text;
      taskEl.classList.toggle("busy", kind !== "idle");
    }
  });

  /* ---------- a memory saved: a spark flies from the chat to its note ----------
   * Philibert remembers by itself (remember_after_reply on the server); the person sees it, with no
   * text notice, as a small spark leaving the chat and landing on the new note in the notes map
   * (viz.js sends "phil:memory"). It follows the note as the map settles. Reduced motion: the note
   * just glows where it lands. Several at once leave one after another. */
  (function () {
    var css = document.createElement("style");
    css.textContent =
      ".mem-spark{position:fixed;left:0;top:0;width:9px;height:9px;margin:-4.5px 0 0 -4.5px;border-radius:50%;" +
      "background:#d8c08a;box-shadow:0 0 10px 3px rgba(216,192,138,.55),0 0 2px 1px #f3e6c4;pointer-events:none;" +
      "z-index:60;will-change:transform,opacity}" +
      ".mem-ring{position:fixed;left:0;top:0;width:10px;height:10px;margin:-5px 0 0 -5px;border-radius:50%;" +
      "border:1.5px solid rgba(216,192,138,.8);pointer-events:none;z-index:60;animation:memRing .7s ease-out forwards}" +
      "@keyframes memRing{from{transform:var(--at) scale(.6);opacity:.95}to{transform:var(--at) scale(3.4);opacity:0}}";
    document.head.appendChild(css);
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var queue = 0;

    function from() {
      var f = document.getElementById("chat-frame"), r = f && f.getBoundingClientRect();
      if (!r || !r.width) return null;
      return { x: r.left + r.width / 2, y: r.bottom - Math.min(110, r.height * 0.2) };
    }
    function to(note) {
      var p = window.vizNotePoint && window.vizNotePoint(note);
      if (p) return p;
      var b = document.getElementById("vault-count") || document.getElementById("btn-notes");
      var r = b && b.getBoundingClientRect();
      return r && r.width ? { x: r.left + r.width / 2, y: r.top + r.height / 2 } : null;
    }
    function ring(p) {
      var o = document.createElement("div");
      o.className = "mem-ring";
      o.style.setProperty("--at", "translate(" + p.x + "px," + p.y + "px)");
      o.style.transform = "translate(" + p.x + "px," + p.y + "px)";
      document.body.appendChild(o);
      setTimeout(function () { o.remove(); }, 800);
    }
    function fly(note) {
      var a = from(), b0 = to(note);
      if (!b0) return;
      if (reduce || !a) { ring(b0); return; }
      var s = document.createElement("div");
      s.className = "mem-spark";
      document.body.appendChild(s);
      var t0 = performance.now(), dur = 1150;
      (function step(now) {
        var t = Math.min(1, (now - t0) / dur), e = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
        var b = to(note) || b0;                                    // the note drifts as the map settles
        var cx = (a.x + b.x) / 2, cy = Math.min(a.y, b.y) - Math.max(60, Math.abs(b.x - a.x) * 0.35);
        var u = 1 - e, x = u * u * a.x + 2 * u * e * cx + e * e * b.x, y = u * u * a.y + 2 * u * e * cy + e * e * b.y;
        s.style.transform = "translate(" + x + "px," + y + "px) scale(" + (1 - 0.35 * e) + ")";
        s.style.opacity = String(t < 0.1 ? t * 10 : 1);
        if (t < 1) { requestAnimationFrame(step); return; }
        s.remove();
        ring(b);
      })(t0);
    }
    window.addEventListener("phil:memory", function (ev) {
      var note = ev.detail && ev.detail.note;
      if (!note) return;
      var wait = 220 * queue++;
      setTimeout(function () { queue = Math.max(0, queue - 1); fly(note); }, wait);
    });
  })();
})();
