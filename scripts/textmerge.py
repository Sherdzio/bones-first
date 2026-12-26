"""Three-way merge of texts, line by line: two workers changed the same file in different places.

Pure functions, no files, no state. Used by bones.py.
"""
import difflib

MAX_LINES = 200_000


def _blocks(a, b):
    """Equal runs of a and b as (start in a, start in b, length)."""
    lo = 0
    while lo < len(a) and lo < len(b) and a[lo] == b[lo]:
        lo += 1
    hi = 0
    while hi < len(a) - lo and hi < len(b) - lo and a[-1 - hi] == b[-1 - hi]:
        hi += 1
    out = [(0, 0, lo)] if lo else []
    ma, mb = a[lo:len(a) - hi], b[lo:len(b) - hi]
    if ma and mb:
        # short files exactly; in long ones very frequent lines (blank, "}") are no anchors, otherwise it takes minutes
        m = difflib.SequenceMatcher(None, ma, mb, autojunk=len(ma) * len(mb) > 4_000_000)
        out += [(lo + x.a, lo + x.b, x.size) for x in m.get_matching_blocks() if x.size]
    if hi:
        out.append((len(a) - hi, len(b) - hi, hi))
    return out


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
        else:
            conflicts += 1
            nl = b"\r\n" if any(x.endswith(b"\r\n") for x in m + t) else b"\n"

            def closed(part, nl=nl):
                return [*part[:-1], part[-1] if part[-1].endswith(b"\n") else part[-1] + nl] if part else []

            out += [b"<<<<<<< " + names[0].encode() + nl, *closed(m), b"=======" + nl, *closed(t),
                    b">>>>>>> " + names[1].encode() + nl]
        out += base[sb:sb + n]
        z, p, q = sb + n, sm + n, st + n
    return out, conflicts


def merge_bytes(base, mine, theirs, names=("yours", "theirs")):
    """The same for whole files. None if it is no text."""
    if any(b"\0" in x[:65536] for x in (base, mine, theirs)):
        return None
    parts = [x.splitlines(keepends=True) if b"\r" not in x.replace(b"\r\n", b"") else None for x in (base, mine, theirs)]
    if any(x is None or len(x) > MAX_LINES for x in parts):
        return None
    out, n = merge(*parts, names)
    return b"".join(out), n
