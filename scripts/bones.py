#!/usr/bin/env python3
"""bones-first: the big picture first, details later, proof always.

A gatekeeper for AI agents (and people). It calls no model and needs no package: it only checks
files, runs commands and refuses to move on. Python 3.9+, standard library only.

State is never stored as flags. It is replayed from .bones/log.jsonl, so going back one step
cannot leave a stale "passed" or "failed" behind.
"""
import argparse
import concurrent.futures
import contextlib
import difflib
import errno
import functools
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import threading
import time
import unicodedata

import taskgraph
import textmerge

VERSION = "2.2.1"
DIR = ".bones"
MAX_ROUNDS = 3      # attempts before the work stops and the cause is searched in a wider context
MAX_ANALYSES = 3    # such searches per layer, each followed by MAX_ROUNDS repairs; only then the user is asked
SMALL_MAX_FILES = 3
SKIP_DIRS = {".git", ".hg", ".svn", DIR, "node_modules", "__pycache__", ".venv", "venv", ".pytest_cache",
             ".mypy_cache", ".ruff_cache", ".tox", ".idea", ".vscode"}
SKIP_FILES = {".DS_Store", "Thumbs.db", "desktop.ini"}  # written by file managers, not by people
LINK_DIRS = {"node_modules", ".venv", "venv"}  # installed packages: linked into a task's copy, not copied
CONTEXT_LIMIT = 100_000  # tokens one agent should need at most: half of a common window, the rest is for repairs
READ_FACTOR = 2.5        # attempts, output and re-reading on top of the plain size of the files
SEARCHED = 48_000        # bytes: a longer file is searched, not read in full, unless the contract lists it in read_fully
MAX_PARALLEL = 32
TOGETHER = 4             # checks that run side by side at least
SLOW = 2                 # seconds: a check that takes longer is never repeated at a merge; the layer check runs them all
MERGE_BUDGET = 3         # seconds one merge may repeat the checks of others, because everybody else waits meanwhile
MANY = 8                 # with more tasks than this an assumption has to be answered only by those it is linked to
MESSAGES = {"assumption": "I take this for granted", "change": "I changed something others may rely on",
            "question": "I cannot decide this alone", "blocked": "I cannot go on"}
COMMON_NAMES = {"index", "main", "init", "__init__", "test", "tests", "readme", "utils", "types", "data", "file", "name"}
BIG_FILE = 20 * 1024 * 1024
OTHER_SIDE = "in the project now"
CONFLICT_AREAS = {"dependents": "who or what relies on the thing being changed",
                  "dependencies": "what it relies on, and in which version",
                  "names": "names and terms already in use",
                  "settings": "configuration, rules and limits that apply",
                  "data": "formats, records and structures it reads or writes"}
VAGUE = re.compile(r"\b(looks? (good|nice|fine|ok)|good quality|high quality|works? (well|fine|properly|correctly)|"
                   r"as expected|is correct|user[- ]friendly|wygl[aą]da dobrze|dzia[lł]a (dobrze|poprawnie)|"
                   r"dobra jako[sś][cć])", re.I)
TRIVIAL = re.compile(r"^\s*(true|:|exit(\s+0)?|echo\b[^&|;]*|rem\b.*|#.*)\s*$", re.I)
ALWAYS_OK = re.compile(r"(\|\||;|(?<!&)&(?!&))\s*(true|:|exit\s+0|ver\s*>\s*nul|echo\b[^&|;]*)\s*[;)]*\s*$|"
                       r"^\W*true\s*\|\|", re.I)
MISSING_CMD = (126, 127, 9009)
CMD_BUILTINS = {"dir", "type", "echo", "if", "for", "exit", "cd", "copy", "del", "set", "call", "ver", "vol", "findstr"}

# One order for every kind of task: a wrong frame wastes everything above it.
LADDER = [("Frame", "the outcome, who it is for, and the decisions everything else rests on"),
          ("Skeleton", "the whole thing exists from start to end in rough form"),
          ("Parts", "every main part is complete and fits the others"),
          ("Details", "exceptions, special cases and exact values are right"),
          ("Polish", "wording, appearance, speed, comfort")]
# Extra proof some kinds of work always need. Any contract may add more through "rules".
KINDS = {"general": [], "code": ["conflicts", "must_fail"], "research": ["sources"]}
RULES = ("conflicts", "must_fail", "sources")


def never_fails(cmd):
    cmd = re.sub(r"\s#.*$", "", cmd)
    return bool(TRIVIAL.match(cmd.strip().strip("();").strip()) or ALWAYS_OK.search(cmd))


class Stop(Exception):
    """A refusal: printed as PROBLEM lines plus NEXT, exit code 1."""

    def __init__(self, problems, nxt, user=False):
        super().__init__("; ".join(problems))
        self.problems, self.next, self.user = problems, nxt, user


# ------------------------------------------------------------------ files
def find_root(start=None):
    d = os.path.abspath(start or os.getcwd())
    while True:
        if os.path.isdir(os.path.join(d, DIR)):
            return d
        up = os.path.dirname(d)
        if up == d:
            return None
        d = up


def P(root, *a):
    return os.path.join(root, DIR, *a)


def read_json(path, what):
    try:
        with open(path, encoding="utf-8-sig") as fh:
            return json.load(fh, parse_constant=lambda x: (_ for _ in ()).throw(ValueError(f"{x} is not allowed")))
    except FileNotFoundError:
        raise Stop([f"{what} is missing: {path}"], f"create {path}")
    except (ValueError, UnicodeDecodeError) as e:
        raise Stop([f"{what} is not valid JSON: {e}"], f"fix {path}")
    except (OSError, RecursionError) as e:
        raise Stop([f"{what} cannot be read: {e}"], f"check {path}")


def write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", errors="backslashreplace", newline="\n") as fh:
        json.dump(obj, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, path)


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()[:16]


def card_digest(t):
    """What a task is about. Explanations may be reworded without starting it again."""
    return digest({k: v for k, v in t.items() if k not in ("why_waits", "note", "name")})


def layer_digest(x):
    return digest({**x, "tasks": [card_digest(t) for t in x["tasks"]]} if x.get("tasks") else x)


def file_hash(path):
    if os.path.getsize(path) > BIG_FILE:
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for part in iter(lambda: fh.read(1 << 20), b""):
                h.update(part)
        return h.hexdigest()[:16]
    with open(path, "rb") as fh:
        data = fh.read()
    if b"\0" not in data:  # text: the same file must hash the same on Windows and in CI
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()[:16]


def glob_re(pattern):
    p = pattern.replace("\\", "/")
    p = p[2:] if p.startswith("./") else p
    p = p + "**" if p.endswith("/") else p
    out, i = "", 0
    while i < len(p):
        if p.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif p.startswith("**", i):
            out, i = out + ".*", i + 2
        elif p[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif p[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(p[i]), i + 1
    return re.compile(out + r"\Z")


def matches(rel, patterns):
    if not rel.isascii():  # macOS writes accents as separate characters
        rel = unicodedata.normalize("NFC", rel)
        patterns = [unicodedata.normalize("NFC", p) for p in patterns or []]
    return any(glob_re(p).match(rel) for p in patterns or [])


def matches_everything(p):
    return p.strip("./*?") == "" or all(glob_re(p).match(x) for x in ("zq/xq/wq.zzz", "vq/uq.yy"))


UNREADABLE = "unreadable"
HELD = set()  # files that could not be read even after a second and third try
NOBODY_ELSE = set()  # filled when the log says `alone`: no second pair of eyes can be had
HASHES = {}  # within one run of the script: what a file held when it looked exactly like this


def quick_hash(path):
    """Reading thousands of unchanged files again and again is most of the work of a merge. Windows does not tell reliably
    when a file was changed, so there every file is read."""
    if os.name == "nt":
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        return file_hash(path)
    t = time.time()
    st = os.stat(path)
    if not stat.S_ISREG(st.st_mode):
        raise FileNotFoundError(path)  # a socket or a pipe of a running program is no part of the work
    look = (st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_ino, st.st_dev)
    old = HASHES.get(path)
    if old and old[0] == look:
        return old[1]
    h = file_hash(path)
    if t - max(st.st_mtime, st.st_ctime) > 2:  # a younger file could change again without looking different
        HASHES[path] = (look, h)
    return h


def manifest(root, ignore=()):
    out = {}
    for base, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for f in files:
            full = os.path.join(base, f)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            if f in SKIP_FILES or f.endswith((".pyc", ".pyo")) or os.path.islink(full) or matches(rel, ignore):
                continue
            for wait in (0.1, 0.4, None) if full not in HELD else (None,):
                try:
                    out[rel] = quick_hash(full)
                except FileNotFoundError:
                    pass
                except OSError:  # perhaps another program holds it for a moment; not readable is not the same as gone
                    if wait:
                        time.sleep(wait)
                        continue
                    HELD.add(full)
                    out[rel] = UNREADABLE
                break
    return out


def changed(old, new):
    return sorted(k for k in set(old) | set(new) if old.get(k) != new.get(k))


def watch_hash(man, patterns):
    return digest({k: v for k, v in man.items() if matches(k, patterns)})


def inside(root, rel):
    full = os.path.realpath(os.path.join(root, rel))
    base = os.path.realpath(root)
    return full if full == base or full.startswith(base + os.sep) else None


# ------------------------------------------------------------------ log and state
def try_lock(path):
    """A lock of the operating system: it is gone the moment its owner is gone. The file itself stays."""
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return fd
    except OSError as x:
        os.close(fd)
        if x.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK, errno.EWOULDBLOCK):
            return None  # somebody else has it
        raise Stop([f"this disk cannot lock files ({x.strerror}): {path}"],
                   "move the project to a local disk, two processes could damage each other's work here") from None


def unlock(fd):
    if os.name == "nt":
        import msvcrt
        with contextlib.suppress(OSError):
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    os.close(fd)


@contextlib.contextmanager
def log_lock(root, name="log.lock", patience=40):
    """One at a time."""
    t0, told, fd = time.time(), False, None
    while fd is None:
        with contextlib.suppress(PermissionError):  # Windows, for a moment
            fd = try_lock(P(root, name))
        if fd is None:
            if time.time() - t0 > patience:
                raise Stop([f"another bones command has held {name} for {patience} seconds"], "wait and try again")
            if name != "log.lock" and not told and time.time() - t0 > 3:
                told = True
                print("Waiting: another task is being merged ...", file=sys.stderr)
                sys.stderr.flush()
            time.sleep(0.03)
    try:
        yield
    finally:
        unlock(fd)


def started(pid):
    """When a process began, to tell it from a later one with the same number. None if it does not run."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.argtypes, k.OpenProcess.restype = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE
        k.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        h = k.OpenProcess(0x1000, False, pid)
        if not h:
            return None
        t = [wintypes.FILETIME() for _ in range(4)]
        good = k.GetProcessTimes(h, *[ctypes.byref(x) for x in t])
        k.CloseHandle(h)
        return f"{t[0].dwHighDateTime}-{t[0].dwLowDateTime}" if good and not (t[1].dwHighDateTime or t[1].dwLowDateTime) else None
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as fh:
            part = fh.read().rsplit(")", 1)[1].split()
        return None if part[0] in "ZX" else part[19]
    except (OSError, IndexError):
        if os.path.isdir("/proc/self"):
            return None
    r = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True)
    return r.stdout.strip() or None


def entry_hash(e):
    return digest({k: v for k, v in e.items() if k != "hash"})


def load_log(root):
    out, prev = [], "0" * 16
    try:
        with open(P(root, "log.jsonl"), encoding="utf-8") as fh:
            lines = [x for x in fh.read().split("\n")[:-1] if x.strip()]  # what has no line end was never finished
    except FileNotFoundError:
        return out
    for i, line in enumerate(lines):
        try:
            e = json.loads(line)
            good = e["n"] == i + 1 and e["prev"] == prev and e["hash"] == entry_hash(e)
        except (ValueError, KeyError, TypeError):
            good = False
        if not good:
            raise Stop([f"log.jsonl was edited by hand (entry {i + 1} does not match its hash)"],
                       "restore .bones/log.jsonl from version control, or tell the user the history is broken")
        out.append(e)
        prev = e["hash"]
    return out


def record(root, kind, **data):
    with log_lock(root):
        log = load_log(root)
        e = {"n": len(log) + 1, "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "type": kind,
             "data": data, "prev": log[-1]["hash"] if log else "0" * 16}
        e["hash"] = entry_hash(e)
        # one unbuffered write: after a signal the entry is either there or it is not, never "later"
        fd = os.open(P(root, "log.jsonl"), os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o644)
        try:
            size = os.lseek(fd, 0, os.SEEK_END)
            while size:  # cut off a half written entry of a run that was killed
                os.lseek(fd, size - 1, os.SEEK_SET)
                if os.read(fd, 1) == b"\n":
                    break
                size -= 1
            os.ftruncate(fd, size)
            os.lseek(fd, size, os.SEEK_SET)
            data = (json.dumps(e) + "\n").encode("ascii")
            while data:
                data = data[os.write(fd, data):]
        finally:
            os.close(fd)


def replay(log):
    """The only place where state exists. `forget` drops a layer and everything built on it."""
    s = {"worker": None, "baseline": None, "failed_verdicts": [], "last_failed": {}, "overruled": [], "rejected": [],
         "prepared": {}, "locked": None, "order": [],
         "defs": {}, "critic": None, "critic_rounds": 0, "critic_stalled": False, "closed": {},
         "verdicts": {}, "rounds": {}, "analyses": {}, "diagnose": None, "escalated": None, "swings": 0, "reached": set(),
         "paused": None, "done": None, "stopped": None,
         "notes": [], "amends": [], "decisions": [], "reopened": [], "last_check": {},
         "alone": None, "unreviewed_ok": None, "synced": {}, "lock_hash": None, "repair": None,
         "retired": {}, "request": None, "tasks": {}, "task_defs": {}, "msgs": [], "merges": [], "worker_done": False, "doubts": {}, "stale": None, "broken": []}

    def rest(layer):  # a new search or decision gives the tasks of the layer new attempts
        for x in s["tasks"].values():
            if x["layer"] == layer:
                x["fails"] = 0

    # attempt counters survive closing and reopening on purpose: two layers that keep breaking each other
    # are exactly the case that needs a wider look
    def forget(layer):
        k = s["order"].index(layer)
        for lid in s["order"][k:]:
            if lid != layer and s["closed"].get(lid, {}).get("quote"):
                continue  # the user has accepted it as it is; only he, or a new plan for it, takes that back
            s["closed"].pop(lid, None)
            for c in [c for c, v in s["verdicts"].items() if v["layer"] == lid]:
                s["verdicts"].pop(c)
        s["done"] = None

    def fail(layer):
        s["rounds"][layer] = s["rounds"].get(layer, 0) + 1
        if layer in s["closed"]:  # finished work broke again: is one layer undoing what another needs?
            s["swings"] += 1
        if s["rounds"][layer] >= MAX_ROUNDS or s["swings"] >= MAX_ROUNDS:
            tired = len(s["analyses"].get(layer, [])) >= MAX_ANALYSES
            s["escalated" if tired else "diagnose"] = layer

    for e in log:
        t, d = e["type"], e["data"]
        if t in ("reopen", "amend", "finish", "task_done", "task_again") or t in ("check",) and not d["ok"]:
            s["unreviewed_ok"] = None
        x = s["tasks"].get(d.get("task")) if t.startswith("task_") else None
        if t != "pause":
            s["paused"] = None
        if t in ("lock", "close", "reopen", "diagnose", "decide") or t == "check" and not d["ok"] and (d.get("counts") or d.get("failed")) \
                or t == "verdict" and any(not v["pass"] for v in d["verdicts"]):
            s["worker_done"] = False  # what comes now is new work
        if t in ("lock", "amend", "reopen", "diagnose", "decide", "verdict", "check"):
            s["stale"] = None
        if t in ("lock", "amend", "reopen", "diagnose", "decide", "verdict"):
            s["last_check"] = {}
        if t == "init":
            s["worker"], s["baseline"], s["request"] = d["worker"], d["baseline"], d.get("request")
        elif t == "critic":
            s["critic"], s["critic_rounds"] = d, s["critic_rounds"] + 1
            s["rejected"] = [f for f in d["findings"] if f.get("status") == "rejected"]
        elif t == "lock":
            defs = d["defs"]
            keep = []
            for a, b in zip(s["order"], d["order"]):  # noqa: B905 - the shorter one decides
                if a != b or s["defs"].get(a) != defs[b] and a not in d.get("same_layers", []):
                    break
                keep.append(a)
            for lid in s["order"]:
                if lid not in keep:
                    s["closed"].pop(lid, None)
            s["verdicts"] = {c: v for c, v in s["verdicts"].items() if v["layer"] in keep}
            s["prepared"] = d["prepared"]
            now = d.get("tasks", {})  # a task whose card changed starts again
            where = d.get("where", {})
            for k, v in list(s["tasks"].items()):
                if k not in now:
                    if v["state"] in ("running", "open") and v["fails"] >= MAX_ROUNDS and not s["escalated"]:
                        s["diagnose"] = v["layer"]  # a new name does not answer the question why it failed
                    del s["tasks"][k]
                    continue
                v["layer"] = where.get(k, v["layer"])
                if now[k] != s["task_defs"].get(k) and k not in d.get("same", []):  # failures and later permissions belong to the task, not to its wording
                    s["tasks"][k] = {"layer": v["layer"], "state": "open", "fails": v["fails"], "why": v.get("why"),
                                     "handovers": [], "allowed": v.get("allowed", []), "new_card": True, "took": v.get("took")}
            s["task_defs"] = now
            s["retired"] = {k: v for k, v in s["retired"].items() if v in now and (k in d["replaces"].get(v, []) if "replaces" in d else True)}
            s.update(repair=None, lock_hash=d["contract"], broken=[k for k in s["broken"] if k in now])
            s.update(locked=d["contract"], order=d["order"], defs=defs, critic_rounds=0, done=None)
            if s["diagnose"] not in s["order"]:
                s["diagnose"] = None
        elif t == "amend":
            s["amends"].append(d)
            s["locked"] = s["done"] = None
            if d["was"] == d["now"]:  # only files that the checks need were changed
                s["critic"] = None
        elif t == "check":
            s["last_check"] = d
            only_unseen = d.get("counts") is False and all(y["ok"] for y in d["results"]) and not d["guards"] and not d.get("failed")
            s["repair"] = d["layer"] if d.get("counts") and not d["ok"] else None if d["ok"] or only_unseen else s["repair"]
            if not d["ok"] and d.get("counts"):
                fail(d["layer"])
        elif t == "verdict":
            for v in d["verdicts"]:
                if v.get("doubt"):  # the verifier sees a fault where a command sees none; it stays until he or another one takes it back
                    s["doubts"].pop(v["criterion"], None)
                    if not v["pass"]:
                        s["doubts"][v["criterion"]] = {**v, "layer": d["layer"], "by": d["by"]}
                    elif v.get("overrules"):
                        s["overruled"].append(v)
                    continue
                s["verdicts"][v["criterion"]] = {**v, "layer": d["layer"], "by": d["by"]}
                s["last_failed"].pop(v["criterion"], None)
                if not v["pass"]:
                    s["last_failed"][v["criterion"]] = {**v, "layer": d["layer"]}
                elif v.get("overrules"):
                    s["overruled"].append(v)
            if any(not v["pass"] for v in d["verdicts"]):
                bad = {v["criterion"]: s["verdicts"][v["criterion"]] for v in d["verdicts"] if not v["pass"] and not v.get("doubt")}
                s["failed_verdicts"] += [*bad.values(), *(v for v in d["verdicts"] if not v["pass"] and v.get("doubt"))]
                fail(d["layer"])
                forget(d["layer"])
                s["verdicts"].update(bad)
                s["repair"] = d["layer"]
        elif t == "close":
            s["closed"][d["layer"]] = {"how": "checked"}
            s["reached"] |= {d["layer"], current(s)}
        elif t == "reopen":
            if d.get("counts"):
                fail(d["layer"])
            forget(d["layer"])
            s["reopened"].append(d)
            if not d.get("stale"):  # otherwise only a verdict is out of date
                s["repair"] = d["layer"]
            else:
                s["stale"] = d["layer"]
        elif t == "diagnose":
            s["analyses"].setdefault(d["layer"], []).append(d)
            s["rounds"][d["layer"]] = s["swings"] = 0
            s["diagnose"] = None
            s["last_failed"] = {k: v for k, v in s["last_failed"].items() if v["layer"] != d["layer"]}
            rest(d["layer"])
            forget(d["layer_at_fault"])
            s["repair"] = d["layer_at_fault"]
        elif t == "decide":
            s["decisions"].append(d)
            if not s["locked"] and d.get("choice") == "retry":
                s["critic_rounds"] = 0  # the user asked for another review cycle
            lid = s["escalated"] or d.get("layer")
            s["escalated"] = None
            s["swings"] = 0
            if lid:
                s["rounds"].pop(lid, None)
                s["analyses"].pop(lid, None)
                rest(lid)
            if d.get("unreviewed"):
                s["unreviewed_ok"] = d["quote"]
            elif d["choice"] == "stop":
                s["stopped"] = d
            elif lid and d["choice"] == "accept":
                s["closed"][lid] = {"how": "accepted by user", "quote": d["quote"]}
                s["reached"] |= {lid, current(s)}
        elif t == "task_start":
            old = x or {"fails": 0, "handovers": []}
            s["tasks"][d["task"]] = {**old, "layer": d["layer"], "state": "running", "started": e["n"], "base": d["base"], "since": e["n"],
                                     "conflicts": {}, "brought": {}}
        elif t == "task_sync" and x:
            x.update(base=d["base"], since=e["n"], brought=d.get("brought", {}), conflicts={**x.get("conflicts", {}), **d.get("conflicts", {})})
        elif t == "alone":
            s["alone"] = d["why"]
        elif t == "synced":
            s["synced"].update(d["files"])
        elif t == "task_fail" and x:
            x["fails"] += 1
            x["why"] = d["problems"]
        elif t == "task_done" and x:
            x.update(took=d.get("took"), state="done", files=sorted({*x.get("files", []), *d["files"]}), weak=d.get("weak"), open=d.get("open", []),
                     alone=d.get("alone"), kept=x.get("kept", []) + ([d["kept"]] if d.get("kept") else []))
            s["broken"] = []
            s["retired"].pop(d["task"], None)  # its check counts until a later task has corrected it
            s["retired"].update({k: d["task"] for k in d.get("replaces", [])})
            s["repair"] = None
            s["merges"].append({"n": e["n"], "task": d["task"], "files": d["files"], "shared": d.get("shared", []),
                                "hashes": d.get("hashes", {})})
        elif t == "task_allow" and x:
            x["allowed"] = sorted({*x.get("allowed", []), *d["files"]})
        elif t == "task_again" and x:
            x.update(state="open", why=[d["why"]])
            s["broken"] = [k for k in s["broken"] if k != d["task"]]
            s["done"] = None
        elif t == "task_handover" and x:
            x["handovers"].append(d["note"])
            x["left"] = True
        elif t == "task_taken" and x:
            x["left"] = False
        elif t == "tell":
            s["broken"] += [k for k in d.get("broken", []) if k not in s["broken"]]
            s["msgs"].append({**d, "n": len(s["msgs"]) + 1, "replies": {}})
        elif t == "reply":
            for n in d["n"] if isinstance(d["n"], list) else [d["n"]]:
                s["msgs"][n - 1]["replies"][d["from"]] = d["text"]
        elif t == "asked" and d["role"] == "worker":
            s["worker_done"] = True
        elif t == "note":
            s["notes"].append(d["text"])
        elif t == "pause":
            s["paused"] = d["waiting_for"]
        elif t == "finish":
            s["done"] = d
    # a plan that keeps failing critic review is stopped the same way as a layer that keeps failing
    s["critic_stalled"] = bool(not s["locked"] and not s["stopped"] and (s["critic"] or {}).get("open")
                               and s["critic_rounds"] >= MAX_ROUNDS * MAX_ANALYSES)
    # a task that failed too often calls for the search as soon as nothing else is being searched
    cur = current(s)
    if s["locked"] and not s["diagnose"] and not s["escalated"] and any(
            x["layer"] == cur and x["state"] in ("running", "open") and x["fails"] >= MAX_ROUNDS for x in s["tasks"].values()):
        s["escalated" if len(s["analyses"].get(cur, [])) >= MAX_ANALYSES else "diagnose"] = cur
    return s


def rules_of(c):
    """The kind decides what is compulsory; a contract can add rules."""
    base = set(KINDS.get(c.get("kind"), []))
    if c.get("size") == "small":
        base &= {"sources"}  # the small lane drops the rest, unless the contract asks for it
    return base | set(c.get("rules", []))


def layers_of(c):
    ls = c.get("layers") if isinstance(c, dict) else None
    return [x for x in ls if isinstance(x, dict) and isinstance(x.get("id"), str)] if isinstance(ls, list) else []


def tasks_of(x):
    ts = x.get("tasks") if isinstance(x, dict) else None
    return ts if isinstance(ts, list) else []


def replaced(ts):
    """Tasks whose result a later task may correct: once that one is done, its check counts instead."""
    return {n for t in ts for n in t.get("replaces", [])}


def plain(p):
    p = p.replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p


def writes_of(t, s=None):
    """Everything a task may change: its own files, files it shares with others, and what the lead allowed later."""
    more = s["tasks"].get(t["id"], {}).get("allowed", []) if s else []
    return t.get("writes", []) + t.get("shares", []) + more


def touch_of(x, s=None):
    return x.get("touch", []) + [p for t in tasks_of(x) for p in writes_of(t, s)]


def state(root):
    if not root:
        raise Stop(["no .bones folder here"], "bones.py init --request \"the user's own words\" --kind general|code|research")
    log = load_log(root)
    if not log:
        raise Stop(["the log is empty"], "bones.py init --request \"the user's own words\" --kind general|code|research")
    s = replay(log)
    for tid, x in s["tasks"].items():
        if x["state"] == "running" and not os.path.isdir(W(root, tid)):
            x["state"] = "open"  # its copy is gone (git clean, another machine): start again
    return s


def load(root):
    s = state(root)
    c = read_json(P(root, "contract.json"), "contract")
    if not isinstance(c, dict):
        raise Stop(["contract must be a JSON object"], "fix .bones/contract.json")
    s["facts"] = facts_criterion(c)
    NOBODY_ELSE.clear()
    if s["alone"]:
        NOBODY_ELSE.add(root)
    s["look_first"] = "conflicts" in rules_of(c) and not os.path.isfile(P(root, "conflicts.json"))
    return s, c


def facts_criterion(c):
    """The last question for the verifier also covers the facts: do the sources say what the claims say?"""
    if "sources" not in rules_of(c):
        return None
    ids = [k.get("id") for x in layers_of(c) for k in x.get("criteria") or [] if isinstance(k, dict) and k.get("judge")]
    return ids[-1] if ids else None


def seen_by(root, s, k, man):
    """What a verdict rests on: the files it watches, and for the facts also the claims."""
    h = watch_hash(man, k["watch"])
    return digest([h, all_claims(root)]) if k["id"] == s.get("facts") else h


def current(s):
    return next((x for x in s["order"] if x not in s["closed"]), None)


def attempts(s, layer):
    """Where a layer stands in the cycle 3 attempts -> wider search -> 3 repairs (three times) -> user."""
    n = len(s["analyses"].get(layer, []))
    what = f"repair after search {n}/{MAX_ANALYSES}" if n else "first attempts"
    return f"{what}: {s['rounds'].get(layer, 0)}/{MAX_ROUNDS} used"


def via(role):
    """The next command for a role: `ask` if the user gave it its own command, otherwise the brief to pass on."""
    if NOBODY_ELSE:
        return (f"no fresh context can be had, so do it yourself, honestly and as a separate step: bones.py brief {role}, "
                f"save the JSON, bones.py {dict(critic='critic', verifier='verdict', diagnose='diagnose')[role]} FILE")
    try:
        r = role_entry(role)
    except Stop:
        r = None
    if r and r.get("command"):
        return f"bones.py ask {role}" + (' --say "your own view of the cause"' if role == "diagnose" else "")
    return {"critic": "bones.py brief critic -> give it to a fresh reviewer -> bones.py critic FILE",
            "verifier": "bones.py brief verifier -> give it to a fresh context -> bones.py verdict FILE",
            "diagnose": "bones.py brief diagnose -> worker and critic search the wider context together -> "
                        "bones.py diagnose FILE"}[role]


def outer_task(root):
    """(root of the larger project, task id) if this bones-first task runs in the copy of a task."""
    parts = os.path.abspath(root).split(os.sep)
    if len(parts) > 3 and parts[-3:-1] == [DIR, "work"] and os.path.isfile(P(os.sep.join(parts[:-3]), "log.jsonl")):
        return os.sep.join(parts[:-3]), parts[-1]
    return None


def for_the_user(root, nxt):
    """Inside a task there is no user: the outer lead has to ask him."""
    out = root and outer_task(root)
    return nxt if not out else (f"{me(out[0])} tell {out[1]} blocked \"what was tried and what has to be decided\", then "
                                f"{me(out[0])} inbox {out[1]} --wait 600; with the answer: {nxt}")


def stuck(s):
    """What to do after a failure: go on, search wider, or ask the user."""
    if s["escalated"]:
        return ("show the user what was tried, then bones.py decide --choice retry|accept|stop --quote "
                "\"their words\"")
    if s.get("critic_stalled"):
        return ("show the user the findings and what was tried, then bones.py decide --choice retry|stop "
                "--quote \"their words\"")
    if s["diagnose"]:
        return "stop repairing. " + via("diagnose")
    return None


def require_locked(s, c, diagnosing=False):
    if s["stopped"]:
        raise Stop(["the user stopped this task"], "bones.py archive, then init a new task", user=True)
    if s["locked"] and digest(c) != s["locked"]:
        raise Stop(["contract.json was changed after the lock"],
                   "restore .bones/contract.locked.json, or bones.py amend --reason \"why the goal posts move\"")
    if not s["locked"]:
        raise Stop(["the contract is not locked"], plan_next(s, c))
    if s["escalated"]:
        raise Stop([f"layer {s['escalated']}: {MAX_ANALYSES} searches and {MAX_ANALYSES * MAX_ROUNDS} repairs did not "
                    "solve it"], stuck(s), user=True)
    if s["diagnose"] and not diagnosing:
        raise Stop([f"finished layers broke again {s['swings']} times: the layers undo each other's work, or two criteria "
                    "contradict each other" if s["swings"] >= MAX_ROUNDS else
                    f"layer {s['diagnose']} failed {MAX_ROUNDS} times: the cause is probably not where you are looking"],
                   stuck(s))


def plan_next(s, c):
    if s.get("critic_stalled"):
        return stuck(s)
    if contract_problems(c, s["request"]):
        return "fill in .bones/contract.json, then bones.py status"
    if (c.get("size") != "small" or s["amends"]) and (s["critic"] or {}).get("contract") != digest(c):
        if s.get("look_first"):  # what it finds may change the plan: better before the critic than after him
            return (f"look for conflicts with what already exists and write .bones/conflicts.json ({', '.join(CONFLICT_AREAS)}: "
                    "references/contract.md), then bones.py status")
        return via("critic")
    if (s["critic"] or {}).get("open"):
        return "solve the critic's open findings in .bones/contract.json, then have it reviewed again"
    return "bones.py lock"


# ------------------------------------------------------------------ contract
def text(v, n):
    return isinstance(v, str) and len(v.strip()) >= n and not v.strip().startswith("TODO")


def str_list(v):
    return isinstance(v, list) and all(isinstance(x, str) and x.strip() for x in v)


def sharpened_problems(c, request):
    """The rough request was understood and made deeper (not bigger) before the plan was written."""
    x = c.get("sharpened")
    if not isinstance(x, dict):
        return ["sharpened: first say what the user really wants (references/request.md)"]
    e = []
    if not text(x.get("understood"), 40):
        e.append("sharpened.understood: in your own words, what the user wants and which problem that solves")
    elif request and " ".join(x["understood"].lower().split()) in " ".join(request.lower().split()):
        e.append("sharpened.understood: that is a copy of the request, not your understanding of it")
    if not str_list(x.get("professional")) or not distinct(x["professional"], 2):
        e.append("sharpened.professional: at least two things an expert would do here that the request does not mention")
    if not str_list(x.get("raw_material")) or not x["raw_material"] or not all(text(y, 1) for y in x["raw_material"]):
        e.append("sharpened.raw_material: what an expert would start from (files, data, sources), not a summary of it")
    if not text(x.get("outside_check"), 20):
        e.append("sharpened.outside_check: what, apart from you and the user, would show that the result is right")
    if not str_list(x.get("proposals", [])):
        e.append("sharpened.proposals: ideas that go beyond the request, as a list of texts (they are not carried out)")
    return e


def check_problems(k, cid):
    """What every command that serves as proof has to fulfil, in a criterion or on a card."""
    e = []
    if not text(k.get("check"), 2) or never_fails(k["check"]):
        e.append(f"{cid}: check must be a real command that can fail")
        if not isinstance(k.get("check"), str):
            return e
    if "expect" in k and not isinstance(k["expect"], str):
        e.append(f"{cid}: expect must be a text")
    elif not re.search(r"\|\s*(diff|cmp)\s[^|;&]*$", k["check"]) and re.search(r"(?<!\|)\|(?!\|)", re.sub(r"'[^']*'|\"[^\"]*\"|\$\([^()]*\)|`[^`]*`", "", k["check"])) and not k.get("expect"):
        e.append(f"{cid}: in a pipe only the last command counts - add expect, or drop the pipe")
    to = k.get("timeout", 900)
    if isinstance(to, bool) or not isinstance(to, (int, float)) or not 0 < to <= 86400:
        e.append(f"{cid}: timeout must be a number from 1 to 86400 seconds")
    if k.get("must_fail") and not text(k.get("expect"), 2):
        e.append(f"{cid}: must_fail needs expect - the text that proves it failed for the right reason")
    return e


CARD = {"id", "goal", "needs", "reads", "writes", "gives", "assumes", "uses", "check", "expect", "must_fail", "timeout",
        "own_lead", "replaces", "shares", "why_waits", "name", "note"}
RESERVED = {"lead", "all", "con", "prn", "aux", "nul", *(f"{x}{i}" for x in ("com", "lpt") for i in range(1, 10))}


def task_problems(x, seen):
    """The cards of one layer: complete, without cycles, and tasks that may run together never collide."""
    ts, e, lid = x.get("tasks"), [], x.get("id")
    if not isinstance(ts, list) or not all(isinstance(t, dict) for t in ts):
        return [f"{lid}: tasks must be a list of cards"]
    if len(ts) < 2:
        return [f"{lid}: one task is no split; drop tasks or cut the layer into at least two"]
    for t in ts:
        tid = t.get("id")
        if not isinstance(tid, str) or not re.match(r"^[A-Za-z][A-Za-z0-9_-]{0,39}$", tid) or tid.lower() in seen | RESERVED:
            e.append(f"{lid}: every task needs a unique id such as T1 (got {tid!r})")
            continue
        seen.add(tid.lower())
        if set(t) - CARD:
            e.append(f"{tid}: unknown field {', '.join(sorted(set(t) - CARD))} (known: {', '.join(sorted(CARD))})")
        if not text(t.get("goal"), 15):
            e.append(f"{tid}: goal: what is true when this task is done, in at least 15 characters")
        for k in ("reads", "writes", "needs", "uses", "assumes", "replaces", "shares"):
            if not str_list(t.get(k, [])):
                e.append(f"{tid}: {k} must be a list of texts")
        if not t.get("writes") and not t.get("shares"):
            e.append(f"{tid}: writes: the files only this task changes")
        elif str_list(t.get("writes", [])) and str_list(t.get("shares", [])):
            e += [f"{tid}: shares {p!r}: name single files, no patterns or folders" for p in t.get("shares", [])
                  if re.search(r"[*?]|[/\\]$", p)]
            e += [f"{tid}: shares {p!r}: write it as {plain(p)!r}" for p in t.get("shares", []) if p != plain(p)]
            e += [f"{tid}: {p!r} is in writes and in shares: a file others change too belongs only in shares"
                  for p in t.get("shares", []) if matches(p, t.get("writes", []))]
            e += [f"{tid}: {p!r} lies in a folder that is never handed in ({', '.join(sorted(SKIP_DIRS & set(plain(p).split('/'))))})"
                  for p in writes_of(t) if SKIP_DIRS & set(plain(p).split("/"))]
            e += [f"{tid}: pattern {p!r} matches everything" for p in t.get("writes", []) if matches_everything(p)]
            e += [f"{tid}: {p!r} is not a path inside the project" for p in writes_of(t)
                  if re.match(r"([A-Za-z]:|[/\\~])", p) or ".." in re.split(r"[/\\]", p)]
        if "reads" not in t:
            e.append(f"{tid}: reads: the files it has to understand (an empty list if there are none)")
        if not text(t.get("gives"), 10):
            e.append(f"{tid}: gives: what the others get from it, exactly enough to rely on (names, format, units)")
        if not t.get("assumes"):
            e.append(f"{tid}: assumes: what it takes for granted (formats, units, names, empty cases)")
        e += check_problems(t, tid)
        if re.search(r"(^|[\s\"'=])(\./|\.\\)?\.bones[/\\]", str(t.get("check"))):
            e.append(f"{tid}: check uses a file in {DIR}/, which the worker's own copy does not have: "
                     "put it into a normal project folder and name that in prepared")
        if t.get("needs") and not text(t.get("why_waits"), 20):
            e.append(f"{tid}: why_waits: which result of {', '.join(map(str, t['needs']))} does it use? If they only change "
                     "the same large file in different places, drop needs and name that file in shares of each")
        if not isinstance(t.get("own_lead", False), bool):
            e.append(f"{tid}: own_lead: true or false")
    if e:
        return e
    ids = {t["id"] for t in ts}
    e += [f"{t['id']}: needs unknown task {n}" for t in ts for n in t.get("needs", []) if n not in ids]
    e += [f"{t['id']}: replaces {n}, so {n} has to be in needs" for t in ts for n in t.get("replaces", [])
          if n not in t.get("needs", [])]
    if e:
        return e
    try:
        return taskgraph.collisions(ts)
    except ValueError as cycle:
        return [f"{lid}: these tasks wait for each other in a circle: {cycle}"]


def user_limit():
    """How much one agent may have to hold. Only the user raises it: bones.py roles --context N."""
    with contextlib.suppress(OSError, ValueError), open(roles_file(), encoding="utf-8") as fh:
        v = json.load(fh)
        v = v.get("context") if isinstance(v, dict) else None
        if isinstance(v, int) and not isinstance(v, bool) and v > 0:
            return v
    return CONTEXT_LIMIT


def user_skips():
    """Topics the user never wants to hear about unless he asks: bones.py roles --skip "TOPIC" ..."""
    with contextlib.suppress(OSError, ValueError), open(roles_file(), encoding="utf-8") as fh:
        v = json.load(fh)
        v = v.get("skip_topics") if isinstance(v, dict) else None
        if str_list(v):
            return v
    return []


def size_of(root, patterns, man=None, in_full=()):
    """Rough number of tokens an agent needs that has to read and work on these files."""
    n = 0
    for f in man if man is not None else manifest(root):
        if matches(f, patterns):
            with contextlib.suppress(OSError):
                n += min(os.path.getsize(os.path.join(root, f)), BIG_FILE if matches(f, in_full) else SEARCHED)
    return int(2000 + n / 4 * READ_FACTOR)


def size_problems(root, c):
    """Work that does not fit into one agent has to be cut."""
    if c.get("size") == "small":
        return []
    top = user_limit()
    lim, man, e, full = c.get("context_limit", top), manifest(root, c.get("ignore", [])), [], c.get("read_fully", [])
    if lim > top:
        return [f"context_limit {lim:,} is more than one agent may need ({top:,}): cut the work instead. Only the user can "
                "raise it"]
    for x in layers_of(c):
        for t in tasks_of(x):
            n = size_of(root, t["reads"] + writes_of(t), man, full)
            e += [f"{t['id']}: {p} is a folder: write {p}/" for p in writes_of(t) + t["reads"]
                  if not p.endswith("/") and os.path.isdir(os.path.join(root, p))]
            if n > lim and not t.get("own_lead"):
                e.append(f"{t['id']}: about {n:,} tokens for one agent, the limit is {lim:,}: name the files it really needs "
                         "instead of whole folders, cut it, or set own_lead (its agent then splits it again)")
        if not tasks_of(x) and x.get("touch"):
            n = size_of(root, x["touch"], man, full)
            if n > lim:
                e.append(f"{x['id']}: about {n:,} tokens for one agent, the limit is {lim:,}: cut it into tasks, or "
                         "name in touch only the files it really changes")
    return e


def contract_problems(c, request=None):
    e = []
    if not isinstance(c, dict):
        return ["contract must be a JSON object"]
    if not text(c.get("goal"), 15):
        e.append("goal: say in one sentence what will be true when this is done")
    if not isinstance(c.get("kind"), str) or c["kind"] not in KINDS:
        e.append(f"kind: one of {', '.join(KINDS)}")
    small = c.get("size") == "small"
    if c.get("size") not in ("small", "standard"):
        e.append("size: small or standard")
    if not isinstance(c.get("allow_self_review", False), bool):
        e.append("allow_self_review: true or false")
    for k in ("in_scope", "ignore", "prepared", "rules", "read_fully", "skip_topics", "out_of_scope"):
        if not str_list(c.get(k, [])):
            e.append(f"{k}: must be a list of texts")
            return e
    unknown = [r for r in c.get("rules", []) if r not in RULES]
    if unknown:
        e.append(f"rules: unknown {unknown}, use {', '.join(RULES)}")
    if not c.get("in_scope"):
        e.append("in_scope: list the file patterns this task may change, e.g. [\"src/**\", \"tests/**\"]")
    ls = c.get("layers")
    touch = [p for x in layers_of(c) for p in (x.get("touch") if str_list(x.get("touch")) else [])]
    for p in c.get("in_scope", []) + c.get("ignore", []) + c.get("prepared", []) + touch:
        if p.strip().startswith("TODO"):
            e.append("in_scope: replace the TODO with real file patterns")
        elif matches_everything(p):
            e.append(f"pattern {p!r} matches everything: that is not a scope")
    if not small:
        e += sharpened_problems(c, request)
    for k, top in (("context_limit", 10_000_000), ("max_parallel", 1000)):
        v = c.get(k, 1000)
        if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= top:
            e.append(f"{k}: a whole number from 1 to {top}")
    share = c.get("max_unverified_share", 0.2)
    if isinstance(share, bool) or not isinstance(share, (int, float)) or not 0 <= share <= 1:
        e.append("max_unverified_share: a number from 0 to 1")
    qs = c.get("questions", [])
    if not isinstance(qs, list) or not all(isinstance(q, dict) for q in qs):
        return e + ["questions: must be a list of objects"]
    for q in qs:
        st = q.get("status")
        if not text(q.get("q"), 5):
            e.append("questions: every entry needs q, the question itself")
        if st not in ("open", "answered", "assumed"):
            e.append(f"question {q.get('q')!r}: status must be open, answered or assumed")
        elif st == "open":
            e.append(f"question still open: {q.get('q')!r} - ask the user if the answer changes the result, "
                     "otherwise write an assumption")
        elif not text(q.get("answer"), 2):
            e.append(f"question {q.get('q')!r}: write the answer or the assumption")
        elif q.get("blocking") and st == "assumed":
            e.append(f"question {q.get('q')!r}: a blocking question needs the user's answer, not an assumption")
    if not isinstance(ls, list) or not ls or not all(isinstance(x, dict) for x in ls):
        return e + ["layers: a list of layers, the big picture first"]
    if small and len(ls) != 1:
        e.append("size small has exactly one layer; use standard for more")
    if not small and len(ls) < 2:
        e.append("size standard needs at least two layers: the whole first, details later")
    whole = [str(x.get("id")) for x in ls[1:] if not tasks_of(x)]
    if not small and whole and not text(c.get("why_no_split"), 25):
        e.append(f"why_no_split: {', '.join(whole)} has no tasks. Look for parts that do not wait for each other and give them cards "
                 "(references/split.md), or say why one agent has to do it all")
    ids, crit, scales, negatives, task_ids = set(), set(), [], 0, set()
    for i, x in enumerate(ls):
        lid = x.get("id")
        if not isinstance(lid, str) or not re.match(r"^[A-Za-z0-9_-]+$", lid) or lid in ids:
            e.append(f"layer {i + 1}: needs a unique id such as L{i + 1}")
            continue
        ids.add(lid)
        if not text(x.get("name"), 3):
            e.append(f"{lid}: name is missing")
        if isinstance(x.get("scale"), bool) or x.get("scale") not in (1, 2, 3, 4, 5):
            e.append(f"{lid}: scale must be 1 (the whole) to 5 (finest detail)")
        else:
            scales.append(x["scale"])
        if not str_list(x.get("touch", [])):
            e.append(f"{lid}: touch must be a list of file patterns")
            return e
        if "tasks" in x:
            if i == 0:
                e.append(f"{lid}: the first layer is one piece of work: it settles what the tasks rely on")
            e += task_problems(x, task_ids)
        cs = x.get("criteria")
        if not isinstance(cs, list) or not cs or not all(isinstance(k, dict) for k in cs):
            e.append(f"{lid}: needs at least one criterion")
            continue
        for k in cs:
            cid = k.get("id")
            if not isinstance(cid, str) or not cid.strip() or cid in crit:
                e.append(f"{lid}: every criterion needs a unique id (got {cid!r})")
                continue
            crit.add(cid)
            if not text(k.get("text"), 12):
                e.append(f"{cid}: say what must be true, measurable or visible")
            elif VAGUE.search(k["text"]):
                e.append(f"{cid}: '{VAGUE.search(k['text']).group(0)}' cannot be checked - name the number, file or "
                         "thing one would see")
            if bool(k.get("check")) == bool(k.get("judge")):
                e.append(f"{cid}: needs exactly one of check (a command) or judge (a question for the verifier)")
            elif k.get("check"):
                e += check_problems(k, cid)
                negatives += bool(k.get("must_fail"))
            else:
                if not text(k["judge"], 12):
                    e.append(f"{cid}: judge must be a question a stranger can answer by looking")
                if not str_list(k.get("watch")) or not k.get("watch"):
                    e.append(f"{cid}: watch lists the files whose change makes this verdict out of date")
                if k.get("recheck", "now") not in ("now", "at_finish"):
                    e.append(f"{cid}: recheck must be now or at_finish")
    if not e:
        for x, y in zip(ls[1:], ls[2:]):  # noqa: B905 - pairs of neighbours; everything rests on the first layer
            made = x.get("touch", []) + [p for t in tasks_of(x) for p in writes_of(t)]
            e += [f"{t['id']}: it reads nothing that {x['id']} makes, so why does it wait for that layer? Give it a card in "
                  f"{x['id']}, or say in why_waits which result it uses" for t in tasks_of(y)
                  if made and not t.get("needs") and not text(t.get("why_waits"), 20) and not taskgraph.shared(made, t["reads"])]
    if scales and len(scales) == len(ls):
        if scales[0] != 1:
            e.append("the first layer must have scale 1: start with the whole")
        if scales != sorted(scales):
            e.append(f"layers go from detail back to the big picture (scales {scales}); order them 1 -> 5")
        if not small and scales[-1] == 1:
            e.append("all layers have scale 1: give later, finer layers a higher scale")
    if "sources" in rules_of(c) and not small and not facts_criterion(c):
        e.append("facts need a reader: at least one criterion with judge and watch, best in the last layer. Its verifier also "
                 "compares the claims with their sources, which no command can do")
    if "must_fail" in rules_of(c) and not negatives and not any(tasks_of(x) for x in ls):  # of a task the script tests it itself
        e.append("at least one must_fail check is needed: prove that a wrong result is caught")
    return e


def conflict_problems(root):
    data = read_json(P(root, "conflicts.json"), "conflict check")
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list) or not all(isinstance(x, dict) for x in items):
        return ["conflicts.json: needs {\"items\": [...]}"]
    e = [f"conflicts.json: '{a}' was not checked ({why})" for a, why in CONFLICT_AREAS.items()
         if a not in [x.get("area") for x in items]]
    for x in items:
        a, r = x.get("area"), x.get("result")
        if r not in ("clear", "conflict", "n/a"):
            e.append(f"conflict {a}: result must be clear, conflict or n/a")
        if r == "n/a" and text(x.get("evidence"), 3):
            continue
        if not text(x.get("evidence"), 8):
            e.append(f"conflict {a}: evidence is missing (path:line, or the command you ran and what it printed)")
        else:
            e += [f"conflict {a}: {m}" for m in bad_refs(root, x["evidence"])]
        if r == "conflict" and not text(x.get("resolution"), 10):
            e.append(f"conflict {a}: report it and write how it will be resolved before starting")
    return e


REF = re.compile(r"([^\s:]*[^\s:(\[]):(\d+)\b")
KNOWN = {"py", "js", "ts", "tsx", "jsx", "json", "md", "txt", "csv", "yml", "yaml", "toml", "ini", "cfg", "html", "css",
         "java", "c", "h", "cpp", "cs", "go", "rs", "rb", "php", "sh", "sql", "xml", "tex", "ps1", "kt", "swift"}


def ref_problem(root, path, line):
    full = os.path.join(root, path)
    if not os.path.isfile(full):
        return f"{path} does not exist"
    with open(full, "rb") as fh:
        n = fh.read().count(b"\n") + 1
    return None if 1 <= int(line) <= n else f"{path} has {n} lines, not {line}"


def bad_refs(root, s):
    """Free text: complain only about what clearly names a file."""
    s, out = re.sub(r"\w+://\S+", " ", s), []
    for m in REF.finditer(s):
        path, line = m.group(1).strip("`'\""), m.group(2)
        words = s[:m.start(2) - 1].split(" ")  # a file name may contain spaces
        cands = [" ".join(words[-k:]).strip("`'\"(") for k in range(1, min(len(words), 6) + 1)]
        hit = next((x for x in cands if x and os.path.isfile(os.path.join(root, x))), None)
        if hit:
            bad = ref_problem(root, hit, line)
            out += [bad] if bad else []
        elif "." in path and path.rsplit(".", 1)[-1].lower() in KNOWN or \
                "/" in path and path.split("/")[0] and os.path.isdir(os.path.join(root, path.split("/")[0])):
            out.append(f"{path} does not exist")
    return out


def bad_source(root, src):
    if re.match(r"https?://[^\s/]+\.[^\s/]+", src):
        return None
    m = re.match(r"^(.+?):(\d+)(?:-\d+)?$", src.strip())
    return ref_problem(root, m.group(1), m.group(2)) if m else "'sourced' needs a URL or path:line"


# ------------------------------------------------------------------ claims and reading coverage
CLAIM_FORM = """{"claims": [
  {"claim": "the fact as you use it", "status": "sourced", "source": "https://... or path/to/file:12", "round": 1},
  {"claim": "a conclusion of yours", "status": "inference", "basis": "what it follows from"},
  {"claim": "something you could not confirm", "status": "unverified"}]}"""


def claims_in(path):
    data = read_json(path, "claims")
    items = data.get("claims") if isinstance(data, dict) else None
    if not isinstance(items, list) or not all(isinstance(x, dict) for x in items):
        raise Stop([f"{path}: needs {{\"claims\": [...]}}"], "references/contract.md shows the fields")
    return items


def all_claims(root):
    """The lead's own list and what each task handed in."""
    parts = [P(root, "claims.json")] if os.path.isfile(P(root, "claims.json")) else []
    if os.path.isdir(P(root, "claims")):
        ids = {"lead"}
        for f in ("contract.json", "contract.locked.json"):
            with contextlib.suppress(OSError, ValueError, TypeError, KeyError), open(P(root, f), encoding="utf-8") as fh:
                ids |= {t["id"] for x in layers_of(json.load(fh)) for t in tasks_of(x)}
        parts += [P(root, "claims", f) for f in sorted(os.listdir(P(root, "claims"))) if f.endswith(".json") and f[:-5] in ids]
    return [{**x, "from": os.path.basename(f)[:-5] if os.path.dirname(f).endswith("claims") else "lead"} for f in parts for x in claims_in(f)]


def claims_report(root, c, items=None, also=None):
    """`also`: the copy of a running task, where files may already exist that the project does not have yet."""
    items = all_claims(root) if items is None else items
    if not items:
        return [f"{P(root, 'claims.json')}: needs {{\"claims\": [...]}} with at least one claim (references/contract.md)"], {}
    e, bad, unv, by_round = [], 0, [], {}
    for i, x in enumerate(items):
        n, st = f"claim {i + 1}" + (f" ({x['from']}: {str(x.get('claim'))[:60]!r})" if x.get("from") else ""), x.get("status")
        if not text(x.get("claim"), 10):
            e.append(f"{n}: text is missing")
        rnd = x.get("round", 1)
        if isinstance(rnd, bool) or not isinstance(rnd, int) or rnd < 1:
            e.append(f"{n}: round must be 1, 2, 3...")
            rnd = 1
        src = x.get("source") if isinstance(x.get("source"), str) else ""
        if st == "sourced":
            m = (bad_source(also, src) if also else True) and bad_source(root, src)
            if f"{DIR}/work/" in src.replace("\\", "/"):
                m = f"{src} lies in a copy that will be gone: name the file as it is called in the project"
            if m:
                e.append(f"{n}: {m}")
                bad += 1
            else:
                by_round.setdefault(rnd, set()).add(src.strip())
        elif st == "inference":
            if not text(x.get("basis"), 10):
                e.append(f"{n}: 'inference' needs basis - what it follows from")
                bad += 1
        elif st == "unverified":
            unv.append(x.get("claim"))
        else:
            e.append(f"{n}: status must be sourced, inference or unverified")
            bad += 1
    seen = set()
    for r in sorted({x.get("round", 1) for x in items if isinstance(x.get("round", 1), int)}):
        if r > 1 and not by_round.get(r, set()) - seen:
            e.append(f"research round {r} brought no new source: a deeper pass must look somewhere new")
        seen |= by_round.get(r, set())
    share = len(unv) / len(items)
    lim = c.get("max_unverified_share", 0.2)
    if share > lim:
        e.append(f"{share:.0%} of claims are unverified (limit {lim:.0%}): find sources or cut them")
    return e, {"claims": len(items), "unsupported": bad, "unverified": unv}


def coverage_report(root, c):
    files = c.get("read_fully", [])
    if not files:
        return []
    data = read_json(P(root, "coverage.json"), "reading log")
    e = []
    for f in files:
        full = inside(root, f)
        if not full or not os.path.isfile(full):
            e.append(f"{f}: file not found")
            continue
        rec = data.get(f) if isinstance(data, dict) else None
        if not isinstance(rec, dict) or not isinstance(rec.get("parts"), list):
            e.append(f"{f}: no reading log")
            continue
        if rec.get("hash") != file_hash(full):
            e.append(f"{f}: changed since it was read (hash now {file_hash(full)}) - read it again")
        with open(full, encoding="utf-8", errors="replace") as fh:
            lines = fh.read().split("\n")
        seen, notes = set(), {}
        for p in rec["parts"]:
            m = re.match(r"^(\d+)(?:-(\d+))?$", str(p.get("lines", ""))) if isinstance(p, dict) else None
            if not m:
                e.append(f"{f}: every part needs lines such as \"1-40\"")
                continue
            a, b = int(m.group(1)), int(m.group(2) or m.group(1))
            note = str(p.get("note", "")).strip()
            if a < 1 or b < a or b > len(lines):
                e.append(f"{f} {a}-{b}: outside the file (1-{len(lines)})")
                continue
            if b - a + 1 > 80:
                e.append(f"{f} {a}-{b}: a part covers at most 80 lines")
            if len(note) < 15:
                e.append(f"{f} {a}-{b}: note what these lines say")
            elif note.lower() in notes:
                e.append(f"{f} {a}-{b}: same note as {notes[note.lower()]}")
            notes[note.lower()] = f"{a}-{b}"
            seen.update(range(a, b + 1))
        miss = [i + 1 for i, t in enumerate(lines) if t.strip() and i + 1 not in seen]
        if miss:
            e.append(f"{f}: {len(miss)} lines not read, first at line {miss[0]}")
    return e


# ------------------------------------------------------------------ running checks
CHILDREN = set()
STOPPED = threading.Event()


def kill_tree(pid):
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True)
    else:
        with contextlib.suppress(OSError):
            os.killpg(pid, signal.SIGKILL)


def run_command(cmd, root, timeout, text_in=None, env=None, on_start=None):
    kw = {"start_new_session": True} if os.name != "nt" else {}
    full = dict(os.environ, BONES="1", PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1", **{k: v for k, v in (env or {}).items() if v is not None})
    for k in [k for k, v in (env or {}).items() if v is None]:
        full.pop(k, None)
    copies = f"{os.sep}{DIR}{os.sep}work{os.sep}"
    if copies in os.path.abspath(root) + os.sep:  # git in a copy must not reach the real project
        full["GIT_CEILING_DIRECTORIES"] = os.path.dirname(os.path.realpath(root))
    if STOPPED.is_set():
        return None, "stopped"
    p = subprocess.Popen(cmd, shell=True, cwd=root, stdin=subprocess.DEVNULL if text_in is None else subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=full, **kw)
    CHILDREN.add(p.pid)
    if on_start:
        on_start(p.pid)
    try:
        out, _ = p.communicate(None if text_in is None else text_in.encode("utf-8", "replace"), timeout=timeout)
        code = p.returncode
    except subprocess.TimeoutExpired:
        kill_tree(p.pid)
        try:
            out, _ = p.communicate(timeout=5)
        except subprocess.TimeoutExpired as x:  # a detached child still holds the pipe
            out = x.output or b""
            if os.name != "nt":  # there a reader thread would make close() wait for the child
                p.stdout.close()
        code = None
    finally:
        CHILDREN.discard(p.pid)
    return code, out.decode("utf-8", "replace")


NOISE = re.compile(r"\b(error|fail(ed|ure)?|exception|traceback|assert\w*|fatal|panic|warning|b[lł][aą]d)\b", re.I)


LAST_OUT = {}  # highest number of a stored output that this process has seen


def keep_output(root, cmd, code, out):
    """Full output goes to a file, a few telling lines go to the model (Cloudflare's code-mode idea)."""
    os.makedirs(P(root, "out"), exist_ok=True)
    n = LAST_OUT.get(root) or max([int(f[:-4]) for f in os.listdir(P(root, "out")) if re.match(r"^\d+\.txt$", f)] or [0])
    n += 1
    while True:
        try:
            with open(P(root, "out", f"{n}.txt"), "x", encoding="utf-8", newline="\n") as fh:
                fh.write(f"$ {cmd}\n[exit {code}]\n{out}")
            LAST_OUT[root] = n
            return n
        except FileExistsError:  # another task was faster
            n += 1


def digest_output(out, limit=12):
    lines = [x.rstrip()[:240] for x in out.splitlines() if x.strip()]
    if len(lines) <= limit:
        return lines
    tail = lines[-5:]
    hits = list(dict.fromkeys(x for x in lines[:-5] if NOISE.search(x)))[-(limit - 6):]
    return hits + [f"... {len(lines) - len(hits) - 5} more lines ..."] + tail


def show_output(n, out):
    for x in digest_output(out):
        print("  | " + x)
    if len(out.splitlines()) > 12:
        print(f"  full output: bones.py out {n} --grep WORD   or   --lines 1-40")


def program_missing(cmd, code):
    if code in MISSING_CMD:
        return True
    if os.name != "nt" or not code:
        return False
    m = re.match(r'^\s*(?:"([^"]+)"|(\S+))', cmd)  # cmd.exe answers 1, in the language of the system
    word = (m.group(1) or m.group(2)) if m else ""
    return word.lower() not in CMD_BUILTINS and not shutil.which(word)


def run_criterion(k, root, keep_in=None):
    code, out = run_command(k["check"], root, k.get("timeout", 900))
    kept = keep_output(keep_in or root, k["check"], code, out)
    exp = k.get("expect")
    if code is None:
        ok, why = False, f"timed out after {k.get('timeout', 900)} s"
    elif program_missing(k["check"], code):
        ok, why = False, "the command could not be run"
    elif k.get("must_fail") and code == 0:
        ok, why = False, "this had to fail but succeeded: the check cannot catch the problem"
    elif not k.get("must_fail") and code != 0:
        ok, why = False, f"exit code {code}"
    elif exp and exp not in out:
        ok, why = False, f"output does not contain {exp!r}"
    else:
        ok, why = True, "failed as it must" if k.get("must_fail") else "exit code 0"
    return {"criterion": k["id"], "ok": ok, "why": why, "out": kept, "tail": "\n".join(digest_output(out))[-900:]}


def guards(root, c, man, layer):
    """Files that were changed outside the scope, or that belong to a layer that is not open yet."""
    s = replay(load_log(root))
    synced = s["synced"]  # brought in from outside while this task ran inside a larger one
    ch = [f for f in changed(baseline(root, c), man) if f not in synced or synced[f] != man.get(f)]
    allowed = c["in_scope"] + [p for x in layers_of(c) for p in touch_of(x, s)]
    named = {p for x in layers_of(c) for p in x.get("touch", []) + [w for t in tasks_of(x) for w in writes_of(t)]}
    ready = s["prepared"]
    e = []
    for f in ch:
        if matches(f, c.get("prepared", [])) and f not in named:
            if ready.get(f) != man.get(f):
                e.append(f"{f} was prepared for the checks and changed after the lock: undo it, or amend")
        elif not matches(f, allowed):
            e.append(f"out of scope: {f} was changed")
    if c["size"] == "small" and len(ch) > SMALL_MAX_FILES:
        e.append(f"{len(ch)} files changed: too big for size small (limit {SMALL_MAX_FILES}) - amend to standard")
    return e + [f"out of order: {f} belongs to {later}, but {layer} is not finished"
                for f, later in too_early(root, c, man, layer)]


def too_early(root, c, man, layer):
    ls = layers_of(c)
    k = [x["id"] for x in ls].index(layer) if layer in [x["id"] for x in ls] else len(ls)
    s = replay(load_log(root))
    reached = s["reached"]  # going back must not forbid repairs in layers that were open before
    now = [p for i, x in enumerate(ls) if i <= k or x["id"] in reached for p in touch_of(x, s)]
    out = []
    for f in changed(read_json(P(root, "mark.json"), "layer snapshot"), man):
        later = next((x["id"] for x in ls[k + 1:] if matches(f, touch_of(x, s))), None)
        merged = next((m["hashes"].get(f, "unknown") for m in reversed(s["merges"]) if f in m["files"]), "unknown")
        if man.get(f) in (merged, s["synced"].get(f, "unknown")):
            continue  # handed in as a task that was moved to a later layer since then, or brought in by a sync
        if later and not matches(f, now):
            out.append((f, later))
    return out


def baseline(root, c):
    """The files as they were at init. The log knows its hash, so it cannot be replaced quietly."""
    base = read_json(P(root, "baseline.json"), "baseline")
    if digest(base) != replay(load_log(root))["baseline"]:
        raise Stop(["baseline.json was changed by hand"], "restore .bones/baseline.json from version control")
    return {k: v for k, v in base.items() if not matches(k, c.get("ignore", []))}


def layer_of(c, lid):
    return next(x for x in layers_of(c) if x["id"] == lid)


def waiting_for(s, who):
    return [m for m in s["msgs"] if who in m["to"] and who not in m["replies"]]


def asked(s, k):
    """Is this a question for the verifier? Also a criterion with a command, once he has seen a fault the command does not see."""
    return bool(k.get("judge") or k["id"] in s["doubts"])


def doubted(root, c, x, k, man):
    """What a doubt rests on: the files of the layer and the command that did not see the fault."""
    return digest([watch_hash(man, touch_of(x) or c["in_scope"]), k.get("check")])


def verdict_state(root, s, k, man):
    if k["id"] in s["doubts"]:
        c = read_json(P(root, "contract.locked.json"), "locked contract")
        x = next(x for x in layers_of(c) if any(y["id"] == k["id"] for y in x["criteria"]))
        return "failed" if s["doubts"][k["id"]]["watch"] == doubted(root, c, x, k, man) else "stale"
    v = s["verdicts"].get(k["id"])
    if not v:
        return "missing"
    if not v["pass"]:  # after a repair the question is open again
        return "failed" if v["watch"] == seen_by(root, s, k, man) else "stale"
    for path, h in v["evidence"].items():
        full = inside(root, path)
        if not full or not os.path.isfile(full) or file_hash(full) != h:
            return "stale"
    return "fresh" if v["watch"] == seen_by(root, s, k, man) else "stale"


def save_mark(root, c, working_on=None):
    """Remember the files as they are now. What was done too early stays marked as too early."""
    man = manifest(root, c.get("ignore", []))
    if working_on and os.path.isfile(P(root, "mark.json")):
        old = read_json(P(root, "mark.json"), "layer snapshot")
        for f, _ in too_early(root, c, man, working_on):
            man.pop(f, None)
            if f in old:
                man[f] = old[f]
    write_json(P(root, "mark.json"), man)


def run_together(cards, root):
    """Checks of finished tasks side by side. Only a pass counts: what fails here is run again alone, it may have been disturbed."""
    many = min(max(TOGETHER, os.cpu_count() or 1), 8, len(cards))
    if not many:
        return {}
    locks = {u: threading.Lock() for k in cards for u in k.get("uses", [])}

    def one(k):
        with contextlib.ExitStack() as held:
            for u in sorted(set(k.get("uses", []))):  # always in the same order, so that nobody waits in a circle
                held.enter_context(locks[u])
            return run_criterion(k, root)

    with concurrent.futures.ThreadPoolExecutor(many) as pool:
        got = dict(zip([k["id"] for k in cards], pool.map(one, cards)))  # noqa: B905 - same length
    return {k: v for k, v in got.items() if v["ok"]}


def evaluate(root, s, c, upto, final=False):
    """Run every command and look at every verdict of layers 1..upto."""
    ls = layers_of(c)
    ids = [x["id"] for x in ls]
    todo = ls[:ids.index(upto) + 1]
    need = []
    watched = [p for x in todo for k in x["criteria"] for p in k.get("watch", [])]
    for _ in range(2):  # a build may refresh a judged file once; writing it anew every time makes verdicts useless
        results, broken, lines = [], [], []
        before = manifest(root, c.get("ignore", []))
        for x in todo:
            if s["closed"].get(x["id"], {}).get("how") == "accepted by user":
                continue
            cards = [{**t, "text": t["goal"]} for t in tasks_of(x) if t["id"] not in replaced(tasks_of(x))]
            early = run_together(cards, root)
            for k in cards + x["criteria"]:
                if k.get("check"):
                    r = early.get(k["id"]) or run_criterion(k, root)
                    results.append(r)
                    lines.append(f"  {'ok  ' if r['ok'] else 'FAIL'} {k['id']}: {k['text']} ({r['why']})")
                    if not r["ok"]:
                        broken.append((x["id"], k["id"], r["why"]))
        man = manifest(root, c.get("ignore", []))
        dirty = [f"a check rewrites {f} on every run, but a verdict depends on it: let checks write somewhere else"
                 for f in changed(before, man) if matches(f, watched)]
        if not dirty:
            break
    print("\n".join(lines) or "  no commands to run")
    for x in todo:
        if s["closed"].get(x["id"], {}).get("how") == "accepted by user":
            continue
        for k in x["criteria"]:
            if asked(s, k):
                st = verdict_state(root, s, k, man)
                later = k.get("recheck") == "at_finish" and x["id"] in s["closed"] and not final
                if st == "stale" and later:
                    st = "to be confirmed at finish"
                elif st != "fresh":
                    need.append((x["id"], k["id"], st))
                print(f"  {'ok  ' if st in ('fresh', 'to be confirmed at finish') else 'WAIT'} {k['id']}: "
                      f"{k['text']} (verdict {st})")
    return results, broken, need, man, dirty


# ------------------------------------------------------------------ commands
def cmd_init(a, root):
    root = os.path.abspath(a.root or os.getcwd())
    if os.path.isfile(P(root, "log.jsonl")):
        raise Stop(["a task is already open here"], "bones.py status, or bones.py archive to put it away")
    if a.size != "small":
        try:
            chosen = {r: role_entry(r) for r in ROLES}
        except Stop as e:
            raise Stop(["the user has not chosen who plays which role yet"] + e.problems, ASK_ROLES, user=True)
        print("Roles: " + ", ".join(f"{r} = {x['name']}" for r, x in chosen.items()) +
              ". Tell the user; to change one: bones.py roles --set ROLE NAME [COMMAND]")
        request = a.request
        if a.request_file:
            try:
                with open(a.request_file, encoding="utf-8-sig") as fh:
                    request = fh.read()
            except (OSError, UnicodeDecodeError) as x:
                raise Stop([f"cannot read the request: {x}"], "bones.py init --request-file FILE") from None
        if not text(request, 5):
            raise Stop(["the user's request is missing"],
                       "bones.py init --request \"the user's own words, complete and unchanged\" (or --request-file FILE)")
        a.request = request
    os.makedirs(P(root, "evidence"), exist_ok=True)
    with open(P(root, ".gitignore"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("out/\nwork/\nversions/\n*.lock\nmerge.json\nspawn.json\nhook.json\n")
    small = a.size == "small"
    ladder = [("Result", "what is true when this is done")] if small else LADDER
    c = {"goal": a.goal or "TODO: one sentence, what is true when this is done", "kind": a.kind, "size": a.size, "rules": [],
         "in_scope": ["TODO: file patterns that may change"],
         "out_of_scope": [], "ignore": [], "read_fully": [], "skip_topics": user_skips(), "max_unverified_share": 0.2,
         "questions": [], "prepared": [],
         "layers": [{"id": f"L{i + 1}", "scale": min(i + 1, 5), "name": n, "touch": [],
                     "criteria": [{"id": f"L{i + 1}.1", "text": f"TODO: {hint}",
                                   "check": "TODO: a command, or use judge + watch"}]}
                    for i, (n, hint) in enumerate(ladder)]}
    if not small:
        c = {"sharpened": {"understood": "TODO", "professional": ["TODO"], "raw_material": ["TODO"],
                           "outside_check": "TODO", "proposals": []}, **c,
             "why_no_split": "TODO: which layers have no tasks, and why one agent does each of them; delete it if all have"}
    write_json(P(root, "contract.json"), c)
    base = manifest(root)
    write_json(P(root, "baseline.json"), base)
    record(root, "init", worker=a.worker, version=VERSION, baseline=digest(base), request=a.request)
    print(f"Created {P(root, 'contract.json')}")
    if not small:
        print("The request is kept word for word. First understand and sharpen it (references/request.md), then cut the "
              "work (references/split.md). Do both without being asked.")
    print("Replace every TODO. Drop layers you do not need, keep the order from big picture to detail.")
    print("NEXT: fill in .bones/contract.json, then bones.py status")


def not_independent(s, c, by):
    if s["alone"]:
        return not text(by, 2)
    same = str(by).strip().lower() == s["worker"].strip().lower()
    return not text(by, 2) or (same and not c.get("allow_self_review"))


def distinct(v, n):
    return str_list(v) and len({" ".join(x.lower().split()) for x in v if len(x.strip()) >= 8}) >= n


def cmd_critic(a, root):
    s, c = load(root)
    if s["locked"]:
        raise Stop(["the contract is already locked"], "bones.py status")
    if s.get("critic_stalled"):
        raise Stop([f"the contract has failed critic review {s['critic_rounds']} times: the user has to decide"],
                   stuck(s), user=True)
    p = contract_problems(c, s["request"]) or size_problems(root, c)
    if p:
        raise Stop(p, "fix .bones/contract.json first; the critic reviews a complete contract")
    r = read_json(a.file, "critic review")
    e = []
    if not isinstance(r, dict):
        raise Stop(["review must be a JSON object"], "bones.py brief critic")
    if r.get("contract") != digest(c):
        e.append(f"review is about another version of the contract (now {digest(c)})")
    if not_independent(s, c, r.get("by")):
        e.append("by: the reviewer must not be the worker")
    if not distinct(r.get("examined"), 3):
        e.append("examined: list at least three different assumptions and how each was tested")
    if not text(r.get("order_risk"), 20):
        e.append("order_risk: say in a whole sentence which later work would be wasted if an early layer is wrong")
    if c.get("size") != "small" and not text(r.get("against_request"), 20):
        e.append("against_request: say in a whole sentence what is missing or was added, compared with the user's own words; or that nothing is")
    side = {frozenset((x["id"], y["id"])) for z in layers_of(c) for x, y in taskgraph.pairs(tasks_of(z))}
    seen = r.get("pairs") if isinstance(r.get("pairs"), list) else []
    told = {frozenset(x["tasks"]) for x in seen if isinstance(x, dict) and str_list(x.get("tasks"))
            and text(x.get("hidden_link"), 20)}
    if side and len(told & side) < min(3, len(side)):
        e.append(f"pairs: for at least {min(3, len(side))} pairs of tasks that run at the same time, say what they could "
                 "silently rely on together and why that is safe (tasks, and hidden_link in at least 20 characters)")
    fs = r.get("findings")
    if not isinstance(fs, list) or not all(isinstance(f, dict) for f in fs):
        e.append("findings: a list (empty is allowed: do not invent problems)")
        fs = []
    for i, f in enumerate(fs):
        if f.get("severity") not in ("blocking", "major", "minor"):
            e.append(f"finding {i + 1}: severity must be blocking, major or minor")
        if not text(f.get("claim"), 10) or not text(f.get("evidence"), 10):
            e.append(f"finding {i + 1}: needs claim and evidence")
        if f.get("status", "open") not in ("open", "rejected"):
            e.append(f"finding {i + 1}: status must be open or rejected (a fixed one is gone from the next review)")
        if f.get("status") == "rejected" and not text(f.get("reason"), 15):
            e.append(f"finding {i + 1}: a rejected finding needs a reason")
    if e:
        raise Stop(e, "fix the review file and submit it again")
    last = s["critic"] or {}
    if last.get("contract") == digest(c) and last.get("open"):
        told = {str(f.get("claim")).strip().lower() for f in fs
                if f["severity"] != "minor" or f.get("status") == "rejected"}
        gone = [f["claim"] for f in last["findings"] if f["severity"] != "minor" and f.get("status", "open") == "open"
                and f["claim"].strip().lower() not in told]
        if gone:
            raise Stop([f"this finding disappeared or became minor although the contract is unchanged: {x}" for x in gone],
                       "change the contract, or keep the finding as rejected with a reason")
    open_ = [f for f in fs if f["severity"] != "minor" and f.get("status", "open") == "open"]
    record(root, "critic", contract=digest(c), by=r["by"], open=len(open_), findings=fs, order_risk=r["order_risk"])
    for f in open_:
        print(f"  {f['severity']}: {f['claim']}")
    if open_:
        n = s["critic_rounds"] + 1
        raise Stop([f"{len(open_)} serious finding(s) are open (review round {n})"],
                   "change the contract and get it reviewed again" if n % MAX_ROUNDS else
                   "patching does not settle it: rethink the first layer (outcome, limits, assumptions), then "
                   "review again"
                   if n < MAX_ROUNDS * MAX_ANALYSES else
                   "show the findings to the user, then bones.py decide --choice retry|stop --quote \"their words\"",
                   user=n >= MAX_ROUNDS * MAX_ANALYSES)
    print("Review accepted.")
    print("NEXT: bones.py lock")


def cmd_lock(a, root):
    s, c = load(root)
    if s["stopped"]:
        raise Stop(["the user stopped this task"], "bones.py archive")
    if s.get("critic_stalled"):
        raise Stop(["the contract is blocked by the critic loop: the user has to decide"], stuck(s), user=True)
    if s["locked"]:
        raise Stop(["already locked"], "bones.py status")
    e = contract_problems(c, s["request"]) or size_problems(root, c)
    if e:
        raise Stop(e, "fix .bones/contract.json")
    ids = [x["id"] for x in layers_of(c)]
    if c["size"] != "small" or s["amends"]:  # an amended contract is reviewed whatever its size
        cr = s["critic"] or {}
        if cr.get("contract") != digest(c) or cr.get("open"):
            raise Stop(["this version of the contract has no passed review"], plan_next({**s, "critic": None}, c))
    if "conflicts" in rules_of(c):
        e = conflict_problems(root)
        if e:
            raise Stop(e, "look for conflicts with what already exists BEFORE starting; write .bones/conflicts.json")
    if s["order"]:  # an amended contract keeps the first baseline and the history of each layer
        lost = [x for x in s["order"] if x not in ids and (s["rounds"].get(x) or s["analyses"].get(x))]
        if lost:
            raise Stop([f"layer {x} had failed attempts and is gone from the contract" for x in lost],
                       "keep its id (with fewer criteria if the user cut the task), or archive and start again")
    else:
        early = [f for f in changed(baseline(root, c), manifest(root, c.get("ignore", [])))
                 if not matches(f, c.get("prepared", []))]
        if early:
            raise Stop([f"{f} was changed before the lock" for f in early[:20]],
                       "the work starts after the lock: undo it, or list files made for the checks in prepared")
    baseline(root, c)
    same, same_layers = [], []  # by today's measure; an older version may have counted explanations as part of the card
    if s["order"] and os.path.isfile(P(root, "contract.locked.json")):
        was = read_json(P(root, "contract.locked.json"), "locked contract")
        cards = {t["id"]: card_digest(t) for x in layers_of(was) for t in tasks_of(x)}
        same = [t["id"] for x in layers_of(c) for t in tasks_of(x) if cards.get(t["id"]) == card_digest(t)]
        whole = {x["id"]: layer_digest(x) for x in layers_of(was)}
        same_layers = [x["id"] for x in layers_of(c) if whole.get(x["id"]) == layer_digest(x)]
    with merging(root):  # not in the middle of a merge
        save_mark(root, c, current(s) if s["order"] else None)
        write_json(P(root, "contract.locked.json"), c)
        record(root, "lock", contract=digest(c), order=[x["id"] for x in layers_of(c)],
               defs={x["id"]: layer_digest(x) for x in layers_of(c)},
               tasks={t["id"]: card_digest(t) for x in layers_of(c) for t in tasks_of(x)},
               same=same, same_layers=same_layers,
               replaces={t["id"]: t["replaces"] for x in layers_of(c) for t in tasks_of(x) if t.get("replaces")},
               where={t["id"]: x["id"] for x in layers_of(c) for t in tasks_of(x)},
               prepared={k: v for k, v in manifest(root).items() if matches(k, c.get("prepared", []))})
    print("Contract locked.")
    for i, x in enumerate(layers_of(c)):
        for k in x["criteria"]:
            later = [p for y in layers_of(c)[i + 1:] for p in touch_of(y)]
            if k.get("judge") and k.get("recheck") != "at_finish" and set(later) & set(k["watch"]):
                print(f"  hint: later layers also change what {k['id']} watches; each edit will ask for a new verdict. "
                      "Consider \"recheck\": \"at_finish\"")
    cmd_status(a, root)


def cmd_amend(a, root):
    s, c = load(root)
    if not s["locked"]:
        raise Stop(["the contract is not locked, just edit it"], plan_next(s, c))
    if s["escalated"] or s["stopped"]:
        raise Stop(["the decision belongs to the user first"], stuck(s) or "bones.py archive", user=True)
    man = manifest(root)
    if digest(c) == s["locked"] and all(man.get(f) == h for f, h in s["prepared"].items()):
        raise Stop(["contract.json and the prepared files are unchanged"], "edit them first, then amend")
    if len(a.reason.strip()) < 15:
        raise Stop(["say why the contract has to change"], "bones.py amend --reason \"...\"")
    record(root, "amend", reason=a.reason, was=s["locked"], now=digest(c))
    print("Amendment recorded; it will be shown in the report.")
    s, c = load(root)
    print("NEXT:", plan_next(s, c))


REPAIR = ("find the part at fault, then bones.py task again ID --why \"...\" (a few lines may be repaired directly in the "
          "project), then bones.py check")


def cmd_check(a, root):
    s, c = load(root)
    require_locked(s, c, diagnosing=a.dry)  # experiments are allowed while searching for the cause
    cur = current(s)
    if not cur:
        raise Stop(["all layers are closed"], "bones.py finish")
    name = next(x["name"] for x in layers_of(c) if x["id"] == cur)
    if not a.dry:
        left = [t["id"] for t in tasks_of(layer_of(c, cur)) if s["tasks"].get(t["id"], {}).get("state") != "done"]
        asked = [f"message {m['n']} from {m['from']}: {m['text']}" for m in waiting_for(s, "lead")]
        if left or asked:
            raise Stop([f"task {t} is not done" for t in left] + asked,
                       "bones.py tasks" if left else "bones.py reply N lead \"...\"")
    print(f"{'Rehearsal' if a.dry else 'Check'} of {cur} ({name}) and everything below it")
    if cur == s["order"][-1] and not a.dry:
        p = final_problems(root, c)[0]
        if p:
            raise Stop(p, "complete this first; the attempt was not counted")
    results, broken, need, man, dirty = evaluate(root, s, c, cur)
    g = guards(root, c, man, cur) + dirty
    for m in g:
        print(f"  FAIL {m}")
    if a.dry:
        print("Rehearsal only: nothing was recorded.")
        if broken or g:
            raise Stop([f"{len(broken) + len(g)} problem(s)"], "fix them, then bones.py check")
        print("NEXT:", via("verifier") if need else "bones.py check")
        return
    lower = next((b for b in broken if b[0] != cur), None)
    lower = lower or (None if dirty else next((n for n in need if n[0] != cur), None))
    if lower:
        lid, cid, why = lower
        record(root, "check", layer=cur, ok=False, counts=False, results=results, guards=g)
        record(root, "reopen", layer=lid, why=f"{cid}: {why} (after work on {cur})", counts=lower in broken, stale=lower not in broken)
        save_mark(root, c, cur)
        raise Stop([f"{lid} is no longer true: {cid} ({why}). {lid} and every layer above it are open again"],
                   stuck(replay(load_log(root))) or
                   (f"repair {lid} first; detail work on a broken base is wasted" if lower in broken else
                    f"only the verdict is out of date: {via('verifier')}"))
    if broken or g:
        record(root, "check", layer=cur, ok=False, counts=True, results=results, guards=g)
        s2 = replay(load_log(root))
        left = MAX_ROUNDS - s2["rounds"].get(cur, 0)
        for r in results:
            if not r["ok"] and r["tail"]:
                print(f"  {r['criterion']} printed (full: bones.py out {r['out']}):\n"
                      + "\n".join("  | " + x for x in r["tail"].split("\n")))
        raise Stop([f"{cur} is not finished"], stuck(s2) or (REPAIR if tasks_of(layer_of(c, cur)) else "") or
                   f"fix it and check again ({left} attempt(s) left before a wider search; check --dry is free)")
    if need:
        fails = [cid for _, cid, st in need if st == "failed"]
        record(root, "check", layer=cur, ok=False, counts=False, results=results, guards=g, failed=fails)
        raise Stop([f"{cid}: verdict {st}" for _, cid, st in need],
                   ("repair what the verdict describes, then " if fails else "") +
                   via("verifier"))
    record(root, "check", layer=cur, ok=True, results=results, guards=[])
    record(root, "close", layer=cur)
    save_mark(root, c)
    print(f"{cur} closed.")
    cmd_status(a, root)


def cmd_verdict(a, root):
    s, c = load(root)
    require_locked(s, c)
    r = read_json(a.file, "verdict")
    if not isinstance(r, dict):
        raise Stop(["verdict must be a JSON object"], "bones.py brief verifier")
    owner = {k["id"]: x["id"] for x in layers_of(c) for k in x["criteria"]}
    if r.get("layer") != "all":
        vs = [v for v in r.get("verdicts") or [] if isinstance(v, dict)] if isinstance(r.get("verdicts"), list) else []
        low = sorted({owner[v["criterion"]] for v in vs if isinstance(v.get("criterion"), str) and v["criterion"] in owner and v.get("pass") is False
                      and owner[v["criterion"]] != r.get("layer") and owner[v["criterion"]] in s["closed"]}, key=s["order"].index)
        if low:  # a fault in a lower layer: that one is open again, and with it everything he has judged here
            r = {**r, "layer": low[0], "verdicts": [v for v in vs if owner.get(v.get("criterion")) == low[0] and v.get("pass") is False]}
        return submit_verdict(root, r)
    # the final look covers several layers in one file: file it layer by layer, the lowest first
    vs = r.get("verdicts")
    if current(s):
        raise Stop(["layer \"all\" is for the end, when every layer is closed"], "bones.py brief verifier")
    if not isinstance(vs, list) or not vs or not all(isinstance(v, dict) and isinstance(v.get("criterion"), str) and
                                                     v["criterion"] in owner for v in vs):
        raise Stop(["verdicts: a list, each entry with the id of a criterion"], "fix the verdict file")
    parts = [{**r, "layer": lid, "verdicts": [v for v in vs if owner[v["criterion"]] == lid]} for lid in s["order"]]
    due = {k["id"] for x in layers_of(c) for k in x["criteria"] if asked(s, k)}
    for part in [x for x in parts if any(v["criterion"] in due or v.get("pass") is False for v in x["verdicts"])]:
        submit_verdict(root, part)  # a failed one stops here: whatever is above it opens again anyway


def submit_verdict(root, r):
    s, c = load(root)
    ls = layers_of(c)
    ids = [x["id"] for x in ls]
    lid, e = r.get("layer"), []
    if lid not in ids:
        raise Stop([f"unknown layer {lid!r}"], f"use one of {ids}")
    cur = current(s)
    if cur and ids.index(lid) > ids.index(cur):
        raise Stop([f"{lid} cannot be judged before {cur} is closed"], f"finish {cur} first")
    if r.get("contract") != s["locked"]:
        e.append(f"verdict is about another version of the contract (now {s['locked']})")
    if not_independent(s, c, r.get("by")):
        e.append("by: the verifier must not be the worker")
    if not distinct(r.get("tried_to_break"), 2):
        e.append("tried_to_break: list at least two different ways you tried to prove it wrong")
    here = next(x for x in ls if x["id"] == lid)
    vs = r.get("verdicts")
    said_no = {v.get("criterion") for v in vs if isinstance(v, dict) and v.get("pass") is False and isinstance(v.get("criterion"), str)} \
        if isinstance(vs, list) else set()
    judged = {k["id"]: k for k in here["criteria"] if asked(s, k) or k["id"] in said_no}
    if isinstance(vs, list):  # answers to what a command proves anyway are not needed
        plain_checks = {k["id"] for x in ls for k in x["criteria"] if k.get("check")}
        seen = [v for v in vs if isinstance(v, dict) and isinstance(v.get("criterion"), str) and v["criterion"] in plain_checks
                and v["criterion"] not in judged]
        vs = [v for v in vs if v not in seen]
    if not isinstance(vs, list) or not vs or not all(isinstance(v, dict) for v in vs):
        raise Stop(e + ["verdicts: a list with one entry per judged criterion"], "fix the verdict file")
    man, out = manifest(root, c.get("ignore", [])), []
    twice = [v.get("criterion") for v in vs if isinstance(v.get("criterion"), str)]
    if len(set(twice)) != len(vs):
        raise Stop(e + ["verdicts: one entry per criterion, each with its id"], "fix the verdict file")
    for v in vs:
        cid = v.get("criterion")
        if cid not in judged:
            e.append(f"{cid}: not a judged criterion of {lid} (have {sorted(judged)})")
            continue
        if not isinstance(v.get("pass"), bool):
            e.append(f"{cid}: pass must be true or false")
        if not text(v.get("observed"), 20):
            e.append(f"{cid}: observed - describe what you saw, not that it is fine")
        doubt = not judged[cid].get("judge")
        ev, hashes = v.get("evidence") or [] if doubt else v.get("evidence"), {}
        if not str_list(ev) or not ev and not doubt:
            e.append(f"{cid}: evidence - at least one file you looked at")
            ev = []
        for p in ev:
            full = inside(root, p)
            if p.replace("\\", "/").startswith(f"{DIR}/out/"):
                e.append(f"{cid}: {p} is temporary - copy it to {DIR}/evidence/")
            elif not full or not os.path.isfile(full) or not os.path.getsize(full):
                e.append(f"{cid}: evidence {p} does not exist or is empty")
            else:
                hashes[p.replace("\\", "/")] = file_hash(full)
        for p in judged[cid]["watch"] if v.get("pass") is True and not doubt else []:
            if not any(glob_re(p).match(f) for f in man):
                e.append(f"{cid}: watch pattern {p!r} matches no file, so later changes would go unnoticed"
                         + ("" if p.endswith("/") else " (a folder needs a slash: docs/)"))
        now = doubted(root, c, here, judged[cid], man) if doubt else seen_by(root, s, judged[cid], man)
        old, why = (s["doubts"] if doubt else s["last_failed"]).get(cid), v.get("overrules")
        if v.get("pass") is True and old and old["watch"] == now and not text(why, 20):
            e.append(f"{cid}: it failed before and nothing it watches has changed since. Repair it - or, if the earlier "
                     "verdict was wrong, add overrules: what it got wrong (this goes into the report)")
        out.append({"criterion": cid, "pass": v.get("pass"), "observed": v.get("observed"), "evidence": hashes,
                    "watch": now, **({"doubt": True} if doubt else {}),
                    "overrules": why if v.get("pass") is True and old and text(why, 20) else None})
    if e:
        raise Stop(e, "fix the verdict file and submit it again")
    record(root, "verdict", layer=lid, by=r["by"], verdicts=out, tried_to_break=r["tried_to_break"])
    bad = [v for v in out if not v["pass"]]
    if bad:
        save_mark(root, c, cur)
        s2 = replay(load_log(root))
        raise Stop([f"{v['criterion']}: " + ("a fault that its command does not see: " if v.get("doubt") else "") + v["observed"] for v in bad],
                   stuck(s2) or f"repair {lid}" + (" (or amend the check so that it catches this too)" if any(v.get("doubt") for v in bad) else "")
                   + ", then ask for a new verdict")
    print(f"Verdict accepted for {lid}.")
    print("NEXT: bones.py", "check" if cur else "finish")


def failures(root, layer):
    """Everything that went wrong on a layer so far, for the people who search for the cause."""
    out = []
    for e in load_log(root):
        d = e["data"]
        if e["type"] == "check" and d["layer"] == layer and d.get("counts"):
            out += [f"{r['criterion']}: {r['why']}\n{r['tail']}" for r in d["results"] if not r["ok"]] + d["guards"]
        elif e["type"] == "verdict" and d["layer"] == layer:
            out += [f"{v['criterion']}: {v['observed']}" for v in d["verdicts"] if not v["pass"]]
        elif e["type"] == "task_fail" and d["layer"] == layer:
            out += [f"task {d['task']}: {x}" for x in d["problems"]]
        elif e["type"] == "reopen" and d["layer"] == layer and d.get("counts"):
            out.append("reopened: " + d["why"])
    return list(dict.fromkeys(out))


def cmd_diagnose(a, root):
    """Worker and critic leave the failing spot, look wider and PROVE a cause. Only then repairs go on."""
    s, c = load(root)
    require_locked(s, c, diagnosing=True)
    lid = s["diagnose"]
    if not lid:
        raise Stop(["no layer needs a wider search now"], "bones.py status")
    r = read_json(a.file, "diagnosis")
    if not isinstance(r, dict):
        raise Stop(["diagnosis must be a JSON object"], "bones.py brief diagnose")
    before, e = s["analyses"].get(lid, []), []
    if r.get("layer") != lid or r.get("contract") != s["locked"]:
        e.append(f"diagnosis must be about layer {lid} and contract {s['locked']}")
    if not_independent(s, c, r.get("critic")):
        e.append("critic: name who searched together with the worker; it must not be the worker")
    for k, why in (("worker_view", "what the worker thinks went wrong"),
                   ("critic_view", "what the critic says against or beyond that"),
                   ("why_repairs_failed", "why the earlier attempts could not work"),
                   ("cause", "the cause, not the symptom"), ("repair_plan", "what will be done differently")):
        if not text(r.get(k), 20):
            e.append(f"{k}: {why}")
    look = r.get("looked_at")
    if not isinstance(look, list) or not all(isinstance(x, dict) and text(x.get("where"), 2) and
                                             text(x.get("learned"), 15) for x in look) or \
            len({x["where"].strip().lower() for x in look}) < 3:
        e.append("looked_at: at least three different places outside the failing spot, each with where and learned")
        look = []
    hyp = r.get("ruled_out")
    if not isinstance(hyp, list) or not hyp or not all(isinstance(x, dict) and text(x.get("idea"), 10) and
                                                       text(x.get("because"), 15) for x in hyp):
        e.append("ruled_out: at least one other explanation, with idea and because")
    fault = r.get("layer_at_fault")
    cur = lid
    if fault not in s["order"] or s["order"].index(fault) > s["order"].index(cur):
        e.append(f"layer_at_fault: {lid} or a layer below it - where the cause really sits")
    seen = {str(x["where"]).strip().lower() for d in before for x in d["looked_at"]}
    if before and look and not {str(x["where"]).strip().lower() for x in look} - seen:
        e.append("looked_at: nothing new since the last search - widen it")
    norm = " ".join(str(r.get("cause", "")).lower().split())
    if any(norm == " ".join(d["cause"].lower().split()) for d in before):
        e.append("cause: the same cause as last time; its repairs failed, so it is not the cause")
    pr = r.get("proof") if isinstance(r.get("proof"), dict) else {}
    if pr.get("command"):
        if not isinstance(pr["command"], str) or never_fails(pr["command"]) or not text(pr.get("expect"), 2):
            e.append("proof: needs a real command and expect, the text its output must contain")
    elif not str_list(pr.get("files")) or not pr.get("files"):
        e.append("proof: a command with expect, or files that show the cause")
    else:
        for f in pr["files"]:
            full = inside(root, f)
            if not full or not os.path.isfile(full) or not os.path.getsize(full):
                e.append(f"proof: {f} does not exist or is empty")
    if e:
        raise Stop(e, "complete the diagnosis and submit it again")
    if pr.get("command"):
        code, out = run_command(pr["command"], root, 900)
        n = keep_output(root, pr["command"], code, out)
        if code is None or program_missing(pr["command"], code) or pr["expect"] not in out:
            show_output(n, out)
            raise Stop([f"the proof does not hold: output does not contain {pr['expect']!r}"],
                       "a cause without proof is a guess: keep searching")
    record(root, "diagnose", layer=lid, layer_at_fault=fault, critic=r["critic"], cause=r["cause"], looked_at=look,
           proof=pr, repair_plan=r["repair_plan"])
    save_mark(root, c, current(s))
    print(f"Cause accepted (search {len(before) + 1}/{MAX_ANALYSES}). {MAX_ROUNDS} repairs are open for {lid}.")
    if fault != lid:
        print(f"The cause sits in {fault}: it and every layer above it are open again.")
    cmd_status(a, root)


def cmd_run(a, root):
    """Run anything; the model sees a few lines, the rest waits in a file."""
    load(root)
    words = a.command[1:] if a.command[:1] == ["--"] else a.command
    if not words:
        raise Stop(["no command given"], "bones.py run COMMAND")
    quoted = subprocess.list2cmdline(words) if os.name == "nt" else shlex.join(words)
    cmd = words[0] if len(words) == 1 else quoted
    code, out = run_command(cmd, root, a.timeout)
    n = keep_output(root, cmd, code, out)
    print(f"exit {code}, {len(out.splitlines())} lines, output {n}")
    show_output(n, out)
    if code != 0:
        sys.exit(1 if code is None else min(code & 0xFF, 125) or 1)


def cmd_out(a, root):
    load(root)
    path = P(root, "out", f"{a.n}.txt")
    if not os.path.isfile(path):
        raise Stop([f"no output {a.n}"], "bones.py run COMMAND")
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().split("\n")
    if a.grep:
        try:
            rx = re.compile(a.grep, re.I)
        except re.error as x:
            raise Stop([f"--grep is not a valid pattern: {x}"], "bones.py out N --grep WORD")
        pick = [i for i, x in enumerate(lines) if rx.search(x)]
    else:
        m = re.match(r"^(\d+)-(\d+)$", a.lines or "1-40")
        if not m:
            raise Stop(["--lines must look like 1-40"], "bones.py out N --lines 1-40")
        pick = range(max(int(m.group(1)), 1) - 1, min(int(m.group(2)), len(lines)))
    pick = list(pick)
    for i in pick[:60]:
        print(f"{i + 1}: {lines[i][:240]}")
    if len(pick) > 60:
        print(f"... {len(pick) - 60} more; narrow the search")


def cmd_reopen(a, root):
    s, c = load(root)
    require_locked(s, c)
    if a.layer not in s["order"]:
        raise Stop([f"unknown layer {a.layer}"], f"use one of {s['order']}")
    if a.layer not in s["closed"]:
        raise Stop([f"{a.layer} is not closed"], "bones.py status")
    if len(a.why.strip()) < 10:
        raise Stop(["say what is wrong with it"], "bones.py reopen LAYER --why \"...\"")
    record(root, "reopen", layer=a.layer, why=a.why, counts=False)
    save_mark(root, c, current(s))
    print(f"{a.layer} and every layer above it are open again.")
    cmd_status(a, root)


def cmd_decide(a, root):
    s, c = load(root)
    if len(a.quote.strip()) < 3:
        raise Stop(["quote the user's words"], "bones.py decide --choice ... --quote \"...\"")
    seen_by_nobody = bool(a.choice == "accept" and unreviewed(s) and s["done"])
    if s.get("critic_stalled") and not s["locked"] and a.choice not in ("retry", "stop"):
        raise Stop(["before the lock only retry or stop makes sense"], "bones.py decide --choice retry|stop --quote \"their words\"", user=True)
    if a.choice != "stop" and not s["escalated"] and not s.get("critic_stalled") and not seen_by_nobody:
        raise Stop(["there is nothing to decide: no layer is escalated"], "bones.py status")
    record(root, "decide", choice=a.choice, quote=a.quote, layer=s["escalated"], unreviewed=seen_by_nobody)
    if seen_by_nobody:
        report(root)
        return cmd_status(a, root)
    if s["order"]:
        save_mark(root, c, current(s))
    cmd_status(a, root)


def cmd_note(a, root):
    load(root)
    record(root, "note", text=a.text)
    print("Noted for the report. Do not fix it now: it is not part of this task.")


def cmd_pause(a, root):
    load(root)
    if len(a.waiting_for.strip()) < 8:
        raise Stop(["say what you are waiting for"], "bones.py pause --waiting-for \"...\"")
    record(root, "pause", waiting_for=a.waiting_for)
    print("Paused. The next recorded step (check, verdict, amend...) ends the pause.")


def cmd_claims(a, root):
    s, c = load(root)
    if a.add:
        if s["done"]:
            raise Stop(["the task is finished, its facts were compared with their sources"],
                       "bones.py reopen LAYER --why \"which fact is wrong\", then hand the claims in again")
        items = claims_in(a.add)
        if a.who not in ("lead", *(t["id"] for x in layers_of(c) for t in tasks_of(x))):
            raise Stop([f"unknown task {a.who}"], "bones.py claims --from T1 --add FILE")
        running = s["tasks"].get(a.who, {}).get("state") == "running"
        e = claims_report(root, {"max_unverified_share": 1}, items, W(root, a.who) if running else None)[0] if items else []
        if e:
            raise Stop(e, "repair the file and hand it in again")
        os.makedirs(P(root, "claims"), exist_ok=True)
        write_json(P(root, "claims", f"{a.who}.json"), {"claims": items})
        print(f"{len(items)} claim(s) of {a.who} taken.")
        return
    e, info = claims_report(root, c)
    if info:
        print(f"claims {info['claims']}, unsupported {info['unsupported']}, unverified {len(info['unverified'])}")
    if e:
        raise Stop(e, "repair the source or the claim: the lead's own in .bones/claims.json, those of a task with "
                      "bones.py claims --from T1 --add FILE")
    print("Claims ok.")


def cmd_cover(a, root):
    _, c = load(root)
    if not c.get("read_fully"):
        raise Stop(["the contract lists no files in read_fully"], "add them if the task is to read something in full")
    if a.hashes:
        for f in c["read_fully"]:
            full = inside(root, f)
            print(f, file_hash(full) if full and os.path.isfile(full) else "not found")
        return
    e = coverage_report(root, c)
    if e:
        raise Stop(e, "read the missing lines and complete .bones/coverage.json (cover --hashes prints file hashes)")
    print("Every line is covered.")


def final_problems(root, c):
    e, info = [], {}
    if "sources" in rules_of(c) or os.path.isfile(P(root, "claims.json")) or os.path.isdir(P(root, "claims")):
        e, info = claims_report(root, c)
    return e + coverage_report(root, c), info


def run_final(root, s, c, elsewhere=False):
    results, broken, need, man, dirty = evaluate(root, s, c, s["order"][-1], final=True)
    # on another machine other files differ for honest reasons; the scope was already checked at finish
    g = [] if elsewhere else guards(root, c, man, s["order"][-1]) + dirty
    e, info = final_problems(root, c)
    for m in g + e:
        print(f"  FAIL {m}")
    return results, broken, need, man, g + e, info


def cmd_finish(a, root):
    s, c = load(root)
    require_locked(s, c)
    if s["done"]:
        raise Stop(["already finished"], "bones.py gate")
    if current(s):
        raise Stop([f"{current(s)} is still open"], "bones.py check")
    print("Final check of every layer")
    results, broken, need, man, other, info = run_final(root, s, c)
    if broken:
        lid, cid, why = broken[0]
        record(root, "reopen", layer=lid, why=f"{cid}: {why} (at finish)", counts=True)
        save_mark(root, c)
        raise Stop([f"{cid}: {why}"], stuck(replay(load_log(root))) or
                   f"repair {lid}; it and every layer above it are open again")
    if need or other:
        raise Stop([f"{cid}: verdict {st}" for _, cid, st in need] + other,
                   via("verifier") if need else "fix these, then bones.py finish")
    path = report(root, {"info": info})  # if this fails, nothing is marked as done
    base = baseline(root, c)
    record(root, "finish", files=digest(man), claims=digest(all_claims(root)), info=info, work={f: man.get(f) for f in changed(base, man)})
    print(f"DONE. Report: {path}")


def unreviewed(s):
    """Work that nobody except its worker has seen, here or in a task with its own lead."""
    return [s["alone"]] * bool(s["alone"]) + [f"{k}: {x['alone']}" for k, x in s["tasks"].items() if x.get("alone")]


UNREVIEWED = ("tell the user so, first thing. He can accept that: bones.py decide --choice accept --quote \"his words\"; or have "
              "it checked by someone else and start again with reviewers")


def cmd_alone(a, root):
    """No second pair of eyes can be had. The work goes on under all other rules, but it does not count as passed."""
    s, _ = load(root)
    if s["alone"]:
        raise Stop(["already recorded"], "bones.py status")
    has = [r for r in ("critic", "verifier") if via_command(r)]
    if has:
        raise Stop([f"{r} has a command of its own" for r in has], f"bones.py ask {has[0]}")
    if len(a.why.strip()) < 30:
        raise Stop(["say in at least 30 characters what you tried to get a fresh context, and why the user cannot help"], "bones.py alone --why \"...\"")
    record(root, "alone", why=a.why)
    NOBODY_ELSE.add(root)
    print("Recorded. Do the reviews yourself now, honestly and as a separate step (by: your name). Everything else stays "
          "compulsory. At the end the gate stays shut until the user accepts work that nobody else has seen.")
    cmd_status(a, root)


def cmd_gate(a, root):
    """Exit 0 only when the task is finished and nothing changed since. For hooks and CI."""
    s, c = load(root)
    require_locked(s, c)
    if not s["done"]:
        raise Stop([f"not finished ({'layer ' + current(s) if current(s) else 'finish is missing'})"],
                   "bones.py status")
    if unreviewed(s) and not s["unreviewed_ok"]:
        raise Stop(["finished, but nobody except the worker has looked at it"], UNREVIEWED, user=True)
    if a.rerun:
        _, broken, need, _, other, _ = run_final(root, s, c, elsewhere=True)
        now = manifest(root, c.get("ignore", []))
        e = [f"{f} was changed after the task was finished" for f, h in s["done"]["work"].items() if now.get(f) != h]
        e += [f"{cid}: {why}" for _, cid, why in broken] + [f"{cid}: verdict {st}" for _, cid, st in need] + other
        if e:
            raise Stop(e, "the finished state cannot be reproduced")
    elif s["done"].get("claims", digest(all_claims(root))) != digest(all_claims(root)):
        raise Stop(["claims changed after the task was finished"], "bones.py reopen LAYER --why \"...\"")
    elif s["done"]["files"] != digest(manifest(root, c.get("ignore", []))):
        raise Stop(["files changed after the task was finished"], "bones.py reopen LAYER --why \"...\"")
    print("GATE PASSED")


def cmd_hook_stop(a, root):
    """Stop hook (Claude Code JSON on stdin; other tools: no input). Exit 2 sends the agent back to work."""
    if not root or os.environ.get("BONES"):  # a critic, worker or verifier started by `ask` answers once
        return
    try:
        s, c = load(root)
        require_locked(s, c)
        waiting = bool(s["paused"] or s["done"])
    except Stop as e:
        if e.user or not os.path.isfile(P(root, "contract.locked.json")):
            return  # planning, all searches used up, or stopped: talking to the user is right
        waiting = False
    if waiting:
        return
    with open(P(root, "log.jsonl"), encoding="utf-8") as fh:
        n = sum(1 for _ in fh)
    memo = P(root, "hook.json")
    with contextlib.suppress(Exception), open(memo, encoding="utf-8") as fh:
        if json.load(fh)["n"] == n:
            return  # already sent back once and nothing happened since: do not loop
    write_json(memo, {"n": n})
    print("bones-first: the task is not finished. Run `bones.py status` and do the NEXT step. If you need the user, "
          "run `bones.py pause --waiting-for \"...\"` and ask.", file=sys.stderr)
    sys.exit(2)


def seen_faults(root, s, x, man):
    """What a verifier has seen on this layer, as long as nothing has changed since."""
    return [f"{k['id']}: {(s['doubts'].get(k['id']) or s['verdicts'][k['id']])['observed']}" for k in x["criteria"]
            if asked(s, k) and verdict_state(root, s, k, man) == "failed"]


def cmd_status(a, root):
    s, c = load(root)
    for x in layers_of(c):
        lid = x.get("id")
        mark = "x" if lid in s["closed"] else (">" if s["locked"] and lid == current(s) else " ")
        how = s["closed"].get(lid, {}).get("how", "")
        how = f" - {how}" if how.startswith("accepted") else ""
        print(f"[{mark}] {lid} scale {x.get('scale')}: {x.get('name')}{how}")
    if s["done"] and digest(c) == s["locked"] and not s["stopped"]:
        man = manifest(root, c.get("ignore", []))
        if s["done"]["files"] != digest(man) and (not s["synced"] or any(
                man.get(f) != h and s["synced"].get(f, 0) != man.get(f) for f, h in s["done"]["work"].items())):
            print("STATE: was finished, but files were changed since then\nNEXT: bones.py reopen LAYER --why \"...\" for the layer they "
                  "belong to, or undo the change. New work that has nothing to do with this task: bones.py archive, then init")
            return
    if s["stopped"] or s["done"] and digest(c) != s["locked"]:
        s["done"] = None  # somebody has begun to change the plan again
    if s["done"] and unreviewed(s) and not s["unreviewed_ok"]:
        print("STATE: finished, NOT independently reviewed\nNEXT:", UNREVIEWED)
        return
    if s["paused"]:
        print(f"STATE: paused, waiting for: {s['paused']}\nNEXT: when it is there, go on with:")
    if s["done"]:
        print("STATE: done\nNEXT: bones.py gate, then report to the user from .bones/REPORT.md")
        return
    if not s["locked"] and not s["stopped"]:
        if s.get("critic_stalled"):
            print(f"STATE: blocked - the contract failed critic review {s['critic_rounds']} times; the user has to decide")
            print("NEXT:", stuck(s))
            return
        p = contract_problems(c, s["request"]) or size_problems(root, c)
        print("STATE: planning")
        for m in p[:12]:
            print(f"  open: {m}")
        if len(p) > 12:
            print(f"  ... and {len(p) - 12} more")
        if not p:
            show_plan(root, c)
        print("NEXT:", "fill in .bones/contract.json, then bones.py status" if p else plan_next(s, c))
        return
    try:
        require_locked(s, c)
    except Stop as e:
        print("STATE: blocked -", "; ".join(e.problems))
        print("NEXT:", for_the_user(root, e.next) if e.user else e.next)
        return
    cur = current(s)
    if not cur:
        man = manifest(root, c.get("ignore", []))
        due = [k["id"] for x in layers_of(c) if s["closed"].get(x["id"], {}).get("how") != "accepted by user" for k in x["criteria"]
               if asked(s, k) and verdict_state(root, s, k, man) != "fresh"]
        print("STATE: all layers closed\nNEXT:", f"{via('verifier')}  (to be confirmed at the end: {', '.join(due)})" if due else "bones.py finish")
        return
    x = next(x for x in layers_of(c) if x["id"] == cur)
    print(f"STATE: working on {cur} ({x['name']}), {attempts(s, cur)}")
    for k in x["criteria"]:
        print(f"  must be true: {k['id']} {k['text']}")
    later = [y["name"] for y in layers_of(c)[s["order"].index(cur) + 1:]]
    if later:
        print("  do not touch yet:", ", ".join(later))
    if "sources" in rules_of(c) and not tasks_of(x):
        print(f"  every fact needs a source, noted while you work: {P(root, 'claims.json')} (references/contract.md)")
    ts = tasks_of(x)
    last = s["last_check"]
    wants_verdict = (last.get("layer") == cur and not last["ok"] and last.get("counts") is False
                     and all(y["ok"] for y in last["results"]) and not last["guards"] and s["repair"] != cur
                     and all(any(matches(f, k["watch"]) for f in manifest(root)) for k in x["criteria"] if k.get("judge")))
    for b in seen_faults(root, s, x, manifest(root, c.get("ignore", []))):
        print("  the verifier:", b)
    if ts and not ((wants_verdict or s["stale"] == cur) and not waiting_for(s, "lead")
                   and all(s["tasks"].get(t["id"], {}).get("state") == "done" for t in ts)):
        return show_tasks(root, s, c)
    man = manifest(root, c.get("ignore", []))
    if not ts:
        for m in waiting_for(s, "lead"):
            print(f"  message {m['n']}, {m['type']} from {m['from']}: {m['text']}  -> bones.py reply {m['n']} lead \"...\"")
    if not ts and waiting_for(s, "lead"):
        print("NEXT: answer the messages to you, then bones.py check")
        return
    bad = seen_faults(root, s, x, man)
    if bad:
        if via_command("worker") and not s["worker_done"]:
            print(f"NEXT: bones.py ask worker (his brief says what is wrong), then {via('verifier')}")
        else:
            print("NEXT: repair what the verdict describes" + (" (or amend the check so that it catches this too)" if any(
                k["id"] in s["doubts"] for k in x["criteria"]) else "") + ", then " + via("verifier"))
        return
    if s["stale"] == cur:
        print("  only the verdict is out of date")
        print("NEXT:", via("verifier"))
        return
    if wants_verdict:
        print("  all commands passed at the last check; what is missing is the verdict")
        print("NEXT:", via("verifier"))
        return
    if via_command("worker") and s["worker_done"]:
        print("NEXT: read what the worker has changed, then bones.py check (check --dry to rehearse)")
        return
    if via_command("worker"):
        print("NEXT: bones.py ask worker, read what it changed, then bones.py check (check --dry to rehearse)")
        return
    print("NEXT: do the work of this layer only, then bones.py check (check --dry to rehearse)")
    if c.get("size") != "small":
        print(f"  If the user wants a separate worker, its whole prompt is: Run `{me(root)} brief worker` and do exactly what it says.")


def report(root, done=None):
    log = load_log(root)
    s, c = load(root)
    s["done"] = s["done"] or done
    p = [] if s["lock_hash"] else contract_problems(c, s["request"])  # what was locked once is not judged by newer rules
    if p:
        raise Stop(p, "complete the contract first")
    last = {}
    for e in log:
        for r in e["data"].get("results", []) if e["type"] == "check" else []:
            last[r["criterion"]] = r
    out = [f"# {c['goal']}", "", f"Status: {'finished' if s['done'] else 'NOT finished'}", "", "## Proof"]
    for x in layers_of(c):
        how = s["closed"].get(x["id"], {})
        out.append(f"\n**{x['id']} {x['name']}** - {how.get('how', 'open')}"
                   + (f": \"{how['quote']}\"" if how.get("quote") else ""))
        for k in x["criteria"]:
            v = s["verdicts"].get(k["id"])
            if k.get("check"):
                r = last.get(k["id"])
                res = f"`{k['check']}` -> {r['why'] if r else 'not run'}"
            elif v:
                res = f"{'pass' if v['pass'] else 'FAIL'} by {v['by']}: {v['observed']} ({', '.join(v['evidence'])})"
            else:
                res = "no verdict"
            out.append(f"- {k['id']} {k['text']}: {res}")
    cards = [(x["id"], t) for x in layers_of(c) for t in tasks_of(x)]
    if cards:
        out += ["", "## Tasks", "", "| Task | Layer | After | State | Failed attempts | Files |", "|---|---|---|---|---|---|"]
        for lid, t in cards:
            st = s["tasks"].get(t["id"], {})
            out.append(f"| {t['id']} {t['goal']} | {lid} | {', '.join(t.get('needs', [])) or '-'} | {st.get('state', 'open')} "
                       f"| {sum(e['type'] == 'task_fail' and e['data']['task'] == t['id'] for e in log)} "
                       f"| {', '.join(st.get('files', [])) or '-'} |")
    facts = all_claims(root)
    if facts:
        out += ["", "## Facts and their sources", *[
            f"- {x.get('claim')}: " + (x.get("source") if x.get("status") == "sourced" else f"follows from {x.get('basis')}"
                                        if x.get("status") == "inference" else "not verified") for x in facts]]
    man = manifest(root, c.get("ignore", []))
    ch = changed(baseline(root, c), man)
    out += ["", "## Changed files", *([f"- {f}" for f in ch] or ["- none"])]
    soft = [f"- layer {k} was accepted by the user, not proven" for k, v in s["closed"].items() if v.get("quote")]
    soft += [f"- assumption: {q['q']} -> {q['answer']}" for q in c.get("questions", []) if q.get("status") == "assumed"]
    soft += [f"- unverified claim: {x}" for x in ((s["done"] or {}).get("info") or {}).get("unverified", [])]
    soft += [f"- judged by eye, not measured: {k['id']} {k['text']}" for x in layers_of(c) for k in x["criteria"]
             if k.get("judge")]
    for tid, x in s["tasks"].items():
        soft += [f"- {tid}: {y}" for y in x.get("open") or []]
        if x.get("weak"):
            soft.append(f"- the check of {tid} already passed before its work, so it proves little")
        elif x.get("weak", False) is None:
            soft.append(f"- the check of {tid} is slow: nobody tested whether it would also pass without the work")
        if x["state"] == "running":
            soft.append(f"- {tid} was never handed in: unfinished work is in {DIR}/work/{tid}")
        soft += [f"- {tid} replaced something others had done in the same file: {y}" for y in x.get("kept") or []]
    known = {t["id"] for x in layers_of(c) for t in tasks_of(x)}
    for d in sorted(os.listdir(W(root))) if os.path.isdir(W(root)) else []:
        if os.path.isdir(W(root, d)) and os.listdir(W(root, d)) and d.split(".old")[0] not in known and "." not in d.split(".old")[0]:
            soft.append(f"- unfinished work of {d}, which is no longer in the plan, is in {DIR}/work/{d}")
    if unreviewed(s):
        soft.insert(0, f"- NOBODY except the worker has looked at this: {'; '.join(unreviewed(s))}"
                    + (f" (accepted by the user: \"{s['unreviewed_ok']}\")" if s["unreviewed_ok"] else ""))
    elif c.get("allow_self_review"):
        soft.insert(0, "- the user allowed the worker to review his own work: critic and verifier may not have been independent")
    out += ["", "## Not proven", *(soft or ["- nothing: every criterion has a command behind it"])]
    if c.get("skip_topics"):
        out += ["", "## Left out on request", *[f"- {t}" for t in c["skip_topics"]]]
    more = (c.get("sharpened") or {}).get("proposals") or []
    if more:
        out += ["", "## Proposals beyond the request, not carried out", *[f"- {x}" for x in more]]
    if s["notes"]:
        out += ["", "## Noticed, not changed", *[f"- {n}" for n in s["notes"]]]
    hist = [f"- contract amended: {x['reason']}" for x in s["amends"]]
    hist += [f"- {x['layer']} reopened: {x['why']}" for x in s["reopened"]]
    hist += [f"- verdict failed, {v['criterion']}: {v['observed']}" for v in s["failed_verdicts"]]
    hist += [f"- earlier verdict overruled, {v['criterion']}: {v['overrules']}" for v in s["overruled"]]
    hist += [f"- critic's finding rejected: {f['claim']} (reason: {f['reason']})" for f in s["rejected"]]
    hist += [f"- wider search on {lid}: {d['cause']} (repair: {d['repair_plan']})"
             for lid, ds in s["analyses"].items() for d in ds]
    hist += [f"- user decided {x['choice']}: \"{x['quote']}\"" for x in s["decisions"]]
    hist += [f"- {m['type']} from {m['from']}: {m['text']}" + "".join(f" / {w}: {x}" for w, x in m["replies"].items())
             for m in s["msgs"]]
    if hist:
        out += ["", "## What went back", *hist]
    path = P(root, "REPORT.md")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(out) + "\n")
    return path


def cmd_report(a, root):
    load(root)
    print(report(root))


def cmd_brief(a, root):
    """Print a complete prompt for a role. Paste it into any model, any provider."""
    print(brief_text(root, a.role, a.layer, a.id, a.only))


def ids_of(x):
    return [k["id"] for k in x["criteria"]]


def brief_text(root, role, layer=None, task=None, only=None):
    if role == "task":
        return task_brief(root, task)
    s, c = load(root)
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(here, "references", f"role-{role}.md"), encoding="utf-8") as fh:
        body = fh.read()
    if role == "diagnose":
        require_locked(s, c, diagnosing=True)
        lid = s["diagnose"]
        if not lid:
            raise Stop(["no layer needs a wider search now"], "bones.py status")
        data = {"contract": s["locked"], "layer": lid, "failures": failures(root, lid),
                "failures_in_other_layers": {x: failures(root, x) for x in s["order"] if x != lid and failures(root, x)},
                "earlier_causes_that_did_not_help": [{"cause": d["cause"], "looked_at": [x["where"] for x in
                                                      d["looked_at"]]} for d in s["analyses"].get(lid, [])],
                "whole_contract": c}
    elif role == "worker":
        require_locked(s, c)
        if current(s) and tasks_of(layer_of(c, current(s))):
            raise Stop([f"{current(s)} is cut into tasks"], "bones.py tasks")
        k = s["order"].index(current(s) or s["order"][-1])
        data = {"goal": c["goal"], "do_now": layers_of(c)[k], "do_not_touch_yet": [x["name"] for x in
                layers_of(c)[k + 1:]], "may_change": c["in_scope"], "not_part_of_the_task": c.get("out_of_scope", []),
                "what_failed_last": (failures(root, s["order"][k])[-3:] if s["repair"] == s["order"][k] else []) + [
                    f"finding of the verifier: {b}" for b in seen_faults(root, s, layers_of(c)[k], manifest(root, c.get("ignore", [])))],
                "why_it_is_open_again": [d["why"] for d in s["reopened"] if d["layer"] == s["order"][k]][-1:],
                "known_causes": [{"cause": d["cause"], "repair_plan": d.get("repair_plan")} for lid, ds in s["analyses"].items() for d in ds
                                 if s["order"][k] in (lid, d.get("layer_at_fault"))]}
    elif role == "verifier":
        require_locked(s, c)
        lid = layer or current(s)
        x = next((x for x in layers_of(c) if x["id"] == lid), None)
        if lid:
            data = {"goal": c["goal"], "contract": s["locked"], "layer": x}
        else:  # all closed: everything whose verdict is out of date, in one go
            man = manifest(root, c.get("ignore", []))
            due = [k for y in layers_of(c) for k in y["criteria"]
                   if asked(s, k) and verdict_state(root, s, k, man) != "fresh"
                   and s["closed"].get(y["id"], {}).get("how") != "accepted by user"]
            x = {"id": "all", "criteria": due} if due else None
            data = {"goal": c["goal"], "contract": s["locked"], "layer": x}
        if x and only:  # several verifiers side by side, each with its own questions
            part = [w.strip() for w in only.split(",")]
            x = {**x, "criteria": [k for k in x["criteria"] if k["id"] in part]}
            data["layer"] = x
        if not x or not any(asked(s, k) for k in x["criteria"]):
            raise Stop([f"{lid or 'no layer'} has nothing to judge by eye"], "bones.py status")
        if "sources" in rules_of(c) and (s["facts"] in ids_of(x)):
            data["claims_with_their_sources"] = [y for y in all_claims(root) if y.get("status") == "sourced"]
        ids = {k["id"] for k in x["criteria"]}
        data["criteria_of_other_layers"] = [f"{k['id']}: {k['text']}" for y in layers_of(c) for k in y["criteria"]
                                            if k["id"] not in ids]
        doubts = [i for i in s["doubts"] if i in ids]
        if doubts:
            data["answer_these_too_although_they_have_a_command"] = doubts
        told = [{"criterion": v["criterion"], "observed": v["observed"]} for v in s["failed_verdicts"]
                if v["criterion"] in ids]
        if told:
            data["failed_before"] = told
    else:
        p = contract_problems(c, s["request"]) or size_problems(root, c)
        if p:
            raise Stop(p, "complete the contract before asking for a review")
        data = {"contract": digest(c), "the_users_own_words": s["request"], "content": c, "limit_of_tokens_per_agent": user_limit()}
        if os.path.isfile(P(root, "conflicts.json")):
            data["conflicts_found_with_what_exists"] = read_json(P(root, "conflicts.json"), "conflict check")
        cut = plan_facts(root, c)
        if cut:
            data["calculated_from_the_cards"] = cut
        told = [f for e in load_log(root) if e["type"] == "critic" for f in e["data"]["findings"]
                if f["severity"] != "minor"]
        if told:
            data["earlier_findings"] = [{k: f.get(k) for k in ("severity", "claim", "status", "reason")} for f in told]
        if s["amends"]:
            data["reasons_for_the_change"] = [x["reason"] for x in s["amends"]]
            data["contract_before_the_change"] = read_json(P(root, "contract.locked.json"), "locked contract")
    if "earlier_findings" in data:
        body += ("\n## This contract was reviewed before\n\nReviews have to come to an end. First check whether each of "
                 "`earlier_findings` is solved; report it again only if it is not. Something new is `blocking` or `major` "
                 "only if the goal would be missed or the latest change caused it. Everything else is `minor`.\n")
    if "failed_before" in data:
        body += ("\n## Some of this failed before\n\nCheck first whether what `failed_before` describes is repaired. Then "
                 "judge the result as it is now. Do not fail it for a matter of taste an earlier reader accepted.\n")
    body += "\n## Material\n\n```json\n" + json.dumps(data, indent=2, ensure_ascii=False) + "\n```\n"
    if c.get("skip_topics"):
        body += ("\nLeave these topics out unless the user asks: " + ", ".join(c["skip_topics"]) +
                 ". Exception: one concrete, severe danger gets one sentence.\n")
    if role in ("worker", "diagnose"):
        body += f"\nThe script: `{python_name()} \"{os.path.abspath(__file__)}\"`\n"
    return body


def roles_file():
    return os.environ.get("BONES_ROLES") or os.path.join(os.path.expanduser("~"), ".bones-first", "roles.json")


ROLES = ("critic", "worker", "verifier")
ASK_ROLES = ("ask the USER for each role (critic, worker, verifier): which model, from which provider, and started how - "
             "by you as a fresh subagent, or by a command of its own? Then bones.py roles --set ROLE NAME [COMMAND] "
             "for each, bones.py roles --test, and init again. Details: references/models.md")


def role_entry(role):
    """Who plays which role. Read from the user's home only: a project must not bring its own commands."""
    path = roles_file()
    cfg = read_json(path, "roles file")
    r = cfg.get("critic" if role == "diagnose" and "diagnose" not in cfg else role) if isinstance(cfg, dict) else None
    if not isinstance(r, dict) or not text(r.get("name"), 2) or not (r.get("command") is None or text(r["command"], 2)):
        raise Stop([f"{path} has no complete entry for {role}"], ASK_ROLES)
    return r


def role_config(role):
    path, r = roles_file(), role_entry(role)
    if not r.get("command"):
        raise Stop([f"{r['name']} ({role}) has no command of its own"],
                   f"bones.py brief {role}, and give it to a fresh context of {r['name']}")
    env, need = r.get("env", {}), r.get("env_from", {})
    if not all(isinstance(x, dict) for x in (env, need)) or \
            not all(v is None or isinstance(v, str) for v in [*env.values(), *need.values()]):
        raise Stop([f"{path}: env and env_from must be objects with texts"], "see references/models.md")
    gone = [v for v in need.values() if not os.environ.get(v)]
    if gone:
        raise Stop([f"the environment variable {v} is not set" for v in gone], "set it in your shell, not in a file")
    return r["name"], r["command"], {**env, **{k: os.environ[v] for k, v in need.items()}}


def cmd_roles(a, root):
    """Show, set or test who plays which role."""
    path = roles_file()
    cfg = read_json(path, "roles file") if os.path.exists(path) else {}
    if not isinstance(cfg, dict):
        raise Stop([f"{path} must hold a JSON object"], f"fix {path}")
    for part in a.set or []:
        if len(part) not in (2, 3) or part[0] not in (*ROLES, "diagnose") or not all(text(x, 2) for x in part[1:]):
            raise Stop([f"cannot read --set {' '.join(part)}"],
                       'bones.py roles --set critic|worker|verifier|diagnose NAME ["COMMAND"]')
        old = cfg.get(part[0]) if isinstance(cfg.get(part[0]), dict) else {}
        cfg[part[0]] = {"name": part[1]} if len(part) == 2 else {**old, "name": part[1], "command": part[2]}
    if a.context is not None:
        if a.context < 1000 or a.context > CONTEXT_LIMIT and len(a.quote.strip()) < 10:
            raise Stop(["how much one agent may have to hold is the user's decision"],
                       "bones.py roles --context TOKENS --quote \"the user's own words\"; without him: cut the work")
        cfg["context"], cfg["context_quote"] = a.context, a.quote
    if a.skip is not None:
        cfg["skip_topics"] = [x.strip() for x in a.skip if x.strip()]
    if a.set or a.context is not None or a.skip is not None:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        write_json(path, cfg)
    missing, seen = [], {}
    for role in (*ROLES, "diagnose"):
        if role == "diagnose" and role not in cfg:
            print("  diagnose  like critic")
            continue
        try:
            r = role_entry(role)
        except Stop:
            missing.append(role)
            print(f"  {role:9} not chosen")
            continue
        print(f"  {role:9} {r['name']}: {r.get('command') or 'started by the lead as a fresh subagent or chat'}")
        if a.test and r.get("command"):
            name, command, env = role_config(role)
            key = json.dumps([command, r.get("env"), r.get("env_from")], sort_keys=True)
            if key not in seen:
                seen[key] = run_command(command, os.getcwd(), a.timeout,
                                        "This is a connection test. Reply with the single word ok. Use no tools.\n", env)
            code, out = seen[key]
            fine = code == 0 and out.strip()
            print(f"            {'answers' if fine else 'does NOT answer'}: {' '.join(out.split())[-200:] or 'nothing'}")
            if not fine:
                missing.append(role)
    print(f"  one agent may need up to {user_limit():,} tokens (only the user changes that)")
    print(f"  (from {path})")
    if cfg.get("skip_topics"):
        print(f"  left out of every new task unless the user asks: {', '.join(cfg['skip_topics'])}")
    if missing and a.test:
        raise Stop([f"{role} is not ready" for role in missing], ASK_ROLES, user=True)
    print("NEXT:", f"still to choose: {', '.join(missing)}. {ASK_ROLES}" if missing else "bones.py status")


def find_json(out, key):
    """The last JSON object in a model's answer that has the field we need, with or without a code fence."""
    dec, best, i = json.JSONDecoder(), None, out.find("{")
    while i != -1:
        try:
            obj, end = dec.raw_decode(out, i)
        except ValueError:
            end = i + 1
        else:
            if isinstance(obj, dict) and key in obj:
                best = obj
        i = out.find("{", end)
    return best


ASKED_MAY = ("status", "brief", "run", "out", "hook-stop")
TASK_MAY = ("tasks", "tell", "inbox", "reply", "claims")


def only_the_lead(a, root):
    """A model started by `ask` does its part. Judging, deciding and moving on belong to the lead."""
    role, _, home = os.environ.get("BONES_ROLE", "").partition("|")
    if home and root and os.path.realpath(home) == os.path.realpath(root) and a.cmd not in ASKED_MAY \
            and not (a.cmd == "check" and a.dry) and not (
                role.startswith("task ") and (a.cmd in TASK_MAY or a.cmd == "task" and a.do not in ("again", "allow")
                                              and a.ids == [role[5:]])):
        raise Stop([f"you are the {role}: bones.py {a.cmd} is for the lead"], "do your part and answer; use bones.py check --dry to rehearse")


def cmd_ask(a, root):
    """Send the brief to the model the user chose for this role and hand in its answer."""
    s, _ = load(root)
    name, command, env = role_config(a.role)
    prompt = brief_text(root, a.role, a.layer, only=a.only)
    if a.say:
        prompt += f"\n## From the {'worker' if a.role == 'diagnose' else 'lead'}\n\n{a.say}\n"
    if a.role != "worker":
        prompt += f"\nChange no file of the project. Notes and trial files go to {P(root, 'evidence')} or a temporary folder.\n"
    if a.role == "worker":
        before, start = manifest(root), 0
    else:
        with merging(root):  # not in the middle of a merge
            before, start = manifest(root), len(load_log(root))
    print(f"Asking {name} ({a.role}) ...")
    sys.stdout.flush()
    code, out = run_command(command, root, a.timeout, prompt, {**env, "BONES_ROLE": f"{a.role}|{root}"})
    n = keep_output(root, f"ask {a.role}: {name}", code, out)
    if code != 0 or not out.strip():
        show_output(n, out)
        raise Stop([f"{name} did not answer ({'timed out' if code is None else f'exit code {code}'})"],
                   f"fix the command in {roles_file()}, or use bones.py brief {a.role}")
    if a.role == "worker":
        touched = changed(before, manifest(root))
    else:  # tasks go on merging while a reviewer reads: that is not his doing
        with merging(root):
            after = manifest(root)
            merged = {f for e in load_log(root)[start:] if e["type"] == "task_done" for f in e["data"]["files"]}
        touched = [f for f in changed(before, after) if f not in merged]
        extra = [f for f in touched if f not in before]
        touched = [f for f in touched if f in before]
        if extra:  # his own notes are no reason to lose the review, and perhaps they are not his: nothing is moved or deleted
            print(f"New in the project since then: {', '.join(extra[:12])}. If {name} left it behind, delete it when the review is in")
    record(root, "asked", role=a.role, name=name)
    if a.role == "worker":
        show_output(n, out)
        print(f"{name} changed {len(touched)} file(s): {', '.join(touched[:12]) or 'none'}")
        print("NEXT: read the changes, then bones.py check --dry")
        return
    if touched:
        raise Stop([f"{name} changed {f} although it only had to look" for f in touched[:12]],
                   "undo these changes and give this role read-only tools")
    key = {"critic": "findings", "verifier": "verdicts", "diagnose": "cause"}[a.role]
    answer = find_json(out, key)
    if not answer:
        show_output(n, out)
        raise Stop([f"the answer has no JSON with {key!r}"], f"ask again, or read bones.py out {n}")
    answer["critic" if a.role == "diagnose" else "by"] = f"{a.role}: {name}"  # who it was is known here, not claimed
    os.makedirs(P(root, "replies"), exist_ok=True)
    path = P(root, "replies", f"{len(load_log(root)) + 1:04d}-{a.role}.json")
    write_json(path, answer)
    a.file = path
    try:
        {"critic": cmd_critic, "verifier": cmd_verdict, "diagnose": cmd_diagnose}[a.role](a, root)
    except Stop as e:
        if any(y in (e.next or "") for y in ("submit it again", "fix the verdict file", "fix the review file", "complete the diagnosis")):  # nobody but its author may change a review
            raise Stop(e.problems, f"bones.py ask {a.role} again: the answer was incomplete (it is in {path})") from None
        raise


# ------------------------------------------------------------------ tasks: many workers, one result
def W(root, *a):
    return P(root, "work", *a)


def card_of(c, tid):
    for x in layers_of(c):
        for t in tasks_of(x):
            if t["id"] == tid:
                return x["id"], t
    raise Stop([f"unknown task {tid}"], "bones.py tasks")


def ready_tasks(s, c):
    """Everything that waits for nothing, as far as resources and the limit allow."""
    cur = current(s)
    ts = tasks_of(layer_of(c, cur)) if cur else []
    state = {t["id"]: s["tasks"].get(t["id"], {}).get("state", "open") for t in ts}
    used = {u for t in ts if state[t["id"]] == "running" for u in t.get("uses", [])}
    free = c.get("max_parallel", MAX_PARALLEL) - sum(v == "running" for v in state.values())
    out, held = [], []
    chain = {k: i for i, k in enumerate(taskgraph.longest_chain(ts))}
    for t in sorted(ts, key=lambda t: chain.get(t["id"], len(ts))):  # what everything waits for goes first
        if state[t["id"]] != "open" or any(state[n] != "done" for n in t.get("needs", [])):
            continue
        if len(out) >= free or used & set(t.get("uses", [])):
            held.append(t["id"])
            continue
        out.append(t["id"])
        used |= set(t.get("uses", []))
    return out, held


def plan_facts(root, c):
    out = {}
    man = manifest(root, c.get("ignore", []))
    for x in layers_of(c):
        ts = tasks_of(x)
        if ts:
            out[x["id"]] = {
                "waves": taskgraph.waves(ts), "longest_chain": taskgraph.longest_chain(ts),
                "never_at_the_same_time": [f"{a['id']} and {b['id']} share {u}" for a, b in taskgraph.pairs(ts)
                                           for u in set(a.get("uses", [])) & set(b.get("uses", []))],
                "waits_without_visible_reason": [f"{b} for {a}" for a, b in taskgraph.needless(ts)],
                "waits_only_because_both_change_a_file": [f"{b} for {a}: {f}" for a, b, f in taskgraph.same_file(ts)],
                "whole_folders": [f"{t['id']} may change {p} ({n} files)" for t in ts for p in t.get("writes", [])
                                  for n in [sum(matches(f, [p]) for f in man)] if n > 5],
                "reads_a_file_others_change_at_the_same_time": sorted({
                    f"{y['id']} reads {f}, which {x['id']} shares" for a, b in taskgraph.pairs(ts) for x, y in ((a, b), (b, a))
                    for f in x.get("shares", []) if matches(f, y["reads"]) and f not in y.get("shares", [])}),
                "estimated_tokens": {t["id"]: size_of(root, t["reads"] + writes_of(t), man, c.get("read_fully", [])) for t in ts},
                "change_the_same_file_at_the_same_time": sorted({f"{', '.join(t['id'] for t in ts if f in t.get('shares', []))}: {f}" for a, b in taskgraph.pairs(ts)
                                                                 for f in a.get("shares", []) if f in b.get("shares", [])})}
    return out


def show_plan(root, c):
    for lid, x in plan_facts(root, c).items():
        n = sum(len(w) for w in x["waves"])
        print(f"  {lid}: {n} tasks, up to {min(max(len(w) for w in x['waves']), c.get('max_parallel', MAX_PARALLEL))} at the same time, in "
              f"{len(x['waves'])} wave(s): " + " | ".join(" ".join(w) for w in x["waves"]))
        wide, top = max(len(w) for w in x["waves"]), c.get("max_parallel", MAX_PARALLEL)
        if wide > top:
            print(f"    {wide - top} task(s) wait only because of max_parallel ({top}): raise it now, after the lock it needs a new review")
        print(f"    longest chain: {' -> '.join(x['longest_chain'])} (more agents cannot make it shorter)")
        for w in x["waits_without_visible_reason"]:
            print(f"    is this wait needed? {w}: they share no file")
        for w in x["waits_only_because_both_change_a_file"]:
            print(f"    is this wait needed? {w}. If they change different places: shares instead of needs")
        for w in x["whole_folders"]:
            print(f"    {w}: name the files it needs, the folder keeps others away from all of them")


@functools.lru_cache(maxsize=1)
def python_name():
    """The interpreter at work, by its short name if that leads to the same one. Another `python` may be too old, or a stub."""
    here = os.path.realpath(sys.executable or "")
    for x in ("python", "python3"):
        found = shutil.which(x)
        if found and os.path.realpath(found) == here:
            return x
    if not sys.executable:
        return "python"
    if os.name == "nt" and shutil.which("py"):  # the one name that works in every shell of Windows
        v = f"-{sys.version_info[0]}.{sys.version_info[1]}"
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            if subprocess.run(["py", v, "-c", ""], capture_output=True, timeout=20).returncode == 0:
                return f"py {v}"
    here = sys.executable.replace("\\", "/") if os.name == "nt" else sys.executable
    return f'"{here}"' if " " in here else here


def me(root):
    return f'{python_name()} "{os.path.abspath(__file__)}" --root "{root}"'


def prompt_line(root, tid):
    return f"  Run `{me(root)} brief task {tid}` and do exactly what it says."


def spawning(root):
    """Is a scheduler at work here?"""
    fd = try_lock(P(root, "spawn.lock"))
    if fd is None:
        return True
    unlock(fd)
    return False


def show_tasks(root, s, c):
    cur = current(s)
    ts = tasks_of(layer_of(c, cur)) if cur else []
    if not ts:
        raise Stop(["this layer has no tasks"], "bones.py status")
    ready, held = ready_tasks(s, c)
    for t in ts:
        x = s["tasks"].get(t["id"], {})
        st = x.get("state", "open")
        extra = "ready" if t["id"] in ready else "waits for a free place or resource" if t["id"] in held else \
            "waits for " + ", ".join(n for n in t.get("needs", []) if s["tasks"].get(n, {}).get("state") != "done")
        if st == "running" and x.get("left"):
            st = "handed over, needs a fresh worker"
        elif st == "running" and t.get("own_lead") and os.path.isfile(P(W(root, t["id"]), "log.jsonl")):
            with contextlib.suppress(Stop, KeyError, ValueError):
                si = state(W(root, t["id"]))
                st += ": its own plan is " + ("finished" if si["done"] else "stuck, the user has to decide" if si["escalated"] else
                                              f"at {current(si)}" if si["locked"] else "being made")
        print(f"  {t['id']:6} {st if st != 'open' else extra}{', failed ' + str(x['fails']) + 'x' if x.get('fails') else ''}"
              f": {t['goal']}")
    for m in waiting_for(s, "lead"):
        print(f"  message {m['n']}, {m['type']} from {m['from']}: {m['text']}  -> bones.py reply {m['n']} lead \"...\"")
    hurt = [k for k in s["broken"] if s["tasks"].get(k, {}).get("state") == "done"]
    if hurt:
        print(f"NEXT: bones.py task again {hurt[0]} --why \"its check fails in the project and holds up the others\"")
        return
    running = [t["id"] for t in ts if s["tasks"].get(t["id"], {}).get("state") == "running"]
    if via_command("worker") and (ready or running) and waiting_for(s, "lead") and not spawning(root):
        print("NEXT: answer the messages to you, then bones.py spawn")
    elif via_command("worker") and (ready or running):
        print("NEXT: bones.py wait (spawn is at work); answer questions, then wait again" if spawning(root) else
              "NEXT: bones.py spawn (in the background if your shell stops long commands)")
    elif ready:
        print(("NEXT: answer the messages to you, then " if waiting_for(s, "lead") else "NEXT: ") + f"bones.py task start {' '.join(ready)}")
        if running:
            print(f"  (at work: {', '.join(running)})")
    elif any(s["tasks"][k].get("left") for k in running):
        print("NEXT: start a fresh worker for each task that was handed over; it goes on in the same copy:")
        for tid in running:
            if s["tasks"][tid].get("left"):
                print(prompt_line(root, tid))
    elif running:
        print(f"NEXT: answer open messages, then bones.py wait, again and again until {', '.join(running)} hand in; meanwhile "
              "change nothing in their files. If a worker has ended without handing in, start a fresh one, it goes on in the same copy:")
        for tid in running:
            print(prompt_line(root, tid))
    elif waiting_for(s, "lead"):
        print("NEXT: answer the messages to you, then bones.py check")
    elif s["repair"] == cur:
        print("NEXT: every task is done, but the layer is not right yet: " + REPAIR)
    else:
        print("NEXT: every task is done. bones.py check")


def via_command(role):
    try:
        return bool(role_entry(role).get("command"))
    except Stop:
        return False


def link_dir(src, dst):
    try:
        os.symlink(src, dst, target_is_directory=True)
    except (OSError, NotImplementedError):  # Windows without the right to make links: a junction needs none
        with contextlib.suppress(Exception):
            import _winapi
            _winapi.CreateJunction(src, dst)


def copy_project(root, dst):
    for base, dirs, files in os.walk(root):
        rel = os.path.relpath(base, root)
        to = dst if rel == "." else os.path.join(dst, rel)
        os.makedirs(to, exist_ok=True)
        for d in list(dirs):
            full = os.path.join(base, d)
            if d in LINK_DIRS:
                link_dir(os.path.realpath(full), os.path.join(to, d))
            elif os.path.islink(full):
                with contextlib.suppress(OSError):
                    os.symlink(os.readlink(full), os.path.join(to, d), target_is_directory=True)
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not os.path.islink(os.path.join(base, d))]
        for f in files:
            with contextlib.suppress(OSError):
                if not stat.S_ISREG(os.stat(os.path.join(base, f), follow_symlinks=False).st_mode) and not os.path.islink(os.path.join(base, f)):
                    continue
            if f == ".git":  # a worktree or submodule: git in the copy would act on the original
                continue
            try:
                shutil.copy2(os.path.join(base, f), os.path.join(to, f), follow_symlinks=False)
            except FileNotFoundError:
                if os.path.lexists(os.path.join(base, f)):
                    raise Stop([f"{os.path.join(rel, f)} cannot be copied to {to}: the path is too long for this system"],
                               "move the project to a shorter path, or allow long paths in Windows") from None


def remove_tree(path):
    def unlock(fn, p, _):  # Windows does not delete read-only files
        with contextlib.suppress(OSError):
            os.chmod(p, 0o700)
            fn(p)
    if os.path.isdir(path):
        shutil.rmtree(path, onerror=unlock)


def drop_copy(root, tid):
    remove_tree(W(root, tid))
    for f in os.listdir(W(root)) if os.path.isdir(W(root)) else []:
        if re.match(re.escape(tid) + r"\.[0-9a-f]{16}\.json$", f):
            with contextlib.suppress(OSError):
                os.remove(W(root, f))
    for x in ("theirs", "base", "merged", "mine"):
        remove_tree(W(root, f"{tid}.{x}"))


def keep_base(root, tid, files, src):
    """The version a task started from, for a later merge line by line."""
    for f in files:
        a = os.path.join(src, f)
        with contextlib.suppress(OSError):
            if os.path.isfile(a) and not os.path.islink(a) and os.path.getsize(a) < BIG_FILE:
                put_file(root, a, W(root, f"{tid}.base", f))


def origin(root, tid, f, h):
    """The text a task started from: kept for its own files, otherwise wherever that version still exists."""
    for x in (W(root, f"{tid}.base", f), os.path.join(root, f), P(root, "versions", str(h))):
        if os.path.isfile(x) and not os.path.islink(x) and file_hash(x) == h:
            return x
    return None


def merge_file(root, tid, f, h):
    """Join the task's version of a file with the project's: (path of the result, conflicts). None if that is impossible."""
    mine, theirs, old = os.path.join(W(root, tid), f), os.path.join(root, f), h and origin(root, tid, f, h)
    if not all(os.path.isfile(x) and not os.path.islink(x) for x in (mine, theirs)) or h and not old \
            or max(map(os.path.getsize, (mine, theirs))) > BIG_FILE:
        return None
    parts = []
    for x in (old, mine, theirs):
        if not x:
            parts.append(b"")  # both have made this file
            continue
        with open(x, "rb") as fh:
            parts.append(fh.read())
    got = textmerge.merge_bytes(*parts, names=(f"yours ({tid})", OTHER_SIDE))
    if got is None:
        return None
    dst = W(root, f"{tid}.merged", f)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, "wb") as fh:
        fh.write(got[0])
    shutil.copymode(theirs, dst)
    return dst, got[1]


def markers(tid, path):
    """Is a merge in this file still unsettled?"""
    with contextlib.suppress(OSError), open(path, "rb") as fh:
        data = fh.read()
        return any(re.search(rb"(?m)^" + re.escape(x), data) for x in (
            f"<<<<<<< yours ({tid})".encode(), textmerge.MIDDLE, f">>>>>>> {OTHER_SIDE}".encode()))
    return False


def runs(path):
    """Is it marked as a program? Windows does not know that."""
    return os.name != "nt" and os.path.isfile(path) and bool(os.stat(path).st_mode & 0o100)


def set_runs(path, yes):
    if os.name != "nt" and os.path.isfile(path) and runs(path) != yes:
        m = os.stat(path).st_mode
        os.chmod(path, m | (m & 0o444) >> 2 if yes else m & ~0o111)


def flipped(root, tid):
    """Files whose program mark the task has changed."""
    b = W(root, f"{tid}.base")
    out = []
    for d, _, fs in os.walk(b):
        for f in fs:
            rel = os.path.relpath(os.path.join(d, f), b).replace(os.sep, "/")
            if os.path.isfile(os.path.join(W(root, tid), rel)) and runs(os.path.join(d, f)) != runs(os.path.join(W(root, tid), rel)):
                out.append(rel)
    return out


def other_ends(root, tid):
    """Files in which the task changed nothing but the line ends."""
    b, out = W(root, f"{tid}.base"), []
    for d, _, fs in os.walk(b):
        for f in fs:
            old = os.path.join(d, f)
            rel = os.path.relpath(old, b).replace(os.sep, "/")
            new = os.path.join(W(root, tid), rel)
            with contextlib.suppress(OSError):
                if not os.path.islink(new) and os.path.getsize(old) != os.path.getsize(new) and file_hash(old) == file_hash(new):
                    out.append(rel)
    return out


def their_lines(root, tid, f, old, merged):
    """What a sync brought into a file of the task: lines that came and lines that went, as far as they can be told apart."""
    def lines(x):
        if not x:
            return set()
        with open(x, "rb") as fh:
            data = fh.read()
        data = re.sub(rb"(?ms)^<<<<<<< yours \([^\n]*\n.*?^>>>>>>> [^\n]*(\n|\Z)", b"", data)  # still to be settled
        return {y.strip()[:300] for y in data.splitlines() if len(y.strip()) > 2}
    was, here, now, mine = lines(old), lines(os.path.join(root, f)), lines(merged), lines(os.path.join(W(root, tid), f))
    came, gone = (here - was) & now, (was - here) - now - (mine - was)
    return {k: sorted(x.decode("utf-8", "replace") for x in v)[:400] for k, v in (("came", came), ("gone", gone))}


def links_in(top):
    out = set()
    for base, dirs, files in os.walk(top):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        out |= {os.path.relpath(os.path.join(base, x), top).replace(os.sep, "/") for x in dirs + files
                if os.path.islink(os.path.join(base, x))}
    return out


def journal(root):
    return P(root, "merge.json")


def put_file(root, src, dst):
    """All or nothing, and with a new time: tools that compare times and sizes must notice the change."""
    old = os.path.getmtime(dst) if os.path.exists(dst) else 0
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    os.makedirs(W(root), exist_ok=True)
    tmp = W(root, f"part-{os.getpid()}-{threading.get_ident()}")
    shutil.copy2(src, tmp)
    t = time.time()
    t = t if int(t) > int(old) else int(old) + 1  # some tools look only at whole seconds
    os.utime(tmp, (t, t))
    os.replace(tmp, dst)


def put_back(root, j, all_of_it=False):
    """Undo a merge: every file as it was, new files and folders gone. What somebody edited since then stays, unless the
    merge is still going on (all_of_it): then it was a check that wrote, and what it wrote is saved beside."""
    kept = []
    now = {f: file_hash(os.path.join(root, f)) if os.path.isfile(os.path.join(root, f)) else None for f in j["was"]}
    foreign = [f for f in j["was"] if now[f] not in (j["was"][f], j["new"][f])]
    if all_of_it:
        for f in foreign:
            if now[f] is not None:
                put_file(root, os.path.join(root, f), P(root, "evidence", f"{j['task']}-written-meanwhile", f))
                print(f"{f} was changed in the project during the merge, by a check or by hand. It is as before the merge again; "
                      f"what was written is in {P(root, 'evidence', j['task'] + '-written-meanwhile', f)}")
    else:
        kept = foreign
    for f in j["was"]:
        if j["was"][f] is None and now[f] is not None and f not in kept:
            os.remove(os.path.join(root, f))
    for d in sorted(j["new_dirs"], key=len, reverse=True):
        with contextlib.suppress(OSError):
            os.rmdir(os.path.join(root, d))
    for f in j["was"]:  # after the removals: on some disks A.py and a.py are the same file
        full, saved = os.path.join(root, f), W(root, f"{j['task']}.undo", f)
        if j["was"][f] is not None and f not in kept and os.path.isfile(saved) and (
                not os.path.isfile(full) or file_hash(full) != j["was"][f] or runs(full) != runs(saved)):
            put_file(root, saved, full)
    return kept


def was_merged(root, j):
    return any(e["type"] == "task_done" and e["n"] > j["n"] and e["data"]["task"] == j["task"] for e in load_log(root))


def close_journal(root, j):
    """The journal goes first: without it nobody looks for the saved files."""
    with contextlib.suppress(FileNotFoundError):
        os.remove(journal(root))
    shutil.rmtree(W(root, f"{j['task']}.undo"), ignore_errors=True)


@contextlib.contextmanager
def merging(root):
    """One change of the project at a time. A merge that was killed half way is undone by whoever comes next."""
    with log_lock(root, "merge.lock", 7200):
        if os.path.isfile(journal(root)):
            j = read_json(journal(root), "merge journal")
            if not was_merged(root, j):
                kept = put_back(root, j)
                print(f"The merge of {j['task']} had been interrupted; it was undone. Its copy is complete, hand it in again.")
                if kept:
                    safe = P(root, "evidence", f"{j['task']}-before-the-merge")
                    shutil.copytree(W(root, f"{j['task']}.undo"), safe, dirs_exist_ok=True) if os.path.isdir(
                        W(root, f"{j['task']}.undo")) else None
                    print(f"Edited since then and therefore left alone: {', '.join(kept)} (the version before the merge is in {safe})")
            close_journal(root, j)
        yield


def load_tasks(root):
    """For everybody who works on a task: the locked plan counts, also while the lead prepares a change of it."""
    s = state(root)
    if s["stopped"]:
        raise Stop(["the user stopped this work"], "end")
    if not s["lock_hash"]:
        raise Stop(["the plan is not locked"], "bones.py status")
    c = read_json(P(root, "contract.locked.json"), "locked contract")
    if digest(c) != s["lock_hash"]:
        raise Stop(["contract.locked.json was changed by hand"], "tell the lead")
    return s, c


def start_task(root, tid):
    """A copy of its own, so that nobody sees half-finished work of others."""
    with merging(root):  # do not copy in the middle of a merge
        s, c = load_tasks(root)
        require_locked(s, c)
        lid, _ = card_of(c, tid)
        if s["tasks"].get(tid, {}).get("state") == "running":
            raise Stop([f"{tid} is already running"], f"bones.py brief task {tid}")
        if tid not in ready_tasks(s, c)[0]:
            raise Stop([f"{tid} cannot start now"], "bones.py tasks")
        if os.path.isdir(W(root, tid)) and os.listdir(W(root, tid)):  # unfinished work whose card was changed: never thrown away silently
            n = next(i for i in range(1, 10_000) if not os.path.exists(W(root, f"{tid}.old{i}")))
            try:
                os.replace(W(root, tid), W(root, f"{tid}.old{n}"))
            except OSError as x:
                raise Stop([f"the old copy of {tid} cannot be moved: {x}"],
                           f"close every program and shell that uses {W(root, tid)}") from None
            print(f"The earlier unfinished copy of {tid} is kept in {W(root, f'{tid}.old{n}')}")
        drop_copy(root, tid)
        copy_project(root, W(root, tid))
        base = manifest(W(root, tid), c.get("ignore", []))
        write_json(W(root, f"{tid}.{digest(base)}.json"), base)
        may = writes_of(card_of(c, tid)[1], s)
        keep_base(root, tid, [f for f in base if matches(f, may)], W(root, tid))
        record(root, "task_start", task=tid, layer=lid, base=digest(base))


def running_task(root, tid):
    s, c = load_tasks(root)
    lid, t = card_of(c, tid)
    x = s["tasks"].get(tid, {})
    if x.get("state") != "running":
        raise Stop([f"{tid} is not running" + (" (not started, or the lead has changed its card)" if not x or x.get("new_card") else "")],
                   "end your work and tell the lead; for the lead: bones.py tasks")
    if lid in s["closed"]:
        raise Stop([f"{lid} is closed: work on {tid} is no longer taken"], "end")
    if s["locked"] and current(s) != lid:
        raise Stop([f"{current(s)}, on which {tid} rests, is open again: nothing is merged before it is closed"],
                   "your copy stays; tell the lead and end. A fresh worker goes on with it later")
    if x["fails"] >= MAX_ROUNDS:
        raise Stop([f"{tid} failed {MAX_ROUNDS} times: the cause is probably not where you are looking"],
                   "stop repairing and tell the lead: bones.py status")
    base = read_json(W(root, f"{tid}.{x['base']}.json"), "snapshot of the task")
    if digest(base) != x["base"]:
        raise Stop([f"the snapshot of {tid} was changed by hand"], f"bones.py task again {tid} --why \"...\"")
    return s, c, lid, t, x, {k: v for k, v in base.items() if not matches(k, c.get("ignore", []))}


def news_for(root, s, c, tid, mine, at_the_merge=False):
    """What others merged since this task started that its work depends on: declared, or mentioned in its files.
    Files in `shares` are joined at the merge itself and proven there; only who declares them in `reads` has to look first."""
    _, t = card_of(c, tid)
    fresh = {f: m["task"] for m in s["merges"] if m["n"] > s["tasks"][tid]["since"] and m["task"] != tid for f in m["files"]
             if f not in m["shared"] or not at_the_merge and matches(f, t["reads"]) and f not in t.get("shares", [])}
    out = []
    if not at_the_merge:  # lines both changed: better known before a slow check than after it
        for m in s["merges"]:
            for f in m["shared"]:
                if m["n"] > s["tasks"][tid]["since"] and m["task"] != tid and f in mine and f not in dict(out):
                    base = read_json(W(root, f"{tid}.{s['tasks'][tid]['base']}.json"), "snapshot of the task")
                    got = merge_file(root, tid, f, base.get(f))
                    if not got or got[1]:
                        out.append((f, " and ".join(dict.fromkeys(y["task"] for y in s["merges"] if f in y["files"] and y["task"] != tid
                                                                  and y["n"] > s["tasks"][tid]["since"]))))
    if not fresh:
        return out
    said, base = "", read_json(W(root, f"{tid}.{s['tasks'][tid]['base']}.json"), "snapshot of the task")
    for f in mine:
        full, old = os.path.join(W(root, tid), f), base.get(f) and origin(root, tid, f, base[f])
        if os.path.isfile(full) and os.path.getsize(full) < BIG_FILE:
            was = set()
            if old:
                with open(old, encoding="utf-8", errors="ignore") as fh:
                    was = set(fh)
            with open(full, encoding="utf-8", errors="ignore") as fh:
                said += "".join(x for x in fh if x not in was) + "\n"  # only what this task has written itself
    for f, who in sorted(fresh.items()):
        stem = os.path.splitext(os.path.basename(f))[0]
        named = len(stem) >= 4 and stem.lower() not in COMMON_NAMES and re.search(rf"\b{re.escape(stem)}\b", said)
        if f not in dict(out) and (matches(f, t["reads"]) and f not in t.get("shares", []) or named or f in mine):
            out.append((f, who))
    return out


def fail_task(root, tid, lid, problems):
    record(root, "task_fail", task=tid, layer=lid, problems=[p[:900] for p in problems])
    s = replay(load_log(root))
    n = s["tasks"][tid]["fails"]
    raise Stop(problems, f"repair it in your copy and hand it in again ({MAX_ROUNDS - n} attempt(s) left)" if n < MAX_ROUNDS else
               "stop repairing: the cause is probably outside this task. Tell the lead")


def tail_of(r):
    return f"{r['why']}" + (f"\n{r['tail']}" if r["tail"] else "")


def nested_problems(root, t, tid):
    """A task with its own lead is a bones-first task of its own, in its copy."""
    ws = W(root, tid)
    if not os.path.isfile(P(ws, "log.jsonl")):
        return [f"{tid} has own_lead: open a bones-first task in its copy and finish it"] if t.get("own_lead") else []
    s, c = load(ws)
    if t.get("own_lead") and c.get("size") == "small":
        return [f"{tid} was given its own lead because it is too large for one agent; a task of size small is no split"]
    now = manifest(ws, c.get("ignore", []))  # files that came in with a sync may differ, its own may not
    if not s["done"] or any(now.get(f) != h and s["synced"].get(f, 0) != now.get(f) for f, h in s["done"]["work"].items()):
        return ["the bones-first task inside the copy is not finished" if not s["done"] else
                "files were changed after the task inside the copy was finished: reopen its layer, check, finish"]
    return []


def section(path, title):
    """The points under one heading of a report."""
    with open(path, encoding="utf-8") as fh:
        part = fh.read().split(f"## {title}", 1)
    return [x[2:] for x in part[1].split("\n## ")[0].split("\n") if x.startswith("- ")] if len(part) > 1 else []


def prove(k, root, keep_in=None):
    """A check that was stopped from outside says nothing about the work."""
    r = run_criterion(k, root, keep_in)
    if STOPPED.is_set():
        raise Stop(["stopped from outside; nothing was counted"], "start it again, the copies are complete")
    return r


def finish_task(root, tid, kept=""):
    """Own proof first, then the merge: one at a time, with the finished checks. A merge that breaks something is undone."""
    s, c, lid, t, x, base = running_task(root, tid)
    ws, ign = W(root, tid), c.get("ignore", [])
    now = manifest(ws, ign)
    chmod = [f for f in flipped(root, tid) if f in now]
    mine = sorted({*changed(base, now), *chmod, *other_ends(root, tid)})
    dark = [f for f in mine if now.get(f) == UNREADABLE]
    if dark:
        raise Stop([f"{f} in the copy cannot be read" for f in dark], "close the program that holds it, or repair its rights")
    links = [f for f in sorted(links_in(ws) - links_in(root)) if f in base or matches(f, writes_of(t, s))]
    if links:
        raise Stop([f"{f} is a link: a task hands in plain files" for f in links[:12]], "put the file itself there, or ask the lead")
    out = [f for f in mine if not matches(f, writes_of(t, s))]
    main = manifest(root, ign)
    free = [f for f in out if matches(f, c["in_scope"]) and not matches(f, c.get("prepared", []))
            and not any(matches(f, touch_of(y)) for y in layers_of(c)) and main.get(f) != now.get(f)]
    if free:  # nobody else has it on a card: asking would only cost a round. If two tasks do this, their lines are joined
        record(root, "task_allow", task=tid, files=free, why="the work needed it, and it is on no card")
        s, c, lid, t, x, base = running_task(root, tid)
        out = [f for f in out if f not in free]
    if out and all(main.get(f) == now.get(f) for f in out):
        raise Stop([f"{f} in your copy is newer than your start: a sync was interrupted" for f in out[:12]],
                   f"bones.py task sync {tid}")
    if out:
        low = [p.lower() for p in writes_of(t, s)]
        raise Stop([f"{tid} changed {f}, which is not in writes of its card" + (
            " (the card writes it with other capital letters)" if matches(f.lower(), low) else "") for f in out[:12]],
                   f"copy the original from {root} over it, or ask the lead: bones.py tell {tid} question \"...\"")
    before = any(e["type"] == "task_done" and e["data"]["task"] == tid and e["data"].get("card") in (card_digest(t), digest(t)) for e in load_log(root))
    if not mine and not before and not any(matches(f, writes_of(t, s)) for f in changed(baseline(root, c), now)):
        raise Stop([f"{tid} changed nothing"], "do the work in " + ws)
    same = [f for f, h in x.get("conflicts", {}).items() if now.get(f) == h]
    if same and len(kept.strip()) < 15:
        raise Stop([f"both you and another task changed {f}, and your version is still the one from before the sync" for f in same],
                   f"take over what matters from {W(root, tid + '.theirs')}; to drop everything they did in it: "
                   f"bones.py task done {tid} --kept \"why their change is not needed\"")
    left = [f for f in mine if markers(tid, os.path.join(ws, f))]
    if left:
        raise Stop([f"{f} still has the markers of the merge" for f in left], "settle these places, then hand in again")
    lost = {}
    for f, d in x.get("brought", {}).items():
        full = os.path.join(ws, f)
        if f in mine and os.path.isfile(full) and len(kept.strip()) < 15:
            with open(full, "rb") as fh:
                have = {y.strip()[:300].decode("utf-8", "replace") for y in fh.read().splitlines()}
            gone = [y for y in d["came"] if y not in have]
            start = W(root, f"{tid}.base", f)
            if 0 < len(gone) <= 50 and os.path.isfile(start):  # worked on, not thrown away: this task wrote a line much like it
                with open(start, "rb") as fh:
                    began = {y.strip()[:300].decode("utf-8", "replace") for y in fh.read().splitlines()}
                missing = sorted(began - have)[:3000]
                for y in sorted(have - began - set(d["gone"]))[:300]:  # each new line stands for the one line it is most like
                    like = difflib.get_close_matches(y, missing, 1, 0.6)
                    if like:
                        missing.remove(like[0])
                gone = [y for y in gone if y in missing or len(missing) == 3000]
            gone += [y for y in d["gone"] if y in have]
            if gone:
                lost[f] = gone
    if lost:
        raise Stop([f"{f}: the last sync brought changes of others which your version undoes, for example: {v[0][:120]!r}"
                    + (f" and {len(v) - 1} more" if len(v) > 1 else "") for f, v in lost.items()],
                   f"read the file in your copy again and keep their work; if it has to go: bones.py task done {tid} "
                   "--kept \"why their change is not needed\"")
    open_ = waiting_for(s, tid)
    if open_:
        raise Stop([f"message {m['n']} ({m['type']} from {m['from']}) has no answer: {m['text']}" for m in open_],
                   f"read them, adapt the work if needed, then bones.py reply N {tid} \"what it means for your work\"")
    if "sources" in rules_of(c) and not os.path.isfile(P(root, "claims", f"{tid}.json")):
        raise Stop([f"the facts of {tid} have no sources yet"],
                   f"bones.py claims --from {tid} --add FILE (the brief shows the fields; without facts: {{\"claims\": []}})")
    p = nested_problems(root, t, tid)
    if p:
        raise Stop(p, f"{me(ws)} status")

    def ask_sync(news):
        raise Stop([(f"{who} has changed {f} since you started, and your work relies on it" if " and " not in who else
                     f"{who} have changed {f} since you started") + (": in places you have changed too" if f in mine else "") for f, who in news],
                   f"bones.py task sync {tid}, look at the change, then hand in again")

    news = news_for(root, s, c, tid, mine)
    if news:
        ask_sync(news)
    taken, told = [], []
    if any(m["n"] > x["since"] and m["task"] != tid for m in s["merges"]):  # nothing to look at: take it over, prove the whole here
        told, taken = sync_task(root, tid)
        settled = x.get("conflicts", {})
        s, c, lid, t, x, base = running_task(root, tid)
        now = manifest(ws, ign)
        chmod = [f for f in flipped(root, tid) if f in now]
        mine = sorted({*changed(base, now), *chmod, *other_ends(root, tid)})
        left = [f for f in mine if markers(tid, os.path.join(ws, f)) or x.get("conflicts", {}).get(f) != settled.get(f)]
        if left:
            raise Stop([f"{f} was changed by another task at the same places meanwhile" for f in left],
                       "settle it in your copy, then hand in again")
    was, before_check = x["base"], now
    t0 = time.time()
    r = prove(t, ws, root)
    took = time.time() - t0
    slow = took > SLOW
    if not r["ok"]:
        fail_task(root, tid, lid, [f"the check of {tid} fails in its own copy: {tail_of(r)}"] + (
            ["before the check your copy was brought up to date, so read these files again before you edit them:\n" + "\n".join(told[:30])]
            if told and taken else []))
    with merging(root):
        s, c, lid, t, x, base = running_task(root, tid)
        now = manifest(ws, ign)
        if x["base"] != was:
            raise Stop([f"{tid} was synced while its check ran"], f"bones.py task done {tid}")
        if now != before_check:
            left = [f for f in changed(base, now) if f not in mine]
            if not left:
                raise Stop([f"{f} was changed while the check ran, so it is not proven" for f in changed(before_check, now)[:12]],
                           f"bones.py task done {tid} again, and leave the copy alone until it answers")
            raise Stop([f"the check of {tid} itself writes {f}" for f in left[:8]] or ["files changed during the check"],
                       "let checks write outside the project, or put generated files into ignore (the lead amends)")
        news = news_for(root, s, c, tid, mine, at_the_merge=True)
        if news:
            ask_sync(news)
        # true without this work? Then it proves nothing. A slow check is not tested for that, and the report says so
        weak = x.get("weak") if before else None if slow else prove(t, root)["ok"]
        main = manifest(root, ign)
        clash, joined = [], {}
        for f in mine:
            if main.get(f) not in (base.get(f), now.get(f)):
                got = merge_file(root, tid, f, base.get(f))
                if got and not got[1]:
                    joined[f] = got[0]
                else:
                    clash.append(f)
        alike = not joined and not ign and all(main.get(f) in (base.get(f), now.get(f)) for f in {*main, *base})  # nothing new since the copy
        if clash:
            raise Stop([f"{f} was changed in the project meanwhile" for f in clash], f"bones.py task sync {tid}")
        ts = tasks_of(layer_of(c, lid))
        busy = {u for k in ts if k["id"] != tid and s["tasks"].get(k["id"], {}).get("state") == "running" for u in k.get("uses", [])}
        dirs = set()
        for f in mine:
            d = os.path.dirname(f)
            while d and not os.path.isdir(os.path.join(root, d)):
                dirs.add(d)
                d = os.path.dirname(d)
        j = {"task": tid, "n": len(load_log(root)), "new_dirs": sorted(dirs), "was": {f: main.get(f) for f in mine},
             "new": {f: file_hash(joined[f]) if f in joined else now.get(f) for f in mine}}
        shutil.rmtree(W(root, f"{tid}.undo"), ignore_errors=True)
        for f in mine:
            if main.get(f) is not None:
                put_file(root, os.path.join(root, f), W(root, f"{tid}.undo", f))
        write_json(journal(root), j)  # from here on a kill is repaired by whoever merges next
        bad, later, t0 = {}, 0, time.time()
        try:
            for f in sorted(mine, key=lambda f: f in now):  # first what goes away: a folder may become a file
                dst = os.path.join(root, f)
                if f in now:
                    prog = runs(os.path.join(ws, f)) if f in chmod or f not in main else runs(dst)
                    put_file(root, joined.get(f) or os.path.join(ws, f), dst)
                    set_runs(dst, prog)
                elif os.path.isfile(dst):
                    os.remove(dst)
                    with contextlib.suppress(OSError):
                        os.removedirs(os.path.dirname(dst))
            linked = {k for k, up in taskgraph.ancestors(ts).items() if tid in up}
            done = [k for k in ts if k["id"] == tid or s["tasks"].get(k["id"], {}).get("state") == "done"]
            others = [k for k in done if k["id"] != tid and k["id"] not in replaced([t]) and k["id"] not in s["retired"]]
            if slow:  # proven a moment ago in its copy, with everything merged until then
                later += not alike
            else:
                r = prove(t, root)
                if not r["ok"]:
                    bad[tid] = tail_of(r)
            near, spent, part = set(t.get("shares", [])), 0.0, []
            for k in sorted(others, key=lambda k: (k["id"] not in linked, not near & set(k.get("shares", [])))):
                long = s["tasks"][k["id"]].get("took")
                long = SLOW if long is None else long
                if busy & set(k.get("uses", [])) or long > SLOW or spent + long / TOGETHER > MERGE_BUDGET:
                    later += 1
                    continue
                spent += long / TOGETHER
                part.append(k)
            if bad:
                part = []
            fine = run_together(part, root)
            if STOPPED.is_set():
                raise Stop(["stopped from outside; nothing was counted"], "start it again, the copies are complete")
            for k in part:
                if k["id"] not in fine:
                    r = prove(k, root)
                    if not r["ok"]:
                        bad[k["id"]] = tail_of(r)
            if not bad:
                inner, open_points, alone = P(ws, "REPORT.md"), [], None
                if os.path.isfile(P(ws, "log.jsonl")):
                    si = state(ws)
                    alone = si["alone"] if si["alone"] and not si["unreviewed_ok"] else None
                if os.path.isfile(inner):
                    shutil.copy2(inner, P(root, "evidence", f"{tid}-REPORT.md"))
                    open_points = section(inner, "Not proven") + section(inner, "Noticed, not changed")
                    open_points = [y for y in open_points if not y.startswith("nothing: every criterion")]
                record(root, "task_done", task=tid, layer=lid, files=mine, weak=weak, open=open_points,
                       shared=[f for f in mine if f in t.get("shares", []) or any(f in y.get("allowed", []) for y in s["tasks"].values())],
                       kept=kept if kept.strip() else None, replaces=t.get("replaces", []), card=card_digest(t), alone=alone,
                       hashes=j["new"], took=round(took, 2))
        finally:  # the log decides, also when a signal came right after the entry
            if not was_merged(root, j):
                put_back(root, j, all_of_it=True)
            elif any(k["id"] != tid and s["tasks"].get(k["id"], {}).get("state") == "running" for k in ts):
                for f in mine:  # others started from this version: a later merge line by line needs it
                    if main.get(f) and not os.path.isfile(P(root, "versions", main[f])):
                        with contextlib.suppress(OSError):
                            put_file(root, W(root, f"{tid}.undo", f), P(root, "versions", main[f]))
            else:
                shutil.rmtree(P(root, "versions"), ignore_errors=True)
            close_journal(root, j)
        if not bad:
            last, saved = manifest(ws, ign), True
            if last != now:  # somebody went on writing in the copy while it was handed in
                n = next(i for i in range(1, 10_000) if not os.path.exists(W(root, f"{tid}.old{i}")))
                try:
                    shutil.copytree(ws, W(root, f"{tid}.old{n}"), symlinks=True)
                except OSError as y:
                    saved = False
                    print(f"The copy of {tid} was changed while it was handed in, and saving it failed ({y}): look at {ws} now")
                else:
                    print(f"{', '.join(changed(now, last)[:8])} changed in the copy while it was handed in; that is not in the "
                          f"project. The copy is kept in {W(root, f'{tid}.old{n}')}")
            if saved:
                drop_copy(root, tid)
                with contextlib.suppress(OSError):  # the shell of the worker still stands here; without a folder its next command fails
                    os.mkdir(W(root, tid))
        if bad:  # whose fault is it? Without the merge the same check has to pass
            card = {k["id"]: k for k in ts}
            broken = [k for k in bad if k != tid and not prove(card[k], root)["ok"]]
    if bad and broken and len(broken) == len(bad):
        if not set(broken) <= set(load_tasks(root)[0]["broken"]):  # say it once
            record(root, "tell", **{"from": tid, "type": "blocked", "to": ["lead"], "broken": broken,
                                    "text": f"the check of {', '.join(broken)} fails in the project even without my work"})
        raise Stop([f"the check of {k} fails in the project, also without {tid}: this is not your fault" for k in broken],
                   f"end; the lead knows. For the lead: bones.py task again {broken[0]} --why \"...\", then hand in {tid} again")
    if bad:
        fail_task(root, tid, lid, [f"works alone, fails together: the check of {k} fails in the project with the work of {tid}: {why}"
                                   for k, why in bad.items()] +
                  [f"the merge was undone. bones.py task sync {tid} brings the work of the others into your copy, so that you "
                   "can see the failure"])
    s, c = load_tasks(root)
    ready = ready_tasks(s, c)[0]
    return [f"{tid} is done and merged: {len(mine)} file(s)."
            + (f" Not on its card, but free: {', '.join(free)}." if free else "")
            + (f" Joined line by line with the work of others: {', '.join(sorted({*joined, *taken}))}." if joined or taken else "")
            + (f" {later} other check(s) wait for bones.py check." if later else "")
            + ("".join(f" Your question {m['n']} had no answer yet; what you assumed instead belongs into your last lines."
                       for m in s["msgs"] if m["from"] == tid and m["type"] in ("question", "blocked") and not m["replies"]))
            + (f" Warning for the lead: the check of {tid} passed before this work too, so it proves little." if weak else "")] + \
        ([f"Now ready: {' '.join(ready)}"] if ready else [])


def sync_task(root, tid):
    """Bring what others have merged into the copy. Own changes stay. Where both changed a file, the texts are joined; lines both
    changed stand between markers in the copy itself, so that nothing of either side can get lost unnoticed."""
    s, c, lid, t, x, base = running_task(root, tid)
    ws, ign = W(root, tid), c.get("ignore", [])
    left = [f for f in base if markers(tid, os.path.join(ws, f))]
    if left:
        raise Stop([f"{f} still has the markers of the last sync" for f in left], "settle these places first, then sync again")
    with merging(root):
        main, now = manifest(root, ign), manifest(ws, ign)
        mine, lines, both, fresh, joined = changed(base, now), [], {}, {}, []
        own = {f: runs(os.path.join(ws, f)) for f in flipped(root, tid)}
        ends = {}
        for f in other_ends(root, tid):
            with open(os.path.join(ws, f), "rb") as fh:
                ends[f] = b"\r\n" if b"\r\n" in fh.read() else b"\n"
        brought = dict(x.get("brought", {}))
        dark = [f for f in changed(base, main) if main.get(f) == UNREADABLE]
        for f in [f for f in dark if not matches(f, writes_of(t, s) + t["reads"])]:  # nothing to do with this task: leave it out
            dark.remove(f)
            main.pop(f)
            if f in base:
                main[f] = base[f]
            lines.append(f"  {f} cannot be read in the project now and was left out")
        if dark:
            raise Stop([f"{f} in the project cannot be read now" for f in dark], f"bones.py task sync {tid}, a little later")
        old = {f: h for f, h in x.get("conflicts", {}).items() if now.get(f) == h}  # seen, but not settled yet
        for f in sorted(changed(base, main), key=lambda f: f in main):  # first what goes away: a folder may become a file
            src, dst = os.path.join(root, f), os.path.join(ws, f)
            if f not in mine or main.get(f) == now.get(f):
                brought.pop(f, None)
            if f in mine and main.get(f) == now.get(f):
                fresh[f] = main.get(f)
            elif f not in mine and f in main:
                if os.path.isdir(dst) or any(os.path.isfile(os.path.join(ws, *f.split("/")[:k])) for k in range(1, f.count("/") + 1)):
                    raise Stop([f"in the project {f} is now a file, in your copy a folder, or the other way round"],
                               f"not needed any more? delete yours in the copy and sync again. Otherwise bones.py task handover {tid} "
                               "--note \"...\": the lead decides which one stays")
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                put_file(root, src, dst)
                if f in ends:  # the task had changed the line ends and nothing else
                    with open(dst, "rb") as fh:
                        data = fh.read().replace(b"\r\n", b"\n").replace(b"\n", ends[f])
                    with open(dst, "wb") as fh:
                        fh.write(data)
                lines.append(f"  new version of {f}")
                fresh[f] = main[f]
            elif f not in mine:
                with contextlib.suppress(FileNotFoundError):
                    os.remove(dst)
                    with contextlib.suppress(OSError):
                        os.removedirs(os.path.dirname(dst))
                lines.append(f"  removed {f}")
                fresh[f] = None
            else:
                got = merge_file(root, tid, f, base.get(f)) if f not in old else None
                if got:
                    news = their_lines(root, tid, f, base.get(f) and origin(root, tid, f, base.get(f)), got[0])
                    old_news = brought.get(f, {"came": [], "gone": []})
                    brought[f] = {k: sorted({*news[k], *old_news[k]} - {*news["gone" if k == "came" else "came"]})[:400] for k in news}
                    joined.append(f)
                    prog = own.get(f, runs(src))
                    put_file(root, dst, W(root, f"{tid}.mine", f))
                    put_file(root, got[0], dst)
                    set_runs(dst, prog)
                    fresh[f] = file_hash(dst)
                    lines.append(f"  joined {f}: your lines and theirs are in different places. Read the result" if not got[1] else
                                 f"  joined {f}, but {got[1]} place(s) were changed by both: they stand between <<<<<<< and "
                                 f">>>>>>> in your copy. Settle them (your version alone: {W(root, f'{tid}.mine', f)})")
                    continue
                both[f] = now.get(f)
                if f in main:
                    put_file(root, src, W(root, f"{tid}.theirs", f))
                lines.append(f"  both changed {f}: " + (f"the project's version is in {W(root, f'{tid}.theirs', f)}, take over what "
                                                        "matters" if f in main else "it is gone in the project"))
        if fresh and os.path.isfile(P(ws, "log.jsonl")):
            record(ws, "synced", files=fresh)
        for f, prog in own.items():
            set_runs(os.path.join(ws, f), prog)
        for f in now:
            if f in main and f not in own and runs(os.path.join(root, f)) != runs(os.path.join(ws, f)):
                set_runs(os.path.join(ws, f), runs(os.path.join(root, f)))
                set_runs(W(root, f"{tid}.base", f), runs(os.path.join(root, f)))
        write_json(W(root, f"{tid}.{digest(main)}.json"), main)
        record(root, "task_sync", task=tid, base=digest(main), conflicts=both, brought=brought)
        keep_base(root, tid, [f for f in changed(base, main) if f in main and matches(f, writes_of(t, s))], root)
    return lines or ["  nothing new"], joined


def cmd_tasks(a, root):
    s, c = load(root)
    if not s["locked"]:
        return cmd_status(a, root)
    require_locked(s, c)
    show_tasks(root, s, c)


def cmd_task(a, root):
    s, c = load(root) if a.do == "again" else load_tasks(root)
    if a.do == "start":
        require_locked(s, c)
        ids = a.ids or ready_tasks(s, c)[0]
        if not ids:
            raise Stop(["no task is ready"], "bones.py tasks")
        wrong = [x for x in ids if x not in ready_tasks(s, c)[0]]
        if wrong or len(set(ids)) != len(ids):
            for x in wrong:
                card_of(c, x)
                if s["tasks"].get(x, {}).get("state") == "running":
                    raise Stop([f"{x} is already running"], "bones.py tasks")
            raise Stop([f"{x} cannot start now" for x in wrong] or ["the same task twice"], "bones.py tasks (nothing was started)")
        for tid in ids:
            start_task(root, tid)
        print(f"Started: {' '.join(ids)}. Each has its own copy of the project.")
        print(f"NEXT: start {len(ids)} fresh worker(s) AT THE SAME TIME, one per line. This line is the whole prompt:")
        for tid in ids:
            print(prompt_line(root, tid))
        print("  (Then bones.py wait. Can you start nobody? Do them yourself, one after another, each with its own brief.)")
        return
    if a.do == "allow":
        return allow_files(root, s, c, a)
    if len(a.ids) != 1:
        raise Stop([f"task {a.do} needs one task id"], f"bones.py task {a.do} ID")
    tid = a.ids[0]
    if a.do == "done":
        print("\n".join(finish_task(root, tid, a.kept)))
    elif a.do == "sync":
        print("\n".join([f"Brought into the copy of {tid}:", *sync_task(root, tid)[0]]))
        print(f"NEXT: see what this means for your work, then bones.py task done {tid}")
    elif a.do == "handover":
        running_task(root, tid)
        if len(a.note.strip()) < 40:
            raise Stop(["the next agent knows nothing: say what is done, what is missing and what you learned"],
                       f"bones.py task handover {tid} --note \"...\"")
        record(root, "task_handover", task=tid, note=a.note)
        print("Handed over; the copy stays as it is. Your part is over.\nFor the lead: start a fresh worker with\n"
              + prompt_line(root, tid))
    else:
        require_locked(s, c)
        lid, _ = card_of(c, tid)
        if len(a.why.strip()) < 10:
            raise Stop(["say what is wrong with it"], f"bones.py task again {tid} --why \"...\"")
        if lid != current(s):
            raise Stop([f"{tid} belongs to {lid}, which is not the open layer"],
                       f"bones.py reopen {lid} --why \"...\"" if lid in s["closed"] else f"finish {current(s)} first")
        if tid in s["retired"]:
            raise Stop([f"{tid} was corrected by {s['retired'][tid]}, whose check counts now"],
                       f"bones.py task again {s['retired'][tid]} --why \"...\"")
        if s["tasks"].get(tid, {}).get("state") not in ("done", "running"):
            raise Stop([f"{tid} has not been started"], "bones.py tasks")
        record(root, "task_again", task=tid, why=a.why)
        print(f"{tid} is open again. Tasks that need it are checked again when it is merged.")
        cmd_tasks(a, root)


def allow_files(root, s, c, a):
    """The lead lets a running task change more files, without a new plan. What others change there too is joined line by line."""
    require_locked(s, c)
    if len(a.ids) < 2 or len(a.why.strip()) < 10:
        raise Stop(["say why it needs them, in at least 10 characters" if len(a.ids) > 1 else "which task, and which files?"],
                   f"bones.py task allow {a.ids[0] if a.ids else 'T1'} FILE... --why \"...\"")
    tid, files = a.ids[0], [plain(f) for f in a.ids[1:]]
    lid, t = card_of(c, tid)
    if s["tasks"].get(tid, {}).get("state") != "running":
        raise Stop([f"{tid} is not running"], "bones.py tasks")
    bad = [f for f in files if re.search(r"[*?]|/$", f) or not inside(root, f) or not matches(f, c["in_scope"])
           or os.path.isdir(os.path.join(root, f)) or SKIP_DIRS & set(f.split("/"))]
    if bad:
        raise Stop([f"{f}: only single files inside in_scope" for f in bad], "for more, change the cards and amend")
    fixed = [f for f in files if matches(f, c.get("prepared", []))]
    if fixed:
        raise Stop([f"{f} was prepared for the checks and is frozen" for f in fixed], "if the check is wrong: change it and amend")
    ls = layers_of(c)
    later = [f"{f} belongs to {y['id']}" for y in ls[[x["id"] for x in ls].index(lid) + 1:] for f in files
             if matches(f, touch_of(y, s)) and not matches(f, touch_of(layer_of(c, lid), s))]
    if later:
        raise Stop(later, "that work comes later; change the cards and amend if the order is wrong")
    with merging(root):
        base = read_json(W(root, f"{tid}.{s['tasks'][tid]['base']}.json"), "snapshot of the task")
        for f in files:
            old = f in base and origin(root, tid, f, base[f])
            if old:
                put_file(root, old, W(root, f"{tid}.base", f))
        record(root, "task_allow", task=tid, files=files, why=a.why)
    print(f"{tid} may now change {', '.join(files)}.")
    for o in tasks_of(layer_of(c, lid)):
        hit = [f for f in files if matches(f, writes_of(o, s))]
        if o["id"] != tid and hit and s["tasks"].get(o["id"], {}).get("state") != "done":
            print(f"  {o['id']} changes {', '.join(hit)} too: different places are joined by themselves, tell both who does what")


def task_brief(root, tid):
    if not tid:
        raise Stop(["which task?"], "bones.py brief task T1")
    s, c = load_tasks(root)
    lid, t = card_of(c, tid)
    x = s["tasks"].get(tid, {})
    if x.get("state") != "running":
        raise Stop([f"{tid} is not running"], f"bones.py task start {tid}")
    if x.get("left"):
        record(root, "task_taken", task=tid)
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(here, "references", "role-task.md"), encoding="utf-8") as fh:
        body = fh.read()
    ts = tasks_of(layer_of(c, lid))
    up = taskgraph.ancestors(ts)
    others = [{"id": o["id"], "goal": o["goal"], "gives": o["gives"], "assumes": o["assumes"], "writes": writes_of(o, s),
               "relation": "done before you" if o["id"] in up[tid] else "waits for you" if tid in up[o["id"]] else
               "runs at the same time"} for o in ts if o["id"] != tid]
    if x.get("allowed"):
        t = {**t, "also_allowed_to_change": x["allowed"]}
    if len(others) > MANY:  # a hundred cards in every brief help nobody
        linked = {o["id"] for o in ts if o["id"] in up[tid] or tid in up[o["id"]] or set(o.get("shares", [])) & set(t.get("shares", []))
                  or taskgraph.shared(writes_of(o), t["reads"]) or taskgraph.shared(writes_of(t), o["reads"])}
        rest = [o["id"] for o in others if o["id"] not in linked]
        others = [o for o in others if o["id"] in linked] + ([{"not_linked_to_yours": rest}] if rest else [])
    data = {"goal_of_the_whole": c["goal"], "your_task": t, "your_copy": W(root, tid), "other_tasks": others,
            "not_part_of_the_work": c.get("out_of_scope", [])}
    if "sources" in rules_of(c):
        body = body.rstrip() + ("\n\n## Every fact needs its source\n\nWrite each fact you use into a file while you work, then "
                                "`BONES claims --from TASK --add FILE` before you hand in:\n\n```json\n" + CLAIM_FORM + "\n```\n")
    msgs = [{"n": m["n"], "from": m["from"], "type": m["type"], "text": m["text"]} for m in waiting_for(s, tid)]
    answers = [{"you_asked": m["text"], "answers": m["replies"]} for m in s["msgs"] if m["from"] == tid and m["replies"]]
    causes = [d["cause"] for d in s["analyses"].get(lid, [])]
    agreed = [{"from": m["from"], "type": m["type"], "text": m["text"], "your_answer": m["replies"][tid]}
              for m in s["msgs"] if tid in m["replies"]]
    news = [{"from": m["from"], "text": m["text"]} for m in s["msgs"] if tid in m.get("fyi", [])]
    for k, v in (("messages_to_answer", msgs), ("others_take_for_granted", news), ("messages_already_answered", agreed), ("answers_to_you", answers), ("proven_causes_of_earlier_failures", causes),
                 ("others_changed_these_files_since_you_started", sorted(x.get("brought", {}))),
                 ("what_failed_last", x.get("why")), ("left_by_the_agent_before_you", x.get("handovers"))):
        if v:
            data[k] = v
    body = body.replace("TASK", tid).replace("BONES", me(root))
    if t.get("own_lead"):
        body += (f"\n## You are a lead yourself\n\nThis task is too large for one agent. Read `{os.path.join(here, 'SKILL.md')}` "
                 f"and open a bones-first task of its own in your copy (`--root \"{W(root, tid)}\"`). The request is your card. "
                 "Cut it into tasks again. Hand it in here only when that task is finished.\n")
    return body + "\n## Material\n\n```json\n" + json.dumps(data, indent=2, ensure_ascii=False) + "\n```\n"


def cmd_tell(a, root):
    s, c = load_tasks(root)
    cur = current(s)
    ts = tasks_of(layer_of(c, cur)) if cur else []
    ids = [t["id"] for t in ts]
    if a.sender != "lead" and a.sender not in ids:
        raise Stop([f"unknown sender {a.sender}"], "bones.py tell ID TYPE \"...\"")
    if len(a.text.strip()) < 15:
        raise Stop(["say it exactly: what was, what is now, or what you need"], "bones.py tell ID TYPE \"...\"")
    fyi = []
    going = [k for k in ids if k != a.sender and s["tasks"].get(k, {}).get("state") != "done"]
    if a.to:
        to = [x.strip() for x in a.to.split(",") if x.strip()]
        wrong = [x for x in to if x not in (*ids, "lead") or x == a.sender]
        if wrong or not to:
            raise Stop([f"nobody here is called {x}" for x in wrong] or ["--to is empty"], f"use lead or {', '.join(ids)}")
        late = [x for x in to if x != "lead" and x not in going]
        if late:
            to = [x for x in to if x not in late] + ([] if "lead" in to or a.sender == "lead" else ["lead"])
            print(f"{', '.join(late)} is already done; the lead decides whether it opens again.")
    elif a.type in ("question", "blocked"):
        to = ["lead"]
    elif a.type == "assumption" and a.sender != "lead" and len(going) > MANY:
        near = {x for p in taskgraph.pairs(ts) for x in (p[0]["id"], p[1]["id"]) if a.sender in (p[0]["id"], p[1]["id"])
                and set(p[0].get("shares", [])) & set(p[1].get("shares", []))}
        up = taskgraph.ancestors(ts)
        to = [k for k in going if k in near or a.sender in up[k]] + ["lead"]
        fyi = [k for k in going if k not in to]
    elif a.type == "change" and a.sender != "lead":
        up = taskgraph.ancestors(ts)
        to = [k for k in going if a.sender in up[k]] or going
    else:
        to = going
    if a.type == "assumption" and a.sender != "lead" and "lead" not in to and len(going) < len(ids) - 1:
        to.append("lead")  # somebody who has finished may have assumed the opposite
    if a.sender == "lead":
        to = [x for x in to if x != "lead"]
    if not to:
        print("Nobody is concerned any more; nothing was sent.")
        return
    record(root, "tell", **{"from": a.sender, "type": a.type, "text": a.text, "to": to, "fyi": fyi})
    print(f"Sent to {', '.join(to)}. Each has to answer before handing in."
          + (f" {len(fyi)} others can read it." if fyi else ""))


def seen_answers(root, who, now=None):
    """Which answers somebody has been shown already: waiting is for new ones."""
    path = W(root, f"{who}.seen")
    old = set()
    with contextlib.suppress(OSError), open(path, encoding="utf-8") as fh:
        old = set(fh.read().split())
    if now:
        os.makedirs(W(root), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(" ".join(sorted(old | set(now))))
    return old


def cmd_inbox(a, root):
    end, known = time.time() + a.wait, seen_answers(root, a.who)
    while True:
        s, _ = load(root)
        ms = waiting_for(s, a.who)
        answers = [(m["n"], w, x) for m in s["msgs"] if m["from"] == a.who for w, x in m["replies"].items()]
        if ms or {f"{n}:{w}" for n, w, _ in answers} - known or time.time() >= end:
            break
        time.sleep(1)
    for m in ms:
        print(f"{m['n']}. {m['type']} from {m['from']}: {m['text']}")
    for m in s["msgs"]:
        if a.who in m.get("fyi", []):
            print(f"for information, {m['type']} from {m['from']}: {m['text']}")
    for n, who, x in answers:
        print(f"answer from {who} to your message {n}: {x}")
    seen_answers(root, a.who, [f"{n}:{w}" for n, w, _ in answers])
    print(f"NEXT: bones.py reply N {a.who} \"what it means for your work\" (several with one answer: 1,2,5 or all)" if ms else
          "Nothing waits for an answer.")


def cmd_reply(a, root):
    s, _ = load(root)
    if a.n != "all" and not re.fullmatch(r"\s*\d+\s*(,\s*\d+\s*)*", a.n):
        raise Stop([f"{a.n} is no message number"], f"bones.py inbox {a.who}")
    ns = [m["n"] for m in waiting_for(s, a.who)] if a.n == "all" else [int(x) for x in a.n.split(",")]
    if not ns:
        raise Stop(["nothing waits for an answer"], f"bones.py inbox {a.who}")
    for n in ns:
        if not 1 <= n <= len(s["msgs"]) or a.who not in s["msgs"][n - 1]["to"]:
            raise Stop([f"message {n} was not sent to {a.who}"], f"bones.py inbox {a.who}")
    if len(a.text.strip()) < 10:
        raise Stop(["answer in at least 10 characters" + ("" if a.who == "lead" else ": what does it mean for your work?")],
                   f"bones.py reply {a.n} {a.who} \"...\"")
    record(root, "reply", **{"n": ns if len(ns) > 1 else ns[0], "from": a.who, "text": a.text})
    print("Answered.")


def cmd_wait(a, root):
    """The lead waits for his workers, but not for questions: returns as soon as there is something to do."""
    def look():
        s, c = load(root)
        require_locked(s, c)
        x = layer_of(c, current(s)) if current(s) else {}
        return s, c, {t["id"]: {k: v for k, v in s["tasks"].get(t["id"], {}).items() if k in ("state", "fails", "handovers", "left")}
                      for t in tasks_of(x)}

    s, c, was = look()
    if not was:
        raise Stop(["this layer has no tasks"], "bones.py status")
    end = time.time() + a.seconds
    while time.time() < end:
        busy = [k for k, v in was.items() if v.get("state") == "running"]
        if waiting_for(s, "lead") or any(v.get("left") for v in was.values()) and not spawning(root) or not busy and not spawning(root) or ready_tasks(s, c)[0] and not spawning(root):
            break
        time.sleep(1)
        s, c, now = look()
        if now != was:
            break
    show_tasks(root, s, c)


def cmd_spawn(a, root):
    """The whole graph by itself: starts what is ready, hands in what is finished, starts what became ready."""
    s, c = load_tasks(root)
    require_locked(s, c)
    if not current(s) or not tasks_of(layer_of(c, current(s))):
        raise Stop(["this layer has no tasks"], "bones.py status")
    asked = [f"message {m['n']} from {m['from']}: {m['text']}" for m in waiting_for(s, "lead")]
    if asked:
        raise Stop(asked, "bones.py reply N lead \"...\", then bones.py spawn")
    role_config("worker")
    fd = try_lock(P(root, "spawn.lock"))
    if fd is None:
        raise Stop(["bones.py spawn is already at work here"], "bones.py tasks")
    try:
        with contextlib.suppress(OSError, ValueError, KeyError, TypeError, AttributeError), \
                open(P(root, "spawn.json"), encoding="utf-8") as fh:
            for pid, when in json.load(fh)["children"].items():  # workers of a run that was killed: never two in one copy
                if when and started(int(pid)) == when:
                    kill_tree(int(pid))
        run_graph(a, root, current(s))
    finally:
        unlock(fd)


def run_graph(a, root, lid):
    name, command, env = role_config("worker")
    kids = {}
    say = threading.Lock()

    def tell(line):
        with say:
            print(line)
            sys.stdout.flush()

    def born(pid):
        with say:
            for k in [k for k in kids if int(k) not in CHILDREN]:
                del kids[k]
            kids[str(pid)] = started(pid)
            write_json(P(root, "spawn.json"), {"children": kids})

    def work(tid):
        mine_since, refused = state(root)["tasks"][tid].get("started"), []

        def not_mine(s):
            x = s["tasks"].get(tid, {})
            return x.get("state") not in ("running", "done") or x.get("started") != mine_since
        for turn in range(1, 2 * MAX_ROUNDS + 1):
            prompt = brief_text(root, "task", task=tid)
            tell(f"  {tid}: {name} works (turn {turn})")
            code, out = run_command(command, W(root, tid), a.timeout, prompt, {**env, "BONES_ROLE": f"task {tid}|{root}"},
                                    on_start=born)
            n = keep_output(root, f"task {tid}: {name}", code, out)
            if STOPPED.is_set():
                return f"  {tid}: stopped; its copy stays"
            s = state(root)
            if not_mine(s):
                return f"  {tid}: the lead has changed its card"
            if s["tasks"][tid]["state"] == "done":
                return f"  {tid}: done and merged"
            if code != 0:
                tell(f"  {tid}: {name} ended with {'a timeout' if code is None else f'exit code {code}'} (bones.py out {n})")
            try:
                return "  " + " ".join(finish_task(root, tid)[:1])
            except Stop as e:
                tell(f"  {tid}: {e.problems[0].splitlines()[0][:200]}")
                if STOPPED.is_set():
                    return f"  {tid}: stopped; its copy stays"
                s, refused = state(root), e.problems
                if set(s["broken"]) and "not your fault" in e.problems[0]:
                    record(root, "task_handover", task=tid, note="Complete, but not merged yet: " + e.problems[0][:300] + ". Hand it in again")
                    return f"  {tid}: complete; waits until {', '.join(s['broken'])} is repaired"
                if not_mine(s):
                    return f"  {tid}: the lead has changed its card"
                if s["tasks"][tid]["fails"] >= MAX_ROUNDS or s["diagnose"] == lid and s["tasks"][tid]["fails"]:
                    return f"  {tid}: stopped, the cause has to be searched"
                record(root, "task_handover", task=tid, note="Not accepted yet: " + "; ".join(e.problems)[:900]
                       + f" | next: {e.next}")
        record(root, "task_fail", task=tid, layer=lid, problems=[f"no accepted hand-in after {2 * MAX_ROUNDS} turns", *refused][:6])
        record(root, "tell", **{"from": tid, "type": "blocked", "to": ["lead"], "text": f"{2 * MAX_ROUNDS} turns without an accepted "
                                "hand-in. The last refusal: " + "; ".join(refused)[:600]})
        return f"  {tid}: no result after {2 * MAX_ROUNDS} turns"

    busy, given_up, c = {}, set(), load_tasks(root)[1]
    with concurrent.futures.ThreadPoolExecutor(max_workers=c.get("max_parallel", MAX_PARALLEL)) as pool:
        while not STOPPED.is_set():
            s, c = load_tasks(root)
            mine = [t["id"] for t in tasks_of(layer_of(c, lid))]
            left = [k for k in mine if s["tasks"].get(k, {}).get("state") == "running" and k not in busy.values()
                    and k not in given_up]  # from a run that was interrupted
            if s["locked"] and current(s) == lid and not s["diagnose"] and not s["escalated"]:
                for tid in ready_tasks(s, c)[0]:
                    if tid in busy.values():
                        continue  # its card was changed; the worker of the old card has to end first
                    try:
                        start_task(root, tid)
                        busy[pool.submit(work, tid)] = tid
                    except Stop as e:
                        tell(f"  {tid}: {'; '.join(e.problems)}")
                        given_up.add(tid)
            for tid in left:
                busy[pool.submit(work, tid)] = tid
            if not busy:
                break
            for f in concurrent.futures.wait(busy, return_when=concurrent.futures.FIRST_COMPLETED)[0]:
                tid = busy.pop(f)
                try:
                    tell(f.result())
                except Stop as e:
                    tell(f"  {tid}: {'; '.join(e.problems)}")
                if state(root)["tasks"].get(tid, {}).get("state") != "done":
                    given_up.add(tid)
    s, c = load_tasks(root)
    bad = [k for k in mine if s["tasks"].get(k, {}).get("state") != "done"]
    if bad:
        raise Stop([f"{k} is not done" for k in bad], stuck(s) or "bones.py tasks")
    print("NEXT: bones.py check")


def cmd_archive(a, root):
    s, _ = load(root)
    if not s["done"] and not s["stopped"] and not a.unfinished:
        raise Stop(["the task is not finished"], "finish it, or bones.py archive --unfinished")
    stamp = P(root, "archive", time.strftime("%Y%m%d-%H%M%S"))
    dst = next(x for x in [stamp, *(f"{stamp}-{i}" for i in range(2, 1000))] if not os.path.exists(x))
    with merging(root):  # an interrupted merge is undone first
        os.makedirs(dst)
        for f in os.listdir(P(root)):
            if f != "archive" and not f.endswith(".lock"):
                shutil.move(P(root, f), os.path.join(dst, f))
    print(f"Moved to {dst}")


def on_term(*_):
    """Shells of agents end long commands with a signal, people with Ctrl-C or by closing the window: leave nothing half done and no children behind."""
    STOPPED.set()
    for pid in list(CHILDREN):
        kill_tree(pid)
    sys.exit(143)


def main(argv=None):
    for st in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            st.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="bones.py", description=__doc__.split("\n")[0])
    ap.add_argument("--root", help="project folder (default: search upwards from here)")
    ap.add_argument("--version", action="version", version=VERSION)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_):
        p = sub.add_parser(name, help=help_)
        p.set_defaults(fn=fn)
        return p

    p = add("init", cmd_init, "start a task")
    p.add_argument("--goal", help="one sentence; can also be written into the contract later")
    p.add_argument("--request", help="the user's own words, complete and unchanged")
    p.add_argument("--request-file", help="the same from a text file")
    p.add_argument("--kind", choices=list(KINDS), default="general")
    p.add_argument("--size", choices=["small", "standard"], default="standard")
    p.add_argument("--worker", default="worker", help="name of whoever does the work")
    add("status", cmd_status, "where are we and what is next")
    p = add("brief", cmd_brief, "print a ready prompt for a role, for any model")
    p.add_argument("role", choices=["critic", "worker", "verifier", "diagnose", "task"])
    p.add_argument("id", nargs="?", help="the task, for the role task")
    p.add_argument("--layer")
    p.add_argument("--only", help="verifier: only these criteria, e.g. L3.1,L3.2")
    p = add("roles", cmd_roles, "show, set or test which model plays which role")
    p.add_argument("--set", nargs="+", action="append", metavar=("ROLE", "NAME [COMMAND]"))
    p.add_argument("--context", type=int, metavar="TOKENS", help="the most one agent may have to hold; the user decides")
    p.add_argument("--skip", nargs="*", metavar="TOPIC", help="topics every new task leaves out unless the user asks; none: clear the list")
    p.add_argument("--quote", default="", help="context: the user's own words")
    p.add_argument("--test", action="store_true", help="send one short message to every command")
    p.add_argument("--timeout", type=int, default=180)
    p = add("ask", cmd_ask, "send the brief to the model chosen for a role and hand in the answer")
    p.add_argument("role", choices=["critic", "worker", "verifier", "diagnose"])
    p.add_argument("--layer")
    p.add_argument("--only", help="verifier: only these criteria, e.g. L3.1,L3.2")
    p.add_argument("--say", help="an extra message, for example the worker's own view for a diagnosis")
    p.add_argument("--timeout", type=int, default=3600)
    add("tasks", cmd_tasks, "the tasks of this layer: what is ready, running, done")
    p = add("task", cmd_task, "start, hand in or continue tasks")
    p.add_argument("do", choices=["start", "done", "sync", "again", "handover", "allow"])
    p.add_argument("ids", nargs="*")
    p.add_argument("--why", default="", help="again: what is wrong with it; allow: why it needs these files")
    p.add_argument("--kept", default="", help="done: why the other version of a file both changed is not needed")
    p.add_argument("--note", default="", help="handover: what is done, what is missing, what was learned")
    p = add("spawn", cmd_spawn, "run every task with the worker's command, as many at a time as the plan allows")
    p.add_argument("--timeout", type=int, default=3600)
    p = add("tell", cmd_tell, "a message to the other tasks or the lead")
    p.add_argument("sender", help="your task id, or lead")
    p.add_argument("type", choices=list(MESSAGES))
    p.add_argument("text")
    p.add_argument("--to", help="ids separated by commas, or lead; without it the script picks who is concerned")
    p = add("inbox", cmd_inbox, "messages that wait for an answer")
    p.add_argument("who")
    p.add_argument("--wait", type=int, default=0, metavar="SECONDS", help="wait that long for something new")
    p = add("wait", cmd_wait, "lead: until a worker asks something or hands in")
    p.add_argument("--seconds", type=int, default=100)
    p = add("reply", cmd_reply, "answer a message")
    p.add_argument("n", help="number, several as 1,2,5, or all")
    p.add_argument("who")
    p.add_argument("text")
    add("critic", cmd_critic, "submit a review of the contract").add_argument("file")
    add("lock", cmd_lock, "freeze the contract and start")
    add("amend", cmd_amend, "change a locked contract, on the record").add_argument("--reason", required=True)
    add("check", cmd_check, "prove the current layer").add_argument("--dry", action="store_true")
    add("verdict", cmd_verdict, "submit the verifier's judgement").add_argument("file")
    add("diagnose", cmd_diagnose, "submit the proven cause after three failures").add_argument("file")
    p = add("run", cmd_run, "run a command, keep the output out of the conversation")
    p.add_argument("--timeout", type=int, default=900)
    p.add_argument("command", nargs=argparse.REMAINDER)
    p = add("out", cmd_out, "search a stored output")
    p.add_argument("n", type=int)
    p.add_argument("--grep")
    p.add_argument("--lines")
    p = add("reopen", cmd_reopen, "go back to a layer")
    p.add_argument("layer")
    p.add_argument("--why", required=True)
    p = add("decide", cmd_decide, "record the USER's decision")
    p.add_argument("--choice", choices=["retry", "accept", "stop"], required=True)
    p.add_argument("--quote", required=True)
    add("note", cmd_note, "remember a problem outside the scope").add_argument("text")
    add("alone", cmd_alone, "no fresh context and no user: go on, openly unreviewed").add_argument("--why", required=True)
    add("pause", cmd_pause, "wait for the user").add_argument("--waiting-for", required=True)
    p = add("claims", cmd_claims, "check that facts have sources, or hand in those of one task")
    p.add_argument("--from", dest="who", default="lead")
    p.add_argument("--add", metavar="FILE")
    add("cover", cmd_cover, "check that files were read in full").add_argument("--hashes", action="store_true")
    add("finish", cmd_finish, "prove everything once more and write the report")
    add("report", cmd_report, "write .bones/REPORT.md")
    add("gate", cmd_gate, "exit 0 only if finished and unchanged").add_argument("--rerun", action="store_true")
    add("hook-stop", cmd_hook_stop, "for agent stop hooks")
    add("archive", cmd_archive, "put the task away").add_argument("--unfinished", action="store_true")
    a = ap.parse_args(argv)
    root = find_root(a.root) if a.cmd != "init" else None
    try:
        only_the_lead(a, root)
        a.fn(a, root)
        return 0
    except Stop as e:
        for m in e.problems:
            print(f"PROBLEM: {m}")
        print(f"NEXT: {for_the_user(root, e.next) if e.user else e.next}")
        return 1
    except BrokenPipeError:  # the output went to something like `head`; the work itself is done
        with contextlib.suppress(OSError):
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0
    except Exception as e:  # noqa: BLE001 - an agent needs a next step, not a stack trace
        if os.environ.get("BONES_DEBUG"):
            raise
        print(f"PROBLEM: unexpected {type(e).__name__}: {e}")
        print("NEXT: check the JSON file you wrote last against references/contract.md; set BONES_DEBUG=1 for details")
        return 1


if __name__ == "__main__":
    for sig in ("SIGTERM", "SIGINT", "SIGHUP", "SIGBREAK"):
        with contextlib.suppress(Exception):
            if signal.getsignal(getattr(signal, sig)) != signal.SIG_IGN:  # nohup means: go on
                signal.signal(getattr(signal, sig), on_term)
    sys.exit(main())
