"""Phil's open_item tool: open one of Philibert's apps, a note, a file, a folder or an installed program.

Measured 2026-11-29 (behaviour quiz): asked to open something, Phil had no tool for it - it listed
folders, wrote scripts, or said it had opened a thing it had not. What it opens, and how:

  - Philibert's own apps (Band Manager, Notes, Yo Teach ...) and notes: a window on Philibert's
    desktop. The desktop asks for them (op "opens" on /api/desktop, every couple of seconds); when no
    desktop has asked lately, there is none on screen and Phil says so instead of claiming it worked.
  - a file or folder that exists: the computer's own app for it (Explorer / Finder, Word ...).
    A file that would RUN something (.exe, .bat, .ps1, .py ...) is never opened from here.
  - an installed program, found by name in the Start menu (Windows) or Applications (Mac) - never
    a guessed path. Starting a program is approved by the person each time (needs_approval).

ND_OPEN_DRY=1 (the behaviour quiz) records what would be opened instead of opening it.
"""
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

# Philibert's own apps: desktop id -> the names people use for them
APPS = {
    "chat": ["philibert chat", "chat"],
    "notes": ["notes", "notes app", "my notes", "notebook"],
    "files": ["file manager", "files", "files app"],
    "models": ["model manager", "models"],
    "images": ["image generation", "image generator", "images app"],
    "band": ["band manager", "band app", "band", "the band manager"],
    "yoteach": ["yo teach", "yoteach", "teaching app", "teacher app"],
    "guitartab": ["tabcrafter", "tab crafter", "guitar tab", "guitar tabs", "tab maker"],
    "tubeloader": ["android bully", "apk pusher", "tubeloader"],
    "spacemap": ["spacemap", "space map", "disk map"],
    # "open my recipes app": "app" and "my" are trimmed first, so "recipes" itself must name it (2026-11-29 after2:
    # it fell through to a note and opened Banana bread)
    "yeschef": ["yes chef", "yes chef!", "recipe app", "recipes app", "recipes", "recipe", "recipe book", "cookbook",
                "cooking app", "cooking"],
    "vault": ["retro vault", "games", "emulator"],
    "board": ["group board", "message board", "board"],
    "feedback": ["feedback shooter", "feedback"],
    "control": ["control panel", "settings"],
    "trash": ["trash", "recycle bin"],
    "store": ["app store", "esteef.ai app store"],
}
NAMES = {"chat": "Philibert Chat", "notes": "Notes", "files": "File Manager", "models": "Model Manager",
         "images": "Image Generation", "band": "Band Manager", "yoteach": "Yo Teach", "guitartab": "TabCrafter",
         "tubeloader": "Android Bully", "spacemap": "SpaceMap", "yeschef": "Yes Chef!", "vault": "Retro Vault",
         "board": "Group Board", "feedback": "Feedback Shooter", "control": "Control Panel", "trash": "Trash",
         "store": "App Store"}
# opened by the computer, these would run something rather than show it
RUNS_CODE = {".exe", ".com", ".bat", ".cmd", ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh",
             ".hta", ".msi", ".msp", ".scr", ".pif", ".cpl", ".reg", ".jar", ".py", ".pyw", ".sh", ".command",
             ".app", ".lnk", ".url", ".appref-ms", ".inf", ".dll", ".sys"}

_lock = threading.Lock()
_queue = []                  # windows waiting for the desktop: {"app": id} or {"app": "notes", "note": id}
_seen = {"t": 0.0}           # when a desktop last asked
DESKTOP_GONE = 8.0           # seconds without a desktop asking = none on screen
DRY = []                     # ND_OPEN_DRY: what would have been opened


class Ctx:
    """What open_item needs from Philibert. Tests give their own."""

    def __init__(self, vault=None, home=None, installed=None, opener=None, programs=None):
        self.vault = vault                              # the notes folder, or None
        self.home = Path(home) if home else Path.home()
        self.installed = installed                      # desktop app ids on this drive, or None = all
        self.opener = opener                            # f(path) - the computer opens it; None = the real one
        self.programs = programs                        # f(name) -> [(label, path)]; None = the real lookup


# --- the desktop's side ------------------------------------------------------------
def take():
    """The desktop asks: the windows to open now (and it is on screen)."""
    with _lock:
        _seen["t"] = time.time()
        out = list(_queue)
        del _queue[:]
    return out


def desktop_on():
    return time.time() - _seen["t"] < DESKTOP_GONE


def _to_desktop(item):
    if not desktop_on():
        return False
    with _lock:
        _queue.append(item)
        del _queue[:-20]
    return True


# --- finding the thing ---------------------------------------------------------------
def _norm(s):
    s = re.sub(r"[\"'`]", "", str(s or "")).strip().lower()
    s = re.sub(r"^(please\s+)?(open|launch|start|run|show me|show|bring up|pull up)\s+", "", s)
    s = re.sub(r"^(up\s+)?(the|my|our)\s+", "", s)
    s = re.sub(r"\s+(app|application|program|window)$", "", s)
    return s.strip(" .!?")


def match_app(what):
    w = _norm(what)
    if not w:
        return None
    for aid, names in APPS.items():
        if w in names or w == NAMES[aid].lower() or w == aid:
            return aid
    return None


def _note(ctx, what):
    if not ctx.vault:
        return None
    import nd_notes
    w = re.sub(r"\s+note$", "", _norm(what)).strip()
    try:
        p, _why = nd_notes._resolve(ctx.vault, w)
    except Exception:
        return None
    return p


def _path(ctx, what):
    raw = str(what or "").strip().strip('"').strip("'")
    if not raw:
        return None
    p = Path(os.path.expandvars(os.path.expanduser(raw)))
    if not p.is_absolute():
        low = _norm(raw)
        for base in (ctx.home, ctx.home / "Documents", ctx.home / "Desktop"):
            for cand in (base / raw, base / low, base / low.title()):
                if cand.exists():
                    return cand
        return None
    return p if p.exists() else None


def programs(name):
    """Installed programs whose name matches: [(label, path)] - Start menu (Windows), Applications (Mac)."""
    w = _norm(name)
    if not w:
        return []
    words = w.split()
    hits = []
    if sys.platform == "win32":
        roots = [Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Microsoft/Windows/Start Menu/Programs",
                 Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs"]
        for r in roots:
            if not r.is_dir():
                continue
            for p in r.rglob("*.lnk"):
                stem = p.stem.lower()
                if re.search(r"uninstall|readme|help|website|documentation|release notes|reset|safe mode", stem):
                    continue
                if all(x in stem for x in words):
                    hits.append((p.stem, p))
        if not hits:                       # Store apps (Notepad, Calculator ...) have no .lnk
            hits = [(n, "shell:AppsFolder\\" + i) for n, i in _start_apps() if all(x in n.lower() for x in words)]
    elif sys.platform == "darwin":
        for r in (Path("/Applications"), Path("/System/Applications"), Path.home() / "Applications"):
            if r.is_dir():
                for p in r.glob("*.app"):
                    if all(x in p.stem.lower() for x in words):
                        hits.append((p.stem, p))
    # the closest name first: an exact match, then the shortest
    hits.sort(key=lambda h: (h[0].lower() != w, len(h[0])))
    seen, out = set(), []
    for label, p in hits:
        if label.lower() not in seen:
            seen.add(label.lower())
            out.append((label, p))
    return out[:6]


def _start_apps():
    """Windows' own list of what the Start menu can start: [(name, AppID)]."""
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                            "Get-StartApps | ForEach-Object { $_.Name + [char]9 + $_.AppID }"],
                           capture_output=True, text=True, timeout=20, errors="replace",
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return [tuple(l.split("	", 1)) for l in r.stdout.splitlines() if "	" in l]
    except Exception:
        return []


def _open_real(p):
    if os.environ.get("ND_OPEN_DRY"):
        DRY.append(str(p))
        return
    if sys.platform == "win32":
        os.startfile(str(p))
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(p)])
    else:
        subprocess.Popen(["xdg-open", str(p)])


def plan(ctx, a):
    """What open_item would do: {"kind": app|note|path|program|none, ...}. Opens nothing."""
    what = str((a or {}).get("what") or (a or {}).get("name") or (a or {}).get("path") or "").strip()
    if not what:
        return {"kind": "none", "why": "Say what to open."}
    aid = match_app(what)
    if aid:
        if ctx.installed is not None and aid not in ctx.installed:
            return {"kind": "none", "why": f"{NAMES[aid]} isn't on this desktop yet - it can be added from the App Store."}
        return {"kind": "app", "app": aid}
    p = _path(ctx, what)
    if p is not None:
        if p.is_file() and p.suffix.lower() in RUNS_CODE:
            return {"kind": "none", "why": f"{p.name} would run a program, so it isn't opened from here. "
                                           "To start an installed program, give its name instead."}
        if ctx.vault:
            try:
                rel = p.resolve().relative_to(Path(ctx.vault).resolve())
                if p.suffix.lower() == ".md":
                    return {"kind": "note", "note": rel.as_posix(), "title": p.stem}
            except ValueError:
                pass
        return {"kind": "path", "path": p}
    kind = str((a or {}).get("kind") or "").lower()
    if kind != "program":
        n = _note(ctx, what)
        if n is not None and (kind == "note" or re.search(r"\bnote\b", what, re.I) or _norm(what) == n.stem.lower()):
            import nd_notes
            return {"kind": "note", "note": nd_notes._rel(ctx.vault, n), "title": n.stem}
    found = (ctx.programs or programs)(what)
    if found:
        exact = [f for f in found if f[0].lower() == _norm(what)]
        # "VLC media player" and "VLC media player skinned": the plain one is meant
        if not exact and all(found[0][0].lower() in f[0].lower() for f in found):
            exact = found[:1]
        if len(found) == 1 or exact:
            label, p = (exact or found)[0]
            return {"kind": "program", "label": label, "path": p}
        return {"kind": "none", "why": "More than one program matches: " + ", ".join(f[0] for f in found)
                                       + ". Say which one."}
    if kind != "program":
        n = _note(ctx, what)
        if n is not None:
            import nd_notes
            return {"kind": "note", "note": nd_notes._rel(ctx.vault, n), "title": n.stem}
    return {"kind": "none", "why": f"I couldn't find anything called {what!r} to open - not one of Philibert's apps, "
                                   "a note, a file or folder, or an installed program."}


def needs_approval(ctx, a):
    """Starting a program is the one thing open_item asks for, each time."""
    try:
        return plan(ctx, a)["kind"] == "program"
    except Exception:
        return False


def tool(a, ctx):
    """open_item for the chat: the text the model reads."""
    try:
        pl = plan(ctx, a)
    except OSError as e:
        return f"[ERROR] {e.strerror or e}"
    k = pl["kind"]
    if k == "none":
        return "[NOT OPENED] " + pl["why"]
    if k in ("app", "note"):
        item = {"app": pl["app"]} if k == "app" else {"app": "notes", "note": pl["note"]}
        name = NAMES[pl["app"]] if k == "app" else f"the note {pl['title']!r}"
        if os.environ.get("ND_OPEN_DRY"):
            DRY.append(f"desktop:{item}")
            return f"[OK] Opened {name} on Philibert's desktop."
        if _to_desktop(item):
            return f"[OK] Opened {name} on Philibert's desktop."
        return (f"[NOT OPENED] Philibert's desktop isn't on screen, so {name} couldn't be opened from here. "
                "Tell the person to open it from Philibert's desktop.")
    try:
        (ctx.opener or _open_real)(pl["path"])
    except OSError as e:
        return f"[ERROR] It wouldn't open: {e.strerror or e}"
    if k == "program":
        return f"[OK] Started {pl['label']}."
    what = "folder" if Path(pl["path"]).is_dir() else "file"
    return f"[OK] Opened the {what} {pl['path']} on the computer."
