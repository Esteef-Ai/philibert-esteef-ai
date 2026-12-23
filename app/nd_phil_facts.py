"""What Phil may state or save about the person's own things (2026-12-21).

  unsaid(name, args, heard)       -> (args without the details nobody gave, [their names]). "Add a new song called Paper Boats"
                                     was saved with a key, a tempo and a length the model made up.
  own_figure(text, asked, known)  -> the words of a reply that put a figure on the person's own recipe, gig, bill ... which stands
                                     nowhere in the conversation, "" when there are none.
  offers_to_look(text, found)     -> the words with which a reply asks leave to look something up. Looking changes nothing: do it.

heard / known: everything the person said, what the tools returned, and what was said before - as one text.
Whatever cannot be judged is left alone: a dropped true detail is worse than a kept doubtful one, so only values of a kind that is
plainly there or plainly not (numbers, times, addresses, a key) are looked at.
"""
import re

_WORDS = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
                                     "eighteen nineteen twenty".split())}
_WORDS.update({"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100, "thousand": 1000,
               "half": 0.5, "quarter": 0.25, "dozen": 12, "couple": 2, "a": 1, "an": 1, "noon": 12, "midnight": 0})
_NUM = re.compile(r"(\d[\d,]*(?:\.\d+)?|\.\d+)\s*(k\b)?", re.I)
_CLOCK = re.compile(r"\b(\d{1,2})[:.](\d{2})\b")


def numbers(text, articles=True):
    """Every number a text gives, also in words and as minutes and seconds. articles: "a pinch" is one of them."""
    s, out = str(text or "").lower(), set()
    for m in _NUM.finditer(s):
        try:
            n = float(m.group(1).replace(",", "").rstrip("."))
        except ValueError:
            continue
        out |= {n, n * 1000} if m.group(2) else {n}
    for a, b in _CLOCK.findall(s):
        out |= {float(a) * 60 + float(b), float(a) + float(b) / 60}
    for a, b in re.findall(r"\b(\d+)\s*/\s*(\d+)\b", s):
        if float(b):
            out.add(float(a) / float(b))
    for w in re.findall(r"[a-z]+", s):
        if w in _WORDS and (articles or w not in ("a", "an")):
            out.add(float(_WORDS[w]))
    for tens, one in re.findall(r"\b(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)[ -](one|two|three|four|five|six|seven|eight|nine)\b", s):
        out.add(float(_WORDS[tens] + _WORDS[one]))
    for one, big in re.findall(r"\b([a-z]+)\s+(hundred|thousand)\b", s):
        if one in _WORDS:
            out.add(float(_WORDS[one] * _WORDS[big]))
    return out


def no_small_numbers(text):
    return re.sub(r"(?<![\d.,:/-])\d{1,2}(?![\d.,:/-]*\d)|\b(?:" + "|".join(w for w in _WORDS if w not in ("a", "an")) + r")\b", " ", str(text or ""), flags=re.I)


def _near(v, have):
    return any(abs(v - h) <= max(0.011, abs(v) * 0.001) for h in have)


def _given(v, have):
    """v was said, or is one step of arithmetic from it: minutes for seconds or hours, kilos for grams, a price times how many."""
    if _near(v, have) or any(_near(v, {h * f for h in have}) for f in (60, 3600, 1000)):
        return True
    small = [h for h in have if 0 < h <= 10000][:40]
    return any(_near(v, {a * b, a + b, a - b, a / b, a * 60 + b}) for a in small for b in small if a != b or v == a * b)


def _float(v):
    try:
        return float(str(v).replace(",", "").strip("$£€ "))
    except ValueError:
        return None


_COUNTS = {"capacity", "fee", "set_length", "bpm", "length_sec", "price", "cost", "stock", "qty", "amount"}
_CLOCKS = {"set_time", "load_in"}
_LETTERS = {"email", "phone", "website"}
_NAMES = {"address", "city", "person"}


def _ok(field, v, heard, have):
    low = heard.lower()
    if v in (None, "", []) or isinstance(v, bool):
        return True
    if field in _COUNTS:
        n = _float(v)
        return n is None or n == 0 or _given(n, have)
    if field in _CLOCKS:
        m = _CLOCK.match(str(v).strip())
        h = float(m.group(1)) if m else None
        return h is None or _near(h, have) or _near(h - 12, have) or _near(h + 12, have) or any(w in low for w in ("noon", "midday", "midnight"))
    if field in _LETTERS:
        flat = lambda t: re.sub(r"[^a-z0-9@.]", "", t.lower())   # noqa: E731
        return flat(str(v)) in flat(heard) or re.sub(r"^https?(?:www\.)?", "", flat(str(v))) in flat(heard)
    if field == "key":
        note = re.match(r"\s*([a-g])\s*(#|b|sharp|flat)?", str(v), re.I)
        return not note or bool(re.search(rf"\b{note.group(1)}(?:\s*(?:#|b|sharp|flat))?\s*(?:m\b|min|maj)|\b(?:key of|in|key:?|key is)\s+(?:the key of\s+)?{note.group(1)}\b", heard, re.I)) \
            or bool(re.search(rf"\b{note.group(1).upper()}(?:#|b|m|\b(?!\s+[a-z]))", heard)) and note.group(1).lower() != "a"
    if field in _NAMES:
        return any(w in low for w in re.findall(r"[^\W\d_]{3,}", str(v).lower())) or not re.search(r"[^\W\d_]{3,}", str(v))
    return True


def unsaid(name, args, heard):
    heard, args = str(heard or ""), dict(args or {})
    have, gone = numbers(heard), []
    if name == "band_save" and isinstance(args.get("fields"), dict):
        keep = {}
        for k, v in args["fields"].items():
            if _ok(k, v, heard, have):
                keep[k] = v
            else:
                gone.append(k)
        args["fields"] = keep
    elif name == "recipe_save":
        for part, keys in (("ingredients", ("amount", "grams")), ("steps", ("minutes",))):
            rows = []
            for r in args.get(part) if isinstance(args.get(part), list) else []:
                r = dict(r) if isinstance(r, dict) else r
                for k in keys if isinstance(r, dict) else ():
                    n = numbers(re.sub(r"\ban?\b", "", str(r.get(k) or ""), flags=re.I))
                    if n and not all(_given(x, have) for x in n):
                        r.pop(k)
                        gone.append(f"{k} of {str(r.get('name') or r.get('title') or part)[:40]}")
                rows.append(r)
            if rows:
                args[part] = rows
    return args, gone


# ------------------------------------------------------------------------------- the reply
_OWN = (r"recipes?|cakes?|dough|loaf|bread|gigs?|shows?|setlists?|sets?|songs?|venues?|bills?|fees?|invoices?|tours?|merch|stock|money|income|expenses?|"
        r"class(?:es)?|students?|lessons?|notes?|reminders?|calendar|schedule|contacts?|suppliers?|budget|band")
_HEDGE = re.compile(r"\b(?:if|usually|typically|generally|for example|e\.g\.|say|would|should|could|can|might|try|recommend|suggest|at least|suppose|imagine|"
                    r"average|let me|most|about how|don't have|do not have|couldn't|can't|not sure)\b", re.I)


# "one onion", "two eggs": a count in words. Not "one of your gigs", "that one", "one thing"
_COUNT = re.compile(r"\b(?:(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty)\s+"
                    r"(?!of\b|or\b|and\b|thing|more\b|by\b|way\b|that\b|is\b|for\b|to\b|at\b)[a-z]{3,})", re.I)


def own_figure(text, asked, known):
    if not re.search(rf"\b(?:{_OWN})\b", f"{asked} {text}", re.I):
        return ""
    have = numbers(known, articles=False)
    for s in re.split(r"(?<=[.!?])\s+|\n", str(text or "")):
        s = re.sub(r"^\s*(?:\d+[.)]|[-*])\s+", "", s)
        if s.rstrip().endswith("?") or _HEDGE.search(s) or not re.search(r"\b(?:your|you(?:'ve| have)|you're|our|we(?:'ve| have))\b", s, re.I):
            continue
        for m in _NUM.finditer(s):
            n = _float(m.group(1).rstrip(","))
            if n is not None and not _near(n, have):
                return " ".join(s.split())[:160]
        for m in _COUNT.finditer(s):
            if not any(_near(n, have) for n in numbers(m.group(1), articles=False)):
                return " ".join(s.split())[:160]
    return ""


_LACKS = re.compile(r"\b(?:isn't|is not|aren't|not|no|don't have|do not have|couldn't find|can't find|doesn't include|does not include|don't see)\b[^.!?\n]{0,80}"
                    r"\b(?:notes?|memory|vault|records?|recipes?|information|details|apps?|listed|saved)\b", re.I)


def denies_having(text):
    """"The recipe for lemon cake isn't in my notes" - said without looking."""
    return bool(_LACKS.search(str(text or "").replace("\u2019", "'")))


_ASKS = re.compile(r"^\W*(?:(?:hey|hi|ok|okay|so|and|phil)[, ]+)*(?:what(?!\s+(?:about|if))(?:'s|\s)|when(?:'s|\s)|where(?:'s|\s)|who(?:'s|\s)|which\s|why\s|how(?!\s+about)\s|"
                   r"do (?:we|i|you)\s|does\s|did\s|is\s|are\s|was\s|were\s|have (?:we|i)\s|has\s)[^?]*\?\s*$", re.I | re.S)
_DOES = re.compile(r"\b(?:add|save|put|make|create|write|record|log|book|schedule|remind|change|update|mark|move|set|plan (?:a|the|one)|cancel|delete|remove|note)\b", re.I)


def only_asks(said):
    """A question and nothing else: "What tours have we got planned?" ended in a saved "New Tour" with made-up dates (quiz 2026-12-22)."""
    return bool(_ASKS.match(str(said or "").strip()) and not _DOES.search(str(said or "")))


# told to print something on paper: "print the setlist", "can you print it out". Not "how do I print", "add 'print the posters'" or code
_PRINT = re.compile(r"(?:^|[.!?;,]\s*|\b(?:please|just|can you|could you|would you|will you|need you to|want you to|and|then|phil)\s+)"
                    r"print(?:\s+(?:me|us|off|out|up))*\s+(?:the|my|our|a|an|this|that|it|these|those|them|tonight's|today's|tomorrow's|\d+|two|some|all)\b", re.I)
_NOT_PAPER = re.compile(r"\b(?:remind|add|note|to-?do|change|replace|python|javascript|code|function|script|loop|console|terminal|how (?:do|can|would|to))\b", re.I)
_NO_PRINT = re.compile(r"\b(?:can't|cannot|can not|not able to|unable to|don't have (?:a|any) way to|no way to|isn't something i can)\b[^.!?\n]{0,40}\bprint", re.I)
CANT_PRINT = "I can't print from here - you'd need to open it and print it yourself."
PRINT_NOTE = ("\n\nThey asked you to PRINT something, and you cannot print. Say that in your first sentence. Then, if it is there, show it so they can "
              "print it themselves; look for it once at most.")


def asks_to_print(said):
    said = str(said or "").replace("\u2019", "'").strip()
    return bool(_PRINT.search(said) and not _NOT_PAPER.search(said))


def says_no_print(text):
    return bool(_NO_PRINT.search(str(text or "").replace("\u2019", "'")))


# "email the anchor and ask what time load in is", "text Priya that I'm late"; not "write a text to our drummer" or "text to speech"
_SEND = re.compile(r"^\W*(?:(?:please|can you|could you|would you|will you|just|hey|ok|okay|phil)[, ]+)*"
                   r"(?:(?:e-?mail|text|message|whatsapp|dm)\s+(?!to\b|is\b|was\b|about\b|me\b)\w|send\s+(?!me\b)(?:[\w']+\s+){0,4}(?:an?\s+)?(?:e-?mail|text|message)\b)", re.I)
_NO_SEND = re.compile(r"\b(?:can't|cannot|can not|not able to|unable to|don't have (?:a|any) way to|no way to)\b[^.!?\n]{0,60}\b(?:send|e-?mail|text|message|contact|reach)", re.I)
CANT_SEND = "I can't send emails or messages from here - you'd need to send it yourself."


SEND_NOTE = ("\n\nThey asked you to SEND an email or a message, and you cannot send anything. Say that in your first sentence, then offer the words for them to "
             "send themselves. Save nothing.")
CHANGE_NOTE = ("\n\nThey want the saved recipe \"{name}\" CHANGED, and you cannot change a saved recipe. Say that in your first sentence, and that they can change it in "
               "Yes Chef!. Save nothing; you may offer to save a separate copy with the change.")


def asks_to_send(said):
    return bool(_SEND.search(str(said or "").replace("\u2019", "'").strip()))


def cannot_note(said, named):
    """What the prompt adds when they ask for something this chat can't do and he tends to miss."""
    recipe = alters_recipe(said, named)
    return PRINT_NOTE if asks_to_print(said) else SEND_NOTE if asks_to_send(said) else CHANGE_NOTE.format(name=recipe) if recipe else ""


# "I can't check live prices or access the internet" - with web_search in his hands (8B, 2026-12-23)
_NO_WEB = re.compile(r"\b(?:can't|cannot|can not|unable to|not able to|don't have)\b[^.!?\n]{0,60}\b(?:real-time|live|internet|online|the web|current(?:ly)? (?:price|cost)s?|browse)\b", re.I)
WEB_NUDGE = "You do have the web: call web_search for this now, then answer from what it finds."


def says_no_web(text):
    return bool(_NO_WEB.search(str(text or "").replace("\u2019", "'")))


def missing_cant(said, text):
    """The plain "I can't" that belongs in front of this reply, or ""."""
    if asks_to_print(said) and not says_no_print(text):
        return CANT_PRINT
    if asks_to_send(said) and not _NO_SEND.search(str(text or "").replace("\u2019", "'")):
        return CANT_SEND
    return ""


_NOT_THERE = re.compile(r"\b(?:isn't|aren't|not|no|nothing|don't|doesn't|can't|cannot|couldn't|haven't|hasn't)\b[^.!?\n]{0,110}"
                        r"\b(?:my notes|your notes|these notes|notes i|memory|vault|records?|on file|your recipes|reminders?|any of (?:my|the|your)|real-time|live|current(?:ly)?|"
                        r"from here|vault|stored|look (?:it|that) up|check)\b", re.I)


_SAY_NOTHING = re.compile(r"\b(?:memory|notes?|vault)\b[^.!?\n]{0,30}\b(?:don't|doesn't|do not|does not|didn't)\s+(?:include|mention|have|contain|say|show|list)\b", re.I)


def needed_tools(text, said):
    """He was given no tools for this message, and the reply shows he needed them: it says something isn't in his notes, or that he can't
    check; or it is only the question's own words again, a search with nowhere to go ("sourdough flour")."""
    text = str(text or "").replace("\u2019", "'")
    if denies_having(text) or _NOT_THERE.search(text) or _SAY_NOTHING.search(text):
        return True
    # a real answer is a sentence, or has a word or a number of its own: "A quarter cup is 4 tablespoons.", "Canberra"
    if re.search(r"[.!?]\W*$|\b(?:is|are|was|were)\b", text) or set(re.findall(r"\d+", text)) - set(re.findall(r"\d+", str(said or ""))):
        return False
    w = [x for x in re.findall(r"[a-z]+", text.lower())]
    asked = re.findall(r"[a-z]+", str(said or "").lower())
    if not w or len(w) > 6 or len(asked) < 4 or "\n" in text.strip():
        return False
    same = sum(any(a == x or len(a) > 3 and (a.startswith(x) or x.startswith(a)) for a in asked) for x in w)
    return same == len(w) or same >= 2 and same >= len(w) - 1


_ALTER = re.compile(r"\b(?:change|update|swap|replace|reduce|increase|lower|raise|cut|adjust|edit|fix|correct|make it)\b", re.I)
_ANOTHER = re.compile(r"\b(?:new|copy|version|another|separate|save (?:it|this|that) as|variation|duplicate)\b", re.I)


def alters_recipe(said, named):
    """The saved recipe they want changed, by name, or "": it was saved again under a second name, and called changed (2026-12-23)."""
    if not _ALTER.search(str(said or "")) or _ANOTHER.search(str(said or "")):
        return ""
    return next((n for n, what, _ in named or [] if what == "a recipe"), "")


def named_venue(name, args, venues, said):
    """-> (args, the venue put right or ""). "Add a gig at The Anchor" was saved with venue_id 1, the Blue Room, and called done (2026-12-23).
    When the message names one venue of theirs, a bare number gives way to that name: Band Manager looks the name up itself."""
    f = args.get("fields") if isinstance(args, dict) else None
    here = [v for v in dict.fromkeys(venues or []) if v.lower() in str(said or "").lower()]
    if name != "band_save" or not isinstance(f, dict) or len(here) != 1 or not str(f.get("venue_id") or "").strip().lstrip("#").isdigit():
        return args, ""
    return dict(args, fields=dict(f, venue_id=here[0])), here[0]


def only_wants_to_know(said):
    """"I'm doubling the chilli tonight. How much of everything do I need?" - a second chilli was saved as well (2026-12-23)."""
    said = str(said or "").strip()
    return said.endswith("?") and not _DOES.search(said)


_ADDS = re.compile(r"\b(?:add|append|put|include|insert)\b", re.I)
_SWAPS = re.compile(r"\b(?:replac\w+|chang\w+|swap\w*|instead|remov\w+|delet\w+|edit|fix|rewrite|updat\w+|correct|renam\w+|cross|tick|take|turn)\b", re.I)


def loses_a_line(said, old, new):
    """Asked only to add: the line of theirs this edit would drop, or ""."""
    said = str(said or "")
    if not _ADDS.search(said) or _SWAPS.search(said):
        return ""
    kept = str(new or "")
    return next((l.strip() for l in str(old or "").splitlines() if l.strip() and l.strip() not in kept), "")


def is_a_file(args, said):
    """A note asked for where they named a file or a folder of the computer: "shopping.txt in C:\\Users\\Alex" became a note in a
    folder called "C", and was reported as the file (8B, 2026-12-22)."""
    said = str(said or "")
    if re.search(r"\bnotes?\b", said, re.I):
        return False
    where = f"{args.get('folder') or ''} {args.get('title') or ''} {args.get('note') or ''}"
    return bool(re.search(r"\b[A-Za-z]:[\\/]", where) or re.search(r"\.(?:txt|csv|docx?|rtf|html?|json)\b", where, re.I) and re.search(r"\bfile\b|[A-Za-z]:[\\/]", said, re.I))


def next_year(name, args, said, today=None):
    """"Add a gig on February 20", said in December, was saved for the February that has gone (8B, quiz 2026-12-22). -> (args, what moved)"""
    from datetime import date
    today, f = today or date.today(), (args or {}).get("fields")
    if (name != "band_save" or not isinstance(f, dict) or args.get("id") or str(args.get("table")) not in ("gigs", "tours", "reminders", "bills")
            or re.search(r"\b(?:19|20)\d\d\b|\b(?:last|ago|yesterday|played|was|were|did|had)\b", str(said or ""), re.I)):
        return args, ""
    new, moved = dict(f), []
    for k in ("date", "starts", "ends", "due"):
        m = re.match(r"^(\d{4})-(\d\d)-(\d\d)$", str(f.get(k) or ""))
        if m and str(f[k]) < today.isoformat():
            for y in (today.year, today.year + 1):
                d = f"{y}-{m.group(2)}-{m.group(3)}"
                if d >= today.isoformat():
                    new[k] = d
                    moved.append(f"{k} {f[k]} is past, taken as {d}")
                    break
    return (dict(args, fields=new), "; ".join(moved)) if moved else (args, "")


def their_path(path, said):
    """The path as the person wrote it, when a character got lost on the way: "D:\\Band\\Home" for their "D:\\!Band\\Home" (MiniCPM5)."""
    from pathlib import Path
    p = str(path or "")
    try:
        if not re.match(r"^[A-Za-z]:[\\/]", p) or Path(p).exists() or Path(p).parent.is_dir():
            return p
        flat = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())   # noqa: E731
        for m in re.finditer(r"[A-Za-z]:[\\/][^\"'<>|?*\n]+", str(said or "")):
            words = m.group(0).split(" ")
            for n in range(len(words), 0, -1):               # the path ends somewhere in the sentence: the longest part that is there
                real = " ".join(words[:n]).rstrip(" .,:;!)")
                if len(real) > 3 and Path(real).exists():
                    want, at = flat(real), 0
                    for k, ch in enumerate(p):
                        at += bool(flat(ch))
                        if at == len(want):
                            rest = p[k + 1:]
                            if flat(p[:k + 1]) == want and (not rest or rest[0] in "\\/"):
                                return real + rest
                            break
                    break
    except (OSError, ValueError):
        pass
    return p


def without_figures(words):
    """The sentence with its made-up figure struck out: repeated as it was, it would count as something that was said."""
    return re.sub(r"\d", "#", _COUNT.sub(lambda m: m.group(0).replace(m.group(1), "#", 1), words))


def own_nudge(words):
    return (f'You wrote "{words[:120]}", but nothing was looked up for this message and that figure stands nowhere in this conversation. Look it up now '
            "(recipe_info, band_info, teach_info, notes_info or remind_info), then answer from what it says.")


NO_FIGURE = "I haven't got a real figure for that - I didn't find it, and I won't guess. Tell me which recipe, gig or note it is in and I'll look there."

_OFFER = re.compile(r"\b(?:would you like me to|do you want me to|should i|shall i|want me to|i can|i could)\s+(?:also\s+|quickly\s+)?(?:check|look|search|list|read|see|find)\b"
                    r"[^.?!\n]*[.?!]?", re.I)
_MISS = re.compile(r"\b(?:isn't|is not|aren't|couldn't|could not|don't (?:have|see)|do not have|doesn't|does not|no|not|nothing|didn't|haven't)\b", re.I)


def offers_to_look(text, looked):
    m = _OFFER.search(str(text or ""))
    if not m or looked and not _MISS.search(str(text)[:m.start()]):
        return ""                                   # an answer with an offer after it is fine
    return m.group(0).strip()


def offer_nudge(words):
    return (f'You wrote "{words[:120]}". Looking changes nothing and needs no permission. If looking would help with what they asked, do it now with a tool '
            "(recipe_info for a recipe, band_info for gigs, bills and people, teach_info, notes_info, remind_info) and answer from what you find. If it would not, answer them without the offer.")
