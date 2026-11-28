"""TabCrafter: a solo guitar recording (.wav / .mp3 / .flac / .ogg) to tablature.

  runtime/<plat>/guitartab/site-py<ver>   its packages (Basic Pitch, librosa, onnxruntime - about
                                         500 MB), set up on first use; the app's own Python runs them
  data/guitartab/<id>/                   one transcription: the recording, meta.json, notes.json
                                         (the notes found - a new BPM or tuning skips finding them
                                         again) and tab.json (the tab, with the person's edits)
  data/guitartab/.trash/<id>             deleted ones

The work is done by nd_guitartab_engine.py in its own process (written and scored on GuitarSet
in the GuitarTab project): it finds the notes, follows the beat from the BPM the person gives
(typed or tapped), and picks a string and fret for every note the way a hand would play it.

The Audio File Splitter on the same page is nd_audiosplit.py (its ops start with split_).

Entry points: handle(body, root, data_dir, internet) for /api/guitartab;
audio_file(data_dir, id) for the page's player.
"""
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

IS_WIN = os.name == "nt"
_NO_WINDOW = 0x08000000 if IS_WIN else 0
ENGINE = Path(__file__).resolve().parent / "nd_guitartab_engine.py"
# resampy 0.4.3+: 0.4.2 imports pkg_resources, which setuptools 81+ no longer has ("does not
# start: No module named 'pkg_resources'", 2026-11-28)
PACKAGES = ["numpy==1.26.4", "scipy==1.13.1", "onnxruntime==1.31.1", "librosa==0.11.0", "soundfile==0.14.0",
            "resampy==0.4.3", "pretty-midi==0.2.11.post0", "mir-eval==0.8.2", "scikit-learn==1.9.1",
            "typing-extensions"]
NO_DEPS = ["basic-pitch==0.4.0"]          # its own list pulls in TensorFlow (1.2 GB), which it doesn't need
AUDIO = {".wav", ".mp3", ".flac", ".ogg"}
MAX_AUDIO = 200 * 2**20
NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLATS = {"Db": "C#", "Eb": "D#", "Gb": "F#", "Ab": "G#", "Bb": "A#", "Cb": "B", "Fb": "E"}
TUNINGS = [            # (id, label, low to high)
    ("standard", "Standard (E A D G B E)", "E A D G B E"),
    ("dropd", "Drop D (D A D G B E)", "D A D G B E"),
    ("halfstep", "Half step down (Eb Ab Db Gb Bb Eb)", "Eb Ab Db Gb Bb Eb"),
    ("dstandard", "D standard (D G C F A D)", "D G C F A D"),
    ("dropc", "Drop C (C G C F A D)", "C G C F A D"),
    ("openg", "Open G (D G D G B D)", "D G D G B D"),
    ("opend", "Open D (D A D F# A D)", "D A D F# A D"),
    ("dadgad", "DADGAD", "D A D G A D"),
    ("7standard", "7-string standard (B E A D G B E)", "B E A D G B E"),
    ("7dropa", "7-string drop A (A E A D G B E)", "A E A D G B E"),
    ("8standard", "8-string standard (F# B E A D G B E)", "F# B E A D G B E"),
    ("8dropE", "8-string drop E (E B E A D G B E)", "E B E A D G B E"),
]
_ID = re.compile(r"^[a-f0-9]{12}$")
_install = {"state": "idle", "line": "", "progress": 0.0, "error": ""}
_jobs = {}                                  # id -> {"state", "step", "error"} while a tab is written
_lock = threading.Lock()


def plat():
    if IS_WIN:
        return "win-x64"
    import platform
    return "mac-arm64" if platform.machine() in ("arm64", "aarch64") else "mac-x64"


def site_dir(root):
    v = sys.version_info
    return Path(root) / "runtime" / plat() / "guitartab" / f"site-py{v.major}{v.minor}"


def installed(root):
    """Set up with this version's package list. A setup from an older list counts as not set up,
    so the Set up button installs the changed packages (e.g. resampy 0.4.2 stopped starting)."""
    try:
        done = json.loads((site_dir(root) / ".philibert-ready").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return done.get("packages") == packages() + NO_DEPS


# --- tunings -------------------------------------------------------------------------------
def parse_tuning(text):
    """'E A D G B E' (low to high), 'E2 A2 ...' or a preset id -> MIDI numbers, or None.
    Without octaves the lowest string goes at or below A2 (7 strings: E2, 8: B1) and each next
    string is the nearest pitch above the one before (the engine's rule)."""
    text = next((t[2] for t in TUNINGS if t[0] == text), text or "")
    toks = re.findall(r"([A-Ga-g])([#b]?)(-?\d)?", text)
    if not 4 <= len(toks) <= 9:
        return None
    lowest = 45 - 5 * max(0, len(toks) - 6)
    out = []
    for letter, acc, octv in toks:
        name = FLATS.get(letter.upper() + acc, letter.upper() + acc)
        pc = NAMES.index(name)
        if octv:
            m = 12 * (int(octv) + 1) + pc
        elif not out:
            m = 36 + pc
            while m > lowest:
                m -= 12
        else:
            m = out[-1] + 1
            while m % 12 != pc:
                m += 1
        out.append(m)
    if any(b <= a for a, b in zip(out, out[1:])) or out[0] < 23 or out[-1] > 76:
        return None
    return out


def note_name(m):
    return NAMES[m % 12] + str(m // 12 - 1)


# --- setting up ----------------------------------------------------------------------------
def _env(tmp=None):
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
    env.update(PYTHONNOUSERSITE="1", PIP_DISABLE_PIP_VERSION_CHECK="1", PYTHONIOENCODING="utf-8")
    if tmp:
        env.update(TEMP=str(tmp), TMP=str(tmp), TMPDIR=str(tmp))
    return env


def packages():
    """PACKAGES for this computer. On a Mac, onnxruntime may be older than the pin: its newest
    builds need macOS 14, and Intel Macs stopped getting builds after 1.23.2, so pip picks the
    newest one this Mac can run (1.16.3 on macOS 10.15 up to 1.31.1 on macOS 14+). The note
    finder's model is the same and gives the same notes on each of those versions."""
    if IS_WIN:
        return list(PACKAGES)
    return ["onnxruntime>=1.16,<=1.31.1" if p.startswith("onnxruntime==") else p for p in PACKAGES]


def mac_too_old():
    """An Apple Silicon Mac on macOS 11 has no scipy build to install: say so plainly."""
    if IS_WIN:
        return ""
    import platform
    ver = platform.mac_ver()[0]
    try:
        major = int(ver.split(".")[0])
    except ValueError:
        return ""
    if plat() == "mac-arm64" and major < 12:
        return ("TabCrafter needs macOS 12 (Monterey) or newer on this Mac (it has macOS " + ver +
                "). Update macOS in System Settings > Software Update, then set TabCrafter up again.")
    return ""


def install(root, say=lambda line, frac=-1: print(line, flush=True)):
    """The packages, into this add-on's own folder (never the app's); safe to run again."""
    old = mac_too_old()
    if old:
        raise RuntimeError(old)
    site = site_dir(root)
    site.mkdir(parents=True, exist_ok=True)
    tmp = site.parent / "_tmp"
    tmp.mkdir(exist_ok=True)
    pip = [sys.executable, "-s", "-m", "pip", "install", "--no-cache-dir", "--no-warn-script-location",
           "--progress-bar", "off", "--upgrade", "--target", str(site)]
    steps = [(packages(), "Getting the note finder's building blocks", 0.05, 0.8), (["--no-deps"] + NO_DEPS, "Getting the note finder", 0.85, 0.1)]
    for pkgs, label, base, span in steps:
        say(label, base)
        p = subprocess.Popen(pip + pkgs, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=_env(tmp),
                             encoding="utf-8", errors="replace", creationflags=_NO_WINDOW)
        n, tail = 0, []
        for line in p.stdout:
            line = line.strip()
            tail = (tail + [line])[-6:]
            if line.startswith(("Collecting", "Downloading", "Installing collected")):
                n += 1
                say(line[:90], base + span * min(0.95, n / 40))
        if p.wait():
            raise RuntimeError("The note finder did not install. Check the Internet connection and try again."
                               + (" (" + tail[-1][:160] + ")" if tail else ""))
    shutil.rmtree(tmp, ignore_errors=True)
    say("Checking it works", 0.97)
    r = _engine(root, "check", {}, timeout=300)
    if not r.get("ok"):
        raise RuntimeError("The note finder installed but does not start: " + r.get("msg", ""))
    (site / ".philibert-ready").write_text(json.dumps({"packages": packages() + NO_DEPS, "when": time.strftime("%Y-%m-%d %H:%M")}),
                                           encoding="utf-8")
    say("TabCrafter is ready.", 1.0)


def install_async(root, internet=True):
    if not internet:
        return {"ok": False, "msg": "Setting up TabCrafter downloads about 150 MB (500 MB on the drive): turn the INTERNET switch on first."}
    with _lock:
        if _install["state"] == "running":
            return {"ok": True}
        _install.update(state="running", line="Starting", progress=0.0, error="")

    def say(line, frac=-1):
        _install["line"] = line
        if frac >= 0:
            _install["progress"] = frac

    def go():
        try:
            install(root, say)
            _install["state"] = "done"
        except Exception as e:
            _install.update(state="error", error=str(e))
    threading.Thread(target=go, daemon=True).start()
    return {"ok": True}


# --- the engine ----------------------------------------------------------------------------
def _engine(root, cmd, job, timeout=900, step=None):
    """Run nd_guitartab_engine.py in app mode; its last line is the JSON answer."""
    args = [sys.executable, "-s", str(ENGINE), "--site", str(site_dir(root)), "app", cmd, json.dumps(job)]
    try:
        p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=_env(),
                             cwd=str(ENGINE.parent), encoding="utf-8", errors="replace", creationflags=_NO_WINDOW)
    except OSError as e:
        return {"ok": False, "msg": str(e)}
    last, tail = None, []
    timer = threading.Timer(timeout, p.kill)
    timer.start()
    try:
        for line in p.stdout:
            line = line.strip()
            if line.startswith("STEP ") and step:
                step(line[5:])
            elif line.startswith("{"):
                last = line
            elif line:
                tail = (tail + [line])[-4:]
        p.wait()
    finally:
        timer.cancel()
    try:
        return json.loads(last) if last else {"ok": False, "msg": (tail[-1] if tail else "no answer")[:300]}
    except ValueError:
        return {"ok": False, "msg": "unreadable answer"}


# --- transcriptions ------------------------------------------------------------------------
def _dir(data_dir, tid):
    if not isinstance(tid, str) or not _ID.match(tid):
        return None
    d = Path(data_dir) / "guitartab" / tid
    return d if d.is_dir() else None


def _meta(d):
    try:
        return json.loads((d / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_meta(d, m):
    (d / "meta.json").write_text(json.dumps(m, indent=1), encoding="utf-8")


def audio_file(data_dir, tid):
    d = _dir(data_dir, tid)
    if not d:
        return None
    return next((f for f in d.iterdir() if f.stem == "recording" and f.suffix.lower() in AUDIO), None)


def _public(d):
    m = _meta(d)
    tid = d.name
    job = _jobs.get(tid)
    return {**m, "id": tid, "has_tab": (d / "tab.json").is_file(),
            "has_audio": any(f.stem == "recording" and f.suffix.lower() in AUDIO for f in d.iterdir()),
            "job": dict(job) if job else None}


def listing(data_dir):
    base = Path(data_dir) / "guitartab"
    out = [_public(d) for d in base.iterdir() if d.is_dir() and _ID.match(d.name)] if base.is_dir() else []
    return sorted(out, key=lambda m: m.get("created", ""), reverse=True)


def _audio_bytes(ext, data_b64):
    """A recording sent by the page -> (".ext", bytes) or (None, why not)."""
    ext = "." + str(ext or "").lower().lstrip(".")
    if ext not in AUDIO:
        return None, "TabCrafter reads .wav, .mp3, .flac and .ogg recordings."
    try:
        data = base64.b64decode(data_b64 or "", validate=True)
    except ValueError:
        return None, "The recording did not arrive whole - try again."
    if not data:
        return None, "That file is empty."
    if len(data) > MAX_AUDIO:
        return None, "That recording is over 200 MB - trim it or save it as an .mp3 first."
    return ext, data


def inbox_dir(data_dir):
    """Philibert's own folder for recordings to make tabs from (inside the app's data folder)."""
    d = Path(data_dir) / "guitartab" / "recordings"
    d.mkdir(parents=True, exist_ok=True)
    return d


def inbox(data_dir):
    d = inbox_dir(data_dir)
    files = sorted((f for f in d.iterdir() if f.is_file() and f.suffix.lower() in AUDIO),
                   key=lambda f: -f.stat().st_mtime)
    return {"ok": True, "folder": str(d),
            "files": [{"name": f.name, "size": f.stat().st_size,
                       "when": time.strftime("%Y-%m-%d %H:%M", time.localtime(f.stat().st_mtime))} for f in files[:200]]}


def open_folder(folder):
    """Show a folder in Explorer / Finder / the file manager."""
    folder = Path(folder)
    if not folder.is_dir():
        return {"ok": False, "msg": "That folder isn't there."}
    try:
        if sys.platform == "win32":
            os.startfile(str(folder))
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(folder)])
        else:
            subprocess.Popen(["xdg-open", str(folder)])
    except OSError as e:
        return {"ok": False, "msg": f"Couldn't open the folder: {e}"}
    return {"ok": True}


def new_name(data_dir):
    taken = {str(m.get("name") or "") for m in listing(data_dir)}
    n = 1
    while f"New tab {n}" in taken:
        n += 1
    return f"New tab {n}"


def exports_dir(data_dir):
    d = Path(data_dir) / "guitartab" / "exports"
    d.mkdir(parents=True, exist_ok=True)
    return d


def export(data_dir, d, body):
    """A tab saved as .txt or .mid into Philibert's exports folder - no dialog, no file name to give.
    The same tab exported again replaces its earlier file."""
    kind = str(body.get("kind") or "")
    if kind not in ("txt", "mid"):
        return {"ok": False, "msg": "TabCrafter saves .txt and .mid."}
    if kind == "txt":
        data = str(body.get("text") or "").encode("utf-8")
    else:
        try:
            data = base64.b64decode(body.get("data") or "", validate=True)
        except ValueError:
            return {"ok": False, "msg": "The MIDI file did not arrive whole - try again."}
        if data[:4] != b"MThd":
            return {"ok": False, "msg": "That isn't a MIDI file."}
    if not data or len(data) > 20 * 2**20:
        return {"ok": False, "msg": "Nothing to save."}
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", str(_meta(d).get("name") or "tab")).strip(" .")[:80] or "tab"
    f = exports_dir(data_dir) / (name + (".tab.txt" if kind == "txt" else ".mid"))
    f.write_bytes(data)
    return {"ok": True, "path": str(f), "name": f.name, "folder": str(f.parent)}


def create_empty(data_dir):
    """A new tab straight away, with no recording yet: no dialog, no file name to give."""
    tid = uuid.uuid4().hex[:12]
    d = Path(data_dir) / "guitartab" / tid
    d.mkdir(parents=True)
    _save_meta(d, {"name": new_name(data_dir), "file": "", "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                   "strings": 6, "tuning": "standard", "tuning_notes": parse_tuning("standard"),
                   "bpm": None, "time": [4, 4], "edited": False})
    return {"ok": True, "id": tid, "item": _public(d)}


def attach(data_dir, d, body):
    """Give a tab its recording: sent by the page (dropped, chosen or recorded) or one from
    Philibert's recordings folder. A tab still called "New tab N" takes the recording's name."""
    if audio_file(data_dir, d.name):
        return {"ok": False, "msg": "This tab already has its recording - make a new tab for another one."}
    src = str(body.get("inbox") or "")
    if src:
        f = inbox_dir(data_dir) / Path(src).name          # a name in that folder, never a path elsewhere
        if not f.is_file() or f.suffix.lower() not in AUDIO:
            return {"ok": False, "msg": "That recording isn't in the folder any more."}
        if f.stat().st_size > MAX_AUDIO:
            return {"ok": False, "msg": "That recording is over 200 MB - trim it or save it as an .mp3 first."}
        ext, stem = f.suffix.lower(), f.stem
        shutil.copyfile(f, d / ("recording" + ext))
    else:
        ext, data = _audio_bytes(body.get("ext"), body.get("data"))
        if ext is None:
            return {"ok": False, "msg": data}
        (d / ("recording" + ext)).write_bytes(data)
        stem = re.sub(r"\.[^.]+$", "", str(body.get("name") or "")).strip()
    m = _meta(d)
    stem = re.sub(r"\s+", " ", stem).strip()[:80]
    if stem and re.fullmatch(r"New tab \d+", str(m.get("name") or "")):
        m["name"] = stem
    m["file"] = (stem or "recording") + ext
    _save_meta(d, m)
    return {"ok": True, "item": _public(d)}


def create(data_dir, name, ext, data_b64):
    ext = "." + str(ext or "").lower().lstrip(".")
    if ext not in AUDIO:
        return {"ok": False, "msg": "TabCrafter reads .wav, .mp3, .flac and .ogg recordings."}
    try:
        data = base64.b64decode(data_b64 or "", validate=True)
    except ValueError:
        return {"ok": False, "msg": "The recording did not arrive whole - try again."}
    if not data:
        return {"ok": False, "msg": "That file is empty."}
    if len(data) > MAX_AUDIO:
        return {"ok": False, "msg": "That recording is over 200 MB - trim it or save it as an .mp3 first."}
    tid = uuid.uuid4().hex[:12]
    d = Path(data_dir) / "guitartab" / tid
    d.mkdir(parents=True)
    (d / ("recording" + ext)).write_bytes(data)
    name = re.sub(r"\s+", " ", str(name or "Untitled")).strip()[:80] or "Untitled"
    _save_meta(d, {"name": name, "file": name + ext, "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                   "strings": 6, "tuning": "standard", "tuning_notes": parse_tuning("standard"),
                   "bpm": None, "time": [4, 4], "edited": False})
    return {"ok": True, "id": tid, "item": _public(d)}


def transcribe(root, data_dir, tid, settings):
    d = _dir(data_dir, tid)
    if not d:
        return {"ok": False, "msg": "That recording is gone."}
    if not installed(root):
        return {"ok": False, "msg": "TabCrafter isn't set up on this computer yet."}
    tuning = parse_tuning(str(settings.get("tuning") or ""))
    if not tuning:
        return {"ok": False, "msg": "That tuning can't be read: give 4 to 9 notes, low string first, e.g. D A D G B E."}
    try:
        bpm = float(settings.get("bpm"))
    except (TypeError, ValueError):
        bpm = 0
    if not 30 <= bpm <= 300:
        return {"ok": False, "msg": "Give the tempo first: type the BPM (30-300) or tap it."}
    ts = settings.get("time") or [4, 4]
    try:
        num, den = int(ts[0]), int(ts[1])
    except (TypeError, ValueError, IndexError):
        num, den = 4, 4
    if not (1 <= num <= 12 and den in (2, 4, 8)):
        return {"ok": False, "msg": "That time signature isn't one TabCrafter writes (try 4/4, 3/4 or 6/8)."}
    with _lock:
        if any(j["state"] == "running" for j in _jobs.values()):
            return {"ok": False, "msg": "Another tab is being written - this one can start when it's done."}
        _jobs[tid] = {"state": "running", "step": "notes", "error": ""}
    m = _meta(d)
    m.update(strings=len(tuning), tuning=str(settings.get("tuning")), tuning_notes=tuning, bpm=round(bpm, 2),
             time=[num, den], steady=bool(settings.get("steady")))
    _save_meta(d, m)
    audio = audio_file(data_dir, tid)
    job = {"audio": str(audio), "tuning": tuning, "bpm": bpm, "time": [num, den], "steady": bool(settings.get("steady")),
           "cache": str(d / "notes.json"), "out": str(d / "tab.new.json")}

    def go():
        try:
            r = _engine(root, "transcribe", job, step=lambda s: _jobs[tid].update(step=s))
            if r.get("ok"):
                (d / "tab.new.json").replace(d / "tab.json")
                m2 = _meta(d)
                m2.update(edited=False, written=time.strftime("%Y-%m-%d %H:%M:%S"))
                _save_meta(d, m2)
                _jobs.pop(tid, None)
            else:
                _jobs[tid] = {"state": "error", "step": "", "error": r.get("msg") or "The tab could not be written."}
        except Exception as e:
            _jobs[tid] = {"state": "error", "step": "", "error": str(e)}
    threading.Thread(target=go, daemon=True).start()
    return {"ok": True, "item": _public(d)}


_TECH = re.compile(r"(h|p|/|\\|~|x|b(?:[0-9]|[12][0-9]|30))\??")    # hammer, pull, slides, vibrato, muted, bend to fret N


def _clean_items(items, n_strings):
    """The page's edited tab: only the shape it sent us, with frets on real strings."""
    out = []
    if not isinstance(items, list) or len(items) > 50000:
        return None
    for it in items:
        if not isinstance(it, dict) or it.get("kind") not in ("note", "rest", "tie"):
            return None
        try:
            tick, ticks = int(it["tick"]), int(it["ticks"])
            frets = [[int(s), int(f)] for s, f in (it.get("frets") or [])]
        except (KeyError, TypeError, ValueError):
            return None
        if tick < 0 or not 1 <= ticks <= 96 or any(not (0 <= s < n_strings and 0 <= f <= 30) for s, f in frets):
            return None
        if len({s for s, _ in frets}) != len(frets):
            return None
        row = {"tick": tick, "ticks": ticks, "kind": it["kind"], "sym": str(it.get("sym", ""))[:4], "frets": frets}
        tech = it.get("tech")
        if tech and it["kind"] == "note":
            if not isinstance(tech, dict):
                return None
            on = {str(s) for s, _ in frets}
            tech = {str(k): str(v) for k, v in tech.items() if str(k) in on and _TECH.fullmatch(str(v))}
            if tech:
                row["tech"] = tech
        out.append(row)
    return out


# --- Ask: questions and plain-word edits, with the local model ---------------------------------
# The model never picks frets itself: it answers and names edit steps (EDIT_OPS); the code below
# does the fret maths, so an edit is always playable, keeps every note's timing and can be undone.
MAX_FRET = 24
EDIT_OPS = """Edit steps you may use (bars are numbered from 1; leave "bars" out for the whole tab):
  {"op": "position", "bars": [from, to], "fret": N}       play those bars around fret N (N to N+4), same notes
  {"op": "strings", "bars": [from, to], "side": "low"}     same notes on the lower strings ("high" for the higher strings)
  {"op": "transpose", "bars": [from, to], "semitones": N}  move the notes up (N > 0) or down (N < 0); 12 = an octave
  {"op": "tuning", "tuning": "D A D G B E"}                retune the guitar (low string first, same number of strings), same notes
  {"op": "clear", "bars": [from, to]}                      remove the notes in those bars (they become rests)
  {"op": "technique", "bar": B, "beat": 2.5, "string": S, "tech": "hammer-on"}   mark the note at that bar, beat and string
      (string numbered 1 = highest; tech = hammer-on, pull-off, slide, bend, half bend, vibrato, muted or none)"""
_KEYS_MAJ = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
_KEYS_MIN = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]


def _key_guess(pitches):
    """The likeliest key from how long each pitch class sounds (Krumhansl profiles)."""
    hist = [0.0] * 12
    for m, w in pitches:
        hist[m % 12] += w
    if not any(hist):
        return ""
    best = None
    for root in range(12):
        for prof, kind in ((_KEYS_MAJ, "major"), (_KEYS_MIN, "minor")):
            score = sum(hist[(root + i) % 12] * prof[i] for i in range(12))
            if best is None or score > best[0]:
                best = (score, NAMES[root] + " " + kind)
    return best[1]


def _hard_bars(items, bt, tpb, top=3):
    """The bars that ask most of the hands: fast notes, wide stretches, big jumps along the neck.
    -> [(bar number, why)] hardest first."""
    score, why, last = {}, {}, None
    for it in items:
        if it.get("kind") != "note" or not it.get("frets"):
            continue
        b = it["tick"] // bt + 1
        fr = [f for _, f in it["frets"] if f > 0]
        sc = score.get(b, 0.0) + (tpb / max(1, it["ticks"])) * 0.5          # notes faster than a beat
        reasons = why.setdefault(b, set())
        if it["ticks"] * 4 <= tpb:
            reasons.add("fast notes")
        if fr and max(fr) - min(fr) >= 4:
            sc += max(fr) - min(fr) - 2
            reasons.add("a wide stretch")
        if fr and last is not None and abs(sum(fr) / len(fr) - last) >= 5:
            sc += 2
            reasons.add("a big jump along the neck")
        if len(it["frets"]) >= 4:
            sc += 1
            reasons.add("full chords")
        if fr:
            last = sum(fr) / len(fr)
        score[b] = sc
    best = sorted(score, key=lambda b: -score[b])[:top]
    return [(b, ", ".join(sorted(why[b])) or "many notes") for b in best if score[b] > 0]


def tab_text(tab, items, tuning, focus=()):
    """The tab as short text for the model: one line per bar, each note as name(string.fret) at its
    beat. Bars in `focus` always go in; the rest stop at a size a small model can read."""
    bt = int(tab.get("bar_ticks") or 48)
    tpb = int(tab.get("tpb") or 12)
    ts = tab.get("time") or [4, 4]
    S = len(tuning)
    by_bar, pitches = {}, []
    for it in items:
        if it.get("kind") != "note" or not it.get("frets"):
            continue
        b = it["tick"] // bt + 1
        beat = round((it["tick"] % bt) / tpb + 1, 2)
        tech = it.get("tech") or {}
        notes = " ".join(f"{note_name(tuning[s] + f)}({S - s}.{f}{_tech_word(tech.get(str(s), ''))})"
                         for s, f in sorted(it["frets"], key=lambda x: -x[0]))
        by_bar.setdefault(b, []).append(f"{beat:g}:{notes}")
        pitches += [(tuning[s] + f, it["ticks"]) for s, f in it["frets"]]
    n_bars = max((it["tick"] // bt for it in items), default=-1) + 1
    hard = _hard_bars(items, bt, tpb)
    head = (f"Tuning (low string first): {' '.join(note_name(m) for m in tuning)}. "
            f"Strings are numbered the way guitarists do: 1 = the highest string, {S} = the lowest. "
            f"Each note is written name(string.fret) after its beat in the bar, with its technique if it has one. "
            f"Time {ts[0]}/{ts[1]}, {tab.get('bpm')} BPM, {n_bars} bars. "
            f"FACTS worked out from the notes (use these, don't guess): key = {_key_guess(pitches) or 'unknown'}; "
            f"hardest bars = {', '.join(f'bar {b} ({why})' for b, why in hard) or 'none stand out'}.")
    lines, size = [], 0
    for b in range(1, n_bars + 1):
        line = f"bar {b}: " + ("  ".join(by_bar[b]) if b in by_bar else "(rest)")
        if size > 6000 and b not in focus:
            if not lines or lines[-1] != "...":
                lines.append("...")
            continue
        lines.append(line)
        size += len(line)
    return head + "\n" + "\n".join(lines), n_bars


def _tech_word(v):
    v = v.rstrip("?")
    if not v:
        return ""
    return " " + ({"h": "hammer-on", "p": "pull-off", "/": "slide up", "\\": "slide down", "~": "vibrato", "x": "muted"}.get(v)
                  or f"bend to fret {v[1:]}")


def _bars(op, n_bars):
    """An edit step's bar range as 0-based (first, last), clamped; the whole tab without one."""
    b = op.get("bars")
    try:
        if isinstance(b, (int, float)):
            b = [b, b]
        lo, hi = int(b[0]), int(b[-1])
    except (TypeError, ValueError, IndexError, KeyError):
        return 0, max(0, n_bars - 1)
    lo, hi = sorted((lo, hi))
    return max(0, lo - 1), min(max(0, n_bars - 1), hi - 1)


def _place(pitches, tuning, cost):
    """Strings and frets for pitches sounding together: one note per string, every fret 0-24,
    lowest total cost (plus a stretch penalty past 4 frets). -> [[string, fret]] or None."""
    S = len(tuning)
    opts = [[(s, m - tuning[s]) for s in range(S) if 0 <= m - tuning[s] <= MAX_FRET] for m in pitches]
    if any(not o for o in opts):
        return None
    order = sorted(range(len(pitches)), key=lambda i: len(opts[i]))
    best = [None, None]

    def go(k, used, chosen, total):
        if best[0] is not None and total >= best[0]:
            return
        if k == len(order):
            fr = [f for _, f in chosen if f > 0]
            stretch = (max(fr) - min(fr)) if fr else 0
            t = total + (10 * (stretch - 4) if stretch > 4 else 0)
            if best[0] is None or t < best[0]:
                best[0], best[1] = t, list(chosen)
            return
        i = order[k]
        for s, f in opts[i]:
            if s not in used:
                chosen.append((s, f))
                go(k + 1, used | {s}, chosen, total + cost(s, f))
                chosen.pop()
    go(0, frozenset(), [], 0.0)
    return sorted([list(x) for x in best[1]]) if best[1] else None


def _set_technique(items, tuning, bar_ticks, op, tpb=12):
    """Ask's "technique" step: the note at a bar, beat and string gets (or loses) a technique."""
    S = len(tuning)
    word = str(op.get("tech") or "").lower()
    try:
        bar, beat, string = int(op.get("bar")), float(op.get("beat") or 1), int(op.get("string"))
    except (TypeError, ValueError):
        return "a technique without its bar, beat and string"
    s = S - string
    if not 0 <= s < S:
        return f"a technique on string {string} (this guitar has {S})"
    tick = (bar - 1) * bar_ticks + round((beat - 1) * tpb)
    near = [it for it in items if it["kind"] == "note" and any(x == s for x, _ in it["frets"]) and abs(it["tick"] - tick) <= tpb // 2]
    if not near:
        return f"no note on string {string} at bar {bar}, beat {beat:g}"
    it = min(near, key=lambda x: abs(x["tick"] - tick))
    f = next(f for x, f in it["frets"] if x == s)
    if "none" in word or "remove" in word or not word:
        (it.get("tech") or {}).pop(str(s), None)
        if not it.get("tech"):
            it.pop("tech", None)
        return f"removed the technique at bar {bar}, beat {beat:g}"
    if "hammer" in word:
        code = "h"
    elif "pull" in word:
        code = "p"
    elif "slide" in word:
        i = items.index(it)
        prev = next((pf for x in reversed(items[:i]) if x["kind"] == "note" for ps, pf in x["frets"] if ps == s), None)
        code = "\\" if prev is not None and prev > f else "/"
    elif "half" in word and "bend" in word:
        code = f"b{f + 1}"
    elif "bend" in word:
        code = f"b{f + 2}"
    elif "vib" in word:
        code = "~"
    elif "mute" in word or "dead" in word or word == "x":
        code = "x"
    else:
        return f"a technique TabCrafter doesn't write ({word})"
    if code.startswith("b") and int(code[1:]) > 30:
        return "a bend past fret 30"
    it.setdefault("tech", {})[str(s)] = code
    return f"marked the note at bar {bar}, beat {beat:g}, string {string} as {_tech_word(code).strip()}"


def apply_edits(items, tuning, bar_ticks, edits):
    """Carry out the model's edit steps. -> (items, tuning, what was done, what could not be done)."""
    items = [dict(it, frets=[list(x) for x in it.get("frets") or []], **({"tech": dict(it["tech"])} if it.get("tech") else {}))
             for it in items]
    tuning = list(tuning)
    S = len(tuning)
    n_bars = max((it["tick"] // bar_ticks for it in items), default=-1) + 1
    done, skipped = [], []
    for op in (edits[:8] if isinstance(edits, list) else []):
        if not isinstance(op, dict):
            continue
        kind = str(op.get("op") or "")
        lo, hi = _bars(op, n_bars)
        whole = (lo, hi) == (0, max(0, n_bars - 1))
        where = "the whole tab" if whole else (f"bar {lo + 1}" if lo == hi else f"bars {lo + 1}-{hi + 1}")
        new_tuning, shift, pos, side = tuning, 0, 0, "low"
        if kind == "tuning":
            t = parse_tuning(str(op.get("tuning") or ""))
            if not t or len(t) != S:
                skipped.append(f"retune to {op.get('tuning')!r} (it needs {S} notes, low string first)")
                continue
            new_tuning, lo, hi = t, 0, max(0, n_bars - 1)
        elif kind == "transpose":
            try:
                shift = max(-24, min(24, int(op.get("semitones"))))
            except (TypeError, ValueError):
                skipped.append("a transpose without a number of semitones")
                continue
        elif kind == "position":
            try:
                pos = max(0, min(MAX_FRET - 4, int(op.get("fret"))))
            except (TypeError, ValueError):
                skipped.append("a position without a fret")
                continue
        elif kind == "strings":
            side = "high" if str(op.get("side")).lower().startswith("h") else "low"
        elif kind == "technique":
            msg = _set_technique(items, tuning, bar_ticks, op)
            (done if msg.startswith("marked") or msg.startswith("removed") else skipped).append(msg)
            continue
        elif kind != "clear":
            skipped.append(f"an edit TabCrafter can't do ({kind or 'no step named'})")
            continue
        before = [dict(it, frets=[list(x) for x in it["frets"]], **({"tech": dict(it["tech"])} if it.get("tech") else {}))
                  for it in items]
        changed = lost = 0
        hand = None                                    # where the hand is: keeps re-fretted notes close together
        for it in items:
            b = it["tick"] // bar_ticks
            if not lo <= b <= hi:
                continue
            if kind == "clear":
                if it["kind"] in ("note", "tie"):
                    it.update(kind="rest", frets=[])
                    it.pop("tech", None)
                    changed += 1
                continue
            if it["kind"] != "note" or not it["frets"]:
                continue
            old = {s for s, _ in it["frets"]}
            tech_at = {tuning[s] + f + shift: ((it.get("tech") or {}).get(str(s), ""), s) for s, f in it["frets"]}
            pitches = [tuning[s] + f + shift for s, f in it["frets"]]
            here = hand if hand is not None else sum(f for _, f in it["frets"]) / len(it["frets"])
            if kind == "position":
                def cost(s, f, pos=pos):
                    if pos <= f <= pos + 4:
                        return 0.01 * s
                    if f == 0 and pos <= 3:
                        return 0.5
                    return 2 * min(abs(f - pos), abs(f - pos - 4))
            elif kind == "strings":
                def cost(s, f, side=side):
                    return (s if side == "low" else (S - 1 - s)) + 0.15 * f + (2 if f > 15 else 0)
            else:                                      # transpose / tuning: stay near the hand and the old strings
                def cost(s, f, here=here, old=old):
                    return (0.4 * abs(f - here) if f > 0 else 0.3) + (0 if s in old else 0.8)
            placed = _place(pitches, new_tuning, cost)
            if placed is None:
                lost += 1
                continue
            if sorted(it["frets"]) != placed or kind == "transpose":
                changed += 1
            it["frets"] = placed
            tech = {}
            for s2, f2 in placed:                       # each note keeps its technique (a bend keeps its size)
                v, s_was = tech_at.get(new_tuning[s2] + f2, ("", s2))
                if v.rstrip("?") in ("h", "p", "/", "\\") and s2 != s_was:
                    v = ""                              # a hammer-on or slide can't cross to another string
                if v.startswith("b"):
                    old_f = next(f0 for s0, f0 in before[items.index(it)]["frets"] if tuning[s0] + f0 + shift == new_tuning[s2] + f2)
                    v = f"b{f2 + int(v[1:].rstrip('?')) - old_f}" + ("?" if v.endswith("?") else "")
                if v:
                    tech[str(s2)] = v
            if tech:
                it["tech"] = tech
            else:
                it.pop("tech", None)
            fr = [f for _, f in placed if f > 0]
            if fr:
                hand = sum(fr) / len(fr) if hand is None else 0.6 * hand + 0.4 * sum(fr) / len(fr)
        names = " ".join(note_name(m) for m in new_tuning)
        if kind == "tuning":
            if lost:                                   # all or nothing: never half retuned
                items = before
                skipped.append(f"retune to {names}: {lost} note(s) are lower than that guitar can play, so nothing was changed")
                continue
            tuning = new_tuning
            done.append(f"retuned to {names}, same notes ({changed} re-fretted)")
            continue
        label = {"position": f"moved {where} to around fret {pos}",
                 "strings": f"moved {where} onto the {side}er strings",
                 "transpose": f"moved {where} {'up' if shift > 0 else 'down'} {abs(shift)} semitone{'' if abs(shift) == 1 else 's'}",
                 "clear": f"removed the notes in {where}"}[kind]
        done.append(f"{label} ({changed} changed)")
        if lost:
            skipped.append(f"{lost} note(s) in {where} have no fret on this guitar after that, so they stayed as they were")
    return items, tuning, done, skipped


def _ask_json(llm, messages):
    text = str(llm(messages) or "").strip()
    if not text or text.startswith("[Ollama error") or text == "[No response]":
        raise RuntimeError(text[:200] or "no answer")
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        try:
            r = json.loads(m.group(0))
            if isinstance(r, dict):
                return r
        except ValueError:
            pass
    return {"answer": text, "edits": []}


ASK_SYSTEM = """You help a guitarist with a tab TabCrafter wrote from their recording.
Answer in plain, friendly words, briefly (a few sentences). Talk about bars by number.
For the key and the hardest bars, use the FACTS line exactly; for anything else, only say what the tab shows.
When you list edit steps, say what you're changing in one short sentence (TabCrafter adds what it did).
Only list edit steps for their newest message: changes asked for earlier are already done.
If they ask you to change the tab, don't write frets yourself: list edit steps and TabCrafter carries them out.
""" + EDIT_OPS + """
Reply with JSON only: {"answer": "what you say to them", "edits": [ ...edit steps, or [] when nothing should change ]}"""


def ask(tab, items, tuning, question, llm, model_name, history=None):
    question = re.sub(r"\s+", " ", str(question or "")).strip()[:600]
    if not question:
        return {"ok": False, "msg": "Type a question or a change first."}
    if not llm:
        return {"ok": False, "msg": "Ask needs a chat model on this drive - add one in Philibert's Models, then try again."}
    bt = int(tab.get("bar_ticks") or 48)
    focus = {int(n) for n in re.findall(r"\b(\d{1,4})\b", question)}
    text, _ = tab_text(tab, items, tuning, focus)
    msgs = [{"role": "system", "content": ASK_SYSTEM}, {"role": "user", "content": "The tab:\n" + text}]
    for h in (history or [])[-4:]:
        if isinstance(h, dict) and h.get("q") and h.get("a"):
            msgs += [{"role": "user", "content": str(h["q"])[:600]},
                     {"role": "assistant", "content": json.dumps({"answer": str(h["a"])[:1200], "edits": []})}]
    facts = text.split("\n", 1)[0]
    facts = facts[facts.find("FACTS"):] if "FACTS" in facts else ""
    msgs.append({"role": "user", "content": (facts + "\n\n" if facts else "") + question})
    try:
        r = _ask_json(llm, msgs)
    except Exception as e:
        return {"ok": False, "msg": f"The model ({model_name}) didn't answer: {e}"}
    answer = str(r.get("answer") or "").strip()[:3000]
    edits = r.get("edits") if isinstance(r.get("edits"), list) else []
    out = {"ok": True, "answer": answer or "(no answer)", "model": model_name, "changed": False, "done": [], "skipped": []}
    if edits:
        new_items, new_tuning, done, skipped = apply_edits(items, tuning, bt, edits)
        out.update(done=done, skipped=skipped)
        if new_items != items or new_tuning != list(tuning):
            out.update(changed=True, items=new_items, tuning=new_tuning)
    return out


def handle(body, root, data_dir, internet=True, assistant=None):
    op = str(body.get("op") or "")
    if op.startswith("split_"):              # the Audio File Splitter (needs none of the note finder)
        import nd_audiosplit
        return nd_audiosplit.handle(body, data_dir)
    if op == "status":
        model = ""
        if body.get("assistant") and assistant:        # only when the page asks: listing models takes a moment
            try:
                model = assistant()[1]
            except Exception:
                model = ""
        return {"ok": True, "installed": installed(root), "install": dict(_install), "internet": bool(internet),
                "assistant": model,
                "tunings": [{"id": i, "label": label, "notes": parse_tuning(t)} for i, label, t in TUNINGS]}
    if op == "install":
        return install_async(root, internet)
    if op == "list":
        return {"ok": True, "items": listing(data_dir)}
    if op == "create":
        if not body.get("data"):
            return create_empty(data_dir)
        return create(data_dir, body.get("name"), body.get("ext"), body.get("data"))
    if op == "inbox":
        return inbox(data_dir)
    if op == "inbox_open":
        return open_folder(inbox_dir(data_dir))
    if op == "exports_open":
        return open_folder(exports_dir(data_dir))
    if op == "tuning":
        t = parse_tuning(str(body.get("text") or ""))
        return {"ok": bool(t), "notes": t, "names": [note_name(m) for m in t] if t else []}
    tid = body.get("id")
    d = _dir(data_dir, tid)
    if op in ("get", "estimate", "transcribe", "save", "rename", "delete", "ask", "attach", "export") and not d:
        return {"ok": False, "msg": "That tab is gone."}
    if op == "attach":
        return attach(data_dir, d, body)
    if op == "export":
        return export(data_dir, d, body)
    if op in ("estimate", "transcribe") and not audio_file(data_dir, tid):
        return {"ok": False, "msg": "Add the recording first: record it, drop it here, or pick one from the recordings folder."}
    if op == "get":
        tab = None
        try:
            tab = json.loads((d / "tab.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        return {"ok": True, "item": _public(d), "tab": tab}
    if op == "estimate":
        if not installed(root):
            return {"ok": False, "msg": "TabCrafter isn't set up on this computer yet."}
        r = _engine(root, "estimate", {"audio": str(audio_file(data_dir, tid))}, timeout=180)
        return r if r.get("ok") else {"ok": False, "msg": "Couldn't hear a steady beat - tap the tempo instead."}
    if op == "transcribe":
        return transcribe(root, data_dir, tid, body)
    if op == "ask":
        try:
            tab = json.loads((d / "tab.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"ok": False, "msg": "Write the tab first, then ask about it."}
        tuning = body.get("tuning") or tab.get("tuning") or []
        if not (isinstance(tuning, list) and 4 <= len(tuning) <= 9 and all(isinstance(x, int) and 10 <= x <= 100 for x in tuning)):
            return {"ok": False, "msg": "That tab's tuning can't be read."}
        items = _clean_items(body.get("items") if body.get("items") is not None else tab.get("items"), len(tuning))
        if items is None:
            return {"ok": False, "msg": "That tab couldn't be read."}
        llm, model = assistant() if assistant else (None, "")
        return ask(tab, items, tuning, body.get("q"), llm, model, body.get("history"))
    if op == "save":
        m = _meta(d)
        try:
            tab = json.loads((d / "tab.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"ok": False, "msg": "There's no tab to save yet."}
        tuning = body.get("tuning")
        if tuning is not None:                 # retuned by Ask: same number of strings only
            if not (isinstance(tuning, list) and len(tuning) == len(tab.get("tuning") or []) and
                    all(isinstance(x, int) and 10 <= x <= 100 for x in tuning)):
                return {"ok": False, "msg": "That tuning couldn't be saved."}
            tab["tuning"] = tuning
            preset = next((i for i, _, t in TUNINGS if parse_tuning(t) == tuning), None)
            m.update(tuning=preset or " ".join(note_name(x) for x in tuning), tuning_notes=tuning, strings=len(tuning))
        items = _clean_items(body.get("items"), len(tab.get("tuning") or []))
        if items is None:
            return {"ok": False, "msg": "That edit couldn't be saved."}
        tab["items"] = items
        tmp = d / "tab.json.tmp"
        tmp.write_text(json.dumps(tab), encoding="utf-8")
        tmp.replace(d / "tab.json")
        m["edited"] = True
        _save_meta(d, m)
        return {"ok": True}
    if op == "rename":
        m = _meta(d)
        m["name"] = re.sub(r"\s+", " ", str(body.get("name") or "")).strip()[:80] or m.get("name", "Untitled")
        _save_meta(d, m)
        return {"ok": True, "item": _public(d)}
    if op == "delete":
        if _jobs.get(tid, {}).get("state") == "running":
            return {"ok": False, "msg": "Wait for the tab to finish, then delete it."}
        trash = Path(data_dir) / "guitartab" / ".trash"
        trash.mkdir(parents=True, exist_ok=True)
        d.replace(trash / tid)
        return {"ok": True}
    return {"ok": False, "msg": "unknown op"}
