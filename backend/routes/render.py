_ICON = {"VERIFIED": "✅", "INCORRECT": "❌", "UNVERIFIED": "⚠️", "NOT_APPLICABLE": "•"}
def math_md(sol, comp):
    o = []
    for k, t in (("given", "Given"), ("find", "To find"), ("formula", "Formula")):
        if sol.get(k): o.append(f"**{t}:** {sol[k]}")
    o.append("\n**Steps**")
    for st in sol["steps"]:
        line = f"{st['index'] + 1}. " + (f"`{st['expression']}` " if st.get("expression") else "") + (f"— {st['explanation']}" if st.get("explanation") else "")
        o.append(line + f"  {_ICON.get(st['status'], '')} {st['status']}")
    if sol.get("final_answer"): o.append(f"\n**Final answer:** {sol['final_answer']}  {_ICON.get(sol['final_answer_check']['status'], '')} {sol['final_answer_check']['status']}")
    if comp: o.append(f"\n**SymPy check:** {comp['result']}" + (f" (self-check passed: {comp['self_check']['passed']})" if comp.get("self_check") else ""))
    if sol.get("verification"): o.append(f"\n**Verification:** {sol['verification']}")
    if sol.get("follow_up_question"): o.append(f"\n*{sol['follow_up_question']}*")
    return "\n".join(o)
def explain_md(d):
    o = [d.get("overview") or "", "\n| # | Your line | Status | What happened |", "|---|---|---|---|"]
    for s in d["steps"]: o.append(f"| {s['index'] + 1} | `{s['text']}` | {_ICON.get(s['status'], '')} {s['status']} | {(s.get('what_happened') or s['detail']).replace('|', '/')} |")
    for k, t in (("missing_steps_notes", "Possible skipped steps"),):
        if d.get(k): o.append(f"\n**{t}:** {d[k]}")
    if d.get("alternative_methods"): o.append("\n**Other methods:** " + "; ".join(d["alternative_methods"]))
    if d.get("corrections"): o.append("\n**Suggested corrections (AI suggestion, check them):** " + "; ".join(d["corrections"]))
    return "\n".join(o)
