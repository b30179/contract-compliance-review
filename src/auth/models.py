"""Authentication v2 tables, deliberately outside the W4 business metadata."""
from __future__ import annotations

from sqlalchemy import ForeignKey, Index, Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from src.persistence.models import User


class SecurityBase(DeclarativeBase):
    pass


class AuthUserState(SecurityBase):
    __tablename__ = "auth_user_state"
    user_id: Mapped[str] = mapped_column(ForeignKey(User.id), primary_key=True)
    verified_email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    email_verified_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)
    credentials_version: Mapped[int] = mapped_column(Integer, default=1)
    updated_at_utc: Mapped[str] = mapped_column(String(40))


class AuthSession(SecurityBase):
    __tablename__ = "auth_sessions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey(User.id), index=True)
    credentials_version: Mapped[int] = mapped_column(Integer)
    created_at_utc: Mapped[str] = mapped_column(String(40))
    expires_at_utc: Mapped[str] = mapped_column(String(40))
    revoked_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)


class AuthToken(SecurityBase):
    __tablename__ = "auth_tokens"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey(User.id), index=True)
    purpose: Mapped[str] = mapped_column(String(24))
    session_id: Mapped[str | None] = mapped_column(ForeignKey(AuthSession.id), nullable=True, index=True)
    email_snapshot: Mapped[str | None] = mapped_column(String(254), nullable=True)
    credentials_version: Mapped[int] = mapped_column(Integer)
    created_at_utc: Mapped[str] = mapped_column(String(40))
    expires_at_utc: Mapped[str] = mapped_column(String(40))
    consumed_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)
    replacement_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    delivery_status: Mapped[str] = mapped_column(String(24))
    __table_args__ = (Index("ix_auth_challenge_window", "user_id", "purpose", "created_at_utc"),)
