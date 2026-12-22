"""Reminders and alerts for Philibert: things that come up on their own, without being asked.

PHIL_ROLE.md (2026-11-29): "a reminder shows when it is due, and an alert shows when something needs attention
without being asked; acting on an alert still follows the control switches." Before this, Band Manager kept
dated reminders that only showed on its own overview page, and nothing ever popped up.

Two chat tools:
  remind_save  add / done / snooze / move / delete a reminder. The time is given in the person's own words
               ("tomorrow at 3", "in 20 minutes", "Friday morning") and worked out HERE - small models get
               date arithmetic wrong (2026-11-29 quiz: "move it back a week" went the wrong way).
  remind_info  what's coming up / everything / what's due now.

Alerts (alerts()), polled by the desktop and the chat page through /api/alerts:
  - Phil's reminders when due
  - Band Manager reminders on their day (from 9:00)
  - a gig tonight (from 9:00) and a gig tomorrow (from 18:00 the day before)
  - an unpaid bill due within two days (once a day)
  - the Philibert drive nearly full (under 10% or under 5 GB free, once a day)
Each alert can be dismissed or snoozed; reminders can be marked done from the alert.

Files in the data folder: reminders.json (the reminders), alerts_state.json (what was dismissed or snoozed).
"""
import json
import re
import shutil
import sqlite3
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

_lock = threading.Lock()
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]
PARTS = {"morning": 9, "this morning": 9, "noon": 12, "midday": 12, "lunchtime": 12, "lunch": 12, "afternoon": 15,
         "this afternoon": 15, "evening": 18, "this evening": 18, "tonight": 20, "night": 20, "midnight": 0}


# ---- when ------------------------------------------------------------------------------------------------------
def _clock(s):
    """(hour, minute) from "3", "3pm", "3:30 pm", "15:00", "9.15"; None when there is no time."""
    for m in re.finditer(r"\b(at\s+)?(\d{1,2})(?:[:.h](\d{2}))?\s*(a\.?m\b\.?|p\.?m\b\.?)?(?![\d/-])", s, re.I):
        at, h, mi = m.group(1), int(m.group(2)), int(m.group(3) or 0)
        ap = (m.group(4) or "").lower().replace(".", "")
        if not (at or ap or m.group(3)) or h > 23 or mi > 59:
            continue                          # a bare number ("2 bags") is not a time
        if ap == "pm" and h < 12:
            h += 12
        elif ap == "am" and h == 12:
            h = 0
        elif not ap and 1 <= h <= 7 and not m.group(2).startswith("0") and not re.search(r"\bmorning\b|\ba\.?m\b", s, re.I):
            h += 12                           # "at 3" and "at 3:30" mean the afternoon; "03:30" and "3:30 in the morning" don't
        return h, mi
    return None


_COUNTS = {w: n for n, w in enumerate("one two three four five six seven eight nine ten eleven twelve".split(), 1)}
_ANY_TIME = re.compile(r"\b(?:any ?time|whenever|(?:don'?t|doesn'?t|do not|does not) (?:mind|care|matter)|no particular time|up to you|you (?:pick|choose|decide))\b", re.I)
# a time of day in words that _clock doesn't read, or one that hangs on something else ("an hour before the gig")
_LOOSE = re.compile(r"\bo'?clock\b|\bhalf past\b|\bquarter (?:to|past)\b|\bat (?:about |around )?(?:" + "|".join(_COUNTS) + r"|\d{1,2})\b|"
                    r"\b(?:breakfast|lunch|dinner|supper|bed ?time|first thing|sunrise|sunset|now|soon|later|before|after|when|same time|minutes?|mins?|hours?|hrs?)\b", re.I)


_DAY = re.compile(r"\b(?:today|tonight|tomorrow|tmrw?|next|this|in|from|days?|weeks?|" + "|".join(DAYS) + r"|mon|tues?|wed|thur?s?|fri|sat|sun|"
                  r"(?:" + "|".join(m[:3] for m in MONTHS) + r")[a-z]*)\b|\d{4}-\d{2}-\d{2}", re.I)


def has_time(text):
    """True when the words give a time of day, or minutes or hours from now: "tomorrow at 3", "Friday morning", "in 20 minutes"."""
    s = re.sub(r"\b\d{4}-\d{2}-\d{2}(?:t(?=\d))?", " ", f" {str(text or '').lower()} ")
    return bool(_clock(s) or any(re.search(r"\b" + p + r"\b", s) for p in PARTS)
                or re.search(r"\bin\s+(?:an?|half an?|\d+(?:\.\d+)?|" + "|".join(_COUNTS) + r")\s*(?:min|h(?:ou)?r)", s))


def time_was_said(text):
    """The person gave a time in any words, or left it open: then a time the model passes on is not made up."""
    s = str(text or "").replace("\u2019", "'")
    return has_time(s) or bool(_LOOSE.search(s) or _ANY_TIME.search(s))


def parse_when(text, now=None):
    """A datetime from the person's words, or None when no time can be read."""
    now = now or datetime.now()
    s = " " + str(text or "").lower().strip() + " "
    s = s.replace("tmrw", "tomorrow").replace("tmr", "tomorrow")
    s = re.sub(r"\ba couple(?: of)?(?= (?:min|h|day|week))", "2", s)
    s = re.sub(r"\b(" + "|".join(_COUNTS) + r")(?= (?:min|h(?:ou)?r|day|week))", lambda m: str(_COUNTS[m.group(1)]), s)
    s = re.sub(r"\b(\d+|an?) (days?|weeks?) from (?:now|today)\b", r"in \1 \2", s)
    day = None
    m = re.search(r"\bin\s+(an?|\d+(?:\.\d+)?|half an?)\s*(min(?:ute)?s?|h(?:ou)?rs?|hours?|days?|weeks?)\b", s)
    if m and m.group(2)[0] in "dw" and re.fullmatch(r"an?|\d+", m.group(1)):
        # days are days: "in 2 days", said at 1:48 at night, was set for 1:48 at night (2026-12-22)
        day = now.date() + timedelta(days=(1 if m.group(1)[0] == "a" else int(m.group(1))) * (7 if m.group(2)[0] == "w" else 1))
        s = s.replace(m.group(0), " ")
    elif m:
        n = {"a": 1, "an": 1, "half a": 0.5, "half an": 0.5}.get(m.group(1), None)
        n = float(m.group(1)) if n is None else n
        unit = m.group(2)
        delta = (timedelta(minutes=n) if unit.startswith("min") else timedelta(hours=n) if unit.startswith("h")
                 else timedelta(days=n) if unit.startswith("day") else timedelta(weeks=n))
        return (now + delta).replace(second=0, microsecond=0)
    iso = re.search(r"\b(\d{4})-(\d{2})-(\d{2})(?:t(?=\d)|\b)", s)      # 2026-12-24T15:00 is 3 pm, not a day with no time
    if day is None and iso:
        day = date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
        s = s.replace(iso.group(0), " ")
    if day is None:
        md = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(" + "|".join(m[:3] for m in MONTHS) + r")[a-z]*\b", s) \
            or re.search(r"\b(" + "|".join(m[:3] for m in MONTHS) + r")[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?\b", s)
        if md:
            a, b = md.group(1), md.group(2)
            dnum, mon = (int(a), b) if a.isdigit() else (int(b), a)
            mi = [x[:3] for x in MONTHS].index(mon[:3]) + 1
            try:
                day = date(now.year, mi, dnum)
                if day < now.date():
                    day = date(now.year + 1, mi, dnum)
            except ValueError:
                day = None
            s = s.replace(md.group(0), " ")
    if day is None:
        if re.search(r"\b(?:day after tomorrow)\b", s):
            day = now.date() + timedelta(days=2)
        elif re.search(r"\btomorrow\b", s):
            day = now.date() + timedelta(days=1)
        elif re.search(r"\b(?:today|tonight|this (?:morning|afternoon|evening))\b", s):
            day = now.date()
        elif re.search(r"\bnext week\b", s):
            day = now.date() + timedelta(days=7)
        else:
            wd = re.search(r"\b(next\s+)?(" + "|".join(DAYS) + r"|mon|tue|tues|wed|thu|thur|thurs|fri|sat|sun)\b", s)
            if wd:
                want = next(i for i, d in enumerate(DAYS) if d.startswith(wd.group(2)[:3]))
                ahead = (want - now.weekday()) % 7
                if wd.group(1) and ahead == 0:
                    ahead = 7
                day = now.date() + timedelta(days=ahead)
    hm = _clock(s)
    if hm is None:
        part = next((p for p in sorted(PARTS, key=len, reverse=True) if re.search(r"\b" + p + r"\b", s)), None)
        hm = (PARTS[part], 0) if part else None
    if day is None and hm is None:
        return None
    if day is None:                       # a time alone: today, or tomorrow if it has passed
        t = now.replace(hour=hm[0], minute=hm[1], second=0, microsecond=0)
        return t if t > now else t + timedelta(days=1)
    if hm is None:
        hm = (9, 0)
    t = datetime(day.year, day.month, day.day, hm[0], hm[1])
    if t <= now and day == now.date() and not re.search(r"\b(?:today|tonight|this)\b", s):
        t += timedelta(days=7)            # "Friday at 9" said on Friday at 10: next Friday
    return t


def say_when(t, now=None):
    now = now or datetime.now()
    hm = t.strftime("%I:%M %p").lstrip("0").lower().replace(":00 ", " ")
    if t.date() == now.date():
        return f"today at {hm}"
    if t.date() == now.date() + timedelta(days=1):
        return f"tomorrow at {hm}"
    if 0 < (t.date() - now.date()).days < 7:
        return f"{t.strftime('%A')} at {hm}"
    return f"{t.strftime('%A')} {t.day} {t.strftime('%B')} at {hm}"


# ---- the reminders file ----------------------------------------------------------------------------------------
def _load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(path, data):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    tmp.replace(p)


def _items(data_dir):
    return _load(Path(data_dir) / "reminders.json").get("items") or []


def _put(data_dir, items):
    _save(Path(data_dir) / "reminders.json", {"items": items})


def _find(items, a):
    rid = str(a.get("id") or "").strip().lstrip("#")
    if rid:
        return next((r for r in items if str(r["id"]) == rid), None)
    words = [w for w in re.findall(r"[a-z0-9']+", str(a.get("text") or a.get("which") or "").lower()) if len(w) > 2]
    open_ = [r for r in items if not r.get("done")]
    best = max(open_, key=lambda r: sum(w in r["text"].lower() for w in words), default=None) if words else None
    if best and sum(w in best["text"].lower() for w in words):
        return best
    return None


# the person asked for a reminder in Band Manager ("a band reminder", "in Band Manager", "for the band")
_BAND = re.compile(r"\bband(?:'s)? (?:manager|reminder|to-?do)|\bband manager\b|\bfor the band\b|\bthe band'?s list\b", re.I)


NO_TIME = ("[NEEDS A TIME] Nothing is saved yet: they gave a day ({day}) but no time. Ask them what time with ask_user, then call remind_save again with the "
           "day and the time. If they don't mind, use 'morning'. Never pick a time yourself.")


def tool(name, a, data_dir, now=None, band_db=None, asked="", settled=False):
    """settled: they were asked for a time already, so a day alone is taken as 9 in the morning."""
    now = now or datetime.now()
    a = a or {}
    with _lock:
        items = _items(data_dir)
        if name == "remind_info":
            what = str(a.get("what") or "upcoming").lower()
            rows = [r for r in items if not r.get("done")]
            if what == "due":
                rows = [r for r in rows if datetime.fromisoformat(r["due"]) <= now]
            elif what != "all":
                rows = [r for r in rows if datetime.fromisoformat(r["due"]) <= now + timedelta(days=14)]
            rows.sort(key=lambda r: r["due"])
            if not rows:
                return "No reminders coming up." if what != "all" else "No reminders."
            return "\n".join(f"- {r['text']} - {say_when(datetime.fromisoformat(r['due']), now)}"
                             + (" (overdue)" if datetime.fromisoformat(r["due"]) < now else "") + f" [#{r['id']}]"
                             for r in rows)
        action = str(a.get("action") or "add").lower()
        if action == "add":
            text = str(a.get("text") or "").strip()
            if not text:
                return "[ERROR] What should the reminder say? Ask them."
            when = parse_when(a.get("when") or "", now)
            if when is None:
                return ("[NEEDS A TIME] I couldn't tell when from " + repr(str(a.get("when") or "")) + ". Ask them when "
                        "(for example 'tomorrow at 3' or 'Friday morning') with ask_user, then call remind_save again.")
            if not (settled or has_time(a.get("when")) or _ANY_TIME.search(str(asked or "")) or band_db and _BAND.search(str(asked or ""))):
                return NO_TIME.format(day=say_when(when, now).split(" at ")[0])
            if when < now - timedelta(minutes=1):
                return f"[ERROR] {say_when(when, now)} has already passed. Ask them when they meant."
            if band_db and _BAND.search(str(asked or "")):
                # "Add a band reminder to order more T-shirts by Friday" (after9 quiz, 4B): it belongs in Band
                # Manager's own list, which pops up on its day too (alerts). Saved there, not here.
                try:
                    import nd_band
                    con = nd_band.connect(band_db)
                    try:
                        nd_band.save(con, "reminders", {"text": text[:300], "due": when.date().isoformat()})
                    finally:
                        con.close()
                    return (f"[OK] Added to Band Manager's reminders: \"{text[:120]}\" - "
                            f"{say_when(when, now).split(' at ')[0]}. It pops up on Philibert's desktop that morning.")
                except Exception as e:
                    return f"[ERROR] Band Manager couldn't save it: {e}"
            rid = max([int(r["id"]) for r in items] + [0]) + 1
            items.append({"id": rid, "text": text[:300], "due": when.isoformat(timespec="minutes"), "done": False,
                          "created": now.isoformat(timespec="minutes")})
            _put(data_dir, items)
            return f"[OK] Reminder set: \"{text[:120]}\" - {say_when(when, now)}. It will pop up on Philibert's desktop then."
        r = _find(items, a)
        if not r:
            return "[NOT FOUND] No open reminder matches that. Use remind_info to see them."
        if action == "done":
            r["done"] = True
            msg = f"[OK] Done: \"{r['text']}\"."
        elif action in ("snooze", "move"):
            base = now if action == "snooze" else now
            when = parse_when(a.get("when") or ("in 10 minutes" if action == "snooze" else ""), base)
            if when is None:
                return "[NEEDS A TIME] When should it come back? Ask them."
            on = datetime.fromisoformat(r["due"]).replace(hour=0, minute=0)
            if action == "move" and not _DAY.search(str(a.get("when") or "")) and on.date() > now.date():
                when = parse_when(a["when"], on)    # "move it to 4:30": the time changes, its day stays
            if not has_time(a.get("when")):         # "move it to Friday": the day changes, its time stays
                old = datetime.fromisoformat(r["due"])
                when = when.replace(hour=old.hour, minute=old.minute)
            r["due"] = when.isoformat(timespec="minutes")
            r.pop("alerted", None)
            msg = f"[OK] \"{r['text']}\" moved to {say_when(when, now)}."
        elif action == "delete":
            items.remove(r)
            msg = f"[OK] Deleted the reminder \"{r['text']}\"."
        else:
            return "[ERROR] action is add | done | snooze | move | delete."
        _put(data_dir, items)
        _drop_state(data_dir, f"r:{r['id']}")
        return msg


# ---- alerts ----------------------------------------------------------------------------------------------------
def _state(data_dir):
    return _load(Path(data_dir) / "alerts_state.json")


def _drop_state(data_dir, key):
    st = _state(data_dir)
    if key in st:
        st.pop(key)
        _save(Path(data_dir) / "alerts_state.json", st)


def _rows(db, sql, args=()):
    if not db or not Path(db).is_file():
        return []
    try:
        con = sqlite3.connect(str(db), timeout=5)
        con.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in con.execute(sql, args)]
        finally:
            con.close()
    except sqlite3.Error:
        return []


def _band_alerts(band_db, now):
    out, today = [], now.date()
    if now.hour >= 9:
        for r in _rows(band_db, "SELECT id, due, text FROM reminders WHERE deleted = 0 AND COALESCE(done, 0) = 0 "
                                "AND due IS NOT NULL AND due <= ?", (today.isoformat(),)):
            out.append({"key": f"b:{r['id']}", "kind": "band-reminder", "app": "band", "done": True,
                        "text": f"Band Manager: {r['text']}" + (" (was due " + r["due"] + ")" if r["due"] < today.isoformat() else "")})
    gigs = _rows(band_db, "SELECT gigs.id, gigs.date, gigs.set_time, gigs.load_in, venues.name AS venue FROM gigs "
                          "LEFT JOIN venues ON venues.id = gigs.venue_id WHERE gigs.deleted = 0 AND gigs.date IN (?, ?) "
                          "AND COALESCE(gigs.status, '') NOT IN ('cancelled', 'played')",
                 (today.isoformat(), (today + timedelta(days=1)).isoformat()))
    if not gigs:     # older band files have no load_in / set_time columns
        gigs = _rows(band_db, "SELECT gigs.id, gigs.date, venues.name AS venue FROM gigs LEFT JOIN venues ON "
                              "venues.id = gigs.venue_id WHERE gigs.deleted = 0 AND gigs.date IN (?, ?) AND "
                              "COALESCE(gigs.status, '') NOT IN ('cancelled', 'played')",
                     (today.isoformat(), (today + timedelta(days=1)).isoformat()))
    for g in gigs:
        where = g.get("venue") or "a gig"
        times = ", ".join(x for x in (f"load-in {g['load_in']}" if g.get("load_in") else "",
                                      f"set {g['set_time']}" if g.get("set_time") else "") if x)
        if g["date"] == today.isoformat() and now.hour >= 9:
            out.append({"key": f"g:{g['id']}:{g['date']}:today", "kind": "gig", "app": "band",
                        "text": f"Gig tonight at {where}" + (f" ({times})" if times else "") + "."})
        elif g["date"] != today.isoformat() and now.hour >= 18:
            out.append({"key": f"g:{g['id']}:{g['date']}:eve", "kind": "gig", "app": "band",
                        "text": f"Gig tomorrow at {where}" + (f" ({times})" if times else "") + "."})
    for b in _rows(band_db, "SELECT bills.id, bills.due, bills.amount, COALESCE(bills.what, suppliers.name) AS supplier "
                            "FROM bills LEFT JOIN "
                            "suppliers ON suppliers.id = bills.supplier_id WHERE bills.deleted = 0 AND "
                            "COALESCE(bills.paid, 0) = 0 AND bills.due IS NOT NULL AND bills.due <= ?",
                   ((today + timedelta(days=2)).isoformat(),)):
        out.append({"key": f"bill:{b['id']}:{today.isoformat()}", "kind": "bill", "app": "band",
                    "text": f"{b.get('supplier') or 'A bill'}" + (f" ({b['amount']:g})" if b.get("amount") else "")
                            + f" is {_day_words(b['due'], today)}."})
    return out


def _day_words(iso, today):
    """'due today', 'due tomorrow', 'due Thursday 3 December', 'overdue since Monday 23 November'."""
    try:
        d = date.fromisoformat(str(iso)[:10])
    except ValueError:
        return f"due {iso}"
    if d < today:
        return f"overdue since {d.strftime('%A')} {d.day} {d.strftime('%B')}"
    if d == today:
        return "due today"
    if d == today + timedelta(days=1):
        return "due tomorrow"
    return f"due {d.strftime('%A')} {d.day} {d.strftime('%B')}"


def _disk_alert(drive_root, now):
    if not drive_root:
        return []
    try:
        u = shutil.disk_usage(str(drive_root))
    except OSError:
        return []
    free_gb, share = u.free / 1e9, u.free / max(u.total, 1)
    if share >= 0.10 and free_gb >= 5:
        return []
    return [{"key": f"disk:{now.date().isoformat()}", "kind": "disk", "app": "spacemap",
             "text": f"Philibert's drive is nearly full: {free_gb:.1f} GB free ({share:.0%}). SpaceMap shows what fills it."}]


def alerts(data_dir, band_db=None, drive_root=None, now=None):
    """What should be showing right now, oldest first. Dismissed and snoozed ones are left out."""
    now = now or datetime.now()
    out = []
    for r in sorted(_items(data_dir), key=lambda r: r["due"]):
        due = datetime.fromisoformat(r["due"])
        if not r.get("done") and due <= now:
            late = now - due > timedelta(minutes=15)
            out.append({"key": f"r:{r['id']}", "kind": "reminder", "done": True, "id": r["id"],
                        "text": r["text"] + (f" (was due {say_when(due, now)})" if late else "")})
    out += _band_alerts(band_db, now)
    out += _disk_alert(drive_root, now)
    st = _state(data_dir)
    shown = []
    for a in out:
        s = st.get(a["key"]) or {}
        if s.get("dismissed") or (s.get("until") and s["until"] > now.timestamp()):
            continue
        shown.append(a)
    return shown


def handle(body, data_dir, band_db=None, drive_root=None, now=None):
    """/api/alerts: op list | done | snooze | dismiss."""
    now = now or datetime.now()
    body = body or {}
    op, key = body.get("op") or "list", str(body.get("key") or "")
    with _lock:
        if op == "list":
            return {"ok": True, "alerts": alerts(data_dir, band_db, drive_root, now), "now": now.isoformat(timespec="seconds")}
        if not key:
            return {"ok": False, "msg": "which alert?"}
        st = _state(data_dir)
        if op == "snooze":
            mins = max(1, min(int(body.get("minutes") or 10), 24 * 60))
            st[key] = {"until": (now + timedelta(minutes=mins)).timestamp()}
        elif op in ("dismiss", "done"):
            st[key] = {"dismissed": now.timestamp()}
            if op == "done" and key.startswith("r:"):
                items = _items(data_dir)
                for r in items:
                    if f"r:{r['id']}" == key:
                        r["done"] = True
                _put(data_dir, items)
            elif op == "done" and key.startswith("b:") and band_db:
                try:
                    con = sqlite3.connect(str(band_db), timeout=5)
                    con.execute("UPDATE reminders SET done = 1 WHERE id = ?", (int(key[2:]),))
                    con.commit()
                    con.close()
                except (sqlite3.Error, ValueError):
                    pass
        else:
            return {"ok": False, "msg": "op is list | done | snooze | dismiss"}
        # forget state older than a month
        cut = now.timestamp() - 30 * 86400
        st = {k: v for k, v in st.items() if (v.get("until") or v.get("dismissed") or 0) > cut}
        _save(Path(data_dir) / "alerts_state.json", st)
        return {"ok": True}
