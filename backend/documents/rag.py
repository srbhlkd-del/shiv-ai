import re
from ai.prompts import GROUNDED

def tsquery_from(q):
    words = []
    for w in re.findall(r"\w{2,}", q.lower(), re.UNICODE):
        if w not in words: words.append(w)
    return " | ".join(words[:12])

def build_sources(rows, max_chars=9000):
    src, used = [], 0
    for r in rows:
        if used + len(r["content"]) > max_chars and src: break
        used += len(r["content"])
        src.append({"tag": f"S{len(src) + 1}", "chunk_id": r["chunk_id"], "document_id": r["document_id"], "document_name": r["document_name"],
                    "page": r.get("page"), "section": r.get("section"), "kind": r.get("kind", "text"), "text": r["content"], "score": round(float(r.get("score", 0)), 3)})
    return src

def context_text(sources):
    out = []
    for s in sources:
        loc = ", ".join(x for x in (f'document "{s["document_name"]}"', f'page {s["page"]}' if s["page"] else None, f'section "{s["section"]}"' if s["section"] else None) if x)
        out.append(f"[{s['tag']}] ({loc})\n{s['text']}")
    return "\n\n".join(out)

_TAG = re.compile(r"\[S(\d+)\]")
def verify_citations(answer, n_sources):
    """Remove citation tags that do not point at a real source. Returns (clean_text, used_tags_in_order)."""
    used = []
    def fix(m):
        k = int(m.group(1))
        if 1 <= k <= n_sources:
            if f"S{k}" not in used: used.append(f"S{k}")
            return m.group(0)
        return ""
    return _TAG.sub(fix, answer), used

def public_sources(sources, used):
    keep = [s for s in sources if s["tag"] in used]
    return [{k: (v[:400] if k == "text" else v) for k, v in s.items() if k != "chunk_id"} | {"chunk_id": s["chunk_id"]} for s in keep]

def grounded_system(extra=""): return GROUNDED + (" " + extra if extra else "")
