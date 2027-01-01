from errors import ApiError
from services import svc
from .parser import MathInputError
from .sandbox import run_isolated

def run_math(fn, *args):
    s = svc().settings
    try: return run_isolated(fn, args, s.math_timeout, s.math_isolation)
    except MathInputError as e: raise ApiError("math_" + e.code, e.message, 422)
