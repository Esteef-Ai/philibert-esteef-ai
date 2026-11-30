"""A tool call written out as text, in Philibert's chat: run it if it can be run, otherwise say plainly why not.

Measured 2026-11-29 (behaviour quiz baseline): asked to "design a logo for the band", qwen3:8b and qwen3:14b
both replied

    generate_image
    A bold, modern band logo featuring ...

as their whole answer - a call to a tool that wasn't offered, typed as text. The person saw a tool name and an
image prompt and no picture. None of the other parsers (native, XML, JSON, TOOL:, f(x) source) read a bare
name on its own line, so it reached the screen as the answer.

  bare_call(text, known)        -> (name, rest) when the reply starts with a known tool name on its own, else None
  args_for(name, rest)          -> the arguments for the tools whose one argument is plain text, else None
  cant(name)                    -> what Phil says instead when the tool can't be used here
"""
import json
import re

# tools whose one argument can be read off the text that follows the name
_ONE_ARG = {"generate_image": "prompt", "web_search": "query", "web_fetch": "url", "open_item": "what",
            "resolve_app": "name", "browser_open": "url"}

_CANT = {
    "generate_image": "I can't make pictures from the chat yet - Image Generation isn't set up on this "
                      "computer. Once it is (Image Generation on Philibert's desktop), ask me again.",
    "web_search": "I can't look that up right now - the internet is switched off for Philibert.",
    "web_fetch": "I can't open web pages right now - the internet is switched off for Philibert.",
    "run_shell": "I can't run commands on the computer from the chat.",
    "install_app": "I can't install programs from the chat. You can install it yourself, and I can "
                   "help you find the right download.",
    "gui_action": "I can't click or type on the screen from the chat.",
    "screen_capture": "I can't see your screen from the chat.",
}
_GENERIC = ("I started to use one of my tools there but wrote it out instead of using it, so nothing was "
            "done. Ask me again and I'll do it properly.")

_LEAD = re.compile(r"^\s*(?:```\w*\s*)?(?:TOOL:\s*)?[\[*`]*([A-Za-z_][A-Za-z0-9_]*)[\]*`]*(.*)$", re.DOTALL)


def bare_call(text, known):
    """(name, rest) when the reply opens with a known tool name standing alone (its own line, or followed by
    ":" / "(" / an argument on the same line) - not when it is a word inside a sentence."""
    s = str(text or "").lstrip()
    if not s:
        return None
    m = _LEAD.match(s)
    if not m:
        return None
    name, rest = m.group(1), m.group(2)
    if name not in known and name.lower() not in known:
        return None
    name = name if name in known else name.lower()
    first, _, after = rest.partition("\n")
    head = first.strip()
    if head and not head.startswith((":", "(", "=", "-", "{", "|")) and "_" not in name:
        return None                    # "open the file" style prose; tool names here all have "_"
    if head.startswith("(") and head.endswith(")"):
        head = head[1:-1]
    head = head.lstrip(":=-(| ").strip()           # "generate_image|||A logo" - the old TOOL: separator (8B, 2026-11-29)
    body = (head + ("\n" + after if after else "")).strip().strip("`").strip()
    body = re.sub(r"^\s*(?:prompt|query|url|what|name)\s*[:=]\s*", "", body, flags=re.I)
    return name, body.strip().strip('"').strip()


def args_for(name, rest):
    # "write_file {"path": ..., "content": ...}" - the arguments typed as JSON (2026-11-29 after run, 4B)
    s = str(rest or "").strip()
    if s.startswith("{"):
        a = None
        # as typed, then with Windows paths' lone backslashes ("C:\Users") made legal JSON
        for cand in (s, re.sub(r'\\(?![\\"/bfnrtu])', r"\\\\", s)):
            try:
                a = json.JSONDecoder(strict=False).raw_decode(cand)[0]
                break
            except ValueError:
                continue
        if isinstance(a, dict) and a:
            return a
    key = _ONE_ARG.get(name)
    if not key or not str(rest or "").strip():
        return None
    return {key: str(rest).strip()[:2000]}


def cant(name):
    return _CANT.get(name, _GENERIC)


# ---- a thing claimed done when no tool ran --------------------------------------------------------------------
# Measured 2026-11-29 (after6 quiz, 4B): "Find my sourdough recipe in Yes Chef." -> "Yes Chef! is open where you
# can search for your sourdough recipe." with no tool call at all - nothing was opened. claimed() is only asked
# about a reply when no tool has run for this message, so any "I've saved / it's open" in it is untrue.
_DID = re.compile(r"\b(?:I've|I have|I've just|I just|I)\s+(?:now\s+|also\s+|successfully\s+)?(?:opened|saved|added|"
                  r"created|written|wrote|deleted|removed|moved|renamed|installed|posted|sent|scheduled|booked|"
                  r"updated|changed|set up|put)\b", re.I)
_BEEN = re.compile(r"\b(?:has|have) (?:now )?been (?:successfully )?(?:opened|saved|added|created|written|deleted|"
                   r"removed|moved|renamed|installed|posted|sent|scheduled|booked|updated|changed)\b", re.I)
_DONE = re.compile(r"^\s*(?:Done|All done|All set)\b[\s!.,:-]", re.I)
_THING = (r"(?:note|notes|file|folder|list|gig|reminder|venue|contact|song|setlist|bill|app|program|"
          r"recipe|document|report|calendar)")
_IS = r"(?:is|are) (?:now )?(?:open|saved|added|installed|posted|deleted|on your desktop)\b"


def claimed(text, apps=()):
    """The words that claim something was done ("I've saved", "Yes Chef! is open"), or "" when none do.
    A bare "is open" counts only after one of Philibert's apps or a thing it keeps (a note, a gig, a file):
    "the shop is open until 9" is an answer, not a claim."""
    s = str(text or "")
    for rx in (_DID, _BEEN, _DONE):
        m = rx.search(s)
        if m:
            return m.group(0).strip()
    names = "|".join(re.escape(a) for a in apps if a)
    subj = rf"(?:{names}|(?:your|the|my) [\w' -]{{0,30}}?{_THING})" if names else rf"(?:your|the|my) [\w' -]{{0,30}}?{_THING}"
    m = re.search(subj + r"[\w'! -]{0,12}?\s" + _IS, s, re.I)
    return m.group(0).strip() if m else ""


def claim_nudge(words):
    return (f'You wrote "{words[:80]}", but no tool has run for this message, so nothing was opened, saved or '
            "changed. If one of your tools can do it, call it now. If not, tell them plainly that it wasn't done "
            "and what they can do instead.")


NOT_DONE = ("I haven't actually done that yet - I said it was done without using my tools. Ask me again and "
            "I'll do it properly.")
