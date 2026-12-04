import logging
from collections import Counter

from fastapi import HTTPException, status
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.orm import Session, selectinload, sessionmaker

from app.core.config import get_settings
from app.models import AIInsight, AnalysisJob, Review, ReviewCategory, SentimentResult, User
from app.services.analysis.sentiment import analyze_sentiments, detect_categories, get_model_info

logger = logging.getLogger(__name__)

CATEGORY_LABELS = {
    "user_interface": "User Interface (UI)",
    "user_experience": "User Experience (UX)",
    "login_registration": "Login and Registration",
    "performance_speed": "Performance and Speed",
    "payment_transactions": "Payment and Transactions",
    "features_functionality": "Features and Functionality",
    "customer_support": "Customer Support",
    "security_privacy": "Security and Privacy",
    "pricing": "Pricing",
    "reliability": "Reliability",
}


def queue_sentiment_analysis(db: Session, owner: User, analysis_id: str) -> int:
    analysis = db.scalar(
        select(AnalysisJob).where(
            AnalysisJob.id == analysis_id,
            AnalysisJob.user_id == owner.id,
        )
    )
    if analysis is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis was not found.")

    review_count = db.scalar(
        select(func.count(Review.id)).where(Review.analysis_id == analysis_id)
    ) or 0
    if review_count == 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Import or collect reviews before running sentiment analysis.",
        )
    if analysis.status in {"analysis_queued", "analysis_running"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Sentiment analysis is already queued or running.",
        )

    invalidate_analysis_results(db, analysis_id)
    analysis.status = "analysis_queued"
    analysis.error_message = None
    db.commit()
    return review_count


def invalidate_analysis_results(db: Session, analysis_id: str) -> None:
    previous_insights = db.scalars(
        select(AIInsight)
        .options(selectinload(AIInsight.supporting_reviews))
        .where(AIInsight.analysis_id == analysis_id)
    ).all()
    for insight in previous_insights:
        db.delete(insight)
    db.flush()
    reviews = db.scalars(
        select(Review)
        .options(
            selectinload(Review.sentiment_results),
            selectinload(Review.categories),
        )
        .where(Review.analysis_id == analysis_id)
    ).all()
    for review in reviews:
        review.sentiment_results.clear()
        review.categories.clear()
    db.flush()
    db.execute(
        delete(ReviewCategory).where(
            ReviewCategory.analysis_id == analysis_id,
            ~ReviewCategory.reviews.any(),
        )
    )


def run_sentiment_analysis(analysis_id: str, engine: Engine) -> None:
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    try:
        with factory() as db:
            analysis = db.get(AnalysisJob, analysis_id)
            if analysis is None:
                logger.error("Queued sentiment analysis references missing analysis %s", analysis_id)
                return
            reviews = db.scalars(
                select(Review)
                .options(
                    selectinload(Review.sentiment_results),
                    selectinload(Review.categories),
                )
                .where(Review.analysis_id == analysis_id)
                .order_by(Review.created_at, Review.id)
            ).all()
            if not reviews:
                analysis.status = "analysis_failed"
                analysis.error_message = "No reviews were available when sentiment analysis started."
                db.commit()
                return
            analysis.status = "analysis_running"
            db.commit()
            review_ids = [review.id for review in reviews]
            review_texts = [review.text for review in reviews]

        settings = get_settings()
        predictions = analyze_sentiments(review_texts, settings)
        if len(predictions) != len(review_ids):
            raise RuntimeError("Sentiment analysis did not return one result per review.")
        category_names = [detect_categories(text) for text in review_texts]
        model_info = get_model_info(settings)

        with factory() as db:
            analysis = db.get(AnalysisJob, analysis_id)
            if analysis is None:
                logger.error("Analysis %s disappeared while sentiment analysis was running", analysis_id)
                return
            reviews_by_id = {
                review.id: review
                for review in db.scalars(
                    select(Review)
                    .options(
                        selectinload(Review.sentiment_results),
                        selectinload(Review.categories),
                    )
                    .where(Review.id.in_(review_ids))
                ).all()
            }
            categories_by_name = {
                category.normalized_name: category
                for category in db.scalars(
                    select(ReviewCategory).where(ReviewCategory.analysis_id == analysis_id)
                ).all()
            }

            for review_id, prediction, matched_categories in zip(
                review_ids, predictions, category_names, strict=True
            ):
                review = reviews_by_id.get(review_id)
                if review is None:
                    continue
                review.sentiment_results.clear()
                review.categories.clear()
                db.flush()
                review.sentiment_results.append(
                    SentimentResult(
                        label=prediction.label,
                        confidence=prediction.confidence,
                        model_name=prediction.model_name,
                        model_version=prediction.model_version,
                    )
                )
                for normalized_name in matched_categories:
                    category = categories_by_name.get(normalized_name)
                    if category is None:
                        category = ReviewCategory(
                            analysis_id=analysis_id,
                            name=CATEGORY_LABELS[normalized_name],
                            normalized_name=normalized_name,
                            is_ai_discovered=False,
                        )
                        categories_by_name[normalized_name] = category
                        db.add(category)
                    review.categories.append(category)

            analysis.status = "sentiment_analyzed"
            analysis.error_message = None
            db.commit()
            logger.info(
                "Completed sentiment analysis for %s reviews in analysis %s with model %s",
                len(reviews_by_id),
                analysis_id,
                model_info["model_name"],
            )
    except Exception as exc:
        logger.exception("Sentiment analysis failed for analysis %s", analysis_id)
        with factory() as db:
            analysis = db.get(AnalysisJob, analysis_id)
            if analysis is not None:
                analysis.status = "analysis_failed"
                analysis.error_message = f"Sentiment analysis failed: {exc}"[:1000]
                db.commit()


def get_sentiment_results(db: Session, owner: User, analysis_id: str) -> dict[str, object]:
    analysis = db.scalar(
        select(AnalysisJob).where(
            AnalysisJob.id == analysis_id,
            AnalysisJob.user_id == owner.id,
        )
    )
    if analysis is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis was not found.")

    reviews = db.scalars(
        select(Review)
        .options(selectinload(Review.sentiment_results), selectinload(Review.categories))
        .where(Review.analysis_id == analysis_id)
    ).all()
    analyzed = [
        (review, max(review.sentiment_results, key=lambda item: (item.created_at, item.id)))
        for review in reviews
        if review.sentiment_results
    ]
    sentiment_counts = Counter(result.label for _, result in analyzed)
    categories: dict[str, dict[str, object]] = {}
    for review, result in analyzed:
        for category in review.categories:
            item = categories.setdefault(
                category.normalized_name,
                {
                    "name": category.name,
                    "normalized_name": category.normalized_name,
                    "review_count": 0,
                    "positive": 0,
                    "negative": 0,
                    "neutral": 0,
                },
            )
            item["review_count"] = int(item["review_count"]) + 1
            item[result.label] = int(item[result.label]) + 1

    rated = [review.rating for review, _ in analyzed if review.rating is not None]
    denominator = len(analyzed)
    model_info = (
        {
            "model_name": analyzed[-1][1].model_name,
            "model_version": analyzed[-1][1].model_version,
        }
        if analyzed
        else get_model_info()
    )
    return {
        "analysis_id": analysis_id,
        "status": analysis.status,
        "error_message": analysis.error_message,
        "total_reviews": len(reviews),
        "analyzed_reviews": denominator,
        "positive_count": sentiment_counts["positive"],
        "negative_count": sentiment_counts["negative"],
        "neutral_count": sentiment_counts["neutral"],
        "positive_percent": _percentage(sentiment_counts["positive"], denominator),
        "negative_percent": _percentage(sentiment_counts["negative"], denominator),
        "neutral_percent": _percentage(sentiment_counts["neutral"], denominator),
        "average_rating": round(sum(rated) / len(rated), 2) if rated else None,
        "rated_review_count": len(rated),
        "model_name": model_info["model_name"],
        "model_version": model_info["model_version"],
        "categories": sorted(categories.values(), key=lambda item: str(item["name"]).casefold()),
    }


def _percentage(count: int, total: int) -> float:
    return round(count * 100 / total, 2) if total else 0.0
