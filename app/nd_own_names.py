"""The names in the person's own records, found in a message.

"How long does the lemon cake go in the oven for?" and "How many people does The Anchor hold?" have no word that says "look it up":
Phil took them for general knowledge and answered without his tools (quiz, 2026-12-22, every model, every time). Their own records
know better: "lemon cake" is a recipe in Yes Chef!, "The Anchor" is a venue in Band Manager.

  found(data_dir, text) -> [(name, what it is, the tool that has it)]      reads only, never creates a file
"""
import json
import re
import sqlite3
from pathlib import Path

_BAND = (("venues", "name", "a venue"), ("contacts", "name", "a contact"), ("songs", "title", "a song"), ("tours", "name", "a tour"),
         ("setlists", "name", "a setlist"), ("gigs", "title", "a gig"))
_TEACH = (("classes", "name", "a class"), ("students", "name", "a student"))
_SMALL = set("a an the of and or in on at to for with my our your his her their is it from by no new old one two".split())


def _rows(path, tables):
    """-> [(name, what)] from a database that is there; a missing table or column is simply skipped."""
    out = []
    if not Path(path).is_file():
        return out
    import nd_band
    con = nd_band._open(path, timeout=1)                     # its own way of opening: a Mac needs other locks on this drive
    try:
        for table, col, what in tables:
            try:
                out += [(str(r[0]), what) for r in con.execute(f'SELECT "{col}" FROM {table} WHERE deleted=0 LIMIT 3000') if r[0]]
            except sqlite3.Error:
                continue
    finally:
        con.close()
    return out


def names(data_dir):
    d, out = Path(data_dir), []
    try:
        f = d / "yeschef" / "db.json"
        if f.is_file():
            kept = json.loads(f.read_text(encoding="utf-8")).get("recipes") or {}
            out += [(str(r.get("name")), "a recipe", "recipe_info") for r in (kept.values() if isinstance(kept, dict) else kept)
                    if isinstance(r, dict) and r.get("name")]
    except (OSError, ValueError, AttributeError):
        pass
    try:
        import nd_bands
        reg = d / "bands" / "bands.json"
        out += [(n, w, "band_info") for n, w in _rows(nd_bands.db_path(d) if reg.is_file() else d / "band.db", _BAND)]
    except (OSError, sqlite3.Error, ValueError, KeyError):
        pass
    try:
        out += [(n, w, "teach_info") for n, w in _rows(d / "yoteach.db", _TEACH)]
    except (OSError, sqlite3.Error):
        pass
    return out


def look(name, what):
    """The arguments that open this record with its tool."""
    kind = {"a venue": "venues", "a contact": "contacts", "a song": "songs", "a tour": "tours", "a setlist": "setlists", "a gig": "gigs",
            "a class": "classes", "a student": "students"}.get(what, "read")
    return {"what": kind, "query": name}


def _words(s):
    return re.findall(r"[\w']+", str(s or "").replace("\u2019", "'"))


def _named(name, text, low):
    """The whole name; two of its words side by side ("the lemon cake" for "Aunt Rosa's Lemon Cake"); or the first name of a
    person, a name of one word - then only written with its capital: a song called "Home" is not every home."""
    w = _words(name)
    if not w:
        return False
    said = " ".join(low)
    if len(w) > 1:
        if f" {' '.join(w).lower()} " in f" {said} ":
            return True
        pairs = [(a.lower(), b.lower()) for a, b in zip(w, w[1:]) if a.lower() not in _SMALL and b.lower() not in _SMALL]
        return any(f" {a} {b} " in f" {said} " for a, b in pairs)
    return len(w[0]) > 3 and w[0][:1].isupper() and bool(re.search(rf"(?<=[\w,;:'\"] ){re.escape(w[0])}\b", text))


def found(data_dir, text, most=4):
    text = str(text or "")[:2000]
    low, out, seen = [x.lower() for x in _words(text)], [], set()
    for name, what, tool in names(data_dir):
        first = _words(name)[:1] if what in ("a contact", "a student") else []
        hit = _named(name, text, low) or (first and len(first[0]) > 2 and first[0][:1].isupper() and re.search(rf"\b{re.escape(first[0])}\b", text)
                                          and first[0].lower() not in _SMALL)
        if hit and (name.lower(), tool) not in seen:
            seen.add((name.lower(), tool))
            out.append((name, what, tool))
            if len(out) >= most:
                break
    return out
