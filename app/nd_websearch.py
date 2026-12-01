"""Web search for NeuralDock / Philibert, from sources that welcome programs.

Measured 2026-11-30: the old web_search scraped html.duckduckgo.com, which now answers every program with a
"select all squares containing a duck" challenge - 0 results for 12 everyday questions, for weeks, in every
quiz run. We don't try to get past that challenge. Instead each question goes to a free source built for it:

  weather          Open-Meteo (geocoding + forecast, no key)
  exchange rates   Frankfurter (European Central Bank rates, no key)
  latest versions  endoflife.date (Python, Node, Windows, ...), GitHub releases for a few apps
  news             BBC and CBC headline feeds (RSS)
  everything else  Wikipedia search + the top page's summary, and DuckDuckGo's official instant-answer API

What this can't answer: shop hours, prices, tour dates, anything only a full web search engine finds. The
reply then says plainly that nothing was found, and the model is told not to guess.

  search(query, home="")  -> text for the model (sources named, so web_fetch can follow one up)
"""
import json
import re
import time
import urllib.parse as up
import urllib.request as ur
import xml.etree.ElementTree as ET

UA = {"User-Agent": "Philibert/1.0 (private desktop assistant; Esteef.Ai)"}
NOTHING = ("[No results found] Nothing came back for that. Don't answer from memory as if you had found it: "
           "tell them plainly you couldn't find it online. (Shop hours, prices and event dates often need the "
           "shop's or venue's own website - offer to open a page with web_fetch if they have the address.)")
_cache = {}


def _get(url, timeout=10):
    if url in _cache and time.time() - _cache[url][0] < 600:
        return _cache[url][1]
    with ur.urlopen(ur.Request(url, headers=UA), timeout=timeout) as r:
        body = r.read().decode("utf-8", "replace")
    _cache[url] = (time.time(), body)
    return body


def _json(url, timeout=10):
    return json.loads(_get(url, timeout))


# ---- weather ---------------------------------------------------------------------------------------------------
_WEATHER = re.compile(r"\b(weather|forecast|temperature|rain(?:ing)?|snow(?:ing)?|sunny|cold|hot|umbrella|wind(?:y)?)\b", re.I)
_PLACE = re.compile(r"\b(?:in|for|at|near)\s+([A-Za-z][\w.' -]{1,40}?)(?=\s+(?:today|tonight|tomorrow|this|next|on|over|"
                    r"right now|now)\b|[?.!,]|$)", re.I)
_CODES = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "cloudy", 45: "fog", 48: "fog", 51: "light drizzle",
          53: "drizzle", 55: "heavy drizzle", 61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain",
          67: "freezing rain", 71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains", 80: "showers",
          81: "showers", 82: "heavy showers", 85: "snow showers", 86: "heavy snow showers", 95: "thunderstorms",
          96: "thunderstorms with hail", 99: "thunderstorms with hail"}


def weather(query, home=""):
    m = _PLACE.search(query)
    place = (m.group(1).strip() if m else "") or home
    place = re.sub(r"^(?:the|my)\s+", "", place, flags=re.I)
    if not place:
        return "[WEATHER] Which town? Ask them where (or they can set their home town in Control Panel)."
    g = _json("https://geocoding-api.open-meteo.com/v1/search?count=1&name=" + up.quote(place))
    if not g.get("results"):
        return f"[WEATHER] Couldn't find a place called {place!r}."
    p = g["results"][0]
    f = _json("https://api.open-meteo.com/v1/forecast?latitude={}&longitude={}&timezone=auto&forecast_days=3"
              "&current=temperature_2m,weather_code&daily=weather_code,temperature_2m_max,temperature_2m_min,"
              "precipitation_probability_max".format(p["latitude"], p["longitude"]))
    where = ", ".join(x for x in (p.get("name"), p.get("admin1"), p.get("country")) if x)
    out = [f"[WEATHER] {where} (Open-Meteo, open-meteo.com)"]
    c = f.get("current") or {}
    if c:
        out.append(f"now: {c.get('temperature_2m')}°C ({round(c.get('temperature_2m', 0) * 9 / 5 + 32)}°F), "
                   f"{_CODES.get(c.get('weather_code'), 'unknown')}")
    d = f.get("daily") or {}
    for i, day in enumerate(d.get("time") or []):
        hi, lo = d["temperature_2m_max"][i], d["temperature_2m_min"][i]
        out.append(f"{['today', 'tomorrow', 'day after'][i] if i < 3 else day} ({day}): "
                   f"{_CODES.get(d['weather_code'][i], 'unknown')}, {lo} to {hi}°C "
                   f"({round(lo * 9 / 5 + 32)}-{round(hi * 9 / 5 + 32)}°F), "
                   f"{d['precipitation_probability_max'][i]}% chance of rain or snow")
    return "\n".join(out)


# ---- exchange rates --------------------------------------------------------------------------------------------
_NAMES = {"dollar": "USD", "dollars": "USD", "us dollar": "USD", "us dollars": "USD", "american dollars": "USD",
          "canadian dollar": "CAD", "canadian dollars": "CAD", "euro": "EUR", "euros": "EUR", "pound": "GBP",
          "pounds": "GBP", "yen": "JPY", "peso": "MXN", "pesos": "MXN", "swiss franc": "CHF", "australian dollar": "AUD"}
_FX = re.compile(r"\b(exchange rate|currency|convert|conversion|in (?:euros?|dollars?|pounds?|yen|pesos?))\b", re.I)


def _codes(query):
    found = []
    for m in re.finditer(r"\b([A-Za-z]{3})\b", query):
        w = m.group(1).upper()
        if w in ("USD", "CAD", "EUR", "GBP", "JPY", "MXN", "CHF", "AUD", "NZD", "CNY", "INR", "SEK", "NOK", "DKK",
                 "PLN", "BRL", "KRW", "HKD", "SGD", "ZAR", "TRY", "CZK", "HUF", "ILS"):
            found.append((m.start(), w))
    low = query.lower()
    for name in sorted(_NAMES, key=len, reverse=True):
        for m in re.finditer(r"\b" + re.escape(name) + r"\b", low):
            if not any(abs(s - m.start()) < 3 for s, _ in found):
                found.append((m.start(), _NAMES[name]))
    out = []
    for _, c in sorted(found):
        if c not in out:
            out.append(c)
    return out


_AMOUNT = re.compile(r"(\d[\d,]*(?:\.\d+)?)")


def fx(query):
    c = _codes(query)
    if len(c) < 2:
        c = (c + ["USD", "CAD", "EUR"])
        c = [x for i, x in enumerate(c) if x not in c[:i]][:2]
    # "how many euros is 100 canadian dollars": the amount's currency is the one converted FROM
    am = _AMOUNT.search(query)
    amount = float(am.group(1).replace(",", "")) if am else None
    if am and re.match(r"\s*(?:" + "|".join(re.escape(n) for n in sorted(_NAMES, key=len, reverse=True)) + r"|[A-Za-z]{3}\b)",
                        query[am.end():], re.I):
        after = _codes(query[am.end():])
        if after and after[0] == c[1]:
            c = [c[1], c[0]]
    r = _json(f"https://api.frankfurter.dev/v1/latest?from={c[0]}&to={c[1]}")
    rate = (r.get("rates") or {}).get(c[1])
    if not rate:
        return None
    out = (f"[RATE] 1 {c[0]} = {rate} {c[1]} (European Central Bank rate for {r.get('date')}, via frankfurter.dev). "
           f"1 {c[1]} = {round(1 / rate, 4)} {c[0]}.")
    if amount:
        out += f" So {amount:g} {c[0]} = {round(amount * rate, 2)} {c[1]}."
    return out


# ---- latest versions -------------------------------------------------------------------------------------------
_VERSION = re.compile(r"\b(latest|newest|current|most recent|up to date)\b.*\b(version|release|update)\b|\bversion of\b", re.I)
_GITHUB = {"ollama": "ollama/ollama", "krita": None, "obsidian": "obsidianmd/obsidian-releases", "vlc": None,
           "comfyui": "comfyanonymous/ComfyUI", "llama.cpp": "ggml-org/llama.cpp", "blender": None,
           "musescore": "musescore/MuseScore", "audacity": "audacity/audacity", "obs": "obsproject/obs-studio",
           "obs studio": "obsproject/obs-studio", "godot": "godotengine/godot", "lm studio": None}
_products = {"t": 0, "names": []}
# the way people write a name -> endoflife.date's name for it
_ALIAS = {"node.js": "nodejs", "node": "nodejs", "mac": "macos", "osx": "macos", "win": "windows", "iphone": "ios",
          "ipad": "ipados", ".net": "dotnet", "postgres": "postgresql", "chrome": "chrome", "java": "oracle-jdk"}


def _eol_products():
    if time.time() - _products["t"] > 86400:
        try:
            _products["names"] = _json("https://endoflife.date/api/all.json")
            _products["t"] = time.time()
        except Exception:
            pass
    return _products["names"]


def version(query):
    low = query.lower()
    for name, repo in sorted(_GITHUB.items(), key=lambda kv: -len(kv[0])):
        if repo and re.search(r"\b" + re.escape(name) + r"\b", low):
            r = _json(f"https://api.github.com/repos/{repo}/releases/latest")
            return (f"[VERSION] {name}: latest release {r.get('tag_name')} ({(r.get('published_at') or '')[:10]}), "
                    f"from github.com/{repo}/releases")
    words = re.findall(r"[a-z0-9][a-z0-9.+-]*", low)
    words += [_ALIAS[w] for w in list(words) if w in _ALIAS]
    cands = [p for p in _eol_products() if p in words or (len(p) > 3 and p.replace("-", " ") in low)]
    if not cands:
        return None
    p = max(cands, key=len)
    rows = _json(f"https://endoflife.date/api/{p}.json")
    if not rows:
        return None
    top = rows[0]
    out = [f"[VERSION] {p} (endoflife.date/{p}): newest release line {top.get('cycle')}, latest {top.get('latest')} "
           f"({top.get('latestReleaseDate') or top.get('releaseDate')})"]
    for r in rows[1:3]:
        out.append(f"  then {r.get('cycle')}: latest {r.get('latest')}, supported until {r.get('eol')}")
    return "\n".join(out)


# ---- news ------------------------------------------------------------------------------------------------------
_NEWS = re.compile(r"\b(news|headlines|happening in the world|what happened today)\b", re.I)
FEEDS = [("BBC News", "https://feeds.bbci.co.uk/news/rss.xml"), ("CBC News", "https://www.cbc.ca/webfeed/rss/rss-topstories")]
_STOP = {"news", "the", "today", "latest", "what", "whats", "what's", "is", "are", "in", "on", "about", "any", "me",
         "tell", "headlines", "top", "world", "a", "of", "for", "and", "some", "give", "show", "happening"}


def news(query):
    topic = [w for w in re.findall(r"[a-z']+", query.lower()) if w not in _STOP and len(w) > 2]
    items = []
    for src, url in FEEDS:
        try:
            root = ET.fromstring(_get(url))
        except Exception:
            continue
        for it in root.iter("item"):
            t = (it.findtext("title") or "").strip()
            d = re.sub(r"<[^>]+>", "", it.findtext("description") or "").strip()
            when = (it.findtext("pubDate") or "")[:16]
            if t:
                items.append((src, t, d, when))
    if not items:
        return None
    head = "[NEWS] Headlines from BBC News and CBC News:\n"
    if topic:
        hit = [x for x in items if any(re.search(r"\b" + re.escape(w), (x[1] + " " + x[2]).lower()) for w in topic)]
        if hit:
            items = hit
        else:
            head = (f"[NEWS] None of today's BBC / CBC top headlines mention {' '.join(topic)}. Say so; these are the "
                    "top headlines instead:\n")
    return head + "\n".join(
        f"- {t} ({src}, {when}){': ' + d[:140] if d else ''}" for src, t, d, when in items[:8])


# ---- everything else: Wikipedia + DuckDuckGo instant answers ---------------------------------------------------
def general(query):
    out, errors = [], []
    try:
        dd = _json("https://api.duckduckgo.com/?format=json&no_html=1&skip_disambig=1&q=" + up.quote_plus(query))
        ans = dd.get("Answer") or ""
        if ans and isinstance(ans, str):
            out.append(f"Instant answer: {ans}")
        if dd.get("AbstractText"):
            out.append(f"{dd.get('Heading')}: {dd['AbstractText'][:600]} ({dd.get('AbstractURL')})")
    except Exception as e:
        errors.append(e)
    q = re.sub(r"^(?:what|who|when|where|how|which|why)(?:'s| is| are| was| were| did| does| do)?\s+", "", query.strip(),
               flags=re.I).rstrip("?")
    try:
        s = _json("https://en.wikipedia.org/w/api.php?action=query&list=search&format=json&srlimit=4&srsearch="
                  + up.quote_plus(q))
        hits = (s.get("query") or {}).get("search") or []
    except Exception as e:
        hits = []
        errors.append(e)
    if not out and not hits and len(errors) == 2:
        raise errors[-1]                 # both sources failed: an error, not "nothing found"
    for i, h in enumerate(hits):
        title = h.get("title", "")
        snip = re.sub(r"<[^>]+>", "", h.get("snippet", ""))
        if i == 0:
            try:
                sm = _json("https://en.wikipedia.org/api/rest_v1/page/summary/" + up.quote(title.replace(" ", "_")))
                snip = sm.get("extract") or snip
            except Exception:
                pass
        out.append(f"{title} (en.wikipedia.org/wiki/{title.replace(' ', '_')}): {snip[:700 if i == 0 else 200]}")
    if not out:
        return None
    return "[WEB] From Wikipedia and DuckDuckGo instant answers (not a full web search):\n" + "\n".join(out)


def search(query, home=""):
    query = str(query or "").strip()
    if not query:
        return NOTHING
    routes = []
    if _WEATHER.search(query):
        routes.append(lambda: weather(query, home))
    if _FX.search(query) or (len(_codes(query)) >= 2 and _AMOUNT.search(query)) or re.search(r"\b[A-Z]{3}\s*(?:to|in|/)\s*[A-Z]{3}\b", query):
        routes.append(lambda: fx(query))
    if _VERSION.search(query):
        routes.append(lambda: version(query))
    if _NEWS.search(query):
        routes.append(lambda: news(query))
    routes.append(lambda: general(query))
    errors = []
    for r in routes:
        try:
            got = r()
        except Exception as e:
            errors.append(str(e)[:80])
            continue
        if got:
            return got
    if errors and len(errors) == len(routes):
        return f"[Search error: {errors[0]}] The internet may be down, or the search sources aren't answering."
    return NOTHING
