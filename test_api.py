import time, uuid, jwt
from openpyxl import load_workbook
from conftest import login, ask
import auth, queries
from config import OUT

def blocks(r, t): return [b for b in r["blocks"] if b["type"] == t]

# ---------- Auth ----------
def test_session_requires_valid_launch_token(client):
    r = client.post("/v1/sessions", json={"app_id": "smart-procurement", "launch_token": "x.y.z"})
    assert r.status_code == 401

def test_launch_token_cannot_be_replayed(client):
    from fastapi.testclient import TestClient; import main
    c = TestClient(main.app); c.cookies.set("demo_user", "budi")
    lt = c.get("/demo/launch-token?app=smart-procurement").json()["launch_token"]
    assert client.post("/v1/sessions", json={"app_id": "smart-procurement", "launch_token": lt}).status_code == 200
    assert client.post("/v1/sessions", json={"app_id": "smart-procurement", "launch_token": lt}).status_code == 401

def test_launch_token_wrong_app_expired_or_forged(client):
    a = auth.APPS["smart-procurement"]; now = int(time.time())
    base = {"sub": "x@y", "roles": ["PROC_MGR"], "app": "smart-procurement", "nonce": uuid.uuid4().hex, "iat": now, "exp": now + 60}
    def post(tok, app="smart-procurement"): return client.post("/v1/sessions", json={"app_id": app, "launch_token": tok}).status_code
    assert post(jwt.encode({**base, "nonce": uuid.uuid4().hex, "iat": now - 300, "exp": now - 200}, a["secret"], "HS256")) == 401   # kedaluwarsa
    assert post(jwt.encode({**base, "nonce": uuid.uuid4().hex}, "secret-palsu", "HS256")) == 401                                     # dipalsukan
    assert post(jwt.encode({**base, "nonce": uuid.uuid4().hex}, a["secret"], "HS256"), "smart-inventory") == 401                     # app tidak cocok
    assert post(jwt.encode({**base, "nonce": uuid.uuid4().hex, "exp": now + 3600}, a["secret"], "HS256")) == 401                     # umur terlalu panjang

def test_origin_not_registered_is_rejected(client):
    from fastapi.testclient import TestClient; import main
    c = TestClient(main.app); c.cookies.set("demo_user", "budi")
    lt = c.get("/demo/launch-token?app=smart-procurement").json()["launch_token"]
    r = client.post("/v1/sessions", json={"app_id": "smart-procurement", "launch_token": lt}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403

def test_chat_requires_session(client):
    assert client.post("/v1/chat", json={"message": "halo"}).status_code == 401
    assert client.post("/v1/chat", json={"message": "halo"}, headers={"Authorization": "Bearer abc"}).status_code == 401

# ---------- Menu & SOP ----------
def test_menu_search_and_cross_app(client):
    h = login(client, "budi")
    r = ask(client, h, "stok barang")
    m = blocks(r, "menu")
    assert m[0]["title"] == "Stok Barang" and m[0]["app"] == "smart-inventory" and m[0]["url"].endswith("/demo/inventory/stock")
    assert m[0]["url"].startswith("http")

def test_restricted_menu_hidden_for_user_visible_for_manager(client):
    budi, sari = login(client, "budi"), login(client, "sari")
    r = ask(client, budi, "approve po")
    assert not [b for b in blocks(r, "menu") if b["title"] == "Approval PO"]
    assert "tidak tersedia" in r["reply"]  # beri tahu tanpa membuka isi menu
    assert any(b["title"] == "Approval PO" for b in blocks(ask(client, sari, "approve po"), "menu"))

def test_sop_has_citation_and_synonyms(client):
    h = login(client, "budi")
    s = blocks(ask(client, h, "prosedur penerimaan barang"), "sop")
    assert s and s[0]["doc_no"] == "SOP-QA-014" and s[0]["rev"] == "03" and s[0]["page"] >= 1 and "[[" in s[0]["snippet"]
    s2 = blocks(ask(client, h, "batas persetujuan po"), "sop")
    assert s2 and s2[0]["doc_no"] == "SOP-PRC-007"

def test_sop_security_trimming(client):
    budi, andi = login(client, "budi"), login(client, "andi", "smart-inventory")
    assert not [b for b in blocks(ask(client, budi, "sop stock opname"), "sop") if b["doc_no"] == "SOP-INV-021"]
    assert any(b["doc_no"] == "SOP-INV-021" for b in blocks(ask(client, andi, "sop stock opname"), "sop"))

def test_unanswered_is_logged_and_masked(client):
    h = login(client, "budi")
    r = ask(client, h, "zzqx kuantum 12345678")
    assert r["blocks"] == [] and r["suggestions"]
    d = client.get("/v1/admin/summary", headers={"X-Admin-Token": "test-admin"}).json()
    assert any("kuantum" in u["text"] and "12345678" not in u["text"] for u in d["unanswered"])

# ---------- Data & scope ----------
def test_data_scope_injected_by_system(client):
    budi, sari = login(client, "budi"), login(client, "sari")
    tb = blocks(ask(client, budi, "po open"), "table")[0]
    assert "Plant A" in tb["scope"] and tb["hidden_cols"] == 2   # kolom unit tidak ditampilkan di pratinjau
    ts = blocks(ask(client, sari, "po open"), "table")[0]
    assert ts["total"] > tb["total"] and "semua unit" in ts["scope"]

def test_scope_cannot_be_overridden_via_params(client):
    budi = login(client, "budi")
    r = client.post("/v1/export", json={"query_id": "po_open", "params": {"unit": "Plant B", "supplier": None}}, headers=budi)
    assert r.status_code == 200
    wb = load_workbook(OUT / (r.json()["block"]["url"].split("/v1/files/")[1].split("?")[0] + ".xlsx"))
    assert {row[2] for row in wb["Data"].iter_rows(min_row=2, values_only=True)} == {"Plant A"}

def test_data_denied_without_role_and_audited(client):
    andi = login(client, "andi", "smart-inventory")
    r = ask(client, andi, "po open")
    assert r["blocks"] == [] and "akses" in r["reply"]
    assert client.post("/v1/export", json={"query_id": "po_open"}, headers=andi).status_code == 403
    d = client.get("/v1/admin/summary", headers={"X-Admin-Token": "test-admin"}).json()
    assert d["denied"] >= 1 and any(a["decision"] == "deny" for a in d["recent_audit"])

def test_supplier_param_extraction(client):
    sari = login(client, "sari")
    t = blocks(ask(client, sari, "po open karya mandiri"), "table")[0]
    assert t["rows"] and {r[1] for r in t["rows"]} == {"CV Karya Mandiri"}

def test_longer_keyword_wins(client):
    t = blocks(ask(client, login(client, "sari"), "po open per supplier"), "table")[0]
    assert t["query_id"] == "po_open_by_supplier"

def test_nav_hint_prefers_menu_over_data(client):
    r = ask(client, login(client, "sari"), "buka menu po")
    assert blocks(r, "menu") and not blocks(r, "table")

# ---------- Excel ----------
def test_export_excel_flow(client):
    h = login(client, "sari")
    r = ask(client, h, "po open excel")
    f = blocks(r, "file")[0]
    assert f["name"].endswith(".xlsx") and f["rows"] == blocks(r, "table")[0]["total"]
    d = client.get(f["url"].replace("http://testserver", ""))
    assert d.status_code == 200 and d.headers["content-type"].startswith("application/vnd.openxmlformats")
    p = OUT / (f["url"].split("/v1/files/")[1].split("?")[0] + ".xlsx")
    wb = load_workbook(p)
    assert wb.sheetnames == ["Ringkasan", "Data", "Metadata"]
    ws = wb["Data"]; assert ws.freeze_panes == "A2" and ws.max_row == f["rows"] + 1
    assert any("SUBTOTAL" in str(c.value) for row in wb["Ringkasan"].iter_rows() for c in row)

def test_download_link_is_signed_and_bound_to_file(client):
    h = login(client, "sari")
    f = blocks(ask(client, h, "po open excel"), "file")[0]
    fid = f["url"].split("/v1/files/")[1].split("?")[0]
    assert client.get(f"/v1/files/{fid}").status_code == 422                      # tanpa token
    assert client.get(f"/v1/files/{fid}?t=abc").status_code == 403                # token palsu
    other = login(client, "sari"); f2 = blocks(ask(client, other, "po open excel"), "file")[0]
    assert client.get(f"/v1/files/{fid}?t=" + f2["url"].split("?t=")[1]).status_code == 403  # token milik file lain

def test_excel_formula_injection_is_text():
    from openpyxl import load_workbook
    q = queries.QUERIES["po_open"]
    cols = [{"key": "a", "label": "A", "type": "text"}]
    meta = queries.build_xlsx(q, {"sub": "t@x", "name": "T"}, cols, [["=HYPERLINK(\"http://evil\")"], ["+cmd"], ["biasa"]], False, "-")
    ws = load_workbook(OUT / f"{meta['fid']}.xlsx")["Data"]
    assert ws["A2"].data_type == "s" and ws["A3"].data_type == "s"

# ---------- Lain-lain ----------
def test_feedback_and_admin_auth(client):
    h = login(client, "budi")
    mid = ask(client, h, "stok barang")["message_id"]
    assert client.post("/v1/feedback", json={"message_id": mid, "rating": 1}, headers=h).status_code == 200
    assert client.post("/v1/feedback", json={"message_id": mid, "rating": 5}, headers=h).status_code == 422
    assert client.get("/v1/admin/summary").status_code == 401
    assert client.get("/v1/admin/summary", headers={"X-Admin-Token": "salah"}).status_code == 401
    assert client.get("/v1/admin/summary", headers={"X-Admin-Token": "test-admin"}).json()["feedback"]["up"] >= 1

def test_input_limits_and_smalltalk(client):
    h = login(client, "budi")
    assert client.post("/v1/chat", json={"message": "a" * 501}, headers=h).status_code == 422
    assert "Budi" in ask(client, h, "halo")["reply"]
    assert ask(client, h, "   ")["blocks"] == []

def test_rate_limit(client):
    h = login(client, "andi", "smart-inventory")
    codes = [client.post("/v1/chat", json={"message": "halo"}, headers=h).status_code for _ in range(35)]
    assert 429 in codes

def test_audit_is_append_only():
    import sqlite3, store
    c = sqlite3.connect(store.DB)
    try:
        c.execute("DELETE FROM audit"); assert False, "audit seharusnya tidak bisa dihapus"
    except sqlite3.DatabaseError as e:
        assert "append-only" in str(e)

def test_widget_and_demo_pages_served(client):
    assert client.get("/widget/v1/loader.js").status_code == 200
    assert client.get("/admin").status_code == 200
    from fastapi.testclient import TestClient; import main
    c = TestClient(main.app); c.cookies.set("demo_user", "budi")
    html = c.get("/demo/procurement/po/list").text
    assert "loader.js" in html and "data-launch-url" in html and "Approval PO" not in html
