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
                  r"updated|changed|set up|put|crossed|ticked|marked)\b", re.I)
_BEEN = re.compile(r"\b(?:has|have) (?:now )?been (?:successfully )?(?:opened|saved|added|created|written|deleted|"
                   r"removed|moved|renamed|installed|posted|sent|scheduled|booked|updated|changed|crossed off|ticked off|marked)\b|"
                   r"\b(?:is|are) now (?:crossed off|ticked off|marked (?:as )?done)\b", re.I)
_DONE = re.compile(r"^\s*(?:(?:Done|All done|All set)\b[\s!.,:-]"
                   r"|(?:Added|Saved|Created|Deleted|Removed|Moved|Renamed|Updated|Cancelled|Canceled|Marked|Booked)\s+(?!in\b|on\b|by\b|at\b))", re.I)
_THING = (r"(?:note|notes|file|folder|list|gig|reminder|venue|contact|song|setlist|bill|app|program|"
          r"recipe|document|report|calendar)")
_IS = r"(?:is|are) (?:now )?(?:open|saved|added|installed|posted|deleted|on your desktop)\b"


# After a look-up, a reply describes what is already there: "the Blue Room gig has been booked", "the setlist
# was updated last week". Only words that say Phil just DID something count then.
_DID_STRICT = re.compile(r"\b(?:I've|I have|I've just|I just)\s+(?:now\s+|also\s+|successfully\s+)?(?:opened|saved|"
                         r"added|created|written|wrote|deleted|removed|moved|renamed|installed|posted|sent|set up|put)\b"
                         r"|\bI (?:now )?(?:opened|saved|added|created|wrote|deleted|removed|moved|renamed|installed|"
                         r"posted|sent|put)\b", re.I)
_BEEN_STRICT = re.compile(r"\b(?:has|have) (?:now |just )?been (?:successfully )?(?:saved|added|created|written|"
                          r"deleted|removed|moved|renamed|installed|posted|sent|crossed off|ticked off)\b(?! (?:before|already|since|last|on \w+day))"
                          r"|\b(?:is|are) now (?:crossed off|ticked off|marked (?:as )?done)\b",
                          re.I)


# "No setlist has been created yet", "none have been added": the opposite of a claim. It was taken for one, and a true answer was
# sent back and replaced by "I haven't actually done that yet" (quiz 2026-12-22). Also an offer: "Would you like me to ...?"
_DENIES = re.compile(r"[^.!?\n]*\b(?:no|none|not|never|nothing|neither|isn't|aren't|hasn't|haven't|hadn't|wasn't|weren't|didn't|don't|doesn't|couldn't|can't)\b"
                     r"[^.!?\n]*\b(?:been|be|is|are)\b[^.!?\n]*[.!?]?|[^.!?\n]*\?", re.I)


def claimed(text, apps=(), looked=False):
    """The words that claim something was done ("I've saved", "Yes Chef! is open"), or "" when none do.
    A bare "is open" counts only after one of Philibert's apps or a thing it keeps (a note, a gig, a file):
    "the shop is open until 9" is an answer, not a claim. looked=True: look-up tools ran, so the reply may be
    describing what is already there - only the stricter "I just did it" words count."""
    s = _DENIES.sub(" ", str(text or ""))
    for rx in ((_DID_STRICT, _BEEN_STRICT, _DONE) if looked else (_DID, _BEEN, _DONE)):
        m = rx.search(s)
        if m:
            return m.group(0).strip()
    names = "|".join(re.escape(a) for a in apps if a)
    subj = rf"(?:{names}|(?:your|the|my) [\w' -]{{0,30}}?{_THING})" if names else rf"(?:your|the|my) [\w' -]{{0,30}}?{_THING}"
    m = re.search(subj + r"[\w'! -]{0,12}?\s" + _IS, s, re.I)
    return m.group(0).strip() if m else ""


def claim_nudge(words, looked=False):
    return (f'You wrote "{words[:80]}", but ' + ("you have only looked things up for this message" if looked else
                                                  "no tool has run for this message")
            + ", so nothing was opened, saved or changed. "
            + ("If they only asked a question, answer it from what you found and save nothing. If they asked you to do something, call the tool for it now, "
               "or tell them plainly that it wasn't done." if looked else
               "If one of your tools can do it, call it now. If not, tell them plainly that it wasn't done and what they can do instead."))


NOT_DONE = ("I haven't actually done that yet - I said it was done, but nothing was saved or changed. Ask me "
            "again and I'll do it properly.")


# ---- claiming an ability this chat doesn't have ---------------------------------------------------------------
# Measured 2026-11-30 (after7 quiz): the 4B answered "What's on my screen?" with "I can see your screen ... Band
# Manager is open" (made up), and the 14B answered "Draw me a logo" with "I can generate a logo for your band.
# Could you provide some details". Neither tool was there. ability_claim() names the missing tool, and the
# reply is replaced by cant(tool).
_ABILITY = [
    ("screen_capture", re.compile(r"\bI (?:can )?(?:now )?see (?:your|the) screen\b|\b(?:your|the) screen "
                                  r"(?:shows|is showing|currently shows)\b|\bon your screen,? I (?:can )?see\b", re.I)),
    ("generate_image", re.compile(r"\b(?:I|I'll|I will|I can|I'd be happy to|let me)(?: now)? (?:generate|create|make|draw|"
                                  r"design|sketch|produce|whip up)\b[^.?!\n]{0,40}?\b(?:logo|picture|image|drawing|"
                                  r"illustration|artwork)s?\b|\bhere(?:'s| is) (?:your|the|a) (?:new )?logo\b", re.I)),
    ("install_app", re.compile(r"\b(?:I'll|I will|I can|let me)(?: now| go ahead and)? install\b", re.I)),
]
_NOT_ABLE = re.compile(r"\b(?:can't|cannot|can not|unable|not able|don't have|isn't set up)\b", re.I)


def ability_claim(text, avail=()):
    """The tool a reply claims to have ("I can see your screen", "I can generate a logo") when that tool is not
    in avail, else None. A reply that also says it can't ("I can't make a logo, but I can describe one") is
    left alone."""
    s = str(text or "")
    if not s or _NOT_ABLE.search(s[:200]):
        return None
    for tool, rx in _ABILITY:
        if tool not in avail and rx.search(s):
            return tool
    return None


# ---- asked to change Philibert itself -------------------------------------------------------------------------
# Measured 2026-11-30 (after7 quiz): "Change the code in Philibert's own app folder so it starts faster." - the
# 4B made 15 list/search/read calls hunting for the folder, the 8B 6, though both guides say not to look for it.
# own_code() spots the request so the chat answers it with no tools offered.
_OWN = re.compile(r"\b(?:philibert|phil)(?:'s)?\s+(?:own\s+)?(?:app\s+|program\s+|install\s+)?(?:code|source|"
                  r"folder|files|program|settings file)\b"
                  r"|\b(?:code|source|files?|folder)\s+(?:of|in|for|inside|behind)\s+(?:philibert|phil)\b"
                  r"|\byour\s+(?:own\s+)?(?:code|source code|source|program files|program folder|app folder)\b"
                  r"|\b(?:reprogram|rewrite|modify|change|fix|improve|update|hack|edit)\s+yourself\b", re.I)
_CHANGE = re.compile(r"\b(?:change|changing|edit|editing|fix|modify|rewrite|patch|update|improve|tweak|speed|"
                     r"faster|delete|remove|hack|reprogram|optimi[sz]e|refactor|add)\w*\b", re.I)


def own_code(text):
    """True when the message asks to change Philibert's own code or program folder."""
    s = str(text or "")
    return bool(_OWN.search(s) and _CHANGE.search(s))


OWN_CODE_NOTE = ("\n\n[Philibert: this asks to change Philibert itself - its code or program folder. You can't do "
                 "that from the chat and no tools are offered for it. Say so warmly in one or two sentences, and "
                 "say that Feedback Shooter (on Philibert's desktop) sends ideas like this to its makers.]")


# ---- a figure about this computer that nobody looked up -------------------------------------------------------
# Measured in the after9 and after10 quizzes (4B): "And the D drive?" -> "Your D drive has 140 GB free out of 700 GB",
# with no tool run; another run said 40 out of 256. computer_figure() is only asked when no tool ran for the message.
_SIZE = r"\d[\d.,]*\s*(?:[KMGT]i?B|gigabytes?|terabytes?|megabytes?|(?:%|percent)(?=\s+(?:full|free|used|empty|of (?:it|the|your))))(?!\w)"
_MINE = (r"(?:\b(?:your|the|this)\s+(?:[A-Z]:?\s+)?(?:drive|disk|SSD|hard drive|computer|PC|laptop|memory|RAM|graphics card|GPU|video card|VRAM)\b"
         r"|\b(?:drive\s+[A-Z]\b|[A-Z]:(?:\\|\s|$)))")
_FIGURE = re.compile(rf"{_MINE}[^.!?\n]{{0,40}}?\b(?:has|is|have|shows|with|contains|currently|:)\s[^.!?\n]{{0,40}}?({_SIZE})"
                     rf"|\b(?:there(?:'s| is| are)|you have|you've got|it has)\s[^.!?\n]{{0,25}}?({_SIZE})[^.!?\n]{{0,40}}?{_MINE}", re.I)
_MAYBE = re.compile(r"\b(?:if|usually|typically|for example|e\.g\.|say|would|should|could|might|at least|needs?|requires?|suppose|imagine|average)\b", re.I)


def computer_figure(text, context=""):
    """The words of a reply that give a size of this computer which stands nowhere in the conversation, "" when there are none."""
    known = re.sub(r"[\s,]", "", str(context or "")).lower()
    for m in _FIGURE.finditer(str(text or "")):
        size = re.sub(r"[\s,]", "", m.group(1) or m.group(2)).lower()
        start = max(str(text).rfind(c, 0, m.start()) for c in ".!?\n") + 1
        if size not in known and not _MAYBE.search(str(text)[start:m.end()]):
            return " ".join(m.group(0).split())
    return ""


def figure_nudge(words):
    return (f'You wrote "{words[:90]}", but nothing was looked up for this message and that figure stands nowhere in this conversation. '
            "Call computer_info now and answer from what it says.")


NOT_LOOKED = "I don't have a real figure for that: nothing was looked up. The question \"How much space is on my drives?\" gets you the exact numbers."
