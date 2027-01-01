"""Quiz validation and scoring. Scoring and analysis are computed by the server, not by the AI."""
import json, re
from collections import defaultdict

def parse_model_json(text):
    if not isinstance(text, str) or len(text) > 200_000: return None
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    try: d = json.loads(t)
    except ValueError:
        m = re.search(r"\{.*\}", t, re.S)
        if not m: return None
        try: d = json.loads(m.group(0))
        except ValueError: return None
    return d if isinstance(d, dict) else None

def _s(v, n): return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(v or "")).strip()[:n]

def validate_quiz(obj, kind, count):
    """Returns (title, questions). Drops malformed questions. Raises ValueError if nothing usable."""
    if not obj or not isinstance(obj.get("questions"), list): raise ValueError("no questions")
    qs = []
    for raw in obj["questions"]:
        if not isinstance(raw, dict): continue
        typ = raw.get("type") if raw.get("type") in ("mcq", "short", "long") else "mcq"
        if kind in ("short", "long") and typ != kind: continue
        if kind == "mcq" and typ != "mcq": continue
        q = {"id": f"q{len(qs) + 1}", "type": typ, "topic": _s(raw.get("topic"), 80) or "General", "difficulty": raw.get("difficulty") if raw.get("difficulty") in ("easy", "medium", "hard") else "medium",
             "question": _s(raw.get("question"), 1000), "explanation": _s(raw.get("explanation"), 1500)}
        if not q["question"]: continue
        if typ == "mcq":
            opts = [_s(o, 300) for o in raw.get("options", []) if _s(o, 300)] if isinstance(raw.get("options"), list) else []
            ai = raw.get("answer_index")
            if not (2 <= len(opts) <= 6) or not isinstance(ai, int) or isinstance(ai, bool) or not 0 <= ai < len(opts) or len(set(opts)) != len(opts): continue
            q["options"], q["answer_index"] = opts, ai
        else:
            q["answer"] = _s(raw.get("answer"), 3000)
            if not q["answer"]: continue
        qs.append(q)
        if len(qs) >= count: break
    if not qs: raise ValueError("no valid questions")
    return _s(obj.get("title"), 120) or "Quiz", qs

def public_view(quiz):
    hide = {"answer_index", "answer", "explanation"}
    return {"id": quiz["id"], "title": quiz["title"], "kind": quiz["kind"],
            "questions": [{k: v for k, v in q.items() if k not in hide} for q in quiz["questions"]]}

def score(questions, answers, self_marks):
    """MCQs are scored automatically. Short/long answers have no machine grading: the learner marks themselves (0-1)."""
    res, topics, total, got = [], defaultdict(lambda: [0.0, 0]), 0, 0.0
    for q in questions:
        a = answers.get(q["id"])
        if q["type"] == "mcq":
            ok = isinstance(a, int) and not isinstance(a, bool) and a == q["answer_index"]; pts = 1.0 if ok else 0.0
            r = {"id": q["id"], "type": "mcq", "correct": ok, "your_answer": a, "correct_answer": q["answer_index"], "options": q["options"], "explanation": q["explanation"], "question": q["question"]}
        else:
            m = self_marks.get(q["id"]); pts = max(0.0, min(1.0, float(m))) if m is not None else 0.0
            r = {"id": q["id"], "type": q["type"], "correct": None if m is None else pts >= 0.5, "your_answer": a, "model_answer": q["answer"], "explanation": q["explanation"], "question": q["question"], "self_marked": m is not None}
        res.append(r); total += 1; got += pts; topics[q["topic"]][0] += pts; topics[q["topic"]][1] += 1
    by_topic = [{"topic": t, "score": round(v[0], 2), "total": v[1], "percent": round(100 * v[0] / v[1])} for t, v in topics.items()]
    return {"score": round(got, 2), "max_score": total, "percent": round(100 * got / total) if total else 0, "results": res, "by_topic": sorted(by_topic, key=lambda x: x["percent"]),
            "weak_topics": [t["topic"] for t in by_topic if t["percent"] < 60],
            "note": "Short and long answers are not machine-graded; compare with the model answer and mark yourself."}

def weak_from_attempts(attempts):
    agg = defaultdict(lambda: [0.0, 0])
    for a in attempts:
        for t in (a.get("analysis") or {}).get("by_topic", []):
            agg[t["topic"]][0] += t["score"]; agg[t["topic"]][1] += t["total"]
    rows = [{"topic": k, "percent": round(100 * v[0] / v[1]), "questions": v[1]} for k, v in agg.items() if v[1]]
    return sorted(rows, key=lambda r: r["percent"])
