import logging, mimetypes, re
from flask import Blueprint, g, request
from auth import require_auth
from ai.prompts import build_system, data_block, JSON_QUIZ
from documents.chunking import chunk_units
from documents.extract import extract
from documents.rag import build_sources, context_text, verify_citations, public_sources, tsquery_from, grounded_system
from documents.security import validate_upload, scan_clamav
from errors import ApiError, ok, NotFoundError, DatabaseError
from quizkit import parse_model_json
from services import svc
from validation import parse_json, DocAsk, DocGen, DocCompare, uuid_arg, int_arg
from routes.helpers import *
log = logging.getLogger("shiv")
NOT_FOUND_TEXT = "I could not find this in the document."

def load_ready(user, did):
    try: d = svc().repo.get_document(user["id"], uuid_arg(did))
    except NotFoundError: raise not_found("Document")
    if d["status"] != "ready": raise ApiError("document_not_ready", "This document is not ready (it failed or is still processing).", 409)
    return d

def retrieve(user, question, doc_ids, k=8):
    s = svc(); emb = s.embedder; vec = None
    docs = [load_ready(user, d) for d in doc_ids]
    if emb.available() and any(d.get("embedding_model") == emb.model for d in docs):
        v = emb.embed([question]); vec = v[0] if v else None
    return s.repo.match_chunks(user["id"], vec, tsquery_from(question), [d["id"] for d in docs], k, emb.model)

def sample_chunks(chunks, budget):
    total = sum(len(c["content"]) for c in chunks)
    if total <= budget: return chunks, {"used_chunks": len(chunks), "total_chunks": len(chunks), "complete": True}
    step = len(chunks) / max(1, int(len(chunks) * budget / total)); out, i, used = [], 0.0, 0
    while int(i) < len(chunks) and used < budget:
        c = chunks[int(i)]; out.append(c); used += len(c["content"]); i += step
    return out, {"used_chunks": len(out), "total_chunks": len(chunks), "complete": False}

def sample_material(user, doc, budget):
    ch, _ = sample_chunks(svc().repo.get_chunks(user["id"], doc["id"]), budget)
    return "\n\n".join(c["content"] for c in ch)

def _rows(doc, chunks): return [{"chunk_id": c["id"], "document_id": doc["id"], "document_name": doc["name"], "page": c.get("page"), "section": c.get("section"), "kind": c.get("kind", "text"), "content": c["content"], "score": 1} for c in chunks]
def _pub(d): return {k: v for k, v in d.items() if k not in ("storage_path", "user_id")}

def process_upload(user, filename, data, title):
    s, repo, emb = svc().settings, svc().repo, svc().embedder; uid = user["id"]; ensure_available(user)
    lim = entitlements(user)["limits"]
    import dataclasses
    name, ext = validate_upload(filename, data, dataclasses.replace(s, doc_max_bytes=lim["max_file_bytes"]))
    cap = min(lim["max_documents"], s.doc_max_per_user)
    if repo.count_documents(uid) >= cap: raise ApiError("document_limit", f"Your plan allows {cap} documents. Delete some" + (" or upgrade your plan." if entitlements(user)["plan_id"] == "free" else "."), 409)
    scan = scan_clamav(data, s.clamav_host, s.clamav_port)
    ex = extract(ext, data, s); chunks = chunk_units(ex.units)
    vecs = emb.embed([c["content"] for c in chunks]) if emb.available() else None
    warnings = list(ex.warnings)
    if emb.available() and not vecs: warnings.append("Semantic search was unavailable; this document uses keyword search only.")
    if not emb.available(): warnings.append("No embedding provider configured; keyword search only.")
    doc = repo.create_document(uid, {"name": (title or name)[:200], "ext": ext, "size_bytes": len(data), "pages": ex.pages, "status": "processing", "embedding_model": emb.model if vecs else None,
                                     "meta": {"warnings": warnings, "virus_scan": scan, "semantic_search": bool(vecs), "units": len(ex.units)}})
    try:
        repo.insert_chunks(uid, doc["id"], [{**c, **({"embedding": vecs[i]} if vecs else {})} for i, c in enumerate(chunks)])
        path = None
        if s.doc_store_originals:
            p = f"{uid}/{doc['id']}/" + re.sub(r"[^A-Za-z0-9._-]", "_", name)
            try: repo.upload_original(p, data, mimetypes.guess_type(name)[0] or "application/octet-stream"); path = p
            except DatabaseError: warnings.append("The original file could not be stored; the extracted text is available.")
        repo.update_document(uid, doc["id"], {"status": "ready", "chunk_count": len(chunks), "storage_path": path, "meta": {**doc["meta"], "warnings": warnings}})
    except Exception:
        try: repo.delete_document(uid, doc["id"])
        except Exception: log.error("cleanup of failed document failed")
        raise ApiError("processing_failed", "The document could not be processed. Please try again.", 503)
    return {**doc, "status": "ready", "chunk_count": len(chunks), "meta": {**doc["meta"], "warnings": warnings}}

def create(limiter, s):
    bp = Blueprint("docs", __name__, url_prefix="/v1/documents")
    ai_limit = limiter.limit(s.rate_limit_ai)

    @bp.post("")
    @limiter.limit(s.rate_limit_upload)
    @require_auth
    def upload():
        f = request.files.get("file")
        if f is None: raise ApiError("file_required", "Upload a file in the 'file' field.", 400)
        data = f.read(s.doc_max_bytes + 1)
        title = (request.form.get("title") or "").strip()[:200] or None
        return ok(_pub(process_upload(g.auth_user, f.filename, data, title)), 201)

    @bp.get("")
    @require_auth
    def list_docs():
        rows, more = svc().repo.list_documents(g.auth_user["id"], (lim := int_arg("limit", 20, 1, 50)), (off := int_arg("offset", 0, 0, 100000)))
        return ok({"documents": rows}, pagination={"limit": lim, "offset": off, "has_more": more})

    @bp.get("/search")
    @require_auth
    def search():
        q = (request.args.get("q") or "").strip()
        if not q or len(q) > 300: raise ApiError("validation_error", "q is required (max 300 characters).", 422)
        ids = [uuid_arg(x) for x in (request.args.get("doc_ids") or "").split(",") if x]
        if not ids or len(ids) > 5: raise ApiError("validation_error", "doc_ids: 1-5 comma-separated document ids.", 422)
        rows = retrieve(g.auth_user, q, ids, 10)
        return ok({"results": [{"document_id": r["document_id"], "document_name": r["document_name"], "page": r["page"], "section": r["section"], "kind": r["kind"], "snippet": r["content"][:400], "score": round(float(r["score"]), 3)} for r in rows]})

    @bp.get("/<did>")
    @require_auth
    def get_doc(did):
        try: return ok(_pub(svc().repo.get_document(g.auth_user["id"], uuid_arg(did))))
        except NotFoundError: raise not_found("Document")

    @bp.delete("/<did>")
    @require_auth
    def delete_doc(did):
        try: path = svc().repo.delete_document(g.auth_user["id"], uuid_arg(did))
        except NotFoundError: raise not_found("Document")
        try: svc().repo.delete_originals([path])
        except Exception: log.error("stored original could not be removed")
        return ok({"deleted": True})

    @bp.get("/<did>/tables")
    @require_auth
    def tables(did):
        d = load_ready(g.auth_user, did)
        t = [c for c in svc().repo.get_chunks(g.auth_user["id"], d["id"]) if c.get("kind") == "table"][:100]
        return ok({"tables": [{"page": c["page"], "section": c["section"], "markdown": c["content"]} for c in t]})

    @bp.post("/ask")
    @ai_limit
    @require_auth
    def ask():
        b, user = parse_json(DocAsk), g.auth_user
        check_daily_limit(user); mode, style, lang = prefs(b, user)
        rows = retrieve(user, b.question, b.doc_ids, 8)
        if not rows:
            cid = save(user, "document", b.conversation_id, title_of(b.question), b.question, NOT_FOUND_TEXT, None, {"grounded": False})
            return ok({"answer": NOT_FOUND_TEXT, "grounded": False, "sources": [], "conversation_id": cid, "note": "No matching passages were found, so the AI was not asked."})
        sources = build_sources(rows)
        text = data_block("Numbered sources", context_text(sources)) + "\n\n" + data_block("Question", b.question)
        res = ai_call(build_system("document", mode, style, lang, extra=grounded_system()), history(user, b.conversation_id) + [{"role": "user", "content": text}])
        answer, used = verify_citations(res.text, len(sources))
        grounded = bool(used) or NOT_FOUND_TEXT in answer
        cid = save(user, "document", b.conversation_id, title_of(b.question), b.question, answer, res, {"grounded": grounded, "sources": used})
        return ok({"answer": answer, "grounded": grounded, "sources": public_sources(sources, used), "conversation_id": cid, "usage": usage(res),
                   "note": None if grounded else "The answer has no valid citations. Treat it with caution."})

    @bp.post("/<did>/generate")
    @ai_limit
    @require_auth
    def generate(did):
        b, user = parse_json(DocGen), g.auth_user
        doc = load_ready(user, did); check_daily_limit(user); mode, style, lang = prefs(b, user)
        if b.page_from and b.page_to and b.page_from > b.page_to: raise ApiError("validation_error", "page_from must be <= page_to.", 422)
        chunks = svc().repo.get_chunks(user["id"], doc["id"], b.page_from, b.page_to)
        if b.section: chunks = [c for c in chunks if b.section.lower() in (c.get("section") or "").lower() or b.section.lower() in c["content"].lower()]
        if not chunks: raise ApiError("no_content", "No content found for that page range or section.", 422)
        picked, cov = sample_chunks(chunks, 14000); sources = build_sources(_rows(doc, picked), 14000)
        mat = data_block("Numbered sources", context_text(sources))
        if b.kind in ("mcq", "quiz", "flashcards"):
            from routes.quiz_routes import make_quiz
            if b.kind == "flashcards":
                res = ai_call(build_system("document", mode, style, lang, extra='Reply with ONLY JSON: {"title": str, "cards": [{"front": str, "back": str, "topic": str}]}. Use only the sources.'),
                              [{"role": "user", "content": f"Create {b.count} flashcards.\n\n{mat}"}], json_mode=True)
                obj = parse_model_json(res.text) or {}
                cards = [{"front": str(c["front"])[:400], "back": str(c["back"])[:800], "topic": str(c.get("topic") or "General")[:80]} for c in obj.get("cards", []) if isinstance(c, dict) and c.get("front") and c.get("back")][:b.count] if isinstance(obj.get("cards"), list) else []
                if not cards: raise ApiError("ai_bad_output", "The AI did not return usable flashcards. Please try again.", 502)
                try: svc().repo.log_usage(user["id"], "document", res.total_tokens)
                except Exception: log.error("usage logging failed")
                return ok({"kind": "flashcards", "title": str(obj.get("title") or doc["name"])[:120], "cards": cards, "coverage": cov, "usage": usage(res)})
            return ok({**make_quiz(user, None, "\n\n".join(c["content"] for c in picked), f"document:{doc['name']}", "mcq", b.count, "medium", lang), "kind": b.kind, "coverage": cov}, 201)
        task = {"summary": "Write a faithful summary of the sources with the main points. Cite sources.", "notes": "Write clear study notes with headings, key terms and formulas. Cite sources.",
                "key_points": "List the key points as short bullets. Cite sources.", "explain_section": "Explain the sources in simple words, define difficult terms, and give a small example. Cite sources."}[b.kind]
        res = ai_call(build_system("document", mode, style, lang, extra=grounded_system(task)), [{"role": "user", "content": mat}])
        answer, used = verify_citations(res.text, len(sources))
        cid = save(user, "document", None, f"{b.kind}: {doc['name']}"[:60], f"{b.kind} of {doc['name']}", answer, res, {"kind": b.kind, "coverage": cov})
        note = None if cov["complete"] else f"Based on {cov['used_chunks']} of {cov['total_chunks']} sections (sampled evenly). Use page_from/page_to to focus on a part."
        return ok({"kind": b.kind, "answer": answer, "grounded": bool(used), "sources": public_sources(sources, used), "coverage": cov, "note": note, "conversation_id": cid, "usage": usage(res)})

    @bp.post("/compare")
    @ai_limit
    @require_auth
    def compare():
        b, user = parse_json(DocCompare), g.auth_user
        docs = [load_ready(user, d) for d in b.doc_ids]; check_daily_limit(user); mode, style, lang = prefs(b, user)
        aspect = b.aspect or "main topics, key claims and conclusions"; rows = []
        for d in docs: rows += retrieve(user, aspect, [d["id"]], 5)
        if not rows: return ok({"answer": NOT_FOUND_TEXT, "grounded": False, "sources": []})
        sources = build_sources(rows, 12000)
        text = data_block("Numbered sources", context_text(sources)) + f"\n\nCompare the documents on: {aspect}. Give a short table, similarities, differences. Cite sources; say when one document has nothing on a point."
        res = ai_call(build_system("document", mode, style, lang, extra=grounded_system()), [{"role": "user", "content": text}])
        answer, used = verify_citations(res.text, len(sources))
        cid = save(user, "document", None, "Compare: " + ", ".join(d["name"] for d in docs)[:50], f"Compare on: {aspect}", answer, res, {"docs": [d["id"] for d in docs]})
        return ok({"answer": answer, "grounded": bool(used), "sources": public_sources(sources, used), "conversation_id": cid, "usage": usage(res)})
    return bp
