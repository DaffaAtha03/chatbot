"""APLIKASI HOST DEMO. Mensimulasikan 3 web internal + endpoint launch-token (Jalur B).
Di aplikasi sungguhan, yang perlu ditambah hanya: 1 baris <script> + 1 endpoint launch-token (~20 baris)."""
import html, time, uuid
from urllib.parse import quote
import jwt
from fastapi import APIRouter, Cookie, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
import auth, search

router = APIRouter(prefix="/demo")
USERS = {
    "budi": {"sub": "budi@phc.local", "name": "Budi Santoso", "title": "Staf Pengadaan", "roles": ["PROC_USER", "INV_USER"], "unit": "Plant A"},
    "sari": {"sub": "sari@phc.local", "name": "Sari Wulandari", "title": "Manajer Pengadaan", "roles": ["PROC_USER", "PROC_MGR", "INV_USER"], "unit": "Plant B"},
    "andi": {"sub": "andi@phc.local", "name": "Andi Pratama", "title": "Admin Inventori", "roles": ["INV_USER", "INV_ADMIN"], "unit": "Plant A"},
}
SLUG = {"procurement": "smart-procurement", "inventory": "smart-inventory", "invoice": "smart-invoice"}
CSS = """*{box-sizing:border-box}body{margin:0;font:14px/1.5 "Segoe UI",system-ui,sans-serif;color:#1d2733;background:#eef1f5}
header{background:#1e2a38;color:#fff;display:flex;align-items:center;gap:18px;padding:0 20px;height:52px}
header b{font-size:15px}header nav{display:flex;gap:4px;flex:1}header nav a{color:#b9c5d3;text-decoration:none;padding:6px 12px;border-radius:4px}
header nav a.on{background:#33465c;color:#fff}header .me{font-size:13px;color:#b9c5d3}header .me a{color:#fff;margin-left:10px}
.wrap{display:flex;min-height:calc(100vh - 52px)}aside{width:230px;background:#fff;border-right:1px solid #d9dfe7;padding:14px 0}
aside a{display:block;padding:8px 20px;color:#34465a;text-decoration:none}aside a.on{background:#e6eef7;color:#0b4f8a;font-weight:600}aside small{display:block;padding:6px 20px;color:#8896a6}
main{flex:1;padding:24px 32px}h1{font-size:20px;margin:0 0 4px}.crumb{color:#738397;margin-bottom:18px}
.card{background:#fff;border:1px solid #d9dfe7;border-radius:6px;padding:18px;margin-bottom:16px}
.ph{height:12px;background:#e8ecf1;border-radius:3px;margin:10px 0}.ph.s{width:60%}.ph.m{width:80%}
.users{display:flex;gap:14px;flex-wrap:wrap}.users a{flex:1;min-width:210px;text-decoration:none;color:inherit;background:#fff;border:1px solid #d9dfe7;border-radius:6px;padding:16px}
.users a:hover{border-color:#0b5cad}.users b{display:block;font-size:15px}.users span{color:#738397;font-size:13px}code{background:#e8ecf1;padding:1px 5px;border-radius:3px}"""

def _user(demo_user):
    u = USERS.get(demo_user or "")
    if not u:
        raise HTTPException(401, "Belum login (demo)")
    return u

@router.get("", response_class=HTMLResponse)
def home():
    cards = "".join(f'<a href="/demo/login?user={k}"><b>{html.escape(u["name"])}</b><span>{html.escape(u["title"])} &middot; {html.escape(u["unit"])}</span>'
                    f'<br><span>Role: {html.escape(", ".join(u["roles"]))}</span></a>' for k, u in USERS.items())
    return f"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Demo aplikasi host</title><style>{CSS}</style>
<header><b>PHC Portal (demo)</b></header><main style="max-width:860px;margin:0 auto"><h1>Pilih pengguna demo</h1>
<p class=crumb>Ini aplikasi host tiruan. Login-nya hanya simulasi; di aplikasi nyata sesi login yang sudah ada dipakai.</p><div class=users>{cards}</div>
<div class=card style="margin-top:20px"><b>Coba tanyakan ke asisten</b><div class=ph></div>
<ul><li><code>stok barang</code>, <code>approve po</code> (hanya muncul untuk Manajer)</li><li><code>prosedur penerimaan barang</code>, <code>batas persetujuan po</code></li>
<li><code>po open</code> (Budi: hanya Plant A, Sari: semua unit), lalu klik Unduh Excel</li><li><code>stok menipis</code>, <code>po open per supplier</code></li></ul></div></main>"""

@router.get("/login")
def login(user: str):
    if user not in USERS:
        raise HTTPException(404)
    r = RedirectResponse("/demo/procurement", status_code=302)
    r.set_cookie("demo_user", user, httponly=True, samesite="lax")
    return r

@router.get("/logout")
def logout():
    r = RedirectResponse("/demo", status_code=302)
    r.delete_cookie("demo_user")
    return r

@router.get("/launch-token")
def launch_token(app: str, demo_user: str | None = Cookie(default=None)):
    """Contoh endpoint di BACKEND host app: tanda tangani identitas user yang sedang login (berlaku 60 detik)."""
    u = _user(demo_user)
    a = auth.APPS.get(app)
    if not a:
        raise HTTPException(404, "app tidak dikenal")
    now = int(time.time())
    tok = jwt.encode({"sub": u["sub"], "name": u["name"], "roles": u["roles"], "unit": u["unit"], "app": app,
                      "nonce": uuid.uuid4().hex, "iat": now, "exp": now + 60}, a["secret"], algorithm=a["alg"])
    return JSONResponse({"launch_token": tok}, headers={"Cache-Control": "no-store"})

@router.get("/sop/{filename}", response_class=HTMLResponse)
def sop_view(filename: str):
    d = next((x for x in search.DOCS.values() if x["file"] == filename), None)
    if not d:
        raise HTTPException(404)
    from config import DATA
    body = (DATA / "sop" / filename).read_text(encoding="utf-8", errors="ignore") if filename.endswith((".md", ".txt")) else "(PDF: buka dari SharePoint)"
    return f"<!doctype html><meta charset=utf-8><title>{html.escape(d['doc_no'])}</title><style>{CSS}</style><main style='max-width:760px;margin:0 auto'><div class=card><pre style='white-space:pre-wrap;font:inherit'>{html.escape(body)}</pre></div></main>"

@router.get("/{slug}", response_class=HTMLResponse)
@router.get("/{slug}/{path:path}", response_class=HTMLResponse)
def page(slug: str, request: Request, path: str = "", demo_user: str | None = Cookie(default=None)):
    app_id = SLUG.get(slug)
    if not app_id:
        raise HTTPException(404)
    u = USERS.get(demo_user or "")
    if not u:
        return RedirectResponse("/demo", status_code=302)
    menus = search.MENUS[app_id]["menus"]
    here = "/" + path if path else ""
    cur = next((m for m in menus if m["path"] == here), None)
    title, crumb = (cur["title"], cur["breadcrumb"]) if cur else (search.MENUS[app_id].get("title", dict(zip(SLUG.values(), ["Smart Procurement", "Smart Inventory", "Smart Invoice"]))[app_id]), "Beranda")
    nav = "".join(f'<a class="{"on" if s == slug else ""}" href="/demo/{s}">{html.escape(n)}</a>' for s, n in
                  [("procurement", "Procurement"), ("inventory", "Inventory"), ("invoice", "Invoice")])
    side = "".join(f'<a class="{"on" if m is cur else ""}" href="/demo/{slug}{html.escape(m["path"])}">{html.escape(m["title"])}</a>'
                   for m in menus if not m.get("required_role") or m["required_role"] in u["roles"])
    script = f'<script src="/widget/v1/loader.js" data-app-id="{app_id}" data-launch-url="/demo/launch-token?app={quote(app_id)}" async></script>'
    return f"""<!doctype html><html lang=id><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>{html.escape(title)} - demo</title><style>{CSS}</style>
<header><b>PHC Portal</b><nav>{nav}</nav><span class=me>{html.escape(u["name"])} &middot; {html.escape(u["title"])}<a href="/demo/logout">Keluar</a></span></header>
<div class=wrap><aside><small>Menu</small>{side}</aside><main><h1>{html.escape(title)}</h1><div class=crumb>{html.escape(crumb)}</div>
<div class=card><b>Halaman contoh</b><p style="color:#738397;margin:4px 0 0">Di sistem nyata, ini halaman aplikasi yang sudah ada dan tidak diubah. Hanya ada satu baris script asisten di layout.</p>
<div class=ph></div><div class="ph m"></div><div class="ph s"></div></div></main></div>
{script}</html>"""
