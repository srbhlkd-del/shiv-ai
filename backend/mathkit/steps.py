"""Deterministic step-by-step verification with SymPy.
Statuses: VERIFIED (SymPy confirmed the step keeps the same solutions/value), INCORRECT (SymPy found it does not),
UNVERIFIED (could not be confirmed either way, including valid-but-not-equivalent steps), NOT_APPLICABLE (nothing to compare)."""
from sympy import S, Rational, simplify, cancel, solveset, ConditionSet, N, zoo, nan
from sympy.calculus.util import continuous_domain
from .parser import MathInputError, parse_statement

V, X, U, NA = "VERIFIED", "INCORRECT", "UNVERIFIED", "NOT_APPLICABLE"
SAMPLES = [Rational(2), Rational(3), Rational(-1), Rational(1, 2), Rational(5)]

def _res(i, text, status, detail, kind="unknown", op=None, skipped=False):
    return {"index": i, "text": text, "status": status, "kind": kind, "detail": detail,
            "detected_operation": op, "possible_skipped_steps": skipped}

def is_zero(d):
    try:
        r = simplify(d)
        if r == 0: return True
        if not r.free_symbols: return abs(N(r, 30)) < 1e-20
        return r.equals(0) is True
    except Exception:
        return False

def _fmt(s, v):
    if s == S.Reals: return f"{v} can be any real number"
    if s == S.EmptySet: return "no real solution"
    return f"{v} in {s}"

def _op_hint(d1, d2):
    try:
        if d1 == 0: return None
        k = cancel(d2 / d1)
        if k.free_symbols or k == 0 or k.has(zoo, nan): return None
    except Exception:
        return None
    if k == 1: return "same amount added/subtracted on both sides, or terms rearranged/simplified"
    if k == -1: return "both sides multiplied by -1 (or sides swapped)"
    if k.is_Rational and k.q == 1: return f"both sides multiplied by {k}"
    if k.is_Rational and k.p == 1: return f"both sides divided by {k.q}"
    return f"both sides multiplied by {k}"

def _eq_eq(i, text, a, b):
    d1, d2 = a[1] - a[2], b[1] - b[2]
    v1, v2 = a[1].free_symbols | a[2].free_symbols, b[1].free_symbols | b[2].free_symbols   # symbols may cancel inside d (x+1=x+2)
    if not v2:
        ok = is_zero(d2)
        if v1 and len(v1) == 1:
            try: s1 = solveset(d1, next(iter(v1)), S.Reals)
            except Exception: s1 = None
            if s1 == S.EmptySet:
                return _res(i, text, X if ok else V, "The previous line has no real solution, but this statement is always true." if ok else "A false statement is the correct outcome: the previous line has no real solution.", "equation")
            if s1 == S.Reals:
                return _res(i, text, V if ok else X, "A true statement is the correct outcome: the previous line holds for every real number." if ok else "The previous line holds for every real number, but this statement is false.", "equation")
        return _res(i, text, V if ok else X, "This numeric statement is true." if ok else "This numeric statement is false.", "equation")
    if not v1 or v1 != v2:
        return _res(i, text, U, "The variables changed from the previous line, so equivalence cannot be checked.", "equation")
    vs = sorted(v1, key=str)
    if len(vs) == 1:
        v = vs[0]
        try: s1, s2 = solveset(d1, v, S.Reals), solveset(d2, v, S.Reals)
        except Exception: return _res(i, text, U, "SymPy could not solve these equations exactly.", "equation")
        if isinstance(s1, ConditionSet) or isinstance(s2, ConditionSet):
            return _res(i, text, U, "SymPy could not solve these equations exactly.", "equation")
        if s1 == s2 or s1.symmetric_difference(s2) == S.EmptySet:
            hint = _op_hint(d1, d2)
            return _res(i, text, V, "Same solutions as the previous line: " + _fmt(s2, v) + ".", "equation", hint, hint is None and d1 != 0)
        if s1.is_subset(s2) is True:
            return _res(i, text, U, f"Valid only as an implication, not an equivalence: this line allows extra solutions ({_fmt(s2 - s1, v)}). Check them in the original equation.", "equation")
        return _res(i, text, X, f"Not equivalent. Previous line: {_fmt(s1, v)}. This line: {_fmt(s2, v)}.", "equation")
    if not (d1.is_polynomial(*vs) and d2.is_polynomial(*vs)):
        return _res(i, text, U, "Multi-variable non-polynomial equations cannot be verified.", "equation")
    try:
        k = cancel(d2 / d1) if d1 != 0 else None
        if k is not None and not k.free_symbols and k != 0:
            return _res(i, text, V, "This is a constant multiple of the previous equation.", "equation", _op_hint(d1, d2))
    except Exception: pass
    v0, others = vs[0], vs[1:]
    for k in range(3):
        sub = {o: SAMPLES[(j + k) % 5] for j, o in enumerate(others)}
        try: s1, s2 = solveset(d1.subs(sub), v0, S.Reals), solveset(d2.subs(sub), v0, S.Reals)
        except Exception: continue
        if s1 != s2: return _res(i, text, X, f"Not equivalent: for {sub} the solutions differ ({s1} vs {s2}).", "equation")
    return _res(i, text, U, "Agrees at sample values, but equivalence is not proven.", "equation")

def _expr_expr(i, text, a, b):
    ea, eb = a[1], b[1]
    va, vb = ea.free_symbols, eb.free_symbols
    if va and vb and va != vb:
        return _res(i, text, U, "The variables changed from the previous line, so equality cannot be checked.", "expression")
    if is_zero(ea - eb):
        note = ""
        vs = sorted(va | vb, key=str)
        if len(vs) == 1:
            try:
                da, db_ = continuous_domain(ea, vs[0], S.Reals), continuous_domain(eb, vs[0], S.Reals)
                if da != db_: note = f" Equal wherever both are defined; domains differ ({da} vs {db_})."
            except Exception: pass
        return _res(i, text, V, "Equal to the previous line." + note, "expression")
    vs = sorted(va | vb, key=str); bad = False; checked = 0
    for k in range(4):
        sub = {v: SAMPLES[(j + k) % 5] for j, v in enumerate(vs)}
        try:
            val = (ea - eb).subs(sub)
            if val.has(zoo, nan): continue
            checked += 1
            if abs(N(val, 20)) > 1e-9: bad = True; break
        except Exception: continue
    if bad or (not vs and checked): return _res(i, text, X, "Not equal to the previous line.", "expression")
    return _res(i, text, U, "Could not prove equality or inequality.", "expression")

def check_steps(lines):
    out, parsed = [], []
    for i, line in enumerate(lines):
        try: p = parse_statement(line)
        except MathInputError as e:
            parsed.append(None); out.append(_res(i, line, U, f"Could not read this line as math ({e.message})", "unparsed")); continue
        parsed.append(p)
        if i == 0 or parsed[i - 1] is None:
            if i == 0:
                if p[0] == "eq" and not (p[1].free_symbols | p[2].free_symbols) and not is_zero(p[1] - p[2]):
                    out.append(_res(i, line, X, "This numeric statement is false.", "equation"))
                else:
                    out.append(_res(i, line, NA, "Starting line: nothing earlier to compare with.", p[0]))
            else:
                out.append(_res(i, line, U, "The previous line could not be read.", p[0]))
            continue
        prev = parsed[i - 1]
        try:
            if prev[0] == "eq" and p[0] == "eq": out.append(_eq_eq(i, line, prev, p))
            elif prev[0] == "expr" and p[0] == "expr": out.append(_expr_expr(i, line, prev, p))
            else: out.append(_res(i, line, U, "Switches between an equation and an expression.", p[0]))
        except Exception:
            out.append(_res(i, line, U, "This step could not be verified.", p[0]))
    return out
