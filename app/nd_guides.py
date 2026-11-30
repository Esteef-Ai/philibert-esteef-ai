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
MAX_ALWAYS = 3800
# "always: small" guides replace the "always: yes" ones for models this size or smaller (billions of
# parameters). Measured 2026-11-29 after4: with the full How Phil works (3.2K) the 4B looped on one call,
# rewrote a file three times and answered "latest Python" from memory - 43/51 while the 8B rose to 47.
SMALL_B = 5.0
_SIZE = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)b\b", re.I)
# guides read inside their own app, which name no app themselves
TITLES = {"tubeloader": "Android Bully", "yeschef": "Yes Chef!"}          # "always: yes" guides (how Phil works, its tools): in every request that has tools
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
                       "always": meta.get("always", "").lower() in ("yes", "true", "1"),
                       "small": meta.get("always", "").lower() == "small",
                       # general guides (this computer, the internet ...) give way to an app's own on a tie
                       "general": meta.get("general", "").lower() in ("yes", "true", "1"),
                       "title": meta.get("title") or meta.get("app") or p.stem, "mtime": m,
                       "text": text[fm.end():].strip() if fm else text.strip()})
            _cache[str(p)] = hit
        if hit[1]["words"] is not None and not hit[1]["always"] and not hit[1].get("small"):
            out.append(hit[1])
    return out


def small_model(name):
    """True for a model of SMALL_B billion parameters or fewer, read from its name ("qwen3.5:4b")."""
    m = _SIZE.search(str(name or "").split("/")[-1])
    return bool(m) and float(m.group(1)) <= SMALL_B


def always(folder=None, small=False):
    """How Phil works and its tools, in every request that has tools: the "always: yes" guides, or for a
    small model the "always: small" ones (the full ones when there is no short version)."""
    load(folder)
    d = Path(folder) if folder else GUIDES
    mine = [h[1] for k, h in sorted(_cache.items()) if Path(k).parent == d and Path(k).exists()]
    short = [g for g in mine if g.get("small")]
    return short if small and short else [g for g in mine if g["always"]]


def handbook(folder=None):
    """Every guide, for Phil's Handbook in Notes: [{id, title, text, mtime}] - the in-app ones too."""
    d = Path(folder) if folder else GUIDES
    load(folder)
    out = []
    for p in sorted(d.glob("*.md")) if d.is_dir() else []:
        h = _cache.get(str(p))
        if not h:
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            fm = _FRONT.match(text)
            meta = dict(line.partition(":")[::2] for line in fm.group(1).splitlines()) if fm else {}
            meta = {k.strip().lower(): v.strip() for k, v in meta.items()}
            h = (p.stat().st_mtime, {"id": p.stem, "title": meta.get("title") or meta.get("app") or TITLES.get(p.stem, p.stem),
                                     "always": meta.get("always", "").lower() in ("yes", "true", "1"),
                                     "mtime": p.stat().st_mtime, "text": text[fm.end():].strip() if fm else text.strip()})
        g = h[1]
        title = g["title"] if g["title"] != g["id"] else TITLES.get(g["id"], g["id"])
        out.append({"id": g["id"], "title": title, "text": g["text"], "mtime": g["mtime"], "always": g["always"],
                    "small": bool(g.get("small"))})
    out.sort(key=lambda g: (not g["always"], not g["small"], g["title"].lower()))
    return out


def pick(text, history=None, folder=None):
    """The guides this message is about, most mentions first."""
    probe = " ".join([str(text or "")] + [str(h) for h in (history or [])[-1:]])
    scored = []
    for g in load(folder):
        n = len(g["words"].findall(str(text or ""))) * 2 + len(g["words"].findall(probe))
        if n:
            scored.append((n - 0.5 if g.get("general") else n, g))
    scored.sort(key=lambda s: -s[0])
    return [g for _, g in scored[:MAX_GUIDES]]


def block(text, history=None, folder=None, model=None):
    """The system-prompt text for this message ("" when it is about none of the apps)."""
    parts = []
    for g in always(folder, small=small_model(model)):   # how Phil works: every request that has tools
        body = g["text"]
        if len(body) > MAX_ALWAYS:
            body = body[:MAX_ALWAYS].rsplit("\n", 1)[0]
        parts.append(f"{g['title'].split(' (')[0].upper()} (Philibert's own handbook - follow it):\n{body}")
    for g in pick(text, history, folder):
        body = g["text"]
        if len(body) > MAX_CHARS:
            body = body[:MAX_CHARS].rsplit("\n", 1)[0]
        parts.append(f"HOW {g['app'].upper()} WORKS (Philibert's guide - follow it over your own guesses):\n{body}")
    if not parts:
        return ""
    return "\n\n" + "\n\n".join(parts) + "\n"
