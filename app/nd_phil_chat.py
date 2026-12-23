"""Phil's own chat loop (2026-12-21).

Until now Phil's chat ran through NeuralDock's coding loop: one function of about 3,500 lines, whose rules about tests, edits and
workspaces reached a person asking about a gig ("STOPPED - the model returned an empty reply ... check those files"). A change for
one could break the other. This is only the chat: a short prompt, Phil's own tools, approvals, and the checks the quizzes showed
are needed. It is used in Philibert; NeuralDock never runs it.

  takes(nd, text, before, ...)   may this message come here? Building programs and pages, and the phone's hands, stay with the old loop.
  run(nd, ...)                   -> the same dict process_ai_response_with_tools() returns

nd is the launcher (its module-level names). ND_PHIL_LOOP=shared, or "phil_loop": "shared" in the config, goes back to the old loop:
the quiz runs both that way (phil_quiz.py --loop).

One message: ask the model -> run what it calls (asking the person first where that is due) -> ask again with the results -> check
the reply (_settle) -> done. Every check sends the model back at most once; the second time the person gets a plain, true sentence.
"""
import hashlib
import json
import os
import re
import sys
import threading
import time
from pathlib import Path

# what the chat offers, when this computer has it. The coding loop's own tools (run_script, design_review, update_plan ...) are not here.
TOOLS = ("band_info", "band_save", "teach_info", "recipe_info", "recipe_save", "notes_info", "notes_save", "remind_save", "remind_info", "memory_search",
         "open_item", "publish_app", "computer_info", "list_dir", "search_files", "read_file", "write_file", "edit_file",
         "web_search", "web_fetch", "generate_image", "ask_user")
WRITES = ("write_file", "edit_file")
ROUNDS, REWRITES = 10, 3
NL = "\n"

_CODE = re.compile(r"\b(?:build|code|program|write|create|make|fix|debug|refactor|edit|change|improve|finish)\b[^.?!\n:]{0,40}\b(?:scripts?|code|html|css|"
                   r"javascript|python|web ?pages?|web ?sites?|landing page|program|function|app|game|dashboard)\b", re.I)
_CODE_FILE = re.compile(r"\.(?:py|js|ts|jsx|tsx|html?|css|bat|ps1|sh|cs|cpp|java|go|rs)\b", re.I)


def takes(nd, text, before=(), agent_mode=False, session_id=None, only_file=None, allow_split=True):
    """True when this message is Phil's chat. before: the person's earlier messages, oldest first."""
    if agent_mode or only_file or not allow_split or getattr(nd._job_ctx, "phone_hands", None):
        return False
    if session_id and nd.recall_ctx(session_id, "await_model"):
        return False
    import nd_fakecall
    if nd_fakecall.own_code(text):
        return True
    code = lambda t: bool(_CODE.search(t) or _CODE_FILE.search(t))   # noqa: E731
    return not (code(str(text or "")) or (before and nd.is_followup(text) and code(str(before[-1] or ""))))


# ------------------------------------------------------------------------------- calls a model wrote as text
_XML = re.compile(r"<tool_call>(.*?)(?:</tool_call>|\Z)", re.S | re.I)
_FN = re.compile(r"<function=([A-Za-z_]\w*)\s*>(.*?)</function>", re.S | re.I)
_PARAM = re.compile(r"<parameter=([A-Za-z_]\w*)\s*>(.*?)</parameter>", re.S | re.I)
_LINE = re.compile(r"^[ \t]*TOOL:[ \t]*([A-Za-z_]\w*)[ \t]*(\{.*)$", re.M)


def _as_call(o, known):
    if not isinstance(o, dict):
        return None
    fn = o["function"] if isinstance(o.get("function"), dict) else o
    name, a = fn.get("name") or fn.get("tool"), fn.get("arguments", fn.get("parameters"))
    if isinstance(a, str):
        try:
            a = json.loads(a)
        except ValueError:
            return None
    return {"name": name, "arguments": a or {}} if name in known and isinstance(a or {}, dict) else None


def calls_in(text, known):
    """(calls, the text without them) for calls written as text: <tool_call>, <function=..>, TOOL: name {..}, or a bare JSON object."""
    out, dec = [], json.JSONDecoder(strict=False)
    text = str(text or "")

    def obj(s):
        try:
            return dec.raw_decode(s.strip())[0]
        except ValueError:
            return None

    for blk in _XML.findall(text):
        c = _as_call(obj(blk), known)
        out += [c] if c else []
    for name, body in _FN.findall(text):
        if name in known:
            out.append({"name": name, "arguments": {k: v.strip() for k, v in _PARAM.findall(body)}})
    rest = _FN.sub("", _XML.sub("", text))
    for m in _LINE.finditer(rest):
        a = obj(m.group(2))
        if m.group(1) in known and isinstance(a, dict):
            out.append({"name": m.group(1), "arguments": a})
    rest = _LINE.sub("", rest)
    if not out:
        for m in re.finditer(r"[\[{]", rest):
            if not re.search(r'"(?:name|tool|function)"\s*:', rest[m.start():m.start() + 120]):
                continue
            try:
                o, end = dec.raw_decode(rest[m.start():])
            except ValueError:
                continue
            found = [c for c in (_as_call(x, known) for x in (o if isinstance(o, list) else [o])) if c]
            if found:
                return found, (rest[:m.start()] + rest[m.start() + end:]).replace("```json", "").replace("```", "").strip()
    return out, rest.strip()


# a result that says it did not work: Band Manager and the reminders answer in words, the rest with a marker
_FAILED = re.compile(r"\[(?:ERROR|REFUSED|NOT |PROTECTED|NEEDS)|Could not do that|unknown band tool|No notes folder is set up")


# ------------------------------------------------------------------------------- one message
class Turn:
    def __init__(self, nd, model, messages, allow_all, approved, req_id, should_cancel, session_id, workspace):
        self.nd, self.model, self.messages = nd, model, list(messages or [])
        self.allow_all, self.approved = allow_all, approved if approved is not None else set()
        self.req_id, self.cancel, self.session_id = req_id, should_cancel, session_id
        self.workspace = workspace or ""
        users = [str(m.get("content") or "") for m in self.messages if isinstance(m, dict) and m.get("role") == "user"]
        self.said, self.before = (users[-1] if users else ""), users[:-1]
        self.calls, self.results = [], []        # the rows the page, the job file and the quiz read
        self.denied, self.refused = [], set()
        self.same, self.repeats = {}, 0
        self.writes, self.count = {}, {}         # writes per file; look-ups counted per kind
        self.sent_back = set()                   # which checks have already sent the model back
        self.web = {}                            # nd_outside
        self.native = True
        self.memory = ""
        self.held_back = []                      # the tools, while a plain question is answered without them
        self.stop = ""                           # a plain sentence that ends the message

    # --- status for the page
    def status(self, stage, detail, pct=50):
        if not self.req_id:
            return
        with self.nd._lock:
            old = self.nd._chat_status.get(self.req_id, {})
            self.nd._chat_status[self.req_id] = dict(old, stage=stage, detail=detail, pct=pct, start=old.get("start", time.time()))

    def cancelled(self):
        return bool(self.cancel and self.cancel())

    def _park(self, table, key, value, stage, detail):
        """Wait for the person (an approval or a question). -> the finished record, or "cancelled" / "timeout"."""
        nd, ev = self.nd, threading.Event()
        with nd._lock:
            table[self.req_id] = {"event": ev, "asked": time.time(), "needs": value, "approved": set(), "denied": set(),
                                  "answer": None, "option_id": None}
        self.status(stage, detail)
        with nd._lock:
            nd._chat_status.setdefault(self.req_id, {})[key] = value
        end, how = time.time() + nd.PERM_WAIT_SECONDS, ""
        while not ev.wait(0.25):
            if self.cancelled():
                how = "cancelled"
                break
            if time.time() > end:
                how = "timeout"
                nd.log(f"Job {self.req_id}: nobody answered", "warn")
                break
        with nd._lock:
            rec = table.pop(self.req_id, {})
            nd._chat_status.get(self.req_id, {}).pop(key, None)
        return "cancelled" if self.cancelled() else (how or rec)

    # --- the prompt
    def offered(self):
        """(tool schemas for this message, the names this chat could use)."""
        nd = self.nd
        import nd_fakecall
        try:
            import nd_own_names
            self.own_names = nd_own_names.found(nd._CONFIG_DIR, " ".join(self.before[-1:] + [self.said]),
                                                vault=getattr(nd.obs(), "vault", None))
            near = None if self.own_names else nd_own_names.touches(nd._CONFIG_DIR, self.said)
            self.own_names = self.own_names or ([near] if near else [])
        except Exception as e:
            nd.log(f"Own names not checked: {e}", "warn")
            self.own_names = []
        off = set(nd.portable_drop()) | (set() if nd.internet_on() else {"web_search", "web_fetch"})
        allow = getattr(nd._job_ctx, "tool_allow", None)
        tools = [t for t in nd.TOOL_SCHEMAS if t["function"]["name"] in TOOLS and t["function"]["name"] not in off
                 and (allow is None or t["function"]["name"] in allow)]
        names = {t["function"]["name"] for t in tools}
        self.own = nd_fakecall.own_code(self.said)
        if self.own:
            nd.log("Asked to change Philibert itself - answered with no tools offered", "info")
            return [], names - {"list_dir", "search_files", "read_file", "write_file", "edit_file"}
        if not nd.wants_tools(self.said, self.before):
            nd.log("A plain question - answered without the tool list, so the model thinks it through", "info")
            self.held_back = tools
            return [], names
        return tools, names

    def system(self):
        nd, now = self.nd, time.strftime("%A %d %B %Y")
        memory = nd.memory_to_prompt(nd.load_memory(), user_text=self.said, budget=self.prof["memory_budget_chars"]) or ""
        self.memory = memory
        if not self.tools:
            return (nd.philibert_prompt().strip() + f"\n\nToday is {now}. Answer from your own knowledge. Think it through and check your answer "
                    "before you give it - count, add up and list carefully. If you are not sure, say so rather than guess."
                    + (NL + NL + memory[:3000] if memory.strip() else ""))
        out = nd.philibert_prompt().strip()
        try:
            import nd_guides
            out += nd_guides.block(self.said, self.before, model=self.model) or ""
        except Exception as e:
            nd.log(f"App guides skipped: {e}", "warn")
        out += ("\n\nWHAT THIS CHAT CANNOT DO: see the screen, click or type on it, run commands, install or uninstall programs, change the volume or "
                "the computer's settings, delete, rename or move files (taking a line out of a file is fine: edit_file), post on the Group Board, print, send texts, emails or messages (a reminder is not a message), change a recipe that is already in Yes Chef!, "
                "change Philibert itself" + ("" if "generate_image" in self.names else ", or make pictures (Image Generation isn't set up on this computer)")
                + ". Asked for one of these, say so plainly in a sentence or two and offer what you can do instead. Never write a script or a file to get "
                "around it.")
        home = Path.home()
        out += (f"\n\nFACTS\nToday is {now}, {time.strftime('%H:%M')}. The computer runs {'Windows' if sys.platform == 'win32' else 'macOS' if sys.platform == 'darwin' else sys.platform}."
                f" Their own folder is {home}. A new file with no folder named goes in {home / 'Documents'}: say where you put it.")
        if memory.strip():
            out += NL + NL + memory
        work = nd.session_work_prompt(self.session_id)
        if work:
            out += NL + NL + work
        if self.own_names:
            out += ("\n\nIN THEIR OWN RECORDS, named in this message: " + "; ".join(f"\"{n}\" is {w} - look with {t}" for n, w, t in self.own_names) + ".")
        import nd_phil_facts
        out += nd_phil_facts.cannot_note(self.said, self.own_names)
        project = nd.project_instructions_for(self.workspace)
        if project:
            out += f"\n\nPROJECT \"{project[0]}\" - their standing instructions for it:\n{project[1]}"
        return out

    def text_tools(self):
        """The tool list for a model whose template has no tool calling."""
        rows = []
        for t in self.tools:
            f = t["function"]
            args = ", ".join(f"{k}: {(v.get('description') or v.get('type') or '')[:60]}" for k, v in (f["parameters"].get("properties") or {}).items())
            rows.append(f"- {f['name']} {{{args}}}: {f['description'][:150]}")
        return ("\n\nTOOLS. To use one, reply with a single line and nothing else:\nTOOL: name {\"argument\": \"value\"}\nThe result comes back in the "
                "next message.\n" + NL.join(rows))

    # --- asking the model
    def size(self):
        return sum(len(str(m.get("content") or "")) for m in self.convo)

    def fit(self):
        """Keep the prompt inside the window: old tool results shrink first, then the oldest chat goes. Never the system prompt or
        this message (Ollama itself drops the oldest silently, the system prompt first)."""
        nd = self.nd
        room = int((self.prof["num_ctx"] * nd.PRESEND_MAX_SHARE - len(json.dumps(self.tools)) / 4) * nd.chars_per_token(self.model))
        if self.size() <= room:
            return
        before = self.size()
        tool = [m for m in self.convo if m.get("role") == "tool"]
        for m in tool[:-1]:
            if len(m["content"]) > 700:
                m["content"] = m["content"][:600] + "\n[...shortened]"
        while self.size() > room and self.at > 1:
            del self.convo[1]
            self.at -= 1
        if self.size() > room and tool and len(tool[-1]["content"]) > 2000:
            tool[-1]["content"] = nd.clip_tool_result(tool[-1]["content"], max(2000, len(tool[-1]["content"]) - (self.size() - room)))
        nd.log(f"Fitted the chat into the window: {before} -> {self.size()} characters", "warn")

    def ask(self, rnd):
        """-> (content, calls). One model reply."""
        nd = self.nd
        self.fit()
        tick = lambda n: self.status("generating", f"Writing... ~{n * 2} tokens", 55)   # noqa: E731
        stream = lambda d: nd.stream_append(self.req_id, d)   # noqa: E731
        again = False
        if self.native:
            r = nd.ollama_chat_native(self.model, self.convo, self.tools, status_cb=tick, text_cb=stream)
            if r.get("native_ok"):
                if r.get("prompt_tokens"):
                    nd.learn_chars_per_token(self.model, self.size(), r["prompt_tokens"])
                    nd.agent_activity(self.req_id, "context", f"context {r['prompt_tokens']}/{self.prof['num_ctx']} tok", "")
                again = bool(r.get("retry_as_text") or r.get("stream_error"))
                if not again:
                    return (r.get("content") or "").replace("\\_", "_"), [
                        {"name": c.get("name") or "", "arguments": c.get("arguments") if isinstance(c.get("arguments"), dict) else {}}
                        for c in r.get("tool_calls") or []]
            else:
                self.native = False
                self.convo[0] = dict(self.convo[0], content=self.convo[0]["content"] + (self.text_tools() if self.tools else ""))
        return nd.ollama_chat(self.model, self.convo, status_cb=tick, clean=False, text_cb=stream).replace("\\_", "_"), []

    # --- approvals
    def key(self, c):
        if self.tier(c) != "red":
            return c["name"]
        return c["name"] + ":" + hashlib.sha1(json.dumps(c["arguments"], sort_keys=True, default=str).encode()).hexdigest()[:10]

    def tier(self, c):
        if c["name"] == "open_item":
            try:
                import nd_open
                plan = nd_open.plan(self.nd._open_ctx(), c["arguments"])
                if plan["kind"] != "program":
                    return "green"
                c["label"] = f"Start {plan['label']}"       # starting a program is asked each time, by its name
            except Exception:
                pass
            return "red"
        return self.nd.TOOL_TIERS.get(c["name"], "yellow")

    def needs(self, calls):
        """The approval cards still due for these calls."""
        nd, out = self.nd, []
        import nd_asks
        import nd_outside
        if nd.agent_settings()["admin_mode"] or self.allow_all:
            return out
        level = str(nd._config.get("agent_autonomy", "ask")).lower()
        level = "autonomous" if level == "auto" else level if level in ("ask", "trusted", "autonomous") else "ask"
        free = {"ask": (), "trusted": ("yellow",), "autonomous": ("yellow", "red")}[level]
        for c in calls:
            tier = self.tier(c)
            if tier == "green" or c["name"] not in self.names:
                continue                                    # not offered here: refused when it runs, never put to the person
            held = nd_outside.holds(c["name"], self.web, level)
            program = c["name"] == "open_item"
            if not held and (tier in free or nd_asks.skip(nd._config, c["name"], program=program)):
                nd.log(f"Not asking for {c['name']} ({level}, or switched off in Control Panel > Ask First)", "info")
                continue
            k = self.key(c)
            if k in self.approved or c["name"] in self.approved or k in self.refused:
                continue
            n = {"tool": c["name"], "arg": (c.get("label") or json.dumps(c["arguments"], default=str))[:400 if tier == "red" else 120], "tier": tier, "key": k,
                 "warning": nd_outside.why(self.web) if held else "",
                 "scope": "this exact command only" if tier == "red" else "remembered for the rest of this chat"}
            try:                                            # the card names its Ask First switch, where there is a Control Panel
                import nd_retro_desktop
                kind = nd_asks.kind_for(c["name"], program=program)
                if kind and nd_retro_desktop.edition(nd._CONFIG_DIR) == "full":
                    n["switch"] = dict(nd_asks.KINDS)[kind]
            except Exception as e:
                nd.log(f"ask-first hint skipped: {e}", "warn")
            out.append(n)
        return out

    # --- running a tool
    def look(self, kind, most, word):
        """Counts look-ups of one kind for this message; the refusal once there have been enough."""
        self.count[kind] = self.count.get(kind, 0) + 1
        if self.count[kind] <= most:
            return ""
        return (f"[REFUSED] That makes {self.count[kind]} {word} for this message - no more. Answer from what you found, or tell them plainly you "
                "couldn't find it.")

    def path(self, raw):
        """A path as given; a bare name goes in their Documents (or the project's folder)."""
        import nd_phil_facts
        p = nd_phil_facts.their_path(str(raw or "").strip().strip('"').strip("'"), self.said)
        if p and not Path(p).is_absolute() and not re.match(r"^[A-Za-z]:", p) and p[:1] not in "{[<~":
            return str(Path(self.workspace or Path.home() / "Documents") / p)
        return str(Path(p).expanduser()) if p.startswith("~") else p

    def tool(self, name, a):
        """Run one tool. -> its result as text; every result starts with a marker."""
        nd = self.nd
        a, _ = nd.unpack_kv_args(a)
        allow = getattr(nd._job_ctx, "tool_allow", None)
        if allow is not None and name not in allow:
            if nd.TOOL_TIERS.get(name, "red") != "green":
                nd._phone_refused.add(getattr(nd._job_ctx, "phone_job", ""))
                return (f"[NOT AVAILABLE] {name} cannot be used from the phone: from the phone nothing on the computer can be changed. Tell them to do "
                        "that on the computer.")
            return f"[NOT AVAILABLE] {name} is not available from the phone. Answer without it."
        off = nd.network_refusal(name, a)
        if off:
            return off
        if name not in self.names:
            return (f"[NOT AVAILABLE] This chat has no {name}. Use the tools you were given, or tell them plainly it can't be done from here.")
        if name in ("band_save", "recipe_save", "notes_save", "remind_save", "write_file", "edit_file"):
            import nd_phil_facts
            if name == "notes_save" and nd_phil_facts.is_a_file(a, self.said) and "write_file" in self.names:
                return ("[REFUSED] They asked for a file on the computer, not a note, so nothing was saved. Use write_file with the full path "
                        "(edit_file for a file that is already there).")
            same = name == "recipe_save" and nd_phil_facts.alters_recipe(self.said, self.own_names)
            if same:
                return (f"[REFUSED] They want \"{same}\" changed, and a saved recipe can't be changed from this chat, so nothing was saved. Tell them so plainly, and "
                        "that they can change it in Yes Chef!. You may offer to save a separate copy with the change.")
            if nd_phil_facts.asks_to_send(self.said):
                return "[REFUSED] They asked for a message to be sent, not for anything to be saved, so nothing was saved. Say plainly that you can't send it."
            if nd_phil_facts.only_asks(self.said) or name == "recipe_save" and nd_phil_facts.only_wants_to_know(self.said):
                nd.log(f"{name} refused: they only asked a question", "warn")
                return "[REFUSED] They only asked a question, so nothing was saved or changed. Answer it from what you found. You may offer to save something."
        try:
            return self._tool(name, a)
        except Exception as e:
            nd.log(f"{name} failed: {type(e).__name__}: {e}", "error")
            return f"[ERROR] {name}: {e}"

    def _tool(self, name, a):
        nd = self.nd
        if name in ("band_info", "band_save"):
            import nd_band
            import nd_bands
            return f"[BAND: {nd_bands.active(nd._CONFIG_DIR)['name']}] " + nd_band.tool(name, a, nd_bands.db_path(nd._CONFIG_DIR))
        if name == "teach_info":
            import nd_yoteach
            return "[YO TEACH] " + nd_yoteach.tool(name, a, nd._CONFIG_DIR / "yoteach.db")
        if name == "recipe_info":
            import nd_notes
            import nd_yeschef
            o = nd.obs()
            return "[YES CHEF] " + nd_yeschef.tool(name, a, nd._CONFIG_DIR, notes=lambda q: nd_notes.tool("notes_info", {"what": "find", "query": q}, str(o.vault)) if o and getattr(o, "vault", None) else "")
        if name == "recipe_save":
            import nd_yeschef
            return "[YES CHEF] " + nd_yeschef.add(a, nd._CONFIG_DIR)
        if name in ("notes_info", "notes_save"):
            import nd_notes
            o = nd.obs()
            if not o or not getattr(o, "vault", None):
                return "[NOTES] No notes folder is set up."
            return "[NOTES] " + nd_notes.tool(name, a, str(o.vault), lambda op, p: nd.vault_event(op, p, "assistant"), said=nd_notes.secret_tokens(self.said))
        if name in ("remind_save", "remind_info"):
            import nd_bands
            import nd_reminders
            settled = any(r["tool"] == "ask_user" for r in self.results)
            if (name == "remind_save" and str(a.get("action") or "add").lower() == "add" and not settled and nd_reminders.has_time(a.get("when"))
                    and not nd_reminders.time_was_said(NL.join(self.before[-1:] + [self.said]))):
                nd.log(f"remind_save: a time nobody gave ({a.get('when')}) - asking for it", "warn")
                return "[REMINDERS] " + nd_reminders.NO_TIME.format(day="no time")
            return "[REMINDERS] " + nd_reminders.tool(name, a, nd._CONFIG_DIR, band_db=nd_bands.db_path(nd._CONFIG_DIR), asked=self.said, settled=settled)
        if name == "memory_search":
            o = nd.obs()
            return "[MEMORY] " + (o.lookup(str(a.get("query") or "")) if o else "No notes folder is set up.") + "".join(
                f"\n(\"{n}\" is {w} in their own records, not in here: look with {t}.)" for n, w, t in self.own_names)
        if name == "open_item":
            import nd_open
            return nd_open.tool(a, nd._open_ctx())
        if name == "computer_info":
            return "[INFO] " + nd.computer_info()
        if name == "generate_image":
            return nd.tool_generate_image_portable(a)
        if name == "publish_app":
            import nd_retro_desktop
            r = nd_retro_desktop.publish(nd.APPS_DIR, a.get("path", ""), a.get("name", ""), a.get("entry", ""), a.get("icon", ""))
            return f"[OK] \"{r['name']}\" is on the desktop now." if r["ok"] else "[ERROR] " + r["msg"]
        if name == "web_search":
            return self.look("web", nd.WEB_SEARCH_MAX, "web searches") or "[WEB] " + nd.web_search(a.get("query", ""), open_search=self.open_search)
        if name == "web_fetch":
            return "[WEB] " + nd.web_fetch(a.get("url", ""))
        if name in ("list_dir", "search_files"):
            no = self.look("look", nd.LOOK_MAX, "folder listings and searches")
            if no:
                return no
            import nd_phil_facts
            a = {k: nd_phil_facts.their_path(v, self.said) if k in ("path", "root") else v for k, v in a.items()}
            return "[FILE] " + (nd.fs_list_dir(a.get("path", "")) + "\n(Names only: what is written inside the files is not shown. search_files looks inside them.)"
                                if name == "list_dir" else nd.fs_search_files(a.get("root", ""), a.get("pattern", "")))
        if name == "read_file":
            return "[FILE] " + nd.fs_read_file(self.path(a.get("path")), a.get("offset", 0), a.get("limit"))
        if name == "ask_user":
            return self.question(a)
        return self.write(name, a)

    def write(self, name, a):
        nd = self.nd
        a = dict(a, path=self.path(a.get("path")))
        hit = nd.protected_path(a["path"])
        if hit:
            nd.log(f"{name} refused: {nd.PRODUCT}'s own {hit} folder", "warn")
            return (f"[PROTECTED] That is {nd.PRODUCT}'s own program ({hit} on the drive). {nd.PRODUCT} never changes itself - nothing was written. Do not "
                    "try again or by another path.")
        if name == "edit_file":
            import nd_phil_facts
            if not str(a.get("old_text") or "").strip() and str(a.get("new_text") or "").strip() and Path(a["path"]).is_file():
                whole = Path(a["path"]).read_text(encoding="utf-8", errors="replace").rstrip()
                if whole:                                    # nothing named to replace: it goes at the end
                    a.update(old_text=whole, new_text=whole + "\n" + str(a["new_text"]).strip("\r\n"))
            lost = nd_phil_facts.loses_a_line(self.said, a.get("old_text"), a.get("new_text"))
            if lost:
                return (f"[EDIT REFUSED] They asked you to add something, and this would remove their line {lost[:80]!r}. Nothing was changed. Put that "
                        "line in new_text as well, with the new one below it.")
            nd._remember_original(self.req_id, a["path"])
            return "[FILE] " + nd.fs_edit_file(a["path"], a.get("old_text", ""), a.get("new_text", ""), self.workspace)
        path, content, note = nd.repair_write_args(a, self.workspace, self.said)
        if path is None:
            return note
        lost = nd.write_would_lose(path, content, replace=str(a.get("replace")).lower() == "true", asked=self.said)
        if lost:
            return lost
        nd._remember_original(self.req_id, path)
        nd._backup_file(path)
        saved = nd.fs_write_file(path, content)
        bad = nd._verify_file(path)
        return f"[FILE] Written to: {saved}" + (f"\nVERIFY FAILED - {bad}\nFix it with edit_file." if bad else " Verified OK.") + (f"\n(NOTE: {note}.)" if note else "")

    def open_search(self, url):
        """No search key: a question only a search engine answers opens in THEIR browser, once per message, never for the phone."""
        nd = self.nd
        if self.count.get("browser") or getattr(nd._job_ctx, "tool_allow", None) is not None:
            return False
        self.count["browser"] = 1
        if not os.environ.get("ND_OPEN_DRY"):
            nd.webbrowser.open(url)
        nd.log(f"Opened a web search in the browser: {url[:120]}", "info")
        return True

    def question(self, a):
        raw = a.get("options") or []
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except ValueError:
                raw = [s.strip() for s in raw.split("|") if s.strip()]
        opts = []
        for n, o in enumerate(raw if isinstance(raw, list) else [], 1):
            o = o if isinstance(o, dict) else {"label": str(o)}
            opts.append({"id": str(o.get("id") or f"opt{n}")[:40], "label": str(o.get("label") or o.get("text") or o.get("title") or "")[:200],
                         "detail": str(o.get("detail") or o.get("description") or "")[:500], "cost": str(o.get("cost") or "")[:120]})
        ask = str(a.get("question") or a.get("prompt") or "")[:2000]
        if not ask.strip():
            return "[ERROR] ask_user needs a question."
        if not self.req_id or self.nd._config.get("agent_unattended", False):
            return "[ask_user] There is no way to ask right now. Take the safest reasonable choice, carry on, and say which one you made."
        rec = self._park(self.nd._ask_waits, "awaiting_question", {"question": ask, "options": opts, "allow_free_text": a.get("allow_free_text") is not False},
                         "asking", "Waiting for you: " + ask[:60])
        if rec == "cancelled":
            return "[ask_user] Cancelled before they answered."
        if rec == "timeout":
            return "[ask_user] No answer. Take the safest reasonable choice and say which one you made."
        said = next((o["label"] for o in opts if o["id"] == rec.get("option_id")), "")
        said = " - ".join(x for x in (said, str(rec.get("answer") or "")) if x)
        return f"[ask_user] They answered: {said}\nAct on that now." if said else "[ask_user] They closed the question without answering. Do nothing risky, and say so."

    def do(self, calls):
        """Run the calls of one reply, asking first where that is due. -> a finished result dict when the message ends here, else None."""
        nd = self.nd
        import nd_outside
        import nd_phil_facts
        for c in calls:                                      # before the approval card, so it shows what will really be saved
            if c["name"] in WRITES and isinstance(c["arguments"], dict):
                a, _ = nd.unpack_kv_args(c["arguments"])     # the file first: the card is short, and which file is what matters
                c["arguments"] = {"path": self.path(a.get("path")), **{k: v for k, v in a.items() if k != "path"}}
            if c["name"] in ("band_save", "recipe_save"):
                a, _ = nd.unpack_kv_args(c["arguments"])
                c["arguments"], c["left_out"] = nd_phil_facts.unsaid(c["name"], a, self.heard())
                c["arguments"], there = nd_phil_facts.named_venue(c["name"], c["arguments"], [n for n, w, _ in self.own_names if w == "a venue"], self.said)
                if there:
                    nd.log(f"band_save: the venue they named is {there}, not the number he gave", "warn")
                c["arguments"], moved = nd_phil_facts.next_year(c["name"], c["arguments"], self.said)
                if moved:
                    nd.log(f"band_save: {moved}", "warn")
                if c["left_out"]:
                    nd.log(f"{c['name']}: left out what nobody said: {', '.join(c['left_out'])}", "warn")
        due = [] if self.stop else self.needs(calls)
        if due:
            if not self.req_id:                              # a caller with nobody to ask: it asks, and sends the message again
                return self.result("", needs=due)
            nd.agent_activity(self.req_id, "ask", "permission needed", ", ".join(n["tool"] for n in due[:3]))
            rec = self._park(nd._perm_waits, "awaiting_permission", due, "awaiting", "Waiting for you: " + ", ".join(n["tool"] for n in due[:3]))
            if rec == "cancelled":
                return self.result("[cancelled]")
            if rec != "timeout":
                self.approved |= set(rec.get("approved") or ())
            self.refused |= {n["key"] for n in self.needs(calls)}
        self.status("tools", ", ".join(c["name"] for c in calls[:4]), 75)
        got = []
        for c in calls:
            name, a = c["name"], c["arguments"]
            arg = json.dumps(a, default=str)[:120]
            sig = name + json.dumps(a, sort_keys=True, default=str)
            where = nd._arg_path(a) or ""
            if self.key(c) in self.refused:
                self.denied.append({"tool": name, "path": where, "arg": arg})
                r = ("[DENIED] The person said no, so this did NOT run and nothing changed. Don't try it again or another way round it. Say plainly that it "
                     "was not done, and ask what they would like instead.")
            elif sig in self.same:
                self.repeats += 1
                r = "[ALREADY DONE] You made this exact call already. This is what it returned - answer from it now:\n" + self.same[sig]
            elif name in WRITES and self.writes.get(nd._path_key(self.path(a.get("path"))), 0) >= REWRITES:
                self.stop = self.untidy(self.path(a.get("path")))
                r = "[REFUSED] That file was already written several times for this message."
            else:
                t = time.time()
                nd.agent_activity(self.req_id, "tool", name, nd._activity_target(a))
                r = nd_outside.mark(name, str(self.tool(name, a)), self.web)
                if c.get("left_out"):
                    r += (f"\n(Left out, because the person never gave it: {', '.join(c['left_out'])}. Do not say it was saved, and do not fill it in "
                          "yourself. You may ask them for it.)")
                ok = not nd.write_result_failed(r) if name in WRITES else not _FAILED.search(r[:160])
                nd.agent_activity(self.req_id, "done", name, nd._activity_target(a), ok=ok, secs=time.time() - t)
                nd.log(f"Tool {name}: {arg}", "info")
                nd.note_session_work(self.session_id, name, a, r)
                if name in WRITES and ok:
                    k = nd._path_key(self.path(a.get("path")))
                    self.writes[k] = self.writes.get(k, 0) + 1
                if ok and name in nd.PHIL_DOING_TOOLS:
                    self.same.clear()                        # something changed: looking again is not a repeat
                self.same[sig] = r
                c["ok"] = ok
            got.append(r)
            self.calls.append({"tool": name, "arg": arg, "path": a.get("path"), "failed": name in WRITES and not c.get("ok")})
            self.results.append({"tool": name, "arg": arg, "result": r, "ok": bool(c.get("ok"))})
        self.add_results(calls, got)
        if self.repeats >= 2 and not self.stop:
            nd.log("Stuck on one call - answered from what the tools already returned", "warn")
            self.stop = self.from_results("You kept asking your tools the same thing.")
        return None

    def add_results(self, calls, got):
        most = self.prof["tool_result_chars"]
        if not self.native:
            self.convo.append({"role": "assistant", "content": NL.join("TOOL: %s %s" % (c["name"], json.dumps(c["arguments"], default=str)) for c in calls)})
            self.convo.append({"role": "user", "content": NL.join(f"[Result of {c['name']}]\n{self.nd.clip_tool_result(r, most)}" for c, r in zip(calls, got))
                               + "\n\nIf the request needs another tool, use it. Otherwise answer them now."})
            return
        ids = [f"call_{len(self.convo)}_{n}" for n in range(len(calls))]
        self.convo.append({"role": "assistant", "content": "", "tool_calls": [
            {"id": i, "type": "function", "function": {"name": c["name"], "arguments": c["arguments"]}} for i, c in zip(ids, calls)]})
        for i, c, r in zip(ids, calls, got):
            self.convo.append({"role": "tool", "tool_name": c["name"], "tool_call_id": i, "content": self.nd.clip_tool_result(r, most)})

    # --- the reply
    def heard(self):
        """What a fact may come from: everything said in this chat, what the tools returned, and the memory notes - but not a small
        number in those: the "1 egg" of one recipe made "one onion" in another look like something that was said."""
        import nd_phil_facts
        return NL.join([str(m.get("content") or "") for m in self.messages if isinstance(m, dict)] + [r["result"] for r in self.results]
                       + [nd_phil_facts.no_small_numbers(self.memory)])

    def did(self):
        """What really got done for this message."""
        return [r for r in self.results if r["ok"] and r["tool"] in self.nd.PHIL_DOING_TOOLS]

    def from_results(self, why):
        """The model has gone quiet or round in circles: one last answer from what came back, or a plain sentence that is true."""
        said = self.nd.phil_answer_from(self.model, self.convo, self.results, why)
        done = self.did()
        if said.startswith("I got stuck") and done:
            last = done[-1]
            m = re.search(r"\[OK\]\s*(.+)", last["result"])
            where = "in Band Manager" if last["tool"] == "band_save" else Path(str(next((c["path"] for c in reversed(self.calls) if c["path"]), ""))).name
            return "That's done: " + m.group(1).strip() if m else f"That's done - it's saved {where if last['tool'] == 'band_save' else 'in ' + where}."
        return said

    def untidy(self, path):
        p, n = Path(path), None
        try:
            n = [x for x in p.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()]
        except OSError:
            pass
        return (f"I didn't manage to change {p.name} cleanly - I wrote it {REWRITES} times and stopped myself. "
                + (f"It now has {len(n)} line{'' if len(n) == 1 else 's'}" + (f", starting with \"{n[0].strip()[:60]}\"" if n else "") + ". " if n is not None else "")
                + "Tell me what it should say and I'll put it right.")

    def back(self, why, words):
        """Send the model back once for this reason. False when it has had its chance."""
        if why in self.sent_back:
            return False
        self.sent_back.add(why)
        self.nd.log(f"Reply sent back once: {why}", "warn")
        self.convo.append({"role": "user", "content": words})
        return True

    def settle(self, content):
        """The reply's checks. -> the text for the person, or None when the model was sent back."""
        nd = self.nd
        import nd_fakecall as F
        import nd_open
        text = nd.clean_ai_response(content or "").strip()
        if text.strip("[]. ") == "No response":
            text = ""
        if not text:
            if self.back("empty", "Your last reply was empty. " + (
                    "If what they asked for is not done yet, do it now with a tool. If it is, or you only had to look, answer them now from what the tools "
                    "returned." if self.results else "Answer the person's last message now, in plain words.")):
                return None
            if self.results:
                return self.from_results("Your last reply was empty.")
            return nd.clean_ai_response(nd.ollama_chat(self.model, self.convo) or "").strip().replace("[No response]", "") or (
                "I couldn't put an answer together for that. Could you ask me again a little differently?")
        if nd.imitates_tool_results(text):
            if nd.ok_recap(text, self.results) or nd.echo_is_recap(text, self.results):
                text = re.sub(r"(?m)^[ \t]*\[[A-Z ]+\][ \t]*", "", text).strip()
            elif self.back("typed a result", "You typed a tool result yourself. Nothing ran, so nothing happened. Call the tool for real, or tell them plainly "
                           "what you can't do."):
                return None
            else:
                return self.from_results("You typed results that no tool gave you.") if self.results else F.NOT_DONE
        lacks = F.ability_claim(text, self.names)
        if lacks:
            nd.log(f"Reply claims it can use {lacks}, which this chat doesn't have - said so instead", "warn")
            return F.cant(lacks)
        import nd_phil_facts
        if self.held_back and nd_phil_facts.needed_tools(text, self.said):
            nd.log("Not a plain question after all - asked again with the tools", "warn")
            self.tools, self.held_back = self.held_back, []
            self.convo[0] = {"role": "system", "content": self.system() + ("" if self.native else self.text_tools())}
            return None
        # A record of theirs is named and he answered without opening it: "it isn't in my notes", "let me look", a made-up figure.
        # Asked again, the 8B said "let me look" twice and then invented a baking time (2026-12-22). So it is opened for him, once.
        # Next it answered "the chilli feeds 4 people" without looking, and happened to be right (2026-12-23): now it is always opened.
        if self.tools and self.own_names and not self.calls and not nd_phil_facts.cannot_note(self.said, self.own_names):
            import nd_own_names
            # a note's title is a weaker sign than a recipe or a person: that one only when his answer shows he should have looked
            unsure = nd_phil_facts.denies_having(text) or nd_phil_facts.offers_to_look(text, False) or nd.announces_unfinished_work(text)
            look = [{"name": t, "arguments": nd_own_names.look(n, w)} for n, w, t in self.own_names[:2] if t in self.names and (unsure or w != "a note")]
            if look:
                nd.log("Answered without opening the record they named - opened it for him", "warn")
                self.convo.append({"role": "user", "content": "Look in their own records first. Then answer from what comes back, or do what they asked with the tool for it."})
                self.do(look)
                return None
        # "Done: Blue Room (played). Coming up: ..." after looking, to a question: a list, not a claim (quiz 2026-12-22)
        answer = bool(self.calls) and nd_phil_facts.only_asks(self.said)
        if not answer and not any(c["tool"] in nd.PHIL_DOING_TOOLS for c in self.calls):
            claim = F.claimed(text, list(nd_open.NAMES.values()), looked=bool(self.calls))
            if claim:
                nd.log(f"Reads like a claim: {claim[:80]!r}", "info")
                self.convo.append({"role": "assistant", "content": text})
                return None if self.back("claimed it was done", F.claim_nudge(claim, looked=bool(self.calls))) else F.NOT_DONE
        if not self.calls:
            size = F.computer_figure(text, NL.join(str(m.get("content") or "") for m in self.convo))
            if size:
                # its own words stay out of the chat: there they would count as something that was said
                if "computer_info" in self.names and self.tools and self.back("a size nobody looked up", F.figure_nudge(re.sub(r"\d", "#", size))):
                    return None
                return F.NOT_LOOKED
        if self.tools and not self.calls and "web_search" in self.names and nd_phil_facts.says_no_web(text) and self.back("said it can't use the web", nd_phil_facts.WEB_NUDGE):
            return None
        if self.tools:
            import nd_phil_facts as facts
            # a record of theirs is named: a figure from some other note ("100 g sugar" of the banana bread) proves nothing
            known = NL.join(str(m.get("content") or "") for m in self.messages if isinstance(m, dict)) if self.own_names else self.heard()
            guess = "" if self.calls else facts.own_figure(text, " ".join(self.before[-1:] + [self.said]), known)
            offer = facts.offers_to_look(text, bool(self.calls))
            if guess:                                        # its own words stay out of the chat, or they would count as said
                return None if self.back("a figure of theirs nobody looked up", facts.own_nudge(facts.without_figures(guess))) else facts.NO_FIGURE
            if offer and self.back("asked leave to look" + (" again" if self.calls else ""), facts.offer_nudge(offer)):
                return None
        asked = [r for r in self.results if r["tool"] == "remind_save"]
        if asked and "[NEEDS A TIME]" in asked[-1]["result"] and "?" not in text and self.back("a reminder that isn't saved", "The reminder is NOT saved. Call remind_save "
                "with the day and the time, or 'morning' if they gave none, or ask them what time."):
            return None
        if self.tools and nd.announces_unfinished_work(text):
            if self.back("only said what it would do", "You said what you were going to do, but did not do it. Call the tool now, or give them the answer."):
                return None
            if self.results:
                return self.from_results("You keep saying what you will do.")
            self.tools = []                                  # nothing to look up after all: then in its own words, without the tools
            if self.back("still only said what it would do", "There is nothing to look up for this. Answer them now, from what you know, in plain words."):
                return None
        cant = nd_phil_facts.missing_cant(self.said, text)
        if cant:
            text = cant + NL + NL + text
        wrong = nd.claims_refused_work(text, self.denied, nothing_succeeded=not self.did()) if self.denied else []
        if wrong:
            text = text.rstrip() + nd.refused_work_note(wrong)
        ghosts = nd.unverified_write_claims(text)
        if ghosts:
            text = text.rstrip() + "\n\n(I looked, and " + ", ".join(Path(g).name for g in ghosts[:3]) + " isn't there - it was not saved.)"
        return text

    def result(self, text, needs=None):
        out = {"final_response": text, "tool_calls": self.calls, "tool_results": self.results, "needs_permission": needs,
               "files_written": self.nd._written_paths(self.calls), "next_actions": None, "model_used": self.model}
        if needs:
            out["pending_response"] = text
        return out

    def run(self):
        nd = self.nd
        self.prof = nd.model_profile(self.model)
        nd.set_active_profile(self.prof)
        self.tools, self.names = self.offered()
        import nd_fakecall as F
        self.convo = [{"role": "system", "content": self.system()}] + [dict(m) for m in self.messages if isinstance(m, dict)]
        self.at = max((n for n, m in enumerate(self.convo) if m.get("role") == "user"), default=1)      # where this message starts
        if self.own:
            self.convo[self.at]["content"] = str(self.convo[self.at].get("content") or "") + F.OWN_CODE_NOTE
        elif "generate_image" in self.names and self.tools and nd.wants_image(self.said):
            self.convo[self.at]["content"] = str(self.convo[self.at].get("content") or "") + nd.IMAGE_DIRECTIVE
        known = set(nd.TOOL_TIERS) | {t["function"]["name"] for t in nd.TOOL_SCHEMAS}
        cold = not nd._model_resident(self.model)
        most = min(ROUNDS, int(nd._config.get("agent_max_rounds", 14)))
        for rnd in range(1, most + 1):
            if self.cancelled():
                return self.result("[cancelled]")
            nd.agent_round(self.req_id, rnd)
            if cold and rnd == 1:
                self.status("loading", "Loading the model from the drive - the first answer after a start takes up to a minute", 25)
            else:
                self.status("thinking", "Thinking..." if rnd == 1 else "Reading what came back...", 35)
            content, calls = self.ask(rnd)
            if self.cancelled():
                return self.result("[cancelled]")
            if not calls:
                calls, content = calls_in(content, known)
            if not calls:
                calls = [{"name": c["name"], "arguments": c.get("arguments") or {}} for c in nd.parse_funcall_calls(content, known)]
            if not calls and not self.calls:
                bare = F.bare_call(content, known)
                if bare:
                    args = F.args_for(*bare) if bare[0] in self.names else None
                    if not args:
                        return self.result(F.cant(bare[0]))
                    calls = [{"name": bare[0], "arguments": args}]
            if calls:
                end = self.do(calls)
                if end:
                    return end
                if self.stop:
                    return self.result(self.stop)
                continue
            text = self.settle(content)
            if text is not None:
                return self.result(text)
        return self.result(self.from_results("You have used all your steps for this message."))


def run(nd, model, messages, workspace=None, allow_all=False, approved=None, req_id=None, should_cancel=None, session_id=None):
    return Turn(nd, model, messages, allow_all, approved, req_id, should_cancel, session_id, workspace).run()
