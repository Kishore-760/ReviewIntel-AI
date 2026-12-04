from datetime import UTC, date, datetime, time, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import AnalysisJob, Review, ReviewCategory, ReviewSource, SentimentResult, User


def get_review_page(
    db: Session,
    owner: User,
    analysis_id: str,
    *,
    page: int,
    page_size: int,
    search: str | None,
    source: str | None,
    rating: float | None,
    sentiment: str | None,
    category: str | None,
    date_from: date | None,
    date_to: date | None,
) -> dict[str, object]:
    analysis_exists = db.scalar(
        select(AnalysisJob.id).where(
            AnalysisJob.id == analysis_id,
            AnalysisJob.user_id == owner.id,
        )
    )
    if analysis_exists is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis was not found.")

    filters = [Review.analysis_id == analysis_id]
    if search:
        filters.append(Review.text.ilike(f"%{search.strip()}%"))
    if source:
        filters.append(Review.source.has(ReviewSource.platform == source))
    if rating is not None:
        filters.append(Review.rating == rating)
    if sentiment:
        filters.append(Review.sentiment_results.any(SentimentResult.label == sentiment))
    if category:
        filters.append(
            Review.categories.any(
                (ReviewCategory.normalized_name == category)
                | (ReviewCategory.name == category)
            )
        )
    if date_from:
        filters.append(
            Review.review_date
            >= datetime.combine(date_from, time.min, tzinfo=UTC)
        )
    if date_to:
        filters.append(
            Review.review_date
            < datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=UTC)
        )

    count_statement = select(func.count(Review.id)).where(*filters)
    total_items = db.scalar(count_statement) or 0
    reviews = db.scalars(
        select(Review)
        .options(
            selectinload(Review.source),
            selectinload(Review.categories),
            selectinload(Review.sentiment_results),
        )
        .where(*filters)
        .order_by(Review.review_date.desc().nullslast(), Review.created_at.desc(), Review.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    available_sources = list(
        db.scalars(
            select(ReviewSource.platform)
            .join(ReviewSource.reviews)
            .where(ReviewSource.analysis_id == analysis_id)
            .distinct()
            .order_by(ReviewSource.platform)
        )
    )
    available_categories = list(
        db.scalars(
            select(ReviewCategory.normalized_name)
            .join(ReviewCategory.reviews)
            .where(ReviewCategory.analysis_id == analysis_id)
            .distinct()
            .order_by(ReviewCategory.normalized_name)
        )
    )
    available_sentiments = list(
        db.scalars(
            select(SentimentResult.label)
            .join(SentimentResult.review)
            .where(Review.analysis_id == analysis_id)
            .distinct()
            .order_by(SentimentResult.label)
        )
    )

    return {
        "items": [
            {
                "id": review.id,
                "text": review.text,
                "rating": review.rating,
                "review_date": review.review_date,
                "source": review.source.platform,
                "review_url": review.review_url,
                "product_version": review.product_version,
                "provenance": review.provenance,
                "is_demo": review.is_demo,
                "sentiment": (
                    max(review.sentiment_results, key=lambda result: result.created_at).label
                    if review.sentiment_results
                    else None
                ),
                "categories": sorted(category.normalized_name for category in review.categories),
            }
            for review in reviews
        ],
        "page": page,
        "page_size": page_size,
        "total_items": total_items,
        "total_pages": (total_items + page_size - 1) // page_size,
        "available_sources": available_sources,
        "available_categories": available_categories,
        "available_sentiments": available_sentiments,
    }
