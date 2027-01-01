"""Safe math parser. Hand-written recursive descent: NEVER uses eval, exec, sympify or parse_expr.
Only whitelisted operators, numbers, single-letter variables and a fixed set of functions are accepted."""
import re
from sympy import (Rational, Symbol, pi, E, sqrt, exp, log, sin, cos, tan, cot, sec, csc, asin, acos, atan,
                   sinh, cosh, tanh, Abs, Heaviside, zoo, nan, oo, I, count_ops)

MAX_CHARS, MAX_TOKENS, MAX_DEPTH, MAX_EXPONENT, MAX_DIGITS, MAX_OPS = 200, 120, 25, 60, 15, 400

class MathInputError(Exception):
    def __init__(self, code, message):
        super().__init__(message); self.code, self.message = code, message

FUNCS = {"sin": sin, "cos": cos, "tan": tan, "cot": cot, "sec": sec, "csc": csc, "asin": asin, "acos": acos,
         "atan": atan, "arcsin": asin, "arccos": acos, "arctan": atan, "sinh": sinh, "cosh": cosh, "tanh": tanh,
         "sqrt": sqrt, "exp": exp, "ln": log, "log": None, "abs": Abs, "heaviside": Heaviside}
_REPL = {"×": "*", "÷": "/", "−": "-", "–": "-", "·": "*", "²": "^2", "³": "^3", "√": "sqrt", "π": "pi", "’": "'"}
_ALLOWED = re.compile(r"^[0-9A-Za-z+\-*/^().,\s']*$")
_TOKEN = re.compile(r"\s*(?:(\d+\.\d*|\.\d+|\d+)|([A-Za-z]+'*)|(\*\*|[-+*/^(),]))")

def symbol(name):
    if not re.fullmatch(r"[A-Za-z]", name or "") or name == "e":
        raise MathInputError("variable_invalid", "A variable must be one letter (not 'e', which is Euler's number).")
    return Symbol(name, real=True)

def _tokenize(text):
    toks, pos = [], 0
    while pos < len(text):
        if text[pos:].strip() == "":
            break
        m = _TOKEN.match(text, pos)
        if not m:
            raise MathInputError("syntax", "Could not read the expression near: " + text[pos:pos + 8].strip())
        if m.group(1): toks.append(("num", m.group(1)))
        elif m.group(2): toks.append(("name", m.group(2)))
        else: toks.append(("op", "^" if m.group(3) == "**" else m.group(3)))
        pos = m.end()
        if len(toks) > MAX_TOKENS:
            raise MathInputError("too_complex", "Expression is too long.")
    return toks

class _P:
    def __init__(self, toks, extra):
        self.t, self.i, self.d, self.extra = toks, 0, 0, extra or {}
    def peek(self): return self.t[self.i] if self.i < len(self.t) else None
    def take(self):
        p = self.peek(); self.i += 1; return p
    def enter(self):
        self.d += 1
        if self.d > MAX_DEPTH: raise MathInputError("too_complex", "Expression is nested too deeply.")
    def leave(self): self.d -= 1
    def expect(self, v):
        if self.take() != ("op", v): raise MathInputError("syntax", f"Expected '{v}'.")
    def parse(self):
        e = self.expr()
        if self.peek() is not None: raise MathInputError("syntax", f"Unexpected '{self.peek()[1]}'.")
        return e
    def expr(self):
        self.enter(); n = self.term()
        while self.peek() in (("op", "+"), ("op", "-")):
            op = self.take()[1]; r = self.term(); n = n + r if op == "+" else n - r
        self.leave(); return n
    def term(self):
        n = self.unary()
        while True:
            p = self.peek()
            if p == ("op", "*"): self.take(); n = n * self.unary()
            elif p == ("op", "/"):
                self.take(); d = self.unary()
                if d == 0: raise MathInputError("undefined", "Division by zero is undefined.")
                n = n / d
            elif p is not None and (p[0] == "name" or p == ("op", "(")): n = n * self.unary()
            elif p is not None and p[0] == "num": raise MathInputError("syntax", "Unexpected number. Use * between numbers.")
            else: break
        return n
    def unary(self):
        p = self.peek()
        if p in (("op", "-"), ("op", "+")):
            self.take(); self.enter(); r = self.unary(); self.leave()
            return -r if p[1] == "-" else r
        return self.power()
    def power(self):
        b = self.primary()
        if self.peek() == ("op", "^"):
            self.take(); self.enter(); ex = self.unary(); self.leave()
            if not ex.free_symbols:
                try: v = abs(float(ex))
                except Exception: raise MathInputError("undefined", "Invalid exponent.")
                if v > MAX_EXPONENT: raise MathInputError("exponent_too_large", f"Exponents above {MAX_EXPONENT} are not allowed.")
            return b ** ex
        return b
    def primary(self):
        p = self.take()
        if p is None: raise MathInputError("syntax", "The expression ended unexpectedly.")
        k, v = p
        if k == "num":
            digits = v.replace(".", "")
            if len(digits) > MAX_DIGITS: raise MathInputError("too_complex", "Number has too many digits.")
            return Rational(v.rstrip(".") if v.endswith(".") else v)
        if k == "op" and v == "(":
            self.enter(); e = self.expr(); self.leave(); self.expect(")"); return e
        if k == "name": return self.name(v)
        raise MathInputError("syntax", f"Unexpected '{v}'.")
    def name(self, v):
        if v in self.extra: return self.extra[v]
        if "'" in v: raise MathInputError("unknown_name", f"Unknown name '{v}'.")
        low = v.lower()
        if low in FUNCS:
            if self.peek() != ("op", "("): raise MathInputError("syntax", f"Write {low}(...) with brackets.")
            self.take(); self.enter(); a = [self.expr()]
            while self.peek() == ("op", ","): self.take(); a.append(self.expr())
            self.leave(); self.expect(")")
            if low == "log":
                if len(a) == 1: return log(a[0], 10)
                if len(a) == 2: return log(a[0], a[1])
                raise MathInputError("syntax", "log takes one or two arguments.")
            if len(a) != 1: raise MathInputError("syntax", f"{low} takes one argument.")
            return FUNCS[low](a[0])
        if low == "pi": return pi
        if v == "e": return E
        for f in list(FUNCS) + ["pi"]:
            if f in low and low != f:
                raise MathInputError("unknown_name", f"'{v}' is ambiguous. Use brackets, e.g. sin(x), and * for products.")
        if len(v) > 4: raise MathInputError("unknown_name", f"Unknown name '{v}'.")
        out = 1
        for ch in v: out = out * (self.extra[ch] if ch in self.extra else (E if ch == "e" else Symbol(ch, real=True)))
        return out

def _clean(text):
    if not isinstance(text, str): raise MathInputError("syntax", "Expression must be text.")
    if len(text) > MAX_CHARS: raise MathInputError("too_long", f"Keep each expression under {MAX_CHARS} characters.")
    for a, b in _REPL.items(): text = text.replace(a, b)
    if not _ALLOWED.match(text): raise MathInputError("invalid_character", "Only numbers, letters, + - * / ^ ( ) . , are allowed.")
    if not text.strip(): raise MathInputError("syntax", "Expression is empty.")
    return text

def parse_expression(text, extra=None):
    e = _P(_tokenize(_clean(text)), extra).parse()
    if e.has(zoo, nan, oo, -oo): raise MathInputError("undefined", "The expression is undefined (for example division by zero).")
    if e.has(I): raise MathInputError("domain", "This involves non-real numbers. Only real-valued math is supported.")
    if count_ops(e) > MAX_OPS: raise MathInputError("too_complex", "Expression is too complex.")
    return e

def parse_statement(text, extra=None):
    """('eq', L, R) for 'a = b', else ('expr', E)."""
    if not isinstance(text, str): raise MathInputError("syntax", "Expression must be text.")
    n = text.count("=")
    if n == 0: return ("expr", parse_expression(text, extra))
    if n > 1: raise MathInputError("syntax", "Only one '=' is allowed.")
    l, r = text.split("=")
    return ("eq", parse_expression(l, extra), parse_expression(r, extra))
