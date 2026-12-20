"""Accounts, password hashing, login sessions and brute-force protection."""
import base64
import hashlib
import hmac
import re
import secrets
import threading
import time
from datetime import timedelta

from fastapi import Depends, Header, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .database import get_db
from .models import AuthSession, Case, User, now_utc

ITERATIONS = 240_000
SESSION_HOURS = 12
MAX_FAILS, LOCK_MINUTES = 5, 15
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)+$")
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z .'\-]{0,79}$")
PLACE_RE = re.compile(r"^[A-Za-z][A-Za-z .,'()\-]{1,79}$")


# ---------------------------------------------------------------- passwords
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt_b64, hash_b64 = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt_b64), int(iters))
        return algo == "pbkdf2_sha256" and hmac.compare_digest(dk, base64.b64decode(hash_b64))
    except (ValueError, TypeError):
        return False


def password_problem(pw: str) -> str | None:
    if len(pw) < 8:
        return "Password must be at least 8 characters."
    if not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        return "Password must contain at least one letter and one number."
    if len(pw) > 128:
        return "Password is too long."
    return None


# ---------------------------------------------------------------- request models
class RegisterIn(BaseModel):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=1, max_length=128)
    confirm_password: str = Field(min_length=1, max_length=128)
    country: str = Field(min_length=2, max_length=80)
    state: str = Field(min_length=2, max_length=80)
    city: str = Field(min_length=2, max_length=80)

    @field_validator("first_name", "last_name")
    @classmethod
    def _name(cls, v):
        v = " ".join(v.split())
        if not NAME_RE.match(v):
            raise ValueError("Names may only contain letters, spaces, dots, hyphens and apostrophes.")
        return v

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        v = v.strip().lower()
        if not EMAIL_RE.match(v):
            raise ValueError("Please enter a valid email address.")
        return v

    @field_validator("country", "state", "city")
    @classmethod
    def _place(cls, v):
        v = " ".join(v.split())
        if not PLACE_RE.match(v):
            raise ValueError("Country, state and city may only contain letters and spaces.")
        return v

    @model_validator(mode="after")
    def _passwords(self):
        problem = password_problem(self.password)
        if problem:
            raise ValueError(problem)
        if self.password != self.confirm_password:
            raise ValueError("Password and confirm password do not match.")
        return self


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


# ---------------------------------------------------------------- brute-force protection (per email, in memory)
_fails: dict[str, list[float]] = {}
_fail_lock = threading.Lock()


def locked_for(email: str) -> int:
    """Seconds the account is still locked, 0 if not locked."""
    with _fail_lock:
        now = time.time()
        recent = [t for t in _fails.get(email, []) if now - t < LOCK_MINUTES * 60]
        _fails[email] = recent
        if len(recent) >= MAX_FAILS:
            return int(LOCK_MINUTES * 60 - (now - recent[-MAX_FAILS]))
        return 0


def record_fail(email: str) -> int:
    with _fail_lock:
        _fails.setdefault(email, []).append(time.time())
        return MAX_FAILS - len(_fails[email])


def clear_fails(email: str) -> None:
    with _fail_lock:
        _fails.pop(email, None)


# ---------------------------------------------------------------- sessions
def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db: Session, user: User) -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    expires = now_utc() + timedelta(hours=SESSION_HOURS)
    db.add(AuthSession(user_id=user.id, token_hash=_token_hash(token), expires_at=expires))
    user.last_login_at = now_utc()
    db.commit()
    return token, expires.isoformat() + "Z"


def revoke_session(db: Session, token: str) -> None:
    db.execute(update(AuthSession).where(AuthSession.token_hash == _token_hash(token)).values(revoked=1))
    db.commit()


def _bearer(authorization: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


def current_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> User:
    token = _bearer(authorization)
    if not token:
        raise HTTPException(401, "Please log in.")
    s = db.execute(select(AuthSession).where(AuthSession.token_hash == _token_hash(token))).scalar_one_or_none()
    if not s or s.revoked or s.expires_at < now_utc():
        raise HTTPException(401, "Your session has expired. Please log in again.")
    user = db.get(User, s.user_id)
    if not user:
        raise HTTPException(401, "Account not found. Please log in again.")
    return user


def current_token(authorization: str | None = Header(default=None)) -> str | None:
    return _bearer(authorization)


def display_name(user: User) -> str:
    return f"{user.first_name} {user.last_name}"


def user_dict(user: User) -> dict:
    return {"id": user.id, "first_name": user.first_name, "last_name": user.last_name, "name": display_name(user),
            "email": user.email, "country": user.country, "state": user.state, "city": user.city,
            "created_at": user.created_at.isoformat() + "Z"}


def claim_orphan_cases(db: Session, user: User) -> int:
    """Cases created before accounts existed are given to the first account that registers."""
    orphans = db.execute(select(Case).where(Case.owner_id.is_(None))).scalars().all()
    for c in orphans:
        c.owner_id = user.id
    db.commit()
    return len(orphans)
