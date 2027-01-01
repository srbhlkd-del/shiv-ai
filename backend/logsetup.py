import json, logging, contextvars, time
request_id_var = contextvars.ContextVar("request_id", default="-")

class JsonFormatter(logging.Formatter):
    def format(self, r):
        d = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(r.created)), "level": r.levelname, "logger": r.name,
             "msg": r.getMessage(), "request_id": request_id_var.get()}
        d.update(getattr(r, "fields", {}))
        if r.exc_info: d["exc"] = r.exc_info[0].__name__   # class only: never log message text (may hold secrets)
        return json.dumps(d, default=str)

def configure_logging(level="INFO"):
    root = logging.getLogger("shiv")
    root.handlers.clear(); h = logging.StreamHandler(); h.setFormatter(JsonFormatter()); root.addHandler(h)
    root.setLevel(level); root.propagate = False

def log_event(logger, event, level=logging.INFO, **fields):
    logger.log(level, event, extra={"fields": fields})
