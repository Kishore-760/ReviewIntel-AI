from datetime import date, datetime
from typing import Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, field_validator, model_validator

SourceName = Literal["google-play", "app-store", "reddit", "youtube", "trustpilot", "csv"]


class AnalysisCreate(BaseModel):
    company_name: str | None = Field(default=None, max_length=240)
    product_name: str | None = Field(default=None, max_length=240)
    website_url: AnyHttpUrl | None = Field(default=None, max_length=2048)
    industry: str | None = Field(default=None, max_length=160)
    product_category: str | None = Field(default=None, max_length=160)
    period_start: date | None = None
    period_end: date | None = None
    requested_sources: list[SourceName] = Field(default_factory=list, max_length=6)

    @field_validator(
        "company_name",
        "product_name",
        "industry",
        "product_category",
        mode="before",
    )
    @classmethod
    def strip_optional_text(cls, value: object) -> object:
        if isinstance(value, str):
            normalized = value.strip()
            return normalized or None
        return value

    @field_validator("requested_sources")
    @classmethod
    def require_unique_sources(cls, value: list[SourceName]) -> list[SourceName]:
        if len(value) != len(set(value)):
            raise ValueError("Each review source can only be selected once.")
        return value

    @model_validator(mode="after")
    def validate_request(self) -> "AnalysisCreate":
        if not self.company_name and not self.product_name:
            raise ValueError("Enter a company name or a product name.")
        if self.period_start and self.period_end and self.period_start > self.period_end:
            raise ValueError("Analysis start date must be on or before the end date.")
        return self


class AnalysisSourceRead(BaseModel):
    platform: str
    status: str
    reviews_found: int
    error_message: str | None

    model_config = ConfigDict(from_attributes=True)


class CsvImportRead(BaseModel):
    imported_count: int
    duplicate_count: int
    skipped_outside_period_count: int
    skipped_undated_count: int
    total_reviews: int
    source_counts: dict[str, int]


class AnalysisRead(BaseModel):
    id: str
    subject_name: str
    company_name: str | None
    product_name: str | None
    website_url: str | None
    industry: str | None
    product_category: str | None
    period_start: date | None
    period_end: date | None
    requested_sources: list[str]
    status: str
    created_at: datetime
    sources: list[AnalysisSourceRead]

    model_config = ConfigDict(from_attributes=True)
