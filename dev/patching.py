"""Counted edits and repo-owned files, shared by Philibert's build (sync_app.py) and Philibert Code's
(sync_code.py). ND3 is the developer's own copy and is never edited for packaging: what only the
Philibert family needs is either a file owned by this repo (shared/) or an edit applied to the COPY.

A rule is (file, regex, replacement, expected hits). Rules are applied to LF text; a file keeps its
own line endings. A wrong hit count is reported, never half-applied, so a change in ND3 that moves an
anchor stops the build loudly.
"""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
L = re.escape

# Repo-owned files copied into BOTH apps: {source in this repo: path in the app}
SHARED = {
    "shared/nd_chatref.py": "nd_chatref.py",
    "shared/chatref.js": "live/static/chatref.js",
    "shared/nd_codelaunch.py": "nd_codelaunch.py",
    "shared/philibert-code.svg": "live/static/desktop/philibert-code.svg",
    "shared/nd_feedback_replies.py": "nd_feedback_replies.py",       # used only where FEEDBACK_REPLIES hooks it in
    "shared/feedback_replies.js": "live/static/feedback_replies.js",
    "shared/nd_desktop_trash.py": "nd_desktop_trash.py",             # used only where DESKTOP_TRASH hooks it in
    "shared/nd_imagegen_engine.py": "nd_imagegen_engine.py",         # used only where IMAGEGEN_ENGINE hooks it in
    "shared/images_engine.js": "live/static/images_engine.js",
    "shared/nd_phone_help.py": "nd_phone_help.py",                   # used only where PHONE_HELP hooks it in
}

# Phase 3 (dev/PHILIBERT_CODE.md): reference a chat from the other app. Both apps.
_CHATREF_ROUTE = (
    '        if path == "/api/chatref":\n'
    "            # Philibert <-> Philibert Code: the OTHER app's chats, read-only (shared/nd_chatref.py)\n"
    '            _origin = self.headers.get("Origin")\n'
    '            if _origin and urllib.parse.urlparse(_origin).netloc != self.headers.get("Host"):\n'
    '                self.send_json({"ok": False, "msg": "refused: another site"}, 403)\n'
    "                return\n"
    "            import nd_chatref\n"
    '            self.send_json(nd_chatref.handle(body, "philibert" if PORTABLE else "code", _drive_root()))\n'
    "            return\n")
_SCRIPT = ('<script src="/live/chatref.js"></script>\n'
           "<script>ChatRef.attach(document.getElementById('{btn}'), document.getElementById('{ta}'));</script>\n"
           "</body>")
CHATREF_BOTH = [
    ("NeuralDock_launcher.py", L('        if path in ("/api/notes", "/api/chats",'),
     _CHATREF_ROUTE + '        if path in ("/api/notes", "/api/chats",', 1),
    # Philibert's chat (and the chat page Philibert Code also ships): a button beside the message box
    ("elena_ui.html", L('    <textarea id="ta" rows="1"'),
     '    <button id="refbtn" class="icon" type="button" hidden title="Reference a chat from the other app"\n'
     '            aria-label="Reference a chat">&#8644;</button>\n'
     '    <textarea id="ta" rows="1"', 1),
    ("elena_ui.html", L("</body>"), _SCRIPT.format(btn="refbtn", ta="ta"), 1),
]
# Philibert Code's main window: a button on the chat toolbar, beside its own tab REF picker
CHATREF_CODE = [
    ("NeuralDock_ui.html", L('    <div style="flex:1"></div>\n    <span style="font-size:9px;color:var(--muted)">REF:</span>'),
     '    <button class="chat-act-btn" id="chatref-btn" hidden>&#8644; PHILIBERT CHAT</button>\n'
     '    <div style="flex:1"></div>\n    <span style="font-size:9px;color:var(--muted)">REF:</span>', 1),
    ("NeuralDock_ui.html", L("</body>"), _SCRIPT.format(btn="chatref-btn", ta="ui"), 1),
]


# Philibert Code's agent autonomy, chosen on the workspace bar (it was only a config-file key).
# "ask": every write and command asks; "trusted": file writes and tests run without asking, and /code
# jobs may run commands (OpenCode cannot ask mid-run); "autonomous": nothing asks except the hard
# blacklist, which refuses at every level. Applied AFTER CHATREF_BOTH (it reuses that anchor).
AUTONOMY_LEVELS = ("ask", "trusted", "autonomous")
_AUTONOMY_ROUTE = (
    '        if path == "/api/autonomy":\n'
    "            # Philibert Code: read or choose the agent autonomy (dev/patching.py AUTONOMY_CODE)\n"
    '            _origin = self.headers.get("Origin")\n'
    '            if _origin and urllib.parse.urlparse(_origin).netloc != self.headers.get("Host"):\n'
    '                self.send_json({"ok": False, "msg": "refused: another site"}, 403)\n'
    "                return\n"
    '            _lvl = str(body.get("level") or "").lower()\n'
    "            if _lvl:\n"
    f"                if _lvl not in {AUTONOMY_LEVELS!r}:\n"
    '                    self.send_json({"ok": False, "msg": "unknown level"}, 400)\n'
    "                    return\n"
    '                _config["agent_autonomy"] = _lvl\n'
    '                _config["agent_autonomy_chosen"] = True\n'
    "                save_config()\n"
    '                log(f"Agent autonomy set to {_lvl}", "info")\n'
    '            _cur = str(_config.get("agent_autonomy", "ask")).lower()\n'
    '            self.send_json({"ok": True, "level": "autonomous" if _cur == "auto" else _cur})\n'
    "            return\n")
_AUTONOMY_UI = (
    '    <span style="color:var(--muted);font-size:9px;letter-spacing:1px;margin-left:6px">AUTONOMY:</span>\n'
    '    <select id="autonomy-sel" class="ctrl-num" style="color:var(--text);font-size:9px;padding:1px 4px"\n'
    '            title="Ask: every change and command asks first.&#10;Trusted: file writes and tests run without asking;'
    ' /code jobs may run commands (needed to run the tests).&#10;Autonomous: nothing asks (destructive commands are'
    ' still refused).">\n'
    '      <option value="ask">ASK</option><option value="trusted">TRUSTED</option>'
    '<option value="autonomous">AUTONOMOUS</option>\n'
    "    </select>\n"
    '  </div>\n  <div id="project-bar">')
_AUTONOMY_JS = (
    "<script>/* Philibert Code: agent autonomy on the workspace bar (dev/patching.py AUTONOMY_CODE) */\n"
    "(function(){\n"
    "  var sel=document.getElementById('autonomy-sel'); if(!sel) return;\n"
    "  function show(l){ sel.value=l; sel.style.color=l==='ask'?'var(--text)':(l==='trusted'?'var(--amber,#fb0)':'var(--red)'); }\n"
    "  api('/api/autonomy',{}).then(function(r){ if(r&&r.ok) show(r.level); }).catch(function(){});\n"
    "  sel.addEventListener('change',function(){\n"
    "    var l=sel.value;\n"
    "    if(l==='autonomous'&&!confirm('Autonomous: the agent runs every command without asking. Continue?')){\n"
    "      api('/api/autonomy',{}).then(function(r){ if(r&&r.ok) show(r.level); }); return; }\n"
    "    api('/api/autonomy',{level:l}).then(function(r){ if(r&&r.ok) show(r.level); else alert((r&&r.msg)||'Not saved'); })\n"
    "      .catch(function(e){ alert('Not saved: '+e.message); });\n"
    "  });\n"
    "})();</script>\n</body>")
AUTONOMY_CODE = [
    ("NeuralDock_launcher.py", L('        if path in ("/api/notes", "/api/chats",'),
     _AUTONOMY_ROUTE + '        if path in ("/api/notes", "/api/chats",', 1),
    ("NeuralDock_ui.html", L('  </div>\n  <div id="project-bar">'), _AUTONOMY_UI, 1),
    ("NeuralDock_ui.html", L("</body>"), _AUTONOMY_JS, 1),
]


# Phase 5: Philibert's retro desktop shows a Philibert Code icon when Philibert Code is installed in this
# Philibert; opening it starts it, or opens a window on it if it is running (shared/nd_codelaunch.py).
# Philibert's app only.
CODEICON_APP = [
    ("NeuralDock_launcher.py", L('            if path == "/api/desktop":\n                if body.get("op") == "you":'),
     '            if path == "/api/desktop":\n'
     '                if body.get("op") in ("code_status", "open_code"):   # Philibert Code (shared/nd_codelaunch.py)\n'
     "                    import nd_codelaunch\n"
     '                    if body["op"] == "code_status":\n'
     '                        self.send_json({"ok": True, **nd_codelaunch.status(_drive_root())})\n'
     "                        return\n"
     "                    r = nd_codelaunch.open_code(_drive_root())\n"
     '                    if r.get("url"):          # already running: a window on it, in this drive\'s browser\n'
     "                        try:\n"
     "                            if portable_browser():\n"
     '                                subprocess.Popen(_portable_browser_args(r["url"])[2])\n'
     "                            else:\n"
     '                                webbrowser.open(r["url"])\n'
     "                        except Exception as e:\n"
     '                            r = {"ok": False, "msg": f"Could not open its window: {e}"}\n'
     "                    self.send_json(r)\n"
     "                    return\n"
     '                if body.get("op") == "you":', 1),
    ("live/static/desktop/desktop.js",
     L('    var sh = THEMES[st.settings.theme] ? THEMES[st.settings.theme].shell : "taskbar";\n    if (sh === "phone" || sh === "c64")'),
     '    if (st.code) list.push({ id: "code", name: "Philibert Code", icon: "app", img: "/live/desktop/philibert-code.svg",\n'
     "                             action: openCode });\n"
     '    var sh = THEMES[st.settings.theme] ? THEMES[st.settings.theme].shell : "taskbar";\n    if (sh === "phone" || sh === "c64")', 1),
    ("live/static/desktop/desktop.js", L("  window.PhilDesktop = { open: open, close: close, msgbox: msgbox, startSaver: startSaver };"),
     "  /* Philibert Code, an add-on (open_code: shared/nd_codelaunch.py): its icon shows only when it is installed */\n"
     "  function openCode() {\n"
     '    notify("Philibert Code", "Opening Philibert Code - its own window appears in a moment.");\n'
     '    api("/api/desktop", { op: "open_code" }).then(function (r) {\n'
     '      if (!r || !r.ok) msgbox("Philibert Code", (r && r.msg) || "Philibert Code did not open.", "error");\n'
     '    }).catch(function () { msgbox("Philibert Code", "Philibert Code did not open.", "error"); });\n'
     "  }\n"
     '  api("/api/desktop", { op: "code_status" }).then(function (r) {\n'
     "    if (r && r.installed && !st.code) { st.code = true; renderIcons(); }\n"
     "  }).catch(function () {});\n"
     "  window.PhilDesktop = { open: open, close: close, msgbox: msgbox, startSaver: startSaver };", 1),
]


def _shared_lf(name):
    return (REPO / "shared" / name).read_text(encoding="utf-8").replace("\r\n", "\n")


# Philibert's desktop: remove icons (right-click, Delete, drag onto the Trash) and select several with a box.
# The new handlers (shared/desktop_remove.js) replace ND3's exact icon handlers (shared/desktop_remove.was.js);
# any change to those lines in ND3 stops the build so the two can be merged by hand. Philibert's app only.
DESKTOP_REMOVE = [
    ("live/static/desktop/desktop.js", L(_shared_lf("desktop_remove.was.js")), _shared_lf("desktop_remove.js"), 1),
]
# Feedback Shooter replies: the maker's answers on a sent message come back into the app (shared/nd_feedback_replies.py,
# shared/feedback_replies.js), with a badge and a pop-up on the desktop, and the person can answer. Philibert's app only.
# Each file has its own marker word, so each is edited once.
_FB_DESKTOP = (
    "  /* Feedback Shooter: the maker's replies (shared/nd_feedback_replies.py). The drive asks GitHub at most every\n"
    "     20 minutes; a badge on the icon counts unread replies, and each new one pops up once. */\n"
    "  function feedbackNews() {\n"
    '    if (!has("feedback")) return;\n'
    '    api("/api/feedback", { op: "check_replies" }).then(function (d) {\n'
    "      if (!d || !d.ok) return;\n"
    "      var ic = iconsEl.querySelector('[data-id=\"feedback\"] .img');\n"
    "      if (ic) {\n"
    '        var b = ic.querySelector(".badge");\n'
    "        if (!d.unread) { if (b) b.remove(); }\n"
    '        else { if (!b) { b = document.createElement("span"); b.className = "badge"; ic.appendChild(b); } b.textContent = d.unread > 9 ? "9+" : d.unread; }\n'
    "      }\n"
    "      var fresh = d.new || [];\n"
    "      if (!fresh.length) return;\n"
    "      var last = fresh[fresh.length - 1];\n"
    '      notify("Feedback Shooter", fresh.length === 1 ? (last.by || "The maker") + " replied to \\u201c" + last.title + "\\u201d"\n'
    '                                                   : fresh.length + " new replies to your feedback", function () { open("feedback"); });\n'
    "    }).catch(function () {});\n"
    "  }\n"
    "  setInterval(feedbackNews, 60000);\n"
    "  setTimeout(feedbackNews, 12000);\n"
    '  window.addEventListener("message", function (ev) {       // the Feedback Shooter page: "I\'ve shown the replies"\n'
    '    if (ev.origin === location.origin && ev.data === "feedback-seen") feedbackNews();\n'
    "  });\n"
)
FEEDBACK_REPLIES_PY = [
    ("nd_feedback.py", L('    body = body or {}\n    op = body.get("op", "")\n    try:\n        if op == "status":'),
     '    body = body or {}\n    op = body.get("op", "")\n'
     '    if op in ("check_replies", "seen", "answer"):           # Philibert: replies (shared/nd_feedback_replies.py)\n'
     "        import nd_feedback_replies\n"
     "        return nd_feedback_replies.handle(op, body, data_dir, online)\n"
     '    try:\n        if op == "status":', 1),
    ("nd_feedback.py", L('number=d.get("number"), url=d.get("url"),\n                            by="", via="relay", error="")'),
     'number=d.get("number"), url=d.get("url"),\n                            by="", via="relay", error="",\n'
     '                            reply_key=d.get("key", ""))     # lets the person answer through the relay (nd_feedback_replies)', 1),
]
FEEDBACK_REPLIES_JS = [
    ("live/static/feedback.js", L("      }).join(\"\") || '<p class=\"empty\">Nothing sent yet.</p>';"),
     "      }).map(function (h, n) { return window.PhilFeedbackThread ? h + window.PhilFeedbackThread(items[n]) : h; })\n"
     "        .join(\"\") || '<p class=\"empty\">Nothing sent yet.</p>';", 1),
    ("live/static/feedback.js", L('    if (st.online) api("refresh").then(list);'),
     '    if (st.online) api("refresh").then(function () { return api("check_replies", { force: true }); }).then(list);', 1),
    ("live/static/feedback.js", L('  status().then(function () {\n    api("system")'),
     '  window.PhilFeedbackList = list;\n  status().then(function () {\n    api("system")', 1),
]
FEEDBACK_REPLIES_HTML = [
    ("live/static/feedback.html", L('<script src="/live/feedback.js"></script>'),
     '<script src="/live/feedback.js"></script>\n<script src="/live/feedback_replies.js"></script>', 1),
    ("live/static/feedback.html", L("where you can follow the answer."),
     "and the maker's answers come back here, with a pop-up on the desktop.", 1),
]
FEEDBACK_REPLIES_DESKTOP = [
    ("live/static/desktop/desktop.js", L("  setInterval(boardNews, 60000);\n  setTimeout(boardNews, 8000);\n"),
     "  setInterval(boardNews, 60000);\n  setTimeout(boardNews, 8000);\n" + _FB_DESKTOP, 1),
]
# Apps taken off the desktop show in the Trash, with Put back and Delete forever (shared/nd_desktop_trash.py). The
# new Trash code (shared/desktop_trash.js) replaces ND3's exact Trash code (shared/desktop_trash.was.js). Philibert only.
DESKTOP_TRASH_PY = [
    ("nd_retro_desktop.py", L('    if op == "shutdown":\n        if shutdown is None:'),
     '    if op in ("app_trash_list", "app_restore", "app_purge"):   # Philibert: removed apps in the Trash (shared/nd_desktop_trash.py)\n'
     "        import nd_desktop_trash\n"
     "        return nd_desktop_trash.handle(op, body, apps_dir)\n"
     '    if op == "shutdown":\n        if shutdown is None:', 1),
]
DESKTOP_TRASH_JS = [
    ("live/static/desktop/desktop.js", L(_shared_lf("desktop_trash.was.js")), _shared_lf("desktop_trash.js"), 1),
]
# Folders on Philibert's desktop (shared/desktop_folders.js): folder icons that open a window of apps, three to start
# with, New Folder / Rename / Change icon / Delete, apps moved by drag or Move to folder. The desktop shows deskApps()
# (apps not in a folder, plus the folders); appById and iconHtml learn about folders. The drag and menu hooks are in
# shared/desktop_remove.js. Philibert's app only.
DESKTOP_FOLDERS = [
    ("live/static/desktop/desktop.js",
     L("  function appById(id) { return allApps().find(function (a) { return a.id === id; }); }"),
     "  function appById(id) { return allApps().concat(folderApps()).find(function (a) { return a.id === id; }); }", 1),
    ("live/static/desktop/desktop.js", L("  function iconHtml(app, size) {\n"),
     "  function iconHtml(app, size) {\n    if (app.folder) return folderIcon(app.folder, size);\n", 1),
    ("live/static/desktop/desktop.js", L("    iconsEl.innerHTML = allApps().map(function (a, i) {"),
     "    iconsEl.innerHTML = deskApps().map(function (a, i) {", 1),
    ("live/static/desktop/desktop.js",
     L("  window.PhilDesktop = { open: open, close: close, msgbox: msgbox, startSaver: startSaver };"),
     _shared_lf("desktop_folders.js") +
     "  window.PhilDesktop = { open: open, close: close, msgbox: msgbox, startSaver: startSaver };", 1),
]
# The picture engine (shared/nd_imagegen_engine.py, shared/images_engine.js): ComfyUI's own reason when it turns a
# picture down (was "HTTP Error 400: Bad Request"), one picture at a time, STOP / UNLOAD / TURN OFF and the engine's
# state in the Image Generation header; a fixed seed is no longer remembered between sessions and a second window no
# longer writes its old settings over the new ones. Philibert's app only.
_ENGINE_HOOK = "    import nd_imagegen_engine                   # Philibert: dev/patching.py IMAGEGEN_ENGINE\n"
IMAGEGEN_ENGINE_PY = [
    ("nd_imagegen.py", L("def _call(path, payload=None):\n"),
     "def _call(path, payload=None):\n" + _ENGINE_HOOK + "    return nd_imagegen_engine.call(path, payload)\n\n\n"
     "def _call_nd(path, payload=None):\n", 1),
    ("nd_imagegen.py", L("def _run_prompt(wf, timeout):\n"),
     "def _run_prompt(wf, timeout):\n" + _ENGINE_HOOK + "    return nd_imagegen_engine.run_prompt(wf, timeout)\n\n\n"
     "def _run_prompt_nd(wf, timeout):\n", 1),
    ("nd_imagegen.py", L("def start(root, free_gpu=None, timeout=600):\n"),
     "def start(root, free_gpu=None, timeout=600):\n" + _ENGINE_HOOK + "    nd_imagegen_engine.seen_root(root)\n", 1),
    ("nd_imagegen.py", L('        if op == "status":\n            return status(root)\n'),
     '        if op in ("engine", "halt", "unload", "engine_stop"):\n'
     "            import nd_imagegen_engine           # Philibert: watch and stop the engine (dev/patching.py IMAGEGEN_ENGINE)\n"
     "            return nd_imagegen_engine.handle(op, body, root)\n"
     '        if op == "status":\n            return status(root)\n', 1),
]
IMAGEGEN_ENGINE_HTML = [
    ("live/static/images.html", L('<script src="/live/images.js"></script>'),
     '<script src="/live/images.js"></script>\n<script src="/live/images_engine.js"></script>', 1),
]
IMAGEGEN_ENGINE_JS = [
    ("live/static/images.js",
     L('  try { Object.assign(form, JSON.parse(localStorage.getItem("img.form") || "{}")); } catch (e) { /* private */ }\n'
       '  function keep() { try { localStorage.setItem("img.form", JSON.stringify(form)); } catch (e) { /* private */ } }\n'),
     '  try { Object.assign(form, JSON.parse(localStorage.getItem("img.form") || "{}")); } catch (e) { /* private */ }\n'
     "  /* Philibert (dev/patching.py IMAGEGEN_ENGINE, PhilSeed): a fixed seed (USE THIS PROMPT AGAIN sets one) lasts for\n"
     "     this window only - remembered, every later picture with new words came out like the old one, as if its style\n"
     "     stuck. And a second Image Generation window takes up the settings chosen in this one instead of writing its\n"
     "     own old ones over them at its next keystroke. */\n"
     '  form.seed = "";\n'
     '  function keep() { try { localStorage.setItem("img.form", JSON.stringify(Object.assign({}, form, { seed: "" }))); } catch (e) { /* private */ } }\n'
     '  addEventListener("storage", function (ev) {\n'
     '    if (ev.key !== "img.form" || !ev.newValue) return;\n'
     "    try { var o = JSON.parse(ev.newValue); delete o.seed; Object.assign(form, o); } catch (e) { return; }\n"
     '    if (tab === "create" && !busy && st && st.installed && document.getElementById("f-model")) createView();\n'
     "  });\n", 1),
    ("live/static/images.js", L("'<button class=\"btn primary go\" id=\"make\"'"),
     "(form.seed ? '<p class=\"tip\" id=\"seed-note\" style=\"color:var(--amber)\">Seed ' + esc(form.seed) + ' is fixed, so new pictures ' +\n"
     "        'come out like the one it came from. <a href=\"#\" id=\"seed-clear\" style=\"color:var(--cyan)\">Random again</a></p>' : \"\") +\n"
     "      '<button class=\"btn primary go\" id=\"make\"'", 1),
    ("live/static/images.js", L('    $("make").addEventListener("click", function () { make(); });\n'),
     '    $("make").addEventListener("click", function () { make(); });\n'
     '    if ($("seed-clear")) $("seed-clear").addEventListener("click", function (ev) { ev.preventDefault(); form.seed = ""; createView(); });\n', 1),
]
# The phone chat when it does not open: the relay's refusals were empty pages (a phone shows a blank screen), so a
# browser now gets a page saying why (shared/nd_phone_help.py), and the Models panel lists what to check. Philibert only.
PHONE_HELP_PY = [
    ("nd_modelshare.py", L("    def _refuse(self, code=404):\n"),
     "    def _refuse(self, code=404):\n"
     "        import nd_phone_help                    # Philibert: a browser gets a page saying why (dev/patching.py PHONE_HELP)\n"
     "        if nd_phone_help.send(self, code):\n"
     "            return\n", 1),
]
_PHONE_TIPS = (
    "        // Philibert (dev/patching.py PHONE_HELP, phone-help): what to check when the phone shows nothing\n"
    "        (s.phone ? '<details class=\"phone-help\" style=\"margin-top:8px\"><summary style=\"cursor:pointer\">THE PHONE DOES NOT OPEN IT?</summary>' +\n"
    "          '<ol style=\"margin:8px 0 0;padding-left:20px;line-height:1.5\">' +\n"
    "          '<li><b>Try it on this computer first:</b> <a href=\"' + esc(s.phone_address) + '\" target=\"_blank\" rel=\"noreferrer\">open the phone address here</a>. ' +\n"
    "          'If the chat opens, this computer is fine and the phone is the place to look.</li>' +\n"
    "          '<li><b>Tailscale on the phone:</b> in the Tailscale app the switch at the top is on and it says Connected, signed in to the ' +\n"
    "          'same account as this computer. Someone on their own account: share this computer with them in the Tailscale admin page ' +\n"
    "          '(Machines &gt; this computer &gt; Share).</li>' +\n"
    "          '<li><b>Open it in Safari or Chrome</b>, not in a chat or mail app\\'s own browser: press and hold the link, then Open in Safari.</li>' +\n"
    "          '<li><b>Send the whole address</b>: it ends in <code>/phone/</code>, and some apps cut long links. A page saying the address ' +\n"
    "          'does not work any more means it is old or cut short: COPY it again. NEW ADDRESS makes every older address stop working.</li>' +\n"
    "          '<li><b>Another VPN or an ad blocker</b> on the phone can keep Tailscale off: turn it off and try again.</li>' +\n"
    "          '<li><b>Safari says it cannot connect:</b> the phone did not reach this computer. Philibert must be running here, and the ' +\n"
    "          'Windows firewall must let it in (HOW TO SET IT UP has the command).</li></ol></details>' : \"\");\n")
PHONE_HELP_JS = [
    ("live/static/modelmgr.js", L(''': '<button class="btn" id="ph-on">OPEN A PHONE CHAT</button>') + "</div>";''') + r"\n",
     ''': '<button class="btn" id="ph-on">OPEN A PHONE CHAT</button>') + "</div>" +\n''' + _PHONE_TIPS, 1),
]
# sync_app.addons(): each rule set and the word that marks a file it has already edited
APP_ADDONS = [(CHATREF_BOTH, "chatref"), (CODEICON_APP, "nd_codelaunch|openCode"), (DESKTOP_REMOVE, "removeIcons"),
              (FEEDBACK_REPLIES_PY, "nd_feedback_replies"), (FEEDBACK_REPLIES_JS, "PhilFeedback"),
              (FEEDBACK_REPLIES_HTML, "feedback_replies"), (FEEDBACK_REPLIES_DESKTOP, "feedbackNews"),
              (DESKTOP_TRASH_PY, "nd_desktop_trash"), (DESKTOP_TRASH_JS, "app_trash_list"), (DESKTOP_FOLDERS, "function deskApps"),
              (IMAGEGEN_ENGINE_PY, "nd_imagegen_engine"), (IMAGEGEN_ENGINE_HTML, "images_engine"),
              (IMAGEGEN_ENGINE_JS, "PhilSeed"), (PHONE_HELP_PY, "nd_phone_help"), (PHONE_HELP_JS, "phone-help")]


def apply(texts, rules):
    """Apply rules to {rel: LF text} in place. -> problems (a missing file or a wrong count is one)."""
    problems = []
    for rel, pat, new, want in rules:
        if rel not in texts:
            problems.append(f"edit: {rel} is not in the build")
            continue
        text, n = re.subn(pat, lambda _m: new, texts[rel])
        if n != want:
            problems.append(f"edit: {rel}: expected {want} hit(s) of {pat[:70]!r}, found {n} - "
                            f"look at what changed in ND3 and update the rule")
            continue
        texts[rel] = text
    return problems


def shared_files():
    """{app path: text} of the repo-owned files."""
    return {dst: (REPO / src).read_text(encoding="utf-8") for src, dst in SHARED.items()}
