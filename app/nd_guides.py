"""Phil's app guides: how one of Philibert's apps works, given to the chat only when it is about that app.

  guides/<app>.md     front matter "app:" (the app's name) and "words:" (comma-separated words or phrases
                      that mean the person is talking about it), then the guide itself - short, with
                      examples, written for the model. Guides without "words:" (yeschef.md, tubeloader.md)
                      are read inside their own app and never here.

Measured why (2026-11-29 behaviour quiz): the models used the app tools badly in the same ways - filters
the tool can't read ("status=confirmed|hold"), saving when only asked a question, database ids in replies.
Rules for every app in Phil's always-on prompt would cost every request (and a 4B model reasons worse
with a longer prompt), so each app's rules come in only when the message is about that app: at most
MAX_GUIDES guides, each cut at MAX_CHARS.
"""
import re
from pathlib import Path

GUIDES = Path(__file__).resolve().parent / "guides"
MAX_GUIDES, MAX_CHARS = 2, 2600
_FRONT = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n?", re.DOTALL)
_cache = {}


def load(folder=None):
    """[{id, app, words (compiled), text}] for every guide with words, re-read when a file changes."""
    d = Path(folder) if folder else GUIDES
    out = []
    for p in sorted(d.glob("*.md")) if d.is_dir() else []:
        try:
            m = p.stat().st_mtime
        except OSError:
            continue
        hit = _cache.get(str(p))
        if not hit or hit[0] != m:
            text = p.read_text(encoding="utf-8", errors="replace")
            fm = _FRONT.match(text)
            meta = {}
            if fm:
                for line in fm.group(1).splitlines():
                    k, _, v = line.partition(":")
                    meta[k.strip().lower()] = v.strip()
            words = [w.strip() for w in meta.get("words", "").split(",") if w.strip()]
            rx = re.compile(r"\b(" + "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in words) + r")\b", re.I) \
                if words else None
            hit = (m, {"id": p.stem, "app": meta.get("app") or p.stem, "words": rx,
                       "text": text[fm.end():].strip() if fm else text.strip()})
            _cache[str(p)] = hit
        if hit[1]["words"] is not None:
            out.append(hit[1])
    return out


def pick(text, history=None, folder=None):
    """The guides this message is about, most mentions first."""
    probe = " ".join([str(text or "")] + [str(h) for h in (history or [])[-1:]])
    scored = []
    for g in load(folder):
        n = len(g["words"].findall(str(text or ""))) * 2 + len(g["words"].findall(probe))
        if n:
            scored.append((n, g))
    scored.sort(key=lambda s: -s[0])
    return [g for _, g in scored[:MAX_GUIDES]]


def block(text, history=None, folder=None):
    """The system-prompt text for this message ("" when it is about none of the apps)."""
    gs = pick(text, history, folder)
    if not gs:
        return ""
    parts = []
    for g in gs:
        body = g["text"]
        if len(body) > MAX_CHARS:
            body = body[:MAX_CHARS].rsplit("\n", 1)[0]
        parts.append(f"HOW {g['app'].upper()} WORKS (Philibert's guide - follow it over your own guesses):\n{body}")
    return "\n\n" + "\n\n".join(parts) + "\n"
