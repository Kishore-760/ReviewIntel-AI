from pydantic import BaseModel, ConfigDict


class SentimentRunRead(BaseModel):
    analysis_id: str
    status: str
    model_name: str
    total_reviews: int


class SentimentCategoryRead(BaseModel):
    name: str
    normalized_name: str
    review_count: int
    positive: int
    negative: int
    neutral: int

    model_config = ConfigDict(from_attributes=True)


class SentimentResultsRead(BaseModel):
    analysis_id: str
    status: str
    error_message: str | None
    total_reviews: int
    analyzed_reviews: int
    positive_count: int
    negative_count: int
    neutral_count: int
    positive_percent: float
    negative_percent: float
    neutral_percent: float
    average_rating: float | None
    rated_review_count: int
    model_name: str
    model_version: str
    categories: list[SentimentCategoryRead]

    model_config = ConfigDict(from_attributes=True)
