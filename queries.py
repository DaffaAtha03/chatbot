"""Named query katalog: SQL bertemplate, scope data disuntik SISTEM, DB dibuka read-only. + generator Excel."""
import json, random, re, sqlite3, time, uuid
from contextlib import closing
from datetime import date, datetime, timedelta
from config import DATA, STATE, OUT, FILE_RETENTION_DAYS

BIZ_DB = STATE / "demo_business.db"   # DB bisnis DEMO. Produksi: read replica / view read-only
QUERIES: dict[str, dict] = {}

class Denied(Exception):
    pass

def load():
    QUERIES.clear()
    for q in json.load(open(DATA / "queries.json", encoding="utf-8")):
        QUERIES[q["query_id"]] = q

def seed():
    if BIZ_DB.exists():
        return
    rnd = random.Random(42)
    sup = ["PT Maju Jaya Abadi", "PT Sumber Logam Perkasa", "CV Karya Mandiri", "PT Global Kemasan",
           "PT Tirta Kimia", "CV Berkah Teknik", "PT Nusantara Packaging", "PT Cahaya Elektrik"]
    today = date.today()
    with closing(sqlite3.connect(BIZ_DB)) as c:
        c.execute("CREATE TABLE po(po_no TEXT, supplier TEXT, unit TEXT, status TEXT, order_date TEXT, due_date TEXT, value INTEGER)")
        c.execute("CREATE TABLE stock(part_no TEXT, name TEXT, site TEXT, qty_onhand INTEGER, min_qty INTEGER)")
        for i in range(1, 81):
            od = today - timedelta(days=rnd.randint(1, 90))
            c.execute("INSERT INTO po VALUES (?,?,?,?,?,?,?)",
                      (f"PO-26-{4500 + i}", rnd.choice(sup), rnd.choice(["Plant A", "Plant B"]),
                       "OPEN" if rnd.random() < 0.55 else "CLOSED", od.isoformat(),
                       (od + timedelta(days=rnd.randint(14, 45))).isoformat(), rnd.randint(5, 400) * 1_000_000))
        parts = ["Baut M8", "Bearing 6204", "Kardus 40x30", "Label Roll", "Oli Hidrolik", "Filter Udara", "Sarung Tangan",
                 "Kabel NYY 4x6", "Lakban Bening", "Pallet Plastik", "Seal Karet", "Cat Marking"]
        for i in range(1, 31):
            mn = rnd.choice([20, 50, 100, 200])
            c.execute("INSERT INTO stock VALUES (?,?,?,?,?)",
                      (f"PRT-{i:03d}", f"{parts[i % len(parts)]} #{i}", rnd.choice(["Gudang A", "Gudang B"]),
                       rnd.randint(0, int(mn * 1.8)), mn))
        c.commit()

def suppliers():
    with closing(sqlite3.connect(f"file:{BIZ_DB}?mode=ro", uri=True)) as c:
        return [r[0] for r in c.execute("SELECT DISTINCT supplier FROM po")]

def visible(qdef, user):
    return bool(set(qdef["roles"]) & set(user.get("roles", [])))

def run(qdef, user, params=None):
    """Return (columns, rows, truncated, scope_note). Scope diputuskan di sini, bukan oleh LLM/user."""
    if not visible(qdef, user):
        raise Denied("Akunmu tidak punya akses ke data ini.")
    params = params or {}
    bind = {p: params.get(p) for p in qdef.get("params", [])}
    note = None
    sc = qdef.get("scope")
    if sc:
        if set(sc.get("bypass_roles", [])) & set(user.get("roles", [])):
            bind[sc["param"]], note = None, "Data semua unit"
        else:
            v = user.get(sc["claim"])
            if not v:  # fail closed
                raise Denied("Akunmu belum punya cakupan data (unit), hubungi admin.")
            bind[sc["param"]], note = v, f"Data dibatasi: {v}"
    limit = qdef.get("max_rows", 1000)
    with closing(sqlite3.connect(f"file:{BIZ_DB}?mode=ro", uri=True)) as c:
        cur = c.execute(f"SELECT * FROM ({qdef['sql']}) LIMIT :_lim", {**bind, "_lim": limit + 1})
        rows = [list(r) for r in cur.fetchall()]
    truncated = len(rows) > limit
    return qdef["columns"], rows[:limit], truncated, note

# ---------- Excel ----------
def _text(cell, v):
    cell.value = v
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@"):
        cell.data_type = "s"  # cegah formula injection: simpan sebagai teks

def build_xlsx(qdef, user, columns, rows, truncated, note) -> dict:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter as L
    from openpyxl.worksheet.table import Table, TableStyleInfo

    wb = Workbook()
    ws0, ws = wb.active, wb.create_sheet("Data")
    ws0.title = "Ringkasan"
    n, now = len(rows), datetime.now()
    # Data
    ws.append([c["label"] for c in columns])
    for r in rows:
        ws.append([None] * len(r))
        for j, (col, v) in enumerate(zip(columns, r), 1):
            cell = ws.cell(row=ws.max_row, column=j)
            if col["type"] == "date" and isinstance(v, str) and re.match(r"\d{4}-\d{2}-\d{2}", v):
                cell.value, cell.number_format = date.fromisoformat(v[:10]), "dd/mm/yyyy"
            elif col["type"] == "money":
                cell.value, cell.number_format = v, '"Rp" #,##0'
            elif col["type"] == "number":
                cell.value, cell.number_format = v, "#,##0"
            else:
                _text(cell, v)
    for j, col in enumerate(columns, 1):
        width = max([len(str(col["label"]))] + [len(str(r[j - 1])) for r in rows[:200]]) + 3
        ws.column_dimensions[L(j)].width = min(max(width, 10), 42)
    ws.freeze_panes = "A2"
    if n:
        t = Table(displayName="Data", ref=f"A1:{L(len(columns))}{n + 1}")
        t.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
        ws.add_table(t)
    # Ringkasan
    ws0["A1"], ws0["A1"].font = qdef["title"], Font(size=14, bold=True)
    info = [("Dibuat oleh", user.get("name") or user["sub"]), ("Waktu", now.strftime("%d/%m/%Y %H:%M")),
            ("Cakupan data", note or "-"), ("Jumlah baris", f"=COUNTA(Data!A2:A{n + 1})" if n else 0)]
    if truncated:
        info.append(("Catatan", f"Dibatasi {qdef.get('max_rows')} baris pertama"))
    for i, (k, v) in enumerate(info, 3):
        ws0.cell(row=i, column=1, value=k).font = Font(bold=True)
        ws0.cell(row=i, column=2, value=v)
    r0 = len(info) + 4
    for j, col in enumerate(columns, 1):
        if col["type"] in ("money", "number") and n:
            ws0.cell(row=r0, column=1, value=f"Total {col['label']}").font = Font(bold=True)
            c = ws0.cell(row=r0, column=2, value=f"=SUBTOTAL(109,Data!{L(j)}2:{L(j)}{n + 1})")
            c.number_format = '"Rp" #,##0' if col["type"] == "money" else "#,##0"
            r0 += 1
    ws0.column_dimensions["A"].width, ws0.column_dimensions["B"].width = 26, 34
    # Metadata
    wm = wb.create_sheet("Metadata")
    for k, v in [("query_id", qdef["query_id"]), ("versi_query", qdef.get("version", 1)), ("pengguna", user["sub"]),
                 ("aplikasi", user.get("app")), ("dibuat", now.isoformat(timespec="seconds")),
                 ("sumber", "demo_business.db (read-only)")]:
        wm.append([k, str(v)])
    fid = uuid.uuid4().hex
    name = f"{qdef['query_id']}_{now.strftime('%Y%m%d_%H%M')}.xlsx"
    path = OUT / f"{fid}.xlsx"
    wb.save(path)
    return {"fid": fid, "name": name, "size": path.stat().st_size, "rows": n}

def cleanup_files():
    cutoff = time.time() - FILE_RETENTION_DAYS * 86400
    for p in OUT.glob("*.xlsx"):
        if p.stat().st_mtime < cutoff:
            p.unlink(missing_ok=True)
