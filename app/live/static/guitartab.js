/* Philibert TabCrafter: a solo guitar recording -> tablature (nd_guitartab.py does the work).
 * The page: your tabs on the left; a drop zone for a new recording; the strings, tuning and
 * tempo (typed, tapped or listened for); the tab, drawn here so edits are instant; a player
 * for the recording (the tab follows it) and for the tab itself; click a fret to fix it.
 * Also the Audio File Splitter (#split, nd_audiosplit.py): a long audiobook cut into parts. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var st = { installed: false, install: null, internet: true, tunings: [], items: [], cur: null, item: null, tab: null,
             orig: null, undo: [], settings: null, saveT: null, poll: null, sel: null, play: null, speed: 1,
             mode: null, split: null, rec: null, ask: { on: false, model: null, busy: false, log: [], draft: "" } };
  try { st.ask.on = localStorage.getItem("tabcrafter.ask") === "on"; } catch (e) { /* private window: stays off */ }
  var NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
  var TIMES = [[4, 4], [3, 4], [2, 4], [6, 8], [12, 8], [5, 4], [7, 8]];

  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return "&#" + c.charCodeAt(0) + ";"; }); }
  function api(op, data) {
    return fetch("/api/guitartab", { method: "POST", headers: { "Content-Type": "application/json" },
                                     body: JSON.stringify(Object.assign({ op: op }, data || {})) }).then(function (r) { return r.json(); })
      .catch(function (e) { return { ok: false, msg: "Philibert could not do that (" + e.message + ")." }; });
  }
  function toast(m) { var t = $("toast"); t.textContent = m; t.classList.add("on"); clearTimeout(toast.t); toast.t = setTimeout(function () { t.classList.remove("on"); }, 3600); }
  function status(m, cls) { var s = $("status"); s.textContent = m; s.className = cls || ""; }
  function noteName(m) { return NAMES[m % 12] + (Math.floor(m / 12) - 1); }
  function when(s) { return s ? s.slice(0, 16).replace("T", " ") : ""; }

  /* ================= the list ================= */
  function loadList(select) {
    return api("list").then(function (d) {
      st.items = d.items || [];
      drawNav();
      if (select) open(select);
      else if (!st.cur) drawView();
    });
  }
  function drawNav() {
    var n = $("nav");
    var h = '<button class="btn primary" id="new2" type="button"' + (st.installed ? "" : " disabled") + '>+ NEW TAB</button>';
    h += '<button class="item tool' + (st.mode === "split" ? " on" : "") + '" type="button" id="splitNav"><b>✂ Audio File Splitter</b>'
       + "<small>long audio → parts</small></button>";
    if (!st.items.length) h += '<p class="navempty">Your tabs show up here. Drop a recording on the right to make the first one.</p>';
    st.items.forEach(function (it) {
      var sub = it.job && it.job.state === "running" ? '<small class="busy">writing the tab…</small>'
              : it.job && it.job.state === "error" ? '<small class="busy">needs another try</small>'
              : "<small>" + (it.has_tab ? (it.bpm ? it.bpm + " BPM · " : "") + it.strings + " strings" : "no tab yet") + (it.edited ? " · edited" : "") + "</small>";
      h += '<button class="item' + (it.id === st.cur ? " on" : "") + '" type="button" data-id="' + it.id + '"><b>' + esc(it.name) + "</b>" + sub + "</button>";
    });
    n.innerHTML = h;
    $("new2").onclick = newTab;
    $("splitNav").onclick = openSplit;
    n.querySelectorAll(".item[data-id]").forEach(function (b) { b.onclick = function () { open(b.dataset.id); }; });
    $("new").disabled = !st.installed;
  }

  /* ================= views ================= */
  function drawView() {
    stop();
    var v = $("view");
    if (st.mode === "split") return drawSplit();
    if (!st.installed) return drawSetup();
    if (!st.cur) {
      v.innerHTML = '<h1>TabCrafter</h1><p class="lead">Give it a recording of a guitar on its own - a DI track, a stem, '
        + "or you playing into a microphone - and it writes the tab: notes, rhythm, and a string and fret for each note the way "
        + "a hand would play it. You check it against the recording and fix what it got wrong.</p>"
        + '<div class="drop" id="drop" tabindex="0" role="button" aria-label="Choose a recording">'
        + '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M12 15V4M7.5 8.5 12 4l4.5 4.5M5 14v5h14v-5"/></svg>'
        + "<b>Drop a guitar recording here</b><span>or click for a new tab: record it, or pick one from Philibert's recordings folder</span></div>";
      var d = $("drop");
      d.onclick = newTab;
      d.onkeydown = function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); newTab(); } };
      status(st.items.length ? st.items.length + " tab" + (st.items.length === 1 ? "" : "s") + " on this drive" : "Ready", "ok");
      return;
    }
    drawItem();
  }

  function drawSetup() {
    var i = st.install || {};
    var running = i.state === "running";
    $("view").innerHTML = '<div class="setup"><h1>Set up TabCrafter</h1>'
      + '<p class="lead">TabCrafter needs its note finder on this computer first. It is about 150 MB to download and 500 MB on the drive, and it is '
      + "only needed once per computer the drive is used on.</p>"
      + '<div class="card"><h2>What it does</h2><ul><li>Finds every note in a solo guitar recording</li>'
      + "<li>Follows the beat from the tempo you give it (typed, or tapped along)</li>"
      + "<li>Picks a string and fret for each note, for 6, 7 or 8 strings in any tuning</li>"
      + "<li>Plays the recording with the tab following along, and lets you fix any note</li></ul>"
      + '<div class="go"><button class="btn primary" id="setup" type="button"' + (running ? " disabled" : "") + ">" + (running ? "SETTING UP…" : "SET UP TABCRAFTER") + "</button>"
      + (running ? '<div class="bar"><i style="width:' + Math.round((i.progress || 0) * 100) + '%"></i></div><span class="note">' + esc(i.line) + "</span>" : "")
      + (!st.internet && !running ? '<span class="note">Turn the INTERNET switch on first - setting up downloads the note finder.</span>' : "")
      + "</div>" + (i.state === "error" ? '<p class="err">' + esc(i.error) + " Try again when the connection is back.</p>" : "") + "</div></div>";
    $("setup").onclick = function () {
      api("install").then(function (d) {
        if (!d.ok) return toast(d.msg);
        pollStatus();
      });
    };
    status(running ? "Setting up: " + (i.line || "") : "Not set up on this computer yet");
  }
  function pollStatus() {
    clearTimeout(st.poll);
    api("status").then(function (d) {
      if (!d.ok) return;
      st.installed = d.installed; st.install = d.install; st.internet = d.internet; st.tunings = d.tunings || [];
      if (!st.cur || !st.installed) drawView();
      drawNav();
      if (d.install && d.install.state === "running") st.poll = setTimeout(pollStatus, 1000);
      else if (st.installed) { toast("TabCrafter is ready - drop a recording to start."); loadList(); }
    });
  }

  /* ================= a new recording ================= */
  // + NEW TAB makes the tab at once (saved in Philibert's own data folder, named "New tab N" - rename
  // it in place). The recording comes after: recorded here, dropped, or picked from Philibert's
  // recordings folder; the computer's file picker opens only from "choose a file".
  function newTab() {
    if (!st.installed) return;
    if (st.mode === "split") { st.mode = null; history.replaceState(null, "", "#"); }
    api("create", {}).then(function (d) {
      if (!d.ok) return toast(d.msg || "Couldn't make a new tab.");
      loadList(d.id);
    });
  }
  function pick() {
    if (!st.installed) return;
    $("file").click();
  }
  $("file").onchange = function () {
    var f = this.files[0]; this.value = "";
    if (!f) return;
    if (st.cur && st.item && !st.item.has_audio) attachFile(f); else add(f);
  };
  function add(file) {
    var m = /\.([a-z0-9]+)$/i.exec(file.name);
    var ext = m ? m[1].toLowerCase() : "";
    if (["wav", "mp3", "flac", "ogg"].indexOf(ext) < 0) return toast("TabCrafter reads .wav, .mp3, .flac and .ogg recordings.");
    if (file.size > 200 * 1048576) return toast("That recording is over 200 MB - trim it or save it as an .mp3 first.");
    status("Adding " + file.name + "…");
    var r = new FileReader();
    r.onload = function () {
      var data = String(r.result).split(",")[1] || "";
      api("create", { name: file.name.replace(/\.[^.]+$/, ""), ext: ext, data: data }).then(function (d) {
        if (!d.ok) { status("Couldn't add it"); return toast(d.msg); }
        loadList(d.id);
      });
    };
    r.onerror = function () { toast("That file couldn't be read."); };
    r.readAsDataURL(file);
  }
  document.addEventListener("dragover", function (e) { e.preventDefault(); var d = $("drop"); if (d) d.classList.add("over"); });
  document.addEventListener("dragleave", function (e) { var d = $("drop"); if (d && !e.relatedTarget) d.classList.remove("over"); });
  document.addEventListener("drop", function (e) {
    e.preventDefault();
    var d = $("drop"); if (d) d.classList.remove("over");
    var f = e.dataTransfer && e.dataTransfer.files[0];
    if (f && st.mode === "split") splitUpload(f);
    else if (f && st.installed && st.cur && st.item && !st.item.has_audio) attachFile(f);
    else if (f && st.installed) add(f);
  });


  /* ================= a tab's recording: record it, drop it, or pick it ================= */
  var MAX_REC = 600;                       // seconds: 10 minutes of WAV is about 50 MB
  function drawAdd() {
    var m = st.item, r = st.rec;
    var h = '<h1><input id="name" value="' + esc(m.name) + '" aria-label="Name" maxlength="80"><span class="spacer"></span>'
      + '<button class="btn danger" id="del" type="button">DELETE</button></h1>'
      + '<p class="lead">Add the guitar recording for this tab. It\'s kept with the tab inside Philibert - nothing to name or save.</p>'
      + '<div class="card"><h2>Record it now</h2>';
    if (r && r.on) {
      h += '<div class="recrow"><button class="btn primary" id="recstop" type="button">■ STOP</button><span class="rectime" id="rectime">0:00</span>'
        + '<span class="meter"><span id="reclevel"></span></span></div><p class="note">Play the part on its own. Up to 10 minutes.</p>';
    } else if (r && r.busy) {
      h += '<p class="note">Keeping the recording…</p>';
    } else {
      h += '<div class="recrow"><button class="btn primary" id="recgo" type="button">● RECORD</button>'
        + '<span class="note">Uses this computer\'s microphone or audio interface.</span></div>';
    }
    h += (r && r.err ? '<p class="err">' + esc(r.err) + "</p>" : "") + "</div>"
      + '<div class="card"><h2>Or use a file<span class="right"><button class="btn" id="inopen" type="button">OPEN THE RECORDINGS FOLDER</button></span></h2>'
      + '<div class="drop small" id="drop" tabindex="0" role="button"><b>Drop a recording here</b><span>.wav, .mp3, .flac or .ogg · or <u>choose a file</u></span></div>'
      + '<p class="note">Recordings you put in Philibert\'s recordings folder show up here:</p><div class="inbox" id="inbox"><span class="note">Looking…</span></div></div>';
    $("view").innerHTML = h;
    status("Waiting for the recording", "");
    $("name").onchange = function () { api("rename", { id: st.cur, name: this.value }).then(function () { loadList(); }); };
    $("del").onclick = function () {
      if (!confirm("Delete this tab?")) return;
      recCancel();
      api("delete", { id: st.cur }).then(function (d) { if (!d.ok) return toast(d.msg); st.cur = null; history.replaceState(null, "", "#"); loadList(); drawView(); });
    };
    if ($("recgo")) $("recgo").onclick = recStart;
    if ($("recstop")) $("recstop").onclick = recStop;
    $("inopen").onclick = function () { api("inbox_open").then(function (d) { if (!d.ok) toast(d.msg); else setTimeout(loadInbox, 4000); }); };
    var dz = $("drop");
    dz.onclick = pick;
    dz.onkeydown = function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } };
    loadInbox();
  }
  function loadInbox() {
    var id = st.cur;
    api("inbox").then(function (d) {
      var el = $("inbox");
      if (!el || st.cur !== id) return;
      if (!d.ok) { el.innerHTML = '<span class="err">' + esc(d.msg) + "</span>"; return; }
      el.title = d.folder;
      if (!d.files.length) { el.innerHTML = '<span class="note">None yet. ' + esc(d.folder) + "</span>"; return; }
      el.innerHTML = d.files.map(function (f) {
        return '<button class="item inf" type="button" data-n="' + esc(f.name) + '">' + esc(f.name) + "<small>" + esc(f.when) + " · " + (f.size / 1048576).toFixed(1) + " MB</small></button>";
      }).join("");
      el.querySelectorAll("button[data-n]").forEach(function (b) {
        b.onclick = function () { status("Adding " + b.dataset.n + "…"); attach({ inbox: b.dataset.n }); };
      });
    });
  }
  function attach(data) {
    var id = st.cur;
    return api("attach", Object.assign({ id: id }, data)).then(function (d) {
      if (!d.ok) { status("Couldn't add it"); return toast(d.msg); }
      loadList(); if (st.cur === id) open(id);
    });
  }
  function attachFile(file) {
    var m = /\.([a-z0-9]+)$/i.exec(file.name), ext = m ? m[1].toLowerCase() : "";
    if (["wav", "mp3", "flac", "ogg"].indexOf(ext) < 0) return toast("TabCrafter reads .wav, .mp3, .flac and .ogg recordings.");
    if (file.size > 200 * 1048576) return toast("That recording is over 200 MB - trim it or save it as an .mp3 first.");
    status("Adding " + file.name + "…");
    var r = new FileReader();
    r.onload = function () { attach({ name: file.name, ext: ext, data: String(r.result).split(",")[1] || "" }); };
    r.onerror = function () { toast("That file couldn't be read."); };
    r.readAsDataURL(file);
  }
  // Recording: the browser's own recorder (WebM on Windows, MP4 on a Mac), turned into a plain WAV
  // here so the note finder can read it on every computer without extra software.
  function recStart() {
    var r = st.rec = { on: false, busy: false, err: "", chunks: [] };
    var md = navigator.mediaDevices;
    if (!md || !md.getUserMedia || !window.MediaRecorder) { r.err = "This browser can't record. Drop a recording instead."; return drawAdd(); }
    md.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } }).then(function (stream) {
      if (st.rec !== r) { stream.getTracks().forEach(function (t) { t.stop(); }); return; }
      r.stream = stream; r.id = st.cur;
      r.mr = new MediaRecorder(stream);
      r.mr.ondataavailable = function (e) { if (e.data && e.data.size) r.chunks.push(e.data); };
      r.mr.onstop = function () { recKeep(r); };
      var AC = window.AudioContext || window.webkitAudioContext;
      r.ctx = new AC(); var an = r.ctx.createAnalyser(); an.fftSize = 1024;
      r.ctx.createMediaStreamSource(stream).connect(an);
      var buf = new Float32Array(an.fftSize);
      r.t0 = Date.now(); r.on = true; r.mr.start(1000); drawAdd();
      (function meter() {
        if (!r.on) return;
        an.getFloatTimeDomainData(buf);
        var peak = 0; for (var i = 0; i < buf.length; i++) peak = Math.max(peak, Math.abs(buf[i]));
        var sec = (Date.now() - r.t0) / 1000, lv = $("reclevel"), tm = $("rectime");
        if (lv) lv.style.width = Math.min(100, peak * 140) + "%";
        if (tm) tm.textContent = clock(sec);
        if (sec >= MAX_REC) return recStop();
        requestAnimationFrame(meter);
      })();
    }).catch(function (e) {
      var mac = /Mac/.test(navigator.platform || navigator.userAgent);
      r.err = (e && e.name === "NotAllowedError")
        ? "The microphone isn't allowed. " + (mac ? "Allow it for this browser in System Settings > Privacy & Security > Microphone, then try again."
                                                 : "Allow it when the browser asks (or in Windows Settings > Privacy & security > Microphone), then try again.")
        : (e && e.name === "NotFoundError") ? "No microphone was found on this computer." : "Couldn't start recording: " + (e && e.message || e);
      drawAdd();
    });
  }
  function recStop() {
    var r = st.rec;
    if (!r || !r.on) return;
    r.on = false; r.busy = true;
    try { r.mr.stop(); } catch (e) { recKeep(r); }
    drawAdd();
  }
  function recCancel() {
    var r = st.rec; st.rec = null;
    if (r) { r.on = false; try { r.mr && r.mr.state !== "inactive" && r.mr.stop(); } catch (e) { /* already stopped */ } recRelease(r); }
  }
  function recRelease(r) {
    if (r.stream) r.stream.getTracks().forEach(function (t) { t.stop(); });
    if (r.ctx) r.ctx.close();
  }
  function recKeep(r) {
    recRelease(r);
    if (st.rec !== r) return;
    var blob = new Blob(r.chunks, { type: r.chunks[0] ? r.chunks[0].type : "" });
    blob.arrayBuffer().then(function (ab) {
      var AC = window.AudioContext || window.webkitAudioContext, ctx = new AC();
      return new Promise(function (ok, bad) { ctx.decodeAudioData(ab, ok, bad); }).then(function (audio) { ctx.close(); return audio; });
    }).then(function (audio) {
      var wav = toWav(audio), bin = "", bytes = new Uint8Array(wav);
      for (var i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
      st.rec = null;
      if (st.cur !== r.id) return;
      var stamp = new Date().toISOString().slice(0, 16).replace("T", " ").replace(":", ".");
      attach({ name: "Recording " + stamp + ".wav", ext: "wav", data: btoa(bin) });
    }).catch(function (e) {
      r.busy = false; r.err = "The recording couldn't be kept: " + (e && e.message || e); drawAdd();
    });
  }
  function toWav(audio) {                // mono 16-bit PCM
    var n = audio.length, sr = audio.sampleRate, chs = audio.numberOfChannels, mix = new Float32Array(n);
    for (var c = 0; c < chs; c++) { var d = audio.getChannelData(c); for (var i = 0; i < n; i++) mix[i] += d[i] / chs; }
    var buf = new ArrayBuffer(44 + n * 2), v = new DataView(buf);
    function str(o, t) { for (var k = 0; k < t.length; k++) v.setUint8(o + k, t.charCodeAt(k)); }
    str(0, "RIFF"); v.setUint32(4, 36 + n * 2, true); str(8, "WAVE"); str(12, "fmt "); v.setUint32(16, 16, true);
    v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, sr, true); v.setUint32(28, sr * 2, true);
    v.setUint16(32, 2, true); v.setUint16(34, 16, true); str(36, "data"); v.setUint32(40, n * 2, true);
    for (var j = 0; j < n; j++) { var x = Math.max(-1, Math.min(1, mix[j])); v.setInt16(44 + j * 2, x < 0 ? x * 0x8000 : x * 0x7fff, true); }
    return buf;
  }

  /* ================= one recording ================= */
  function open(id) {
    flushSave();
    stop();
    if (st.rec && st.rec.id !== id) recCancel();
    st.cur = id; st.sel = null; st.undo = []; st.mode = null; st.ask.log = []; st.ask.draft = "";
    history.replaceState(null, "", "#" + id);
    drawNav();
    $("view").innerHTML = '<div class="skel" style="width:40%"></div><div class="skel"></div><div class="skel" style="width:70%"></div>';
    api("get", { id: id }).then(function (d) {
      if (!d.ok) { st.cur = null; toast(d.msg); return loadList(); }
      st.item = d.item; st.tab = d.tab;
      st.orig = d.tab ? JSON.stringify(d.tab.items) : null;
      var m = d.item;
      st.settings = { strings: m.strings || 6, tuning: m.tuning || "standard", custom: "", bpm: m.bpm || "", time: m.time || [4, 4], steady: !!m.steady };
      if (!st.tunings.some(function (t) { return t.id === st.settings.tuning; })) { st.settings.custom = st.settings.tuning; st.settings.tuning = "custom"; }
      if (m.has_audio) $("audio").src = "/api/guitartab/audio?id=" + encodeURIComponent(id); else $("audio").removeAttribute("src");
      if (!m.has_audio) return drawAdd();
      drawItem();
      if (m.job && m.job.state === "running") pollJob();
    });
  }

  function tuningNotes() {
    var s = st.settings;
    if (s.tuning !== "custom") { var t = st.tunings.find(function (x) { return x.id === s.tuning; }); return t ? t.notes : null; }
    return s.customNotes || null;
  }

  function drawItem() {
    var m = st.item, s = st.settings, job = m.job;
    var running = job && job.state === "running";
    var opts = st.tunings.filter(function (t) { return t.notes.length === +s.strings; })
      .map(function (t) { return '<option value="' + t.id + '"' + (t.id === s.tuning ? " selected" : "") + ">" + esc(t.label) + "</option>"; }).join("")
      + '<option value="custom"' + (s.tuning === "custom" ? " selected" : "") + ">Custom…</option>";
    var h = '<h1><input id="name" value="' + esc(m.name) + '" aria-label="Name" maxlength="80"><span class="spacer"></span>'
      + '<button class="btn danger" id="del" type="button">DELETE</button></h1>'
      + '<p class="lead">' + esc(m.file || "") + " · added " + esc(when(m.created)) + "</p>"
      + '<div class="card"><h2>Guitar and tempo</h2><div class="settings">'
      + '<label class="f2">Strings<select id="strings">' + [4, 5, 6, 7, 8, 9].map(function (n) { return '<option' + (n === +s.strings ? " selected" : "") + ">" + n + "</option>"; }).join("") + "</select></label>"
      + '<label class="f2">Tuning (low string first)<select id="tuning">' + opts + "</select></label>"
      + '<label class="f2"' + (s.tuning === "custom" ? "" : " hidden") + ' id="customwrap">Your tuning<input type="text" id="custom" placeholder="e.g. C G C F A D" value="' + esc(s.custom) + '"><span class="hint" id="customhint"></span></label>'
      + '<label class="f2">Tempo (BPM)<div class="bpm"><input type="number" id="bpm" min="30" max="300" step="0.1" value="' + esc(s.bpm) + '" placeholder="?">'
      + '<button class="btn tap" id="tap" type="button" title="Tap along to the recording (or press T)">TAP</button>'
      + '<button class="btn" id="listen" type="button" title="Let TabCrafter guess the tempo">GUESS</button></div><span class="hint" id="taphint">Tap along with the beat, or type it</span></label>'
      + '<label class="f2">Time<select id="time">' + TIMES.map(function (t) { var k = t.join("/"); return '<option' + (k === s.time.join("/") ? " selected" : "") + ">" + k + "</option>"; }).join("") + "</select></label>"
      + '<label class="check"><input type="checkbox" id="steady"' + (s.steady ? " checked" : "") + "> Played to a click (a steady tempo)</label>"
      + "</div>"
      + '<div class="go"><button class="btn primary" id="write" type="button"' + (running ? " disabled" : "") + ">" + (st.tab ? "WRITE THE TAB AGAIN" : "WRITE THE TAB") + "</button>"
      + (running ? '<div class="steps"><span class="' + (job.step === "notes" ? "now" : "done") + '">1 · finding the notes</span><span class="' + (job.step === "tab" ? "now" : "") + '">2 · writing the tab</span></div>'
                 : '<span class="note">' + (st.tab ? "A new tempo or tuning is quick: the notes are already found." : "The first time takes about a second for every few seconds of audio.") + "</span>")
      + "</div>" + (job && job.state === "error" ? '<p class="err">' + esc(job.error) + " Check the tempo and tuning, then write it again.</p>" : "") + "</div>";
    if (st.tab) {
      h += '<div class="player"><button class="btn" id="prec" type="button">▶ RECORDING</button><button class="btn" id="ptab" type="button" title="Hear the tab itself: a plain plucked string for each note, no effects">▶ PLAY TAB</button>'
        + '<button class="btn" id="pstop" type="button" disabled>■ STOP</button><span class="time" id="ptime">0:00</span>'
        + '<label class="speed">SPEED <input type="range" id="speed" min="50" max="100" step="5" value="' + Math.round(st.speed * 100) + '"><span id="speedv">' + Math.round(st.speed * 100) + '%</span></label>'
        + '<span class="spacer"></span><button class="btn" id="undo" type="button" disabled>UNDO</button><button class="btn" id="dl" type="button" title="Save the tab as text in Philibert\'s exports folder">SAVE .TXT</button>'
        + '<button class="btn" id="dlmid" type="button" title="Save it as a MIDI file in Philibert\'s exports folder">SAVE .MID</button>'
        + '<button class="btn" id="dlopen" type="button" title="Open Philibert\'s exports folder">EXPORTS</button></div>'
        + '<div class="card"><h2>Tab<span class="right"><span class="note" style="font:11px var(--mono);color:var(--faint)">Click a fret to change it · click a dash to add a note · bar numbers jump the player there</span></span></h2><div class="tab" id="tab"></div></div>'
        + '<div class="card ask" id="askcard"></div>';
    } else if (!running) {
      h += '<div class="card"><h2>Tab</h2><p class="lead" style="margin:0">Set the strings, tuning and tempo above, then press <b>Write the tab</b>. '
        + "If you don't know the tempo, play the recording in another player and tap along, or press <b>Guess</b>.</p></div>";
    }
    $("view").innerHTML = h;
    wireItem();
    if (st.tab) { drawTab(); drawAsk(); }
    status(running ? "Writing the tab…" : st.tab ? (m.edited ? "Edited · saved" : "Tab written " + when(m.written)) : "Ready to write the tab", running ? "" : "ok");
  }

  function wireItem() {
    var s = st.settings;
    $("name").onchange = function () { api("rename", { id: st.cur, name: this.value }).then(function () { loadList(); }); };
    $("del").onclick = function () {
      if (!confirm("Delete \"" + st.item.name + "\" and its tab?")) return;
      api("delete", { id: st.cur }).then(function (d) {
        if (!d.ok) return toast(d.msg);
        st.cur = null; st.tab = null; history.replaceState(null, "", location.pathname); loadList();
      });
    };
    $("strings").onchange = function () {
      s.strings = +this.value;
      var first = st.tunings.find(function (t) { return t.notes.length === s.strings; });
      s.tuning = first ? first.id : "custom";
      drawItem();
    };
    $("tuning").onchange = function () { s.tuning = this.value; drawItem(); if (s.tuning === "custom") $("custom").focus(); };
    var ci = $("custom");
    function parseCustom() {
      api("tuning", { text: ci.value }).then(function (d) {
        s.custom = ci.value; s.customNotes = d.ok ? d.notes : null;
        $("customhint").textContent = d.ok ? d.names.join(" ") + " - " + d.notes.length + " strings" : (ci.value ? "4 to 9 notes, low string first" : "");
        if (d.ok && d.notes.length !== +s.strings) { s.strings = d.notes.length; $("strings").value = String(s.strings); }
      });
    }
    ci.oninput = function () { clearTimeout(ci.t); ci.t = setTimeout(parseCustom, 250); };
    if (s.tuning === "custom" && ci.value) parseCustom();
    $("bpm").oninput = function () { s.bpm = this.value; };
    $("time").onchange = function () { s.time = this.value.split("/").map(Number); };
    $("steady").onchange = function () { s.steady = this.checked; };
    $("tap").onclick = tap;
    $("listen").onclick = function () {
      var b = this; b.disabled = true; b.textContent = "LISTENING…";
      api("estimate", { id: st.cur }).then(function (d) {
        b.disabled = false; b.textContent = "GUESS";
        if (!d.ok) return toast(d.msg);
        s.bpm = d.bpm; $("bpm").value = d.bpm;
        $("taphint").textContent = "Guessed " + d.bpm + " - if it feels twice too fast or slow, halve or double it";
      });
    };
    $("write").onclick = write;
    if (!st.tab) return;
    $("prec").onclick = function () { playRecording(); };
    $("ptab").onclick = function () { playTab(); };
    $("pstop").onclick = stop;
    $("speed").oninput = function () {
      st.speed = this.value / 100; $("speedv").textContent = this.value + "%";
      $("audio").playbackRate = st.speed;
      if (st.play && st.play.mode === "tab") { var from = st.play.tick(); stop(); playTab(from); }
    };
    $("undo").onclick = undo;
    $("dl").onclick = function () { saveExport("txt"); };
    $("dlmid").onclick = function () { saveExport("mid"); };
    $("dlopen").onclick = function () { api("exports_open").then(function (d) { if (!d.ok) toast(d.msg); }); };
  }

  /* ================= tempo ================= */
  var taps = [];
  function tap() {
    var now = performance.now();
    if (taps.length && now - taps[taps.length - 1] > 2000) taps = [];
    taps.push(now);
    taps = taps.slice(-9);
    var b = $("tap"); if (b) { b.classList.remove("hit"); void b.offsetWidth; b.classList.add("hit"); }
    var hint = $("taphint");
    if (taps.length < 2) { if (hint) hint.textContent = "Keep tapping…"; return; }
    var gaps = [];
    for (var i = 1; i < taps.length; i++) gaps.push(taps[i] - taps[i - 1]);
    var bpm = Math.round(600000 / (gaps.reduce(function (a, b) { return a + b; }, 0) / gaps.length)) / 10;
    st.settings.bpm = bpm;
    if ($("bpm")) $("bpm").value = bpm;
    if (hint) hint.textContent = taps.length < 5 ? "Keep tapping… " + bpm : bpm + " BPM from " + taps.length + " taps";
  }

  /* ================= writing the tab ================= */
  function write() {
    var s = st.settings;
    var notes = tuningNotes();
    if (!notes) return toast(s.tuning === "custom" ? "That tuning can't be read: give 4 to 9 notes, low string first." : "Pick a tuning first.");
    if (!(s.bpm >= 30 && s.bpm <= 300)) { $("bpm").focus(); return toast("Give the tempo first: type the BPM or tap along."); }
    if (st.item.edited && !confirm("Writing the tab again replaces your edits. Go ahead?")) return;
    var tuning = s.tuning === "custom" ? notes.map(noteName).join(" ") : s.tuning;
    api("transcribe", { id: st.cur, tuning: tuning, bpm: +s.bpm, time: s.time, steady: s.steady }).then(function (d) {
      if (!d.ok) return toast(d.msg);
      st.item = d.item; drawItem(); pollJob(); drawNav();
    });
  }
  function pollJob() {
    clearTimeout(st.poll);
    var id = st.cur;
    st.poll = setTimeout(function () {
      if (st.cur !== id) return;
      api("get", { id: id }).then(function (d) {
        if (st.cur !== id || !d.ok) return;
        var was = st.item.job && st.item.job.step;
        st.item = d.item;
        if (d.item.job && d.item.job.state === "running") {
          if (d.item.job.step !== was) drawItem();
          return pollJob();
        }
        st.tab = d.tab; st.orig = d.tab ? JSON.stringify(d.tab.items) : null; st.undo = [];
        drawItem(); loadList();
        if (d.item.job && d.item.job.state === "error") toast(d.item.job.error);
        else toast("The tab is written - play the recording to check it.");
      });
    }, 900);
  }

  /* ================= drawing the tab ================= */
  function labels(tuning) {
    var S = tuning.length, low = NAMES[tuning[0] % 12];
    return tuning.map(function (m, s) { var n = NAMES[m % 12]; return s === S - 1 && n === low ? n.toLowerCase() : n; });
  }
  function symText(it) { return it.kind === "note" ? it.sym : it.kind === "rest" ? "r" + it.sym : "~" + it.sym; }
  // Techniques: it.tech = { "<string>": "h" | "p" | "/" | "\\" | "~" | "x" | "b<fret>" }, written the usual
  // way (5h7 shows as h7 after the 5; 7b9; 7~; x). A trailing "?" = suggested by TabCrafter, not yet checked.
  var TECH_NAMES = { h: "hammer-on", p: "pull-off", "/": "slide up", "\\": "slide down", "~": "vibrato", x: "muted (dead) note", b: "bend" };
  function techOf(it, s) { return (it.tech && it.tech[String(s)]) || ""; }
  function cellText(it, sf) {
    var v = techOf(it, sf[0]).replace("?", ""), f = String(sf[1]);
    if (!v) return f;
    if (v === "x") return "x";
    if (v === "~") return f + "~";
    if (v[0] === "b") return f + "b" + v.slice(1);
    return v + f;                                      // h7, p5, /9, \5
  }
  function prevOnString(items, i, s) {                 // the note before on the same string
    for (var k = i - 1; k >= 0; k--) {
      var x = (items[k].frets || []).find(function (q) { return q[0] === s; });
      if (x && items[k].kind === "note") return { i: k, f: x[1] };
    }
    return null;
  }
  function colWidth(it) {
    var w = 0;
    (it.frets || []).forEach(function (sf) { w = Math.max(w, cellText(it, sf).length); });
    return Math.max(w + 1, symText(it).length + 1, Math.floor(it.ticks * 2 / 3));
  }
  function bars(tab) {
    var out = [], bt = tab.bar_ticks;
    tab.items.forEach(function (it, i) {
      var b = Math.floor(it.tick / bt);
      while (out.length <= b) out.push([]);
      out[b].push(i);
    });
    return out;
  }
  function chWidth() {
    var s = document.createElement("span");
    s.style.cssText = "font:14px var(--mono);position:absolute;visibility:hidden;white-space:pre";
    s.textContent = "0000000000";
    document.body.appendChild(s);
    var w = s.getBoundingClientRect().width / 10;
    s.remove();
    return w || 8.4;
  }
  function drawTab() {
    var tab = st.tab, el = $("tab");
    if (!el) return;
    var S = tab.tuning.length, lab = labels(tab.tuning), lw = Math.max.apply(null, lab.map(function (l) { return l.length; }));
    var orig = st.orig ? JSON.parse(st.orig) : [];
    var avail = Math.max(40, Math.floor(el.clientWidth / chWidth()) - lw - 2);
    var rows = [], row = [], used = 0;
    bars(tab).forEach(function (ids, b) {
      var w = ids.reduce(function (a, i) { return a + colWidth(tab.items[i]); }, 0) + 2;
      if (row.length && used + w > avail) { rows.push(row); row = []; used = 0; }
      row.push({ b: b, ids: ids }); used += w;
    });
    if (row.length) rows.push(row);
    var h = "";
    rows.forEach(function (r) {
      h += '<div class="trow"><div class="names"><span class="num"> </span>';
      for (var s = S - 1; s >= 0; s--) h += "<span>" + esc(pad(lab[s], lw, " ", true)) + "|</span>";
      h += '<span class="rh"> </span></div>';
      r.forEach(function (bar) {
        h += '<div class="tbar"><span class="num"><button class="f" data-seek="' + bar.b + '" title="Play from bar ' + (bar.b + 1) + '">' + (bar.b + 1) + "</button></span>";
        for (var s1 = S - 1; s1 >= 0; s1--) h += "<span>-</span>";
        h += '<span class="rh"> </span></div>';
        bar.ids.forEach(function (i) {
          var it = tab.items[i], w = colWidth(it), o = orig[i];
          h += '<div class="col" data-i="' + i + '" style="width:' + w + 'ch"><span class="num"> </span>';
          for (var s2 = S - 1; s2 >= 0; s2--) {
            var sf = (it.frets || []).find(function (x) { return x[0] === s2; });
            if (sf) {
              var edited = !o || !(o.frets || []).some(function (x) { return x[0] === sf[0] && x[1] === sf[1]; });
              var sel = st.sel && st.sel.i === i && st.sel.s === s2;
              var ct = cellText(it, sf), tv = techOf(it, s2);
              h += '<span><button class="f' + (edited ? " edited" : "") + (sel ? " sel" : "") + (/\?$/.test(tv) ? " auto" : "") + '" data-i="' + i + '" data-s="' + s2 + '"'
                + (tv ? ' title="' + esc(TECH_NAMES[tv[0]] + (/\?$/.test(tv) ? " - suggested by TabCrafter, click to keep or change it" : "")) + '"' : "")
                + ">" + esc(ct) + "</button>" + "-".repeat(Math.max(0, w - ct.length)) + "</span>";
            } else h += '<span class="dash" data-i="' + i + '" data-s="' + s2 + '">' + "-".repeat(w) + "</span>";
          }
          h += '<span class="rh">' + esc(symText(it)) + "</span></div>";
        });
        h += '<div class="tbar"><span class="num"> </span>';
        for (var s3 = S - 1; s3 >= 0; s3--) h += "<span>|</span>";
        h += '<span class="rh"> </span></div>';
      });
      h += "</div>";
    });
    el.innerHTML = h;
    el.querySelectorAll("button.f[data-s]").forEach(function (b) { b.onclick = function (e) { e.stopPropagation(); editNote(b, +b.dataset.i, +b.dataset.s); }; });
    el.querySelectorAll(".dash").forEach(function (d) { d.onclick = function (e) { e.stopPropagation(); editNote(d, +d.dataset.i, +d.dataset.s); }; });
    el.querySelectorAll("button[data-seek]").forEach(function (b) { b.onclick = function () { seekBar(+b.dataset.seek); }; });
    if ($("undo")) $("undo").disabled = !st.undo.length;
  }
  function pad(s, n, c, left) { s = String(s); while (s.length < n) s = left ? c + s : s + c; return s; }
  var resizeT;
  window.addEventListener("resize", function () { clearTimeout(resizeT); resizeT = setTimeout(function () { if (st.tab) drawTab(); }, 150); });


  /* ================= Ask: questions and plain-word edits (the drive's local model) ================= */
  var ASK_EXAMPLES = ["What key is this in?", "Which bars are hardest, and how should I practise them?",
                      "Move bars 1-4 up to the 7th position", "Play the intro on the low strings",
                      "Redo this for drop D", "Take bar 3 down an octave"];
  function syncTuning() {                // the Guitar and tempo card follows a tuning Ask changed
    var notes = st.tab.tuning, s = st.settings;
    var t = st.tunings.find(function (x) { return JSON.stringify(x.notes) === JSON.stringify(notes); });
    s.strings = notes.length;
    if (t) { s.tuning = t.id; s.custom = ""; } else { s.tuning = "custom"; s.custom = notes.map(function (m) { return NAMES[m % 12]; }).join(" "); }
    drawItem();
  }
  function drawAsk() {
    var el = $("askcard"), a = st.ask;
    if (!el) return;
    if (!a.on) {
      el.innerHTML = '<h2>Ask<span class="right"><button class="btn" id="askon" type="button">TURN ON</button></span></h2>'
        + '<p class="lead" style="margin:0">Ask about this tab, or change it in plain words ("move bars 1-4 up to the 7th position", "redo this for drop D"). '
        + "It uses the chat model on this drive, so nothing leaves the computer. Answers take a few seconds; the tab itself is never slowed down.</p>";
      $("askon").onclick = function () { a.on = true; try { localStorage.setItem("tabcrafter.ask", "on"); } catch (e) { /* stays on for now */ } a.model = null; drawAsk(); };
      return;
    }
    if (a.model === null) {
      el.innerHTML = '<h2>Ask</h2><p class="note">Finding this drive\'s chat model…</p>';
      api("status", { assistant: 1 }).then(function (d) { a.model = (d && d.assistant) || ""; drawAsk(); });
      return;
    }
    var h = '<h2>Ask<span class="right"><span class="note" style="font:11px var(--mono);color:var(--faint)">'
      + (a.model ? "model: " + esc(a.model) : "no chat model on this drive") + '</span><button class="btn" id="askoff" type="button">TURN OFF</button></span></h2>';
    if (!a.model) {
      h += '<p class="lead" style="margin:0">Ask needs a chat model on this drive. Add one in Philibert\'s Models, then come back here.</p>';
    } else {
      h += '<div class="asklog" id="asklog">';
      a.log.forEach(function (x) {
        h += '<div class="q">' + esc(x.q) + "</div>";
        if (x.wait) h += '<div class="a wait">Thinking…</div>';
        else {
          h += '<div class="a' + (x.err ? " err" : "") + '">' + esc(x.a) + "</div>";
          (x.done || []).forEach(function (t) { h += '<div class="did">✓ ' + esc(t) + "</div>"; });
          (x.skipped || []).forEach(function (t) { h += '<div class="did no">✗ ' + esc(t) + "</div>"; });
          if (x.changed) h += '<div class="did">The tab changed (edited notes are highlighted). UNDO puts it back.</div>';
        }
      });
      h += "</div>";
      if (!a.log.length) h += '<div class="chips">' + ASK_EXAMPLES.map(function (q) { return '<button class="btn chip" type="button">' + esc(q) + "</button>"; }).join("") + "</div>";
      h += '<form class="askrow" id="askform"><input type="text" id="askq" maxlength="600" placeholder="Ask about the tab, or say how to change it" value="' + esc(a.draft) + '"'
        + (a.busy ? " disabled" : "") + '><button class="btn primary" type="submit"' + (a.busy ? " disabled" : "") + ">ASK</button></form>";
    }
    el.innerHTML = h;
    $("askoff").onclick = function () { a.on = false; try { localStorage.setItem("tabcrafter.ask", "off"); } catch (e) { /* stays off for now */ } drawAsk(); };
    if (!a.model) return;
    var log = $("asklog"); log.scrollTop = log.scrollHeight;
    el.querySelectorAll(".chip").forEach(function (b) { b.onclick = function () { $("askq").value = b.textContent; askNow(); }; });
    $("askq").oninput = function () { a.draft = this.value; };
    $("askform").onsubmit = function (e) { e.preventDefault(); askNow(); };
  }
  function askNow() {
    var a = st.ask, q = ($("askq").value || "").trim(), id = st.cur;
    if (!q || a.busy || !st.tab) return;
    flushSave();
    var entry = { q: q, wait: true };
    a.log.push(entry); a.draft = ""; a.busy = true; drawAsk();
    var hist = a.log.filter(function (x) { return !x.wait && !x.err; }).slice(-4).map(function (x) { return { q: x.q, a: x.a }; });
    api("ask", { id: id, q: q, items: st.tab.items, tuning: st.tab.tuning, history: hist }).then(function (d) {
      a.busy = false; entry.wait = false;
      if (st.cur !== id) return;                       // they opened another tab meanwhile
      if (!d.ok) { entry.err = true; entry.a = d.msg || "No answer."; return drawAsk(); }
      entry.a = d.answer; entry.done = d.done; entry.skipped = d.skipped;
      if (d.changed) {
        entry.changed = true;
        st.undo.push(snap()); if (st.undo.length > 100) st.undo.shift();
        var re = JSON.stringify(d.tuning) !== JSON.stringify(st.tab.tuning);
        st.tab.items = d.items; st.tab.tuning = d.tuning;
        if (re) syncTuning(); else { drawTab(); drawAsk(); }
        scheduleSave();
      } else drawAsk();
    });
  }

  /* ================= fixing notes ================= */
  function closePop() { var p = document.querySelector(".pop"); if (p) p.remove(); if (st.sel) { st.sel = null; drawTab(); } }
  document.addEventListener("click", function (e) { var p = document.querySelector(".pop"); if (p && !p.contains(e.target)) closePop(); });
  function snap() { return JSON.stringify({ items: st.tab.items, tuning: st.tab.tuning }); }
  function change(fn) {
    st.undo.push(snap());
    if (st.undo.length > 100) st.undo.shift();
    fn(st.tab.items);
    drawTab(); scheduleSave();
  }
  function undo() {
    if (!st.undo.length) return;
    var u = JSON.parse(st.undo.pop());
    if (Array.isArray(u)) st.tab.items = u;
    else { var re = JSON.stringify(u.tuning) !== JSON.stringify(st.tab.tuning); st.tab.items = u.items; st.tab.tuning = u.tuning; if (re) syncTuning(); }
    closePop(); drawTab(); scheduleSave();
  }
  function techRow(it, i, s, sf) {
    var v = techOf(it, s), core = v.replace("?", ""), prev = prevOnString(st.tab.items, i, s);
    var b = function (code, label, title) {
      var on = core === code || (code[0] === "b" && core[0] === "b" && core === code);
      return '<button class="btn' + (on ? " on" : "") + '" type="button" data-tech="' + esc(code) + '" title="' + esc(title) + '">' + label + "</button>";
    };
    var h = '<h3>Technique' + (/\?$/.test(v) ? ' · <span class="name">suggested: ' + esc(TECH_NAMES[core[0]]) + "</span>" : "") + "</h3><div class=\"alts techs\">"
      + b("h", "h", "Hammer-on from the note before on this string" + (prev ? " (fret " + prev.f + ")" : ""))
      + b("p", "p", "Pull-off from the note before on this string" + (prev ? " (fret " + prev.f + ")" : ""))
      + b(prev && prev.f > sf[1] ? "\\" : "/", prev && prev.f > sf[1] ? "\\" : "/", "Slide from the note before on this string")
      + b("b" + (sf[1] + 1), "b½", "Bend up a half step (to the pitch of fret " + (sf[1] + 1) + ")")
      + b("b" + (sf[1] + 2), "b1", "Bend up a whole step (to the pitch of fret " + (sf[1] + 2) + ")")
      + b("~", "~", "Vibrato") + b("x", "x", "Muted (dead) note")
      + (v ? b("", "none", "No technique") : "") + "</div>";
    if (/\?$/.test(v)) h += '<div class="row"><button class="btn primary" type="button" data-tech="' + esc(core) + '">KEEP IT</button><span class="note">or pick another, or none</span></div>';
    return h;
  }
  function setTech(i, s, code) {
    change(function (items) {
      var it = items[i];
      it.tech = it.tech || {};
      if (code) it.tech[String(s)] = code; else delete it.tech[String(s)];
      if (!Object.keys(it.tech).length) delete it.tech;
    });
  }
  function editNote(anchor, i, s) {
    closePop();
    var tab = st.tab, it = tab.items[i], tun = tab.tuning;
    if (it.kind === "tie") return toast("That beat holds the note before it - change the note where it starts.");
    var sf = (it.frets || []).find(function (x) { return x[0] === s; });
    var lab = labels(tun);
    var p = document.createElement("div");
    p.className = "pop";
    var h;
    if (sf) {
      var midi = tun[s] + sf[1];
      st.sel = { i: i, s: s }; drawTab();
      var taken = (it.frets || []).map(function (x) { return x[0]; });
      var alts = tun.map(function (o, s2) { return { s: s2, f: midi - o }; })
        .filter(function (a) { return a.s !== s && a.f >= 0 && a.f <= 24 && taken.indexOf(a.s) < 0; });
      h = "<h3>" + esc(lab[s]) + " string, fret " + sf[1] + ' · <span class="name">' + noteName(midi) + "</span></h3>"
        + (alts.length ? '<div class="alts">' + alts.map(function (a) { return '<button class="btn" data-alt="' + a.s + "," + a.f + '" type="button">' + esc(lab[a.s]) + " " + a.f + "</button>"; }).join("") + "</div>"
                        : '<p class="lead" style="margin-bottom:10px;font-size:12px">This note has no other place on the neck here.</p>')
        + '<div class="row">Fret <input type="number" id="pf" min="0" max="24" value="' + sf[1] + '"><button class="btn" id="pset" type="button">SET</button></div>'
        + techRow(it, i, s, sf)
        + '<div class="row"><button class="btn danger" id="pdel" type="button">DELETE NOTE</button></div>';
    } else {
      h = "<h3>Add a note on the " + esc(lab[s]) + " string</h3>"
        + '<div class="row">Fret <input type="number" id="pf" min="0" max="24" value="0"><button class="btn primary" id="pset" type="button">ADD</button></div>';
    }
    p.innerHTML = h;
    document.body.appendChild(p);
    var r = anchor.getBoundingClientRect();
    p.style.left = Math.min(window.innerWidth - 276, r.left) + "px";
    p.style.top = (r.bottom + 6 + 200 > window.innerHeight ? Math.max(8, r.top - p.offsetHeight - 6) : r.bottom + 6) + "px";
    p.addEventListener("click", function (e) { e.stopPropagation(); });
    p.querySelectorAll("[data-tech]").forEach(function (b) {
      b.onclick = function () { setTech(i, s, b.dataset.tech); closePop(); };
    });
    p.querySelectorAll("[data-alt]").forEach(function (b) {
      b.onclick = function () {
        var a = b.dataset.alt.split(",").map(Number);
        change(function (items) {
          var it = items[i], x = it.frets.find(function (q) { return q[0] === s; }), v = techOf(it, s);
          if (v) { delete it.tech[String(s)]; it.tech[String(a[0])] = v[0] === "b" ? "b" + (+v.slice(1).replace("?", "") - x[1] + a[1]) : v; }
          x[0] = a[0]; x[1] = a[1];
        });
        closePop();
      };
    });
    var pf = $("pf");
    pf.focus(); pf.select();
    function set() {
      var f = Math.round(+pf.value);
      if (!(f >= 0 && f <= 24)) return toast("A fret from 0 to 24.");
      change(function (items) {
        var cur = items[i];
        if (cur.kind === "rest") { cur.kind = "note"; cur.sym = cur.sym; }
        cur.frets = cur.frets || [];
        var x = cur.frets.find(function (q) { return q[0] === s; });
        var v = techOf(cur, s);
        if (x && v[0] === "b") cur.tech[String(s)] = "b" + (+v.slice(1).replace("?", "") - x[1] + f);
        if (x) x[1] = f; else cur.frets.push([s, f]);
      });
      closePop();
    }
    $("pset").onclick = set;
    pf.onkeydown = function (e) { if (e.key === "Enter") set(); if (e.key === "Escape") closePop(); };
    if ($("pdel")) $("pdel").onclick = function () {
      change(function (items) {
        var cur = items[i];
        cur.frets = cur.frets.filter(function (q) { return q[0] !== s; });
        if (cur.tech) { delete cur.tech[String(s)]; if (!Object.keys(cur.tech).length) delete cur.tech; }
        if (!cur.frets.length) cur.kind = "rest";
      });
      closePop();
    };
  }
  function scheduleSave() {
    clearTimeout(st.saveT);
    status("Saving…");
    st.saveT = setTimeout(save, 700);
  }
  function save() {
    st.saveT = null;
    if (!st.tab || !st.cur) return;
    var id = st.cur;
    return api("save", { id: id, items: st.tab.items, tuning: st.tab.tuning }).then(function (d) {
      if (!d.ok) { status("Not saved: " + (d.msg || "")); return toast(d.msg || "That edit couldn't be saved."); }
      if (st.cur === id) { st.item.edited = true; status("Edited · saved", "ok"); }
      var li = st.items.find(function (x) { return x.id === id; }); if (li && !li.edited) { li.edited = true; drawNav(); }
    });
  }
  function flushSave() { if (st.saveT) { clearTimeout(st.saveT); save(); } }
  window.addEventListener("beforeunload", flushSave);

  /* ================= playing ================= */
  function posFromTime(t) {           // seconds in the recording -> beats from bar 1
    var b = st.tab.beat_times, n = b.length;
    if (n < 2) return 0;
    if (t <= b[0]) return (t - b[0]) / (b[1] - b[0]);
    if (t >= b[n - 1]) return n - 1 + (t - b[n - 1]) / (b[n - 1] - b[n - 2]);
    var lo = 0, hi = n - 1;
    while (hi - lo > 1) { var mid = (lo + hi) >> 1; if (b[mid] <= t) lo = mid; else hi = mid; }
    return lo + (t - b[lo]) / (b[hi] - b[lo]);
  }
  function timeFromPos(p) {
    var b = st.tab.beat_times, n = b.length;
    if (p <= 0) return b[0] + p * (b[1] - b[0]);
    if (p >= n - 1) return b[n - 1] + (p - n + 1) * (b[n - 1] - b[n - 2]);
    var k = Math.floor(p);
    return b[k] + (p - k) * (b[k + 1] - b[k]);
  }
  function itemAt(tick) {
    var items = st.tab.items, lo = 0, hi = items.length - 1, best = -1;
    while (lo <= hi) { var mid = (lo + hi) >> 1; if (items[mid].tick <= tick) { best = mid; lo = mid + 1; } else hi = mid - 1; }
    return best;
  }
  var lastCol = null;
  function mark(tick) {
    var i = itemAt(tick);
    var col = i >= 0 ? document.querySelector('.col[data-i="' + i + '"]') : null;
    if (col === lastCol) return;
    if (lastCol) lastCol.classList.remove("now");
    lastCol = col;
    if (!col) return;
    col.classList.add("now");
    var v = $("view"), r = col.getBoundingClientRect(), vr = v.getBoundingClientRect();
    if (r.bottom > vr.bottom - 20 || r.top < vr.top + 70) v.scrollTo({ top: v.scrollTop + r.top - vr.top - 140, behavior: "smooth" });
  }
  function clock(sec) { sec = Math.max(0, sec); return Math.floor(sec / 60) + ":" + pad(Math.floor(sec % 60), 2, "0", true); }
  function buttons(mode) {
    if (!$("prec")) return;
    $("prec").classList.toggle("on", mode === "rec"); $("ptab").classList.toggle("on", mode === "tab");
    $("prec").textContent = mode === "rec" ? "❚❚ RECORDING" : "▶ RECORDING";
    $("ptab").textContent = mode === "tab" ? "❚❚ PAUSE TAB" : "▶ PLAY TAB";
    $("pstop").disabled = !mode;
  }
  function stop() {
    var p = st.play;
    st.play = null;
    if (p) { clearTimeout(p.raf); if (p.mode === "rec") $("audio").pause(); if (p.ctx) p.ctx.close(); }
    if (lastCol) { lastCol.classList.remove("now"); lastCol = null; }
    buttons(null);
  }
  function playRecording(fromSec) {
    if (st.play && st.play.mode === "rec" && fromSec == null) { stop(); return; }
    stop();
    var a = $("audio");
    if (fromSec != null) a.currentTime = Math.max(0, fromSec);
    a.playbackRate = st.speed;
    a.play().catch(function () { toast("The recording couldn't play."); stop(); });
    var p = st.play = { mode: "rec" };
    p.tick = function () { return posFromTime(a.currentTime) * st.tab.tpb; };
    (function loop() {
      if (st.play !== p) return;
      mark(p.tick());
      $("ptime").textContent = clock(a.currentTime) + " / " + clock(a.duration || 0);
      if (a.ended) return stop();
      p.raf = setTimeout(loop, 33);
    })();
    buttons("rec");
  }
  function pluck(ctx, midi, dur, seed) {
    var sr = ctx.sampleRate, f = 440 * Math.pow(2, (midi - 69) / 12), n = Math.floor(Math.min(dur, 4) * sr) + 1;
    var buf = ctx.createBuffer(1, n, sr), out = buf.getChannelData(0);
    var period = sr / f, p = Math.max(2, Math.floor(period)), frac = period - p;
    var ring = new Float32Array(p), x = seed * 9301 + 49297;
    for (var i = 0; i < p; i++) { x = (x * 9301 + 49297) % 233280; ring[i] = x / 116640 - 1; }
    for (var k = 0; k < 2; k++) for (i = 0; i < p; i++) ring[i] = 0.5 * (ring[i] + ring[(i + 1) % p]);
    var decay = midi < 52 ? 0.996 : 0.994, idx = 0, prev = 0;
    for (i = 0; i < n; i++) {
      var j = idx % p, v = ring[j];
      var nv = decay * (0.5 * (v + ring[(idx + 1) % p]));
      ring[j] = nv * (1 - frac) + prev * frac;           // a fractional delay keeps it in tune
      prev = nv;
      out[i] = v * Math.min(1, i / (0.002 * sr)) * (i > n - sr * 0.03 ? (n - i) / (sr * 0.03) : 1);
      idx++;
    }
    return buf;
  }
  function playTab(fromTick) {
    if (st.play && st.play.mode === "tab" && fromTick == null) { stop(); return; }
    stop();
    var tab = st.tab, items = tab.items;
    var AC = window.AudioContext || window.webkitAudioContext;
    var ctx = new AC();
    var spt = 60 / (tab.bpm * tab.tpb) / st.speed;              // seconds a tick
    var start = fromTick || 0, t0 = ctx.currentTime + 0.15;
    var master = ctx.createGain(); master.gain.value = 0.35; master.connect(ctx.destination);
    var cache = {}, end = 0, lastMidi = {};
    items.forEach(function (it, i) {
      if (it.kind !== "note" || it.tick < start) return;
      var ticks = it.ticks;
      for (var k = i + 1; k < items.length && items[k].kind === "tie"; k++) ticks += items[k].ticks;
      var dur = Math.max(0.15, ticks * spt);
      it.frets.forEach(function (sf, n) {
        var midi = tab.tuning[sf[0]] + sf[1], v = techOf(it, sf[0]).replace("?", ""), at = t0 + (it.tick - start) * spt;
        var d = v === "x" ? 0.08 : dur, key = midi + ":" + Math.round(d * 4) + (v === "x" ? "x" : "");
        if (!cache[key]) cache[key] = pluck(ctx, midi, Math.round(d * 4) / 4 + 0.05, midi + n);
        var src = ctx.createBufferSource(); src.buffer = cache[key];
        var g = ctx.createGain(); src.connect(g); g.connect(master);
        g.gain.value = v === "h" || v === "p" || v === "/" || v === "\\" ? 0.55 : v === "x" ? 0.4 : 1;   // no fresh pick
        var from = lastMidi[sf[0]];
        if (src.detune && (v === "/" || v === "\\") && from != null) {          // slide in from the note before
          src.detune.setValueAtTime((from - midi) * 100, at);
          src.detune.linearRampToValueAtTime(0, at + Math.min(0.12, d / 2));
        } else if (src.detune && v[0] === "b") {                                 // bend up to that fret's pitch
          var up = (+v.slice(1) - sf[1]) * 100;
          src.detune.setValueAtTime(0, at + 0.04);
          src.detune.linearRampToValueAtTime(up, at + Math.min(0.2, d * 0.6));
        } else if (src.detune && v === "~") {                                    // vibrato: a slow wobble
          var lfo = ctx.createOscillator(), depth = ctx.createGain();
          lfo.frequency.value = 5.5; depth.gain.value = 30; lfo.connect(depth); depth.connect(src.detune);
          lfo.start(at); lfo.stop(at + d + 0.1);
        }
        lastMidi[sf[0]] = midi + (v[0] === "b" ? +v.slice(1) - sf[1] : 0);
        src.start(at);
      });
      end = Math.max(end, (it.tick - start + ticks) * spt);
    });
    var p = st.play = { mode: "tab", ctx: ctx };
    p.tick = function () { return start + (ctx.currentTime - t0) / spt; };
    (function loop() {
      if (st.play !== p) return;
      var el = ctx.currentTime - t0;
      mark(p.tick());
      $("ptime").textContent = clock(start * spt * st.speed + el * st.speed) + " (tab)";
      if (el > end + 0.5) return stop();
      p.raf = setTimeout(loop, 33);
    })();
    buttons("tab");
  }
  function seekBar(b) {
    var tick = b * st.tab.bar_ticks;
    if (st.play && st.play.mode === "tab") playTab(tick);
    else playRecording(timeFromPos(tick / st.tab.tpb) - 0.05);
  }
  document.addEventListener("keydown", function (e) {
    var tag = (e.target.tagName || "").toLowerCase();
    var typing = tag === "input" || tag === "select" || tag === "textarea";
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && !typing && st.tab) { e.preventDefault(); undo(); return; }
    if (typing) return;
    if (e.key === " " && st.tab) { e.preventDefault(); if (st.play) stop(); else playRecording(); }
    else if (e.key.toLowerCase() === "t" && st.cur) tap();
    else if (e.key === "Escape") closePop();
  });

  /* ================= the Audio File Splitter ================= */
  // A long file (an audiobook) cut into parts, saved as MP3 or another format: Browse reads it where it is and
  // puts the parts beside it; a dropped file is copied to Philibert first (the browser can't say where
  // it lives), so its parts go to Downloads unless another folder is chosen. The original is only read.
  function openSplit() {
    flushSave(); stop(); closePop();
    st.cur = null; st.item = null; st.tab = null; st.mode = "split";
    if (!st.split) st.split = { file: null, by: "max", parts: 4, minutes: 60, folder: "", preview: null, job: null, busy: "", track: 1, nextAt: "", format: "mp3" };
    history.replaceState(null, "", "#split");
    drawNav(); drawSplit();
  }
  function size(b) { return b >= 1073741824 ? (b / 1073741824).toFixed(2) + " GB" : (b / 1048576).toFixed(1) + " MB"; }
  function fact(k, v) { return "<div><small>" + k + "</small><b>" + esc(v) + "</b></div>"; }
  function clockS(sec) { sec = Math.round(sec); return Math.floor(sec / 3600) + ":" + pad(Math.floor(sec / 60) % 60, 2, "0", true) + ":" + pad(sec % 60, 2, "0", true); }
  function drawSplit() {
    var S = st.split, f = S.file, j = S.job, v = $("view"), pv = S.preview;
    var h = '<h1>Audio File Splitter</h1><p class="lead">Cut a long audiobook or podcast into smaller files, so they are easier to queue up '
      + "on a playlist and to keep your place in. The parts are saved as MP3 unless you choose another format, and they keep the "
      + "book's tags and cover. Your original file is never changed.</p>";
    if (j && j.state === "running") {
      h += '<div class="card"><h2>Splitting ' + esc(j.name || "") + '</h2><div class="go"><div class="bar"><i style="width:' + Math.round((j.progress || 0) * 100)
        + '%"></i></div><span class="note">Part ' + (j.part || 1) + " of " + j.total + "</span></div></div>";
    } else if (j && j.state === "done") {
      h += '<div class="card"><h2>Done: ' + j.files.length + ' parts <span class="right"><button class="btn primary" id="spShow" type="button">SHOW IN FOLDER</button>'
        + '<button class="btn" id="spAgain" type="button">SPLIT ANOTHER</button></span></h2><p class="spfolder">' + esc(j.folder) + '</p><ol class="parts">'
        + j.files.map(function (p) { return "<li><b>" + esc(p.name) + "</b><span>" + esc(p.length) + "</span></li>"; }).join("") + "</ol>"
        + '<p class="note" style="margin-top:10px">' + esc(j.name) + " is still there, untouched.</p></div>";
    } else if (!f) {
      h += '<div class="drop" id="spDrop" tabindex="0" role="button" aria-label="Choose an audio file to split">'
        + '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M20 4 8.12 15.88M14.47 14.48 20 20M8.12 8.12 12 12"/></svg>'
        + "<b>" + (S.busy ? esc(S.busy) : "Drop a long audio file here") + "</b><span>" + (S.busy ? "" : "or click to browse - .mp3, .m4b, .m4a, .flac, .ogg, .opus, .wav")
        + "</span></div>";
      if (j && j.state === "error") h += '<p class="err">' + esc(j.error) + "</p>";
    } else {
      h += '<div class="card"><h2>The file <span class="right"><button class="btn" id="spOther" type="button">CHOOSE ANOTHER</button></span></h2><div class="facts">'
        + fact("File", f.name) + fact("Length", f.length) + fact("Size", size(f.size))
        + fact("Format", f.codec.toUpperCase() + (f.kbps ? " · " + f.kbps + " kbps" : "") + (f.channels ? " · " + (f.channels === 1 ? "mono" : "stereo") : ""))
        + (f.title ? fact("Title", f.title) : "") + (f.artist ? fact("Author", f.artist) : "") + fact("Cover", f.cover ? "yes - copied to every part" : "none")
        + (f.dropped ? "" : fact("Where", f.folder)) + "</div></div>"
        + '<div class="card"><h2>How to cut it</h2><div class="settings">'
        + '<label class="f2">Cut by<select id="spBy"><option value="max"' + (S.by === "max" ? " selected" : "") + ">Longest a part may be</option>"
        + '<option value="parts"' + (S.by === "parts" ? " selected" : "") + ">Number of parts</option></select></label>"
        + (S.by === "parts"
          ? '<label class="f2">Parts<input type="number" id="spParts" min="2" max="500" value="' + S.parts + '"><span class="hint">each about ' + clockS(f.duration / Math.max(1, S.parts)) + "</span></label>"
          : '<label class="f2">Minutes per part, at most<input type="number" id="spMin" min="1" max="1440" value="' + S.minutes + '">'
            + '<span class="hint"><a href="#" data-m="30">30 min</a> · <a href="#" data-m="60">1 h</a> · <a href="#" data-m="120">2 h</a> · <a href="#" data-m="180">3 h</a></span></label>')
        + '<label class="f2">Save as<select id="spFormat">' + [["mp3", "MP3 (plays on everything)"], ["m4a", "M4A"], ["flac", "FLAC (nothing lost)"], ["wav", "WAV (huge)"], ["same", "Same as the original (fastest)"]].map(function (o) {
            return '<option value="' + o[0] + '"' + (S.format === o[0] ? " selected" : "") + ">" + o[1] + "</option>"; }).join("") + "</select></label>"
        + '<label class="f2">First track number<input type="number" id="spTrack" min="1" max="9999" value="' + S.track + '">'
        + '<span class="hint">' + (S.track > 1 ? "carries on from the last file you split" : "for the next file of the same book, carry on from its last track") + "</span></label>"
        + '</div><p class="note" style="margin-top:12px">The parts are all the same length' + (S.by === "max" ? ": as few as fit under that limit" : "")
        + ". A book in several long files: split them in order and the track numbers keep going, so the playlist plays straight through.</p></div>"
        + '<div class="card"><h2>The parts <span class="right"><button class="btn" id="spFolder" type="button">CHANGE FOLDER</button></span></h2>'
        + '<p class="spfolder">Saved in ' + esc(pv && pv.folder ? pv.folder : (S.folder || f.folder)) + "</p>"
        + (pv && pv.ok
          ? '<ol class="parts">' + pv.parts.map(function (p) {
              return "<li><b>" + esc(p.name) + "</b><span>track " + p.track + " · " + p.start + " – " + p.end + (p.exists ? " <em>already there</em>" : "") + "</span></li>"; }).join("") + "</ol>"
          : '<p class="err">' + esc(pv ? pv.msg : "") + "</p>")
        + '<div class="go"><button class="btn primary" id="spGo" type="button"' + (pv && pv.ok ? "" : " disabled") + ">SPLIT INTO "
        + (pv && pv.ok ? pv.parts.length + " PARTS" : "PARTS") + "</button>"
        + (j && j.state === "error" ? '<span class="err" style="margin:0">' + esc(j.error) + "</span>" : "") + "</div></div>";
    }
    v.innerHTML = h;
    var d = $("spDrop");
    if (d) { d.onclick = splitBrowse; d.onkeydown = function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); splitBrowse(); } }; }
    if ($("spOther")) $("spOther").onclick = function () { S.file = null; S.preview = null; S.job = null; splitBrowse(); };
    if ($("spAgain")) $("spAgain").onclick = function () { S.file = null; S.preview = null; S.job = null; drawSplit(); };
    if ($("spShow")) $("spShow").onclick = function () { api("split_show", { folder: j.folder }).then(function (r) { if (!r.ok) toast(r.msg); }); };
    if ($("spBy")) $("spBy").onchange = function () { S.by = this.value; splitPreview(); };
    if ($("spFormat")) $("spFormat").onchange = function () { S.format = this.value; splitPreview(); };
    if ($("spParts")) $("spParts").oninput = function () { S.parts = Math.max(2, Math.min(500, parseInt(this.value, 10) || 2)); splitPreview(true); };
    if ($("spMin")) $("spMin").oninput = function () { S.minutes = Math.max(1, parseFloat(this.value) || 1); splitPreview(true); };
    v.querySelectorAll("a[data-m]").forEach(function (a) { a.onclick = function (e) { e.preventDefault(); S.minutes = +a.dataset.m; splitPreview(); }; });
    if ($("spFolder")) $("spFolder").onclick = function () {
      api("split_pick_folder", { start: pv && pv.folder ? pv.folder : "" }).then(function (r) { if (r.ok) { S.folder = r.path; splitPreview(); } });
    };
    if ($("spTrack")) $("spTrack").oninput = function () { S.track = Math.max(1, Math.min(9999, parseInt(this.value, 10) || 1)); splitPreview(true); };
    if ($("spGo")) $("spGo").onclick = function () { splitStart(false); };
    status(j && j.state === "running" ? "Splitting…" : f ? f.name + " · " + f.length : "Audio File Splitter", "ok");
  }
  function cutArgs() {
    var S = st.split;
    return { path: S.file.path, out_dir: S.folder || "", first_track: S.track, format: S.format, parts: S.by === "parts" ? S.parts : null, max_minutes: S.by === "max" ? S.minutes : null };
  }
  function splitPreview(typing) {
    var S = st.split;
    clearTimeout(S.pt);
    S.pt = setTimeout(function () {
      api("split_preview", cutArgs()).then(function (r) {
        S.preview = r;
        if (st.mode !== "split" || !S.file) return;
        var el = typing && document.activeElement, id = el && el.id, pos = el && el.value.length;   // keep the box being typed in
        drawSplit();
        if (id && $(id)) { $(id).focus(); try { $(id).setSelectionRange(pos, pos); } catch (e) { /* number boxes have no caret */ } }
      });
    }, typing ? 300 : 0);
  }
  function splitChosen(r) {
    var S = st.split;
    S.busy = "";
    if (!r.ok) { drawSplit(); if (!r.cancelled) toast(r.msg); return; }
    // the next file of the same book (browsed from the same folder, or dropped after a dropped one):
    // its track numbers carry on from the last split, and dropped parts go to the same folder
    var keep = S.nextAt && (r.dropped ? S.nextAt === "dropped" : S.nextAt === r.folder);
    S.file = r; S.job = null; S.preview = null;
    if (!keep) S.track = 1;
    if (!keep || !r.dropped) S.folder = "";
    if (S.by === "max" && r.duration < S.minutes * 60 * 2) S.by = "parts";      // under two parts' worth: count them instead
    splitPreview();
  }
  function splitBrowse() {
    var S = st.split;
    if (S.busy) return;
    S.busy = "Choose the file in the window that opened…"; drawSplit();
    api("split_pick").then(splitChosen);
  }
  function splitUpload(file) {
    var S = st.split, PIECE = 6 * 1048576, i = 0, token = "";
    if (S.busy || (S.job && S.job.state === "running")) return;
    S.file = null; S.job = null; S.preview = null;
    function next() {
      S.busy = "Reading " + file.name + "… " + Math.round(100 * Math.min(1, i * PIECE / Math.max(1, file.size))) + "%";
      drawSplit();
      var r = new FileReader();
      r.onload = function () {
        api("split_upload", { name: file.name, size: file.size, i: i, token: token, data: String(r.result).split(",")[1] || "" }).then(function (d) {
          if (!d.ok) return splitChosen(d);
          token = d.token; i++;
          if (d.path) return splitChosen(d);
          next();
        });
      };
      r.onerror = function () { splitChosen({ ok: false, msg: "That file couldn't be read." }); };
      r.readAsDataURL(file.slice(i * PIECE, (i + 1) * PIECE));
    }
    next();
  }
  function splitStart(replace) {
    var S = st.split;
    api("split_start", Object.assign(cutArgs(), { replace: replace })).then(function (r) {
      if (!r.ok && r.exists) {
        if (confirm(r.msg + "\n\nReplace them with the new parts? Your original file is not touched.")) splitStart(true);
        return;
      }
      if (!r.ok) return toast(r.msg);
      S.job = { state: "running", progress: 0, part: 1, total: r.total, name: S.file.name };
      drawSplit(); splitPoll();
    });
  }
  function splitPoll() {
    api("split_status").then(function (j) {
      var S = st.split;
      if (!j.ok) return;
      S.job = j;
      if (st.mode === "split") drawSplit();
      if (j.state === "running") setTimeout(splitPoll, 400);
      else if (j.state === "done") {
        S.track = j.next_track || 1; S.nextAt = !S.file ? "" : S.file.dropped ? "dropped" : S.file.folder;
        toast("Split into " + j.files.length + " parts.");
      }
    });
  }

  /* ================= the text file ================= */
  function tabText() {
    var tab = st.tab, S = tab.tuning.length, lab = labels(tab.tuning), lw = Math.max.apply(null, lab.map(function (l) { return l.length; }));
    var out = [st.item.name, "Tuning: " + tab.tuning.map(noteName).join(" ") + " (" + S + " strings)   Tempo: " + tab.bpm + " BPM   Time: " + tab.time.join("/"), ""];
    var rows = [], row = [], used = 0;
    bars(tab).forEach(function (ids, b) {
      var w = ids.reduce(function (a, i) { return a + colWidth(tab.items[i]); }, 0) + 2;
      if (row.length && used + w > 108 - lw) { rows.push(row); row = []; used = 0; }
      row.push({ b: b, ids: ids }); used += w;
    });
    if (row.length) rows.push(row);
    rows.forEach(function (r) {
      var num = pad("", lw + 1, " "), lines = [], rh = pad("", lw + 1, " ");
      for (var s = S - 1; s >= 0; s--) lines.push(pad(lab[s], lw, " ", true) + "|");
      r.forEach(function (bar) {
        var bw = bar.ids.reduce(function (a, i) { return a + colWidth(tab.items[i]); }, 0) + 2;
        num += pad(String(bar.b + 1), bw, " ");
        rh += " ";
        lines = lines.map(function (l) { return l + "-"; });
        bar.ids.forEach(function (i) {
          var it = tab.items[i], w = colWidth(it);
          lines = lines.map(function (l, k) {
            var sf = (it.frets || []).find(function (x) { return x[0] === S - 1 - k; });
            return l + pad(sf ? cellText(it, sf) : "", w, "-");
          });
          rh += pad(symText(it), w, " ");
        });
        lines = lines.map(function (l) { return l + "|"; });
        rh += " ";
      });
      out.push(num.replace(/\s+$/, ""));
      out = out.concat(lines);
      out.push(rh.replace(/\s+$/, ""), "");
    });
    out.push("Rhythm: w whole, h half, q quarter, e 8th, s 16th, t 32nd; . dotted; 3 triplet; r rest; ~ held over.");
    out.push("Written with Philibert TabCrafter.");
    return out.join("\r\n") + "\r\n";
  }
  function download() {
    var a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([tabText()], { type: "text/plain" }));
    a.download = (st.item.name || "tab").replace(/[\\/:*?"<>|]+/g, "_") + ".tab.txt";
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 2000);
  }


  /* ================= saving: .txt and .mid into Philibert's exports folder ================= */
  // MIDI: one track, each string on its own channel (bends and slides bend only that string),
  // a steel-string guitar sound, the tab's tempo and time signature. Pitch-bend range is set to
  // 12 semitones so a slide of up to an octave fits.
  function midiBytes(tab) {
    var PPQ = 480, k = PPQ / tab.tpb, ev = [], S = tab.tuning.length, RANGE = 12;
    function vlq(n) { var b = [n & 0x7f]; while ((n >>= 7)) b.unshift((n & 0x7f) | 0x80); return b; }
    function bend(t, ch, semis, order) {
      var v = Math.max(0, Math.min(16383, Math.round(8192 + semis / RANGE * 8191)));
      ev.push({ t: t, o: order, b: [0xE0 | ch, v & 0x7f, v >> 7] });
    }
    var chOf = function (s) { var c = S - 1 - s; return c >= 9 ? c + 1 : c; };   // string 1 = channel 1; never the drum channel
    var name = (st.item && st.item.name) || "Tab";
    var nb = Array.from(new TextEncoder().encode(name)).slice(0, 120);
    ev.push({ t: 0, o: 0, b: [0xFF, 0x03].concat(vlq(nb.length), nb) });
    var us = Math.round(60000000 / (tab.bpm || 120));
    ev.push({ t: 0, o: 0, b: [0xFF, 0x51, 3, (us >> 16) & 255, (us >> 8) & 255, us & 255] });
    var den = { 2: 1, 4: 2, 8: 3 }[tab.time[1]] || 2;
    ev.push({ t: 0, o: 0, b: [0xFF, 0x58, 4, tab.time[0], den, 24, 8] });
    for (var s = 0; s < S; s++) {
      var ch = chOf(s);
      ev.push({ t: 0, o: 1, b: [0xC0 | ch, 25] });                                   // Acoustic Guitar (steel)
      ev.push({ t: 0, o: 1, b: [0xB0 | ch, 101, 0] }, { t: 0, o: 1, b: [0xB0 | ch, 100, 0] },
              { t: 0, o: 1, b: [0xB0 | ch, 6, RANGE] }, { t: 0, o: 1, b: [0xB0 | ch, 38, 0] });   // bend range
      bend(0, ch, 0, 1);
    }
    var last = {}, items = tab.items;
    items.forEach(function (it, i) {
      if (it.kind !== "note") return;
      var ticks = it.ticks;
      for (var j = i + 1; j < items.length && items[j].kind === "tie"; j++) ticks += items[j].ticks;
      (it.frets || []).forEach(function (sf) {
        var s = sf[0], ch = chOf(s), midi = tab.tuning[s] + sf[1], v = techOf(it, s).replace("?", "");
        var on = Math.round(it.tick * k), len = Math.max(1, Math.round(ticks * k) - 1);
        var vel = v === "h" || v === "p" || v === "/" || v === "\\" ? 72 : v === "x" ? 50 : 96;
        if (v === "x") len = Math.min(len, PPQ / 8);
        if ((v === "/" || v === "\\") && last[s] != null && Math.abs(last[s] - midi) <= RANGE) {
          var steps = 6, glide = Math.min(len / 2, PPQ / 8);                       // slide in from the note before
          for (var q = 0; q <= steps; q++) bend(on + Math.round(glide * q / steps), ch, (last[s] - midi) * (1 - q / steps), q ? 3 : 1);
        } else if (v[0] === "b") {                                                 // bend up to that fret's pitch
          var up = +v.slice(1) - sf[1];
          for (var q2 = 0; q2 <= 6; q2++) bend(on + Math.round(Math.min(len * 0.6, PPQ / 4) * q2 / 6), ch, up * q2 / 6, q2 ? 3 : 1);
        } else if (v === "~") {                                                     // vibrato: a gentle wobble
          for (var q3 = 0, n3 = Math.max(4, Math.floor(len / (PPQ / 16))); q3 < n3; q3++) bend(on + Math.round(len * q3 / n3), ch, 0.3 * Math.sin(q3 * Math.PI / 2), 3);
        } else {
          bend(on, ch, 0, 1);
        }
        ev.push({ t: on, o: 2, b: [0x90 | ch, midi, vel] });
        ev.push({ t: on + len, o: 0, b: [0x80 | ch, midi, 0] });
        if (v[0] === "b" || v === "~" || v === "/" || v === "\\") bend(on + len, ch, 0, 0);
        last[s] = midi + (v[0] === "b" ? +v.slice(1) - sf[1] : 0);
      });
    });
    ev.sort(function (a, b) { return a.t - b.t || a.o - b.o; });     // at the same moment: offs, setup, ons, bends
    var trk = [], t = 0;
    ev.forEach(function (e) { trk.push.apply(trk, vlq(e.t - t)); trk.push.apply(trk, e.b); t = e.t; });
    trk.push(0, 0xFF, 0x2F, 0);
    var head = [0x4D, 0x54, 0x68, 0x64, 0, 0, 0, 6, 0, 0, 0, 1, PPQ >> 8, PPQ & 255];
    var len4 = [(trk.length >>> 24) & 255, (trk.length >>> 16) & 255, (trk.length >>> 8) & 255, trk.length & 255];
    return new Uint8Array(head.concat([0x4D, 0x54, 0x72, 0x6B], len4, trk));
  }
  function saveExport(kind) {
    flushSave();
    var data = { id: st.cur, kind: kind };
    if (kind === "txt") data.text = tabText();
    else {
      var bytes = midiBytes(st.tab), bin = "";
      for (var i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
      data.data = btoa(bin);
    }
    api("export", data).then(function (d) {
      if (!d.ok) return toast(d.msg || "Couldn't save it.");
      toast("Saved " + d.name + " in Philibert's exports folder");
      status("Saved " + d.name, "ok");
    });
  }

  /* ================= start ================= */
  $("new").onclick = newTab;
  $("split").onclick = openSplit;
  api("status").then(function (d) {
    if (!d.ok) { status("Couldn't reach Philibert"); $("view").innerHTML = '<p class="err">TabCrafter couldn\'t reach Philibert (' + esc(d.msg) + "). Close this window and open it again.</p>"; return; }
    st.installed = d.installed; st.install = d.install; st.internet = d.internet; st.tunings = d.tunings || [];
    if (d.install && d.install.state === "running") pollStatus();
    var hash = location.hash.slice(1);                 // guitartab#<id> opens that one
    if (hash === "split") { loadList(); openSplit(); }
    else loadList(/^[a-f0-9]{12}$/.test(hash) ? hash : null);
  });
})();
