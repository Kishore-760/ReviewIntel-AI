from datetime import datetime

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    JSON,
    Index,
    String,
    Table,
    Column,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKey
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.analysis import AnalysisJob
    from app.models.insight import AIInsight
    from app.models.sentiment import SentimentResult


review_category_links = Table(
    "review_category_links",
    Base.metadata,
    Column("review_id", ForeignKey("reviews.id", ondelete="CASCADE"), primary_key=True),
    Column("category_id", ForeignKey("review_categories.id", ondelete="CASCADE"), primary_key=True),
)


class ReviewSource(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "review_sources"
    __table_args__ = (UniqueConstraint("analysis_id", "platform", name="uq_source_analysis_platform"),)

    analysis_id: Mapped[str] = mapped_column(ForeignKey("analysis_jobs.id", ondelete="CASCADE"), index=True)
    platform: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    reviews_found: Mapped[int] = mapped_column(default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text)
    metadata_json: Mapped[dict[str, object]] = mapped_column("metadata", JSON, default=dict, nullable=False)

    analysis: Mapped["AnalysisJob"] = relationship(back_populates="sources")
    reviews: Mapped[list["Review"]] = relationship(back_populates="source")


class Review(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "reviews"
    __table_args__ = (
        UniqueConstraint("source_id", "fingerprint", name="uq_review_source_fingerprint"),
        UniqueConstraint("source_id", "external_review_id", name="uq_review_source_external_id"),
        Index("ix_review_analysis_created", "analysis_id", "review_date"),
    )

    analysis_id: Mapped[str] = mapped_column(ForeignKey("analysis_jobs.id", ondelete="CASCADE"), index=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("review_sources.id", ondelete="CASCADE"), index=True)
    external_review_id: Mapped[str | None] = mapped_column(String(256))
    fingerprint: Mapped[str] = mapped_column(String(128), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    rating: Mapped[float | None] = mapped_column(Float)
    review_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    product_version: Mapped[str | None] = mapped_column(String(80))
    review_url: Mapped[str | None] = mapped_column(String(2048))
    provenance: Mapped[str] = mapped_column(String(32), default="collected", nullable=False)
    is_demo: Mapped[bool] = mapped_column(default=False, nullable=False)

    analysis: Mapped["AnalysisJob"] = relationship(back_populates="reviews")
    source: Mapped["ReviewSource"] = relationship(back_populates="reviews")
    sentiment_results: Mapped[list["SentimentResult"]] = relationship(back_populates="review", cascade="all, delete-orphan")
    categories: Mapped[list["ReviewCategory"]] = relationship(
        secondary=review_category_links,
        back_populates="reviews",
    )
    supported_insights: Mapped[list["AIInsight"]] = relationship(
        secondary="insight_review_links",
        back_populates="supporting_reviews",
    )


class ReviewCategory(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "review_categories"
    __table_args__ = (
        UniqueConstraint("analysis_id", "normalized_name", name="uq_category_analysis_name"),
    )

    analysis_id: Mapped[str] = mapped_column(ForeignKey("analysis_jobs.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(160), nullable=False)
    is_ai_discovered: Mapped[bool] = mapped_column(default=False, nullable=False)

    analysis: Mapped["AnalysisJob"] = relationship(back_populates="categories")
    reviews: Mapped[list["Review"]] = relationship(
        secondary=review_category_links,
        back_populates="categories",
    )
