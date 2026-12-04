from collections import Counter, defaultdict
from datetime import date
from typing import TypedDict

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    AnalysisJob,
    Review,
    ReviewCategory,
    ReviewSource,
    SentimentResult,
    User,
)
from app.models.review import review_category_links

SENTIMENT_LABELS = ("positive", "negative", "neutral")
SENTIMENT_DISPLAY = {
    "positive": "Positive",
    "negative": "Negative",
    "neutral": "Neutral or uncertain",
    "unclassified": "Not analyzed",
}


class VolumeCounts(TypedDict):
    total: int
    positive: int
    negative: int
    neutral: int
    unclassified: int


def get_analysis_analytics(
    db: Session,
    owner: User,
    analysis_id: str,
) -> dict[str, object]:
    analysis = db.scalar(
        select(AnalysisJob).where(
            AnalysisJob.id == analysis_id,
            AnalysisJob.user_id == owner.id,
        )
    )
    if analysis is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis was not found.")

    latest_sentiment = (
        select(
            SentimentResult.review_id.label("review_id"),
            SentimentResult.label.label("label"),
            func.row_number()
            .over(
                partition_by=SentimentResult.review_id,
                order_by=(SentimentResult.created_at.desc(), SentimentResult.id.desc()),
            )
            .label("result_rank"),
        )
        .subquery()
    )
    review_result = (
        select(
            Review.id.label("review_id"),
            Review.rating.label("rating"),
            Review.review_date.label("review_date"),
            ReviewSource.platform.label("source"),
            latest_sentiment.c.label.label("sentiment"),
        )
        .join(ReviewSource, ReviewSource.id == Review.source_id)
        .outerjoin(
            latest_sentiment,
            (latest_sentiment.c.review_id == Review.id)
            & (latest_sentiment.c.result_rank == 1),
        )
        .where(Review.analysis_id == analysis_id)
        .subquery()
    )

    total_reviews = int(
        db.scalar(select(func.count()).select_from(review_result)) or 0
    )
    sentiment_rows = db.execute(
        select(review_result.c.sentiment, func.count())
        .group_by(review_result.c.sentiment)
    ).all()
    sentiment_counts = Counter(
        {str(label): int(count) for label, count in sentiment_rows if label is not None}
    )
    analyzed_reviews = sum(sentiment_counts[label] for label in SENTIMENT_LABELS)
    rating_rows = db.execute(
        select(
            func.floor(review_result.c.rating + 0.5).label("rating_bucket"),
            func.count(),
        )
        .where(review_result.c.rating.is_not(None))
        .group_by("rating_bucket")
    ).all()
    rating_counts = {
        int(rating_bucket): int(count)
        for rating_bucket, count in rating_rows
        if rating_bucket is not None and 1 <= int(rating_bucket) <= 5
    }
    average_rating, rated_review_count = db.execute(
        select(func.avg(Review.rating), func.count(Review.rating)).where(
            Review.analysis_id == analysis_id
        )
    ).one()

    source_rows = db.execute(
        select(ReviewSource.platform, func.count(Review.id))
        .join(Review, Review.source_id == ReviewSource.id)
        .where(Review.analysis_id == analysis_id)
        .group_by(ReviewSource.platform)
        .order_by(ReviewSource.platform)
    ).all()

    category_rows = db.execute(
        select(
            ReviewCategory.name,
            ReviewCategory.normalized_name,
            func.count(Review.id),
            latest_sentiment.c.label,
        )
        .join(
            review_category_links,
            review_category_links.c.category_id == ReviewCategory.id,
        )
        .join(Review, Review.id == review_category_links.c.review_id)
        .outerjoin(
            latest_sentiment,
            (latest_sentiment.c.review_id == Review.id)
            & (latest_sentiment.c.result_rank == 1),
        )
        .where(
            ReviewCategory.analysis_id == analysis_id,
            Review.analysis_id == analysis_id,
        )
        .group_by(
            ReviewCategory.name,
            ReviewCategory.normalized_name,
            latest_sentiment.c.label,
        )
        .order_by(ReviewCategory.name)
    ).all()
    categories: dict[str, dict[str, object]] = {}
    for name, normalized_name, count, label in category_rows:
        category = categories.setdefault(
            str(normalized_name),
            {
                "name": str(name),
                "normalized_name": str(normalized_name),
                "review_count": 0,
                "positive": 0,
                "negative": 0,
                "neutral": 0,
            },
        )
        category["review_count"] = int(category["review_count"]) + int(count)
        if label in SENTIMENT_LABELS:
            category[str(label)] = int(category[str(label)]) + int(count)

    date_rows = db.execute(
        select(
            func.extract("year", review_result.c.review_date),
            func.extract("month", review_result.c.review_date),
            review_result.c.sentiment,
            func.count(),
        )
        .where(review_result.c.review_date.is_not(None))
        .group_by(
            func.extract("year", review_result.c.review_date),
            func.extract("month", review_result.c.review_date),
            review_result.c.sentiment,
        )
        .order_by(
            func.extract("year", review_result.c.review_date),
            func.extract("month", review_result.c.review_date),
        )
    ).all()
    volumes: dict[str, VolumeCounts] = defaultdict(
        lambda: {
            "total": 0,
            "positive": 0,
            "negative": 0,
            "neutral": 0,
            "unclassified": 0,
        }
    )
    for year, month, label, count in date_rows:
        month_key = date(int(year), int(month), 1).strftime("%Y-%m")
        volume = volumes[month_key]
        count_value = int(count)
        volume["total"] += count_value
        bucket = str(label) if label in SENTIMENT_LABELS else "unclassified"
        volume[bucket] += count_value

    positive_count = sentiment_counts["positive"]
    negative_count = sentiment_counts["negative"]
    neutral_count = sentiment_counts["neutral"]
    denominator = analyzed_reviews
    return {
        "analysis_id": analysis_id,
        "subject_name": analysis.subject_name,
        "status": analysis.status,
        "total_reviews": total_reviews,
        "analyzed_reviews": analyzed_reviews,
        "unanalyzed_reviews": total_reviews - analyzed_reviews,
        "average_rating": round(float(average_rating), 2) if average_rating is not None else None,
        "rated_review_count": int(rated_review_count or 0),
        "positive_count": positive_count,
        "negative_count": negative_count,
        "neutral_count": neutral_count,
        "positive_percent": _percentage(positive_count, denominator),
        "negative_percent": _percentage(negative_count, denominator),
        "neutral_percent": _percentage(neutral_count, denominator),
        "sentiment_distribution": [
            {"label": SENTIMENT_DISPLAY[label], "count": sentiment_counts[label]}
            for label in SENTIMENT_LABELS
        ] + [
            {"label": SENTIMENT_DISPLAY["unclassified"], "count": total_reviews - analyzed_reviews}
        ],
        "rating_distribution": [
            {"rating": rating, "count": rating_counts.get(rating, 0)}
            for rating in range(1, 6)
        ],
        "category_distribution": list(categories.values()),
        "review_volume": [
            {"month": month, **counts}
            for month, counts in sorted(volumes.items())
        ],
        "source_distribution": [
            {"label": str(platform), "count": int(count)}
            for platform, count in source_rows
        ],
    }


def _percentage(count: int, total: int) -> float:
    return round(count * 100 / total, 2) if total else 0.0
