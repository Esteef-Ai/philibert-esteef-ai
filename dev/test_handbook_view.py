"""Phil's Handbook in Notes (app/nd_notes.py HANDBOOK_*, live/static/notes.js): Philibert's guides listed in
their own folder, opened read-only with their words in braille letters, and never saved, renamed or moved.

Serves app/live/static and /api/notes (the real nd_notes) on a scratch notes folder, in a headless Edge.

    python dev/test_handbook_view.py [screenshot.png]
"""
import base64
import http.server
import json
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
APP = REPO / "app"
STATIC = APP / "live" / "static"
sys.path.insert(0, str(APP))
import nd_notes  # noqa: E402
import nd_guides  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _edge import Edge  # noqa: E402

results = []


def check(label, ok, got=""):
    results.append(bool(ok))
    print(("  PASS  " if ok else "  FAIL  ") + label + ("" if ok else f" - got {got!r}"[:300]))


vault = Path(tempfile.mkdtemp(prefix="handbook_"))
(vault / "Shopping.md").write_text("- milk\n- bread\n", encoding="utf-8")


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0].split("#")[0]
        if path == "/notes":
            return self.send(200, (STATIC / "notes.html").read_bytes(), "text/html")
        if path.startswith("/live/"):
            f = (STATIC / path[len("/live/"):]).resolve()
            if f.is_file() and STATIC.resolve() in f.parents:
                types = {".js": "text/javascript", ".css": "text/css", ".html": "text/html", ".svg": "image/svg+xml"}
                return self.send(200, f.read_bytes(), types.get(f.suffix, "application/octet-stream"))
        self.send(404, b"", "text/plain")

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        out = nd_notes.handle(body, str(vault)) if self.path == "/api/notes" else {"ok": True}
        self.send(200, json.dumps(out).encode(), "application/json")


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_port}"
TREE = "[].map.call(document.querySelectorAll('#tree .row.note'), function(e){return e.dataset.id;})"

br = Edge()
try:
    guides = nd_guides.handbook()
    br.cmd("Page.navigate", url=BASE + "/notes")
    br.wait(f"{TREE}.length > 0", 10)
    br.js("[].forEach.call(document.querySelectorAll('#tree .row.folder.closed'), function(f){f.click();})")
    time.sleep(0.4)
    ids = br.js(TREE) or []
    hb = [i for i in ids if i.startswith("@handbook/")]
    check("Notes lists every guide in the handbook", len(hb) == len(guides) and len(guides) >= 10, (len(hb), len(guides)))
    check("... next to the person's own notes", "Shopping.md" in ids, ids)
    folder = br.js("[].map.call(document.querySelectorAll('#tree .row.folder .lbl'), function(e){return e.textContent;})")
    check("... in a folder called Phil's Handbook", "Phil's Handbook" in (folder or []), folder)
    check("... and its notes can't be dragged", br.js("[].every.call(document.querySelectorAll('#tree .row.note.hb'), function(e){return e.draggable===false;})"))

    br.cmd("Page.navigate", url=BASE + "/notes#" + "%40handbook%2Fphil")
    br.wait("document.getElementById('title').value === 'How Phil works'", 8)
    time.sleep(0.5)
    check("opening one shows its title in plain words", br.js("document.getElementById('title').value") == "How Phil works",
          br.js("document.getElementById('title').value"))
    text = br.js("document.getElementById('preview').textContent") or ""
    check("... and its words in braille letters", sum("⠀" <= c <= "⣿" for c in text) > 500 and "Philibert" not in text, text[:120])
    check("... read only", br.js("document.getElementById('editor').readOnly && document.getElementById('title').readOnly"))
    check("... no writing tools", br.js("getComputedStyle(document.getElementById('tools')).display") == "none")
    check("... no Open in Obsidian", br.js("document.getElementById('btn-obsidian').hidden") is True)
    check("... and it says what it is", "Phil's Handbook" in (br.js("document.getElementById('mtime').textContent") or ""))

    r = nd_notes.handle({"op": "save", "id": "@handbook/phil", "body": "changed"}, str(vault))
    check("the server refuses to save one", r.get("ok") is False and "can't be changed" in r.get("msg", ""), r)
    r = nd_notes.handle({"op": "rename", "id": "Shopping.md", "folder": "Phil's Handbook"}, str(vault))
    check("... or move a note into the handbook", r.get("ok") is False, r)
    check("the guide on the drive is untouched", "Philibert" in (APP / "guides" / "phil.md").read_text(encoding="utf-8"))

    br.cmd("Page.navigate", url=BASE + "/notes#Shopping.md")
    br.wait("document.getElementById('title').value === 'Shopping'", 8)
    time.sleep(0.4)
    check("a note of their own opens normally afterwards",
          not br.js("document.getElementById('editor').readOnly") and "milk" in (br.js("document.getElementById('preview').textContent") or ""))

    if len(sys.argv) > 1:
        br.cmd("Page.navigate", url=BASE + "/notes#" + "%40handbook%2Fband")
        br.wait("document.getElementById('title').value === 'Band Manager'", 8)
        br.js("[].forEach.call(document.querySelectorAll('#tree .row.folder.closed'), function(f){f.click();})")
        time.sleep(0.6)
        Path(sys.argv[1]).write_bytes(base64.b64decode(br.cmd("Page.captureScreenshot", format="png")["data"]))
    check("the page raised no JavaScript errors", not br.errors, br.errors[:3])
finally:
    br.stop()
    srv.shutdown()
    shutil.rmtree(vault, ignore_errors=True)

print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
