from datetime import date, datetime
import re
from typing import Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, field_validator, model_validator

SourceName = Literal[
    "google-play",
    "app-store",
    "reddit",
    "youtube",
    "trustpilot",
    "authorized-website",
    "csv",
]


class SourceIdentifiers(BaseModel):
    google_play_package_name: str | None = Field(default=None, max_length=255)
    app_store_id: str | None = Field(default=None, max_length=32)
    youtube_video_ids: list[str] = Field(default_factory=list, max_length=5)
    youtube_channel_id: str | None = Field(default=None, max_length=64)
    trustpilot_business_unit_id: str | None = Field(default=None, max_length=64)
    authorized_website_entity_id: str | None = Field(default=None, max_length=256)

    @field_validator("google_play_package_name")
    @classmethod
    def validate_package_name(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(r"[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+", value):
            raise ValueError("Google Play package name must be a dot-separated app ID.")
        return value

    @field_validator("app_store_id")
    @classmethod
    def validate_app_store_id(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(r"\d{1,15}", value):
            raise ValueError("Apple App Store ID must contain only digits.")
        return value

    @field_validator("youtube_video_ids")
    @classmethod
    def validate_youtube_video_ids(cls, values: list[str]) -> list[str]:
        if any(not re.fullmatch(r"[A-Za-z0-9_-]{11}", value) for value in values):
            raise ValueError("YouTube video IDs must be 11-character video IDs.")
        if len(values) != len(set(values)):
            raise ValueError("YouTube video IDs must be unique.")
        return values

    @field_validator("youtube_channel_id")
    @classmethod
    def validate_youtube_channel_id(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(r"UC[A-Za-z0-9_-]{22}", value):
            raise ValueError("YouTube channel ID must be a valid channel ID.")
        return value


class AnalysisCreate(BaseModel):
    company_name: str | None = Field(default=None, max_length=240)
    product_name: str | None = Field(default=None, max_length=240)
    website_url: AnyHttpUrl | None = Field(default=None, max_length=2048)
    industry: str | None = Field(default=None, max_length=160)
    product_category: str | None = Field(default=None, max_length=160)
    period_start: date | None = None
    period_end: date | None = None
    requested_sources: list[SourceName] = Field(default_factory=list, max_length=7)
    source_identifiers: SourceIdentifiers = Field(default_factory=SourceIdentifiers)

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
