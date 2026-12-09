"""Router intent berbasis aturan (tanpa LLM): sapaan, bantuan, data (named query), SOP, menu."""
import re, uuid
from rapidfuzz import fuzz
import auth, queries, search
from search import norm

GREET = re.compile(r"^(hai|halo|hi|hello|hallo|selamat (pagi|siang|sore|malam)|pagi|siang|sore|malam|assalamualaikum)\b")
THANKS = re.compile(r"\b(terima ?kasih|makasih|thanks|thank you|thx)\b")
HELP = re.compile(r"\b(bantuan|help|bisa apa|fitur|apa saja yang bisa)\b")
NAV = re.compile(r"\b(menu|halaman|buka|tautan|link)\b")
SOP_HINT = re.compile(r"\b(sop|prosedur|aturan|kebijakan|panduan|langkah|cara|syarat|ketentuan|batas)\b")
EXPORT = re.compile(r"\b(excel|xlsx|unduh|download|ekspor|export)\b")

def _abs(url, base):
    return base.rstrip("/") + url if url.startswith("/") else url

def _first_name(user):
    return (user.get("name") or user["sub"]).split()[0]

def suggestions(user, app_id):
    roles, out = set(user.get("roles", [])), []
    for q in queries.QUERIES.values():
        if queries.visible(q, user) and len(out) < 2:
            out.append(q["title"])
    d = search.MENUS.get(app_id)
    for m in (d or {}).get("menus", []):
        if not m.get("required_role") or m["required_role"] in roles:
            out.append(m["title"])
        if len(out) >= 4:
            break
    out.append("Prosedur penerimaan barang")
    return out[:5]

def match_query(low):
    best = None
    for q in queries.QUERIES.values():
        for k in q["keywords"]:
            nk = norm(k)
            s = fuzz.partial_ratio(nk, low) if len(nk) <= len(low) else fuzz.ratio(nk, low)  # kata kunci lebih panjang dari pertanyaan: jangan cocok sebagian
            if s >= 88 and (best is None or (s, len(k)) > best[0]):
                best = ((s, len(k)), q)
    return best[1] if best else None

def extract_params(qdef, low):
    p = {}
    if "supplier" in qdef.get("params", []):
        words = set(low.split())
        for name in queries.suppliers():
            core = [w for w in norm(name).split() if w not in ("pt", "cv")]
            if sum(w in words for w in core) >= min(2, len(core)):
                p["supplier"] = name
                break
    return p

def file_block(user, qdef, params, base, columns=None, rows=None, truncated=False, note=None):
    if rows is None:
        columns, rows, truncated, note = queries.run(qdef, user, params)
    meta = queries.build_xlsx(qdef, user, columns, rows, truncated, note)
    t = auth.sign_file(meta["fid"], meta["name"], user["sub"])
    url = _abs("/v1/files/" + meta["fid"], base) + "?t=" + t
    return {"type": "file", "name": meta["name"], "size": meta["size"], "rows": meta["rows"], "url": url}

def table_block(qdef, params, columns, rows, truncated, note):
    """Pratinjau di widget hanya kolom ringkas (qdef.preview); file Excel tetap berisi semua kolom."""
    keep = [i for i, c in enumerate(columns) if c["key"] in qdef.get("preview", [c["key"] for c in columns])]
    return {"type": "table", "title": qdef["title"], "query_id": qdef["query_id"], "params": params,
            "columns": [columns[i] for i in keep], "rows": [[r[i] for i in keep] for r in rows[:10]],
            "total": len(rows), "truncated": truncated, "scope": note, "hidden_cols": len(columns) - len(keep)}

def answer(user, app_id, text, context=None, base=""):
    mid, roles, low = "m_" + uuid.uuid4().hex[:10], set(user.get("roles", [])), norm(text)
    def out(reply, blocks=None, intent="none", resource="", decision="allow", sugg=None):
        return {"message_id": mid, "reply": reply, "blocks": blocks or [], "suggestions": sugg if sugg is not None else [],
                "_meta": {"intent": intent, "resource": resource, "decision": decision}}

    if not low:
        return out("Ketik nama menu, pertanyaan SOP, atau data yang kamu cari.", sugg=suggestions(user, app_id), intent="empty")
    if GREET.match(low) and len(low.split()) <= 3:
        return out(f"Halo, {_first_name(user)}. Mau ke menu mana, atau cari SOP dan data apa?", intent="smalltalk", sugg=suggestions(user, app_id))
    if THANKS.search(low):
        return out("Sama-sama. Kabari kalau ada yang bisa dibantu lagi.", intent="smalltalk")
    if HELP.search(low):
        return out("Yang bisa saya bantu:\n- Buka menu di aplikasi mana pun (ketik nama menu)\n- Cari SOP lengkap dengan nomor revisi dan halaman\n"
                   "- Tampilkan data standar dan unduh sebagai Excel (mis. \"PO open\", \"stok menipis\")",
                   intent="help", sugg=suggestions(user, app_id))

    # 1) Data (named query), kecuali user jelas minta menu
    qdef = None if NAV.search(low) else match_query(low)
    if qdef:
        if not queries.visible(qdef, user):
            return out("Akunmu belum punya akses ke data ini. Hubungi admin aplikasi jika memerlukannya.",
                       intent="data", resource=qdef["query_id"], decision="deny", sugg=suggestions(user, app_id))
        params = extract_params(qdef, low)
        try:
            columns, rows, truncated, note = queries.run(qdef, user, params)
        except queries.Denied as e:
            return out(str(e), intent="data", resource=qdef["query_id"], decision="deny")
        blocks = [table_block(qdef, params, columns, rows, truncated, note)]
        if EXPORT.search(low) and rows:
            blocks.append(file_block(user, qdef, params, base, columns, rows, truncated, note))
        extra = f" untuk {params['supplier']}" if params.get("supplier") else ""
        reply = f"{qdef['title']}{extra}: {len(rows)} baris." if rows else f"Tidak ada data untuk {qdef['title'].lower()}{extra}."
        return out(reply, blocks, "data", qdef["query_id"], sugg=[])

    # 2) SOP / menu
    sop_q = bool(SOP_HINT.search(low)) and not NAV.search(low)
    menus, hidden = search.search_menu(text, roles, app_id)
    sops = search.search_sop(text, roles) if (sop_q or not menus) else []
    for b in menus + sops:
        b["url"] = _abs(b["url"], base)
    if menus:
        names = {k: v["name"] for k, v in auth.APPS.items()}
        for m in menus:
            m["app_name"] = names.get(m["app"], m["app"])
    blocks = (sops + menus[:2]) if sop_q else (menus + sops)
    if blocks:
        reply = "Ini SOP yang paling relevan:" if sop_q and sops else "Ini menu yang cocok:" if menus else "Ini yang saya temukan di SOP:"
        if hidden:
            reply += "\n(Ada menu lain yang cocok, tetapi tidak tersedia untuk akunmu.)"
        return out(reply, blocks, "sop" if blocks[0]["type"] == "sop" else "menu", blocks[0].get("doc_no") or blocks[0]["title"],
                   decision="deny" if hidden else "allow")
    if hidden:
        return out("Menu itu tidak tersedia untuk akunmu. Hubungi admin aplikasi jika memerlukannya.", intent="menu",
                   decision="deny", sugg=suggestions(user, app_id))
    return out("Belum ada menu, SOP, atau data yang cocok. Coba kata kunci lain, misalnya nama menu atau nomor SOP.",
               intent="none", sugg=suggestions(user, app_id))
