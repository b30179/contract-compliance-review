"""Password hashing, environment-configured JWT and database-free anonymous IDs."""
from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import math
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
from .models import AuthSession, AuthToken, AuthUserState
from .security import auth_security_health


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
    def __init__(self, database: Database, *, jwt_secret=None, mailer=None, now=None):
        self.db = database
        self._jwt_secret = (os.environ.get("CONTRACT_REVIEW_JWT_SECRET")
                            if jwt_secret is None else jwt_secret)
        self.expires_in = 8 * 60 * 60
        self.access_expires_in = 15 * 60
        self.refresh_expires_in = 30 * 24 * 60 * 60
        self.verification_expires_in = 24 * 60 * 60
        self.reset_expires_in = 30 * 60
        self.request_cooldown_seconds = 60
        self.max_requests_per_hour = 5
        self._clock = now or (lambda: datetime.now(timezone.utc))
        if mailer is None:
            from src.notify.mail import SMTPMailer
            mailer = SMTPMailer.from_environment()
        self.mailer = mailer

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

    def _now(self):
        value = self._clock()
        if value.tzinfo is None:
            raise ValueError("Authentication clock must be timezone-aware")
        return value.astimezone(timezone.utc)

    def security_status(self):
        return {**auth_security_health(self.db), "mail": self._mail_status(),
                "access_ttl_seconds": self.access_expires_in,
                "refresh_absolute_ttl_seconds": self.refresh_expires_in,
                "legacy_policy": "v2未迁移保留8小时短会话；v2启用后无sid的旧JWT须重新登录。"}

    def _enabled(self):
        status = auth_security_health(self.db)
        if status["status"] == "ready":
            return True
        if status["status"] == "migration_required":
            return False
        raise StoreError(503, "auth_security_unavailable", "认证安全状态无法核验，拒绝降级登录策略。")

    def _require_v2(self):
        if not self._enabled():
            raise StoreError(503, "auth_migration_required", "认证v2尚未启用；须经授权显式迁移后使用验证、重置或刷新。")

    def _mail_status(self):
        try:
            status = self.mailer.status()
            ready = isinstance(status, dict) and status.get("status") == "ready"
            return {"status": "ready" if ready else "not_configured", "configured": ready,
                    "message": "邮件服务已配置。" if ready else "邮件服务未配置或未获发送授权，未发送邮件。"}
        except Exception:
            return {"status": "unavailable", "configured": False, "message": "邮件服务暂不可用，未发送邮件。"}

    @staticmethod
    def _user_dict(user, state=None):
        return {"id": user.id, "email": user.email, "created_at_utc": user.created_at_utc,
                "kind": "user", "email_verified": bool(state and state.email_verified_at_utc
                    and state.verified_email == user.email)}

    def _state(self, session, user):
        state = session.scalar(select(AuthUserState).where(AuthUserState.user_id == user.id).with_for_update())
        if state is None:
            state = AuthUserState(user_id=user.id, credentials_version=1,
                                  updated_at_utc=self._now().isoformat())
            session.add(state)
            session.flush()
        return state

    @staticmethod
    def _token_hash(raw):
        if not isinstance(raw, str) or not re.fullmatch(r"[A-Za-z0-9_-]{40,128}", raw):
            raise StoreError(400, "invalid_or_expired_token", "令牌无效、已过期或已使用。")
        return hashlib.sha256(raw.encode("ascii")).hexdigest()

    def _access(self, user, state=None, active_session=None):
        now = self._now()
        lifetime = self.access_expires_in if active_session else self.expires_in
        claims = {"sub": user.id, "kind": "user", "iat": now,
                  "exp": now + timedelta(seconds=lifetime),
                  "iss": "contract-review-local", "aud": "contract-review"}
        if active_session:
            claims.update(sid=active_session.id, credentials_version=state.credentials_version)
        token = jwt.encode(claims, self._secret(), algorithm="HS256")
        return {"user": self._user_dict(user, state), "access_token": token,
                "token_type": "bearer", "expires_in": lifetime}

    def _refresh_record(self, session, user, state, active_session):
        raw = secrets.token_urlsafe(32)
        now = self._now()
        record = AuthToken(token_hash=self._token_hash(raw), user_id=user.id, purpose="refresh",
            session_id=active_session.id, credentials_version=state.credentials_version,
            created_at_utc=now.isoformat(), expires_at_utc=active_session.expires_at_utc,
            delivery_status="not_applicable")
        session.add(record)
        return raw, record

    def _login_result(self, session, user, enabled):
        if not enabled:
            return self._access(user)
        state = self._state(session, user)
        now = self._now()
        active_session = AuthSession(id=str(uuid4()), user_id=user.id,
            credentials_version=state.credentials_version, created_at_utc=now.isoformat(),
            expires_at_utc=(now + timedelta(seconds=self.refresh_expires_in)).isoformat())
        session.add(active_session)
        session.flush()
        raw, _ = self._refresh_record(session, user, state, active_session)
        return {**self._access(user, state, active_session), "refresh_token": raw,
                "refresh_expires_in": self.refresh_expires_in}

    def register(self, email, password):
        self._secret()  # Fail before collecting persistent credentials if login is unavailable.
        enabled = self._enabled()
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
            return self._login_result(session, user, enabled)

    def login(self, email, password):
        self._secret()
        enabled = self._enabled()
        email = self._email(email)
        if not isinstance(password, str) or len(password) > 128:
            raise StoreError(401, "invalid_credentials", "邮箱或密码不正确。")
        with self.db.write_lock, self.db.session() as session:
            user = session.scalar(select(User).where(User.email == email).with_for_update())
            # Equal-cost digest work also applies when an account is not present.
            if user is None:
                hash_password(password)
                raise StoreError(401, "invalid_credentials", "邮箱或密码不正确。")
            if not verify_password(password, user.password_hash):
                raise StoreError(401, "invalid_credentials", "邮箱或密码不正确。")
            return self._login_result(session, user, enabled)

    def _decode(self, access_token, *, allow_expired=False):
        if not isinstance(access_token, str) or len(access_token) > 4096:
            raise StoreError(401, "invalid_token", "登录会话无效或已过期，请重新登录。")
        try:
            claims = jwt.decode(access_token, self._secret(), algorithms=["HS256"],
                                issuer="contract-review-local", audience="contract-review",
                                options={"require": ["exp", "iat", "sub", "kind"],
                                         "verify_exp": False, "verify_iat": False})
            if claims["kind"] != "user" or not isinstance(claims["sub"], str):
                raise jwt.InvalidTokenError()
            if (type(claims["exp"]) not in {int, float} or type(claims["iat"]) not in {int, float}
                    or not math.isfinite(claims["exp"]) or not math.isfinite(claims["iat"])
                    or claims["iat"] > self._now().timestamp() + 1
                    or (not allow_expired and claims["exp"] <= self._now().timestamp())):
                raise jwt.InvalidTokenError()
            return claims
        except jwt.InvalidTokenError:
            raise StoreError(401, "invalid_token", "登录会话无效或已过期，请重新登录。") from None

    def authenticate(self, access_token):
        claims = self._decode(access_token)
        if self._enabled():
            if not isinstance(claims.get("sid"), str):
                raise StoreError(401, "login_policy_changed", "登录策略已更新，请重新登录。")
            with self.db.session() as session:
                active = session.get(AuthSession, claims["sid"])
                state = session.get(AuthUserState, claims["sub"])
                if (active is None or state is None or type(claims.get("credentials_version")) is not int
                        or active.user_id != claims["sub"]
                        or active.revoked_at_utc or datetime.fromisoformat(active.expires_at_utc) <= self._now()
                        or active.credentials_version != state.credentials_version
                        or claims.get("credentials_version") != state.credentials_version
                        or session.get(User, claims["sub"]) is None):
                    raise StoreError(401, "invalid_token", "登录会话无效或已过期，请重新登录。")
        return Principal("user", claims["sub"])

    def public_user(self, principal):
        if principal.kind != "user":
            return {"kind": principal.kind, "id": principal.id}
        enabled = self._enabled()
        with self.db.session() as session:
            user = session.get(User, principal.id)
            if user is None:
                raise StoreError(401, "user_not_found", "登录用户已不存在，请重新登录。")
            return self._user_dict(user, session.get(AuthUserState, user.id) if enabled else None)

    def _challenge(self, user_id, purpose):
        """Persist only a digest; the raw value goes exclusively to the mailer."""
        raw = secrets.token_urlsafe(32)
        now = self._now()
        with self.db.write_lock, self.db.session() as session:
            user = session.scalar(select(User).where(User.id == user_id).with_for_update())
            if user is None:
                return {"status": "accepted", "message": "请求已受理。"}
            state = self._state(session, user)
            if purpose == "email_verify" and state.email_verified_at_utc and state.verified_email == user.email:
                return {"status": "already_verified", "message": "当前邮箱已经验证。"}
            recent = list(session.scalars(select(AuthToken).where(AuthToken.user_id == user.id,
                AuthToken.purpose == purpose,
                AuthToken.created_at_utc >= (now - timedelta(hours=1)).isoformat())))
            if (len(recent) >= self.max_requests_per_hour or any(
                    datetime.fromisoformat(row.created_at_utc) > now - timedelta(seconds=self.request_cooldown_seconds)
                    for row in recent)):
                raise StoreError(429, "challenge_rate_limited", "请求过于频繁，请稍后再试。")
            expires = self.verification_expires_in if purpose == "email_verify" else self.reset_expires_in
            record = AuthToken(token_hash=self._token_hash(raw), user_id=user.id, purpose=purpose,
                email_snapshot=user.email, credentials_version=state.credentials_version,
                created_at_utc=now.isoformat(), expires_at_utc=(now + timedelta(seconds=expires)).isoformat(),
                delivery_status="pending")
            session.add(record)
            recipient = user.email
        link = "http://127.0.0.1:" + str(self._local_port()) + "/account/security#purpose=" + purpose + "&token=" + raw
        subject = "合同审查系统：邮箱验证" if purpose == "email_verify" else "合同审查系统：重置密码"
        body = "这是本机合同审查系统的一次性安全链接，请在运行本机服务的设备浏览器打开。\n" + link + "\n链接有时限且只能使用一次；若非本人请求，请忽略。"
        try:
            delivered = self.mailer.send(recipient, subject, body)
            accepted = (isinstance(delivered, dict) and delivered.get("status") == "sent"
                        and delivered.get("accepted", True) is True)
        except Exception:
            accepted = False
        finally:
            del raw, body, link
        with self.db.write_lock, self.db.session() as session:
            saved = session.get(AuthToken, record.token_hash)
            if saved is not None:
                saved.delivery_status = "sent" if accepted else "failed"
                if not accepted:
                    saved.consumed_at_utc = self._now().isoformat()
        return {"status": "sent" if accepted else "unavailable",
                "message": "验证邮件已交付SMTP，请查收。" if accepted else "邮件未发送成功，未验证邮箱；请稍后重新申请。"}

    @staticmethod
    def _local_port():
        try:
            value = int(os.environ.get("CONTRACT_REVIEW_PORT", "17860"))
            return value if 1024 <= value <= 65535 else 17860
        except ValueError:
            return 17860

    def request_email_verification(self, principal):
        self._require_v2()
        if not isinstance(principal, Principal) or principal.kind != "user":
            raise StoreError(401, "login_required", "请先登录后申请邮箱验证。")
        mail = self._mail_status()
        if mail["status"] != "ready":
            return {"status": "not_configured", "message": mail["message"]}
        return self._challenge(principal.id, "email_verify")

    def request_password_reset(self, email):
        self._require_v2()
        email = self._email(email)
        mail = self._mail_status()
        result = {"status": "accepted" if mail["status"] == "ready" else "not_configured",
                  "message": "若账户存在且邮件服务可用，将发送重置说明；未配置邮件时不会发送。"}
        if mail["status"] != "ready":
            return result
        with self.db.session() as session:
            identifier = session.scalar(select(User.id).where(User.email == email))
        if identifier:
            try:
                self._challenge(identifier, "password_reset")
            except StoreError:
                # The public reset-request shape must not disclose account existence,
                # per-account cooldown or a delivery bookkeeping failure.
                pass
        return result

    def _locked_challenge(self, session, token, purpose):
        digest = self._token_hash(token)
        peek = session.get(AuthToken, digest)
        if peek is None or peek.purpose != purpose:
            raise StoreError(400, "invalid_or_expired_token", "令牌无效、已过期或已使用。")
        user = session.scalar(select(User).where(User.id == peek.user_id).with_for_update())
        state = session.scalar(select(AuthUserState).where(AuthUserState.user_id == peek.user_id).with_for_update())
        record = session.scalar(select(AuthToken).where(AuthToken.token_hash == digest).with_for_update()
                                .execution_options(populate_existing=True))
        if (user is None or state is None or record is None or record.consumed_at_utc
                or record.delivery_status != "sent" or datetime.fromisoformat(record.expires_at_utc) <= self._now()
                or record.email_snapshot != user.email or record.credentials_version != state.credentials_version):
            raise StoreError(400, "invalid_or_expired_token", "令牌无效、已过期或已使用。")
        return user, state, record

    def verify_email(self, token):
        self._require_v2()
        with self.db.write_lock, self.db.session() as session:
            user, state, record = self._locked_challenge(session, token, "email_verify")
            now = self._now().isoformat()
            record.consumed_at_utc = now
            state.verified_email, state.email_verified_at_utc, state.updated_at_utc = user.email, now, now
            return {"status": "verified", "user": self._user_dict(user, state)}

    def reset_password(self, token, password):
        self._require_v2()
        password = self._password(password)
        with self.db.write_lock, self.db.session() as session:
            user, state, record = self._locked_challenge(session, token, "password_reset")
            now = self._now().isoformat()
            user.password_hash = hash_password(password)
            state.credentials_version += 1
            state.updated_at_utc = now
            record.consumed_at_utc = now
            for active in session.scalars(select(AuthSession).where(AuthSession.user_id == user.id).with_for_update()):
                active.revoked_at_utc = now
            for issued in session.scalars(select(AuthToken).where(AuthToken.user_id == user.id,
                    AuthToken.consumed_at_utc.is_(None)).with_for_update()):
                issued.consumed_at_utc = now
            return {"status": "password_reset", "message": "密码已重置，旧登录会话已撤销，请重新登录。"}

    def refresh(self, refresh_token):
        self._require_v2()
        try:
            digest = self._token_hash(refresh_token)
        except StoreError:
            raise StoreError(401, "invalid_refresh_token", "刷新凭据无效或已失效，请重新登录。") from None
        error, result = None, None
        with self.db.write_lock, self.db.session() as session:
            peek = session.get(AuthToken, digest)
            user = (session.scalar(select(User).where(User.id == peek.user_id).with_for_update())
                    if peek is not None and peek.purpose == "refresh" else None)
            state = session.get(AuthUserState, user.id) if user else None
            active = (session.scalar(select(AuthSession).where(AuthSession.id == peek.session_id).with_for_update())
                      if user else None)
            record = (session.scalar(select(AuthToken).where(AuthToken.token_hash == digest).with_for_update()
                                    .execution_options(populate_existing=True))
                      if user else None)
            valid = (user is not None and state is not None and active is not None and record is not None
                and active.user_id == user.id and not active.revoked_at_utc
                and datetime.fromisoformat(active.expires_at_utc) > self._now()
                and datetime.fromisoformat(record.expires_at_utc) > self._now()
                and record.credentials_version == state.credentials_version == active.credentials_version)
            if record is not None and record.consumed_at_utc:
                if active is not None:
                    active.revoked_at_utc = self._now().isoformat()
                error = StoreError(401, "refresh_replay", "刷新凭据已使用，会话已撤销，请重新登录。")
            elif not valid:
                error = StoreError(401, "invalid_refresh_token", "刷新凭据无效或已失效，请重新登录。")
            else:
                raw, replacement = self._refresh_record(session, user, state, active)
                record.consumed_at_utc = self._now().isoformat()
                record.replacement_hash = replacement.token_hash
                seconds = max(0, int((datetime.fromisoformat(active.expires_at_utc) - self._now()).total_seconds()))
                result = {**self._access(user, state, active), "refresh_token": raw, "refresh_expires_in": seconds}
        # Replay revocation commits before rejection; raising inside would roll it back.
        if error is not None:
            raise error
        return result

    def logout(self, access_token=None, refresh_token=None):
        if not self._enabled():
            return {"status": "logged_out", "revoked_sessions": 0,
                    "message": "旧短会话仅清除浏览器凭据；认证v2尚未启用。"}
        ids = set()
        if access_token:
            try:
                claims = self._decode(access_token, allow_expired=True)
                if isinstance(claims.get("sid"), str):
                    ids.add((claims["sid"], claims["sub"]))
            except StoreError:
                pass
        if refresh_token:
            try:
                digest = self._token_hash(refresh_token)
                with self.db.session() as session:
                    record = session.get(AuthToken, digest)
                    if record is not None and record.purpose == "refresh":
                        ids.add((record.session_id, record.user_id))
            except StoreError:
                pass
        count = 0
        with self.db.write_lock, self.db.session() as session:
            now = self._now().isoformat()
            for identifier, user_id in sorted(ids):
                active = session.scalar(select(AuthSession).where(AuthSession.id == identifier).with_for_update())
                if active is not None and active.user_id == user_id and not active.revoked_at_utc:
                    active.revoked_at_utc = now
                    count += 1
        return {"status": "logged_out", "revoked_sessions": count, "message": "当前登录会话已退出。"}
