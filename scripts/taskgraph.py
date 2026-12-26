"""Arithmetic for task graphs: which tasks collide, which can run together, how long is the longest chain.

Pure functions, no files, no state. Used by bones.py.
"""


def _tokens(pattern):
    p = pattern.replace("\\", "/")
    p = p[2:] if p.startswith("./") else p
    p = p + "**" if p.endswith("/") else p
    out, i = [], 0
    while i < len(p):
        if p.startswith("**/", i):
            out, i = [*out, "**/", "in/"], i + 3  # skip both, or go inside and leave with a slash
        elif p.startswith("**", i):
            out, i = [*out, "**"], i + 2
        else:
            out, i = [*out, p[i]], i + 1
    return out


def _jumps(t, i):
    """Positions reachable from i without reading a character."""
    seen, todo = set(), [i]
    while todo:
        i = todo.pop()
        seen.add(i)
        if i < len(t):
            todo += {"*": [i + 1], "**": [i + 1], "**/": [i + 1, i + 2]}.get(t[i], [])
    return seen


def _reads(t, i):
    """(what the next character may be, position after it)"""
    if i >= len(t):
        return []
    return {"*": [("name", i)], "?": [("name", i + 1)], "**": [("any", i)], "**/": [],
            "in/": [("any", i), ("/", i + 1)]}.get(t[i], [(t[i], i + 1)])


def _common(a, b):
    if a == "any" or b == "any":
        return True
    if a == "name" or b == "name":
        return "/" not in (a, b)
    return a == b


def overlap(p, q):
    """Is there any path that both patterns match?"""
    a, b = _tokens(p), _tokens(q)
    todo, seen = [(0, 0)], set()
    while todo:
        i, j = todo.pop()
        for x in _jumps(a, i):
            for y in _jumps(b, j):
                if x == len(a) and y == len(b):
                    return True
                if (x, y) in seen:
                    continue
                seen.add((x, y))
                todo += [(nx, ny) for cx, nx in _reads(a, x) for cy, ny in _reads(b, y) if _common(cx, cy)]
    return False


def shared(ps, qs):
    return next(((p, q) for p in ps for q in qs if overlap(p.lower(), q.lower())), None)  # some disks ignore case


def ancestors(tasks):
    """id -> everything it has to wait for, directly or not. Raises ValueError with the cycle."""
    needs = {t["id"]: list(t.get("needs", [])) for t in tasks}
    out = {}

    def visit(k, path):
        if k in path:
            raise ValueError(" -> ".join([*path[path.index(k):], k]))
        if k not in out:
            got = set()
            for n in needs.get(k, []):
                got |= {n} | visit(n, [*path, k])
            out[k] = got
        return out[k]

    for k in needs:
        visit(k, [])
    return out


def pairs(tasks):
    """Pairs that neither wait for each other nor share a resource: they may run at the same time."""
    up = ancestors(tasks)
    return [(a, b) for i, a in enumerate(tasks) for b in tasks[i + 1:]
            if a["id"] not in up[b["id"]] and b["id"] not in up[a["id"]]]


def collisions(tasks):
    out = []
    for a, b in pairs(tasks):
        mine, theirs = a.get("shares", []), b.get("shares", [])
        both = shared(a.get("writes", []), b.get("writes", []) + theirs) or shared(mine, b.get("writes", []))
        if both:
            out.append(f"{a['id']} and {b['id']} both change {both[0]}"
                       + (f" / {both[1]}" if both[0] != both[1] else "")
                       + ": give it to one owner, join them, or, if they change different places of one file, name that file "
                         "in shares of both")
        for x, y in ((a, b), (b, a)):
            hit = shared(x.get("writes", []), y["reads"])
            if hit:
                out.append(f"{y['id']} reads {hit[1]}, which {x['id']} changes: name only the files {y['id']} really reads; if "
                           f"it needs the result, put {x['id']} in its needs; if not, {x['id']} can name the file in shares")
    return out


def waves(tasks):
    """Earliest wave of each task, starting at 1."""
    up = ancestors(tasks)
    level = {}
    for t in sorted(tasks, key=lambda t: len(up[t["id"]])):
        level[t["id"]] = 1 + max([level[n] for n in t.get("needs", [])] or [0])
    top = max(level.values(), default=0)
    return [[t["id"] for t in tasks if level[t["id"]] == w] for w in range(1, top + 1)]


def longest_chain(tasks):
    by = {t["id"]: t for t in tasks}
    ancestors(tasks)
    best = {}

    def chain(k):
        if k not in best:
            best[k] = max((chain(n) for n in by[k].get("needs", [])), key=len, default=[]) + [k]
        return best[k]

    return max((chain(k) for k in by), key=len, default=[])


def needless(tasks):
    """Dependencies without a visible reason: nothing the earlier task writes is read or written by the later one."""
    by = {t["id"]: t for t in tasks}
    return [(n, t["id"]) for t in tasks for n in t.get("needs", [])
            if not shared(by[n].get("writes", []) + by[n].get("shares", []),
                          t["reads"] + t.get("writes", []) + t.get("shares", [])) and not set(by[n].get("uses", [])) & set(t.get("uses", []))]


def same_file(tasks):
    """Dependencies whose only link is a file both change: (earlier, later, file). Often the wait can go."""
    by = {t["id"]: t for t in tasks}

    def may(t):
        return t.get("writes", []) + t.get("shares", [])
    return [(n, t["id"], shared(may(by[n]), may(t))[0]) for t in tasks for n in t.get("needs", [])
            if n not in t.get("replaces", []) and shared(may(by[n]), may(t)) and not shared(may(by[n]), t["reads"])
            and not set(by[n].get("uses", [])) & set(t.get("uses", []))]
