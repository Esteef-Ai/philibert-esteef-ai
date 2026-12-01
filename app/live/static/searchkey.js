/* Control Panel > You: link a Tavily key so Phil can search the whole web (POST /api/websearch, nd_websearch.py).
   Kept out of desktop.js on purpose: it adds itself under the Internet switch whenever the You tab is drawn.
   The key is typed by the person, sent once to the computer's own Philibert, and never shown back. */
(function () {
  if (window.PhilSearchKey) return;
  var state = null;

  function esc(t) {
    return String(t == null ? "" : t).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function post(body) {
    return fetch("/api/websearch", { method: "POST", headers: { "Content-Type": "application/json" },
                                     body: JSON.stringify(body) }).then(function (r) { return r.json(); });
  }

  function html(msg, bad) {
    var s = state || {};
    var note = msg ? '<div class="field" style="margin-top:-4px;color:' + (bad ? "#a00" : "inherit") + '">' + esc(msg) + "</div>" : "";
    if (s.linked) {
      return '<div class="field"><b>Web search:</b> linked to Tavily (' + esc(s.hint) + ') ' +
        '<button class="btn" data-sk="unlink">Unlink</button></div>' +
        '<div class="field" style="margin-top:-4px">Phil searches the whole web with your own Tavily key. ' +
        "Each search uses one of your Tavily searches.</div>" + note;
    }
    return '<div class="field"><b>Web search:</b> free sources only</div>' +
      '<div class="field" style="margin-top:-4px">Phil looks up weather, exchange rates, software versions, news and ' +
      "encyclopedia facts for free. For shop hours, prices and the like, it opens a search in your browser.</div>" +
      '<div class="field" style="margin-top:-4px">To let Phil search the whole web itself, make a free key at ' +
      "tavily.com (1,000 searches a month, no card) and paste it here:</div>" +
      '<div class="field"><input type="password" data-sk="key" placeholder="tvly-..." autocomplete="off" ' +
      'spellcheck="false" style="width:190px"> <button class="btn" data-sk="link">Link</button></div>' + note;
  }

  function draw(box, msg, bad) {
    box.innerHTML = html(msg, bad);
    var link = box.querySelector('[data-sk="link"]'), un = box.querySelector('[data-sk="unlink"]');
    var input = box.querySelector('[data-sk="key"]');
    if (link) {
      var go = function () {
        var key = (input.value || "").trim();
        if (!key) return;
        link.disabled = true;
        draw(box, "Checking the key with Tavily...");
        post({ op: "link", key: key }).then(function (r) {
          if (r.ok) { state = r; draw(box, "Linked. Phil can now search the whole web."); }
          else draw(box, r.msg || "That didn't work.", true);
        }).catch(function () { draw(box, "Couldn't reach Philibert.", true); });
      };
      link.onclick = go;
      input.onkeydown = function (e) { if (e.key === "Enter") go(); };
    }
    if (un) {
      un.onclick = function () {
        post({ op: "unlink" }).then(function (r) { state = r; draw(box, "Unlinked. Back to the free sources."); });
      };
    }
  }

  function place() {
    var sw = document.querySelector('input[data-you="online"]');
    if (!sw) return;
    var field = sw.closest(".field");
    var help = field && field.nextElementSibling;
    var after = help || field;
    if (!after || (after.nextElementSibling && after.nextElementSibling.classList.contains("phil-searchkey"))) return;
    var box = document.createElement("div");
    box.className = "phil-searchkey";
    after.parentNode.insertBefore(box, after.nextSibling);
    if (state) draw(box);
    else {
      box.innerHTML = '<div class="field">Web search: ...</div>';
      post({ op: "status" }).then(function (r) { state = r; draw(box); })
        .catch(function () { box.innerHTML = ""; });
    }
  }

  window.PhilSearchKey = { place: place };
  // the You tab is drawn later and redrawn on every tab switch: watch for it, and look once now
  new MutationObserver(function () { place(); }).observe(document.documentElement, { childList: true, subtree: true });
  place();
})();
