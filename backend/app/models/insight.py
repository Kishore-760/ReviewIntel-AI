from sqlalchemy import Column, ForeignKey, String, Table, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKey
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.analysis import AnalysisJob
    from app.models.review import Review


insight_review_links = Table(
    "insight_review_links",
    Base.metadata,
    Column("insight_id", ForeignKey("ai_insights.id", ondelete="CASCADE"), primary_key=True),
    Column("review_id", ForeignKey("reviews.id", ondelete="CASCADE"), primary_key=True),
)


class AIInsight(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "ai_insights"

    analysis_id: Mapped[str] = mapped_column(ForeignKey("analysis_jobs.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str | None] = mapped_column(String(24))
    is_ai_generated: Mapped[bool] = mapped_column(default=True, nullable=False)

    analysis: Mapped["AnalysisJob"] = relationship(back_populates="insights")
    supporting_reviews: Mapped[list["Review"]] = relationship(
        secondary=insight_review_links,
        back_populates="supported_insights",
    )
