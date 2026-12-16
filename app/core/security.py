import json
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from hashlib import sha256
from hmac import compare_digest, digest
from secrets import token_urlsafe
from urllib.parse import parse_qsl

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException, Request
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from ..database import utcnow
from ..models import Administrator, AdminSession, RateBucket

PASSWORDS = PasswordHasher()

@lru_cache
def dummy_hash():
    return PASSWORDS.hash(token_urlsafe(32))

def verify_password(stored, password):
    try:
        return PASSWORDS.verify(stored, password)
    except (VerificationError, InvalidHashError):
        return False

def keyed(secret, value):
    return digest(secret.encode(), value.encode(), "sha256").hex()

def csrf_token(request):
    if "csrf" not in request.session:
        request.session["csrf"] = token_urlsafe(32)
    return request.session["csrf"]

def check_csrf(request, submitted):
    expected = request.session.get("csrf")
    if not isinstance(submitted, str) or not submitted.isascii() or not expected or not compare_digest(expected, submitted):
        raise HTTPException(403)

async def form_data(request: Request):
    media = request.headers.get("content-type", "").split(";")[0].strip()
    if media not in {"application/json", "application/x-www-form-urlencoded"}:
        raise HTTPException(415, "Send a URL-encoded form or JSON object.")
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > 8192:
            raise HTTPException(413, "The request is too large.")
    try:
        data = json.loads(raw) if media == "application/json" else dict(parse_qsl(
            raw.decode(), keep_blank_values=True, max_num_fields=30,
        ))
    except (ValueError, UnicodeError):
        raise HTTPException(400, "Invalid request data.") from None
    if not isinstance(data, dict):
        raise HTTPException(400, "Send a single object.")
    return data

def rate_limit(db, request, action, limit, window=900):
    now = utcnow()
    index = int(now.timestamp()) // window
    client = request.client.host if request.client else "unknown"
    key = keyed(request.app.state.settings.secret_key, f"{action}:{client}:{index}")
    expiry = datetime.fromtimestamp((index + 1) * window, timezone.utc)
    insert = sqlite_insert if db.bind.dialect.name == "sqlite" else postgres_insert
    stmt = insert(RateBucket).values(key=key, hits=1, expires_at=expiry)
    stmt = stmt.on_conflict_do_update(
        index_elements=[RateBucket.key], set_={"hits": RateBucket.hits + 1},
        where=RateBucket.hits < limit,
    ).returning(RateBucket.hits)
    allowed = db.scalar(stmt)
    db.commit()
    if allowed is None:
        retry = max(1, int((expiry - now).total_seconds()) + 1)
        raise HTTPException(429, "Too many attempts. Please try again later.", headers={"Retry-After": str(retry)})

def session_hash(token):
    return sha256(token.encode()).hexdigest()

def current_admin(request, db):
    token = request.session.get("admin")
    if not token:
        return None
    return db.scalar(select(Administrator).join(AdminSession, AdminSession.admin_id == Administrator.id).where(
        AdminSession.token_hash == session_hash(token),
        AdminSession.expires_at > utcnow(),
        Administrator.role == "administrator",
    ))

def revoke_admin_session(request, db):
    token = request.session.get("admin")
    if token:
        db.execute(delete(AdminSession).where(AdminSession.token_hash == session_hash(token)))
    request.session.clear()

def start_admin_session(request, db, admin):
    revoke_admin_session(request, db)
    token = token_urlsafe(40)
    db.add(AdminSession(
        token_hash=session_hash(token), admin_id=admin.id,
        expires_at=utcnow() + timedelta(minutes=request.app.state.settings.session_minutes),
    ))
    if PASSWORDS.check_needs_rehash(admin.password_hash):
        return token, True
    return token, False
