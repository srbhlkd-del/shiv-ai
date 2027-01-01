import time, pytest
from mathkit.parser import parse_expression, parse_statement, MathInputError
from mathkit.steps import check_steps
from mathkit.engine import compute, verify_solution
from mathkit.sandbox import run_isolated

def st(lines): return [r["status"] for r in check_steps(lines)]

# ---- safe parser ----
@pytest.mark.parametrize("bad,code", [("__import__('os').system('ls')", "invalid_character"), ("os.system(1)", None), ("open('/etc/passwd')", None),
    ("x**999999", "exponent_too_large"), ("2^(3^9)", "exponent_too_large"), ("1/0", "undefined"), ("x/(1-1)", "undefined"), ("sin x", "syntax"), ("import", "unknown_name"),
    ("2 3", "syntax"), ("sqrt(-1)", "domain"), ("a" * 300, "too_long"), ("(" * 40 + "x" + ")" * 40, "too_complex"), ("", "syntax"), ("x;y", "invalid_character"),
    ("lambda: 1", None), ("[1,2]", "invalid_character"), ("sinx", "unknown_name"), ("12345678901234567890", "too_complex"), ("0^(-1)", "undefined"), ("log(0)", "undefined")])
def test_malicious_or_invalid_rejected(bad, code):
    with pytest.raises(MathInputError) as e: parse_expression(bad)
    if code: assert e.value.code == code
def test_valid_forms():
    for t in ["2x+3", "x^2 - 5x + 6", "(x+1)(x-1)", "sin(x)^2 + cos(x)^2", "sqrt(16)", "2^-1", "3.5*x", "1/2x", "ln(e)", "pi*r^2", "2xy", "x²+1", "√(16)", "log(100)", "log(8, 2)"]: parse_expression(t)
def test_log_is_base_10_and_ln_natural(): assert parse_expression("log(100)") == 2 and parse_expression("ln(e)") == 1
def test_statement_rules():
    assert parse_statement("x=1")[0] == "eq"
    with pytest.raises(MathInputError): parse_statement("x=1=2")
def test_excessive_work_is_stopped_by_sandbox():
    t = time.time()
    with pytest.raises(MathInputError) as e: run_isolated(time.sleep, (10,), timeout=0.6)
    assert e.value.code == "timeout" and time.time() - t < 4
def test_sandbox_returns_value_and_errors():
    assert run_isolated(compute, ({"operation": "evaluate", "expression": "2+3"},), 10)["result"] == "5"
    with pytest.raises(MathInputError): run_isolated(compute, ({"operation": "evaluate", "expression": "__import__('os')"},), 10)

# ---- step checking ----
def test_correct_transformations():
    assert st(["2x + 5 = 15", "2x = 10", "x = 5"]) == ["NOT_APPLICABLE", "VERIFIED", "VERIFIED"]
    r = check_steps(["2x + 5 = 15", "2x = 10", "x = 5"]); assert "divided by 2" in r[2]["detected_operation"] and r[1]["detected_operation"]
def test_incorrect_transformation():
    r = check_steps(["2x + 5 = 15", "2x = 20"]); assert r[1]["status"] == "INCORRECT"
def test_lost_solution_is_incorrect(): assert st(["x^2 = 9", "x = 3"])[1] == "INCORRECT"
def test_extra_solution_is_unverified_implication():
    r = check_steps(["x = 3", "x^2 = 9"]); assert r[1]["status"] == "UNVERIFIED" and "implication" in r[1]["detail"]
def test_skipped_steps_flagged():
    r = check_steps(["x^3 = 8", "x = 2"]); assert r[1]["status"] == "VERIFIED" and r[1]["possible_skipped_steps"] is True
def test_expressions():
    assert st(["x+x", "2x"])[1] == "VERIFIED" and st(["x+x", "3x"])[1] == "INCORRECT" and st(["(x+1)^2", "x^2+2x+1"])[1] == "VERIFIED"
def test_domain_note_for_cancelled_factor():
    r = check_steps(["(x^2-1)/(x-1)", "x+1"]); assert r[1]["status"] == "VERIFIED" and "domain" in r[1]["detail"]
def test_multiple_variables():
    assert st(["2x+3y=12", "2x=12-3y", "x=(12-3y)/2"]) == ["NOT_APPLICABLE", "VERIFIED", "VERIFIED"]
    assert st(["2x+3y=12", "2x=12+3y"])[1] == "INCORRECT"
def test_no_solution_and_infinite():
    assert st(["x+1=x+2", "0=1"])[1] == "VERIFIED"
    assert st(["2(x+1)=2x+2", "0=0"])[1] == "VERIFIED"
    assert st(["x+1=x+2", "0=0"])[1] == "INCORRECT"
def test_unreadable_lines_are_unverified_not_crashed():
    r = check_steps(["2x+5=15", "therefore x is five", "x=5"]); assert r[1]["status"] == "UNVERIFIED" and r[2]["status"] == "UNVERIFIED"
def test_malicious_lines_do_not_execute():
    assert st(["x=1", "__import__('os').system('echo pwn')"])[1] == "UNVERIFIED"
def test_changing_variables_is_not_claimed_verified(): assert st(["x^2=4", "u=2"])[1] == "UNVERIFIED"

# ---- engine ----
def test_solve_quadratic():
    o = compute({"operation": "solve", "expression": "x^2-5x+6=0"}); assert o["solutions"] == ["2", "3"] and o["self_check"]["passed"] and o["notes"]
def test_solve_none_and_infinite():
    assert compute({"operation": "solve", "expression": "x+1=x+2"})["solution_kind"] == "none"
    assert compute({"operation": "solve", "expression": "2(x+1)=2x+2"})["solution_kind"] == "infinite"
def test_solve_needs_variable_when_ambiguous():
    with pytest.raises(MathInputError) as e: compute({"operation": "solve", "expression": "x+y=1"}); assert e.value.code == "variable_required"
def test_calculus():
    assert compute({"operation": "differentiate", "expression": "x^3"})["result"] == "3*x^2"
    i = compute({"operation": "integrate", "expression": "2x"}); assert i["result"] == "x^2" and i["self_check"]["passed"]
    assert compute({"operation": "integrate", "expression": "x", "lower": "0", "upper": "2"})["result"] == "2"
    assert compute({"operation": "limit", "expression": "sin(x)/x", "point": "0"})["result"] == "1"
    assert compute({"operation": "limit", "expression": "1/x", "point": "oo"})["result"] == "0"
def test_algebra_ops():
    assert compute({"operation": "factor", "expression": "x^2-1"})["result"] in ("(x - 1)*(x + 1)", "(x + 1)*(x - 1)")
    assert compute({"operation": "expand", "expression": "(x+1)^2"})["result"] == "x^2 + 2*x + 1"
    assert compute({"operation": "simplify", "expression": "x+x"})["result"] == "2*x"
def test_matrices():
    assert compute({"operation": "determinant", "matrix": [["1", "2"], ["3", "4"]]})["result"] == "-2"
    assert compute({"operation": "inverse", "matrix": [["1", "2"], ["3", "4"]]})["self_check"]["passed"]
    with pytest.raises(MathInputError) as e: compute({"operation": "inverse", "matrix": [["1", "2"], ["2", "4"]]}); assert e.value.code == "singular"
    with pytest.raises(MathInputError): compute({"operation": "determinant", "matrix": [["1", "2", "3"], ["1", "2"]]})
def test_laplace_and_ode():
    assert compute({"operation": "laplace", "expression": "t^2"})["result"] == "2/s^3"
    assert compute({"operation": "inverse_laplace", "expression": "1/s^2"})["result"].startswith("t")
    o = compute({"operation": "dsolve", "expression": "y' + 2y = 0"}); assert "C1" in o["result"] and o["self_check"]["passed"] is True
    o = compute({"operation": "dsolve", "expression": "y'' + y = 0"}); assert o["self_check"]["passed"]
def test_numerical_methods():
    n = compute({"operation": "newton", "expression": "x^2-2", "x0": "1"}); assert abs(float(n["numeric"]) - 2 ** 0.5) < 1e-5 and n["table"]
    assert abs(float(compute({"operation": "bisection", "expression": "x^2-2", "a": "0", "b": "2"})["numeric"]) - 2 ** 0.5) < 1e-5
    assert abs(float(compute({"operation": "simpson", "expression": "x^2", "a": "0", "b": "1", "n": "10"})["numeric"]) - 1 / 3) < 1e-9
    assert abs(float(compute({"operation": "trapezoid", "expression": "x", "a": "0", "b": "1", "n": "4"})["numeric"]) - 0.5) < 1e-9
    assert abs(float(compute({"operation": "euler", "expression": "y", "a": "0", "b": "1", "y0": "1", "n": "1000"})["numeric"]) - 2.7169) < 0.01
    with pytest.raises(MathInputError): compute({"operation": "bisection", "expression": "x^2+1", "a": "0", "b": "2"})
    with pytest.raises(MathInputError): compute({"operation": "simpson", "expression": "x", "a": "0", "b": "1", "n": "3"})
def test_undefined_inputs():
    for r in [{"operation": "evaluate", "expression": "1/0"}, {"operation": "evaluate", "expression": "x"}, {"operation": "bogus", "expression": "1"}, {"operation": "solve", "expression": "x^20+x=1"}]:
        with pytest.raises(MathInputError): compute(r)
def test_verify_final_answer():
    req = {"operation": "solve", "expression": "x^2-5x+6=0"}
    assert verify_solution(req, [], "x = 2, x = 3")["final"]["status"] == "VERIFIED"
    assert verify_solution(req, [], "x = 2")["final"]["status"] == "INCORRECT"
    assert verify_solution(req, [], "it is two")["final"]["status"] == "UNVERIFIED"
    assert verify_solution({"operation": "integrate", "expression": "2x"}, [], "x^2 + C")["final"]["status"] == "VERIFIED"
    assert verify_solution(None, ["x=1"], "x=1")["final"]["status"] == "UNVERIFIED"
