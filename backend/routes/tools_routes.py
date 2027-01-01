import re
from flask import Blueprint, g
from auth import require_auth
from ai import prompts as P
from ai.prompts import build_system, data_block
from constants import CODING_TASKS, STUDY_TASKS, WRITING_TASKS, RESEARCH_TASKS
from errors import ApiError
from quizkit import weak_from_attempts
from services import svc
from validation import parse_json, Tool
from documents.rag import build_sources, context_text, verify_citations, public_sources, tsquery_from, grounded_system
from routes.helpers import *

bp = Blueprint("tools", __name__, url_prefix="/v1/tools")
TOOLS = {"coding": (CODING_TASKS, P.CODING, P.CODING_RULES), "study": (STUDY_TASKS, P.STUDY, ""), "writing": (WRITING_TASKS, P.WRITING, P.WRITING_RULES), "research": (RESEARCH_TASKS, P.RESEARCH, P.RESEARCH_RULES)}

@bp.post("/<tool>")
@require_auth
@idempotent("tools")
def run_tool(tool):
    if tool not in TOOLS: raise not_found("Tool")
    b, user = parse_json(Tool), g.auth_user
    tasks, instr, rules = TOOLS[tool]
    if b.task not in tasks: raise ApiError("validation_error", "Unknown task for this tool.", 422, details=[{"field": "task", "message": "one of: " + ", ".join(tasks)}])
    if b.programming_language and not re.fullmatch(r"[A-Za-z0-9+#.\- ]{1,30}", b.programming_language): raise ApiError("validation_error", "Invalid programming_language.", 422)
    if b.doc_ids and tool != "research": raise ApiError("validation_error", "doc_ids is only supported for research.", 422)
    check_daily_limit(user); mode, style, lang = prefs(b, user)
    text = b.message
    if b.code: text += "\n\n" + data_block(f"Code ({b.programming_language or 'language not stated'})", b.code)
    extra = instr[b.task] + " " + rules; sources = []
    if tool == "study" and b.task == "weak_topics":
        weak = weak_from_attempts(svc().repo.list_attempts(user["id"], 20))
        text += "\n\nQuiz results computed by the system (reliable):\n" + (str(weak) if weak else "No quiz attempts yet.")
    if tool == "research" and b.doc_ids:
        from routes.doc_routes import retrieve, load_ready
        for d in b.doc_ids: load_ready(user, d)
        sources = build_sources(retrieve(user, b.message, b.doc_ids, 8))
        if sources: text += "\n\n" + data_block("Numbered sources", context_text(sources)); extra += " " + grounded_system()
    res = ai_call(build_system(tool, mode, style, lang, b.second_language, b.voice, extra), history(user, b.conversation_id) + [{"role": "user", "content": text}])
    answer, used = verify_citations(res.text, len(sources)) if sources else (res.text, [])
    cid = save(user, tool, b.conversation_id, title_of(b.message), b.message + (f"\n\n[code attached, {len(b.code)} chars]" if b.code else ""), answer, res, {"task": b.task})
    out = {"answer": answer, "conversation_id": cid, "task": b.task, "usage": usage(res)}
    if tool == "coding": out["notice"] = "SHIV AI does not run code. Test it yourself before using it."
    if tool == "research": out["verified_sources"] = public_sources(sources, used) if sources else []; out["notice"] = "Only sources listed in verified_sources come from your documents. Everything else is unverified AI text." if sources else "AI-generated overview. No sources were used, so nothing here is verified."
    return out
