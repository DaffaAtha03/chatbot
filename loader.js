/* PHC Assistant - loader. Tempel satu baris di layout aplikasi host:
<script src="https://ASSISTANT_HOST/widget/v1/loader.js" data-app-id="smart-procurement"
        data-launch-url="/assistant/launch-token" async></script>
Opsi: data-color="#0a6c74"  data-theme="auto|light|dark"  data-position="right|left"  data-title="PHC Assistant"
Host API: window.PHCAssistant.{open,close,toggle,sendMessage,setContext}
Event navigasi (batalkan dengan preventDefault bila host punya router SPA): window "phc:navigate" {url,app,title} */
(function () {
  "use strict";
  if (window.PHCAssistant && window.PHCAssistant.__ready) return;
  var script = document.currentScript;
  function attr(n, d) { var v = script && script.getAttribute(n); return v == null || v === "" ? d : v; }
  var cfg = {
    appId: attr("data-app-id", ""), api: attr("data-api", script ? new URL(script.src).origin : ""),
    launchUrl: attr("data-launch-url", ""), color: attr("data-color", "#0a6c74"), theme: attr("data-theme", "auto"),
    position: attr("data-position", "right") === "left" ? "left" : "right", title: attr("data-title", "PHC Assistant")
  };
  if (!/^#[0-9a-f]{3,8}$/i.test(cfg.color)) cfg.color = "#0a6c74";
  if (["auto", "light", "dark"].indexOf(cfg.theme) < 0) cfg.theme = "auto";

  var sess = null, ctx = null, busy = false, msgs = [], lastText = "";
  var $host = document.createElement("div");
  $host.setAttribute("data-theme", cfg.theme);
  $host.style.cssText = "all:initial;position:fixed;bottom:0;" + cfg.position + ":0;z-index:2147483000;";
  $host.style.setProperty("--c", cfg.color);
  var root = $host.attachShadow({ mode: "open" });

  var I = {
    chat: '<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20.5l1.5-4.6A8 8 0 1 1 21 12z"/><path d="M8.5 11h7M8.5 14h4"/></svg>',
    send: '<svg viewBox="0 0 24 24" width="18" height="18" fill="currentColor"><path d="M3.4 20.4 21 12 3.4 3.6 3.3 10l12.2 2-12.2 2z"/></svg>',
    x: '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>',
    trash: '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/></svg>',
    go: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 6l6 6-6 6"/></svg>',
    xls: '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M6 3h8l5 5v13H6z"/><path d="M14 3v5h5M9 12l5 6M14 12l-5 6"/></svg>',
    up: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M7 11v9H4v-9zM7 11l4-8c1.6 0 2.4 1.2 2 2.8L12.5 9H19a2 2 0 0 1 2 2.3l-1.2 7A2 2 0 0 1 17.8 20H7"/></svg>',
    down: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" style="transform:rotate(180deg)"><path d="M7 11v9H4v-9zM7 11l4-8c1.6 0 2.4 1.2 2 2.8L12.5 9H19a2 2 0 0 1 2 2.3l-1.2 7A2 2 0 0 1 17.8 20H7"/></svg>'
  };

  root.innerHTML = '<style>' +
    ':host{--c:#0a6c74;--bg:#fff;--bg2:#f3f5f7;--fg:#17212b;--mut:#5b6877;--bd:#d8dee5;--card:#fff;--sop:#a35f00;--dat:#1d7a4a;--mark:#fff1b8}' +
    ':host([data-theme=dark]){--bg:#1b222b;--bg2:#141a21;--fg:#e7ecf2;--mut:#98a5b4;--bd:#2c3642;--card:#222b36;--sop:#e0a24a;--dat:#58c28b;--mark:#5a4a12}' +
    '@media(prefers-color-scheme:dark){:host([data-theme=auto]){--bg:#1b222b;--bg2:#141a21;--fg:#e7ecf2;--mut:#98a5b4;--bd:#2c3642;--card:#222b36;--sop:#e0a24a;--dat:#58c28b;--mark:#5a4a12}}' +
    '*{box-sizing:border-box;font-family:"Segoe UI Variable Text","Segoe UI",system-ui,-apple-system,sans-serif}' +
    '.dock{position:relative;display:flex;justify-content:flex-end;padding:20px;padding-bottom:max(20px,env(safe-area-inset-bottom))}' +
    'button{font:inherit;color:inherit;cursor:pointer}button:focus-visible,a:focus-visible,input:focus-visible{outline:2px solid var(--c);outline-offset:2px}' +
    '.fab{display:grid;place-items:center;width:54px;height:54px;border-radius:16px;border:0;background:var(--c);color:#fff;box-shadow:0 6px 18px rgba(10,30,50,.28);position:relative;flex:none}' +
    '.dot{position:absolute;top:-3px;right:-3px;width:12px;height:12px;border-radius:50%;background:#e5484d;border:2px solid var(--bg)}' +
    '.tip{position:absolute;right:20px;bottom:84px;max-width:230px;background:var(--fg);color:var(--bg);padding:9px 30px 9px 12px;border-radius:8px;font-size:13px;line-height:1.35;box-shadow:0 4px 14px rgba(0,0,0,.25)}' +
    '.tip button{position:absolute;top:4px;right:4px;border:0;background:none;color:inherit;opacity:.7;padding:2px}' +
    '.panel{position:absolute;right:20px;bottom:86px;width:420px;height:min(640px,calc(100vh - 116px));background:var(--bg);color:var(--fg);border:1px solid var(--bd);border-radius:10px;box-shadow:0 14px 44px rgba(10,30,50,.3);display:flex;flex-direction:column;overflow:hidden;opacity:0;transform:translateY(8px) scale(.98);pointer-events:none;visibility:hidden;transition:opacity .16s,transform .16s,visibility .16s}' +
    '.panel.open{opacity:1;transform:none;pointer-events:auto;visibility:visible}' +
    'header{display:flex;align-items:center;gap:10px;padding:11px 10px 11px 14px;border-bottom:1px solid var(--bd);border-top:3px solid var(--c)}' +
    'header .t{flex:1;min-width:0}header b{display:block;font-size:14.5px}header small{color:var(--mut);font-size:12px}' +
    'header button{border:0;background:none;color:var(--mut);padding:6px;border-radius:6px;display:grid}header button:hover{background:var(--bg2);color:var(--fg)}' +
    '.log{flex:1;overflow-y:auto;padding:14px;background:var(--bg);scroll-behavior:smooth}' +
    '.u{margin:10px 0 10px auto;max-width:86%;width:fit-content;padding:8px 12px;background:var(--bg2);border-radius:8px 8px 2px 8px;font-size:14px;white-space:pre-wrap;word-break:break-word}' +
    '.b{margin:12px 0;font-size:14px;line-height:1.5;max-width:96%}.b .txt{white-space:pre-wrap;word-break:break-word;margin-bottom:6px}' +
    '.card{display:flex;gap:10px;align-items:center;margin:6px 0;padding:9px 10px 9px 12px;background:var(--card);border:1px solid var(--bd);border-left:4px solid var(--c);border-radius:6px;color:var(--fg);text-decoration:none}' +
    'a.card:hover{background:var(--bg2)}.card .bd{flex:1;min-width:0}.card .tt{font-weight:600;font-size:14px}.card .sub{color:var(--mut);font-size:12.5px;margin-top:1px;word-break:break-word}' +
    '.card .go{color:var(--mut);display:grid}.tag{display:inline-block;font-size:11.5px;color:var(--mut);margin-bottom:2px}.tag i{font-style:normal;color:var(--c);font-weight:600}' +
    '.card.sop{border-left-color:var(--sop);align-items:flex-start}.card.sop .tag i{color:var(--sop)}.card.sop .sub{color:var(--fg);opacity:.85}mark{background:var(--mark);color:inherit;border-radius:2px;padding:0 1px}' +
    '.card.file{border-left-color:var(--dat)}.card.file svg{color:var(--dat);flex:none}' +
    '.tbl{margin:6px 0;border:1px solid var(--bd);border-left:4px solid var(--dat);border-radius:6px;background:var(--card);overflow:hidden}' +
    '.tbl .h{padding:9px 12px 4px}.tbl .h b{font-size:14px}.tbl .h div{color:var(--mut);font-size:12px}' +
    '.tbl .sc{overflow:auto;max-height:230px;margin:4px 0}table{border-collapse:collapse;width:100%;font-size:12.5px}th,td{padding:5px 8px;text-align:left;border-top:1px solid var(--bd);vertical-align:top}td.n,th.n{white-space:nowrap}' +
    'th{color:var(--mut);font-weight:600;position:sticky;top:0;background:var(--card)}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}td.d{white-space:nowrap}' +
    '.tbl .f{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:7px 12px;border-top:1px solid var(--bd);font-size:12px;color:var(--mut)}' +
    '.btn{border:1px solid var(--c);background:none;color:var(--c);border-radius:6px;padding:4px 10px;font-size:12.5px;font-weight:600}.btn:hover{background:var(--c);color:#fff}.btn[disabled]{opacity:.5;cursor:default}' +
    '.fb{display:flex;gap:2px;margin-top:4px;color:var(--mut);font-size:12px;align-items:center}.fb button{border:0;background:none;padding:4px 6px;border-radius:6px;display:grid;color:var(--mut)}.fb button:hover{background:var(--bg2);color:var(--fg)}' +
    '.typing{display:flex;gap:4px;padding:8px 0}.typing i{width:6px;height:6px;border-radius:50%;background:var(--mut);animation:bl 1s infinite}.typing i:nth-child(2){animation-delay:.15s}.typing i:nth-child(3){animation-delay:.3s}@keyframes bl{0%,60%,100%{opacity:.25}30%{opacity:1}}' +
    '.welcome h2{font-size:17px;margin:4px 0 2px}.welcome p{margin:0;color:var(--mut);font-size:13.5px}' +
    '.chips{display:flex;gap:6px;overflow-x:auto;padding:8px 14px;border-top:1px solid var(--bd);background:var(--bg);scrollbar-width:none}.chips:empty{display:none}.chips::-webkit-scrollbar{display:none}' +
    '.chips button{flex:none;border:1px solid var(--bd);background:var(--bg2);border-radius:6px;padding:5px 10px;font-size:12.5px}.chips button:hover{border-color:var(--c);color:var(--c)}' +
    'form{display:flex;gap:8px;padding:10px 12px;border-top:1px solid var(--bd);background:var(--bg)}input{flex:1;min-width:0;border:1px solid var(--bd);background:var(--bg2);color:var(--fg);border-radius:8px;padding:10px 12px;font-size:14px}' +
    'form button{border:0;background:var(--c);color:#fff;border-radius:8px;width:42px;display:grid;place-items:center}form button[disabled]{opacity:.45}' +
    '.ft{padding:0 14px 8px;font-size:11.5px;color:var(--mut);background:var(--bg)}' +
    '@media(max-width:520px){.panel{position:fixed;inset:0;width:auto;height:auto;border-radius:0;border:0}.panel.open~.fab{display:none}.dock{padding:14px}th,td{padding:5px 6px;font-size:12px}.log{padding:12px}}' +
    '@media(prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}.log{scroll-behavior:auto}}' +
    '</style>' +
    '<div class="dock">' +
    '<div class="tip" hidden><span>Cari menu, SOP, atau data? Tanya saya.</span><button aria-label="Tutup petunjuk">' + I.x + '</button></div>' +
    '<section class="panel" role="dialog" aria-label="' + cfg.title + '">' +
    '<header><div class="t"><b></b><small>Pintasan menu, SOP, dan data</small></div><button class="clr" aria-label="Hapus percakapan" title="Hapus percakapan">' + I.trash + '</button><button class="cls" aria-label="Tutup">' + I.x + '</button></header>' +
    '<div class="log" role="log" aria-live="polite"></div><div class="chips"></div>' +
    '<form><input maxlength="500" aria-label="Pesan" placeholder="Ketik menu, SOP, atau data..." autocomplete="off"><button aria-label="Kirim">' + I.send + '</button></form>' +
    '<div class="ft">Jawaban dari menu, SOP terbit, dan query resmi. Sesuai hak aksesmu.</div></section>' +
    '<button class="fab" aria-label="Buka ' + cfg.title + '" aria-expanded="false">' + I.chat + '<span class="dot" hidden></span></button></div>';

  var $ = function (s) { return root.querySelector(s); };
  var panel = $(".panel"), log = $(".log"), chips = $(".chips"), input = $("input"), sendBtn = $("form button"), fab = $(".fab"), tip = $(".tip");
  $("header b").textContent = cfg.title;

  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function scroll() { log.scrollTop = log.scrollHeight; }
  var idr = new Intl.NumberFormat("id-ID");
  function fmt(v, t) {
    if (v == null) return "";
    if (t === "money") return "Rp " + idr.format(v);
    if (t === "number") return idr.format(v);
    if (t === "date" && /^\d{4}-\d{2}-\d{2}/.test(v)) return v.slice(8, 10) + "/" + v.slice(5, 7) + "/" + v.slice(0, 4);
    return String(v);
  }
  function size(n) { return n > 1048576 ? (n / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(n / 1024)) + " KB"; }

  // ---------- API ----------
  function http(path, body, token) {
    var h = { "Content-Type": "application/json" }; if (token) h.Authorization = "Bearer " + token;
    return fetch(cfg.api + path, { method: "POST", headers: h, body: JSON.stringify(body) }).then(function (r) {
      if (!r.ok) return r.json().catch(function () { return {}; }).then(function (d) { var e = new Error(d.detail || "Error " + r.status); e.status = r.status; throw e; });
      return r.json();
    });
  }
  function session() {
    if (sess && sess.exp > Date.now() + 30000) return Promise.resolve(sess);
    if (!cfg.launchUrl) return Promise.reject(Object.assign(new Error("Widget belum dihubungkan ke login aplikasi (data-launch-url)."), { status: 0 }));
    return fetch(cfg.launchUrl, { credentials: "same-origin" }).then(function (r) {
      if (!r.ok) throw Object.assign(new Error("Masuk ke aplikasi dulu untuk memakai asisten."), { status: r.status });
      return r.json();
    }).then(function (d) { return http("/v1/sessions", { app_id: cfg.appId, launch_token: d.launch_token }); })
      .then(function (d) { sess = { token: d.session_token, user: d.user, sugg: d.suggestions || [], exp: Date.now() + d.expires_in * 1000 }; return sess; });
  }
  function call(path, body) {
    return session().then(function (s) { return http(path, body, s.token); }).catch(function (e) {
      if (e.status === 401 && sess) { sess = null; return session().then(function (s) { return http(path, body, s.token); }); }
      throw e;
    });
  }

  // ---------- Render ----------
  function nav(b, ev) {
    var e = new CustomEvent("phc:navigate", { detail: { url: b.url, app: b.app, title: b.title }, cancelable: true });
    if (!window.dispatchEvent(e)) return;
    if (b.app === cfg.appId) location.href = b.url; else window.open(b.url, "_blank", "noopener");
  }
  function menuCard(b) {
    var a = el("a", "card"); a.href = b.url;
    var bd = el("div", "bd");
    var tag = el("div", "tag"); tag.appendChild(el("i", null, "Menu")); tag.appendChild(document.createTextNode(b.app !== cfg.appId ? " \u00b7 " + (b.app_name || b.app) : ""));
    bd.appendChild(tag); bd.appendChild(el("div", "tt", b.title)); bd.appendChild(el("div", "sub", b.breadcrumb));
    var go = el("span", "go"); go.innerHTML = I.go; a.appendChild(bd); a.appendChild(go);
    a.addEventListener("click", function (ev) { if (ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.button) return; ev.preventDefault(); nav(b); });
    return a;
  }
  function sopCard(b) {
    var a = el("a", "card sop"); a.href = b.url; a.target = "_blank"; a.rel = "noopener";
    var bd = el("div", "bd");
    var tag = el("div", "tag"); tag.appendChild(el("i", null, "SOP"));
    tag.appendChild(document.createTextNode(" \u00b7 " + b.doc_no + (b.rev ? " rev. " + b.rev : "") + " \u00b7 hlm " + b.page)); bd.appendChild(tag);
    bd.appendChild(el("div", "tt", b.title));
    var sn = el("div", "sub"); (b.snippet || "").replace(/\s+/g, " ").split(/(\[\[.*?\]\])/).forEach(function (p) {
      if (p.indexOf("[[") === 0) sn.appendChild(el("mark", null, p.slice(2, -2))); else if (p) sn.appendChild(document.createTextNode(p));
    });
    bd.appendChild(sn); a.appendChild(bd); return a;
  }
  function fileCard(b) {
    var a = el("a", "card file"); a.href = b.url; a.setAttribute("download", b.name);
    var ic = el("span"); ic.innerHTML = I.xls; var bd = el("div", "bd");
    bd.appendChild(el("div", "tt", b.name)); bd.appendChild(el("div", "sub", b.rows + " baris \u00b7 " + size(b.size) + " \u00b7 tautan berlaku 10 menit"));
    var go = el("span", "btn", "Unduh"); a.appendChild(ic); a.appendChild(bd); a.appendChild(go); return a;
  }
  function tableCard(b, holder) {
    var w = el("div", "tbl"), h = el("div", "h"); h.appendChild(el("b", null, b.title));
    if (b.scope) h.appendChild(el("div", null, b.scope)); w.appendChild(h);
    if (b.rows.length) {
      var sc = el("div", "sc"), t = el("table"), tr = el("tr");
      b.columns.forEach(function (c) { tr.appendChild(el("th", c.type === "text" || c.type === "date" ? "" : "n", c.label)); });
      var th = el("thead"); th.appendChild(tr); t.appendChild(th); var tb = el("tbody");
      b.rows.forEach(function (r) { var x = el("tr"); r.forEach(function (v, i) { x.appendChild(el("td", b.columns[i].type === "text" ? (i === 0 ? "d" : "") : b.columns[i].type === "date" ? "d" : "n", fmt(v, b.columns[i].type))); }); tb.appendChild(x); });
      t.appendChild(tb); sc.appendChild(t); w.appendChild(sc);
      var f = el("div", "f"); f.appendChild(el("span", null, "Tampil " + b.rows.length + " dari " + b.total + " baris" + (b.truncated ? "+" : "") + (b.hidden_cols ? ", Excel memuat semua kolom" : "")));
      var btn = el("button", "btn", "Unduh Excel"); btn.type = "button";
      btn.addEventListener("click", function () {
        btn.disabled = true; btn.textContent = "Menyiapkan...";
        call("/v1/export", { query_id: b.query_id, params: b.params || {} }).then(function (d) {
          btn.remove(); holder.appendChild(fileCard(d.block)); msgs[msgs.length - 1] && msgs[msgs.length - 1].blocks && msgs[msgs.length - 1].blocks.push(d.block); save(); scroll();
        }).catch(function (e) { btn.disabled = false; btn.textContent = "Unduh Excel"; f.appendChild(el("span", null, e.message)); });
      });
      f.appendChild(btn); w.appendChild(f);
    }
    return w;
  }
  function addUser(text) { log.appendChild(el("div", "u", text)); scroll(); }
  function addBot(m, persist) {
    var d = el("div", "b"); d.appendChild(el("div", "txt", m.reply));
    var holder = el("div"); d.appendChild(holder);
    (m.blocks || []).forEach(function (b) { holder.appendChild(b.type === "menu" ? menuCard(b) : b.type === "sop" ? sopCard(b) : b.type === "file" ? fileCard(b) : tableCard(b, holder)); });
    if (m.message_id && !/^(smalltalk|help|empty)/.test(m.intent || "") && persist !== false) {
      var fb = el("div", "fb"); fb.appendChild(el("span", null, "Membantu?"));
      [["up", 1, "Membantu"], ["down", -1, "Kurang membantu"]].forEach(function (x) {
        var bt = el("button"); bt.type = "button"; bt.innerHTML = I[x[0]]; bt.setAttribute("aria-label", x[2]); bt.title = x[2];
        bt.addEventListener("click", function () { fb.textContent = "Terima kasih atas masukannya."; call("/v1/feedback", { message_id: m.message_id, rating: x[1] }).catch(function () {}); });
        fb.appendChild(bt);
      });
      d.appendChild(fb);
    }
    log.appendChild(d); scroll(); return d;
  }
  function setChips(list) {
    chips.textContent = "";
    (list || []).forEach(function (t) { var b = el("button", null, t); b.type = "button"; b.addEventListener("click", function () { send(t); }); chips.appendChild(b); });
  }
  function welcome(name, sugg) {
    var w = el("div", "b welcome"); w.appendChild(el("h2", null, "Halo, " + (name || "").split(" ")[0] + "."));
    w.appendChild(el("p", null, "Ketik nama menu, pertanyaan SOP, atau data yang kamu cari.")); log.appendChild(w); setChips(sugg);
  }

  // ---------- Persist (sessionStorage, per user) ----------
  function key() { return "phc:" + cfg.appId + ":" + (sess && sess.user ? sess.user.name : ""); }
  function save() { try { sessionStorage.setItem(key(), JSON.stringify(msgs.slice(-30))); } catch (e) {} }
  function restore() { try { return JSON.parse(sessionStorage.getItem(key()) || "[]"); } catch (e) { return []; } }

  // ---------- Flow ----------
  function setBusy(v) { busy = v; sendBtn.disabled = v; }
  function send(text) {
    text = (text || "").trim(); if (!text || busy) return;
    lastText = text; setBusy(true); addUser(text); msgs.push({ r: "u", text: text }); chips.textContent = "";
    var ty = el("div", "b"); var dots = el("div", "typing"); dots.innerHTML = "<i></i><i></i><i></i>"; ty.appendChild(dots); log.appendChild(ty); scroll();
    call("/v1/chat", { message: text, context: ctx }).then(function (m) {
      ty.remove(); addBot(m); msgs.push({ r: "b", m: m }); save(); setChips(m.suggestions);
    }).catch(function (e) {
      ty.remove(); var m = { reply: e.status === 429 ? "Terlalu banyak permintaan. Tunggu sebentar lalu coba lagi." : (e.status === 401 || e.status === 0 || /dulu|login/.test(e.message)) ? e.message : "Layanan asisten tidak tersedia. Aplikasi tetap bisa dipakai seperti biasa.", blocks: [] };
      addBot(m, false); setChips(["Coba lagi"]); chips.firstChild.onclick = function () { chips.textContent = ""; send(lastText); };
    }).then(function () { setBusy(false); input.focus(); });
  }
  var started = false;
  function start() {
    if (started) return; started = true;
    session().then(function (s) {
      msgs = restore();
      if (!msgs.length) welcome(s.user.name, s.sugg);
      else { msgs.forEach(function (x) { if (x.r === "u") addUser(x.text); else addBot(x.m, false); }); setChips(s.sugg); }
    }).catch(function (e) { started = false; addBot({ reply: e.message || "Layanan asisten tidak tersedia.", blocks: [] }, false); });
  }
  function open() {
    panel.classList.add("open"); fab.setAttribute("aria-expanded", "true"); $(".dot").hidden = true; tip.hidden = true;
    try { sessionStorage.setItem("phc:tip", "1"); } catch (e) {} start(); setTimeout(function () { input.focus(); }, 60);
  }
  function close() { panel.classList.remove("open"); fab.setAttribute("aria-expanded", "false"); fab.focus(); }
  function toggle() { panel.classList.contains("open") ? close() : open(); }

  fab.addEventListener("click", toggle);
  $(".cls").addEventListener("click", close);
  $(".clr").addEventListener("click", function () { msgs = []; save(); log.textContent = ""; started = false; start(); });
  tip.querySelector("button").addEventListener("click", function () { tip.hidden = true; try { sessionStorage.setItem("phc:tip", "1"); } catch (e) {} });
  $("form").addEventListener("submit", function (e) { e.preventDefault(); var t = input.value; input.value = ""; send(t); });
  root.addEventListener("keydown", function (e) { if (e.key === "Escape" && panel.classList.contains("open")) { e.stopPropagation(); close(); } });

  function mount() {
    document.body.appendChild($host);
    var seen = false; try { seen = sessionStorage.getItem("phc:tip") === "1"; } catch (e) {}
    if (!seen) setTimeout(function () { if (!panel.classList.contains("open")) { tip.hidden = false; $(".dot").hidden = false; } }, 1500);
  }
  if (document.body) mount(); else document.addEventListener("DOMContentLoaded", mount);

  window.PHCAssistant = {
    __ready: true, open: open, close: close, toggle: toggle,
    sendMessage: function (t) { open(); setTimeout(function () { send(t); }, 200); },
    setContext: function (c) { ctx = c && typeof c === "object" ? c : null; }
  };
})();
