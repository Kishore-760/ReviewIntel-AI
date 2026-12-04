from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKey
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.company import Company, Product
    from app.models.insight import AIInsight
    from app.models.report import GeneratedReport
    from app.models.review import Review, ReviewCategory, ReviewSource
    from app.models.user import User


class AnalysisJob(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "analysis_jobs"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    company_id: Mapped[str | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"), index=True)
    product_id: Mapped[str | None] = mapped_column(ForeignKey("products.id", ondelete="SET NULL"), index=True)
    subject_name: Mapped[str] = mapped_column(String(240), nullable=False)
    input_details: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    period_start: Mapped[date | None] = mapped_column(Date)
    period_end: Mapped[date | None] = mapped_column(Date)
    requested_sources: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="queued", nullable=False, index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_message: Mapped[str | None] = mapped_column(Text)

    user: Mapped["User"] = relationship(back_populates="analyses")
    company: Mapped["Company | None"] = relationship(back_populates="analyses")
    product: Mapped["Product | None"] = relationship(back_populates="analyses")
    sources: Mapped[list["ReviewSource"]] = relationship(back_populates="analysis", cascade="all, delete-orphan")
    reviews: Mapped[list["Review"]] = relationship(back_populates="analysis", cascade="all, delete-orphan")
    categories: Mapped[list["ReviewCategory"]] = relationship(back_populates="analysis", cascade="all, delete-orphan")
    insights: Mapped[list["AIInsight"]] = relationship(back_populates="analysis", cascade="all, delete-orphan")
    reports: Mapped[list["GeneratedReport"]] = relationship(back_populates="analysis", cascade="all, delete-orphan")

    @property
    def company_name(self) -> str | None:
        value = self.input_details.get("company_name")
        return value if isinstance(value, str) else None

    @property
    def product_name(self) -> str | None:
        value = self.input_details.get("product_name")
        return value if isinstance(value, str) else None

    @property
    def website_url(self) -> str | None:
        value = self.input_details.get("website_url")
        return value if isinstance(value, str) else None

    @property
    def industry(self) -> str | None:
        value = self.input_details.get("industry")
        return value if isinstance(value, str) else None

    @property
    def product_category(self) -> str | None:
        value = self.input_details.get("product_category")
        return value if isinstance(value, str) else None
