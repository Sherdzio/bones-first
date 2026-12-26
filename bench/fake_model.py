#!/usr/bin/env python3
"""A "model" without intelligence that plays every role of a structure by following NEXT: and nothing else.

It proves that driver and skill work together on this machine before real models are started:
  bench.py drive DIR rehearsal --skill REPO --only 01 -- python3 REPO/bench/fake_model.py
Expected: 2 turns, 'gate passed', 'complete': True. It writes two tiny files and solves no issue.
"""
import json
import os
import re
import subprocess
import sys

brief = sys.stdin.read()


def answer(**x):
    x["contract"] = re.search(r'"contract": "([0-9a-f]{16})"', brief).group(1)
    print("Here is my answer:\n```json\n" + json.dumps({"by": "fake", **x}) + "\n```")


def python(code):
    return f'"{sys.executable}" -c "{code}"'


def plan():
    with open(".bones/contract.json", encoding="utf-8") as fh:
        c = json.load(fh)
    cards = [{"id": f"T{i}", "goal": f"part {i} returns a number", "reads": ["REQUEST.md"], "writes": [f"rehearsal/p{i}.py"],
              "gives": f"V in rehearsal/p{i}.py is an int", "assumes": ["whole numbers"],
              "check": python(f"import rehearsal.p{i} as p; assert p.V > 0")} for i in (1, 2)]
    c.update(
        goal="two parts exist and return numbers", in_scope=["rehearsal/**"], why_no_split="L1 only: it is one decision",
        sharpened={"understood": "A rehearsal needs two small parts which return numbers so that both can be added.",
                   "professional": ["name the empty case", "check both together"], "raw_material": ["REQUEST.md"],
                   "outside_check": "adding both gives a whole number", "proposals": []},
        layers=[{"id": "L1", "scale": 1, "name": "Frame", "touch": [], "criteria": [
            {"id": "L1.1", "text": "the request is there", "check": python("open('REQUEST.md').read()[0]")},
            {"id": "L1.2", "text": "a missing file is noticed", "must_fail": True, "expect": "FileNotFoundError", "check": python("open('nope.md')")}]},
                {"id": "L2", "scale": 3, "name": "Parts", "tasks": cards, "criteria": [
                    {"id": "L2.1", "text": "both together are 2", "check": python("import rehearsal.p1 as a, rehearsal.p2 as b; assert a.V + b.V == 2")},
                    {"id": "L2.2", "text": "each part says what V is", "judge": "Does each file explain V in a comment?", "watch": ["rehearsal/**"]}]}])
    with open(".bones/contract.json", "w", encoding="utf-8") as fh:
        json.dump(c, fh)
    with open(".bones/conflicts.json", "w", encoding="utf-8") as fh:
        json.dump({"items": [{"area": a, "result": "clear", "evidence": "looked through the whole folder, nothing is called rehearsal"}
                             for a in ("dependents", "dependencies", "names", "settings", "data")]}, fh)


if brief.startswith("You are the lead"):
    script = re.search(r"`(.+?) (\S+/scripts/bones\.py)", brief).groups()

    def bones(*a):
        r = subprocess.run([*script, *a], capture_output=True, text=True, encoding="utf-8", errors="replace")
        print("$ bones.py", *a, f"-> {r.returncode}\n{r.stdout}{r.stderr}")
        return r.stdout
    if "ended early" not in brief:
        bones("init", "--kind", "code", "--size", "standard", "--request-file", "REQUEST.md")
        plan()
        bones("status")
        bones("ask", "critic")
        bones("lock")  # and here it ends too early on purpose: the driver has to start the next lead
    else:
        for _ in range(20):
            step = re.findall(r"NEXT: (.*)", bones("status"))[-1]
            what = re.search(r"bones\.py (ask \w+|check|spawn|finish|gate)", step)
            if not what:
                sys.exit(f"a NEXT nobody can follow: {step}")
            bones(*what.group(1).split())
            if what.group(1) == "gate":
                break
elif "You are the critic" in brief:
    answer(examined=["the order of the two layers", "both checks can fail", "the scope is only two files"], against_request="a rehearsal: nothing is missing",
           pairs=[{"tasks": ["T1", "T2"], "hidden_link": "both use whole numbers, it is on both cards"}],
           order_risk="the parts would be thrown away if the frame is wrong", findings=[])
elif "You are the verifier" in brief:
    answer(layer="L2", tried_to_break=["imported each part alone", "looked for a text instead of a number"], verdicts=[
        {"criterion": "L2.2", "pass": True, "observed": "both files begin with a comment about V", "evidence": ["rehearsal/p1.py"]}])
elif "one task: T" in brief:
    n = re.search(r"one task: T(\d)", brief).group(1)
    os.makedirs("rehearsal", exist_ok=True)
    with open(f"rehearsal/p{n}.py", "w", encoding="utf-8") as fh:
        fh.write("# V: the number of this part\nV = 1\n")
else:
    print("nothing to do in this layer")
