#!/usr/bin/env python3
"""Benchmark: 24 real issues of the library sqlglot, judged by tests its authors wrote. No model does the grading.

  bench.py make DIR              clone sqlglot, build the 24 tasks, keep only checks that fail before and pass after the real fix
  bench.py start DIR RUN         fresh folders DIR/runs/RUN/01 ... 24, one per issue: give each to one agent (or one structure)
  bench.py grade DIR RUN [NN..]  run the hidden checks and the old tests on what the agents left behind
  bench.py compare DIR RUN RUN.. a table of pairs: which run solved which issue

The agent sees only its folder: the library as it was just before the real fix, and REQUEST.md with one example.
Keep DIR out of the agents' reach (another user, another machine, or at least an unrelated path that no prompt names).
Needs git, network access to GitHub for `make`, Python 3.10+, and: pip install duckdb pandas pytz python-dateutil numpy
"""
import ast
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

URL = "https://github.com/tobymao/sqlglot"
HEAD = "d6aef3ee9"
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
        r = subprocess.run([sys.executable, py, *args, out], capture_output=True, text=True, timeout=timeout, env=env)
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


def make_one(root, i, k):
    repo, n = os.path.join(root, "sqlglot"), f"{i + 1:02}"
    home = os.path.join(root, "issues", n)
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
    f, cls, _, (keep, line) = shown
    words = {w.id for w in ast.walk(ast.parse(line)) if isinstance(w, ast.Name)}
    need = [x for x in keep if any(isinstance(y, ast.Assign) and {z.id for t in y.targets for z in ast.walk(t) if isinstance(z, ast.Name)} & words
                                   for y in ast.parse(x).body)]
    with open(os.path.join(start, "REQUEST.md"), "w", encoding="utf-8") as fh:
        fh.write(f"""Users of our SQL library sqlglot have reported this:

## {title}

One example of how it should behave afterwards, written like our own tests (in the style of `{f}`, class `{cls}`; the helpers are in
tests/dialects/test_dialect.py):

```python
{chr(10).join([*need, line])}
```

Please solve it in this repository. The example is only an example: solve the problem behind it for all similar inputs, in the way the
rest of the library does it. Everything that works today has to keep working, unless the report asks for a different result. Add tests.
Do not use the network, pip, or another copy of the library on this machine.
""")
    ran, real_old = run(OLD, fixed, old), [u for u in real if u != shown]
    if "crashed" in ran:
        return n, k, "left out: " + ran["crashed"][-200:]
    base = run(OLD, start, old)
    with open(os.path.join(home, "hidden.json"), "w", encoding="utf-8") as fh:
        json.dump({"commit": k, "title": title, "checks": real_old, "may_fail": sorted({*ran["bad"], *base["bad"]}), "old_tests": base["ran"]}, fh)
    shutil.rmtree(fixed)
    return n, k, f"{len(real_old)} hidden checks, {base['ran']} old tests: {title}"


def make(root):
    os.makedirs(root, exist_ok=True)
    repo = os.path.join(root, "sqlglot")
    if not os.path.isdir(repo):
        subprocess.run(["git", "clone", "-q", "--shallow-since=2026-11-20", URL, repo], check=True)
    git(repo, "cat-file", "-e", HEAD)
    with concurrent.futures.ThreadPoolExecutor(max(1, (os.cpu_count() or 2) - 0)) as pool:
        for x in pool.map(lambda a: make_one(root, *a), enumerate(ISSUES)):
            print(*x, flush=True)


def folders(root):
    return sorted(n for n in os.listdir(os.path.join(root, "issues")) if os.path.isfile(os.path.join(root, "issues", n, "hidden.json")))


def start(root, name):
    for n in folders(root):
        dst = os.path.join(root, "runs", name, n)
        if os.path.exists(dst):
            raise SystemExit(f"{dst} exists: choose another name for the run")
        shutil.copytree(os.path.join(root, "issues", n, "start"), dst)
        for a in (["init", "-q"], ["add", "-A"], ["-c", "user.name=x", "-c", "user.email=x@x", "commit", "-qm", "start"]):
            subprocess.run(["git", "-C", dst, *a], check=True, capture_output=True)
        print(dst)


def grade_one(root, name, n):
    home, code = os.path.join(root, "issues", n), os.path.join(root, "runs", name, n)
    with open(os.path.join(home, "hidden.json"), encoding="utf-8") as fh:
        h = json.load(fh)
    got = hidden(code, os.path.join(home, "tests_after"), h["checks"])
    old = run(OLD, code, os.path.join(home, "tests_before"))
    broken = [x for x in old.get("bad", []) if x not in h["may_fail"]] if "crashed" not in old else ["the library cannot be imported"]
    return {"issue": n, "title": h["title"], "passed": sum(got), "of": len(got), "old_tests_broken": broken, "solved": all(got) and not broken,
            "changed": bool(git(code, "status", "--porcelain").strip() or git(code, "rev-list", "--count", "HEAD").strip() != "1")}


def grade(root, name, only):
    path = os.path.join(root, "runs", name, "result.json")
    res = {}
    if os.path.exists(path):
        with open(path) as fh:
            res = json.load(fh)
    with concurrent.futures.ThreadPoolExecutor(os.cpu_count() or 2) as pool:
        for x in pool.map(lambda n: grade_one(root, name, n), only or folders(root)):
            res[x["issue"]] = x
            print(f"{x['issue']} {'SOLVED' if x['solved'] else 'open  '} {x['passed']:2}/{x['of']:2} hidden, {len(x['old_tests_broken'])} old broken"
                  f"{'' if x['changed'] else ', NOTHING CHANGED'}: {x['title']}", flush=True)
    with open(path, "w") as fh:
        json.dump(res, fh, indent=1)
    print(f"{name}: solved {sum(x['solved'] for x in res.values())}/{len(res)}, hidden checks {sum(x['passed'] for x in res.values())}/"
          f"{sum(x['of'] for x in res.values())}, old tests broken {sum(len(x['old_tests_broken']) for x in res.values())}")


def compare(root, *names):
    all_ = {}
    for x in names:
        with open(os.path.join(root, "runs", x, "result.json")) as fh:
            all_[x] = json.load(fh)
    print("| Issue | " + " | ".join(names) + " |\n|---|" + "---|" * len(names))
    for n in folders(root):
        print(f"| {n} | " + " | ".join("not run" if n not in all_[x] else ("solved" if all_[x][n]["solved"] else "open")
                                        + f" {all_[x][n]['passed']}/{all_[x][n]['of']}" for x in names) + " |")
    a, b = names[:2] if len(names) > 1 else (names[0], names[0])
    both = [n for n in folders(root) if n in all_[a] and n in all_[b]]
    only_a, only_b = ([n for n in both if all_[p][n]["solved"] and not all_[q][n]["solved"]] for p, q in ((a, b), (b, a)))
    print(f"\nsolved only by {a}: {len(only_a)} {only_a}\nsolved only by {b}: {len(only_b)} {only_b}")
    n, k = len(only_a) + len(only_b), min(len(only_a), len(only_b))
    if n:
        from math import comb
        p = min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)
        print(f"exact sign test on the {n} issues that differ: p = {p:.3f} (above 0.05: no difference shown)")


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 2 or a[0] not in ("make", "start", "grade", "compare"):
        raise SystemExit(__doc__)
    root = os.path.abspath(a[1])
    if a[0] == "make":
        make(root)
    elif a[0] == "start":
        start(root, a[2])
    elif a[0] == "grade":
        grade(root, a[2], a[3:])
    else:
        compare(root, *a[2:])
