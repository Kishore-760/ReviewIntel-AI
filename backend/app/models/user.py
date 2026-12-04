from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKey
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.analysis import AnalysisJob
    from app.models.company import Company
    from app.models.report import GeneratedReport


class User(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    auth_subject: Mapped[str | None] = mapped_column(String(255), unique=True, index=True)
    display_name: Mapped[str | None] = mapped_column(String(160))

    companies: Mapped[list["Company"]] = relationship(back_populates="owner")
    analyses: Mapped[list["AnalysisJob"]] = relationship(back_populates="user")
    reports: Mapped[list["GeneratedReport"]] = relationship(back_populates="user")
