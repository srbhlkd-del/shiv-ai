"""SymPy computation (ground truth) for the Math Solver. Inputs are parsed ONLY by the safe parser."""
import math as _m
from sympy import (S, Symbol, Function, Eq, Matrix, Poly, FiniteSet, ConditionSet, Integral, simplify, expand, factor,
                   diff, integrate, limit, solveset, dsolve, checkodesol, laplace_transform, inverse_laplace_transform,
                   latex, N, oo, nan, zoo, lambdify, AccumBounds, checksol, LaplaceTransform, InverseLaplaceTransform)
from sympy.calculus.util import continuous_domain
from .parser import MathInputError, parse_expression, parse_statement, symbol
from .steps import check_steps, is_zero

OPS = ("simplify", "expand", "factor", "evaluate", "differentiate", "integrate", "limit", "solve", "determinant",
       "inverse", "transpose", "laplace", "inverse_laplace", "dsolve", "newton", "bisection", "trapezoid", "simpson", "euler")
_txt = lambda e: str(e).replace("**", "^")

def _pick_var(exprs, given):
    if given: return symbol(given)
    fs = sorted(set().union(*[e.free_symbols for e in exprs]), key=str)
    if len(fs) == 1: return fs[0]
    if not fs: return Symbol("x", real=True)
    raise MathInputError("variable_required", "This has several variables. Say which one to use.")

def _domain(e, v):
    try:
        d = continuous_domain(e, v, S.Reals)
        if d == S.Reals: return "all real numbers"
        ex = S.Reals - d
        return f"all real {v} except {ex}" if isinstance(ex, FiniteSet) else str(d)
    except Exception: return None

def _num(s, name):
    try: return float(parse_expression(s))
    except Exception: raise MathInputError("syntax", f"'{name}' must be a number.")

def _out(op, expr_txt, result, v=None, **extra):
    d = {"operation": op, "expression": expr_txt, "variable": str(v) if v is not None else None, "result": _txt(result) if not isinstance(result, str) else result,
         "result_latex": latex(result) if not isinstance(result, str) else None, "numeric": None, "solutions": [], "solution_kind": None,
         "domain": None, "self_check": None, "table": None, "notes": []}
    d.update(extra); return d

def _matrix(req):
    rows = req.get("matrix")
    if not isinstance(rows, list) or not rows or len(rows) > 4 or any(not isinstance(r, list) or len(r) != len(rows[0]) or len(r) > 4 or not r for r in rows):
        raise MathInputError("matrix_invalid", "Provide a rectangular matrix up to 4x4.")
    return Matrix([[parse_expression(str(c)) for c in r] for r in rows])

def _fn(e, vars_):
    f = lambdify(vars_, e, "math")
    def g(*a):
        try: r = float(f(*a))
        except Exception: raise MathInputError("undefined", "The function is undefined at a point used by the method.")
        if _m.isnan(r) or _m.isinf(r): raise MathInputError("undefined", "The function became infinite or undefined.")
        return r
    return g

def _numeric(op, req):
    tol = _num(req.get("tolerance", "1e-6").replace("e-", "*10^-") if isinstance(req.get("tolerance"), str) and "e-" in req.get("tolerance") else str(req.get("tolerance", "0.000001")), "tolerance")
    e = parse_expression(req["expression"])
    if op in ("newton", "bisection", "trapezoid", "simpson"):
        v = _pick_var([e], req.get("variable")); f = _fn(e, [v])
    if op == "newton":
        x = _num(req.get("x0", "1"), "x0"); df = _fn(diff(e, v), [v]); t = []
        for k in range(1, 51):
            fx, d = f(x), df(x)
            if d == 0: raise MathInputError("undefined", "Derivative is zero; Newton's method cannot continue.")
            nx = x - fx / d; t.append({"n": k, "x": x, "f(x)": fx, "next": nx})
            if abs(nx - x) < tol: x = nx; break
            x = nx
        else: raise MathInputError("no_convergence", "Newton's method did not converge in 50 iterations.")
        return _out(op, _txt(e), f"x ≈ {x:.10g}", v, numeric=f"{x:.10g}", table=t, notes=[f"stopped when |change| < {tol:g}"])
    if op == "bisection":
        a, b = _num(req.get("a"), "a"), _num(req.get("b"), "b")
        if f(a) * f(b) > 0: raise MathInputError("bad_interval", "f(a) and f(b) must have opposite signs.")
        t = []
        for k in range(1, 101):
            c = (a + b) / 2; t.append({"n": k, "a": a, "b": b, "mid": c, "f(mid)": f(c)})
            if f(a) * f(c) <= 0: b = c
            else: a = c
            if (b - a) / 2 < tol: break
        return _out(op, _txt(e), f"x ≈ {(a + b) / 2:.10g}", v, numeric=f"{(a + b) / 2:.10g}", table=t)
    if op in ("trapezoid", "simpson"):
        a, b, n = _num(req.get("a"), "a"), _num(req.get("b"), "b"), int(_num(req.get("n", "10"), "n"))
        if not 1 <= n <= 10000 or (op == "simpson" and n % 2): raise MathInputError("bad_n", "n must be 1-10000 (and even for Simpson's rule).")
        h = (b - a) / n; xs = [a + i * h for i in range(n + 1)]; ys = [f(x) for x in xs]
        r = h * (ys[0] / 2 + sum(ys[1:-1]) + ys[-1] / 2) if op == "trapezoid" else h / 3 * (ys[0] + ys[-1] + 4 * sum(ys[1:-1:2]) + 2 * sum(ys[2:-1:2]))
        return _out(op, _txt(e), f"≈ {r:.10g}", v, numeric=f"{r:.10g}", notes=[f"n = {n}, h = {h:g}"])
    # euler: y' = f(x, y)
    x, y = symbol("x"), symbol("y"); f = _fn(e, [x, y])
    x0, y0, xe, n = _num(req.get("a", "0"), "a"), _num(req.get("y0", "1"), "y0"), _num(req.get("b"), "b"), int(_num(req.get("n", "10"), "n"))
    if not 1 <= n <= 10000: raise MathInputError("bad_n", "n must be 1-10000.")
    h = (xe - x0) / n; t = []; cx, cy = x0, y0
    for k in range(n):
        ny = cy + h * f(cx, cy); t.append({"n": k, "x": cx, "y": cy, "y_next": ny}); cx, cy = cx + h, ny
    return _out(op, _txt(e), f"y({xe:g}) ≈ {cy:.10g}", x, numeric=f"{cy:.10g}", table=t[:200], notes=["Euler's method, step h = %g (first-order, approximate)" % h])

def compute_raw(req):
    op = req.get("operation")
    if op not in OPS: raise MathInputError("operation_invalid", "Unknown operation.")
    if op in ("determinant", "inverse", "transpose"):
        M = _matrix(req)
        if op == "transpose": R = M.T
        else:
            if M.rows != M.cols: raise MathInputError("matrix_invalid", "The matrix must be square.")
            if op == "determinant": R = M.det()
            else:
                if M.det() == 0: raise MathInputError("singular", "The determinant is 0, so the matrix has no inverse.")
                R = M.inv()
        res = str(R.tolist()) if hasattr(R, "tolist") else _txt(R)
        d = _out(op, str(M.tolist()), res)
        if op == "inverse": d["self_check"] = {"method": "multiplied by the original matrix", "passed": bool((M * R) == Matrix.eye(M.rows))}
        return d, R
    if op in ("newton", "bisection", "trapezoid", "simpson", "euler"):
        return _numeric(op, req), None
    text = req.get("expression")
    if not isinstance(text, str) or not text.strip(): raise MathInputError("syntax", "expression is required.")
    if op == "dsolve":
        dep, ind = req.get("dependent") or "y", req.get("variable") or "x"
        x, f = symbol(ind), Function(symbol(dep).name)(symbol(ind))
        extra = {dep: f, dep + "'": f.diff(x), dep + "''": f.diff(x, 2), dep + "'''": f.diff(x, 3)}
        st = parse_statement(text, extra)
        eq = Eq(st[1], st[2]) if st[0] == "eq" else Eq(st[1], 0)
        sol = dsolve(eq, f)
        if isinstance(sol, list): sol = sol[0]
        ok = checkodesol(eq, sol)[0]
        return _out(op, text, f"{dep}({ind}) = {_txt(sol.rhs)}", x, result_latex=latex(sol), self_check={"method": "substituted back into the differential equation", "passed": bool(ok)},
                    notes=["General solution. C1, C2... are arbitrary constants."]), sol
    if op == "solve":
        st = parse_statement(text)
        d = st[1] - st[2] if st[0] == "eq" else st[1]
        v = _pick_var([d], req.get("variable"))
        if d.is_polynomial(v) and d.free_symbols and Poly(d, v).degree() > 8: raise MathInputError("too_complex", "Equations above degree 8 are not supported.")
        s = solveset(d, v, S.Reals); extra = {}
        if isinstance(s, ConditionSet): raise MathInputError("unsupported", "SymPy could not solve this exactly.")
        if d.is_polynomial(v) and Poly(d, v).degree() == 2:
            a, b, c = Poly(d, v).all_coeffs(); extra["discriminant"] = _txt(simplify(b * b - 4 * a * c))
        if isinstance(s, FiniteSet):
            sols = sorted(s, key=lambda z: float(z)); kind = "finite"; text_r = ", ".join(f"{v} = {_txt(z)}" for z in sols) if sols else "no real solution"
            chk = all(checksol(d, v, z) is True for z in sols)
            out = _out(op, _txt(d) + " = 0", text_r, v, solutions=[_txt(z) for z in sols], solution_kind="finite" if sols else "none",
                       numeric=", ".join(f"{float(N(z)):.8g}" for z in sols) or None, self_check={"method": "substituted each solution back into the equation", "passed": bool(chk)}, notes=[f"discriminant = {extra['discriminant']}"] if extra else [])
        elif s == S.EmptySet: out = _out(op, _txt(d) + " = 0", "no real solution", v, solution_kind="none")
        elif s == S.Reals: out = _out(op, _txt(d) + " = 0", f"{v} can be any real number (identity)", v, solution_kind="infinite")
        else: out = _out(op, _txt(d) + " = 0", str(s), v, solution_kind="set")
        out["domain"] = _domain(d, v); return out, s
    e = parse_expression(text)
    if op == "evaluate":
        if e.free_symbols: raise MathInputError("variable_not_allowed", "evaluate needs a number-only expression.")
        return _out(op, _txt(e), e, numeric=f"{float(N(e, 15)):.12g}"), e
    v = _pick_var([e], req.get("variable"))
    if op == "simplify": r = simplify(e)
    elif op == "expand": r = expand(e)
    elif op == "factor": r = factor(e)
    elif op == "differentiate":
        order = int(_num(req.get("order", "1"), "order"))
        if not 1 <= order <= 5: raise MathInputError("order_invalid", "order must be 1-5.")
        r = diff(e, v, order)
    elif op == "integrate":
        lo, up = req.get("lower"), req.get("upper")
        if (lo is None) != (up is None): raise MathInputError("bounds_invalid", "Give both bounds or neither.")
        r = integrate(e, (v, parse_expression(lo), parse_expression(up))) if lo is not None else integrate(e, v)
        if r.has(Integral): raise MathInputError("unsupported", "No closed form found.")
        out = _out(op, _txt(e), r, v, notes=["Add + C for an indefinite integral."] if lo is None else [])
        out["self_check"] = {"method": "differentiated the result", "passed": bool(is_zero(diff(r, v) - e))} if lo is None else None
        if lo is not None and not r.free_symbols: out["numeric"] = f"{float(N(r, 15)):.12g}"
        return out, r
    elif op == "limit":
        pt = str(req.get("point", "0")).strip(); d = req.get("direction", "+-")
        if d not in ("+", "-", "+-"): raise MathInputError("direction_invalid", "direction must be +, - or +-.")
        P = oo if pt in ("oo", "inf") else -oo if pt in ("-oo", "-inf") else parse_expression(pt)
        r = limit(e, v, P, d)
        if r is nan or r.has(nan) or isinstance(r, AccumBounds): return _out(op, _txt(e), "the limit does not exist", v, notes=["Possibly different one-sided limits or oscillation."]), r
    elif op in ("laplace", "inverse_laplace"):
        t, s = symbol(req.get("variable") or ("t" if op == "laplace" else "s")), symbol(req.get("target") or ("s" if op == "laplace" else "t"))
        r = laplace_transform(e, t, s, noconds=True) if op == "laplace" else inverse_laplace_transform(e, t, s)
        if r.has(LaplaceTransform) or r.has(InverseLaplaceTransform): raise MathInputError("unsupported", "No closed form found.")
        return _out(op, _txt(e), r, t), r
    out = _out(op, _txt(e), r, v); out["domain"] = _domain(e, v) if op != "differentiate" else None
    if r.has(zoo, nan): raise MathInputError("undefined", "The result is undefined.")
    return out, r

def compute(req): return compute_raw(req)[0]

def verify_solution(comp_req, lines, final_text):
    """Check the AI's written steps and final answer against SymPy. Runs inside the sandbox."""
    res = {"steps": check_steps(lines) if lines else [], "final": {"status": "UNVERIFIED", "detail": "No independent computation was requested, so the final answer was not machine-checked."}}
    if not comp_req or not isinstance(final_text, str) or not final_text.strip(): return res
    try: out, obj = compute_raw(comp_req)
    except MathInputError: return res
    import re as _re
    from .parser import FUNCS
    if any(w.lower() not in FUNCS and w.lower() != "pi" for w in _re.findall(r"[A-Za-z]{2,}", final_text)):
        res["final"] = {"status": "UNVERIFIED", "detail": "The final answer contains words, so it could not be read as math."}; return res
    op = comp_req["operation"]; fin = final_text.split("=")[-1] if "=" in final_text and op != "solve" else final_text
    try:
        if op == "solve":
            vals = []
            for part in __import__("re").split(r"[;,]|\band\b|\bor\b", final_text):
                if part.strip():
                    try:
                        if "=" in part and part.split("=")[0].strip() != out["variable"]: continue
                        v = parse_expression(part.split("=")[-1])
                        if not v.free_symbols: vals.append(v)
                    except MathInputError: pass
            truth = [parse_expression(s) for s in out["solutions"]]
            kind = out["solution_kind"]
            if kind == "finite":
                if not vals: res["final"] = {"status": "UNVERIFIED", "detail": "Could not read the final answer."}
                else:
                    ok = all(any(is_zero(a - b) for b in truth) for a in vals) and all(any(is_zero(a - b) for a in vals) for b in truth)
                    res["final"] = {"status": "VERIFIED" if ok else "INCORRECT", "detail": f"SymPy solutions: {out['result']}"}
            elif kind == "none" and vals: res["final"] = {"status": "INCORRECT", "detail": "SymPy found no real solution."}
            else: res["final"] = {"status": "UNVERIFIED", "detail": f"SymPy result: {out['result']} (a verbal claim cannot be machine-read)."}
        elif op in ("determinant", "evaluate", "simplify", "expand", "factor", "differentiate", "limit", "laplace", "inverse_laplace", "integrate"):
            val = parse_expression(fin)
            if op == "integrate" and not comp_req.get("lower"):
                v = symbol(out["variable"]); ok = is_zero(diff(val, v) - parse_expression(comp_req["expression"]))
            else: ok = is_zero(val - obj)
            res["final"] = {"status": "VERIFIED" if ok else "INCORRECT", "detail": f"SymPy result: {out['result']}"}
    except MathInputError:
        res["final"] = {"status": "UNVERIFIED", "detail": "Could not read the final answer as a math expression."}
    except Exception:
        res["final"] = {"status": "UNVERIFIED", "detail": "The final answer could not be compared."}
    return res
