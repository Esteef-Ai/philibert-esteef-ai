"""The Notes app's backend: the vault as plain Markdown files, read and written.

Everything is a .md file inside the vault, laid out the way Obsidian lays it
out, so the same folder opens in Obsidian unchanged:

  - notes are <vault>/<folder>/<title>.md; [[wikilinks]] resolve by title
  - deleting moves the note to <vault>/.trash (Obsidian's own trash folder);
    nothing is ever deleted for good from here, and every trashed note can be
    put back where it was
  - templates are the notes in <vault>/Templates; {{title}}, {{date}} and
    {{time}} are filled in, as Obsidian's core Templates plugin does
  - renaming a note rewrites the [[links]] that point at it

Folders and files whose name starts with "." (.obsidian, .trash) are never
listed as notes. No path ever resolves outside the vault.

Entry point: handle(body, vault, on_event) -> dict, one JSON request per call.
`on_event(op, path)` is told about every write so the vault view can light up.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse
from pathlib import Path

TEMPLATES = "Templates"
TRASH = ".trash"
TRASH_INDEX = ".philibert-trash.json"
MAX_NOTE = 2_000_000                    # bytes; a note bigger than this is refused
_lock = threading.Lock()

_BAD_CHARS = re.compile(r'[\\/:*?"<>|#^\[\]\x00-\x1f]')
_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)),
             *(f"lpt{i}" for i in range(1, 10))}
_LINK = re.compile(r"\[\[([^\]|#]+)")
_FRONT = re.compile(r"\A---\r?\n.*?\r?\n---\r?\n?", re.DOTALL)


class NoteError(Exception):
    pass


# --- paths ---------------------------------------------------------------------
def clean_title(title):
    """A title that is safe as a file name on Windows, Mac and in Obsidian."""
    t = _BAD_CHARS.sub(" ", str(title or ""))
    t = re.sub(r"\s+", " ", t).strip().strip(".")
    t = t[:120].strip()
    if not t:
        t = "Untitled"
    if t.lower() in _RESERVED:
        t += " note"
    return t


def clean_folder(folder):
    parts = []
    for p in re.split(r"[\\/]+", str(folder or "")):
        p = p.strip()
        if not p or p in (".", ".."):
            continue
        parts.append(clean_title(p))
    return "/".join(parts)


def _inside(vault, rel):
    """vault/rel resolved, refused if it leaves the vault or touches a hidden part."""
    root = Path(vault).resolve()
    rel = str(rel or "").replace("\\", "/")
    if any(part.startswith(".") for part in rel.split("/") if part):
        raise NoteError("hidden folders are not notes")
    p = (root / rel).resolve()
    try:
        p.relative_to(root)
    except ValueError:
        raise NoteError("outside the vault")
    return p


def _note_path(vault, note_id):
    p = _inside(vault, note_id)
    if p.suffix.lower() != ".md":
        raise NoteError("not a note")
    return p


def _rel(vault, p):
    return Path(p).resolve().relative_to(Path(vault).resolve()).as_posix()


def _visible(vault, p):
    rel = _rel(vault, p)
    return not any(part.startswith(".") for part in rel.split("/"))


def _all_notes(vault):
    root = Path(vault)
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        for f in sorted(filenames):
            if f.lower().endswith(".md") and not f.startswith("."):
                out.append(Path(dirpath) / f)
    return out


def _unique(path):
    """path, or "path 2", "path 3" ... when it is taken."""
    if not path.exists():
        return path
    for i in range(2, 1000):
        q = path.with_name(f"{path.stem} {i}{path.suffix}")
        if not q.exists():
            return q
    raise NoteError("too many notes with that name")


def _read(p):
    data = p.read_bytes()
    return data.decode("utf-8", errors="replace")


def digest(text):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def _write(p, text):
    """Write atomically: a crash or a pulled drive never leaves half a note."""
    data = text.encode("utf-8")
    if len(data) > MAX_NOTE:
        raise NoteError("this note is too big to save (2 MB)")
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.saving")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, p)


# --- the requests ----------------------------------------------------------------
def tree(vault):
    root = Path(vault)
    notes, folders = [], set()
    for p in _all_notes(vault):
        rel = _rel(vault, p)
        st = p.stat()
        folder = rel.rsplit("/", 1)[0] if "/" in rel else ""
        notes.append({"id": rel, "title": p.stem, "folder": folder,
                      "mtime": st.st_mtime, "size": st.st_size})
    for dirpath, dirnames, _ in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for d in dirnames:
            folders.add(_rel(vault, Path(dirpath) / d))
    return {"notes": notes, "folders": sorted(folders, key=str.lower)}


def _by_title(vault):
    """lower-case title -> note path; the shallowest one wins, as in Obsidian."""
    m = {}
    for p in sorted(_all_notes(vault), key=lambda q: (len(q.parts), str(q).lower())):
        m.setdefault(p.stem.lower(), p)
    return m


def links_of(text):
    return [n.strip().split("/")[-1] for n in _LINK.findall(text or "") if n.strip()]


def read(vault, note_id):
    p = _note_path(vault, note_id)
    if not p.is_file():
        raise NoteError("no such note")
    text = _read(p)
    titles = _by_title(vault)
    me = p.stem.lower()
    backlinks, outgoing = [], []
    for name in dict.fromkeys(links_of(text)):
        q = titles.get(name.lower())
        outgoing.append({"name": name, "id": _rel(vault, q) if q else None})
    for q in _all_notes(vault):
        if q == p:
            continue
        try:
            body = _read(q)
        except OSError:
            continue
        if any(n.lower() == me for n in links_of(body)):
            backlinks.append(_rel(vault, q))
    return {"id": _rel(vault, p), "title": p.stem, "body": text, "hash": digest(text),
            "mtime": p.stat().st_mtime, "backlinks": backlinks, "outgoing": outgoing}


def save(vault, note_id, body, base_hash=None, on_event=None):
    p = _note_path(vault, note_id)
    with _lock:
        if p.exists() and base_hash:
            now = _read(p)
            if digest(now) != base_hash and now != body:
                # changed on the drive since it was opened (Obsidian, the assistant,
                # another PC): hand both back instead of overwriting either
                return {"ok": False, "conflict": True, "body": now, "hash": digest(now)}
        _write(p, body)
    if on_event:
        on_event("update", p)
    return {"ok": True, "id": _rel(vault, p), "hash": digest(body), "mtime": p.stat().st_mtime}


def fill_template(text, title, now=None):
    now = now or time.localtime()

    def fmt(spec, default):
        spec = spec or default
        for a, b in (("YYYY", "%Y"), ("MM", "%m"), ("DD", "%d"), ("HH", "%H"), ("mm", "%M"),
                     ("ddd", "%a"), ("dddd", "%A")):
            spec = spec.replace(a, b)
        return time.strftime(spec, now)

    text = re.sub(r"\{\{\s*title\s*\}\}", lambda m: title, text)
    text = re.sub(r"\{\{\s*date(?::([^}]+))?\s*\}\}", lambda m: fmt(m.group(1), "YYYY-MM-DD"), text)
    text = re.sub(r"\{\{\s*time(?::([^}]+))?\s*\}\}", lambda m: fmt(m.group(1), "HH:mm"), text)
    return text


def templates(vault):
    d = Path(vault) / TEMPLATES
    if not d.is_dir():
        return []
    return [{"id": _rel(vault, p), "title": p.stem}
            for p in sorted(d.glob("*.md"), key=lambda q: q.stem.lower())]


def create(vault, folder="", title="", template=None, body=None, on_event=None):
    title = clean_title(title or "Untitled")
    folder = clean_folder(folder)
    text = body if body is not None else ""
    if template:
        tp = _note_path(vault, template)
        if not tp.is_file():
            raise NoteError("no such template")
        text = fill_template(_read(tp), title)
    with _lock:
        p = _unique(_inside(vault, (folder + "/" if folder else "") + title + ".md"))
        _write(p, text)
    if on_event:
        on_event("write", p)
    return {"ok": True, "id": _rel(vault, p), "title": p.stem}


def mkdir(vault, folder):
    folder = clean_folder(folder)
    if not folder:
        raise NoteError("give the folder a name")
    p = _inside(vault, folder)
    p.mkdir(parents=True, exist_ok=True)
    return {"ok": True, "folder": _rel(vault, p)}


def _relink(vault, old, new, skip=None):
    """Point [[old]], [[old|alias]], [[old#heading]] and [[path/old]] at `new`."""
    pat = re.compile(r"\[\[(?:[^\]|#]*/)?" + re.escape(old) + r"(?=\s*[\]|#])", re.IGNORECASE)
    changed = []
    for q in _all_notes(vault):
        if skip is not None and q == skip:
            continue
        try:
            text = _read(q)
        except OSError:
            continue
        new_text = pat.sub("[[" + new, text)
        if new_text != text:
            _write(q, new_text)
            changed.append(_rel(vault, q))
    return changed


def rename(vault, note_id, title=None, folder=None, relink=True, on_event=None):
    p = _note_path(vault, note_id)
    if not p.is_file():
        raise NoteError("no such note")
    new_title = clean_title(title) if title is not None else p.stem
    here = _rel(vault, p)
    new_folder = clean_folder(folder) if folder is not None else (here.rsplit("/", 1)[0] if "/" in here else "")
    with _lock:
        rel = (new_folder + "/" if new_folder else "") + new_title + ".md"
        _inside(vault, rel)                         # the checks only: resolve() would
        dest = Path(vault).resolve() / rel          # undo a case-only rename on Windows
        if str(dest) == str(p):
            return {"ok": True, "id": _rel(vault, p), "title": p.stem, "relinked": []}
        if dest.exists() and dest.resolve() != p.resolve():
            # a case-only rename on Windows/Mac resolves to the same file - allowed
            raise NoteError(f'"{new_title}" already exists there')
        dest.parent.mkdir(parents=True, exist_ok=True)
        os.replace(p, dest)
        relinked = _relink(vault, p.stem, dest.stem, skip=None) if relink and dest.stem != p.stem else []
    if on_event:
        on_event("update", dest)
    return {"ok": True, "id": _rel(vault, dest), "title": dest.stem, "relinked": relinked}


def _trash_index(vault):
    f = Path(vault) / TRASH / TRASH_INDEX
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_trash_index(vault, idx):
    _write(Path(vault) / TRASH / TRASH_INDEX, json.dumps(idx, indent=1))


def trash(vault, note_id):
    p = _note_path(vault, note_id)
    if not p.is_file():
        raise NoteError("no such note")
    with _lock:
        d = Path(vault) / TRASH
        d.mkdir(exist_ok=True)
        origin = _rel(vault, p)
        dest = _unique(d / p.name)
        os.replace(p, dest)
        idx = _trash_index(vault)
        idx[dest.name] = {"from": origin, "at": time.time()}
        _save_trash_index(vault, idx)
    return {"ok": True, "trashed": dest.name}


def trash_list(vault):
    d = Path(vault) / TRASH
    idx = _trash_index(vault)
    items = []
    if d.is_dir():
        for p in sorted(d.glob("*.md"), key=lambda q: q.stat().st_mtime, reverse=True):
            info = idx.get(p.name, {})
            items.append({"name": p.name, "title": p.stem, "from": info.get("from") or p.name,
                          "at": info.get("at") or p.stat().st_mtime})
    return {"items": items}


def restore(vault, name):
    d = (Path(vault) / TRASH).resolve()
    p = (d / str(name)).resolve()
    if p.parent != d or p.suffix.lower() != ".md" or not p.is_file():
        raise NoteError("not in the trash")
    with _lock:
        idx = _trash_index(vault)
        orig = (idx.get(p.name) or {}).get("from") or p.name
        try:
            dest = _unique(_note_path(vault, orig))
        except NoteError:
            dest = _unique(Path(vault).resolve() / p.name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        os.replace(p, dest)
        idx.pop(p.name, None)
        _save_trash_index(vault, idx)
    return {"ok": True, "id": _rel(vault, dest)}


def purge(vault, name=None):
    """Delete from the trash for good: one note, or all of them (name None)."""
    d = (Path(vault) / TRASH).resolve()
    with _lock:
        idx = _trash_index(vault)
        targets = [p for p in d.glob("*.md")] if name is None and d.is_dir() else []
        if name is not None:
            p = (d / str(name)).resolve()
            if p.parent != d or p.suffix.lower() != ".md" or not p.is_file():
                raise NoteError("not in the trash")
            targets = [p]
        for p in targets:
            p.unlink()
            idx.pop(p.name, None)
        if d.is_dir():
            _save_trash_index(vault, idx)
    return {"ok": True, "deleted": len(targets)}


def search(vault, q, limit=60):
    words = [w for w in str(q or "").lower().split() if w]
    if not words:
        return {"results": []}
    hits = []
    for p in _all_notes(vault):
        try:
            text = _read(p)
        except OSError:
            continue
        low, title = text.lower(), p.stem.lower()
        if not all(w in low or w in title for w in words):
            continue
        score = sum(3 for w in words if w in title) + sum(min(low.count(w), 5) for w in words)
        fm = _FRONT.match(text)                 # the snippet starts after the front matter
        if fm:
            text, low = text[fm.end():], low[fm.end():]
        i = min([low.find(w) for w in words if w in low] or [0])
        a = max(0, i - 60)
        snip = re.sub(r"\s+", " ", text[a:i + 120]).strip()
        hits.append({"id": _rel(vault, p), "title": p.stem, "snippet": ("…" if a else "") + snip,
                     "score": score, "mtime": p.stat().st_mtime})
    hits.sort(key=lambda h: (-h["score"], -h["mtime"]))
    return {"results": hits[:limit]}


# --- Obsidian, when it is on this computer -------------------------------------------
def obsidian_installed():
    if sys.platform == "win32":
        try:
            import winreg
            winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "obsidian"))
            return True
        except OSError:
            return False
    if sys.platform == "darwin":
        return any(Path(d, "Obsidian.app").exists()
                   for d in ("/Applications", os.path.expanduser("~/Applications")))
    return False


def open_in_obsidian(vault, note_id=None):
    if not obsidian_installed():
        return {"ok": False, "msg": "Obsidian is not installed on this computer."}
    target = _note_path(vault, note_id) if note_id else Path(vault).resolve()
    uri = "obsidian://open?path=" + urllib.parse.quote(str(target), safe="")
    try:
        if sys.platform == "win32":
            os.startfile(uri)
        else:
            subprocess.Popen(["open", uri])
    except OSError as e:
        return {"ok": False, "msg": f"Obsidian did not open ({e})."}
    return {"ok": True, "vault": str(Path(vault).resolve()),
            "hint": "If Obsidian says it does not know this vault, choose "
                    "\"Open folder as vault\" and pick the folder shown here once."}


# --- one request -------------------------------------------------------------------------
# Phil's Handbook: Philibert's own guides (nd_guides, app/guides) shown in Notes as read-only notes, in their
# own folder, with ids no note in the vault can have. Notes draws their text in glyphs (notes.js).
HANDBOOK_PREFIX = "@handbook/"
HANDBOOK_FOLDER = "Phil's Handbook"
HANDBOOK_NO = "Phil's Handbook is Philibert's own and can't be changed. Make a note of your own instead."


def handbook_notes():
    try:
        import nd_guides
        return nd_guides.handbook()
    except Exception:
        return []


def _hb_id(x):
    return str(x or "").startswith(HANDBOOK_PREFIX)


def _hb_folder(x):
    return str(x or "").strip().strip("/").split("/")[0].lower() == HANDBOOK_FOLDER.lower()


def _handbook(op, body):
    """The answer for an op that touches Phil's Handbook, or None for ordinary notes."""
    b = body or {}
    if op == "read" and _hb_id(b.get("id")):
        g = next((g for g in handbook_notes() if HANDBOOK_PREFIX + g["id"] == b.get("id")), None)
        if not g:
            return {"ok": False, "msg": "no such note"}
        return {"ok": True, "id": HANDBOOK_PREFIX + g["id"], "title": g["title"], "body": g["text"], "hash": "",
                "mtime": g["mtime"], "backlinks": [], "outgoing": [], "handbook": True, "readonly": True}
    if op in ("save", "rename", "trash", "obsidian") and _hb_id(b.get("id")):
        return {"ok": False, "msg": HANDBOOK_NO}
    if op in ("create", "mkdir", "rename") and _hb_folder(b.get("folder")):
        return {"ok": False, "msg": HANDBOOK_NO}
    return None


def handle(body, vault, on_event=None):
    op = (body or {}).get("op", "")
    if not vault or not Path(vault).is_dir():
        return {"ok": False, "msg": "There is no notes folder yet."}
    hb = _handbook(op, body)
    if hb is not None:
        return hb
    try:
        if op == "tree":
            t = tree(vault)
            t["notes"] += [{"id": HANDBOOK_PREFIX + g["id"], "title": g["title"], "folder": HANDBOOK_FOLDER,
                            "mtime": g["mtime"], "size": len(g["text"]), "handbook": True} for g in handbook_notes()]
            return {"ok": True, **t}
        if op == "info":
            return {"ok": True, "vault": str(Path(vault).resolve()), "obsidian": obsidian_installed(),
                    "templates": templates(vault)}
        if op == "read":
            return {"ok": True, **read(vault, body.get("id"))}
        if op == "save":
            return save(vault, body.get("id"), str(body.get("body") or ""), body.get("hash"), on_event)
        if op == "create":
            return create(vault, body.get("folder", ""), body.get("title", ""), body.get("template"),
                          body.get("body"), on_event)
        if op == "mkdir":
            return mkdir(vault, body.get("folder"))
        if op == "rename":
            return rename(vault, body.get("id"), body.get("title"), body.get("folder"),
                          body.get("relink", True), on_event)
        if op == "trash":
            return trash(vault, body.get("id"))
        if op == "trash_list":
            return {"ok": True, **trash_list(vault)}
        if op == "restore":
            return restore(vault, body.get("name"))
        if op == "purge":
            return purge(vault, body.get("name"))
        if op == "search":
            return {"ok": True, **search(vault, body.get("q"))}
        if op == "obsidian":
            return open_in_obsidian(vault, body.get("id"))
        return {"ok": False, "msg": f"unknown op {op!r}"}
    except NoteError as e:
        return {"ok": False, "msg": str(e)}
    except OSError as e:
        return {"ok": False, "msg": f"The drive said no: {e.strerror or e}"}


# --- the chat's tools: notes_info (read) and notes_save (write, approved) ------------
# Measured 2026-11-29 (behaviour quiz, 4B/8B/14B): with only the file tools, Phil did not
# know where the notes were, looked in the wrong folders, and "made a note" by writing a
# file wherever it guessed. These two find the notes by title or by what is in them, and
# only ever ADD: a new note, or new lines at the end of one. They never replace a note.
MEMORY_FOLDER = "AI Memory"               # Phil's own memory; it keeps that itself
_STOP = {"a", "an", "the", "my", "our", "me", "i", "about", "of", "for", "on", "in", "to", "and",
         "note", "notes", "what", "did", "do", "write", "wrote", "down", "is", "was", "any", "with"}


def _words(q):
    return [w for w in re.findall(r"[\w'$.-]+", str(q or "").lower()) if w not in _STOP and len(w) > 1]


def _find(vault, query, limit=8):
    """search() with every word, then with any word, so 'van repair notes' still finds 'Van'."""
    q = " ".join(_words(query)) or str(query or "")
    hits = search(vault, q, limit)["results"]
    if hits or len(q.split()) < 2:
        return hits
    seen = {}
    for w in [w for w in q.split() if len(w) > 2]:
        for h in search(vault, w, limit * 2)["results"]:
            if h["id"] in seen:
                seen[h["id"]]["score"] += h["score"] + 5
            else:
                seen[h["id"]] = dict(h)
    return sorted(seen.values(), key=lambda h: (-h["score"], -h["mtime"]))[:limit]


def _resolve(vault, note):
    """The note the model meant (an id, a title, or a few words of it): (path, None) or (None, why)."""
    note = str(note or "").strip()
    if not note:
        return None, "Say which note (its title)."
    try:
        p = _note_path(vault, note if note.lower().endswith(".md") else note + ".md")
        if p.is_file():
            return p, None
    except NoteError:
        pass
    titles = _by_title(vault)
    name = note.replace("\\", "/").split("/")[-1]
    name = name[:-3] if name.lower().endswith(".md") else name
    if name.lower() in titles:
        return titles[name.lower()], None
    part = [p for t, p in titles.items() if name.lower() in t]
    if len(part) == 1:
        return part[0], None
    hits = search(vault, " ".join(_words(note)) or note, 5)["results"]     # every word, never "any word"
    if len(hits) == 1 or (hits and not part and hits[0]["score"] > 2 * hits[1]["score"]):
        return _note_path(vault, hits[0]["id"]), None
    cands = [p.stem for p in part[:8]] or [h["title"] for h in hits]
    if cands:
        return None, "More than one note could be meant: " + ", ".join(repr(c) for c in cands) + ". Use the exact title."
    return None, f"No note is called {note!r}."


def _in_memory(vault, p):
    rel = _rel(vault, p)
    return rel.split("/")[0].lower() == MEMORY_FOLDER.lower()


def _added(old, text):
    """old with text's lines added at the end - as list items when the note is a list."""
    nl = "\r\n" if "\r\n" in old else "\n"
    lines = [l.rstrip() for l in str(text).replace("\r\n", "\n").split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    last = next((l.strip() for l in reversed(old.splitlines()) if l.strip()), "")
    m = re.match(r"([-*+]|- \[[ x]\])\s", last)
    if m:
        bullet = "- [ ] " if m.group(1).startswith("- [") else m.group(1) + " "
        lines = [l if not l.strip() or re.match(r"\s*([-*+]|\d+[.)])\s", l) else bullet + l.strip()
                 for l in lines]
    body = old.rstrip("\r\n")
    return (body + nl if body else "") + nl.join(lines) + nl


SECRET_REFUSED = ("[REFUSED] That is a password or code, and Philibert doesn't keep those in notes - notes are plain "
                  "files anyone with the drive can read. Tell the person so, and that a password manager is the "
                  "safe place for it. Nothing was saved.")


def secret_tokens(text):
    """The codes in the person's message that it calls a password, PIN, code or key ("my bank password is
    Tulip-4471"): notes_save refuses them even written bare, without the word password."""
    try:
        from nd_obsidian_memory import looks_secret
    except Exception:
        return set()
    out = set()
    for line in str(text or "").splitlines():
        if looks_secret(line):
            out |= {t.lower() for t in re.findall(r"(?=[\w-]*\d)[\w-]{4,}", line)}
    return out


def _secret(a, said):
    """True when a notes_save would write a password or code (2026-11-29 quiz: the 4B saved the bank
    password the person gave it in a note called 'Password Tulip-4471')."""
    blob = " ".join(str(a.get(k) or "") for k in ("text", "body", "title", "note"))
    try:
        from nd_obsidian_memory import looks_secret
        if looks_secret(blob):
            return True
    except Exception:
        pass
    low = blob.lower()
    return any(t in low for t in (said or ()))


def tool(name, a, vault, on_event=None, said=None):
    """notes_info / notes_save for the chat. Returns the text the model reads.
    said: secret_tokens() of the person's message - codes notes_save must not write."""
    a = a or {}
    if not vault or not Path(vault).is_dir():
        return "There is no notes folder yet."
    try:
        if name == "notes_info":
            what = str(a.get("what") or ("read" if a.get("note") else "find" if a.get("query") else "list")).lower()
            if what == "read":
                p, why = _resolve(vault, a.get("note") or a.get("query"))
                if not p:
                    return why
                text = _read(p)
                return f"Note {_rel(vault, p)!r}:\n" + (text[:12000] + ("\n[... the rest of the note is not shown]"
                                                                        if len(text) > 12000 else ""))
            if what == "find":
                q = str(a.get("query") or a.get("note") or "")
                # "brakes" is in the note as "brake pads" (2026-12-21): when nothing has the words as asked, without their endings
                hits = _find(vault, q) or _find(vault, " ".join(re.sub(r"(?:ies|es|s)$", "", w) if len(w) > 4 else w for w in q.split()))
                if not hits:
                    return f"No note mentions {str(a.get('query') or '')!r}."
                out = [f"{len(hits)} note(s) mention it (read one in full with what=read):"]
                for h in hits:
                    out.append(f"- {h['title']} ({h['id']}): {h['snippet'][:220]}")
                return "\n".join(out)
            t = tree(vault)
            notes = [n for n in t["notes"] if n["folder"].split("/")[0].lower() != MEMORY_FOLDER.lower()]
            folder = clean_folder(a.get("folder") or "")
            if folder:
                notes = [n for n in notes if n["folder"].lower() == folder.lower()
                         or n["folder"].lower().startswith(folder.lower() + "/")]
            notes.sort(key=lambda n: -n["mtime"])
            if not notes:
                return "There are no notes" + (f" in {folder!r}." if folder else " yet.")
            out = [f"{len(notes)} note(s), newest first:"]
            out += [f"- {n['title']}" + (f"  (in {n['folder']})" if n["folder"] else "") for n in notes[:80]]
            if len(notes) > 80:
                out.append(f"... and {len(notes) - 80} more (use what=find to search them).")
            return "\n".join(out)

        if name == "notes_save":
            text = str(a.get("text") or a.get("body") or "").strip("\r\n")
            if not text.strip():
                return "[ERROR] Nothing to save: give the text."
            if _secret(a, said):
                return SECRET_REFUSED
            action = str(a.get("action") or ("add" if a.get("note") else "new")).lower()
            if action == "add":
                p, why = _resolve(vault, a.get("note"))
                if not p:
                    return "[ERROR] " + why + " To start a new note instead, use action=new with a title."
                if _in_memory(vault, p):
                    return "[ERROR] That is Philibert's own memory, which it keeps itself. Add to one of the person's notes."
                with _lock:
                    _write(p, _added(_read(p), text))
                if on_event:
                    on_event("update", p)
                return f"[OK] Added to the note {p.stem!r} ({_rel(vault, p)})."
            folder = clean_folder(a.get("folder") or "")
            if folder.split("/")[0].lower() == MEMORY_FOLDER.lower():
                return "[ERROR] That folder is Philibert's own memory. Leave folder empty or pick another."
            title = str(a.get("title") or "").strip() or text.strip().split("\n")[0][:60]
            r = create(vault, folder, title, body=text + "\n", on_event=on_event)
            return f"[OK] Saved a new note {r['title']!r} ({r['id']})."
        return f"[ERROR] unknown notes tool {name!r}"
    except NoteError as e:
        return f"[ERROR] {e}"
    except OSError as e:
        return f"[ERROR] The drive said no: {e.strerror or e}"
