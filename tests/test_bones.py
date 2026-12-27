"""The tests play a lazy or dishonest agent. Each one tries a shortcut and must be refused."""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SK = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(SK, "scripts"))
sys.path.insert(0, HERE)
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
             "sharpened": {"understood": "total() is called with user input; it must not surprise the caller",
                           "professional": ["check who calls it today", "decide what an empty list means"],
                           "raw_material": ["app.py", "old.py"], "outside_check": "the callers give the same results as before",
                           "proposals": ["a function for averages"]},
             "why_no_split": "one function and its guide: the guide waits for the function",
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
             "against_request": "covers the request; the guide was added and is small",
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
        self.ok("init", "--request", "make total() safe", "--goal", "g", "--kind", self.kind, "--size", self.size)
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
        self.ok("init", "--request", "make total() safe", "--goal", "next")


class Planning(Case):
    def plan(self, **over):
        self.ok("init", "--request", "make total() safe", "--goal", "g", "--kind", self.kind)
        self.put(".bones/contract.json", self.contract(**over))

    def test_template_is_not_a_plan(self):
        self.ok("init", "--request", "make total() safe", "--goal", "g")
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

    def test_the_critic_loop_stops_and_asks_the_user(self):
        self.plan()
        f = [{"severity": "major", "claim": "scope misses the tests", "evidence": "tests folder is not listed"}]
        for n in range(1, 10):
            out = self.no("serious finding", "critic", self.review(findings=f))
            self.assertIn(f"review round {n}", out)
        self.assertIn("decide --choice retry|stop", out)
        self.no("has to decide", "critic", self.review(findings=f))
        self.assertIn("STATE: blocked", self.ok("status"))
        self.no("has to decide", "lock")
        self.no("only retry or stop", "decide", "--choice", "accept", "--quote", "leave it")
        self.ok("decide", "--choice", "retry", "--quote", "try once more please")
        self.assertIn("solve the critic's open findings", self.ok("status"))
        out = self.no("serious finding", "critic", self.review(findings=f))
        self.assertIn("review round 1", out)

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
        self.ok("init", "--request", "make total() safe", "--goal", "g", "--kind", "code")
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

    def doubtful(self):
        c = self.contract()
        c["layers"][1]["criteria"].append({"id": "L2.2", "text": "the guide has a file", "check": self.py("open('docs/guide.md')")})
        self.start(layers=c["layers"])
        self.good = {"criterion": "L2.1", "pass": True, "observed": "first paragraph covers empty input", "evidence": [".bones/evidence/look.txt"]}

    def test_a_doubt_on_a_layer_of_commands(self):
        """L1 has no question for a verifier. What he sees there all the same is neither a circle nor forgotten."""
        self.doubtful()
        self.ok("check")
        self.put("docs/guide.md", "empty input gives 0\n")
        self.no("does not see", "verdict", self.verdict(verdicts=[self.good, {"criterion": "L1.1", "pass": False, "observed": "it adds texts as well as numbers"}]))
        self.assertIn("[>] L1", self.ok("status"))
        self.assertIn("adds texts", self.ok("status"))
        self.assertIn("L1.1", self.ok("brief", "verifier"))
        self.no("L1.1: verdict failed", "check")
        self.put("other.txt", "nothing to do with it")
        self.assertIn("(verdict failed)", self.b("check")[1])
        os.remove(os.path.join(self.d, "other.txt"))
        self.put("app.py", "def total(xs):\n    return sum(int(x) for x in xs)\n")
        self.no("L1.1: verdict stale", "check")
        self.ok("verdict", self.verdict("L1", verdicts=[{"criterion": "L1.1", "pass": True, "observed": "texts are refused now, tried three of them"}]))
        self.ok("check")

    def test_doubt_and_verdict_in_one_answer(self):
        self.doubtful()
        self.ok("check")
        self.put("docs/guide.md", "empty input gives 0\n")
        no = {**self.good, "pass": False, "observed": "it does not say what empty means"}
        self.b("verdict", self.verdict(verdicts=[no, {"criterion": "L2.2", "pass": False, "observed": "the guide is in mirror writing"}]))
        for word in ("mirror writing", "what empty means"):
            self.assertIn(word, self.ok("status"))
            self.assertIn(word, self.ok("brief", "worker"))
        self.assertEqual(bones.load(self.d)[0]["rounds"]["L2"], 1)
        self.no("what empty means", "verdict", self.verdict(verdicts=[no]))  # somebody else who sees the same may say so

    def test_a_skipped_command_is_no_doubt(self):
        self.doubtful()
        self.ok("check")
        self.put("docs/guide.md", "empty input gives 0\n")
        self.ok("verdict", self.verdict(verdicts=[self.good, {"criterion": "L2.2", "pass": None, "observed": "run by the script"}]))
        self.ok("check")

    def test_the_worker_hears_why_the_layer_is_open_again(self):
        self.start()
        self.ok("check")
        self.ok("reopen", "L1", "--why", "the unit is missing everywhere")
        self.assertIn("the unit is missing", self.ok("brief", "worker"))

    def test_the_end_asks_for_what_is_to_be_confirmed(self):
        c = self.contract()
        c["layers"][1]["criteria"][0]["recheck"] = "at_finish"
        c["layers"].append({"id": "L3", "scale": 5, "name": "Polish", "touch": ["docs/more.md"], "criteria": [
            {"id": "L3.1", "text": "there is more", "check": self.py("open('docs/more.md')")}]})
        c["why_no_split"] += "; L3 is one line"
        self.start(layers=c["layers"], why_no_split=c["why_no_split"])
        self.ok("check")
        self.put("docs/guide.md", "empty input gives 0\n")
        self.ok("verdict", self.verdict())
        self.ok("check")
        self.put("docs/more.md", "more\n")
        self.ok("check")
        self.assertIn("confirmed at the end: L2.1", self.ok("status"))

    def test_a_fault_no_command_sees_is_kept(self):
        c = self.contract()
        c["layers"][1]["criteria"].append({"id": "L2.2", "text": "the guide has a file", "check": self.py("open('docs/guide.md')")})
        self.start(layers=c["layers"])
        self.ok("check")
        self.put("docs/guide.md", "empty input gives 0\n")
        good = {"criterion": "L2.1", "pass": True, "observed": "first paragraph covers empty input", "evidence": [".bones/evidence/look.txt"]}
        self.no("does not see", "verdict", self.verdict(verdicts=[good, {"criterion": "L2.2", "pass": False, "observed": "the guide is in mirror writing"}]))
        self.assertIn("mirror writing", self.ok("status"))
        self.assertIn("mirror writing", self.ok("brief", "worker"))
        self.ok("verdict", self.verdict(verdicts=[good]))
        self.no("L2.2: verdict failed", "check")
        self.put("docs/guide.md", "empty input gives 0, readable\n")
        self.no("L2.2: verdict stale", "check")
        self.ok("verdict", self.verdict(verdicts=[good, {"criterion": "L2.2", "pass": True, "observed": "readable from left to right now"}]))
        self.ok("check")

    def test_status_after_a_repaired_command(self):
        c = self.contract()
        c["layers"][1]["criteria"].append({"id": "L2.2", "text": "the guide says zero", "check": self.py("assert 'zero' in open('docs/guide.md').read()")})
        self.start(layers=c["layers"])
        self.ok("check")
        self.put("docs/guide.md", "empty input\n")
        self.no("L2 is not finished", "check")
        self.put("docs/guide.md", "empty input gives zero\n")
        self.no("verdict missing", "check")
        self.assertIn("what is missing is the verdict", self.ok("status"))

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
        self.ok("init", "--request", "make total() safe", "--goal", "g")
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
        self.ok("init", "--request", "make total() safe", "--goal", "g", "--size", "small")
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
        self.assertIn("the user allowed the worker to review his own work", self.get(".bones/REPORT.md"))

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

    def test_the_verifier_sees_what_a_command_does_not(self):
        self.start()
        self.ok("check")
        self.put("docs/guide.md", "An empty list gives 0.\n")
        v = self.verdict()
        with open(v, encoding="utf-8") as fh:
            d = json.load(fh)
        c = self.c()
        c["layers"][1]["criteria"].append({"id": "L2.7", "text": "the guide exists and is not empty", "check": self.py("open('docs/guide.md')")})
        self.put(".bones/contract.json", c)
        self.ok("amend", "--reason", "one more command for the guide")
        self.ok("critic", self.review())
        self.ok("lock")
        d["contract"] = bones.load(self.d)[0]["locked"]
        d["verdicts"].append({"criterion": "L2.7", "pass": False, "observed": "the example in the guide crashes", "evidence": ["docs/guide.md"]})
        self.no("a fault that its command does not see: the example in the guide crashes", "verdict", self.put(".bones/v2.json", d) or os.path.join(self.d, ".bones/v2.json"))
        d["verdicts"][-1]["pass"] = True
        self.put(".bones/v2.json", d)
        self.no("nothing it watches has changed since", "verdict", os.path.join(self.d, ".bones/v2.json"))
        d["verdicts"][-1]["overrules"] = "the example was read in the wrong shell"
        self.put(".bones/v2.json", d)
        self.ok("verdict", os.path.join(self.d, ".bones/v2.json"))
        self.assertNotIn("what is missing is the verdict", self.ok("status"))

    def test_facts_are_fixed_after_the_end(self):
        self.test_finish_needs_claims()
        self.ok("gate")
        self.put("c.json", {"claims": []})
        self.no("the task is finished", "claims", "--from", "lead", "--add", os.path.join(self.d, "c.json"))
        os.remove(os.path.join(self.d, "c.json"))
        self.put(".bones/claims.json", {"claims": [
            {"claim": "the file has 900 lines", "status": "sourced", "source": "in.txt:100"}]})
        self.no("claims changed after", "gate")

    def test_nobody_compared_the_facts(self):
        self.start()
        c = self.c()
        for x in c["layers"]:
            x["criteria"] = [k for k in x["criteria"] if not k.get("judge")] or [
                {"id": x["id"] + ".9", "text": "the guide exists and is not empty", "check": self.py("open('docs/guide.md')")}]
        self.assertIn("facts need a reader", " ".join(bones.contract_problems(c)))

    def test_changed_claims_need_a_new_look(self):
        self.start()
        self.ok("check")
        self.put("docs/guide.md", "An empty list gives 0.\n")
        one = {"claim": "the file has 100 lines", "status": "sourced", "source": "in.txt:100"}
        self.put(".bones/claims.json", {"claims": [one]})
        self.assertIn("claims_with_their_sources", self.ok("brief", "verifier"))
        self.ok("verdict", self.verdict())
        self.put(".bones/claims.json", {"claims": [{**one, "claim": "the file has 999 lines"}]})
        self.no("verdict stale", "check")
        self.assertIn("what is missing is the verdict", self.ok("status"))
        self.ok("verdict", self.verdict())
        self.ok("check")
        self.ok("finish")
        self.assertIn("the file has 999 lines: in.txt:100", self.get(".bones/REPORT.md"))

    def test_finish_needs_claims(self):
        self.start()
        self.ok("check")
        self.put("docs/guide.md", "An empty list gives 0.\n")
        self.assertIn("every fact needs a source", self.ok("status"))
        self.no("claims.json: needs", "check")
        self.put(".bones/claims.json", {"claims": [
            {"claim": "the file has 100 lines", "status": "sourced", "source": "in.txt:100"}]})
        self.ok("verdict", self.verdict())
        self.ok("check")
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
      "order of layers", "tests can fail"], "against_request": "covers the request, adds a guide", "order_risk": "a guide written too early would be rewritten",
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
        self.ok("init", "--request", "make total() safe", "--goal", "g", "--kind", "code")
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
        out = self.no("has not chosen who plays which role", "init", "--request", "make total() safe", "--goal", "g")
        self.assertIn("ask the USER", out)
        self.assertFalse(os.path.exists(os.path.join(self.d, ".bones")))
        self.assertIn("still to choose: verifier", self.ok("roles", "--set", "critic", "thinker", "--set", "worker", "writer", "run me"))
        self.no("cannot read", "roles", "--set", "boss", "thinker")
        self.assertIn("writer: run me", self.ok("roles", "--set", "verifier", "thinker"))
        self.assertIn("critic = thinker, worker = writer, verifier = thinker", self.ok("init", "--request", "make total() safe", "--goal", "g"))

    def test_a_small_task_needs_no_choice(self):
        os.remove(self.roles())
        self.ok("init", "--request", "make total() safe", "--goal", "g", "--size", "small")

    def test_next_step_fits_the_choice(self):
        self.plan()
        self.assertIn("NEXT: bones.py brief critic", self.ok("status"))
        self.no("has no command of its own", "ask", "critic")
        self.roles(critic=self.model("big-thinker", self.CRITIC))
        self.assertIn("NEXT: bones.py ask critic", self.ok("status"))

    def test_topics_the_user_never_wants(self):
        self.ok("roles", "--skip", "fashion", "football")
        self.ok("init", "--request", "make total() safe", "--goal", "g", "--kind", "code")
        self.assertEqual(json.loads(self.get(".bones/contract.json"))["skip_topics"], ["fashion", "football"])
        self.assertNotIn("football", self.ok("roles", "--skip"))

    def test_notes_of_a_reviewer_do_not_cost_the_review(self):
        self.roles(critic={"name": "tidy", "command": self.reviewer("open('trial.py','w').write('1')")}, worker={"name": "ww"}, verifier={"name": "vv"})
        self.ok("init", "--request", "make total() safe", "--goal", "g", "--kind", "code")
        self.put(".bones/contract.json", self.contract())
        self.conflicts()
        out = self.ok("ask", "critic")
        self.assertIn("New in the project since then: trial.py", out)
        os.remove(os.path.join(self.d, "trial.py"))
        self.ok("lock")

    def reviewer(self, extra):
        body = ("import json,re,sys\nt=sys.stdin.read()\n" + extra + "\nprint(json.dumps({'contract':re.search(r'\"contract\": \"([0-9a-f]{16})',t).group(1),"
                "'examined':['scope against the goal','order of layers','tests can fail'],'findings':[],'against_request':'covers the request; the guide is small',"
                "'order_risk':'a guide written before the function is settled would be rewritten'}))\n")
        fd, path = tempfile.mkstemp(suffix=".py")
        with os.fdopen(fd, "w") as fh:
            fh.write(body)
        self.addCleanup(os.remove, path)
        return f'{PY} "{path}"'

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
        self.assertEqual([e["type"] for e in bones.load_log(self.d)][-2:], ["lock", "asked"])
        self.assertIn("NEXT: read what the worker has changed", self.ok("status"))

    def test_json_is_found_in_chatter(self):
        self.assertEqual(bones.find_json('{"a": 1} text {"findings": [{"x": "}"}]} {bad', "findings"),
                         {"findings": [{"x": "}"}]})
        self.assertIsNone(bones.find_json("none { here", "findings"))


def card(tid, needs=(), reads=(), writes=None, check=None, **kw):
    return {"id": tid, "goal": f"part {tid} exists and returns its value", "needs": list(needs), "reads": list(reads),
            "writes": writes or [f"parts/{tid.lower()}.py"], "gives": f"value() in parts/{tid.lower()}.py returns an int",
            "assumes": ["values are whole numbers"],
            **({"why_waits": "it calls value() of the tasks before it"} if needs else {}),
            "check": check or f'{PY} -c "import parts.{tid.lower()} as p; assert p.value() > 0"', **kw}


class Tasks(Case):
    """Several workers at the same time, one result."""

    def cut(self, *cards, whole=None, **over):
        c = self.contract()
        c.pop("why_no_split")
        c["in_scope"] = ["app.py", "parts/**", "docs/**"]
        c["layers"][1] = {"id": "L2", "scale": 3, "name": "Parts", "tasks": list(cards), "criteria": [
            {"id": "L2.1", "text": "the parts add up to a positive number",
             "check": whole or self.py("import parts, os; assert len(os.listdir('parts')) > 1")}]}
        c.update(over)
        if "sources" in over.get("rules", []):
            c["layers"][1]["criteria"].append({"id": "L2.2", "text": "every fact is what its source says", "watch": ["parts/**"],
                                               "judge": "Do the sources say what the claims say?"})
        return c

    def plan(self, *cards, **over):
        self.ok("init", "--request", "make total() safe", "--goal", "g", "--kind", "code")
        self.put("parts/__init__.py", "")
        self.put(".bones/contract.json", self.cut(*cards, **over, prepared=["parts/__init__.py"]))
        self.conflicts()

    def go(self, *cards, **over):
        self.plan(*cards, **over)
        ps = [{"tasks": [x["id"], y["id"]], "hidden_link": "both use whole numbers, settled in app.py"}
              for x, y in bones.taskgraph.pairs(cards)]
        self.ok("critic", self.review(pairs=ps))
        self.ok("lock")
        self.ok("check")

    def work(self, tid, body="def value():\n    return 1\n", rel=None):
        self.put(f".bones/work/{tid}/" + (rel or f"parts/{tid.lower()}.py"), body)

    def state(self, tid):
        return bones.load(self.d)[0]["tasks"].get(tid, {}).get("state", "open")

    def test_three_at_once_then_the_whole(self):
        self.go(card("T1"), card("T2"), card("T3", needs=["T1", "T2"], reads=["parts/t1.py", "parts/t2.py"]))
        self.assertIn("NEXT: bones.py task start T1 T2", self.ok("status"))
        out = self.ok("task", "start")
        self.assertIn("brief task T1", out)
        self.assertIn("AT THE SAME TIME", out)
        self.no("T3 cannot start now", "task", "start", "T3")
        self.no("is not done", "check")
        self.assertIn('"runs at the same time"', self.ok("brief", "task", "T1"))
        self.no("changed nothing", "task", "done", "T1")
        self.work("T1")
        self.assertFalse(os.path.exists(os.path.join(self.d, "parts/t1.py")))
        self.ok("task", "done", "T1")
        self.assertTrue(os.path.exists(os.path.join(self.d, "parts/t1.py")))
        self.assertEqual(os.listdir(os.path.join(self.d, ".bones/work/T1")), [])
        self.work("T2")
        self.assertIn("Now ready: T3", self.ok("task", "done", "T2"))
        self.ok("task", "start", "T3")
        self.work("T3", "from parts import t1, t2\ndef value():\n    return t1.value() + t2.value()\n")
        self.ok("task", "done", "T3")
        self.ok("check")
        self.ok("finish")
        self.ok("gate", "--rerun")
        rep = self.get(".bones/REPORT.md")
        self.assertIn("| T3 ", rep)
        self.assertIn("a function for averages", rep)

    def test_status_names_the_verdict_when_every_task_is_done(self):
        """status said "bones.py check" again and again although only the verdict was missing."""
        self.go(card("T1"), card("T2"))
        c = json.loads(self.get(".bones/contract.json"))
        c["layers"][1]["criteria"].append({"id": "L2.2", "text": "both parts say what they return",
                                           "judge": "Does each part return a whole number?", "watch": ["parts/**"]})
        self.put(".bones/contract.json", c)
        self.ok("amend", "--reason", "the parts need a reader as well")
        ps = [{"tasks": ["T1", "T2"], "hidden_link": "both use whole numbers, settled in app.py"}]
        self.ok("critic", self.review(pairs=ps))
        self.ok("lock")
        self.ok("task", "start")
        for t in ("T1", "T2"):
            self.work(t)
            self.ok("task", "done", t)
        self.no("verdict missing", "check")
        out = self.ok("status")
        self.assertIn("what is missing is the verdict", out)
        self.assertIn("brief verifier", out)
        self.assertNotIn("bones.py check", out)

    def test_slow_work_still_meets_the_quick_checks_of_others(self):
        slow = self.py("import time; time.sleep(2.3)")
        self.go(card("T1", check=self.py("assert 'zz' not in open('app.py').read()")), card("T2", shares=["app.py"], check=slow))
        self.ok("task", "start")
        self.work("T1")
        self.ok("task", "done", "T1")
        self.work("T2")
        with open(os.path.join(self.d, ".bones/work/T2/app.py"), "a") as fh:
            fh.write("# zz\n")
        self.no("works alone, fails together", "task", "done", "T2")

    def test_status_leads_on_after_a_repair(self):
        """After a counted failure and its repair, `check` asked for the verifier and `status` for more repairs."""
        self.go(card("T1"), card("T2"), rules=[])
        c = json.loads(self.get(".bones/contract.json"))
        c["layers"][1]["criteria"].append({"id": "L2.2", "text": "both parts say what they return",
                                           "judge": "Does each part return a whole number?", "watch": ["parts/**"]})
        self.put(".bones/contract.json", c)
        self.ok("amend", "--reason", "the parts need a reader as well")
        self.ok("critic", self.review(pairs=[{"tasks": ["T1", "T2"], "hidden_link": "both use whole numbers, settled in app.py"}]))
        self.ok("lock")
        self.ok("task", "start")
        for t in ("T1", "T2"):
            self.work(t)
            self.ok("task", "done", t)
        self.no("verdict missing", "check")
        bad = [{"criterion": "L2.2", "pass": False, "observed": "the first part returns a text and not a number", "evidence": [".bones/evidence/look.txt"]}]
        self.b("verdict", self.verdict("L2", verdicts=bad))
        self.no("verdict failed", "check")
        self.assertIn("not right yet", self.ok("status"))
        self.put("parts/t1.py", "def value():\n    return 2\n")
        self.no("verdict stale", "check")
        self.assertIn("what is missing is the verdict", self.ok("status"))

    def test_a_broken_neighbour_is_repaired_and_not_paid_for(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        self.work("T1")
        self.ok("task", "done", "T1")
        self.put("parts/t1.py", "def value():\n    return 0\n")
        self.work("T2")
        for _ in range(3):
            self.no("not your fault", "task", "done", "T2")
        s = bones.load(self.d)[0]
        self.assertEqual((s["tasks"]["T2"]["fails"], len(s["msgs"])), (0, 1))
        self.assertIn("NEXT: bones.py task again T1", self.ok("status"))

    def test_a_merge_during_a_review_stays(self):
        self.go(card("T1"), card("T2"), card("T3"))
        self.ok("task", "start")
        self.work("T1", "def value():\n    return 0\n")
        for _ in range(3):
            self.b("task", "done", "T1")
        self.work("T2")
        fd, path = tempfile.mkstemp(suffix=".py")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write("import os,subprocess,sys\ne=dict(os.environ)\ne.pop('BONES_ROLE',None)\ne.pop('BONES',None)\n"
                     f"subprocess.run([sys.executable,{bones.__file__!r},'--root',{self.d!r},'task','done','T2'],env=e)\nprint('no idea')\n")
        self.addCleanup(os.remove, path)
        self.roles(critic={"name": "cc", "command": f'{PY} "{path}"'}, worker={"name": "ww"}, verifier={"name": "vv"})
        out = self.no("no JSON", "ask", "diagnose", "--say", "my own view of the cause")
        self.assertNotIn("New in the project", out)
        self.assertEqual(self.state("T2"), "done")
        self.assertTrue(os.path.isfile(os.path.join(self.d, "parts/t2.py")))

    def test_plans_that_collide(self):
        self.ok("init", "--request", "make total() safe", "--goal", "g", "--kind", "code")
        for cards, needle in (
                ([card("T1", writes=["parts/**"]), card("T2")], "T1 and T2 both change"),
                ([card("T1"), card("T2", reads=["parts/*.py"])], "T2 reads parts/*.py, which T1 changes"),
                ([card("T1", needs=["T2"]), card("T2", needs=["T1"])], "in a circle: T1 -> T2 -> T1"),
                ([card("T1"), card("T2", needs=["T9"])], "unknown task T9"),
                ([card("T1"), card("t1")], "unique id"),
                ([card("T1")], "one task is no split"),
                ([card("T1", check="true"), card("T2")], "a real command"),
                ([card("T1"), {**card("T2"), "assumes": []}], "takes for granted"),
                ([card("T1"), {**card("T2"), "reads": "x"}], "reads must be a list")):
            self.put(".bones/contract.json", self.cut(*cards))
            self.assertIn(needle, self.ok("status"), needle)
        self.put(".bones/contract.json", self.contract(why_no_split=""))
        self.assertIn("why_no_split: L2 has no tasks", self.ok("status"))
        c = self.cut(card("T1"), card("T2"))
        c["layers"][0]["tasks"] = [card("T8"), card("T9")]
        self.put(".bones/contract.json", c)
        self.assertIn("the first layer is one piece of work", self.ok("status"))

    def test_work_too_large_for_one_agent(self):
        self.ok("init", "--request", "make total() safe", "--goal", "g", "--kind", "code")
        self.put("parts/big.txt", "word " * 40000)
        self.put(".bones/contract.json", self.cut(card("T1", reads=["parts/big.txt"]), card("T2")))
        self.assertNotIn("T1: about", self.ok("status"))  # a long file is searched, not read ...
        self.put(".bones/contract.json", self.cut(card("T1", reads=["parts/big.txt"]), card("T2"), read_fully=["parts/big.txt"]))
        self.assertIn("T1: about 127,", self.ok("status"))
        self.put(".bones/contract.json", self.cut(card("T1", reads=["parts/big.txt"], own_lead=True), card("T2"),
                                                  read_fully=["parts/big.txt"]))
        self.assertNotIn("T1: about", self.ok("status"))
        c = self.contract()
        c["layers"][1]["touch"], c["read_fully"] = ["parts/**"], ["parts/big.txt"]
        self.put(".bones/contract.json", c)
        self.assertIn("L2: about 127,", self.ok("status"))

    def test_critic_has_to_look_at_pairs(self):
        self.plan(card("T1"), card("T2"), card("T3"))
        out = self.ok("brief", "critic")
        self.assertIn('"the_users_own_words": "make total() safe"', out)
        self.assertIn('"longest_chain"', out)
        self.no("for at least 3 pairs", "critic", self.review(pairs=[{"tasks": ["T1", "T2"], "hidden_link": "both use whole numbers here"}]))
        self.no("against_request", "critic", self.review(against_request="ok"))

    def test_change_outside_the_card(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        self.work("T1")
        self.work("T1", "x = 1\n", "app.py")
        self.no("T1 changed app.py, which is not in writes", "task", "done", "T1")

    def test_works_alone_fails_together(self):
        self.go(card("T1"), card("T2", writes=["parts/t2.py", "parts/conf.py"]))
        self.ok("task", "start")
        # T1 expects no conf, T2 brings one: no shared file, no declared link
        self.work("T1", "import os\ndef value():\n    return 0 if os.path.exists('parts/conf.py') else 1\n")
        self.ok("task", "done", "T1")
        self.work("T2")
        self.work("T2", "A = 1\n", "parts/conf.py")
        self.no("works alone, fails together: the check of T1", "task", "done", "T2")
        self.assertFalse(os.path.exists(os.path.join(self.d, "parts/conf.py")), "the merge was not undone")
        self.assertFalse(os.path.exists(os.path.join(self.d, "parts/t2.py")))
        self.assertEqual(self.state("T2"), "running")
        os.remove(os.path.join(self.d, ".bones/work/T2/parts/conf.py"))
        self.ok("task", "done", "T2")

    def test_slow_checks_wait_for_the_layer(self):
        old, bones.MERGE_BUDGET = bones.MERGE_BUDGET, -1
        self.addCleanup(setattr, bones, "MERGE_BUDGET", old)
        self.go(card("T1"), card("T2", writes=["parts/t2.py", "parts/conf.py"]))
        self.ok("task", "start")
        self.work("T1", "import os\ndef value():\n    return 0 if os.path.exists('parts/conf.py') else 1\n")
        self.ok("task", "done", "T1")
        self.work("T2")
        self.work("T2", "A = 1\n", "parts/conf.py")
        self.assertIn("1 other check(s) wait", self.ok("task", "done", "T2"))
        self.no("L2 is not finished", "check")  # nothing slips through

    def test_undeclared_reading_is_noticed(self):
        self.go(card("T1", writes=["parts/t1.py", "app.py"]), card("T2"))
        self.ok("task", "start")
        self.work("T1")
        self.ok("task", "done", "T1")
        self.work("T2", "from parts import t1 as other_part\nimport total_helper\n")
        self.ok("task", "again", "T1", "--why", "it needs a helper file")
        self.ok("task", "start", "T1")
        c = json.loads(self.get(".bones/contract.json"))
        self.assertEqual(c["layers"][1]["tasks"][0]["id"], "T1")
        self.work("T1", "def value():\n    return 2\n")
        self.ok("task", "done", "T1")
        self.no("fails in its own copy", "task", "done", "T2")  # t1 is not in its copy yet
        self.ok("task", "sync", "T2")
        self.work("T2", "from parts import t1\ndef value():\n    return t1.value()\n")
        self.ok("task", "done", "T2")

    def test_news_about_a_file_the_work_mentions(self):
        self.go(card("T1", writes=["parts/t1.py", "parts/rates.py"]), card("T2"))
        self.ok("task", "start")
        self.work("T1")
        self.work("T1", "EUR = 1\n", "parts/rates.py")
        self.ok("task", "done", "T1")
        self.work("T2", "# uses rates once it exists\ndef value():\n    return 1\n")
        self.no("T1 has changed parts/rates.py since you started", "task", "done", "T2")
        self.assertEqual(bones.load(self.d)[0]["tasks"]["T2"]["fails"], 0)
        self.assertIn("new version of parts/rates.py", self.ok("task", "sync", "T2"))
        self.ok("task", "done", "T2")

    def test_second_reader_may_correct_the_first(self):
        first = card("T1", check=self.py("import parts.t1 as p; assert p.value() == 1"))
        second = card("U1", needs=["T1"], writes=["parts/t1.py"], check=self.py("import parts.t1 as p; assert p.value() == 2"))
        self.go(first, card("T2"), {**second, "replaces": ["T1"]})
        self.ok("task", "start")
        self.work("T1")
        self.ok("task", "done", "T1")
        self.ok("task", "start", "U1")
        self.work("U1", "def value():\n    return 2\n", "parts/t1.py")
        self.ok("task", "done", "U1")
        self.work("T2")
        self.ok("task", "done", "T2")
        self.ok("check")
        self.put(".bones/contract.json", self.cut(first, {**second, "needs": [], "replaces": ["T1"]}))
        self.assertIn("T1 has to be in needs", "\n".join(bones.contract_problems(json.loads(self.get(".bones/contract.json")))))

    def test_shared_resource_is_never_used_twice(self):
        self.go(card("T1", uses=["db"]), card("T2", uses=["db"]), card("T3"))
        self.ok("task", "start")
        self.assertEqual([self.state(x) for x in ("T1", "T2", "T3")], ["running", "open", "running"])
        self.no("T2 cannot start now", "task", "start", "T2")
        self.work("T1")
        self.assertIn("Now ready: T2", self.ok("task", "done", "T1"))

    def test_limit_of_workers(self):
        self.go(card("T1"), card("T2"), card("T3"), max_parallel=2)
        self.ok("task", "start")
        self.assertEqual(self.state("T3"), "open")

    def test_three_failures_lead_to_a_wider_search(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        self.work("T1", "def value():\n    return -1\n")
        for _ in range(3):
            self.no("fails in its own copy", "task", "done", "T1")
        self.no("failed 3 times", "task", "done", "T1")
        self.assertIn("task T1", self.ok("brief", "diagnose"))
        self.work("T2")
        self.ok("task", "done", "T2")  # the others may finish
        self.ok("diagnose", self.diagnosis(layer="L2", fault="L2"))
        self.assertEqual(self.state("T2"), "done")
        self.work("T1")
        self.ok("task", "done", "T1")
        self.ok("check")

    def test_messages_have_to_be_answered(self):
        self.go(card("T1"), card("T2"), card("T3", needs=["T1"]))
        self.ok("task", "start")
        self.assertIn("Sent to T3", self.ok("tell", "T1", "change", "value() now returns cents, not euros"))
        self.assertIn("Sent to lead", self.ok("tell", "T1", "question", "is a negative value allowed here?"))
        self.assertIn("Sent to T2, T3", self.ok("tell", "T1", "assumption", "an empty list has the value one"))
        self.work("T2")
        self.no("message 3 (assumption from T1) has no answer", "task", "done", "T2")
        self.no("was not sent to T2", "reply", "1", "T2", "does not concern me")
        self.ok("reply", "3", "T2", "my part never gets a list")
        self.ok("task", "done", "T2")
        self.work("T1")
        self.ok("task", "done", "T1")
        self.ok("task", "start", "T3")
        self.assertIn("value() now returns cents", self.ok("brief", "task", "T3"))
        self.ok("reply", "1", "T3", "I divide by one hundred")
        self.ok("reply", "3", "T3", "my part never gets a list")
        self.work("T3")
        self.ok("task", "done", "T3")
        self.no("message 2 from T1", "check")
        self.ok("reply", "2", "lead", "no, never negative")
        self.assertIn("answer from lead", self.ok("inbox", "T1"))
        self.ok("check")
        self.no("unknown sender", "tell", "T9", "change", "something else entirely")
        self.ok("finish")
        self.assertIn("value() now returns cents", self.get(".bones/REPORT.md"))

    def test_late_assumption_reaches_the_lead(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        self.work("T1")
        self.ok("task", "done", "T1")
        self.assertIn("Sent to lead", self.ok("tell", "T2", "assumption", "values are never negative"))

    def test_next_agent_goes_on(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        self.no("knows nothing", "task", "handover", "T1", "--note", "tired")
        self.ok("task", "handover", "T1", "--note", "the file exists, the empty case is missing, see line 3")
        self.assertIn("the empty case is missing", self.ok("brief", "task", "T1"))

    def test_snapshot_cannot_be_swapped(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        self.work("T1", "x = 1\n", "app.py")
        base = bones.load(self.d)[0]["tasks"]["T1"]["base"]
        self.put(f".bones/work/T1.{base}.json", bones.manifest(os.path.join(self.d, ".bones/work/T1")))
        self.no("changed by hand", "task", "done", "T1")

    def test_changed_card_starts_again_the_rest_stays(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        self.work("T1")
        self.ok("task", "done", "T1")
        c = json.loads(self.get(".bones/contract.json"))
        c["layers"][1]["tasks"][1]["assumes"].append("never negative")
        self.put(".bones/contract.json", c)
        self.ok("amend", "--reason", "the second part needs one more agreement")
        self.ok("critic", self.review(pairs=[{"tasks": ["T1", "T2"], "hidden_link": "the sign of the value, now settled"}]))
        self.ok("lock")
        self.assertEqual((self.state("T1"), self.state("T2")), ("done", "open"))
        self.assertIn("is kept in", self.ok("task", "start", "T2"))

    def test_accepted_by_the_user_stays_accepted(self):
        log = [("init", {"worker": "w", "baseline": "b"}),
               ("lock", {"contract": "c", "order": ["A", "B"], "defs": {"A": 1, "B": 2}, "prepared": {}}), ("close", {"layer": "A"})]
        log += [("check", {"layer": "B", "ok": False, "counts": True, "results": []})] * 3
        log += [("diagnose", {"layer": "B", "layer_at_fault": "B"}), *[log[-1]] * 3] * 3
        log += [("decide", {"choice": "accept", "quote": "fine for me"}), ("reopen", {"layer": "A", "counts": False, "why": "stale"})]
        s = bones.replay([{"type": t, "data": d, "n": i} for i, (t, d) in enumerate(log)])
        self.assertEqual((sorted(s["closed"]), bones.current(s)), (["B"], "A"))

    def test_a_stuck_inner_lead_is_told_to_ask(self):
        self.go(card("T1", own_lead=True, writes=["parts/t1.py", "parts/note.md"]), card("T2"))
        self.ok("task", "start")
        out = bones.for_the_user(os.path.join(self.d, ".bones/work/T1"), "bones.py decide")
        self.assertIn("tell T1 blocked", out)
        self.assertEqual(bones.for_the_user(self.d, "bones.py decide"), "bones.py decide")

    def inner_task(self, small=False):
        """A finished bones-first task inside the copy of T1. Returns a Case that works there."""
        x = Tasks("test_limit_of_workers")
        x.d = os.path.join(self.d, ".bones/work/T1")
        if small:
            x.ok("init", "--size", "small", "--goal", "part T1 exists and returns its value")
            return x
        x.ok("init", "--request", "the card of T1", "--goal", "g", "--kind", "general")
        c = x.contract(kind="general", in_scope=["parts/t1.py", "parts/note.md"], questions=[
            {"q": "which currency is meant?", "status": "assumed", "answer": "euro"}])
        c["layers"] = [{"id": "L1", "scale": 1, "name": "Frame", "touch": ["parts/t1.py"], "criteria": [
            {"id": "L1.1", "text": "value() returns one", "check": card("T1")["check"]}]},
            {"id": "L2", "scale": 4, "name": "Details", "touch": ["parts/note.md"], "criteria": [
                {"id": "L2.1", "text": "the note exists and is not empty", "check": x.py("assert open('parts/note.md').read()")}]}]
        x.put(".bones/contract.json", c)
        x.ok("critic", x.review())
        x.ok("lock")
        self.work("T1", "# uses rates\ndef value():\n    return 1\n")
        x.ok("check")
        self.work("T1", "one\n", "parts/note.md")
        x.ok("check")
        return x

    def test_task_with_its_own_lead(self):
        self.go(card("T1", own_lead=True, writes=["parts/t1.py", "parts/note.md"]), card("T2", writes=["parts/t2.py", "parts/rates.py"]))
        self.ok("task", "start")
        self.assertIn("You are a lead yourself", self.ok("brief", "task", "T1"))
        self.work("T1")
        self.no("open a bones-first task in its copy", "task", "done", "T1")
        os.remove(os.path.join(self.d, ".bones/work/T1/parts/t1.py"))
        x = self.inner_task()
        self.no("inside the copy is not finished", "task", "done", "T1")
        x.ok("finish")
        self.work("T2")
        self.work("T2", "EUR = 1\n", "parts/rates.py")
        self.ok("task", "done", "T2")
        self.no("T2 has changed parts/rates.py", "task", "done", "T1")
        self.ok("task", "sync", "T1")
        self.ok("task", "done", "T1")  # what came in with the sync does not reopen the inner task
        self.assertTrue(os.path.exists(os.path.join(self.d, ".bones/evidence/T1-REPORT.md")))
        self.ok("check")
        self.ok("finish")
        self.assertIn("- T1: assumption: which currency is meant? -> euro", self.get(".bones/REPORT.md"))

    def test_inner_task_goes_on_after_a_sync(self):
        self.go(card("T1", own_lead=True, writes=["parts/t1.py", "parts/note.md"]), card("T2"))
        self.ok("task", "start")
        x = self.inner_task()
        self.work("T2")
        self.ok("task", "done", "T2")
        self.ok("task", "sync", "T1")
        x.ok("finish")
        self.ok("task", "done", "T1")

    def test_small_inner_task_is_no_split(self):
        self.go(card("T1", own_lead=True), card("T2"))
        self.ok("task", "start")
        self.inner_task(small=True)
        self.work("T1")
        self.no("size small is no split", "task", "done", "T1")

    # ---- found by the critic of 2.0
    def cli(self, *args, **kw):
        return subprocess.Popen([sys.executable, "-B", bones.__file__, "--root", self.d, *args], stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, **kw)

    def killed_merge(self, sig):
        import time
        self.put("parts/t1.py", "ORIGINAL = 1\n")
        # in the project, not in the copy, the check is slow
        slow = f"""{PY} -c "import parts.t1 as p, os, time; v = p.value(); os.path.isdir('.bone' + 's/work/T1') and time.sleep(20); assert v" """
        self.go(card("T1", check=slow), card("T2"))
        self.ok("task", "start")
        self.work("T1")
        p = self.cli("task", "done", "T1")
        t0 = time.time()
        while time.time() - t0 < 15 and "return 1" not in self.get("parts/t1.py"):
            time.sleep(0.05)
        self.assertIn("return 1", self.get("parts/t1.py"))
        p.send_signal(sig)
        p.wait(15)
        p.stdout.close()

    @unittest.skipIf(os.name == "nt", "signals")
    def test_terminated_merge_is_undone(self):
        import signal
        self.killed_merge(signal.SIGTERM)
        self.assertEqual(self.get("parts/t1.py"), "ORIGINAL = 1\n")
        self.assertFalse(os.path.exists(os.path.join(self.d, ".bones/merge.json")))
        self.work("T2")
        self.ok("task", "done", "T2")

    @unittest.skipIf(os.name == "nt", "signals")
    def test_killed_merge_is_undone_by_the_next_one(self):
        import signal
        self.killed_merge(signal.SIGKILL)
        self.assertIn("return 1", self.get("parts/t1.py"))
        self.work("T2")
        self.assertIn("The merge of T1 had been interrupted", self.ok("task", "done", "T2"))
        self.assertEqual(self.get("parts/t1.py"), "ORIGINAL = 1\n")
        self.assertEqual(self.state("T1"), "running")
        self.assertIn("return 1", self.get(".bones/work/T1/parts/t1.py"))

    def amend(self, change, pairs=()):
        c = json.loads(self.get(".bones/contract.json"))
        change(c["layers"][1]["tasks"])
        self.put(".bones/contract.json", c)
        self.ok("amend", "--reason", "the cards need to be more precise")
        self.ok("critic", self.review(pairs=[{"tasks": list(x), "hidden_link": "both return whole numbers, settled"}
                                             for x in (pairs or [("T1", "T2")])]))
        self.ok("lock")

    def fail_three_times(self, *cards):
        self.go(card("T1"), card("T2", check=self.py("assert False")), *cards)
        self.ok("task", "start")
        self.work("T2")
        for _ in range(3):
            self.no("fails in its own copy", "task", "done", "T2")

    def test_a_new_name_does_not_end_the_search(self):
        self.fail_three_times()
        self.amend(lambda ts: ts[1].update(id="T2b"), pairs=[("T1", "T2b")])
        self.assertEqual(bones.load(self.d)[0]["diagnose"], "L2")

    def test_correcting_task_leaves_the_plan(self):
        self.go(card("T1"), card("T2"), card("U1", needs=["T1"], writes=["parts/t1.py"], replaces=["T1"],
                                              check=self.py("import parts.t1 as p; assert p.value() == 2")))
        self.ok("task", "start")
        for tid in ("T1", "T2"):
            self.work(tid)
            self.ok("task", "done", tid)
        self.ok("task", "start")
        self.work("U1", "def value():\n    return 2\n", "parts/t1.py")
        self.ok("task", "done", "U1")
        self.amend(lambda ts: ts.pop())
        self.assertEqual(bones.load(self.d)[0]["retired"], {})
        self.ok("task", "again", "T1", "--why", "its own check counts again")

    def test_cards_of_an_older_version_with_a_note(self):
        self.go(card("T1", note="written by 2.0.0"), card("T2"))
        self.ok("task", "start")
        self.work("T1")
        self.ok("task", "done", "T1")
        old, bones.card_digest = bones.card_digest, bones.digest  # how 2.0.0 counted
        try:
            with open(os.path.join(self.d, ".bones/log.jsonl"), encoding="utf-8") as fh:
                log = [json.loads(x) for x in fh]
            prev = "0" * 16
            t1 = json.loads(self.get(".bones/contract.json"))["layers"][1]["tasks"][0]
            for e in log:
                if e["type"] == "lock":
                    e["data"]["tasks"]["T1"] = bones.digest(t1)
                if e["type"] == "task_done":
                    e["data"]["card"] = bones.digest(t1)
                e["prev"] = prev
                e["hash"] = prev = bones.entry_hash(e)
            self.put(".bones/log.jsonl", "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in log))
        finally:
            bones.card_digest = old
        self.amend(lambda ts: ts[1].update(gives="value() in parts/t2.py returns a whole number, never zero"))
        self.assertEqual((self.state("T1"), self.state("T2")), ("done", "open"))

    def test_a_repaired_check_file_needs_no_dummy_edit(self):
        self.go(card("T1"), card("T2"))
        self.put("parts/__init__.py", "FIXED = 1\n")
        self.ok("amend", "--reason", "the prepared file had a mistake in it")
        self.assertIn("brief critic", self.ok("status"))
        self.ok("critic", self.review(pairs=[{"tasks": ["T1", "T2"], "hidden_link": "both use whole numbers, settled in app.py"}]))
        self.ok("lock")
        self.assertIn("task start", self.ok("status"))

    def test_done_is_not_said_after_a_change(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        for tid in ("T1", "T2"):
            self.work(tid)
            self.ok("task", "done", tid)
        self.ok("check")
        self.ok("finish")
        self.put("parts/t1.py", "def value():\n    return 77\n")
        self.assertIn("files were changed since then", self.ok("status"))

    def test_moved_task_that_deleted_a_file(self):
        self.put("parts/old.py", "")
        self.go(card("T1"), card("T2", writes=["parts/t2.py", "parts/old.py"]), card("T3"))
        self.ok("task", "start")
        for tid in ("T1", "T2"):
            self.work(tid)
        os.remove(os.path.join(self.d, ".bones/work/T2/parts/old.py"))
        for tid in ("T1", "T2"):
            self.ok("task", "done", tid)
        c = json.loads(self.get(".bones/contract.json"))
        t2 = c["layers"][1]["tasks"].pop(1)
        c["layers"].append({"id": "L3", "scale": 4, "name": "Later", "tasks": [
            {**t2, "why_waits": "it cleans up what the others left"}, card("T4", why_waits="it looks at the finished parts")],
            "criteria": [{"id": "L3.1", "text": "the cleaned parts still work", "check": self.py("import parts.t2")}]})
        self.put(".bones/contract.json", c)
        self.ok("amend", "--reason", "cleaning up belongs to the end")
        self.ok("critic", self.review(pairs=[{"tasks": x, "hidden_link": "both return whole numbers, settled"}
                                             for x in (["T1", "T3"], ["T2", "T4"])]))
        self.ok("lock")
        self.work("T3")
        self.ok("task", "done", "T3")
        self.ok("check")

    def test_finished_task_whose_card_was_reworded(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        self.work("T1")
        self.ok("task", "done", "T1")
        self.amend(lambda ts: ts[0].update(gives="value() in parts/t1.py returns a whole number above zero"))
        self.ok("task", "start", "T1")
        self.ok("task", "done", "T1")  # nothing left to change

    def test_same_file_written_into_the_project_too(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        self.work("T1")
        self.put("parts/t1.py", "def value():\n    return 1\n")
        self.ok("task", "done", "T1")

    def test_start_is_all_or_nothing(self):
        self.go(card("T1"), card("T2"), card("T3", needs=["T1"]))
        self.no("T3 cannot start now", "task", "start", "T1", "T3")
        self.assertEqual(self.state("T1"), "open")

    def test_lost_copy_starts_again(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        shutil.rmtree(os.path.join(self.d, ".bones/work"))
        self.assertIn("NEXT: bones.py task start T1 T2", self.ok("status"))
        self.ok("task", "start")

    def test_prompt_is_shown_again_for_a_lost_worker(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        out = self.ok("tasks")
        self.assertIn("start a fresh one", out)
        self.assertIn("brief task T2` and do exactly", out)

    BIG = "".join(f"def f{i}():\n    return {i}\n\n\n" for i in range(40))

    def share(self, **over):
        self.put("parts/core.py", self.BIG)
        both = {"shares": ["parts/core.py"]}
        self.go(card("T1", **both), card("T2", **both), card("T3", **both), **over)
        self.ok("task", "start")

    def edit(self, tid, old, new):
        rel = f".bones/work/{tid}/parts/core.py"
        self.assertIn(old, self.get(rel))
        self.put(rel, self.get(rel).replace(old, new))

    def test_three_workers_in_one_large_file(self):
        self.share()
        for tid, k in (("T1", 3), ("T2", 20), ("T3", 37)):
            self.work(tid)
            self.edit(tid, f"return {k}\n", f"return {k}00\n")
        self.ok("task", "done", "T1")
        for tid in ("T2", "T3"):  # nobody is sent back: different places are joined at the merge and proven there
            self.assertIn("Joined line by line with the work of others: parts/core.py", self.ok("task", "done", tid))
        got = self.get("parts/core.py")
        for k in (3, 20, 37):
            self.assertIn(f"return {k}00\n", got)
        self.ok("check")
        self.ok("finish")

    def test_same_lines_changed_by_two(self):
        self.share()
        for tid, v in (("T1", "one"), ("T2", "two")):
            self.work(tid)
            self.edit(tid, "return 5\n", f"return '{v}'\n")
        self.edit("T2", "return 30\n", "return 'thirty'\n")
        self.ok("task", "done", "T1")
        self.no("T1 has changed parts/core.py", "task", "done", "T2")
        self.assertIn("1 place(s) were changed by both", self.ok("task", "sync", "T2"))
        joined = self.get(".bones/work/T2/parts/core.py")
        self.assertIn("<<<<<<< yours (T2)\n    return 'two'\n======= and here the other version\n    return 'one'\n>>>>>>> in the project now\n", joined)
        self.assertIn("'thirty'", joined)
        self.no("still has the markers", "task", "done", "T2")
        self.no("settle these places first", "task", "sync", "T2")
        self.put(".bones/work/T2/parts/core.py", joined.replace("<<<<<<< yours (T2)\n    return 'two'\n", ""))
        self.no("still has the markers", "task", "done", "T2")  # half removed
        self.put(".bones/work/T2/parts/core.py", joined.replace("<<<<<<< yours (T2)\n    return 'two'\n======= and here the other version\n", "")
                 .replace(">>>>>>> in the project now\n", ""))
        self.ok("task", "done", "T2")
        self.assertIn("'one'", self.get("parts/core.py"))
        self.assertIn("'thirty'", self.get("parts/core.py"))

    def test_a_second_sync_does_not_settle_a_conflict(self):
        self.share()
        for tid in ("T1", "T2", "T3"):
            self.work(tid)
        self.edit("T1", "return 5\n", "return 'one'\n")
        self.edit("T1", "return 20\n", "return 'also one'\n")
        self.edit("T2", "return 5\n", "return 'two'\n")
        self.edit("T3", "return 35\n", "return 'three'\n")
        self.ok("task", "done", "T1")
        self.ok("task", "sync", "T2")
        self.ok("task", "done", "T3")
        self.no("settle these places first", "task", "sync", "T2")
        x = self.get(".bones/work/T2/parts/core.py")
        self.assertIn("'also one'", x)
        i, j = x.index("<<<<<<<"), x.index(">>>>>>>")
        self.put(".bones/work/T2/parts/core.py", x[:i] + "    return 'one and two'\n" + x[x.index("\n", j) + 1:])
        self.ok("task", "done", "T2")
        for w in ("'one and two'", "'also one'", "'three'"):
            self.assertIn(w, self.get("parts/core.py"))

    def test_other_line_ends_are_no_change(self):
        self.share()
        for tid in ("T1", "T2"):
            self.work(tid)
        self.edit("T1", "return 5\n", "return 'one'\n")
        self.edit("T2", "return 25\n", "return 'two'\n")
        full = os.path.join(self.d, ".bones/work/T2/parts/core.py")
        with open(full, "rb") as fh:
            data = fh.read().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        with open(full, "wb") as fh:
            fh.write(data)
        self.ok("task", "done", "T1")
        self.assertIn("Joined", self.ok("task", "done", "T2"))
        with open(os.path.join(self.d, "parts/core.py"), "rb") as fh:
            data = fh.read()
        self.assertIn(b"'one'", data)
        self.assertIn(b"'two'", data)

    def test_edits_during_the_check_are_not_proven(self):
        import threading
        wait = self.py("import time; time.sleep(3)")
        self.go(card("T1", check=wait), card("T2"))
        self.ok("task", "start")
        self.work("T1")
        old, bones.SLOW = bones.SLOW, 1
        self.addCleanup(setattr, bones, "SLOW", old)
        t = threading.Timer(1.5, lambda: self.work("T1", "def value(:\n"))
        t.start()
        self.no("was changed while the check ran", "task", "done", "T1")
        self.assertFalse(os.path.exists(os.path.join(self.d, "parts/t1.py")))
        self.work("T1")
        self.assertIn("done and merged", self.ok("task", "done", "T1"))
        self.assertIsNone(bones.load(self.d)[0]["tasks"]["T1"]["weak"])

    def test_undo_during_a_merge_is_complete(self):
        """A check that rewrites the merged file in the project, then fails."""
        self.go(card("T1"), card("T2"))
        self.put(".bones/work/T9.undo/parts/t1.py", "ORIGINAL = 1\n")
        self.put("parts/t1.py", "written by a check\n")
        old = bones.file_hash(os.path.join(self.d, ".bones/work/T9.undo/parts/t1.py"))
        j = {"task": "T9", "new_dirs": [], "was": {"parts/t1.py": old}, "new": {"parts/t1.py": "0123"}}
        self.assertEqual(bones.put_back(self.d, j), ["parts/t1.py"])  # after a kill: maybe a person wrote it
        self.assertEqual(self.get("parts/t1.py"), "written by a check\n")
        with contextlib.redirect_stdout(io.StringIO()) as said:
            bones.put_back(self.d, j, all_of_it=True)
        self.assertIn("was changed in the project during the merge", said.getvalue())
        self.assertEqual(self.get("parts/t1.py"), "ORIGINAL = 1\n")
        self.assertEqual(self.get(".bones/evidence/T9-written-meanwhile/parts/t1.py"), "written by a check\n")

    def test_plan_of_an_older_version_can_be_finished(self):
        self.go(card("T1"), card("T2", needs=["T1"]))
        for tid in ("T1", "T2"):
            self.ok("task", "start")
            self.work(tid)
            self.ok("task", "done", tid)
        c = json.loads(self.get(".bones/contract.json"))
        before = bones.layer_digest(c["layers"][1])
        c["layers"][1]["tasks"][1].pop("why_waits")
        self.assertEqual(before, bones.layer_digest(c["layers"][1]))
        log = self.get(".bones/log.jsonl")
        old = bones.contract_problems
        self.ok("check")
        bones.contract_problems = lambda *a: ["a rule that did not exist then"]
        try:
            self.ok("finish")
        finally:
            bones.contract_problems = old
        self.assertTrue(log)

    def test_three_failures_count_also_with_a_new_card(self):
        self.go(card("T1", check=self.py("assert False")), card("T2"))
        self.ok("task", "start")
        self.work("T1")
        for _ in range(3):
            self.no("fails in its own copy", "task", "done", "T1")
        self.assertEqual(bones.load(self.d)[0]["diagnose"], "L2")
        self.amend(lambda ts: ts[0].update(goal="part T1 exists, described in other words"))
        self.assertEqual(bones.load(self.d)[0]["diagnose"], "L2")

    def test_reworded_reason_keeps_the_work(self):
        self.go(card("T1"), card("T2", needs=["T1"]))
        self.ok("task", "start")
        self.work("T1")
        self.ok("task", "done", "T1")
        self.ok("task", "start")
        self.amend(lambda ts: ts[1].update(why_waits="it adds up what value() of T1 returns"))
        self.assertEqual((self.state("T1"), self.state("T2")), ("done", "running"))

    def test_change_after_the_end_is_not_done(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        for tid in ("T1", "T2"):
            self.work(tid)
            self.ok("task", "done", tid)
        self.ok("check")
        self.ok("finish")
        self.assertIn("STATE: done", self.ok("status"))
        c = json.loads(self.get(".bones/contract.json"))
        c["layers"][1]["criteria"][0]["text"] = "the parts add up to a positive number, always"
        self.put(".bones/contract.json", c)
        self.assertNotIn("STATE: done", self.ok("status"))
        self.ok("amend", "--reason", "the user wants more than that")
        self.assertNotIn("STATE: done", self.ok("status"))

    def test_handover_is_seen_by_the_lead(self):
        import time
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        self.ok("task", "handover", "T1", "--note", "half of it is done, the other half needs a second look")
        t0 = time.time()
        out = self.ok("wait", "--seconds", "20")
        self.assertLess(time.time() - t0, 10)
        self.assertIn("handed over, needs a fresh worker", out)
        self.assertIn("half of it is done", self.ok("brief", "task", "T1"))
        self.assertNotIn("handed over", self.ok("status"))

    def test_prepared_files_stay_frozen(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        self.no("was prepared for the checks and is frozen", "task", "allow", "T1", "parts/__init__.py", "--why", "it needs that file")
        self.work("T1")
        self.work("T2")
        self.ok("task", "done", "T1")
        self.ok("task", "done", "T2")
        self.put("parts/__init__.py", "X = 1\n")
        self.no("was prepared for the checks and changed", "check")

    def test_a_folder_becomes_a_file(self):
        self.put("parts/data/a.txt", "a")
        self.go(card("T1", writes=["parts/t1.py", "parts/dat*", "parts/data/**"]), card("T2"))
        self.ok("task", "start")
        import shutil
        shutil.rmtree(os.path.join(self.d, ".bones/work/T1/parts/data"))
        self.work("T1")
        self.work("T1", "now a file\n", "parts/data")
        self.ok("task", "done", "T1")
        self.assertIn("new version of parts/data", self.ok("task", "sync", "T2"))
        self.assertEqual(self.get(".bones/work/T2/parts/data"), "now a file\n")

    def test_a_late_permission_still_joins(self):
        self.put("parts/core.py", self.BIG)
        self.go(card("T1"), card("T2", writes=["parts/t2.py", "parts/core.py"]))
        self.ok("task", "start")
        for tid, k in (("T1", 3), ("T2", 30)):
            self.work(tid)
            self.edit(tid, f"return {k}\n", f"return {k}00\n")
        self.ok("task", "done", "T2")
        self.no("not in writes", "task", "done", "T1")
        self.ok("task", "allow", "T1", "parts/core.py", "--why", "f3 is wrong there")
        self.assertIn("joined parts/core.py", self.ok("task", "sync", "T1"))
        self.ok("task", "done", "T1")
        self.assertIn("return 300\n", self.get("parts/core.py"))
        self.assertIn("return 3000\n", self.get("parts/core.py"))

    @unittest.skipIf(os.name == "nt", "Windows has no program mark")
    def test_program_mark_and_links(self):
        self.put("parts/core.py", self.BIG)
        both = {"shares": ["parts/core.py"]}
        self.go(card("T1", **both), card("T2", **both))
        self.ok("task", "start")
        for tid in ("T1", "T2"):
            self.work(tid)
        os.chmod(os.path.join(self.d, ".bones/work/T1/parts/core.py"), 0o755)  # nothing else in that file
        self.ok("task", "done", "T1")
        self.assertTrue(os.access(os.path.join(self.d, "parts/core.py"), os.X_OK))
        self.edit("T2", "return 7\n", "return 77\n")
        os.symlink("t2.py", os.path.join(self.d, ".bones/work/T2/parts/t2b.py"))
        self.ok("task", "done", "T2")  # a link outside its files is not handed in
        self.assertTrue(os.access(os.path.join(self.d, "parts/core.py"), os.X_OK))
        self.assertIn("return 77\n", self.get("parts/core.py"))

    @unittest.skipIf(os.name == "nt", "links")
    def test_a_link_is_not_a_result(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        os.symlink("__init__.py", os.path.join(self.d, ".bones/work/T1/parts/t1.py"))
        self.no("is a link", "task", "done", "T1")

    def test_what_status_says_about_a_bad_cut(self):
        self.ok("init", "--request", "make total() safe", "--goal", "g", "--kind", "code")
        self.put("parts/core.py", self.BIG)
        for i in range(8):
            self.put(f"parts/more/{i}.py", "")
        self.put(".bones/contract.json", self.cut(
            card("T1", writes=["parts/core.py"]), card("T2", needs=["T1"], writes=["parts/core.py"]), card("T3", writes=["parts/more/**"])))
        out = self.ok("status")
        self.assertIn("T2 for T1: parts/core.py. If they change different places: shares instead", out)
        self.assertIn("T3 may change parts/more/** (8 files): name the files", out)
        self.assertIn("conflicts.json", out)

    def test_old_text_written_over_the_work_of_others(self):
        """The worker goes on from what he remembers of the file, not from what a sync has brought into it."""
        self.share()
        for tid in ("T1", "T2"):
            self.work(tid)
        self.edit("T1", "return 5\n", "return 500\n")
        self.edit("T2", "return 30\n", "return 3000\n")
        remembered = self.get(".bones/work/T2/parts/core.py")
        self.ok("task", "done", "T1")
        self.work("T2", "def value():\n    return 0\n")
        out = self.no("fails in its own copy", "task", "done", "T2")
        self.assertIn("read these files again", out)
        self.assertIn("others_changed_these_files", self.ok("brief", "task", "T2"))
        self.work("T2")
        self.put(".bones/work/T2/parts/core.py", remembered.replace("return 31\n", "return 3100\n"))
        self.no("which your version undoes", "task", "done", "T2")
        self.put(".bones/work/T2/parts/core.py", remembered.replace("return 5\n", "return 500\n"))
        self.ok("task", "done", "T2")
        self.assertIn("return 500\n", self.get("parts/core.py"))
        self.assertIn("return 3000\n", self.get("parts/core.py"))

    def test_folders_that_are_never_handed_in(self):
        self.ok("init", "--request", "make total() safe", "--goal", "g", "--kind", "code")
        self.put(".bones/contract.json", self.cut(card("T1", writes=["docs/.vscode/settings.json"]), card("T2")))
        self.assertIn("a folder that is never handed in (.vscode)", self.ok("status"))

    def test_unreadable_is_not_gone(self):
        self.share()
        self.work("T1")
        old = bones.quick_hash

        def held(path):
            if path.replace(os.sep, "/").endswith("work/T1/parts/core.py"):
                raise PermissionError(13, "held by another program")
            return old(path)
        bones.quick_hash = held
        try:
            self.no("cannot be read", "task", "done", "T1")
        finally:
            bones.quick_hash = old
        self.ok("task", "done", "T1")
        self.assertIn("return 39", self.get("parts/core.py"))

    @unittest.skipIf(os.name == "nt", "Windows has no program mark")
    def test_marks_and_line_ends_survive_a_sync(self):
        self.share()
        for tid in ("T1", "T2", "T3"):
            self.work(tid)
        os.chmod(os.path.join(self.d, ".bones/work/T2/parts/core.py"), 0o755)
        self.edit("T1", "return 5\n", "return 500\n")
        self.ok("task", "done", "T1")
        self.ok("task", "done", "T2")
        self.assertTrue(os.access(os.path.join(self.d, "parts/core.py"), os.X_OK))
        self.ok("task", "sync", "T3")
        full = os.path.join(self.d, ".bones/work/T3/parts/core.py")
        with open(full, "rb") as fh:
            data = fh.read()
        with open(full, "wb") as fh:
            fh.write(data.replace(b"\n", b"\r\n"))
        self.ok("task", "done", "T3")
        with open(os.path.join(self.d, "parts/core.py"), "rb") as fh:
            self.assertIn(b"return 500\r\n", fh.read())

    def test_a_settled_conflict_stays_settled(self):
        self.put("parts/x.bin", "\0base")
        both = {"shares": ["parts/x.bin"]}
        self.go(card("T1", **both), card("T2", **both), card("T3"))
        self.ok("task", "start")
        for tid in ("T1", "T2", "T3"):
            self.work(tid)
        for tid in ("T1", "T2"):
            self.put(f".bones/work/{tid}/parts/x.bin", "\0" + tid)
        self.ok("task", "done", "T1")
        self.no("T1 has changed parts/x.bin", "task", "done", "T2")
        self.ok("task", "sync", "T2")
        self.no("still the one from before", "task", "done", "T2")
        self.put(".bones/work/T2/parts/x.bin", "\0T1 and T2")
        self.ok("task", "done", "T3")
        self.ok("task", "done", "T2")

    def test_one_of_several_neighbours_breaks(self):
        """Checks side by side: only a pass counts, and one failure among many is enough."""
        self.go(card("T1", check=self.py("import parts.t1, os; assert not os.path.exists('parts/t4.py')")),
                *[card(f"T{i}") for i in (2, 3, 4)])
        self.ok("task", "start")
        for i in range(1, 5):
            self.work(f"T{i}")
        for i in (1, 2, 3):
            self.ok("task", "done", f"T{i}")
        self.no("works alone, fails together: the check of T1", "task", "done", "T4")
        self.assertFalse(os.path.exists(os.path.join(self.d, "parts/t4.py")))
        self.assertEqual(bones.run_together([{"id": "A", "check": self.py("assert False")}, {"id": "B", "check": self.py("pass")}],
                                            self.d).keys(), {"B"})

    def test_what_uses_one_thing_never_runs_together(self):
        mark = os.path.join(self.d, "in-use")
        code = self.py(f"import os, time; p={mark!r}; assert not os.path.exists(p); open(p,'w').close(); time.sleep(0.4); os.remove(p)")
        cards = [{"id": f"C{i}", "check": code, "uses": ["database"]} for i in range(4)]
        self.start()
        self.assertEqual(len(bones.run_together(cards, self.d)), 4)

    def test_a_resource_in_use_is_left_alone(self):
        self.go(card("T1", uses=["database"]), card("T2"), card("T3", uses=["database"]))
        self.ok("task", "start")
        self.work("T1")
        self.ok("task", "done", "T1")
        self.ok("task", "start", "T3")
        self.work("T2")
        self.assertIn("1 other check(s) wait", self.ok("task", "done", "T2"))

    def test_slow_neighbours_do_not_hold_up_a_merge(self):
        self.go(card("T1", check=self.py("import time, os; time.sleep(2.5); assert os.path.exists('parts/t1.py')")), card("T2"))
        self.ok("task", "start")
        self.work("T1")
        self.ok("task", "done", "T1")
        self.assertGreater(bones.load(self.d)[0]["tasks"]["T1"]["took"], 2)
        self.work("T2")
        self.assertIn("1 other check(s) wait", self.ok("task", "done", "T2"))

    def test_proof_with_everything_merged_so_far(self):
        """T2 is right alone and wrong with T1. Its own check says so, in the copy, before any merge."""
        self.go(card("T1"), card("T2", check=self.py("import parts.t2, os; assert not os.path.exists('parts/t1.py')")))
        self.ok("task", "start")
        for tid in ("T1", "T2"):
            self.work(tid)
        self.ok("task", "done", "T1")
        self.no("the check of T2 fails in its own copy", "task", "done", "T2")
        self.assertTrue(os.path.exists(os.path.join(self.d, ".bones/work/T2/parts/t1.py")))

    def test_conflict_that_appears_during_the_merge(self):
        """Another task changes the same line while the check of this one runs."""
        self.share()
        for tid, v in (("T1", "one"), ("T2", "two")):
            self.work(tid)
            self.edit(tid, "return 5\n", f"return '{v}'\n")
        old, first = bones.prove, []

        def slow_check(k, root, keep_in=None):
            if k["id"] == "T2" and not first:
                first.append(1)
                self.ok("task", "done", "T1")
            return old(k, root, keep_in)
        bones.prove = slow_check
        try:
            self.no("was changed in the project meanwhile", "task", "done", "T2")
        finally:
            bones.prove = old
        got = self.get("parts/core.py")
        self.assertIn("'one'", got)
        self.assertNotIn("<<<<", got)

    def test_moved_task_counts_in_its_new_layer(self):
        self.go(card("T1"), card("T2"), card("T3"))
        self.ok("task", "start")
        self.ok("task", "allow", "T3", "parts/more.py", "--why", "it needs a second file")
        c = json.loads(self.get(".bones/contract.json"))
        t3 = c["layers"][1]["tasks"].pop()
        c["layers"].append({"id": "L3", "scale": 4, "name": "Later", "tasks": [
            {**t3, "gives": "value() in parts/t3.py returns a whole number", "why_waits": "it looks at the finished parts"},
            card("T4", why_waits="it looks at the finished parts")],
            "criteria": [{"id": "L3.1", "text": "the later parts still work", "check": self.py("import parts.t3")}]})
        self.put(".bones/contract.json", c)
        self.ok("amend", "--reason", "the third part rests on the others")
        self.ok("critic", self.review(pairs=[{"tasks": x, "hidden_link": "both return whole numbers, settled"}
                                             for x in (["T1", "T2"], ["T3", "T4"])]))
        self.ok("lock")
        x = bones.load(self.d)[0]["tasks"]["T3"]
        self.assertEqual((x["layer"], x["allowed"], x["state"]), ("L3", ["parts/more.py"], "open"))

    def test_the_longest_chain_goes_first(self):
        self.go(card("T1"), card("T2"), card("T3", needs=["T2"]), max_parallel=1)
        self.assertIn("task start T2", self.ok("status"))

    def test_an_editor_leaves_its_traces(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        for rel in (".DS_Store", "parts/Thumbs.db", ".bones/work/T1/.DS_Store"):
            self.put(rel, "x")
        self.work("T1")
        self.ok("task", "done", "T1")
        self.work("T2")
        self.ok("task", "done", "T2")
        self.ok("check")

    def test_the_prompt_names_the_interpreter_at_work(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        for x in ("python", "python3", "python.exe", "python3.exe"):
            with open(os.path.join(d, x), "w") as fh:
                fh.write("another one")
            os.chmod(os.path.join(d, x), 0o755)
        old = os.environ["PATH"]
        os.environ["PATH"] = d + os.pathsep + old
        try:
            bones.python_name.cache_clear()
            name = bones.python_name()
            self.assertNotIn(name, ("python", "python3"))
            out = subprocess.run(f'{name} -c "import sys; print(sys.version)"', shell=True, capture_output=True, text=True).stdout
            self.assertEqual(out.strip(), sys.version.strip())
        finally:
            os.environ["PATH"] = old
            bones.python_name.cache_clear()

    def test_a_path_too_long_to_copy_is_said(self):
        self.go(card("T1"), card("T2"))
        old = bones.shutil.copy2

        def limited(a, b, **k):
            if a.endswith("app.py"):
                raise FileNotFoundError(2, "path too long")
            return old(a, b, **k)
        bones.shutil.copy2 = limited
        try:
            self.no("the path is too long", "task", "start", "T1")
        finally:
            bones.shutil.copy2 = old
        self.assertEqual(self.state("T1"), "open")

    def test_news_that_come_while_the_check_runs(self):
        self.go(card("T1", writes=["parts/t1.py", "parts/rates.py"]), card("T2"))
        self.ok("task", "start")
        for tid in ("T1", "T2"):
            self.work(tid, "# uses the rates\ndef value():\n    return 1\n")
        self.work("T1", "EUR = 1\n", "parts/rates.py")
        old, first = bones.prove, []

        def slow_check(k, root, keep_in=None):
            if k["id"] == "T2" and not first:
                first.append(1)
                self.ok("task", "done", "T1")
            return old(k, root, keep_in)
        bones.prove = slow_check
        try:
            self.no("T1 has changed parts/rates.py", "task", "done", "T2")
        finally:
            bones.prove = old

    @unittest.skipIf(os.name == "nt", "no such sockets")
    def test_a_socket_is_no_part_of_the_work(self):
        import socket
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        x = socket.socket(socket.AF_UNIX)
        self.addCleanup(x.close)
        here = os.getcwd()
        os.chdir(self.d)
        try:
            x.bind("dev.sock")
        finally:
            os.chdir(here)
        for tid in ("T1", "T2"):
            self.work(tid)
            self.ok("task", "done", tid)
        self.ok("task", "again", "T1", "--why", "a second look at it")
        self.ok("task", "start", "T1")
        self.ok("task", "done", "T1")
        self.ok("check")

    def test_unreadable_file_that_concerns_nobody(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        self.work("T1")
        self.ok("task", "done", "T1")
        self.put("docs/held.txt", "x")
        old = bones.quick_hash

        def held(path):
            if path.endswith("held.txt"):
                raise PermissionError(13, "held")
            return old(path)
        bones.quick_hash = held
        try:
            self.work("T2")
            self.ok("task", "done", "T2")
        finally:
            bones.quick_hash = old

    def test_a_line_two_tasks_extend_in_turn(self):
        self.put("parts/core.py", self.BIG + "NAMES = ['a']\n")
        both = {"shares": ["parts/core.py"]}
        self.go(card("T1", **both), card("T2", **both), card("T3", **both))
        self.ok("task", "start")
        for tid in ("T1", "T2", "T3"):
            self.work(tid)
        self.edit("T1", "NAMES = ['a']", "NAMES = ['a', 't1']")
        self.edit("T2", "return 9\n", "return 900\n")
        self.ok("task", "done", "T1")
        self.ok("task", "sync", "T2")
        self.edit("T2", "NAMES = ['a', 't1']", "NAMES = ['a', 't1', 't2']")
        self.ok("task", "done", "T2")
        self.assertIn("NAMES = ['a', 't1', 't2']", self.get("parts/core.py"))

    def test_line_ends_changed_while_another_edits(self):
        self.share()
        for tid in ("T1", "T2"):
            self.work(tid)
        self.edit("T1", "return 5\n", "return 500\n")
        full = os.path.join(self.d, ".bones/work/T2/parts/core.py")
        with open(full, "rb") as fh:
            data = fh.read().replace(b"\r\n", b"\n")
        with open(full, "wb") as fh:
            fh.write(data.replace(b"\n", b"\r\n") if os.linesep == "\n" else data)
        self.ok("task", "done", "T1")
        self.ok("task", "done", "T2")
        with open(os.path.join(self.d, "parts/core.py"), "rb") as fh:
            data = fh.read()
        self.assertIn(b"return 500", data)
        self.assertEqual(data.count(b"\r\n"), data.count(b"\n") if os.linesep == "\n" else 0)

    def test_sources_of_a_task(self):
        """A task may name a file it is writing itself; a task that is gone leaves no claims behind."""
        self.go(card("T1", writes=["parts/t1.py", "parts/n.md"]), card("T2"), card("T3"), rules=["sources"])
        self.ok("task", "start")
        out = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, out, True)
        f = os.path.join(out, "c.json")

        def claims(src):
            with open(f, "w", encoding="utf-8") as fh:
                json.dump({"claims": [{"claim": "there are two lines", "status": "sourced", "source": src}]}, fh)
            return f
        self.work("T1")
        self.no("does not exist", "claims", "--from", "T1", "--add", claims("parts/n.md:2"))
        self.work("T1", "one\ntwo\n", "parts/n.md")
        self.no("a copy that will be gone", "claims", "--from", "T1", "--add", claims(".bones/work/T1/parts/n.md:2"))
        self.ok("claims", "--from", "T1", "--add", claims("parts/n.md:2"))
        self.ok("task", "done", "T1")
        self.ok("claims", "--from", "T3", "--add", claims("app.py:1"))
        self.assertIn("claims 2,", self.ok("claims"))
        self.amend(lambda ts: ts.pop())
        self.assertIn("claims 1,", self.ok("claims"))

    def test_only_new_lines_count_as_a_mention(self):
        """A route table that has always named every module is no reason to look at each of them."""
        self.put("parts/routes.py", "import rates\n" + self.BIG)
        self.put("parts/rates.py", "EUR = 1\n")
        self.go(card("T1", writes=["parts/t1.py", "parts/rates.py"]), card("T2", writes=["parts/t2.py", "parts/routes.py"]))
        self.ok("task", "start")
        for tid in ("T1", "T2"):
            self.work(tid)
        self.work("T1", "EUR = 2\n", "parts/rates.py")
        rel = ".bones/work/T2/parts/routes.py"
        self.put(rel, self.get(rel).replace("return 7\n", "return 77\n"))
        self.ok("task", "done", "T1")
        self.ok("task", "done", "T2")

    def test_corrected_task_done_again_counts_itself(self):
        self.go(card("T1"), card("T2"), card("U1", needs=["T1"], writes=["parts/t1.py"], replaces=["T1"],
                                             check=self.py("import parts.t1 as p; assert p.value() == 2")))
        self.ok("task", "start")
        for tid in ("T1", "T2"):
            self.work(tid)
            self.ok("task", "done", tid)
        self.ok("task", "start")
        self.work("U1", "def value():\n    return 2\n", "parts/t1.py")
        self.ok("task", "done", "U1")
        self.assertEqual(bones.load(self.d)[0]["retired"], {"T1": "U1"})
        log = bones.load_log(self.d)
        again = [{**e, "n": len(log) + 1} for e in log if e["type"] == "task_done" and e["data"]["task"] == "T1"]
        self.assertEqual(bones.replay(log + again)["retired"], {})

    def test_a_lost_line_that_looks_like_many_others(self):
        self.put("parts/core.py", "".join(f"ROUTES['page{i}'] = 'handler_{i}'\n" for i in range(12)))
        both = {"shares": ["parts/core.py"]}
        self.go(card("T1", **both), card("T2", **both))
        self.ok("task", "start")
        for tid in ("T1", "T2"):
            self.work(tid)
        remembered = self.get("parts/core.py")
        self.edit("T1", "ROUTES['page3'] = 'handler_3'\n", "ROUTES['page3'] = 'handler_3'\nROUTES['invoices'] = 'handler_invoices'\n")
        self.edit("T2", "'handler_9'", "'handler_nine'")
        self.ok("task", "done", "T1")
        self.ok("task", "sync", "T2")
        self.put(".bones/work/T2/parts/core.py", remembered.replace("'handler_9'", "'handler_nine'"))
        self.no("which your version undoes", "task", "done", "T2")

    def test_a_file_on_no_card_is_free(self):
        self.go(card("T1"), card("T2", writes=["parts/t2.py", "parts/theirs.py"]))
        self.ok("task", "start")
        for tid in ("T1", "T2"):
            self.work(tid)
        self.work("T1", "HELP = 1\n", "docs/helper.md")
        self.assertIn("Not on its card, but free: docs/helper.md", self.ok("task", "done", "T1"))
        self.ok("task", "done", "T2")
        self.ok("task", "again", "T1", "--why", "one more look")
        self.ok("task", "start", "T1")
        self.work("T1", "MINE = 1\n", "parts/theirs.py")
        self.no("which is not in writes", "task", "done", "T1")

    def test_places_are_said_before_the_lock(self):
        self.ok("init", "--request", "make total() safe", "--goal", "g", "--kind", "code")
        self.put(".bones/contract.json", self.cut(*[card(f"T{i}") for i in range(5)], max_parallel=2))
        self.assertIn("3 task(s) wait only because of max_parallel (2)", self.ok("status"))
        self.assertIn("NEXT: look for conflicts", self.ok("status"))

    def test_neighbouring_rows_of_a_table(self):
        self.put("parts/table.md", "".join(f"| {i} | TODO |\n" for i in range(6)))
        both = {"shares": ["parts/table.md"], "reads": ["parts/table.md"]}
        self.go(card("T1", **both), card("T2", **both), card("T3", **both))
        self.ok("task", "start")
        for i, tid in enumerate(("T1", "T2", "T3")):
            self.work(tid)
            rel = f".bones/work/{tid}/parts/table.md"
            self.put(rel, self.get(rel).replace(f"| {i} | TODO |", f"| {i} | done by {tid} |"))
        for tid in ("T1", "T2", "T3"):
            self.ok("task", "done", tid)
        self.assertEqual(self.get("parts/table.md").split("\n")[:4],
                         ["| 0 | done by T1 |", "| 1 | done by T2 |", "| 2 | done by T3 |", "| 3 | TODO |"])

    def test_tasks_hand_in_their_sources(self):
        self.go(card("T1"), card("T2"), rules=["sources"])
        self.ok("task", "start")
        self.assertIn("claims --from T1 --add FILE", self.ok("brief", "task", "T1"))
        self.work("T1")
        self.no("the facts of T1 have no sources yet", "task", "done", "T1")
        self.put("c.json", {"claims": [{"claim": "total() lives in app.py", "status": "sourced", "source": "app.py:900"}]})
        self.no("PROBLEM", "claims", "--from", "T1", "--add", os.path.join(self.d, "c.json"))
        self.put("c.json", {"claims": [{"claim": "total() lives in app.py", "status": "sourced", "source": "app.py:1"}]})
        self.ok("claims", "--from", "T1", "--add", os.path.join(self.d, "c.json"))
        os.remove(os.path.join(self.d, "c.json"))
        self.ok("task", "done", "T1")
        self.assertIn("claims 1, unsupported 0", self.ok("claims"))

    def test_what_may_be_shared(self):
        self.ok("init", "--request", "make total() safe", "--goal", "g", "--kind", "code")
        for cards, needle in (
                ([card("T1", shares=["parts/**"]), card("T2")], "name single files"),
                ([card("T1", shares=["parts/t1.py"]), card("T2")], "is in writes and in shares"),
                ([card("T1", shares=["parts/x.py"]), card("T2", writes=["parts/x.py"])], "T1 and T2 both change parts/x.py"),
                ([card("T1"), {**card("T2", needs=["T1"]), "why_waits": ""}], "T2: why_waits: which result of T1"),
                ([card("T1", check="python .bones/checks/a.py"), card("T2")], "own copy does not have")):
            self.put(".bones/contract.json", self.cut(*cards))
            self.assertIn(needle, self.ok("status"), needle)
        self.put(".bones/contract.json", self.cut(card("T1", shares=["parts/x.py"]), card("T2", shares=["parts/x.py"])))
        self.assertNotIn("open:", self.ok("status"))
        self.assertIn('"T1, T2: parts/x.py"', self.ok("brief", "critic"))

    def test_a_layer_does_not_hold_up_what_does_not_need_it(self):
        self.ok("init", "--request", "make total() safe", "--goal", "g", "--kind", "code")
        c = self.cut(card("T1"), card("T2"))
        later = {**c["layers"][1], "id": "L3", "scale": 4, "tasks": [card("T3", reads=["parts/t1.py"]), card("T4")],
                 "criteria": [{"id": "L3.1", "text": "the four parts exist together", "check": self.py("import parts.t4")}]}
        c["layers"].append(later)
        self.put(".bones/contract.json", c)
        out = self.ok("status")
        self.assertIn("T4: it reads nothing that L2 makes", out)
        self.assertNotIn("T3: it reads", out)
        later["tasks"][1]["why_waits"] = "it measures the finished parts together"
        self.put(".bones/contract.json", c)
        self.assertNotIn("open:", self.ok("status"))

    def test_only_the_user_raises_the_limit(self):
        self.ok("init", "--request", "make total() safe", "--goal", "g", "--kind", "code")
        self.put(".bones/contract.json", self.cut(card("T1"), card("T2"), context_limit=200000))
        self.assertIn("Only the user can raise it", self.ok("status"))
        self.no("the user's decision", "roles", "--context", "300000")
        self.assertIn("up to 300,000 tokens", self.ok("roles", "--context", "300000", "--quote", "my models hold a million"))
        self.assertNotIn("open:", self.ok("status"))

    def test_one_more_file_without_a_new_plan(self):
        self.put("parts/extra.py", self.BIG)
        self.go(card("T1"), card("T2", writes=["parts/t2.py", "parts/extra.py"]))
        self.ok("task", "start")
        self.work("T1")
        self.put(".bones/work/T1/parts/extra.py", self.BIG.replace("return 3\n", "return 33\n"))
        self.no("T1 changed parts/extra.py, which is not in writes", "task", "done", "T1")
        self.no("only single files inside in_scope", "task", "allow", "T1", "parts/**", "--why", "it needs all of them")
        self.assertIn("T2 changes parts/extra.py too", self.ok("task", "allow", "T1", "parts/extra.py", "--why", "f3 is wrong there"))
        self.assertIn("also_allowed_to_change", self.ok("brief", "task", "T1"))
        self.ok("task", "done", "T1")
        self.work("T2")
        self.put(".bones/work/T2/parts/extra.py", self.BIG.replace("return 30\n", "return 303\n"))
        self.assertIn("Joined line by line with the work of others: parts/extra.py", self.ok("task", "done", "T2"))
        self.assertIn("return 33\n", self.get("parts/extra.py"))
        self.assertIn("return 303\n", self.get("parts/extra.py"))
        self.ok("check")

    def test_the_lead_hears_questions_while_he_waits(self):
        import threading
        import time
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        self.assertIn("NEXT: answer open messages, then bones.py wait", self.ok("wait", "--seconds", "0"))
        t = threading.Timer(1.5, lambda: bones.record(self.d, "tell", **{"from": "T1", "type": "question", "to": ["lead"],
                                                                          "text": "which currency do we use here?"}))
        t0 = time.time()
        t.start()
        self.assertIn("which currency", self.ok("wait", "--seconds", "20"))
        self.assertLess(time.time() - t0, 10)
        t = threading.Timer(1, lambda: bones.record(self.d, "reply", **{"n": 1, "from": "lead", "text": "euros, always"}))
        t.start()
        self.assertIn("answer from lead to your message 1: euros", self.ok("inbox", "T1", "--wait", "20"))

    def test_several_messages_one_answer(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        for i in range(3):
            self.ok("tell", "lead", "assumption", f"number {i}: amounts are whole cents")
        self.ok("reply", "1,2", "T1", "no effect on my part")
        self.ok("reply", "all", "T1", "no effect on my part")
        self.no("nothing waits", "reply", "all", "T1", "no effect on my part")
        self.no("is no message number", "reply", "x", "T1", "no effect on my part")
        self.assertIn("Nothing waits", self.ok("inbox", "T1"))

    def test_newer_version_is_not_overwritten_by_accident(self):
        self.go(card("T1", writes=["parts/t1.py", "parts/shared.py"]), card("T2"),
                card("T3", needs=["T1"], writes=["parts/t3.py", "parts/shared.py"]))
        self.ok("task", "start")
        self.work("T1")
        self.work("T1", "A = 1\n", "parts/shared.py")
        self.ok("task", "done", "T1")
        self.ok("task", "start", "T3")
        self.work("T3")
        self.work("T3", "A = 1\nB = 2\n", "parts/shared.py")
        self.ok("task", "again", "T1", "--why", "A has to be one hundred")
        self.ok("task", "start", "T1")
        self.work("T1", "A = 100\n", "parts/shared.py")
        self.ok("task", "done", "T1")
        self.no("T1 has changed parts/shared.py", "task", "done", "T3")
        self.ok("task", "sync", "T3")
        self.assertIn("A = 100\n", self.get(".bones/work/T3/parts/shared.py"))
        self.assertEqual(self.get(".bones/work/T3.mine/parts/shared.py"), "A = 1\nB = 2\n")
        self.no("still has the markers", "task", "done", "T3")
        self.work("T3", "A = 100\nB = 2\n", "parts/shared.py")
        self.ok("task", "done", "T3")

    def test_failed_layer_names_the_way_to_repair(self):
        self.go(card("T1"), card("T2"), whole=self.py("import parts.t1 as p; assert p.value() == 7"))
        self.ok("task", "start")
        for t in ("T1", "T2"):
            self.work(t)
            self.ok("task", "done", t)
        self.assertIn("task again ID", self.no("L2 is not finished", "check"))
        self.assertIn("task again ID", self.ok("status"))
        self.ok("task", "again", "T1", "--why", "it has to return seven")
        self.ok("task", "start", "T1")
        self.work("T1", "def value():\n    return 7\n")
        self.ok("task", "done", "T1")
        self.assertIn("every task is done. bones.py check", self.ok("status"))
        self.ok("check")

    def test_cards_are_checked_like_criteria(self):
        self.ok("init", "--request", "make total() safe", "--goal", "g", "--kind", "code")
        self.put("parts/sub/x.txt", "x")
        for kw, needle in (({"must_fail": True}, "must_fail needs expect"), ({"check": "python nope.py | cat"}, "in a pipe"),
                           ({"timeout": "600"}, "timeout must be a number"), ({"expect": 5}, "expect must be a text"),
                           ({"depends": ["T2"]}, "unknown field depends"), ({"writes": ["../x.py"]}, "not a path inside"),
                           ({"writes": ["/etc/x"]}, "not a path inside"),
                          ({"check": "python .bones/checks/a.py"}, "own copy does not have"), ({"writes": ["parts/sub"]}, "is a folder: write parts/sub/")):
            self.put(".bones/contract.json", self.cut(card("T1", **kw), card("T2")))
            self.assertIn(needle, self.ok("status"), kw)
        for bad in ("-x", "CON", "1a"):
            self.put(".bones/contract.json", self.cut(card(bad), card("T2")))
            self.assertIn("unique id", self.ok("status"), bad)
        self.put(".bones/contract.json", self.cut(card("T1", writes=["parts/A.py"]), card("T2", writes=["Parts/a.py"])))
        self.assertIn("both change", self.ok("status"))

    def test_check_that_was_true_before_is_named(self):
        self.put("parts/t1.py", "def value():\n    return 1\n")
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        self.work("T1", "def value():\n    return 1\n# done\n")
        self.assertIn("passed before this work too", self.ok("task", "done", "T1"))
        self.work("T2")
        self.assertNotIn("Warning", self.ok("task", "done", "T2"))
        self.ok("check")
        self.ok("finish")
        self.assertIn("the check of T1 already passed before its work", self.get(".bones/REPORT.md"))

    def test_resource_in_use_is_not_touched_by_a_merge(self):
        self.go(card("T1", uses=["db"]), card("T2", uses=["db"]), card("T3"))
        self.ok("task", "start")
        self.work("T1")
        self.ok("task", "done", "T1")
        self.ok("task", "start", "T2")
        self.work("T3")
        self.assertIn("1 other check(s) wait", self.ok("task", "done", "T3"))

    def test_nobody_pays_for_the_fault_of_others(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        self.work("T1")
        self.ok("task", "done", "T1")
        self.put("parts/t1.py", "broken(\n")
        self.work("T2")
        self.no("this is not your fault", "task", "done", "T2")
        self.assertEqual(bones.load(self.d)[0]["tasks"]["T2"]["fails"], 0)
        self.assertIn("fails in the project even without my work", self.ok("tasks"))
        self.ok("task", "again", "T1", "--why", "somebody broke the file")

    def test_nothing_is_merged_on_an_open_base(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        self.work("T1")
        self.ok("reopen", "L1", "--why", "total is wrong now")
        self.no("is open again: nothing is merged", "task", "done", "T1")
        self.no("finish L1 first", "task", "again", "T1", "--why", "it has to wait")
        self.ok("check")
        self.ok("task", "done", "T1")

    # ---- found by the second review of 2.0
    def exhaust(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        self.work("T1", "def value():\n    return -1\n")
        for n in range(4):
            for _ in range(3):
                self.no("fails in its own copy", "task", "done", "T1")
            if n < 3:
                self.ok("diagnose", self.diagnosis(n=n + 1, layer="L2", fault="L2"))
        self.assertIn("3 searches and 9 repairs", self.ok("status"))

    def test_decision_of_the_user_reaches_a_task(self):
        self.exhaust()
        self.assertNotIn("blocked", self.ok("decide", "--choice", "retry", "--quote", "try again please"))
        self.work("T1")
        self.ok("task", "done", "T1")

    def test_accepting_closes_the_layer_of_a_task(self):
        self.exhaust()
        self.assertIn("all layers closed", self.ok("decide", "--choice", "accept", "--quote", "leave it"))
        self.no("no longer taken", "task", "done", "T1")
        self.ok("finish")
        self.assertIn("T1 was never handed in", self.get(".bones/REPORT.md"))

    def test_edit_after_an_interrupted_merge_survives(self):
        self.put("parts/t1.py", "ORIGINAL = 1\n")
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        h = lambda x: bones.file_hash(self.put("x.tmp", x))
        j = {"task": "T1", "n": 99, "new_dirs": [], "was": {"parts/t1.py": h("ORIGINAL = 1\n")}, "new": {"parts/t1.py": h("merged\n")}}
        os.remove(os.path.join(self.d, "x.tmp"))
        self.put(".bones/work/T1.undo/parts/t1.py", "ORIGINAL = 1\n")
        self.put(".bones/merge.json", j)
        self.put("parts/t1.py", "MY EDIT = 1\n")
        self.work("T2")
        self.assertIn("left alone: parts/t1.py", self.ok("task", "done", "T2"))
        self.assertEqual(self.get("parts/t1.py"), "MY EDIT = 1\n")
        self.assertEqual(self.get(".bones/evidence/T1-before-the-merge/parts/t1.py"), "ORIGINAL = 1\n")

    def test_file_becomes_a_folder_and_back(self):
        self.put("parts/a", "OLD")
        bad = self.py("import os; assert not os.path.isdir('parts/a') or os.path.isdir('.bones') is False")
        self.go(card("T1", writes=["parts/a", "parts/a/**"], check=bad + " && " + self.py("assert open('parts/a/b.txt').read()")), card("T2"))
        self.ok("task", "start")
        os.remove(os.path.join(self.d, ".bones/work/T1/parts/a"))
        self.work("T1", "new", "parts/a/b.txt")
        self.no("fails in the project", "task", "done", "T1")
        self.assertEqual(self.get("parts/a"), "OLD")

    def pair(self):
        first = card("T1", check=self.py("import parts.t1 as p; assert p.value() == 1"))
        second = card("U1", needs=["T1"], writes=["parts/t1.py"], replaces=["T1"], check=self.py("import parts.t1 as p; assert p.value() == 2"))
        self.go(first, card("T2"), second)
        self.ok("task", "start")
        self.work("T1")
        self.ok("task", "done", "T1")
        self.ok("task", "start", "U1")
        self.work("U1", "def value():\n    return 2\n", "parts/t1.py")
        self.ok("task", "done", "U1")

    def test_corrected_task_stays_corrected(self):
        self.pair()
        self.no("corrected by U1", "task", "again", "T1", "--why", "it looks wrong")
        self.ok("task", "again", "U1", "--why", "one more thing to do")
        self.work("T2")
        self.ok("task", "done", "T2")

    def test_same_size_and_same_second_is_still_noticed(self):
        first = card("T1", check=self.py("import parts.t1 as p; assert p.value() == 7"))
        second = card("U1", needs=["T1"], writes=["parts/t1.py"], check=self.py("import parts.t1 as p; assert p.value() == 1"))
        self.go(first, card("T2"), second)
        self.ok("task", "start")
        self.work("T1", "def value():\n    return 7\n")
        self.ok("task", "done", "T1")
        bones.subprocess.run([sys.executable, "-c", "import parts.t1"], cwd=self.d, check=True)  # leaves a .pyc
        self.ok("task", "start", "U1")
        self.work("U1", "def value():\n    return 1\n", "parts/t1.py")
        self.no("the check of T1 fails", "task", "done", "U1")

    def test_unreviewed_inner_work_shows_outside(self):
        self.go(card("T1", own_lead=True, writes=["parts/t1.py", "parts/note.md"]), card("T2"))
        self.ok("task", "start")
        x = self.inner_task()
        x.ok("alone", "--why", "the worker has no subagents and cannot reach the user")
        x.ok("finish")
        self.ok("task", "done", "T1")
        self.work("T2")
        self.ok("task", "done", "T2")
        self.ok("check")
        self.ok("finish")
        self.no("nobody except the worker", "gate")
        self.assertIn("T1: the worker has no subagents", self.get(".bones/REPORT.md"))
        self.ok("decide", "--choice", "accept", "--quote", "all right for me")
        self.ok("gate")

    def test_draft_of_the_lead_disturbs_nobody(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        good = self.get(".bones/contract.json")
        self.put(".bones/contract.json", good[:200])
        self.work("T1")
        self.assertIn("one task: T1", self.ok("brief", "task", "T1"))
        self.ok("task", "done", "T1")

    def test_kept_version_is_in_the_report(self):
        self.go(card("T1", writes=["parts/t1.py", "parts/t1.bin"]), card("T2"))
        self.ok("task", "start")
        self.work("T1")
        self.work("T1", "\0mine", "parts/t1.bin")
        self.put("parts/t1.bin", "\0five")
        self.no("meanwhile", "task", "done", "T1")
        self.ok("task", "sync", "T1")
        self.no("still the one from before", "task", "done", "T1")
        self.ok("task", "done", "T1", "--kept", "five was only a trial of mine")
        self.work("T2")
        self.ok("task", "done", "T2")
        self.ok("check")
        self.ok("finish")
        self.assertIn("five was only a trial", self.get(".bones/REPORT.md"))

    def test_new_goal_under_an_old_name_is_named(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        self.work("T1")
        self.ok("task", "done", "T1")
        self.amend(lambda ts: ts[0].update(goal="part T1 now also handles text"))
        self.ok("task", "start", "T1")
        self.assertIn("proves little", self.ok("task", "done", "T1"))

    HARNESS = """
import sys, os
sys.path.insert(0, {scripts!r})
import bones
left, hard, names = int(sys.argv[1]), sys.argv[2] == 'kill', set(sys.argv[3].split(','))
def trace(frame, event, arg):
    global left
    if frame.f_code.co_filename != bones.__file__ or frame.f_code.co_name not in names:
        return None
    if event == 'line':
        left -= 1
        if left == 0:
            sys.settrace(None)
            if hard:
                os._exit(9)
            raise SystemExit(143)
    return trace
sys.settrace(trace)
code = bones.main(sys.argv[4:])
sys.settrace(None)
print('END' if left > 0 else 'HIT')
sys.exit(code)
"""

    def sweep(self, names, args, prepare, step, modes=("kill", "term")):
        """End the command at many different lines. Afterwards everybody has to be able to finish the work."""
        prog = os.path.join(tempfile.mkdtemp(), "h.py")
        self.addCleanup(shutil.rmtree, os.path.dirname(prog), True)
        with open(prog, "w", encoding="utf-8") as fh:
            fh.write(self.HARNESS.format(scripts=os.path.join(SK, "scripts")))
        safe = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, safe, True)
        prepare()
        shutil.copytree(self.d, safe + "/x")
        n = 0
        for mode in modes:
            at = 1
            while True:
                shutil.rmtree(self.d)
                shutil.copytree(safe + "/x", self.d)
                r = subprocess.run([sys.executable, "-B", prog, str(at), mode, names, "--root", self.d, *args],
                                   capture_output=True, text=True, encoding="utf-8")
                where = f"{mode} at step {at} of {args}"
                n += 1
                for t in ("T2", "T1"):
                    if self.state(t) == "open":
                        self.ok("task", "start", t)
                    if self.state(t) == "running":
                        self.work(t)
                    if self.state(t) == "running":
                        code, out = self.b("task", "done", t)
                        if code and "task sync" in out:
                            self.ok("task", "sync", t)
                            code, out = self.b("task", "done", t)
                        self.assertEqual(code, 0, f"{where}, {t}: {out}")
                self.assertIn("return 1", self.get("parts/t1.py"), where)
                self.assertIn("return 1", self.get("parts/t2.py"), where)
                self.assertFalse(os.path.exists(os.path.join(self.d, ".bones/merge.json")), where)
                code, out = self.b("check")
                self.assertEqual(code, 0, f"{where}: {out}")
                if "END" in r.stdout:
                    break
                at += step
        return n

    STEP = int(os.environ.get("BONES_SWEEP", "23"))

    def ready_to_merge(self):
        self.put("parts/t1.py", "ORIGINAL = 1\n")
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        self.work("T1")
        self.work("T2")

    def test_ended_anywhere_in_a_merge(self):
        self.sweep("finish_task,merging,put_back,close_journal,put_file,record,write_json,drop_copy,was_merged",
                   ["task", "done", "T1"], self.ready_to_merge, self.STEP)

    def test_ended_anywhere_in_a_recovery(self):
        def prepare():
            self.ready_to_merge()
            h = bones.file_hash
            j = {"task": "T1", "n": len(bones.load_log(self.d)), "new_dirs": [], "was": {"parts/t1.py": h(os.path.join(self.d, "parts/t1.py"))},
                 "new": {"parts/t1.py": h(os.path.join(self.d, ".bones/work/T1/parts/t1.py"))}}
            os.makedirs(os.path.join(self.d, ".bones/work/T1.undo/parts"))
            shutil.copy(os.path.join(self.d, "parts/t1.py"), os.path.join(self.d, ".bones/work/T1.undo/parts/t1.py"))
            shutil.copy(os.path.join(self.d, ".bones/work/T1/parts/t1.py"), os.path.join(self.d, "parts/t1.py"))
            self.put(".bones/merge.json", j)
        self.sweep("merging,put_back,close_journal,put_file,was_merged", ["task", "done", "T2"], prepare, max(self.STEP // 4, 1))

    def test_ended_anywhere_in_a_sync(self):
        def prepare():
            self.ready_to_merge()
            self.ok("task", "done", "T2")
        self.sweep("sync_task,merging,record,write_json", ["task", "sync", "T1"], prepare, self.STEP)

    def test_ended_anywhere_in_a_start(self):
        def prepare():
            self.go(card("T1"), card("T2"))
        self.sweep("start_task,copy_project,drop_copy,merging,record,write_json", ["task", "start"], prepare, self.STEP)

    def test_workers_go_on_while_the_lead_changes_the_plan(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        c = json.loads(self.get(".bones/contract.json"))
        c["layers"][1]["tasks"][1]["assumes"].append("never negative")
        self.put(".bones/contract.json", c)
        self.work("T1")
        self.assertIn("one task: T1", self.ok("brief", "task", "T1"))
        self.ok("task", "done", "T1")
        self.ok("amend", "--reason", "the second part needs one more agreement")
        self.work("T2")
        self.ok("task", "done", "T2")
        self.ok("critic", self.review(pairs=[{"tasks": ["T1", "T2"], "hidden_link": "the sign of the value, now settled"}]))
        self.ok("lock")
        self.assertEqual((self.state("T1"), self.state("T2")), ("done", "open"))

    def test_git_in_a_copy_does_not_reach_the_project(self):
        if not shutil.which("git"):
            self.skipTest("no git")
        self.go(card("T1"), card("T2"))
        subprocess.run(["git", "init", "-q"], cwd=self.d, check=True)
        self.ok("task", "start")
        code, out = bones.run_command("git status", os.path.join(self.d, ".bones/work/T1"), 60)
        self.assertNotEqual(code, 0, out)
        self.assertEqual(bones.run_command("git status", self.d, 60)[0], 0)

    def test_handover_keeps_agreements(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        self.ok("tell", "T1", "assumption", "amounts are cents, not euros")
        self.ok("reply", "1", "T2", "I multiply by one hundred")
        self.ok("task", "handover", "T2", "--note", "the reading part is done, the writing part is missing")
        out = self.ok("brief", "task", "T2")
        self.assertIn("amounts are cents", out)
        self.assertIn("I multiply by one hundred", out)

    def test_folder_becomes_a_file(self):
        self.put("parts/data/a.txt", "a")
        self.go(card("T1", writes=["parts/t1.py", "parts/data/**", "parts/dat?"]), card("T2"))
        self.ok("task", "start")
        self.work("T1")
        shutil.rmtree(os.path.join(self.d, ".bones/work/T1/parts/data"))
        self.work("T1", "flat", "parts/data")
        self.ok("task", "done", "T1")
        self.assertEqual(self.get("parts/data"), "flat")

    @unittest.skipIf(os.name == "nt", "pipes")
    def test_output_into_head(self):
        self.go(*[card(f"T{i}") for i in range(1, 6)])
        out = bones.run_command(f'{PY} -B "{bones.__file__}" --root "{self.d}" task start | head -1', self.d, 60)[1]
        self.assertIn("Started: T1", out)
        self.assertNotIn("Traceback", out)

    def test_brief_with_task_in_the_path(self):
        self.go(card("T1"), card("T2"))
        self.ok("task", "start")
        old, bones.me = bones.me, lambda root: "python bones.py --root /MY_TASKS"
        self.addCleanup(setattr, bones, "me", old)
        self.assertIn("/MY_TASKS task done T1", self.ok("brief", "task", "T1"))

    def test_deleted_and_moved_files(self):
        self.put("parts/old.py", "gone = 1\n")
        self.go(card("T1", writes=["parts/t1.py", "parts/old.py"]), card("T2"))
        self.ok("task", "start")
        self.work("T1")
        os.remove(os.path.join(self.d, ".bones/work/T1/parts/old.py"))
        self.ok("task", "done", "T1")
        self.assertFalse(os.path.exists(os.path.join(self.d, "parts/old.py")))

    def test_installed_packages_are_linked(self):
        self.put("node_modules/pkg/x.txt", "x")
        self.go(card("T1"), card("T2"))
        self.ok("task", "start", "T1")
        self.assertEqual(self.get(".bones/work/T1/node_modules/pkg/x.txt"), "x")
        self.work("T1")
        self.ok("task", "done", "T1")
        self.assertEqual(self.get("node_modules/pkg/x.txt"), "x", "removing the copy removed the packages")


class Spawn(Tasks):
    """The same with real processes at the same time. The fake worker is a script."""

    BODY = """
import subprocess, time
tid = re.search(r'one task: (\\w+)', brief).group(1)
start = time.time()
os.makedirs('parts', exist_ok=True)
time.sleep(1)
open('parts/' + tid.lower() + '.py', 'w').write('def value():\\n    return 1\\n')
open(os.environ['TRACE'] + '/' + tid, 'w').write(json.dumps([start, time.time()]))
print('five lines', tid)
"""

    def spawn(self, body, *cards, **over):
        self.trace = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.trace, True)
        os.environ["TRACE"] = self.trace
        self.addCleanup(os.environ.pop, "TRACE", None)
        self.go(*cards, **over)
        m = Models.model(self, "cheap-writer", body)
        self.roles(critic={"name": "thinker"}, verifier={"name": "thinker"}, worker=m)

    def times(self, tid):
        with open(os.path.join(self.trace, tid)) as fh:
            return json.load(fh)

    def test_graph_runs_by_itself_and_in_parallel(self):
        self.spawn(self.BODY, *[card(f"T{i}") for i in range(1, 6)], card("T6", needs=["T1", "T2"]))
        self.assertIn("NEXT: bones.py spawn", self.ok("status"))
        self.ok("spawn")
        self.assertEqual({self.state(f"T{i}") for i in range(1, 7)}, {"done"})
        t = [self.times(f"T{i}") for i in range(1, 6)]
        self.assertLess(max(x[0] for x in t), min(x[1] for x in t), "they did not overlap")
        self.assertGreater(self.times("T6")[0], max(self.times("T1")[1], self.times("T2")[1]))
        self.ok("check")

    def test_worker_that_never_hands_in_reaches_the_lead(self):
        body = self.BODY.replace("time.sleep(1)", "").replace("open('parts/'", "open('app.py', 'a').write('#') if tid == 'T1' else open('parts/'").replace(
            ".write('def value", ".write('def value")
        self.spawn(body, card("T1"), card("T2"))
        self.no("T1 is not done", "spawn")
        self.assertEqual(self.state("T2"), "done")
        self.assertEqual(bones.load(self.d)[0]["tasks"]["T1"]["fails"], 1)
        self.assertIn("NEXT: answer the messages to you", self.ok("status"))
        self.no("6 turns without an accepted", "spawn")

    def test_new_card_waits_for_the_worker_of_the_old_one(self):
        import threading
        import time
        body = self.BODY.replace("time.sleep(1)", "time.sleep(6 if tid == 'T2' else 1.5)\nopen(os.environ['TRACE'] + '/starts', 'a').write(f'{tid} {start} {time.time()}\\n')")
        self.spawn(body, card("T1"), card("T2"))
        t = threading.Timer(1, lambda: self.amend(lambda ts: ts[1].update(gives="value() in parts/t2.py, a whole number")))
        t.start()
        time.sleep(0)
        rc, out = self.b("spawn")
        t.join()
        with open(os.path.join(self.trace, "starts")) as fh:
            runs = sorted((float(x.split()[1]), float(x.split()[2])) for x in fh if x.startswith("T2"))
        for a, b in zip(runs, runs[1:]):  # noqa: B905
            self.assertGreaterEqual(b[0], a[1] - 0.2, "two workers in one copy")
        self.assertEqual(self.state("T2"), "done", out)

    def test_worker_repairs_with_the_reason(self):
        body = self.BODY.replace("return 1", "return ' + ('1' if 'Not accepted yet' in brief else '-1') + '")
        self.spawn(body, card("T1"), card("T2"))
        self.ok("spawn")
        self.assertEqual(self.state("T1"), "done")

    def test_hopeless_task_stops_and_the_rest_goes_on(self):
        body = self.BODY.replace("return 1", "return ' + ('-1' if tid == 'T1' else '1') + '")
        self.spawn(body, card("T1"), card("T2"), card("T3"))
        out = self.no("T1 is not done", "spawn")
        self.assertIn("the cause has to be searched", out)
        self.assertEqual((self.state("T2"), self.state("T3")), ("done", "done"))
        self.assertIn("blocked", self.ok("status"))

    def test_only_one_scheduler(self):
        self.spawn(self.BODY, card("T1"), card("T2"))
        fd = bones.try_lock(os.path.join(self.d, ".bones/spawn.lock"))
        self.no("already at work", "spawn")
        self.assertIn("bones.py wait (spawn is at work)", self.ok("status"))
        bones.unlock(fd)
        self.assertIn("NEXT: bones.py spawn", self.ok("status"))
        self.ok("spawn")

    @unittest.skipIf(os.name == "nt", "signals")
    def test_stopping_the_scheduler_stops_the_workers(self):
        import signal
        import time
        self.spawn(self.BODY.replace("time.sleep(1)", "open(os.environ['TRACE'] + '/begun' + tid + str(os.getpid()), 'w'); time.sleep(8)"),
                   card("T1"), card("T2"))
        p = self.cli("spawn")
        t0 = time.time()
        while time.time() - t0 < 15 and len(os.listdir(self.trace)) < 2:
            time.sleep(0.05)
        p.send_signal(signal.SIGTERM)
        p.wait(6)
        p.stdout.close()
        time.sleep(1)
        self.assertEqual(len(os.listdir(self.trace)), 2, "new workers were started")
        self.assertEqual(self.state("T1"), "running")
        self.assertFalse(bones.spawning(self.d))

    def test_a_stranger_with_an_old_number_is_not_killed(self):
        self.spawn(self.BODY, card("T1"), card("T2"))
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], **({} if os.name == "nt" else {"start_new_session": True}))
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        self.assertTrue(bones.started(p.pid))
        self.put(".bones/spawn.json", {"children": {str(p.pid): "another time"}})
        self.ok("spawn")
        self.assertIsNone(p.poll())

    def test_stopped_scheduler_goes_on_later(self):
        self.spawn(self.BODY, card("T1"), card("T2"))
        self.ok("task", "start")
        self.assertIn("NEXT: bones.py spawn", self.ok("status"))
        self.ok("spawn")
        self.assertEqual((self.state("T1"), self.state("T2")), ("done", "done"))

    def test_worker_may_hand_in_but_not_lead(self):
        body = self.BODY + f"""
for c in (['task', 'done', tid], ['check'], ['task', 'again', tid, '--why', 'because I want to'], ['task', 'done', 'T9']):
    print(subprocess.run([sys.executable, '-B', {bones.__file__!r}, '--root', {{ROOT}}] + c, capture_output=True, text=True).stdout)
"""
        self.spawn(body.replace("{ROOT}", repr(self.d)), card("T1"), card("T2"))
        self.ok("spawn")
        said = "".join(self.get(f".bones/out/{f}") for f in os.listdir(os.path.join(self.d, ".bones/out")))
        self.assertIn("you are the task T1: bones.py check is for the lead", said)
        self.assertEqual(said.count("bones.py task is for the lead"), 4)
        self.assertIn("T1 is done and merged", said)


for _name in [n for n in dir(Tasks) if n.startswith("test_") and n not in vars(Spawn)]:
    setattr(Spawn, _name, None)  # only the helpers are inherited


class Alone(Case):
    """No subagents, no user: neither a dead end nor a false "done"."""

    def test_nobody_is_sent_to_a_fresh_reviewer_who_does_not_exist(self):
        self.ok("init", "--request", "make total() safe", "--goal", "g", "--kind", "code")
        self.put(".bones/contract.json", self.contract())
        self.conflicts()
        self.no("30 characters", "alone", "--why", "no sub-agents")
        out = self.ok("alone", "--why", "this program cannot start sub-agents and the user is away until Monday")
        self.assertIn("do it yourself", out)
        self.assertNotIn("fresh reviewer", self.ok("status"))

    def test_unreviewed_work_is_never_passed_silently(self):
        self.ok("init", "--request", "make total() safe", "--goal", "g", "--kind", "code")
        self.put(".bones/contract.json", self.contract())
        self.conflicts()
        self.no("must not be the worker", "critic", self.review(by="worker"))
        self.no("what you tried", "alone", "--why", "lazy")
        self.ok("alone", "--why", "there is no tool for subagents here and the user does not answer")
        self.ok("critic", self.review(by="worker"))
        self.ok("lock")
        self.ok("check")
        self.put("docs/guide.md", "An empty list gives 0.\n")
        self.ok("verdict", self.verdict(by="worker"))
        self.ok("check")
        self.ok("finish")
        self.assertIn("NOT independently reviewed", self.ok("status"))
        self.no("nobody except the worker", "gate")
        self.assertIn("NOBODY except the worker", self.get(".bones/REPORT.md"))
        self.ok("decide", "--choice", "accept", "--quote", "fine, I looked at it")
        self.ok("gate")
        self.assertIn("accepted by the user", self.get(".bones/REPORT.md"))
        self.ok("reopen", "L2", "--why", "the guide needs another sentence")
        self.put("docs/guide.md", "Something completely different.\n")
        self.ok("verdict", self.verdict(by="worker"))
        self.ok("check")
        self.ok("finish")
        self.no("nobody except the worker", "gate")  # the acceptance was for the work as it was

    def test_not_when_a_reviewer_can_be_asked(self):
        self.ok("init", "--request", "make total() safe", "--goal", "g")
        self.roles(critic={"name": "thinker", "command": "think"}, worker={"name": "w1"}, verifier={"name": "v1"})
        self.no("critic has a command of its own", "alone", "--why", "I would rather review this myself today")

    def test_pause_is_visible(self):
        self.ok("init", "--request", "make total() safe", "--goal", "g")
        self.ok("pause", "--waiting-for", "a reviewer from the user")
        self.assertIn("paused, waiting for: a reviewer", self.ok("status"))


class Request(Case):
    def test_request_is_needed_and_kept(self):
        self.no("the user's request is missing", "init", "--goal", "g")
        self.put("wish.txt", "zrób to szybciej, żółć\n")
        self.ok("init", "--request-file", os.path.join(self.d, "wish.txt"))
        self.assertEqual(bones.load(self.d)[0]["request"], "zrób to szybciej, żółć\n")

    def test_understanding_is_not_a_copy(self):
        self.ok("init", "--request", "please make the function total() safe for every caller", "--goal", "g")
        sh = self.contract()["sharpened"]
        for over, needle in (({"understood": "make the function total() safe for every caller"}, "a copy of the request"),
                             ({"professional": ["one single idea"]}, "at least two things"),
                             ({"outside_check": "me"}, "outside_check"), ({"raw_material": []}, "raw_material")):
            self.put(".bones/contract.json", self.contract(sharpened={**sh, **over}))
            self.assertIn(needle, self.ok("status"))
        self.put(".bones/contract.json", self.contract(sharpened="x"))
        self.assertIn("first say what the user really wants", self.ok("status"))


class Locks(Case):
    def test_half_written_entry(self):
        self.ok("init", "--size", "small", "--goal", "g")
        self.ok("note", "first note of all")
        with open(os.path.join(self.d, ".bones/log.jsonl"), "a", encoding="utf-8") as fh:
            fh.write('{"n": 3, "time": "2026')
        self.ok("status")
        self.ok("note", "second note of all")
        self.assertEqual(len(bones.load_log(self.d)), 3)

    def test_never_two_owners(self):
        self.ok("init", "--size", "small", "--goal", "g")
        prog = f"""
import sys, os, time
sys.path.insert(0, {os.path.join(SK, 'scripts')!r})
import bones
root = {self.d!r}
for i in range(15):
    with bones.log_lock(root, 'merge.lock'):
        fd = os.open(root + '/owner', os.O_CREAT | os.O_EXCL)
        time.sleep(0.002)
        os.close(fd)
        os.remove(root + '/owner')
    bones.record(root, 'note', text='x' * 3000)
"""
        ps = [subprocess.Popen([sys.executable, "-B", "-c", prog], stderr=subprocess.PIPE) for _ in range(6)]
        for p in ps:
            err = p.communicate()[1]
            self.assertEqual(p.returncode, 0, err)
        self.assertEqual(len(bones.load_log(self.d)), 91)


class Graph(unittest.TestCase):
    def test_overlap_agrees_with_brute_force(self):
        import itertools
        import random
        paths = ["".join(p) for n in range(1, 6) for p in itertools.product("ab/", repeat=n)]
        rnd = random.Random(7)
        atoms = ["a", "b", "/", "*", "?", "**/"]
        for _ in range(1500):
            p, q = ("".join(rnd.choices(atoms, k=rnd.randint(1, 3))) for _ in "xy")
            brute = any(bones.glob_re(p).match(x) and bones.glob_re(q).match(x) for x in paths)
            if brute:
                self.assertTrue(bones.taskgraph.overlap(p, q), f"{p} {q}")
        for p, q, want in (("src/**", "src/api/x.py", True), ("src/", "src/a", True), ("a/*.py", "a/b/c.py", False),
                           ("**/x.py", "x.py", True), ("docs/*.md", "docs/*.txt", False), ("a\\b.py", "a/b.py", True)):
            self.assertEqual(bones.taskgraph.overlap(p, q), want, f"{p} {q}")

    def test_waves_and_chain(self):
        ts = [card("A"), card("B", ["A"]), card("C", ["A"]), card("D", ["B", "C"]), card("E")]
        self.assertEqual(bones.taskgraph.waves(ts), [["A", "E"], ["B", "C"], ["D"]])
        self.assertEqual(len(bones.taskgraph.longest_chain(ts)), 3)
        self.assertEqual(len(bones.taskgraph.pairs(ts)), 5)

    def test_large_graph_is_quick(self):
        import time
        t0 = time.time()
        ts = [card(f"T{i}", [f"T{i - 7}"] if i > 7 else []) for i in range(300)]
        ts = [t for t in ts if not t["needs"] or t["needs"][0] in {x["id"] for x in ts}]
        self.assertEqual(bones.taskgraph.collisions(ts), [])
        self.assertLess(time.time() - t0, 20)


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
        self.ok("init", "--request", "make total() safe", "--goal", "g")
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


class Merge(unittest.TestCase):
    """Two texts with a common origin."""

    def test_rules_that_hold_for_every_text(self):
        import random
        rnd, merge = random.Random(7), bones.textmerge.merge
        for _ in range(2000):
            base = [b"%d\n" % rnd.randint(0, 9) for _ in range(rnd.randint(0, 20))]
            two = []
            for who in (b"m", b"t"):
                x = list(base)
                for _ in range(rnd.randint(0, 3)):
                    k = rnd.randint(0, len(x))
                    x[k:k + rnd.randint(0, 2)] = [who + b"%d\n" % rnd.randint(0, 9)] * rnd.randint(0, 2)
                two.append(x)
            mine, theirs = two
            self.assertEqual(merge(base, mine, base), (mine, 0))
            self.assertEqual(merge(base, base, theirs), (theirs, 0))
            self.assertEqual(merge(base, mine, mine), (mine, 0))
            out, n = merge(base, mine, theirs)
            for line in {x for x in mine + theirs if x[:1] in b"mt"}:  # nothing new gets lost
                self.assertIn(line, out)

    def test_long_texts_of_few_different_lines(self):
        import random
        import time
        rnd = random.Random(1)
        base = [b"%d\n" % rnd.randint(0, 40) for _ in range(20000)]
        mine, theirs = list(base), list(base)
        for k in range(100, 20000, 500):
            mine[k], theirs[k + 250] = b"mine %d\n" % k, b"theirs %d\n" % k
        t0 = time.time()
        out, n = bones.textmerge.merge(base, mine, theirs)
        self.assertEqual((n, len(out)), (0, 20000))
        self.assertEqual(sum(x.startswith((b"mine", b"theirs")) for x in out), 80)
        self.assertLess(time.time() - t0, 20)

    def test_what_is_no_text(self):
        f = bones.textmerge.merge_bytes
        self.assertIsNone(f(b"a\0", b"b", b"c"))
        self.assertIsNone(f(b"a\rb", b"b", b"c"))
        self.assertEqual(f(b"a\r\nb\r\nc", b"A\r\nb\r\nc", b"a\r\nb\r\nC"), (b"A\r\nb\r\nC", 0))
        self.assertEqual(f(b"", b"x", b"y")[1], 1)


class Package(unittest.TestCase):
    def test_briefs_exist_for_every_role(self):
        for r in ("critic", "worker", "verifier", "diagnose"):
            self.assertTrue(os.path.isfile(os.path.join(SK, "references", f"role-{r}.md")), r)

    def test_the_complete_example_is_a_valid_plan(self):
        with open(os.path.join(SK, "references", "contract.md"), encoding="utf-8") as fh:
            c = json.loads(re.search(r"complete small example.*?```json\n(.*?)```", fh.read(), re.S).group(1))
        self.assertEqual(bones.contract_problems(c, "a tool for my notes"), [])

    def test_skill_follows_the_open_format(self):
        with open(os.path.join(SK, "SKILL.md"), encoding="utf-8") as fh:
            t = fh.read()
        head = t.split("---")[1]
        desc = head.split("description:")[1].split("\n")[0].strip()
        self.assertIn("name: bones-first\n", head)
        self.assertLessEqual(len(desc), 1024)
        self.assertLess(len(t.split("\n")), 500)

    def test_following_next_always_leads_to_the_gate(self):
        """Random mishaps, then everybody works well: no circle and no dead end may be left. More seeds: python tests/walker.py seeds=0-60"""
        import walker
        for kw, end in (({}, "gate"), ({"cmd": 1}, "gate"), ({"cmd": 1, "eager": 1, "chaos": 0}, "gate"), ({"kind": "research"}, "gate"), ({"alone": 1}, "unreviewed")):
            for seed in range(1 if kw.get("cmd") else 4):
                got, _, text = walker.walk(seed, **kw)
                self.assertEqual(got, end, f"{kw} seed {seed}\n{text[-3000:]}")

    def test_a_whole_structure_started_by_the_benchmark(self):
        """Nothing but NEXT: is followed, from the request to the gate, every role by its own command."""
        with tempfile.TemporaryDirectory() as d:
            for rel, body in (("start/REQUEST.md", "two parts, please"), ("hidden.json", "{}")):
                os.makedirs(os.path.join(d, "kit/issues/01/start"), exist_ok=True)
                with open(os.path.join(d, "kit/issues/01", rel), "w") as fh:
                    fh.write(body)
            env = {k: v for k, v in os.environ.items() if k != "BONES_ROLES"}
            r = subprocess.run([sys.executable, os.path.join(SK, "bench/bench.py"), "drive", os.path.join(d, "kit"), "x", "--skill", SK, "--", sys.executable,
                                os.path.join(SK, "bench/fake_model.py")], env={**env, "BENCH_WORK": os.path.join(d, "w"), "BENCH_PAUSE": "0"},
                               capture_output=True, text=True, timeout=300)
            notes = "".join(open(os.path.join(d, "kit/runs/x", f), encoding="utf-8", errors="replace").read()[-3000:]
                            for f in sorted(os.listdir(os.path.join(d, "kit/runs/x"))) if "turn" in f) if os.path.isdir(os.path.join(d, "kit/runs/x")) else ""
            self.assertIn("'gate passed'", r.stdout, r.stdout + r.stderr + notes)
            self.assertIn("'complete': True", r.stdout)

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
            self.assertLessEqual(mods - {"taskgraph", "textmerge"}, set(sys.stdlib_module_names))


if __name__ == "__main__":
    unittest.main()
