"""Three-way merge of texts, line by line: two workers changed the same file in different places.

Pure functions, no files, no state. Used by bones.py.
"""
import bisect
import difflib

MAX_LINES = 200_000
MIDDLE = b"======= and here the other version"


def _anchors(a, b):
    """Lines that stand exactly once on both sides, in the longest order that both sides share."""
    seen, there = {}, {}
    for i, x in enumerate(a):
        seen[x] = None if x in seen else i
    for j, x in enumerate(b):
        there[x] = None if x in there else j
    pairs = [(i, there[x]) for x, i in seen.items() if i is not None and there.get(x) is not None]
    ends, best, before = [], [], {}
    for i, j in pairs:  # longest increasing run
        k = bisect.bisect_left(ends, j)
        before[i, j] = best[k - 1] if k else None
        ends[k:k + 1], best[k:k + 1] = [j], [(i, j)]
    out, x = [], best[-1] if best else None
    while x:
        out.append(x)
        x = before[x]
    return out[::-1]


def _few_edits(a, b, most=1500):
    """Equal runs for long texts of ever the same lines (Myers' algorithm). Too different: nothing is equal, so it is a conflict."""
    ends, steps = {1: 0}, []
    for d in range(min(len(a) + len(b), most) + 1):
        steps.append(dict(ends))
        for k in range(-d, d + 1, 2):
            x = ends[k + 1] if k == -d or k != d and ends[k - 1] < ends[k + 1] else ends[k - 1] + 1
            y = x - k
            while x < len(a) and y < len(b) and a[x] == b[y]:
                x, y = x + 1, y + 1
            ends[k] = x
            if x >= len(a) and y >= len(b):
                out, x, y = [], len(a), len(b)
                for e in range(d, -1, -1):
                    v, k = steps[e], x - y
                    p = k + 1 if k == -e or k != e and v[k - 1] < v[k + 1] else k - 1
                    u = v[p]
                    w = u - p
                    s = u if p == k + 1 else u + 1  # after the edit, before the run of equal lines
                    if e == 0:
                        s = w = 0
                    if x > s:
                        out.append((s, s - k, x - s))
                    x, y = u, w
                return out[::-1]
    return []


def _blocks(a, b):
    """Equal runs of a and b as (start in a, start in b, length)."""
    out, todo = [], [(0, len(a), 0, len(b))]
    while todo:
        i, k, j, m = todo.pop()
        lo = 0
        while i + lo < k and j + lo < m and a[i + lo] == b[j + lo]:
            lo += 1
        if lo:
            out.append((i, j, lo))
        i, j, hi = i + lo, j + lo, 0
        while i < k - hi and j < m - hi and a[k - 1 - hi] == b[m - 1 - hi]:
            hi += 1
        k, m = k - hi, m - hi
        if hi:
            out.append((k, m, hi))
        if i == k or j == m:
            continue
        large = (k - i) * (m - j) > 250_000
        at = _anchors(a[i:k], b[j:m]) if large else []
        if at:
            x, y = 0, 0
            for u, v in at:
                todo.append((i + x, i + u, j + y, j + v))
                out.append((i + u, j + v, 1))
                x, y = u + 1, v + 1
            todo.append((i + x, k, j + y, m))
        else:
            eq = _few_edits(a[i:k], b[j:m]) if large else [
                (x.a, x.b, x.size) for x in difflib.SequenceMatcher(None, a[i:k], b[j:m], autojunk=False).get_matching_blocks()]
            out += [(i + x, j + y, n) for x, y, n in eq if n]
    return sorted(out)


def _stable(base, a, b):
    """Runs of base that neither side changed: (start in base, in a, in b, length), with an empty one at the end."""
    x, y, i, j, out = _blocks(base, a), _blocks(base, b), 0, 0, []
    while i < len(x) and j < len(y):
        (bx, ax, nx), (by, cy, ny) = x[i], y[j]
        lo, hi = max(bx, by), min(bx + nx, by + ny)
        if lo < hi:
            out.append((lo, ax + lo - bx, cy + lo - by, hi - lo))
        if bx + nx < by + ny:
            i += 1
        else:
            j += 1
    return [*out, (len(base), len(a), len(b), 0)]


def merge(base, mine, theirs, names=("yours", "theirs")):
    """(merged lines, number of conflicts). Lines are bytes with their line ends. A conflict stands between markers."""
    out, conflicts, z, p, q = [], 0, 0, 0, 0
    for sb, sm, st, n in _stable(base, mine, theirs):
        old, m, t = base[z:sb], mine[p:sm], theirs[q:st]
        if m == t or t == old:
            out += m
        elif m == old:
            out += t
        elif len(old) == len(m) == len(t) and all(o in (x, y) or x == y for o, x, y in zip(old, m, t)):  # noqa: B905
            out += [x if y == o else y for o, x, y in zip(old, m, t)]  # noqa: B905 - rows of a table: neighbours, but not the same
        else:
            conflicts += 1
            nl = b"\r\n" if any(x.endswith(b"\r\n") for x in m + t) else b"\n"

            def closed(part, nl=nl):
                return [*part[:-1], part[-1] if part[-1].endswith(b"\n") else part[-1] + nl] if part else []

            out += [b"<<<<<<< " + names[0].encode() + nl, *closed(m), MIDDLE + nl, *closed(t),
                    b">>>>>>> " + names[1].encode() + nl]
        out += base[sb:sb + n]
        z, p, q = sb + n, sm + n, st + n
    return out, conflicts


def _ends(x):
    n = x.count(b"\r\n")
    return None if b"\n" not in x else b"\r\n" if n == x.count(b"\n") else b"\n" if not n else b"mixed"


def merge_bytes(base, mine, theirs, names=("yours", "theirs")):
    """The same for whole files. None if it is no text. The line ends of `theirs` win: an editor may have changed them all."""
    if any(b"\0" in x or b"\r" in x.replace(b"\r\n", b"") for x in (base, mine, theirs)):
        return None
    ends = [_ends(x) for x in (base, mine, theirs)]
    if b"mixed" not in ends:
        base, mine, theirs = (x.replace(b"\r\n", b"\n") for x in (base, mine, theirs))
    parts = [x.splitlines(keepends=True) for x in (base, mine, theirs)]
    if any(len(x) > MAX_LINES for x in parts):
        return None
    out, n = merge(*parts, names)
    out = b"".join(out)
    return (out.replace(b"\n", b"\r\n") if b"mixed" not in ends and (ends[2] or ends[1]) == b"\r\n" else out), n
