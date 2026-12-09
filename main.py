"""PHC Smart Assistant (tanpa LLM) - prototipe. Jalankan: uvicorn main:app --port 8000"""
import secrets, uuid
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field
import auth, nlu, queries, search, store
import config
from config import ADMIN_TOKEN, DEMO_ENABLED, OUT, PUBLIC_BASE_URL, ROOT

def load_all():
    auth.load_apps(); search.load(); queries.load()

@asynccontextmanager
async def lifespan(app):
    store.init(); queries.seed(); load_all(); queries.cleanup_files()
    if ADMIN_TOKEN == "admin-demo":
        print("[PERINGATAN] ADMIN_TOKEN masih default. Set env ADMIN_TOKEN sebelum dipakai di jaringan kantor.")
    yield

auth.load_apps()
app = FastAPI(title="PHC Smart Assistant", lifespan=lifespan, docs_url="/docs" if DEMO_ENABLED else None, redoc_url=None)
app.add_middleware(CORSMiddleware, allow_origins=auth.all_origins(), allow_methods=["GET", "POST"],
                   allow_headers=["Authorization", "Content-Type", "traceparent"])

def base(request: Request) -> str:
    return PUBLIC_BASE_URL or str(request.base_url).rstrip("/")

def trace(request: Request) -> str:
    return request.headers.get("traceparent") or uuid.uuid4().hex

class SessionIn(BaseModel):
    app_id: str
    launch_token: str

class ChatIn(BaseModel):
    message: str = Field(max_length=500)
    context: dict | None = None

class ExportIn(BaseModel):
    query_id: str
    params: dict | None = None

class FeedbackIn(BaseModel):
    message_id: str = Field(max_length=40)
    rating: int = Field(ge=-1, le=1)
    comment: str | None = Field(default=None, max_length=300)

@app.post("/v1/sessions")
def create_session(body: SessionIn, request: Request):
    if body.app_id not in auth.APPS:
        raise HTTPException(401, "Aplikasi tidak terdaftar")
    auth.check_origin(body.app_id, request.headers.get("origin"))
    c = auth.verify_launch(body.app_id, body.launch_token)
    user = {"sub": c["sub"], "name": c.get("name"), "roles": c.get("roles", []), "unit": c.get("unit"), "app": body.app_id}
    store.audit(c["sub"], body.app_id, "session", "", "allow", trace(request))
    return {"session_token": auth.issue_session(c, body.app_id), "expires_in": config.SESSION_TTL,
            "user": {"name": user["name"]}, "suggestions": nlu.suggestions(user, body.app_id)}

@app.post("/v1/chat")
def chat(body: ChatIn, request: Request, user: dict = Depends(auth.current_user)):
    auth.rate_limit(user["sub"])
    res = nlu.answer(user, user["app"], body.message, body.context, base(request))
    meta = res.pop("_meta")
    store.audit(user["sub"], user["app"], f"chat:{meta['intent']}", meta["resource"], meta["decision"], trace(request))
    if meta["intent"] == "none":
        store.log_unanswered(user["app"], body.message)
    return res

@app.post("/v1/export")
def export(body: ExportIn, request: Request, user: dict = Depends(auth.current_user)):
    auth.rate_limit(user["sub"])
    q = queries.QUERIES.get(body.query_id)
    if not q:
        raise HTTPException(404, "Query tidak dikenal")
    params = {k: v for k, v in (body.params or {}).items() if k in q.get("params", []) and isinstance(v, str)}
    try:
        blk = nlu.file_block(user, q, params, base(request))
    except queries.Denied as e:
        store.audit(user["sub"], user["app"], "export", q["query_id"], "deny", trace(request))
        raise HTTPException(403, str(e))
    store.audit(user["sub"], user["app"], "export", f"{q['query_id']} ({blk['rows']} baris)", "allow", trace(request))
    return {"block": blk}

@app.get("/v1/files/{fid}")
def download(fid: str, t: str):
    c = auth.read_file_token(t, fid)
    path = OUT / f"{fid}.xlsx"
    if not fid.isalnum() or not path.exists():
        raise HTTPException(404, "File tidak ditemukan atau sudah dihapus")
    return FileResponse(path, filename=c["name"], headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"},
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

@app.post("/v1/feedback")
def feedback(body: FeedbackIn, user: dict = Depends(auth.current_user)):
    store.add_feedback(user["sub"], user["app"], body.message_id, body.rating, body.comment)
    return {"ok": True}

# ---------- Admin ----------
def admin_guard(x_admin_token: str | None = Header(default=None)):
    if not x_admin_token or not secrets.compare_digest(x_admin_token, ADMIN_TOKEN):
        raise HTTPException(401, "Token admin salah")

@app.get("/admin", response_class=HTMLResponse)
def admin_page():
    return (ROOT / "static" / "admin.html").read_text(encoding="utf-8")

@app.get("/v1/admin/summary", dependencies=[Depends(admin_guard)])
def admin_summary():
    return {**store.summary(),
            "apps": [{"app_id": a, "name": auth.APPS[a]["name"] if a in auth.APPS else a, "menus": len(d["menus"])} for a, d in search.MENUS.items()],
            "sop": [{"doc_no": d["doc_no"], "rev": d["rev"], "title": d["title"], "roles": sorted(d["roles"]) if d["roles"] else "semua"} for d in search.DOCS.values()],
            "queries": [{"id": q["query_id"], "title": q["title"], "roles": q["roles"]} for q in queries.QUERIES.values()]}

@app.post("/v1/admin/reload", dependencies=[Depends(admin_guard)])
def admin_reload():
    load_all()
    store.audit("admin", "-", "admin:reload")
    return {"ok": True, "menus": list(search.MENUS), "sop_docs": len(search.DOCS)}

@app.get("/widget/v1/loader.js")
def loader():
    return FileResponse(ROOT.parent / "widget" / "loader.js", media_type="application/javascript",
                        headers={"Cache-Control": "public, max-age=300"})

if DEMO_ENABLED:
    import demo_host
    app.include_router(demo_host.router)
