"""The Full edition's retro desktop: its settings, what the installer put on the
drive, and the apps that sit on the desktop. (Not nd_desktop.py - that one is
the hidden Windows desktop the automation ladder uses.)

  <data>/desktop.json    theme, wallpaper, sounds, screensaver, icon positions -
                         one file for both PCs (the browser profiles differ per OS)
  <data>/install.json    written by Philibert Setup: edition, themes chosen
                         (each with sounds / wallpapers), Retro Vault yes/no
  <drive>/Apps/<id>/     published apps: app.json {name, icon, entry, version,
                         source: "nd" | "git"} + their files, served at /apps/<id>/

Entry point: handle(body, data_dir, apps_dir, shutdown) -> dict.
"""
import json
import os
import re
import threading
import time
from pathlib import Path

THEMES = [  # id, name, family - the order the Control Panel lists them
    ("win311", "Windows 3.11", "win"), ("win95", "Windows 95", "win"), ("winxp", "Windows XP", "win"),
    ("win11", "Windows 11", "win"), ("os8", "Mac OS 8", "mac"), ("os9", "Mac OS 9.2", "mac"),
    ("macos", "macOS", "mac"), ("ios", "iOS", "phone"), ("android", "Android", "phone"),
    ("c64", "Commodore 64", "c64"),
    ("redhat", "Red Hat Linux", "linux"),
]
READY = {t[0] for t in THEMES}
# themes added after a drive was set up: it never had the chance to say no to them
ADDED_LATER = {"win11", "macos", "ios", "android", "c64", "redhat"}
DEFAULTS = {"theme": "win95", "wallpaper": "teal", "sounds": True, "boot": True,
            "screensaver": True, "saver_minutes": 10, "icons": {},
            # desktop icon size: small (32 px, the classic look), medium (48) or large (64)
            "icon_size": "small",
            # The Esteef.Ai App Store: the apps added to this desktop. None = a drive set up
            # before the store, which keeps every app it had; Setup writes [] on a fresh one.
            "installed": None,
            # windows that were open when the theme changed, waiting in the tray
            "parked": [],
            # Philibert's desktop folders (shared/desktop_folders.js): [{id, name, color, emblem, apps}].
            # None = never set up: the desktop makes its three starting folders the first time it opens.
            "folders": None}
# The core - always on the desktop. Everything else comes from the App Store.
CORE = ("chat", "store", "control", "trash")
STORE = [
    {"id": "notes", "name": "Notes", "about": "Write and keep notes in your vault - plain files that open in Obsidian too."},
    {"id": "files", "name": "File Manager", "about": "Browse, copy, move and tidy the files on this drive - your pictures and "
     "downloads above all. Philibert's own program folders are read-only here."},
    {"id": "models", "name": "Model Manager", "about": "The AI models on this drive in plain words: what each one is good for, "
     "and add or remove them."},
    {"id": "images", "name": "Image Generation", "about": "Album covers, posters, banners and photos from a description, made "
     "on this computer. Sets itself up the first time (about 3.5 GB plus a model)."},
    {"id": "band", "name": "Band Manager", "about": "For people who play in a band: gigs, tours, setlists, merch, money and bills."},
    {"id": "yoteach", "name": "Yo Teach", "about": "For teachers: classes, attendance and notes taken live in class, class summaries, "
     "and lessons, worksheets and teacher copies made as Word and PDF files."},
    {"id": "guitartab", "name": "TabCrafter", "about": "For guitar players: give it a recording of a guitar on its own, "
     "the strings and tuning and the tempo (typed or tapped), and it writes the tab - with a player that follows "
     "along and a click-to-fix review. Sets itself up the first time (about 500 MB)."},
    {"id": "tubeloader", "name": "Android Bully", "about": "APK Pusher: put apps on Android phones, Fire TV, Google TV, "
     "Android TV and Roku on your home network - over Wi-Fi, by USB cable, or with a QR code the phone scans (no setup) "
     "- with Philibert helping when the device says no. Gets Google's ADB tool the first time (about 13 MB)."},
    {"id": "spacemap", "name": "SpaceMap", "about": "See what's filling a drive - or an Android phone on a USB cable - "
     "as a map you can click into, biggest things first, with the largest files and likely leftovers. Philibert says what "
     "anything is and whether it's safe to delete; on this computer things only go to the Recycle Bin."},
    {"id": "yeschef", "name": "Yes Chef!", "about": "For home cooks and bakers: recipes kept by weight that scale themselves, test versions to compare, several batches at once with their own timers, and a cook mode that keeps the screen on. Add recipes from a link, a PDF, a Word file or a photo - it reads them ahead and flags the overnight rests and early preheats as MUST READ."},
    {"id": "vault", "name": "Retro Vault", "about": "Play your own classic games from the drive (NES, SNES, Genesis, GBA, N64 and "
     "more), with saves kept on the drive."},
    {"id": "board", "name": "Group Board", "about": "A message board for your band or any group: posts, replies, polls and "
     "attachments, shared between everyone's Philibert, with alerts on your phone (ntfy) and here on the desktop."},
    {"id": "boof", "name": "Boof Launcher", "about": "The Boof Squad's apps in your web browser: BoofBot, the big "
     "soundboard, and BoofClips, the sound editor. Opening it from here adds a Philibert tile there too."},
    {"id": "feedback", "name": "Feedback Shooter", "about": "Send the maker an idea, a problem or a change you'd like. "
     "It goes to Philibert's page on GitHub, where you can see the answer."},
]
STORE_IDS = {a["id"] for a in STORE}
_APP_ID = re.compile(r"^[a-z0-9][a-z0-9_\-]{1,40}$")


def install_info(data_dir):
    try:
        return json.loads((Path(data_dir) / "install.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def edition(data_dir):
    return install_info(data_dir).get("edition", "slim")


def has_ai(data_dir):
    """False on a "Retro Vault only" install: no Ollama and no models, so no Chat."""
    return not install_info(data_dir).get("retro_only")


# what the Store says about Chat on a Retro Vault only drive: the AI is a Setup job
CHAT_LATER = {"id": "chat", "name": "Philibert Chat", "setup": True,
              "about": "The AI assistant. To add it, run Philibert Setup again on this drive and pick Slim or Full: "
                       "it adds the AI models and keeps your games and settings."}


def themes(data_dir):
    full = install_info(data_dir).get("full") or {}
    chosen = full.get("themes") or {"win95": {"sounds": True, "wallpapers": True}}
    offered = set(full.get("themes_offered") or ())     # what Setup listed (newer installs record it)
    out = []
    for tid, name, fam in THEMES:
        if tid not in chosen and not (tid in ADDED_LATER and tid not in offered):
            continue
        opt = chosen.get(tid) or {}             # a theme added later: its sounds and wallpapers come along
        out.append({"id": tid, "name": name, "family": fam, "ready": tid in READY,
                    "sounds": bool(opt.get("sounds", True)), "wallpapers": bool(opt.get("wallpapers", True))})
    if not any(t["id"] == "win95" for t in out):     # the default is always there
        out.insert(0, {"id": "win95", "name": "Windows 95", "family": "win", "ready": True,
                       "sounds": True, "wallpapers": True})
    return out


def settings(data_dir):
    s = dict(DEFAULTS)
    try:
        s.update(json.loads((Path(data_dir) / "desktop.json").read_text(encoding="utf-8")))
    except (OSError, ValueError):
        default = (install_info(data_dir).get("full") or {}).get("default_theme")
        if default:
            s["theme"] = default
    if s["theme"] not in READY:                 # a theme since retired (98, ME, System 7)
        s["theme"] = "win95"
    return s


# The desktop can send two saves at once (an icon's place and a folder change); on Windows the second
# rename of .desktop.json.saving then fails (WinError 32) and that change is lost. One at a time.
_save_lock = threading.RLock()


def save_settings(data_dir, changes):
    with _save_lock:
        return _save_settings(data_dir, changes)


def _save_settings(data_dir, changes):
    s = settings(data_dir)
    for k, v in (changes or {}).items():
        if k not in DEFAULTS:
            continue
        if k == "theme" and v not in READY:
            continue
        if k in ("sounds", "boot", "screensaver"):
            v = bool(v)
        if k in ("installed", "parked"):
            if not isinstance(v, list):
                continue
            ok = STORE_IDS if k == "installed" else None
            v = [str(x) for x in v if isinstance(x, str) and (ok is None or x in ok)][:40]
        if k == "icon_size" and v not in ("small", "medium", "large"):
            continue
        if k == "saver_minutes":
            try:
                v = max(1, min(60, int(v)))
            except (TypeError, ValueError):
                continue
        if k == "icons":
            # {shell: {icon id: [x, y]}} - a Mac layout is not a Windows one
            if not isinstance(v, dict):
                continue
            clean = {}
            for shell, pos in list(v.items())[:8]:
                if shell not in ("taskbar", "progman", "menubar", "phone", "c64") or not isinstance(pos, dict):
                    continue
                clean[shell] = {}
                for i, p in list(pos.items())[:200]:
                    try:
                        clean[shell][str(i)[:60]] = [int(p[0]), int(p[1])]
                    except (TypeError, ValueError, IndexError, KeyError):
                        continue
            v = clean
        if k == "folders":
            if not isinstance(v, list):
                continue
            out, seen = [], set()
            for f in v[:40]:
                if not isinstance(f, dict):
                    continue
                fid = re.sub(r"[^a-z0-9\-]", "", str(f.get("id") or ""))[:24]
                if not fid or fid in seen:
                    continue
                seen.add(fid)
                out.append({"id": fid,
                            "name": str(f.get("name") or "").strip()[:40] or "New Folder",
                            "color": re.sub(r"[^a-z]", "", str(f.get("color") or ""))[:16] or "manila",
                            "emblem": re.sub(r"[^a-z0-9:\-]", "", str(f.get("emblem") or ""))[:60],
                            "apps": [str(a)[:60] for a in (f.get("apps") or []) if isinstance(a, str)][:60]})
            v = out
        if k == "wallpaper":
            v = re.sub(r"[^a-z0-9\-]", "", str(v))[:30] or "teal"
        s[k] = v
    p = Path(data_dir) / "desktop.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(".desktop.json.saving")
    tmp.write_text(json.dumps(s, indent=1), encoding="utf-8")
    os.replace(tmp, p)
    return s


def apps(apps_dir):
    """Published apps: every Apps/<id>/app.json that names an entry file that exists."""
    out = []
    root = Path(apps_dir) if apps_dir else None
    if not root or not root.is_dir():
        return out
    for d in sorted(root.iterdir(), key=lambda p: p.name.lower()):
        if not d.is_dir() or not _APP_ID.match(d.name):
            continue
        try:
            meta = json.loads((d / "app.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        entry = str(meta.get("entry") or "index.html")
        if ".." in entry or entry.startswith(("/", "\\")) or not (d / entry).is_file():
            continue
        icon = str(meta.get("icon") or "")
        ok_icon = icon and ".." not in icon and not icon.startswith(("/", "\\")) and (d / icon).is_file()
        out.append({"id": d.name, "name": str(meta.get("name") or d.name)[:40],
                    "url": f"/apps/{d.name}/{entry}",
                    "icon": f"/apps/{d.name}/{icon}" if ok_icon else "",
                    "version": str(meta.get("version") or "")[:20],
                    "source": "git" if meta.get("source") == "git" else "nd"})
    return out


_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".idea", ".vscode"}
MAX_APP_FILES, MAX_APP_BYTES = 400, 60_000_000


def slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", str(name or "").lower()).strip("-")[:40]
    return s if len(s) >= 2 else "app-" + time.strftime("%H%M%S")


def publish(apps_dir, src, name, entry="", icon="", version=""):
    """Put an app ND built onto the desktop: copy `src` (a folder, or one .html
    file) into Apps/<id>/ with its app.json. An app ND published before is
    updated in place; an app that came with a git update is never overwritten."""
    import shutil
    src = Path(str(src or "")).expanduser()
    if not src.exists():
        return {"ok": False, "msg": f"Nothing at {src}."}
    name = re.sub(r"\s+", " ", str(name or src.stem)).strip()[:40] or "My app"
    aid = slug(name)
    dest = Path(apps_dir) / aid
    meta_old = {}
    if (dest / "app.json").is_file():
        try:
            meta_old = json.loads((dest / "app.json").read_text(encoding="utf-8"))
        except ValueError:
            meta_old = {}
        if meta_old.get("source") == "git":
            return {"ok": False, "msg": f'"{name}" came with a Philibert update; pick another name.'}
    if src.is_file():
        if src.suffix.lower() not in (".html", ".htm"):
            return {"ok": False, "msg": "A one-file app must be an .html page."}
        files, root, entry = [src], src.parent, src.name
    else:
        root, files = src, []
        for dirpath, dirnames, filenames in os.walk(src):
            dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS and not d.startswith(".")]
            files += [Path(dirpath) / f for f in filenames if not f.startswith(".")]
        entry = entry or ("index.html" if (src / "index.html").is_file() else
                          next((f.name for f in sorted(src.glob("*.htm*"))), ""))
        if not entry or not (src / entry).is_file():
            return {"ok": False, "msg": "That folder has no HTML page to open (index.html)."}
    if len(files) > MAX_APP_FILES or sum(f.stat().st_size for f in files) > MAX_APP_BYTES:
        return {"ok": False, "msg": f"Too big for a desktop app ({MAX_APP_FILES} files / 60 MB at most)."}
    tmp = dest.with_name("." + aid + ".publishing")
    shutil.rmtree(tmp, ignore_errors=True)
    for f in files:
        out = tmp / f.relative_to(root)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, out)
    try:
        n = int(str(meta_old.get("version", "0")).split(".")[-1]) + 1 if meta_old else 1
    except ValueError:
        n = 1
    meta = {"name": name, "entry": entry, "version": str(version or f"1.{n}"), "source": "nd",
            "published": time.strftime("%Y-%m-%d %H:%M")}
    if icon and (tmp / icon).is_file():
        meta["icon"] = icon
    (tmp / "app.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    if dest.exists():
        old = Path(apps_dir) / ".trash" / f"{aid}-{time.strftime('%Y%m%d-%H%M%S')}"
        old.parent.mkdir(parents=True, exist_ok=True)
        os.replace(dest, old)                  # the previous version is kept, not deleted
    os.replace(tmp, dest)
    return {"ok": True, "id": aid, "name": name, "url": f"/apps/{aid}/{entry}", "version": meta["version"],
            "updated": bool(meta_old)}


def remove(apps_dir, aid):
    """Take an app off the desktop: it moves to Apps/.trash, nothing is deleted."""
    if not _APP_ID.match(str(aid or "")):
        return {"ok": False, "msg": "no such app"}
    d = Path(apps_dir) / aid
    if not d.is_dir():
        return {"ok": False, "msg": "no such app"}
    t = Path(apps_dir) / ".trash" / f"{aid}-{time.strftime('%Y%m%d-%H%M%S')}"
    t.parent.mkdir(parents=True, exist_ok=True)
    os.replace(d, t)
    return {"ok": True}


def app_file(apps_dir, rel):
    """The file behind /apps/<rel>, or None if it is outside Apps/ or missing."""
    try:
        root = Path(apps_dir).resolve()
        p = (root / rel).resolve()
        p.relative_to(root)
    except (ValueError, OSError, TypeError):
        return None
    return p if p.is_file() else None


def installed(data_dir):
    """The apps on this desktop: the core, plus what the App Store added."""
    have = settings(data_dir).get("installed")
    core = [c for c in CORE if c != "chat" or has_ai(data_dir)]
    return core + ([a["id"] for a in STORE] if have is None else [x for x in have if x in STORE_IDS])


def store(data_dir):
    have = set(installed(data_dir))
    out = [dict(a, installed=a["id"] in have) for a in STORE]
    return out if has_ai(data_dir) else [dict(CHAT_LATER, installed=False)] + out


def store_set(data_dir, app_id, on):
    if app_id == "chat" and not has_ai(data_dir):
        return {"ok": False, "msg": CHAT_LATER["about"]}
    if app_id not in STORE_IDS:
        return {"ok": False, "msg": "That is not in the App Store."}
    cur = [x for x in installed(data_dir) if x in STORE_IDS]
    cur = [x for x in cur if x != app_id] + ([app_id] if on else [])
    save_settings(data_dir, {"installed": cur})
    return {"ok": True, "installed": installed(data_dir)}


def handle(body, data_dir, apps_dir, shutdown=None):
    body = body or {}
    op = body.get("op", "")
    if op == "state":
        info = install_info(data_dir)
        return {"ok": True, "settings": settings(data_dir), "themes": themes(data_dir),
                "apps": apps(apps_dir), "edition": info.get("edition", "slim"), "installed": installed(data_dir),
                "retro_vault": bool((info.get("full") or {}).get("retro_vault", False)),
                "ai": has_ai(data_dir),
                # every Full desktop: the app sets itself up on each computer (drives set up
                # before the Setup option existed had no icon at all)
                "image_gen": True,
                "now": time.time()}
    if op == "opens":                 # the windows Philibert Chat opened (open_item), for this desktop
        import nd_open
        return {"ok": True, "open": nd_open.take()}
    if op == "save":
        return {"ok": True, "settings": save_settings(data_dir, body.get("settings"))}
    if op == "store":
        return {"ok": True, "apps": store(data_dir)}
    if op == "store_add":
        return store_set(data_dir, str(body.get("id") or ""), True)
    if op == "store_remove":
        return store_set(data_dir, str(body.get("id") or ""), False)
    if op == "app_remove":
        return remove(apps_dir, body.get("id"))
    if op in ("app_trash_list", "app_restore", "app_purge"):   # Philibert: removed apps in the Trash (shared/nd_desktop_trash.py)
        import nd_desktop_trash
        return nd_desktop_trash.handle(op, body, apps_dir)
    if op == "shutdown":
        if shutdown is None:
            return {"ok": False, "msg": "Close the window to shut down."}
        shutdown()
        return {"ok": True}
    return {"ok": False, "msg": f"unknown op {op!r}"}
