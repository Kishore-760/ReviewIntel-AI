from sqlalchemy import ForeignKey, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKey
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.analysis import AnalysisJob
    from app.models.user import User


class GeneratedReport(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "generated_reports"

    analysis_id: Mapped[str] = mapped_column(ForeignKey("analysis_jobs.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    format: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="queued", nullable=False)
    options: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    storage_key: Mapped[str | None] = mapped_column(String(1024))
    error_message: Mapped[str | None] = mapped_column(Text)

    analysis: Mapped["AnalysisJob"] = relationship(back_populates="reports")
    user: Mapped["User"] = relationship(back_populates="reports")
