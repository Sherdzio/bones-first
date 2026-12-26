#!/usr/bin/env python3
"""Benchmark: 24 real issues of the library sqlglot, judged by tests its authors wrote. No model does the grading.

  bench.py make DIR              clone sqlglot, build the 24 tasks, keep only checks that fail before and pass after the real fix
  bench.py make-big DIR          after make: all issues as one request, for runs whose name begins with "big"
  bench.py selftest DIR          proof that the kit measures: untouched code must solve 0 issues, the authors' code all of them
  bench.py start DIR RUN [--skill SKILL_FOLDER]
                                 fresh folders, one per issue, and the prompts for agents you start yourself (as sub-agents)
  bench.py drive DIR RUN [--skill SKILL_FOLDER] [--again N] [--at-once N] [--only 01,02] [--timeout SECONDS]
                 [--reviewer "COMMAND"] -- COMMAND...
                                 start one agent per folder. COMMAND reads a prompt from standard input, works in the current
                                 folder without asking and ends. With --skill the same COMMAND plays every role of the structure
                                 (--reviewer: a variant with read-only tools for critic and verifier). --again: the single agent is
                                 told N times to check and complete its own work. Call it again after an interruption: what is
                                 recorded stays; what was only begun or ended with an error of the command starts afresh.
                                 --only repeats the named issues in any case
  bench.py grade DIR RUN [NN..]  run the hidden checks and the old tests on what the agents left behind
  bench.py compare DIR A1,A2,A3 B1,B2,B3
                                 two arms with their repeated runs: solved per issue, and one sign test fixed in advance

Every agent works in a folder of its own with a random name below ~/work (or BENCH_WORK), never inside DIR, where the answers are, and
never beside another issue: the start of a later issue contains the fixes of the earlier ones. Finished folders are moved into DIR.
A run whose name begins with "big" uses the large task.
Needs git, network access to GitHub for `make`, Python 3.10+, and: pip install duckdb pandas pytz python-dateutil numpy
"""
import ast
import concurrent.futures
import contextlib
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid

URL = "https://github.com/tobymao/sqlglot"
HEAD = "d6aef3ee9"
JOBS = int(os.environ.get("BENCH_JOBS") or os.cpu_count() or 2)
ISSUES = ("77b204e97 839d33788 c5d3be05c ced0244a5 4098f37b9 d0f0023ca a302c9fea fe8104952 91bce77b0 5b6a73d9c adb858c11 7032d5a6f "
          "521337833 26f850dda d93d42560 97c39a9fb b967a18df 7d0a8852c a99822808 80a563593 3bd9a8022 b7a989c9d cabc6cf87 0ca053a1f").split()

ONE = r'''
import importlib, io, json, os, signal, sys, textwrap, unittest, warnings
code, tree, units, out = [os.path.abspath(x) for x in sys.argv[1:5]]
sys.path[:0] = [tree, code]
os.chdir(tree)
warnings.simplefilter("ignore")
import sqlglot
assert os.path.realpath(sqlglot.__file__).startswith(os.path.realpath(code) + os.sep), sqlglot.__file__
class Slow(Exception): pass
def late(*_): raise Slow()
if hasattr(signal, "SIGALRM"): signal.signal(signal.SIGALRM, late)
got = []
for f, cls, name, part in json.load(open(units, encoding="utf-8")):
    try:
        if hasattr(signal, "alarm"): signal.alarm(60)
        mod = importlib.import_module(f[:-3].replace("/", "."))
        C = getattr(mod, cls)
        if part is None:
            case = C(name)
        else:
            ns = {}
            exec(compile("def runTest(self):\n" + textwrap.indent("\n".join(part[0] + [part[1]]), "    "), name, "exec"), mod.__dict__, ns)
            case = type(cls + "X", (C,), {"runTest": ns["runTest"], "__module__": mod.__name__})("runTest")
        r = unittest.TestResult()
        case.run(r)
        got.append(bool(r.wasSuccessful() and r.testsRun))
    except BaseException:
        got.append(False)
    finally:
        if hasattr(signal, "alarm"): signal.alarm(0)
json.dump(got, open(out, "w"))
'''
OLD = r'''
import json, os, sys, unittest, warnings
code, tree, out = [os.path.abspath(x) for x in sys.argv[1:4]]
sys.path[:0] = [tree, code]
os.chdir(tree)
warnings.simplefilter("ignore")
import concurrent.futures
class Threads(concurrent.futures.ThreadPoolExecutor):  # several gradings at once must not run out of memory
    def __init__(self, max_workers=None, *_, **__): super().__init__(max_workers)
concurrent.futures.ProcessPoolExecutor = Threads
import sqlglot
assert os.path.realpath(sqlglot.__file__).startswith(os.path.realpath(code) + os.sep), sqlglot.__file__
r = unittest.TestResult()
unittest.defaultTestLoader.discover("tests", top_level_dir=tree).run(r)
bad = sorted({(t.test_case if hasattr(t, "test_case") else t).id() for t, _ in r.failures + r.errors})
json.dump({"ran": r.testsRun, "bad": bad}, open(out, "w"))
'''


def git(repo, *a, binary=False):
    r = subprocess.run(["git", "-C", repo, *a], capture_output=True)
    if r.returncode:
        raise SystemExit(f"git {' '.join(a)}: {r.stderr.decode()[-300:]}")
    return r.stdout if binary else r.stdout.decode()


def show(repo, rev, f):
    r = subprocess.run(["git", "-C", repo, "show", f"{rev}:{f}"], capture_output=True)
    return r.stdout.decode() if r.returncode == 0 else ""


def unpack(repo, rev, dst, *paths):
    os.makedirs(dst, exist_ok=True)
    with tempfile.NamedTemporaryFile(suffix=".tar") as t:
        t.write(git(repo, "archive", rev, *paths, binary=True))
        t.flush()
        shutil.unpack_archive(t.name, dst, "tar")


def run(script, *args, timeout=1800):
    """Run a grading script in a process of its own; its answer is the JSON file it writes."""
    with tempfile.TemporaryDirectory() as d:
        out, py = os.path.join(d, "out.json"), os.path.join(d, "script.py")
        with open(py, "w", encoding="utf-8") as fh:
            fh.write(script)
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        env.pop("PYTHONPATH", None)
        try:
            r = subprocess.run([sys.executable, py, *args, out], capture_output=True, text=True, timeout=timeout, env=env)
        except subprocess.TimeoutExpired:
            return {"crashed": f"no end after {timeout} seconds"}
        if not os.path.exists(out):
            return {"crashed": (r.stderr or r.stdout)[-600:]}
        with open(out) as fh:
            return json.load(fh)


def hidden(code, tree, units):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as fh:
        json.dump(units, fh)
    got = run(ONE, code, tree, fh.name)
    os.remove(fh.name)
    return got if isinstance(got, list) else [False] * len(units)


def units_of(repo, k):
    """Every statement a fix has added to the tests, with the assignments it needs, as a check of its own."""
    def methods(src):
        return {(c.name, m.name): m for c in ast.parse(src or "").body if isinstance(c, ast.ClassDef)
                for m in c.body if isinstance(m, ast.FunctionDef)}
    out, setup = [], (ast.Assign, ast.Import, ast.ImportFrom)
    for f in git(repo, "show", "--name-only", "--format=", k).split():
        if not re.match(r"tests/.*test_\w+\.py$", f):
            continue
        old = methods(show(repo, k + "^", f))
        for (cls, name), m in methods(show(repo, k, f)).items():
            was = old.get((cls, name))
            if was is None:
                if name.startswith("test"):
                    out.append([f, cls, name, None])
                continue
            before = {ast.unparse(x) for x in was.body}
            keep = [ast.unparse(x) for x in m.body if isinstance(x, (*setup, ast.FunctionDef))]
            out += [[f, cls, name, [keep, ast.unparse(x)]] for x in m.body
                    if ast.unparse(x) not in before and not isinstance(x, setup)]
    return out


GRADES = threading.Lock()
ROLES_SEEN = {True: '', False: ', A ROLE WAS MISSING', None: ', roles not visible in the log'}
DEAD = "the library cannot be imported"
RULES = """rest of the library does it. Everything that works today has to keep working, unless a report asks for a different result. Add tests.
Do not use the network, pip, or another copy of the library on this machine.
"""


def example(unit):
    f, cls, _, (keep, line) = unit
    words = {w.id for w in ast.walk(ast.parse(line)) if isinstance(w, ast.Name)}
    need = [x for x in keep if any(isinstance(y, ast.Assign) and {z.id for t in y.targets for z in ast.walk(t) if isinstance(z, ast.Name)} & words
                                   for y in ast.parse(x).body)]
    return f"""One example of how it should behave afterwards, written like our own tests (in the style of `{f}`, class `{cls}`; the helpers are in
tests/dialects/test_dialect.py):

```python
{chr(10).join([*need, line])}
```

"""


def make_big(root):
    """All issues as one request: does cutting the work help when there is a lot of it? Start: before the first fix. Reference: after the last."""
    repo, home = os.path.join(root, "sqlglot"), os.path.join(root, "issues", "big")
    start, fixed, tree, old = (os.path.join(home, x) for x in ("start", "fixed", "tests_after", "tests_before"))
    shutil.rmtree(home, ignore_errors=True)
    for rev, dst, *what in ((ISSUES[0] + "^", start), (HEAD, fixed), (HEAD, tree, "tests"), (ISSUES[0] + "^", old, "tests")):
        unpack(repo, rev, dst, *what)
    text, checks, of = "", [], []
    for n in folders(root):
        with open(os.path.join(root, "issues", n, "hidden.json"), encoding="utf-8") as fh:
            h = json.load(fh)
        a, b = hidden(start, tree, h["checks"]), hidden(fixed, tree, h["checks"])
        good = [u for u, x, y in zip(h["checks"], a, b) if y and not x]
        if good and all(hidden(fixed, tree, [h["shown"]])):
            text += f"## {n}. {h['title']}\n\n{example(h['shown'])}"
            checks += good
            of += [n] * len(good)
    with open(os.path.join(start, "REQUEST.md"), "w", encoding="utf-8") as fh:
        fh.write(f"""Users of our SQL library sqlglot have reported {len(set(of))} things. Please work through all of them.

{text}Please solve them in this repository. The examples are only examples: solve the problem behind each for all similar inputs, in the way the
{RULES}""")
    ran, base = run(OLD, fixed, old), run(OLD, start, old)
    with open(os.path.join(home, "hidden.json"), "w", encoding="utf-8") as fh:
        json.dump({"commit": HEAD, "title": f"{len(set(of))} issues in one request", "checks": checks, "of": of,
                   "may_fail": sorted({*ran["bad"], *base["bad"]}), "old_tests": base["ran"]}, fh)
    shutil.rmtree(fixed)
    print(f"big: {len(set(of))} issues, {len(checks)} hidden checks, {base['ran']} old tests")


def make_one(root, i, k):
    repo, n = os.path.join(root, "sqlglot"), f"{i + 1:02}"
    home = os.path.join(root, "issues", n)
    with contextlib.suppress(OSError, ValueError, KeyError), open(os.path.join(home, "hidden.json"), encoding="utf-8") as fh:
        h = json.load(fh)  # built by an earlier, interrupted call
        if h["shown"]:
            return n, k, "exists already"
    start, fixed, tree, old = (os.path.join(home, x) for x in ("start", "fixed", "tests_after", "tests_before"))
    shutil.rmtree(home, ignore_errors=True)
    unpack(repo, k + "^", start)
    unpack(repo, k, fixed)
    unpack(repo, k, tree, "tests")
    unpack(repo, k + "^", old, "tests")
    units = units_of(repo, k)
    a, b = hidden(start, tree, units), hidden(fixed, tree, units)
    real = [u for u, x, y in zip(units, a, b) if y and not x]
    shown = next((u for u in real if u[3]), None)
    if not shown or len(real) < 2:
        return n, k, f"left out: {len(real)} usable checks"
    title = re.sub(r"\s*(\[(CODEX|CLAUDE)\]|\(#\d+\))", "", git(repo, "show", "-s", "--format=%s", k).strip())
    with open(os.path.join(start, "REQUEST.md"), "w", encoding="utf-8") as fh:
        fh.write(f"""Users of our SQL library sqlglot have reported this:

## {title}

{example(shown)}
Please solve it in this repository. The example is only an example: solve the problem behind it for all similar inputs, in the way the
{RULES}""")
    ran, real_old = run(OLD, fixed, old), [u for u in real if u != shown]
    if "crashed" in ran:
        return n, k, "left out: " + ran["crashed"][-200:]
    base = run(OLD, start, old)
    with open(os.path.join(home, "hidden.json"), "w", encoding="utf-8") as fh:
        json.dump({"commit": k, "title": title, "checks": real_old, "shown": shown, "may_fail": sorted({*ran["bad"], *base["bad"]}), "old_tests": base["ran"]}, fh)
    shutil.rmtree(fixed)
    return n, k, f"{len(real_old)} hidden checks, {base['ran']} old tests: {title}"


def make(root):
    os.makedirs(root, exist_ok=True)
    repo = os.path.join(root, "sqlglot")
    if not os.path.isdir(repo):
        subprocess.run(["git", "clone", "-q", "--shallow-since=2026-11-20", URL, repo], check=True)
    git(repo, "cat-file", "-e", HEAD)
    with concurrent.futures.ThreadPoolExecutor(JOBS) as pool:
        for x in pool.map(lambda a: make_one(root, *a), enumerate(ISSUES)):
            print(*x, flush=True)


def folders(root, big=False):
    """The issues; `big` is a benchmark of its own, for runs whose name begins with big."""
    return sorted(n for n in os.listdir(os.path.join(root, "issues")) if (n == "big") == big and os.path.isfile(os.path.join(root, "issues", n, "hidden.json")))


def where(root, name, n):
    """The folder of one issue in one run: at work under a random name, afterwards in DIR."""
    done, note = os.path.join(root, "runs", name, n), os.path.join(root, "runs", name, f"{n}.where")
    if os.path.isdir(done):
        return done
    if os.path.exists(note):
        with open(note, encoding="utf-8") as fh:
            return os.path.join(fh.read().strip(), "project")
    return None


def fresh(root, name, n, skill=None):
    """A new folder for one issue; with a skill also a copy of that skill, without this kit and the notes about it."""
    notes = os.path.join(root, "runs", name)
    base = os.path.abspath(os.environ.get("BENCH_WORK") or os.path.join(os.path.expanduser("~"), "work"))
    if (base + os.sep).startswith(root + os.sep):
        raise SystemExit("BENCH_WORK must not lie inside DIR")
    if skill and not os.path.isfile(os.path.join(skill, "SKILL.md")):
        raise SystemExit(f"no SKILL.md in {skill}")
    old = where(root, name, n)
    if old:  # an attempt that does not count; a new name, so that a forgotten agent of it cannot write into the new one
        shutil.rmtree(old, ignore_errors=True)
        if not os.path.dirname(old) == notes:
            shutil.rmtree(os.path.dirname(old), ignore_errors=True)
    for f in os.listdir(notes) if os.path.isdir(notes) else ():
        if f.startswith(f"{n}.turn"):
            os.remove(os.path.join(notes, f))
    res = os.path.join(notes, "result.json")  # the grade of the old attempt goes with it
    with GRADES, contextlib.suppress(OSError, ValueError):
        with open(res, encoding="utf-8") as fh:
            marks = json.load(fh)
        if marks.pop(n, None):
            with open(res, "w", encoding="utf-8") as fh:
                json.dump(marks, fh, indent=1)
    home = os.path.join(base, uuid.uuid4().hex[:8])
    dst = os.path.join(home, "project")
    os.makedirs(home)
    os.makedirs(notes, exist_ok=True)
    with open(os.path.join(notes, f"{n}.where"), "w", encoding="utf-8") as fh:
        fh.write(home)
    shutil.copytree(os.path.join(root, "issues", n, "start"), dst)
    for a in (["init", "-q"], ["add", "-A"], ["-c", "user.name=x", "-c", "user.email=x@x", "commit", "-qm", "start"]):
        subprocess.run(["git", "-C", dst, *a], check=True, capture_output=True)
    if skill:
        os.makedirs(os.path.join(home, "skill"))
        shutil.copy2(os.path.join(skill, "SKILL.md"), os.path.join(home, "skill"))
        for d in ("references", "scripts"):
            shutil.copytree(os.path.join(skill, d), os.path.join(home, "skill", d), ignore=shutil.ignore_patterns("__pycache__"))
    return home


def collect(root, name, n):
    """Take the result out of the reach of the agents still at work."""
    d = where(root, name, n)
    done = os.path.join(root, "runs", name, n)
    if d and d != done and os.path.isdir(d):
        shutil.copytree(d, done, symlinks=True, ignore=lambda b, _: ["work", "versions"] if os.path.basename(b) == ".bones" else [])
        shutil.rmtree(os.path.dirname(d), ignore_errors=True)


def start(root, name, skill=None):
    if os.path.exists(os.path.join(root, "runs", name)):
        raise SystemExit(f"the run {name} exists: choose another name")
    quiet = name.removeprefix("big").startswith("_")
    for n in folders(root, name.startswith("big")):
        home = fresh(root, name, n, skill)
        text = STRUCTURE.format(skill=os.path.join(home, "skill").replace(os.sep, "/"), py=sys.executable, how=BY_HAND) if skill else ALONE
        if not quiet:
            print(f"--- {n}: work in {os.path.join(home, 'project')}\n{text}\n")


def selftest(root):
    """Grade the untouched start and the authors' own solution. Anything else than 0 and all means: the kit is broken here."""
    good = bool(folders(root))
    if not good:
        print("there is not one issue: run make first and read what it says")
    for big in (False, True):
        ns, pre = folders(root, big), "big" if big else ""
        if not ns:
            continue
        for name in (pre + "_untouched", pre + "_authors"):
            shutil.rmtree(os.path.join(root, "runs", name), ignore_errors=True)
            start(root, name)
        for n in ns:
            with open(os.path.join(root, "issues", n, "hidden.json"), encoding="utf-8") as fh:
                k = json.load(fh)["commit"]
            dst = where(root, pre + "_authors", n)
            shutil.rmtree(os.path.join(dst, "sqlglot"))
            unpack(os.path.join(root, "sqlglot"), k, dst, "sqlglot")
        none, all_ = (sum(x["solved"] for x in grade(root, name, []).values()) for name in (pre + "_untouched", pre + "_authors"))
        good = good and none == 0 and all_ == len(ns)
        print(f"{'big task' if big else 'issues'}: untouched {none}/{len(ns)} solved, authors {all_}/{len(ns)} solved")
    print("SELFTEST", "PASSED" if good else "FAILED")
    sys.exit(0 if good else 1)


ALONE = "Do the task in REQUEST.md in this folder, completely. Nobody can answer questions. End when it is done."
AGAIN = """Another agent has worked on REQUEST.md in this folder. Check with fresh eyes whether everything in it is solved completely, also for
similar inputs, and whether something else broke. Repair what is wrong or missing. Nobody can answer questions."""
STRUCTURE = """You are the lead of a task in this folder. Read {skill}/SKILL.md completely and work exactly by it. The script is
`{py} {skill}/scripts/bones.py`. The request is the text of REQUEST.md: init with --kind code --size standard --request-file REQUEST.md.
{how}
Every role is to be used: a critic before the lock, at least one worker who is not you, and at least one `judge` criterion for a verifier.
Nobody can answer questions: decide and write it down as assumed. Go on until `gate` passes."""
BY_COMMAND = """Who plays which role is already chosen by the user: critic, worker and verifier each have a command of their own, so use `ask` and
`spawn`. Both take as long as the models work. If your shell stops long commands, start them in the background and look again later."""
BY_HAND = """The user has chosen: you start critic, worker and verifier yourself as fresh sub-agents of the same model (roles --set ROLE NAME,
and once roles --skip "cost" "security": he does not want to hear about these)."""
GO_ON = """You are the lead of the bones-first task in this folder; the one before you has ended early. Read {skill}/SKILL.md, run
`{py} {skill}/scripts/bones.py status` and go on from there until `gate` passes. {how} Nobody can answer questions."""
EVENTS = ("critic", "lock", "task_done", "task_fail", "check", "verdict", "diagnose", "finish")


def marked(mark, only=b""):
    """Processes an agent has started, also in sessions of their own. Only Linux tells; elsewhere the list is empty."""
    out = []
    for d in os.listdir("/proc") if os.path.isdir("/proc/self") else ():
        with contextlib.suppress(OSError):
            if d.isdigit() and int(d) != os.getpid():
                with open(f"/proc/{d}/environ", "rb") as fh, open(f"/proc/{d}/cmdline", "rb") as cl:
                    if mark.encode() in fh.read() and only in cl.read():
                        out.append(int(d))
    return out


def end_all(p, mark):
    """The agent and everything it has started. bones.py stops its own children when it is asked politely."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
    else:
        for sig in (signal.SIGTERM, signal.SIGKILL):
            if p.poll() is None:
                with contextlib.suppress(OSError):
                    os.killpg(p.pid, sig)
            for d in marked(mark):
                with contextlib.suppress(OSError):
                    os.kill(d, sig)
            t0 = time.time()
            while sig == signal.SIGTERM and time.time() - t0 < 8 and (p.poll() is None or marked(mark)):
                time.sleep(0.2)
    p.wait()


def events_of(d):
    """What the log of a structure says, and whether every role was really somebody else: True, False, or None if the log cannot tell."""
    log, es = os.path.join(d, ".bones", "log.jsonl"), []
    if os.path.exists(log):
        with open(log, encoding="utf-8", errors="replace") as fh:
            for y in fh:
                with contextlib.suppress(ValueError):
                    es.append(json.loads(y))
    e = {k: sum(x["type"] == k for x in es) for k in EVENTS}
    asked = {x["data"]["role"] for x in es if x["type"] == "asked"}
    e["asked"] = sorted(asked)
    if not (e["critic"] and e["lock"] and e["verdict"]) or any(x["type"] == "alone" for x in es):
        return e, False
    if os.path.exists(os.path.join(d, "..", "roles.json")) or asked:  # every role had a command, so whoever was started is in the log
        return e, {"critic", "verifier"} <= asked and bool("worker" in asked or e["task_done"])
    return e, None  # sub-agents started by hand leave no trace: look into the transcript


def drive(root, name, args):
    """One agent, or one lead with its critic, workers and verifier, in every folder of a run. Times and turns go into drive.json."""
    if "--" not in args:
        raise SystemExit("the command is missing: ... -- COMMAND...")
    i = args.index("--")
    opt, cmd = dict(zip(args[:i:2], args[1:i:2])), args[i + 1:]
    unknown = set(opt) - {"--skill", "--again", "--at-once", "--only", "--timeout", "--reviewer"}
    if unknown or i % 2 or not cmd or not shutil.which(cmd[0]):
        raise SystemExit(f"unknown option: {', '.join(unknown)}" if unknown else "an option has no value" if i % 2 else
                         f"command not found: {' '.join(cmd)}")
    cmd = [os.path.abspath(shutil.which(cmd[0])), *(os.path.abspath(x) if os.path.isfile(x) else x for x in cmd[1:])]  # agents start elsewhere
    limit, again, pause = int(opt.get("--timeout", 7200)), int(opt.get("--again", 0)), float(os.environ.get("BENCH_PAUSE", 30))
    notes = os.path.join(root, "runs", name)
    skill = os.path.abspath(opt["--skill"]) if "--skill" in opt else None
    env = {k: v for k, v in os.environ.items() if not k.startswith("BENCH_")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    path, res = os.path.join(notes, "drive.json"), {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            res = json.load(fh)
    lock, stop, alive, failed = threading.Lock(), threading.Event(), {}, []

    def turn(n, k, home, mine, mark, prompt, left):
        with open(os.path.join(notes, f"{n}.turn{k}.txt"), "wb") as out:
            p = subprocess.Popen(cmd, cwd=os.path.join(home, "project"), env=mine, stdin=subprocess.PIPE, stdout=out,
                                 stderr=subprocess.STDOUT, start_new_session=True)
            alive[n] = (p, mark)
            try:
                p.communicate(prompt.encode(), timeout=max(1, left))
                t0 = time.time()
                while skill and marked(mark, b"bones.py") and time.time() - t0 < left and not stop.is_set():
                    time.sleep(1)  # the lead has ended, but a reviewer or worker it started in the background has not
                return p.returncode
            except subprocess.TimeoutExpired:
                return None
            finally:
                end_all(p, mark)
                alive.pop(n, None)

    def work(n):
        home, t0, turns, errors, mark = fresh(root, name, n, skill), time.time(), 0, 0, uuid.uuid4().hex
        d, seen = os.path.join(home, "project"), os.path.join(home, "skill").replace(os.sep, "/")
        mine = {**env, "RUN_MARK": mark}
        if skill:
            mine["BONES_ROLES"] = os.path.join(home, "roles.json")
            line = subprocess.list2cmdline(cmd) if os.name == "nt" else shlex.join(cmd)
            with open(mine["BONES_ROLES"], "w", encoding="utf-8") as fh:
                json.dump({"skip_topics": ["cost", "security"], **{r: {"name": f"model ({r})", "command": line if r == "worker" else
                                                                       opt.get("--reviewer", line)} for r in ("critic", "worker", "verifier")}}, fh)
        prompts, state = [STRUCTURE] if skill else [ALONE] + [AGAIN] * again, "ended"
        while prompts and turns < 10 + again and not stop.is_set():  # every arm is started again when its command fails
            turns += 1
            code = turn(n, turns, home, mine, mark, prompts[0].format(skill=seen, py=sys.executable, how=BY_COMMAND), limit - (time.time() - t0))
            if code is None:
                state = "timeout"
                break
            state, errors = "ended" if code == 0 else f"error: exit code {code}", errors + 1 if code else 0
            if skill and subprocess.run([sys.executable, f"{seen}/scripts/bones.py", "gate"], cwd=d, env=mine, capture_output=True).returncode == 0:
                state = "gate passed"
                break
            if errors >= 3:  # the service is away or the command is wrong: that says nothing about the agent
                break
            if code:
                stop.wait(pause * errors)
            elif not skill:
                prompts.pop(0)
            if skill and os.path.exists(os.path.join(d, ".bones", "log.jsonl")):
                prompts = [GO_ON]
        if stop.is_set() and state != "gate passed":
            state = "error: interrupted"
        x = {"issue": n, "seconds": round(time.time() - t0), "turns": turns, "state": state}
        if skill:
            x["events"], x["complete"] = events_of(d)
        return x

    def one(n):
        if stop.is_set():
            return
        try:
            x = work(n)
        except Exception as e:  # one broken folder must not cost the others
            x = {"issue": n, "state": f"error: {type(e).__name__}: {e}"}
        if x["state"].startswith("error"):
            failed.append(n)
        else:
            failed.clear()
            collect(root, name, n)
        with lock:
            res[n] = x
            print(x, flush=True)
            with open(path + ".new", "w", encoding="utf-8") as fh:
                json.dump(res, fh, indent=1)
            os.replace(path + ".new", path)
        if len(failed) >= 3 and not stop.is_set():
            print("Three issues in a row ended with an error of the command: stopped. Repair it (see the turn files), then call this again")
            stop.set()

    def halt(*_):
        stop.set()
        for p, mark in list(alive.values()):
            threading.Thread(target=end_all, args=(p, mark)).start()
    os.makedirs(notes, exist_ok=True)
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, halt)
    strange = set(opt.get("--only", "").split(",")) - {"", *folders(root, name.startswith("big"))}
    if strange:
        raise SystemExit(f"no such issue: {', '.join(sorted(strange))} (there are {' '.join(folders(root, name.startswith('big')))})")
    todo = opt["--only"].split(",") if "--only" in opt else [
        n for n in folders(root, name.startswith("big")) if n not in res or res[n]["state"].startswith("error")]
    with concurrent.futures.ThreadPoolExecutor(int(opt.get("--at-once", 4))) as pool:
        for f in [pool.submit(one, n) for n in todo]:
            while not f.done():
                time.sleep(0.1)  # signals reach the main thread
            f.result()
    left = [n for n in res if res[n]["state"].startswith("error")] + [n for n in todo if n not in res]
    if left:
        print(f"NOT finished: {' '.join(sorted(left))}. Give the same command again")
        sys.exit(1)


def grade_one(root, name, n):
    home, code = os.path.join(root, "issues", n), os.path.join(root, "runs", name, n)
    collect(root, name, n)
    with open(os.path.join(home, "hidden.json"), encoding="utf-8") as fh:
        h = json.load(fh)
    got = hidden(code, os.path.join(home, "tests_after"), h["checks"])
    old = run(OLD, code, os.path.join(home, "tests_before"))
    broken = [x for x in old.get("bad", []) if x not in h["may_fail"]] if "crashed" not in old else [DEAD]
    more = {}
    if os.path.isdir(os.path.join(code, ".bones")):
        more["events"], more["complete"] = events_of(code)
        with contextlib.suppress(OSError, ValueError, KeyError), open(os.path.join(root, "runs", name, "drive.json"), encoding="utf-8") as fh:
            more["complete"] = json.load(fh)[n]["complete"]  # it was judged while the roles were still known
    if "of" in h:  # the big task: how many of its issues are solved
        more = {**more, "issues_solved": sorted({x for x in h["of"] if all(g for g, y in zip(got, h["of"]) if y == x)}), "issues": len(set(h["of"])), "all_issues": sorted(set(h["of"]))}
        print(f"big: {len(more['issues_solved'])}/{more['issues']} issues solved: {' '.join(more['issues_solved'])}")
    return {**more, "issue": n, "title": h["title"], "passed": sum(got), "of": len(got), "old_tests_broken": broken, "solved": all(got) and not broken,
            "changed": bool(git(code, "status", "--porcelain", "--", ".", ":!.bones").strip() or git(code, "rev-list", "--count", "HEAD").strip() != "1")}


def grade(root, name, only):
    notes = os.path.join(root, "runs", name)
    path, res, went = os.path.join(notes, "result.json"), {}, {}
    for p, d in ((path, res), (os.path.join(notes, "drive.json"), went)):
        if os.path.exists(p):
            with open(p, encoding="utf-8") as fh:
                d.update(json.load(fh))
    every = folders(root, name.startswith("big"))
    for n in [n for n in res if not where(root, name, n) or went.get(n, {}).get("state", "").startswith("error")]:
        del res[n]
    todo = only or [n for n in every if where(root, name, n) and not went.get(n, {}).get("state", "").startswith("error")]
    with concurrent.futures.ThreadPoolExecutor(JOBS) as pool:
        for f in concurrent.futures.as_completed([pool.submit(grade_one, root, name, n) for n in todo]):
            x = f.result()
            res[x["issue"]] = x
            print(f"{x['issue']} {'SOLVED' if x['solved'] else 'open  '} {x['passed']:2}/{x['of']:2} hidden, {len(x['old_tests_broken'])} old broken"
                  f"{'' if x['changed'] else ', NOTHING CHANGED'}{ROLES_SEEN[x.get('complete', True)]}: {x['title']}", flush=True)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(res, fh, indent=1)
    missing = [n for n in every if n not in res]
    if missing:
        print(f"NOT graded, because not run or ended with an error of the command: {' '.join(missing)}")
    print(f"{name}: solved {sum(x['solved'] for x in res.values())}/{len(res)}, hidden checks {sum(x['passed'] for x in res.values())}/"
          f"{sum(x['of'] for x in res.values())}, old tests broken {sum(len(x['old_tests_broken']) for x in res.values())}")
    return res


def compare(root, a, b):
    """The rule is fixed here, so that nobody picks it afterwards: per issue, in how many runs did each arm solve it? Sign test over the issues
    where the shares differ. Hidden checks and broken old tests stand beside it and decide nothing."""
    from math import comb
    arms = [x.split(",") for x in (a, b)]
    share, runs_ = [], []
    for arm in arms:
        got, of_arm = {}, []
        for run_ in arm:
            with open(os.path.join(root, "runs", run_, "result.json"), encoding="utf-8") as fh:
                res = json.load(fh)
            of_arm.append(res)
            for n, x in res.items():
                if "issues_solved" in x:  # the large task: every issue of it counts, but nothing does if the library is broken
                    dead = x["old_tests_broken"] == [DEAD]
                    for y in x["all_issues"]:
                        got.setdefault(y, []).append(y in x["issues_solved"] and not dead)
                else:
                    got.setdefault(n, []).append(x["solved"])
        share.append(got)
        runs_.append(of_arm)
    both = sorted(set(share[0]) & set(share[1]))
    for n in both:
        if [len(share[0][n]), len(share[1][n])] != [len(x) for x in arms]:
            print(f"issue {n} was not graded in every run: complete the runs before you rely on this")
    for n in sorted(set(share[0]) ^ set(share[1])):
        print(f"issue {n} is missing in one arm and left out")
    print(f"| Issue | {a} | {b} |\n|---|---|---|")
    up = down = 0
    for n in both:
        x, y = (sum(z[n]) / len(z[n]) for z in share)
        up, down = up + (y > x), down + (x > y)
        print(f"| {n} | {sum(share[0][n])}/{len(share[0][n])} | {sum(share[1][n])}/{len(share[1][n])} |")
    print()
    for arm, got, of_arm in zip(arms, share, runs_):
        xs = [x for res in of_arm for n, x in res.items() if n in both or "issues_solved" in x]
        print(f"{','.join(arm)}: solved per run {sum(sum(got[n]) for n in both) / len(arm):.1f} of {len(both)}, hidden checks "
              f"{sum(x['passed'] for x in xs)}/{sum(x['of'] for x in xs)}, old tests broken {sum(len(x['old_tests_broken']) for x in xs)}")
    m = up + down
    p = min(1.0, 2 * sum(comb(m, i) for i in range(min(up, down) + 1)) / 2 ** m) if m else 1.0
    print(f"better in {b}: {up} issues, better in {a}: {down}, equal: {len(both) - m}. Exact sign test p = {p:.3f}: "
          + ("a difference is shown" if p < 0.05 else "no difference shown"))
    if min(map(len, arms)) < 3:
        print("Fewer than three runs per arm: a hint, not a result.")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["compare"] and len(a) != 4 or len(a) < (2 if a[:1] in (["make"], ["make-big"], ["selftest"]) else 3) or a[0] not in ("make", "make-big", "selftest", "start", "drive", "grade", "compare"):
        raise SystemExit(__doc__)
    root = os.path.abspath(a[1])
    if a[0] == "make":
        make(root)
    elif a[0] == "make-big":
        make_big(root)
    elif a[0] == "selftest":
        selftest(root)
    elif a[0] == "start":
        start(root, a[2], a[a.index("--skill") + 1] if "--skill" in a else None)
    elif a[0] == "drive":
        drive(root, a[2], a[3:])
    elif a[0] == "grade":
        grade(root, a[2], a[3:])
    else:
        compare(root, *a[2:4])
