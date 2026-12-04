from datetime import datetime

from pydantic import BaseModel, ConfigDict


class InsightEvidenceRead(BaseModel):
    review_id: str
    text_excerpt: str
    source: str
    review_url: str | None
    review_date: datetime | None
    rating: float | None
    sentiment: str
    is_demo: bool

    model_config = ConfigDict(from_attributes=True)


class InsightRead(BaseModel):
    id: str
    kind: str
    title: str
    description: str
    priority: str | None
    is_ai_generated: bool
    category: str | None
    supporting_reviews: list[InsightEvidenceRead]

    model_config = ConfigDict(from_attributes=True)


class InsightResultsRead(BaseModel):
    analysis_id: str
    subject_name: str
    status: str
    generated_at: datetime | None
    method: str
    observed_count: int
    recommendation_count: int
    insights: list[InsightRead]

    model_config = ConfigDict(from_attributes=True)


class InsightGenerationRead(InsightResultsRead):
    pass
