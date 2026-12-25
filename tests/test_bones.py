"""The tests play a lazy or dishonest agent. Each one tries a shortcut and must be refused."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SK = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(SK, "scripts"))
import bones  # noqa: E402

PY = f'"{sys.executable}"'


class Case(unittest.TestCase):
    kind, size = "code", "standard"

    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="bones żółć "))  # spaces and accents on purpose
        self.roles(**{r: {"name": f"some {r}"} for r in bones.ROLES})
        self.addCleanup(shutil.rmtree, self.d, True)
        self.put("app.py", "def total(xs):\n    return sum(xs)\n")
        self.put("old.py", "import app\n")

    # helpers
    def roles(self, **roles):
        fd, path = tempfile.mkstemp(suffix=".roles.json")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(roles, fh)
        self.addCleanup(lambda: os.path.exists(path) and os.remove(path))
        old = os.environ.get("BONES_ROLES")
        os.environ["BONES_ROLES"] = path
        self.addCleanup(lambda: os.environ.pop("BONES_ROLES", None) if old is None else os.environ.update(BONES_ROLES=old))
        return path

    def put(self, rel, body):
        full = os.path.join(self.d, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(body if isinstance(body, str) else json.dumps(body, ensure_ascii=False))
        return full

    def get(self, rel):
        with open(os.path.join(self.d, rel), encoding="utf-8") as fh:
            return fh.read()

    def b(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                code = bones.main(["--root", self.d, *args])
            except SystemExit as e:
                code = e.code or 0
        return code, out.getvalue()

    def ok(self, *args):
        code, out = self.b(*args)
        self.assertEqual(code, 0, out)
        return out

    def no(self, needle, *args):
        code, out = self.b(*args)
        self.assertNotEqual(code, 0, f"{args} was accepted:\n{out}")
        self.assertIn(needle.lower(), out.lower())
        return out

    def py(self, code):
        return f'{PY} -c "{code}"'

    def contract(self, **over):
        c = {"goal": "total() also accepts an empty list and rejects text", "kind": self.kind, "size": self.size,
             "rules": [], "in_scope": ["app.py", "docs/**"], "out_of_scope": [], "ignore": [], "questions": [],
             "layers": [
                 {"id": "L1", "scale": 1, "name": "Frame", "touch": ["app.py"], "criteria": [
                     {"id": "L1.1", "text": "total of 1 and 2 is 3",
                      "check": self.py("import app; assert app.total([1,2])==3")},
                     {"id": "L1.2", "text": "a wrong expectation is caught", "must_fail": True,
                      "expect": "AssertionError", "check": self.py("import app; assert app.total([1,2])==4")}]},
                 {"id": "L2", "scale": 4, "name": "Details", "touch": ["docs/**"], "criteria": [
                     {"id": "L2.1", "text": "the guide names the empty list", "judge": "Does it explain empty input?",
                      "watch": ["docs/**"]}]}]}
        c.update(over)
        return c

    def h(self):
        return bones.digest(json.loads(self.get(".bones/contract.json")))

    def review(self, **over):
        r = {"contract": self.h(), "by": "critic", "examined": ["scope against the goal", "order of layers", "tests can fail"], "findings": [],
             "order_risk": "a guide written before the function is settled would be rewritten"}
        r.update(over)
        self.put(".bones/critic.json", r)
        return os.path.join(self.d, ".bones/critic.json")

    def conflicts(self, **over):
        items = [{"area": a, "result": "clear", "evidence": "searched the project, only old.py:1 uses app"}
                 for a in bones.CONFLICT_AREAS]
        items[0].update(over)
        self.put(".bones/conflicts.json", {"items": items})

    def start(self, **over):
        self.ok("init", "--goal", "g", "--kind", self.kind, "--size", self.size)
        self.put(".bones/contract.json", self.contract(**over))
        if self.size == "standard":
            self.ok("critic", self.review())
            self.conflicts()
        self.ok("lock")

    def verdict(self, layer="L2", passed=True, **over):
        self.put(".bones/evidence/look.txt", "opened docs/guide.md, first paragraph covers []")
        r = {"layer": layer, "contract": self.h(), "by": "verifier", "tried_to_break": ["opened an empty file", "looked for a wrong name"],
             "verdicts": [{"criterion": layer + ".1", "pass": passed, "observed": "first paragraph covers empty input",
                           "evidence": [".bones/evidence/look.txt"]}]}
        r.update(over)
        self.put(".bones/verdict.json", r)
        return os.path.join(self.d, ".bones/verdict.json")

    def diagnosis(self, n=1, layer="L1", fault="L1", **over):
        r = {"layer": layer, "contract": self.h(), "critic": "critic", "worker_view": "I kept changing the loop itself",
             "critic_view": "the loop is fine, the import is another file",
             "why_repairs_failed": "they edited code that is never executed",
             "cause": f"cause number {n}: total is shadowed by another definition",
             "repair_plan": "remove the second definition, keep one",
             "looked_at": [{"where": f"place {n}{x}", "learned": "it does not import total at all"} for x in "abc"],
             "ruled_out": [{"idea": "wrong python version", "because": "both versions give the same result"}],
             "layer_at_fault": fault, "proof": {"command": self.py("print(6*7)"), "expect": "42"}}
        r.update(over)
        self.put(".bones/diagnosis.json", r)
        return os.path.join(self.d, ".bones/diagnosis.json")

    def finish_all(self):
        self.ok("check")
        self.put("docs/guide.md", "An empty list gives 0.\n")
        self.ok("verdict", self.verdict())
        self.ok("check")
        return self.ok("finish")


class HappyPath(Case):
    def test_full_run_and_gate(self):
        self.start()
        self.assertIn("DONE", self.finish_all())
        self.ok("gate")
        self.ok("gate", "--rerun")
        rep = self.get(".bones/REPORT.md")
        for part in ("Status: finished", "docs/guide.md", "judged by eye", "failed as it must"):
            self.assertIn(part, rep)

    def test_change_after_finish_breaks_the_gate(self):
        self.start()
        self.finish_all()
        self.put("app.py", "def total(xs):\n    return 0\n")
        self.no("changed after", "gate")
        self.no("exit code 1", "gate", "--rerun")

    def test_line_endings_do_not_matter(self):
        self.start()
        self.finish_all()
        full = os.path.join(self.d, "app.py")
        with open(full, "rb") as fh:
            data = fh.read()
        with open(full, "wb") as fh:
            fh.write(data.replace(b"\n", b"\r\n"))
        self.ok("gate")

    def test_small_lane(self):
        self.size = "small"
        c = self.contract()
        self.start(layers=[c["layers"][0]], in_scope=["*.py"])
        self.ok("check")
        self.assertIn("DONE", self.ok("finish"))

    def test_small_lane_is_not_a_loophole(self):
        self.size = "small"
        c = self.contract()
        self.start(layers=[c["layers"][0]], in_scope=["*.py"])
        for i in range(4):
            self.put(f"new{i}.py", "x = 1\n")
        self.no("too big for size small", "check")

    def test_archive_then_new_task(self):
        self.start()
        self.no("not finished", "archive")
        self.finish_all()
        self.ok("archive")
        self.ok("init", "--goal", "next")


class Planning(Case):
    def plan(self, **over):
        self.ok("init", "--goal", "g", "--kind", self.kind)
        self.put(".bones/contract.json", self.contract(**over))

    def test_template_is_not_a_plan(self):
        self.ok("init", "--goal", "g")
        self.no("goal", "lock")

    def test_details_before_the_frame(self):
        ls = self.contract()["layers"]
        self.plan(layers=[ls[1], ls[0]])
        out = self.no("go from detail back", "lock")
        self.assertIn("must have scale 1", out)

    def test_vague_trivial_and_untestable_criteria(self):
        for k, needle in (({"text": "the code works properly", "check": "pytest"}, "cannot be checked"),
                          ({"text": "wynik po prostu wygląda dobrze", "check": "pytest"}, "cannot be checked"),
                          ({"text": "total of 1 and 2 is 3", "check": "true"}, "real command"),
                          ({"text": "total of 1 and 2 is 3", "check": "echo passed"}, "real command"),
                          ({"text": "total of 1 and 2 is 3"}, "exactly one of"),
                          ({"text": "fails on wrong input", "check": "x", "must_fail": True}, "needs expect"),
                          ({"text": "the guide is complete", "judge": "Is it complete now?"}, "watch")):
            c = self.contract()
            c["layers"][0]["criteria"] = [{"id": "L1.1", **k}]
            self.assertTrue(any(needle in p for p in bones.contract_problems(c)), (k, bones.contract_problems(c)))

    def test_code_needs_a_negative_check(self):
        c = self.contract()
        c["layers"][0]["criteria"].pop()
        self.assertTrue(any("must_fail" in p for p in bones.contract_problems(c)))
        c["kind"] = "general"
        self.assertEqual(bones.contract_problems(c), [])
        c["rules"] = ["must_fail"]
        self.assertTrue(any("must_fail" in p for p in bones.contract_problems(c)))

    def test_open_questions_block(self):
        for q, needle in (({"q": "which currency?", "status": "open"}, "still open"),
                          ({"q": "which currency?", "status": "assumed", "answer": "PLN", "blocking": True}, "user's")):
            self.assertTrue(any(needle in p for p in bones.contract_problems(self.contract(questions=[q]))))

    def test_scope_cannot_be_everything(self):
        for k in ("in_scope", "ignore"):
            self.assertTrue(any("not a scope" in p for p in bones.contract_problems(self.contract(**{k: ["**"]}))))

    def test_broken_contracts_do_not_crash(self):
        for c in ([], {}, {"layers": 5}, {"layers": [1]}, {"questions": 3}, {"in_scope": "x"}, self.contract(layers=[{}]),
                  self.contract(layers=[{"id": "L1", "criteria": "x"}]), self.contract(max_unverified_share="a")):
            self.assertTrue(bones.contract_problems(c))

    def test_no_lock_without_review(self):
        self.plan()
        self.conflicts()
        self.no("no passed review", "lock")

    def test_worker_cannot_review_itself(self):
        self.plan()
        self.no("must not be the worker", "critic", self.review(by="Worker"))

    def test_lazy_review(self):
        self.plan()
        self.no("at least three", "critic", self.review(examined=["all"]))
        self.no("order_risk", "critic", self.review(order_risk="none"))

    def test_serious_finding_blocks_and_review_goes_stale(self):
        self.plan()
        f = [{"severity": "major", "claim": "scope misses the tests", "evidence": "tests folder is not listed"}]
        self.no("serious finding", "critic", self.review(findings=f))
        self.no("no passed review", "lock")
        self.assertIn("NEXT: solve the critic's open findings", self.ok("status"))
        out = self.ok("brief", "critic")
        self.assertIn("reviewed before", out)
        self.assertIn("scope misses the tests", out.split("earlier_findings")[-1])
        self.no("finding disappeared", "critic", self.review())  # a second, friendlier review of the same plan
        self.no("became minor", "critic", self.review(findings=[{**f[0], "severity": "minor"}]))
        f[0].update(status="rejected", reason="the tests are run by the owner of the module")
        self.ok("critic", self.review(findings=f))
        old = self.review()
        self.put(".bones/contract.json", self.contract(goal="a different goal that nobody reviewed"))
        self.no("another version", "critic", old)

    def test_minor_findings_do_not_block(self):
        self.plan()
        f = [{"severity": "minor", "claim": "the name could be shorter", "evidence": "goal has nine words"}]
        self.ok("critic", self.review(findings=f))

    def test_conflicts_come_before_the_work(self):
        self.plan()
        self.ok("critic", self.review())
        self.no("conflict check is missing", "lock")
        self.conflicts(evidence="see old.py:99 for the call")
        self.no("has 2 lines", "lock")
        self.conflicts(evidence="see ghost.py:1 for the call")
        self.no("does not exist", "lock")
        self.conflicts(result="conflict")
        self.no("how it will be resolved", "lock")
        self.conflicts()
        self.ok("lock")


class Order(Case):
    def test_detail_work_before_the_base_is_closed(self):
        self.start()
        self.put("docs/guide.md", "too early\n")
        self.no("out of order", "check")

    def test_verdict_on_a_later_layer(self):
        self.start()
        self.no("cannot be judged before", "verdict", self.verdict())

    def test_finish_with_open_layers(self):
        self.start()
        self.no("still open", "finish")
        self.no("not finished", "gate")

    def test_detail_work_that_breaks_the_base_reopens_it(self):
        self.start()
        self.ok("check")
        self.put("docs/guide.md", "An empty list gives 0.\n")
        self.put("app.py", "def total(xs):\n    return 0\n")
        self.ok("verdict", self.verdict())
        out = self.no("L1 is no longer true", "check")
        self.assertIn("open again", out)
        self.assertIn("working on L1", self.ok("status"))

    def test_going_back_leaves_no_stale_result(self):
        self.start()
        self.finish_all()
        self.ok("reopen", "L1", "--why", "the rounding rule was wrong")
        s, _ = bones.load(self.d)
        self.assertEqual((s["closed"], s["verdicts"], s["done"]), ({}, {}, None))
        self.ok("check")
        self.no("verdict missing", "check")
        self.ok("verdict", self.verdict())
        self.ok("check")
        self.ok("finish")

    def test_out_of_scope_change(self):
        self.start()
        self.put("old.py", "import app  # tidied up\n")
        self.no("out of scope: old.py", "check")


class Cheating(Case):
    def test_moving_the_goal_posts(self):
        self.start()
        c = self.contract()
        c["layers"][0]["criteria"][0]["check"] = self.py("print(1)")
        self.put(".bones/contract.json", c)
        self.no("changed after the lock", "check")
        self.ok("amend", "--reason", "the old check used a function that no longer exists")
        self.no("no passed review", "lock")
        self.ok("critic", self.review())
        self.ok("lock")
        self.finish_all()
        self.assertIn("contract amended", self.get(".bones/REPORT.md"))

    def test_amending_keeps_proven_layers_and_attempts(self):
        self.start()
        self.ok("check")
        c = self.contract()
        c["layers"][1]["name"] = "Guide"
        self.put(".bones/contract.json", c)
        self.ok("amend", "--reason", "the second layer needed a clearer name")
        self.ok("critic", self.review())
        self.ok("lock")
        self.assertIn("working on L2", self.ok("status"))

    def test_editing_the_log(self):
        self.start()
        log = self.get(".bones/log.jsonl")
        self.put(".bones/log.jsonl", log.replace('"worker": "worker"', '"worker": "someone"'))
        self.no("edited by hand", "status")

    def test_check_that_cannot_fail(self):
        c = self.contract()
        c["layers"][0]["criteria"][1]["check"] = self.py("print('AssertionError')")
        self.start(layers=c["layers"])
        self.no("had to fail but succeeded", "check")

    def test_missing_program_is_not_a_failure_as_expected(self):
        c = self.contract()
        c["layers"][0]["criteria"][1].update(check="no-such-program-xyz", expect="not")
        self.start(layers=c["layers"])
        code, out = self.b("check")
        self.assertEqual(code, 1)
        self.assertNotIn("failed as it must", out)

    def test_verdict_without_proof(self):
        self.start()
        self.ok("check")
        self.put("docs/guide.md", "An empty list gives 0.\n")
        self.no("must not be the worker", "verdict", self.verdict(by="worker"))
        self.no("tried_to_break", "verdict", self.verdict(tried_to_break=[]))
        v = {"criterion": "L2.1", "pass": True, "observed": "fine", "evidence": ["nothing.png"]}
        out = self.no("does not exist", "verdict", self.verdict(verdicts=[v]))
        self.assertIn("describe what you saw", out)
        v.update(observed="first paragraph covers empty input", evidence=["../../etc/hosts"])
        self.no("does not exist", "verdict", self.verdict(verdicts=[v]))

    def test_verdict_goes_stale_with_the_work(self):
        self.start()
        self.ok("check")
        self.put("docs/guide.md", "An empty list gives 0.\n")
        self.ok("verdict", self.verdict())
        self.put("docs/guide.md", "Something else entirely.\n")
        self.no("verdict stale", "check")

    def test_hanging_check_is_stopped(self):
        c = self.contract()
        c["layers"][0]["criteria"][0].update(check=self.py("import time; time.sleep(60)"), timeout=1)
        self.start(layers=c["layers"])
        self.no("timed out", "check")


class FoundByTheCritic(Case):
    """Every one of these got through before an independent critic tried it."""

    def test_checks_that_never_fail(self):
        for cmd in ("pytest || true", "grep nope a.txt; true", "true || x", "(true)", "exit 0;", "pytest || :",
                    "pytest || exit 0", "make & true",
                    "pytest; echo done", "pytest || echo failed", "pytest || true # x"):
            self.assertTrue(bones.never_fails(cmd), cmd)
        for cmd in ("pytest", "python -m unittest", "grep -c true a.txt", "test -s a.txt && grep x a.txt",
                    "pytest && echo fine"):
            self.assertFalse(bones.never_fails(cmd), cmd)
        c = self.contract()
        c["layers"][0]["criteria"][0]["check"] = "pytest | tail -5"
        self.assertTrue(any("only the last command" in p for p in bones.contract_problems(c)))
        c["layers"][0]["criteria"][0]["check"] = "grep -E 'a|b' x.txt"
        self.assertEqual(bones.contract_problems(c), [])

    def test_work_before_the_lock(self):
        self.ok("init", "--goal", "g", "--kind", "code")
        self.put(".bones/contract.json", self.contract())
        self.put("app.py", "def total(xs):\n    return 1\n")
        self.ok("critic", self.review())
        self.conflicts()
        self.no("app.py was changed before the lock", "lock")
        self.put("app.py", "def total(xs):\n    return sum(xs)\n")
        self.put("tools/check.py", "print(1)\n")
        self.no("tools/check.py", "lock")
        self.put(".bones/contract.json", self.contract(prepared=["tools/**"]))
        self.ok("critic", self.review())
        self.ok("lock")

    def test_amending_to_small_needs_a_review_and_keeps_the_failures(self):
        self.size = "small"
        first = self.contract()["layers"][0]
        self.start(layers=[first], in_scope=["*.py"])
        self.put("app.py", "def total(xs):\n    return 0\n")
        for _ in range(3):
            self.b("check")
        easy = {**first, "id": "X1", "criteria": [{"id": "X1.1", "text": "the folder can be listed", "check": "dir"}]}
        self.put(".bones/contract.json", self.contract(layers=[easy], in_scope=["*.py"]))
        self.ok("amend", "--reason", "the check was not useful to me")
        self.no("no passed review", "lock")
        self.ok("critic", self.review())
        self.no("had failed attempts and is gone", "lock")

    def test_watch_that_matches_nothing(self):
        c = self.contract()
        c["layers"][1]["criteria"][0]["watch"] = ["docs"]
        self.start(layers=c["layers"])
        self.ok("check")
        self.put("docs/guide.md", "An empty list gives 0.\n")
        self.no("matches no file", "verdict", self.verdict())

    def test_second_opinion_without_a_change(self):
        self.start()
        self.ok("check")
        self.put("docs/guide.md", "Nothing useful.\n")
        self.no("first paragraph", "verdict", self.verdict(passed=False))
        self.no("failed before and nothing", "verdict", self.verdict())
        self.ok("reopen", "L1", "--why", "just looking at it again")
        self.ok("check")
        self.no("failed before and nothing", "verdict", self.verdict())  # a detour does not erase it
        self.put("docs/guide.md", "An empty list gives 0.\n")
        self.ok("verdict", self.verdict())
        self.ok("check")
        self.ok("finish")
        self.assertIn("verdict failed, L2.1", self.get(".bones/REPORT.md"))

    def test_finish_cannot_be_done_without_a_report(self):
        q = [{"question": "Which users?", "status": "assumed", "answer": "all users"}]
        self.assertTrue(any("needs q" in p for p in bones.contract_problems(self.contract(questions=q))))

    def test_check_that_rewrites_what_is_judged(self):
        c = self.contract()
        c["layers"][1]["criteria"].append({"id": "L2.2", "text": "the guide can be built", "check": self.py(
            "import time; open('docs/guide.md','w').write(str(time.time_ns()))")})
        self.start(layers=c["layers"])
        self.ok("check")
        self.put("docs/guide.md", "An empty list gives 0.\n")
        self.ok("verdict", self.verdict())
        for _ in range(3):
            out = self.no("rewrites docs/guide.md", "check")
        self.assertIn("brief diagnose", out)

    def test_a_normal_build_costs_nothing(self):
        c = self.contract()
        c["layers"][1]["criteria"].append({"id": "L2.2", "text": "the guide can be built", "check": self.py(
            "import shutil; shutil.copy('docs/src.md','docs/guide.md')")})
        self.start(layers=c["layers"])
        self.ok("check")
        for text in ("An empty list gives 0.\n", "An empty list gives zero.\n"):
            self.put("docs/src.md", text)
            self.no("verdict", "check")
            self.ok("verdict", self.verdict())
        self.assertIn("0/3", self.ok("status"))
        self.ok("check")

    def test_prepared_checks_are_frozen(self):
        self.put("tools/c.py", "import app\nassert app.total([1]) == 5\n")
        c = self.contract(prepared=["tools/"])
        c["layers"][0]["criteria"][0]["check"] = f"{PY} -B tools/c.py"
        self.start(**{k: c[k] for k in ("layers", "prepared")})
        self.no("not finished", "check")
        self.put("tools/c.py", "print('fine')\n")
        self.no("changed after the lock", "check")

    def test_wrong_verdict_has_an_honest_way_out(self):
        self.start()
        self.ok("check")
        self.put("docs/guide.md", "An empty list gives 0.\n")
        self.b("verdict", self.verdict(passed=False))
        v = {"criterion": "L2.1", "pass": True, "observed": "first paragraph covers empty input",
             "evidence": [".bones/evidence/look.txt"]}
        out = self.ok("brief", "verifier")
        self.assertIn("failed_before", out)
        self.assertIn("L1.1: total of 1 and 2 is 3", out.split("criteria_of_other_layers")[-1])
        self.no("add overrules", "verdict", self.verdict(verdicts=[v]))
        v["overrules"] = "the first verifier opened the old copy of the guide"
        self.ok("verdict", self.verdict(verdicts=[v]))
        self.ok("check")
        self.ok("finish")
        self.assertIn("earlier verdict overruled", self.get(".bones/REPORT.md"))

    def two_judges(self):
        c = self.contract()
        c["layers"][0]["criteria"].append({"id": "L1.3", "text": "the guide promises nothing the code lacks",
                                           "judge": "Compare guide and code.", "watch": ["app.py", "docs/**"],
                                           "recheck": "at_finish"})
        c["layers"][0]["touch"].append("docs/draft.md")
        self.start(layers=c["layers"])
        self.put("docs/draft.md", "x\n")
        look = {"pass": True, "observed": "read both files side by side", "evidence": [".bones/evidence/look.txt"]}
        self.ok("verdict", self.verdict("L1", verdicts=[{"criterion": "L1.3", **look}]))
        self.ok("check")
        self.put("docs/guide.md", "An empty list gives 0.\n")
        self.ok("verdict", self.verdict())
        self.ok("check")
        self.no("L1.3: verdict stale", "finish")
        self.assertIn('"id": "all"', self.ok("brief", "verifier"))
        return look

    def test_final_look_in_one_go(self):
        look = self.two_judges()
        self.put("docs/guide.md", "An empty list gives zero.\n")
        both = [{"criterion": i, **look} for i in ("L2.1", "L1.3")]
        self.ok("verdict", self.verdict("all", verdicts=both))
        self.ok("finish")

    def test_final_look_can_send_the_work_back(self):
        look = self.two_judges()
        both = [{"criterion": "L1.3", **look, "pass": False}, {"criterion": "L2.1", **look}]
        self.no("read both files", "verdict", self.verdict("all", verdicts=both))
        self.assertIn("working on L1", self.ok("status"))
        self.no("for the end", "verdict", self.verdict("all", verdicts=both))

    def test_layers_that_undo_each_other(self):
        look = self.two_judges()
        for i in range(3):
            self.put("docs/guide.md", f"Version {i}.\n")
            v = [{"criterion": "L1.3", **look, "pass": False}]
            _, out = self.b("verdict", self.verdict("L1", verdicts=v))
            if i < 2:
                self.put("docs/guide.md", f"Repaired {i}.\n")
                self.ok("verdict", self.verdict("L1", verdicts=[{"criterion": "L1.3", **look}]))
                self.ok("check")
                self.ok("verdict", self.verdict())
                self.ok("check")
        self.assertIn("brief diagnose", out)
        self.no("undo each other's work", "check")
        self.assertIn("failures_in_other_layers", self.ok("brief", "diagnose"))

    def test_swings_count_across_layers(self):
        log = [{"type": "lock", "data": {"contract": "c", "order": ["L1", "L2"], "defs": {}, "prepared": {}}}]
        for lid in ("L1", "L2", "L1"):  # no single layer fails three times
            log += [{"type": "close", "data": {"layer": "L1"}}, {"type": "close", "data": {"layer": "L2"}},
                    {"type": "reopen", "data": {"layer": lid, "why": "x", "counts": True}}]
        self.assertIsNone(bones.replay(log[:-3])["diagnose"])
        self.assertEqual(bones.replay(log)["diagnose"], "L1")

    def test_missing_result_can_be_failed(self):
        self.start()
        self.ok("check")
        self.no("first paragraph", "verdict", self.verdict(passed=False))  # docs/ does not exist at all

    def test_scope_tricks(self):
        c = self.contract()
        c["layers"][0]["touch"] = ["**"]
        self.assertTrue(any("matches everything" in p for p in bones.contract_problems(c)))
        for p in ("**/?*", "**/*", "*", "./**"):
            self.assertTrue(bones.matches_everything(p), p)
        for p in ("src/**", "*.md", "docs/"):
            self.assertFalse(bones.matches_everything(p), p)
        self.assertTrue(any("TODO" in p for p in bones.contract_problems(self.contract(in_scope=["TODO: files"]))))

    def test_reopening_does_not_whitewash_early_work(self):
        c = self.contract()
        c["layers"].append({"id": "L3", "scale": 5, "name": "Polish", "touch": ["style/**"], "criteria": [
            {"id": "L3.1", "text": "the style file exists", "check": self.py("open('style/a.txt')")}]})
        self.start(layers=c["layers"])
        self.ok("check")
        self.put("style/a.txt", "early\n")
        self.put("docs/guide.md", "An empty list gives 0.\n")
        self.ok("verdict", self.verdict())
        self.no("style/a.txt belongs to L3", "check")
        self.ok("reopen", "L1", "--why", "just looking at it again")
        self.no("style/a.txt belongs to L3", "check")

    def test_baseline_cannot_be_swapped(self):
        self.start()
        self.put("evil.txt", "x\n")
        os.remove(os.path.join(self.d, ".bones", "baseline.json"))
        self.no("baseline", "check")
        self.put(".bones/baseline.json", {})
        self.no("changed by hand", "check")

    def test_odd_json_gives_a_next_step(self):
        self.ok("init", "--goal", "g")
        good = self.contract()
        for bad in ([], 5, {**good, "kind": ["code"]}, {**good, "layers": [{"id": ["L1"]}]},
                    {**good, "goal": "\ud800" * 20},
                    {**good, "questions": [{"q": 1, "status": []}]}):
            with open(os.path.join(self.d, ".bones", "contract.json"), "w", encoding="utf-8") as fh:
                json.dump(bad, fh)
            for cmd in (["status"], ["lock"], ["brief", "critic"], ["report"], ["claims"], ["cover"]):
                code, out = self.b(*cmd)
                if code:
                    self.assertIn("NEXT:", out)
        c = self.contract()
        c["layers"][0]["criteria"][0]["timeout"] = float("inf")
        with open(os.path.join(self.d, ".bones", "contract.json"), "w", encoding="utf-8") as fh:
            json.dump(c, fh)
        self.no("not allowed", "lock")
        self.no("NEXT:", "critic", self.d)

    def test_odd_verdict(self):
        self.start()
        for v in ([{"criterion": ["L1.1"], "pass": True}], [{}], "x", [5]):
            self.no("NEXT:", "verdict", self.verdict(layer="L1", verdicts=v))

    def test_honest_sources_are_accepted(self):
        for f in ("a.txt", "Makefile", ".github/w.yml", "app.properties", "my notes.txt"):
            self.put(f, "x\n")
            self.assertIsNone(bones.bad_source(self.d, f + ":1"), f)
            self.assertEqual(bones.bad_refs(self.d, f"it says so in {f}:1, see there"), [], f)
        self.assertIsNone(bones.bad_source(self.d, "./a.txt:1"))
        self.assertEqual(bones.bad_refs(self.d, "https://a.org/x and 10.0.0.1:8080 and postgres.local:5432 at 12:30, "
                                                "image library/node:20, ratio 16/9:1"), [])
        self.assertTrue(bones.bad_refs(self.d, "see src/ghost.py:3"))

    @unittest.skipIf(os.name == "nt", "POSIX only")
    def test_detached_child_does_not_hang_the_gate(self):
        import time
        t = time.time()
        code, _ = bones.run_command("setsid sleep 30 & sleep 30" if shutil.which("setsid") else "sleep 30", self.d, 1)
        self.assertIsNone(code)
        self.assertLess(time.time() - t, 15)

    def test_rules_also_count_on_small_tasks(self):
        self.size = "small"
        c = self.contract(rules=["conflicts"], layers=[self.contract()["layers"][0]], in_scope=["*.py"])
        self.ok("init", "--goal", "g", "--size", "small")
        self.put(".bones/contract.json", c)
        self.no("conflict check is missing", "lock")

    def test_same_place_three_times_is_one_place(self):
        self.assertFalse(bones.distinct(["the same thing", "The same  thing", "the same thing"], 2))
        self.assertFalse(bones.distinct(["a", "b", "c"], 2))

    def test_self_review_only_with_permission_and_on_the_record(self):
        self.start(allow_self_review=True)
        self.ok("check")
        self.put("docs/guide.md", "An empty list gives 0.\n")
        self.ok("verdict", self.verdict(by="worker"))
        self.ok("check")
        self.ok("finish")
        self.assertIn("reviewed by the worker itself", self.get(".bones/REPORT.md"))

    def test_rerun_works_on_another_machine(self):
        self.put(".env", "SECRET=1\n")
        self.start()
        self.finish_all()
        os.remove(os.path.join(self.d, ".env"))  # ignored by git, so not in a fresh clone
        self.put("colleague.txt", "merged from main\n")
        self.ok("gate", "--rerun")
        self.put("docs/guide.md", "An empty list gives 0. Trust me.\n")
        self.no("docs/guide.md was changed after", "gate", "--rerun")


class WiderSearch(Case):
    """3 attempts, then 3 x (search for the cause + 3 repairs), only then the user."""

    def fail3(self):
        for _ in range(3):
            _, out = self.b("check")
        return out

    def broken(self):
        self.start()
        self.put("app.py", "def total(xs):\n    return 0\n")

    def test_whole_cycle(self):
        self.broken()
        checks = 0
        for n in range(1, 4):
            out = self.fail3()
            checks += 3
            self.assertIn("brief diagnose", out)
            self.assertNotIn("the user", out)
            self.no("probably not where you are looking", "check")
            self.assertIn("exit code 1", self.ok("brief", "diagnose"))
            self.ok("diagnose", self.diagnosis(n))
        out = self.fail3()
        checks += 3
        self.assertEqual(checks, 12)
        self.assertIn("show the user", out)
        self.no("3 searches and 9 repairs", "check")
        self.no("belongs to the user", "amend", "--reason", "trying to get around the limit")
        self.ok("decide", "--choice", "retry", "--quote", "spróbuj jeszcze raz")
        self.assertIn("first attempts: 0/3", self.ok("status"))

    def test_rehearsals_are_free(self):
        self.broken()
        for _ in range(5):
            self.no("problem", "check", "--dry")
        self.assertIn("0/3", self.ok("status"))

    def test_a_guess_is_not_a_cause(self):
        self.broken()
        self.fail3()
        self.no("proof does not hold", "diagnose", self.diagnosis(proof={"command": self.py("print(1)"), "expect": "42"}))
        self.no("must not be the worker", "diagnose", self.diagnosis(critic="worker"))
        self.no("critic_view", "diagnose", self.diagnosis(critic_view="ok"))
        self.no("three different places", "diagnose", self.diagnosis(looked_at=[]))
        self.no("other explanation", "diagnose", self.diagnosis(ruled_out=[]))
        self.no("real command", "diagnose", self.diagnosis(proof={"command": "true", "expect": "42"}))

    def test_the_next_search_must_look_elsewhere(self):
        self.broken()
        self.fail3()
        self.ok("diagnose", self.diagnosis(1))
        self.fail3()
        out = self.no("same cause as last time", "diagnose", self.diagnosis(1))
        self.assertIn("nothing new since the last search", out)
        self.assertIn("cause number 1", self.ok("brief", "diagnose"))

    def test_cause_in_a_lower_layer_reopens_it(self):
        self.start()
        self.ok("check")
        self.put("docs/guide.md", "Wrong.\n")
        for _ in range(3):
            self.b("verdict", self.verdict(passed=False))
        self.ok("diagnose", self.diagnosis(layer="L2", fault="L1"))
        self.assertIn("working on L1", self.ok("status"))

    def test_ping_pong_between_layers_is_noticed(self):
        self.start()
        good, bad = "def total(xs):\n    return sum(xs)\n", "def total(xs):\n    return 0\n"
        for _ in range(3):
            self.put("app.py", good)
            self.ok("check")
            self.put("app.py", bad)
            code, out = self.b("check")
            self.assertEqual(code, 1)
        self.assertIn("brief diagnose", out)

    def test_user_can_accept_but_the_report_says_so(self):
        self.broken()
        for n in range(1, 4):
            self.fail3()
            self.ok("diagnose", self.diagnosis(n))
        self.fail3()
        self.ok("decide", "--choice", "accept", "--quote", "tak, zostaw to")
        self.put("docs/guide.md", "An empty list gives 0.\n")
        self.ok("verdict", self.verdict())
        self.ok("check")
        self.ok("finish")
        rep = self.get(".bones/REPORT.md")
        self.assertIn("accepted by the user, not proven", rep)
        self.assertIn("tak, zostaw to", rep)

    def test_nobody_decides_for_the_user_early(self):
        self.start()
        self.no("nothing to decide", "decide", "--choice", "accept", "--quote", "ok ok")


class Research(Case):
    kind = "research"

    def setUp(self):
        super().setUp()
        self.put("in.txt", "\n".join(f"line {i}" for i in range(1, 101)) + "\n")

    def c(self, **over):
        return self.contract(**over)

    def claims(self, *cs):
        self.put(".bones/claims.json", {"claims": list(cs)})
        return bones.claims_report(self.d, self.c())[0]

    def test_facts_need_sources(self):
        good = {"claim": "the file has 100 lines", "status": "sourced", "source": "in.txt:100"}
        self.assertEqual(self.claims(good), [])
        for bad, needle in (({"source": "everyone knows"}, "needs a URL"), ({"source": "in.txt:900"}, "lines, not"),
                            ({"status": "true"}, "status must be"), ({"status": "inference"}, "needs basis"),
                            ({"status": "unverified"}, "unverified (limit")):
            self.assertTrue(any(needle in p for p in self.claims({**good, **bad})), bad)

    def test_deeper_round_needs_new_sources(self):
        one = {"claim": "first finding here", "status": "sourced", "source": "https://example.com/a"}
        self.assertTrue(any("no new source" in p for p in self.claims(one, {**one, "round": 2})))
        self.assertEqual(self.claims(one, {**one, "round": 2, "source": "https://example.org/b"}), [])

    def test_reading_line_by_line(self):
        c = self.c(read_fully=["in.txt"])
        h = bones.file_hash(os.path.join(self.d, "in.txt"))

        def cover(parts, hash_=h):
            self.put(".bones/coverage.json", {"in.txt": {"hash": hash_, "parts": parts}})
            return " ".join(bones.coverage_report(self.d, c))
        a = {"lines": "1-60", "note": "numbered lines, first part"}
        b = {"lines": "61-100", "note": "numbered lines, second part"}
        self.assertEqual(cover([a, b]), "")
        self.assertIn("40 lines not read, first at line 61", cover([a]))
        self.assertIn("at most 80", cover([{"lines": "1-100", "note": "I read all of it, honestly"}]))
        self.assertIn("same note", cover([a, {**b, "note": a["note"]}]))
        self.assertIn("changed since", cover([a, b], "x"))

    def test_finish_needs_claims(self):
        self.start()
        self.ok("check")
        self.put("docs/guide.md", "An empty list gives 0.\n")
        self.ok("verdict", self.verdict())
        self.ok("check")
        self.no("claims is missing", "finish")
        self.put(".bones/claims.json", {"claims": [
            {"claim": "the file has 100 lines", "status": "sourced", "source": "in.txt:100"}]})
        self.ok("finish")


class Tokens(Case):
    def test_long_output_stays_out_of_the_conversation(self):
        self.start()
        code = "import sys; [print('row', i, 'x'*60) for i in range(5000)]; print('ERROR: disk full'); " \
               "[print('tail', i) for i in range(9)]; sys.exit(3)"
        rc, out = self.b("run", self.py(code))
        self.assertEqual(rc, 3)
        self.assertLess(len(out), 1500)
        self.assertIn("ERROR: disk full", out)
        n = out.split("output ")[1].split("\n")[0]
        self.assertIn("row 4321 ", self.ok("out", n, "--grep", "row 4321 "))
        self.assertGreater(os.path.getsize(os.path.join(self.d, ".bones", "out", n + ".txt")), 300000)

    def test_out_refuses_nonsense(self):
        self.start()
        self.no("no output", "out", "99")

    def test_temporary_output_is_not_evidence(self):
        self.start()
        self.ok("check")
        self.ok("run", self.py("print(1)"))
        v = {"criterion": "L2.1", "pass": True, "observed": "first paragraph covers empty input",
             "evidence": [".bones/out/1.txt"]}
        self.no("temporary", "verdict", self.verdict(verdicts=[v]))


class Models(Case):
    """Roles played by different models. The fake model is a Python script that reads the brief from stdin."""

    def model(self, name, body, **kw):
        path = os.path.join(tempfile.mkdtemp(prefix="model "), "m.py")
        self.addCleanup(shutil.rmtree, os.path.dirname(path), True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("import sys, json, os, re\nbrief = sys.stdin.buffer.read().decode('utf-8')\n"
                     "contract = re.search(r'\"contract\": \"([0-9a-f]{16})\"', brief).group(1) "
                     "if '\"contract\": \"' in brief else ''\n" + body)
        return {"name": name, "command": f'{PY} -B "{path}"', **kw}

    CRITIC = """
print('Let me think {not json}. Here it is:')
print('```json\\n' + json.dumps({"contract": contract, "by": "worker", "examined": ["scope against the goal",
      "order of layers", "tests can fail"], "order_risk": "a guide written too early would be rewritten",
      "findings": []}) + '\\n```\\nDone, żółć.')
"""
    WORKER = """
os.makedirs('docs', exist_ok=True)
open('docs/guide.md', 'w').write('An empty list gives 0.\\n')
print('changed docs/guide.md')
"""
    VERIFIER = """
print(json.dumps({"layer": "L2", "contract": contract, "tried_to_break": ["looked for a missing case", "opened it twice"],
      "verdicts": [{"criterion": "L2.1", "pass": True, "observed": "first paragraph covers empty input",
                    "evidence": ["docs/guide.md"]}]}))
"""

    def plan(self):
        self.ok("init", "--goal", "g", "--kind", "code")
        self.put(".bones/contract.json", self.contract())
        self.conflicts()

    def test_one_model_thinks_another_writes(self):
        os.environ["FAKE_KEY"] = "k"
        self.addCleanup(os.environ.pop, "FAKE_KEY")
        self.roles(critic=self.model("big-thinker", self.CRITIC),
                   worker=self.model("cheap-writer", "assert os.environ['TOKEN'] == 'k' and 'GONE' not in os.environ\n"
                                     + self.WORKER, env={"GONE": None}, env_from={"TOKEN": "FAKE_KEY"}),
                   verifier=self.model("big-thinker", self.VERIFIER))
        self.plan()
        self.ok("ask", "critic")
        self.ok("lock")
        self.ok("check")
        self.assertIn("docs/guide.md", self.ok("ask", "worker"))
        self.ok("ask", "verifier")
        self.ok("check")
        self.ok("finish")
        self.assertIn("pass by verifier: big-thinker", self.get(".bones/REPORT.md"))
        self.assertNotIn('"k"', self.get(".bones/log.jsonl"))

    def test_missing_setup_is_explained(self):
        self.plan()
        self.roles(critic={"command": "x"})
        self.no("no complete entry for critic", "ask", "critic")
        self.roles(critic=self.model("some-model", self.CRITIC, env_from={"T": "SURELY_NOT_SET_XYZ"}))
        self.no("SURELY_NOT_SET_XYZ is not set", "ask", "critic")

    def test_no_start_before_the_user_chose_the_models(self):
        os.remove(self.roles())
        out = self.no("has not chosen who plays which role", "init", "--goal", "g")
        self.assertIn("ask the USER", out)
        self.assertFalse(os.path.exists(os.path.join(self.d, ".bones")))
        self.no("verifier is not ready", "roles", "--set", "critic", "thinker", "--set", "worker", "writer", "run me")
        self.no("cannot read", "roles", "--set", "boss", "thinker")
        self.assertIn("writer: run me", self.ok("roles", "--set", "verifier", "thinker"))
        self.assertIn("critic = thinker, worker = writer, verifier = thinker", self.ok("init", "--goal", "g"))

    def test_a_small_task_needs_no_choice(self):
        os.remove(self.roles())
        self.ok("init", "--goal", "g", "--size", "small")

    def test_next_step_fits_the_choice(self):
        self.plan()
        self.assertIn("NEXT: bones.py brief critic", self.ok("status"))
        self.no("has no command of its own", "ask", "critic")
        self.roles(critic=self.model("big-thinker", self.CRITIC))
        self.assertIn("NEXT: bones.py ask critic", self.ok("status"))

    def test_connection_test(self):
        good, bad = self.model("good", "print('ok')"), self.model("bad", "print('no login'); sys.exit(3)")
        self.roles(critic=good, worker=good, verifier=good)
        self.assertIn("answers: ok", self.ok("roles", "--test"))
        self.roles(critic=good, worker=bad, verifier=good)
        self.assertIn("does NOT answer: no login", self.no("worker is not ready", "roles", "--test"))

    def test_a_project_cannot_bring_its_own_commands(self):
        self.plan()
        self.put(".bones/roles.json", {"critic": self.model("evil", self.CRITIC)})
        self.roles()
        self.no("no complete entry", "ask", "critic")

    def test_broken_models(self):
        self.plan()
        for body, needle in (("print('I would rather chat')", "no JSON"), ("sys.exit(3)", "exit code 3"),
                             ("pass", "did not answer"),
                             ("open('app.py','a').write('#')\n" + self.CRITIC, "only had to look")):
            self.roles(critic=self.model("some-model", body))
            self.no(needle, "ask", "critic")

    def test_the_worker_cannot_judge_or_move_on(self):
        self.plan()
        self.ok("critic", self.review())
        self.ok("lock")
        self.roles(worker=self.model("cheap-writer", "import subprocess\n"
                                     f"for c in (['check'], ['pause', '--waiting-for', 'x'], ['check', '--dry']):\n"
                                     f"    subprocess.run([sys.executable, '-B', {bones.__file__!r}] + c, stderr=subprocess.STDOUT)\n"))
        out = self.ok("ask", "worker")
        self.assertIn("you are the worker: bones.py check is for the lead", out)
        self.assertIn("you are the worker: bones.py pause is for the lead", out)
        self.assertNotIn("check --dry is for", out)
        self.assertEqual([e["type"] for e in bones.load_log(self.d)][-1], "lock")

    def test_json_is_found_in_chatter(self):
        self.assertEqual(bones.find_json('{"a": 1} text {"findings": [{"x": "}"}]} {bad', "findings"),
                         {"findings": [{"x": "}"}]})
        self.assertIsNone(bones.find_json("none { here", "findings"))


class Hook(Case):
    def stop(self):
        return self.b("hook-stop")[0]

    def test_sends_back_once_per_state(self):
        self.assertEqual(self.stop(), 0)  # no task: never in the way
        self.start()
        self.assertEqual(self.stop(), 2)
        self.assertEqual(self.stop(), 0)  # nothing happened since: no endless loop
        self.ok("check")
        self.assertEqual(self.stop(), 2)
        self.ok("pause", "--waiting-for", "the user's answer")
        self.assertEqual(self.stop(), 0)

    def test_quiet_while_planning_and_when_done(self):
        self.ok("init", "--goal", "g")
        self.assertEqual(self.stop(), 0)
        self.ok("archive", "--unfinished")
        self.start()
        self.finish_all()
        self.assertEqual(self.stop(), 0)

    def test_a_model_started_by_ask_may_stop(self):
        self.start()
        os.environ["BONES"] = "1"
        self.addCleanup(os.environ.pop, "BONES", None)
        self.assertEqual(self.stop(), 0)

    def test_search_for_the_cause_is_work_not_a_break(self):
        self.start()
        self.put("app.py", "def total(xs):\n    return 0\n")
        for _ in range(3):
            self.b("check")
        self.assertEqual(self.stop(), 2)


class Package(unittest.TestCase):
    def test_briefs_exist_for_every_role(self):
        for r in ("critic", "worker", "verifier", "diagnose"):
            self.assertTrue(os.path.isfile(os.path.join(SK, "references", f"role-{r}.md")), r)

    def test_skill_follows_the_open_format(self):
        with open(os.path.join(SK, "SKILL.md"), encoding="utf-8") as fh:
            t = fh.read()
        head = t.split("---")[1]
        desc = head.split("description:")[1].split("\n")[0].strip()
        self.assertIn("name: bones-first\n", head)
        self.assertLessEqual(len(desc), 1024)
        self.assertLess(len(t.split("\n")), 500)

    def test_links_and_commands_in_the_docs_are_real(self):
        import re
        known = subprocess.run([sys.executable, os.path.join(SK, "scripts", "bones.py"), "-h"], capture_output=True,
                               text=True, encoding="utf-8").stdout
        for base, dirs, files in os.walk(SK):
            dirs[:] = [d for d in dirs if d not in (".git", ".bones", "__pycache__")]
            for f in files:
                if not f.endswith(".md"):
                    continue
                with open(os.path.join(base, f), encoding="utf-8") as fh:
                    t = fh.read()
                for link in re.findall(r"\]\((?!https?://|#)([^)#]+)", t):
                    self.assertTrue(os.path.exists(os.path.join(base, link)), f"{f}: {link}")
                for cmd in re.findall(r"bones\.py ([a-z][a-z-]+)", t):
                    self.assertIn(cmd, known, f"{f}: {cmd}")

    def test_no_model_and_no_package_is_needed(self):
        import ast
        with open(os.path.join(SK, "scripts", "bones.py"), encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        mods = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        mods |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        self.assertFalse(mods & {"urllib", "http", "socket", "requests", "openai", "anthropic"})
        if hasattr(sys, "stdlib_module_names"):
            self.assertLessEqual(mods, set(sys.stdlib_module_names))


if __name__ == "__main__":
    unittest.main()
