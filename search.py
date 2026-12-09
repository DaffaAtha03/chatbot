"""Pencarian menu (fuzzy) dan SOP (SQLite FTS5) tanpa LLM. Hak akses difilter di server."""
import glob, json, re, sqlite3
from pathlib import Path
from urllib.parse import quote
from rapidfuzz import fuzz
from config import DATA, SOP_URL_PREFIX

STOP = set("di ke dari yang dan untuk saya aku mau ingin cari carikan tolong dong buka menu halaman link tautan apa "
           "bagaimana gimana itu ini ada dimana mana tentang soal sebuah".split())
MENUS: dict[str, dict] = {}
DOCS: dict[int, dict] = {}
GROUPS: list[list[str]] = []
_db = sqlite3.connect(":memory:", check_same_thread=False)

def norm(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", t.lower())).strip()

def tokens(t: str):
    return [w for w in norm(t).split() if w not in STOP]

def expand(text: str) -> str:
    low = norm(text)
    words, extra = set(low.split()), []
    for g in GROUPS:
        if any((m in low) if " " in m else (m in words) for m in g):
            extra += g
    return low + " " + " ".join(extra)

# ---------- Menu ----------
def load_menus():
    MENUS.clear()
    for f in sorted(glob.glob(str(DATA / "menus" / "*.json"))):
        d = json.load(open(f, encoding="utf-8"))
        MENUS[d["app_id"]] = d

def search_menu(q: str, roles: set, app_id: str | None, limit=4):
    """Return (hasil_terlihat, ada_menu_relevan_tapi_dibatasi_hak_akses)."""
    qt = " ".join(tokens(q)) or norm(q)
    qx = " ".join(tokens(expand(q)))
    shown, hidden_max = [], 0
    for aid, d in MENUS.items():
        for m in d["menus"]:
            hay = norm(" ".join([m["title"], m.get("breadcrumb", ""), *m.get("keywords", [])]))
            s = max(fuzz.token_set_ratio(qt, hay), fuzz.partial_ratio(qt, norm(m["title"])), 0.92 * fuzz.token_set_ratio(qx, hay))
            if any(norm(k) == qt for k in m.get("keywords", [])):
                s = 105
            if m.get("required_role") and m["required_role"] not in roles:
                hidden_max = max(hidden_max, s)
                continue
            if aid == app_id:
                s += 3
            if s >= 72:
                shown.append({"type": "menu", "title": m["title"], "app": aid, "breadcrumb": m.get("breadcrumb", ""),
                              "url": d["base_url"].rstrip("/") + m["path"], "score": round(s, 1)})
    shown.sort(key=lambda x: -x["score"])
    if shown:
        shown = [x for x in shown if x["score"] >= shown[0]["score"] - 15]
    # menu terbatas hak akses yang akan jadi hasil teratas -> beri tahu (tanpa membuka isinya)
    hidden = hidden_max >= 90 and hidden_max >= (shown[0]["score"] if shown else 0)
    return shown[:limit], hidden

# ---------- SOP ----------
FM = re.compile(r"\A---\n(.*?)\n---\n", re.S)
FNAME = re.compile(r"(?P<no>[A-Za-z]+-[A-Za-z]+-\d+)(?:[_\- ]+[Rr]ev\.?(?P<rev>\d+))?[_\- ]*(?P<title>.*)\.\w+$")

def _meta_from_name(fname):
    m = FNAME.match(fname)
    if not m:
        return {"doc_no": Path(fname).stem, "rev": "", "title": Path(fname).stem}
    return {"doc_no": m["no"], "rev": m["rev"] or "", "title": (m["title"] or m["no"]).replace("_", " ")}

def _pages(p: Path):
    ext = p.suffix.lower()
    if ext in (".md", ".txt"):
        text, meta = p.read_text(encoding="utf-8", errors="ignore"), {}
        m = FM.match(text)
        if m:
            for line in m.group(1).splitlines():
                k, _, v = line.partition(":")
                meta[k.strip()] = v.strip()
            text = text[m.end():]
        return meta, list(enumerate(re.split(r"\n?<!-- page -->\n?", text), 1))
    if ext == ".pdf":
        from pypdf import PdfReader
        try:
            return {}, [(i, pg.extract_text() or "") for i, pg in enumerate(PdfReader(str(p)).pages, 1)]
        except Exception as e:  # PDF rusak / terenkripsi
            print(f"[SOP] gagal baca {p.name}: {e}")
    return {}, []

def _chunks(text, size=700):
    cur = ""
    for para in re.split(r"\n\s*\n", text):
        if cur and len(cur) + len(para) > size:
            yield cur.strip(); cur = ""
        cur += para + "\n\n"
    if cur.strip():
        yield cur.strip()

def build_sop():
    DOCS.clear()
    _db.execute("DROP TABLE IF EXISTS sop")
    _db.execute("CREATE VIRTUAL TABLE sop USING fts5(doc_id UNINDEXED, page UNINDEXED, body, tokenize='unicode61 remove_diacritics 2')")
    for i, p in enumerate(sorted((DATA / "sop").glob("*")), 1):
        meta, pages = _pages(p)
        if not pages:
            continue
        info = {**_meta_from_name(p.name), **meta}
        roles = (info.get("roles") or "*").strip()
        DOCS[i] = {"id": i, "file": p.name, "doc_no": info["doc_no"], "rev": info.get("rev", ""), "title": info["title"],
                   "dept": info.get("dept", ""), "roles": None if roles == "*" else {r.strip() for r in roles.split(",")}}
        for page, text in pages:
            for ch in _chunks(text):
                _db.execute("INSERT INTO sop VALUES (?,?,?)", (i, page, ch))
    _db.commit()

def _clean(snip: str) -> str:
    """Buang sisa markup Markdown dari cuplikan agar enak dibaca di widget."""
    snip = re.sub(r"(?m)^\s*#+\s*", "", snip)
    snip = re.sub(r"(?m)^\s*([-*]|\d+\.)\s+", "", snip)
    return re.sub(r"\s+", " ", snip.replace("**", "")).strip()

def search_sop(q: str, roles: set, limit=3):
    toks = list(dict.fromkeys(tokens(expand(q))))
    if not toks:
        return []
    expr = " OR ".join(f'"{t}"' if len(t) <= 3 else f'"{t if len(t) < 6 else t[:5]}"*' for t in toks)
    rows = _db.execute("SELECT doc_id, page, snippet(sop, 2, '[[', ']]', '…', 32) FROM sop WHERE sop MATCH ? "
                       "ORDER BY bm25(sop) LIMIT 40", (expr,)).fetchall()
    out, seen = [], set()
    for doc_id, page, snip in rows:
        d = DOCS[int(doc_id)]
        if d["roles"] is not None and not (d["roles"] & roles):   # security trimming
            continue
        if d["id"] in seen:
            continue
        seen.add(d["id"])
        out.append({"type": "sop", "title": d["title"], "doc_no": d["doc_no"], "rev": d["rev"], "dept": d["dept"],
                    "page": int(page), "snippet": _clean(snip), "url": SOP_URL_PREFIX + quote(d["file"])})
        if len(out) >= limit:
            break
    return out

def load():
    global GROUPS
    GROUPS = [[norm(x) for x in g] for g in json.load(open(DATA / "synonyms.json", encoding="utf-8"))]
    load_menus()
    build_sop()
