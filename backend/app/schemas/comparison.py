from datetime import date

from pydantic import BaseModel, Field, model_validator


class ComparisonCreate(BaseModel):
    analysis_a_id: str = Field(min_length=1, max_length=36)
    analysis_b_id: str = Field(min_length=1, max_length=36)
    period_start: date
    period_end: date

    @model_validator(mode="after")
    def validate_request(self) -> "ComparisonCreate":
        if self.analysis_a_id == self.analysis_b_id:
            raise ValueError("Choose two different analyses to compare.")
        if self.period_start > self.period_end:
            raise ValueError("Comparison start date must be on or before the end date.")
        return self


class ComparisonSourceRead(BaseModel):
    platform: str
    status: str
    review_count: int


class ComparisonCategoryRead(BaseModel):
    name: str
    positive: int
    negative: int
    neutral: int
    total: int


class ComparisonInsightRead(BaseModel):
    title: str
    description: str
    evidence_count: int
    source_urls: list[str]


class ComparisonMonthRead(BaseModel):
    month: str
    total_reviews: int
    average_rating: float | None
    analyzed_reviews: int
    positive_percent: float
    negative_percent: float
    neutral_percent: float


class ComparisonSideRead(BaseModel):
    analysis_id: str
    subject_name: str
    status: str
    total_reviews: int
    analyzed_reviews: int
    average_rating: float | None
    rated_review_count: int
    positive_count: int
    negative_count: int
    neutral_count: int
    positive_percent: float
    negative_percent: float
    neutral_percent: float
    rating_distribution: dict[int, int]
    category_distribution: list[ComparisonCategoryRead]
    review_volume: list[ComparisonMonthRead]
    sources: list[ComparisonSourceRead]
    complaints: list[ComparisonInsightRead]
    strengths: list[ComparisonInsightRead]


class ComparisonRead(BaseModel):
    period_start: date
    period_end: date
    analysis_a: ComparisonSideRead
    analysis_b: ComparisonSideRead
    coverage_note: str
