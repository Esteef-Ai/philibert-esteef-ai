"""SpaceMap: where the space went, on this computer or on an Android phone on a USB cable.

A drive or folder is read once (os.scandir: on Windows the sizes come with the folder listing, so
a whole drive takes a minute or two, not an hour) into a tree of folders. Every folder keeps its
files of 1 MB or more by name, and its smaller files as one total, so a drive of a million files
fits in memory. The page then asks for any folder's contents, the largest files, the file types.

A phone is read the same way over adb (find + stat on its shared storage, which is all Android
lets a computer see), plus its apps' sizes from Android's own storage report (dumpsys diskstats).

Philibert's local model helps: "What is this?" on a folder or file (what it is, why it is big,
whether it is safe to delete), plain-words searches ("videos over a gig I haven't opened in a
year" -> a filter), and a list of likely leftovers (caches, temp files, old installers).

Deleting: on the computer only to the Recycle Bin / Trash, and never Windows', the programs' or
Philibert's own folders. On a phone there is no bin, so the page says it is permanent first.

Entry point: handle(body, root, data_dir, llm=None, model_name="") for /api/spacemap.
"""
import heapq
import json
import os
import re
import stat as _stat
import subprocess
import sys
import threading
import time
from pathlib import Path

BIG = 1 << 20                     # files this size or more are kept by name
TOP_N = 1000                      # the largest files, kept for the Largest files list
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_REPARSE = 0x400                  # a junction or link: not followed (it would count things twice)
_CLOUD = 0x400000 | 0x1000        # OneDrive "online-only" / offline: not on this disk
PHONE_ROOT = "/storage/emulated/0"

KINDS = {
    "video": "mp4 mkv avi mov wmv m4v webm flv mpg mpeg ts m2ts 3gp vob",
    "picture": "jpg jpeg png gif bmp heic heif webp tif tiff raw cr2 nef arw dng psd svg ico",
    "music": "mp3 flac wav m4a m4b aac ogg opus wma aiff ape alac mid",
    "document": "pdf doc docx xls xlsx ppt pptx odt ods txt rtf md epub csv",
    "archive": "zip rar 7z tar gz tgz bz2 xz iso img dmg cab",
    "installer": "exe msi msix appx apk xapk aab pkg deb rpm",
    "game": "nes sfc smc gba gb gbc n64 z64 v64 nds 3ds iso cue bin chd pbp xci nsp wbfs gcm",
    "disk image": "vhd vhdx vmdk vdi qcow2",
    "AI model": "gguf safetensors ckpt pt pth onnx bin",
    "code": "py js ts c cpp h cs java go rs json xml yml yaml html css",
}
_KIND_OF = {}
for _k, _v in KINDS.items():
    for _e in _v.split():
        _KIND_OF.setdefault(_e, _k)


def kind_of(name):
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    return _KIND_OF.get(ext, "other"), ext


def human(n):
    n = float(n or 0)
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return f"{n:.0f} {u}" if u in ("B", "KB") else f"{n:.1f} {u}"
        n /= 1024


# ==================================================================================================
# The tree
# ==================================================================================================
class Node:
    __slots__ = ("name", "parent", "dirs", "big", "small", "small_n", "size", "files", "newest", "err")

    def __init__(self, name, parent=None):
        self.name, self.parent = name, parent
        self.dirs = {}            # name -> Node
        self.big = []             # [name, size, mtime] for files of BIG or more
        self.small = 0            # the smaller files' total
        self.small_n = 0
        self.size = 0             # everything under it (after finish())
        self.files = 0
        self.newest = 0
        self.err = 0              # folders it couldn't read

    def finish(self):
        """Totals, bottom up (no recursion: a deep tree must not overflow the stack)."""
        order, stack = [], [self]
        while stack:
            n = stack.pop()
            order.append(n)
            stack.extend(n.dirs.values())
        for n in reversed(order):
            n.size = n.small + sum(b[1] for b in n.big) + sum(d.size for d in n.dirs.values())
            n.files = n.small_n + len(n.big) + sum(d.files for d in n.dirs.values())
            n.newest = max([b[2] for b in n.big] + [d.newest for d in n.dirs.values()] + [n.newest])
            n.err += sum(d.err for d in n.dirs.values())


class Scan:
    """One scan: of a folder on this computer (src "pc") or of a phone (src = its adb serial)."""

    def __init__(self, src, path, label):
        self.src, self.path, self.label = src, path, label
        self.state, self.msg, self.started, self.secs = "running", "", time.time(), 0
        self.root = Node(path)
        self.count = 0                    # files seen so far
        self.bytes = 0
        self.current = ""
        self.cancel = False
        self.top = []                     # heap of (size, path, mtime)
        self.types = {}                   # ext -> [bytes, files]
        self.cloud = 0                    # online-only bytes left out
        self.apps = []                    # a phone's apps by size
        self.disk = {}                    # total / used / free of what holds it

    def add_file(self, node, name, size, mtime, path):
        self.count += 1
        self.bytes += size
        if size >= BIG:
            node.big.append([name, size, mtime])
            if len(self.top) < TOP_N:
                heapq.heappush(self.top, (size, path, mtime))
            elif size > self.top[0][0]:
                heapq.heapreplace(self.top, (size, path, mtime))
        else:
            node.small += size
            node.small_n += 1
            if mtime > node.newest:
                node.newest = mtime
        ext = name.rsplit(".", 1)[-1].lower() if "." in name and len(name.rsplit(".", 1)[-1]) <= 8 else ""
        t = self.types.get(ext)
        if t:
            t[0] += size
            t[1] += 1
        else:
            self.types[ext] = [size, 1]

    def node_at(self, path):
        """The folder node for a path under this scan (None if it isn't one)."""
        rel = _rel(self, path)
        if rel is None:
            return None
        n = self.root
        for part in rel:
            n = n.dirs.get(part)
            if n is None:
                return None
        return n


def _sep(scan):
    return "/" if scan.src != "pc" else os.sep


def _rel(scan, path):
    """path -> its parts under scan.path, or None when it isn't under it."""
    sep = _sep(scan)
    p, base = str(path or "").rstrip("/\\") or str(path or ""), scan.path.rstrip("/\\")
    if scan.src == "pc":
        p, base = os.path.normpath(p), os.path.normpath(base)
        if os.path.normcase(p) == os.path.normcase(base):
            return []
        if not os.path.normcase(p).startswith(os.path.normcase(base.rstrip(sep) + sep)):
            return None
        rest = p[len(base.rstrip(sep)) + 1:]
    else:
        if p == base:
            return []
        if not p.startswith(base + "/"):
            return None
        rest = p[len(base) + 1:]
    return [x for x in rest.split(sep) if x]


def _join(scan, *parts):
    sep = _sep(scan)
    out = scan.path.rstrip("/\\")
    for x in parts:
        out += sep + x
    return out


def _path_of(scan, node):
    parts = []
    while node is not None and node is not scan.root:
        parts.append(node.name)
        node = node.parent
    return _join(scan, *reversed(parts))


# ==================================================================================================
# Reading this computer
# ==================================================================================================
def scan_pc(scan):
    stack = [(scan.root, scan.path)]
    last = 0
    while stack and not scan.cancel:
        node, path = stack.pop()
        try:
            it = os.scandir(path)
        except OSError:
            node.err += 1
            continue
        with it:
            for e in it:
                try:
                    st = e.stat(follow_symlinks=False)
                    attrs = getattr(st, "st_file_attributes", 0)
                    if e.is_symlink() or attrs & _REPARSE:
                        continue
                    if _stat.S_ISDIR(st.st_mode):
                        child = Node(e.name, node)
                        node.dirs[e.name] = child
                        stack.append((child, e.path))
                    else:
                        if attrs & _CLOUD:
                            scan.cloud += st.st_size
                            continue
                        scan.add_file(node, e.name, st.st_size, int(st.st_mtime), e.path)
                except OSError:
                    continue
        now = time.time()
        if now - last > 0.25:
            scan.current, last = path, now


def drives():
    """This computer's drives, with their total / used / free."""
    import shutil
    out = []
    if sys.platform == "win32":
        import string
        import ctypes
        mask = ctypes.windll.kernel32.GetLogicalDrives()
        for i, letter in enumerate(string.ascii_uppercase):
            if not mask >> i & 1:
                continue
            root = letter + ":\\"
            kind = ctypes.windll.kernel32.GetDriveTypeW(root)
            if kind not in (2, 3, 6):                 # removable, fixed, RAM disk (not network or CD)
                continue
            try:
                u = shutil.disk_usage(root)
            except OSError:
                continue
            name = ctypes.create_unicode_buffer(261)
            ctypes.windll.kernel32.GetVolumeInformationW(root, name, 261, None, None, None, None, 0)
            out.append({"path": root, "name": f"{name.value or 'Local Disk'} ({letter}:)", "total": u.total,
                        "used": u.used, "free": u.free, "removable": kind == 2})
    else:
        seen = set()
        for root in ["/", str(Path.home())] + [str(p) for p in Path("/Volumes").glob("*")] if sys.platform == "darwin" else ["/", str(Path.home())]:
            try:
                u = shutil.disk_usage(root)
            except OSError:
                continue
            if (u.total, u.used) in seen and root != str(Path.home()):
                continue
            seen.add((u.total, u.used))
            out.append({"path": root, "name": Path(root).name or root, "total": u.total, "used": u.used, "free": u.free})
    return out


# ==================================================================================================
# Reading a phone (adb, from Android Bully)
# ==================================================================================================
def _adb(root, serial, *args, timeout=60):
    import nd_tubeloader
    return nd_tubeloader.adb(root, "-s", serial, *args, timeout=timeout)


def phones(root):
    try:
        import nd_tubeloader
        if not nd_tubeloader.adb_ready(root):
            return {"adb": False, "phones": []}
        return {"adb": True, "phones": [d for d in nd_tubeloader.usb_devices(root) if d["kind"] == "phone"]}
    except Exception as e:
        return {"adb": False, "phones": [], "msg": str(e)}


def _shq(s):
    return "'" + str(s).replace("'", "'\\''") + "'"


def scan_phone(scan, root):
    serial = scan.src
    rc, out = _adb(root, serial, "shell", "df", "-k", PHONE_ROOT, timeout=20)
    m = re.search(r"\s(\d+)\s+(\d+)\s+(\d+)\s+\d+%", out or "")
    if m:
        scan.disk = {"total": int(m.group(1)) * 1024, "used": int(m.group(2)) * 1024, "free": int(m.group(3)) * 1024}
    import nd_tubeloader
    cmd = [str(nd_tubeloader.adb_path(root)), "-s", serial, "shell",
           f"find {_shq(scan.path + '/')} -type f -exec stat -c '%s|%Y|%n' {{}} + 2>/dev/null"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                         errors="replace", creationflags=NO_WINDOW)
    base = scan.path.rstrip("/") + "/"
    last = 0
    try:
        for line in p.stdout:
            if scan.cancel:
                p.kill()
                break
            parts = line.rstrip("\r\n").split("|", 2)
            if len(parts) != 3 or not parts[0].isdigit() or not parts[2].startswith(base):
                continue
            rel = [x for x in parts[2][len(base):].split("/") if x]
            if not rel:
                continue
            node = scan.root
            for d in rel[:-1]:
                nxt = node.dirs.get(d)
                if nxt is None:
                    nxt = node.dirs[d] = Node(d, node)
                node = nxt
            scan.add_file(node, rel[-1], int(parts[0]), int(parts[1] or 0) if parts[1].isdigit() else 0, parts[2])
            now = time.time()
            if now - last > 0.25:
                scan.current, last = parts[2].rsplit("/", 1)[0], now
    finally:
        p.wait()
    if not scan.cancel:
        scan.apps = phone_apps(root, serial)


def phone_apps(root, serial):
    """Apps by size, from Android's own storage report (no root needed)."""
    rc, out = _adb(root, serial, "shell", "dumpsys", "diskstats", timeout=60)
    try:
        names = json.loads(re.search(r"Package Names:\s*(\[.*?\])", out, re.S).group(1))
        apk = json.loads(re.search(r"App Sizes:\s*(\[.*?\])", out, re.S).group(1))
        data = json.loads(re.search(r"App Data Sizes:\s*(\[.*?\])", out, re.S).group(1))
        cache = json.loads(re.search(r"Cache Sizes:\s*(\[.*?\])", out, re.S).group(1))
    except (AttributeError, ValueError):
        return []
    apps = [{"package": n, "app": a, "data": d, "cache": c, "size": a + d}
            for n, a, d, c in zip(names, apk, data, cache)]
    apps.sort(key=lambda x: -x["size"])
    return apps[:300]


# ==================================================================================================
# The scan running now (one at a time) and its views
# ==================================================================================================
_scan = {"s": None}
_lock = threading.Lock()


def start(body, root):
    src = str(body.get("src") or "pc")
    with _lock:
        cur = _scan["s"]
        if cur and cur.state == "running":
            return {"ok": False, "msg": "A scan is already running - stop it first."}
        if src == "pc":
            path = str(body.get("path") or "")
            if not path or not os.path.isdir(path):
                return {"ok": False, "msg": "That folder isn't there."}
            path = os.path.abspath(path)
            s = Scan("pc", path, body.get("label") or path)
            try:
                import shutil
                u = shutil.disk_usage(path)
                s.disk = {"total": u.total, "used": u.used, "free": u.free}
            except OSError:
                pass
        else:
            s = Scan(src, str(body.get("path") or PHONE_ROOT).rstrip("/") or PHONE_ROOT, body.get("label") or "Phone")
        _scan["s"] = s

    def go():
        try:
            scan_pc(s) if s.src == "pc" else scan_phone(s, root)
            s.root.finish()
            s.state = "cancelled" if s.cancel else "done"
        except Exception as e:
            s.root.finish()
            s.state, s.msg = "error", f"The scan stopped: {str(e)[:200]}"
        s.secs = round(time.time() - s.started, 1)
    threading.Thread(target=go, daemon=True).start()
    return {"ok": True}


def status():
    s = _scan["s"]
    if not s:
        return {"ok": True, "state": "none"}
    return {"ok": True, "state": s.state, "msg": s.msg, "src": s.src, "path": s.path, "label": s.label,
            "files": s.count, "bytes": s.bytes, "current": s.current, "secs": s.secs or round(time.time() - s.started, 1),
            "disk": s.disk, "cloud": s.cloud, "apps": bool(s.apps)}


def _need():
    s = _scan["s"]
    if not s or s.state == "running" or s.state == "none":
        return None, {"ok": False, "msg": "Scan something first."}
    return s, None


def view(path, limit=400):
    """A folder's contents, biggest first: its folders, its large files, and its smaller files as one."""
    s, err = _need()
    if err:
        return err
    n = s.node_at(path or s.path)
    if n is None:
        return {"ok": False, "msg": "That folder isn't in this scan."}
    items = [{"name": d.name, "path": _path_of(s, d), "dir": True, "size": d.size,
              "files": d.files, "newest": d.newest, "err": d.err} for d in n.dirs.values()]
    here = _path_of(s, n)
    sep = _sep(s)
    items += [{"name": b[0], "path": here.rstrip("/\\") + sep + b[0], "dir": False, "size": b[1], "newest": b[2],
               "kind": kind_of(b[0])[0]} for b in n.big]
    if n.small_n:
        items.append({"name": f"{n.small_n:,} smaller files", "path": "", "dir": False, "rest": True, "size": n.small,
                      "files": n.small_n, "newest": n.newest})
    items.sort(key=lambda x: -x["size"])
    crumbs, c = [], n
    while c is not None:
        crumbs.append({"name": c.name if c is not s.root else s.label, "path": _path_of(s, c)})
        c = c.parent
    return {"ok": True, "path": here, "size": n.size, "files": n.files, "err": n.err, "items": items[:limit],
            "more": max(0, len(items) - limit), "crumbs": list(reversed(crumbs)), "src": s.src}


def largest(kind="", limit=300):
    s, err = _need()
    if err:
        return err
    rows = sorted(s.top, reverse=True)
    out = []
    for size, path, mt in rows:
        k, ext = kind_of(path.replace("\\", "/").rsplit("/", 1)[-1])
        if kind and k != kind:
            continue
        out.append({"path": path, "name": path.replace("\\", "/").rsplit("/", 1)[-1], "size": size, "newest": mt, "kind": k})
        if len(out) >= limit:
            break
    return {"ok": True, "files": out}


def types():
    s, err = _need()
    if err:
        return err
    by_kind = {}
    for ext, (b, n) in s.types.items():
        k = _KIND_OF.get(ext, "other")
        g = by_kind.setdefault(k, {"kind": k, "size": 0, "files": 0, "exts": []})
        g["size"] += b
        g["files"] += n
        g["exts"].append({"ext": ext or "(none)", "size": b, "files": n})
    out = sorted(by_kind.values(), key=lambda g: -g["size"])
    for g in out:
        g["exts"] = sorted(g["exts"], key=lambda e: -e["size"])[:12]
    return {"ok": True, "kinds": out}


def apps():
    s, err = _need()
    if err:
        return err
    return {"ok": True, "apps": s.apps}


def all_big(s):
    """Every file kept by name: (path, size, mtime)."""
    stack = [s.root]
    while stack:
        n = stack.pop()
        here = None
        for b in n.big:
            if here is None:
                here = _path_of(s, n).rstrip("/\\") + _sep(s)
            yield here + b[0], b[1], b[2]
        stack.extend(n.dirs.values())


# ==================================================================================================
# Likely leftovers: rules first (fast, and they can't be talked into anything), then the model explains
# ==================================================================================================
_LEFTOVERS = [
    # careful, not safe: programs that are running keep their working files here
    (r"(^|[\\/])(Temp|tmp)$", "Temporary files (close your programs first)", "careful"),
    (r"[\\/]\$Recycle\.Bin$", "The Recycle Bin", "safe"),
    (r"^[A-Za-z]:[\\/]Windows\.old$", "The previous Windows (after an upgrade)", "careful"),
    (r"[\\/](Cache|Code Cache|GPUCache|ShaderCache|DawnCache|cache2|CacheStorage)$", "An app's cache", "safe"),
    (r"[\\/](DXCache|GLCache|NV_Cache|D3DSCache)$", "Graphics driver shader cache", "safe"),
    (r"[\\/]CrashDumps$|[\\/]Minidump$|[\\/]LiveKernelReports$", "Crash reports", "safe"),
    (r"[\\/]SoftwareDistribution[\\/]Download$", "Windows Update downloads", "careful"),
    (r"[\\/](pip|npm-cache|yarn|\.gradle[\\/]caches|\.nuget[\\/]packages|go-build)$", "A programmer's download cache", "safe"),
    (r"[\\/]node_modules$", "Downloaded code for a project (reinstalls with npm install)", "careful"),
    (r"[\\/]__pycache__$", "Python's compiled-file cache", "safe"),
    (r"[\\/]\.thumbnails$", "Picture thumbnails (made again when needed)", "safe"),
    (r"[\\/]WhatsApp[\\/]Media[\\/].*[\\/]Sent$", "Copies of media you sent on WhatsApp", "careful"),
    (r"[\\/]Telegram[\\/]Telegram (Video|Images|Documents)$", "Telegram downloads", "careful"),
]
_LEFT_RE = [(re.compile(p, re.I), what, safety) for p, what, safety in _LEFTOVERS]
_PROTECT_WIN = ("windows", "program files", "program files (x86)", "programdata", "recovery", "system volume information")


def leftovers(limit=60):
    s, err = _need()
    if err:
        return err
    found = []
    stack = [s.root]
    while stack:
        n = stack.pop()
        p = _path_of(s, n)
        hit = None
        for rx, what, safety in _LEFT_RE:
            if rx.search(p):
                hit = (what, safety)
                break
        if hit and n.size >= 20 * BIG:
            found.append({"path": p, "size": n.size, "files": n.files, "what": hit[0], "safety": hit[1], "dir": True})
            continue                                         # its insides are the same thing
        stack.extend(n.dirs.values())
    # old installers and disk images in Downloads
    year = time.time() - 60 * 86400
    for path, size, mt in all_big(s):
        low = path.lower().replace("\\", "/")
        if "/download" in low and kind_of(path)[0] in ("installer", "archive") and size >= 50 * BIG and mt < year:
            found.append({"path": path, "size": size, "files": 1, "what": "An old download (installer or archive)",
                          "safety": "careful", "dir": False})
    found.sort(key=lambda x: -x["size"])
    return {"ok": True, "items": found[:limit], "total": sum(x["size"] for x in found[:limit])}


# ==================================================================================================
# Philibert's help
# ==================================================================================================
def _ask_json(llm, prompt):
    text = llm([{"role": "user", "content": prompt}]) or ""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no answer")
    return json.loads(m.group(0))


def explain(path, llm, model_name):
    if not llm:
        return {"ok": False, "msg": "Philibert needs a chat model for this - add one in Models."}
    s, err = _need()
    if err:
        return err
    n = s.node_at(path)
    where = "an Android phone's shared storage" if s.src != "pc" else f"a {sys.platform == 'win32' and 'Windows' or 'Mac'} computer"
    if n is not None:
        kids = sorted(n.dirs.values(), key=lambda d: -d.size)[:10]
        bigs = sorted(n.big, key=lambda b: -b[1])[:8]
        kinds = {}
        for p, z, m in _sub_big(s, n):
            k = kind_of(p)[0]
            kinds[k] = kinds.get(k, 0) + z
        facts = (f"Folder: {path}\nSize: {human(n.size)} in {n.files:,} files\n"
                 f"Last changed: {time.strftime('%Y-%m-%d', time.localtime(n.newest)) if n.newest else 'unknown'}\n"
                 f"Biggest folders inside: " + (", ".join(f"{d.name} ({human(d.size)})" for d in kids) or "none") + "\n"
                 f"Biggest files inside: " + (", ".join(f"{b[0]} ({human(b[1])})" for b in bigs) or "none") + "\n"
                 f"What it holds by kind: " + (", ".join(f"{k} {human(v)}" for k, v in sorted(kinds.items(), key=lambda x: -x[1])[:6]) or "small files"))
    else:
        size = next((z for p, z, m in all_big(s) if p == path), 0)
        facts = f"File: {path}\nSize: {human(size)}"
    prompt = (f"You help someone free up space on {where}. Here is one item from a disk scan:\n\n{facts}\n\n"
              "Say what it most likely is and which program made it, why it is this big, and whether deleting it "
              "is safe. If the program has its own way to clean it up (a setting, a cleanup tool), say that "
              "instead of deleting by hand. Be honest when you aren't sure. Plain words, no jargon.\n"
              'Answer with JSON only: {"what": "one sentence", "why_big": "one sentence", '
              '"verdict": "safe" | "careful" | "dont", "advice": "one or two sentences"}')
    try:
        a = _ask_json(llm, prompt)
    except Exception as e:
        return {"ok": False, "msg": f"Philibert couldn't answer that ({str(e)[:80]})."}
    v = str(a.get("verdict", "careful")).lower()
    if v not in ("safe", "careful", "dont"):
        v = "careful"
    if protected(s, path):
        v = "dont"                         # the model can't talk anyone into deleting the system
    return {"ok": True, "what": str(a.get("what", "")), "why_big": str(a.get("why_big", "")), "verdict": v,
            "advice": str(a.get("advice", "")), "model": model_name}


def _sub_big(s, node):
    stack = [node]
    while stack:
        n = stack.pop()
        here = _path_of(s, n).rstrip("/\\") + _sep(s)
        for b in n.big:
            yield here + b[0], b[1], b[2]
        stack.extend(n.dirs.values())


def search(question, llm, model_name):
    """Plain words -> a filter over the files kept by name (1 MB and up)."""
    if not llm:
        return {"ok": False, "msg": "Philibert needs a chat model for this - add one in Models."}
    s, err = _need()
    if err:
        return err
    prompt = ("Turn this request about files on a disk into a filter. Request: " + json.dumps(question[:300]) + "\n"
              "Kinds you may use: " + ", ".join(KINDS) + ", other.\n"
              'Answer with JSON only: {"kinds": [...] or [], "exts": [...] or [], "min_mb": number or null, '
              '"max_mb": number or null, "older_than_days": number or null, "newer_than_days": number or null, '
              '"name_contains": "text" or "", "folder_contains": "text" or "", '
              '"summary": "the filter in a few plain words"}\n'
              "older_than_days means not changed for that long. 1 GB = 1024 MB. A year = 365 days.")
    try:
        f = _ask_json(llm, prompt)
    except Exception as e:
        return {"ok": False, "msg": f"Philibert couldn't turn that into a search ({str(e)[:80]})."}
    kinds = {str(k).lower() for k in f.get("kinds") or [] if str(k).lower() in KINDS or str(k).lower() == "other"}
    exts = {str(e).lower().lstrip(".") for e in f.get("exts") or []}

    def num(k):
        try:
            return float(f.get(k)) if f.get(k) is not None else None
        except (TypeError, ValueError):
            return None
    mn, mx, old, new = num("min_mb"), num("max_mb"), num("older_than_days"), num("newer_than_days")
    name_has, dir_has = str(f.get("name_contains") or "").lower(), str(f.get("folder_contains") or "").lower()
    now, out = time.time(), []
    for path, size, mt in all_big(s):
        name = path.replace("\\", "/").rsplit("/", 1)[-1]
        k, ext = kind_of(name)
        if kinds and k not in kinds and not (exts and ext in exts):
            continue
        if exts and not kinds and ext not in exts:
            continue
        if mn is not None and size < mn * BIG or mx is not None and size > mx * BIG:
            continue
        if old is not None and mt and mt > now - old * 86400 or new is not None and mt and mt < now - new * 86400:
            continue
        if name_has and name_has not in name.lower() or dir_has and dir_has not in path.lower():
            continue
        out.append({"path": path, "name": name, "size": size, "newest": mt, "kind": k})
    out.sort(key=lambda x: -x["size"])
    return {"ok": True, "summary": str(f.get("summary") or ""), "filter": {k: f.get(k) for k in f if k != "summary"},
            "files": out[:400], "count": len(out), "total": sum(x["size"] for x in out), "model": model_name,
            "note": "Searches files of 1 MB and up."}


# ==================================================================================================
# Doing things
# ==================================================================================================
def protected(s, path):
    """Never deleted from here: the system's and the programs' folders, a drive or phone's top, Philibert itself."""
    p = str(path or "")
    if s.src != "pc":
        rel = _rel(s, p)
        if rel is None or not rel:
            return True
        return rel[0] == "Android" and len(rel) >= 2 and rel[1] in ("data", "obb")   # apps' own data
    full = os.path.normcase(os.path.abspath(p))
    if os.path.dirname(full) == full:                      # a drive's top
        return True
    if sys.platform == "win32":
        parts = full.split(os.sep)
        if len(parts) >= 2 and parts[1] in _PROTECT_WIN:
            return True
        home = os.path.normcase(str(Path.home()))
        if full == home or full == os.path.dirname(home):
            return True
    elif full in ("/system", "/library", "/applications", "/usr", "/bin", "/sbin", "/etc", "/var", "/private") or \
            full.startswith(("/system/", "/library/", "/usr/", "/bin/", "/sbin/", "/private/")):
        return True
    me = os.path.normcase(str(Path(__file__).resolve().parent.parent))     # Philibert's own folder
    return full == me or full.startswith(me + os.sep) and any(
        full.startswith(os.path.join(me, x)) for x in ("runtime", "app", "models", "setup", "speech", "tools"))


def _forget(s, path, size_hint=0):
    """Take a deleted item out of the tree and the lists."""
    rel = _rel(s, path)
    if not rel:
        return
    parent = s.node_at(_join(s, *rel[:-1]))
    if parent is None:
        return
    name, gone = rel[-1], 0
    if name in parent.dirs:
        gone = parent.dirs.pop(name).size
    else:
        for b in parent.big:
            if b[0] == name:
                parent.big.remove(b)
                gone = b[1]
                break
    s.top = [t for t in s.top if t[1] != path and not t[1].startswith(path.rstrip("/\\") + _sep(s))]
    heapq.heapify(s.top)
    n = parent
    while n is not None:
        n.size -= gone
        n = n.parent
    s.bytes -= gone


def delete(path, root):
    s, err = _need()
    if err:
        return err
    if protected(s, path):
        return {"ok": False, "msg": "SpaceMap doesn't delete that: it belongs to the system, a program, or Philibert itself."}
    if s.src != "pc":
        rc, out = _adb(root, s.src, "shell", "rm", "-rf", "--", _shq(path), timeout=300)
        if rc != 0:
            return {"ok": False, "msg": f"The phone said no: {out[:200]}"}
        _forget(s, path)
        return {"ok": True, "msg": "Deleted from the phone."}
    if not os.path.exists(path):
        _forget(s, path)
        return {"ok": True, "msg": "It was already gone."}
    if sys.platform == "win32":
        kind = "Directory" if os.path.isdir(path) else "File"
        ps = ("Add-Type -AssemblyName Microsoft.VisualBasic; "
              f"[Microsoft.VisualBasic.FileIO.FileSystem]::Delete{kind}($env:SM_PATH, 'OnlyErrorDialogs', 'SendToRecycleBin')")
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                           env={**os.environ, "SM_PATH": path}, timeout=900, creationflags=NO_WINDOW)
    elif sys.platform == "darwin":
        r = subprocess.run(["osascript", "-e", 'on run argv', "-e",
                            'tell application "Finder" to delete (POSIX file (item 1 of argv) as alias)', "-e", "end run", path],
                           capture_output=True, text=True, timeout=900)
    else:
        return {"ok": False, "msg": "Moving to the bin isn't supported here."}
    if os.path.exists(path):
        return {"ok": False, "msg": "It couldn't be moved to the bin" + (f": {(r.stderr or '').strip()[:200]}" if r.stderr else
                                                                        " - a program may be using it.")}
    _forget(s, path)
    return {"ok": True, "msg": "Moved to the " + ("Recycle Bin." if sys.platform == "win32" else "Trash.")}


def reveal(path):
    s, err = _need()
    if err or s.src != "pc":
        return err or {"ok": False, "msg": "Phone files can't be shown in a folder here."}
    if not os.path.exists(path):
        return {"ok": False, "msg": "It isn't there any more."}
    if sys.platform == "win32":
        subprocess.Popen(["explorer", "/select," + os.path.normpath(path)] if os.path.isfile(path) else ["explorer", os.path.normpath(path)])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", path])
    return {"ok": True}


def handle(body, root, data_dir, llm=None, model_name=""):
    op = str(body.get("op") or "")
    if op == "sources":
        return {"ok": True, "drives": drives(), "home": str(Path.home()), **phones(root), "model": model_name}
    if op in ("adb_get", "adb_progress"):          # phone access: Google's ADB, the same copy Android Bully uses
        import nd_tubeloader
        if op == "adb_get":
            nd_tubeloader.adb_download(root)
        return {"ok": True, **nd_tubeloader._adb_dl, "adb": nd_tubeloader.adb_ready(root), "mb": nd_tubeloader.ADB_MB}
    if op == "pick_folder":
        import nd_retro_vault
        p = nd_retro_vault.pick_folder("Choose a folder to map", str(body.get("start") or ""))
        return {"ok": bool(p), "path": p}
    if op == "start":
        return start(body, root)
    if op == "status":
        return status()
    if op == "stop":
        s = _scan["s"]
        if s:
            s.cancel = True
        return {"ok": True}
    if op == "view":
        return view(str(body.get("path") or ""))
    if op == "largest":
        return largest(str(body.get("kind") or ""))
    if op == "types":
        return types()
    if op == "apps":
        return apps()
    if op == "leftovers":
        return leftovers()
    if op == "explain":
        return explain(str(body.get("path") or ""), llm, model_name)
    if op == "search":
        return search(str(body.get("q") or ""), llm, model_name)
    if op == "delete":
        return delete(str(body.get("path") or ""), root)
    if op == "reveal":
        return reveal(str(body.get("path") or ""))
    return {"ok": False, "msg": "unknown op"}
