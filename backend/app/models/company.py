from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKey
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.analysis import AnalysisJob
    from app.models.user import User


class Company(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "companies"
    __table_args__ = (UniqueConstraint("owner_id", "name", name="uq_company_owner_name"),)

    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(240), nullable=False)
    website_url: Mapped[str | None] = mapped_column(String(2048))
    industry: Mapped[str | None] = mapped_column(String(160))

    owner: Mapped["User"] = relationship(back_populates="companies")
    products: Mapped[list["Product"]] = relationship(back_populates="company")
    analyses: Mapped[list["AnalysisJob"]] = relationship(back_populates="company")


class Product(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "products"
    __table_args__ = (UniqueConstraint("company_id", "name", name="uq_product_company_name"),)

    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(240), nullable=False)
    category: Mapped[str | None] = mapped_column(String(160))
    website_url: Mapped[str | None] = mapped_column(String(2048))

    company: Mapped["Company"] = relationship(back_populates="products")
    analyses: Mapped[list["AnalysisJob"]] = relationship(back_populates="product")
