r"""Copy the ND files Philibert runs on from the NeuralDock source into app/.

NeuralDock (the ND3 folder beside this repo, or ND_SOURCE) is where the code is
written and tested; this repo is what drives get. Run, review `git diff`,
commit, push - then each drive's Update button pulls it.

    python dev/sync_app.py

Privacy: Philibert ships with its branding and nothing else of the developer's.
Every copied file is scrubbed of the developer's own folder names (they only
appear in comments, examples and non-portable defaults), and the sync REFUSES
to finish if anything personal is left - an email, the Windows user name, a
personal drive folder or the vault's name. Memory, chats, notes, the vault,
config and history are never copied: only the code files listed below.
"""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))      # dev/patching.py

REPO = Path(__file__).resolve().parent.parent
ND = Path(os.environ.get("ND_SOURCE") or (REPO.parent / "ND3"))
APP = REPO / "app"
FILES = ["NeuralDock_launcher.py", "NeuralDock_ui.html", "elena_ui.html", "elena_mark.js",
         "nd_philibert.py", "nd_github.py", "nd_notes.py", "nd_chats.py", "nd_retro_desktop.py", "nd_retro_vault.py", "nd_band.py", "nd_imagegen.py", "nd_files.py", "nd_feedback.py", "nd_board.py", "nd_sched.py", "nd_bands.py", "nd_gigcal.py", "nd_yoteach.py", "nd_guitartab.py", "nd_guitartab_engine.py", "nd_audiosplit.py", "nd_tray.py", "nd_spacemap.py", "nd_voice.py", "nd_tubeloader.py", "nd_qr.py", "nd_winfront.py", "nd_yeschef.py", "nd_yeschef_ocr.ps1", "nd_docbuild.py", "nd_modelshare.py", "nd_sync.py", "nd_browser.py", "nd_build_plan.py", "nd_design_review.py",
         "nd_placement.py", "nd_memory_index.py", "nd_obsidian_memory.py", "nd_gpu.py",
         "nd_reskin.py", "nd_test_probe.py", "nd_gui_smoke.py", "ui_house_style.md", "nd_app_icon.py", "nd_open.py", "nd_guides.py", "nd_fakecall.py", "nd_asks.py", "nd_websearch.py", "nd_reminders.py", "nd_outside.py", "nd_phil_chat.py", "nd_phil_facts.py", "nd_own_names.py"]
DIRS = ["live", "guides"] # live: Philibert Chat (Elena Live); guides: what Philibert reads to troubleshoot each app
TEXT = {".py", ".html", ".js", ".css", ".svg", ".md", ".json", ".txt"}

# The developer's folders -> neutral placeholders. Each is applied in its \, \\
# and / spellings. Case is kept where code compares paths case-insensitively
# ("G:\TMP" / "g:\tmp" stay a matching pair).
SCRUB = [
    (r"G:\!Ai\ND-Portable", r"D:\Portable"),
    (r"G:\!!Obsidian", r"D:\Obsidian"),
    (r"G:\EsteefAi", r"D:\AI"),
    (r"T:\EsteefAi", r"D:\AI"),
    (r"T:\HereticModel", r"D:\Models"),
    (r"T:\NeuralDock", r"D:\NeuralDock"),
    (r"T:\ComfyUI", r"D:\ComfyUI"),
    (r"G:\AI_Chat_Models", r"D:\Models"),
    (r"G:\GolfItMapMaker", r"D:\Projects\MapMaker"),
    (r"G:\TMP", r"D:\Temp"),
    (r"g:\tmp", r"d:\temp"),
    (r"C:\Heretic", r"C:\Tools\Heretic"),
    ("GolfItMapMaker", "MapMaker"),
    ("golfit_main", "mapmaker_main"),
    ("golfit_gui", "mapmaker_gui"),
    ("!!Obsidian", "Obsidian"),
]

# Anything matching these after the scrub stops the sync.
PERSONAL = re.compile(
    r"sskro\w*|\bSteve\b|@gmail\.com|Users[\\/]+sskro|!!Obsidian|ClaudeWorks|GolfIt|"
    r"[GT]:[\\/]+(?:EsteefAi|TMP|AI_Chat_Models|!Ai|!!|ComaToast|ElenaLive|Heretic)|"
    r"C:[\\/]+Heretic", re.I)


def spellings(a, b):
    yield a, b
    if "\\" in a:
        yield a.replace("\\", "\\\\\\\\"), b.replace("\\", "\\\\\\\\")   # escaped twice (JSON in a string)
        yield a.replace("\\", "\\\\"), b.replace("\\", "\\\\")
        yield a.replace("\\", "/"), b.replace("\\", "/")


def scrub(text):
    for a, b in SCRUB:
        for x, y in spellings(a, b):
            text = text.replace(x, y)
    return text


def addons(app=None):
    """What only the Philibert family has (dev/patching.py): the repo's own files (shared/) and counted
    edits to the copies. Idempotent: an edited file carries its marker and is left alone the next time.
    -> problems."""
    import patching
    app = Path(app or APP)
    for dst, text in patching.shared_files().items():
        p = app / dst
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text.encode("utf-8"))
    problems = []
    import re as _re
    for ruleset, marker in patching.APP_ADDONS:   # each set's edits leave its marker word in the file
        by_file = {}
        for rule in ruleset:
            by_file.setdefault(rule[0], []).append(rule)
        for rel, rules in by_file.items():
            p = app / rel
            if not p.is_file():
                problems.append(f"edit: {rel} is not in app/")
                continue
            raw = p.read_bytes().decode("utf-8")
            if _re.search(marker, raw):
                continue
            crlf = "\r\n" in raw
            texts = {rel: raw.replace("\r\n", "\n")}
            bad = patching.apply(texts, rules)
            if bad:
                problems += bad
                continue
            out = texts[rel].replace("\n", "\r\n") if crlf else texts[rel]
            p.write_bytes(out.encode("utf-8"))
    return problems


def main():
    if "--addons-only" in sys.argv:
        bad = addons()
        print("\n".join(["ADD-ONS NOT APPLIED:"] + ["  " + b for b in bad]) if bad else "add-ons applied to app/")
        sys.exit(1 if bad else 0)
    if not ND.is_dir():
        sys.exit(f"NeuralDock source not found at {ND} (set ND_SOURCE)")
    APP.mkdir(exist_ok=True)
    problems = []
    rels = list(FILES)
    for d in DIRS:
        rels += [p.relative_to(ND).as_posix() for p in sorted((ND / d).rglob("*"))
                 if p.is_file() and "__pycache__" not in p.parts]
        # a file removed from ND goes from app/ too (a retired theme's stylesheet, say)
        keep = set(rels) | set(__import__("patching").SHARED.values())    # the repo's own files stay
        for old in sorted((APP / d).rglob("*")) if (APP / d).is_dir() else []:
            if old.is_file() and old.relative_to(APP).as_posix() not in keep:
                old.unlink()
                print("removed", old.relative_to(APP).as_posix())
    for f in rels:
        dst = APP / f
        dst.parent.mkdir(parents=True, exist_ok=True)
        raw = (ND / f).read_bytes()
        if Path(f).suffix.lower() not in TEXT:
            dst.write_bytes(raw)              # fonts, images: nothing to scrub
            continue
        out = scrub(raw.decode("utf-8"))
        for m in PERSONAL.finditer(out):
            line = out.count("\n", 0, m.start()) + 1
            problems.append(f"{f}:{line}: {m.group(0)}")
        dst.write_bytes(out.encode("utf-8"))
    problems += addons()
    gone = sorted(p.name for p in APP.iterdir() if p.is_file() and p.name not in FILES
                  and p.name not in {Path(d).name for d in __import__("patching").SHARED.values()})
    if problems:
        print("PERSONAL DATA LEFT - add a SCRUB entry or remove it at the source:")
        for p in problems:
            print("  " + p)
        sys.exit(1)
    print(f"synced {len(rels)} files from {ND}, scrubbed, nothing personal left"
          + (f"; not in the list any more: {gone}" if gone else ""))


if __name__ == "__main__":
    main()
