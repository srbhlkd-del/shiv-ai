"""Run math jobs in a separate process with CPU/memory/time limits so a hard expression cannot hang the server."""
import os, queue, time, multiprocessing as mp
from .parser import MathInputError
try:
    import resource
except ImportError:  # Windows
    resource = None

def _child(fn, args, q, mem_mb, cpu_s):
    try:
        if resource:
            resource.setrlimit(resource.RLIMIT_AS, (mem_mb * 1024 * 1024, mem_mb * 1024 * 1024))
            resource.setrlimit(resource.RLIMIT_CPU, (cpu_s, cpu_s + 1))
        res = ("ok", fn(*args))
    except MathInputError as e: res = ("math", e.code, e.message)
    except MemoryError: res = ("math", "too_complex", "This needed too much memory.")
    except BaseException as e: res = ("err", type(e).__name__)
    try: q.put(res)
    except Exception: pass

_CTX = None
def _ctx():
    # forkserver: children are forked from a clean single-threaded server that already imported sympy (fast, no fork-in-threads risk)
    global _CTX
    if _CTX is None:
        try:
            _CTX = mp.get_context("forkserver"); _CTX.set_forkserver_preload(["sympy", "mathkit.engine"])
        except ValueError:
            _CTX = mp.get_context("spawn")
    return _CTX

def run_isolated(fn, args=(), timeout=8.0, mode="process", mem_mb=1536):
    if mode == "inline":
        return fn(*args)
    ctx = _ctx()
    q = ctx.Queue(maxsize=1)
    p = ctx.Process(target=_child, args=(fn, args, q, mem_mb, int(timeout) + 2), daemon=True)
    p.start()
    deadline, res = time.monotonic() + timeout, None
    while time.monotonic() < deadline:
        try: res = q.get(timeout=0.05); break
        except queue.Empty:
            if not p.is_alive():
                try: res = q.get(timeout=0.2)
                except queue.Empty: pass
                break
    if p.is_alive(): p.kill()
    p.join(1)
    if res is None: raise MathInputError("timeout", "This took too long to compute. Try a simpler problem.")
    if res[0] == "ok": return res[1]
    if res[0] == "math": raise MathInputError(res[1], res[2])
    raise MathInputError("internal", "The math engine could not process this.")
