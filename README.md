# PHC Smart Assistant — prototipe (tanpa LLM)

Satu widget chat + satu server kecil, ditempel ke web internal lewat **satu baris `<script>`**.
Fitur: cari menu lintas aplikasi, cari SOP (dengan nomor revisi dan halaman), tampilkan data standar, unduh Excel.
Semua gratis dan jalan di server sendiri. Tidak ada AI/LLM; pencarian berbasis kata kunci, sinonim, dan aturan.

## Jalankan (3 langkah)
    cd backend
    pip install -r requirements.txt        # Python 3.10+
    uvicorn main:app --host 0.0.0.0 --port 8000
Atau pakai `run.sh` (Linux/Mac) / `run.bat` (Windows). Buka **http://localhost:8000/demo**, pilih pengguna, lalu klik tombol chat di kanan bawah.

| Pengguna demo | Role | Yang terlihat |
|---|---|---|
| Budi (Staf Pengadaan, Plant A) | PROC_USER, INV_USER | "po open" hanya Plant A; menu Approval PO tersembunyi |
| Sari (Manajer Pengadaan) | + PROC_MGR | "po open" semua unit; menu Approval PO muncul |
| Andi (Admin Inventori) | INV_ADMIN | SOP Stock Opname terlihat; data PO ditolak |

Coba ketik: `stok barang`, `approve po`, `prosedur penerimaan barang`, `batas persetujuan po`, `po open`,
`po open karya mandiri excel`, `po open per supplier`, `stok menipis`. Admin: **http://localhost:8000/admin** (token `admin-demo`).

## Cara kerja
    Web host (tidak diubah, +1 <script>)
       │ 1. widget minta launch token ke backend host (sesi login yang sudah ada)
       ▼
    Assistant API ── 2. verifikasi JWT (tanda tangan, umur ≤ 2 mnt, sekali pakai, app cocok, origin terdaftar)
       │              3. beri session token 30 menit (role + unit dari token)
       ├─ nlu.py     router aturan: sapaan / bantuan / data / SOP / menu
       ├─ search.py  menu (fuzzy rapidfuzz + sinonim) dan SOP (SQLite FTS5, security trimming per role)
       ├─ queries.py named query (SQL bertemplate, scope unit disuntik SERVER, DB dibuka read-only) + Excel
       └─ store.py   audit append-only, feedback, pertanyaan tak terjawab
Prinsip dari dokumen EA yang dipertahankan: overlay (bukan pengganti), hak asisten ≤ hak user, filter data scope oleh sistem,
read-only dulu, angka dihitung kode, semua aksi diaudit.

## Pasang ke aplikasi nyata (per aplikasi, ±1 hari)
1. **Daftarkan app** di `backend/data/apps.json`: `app_id`, `origins` (domain web itu), `secret` (acak, panjang) atau `alg: RS256` + `public_key`.
2. **Tambah endpoint launch token** di backend aplikasi (±20 baris; contoh: `demo_host.py → launch_token`). Isinya JWT pendek (60 dtk):
   `{sub, name, roles, unit, app, nonce, iat, exp}` ditandatangani dengan secret app. Role/unit diambil dari data login aplikasi itu.
3. **Tempel script** di layout/master page:
   `<script src="https://ASSISTANT/widget/v1/loader.js" data-app-id="APP_ID" data-launch-url="/assistant/launch-token" async></script>`
4. **Menu:** salin `data/menus/smart-procurement.json` sebagai contoh (`title`, `path`, `breadcrumb`, `keywords`, `required_role`). Muat ulang dari halaman admin.
5. **SOP:** taruh `.pdf/.md/.txt` di `data/sop/`. Nama file `SOP-QA-014_Rev03_Judul.pdf` otomatis jadi nomor/revisi. Untuk `.md`, bisa pakai front matter
   (`doc_no`, `rev`, `title`, `dept`, `roles`). `roles` membatasi siapa yang boleh melihat dokumen. Set `SOP_URL_PREFIX` ke URL folder SOP (SharePoint).
6. **Data:** tambah entri di `data/queries.json` (SQL `SELECT` saja, parameter bernama, `roles`, `scope`, `preview`) dan arahkan `queries.py → BIZ_DB`
   ke **read replica / view read-only** (ganti `sqlite3` dengan driver DB kantor: pyodbc untuk SQL Server, dll.).

Opsi widget: `data-color`, `data-theme=auto|light|dark`, `data-position=right|left`, `data-title`. API host: `PHCAssistant.open()/close()/sendMessage(t)/setContext(obj)`.
Jika web host punya router SPA, tangkap event `phc:navigate` (`preventDefault()` lalu navigasi sendiri).

## Konfigurasi (env)
`ADMIN_TOKEN` (wajib diganti), `SESSION_SECRET` (wajib bila >1 worker), `ALLOWED` origin dari `apps.json`, `PUBLIC_BASE_URL`, `SOP_URL_PREFIX`,
`PHC_STATE_DIR` (lokasi database/file hasil), `PHC_DEMO=0` (matikan halaman demo dan `/docs` di produksi).

## Tes
    cd backend && pytest -q        # 24 tes: auth, replay, origin, scope, ACL SOP, Excel, audit, rate limit

## Batasan prototipe (jujur)
- **Pemahaman bahasa terbatas:** tanpa LLM, bot cocok dengan kata kunci/sinonim. Pertanyaan tak terjawab tercatat di `/admin`; dari sana tambah kata kunci atau sinonim (`synonyms.json`). Tahap berikut bisa menambah Ollama hanya untuk memahami kalimat.
- **Data demo:** `demo_business.db` dan `demo_host.py` hanya contoh. Matikan demo di produksi.
- **SOP PDF hasil scan** (gambar) tidak bisa dibaca; perlu OCR terlebih dahulu.
- **Skala:** satu proses, indeks SOP di memori, rate limit dan nonce di memori. Untuk banyak pengguna: pakai beberapa worker + Redis, atau pindahkan indeks ke Meilisearch.
- **Hak akses SOP** dicek di server berdasarkan role dari token. Tautan dokumen sendiri tetap tunduk pada izin di tempat penyimpanannya (SharePoint).
- **HTTPS wajib** di jaringan kantor; tempatkan di belakang reverse proxy (IIS/Nginx).
- **Belum ada:** aksi tulis (approve), IFS, PPT/PDF, notifikasi. Semuanya sengaja ditunda (read-first).
