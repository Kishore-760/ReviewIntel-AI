from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta, timezone
from statistics import mean

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import AIInsight, AnalysisJob, Review, ReviewSource, User
from app.schemas.comparison import ComparisonCreate

SENTIMENT_LABELS = {"positive", "negative", "neutral"}
SOURCE_NAMES = {
    "google_play": "Google Play",
    "apple_app_store": "Apple App Store",
    "csv_upload": "CSV upload",
    "reddit": "Reddit",
    "youtube": "YouTube",
    "trustpilot": "Trustpilot",
}


def compare_analyses(
    db: Session,
    owner: User,
    request: ComparisonCreate,
) -> dict[str, object]:
    analyses = [
        _analysis_for_owner(db, owner, request.analysis_a_id),
        _analysis_for_owner(db, owner, request.analysis_b_id),
    ]
    reviews_by_analysis = [
        _reviews_in_period(db, analysis.id, request.period_start, request.period_end)
        for analysis in analyses
    ]
    return {
        "period_start": request.period_start,
        "period_end": request.period_end,
        "analysis_a": _summarize(db, analyses[0], reviews_by_analysis[0]),
        "analysis_b": _summarize(db, analyses[1], reviews_by_analysis[1]),
        "coverage_note": (
            "Both analyses are filtered to the exact same review-date window. "
            "Source platforms, review counts, and connector statuses are shown separately; "
            "different source coverage can affect observed ratings, sentiment, and themes. "
            "Undated reviews are excluded from this comparison."
        ),
    }


def _analysis_for_owner(db: Session, owner: User, analysis_id: str) -> AnalysisJob:
    analysis = db.scalar(
        select(AnalysisJob).where(
            AnalysisJob.id == analysis_id,
            AnalysisJob.user_id == owner.id,
        )
    )
    if analysis is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis was not found.")
    return analysis


def _reviews_in_period(
    db: Session,
    analysis_id: str,
    period_start: date,
    period_end: date,
) -> list[Review]:
    start = datetime.combine(period_start, time.min, tzinfo=timezone.utc)
    end = datetime.combine(period_end + timedelta(days=1), time.min, tzinfo=timezone.utc)
    return list(
        db.scalars(
            select(Review)
            .options(
                selectinload(Review.source),
                selectinload(Review.categories),
                selectinload(Review.sentiment_results),
            )
            .where(
                Review.analysis_id == analysis_id,
                Review.review_date >= start,
                Review.review_date < end,
            )
            .order_by(Review.review_date.asc(), Review.id.asc())
        ).unique()
    )


def _sentiment(review: Review) -> str | None:
    if not review.sentiment_results:
        return None
    latest = max(
        review.sentiment_results,
        key=lambda result: (result.created_at, result.id),
    )
    return latest.label if latest.label in SENTIMENT_LABELS else None


def _summarize(
    db: Session,
    analysis: AnalysisJob,
    reviews: list[Review],
) -> dict[str, object]:
    review_ids = {review.id for review in reviews}
    sentiment_counts: Counter[str] = Counter()
    rating_counts: Counter[int] = Counter()
    ratings: list[float] = []
    category_counts: dict[str, Counter[str]] = defaultdict(Counter)
    monthly_reviews: dict[str, list[Review]] = defaultdict(list)
    source_counts: Counter[str] = Counter()
    for review in reviews:
        source_counts[review.source.platform] += 1
        sentiment = _sentiment(review)
        if sentiment:
            sentiment_counts[sentiment] += 1
        month = review.review_date.strftime("%Y-%m") if review.review_date else None
        if month:
            monthly_reviews[month].append(review)
        if review.rating is not None:
            ratings.append(review.rating)
            rounded_rating = int(review.rating + 0.5)
            if 1 <= rounded_rating <= 5:
                rating_counts[rounded_rating] += 1
        if sentiment:
            for category in review.categories:
                category_counts[category.name][sentiment] += 1

    sources = list(
        db.scalars(
            select(ReviewSource)
            .where(ReviewSource.analysis_id == analysis.id)
            .order_by(ReviewSource.platform)
        )
    )
    source_records = [
        {
            "platform": SOURCE_NAMES.get(source.platform, source.platform.replace("_", " ").title()),
            "status": source.status,
            "review_count": int(source_counts[source.platform]),
        }
        for source in sources
    ]
    for platform, count in source_counts.items():
        if platform not in {source.platform for source in sources}:
            source_records.append(
                {
                    "platform": SOURCE_NAMES.get(platform, platform.replace("_", " ").title()),
                    "status": "reviews_available",
                    "review_count": int(count),
                }
            )

    analyzed = sum(sentiment_counts.values())
    insights = list(
        db.scalars(
            select(AIInsight)
            .options(selectinload(AIInsight.supporting_reviews).selectinload(Review.source))
            .where(AIInsight.analysis_id == analysis.id)
            .order_by(AIInsight.created_at.asc())
        ).unique()
    )

    def relevant_insights(kinds: set[str]) -> list[dict[str, object]]:
        result: list[dict[str, object]] = []
        for insight in insights:
            if insight.kind not in kinds or not insight.supporting_reviews:
                continue
            supporting_ids = {review.id for review in insight.supporting_reviews}
            if not supporting_ids.issubset(review_ids):
                continue
            urls = list(dict.fromkeys(
                review.review_url
                for review in insight.supporting_reviews
                if review.review_url
            ))
            result.append(
                {
                    "title": insight.title,
                    "description": insight.description,
                    "evidence_count": len(supporting_ids),
                    "source_urls": urls[:5],
                }
            )
        return result

    monthly_trends: list[dict[str, object]] = []
    for month, month_reviews in sorted(monthly_reviews.items()):
        month_sentiment_counts = Counter(
            sentiment
            for review in month_reviews
            if (sentiment := _sentiment(review)) is not None
        )
        month_classified = sum(month_sentiment_counts.values())
        month_ratings = [
            review.rating for review in month_reviews if review.rating is not None
        ]
        monthly_trends.append({
            "month": month,
            "total_reviews": len(month_reviews),
            "average_rating": round(mean(month_ratings), 2) if month_ratings else None,
            "analyzed_reviews": month_classified,
            "positive_percent": _percentage(month_sentiment_counts["positive"], month_classified),
            "negative_percent": _percentage(month_sentiment_counts["negative"], month_classified),
            "neutral_percent": _percentage(month_sentiment_counts["neutral"], month_classified),
        })

    return {
        "analysis_id": analysis.id,
        "subject_name": analysis.subject_name,
        "status": analysis.status,
        "total_reviews": len(reviews),
        "analyzed_reviews": analyzed,
        "average_rating": round(mean(ratings), 2) if ratings else None,
        "rated_review_count": len(ratings),
        "positive_count": sentiment_counts["positive"],
        "negative_count": sentiment_counts["negative"],
        "neutral_count": sentiment_counts["neutral"],
        "positive_percent": _percentage(sentiment_counts["positive"], analyzed),
        "negative_percent": _percentage(sentiment_counts["negative"], analyzed),
        "neutral_percent": _percentage(sentiment_counts["neutral"], analyzed),
        "rating_distribution": {rating: int(rating_counts[rating]) for rating in range(1, 6)},
        "category_distribution": [
            {
                "name": name,
                "positive": int(counts["positive"]),
                "negative": int(counts["negative"]),
                "neutral": int(counts["neutral"]),
                "total": sum(counts.values()),
            }
            for name, counts in sorted(category_counts.items())
        ],
        "review_volume": monthly_trends,
        "sources": source_records,
        "complaints": relevant_insights({"customer_complaint", "usability_issue", "technical_problem"}),
        "strengths": relevant_insights({"appreciated_feature"}),
    }


def _percentage(count: int, total: int) -> float:
    return round(count / total * 100, 1) if total else 0.0
