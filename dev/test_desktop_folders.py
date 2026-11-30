"""Philibert's desktop folders (dev/patching.py DESKTOP_FOLDERS, shared/desktop_folders.js).

Serves app/live/static with the real desktop backend (app/nd_retro_desktop.py) on a scratch drive and drives a
headless Edge with real mouse and key events: the three starting folders, opening one, dragging an app onto a
folder and into a folder window, dragging one out onto the desktop, Move to folder, New Folder, Rename,
Change icon, and Delete (the apps come back). Everything is checked in desktop.json as well as on screen.

    python dev/test_desktop_folders.py [screenshot.png]
"""
import base64
import http.server
import json
import os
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
import nd_retro_desktop as rd  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _edge import Edge  # noqa: E402

results = []


def check(label, ok, got=""):
    results.append(bool(ok))
    print(("  PASS  " if ok else "  FAIL  ") + label + ("" if ok else f" - got {got!r}"[:400]))


drive = Path(tempfile.mkdtemp(prefix="desk_folders_"))
data, apps_dir = drive / "data", drive / "Apps"
apps_dir.mkdir(parents=True)
rd.save_settings(data, {"theme": os.environ.get("DESK_THEME", "win95"), "boot": False, "sounds": False, "screensaver": False})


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
        path = self.path.split("?")[0]
        if path.startswith("/live/"):
            f = (STATIC / path[len("/live/"):]).resolve()
            if f.is_file() and STATIC.resolve() in f.parents:
                types = {".js": "text/javascript", ".css": "text/css", ".html": "text/html", ".svg": "image/svg+xml"}
                return self.send(200, f.read_bytes(), types.get(f.suffix, "application/octet-stream"))
        self.send(404, b"", "text/plain")

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        out = rd.handle(body, data, apps_dir) if self.path == "/api/desktop" else {"ok": True}
        self.send(200, json.dumps(out).encode(), "application/json")


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_port}/live/desktop.html"

ICONS = "[].map.call(document.querySelectorAll('#icons .dicon'), function(e){return e.dataset.id;})"
MENU = ("(function(){var f=document.getElementById('flyout'); if(!f||f.hidden) return null; return [].map.call(f.querySelectorAll('.mi'),"
        " function(e){return {t:e.textContent, off:e.classList.contains('off')};});})()")


def win_apps(fid):
    return f"[].map.call(document.querySelectorAll('.win[data-id=\"folder:{fid}\"] .ficon'), function(e){{return e.dataset.id;}})"


def centre(br, sel):
    return br.js(f"(function(){{var e=document.querySelector({json.dumps(sel)}); if(!e) return null; var q=e.getBoundingClientRect();"
                 "return [q.left+q.width/2, q.top+q.height/2];})()")


def icon(br, aid):
    return centre(br, f'#icons .dicon[data-id="{aid}"] .img')


def menu_item(br, text):
    return br.js("(function(t){var m=[].find.call(document.querySelectorAll('#flyout .mi'),"
                 " function(e){return e.textContent.indexOf(t)===0;}); if(!m||m.classList.contains('off')) return false;"
                 " m.click(); return true;})(" + json.dumps(text) + ")")


def folders():
    return {f["id"]: f for f in (rd.settings(data).get("folders") or [])}


def dbl(br, x, y):
    for n in (1, 2):
        br.cmd("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", buttons=1, clickCount=n)
        br.cmd("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", buttons=0, clickCount=n)
    time.sleep(0.5)


def type_name(br, text):
    br.js("(function(){var i=document.querySelector('[data-name]'); i.focus(); i.select();})()")
    br.cmd("Input.insertText", text=text)
    br.key("Enter", 13)
    time.sleep(0.5)


br = Edge()
try:
    br.cmd("Page.navigate", url=URL)
    ok = br.wait(f"{ICONS}.length > 5 && document.getElementById('boot').hidden !== false", 15)
    time.sleep(1)
    start = br.js(ICONS) or []
    f = folders()
    check("the three starting folders are made and saved", list(f) == ["utilities", "band", "misc"], list(f))
    check("... Utilities holds Notes, Models, Feedback Shooter, Philibert Code, SpaceMap, Android Bully, Files, Retro Vault",
          f.get("utilities", {}).get("apps") == ["notes", "models", "feedback", "code", "spacemap", "tubeloader", "files", "vault"],
          f.get("utilities"))
    check("... with the Control Panel picture on it", f.get("utilities", {}).get("emblem") == "control", f.get("utilities"))
    check("... Band Manager holds the Band Manager, TabCrafter, Group Board",
          f.get("band", {}).get("apps") == ["band", "guitartab", "board"], f.get("band"))
    check("... Misc Apps holds Yes Chef!, Yo Teach and Boof Launcher", f.get("misc", {}).get("apps") == ["yeschef", "yoteach", "boof"],
          f.get("misc"))
    want = ["trash", "chat", "images", "store", "folder:utilities", "folder:band", "folder:misc", "control"]
    shown = [i for i in start if i in want]
    check("the desktop, top to bottom: Trash, Chat, (Image Generation), App Store, the folders, Control Panel",
          shown == [i for i in want if i in shown] and start[:2] == ["trash", "chat"], start)
    check("the desktop shows the folders, not the apps in them",
          {"folder:utilities", "folder:band", "folder:misc"} <= set(start) and not {"notes", "band", "yeschef"} & set(start), start)
    labels = br.js("[].map.call(document.querySelectorAll('#icons .dicon[data-id^=\"folder:\"] .lbl'), function(e){return e.textContent;})")
    check("... named Utilities, Band Manager, Misc Apps", labels == ["Utilities", "Band Manager", "Misc Apps"], labels)

    # open a folder
    dbl(br, *icon(br, "folder:misc"))
    check("double-click a folder opens its window", br.wait(f"{win_apps('misc')}.length", 4) and br.js(win_apps("misc")) == ["yeschef", "yoteach", "boof"],
          br.js(win_apps("misc")))
    title = br.js("(document.querySelector('.win[data-id=\"folder:misc\"] .titlebar .tt')||{}).textContent")
    check("... its title is the folder's name", title == "Misc Apps", title)

    # drag a desktop app onto a folder icon
    x, y = icon(br, "store")
    br.drag((x, y), tuple(icon(br, "folder:band")))
    time.sleep(0.5)
    check("dragging the App Store onto the Band Manager folder puts it in", "store" in folders()["band"]["apps"], folders()["band"])
    check("... and it leaves the desktop", "store" not in (br.js(ICONS) or []), br.js(ICONS))

    # drag a desktop app into the open folder window
    win = centre(br, '.win[data-id="folder:misc"] .fwin')
    x, y = icon(br, "images") or icon(br, "chat")
    moved = "images" if icon(br, "images") else "chat"
    br.drag((x, y), tuple(win))
    time.sleep(0.5)
    check(f"dragging {moved} into the open Misc Apps window puts it in", moved in folders()["misc"]["apps"], folders()["misc"])
    check("... and the window shows it", moved in (br.js(win_apps("misc")) or []), br.js(win_apps("misc")))

    # drag an app out of the window onto the desktop
    a = centre(br, '.win[data-id="folder:misc"] .ficon[data-id="yeschef"] .img')
    br.drag(tuple(a), (900, 560))
    time.sleep(0.6)
    check("dragging Yes Chef! out of the window onto the desktop takes it out", "yeschef" not in folders()["misc"]["apps"], folders()["misc"])
    check("... it is on the desktop", "yeschef" in (br.js(ICONS) or []), br.js(ICONS))
    pos = (rd.settings(data).get("icons") or {}).get("taskbar", {}).get("yeschef")
    check("... where it was dropped", pos and pos[0] > 600, pos)

    # right-click > Move to folder...
    br.click(*icon(br, "yeschef"), "right")
    check("right-click an app: Move to folder... is in the menu", menu_item(br, "Move to folder"))
    br.wait("document.querySelector('.fmove')", 3)
    br.js("[].find.call(document.querySelectorAll('.fmove [data-to]'), function(e){return e.textContent.indexOf('Utilities')>=0;}).click()")
    br.js("[].find.call(document.querySelectorAll('.win .btn'), function(b){return b.textContent==='Move';}).click()")
    time.sleep(0.6)
    check("... Move puts Yes Chef! in Utilities", "yeschef" in folders()["utilities"]["apps"] and "yeschef" not in (br.js(ICONS) or []),
          folders()["utilities"])
    check("an app is in one folder at most", sum("yeschef" in v["apps"] for v in folders().values()) == 1, folders())

    # New Folder from the desktop's own menu
    br.click(1100, 500, "right")
    m = br.js(MENU) or []
    check("right-click the empty desktop: New Folder", any(i["t"] == "New Folder" for i in m), m)
    menu_item(br, "New Folder")
    br.wait("document.querySelector('[data-name]')", 3)
    type_name(br, "Gig Tools")
    new = [v for v in folders().values() if v["name"] == "Gig Tools"]
    check("... typing a name makes the folder", len(new) == 1, list(folders().values()))
    nid = new[0]["id"] if new else ""
    check("... and its icon is on the desktop", f"folder:{nid}" in (br.js(ICONS) or []), br.js(ICONS))

    # Rename
    br.click(*icon(br, f"folder:{nid}"), "right")
    m = br.js(MENU) or []
    check("right-click a folder: Open, Rename, Change icon, Delete folder",
          [i["t"] for i in m] == ["Open", "Rename...", "Change icon...", "Delete folder"], m)
    menu_item(br, "Rename")
    br.wait("document.querySelector('[data-name]')", 3)
    type_name(br, "Gig Kit")
    check("Rename changes the name", folders().get(nid, {}).get("name") == "Gig Kit", folders().get(nid))
    lbl = br.js(f"(document.querySelector('#icons .dicon[data-id=\"folder:{nid}\"] .lbl')||{{}}).textContent")
    check("... on the desktop too", lbl == "Gig Kit", lbl)

    # Change icon
    br.click(*icon(br, f"folder:{nid}"), "right")
    menu_item(br, "Change icon")
    br.wait("document.querySelector('.fcolors')", 3)
    br.js("document.querySelector('[data-col=\"navy\"]').click()")
    br.js("document.querySelector('[data-emb=\"guitartab\"]').click()")
    br.js("[].find.call(document.querySelectorAll('.win .btn'), function(b){return b.textContent==='OK' && b.closest('.win').querySelector('.fcolors');}).click()")
    time.sleep(0.5)
    v = folders().get(nid, {})
    check("Change icon saves the colour and the picture on it", v.get("color") == "navy" and v.get("emblem") == "guitartab", v)

    # Delete: the apps come back
    br.click(*icon(br, "folder:band"), "right")
    menu_item(br, "Delete folder")
    br.wait("document.querySelector('[data-yes]')", 3)
    br.js("document.querySelector('[data-yes]').click()")
    time.sleep(0.6)
    now = br.js(ICONS) or []
    check("Delete removes the folder", "band" not in folders() and "folder:band" not in now, list(folders()))
    check("... and its apps are back on the desktop", {"band", "guitartab", "board", "store"} <= set(now), now)

    if len(sys.argv) > 1:                      # a picture of the desktop with a folder open, to look at
        dbl(br, *icon(br, "folder:utilities"))
        time.sleep(0.6)
        shot = br.cmd("Page.captureScreenshot", format="png")
        Path(sys.argv[1]).write_bytes(base64.b64decode(shot["data"]))

    check("the page raised no JavaScript errors", not br.errors, br.errors[:3])
finally:
    br.stop()
    srv.shutdown()
    shutil.rmtree(drive, ignore_errors=True)

print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
