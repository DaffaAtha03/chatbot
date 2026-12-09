"""Autentikasi: launch token dari aplikasi host (Jalur B) -> session token Assistant."""
import json, time, secrets
from collections import defaultdict, deque
import jwt
from fastapi import Header, HTTPException
from config import DATA, SESSION_SECRET, SESSION_TTL, LAUNCH_MAX_AGE, FILE_URL_TTL, RATE_LIMIT_PER_MIN

APPS: dict[str, dict] = {}
_NONCES: dict[str, float] = {}
_HITS: dict[str, deque] = defaultdict(deque)

def load_apps():
    APPS.clear()
    for a in json.load(open(DATA / "apps.json", encoding="utf-8")):
        APPS[a["app_id"]] = a

def all_origins():
    return sorted({o for a in APPS.values() for o in a.get("origins", [])})

def check_origin(app_id, origin):
    if origin and origin not in APPS[app_id].get("origins", []):
        raise HTTPException(403, "Origin tidak terdaftar untuk aplikasi ini")

def verify_launch(app_id: str, token: str) -> dict:
    app = APPS.get(app_id)
    if not app or not app.get("active", True):
        raise HTTPException(401, "Aplikasi tidak terdaftar")
    key = app.get("secret") if app["alg"].startswith("HS") else app.get("public_key")
    try:
        c = jwt.decode(token, key, algorithms=[app["alg"]], leeway=5,
                       options={"require": ["exp", "iat", "sub", "app", "nonce"]})
    except jwt.PyJWTError:
        raise HTTPException(401, "Launch token tidak valid atau kedaluwarsa")
    if c["app"] != app_id or c["exp"] - c["iat"] > LAUNCH_MAX_AGE:
        raise HTTPException(401, "Launch token tidak valid")
    now = time.time()
    for n in [n for n, e in _NONCES.items() if e < now]:
        _NONCES.pop(n, None)
    if c["nonce"] in _NONCES:
        raise HTTPException(401, "Launch token sudah dipakai")
    _NONCES[c["nonce"]] = now + LAUNCH_MAX_AGE + 10
    return c

def issue_session(c: dict, app_id: str) -> str:
    now = int(time.time())
    return jwt.encode({"typ": "session", "sub": c["sub"], "name": c.get("name") or c["sub"], "roles": list(c.get("roles", [])),
                       "unit": c.get("unit"), "app": app_id, "iat": now, "exp": now + SESSION_TTL}, SESSION_SECRET, algorithm="HS256")

def current_user(authorization: str | None = Header(default=None)) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Butuh sesi")
    try:
        c = jwt.decode(authorization[7:], SESSION_SECRET, algorithms=["HS256"], options={"require": ["exp", "sub"]})
    except jwt.PyJWTError:
        raise HTTPException(401, "Sesi berakhir")
    if c.get("typ") != "session" or c.get("app") not in APPS:
        raise HTTPException(401, "Sesi tidak valid")
    return c

def rate_limit(sub: str):
    q, now = _HITS[sub], time.time()
    while q and q[0] < now - 60:
        q.popleft()
    if len(q) >= RATE_LIMIT_PER_MIN:
        raise HTTPException(429, "Terlalu banyak permintaan, coba lagi sebentar")
    q.append(now)

def sign_file(fid: str, name: str, sub: str) -> str:
    return jwt.encode({"typ": "file", "fid": fid, "name": name, "sub": sub, "exp": int(time.time()) + FILE_URL_TTL},
                      SESSION_SECRET, algorithm="HS256")

def read_file_token(t: str, fid: str) -> dict:
    try:
        c = jwt.decode(t, SESSION_SECRET, algorithms=["HS256"], options={"require": ["exp"]})
    except jwt.PyJWTError:
        raise HTTPException(403, "Tautan unduhan kedaluwarsa")
    if c.get("typ") != "file" or c.get("fid") != fid:
        raise HTTPException(403, "Tautan unduhan tidak valid")
    return c
