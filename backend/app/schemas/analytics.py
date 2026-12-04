from pydantic import BaseModel, ConfigDict


class CountBucketRead(BaseModel):
    label: str
    count: int


class RatingBucketRead(BaseModel):
    rating: int
    count: int


class SentimentBucketRead(BaseModel):
    label: str
    count: int


class CategoryAnalyticsRead(BaseModel):
    name: str
    normalized_name: str
    review_count: int
    positive: int
    negative: int
    neutral: int


class ReviewVolumeMonthRead(BaseModel):
    month: str
    total: int
    positive: int
    negative: int
    neutral: int
    unclassified: int


class AnalysisAnalyticsRead(BaseModel):
    analysis_id: str
    subject_name: str
    status: str
    total_reviews: int
    analyzed_reviews: int
    unanalyzed_reviews: int
    average_rating: float | None
    rated_review_count: int
    positive_count: int
    negative_count: int
    neutral_count: int
    positive_percent: float
    negative_percent: float
    neutral_percent: float
    sentiment_distribution: list[SentimentBucketRead]
    rating_distribution: list[RatingBucketRead]
    category_distribution: list[CategoryAnalyticsRead]
    review_volume: list[ReviewVolumeMonthRead]
    source_distribution: list[CountBucketRead]

    model_config = ConfigDict(from_attributes=True)
