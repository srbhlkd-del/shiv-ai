import re

def _split_long(text, size):
    parts, cur = [], ""
    for seg in re.split(r"(?<=[.!?।。\n])\s+", text):
        while len(seg) > size: parts.append(seg[:size]); seg = seg[size:]
        if len(cur) + len(seg) + 1 > size and cur: parts.append(cur); cur = ""
        cur = (cur + " " + seg).strip()
    if cur: parts.append(cur)
    return parts

def chunk_units(units, size=1200, overlap=150):
    """Page/section-aware chunks. Tables are kept as their own chunks (split by rows)."""
    out = []
    for u in units:
        if u.kind == "table":
            lines, cur = u.text.split("\n"), []
            for ln in lines:
                if sum(len(x) + 1 for x in cur) + len(ln) > size and cur: out.append((u, "\n".join(cur))); cur = cur[:1] if len(cur) > 1 else []
                cur.append(ln[:size])
            if cur: out.append((u, "\n".join(cur)))
        else:
            pieces = _split_long(u.text, size)
            for i, p in enumerate(pieces):
                out.append((u, (pieces[i - 1][-overlap:] + " " + p) if i and overlap else p))
    return [{"idx": i, "page": u.page, "section": u.section, "kind": u.kind, "content": t.strip()} for i, (u, t) in enumerate(out) if t.strip()]
