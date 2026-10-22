"""Password hashing, environment-configured JWT and database-free anonymous IDs."""
from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import os
import re
import secrets
from uuid import uuid4

import jwt
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from src.persistence.database import Database, StoreError, utc_now
from src.persistence.models import User
from src.persistence.repository import Principal


def hash_password(password: str) -> str:
    """Store a salted scrypt digest; no plaintext/reversible password storage."""
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1,
                            dklen=64, maxmem=64 * 1024 * 1024)
    return "scrypt$16384$8$1$" + base64.b64encode(salt).decode("ascii") + "$" + base64.b64encode(digest).decode("ascii")


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, n, r, p, salt, expected = stored.split("$")
        if (algorithm, n, r, p) != ("scrypt", "16384", "8", "1"):
            return False
        decoded_salt = base64.b64decode(salt, validate=True)
        decoded_digest = base64.b64decode(expected, validate=True)
        if len(decoded_salt) != 16 or len(decoded_digest) != 64:
            return False
        actual = hashlib.scrypt(password.encode("utf-8"), salt=decoded_salt, n=16384, r=8, p=1,
                                dklen=64, maxmem=64 * 1024 * 1024)
        return hmac.compare_digest(actual, decoded_digest)
    except (ValueError, TypeError, AttributeError):
        return False


class AuthService:
    def __init__(self, database: Database, *, jwt_secret=None):
        self.db = database
        self._jwt_secret = (os.environ.get("CONTRACT_REVIEW_JWT_SECRET")
                            if jwt_secret is None else jwt_secret)
        self.expires_in = 8 * 60 * 60

    @staticmethod
    def new_anonymous():
        raw = secrets.token_urlsafe(32)
        return AuthService.anonymous_principal(raw), raw

    @staticmethod
    def anonymous_principal(raw_token):
        if not isinstance(raw_token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{40,128}", raw_token):
            raise StoreError(401, "invalid_anonymous_session", "匿名会话无效，请刷新页面创建新会话。")
        return Principal("anonymous", hashlib.sha256(raw_token.encode("ascii")).hexdigest())

    def _secret(self):
        if not isinstance(self._jwt_secret, str) or len(self._jwt_secret.encode("utf-8")) < 32:
            raise StoreError(503, "authentication_unconfigured", "未配置足够强度的专用 JWT 环境密钥；匿名审查仍可使用。")
        return self._jwt_secret

    @staticmethod
    def _email(value):
        if not isinstance(value, str):
            raise StoreError(422, "invalid_email", "请填写有效邮箱。")
        normalized = value.strip().casefold()
        if len(normalized) > 254 or not re.fullmatch(r"[^\s@]{1,64}@[^\s@.]+(?:\.[^\s@.]+)+", normalized):
            raise StoreError(422, "invalid_email", "请填写有效邮箱。")
        return normalized

    @staticmethod
    def _password(value):
        if not isinstance(value, str) or not 8 <= len(value) <= 128:
            raise StoreError(422, "invalid_password", "密码长度须为8至128个字符。")
        return value

    @staticmethod
    def _user_dict(user):
        return {"id": user.id, "email": user.email, "created_at_utc": user.created_at_utc,
                "kind": "user", "email_verified": False}

    def _login_result(self, user):
        now = datetime.now(timezone.utc)
        token = jwt.encode({"sub": user.id, "kind": "user", "iat": now,
                            "exp": now + timedelta(seconds=self.expires_in),
                            "iss": "contract-review-local", "aud": "contract-review"},
                           self._secret(), algorithm="HS256")
        return {"user": self._user_dict(user), "access_token": token,
                "token_type": "bearer", "expires_in": self.expires_in}

    def register(self, email, password):
        self._secret()  # Fail before collecting persistent credentials if login is unavailable.
        email, password = self._email(email), self._password(password)
        digest = hash_password(password)
        with self.db.write_lock, self.db.session() as session:
            if session.scalar(select(User.id).where(User.email == email)):
                raise StoreError(409, "email_registered", "该邮箱已注册。")
            user = User(id=str(uuid4()), email=email, password_hash=digest, created_at_utc=utc_now())
            session.add(user)
            try:
                session.flush()
            except IntegrityError:
                raise StoreError(409, "email_registered", "该邮箱已注册。") from None
            return self._login_result(user)

    def login(self, email, password):
        self._secret()
        email = self._email(email)
        if not isinstance(password, str) or len(password) > 128:
            raise StoreError(401, "invalid_credentials", "邮箱或密码不正确。")
        with self.db.session() as session:
            user = session.scalar(select(User).where(User.email == email))
            # Equal-cost digest work also applies when an account is not present.
            if user is None:
                hash_password(password)
                raise StoreError(401, "invalid_credentials", "邮箱或密码不正确。")
            if not verify_password(password, user.password_hash):
                raise StoreError(401, "invalid_credentials", "邮箱或密码不正确。")
            return self._login_result(user)

    def authenticate(self, access_token):
        if not isinstance(access_token, str) or len(access_token) > 4096:
            raise StoreError(401, "invalid_token", "登录会话无效或已过期，请重新登录。")
        try:
            claims = jwt.decode(access_token, self._secret(), algorithms=["HS256"],
                                issuer="contract-review-local", audience="contract-review",
                                options={"require": ["exp", "iat", "sub", "kind"]})
            if claims["kind"] != "user" or not isinstance(claims["sub"], str):
                raise jwt.InvalidTokenError()
            return Principal("user", claims["sub"])
        except jwt.InvalidTokenError:
            raise StoreError(401, "invalid_token", "登录会话无效或已过期，请重新登录。") from None

    def public_user(self, principal):
        if principal.kind != "user":
            return {"kind": principal.kind, "id": principal.id}
        with self.db.session() as session:
            user = session.get(User, principal.id)
            if user is None:
                raise StoreError(401, "user_not_found", "登录用户已不存在，请重新登录。")
            return self._user_dict(user)
