from sqlalchemy import ForeignKey, String, UniqueConstraint, Float
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKey
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.review import Review


class SentimentResult(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "sentiment_results"
    __table_args__ = (
        UniqueConstraint("review_id", "model_name", "model_version", name="uq_sentiment_review_model"),
    )

    review_id: Mapped[str] = mapped_column(ForeignKey("reviews.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(24), nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float)
    model_name: Mapped[str] = mapped_column(String(160), nullable=False)
    model_version: Mapped[str] = mapped_column(String(80), nullable=False)

    review: Mapped["Review"] = relationship(back_populates="sentiment_results")
