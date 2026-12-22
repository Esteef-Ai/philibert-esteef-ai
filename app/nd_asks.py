"""Phil's "Ask first" switches (Control Panel > Ask First): which kinds of action Philibert asks about.

The person's choice (2026-11-29): Philibert asks before important actions, with a switch for each kind.
Every switch starts on. Switched off, that kind runs without the approval card and Philibert says what it
did afterwards. What no switch reaches:
  - deleting: the chat has no tool that deletes anything;
  - commands that would harm the computer: refused outright at every setting (the hard blacklist);
  - publishing (publish_app) and anything not listed here: always asked.
"""
KINDS = [
    ("files", "Changes a file on this computer"),
    ("notes", "Writes in your notes"),
    ("apps", "Saves something in your apps (Band Manager)"),
    ("programs", "Starts a program"),
    ("code", "Runs a script it wrote"),
]
_TOOLS = {"write_file": "files", "edit_file": "files", "notes_save": "notes", "band_save": "apps", "recipe_save": "apps",
          "run_script": "code"}


def clean(d):
    """{kind: bool} for every kind; anything else is dropped. Missing or not a dict = ask (True)."""
    d = d if isinstance(d, dict) else {}
    return {k: (d.get(k) is not False) for k, _ in KINDS}


def kind_for(name, program=False):
    """The switch a tool call falls under, or None (always asked). open_item asks only to start a program."""
    if name == "open_item":
        return "programs" if program else None
    return _TOOLS.get(name)


def skip(config, name, program=False):
    """True when the person switched off asking for this kind of call."""
    k = kind_for(name, program)
    return bool(k) and not clean((config or {}).get("ask_before"))[k]


def listing(config):
    on = clean((config or {}).get("ask_before"))
    return [{"id": k, "label": label, "on": on[k]} for k, label in KINDS]
