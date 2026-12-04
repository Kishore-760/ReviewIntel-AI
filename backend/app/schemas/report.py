from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ReportFormat = Literal["pdf", "docx"]
ReportSource = str
ReportSection = Literal[
    "executive_summary",
    "company_overview",
    "methodology",
    "source_summary",
    "rating_analysis",
    "sentiment_analysis",
    "category_analysis",
    "positive_feedback",
    "negative_feedback",
    "neutral_feedback",
    "major_complaints",
    "customer_experience",
    "product_strengths",
    "areas_for_improvement",
    "recommendations",
    "conclusion",
    "appendix",
]

DEFAULT_REPORT_SECTIONS: list[ReportSection] = [
    "executive_summary",
    "company_overview",
    "methodology",
    "source_summary",
    "rating_analysis",
    "sentiment_analysis",
    "category_analysis",
    "positive_feedback",
    "negative_feedback",
    "neutral_feedback",
    "major_complaints",
    "customer_experience",
    "product_strengths",
    "areas_for_improvement",
    "recommendations",
    "conclusion",
    "appendix",
]


class ReportCreate(BaseModel):
    format: ReportFormat
    period_start: date | None = None
    period_end: date | None = None
    sources: list[ReportSource] = Field(default_factory=list, max_length=6)
    sections: list[ReportSection] = Field(default_factory=lambda: DEFAULT_REPORT_SECTIONS.copy())
    include_charts: bool = True
    include_recommendations: bool = True
    include_sample_reviews: bool = True

    @model_validator(mode="after")
    def validate_options(self) -> "ReportCreate":
        if self.period_start and self.period_end and self.period_start > self.period_end:
            raise ValueError("Report start date must be on or before the end date.")
        if len(set(self.sources)) != len(self.sources):
            raise ValueError("Each report source can only be selected once.")
        if len(set(self.sections)) != len(self.sections):
            raise ValueError("Each report section can only be selected once.")
        return self

    @model_validator(mode="before")
    @classmethod
    def validate_source_names(cls, value: object) -> object:
        if not isinstance(value, dict):
            return value
        sources = value.get("sources", [])
        if isinstance(sources, list) and any(
            not isinstance(source, str) or not source.strip() or len(source) > 80
            for source in sources
        ):
            raise ValueError("Each source must be a non-empty name of at most 80 characters.")
        return value


class ReportRead(BaseModel):
    id: str
    analysis_id: str
    format: ReportFormat
    status: str
    options: dict[str, object]
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    download_url: str | None

    model_config = ConfigDict(from_attributes=True)


class ReportListRead(BaseModel):
    items: list[ReportRead]
    total_items: int
