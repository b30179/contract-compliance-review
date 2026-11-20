"""Additive tables for saved comparisons and human reviews of findings."""
from sqlalchemy import ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .models import Review, ReviewFinding, User
from .schema import model_checksum


class ReviewWorkflowBase(DeclarativeBase):
    pass


class ReviewComparison(ReviewWorkflowBase):
    __tablename__ = "review_comparisons"

    left_review_id: Mapped[str] = mapped_column(ForeignKey(Review.id), primary_key=True)
    right_review_id: Mapped[str] = mapped_column(ForeignKey(Review.id), primary_key=True)
    result_json: Mapped[dict] = mapped_column(JSON)
    created_at_utc: Mapped[str] = mapped_column(String(40))


class FindingReview(ReviewWorkflowBase):
    __tablename__ = "finding_reviews"

    finding_id: Mapped[int] = mapped_column(Integer, ForeignKey(ReviewFinding.id), primary_key=True,
                                          autoincrement=False)
    reviewer_user_id: Mapped[str] = mapped_column(ForeignKey(User.id))
    note: Mapped[str] = mapped_column(Text)
    created_at_utc: Mapped[str] = mapped_column(String(40))
    updated_at_utc: Mapped[str] = mapped_column(String(40))


WORKFLOW_VERSION = 4  # Version 3 is the legacy business metadata upgrade.
WORKFLOW_CHECKSUM = model_checksum(ReviewWorkflowBase.metadata)
