import logging
import re
from hashlib import sha256

import httpx
from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session, selectinload, sessionmaker

from app.models import AnalysisJob, Review, ReviewSource, User
from app.services.collection.connectors.collectors import (
    CollectionUnavailable,
    CollectedReview,
    collect_source,
)

logger = logging.getLogger(__name__)

ONLINE_PLATFORMS = {
    "google_play",
    "apple_app_store",
    "reddit",
    "youtube",
    "trustpilot",
    "authorized_website",
}


def queue_review_collection(
    db: Session,
    owner: User,
    analysis_id: str,
    background_tasks: BackgroundTasks,
    engine: Engine,
) -> AnalysisJob:
    analysis = db.scalar(
        select(AnalysisJob)
        .options(selectinload(AnalysisJob.sources))
        .where(AnalysisJob.id == analysis_id, AnalysisJob.user_id == owner.id)
    )
    if analysis is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis was not found.")

    online_sources = [source for source in analysis.sources if source.platform in ONLINE_PLATFORMS]
    if not online_sources:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Select an online review source before starting collection.",
        )
    if any(source.status == "collecting" for source in online_sources):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Review collection is already running for this analysis.",
        )

    for source in online_sources:
        source.status = "collecting"
        source.error_message = None
    analysis.status = "collection_queued"
    db.commit()
    background_tasks.add_task(run_review_collection, analysis_id, engine)
    return analysis


def _review_fingerprint(text: str) -> str:
    normalized = re.sub(r"\s+", " ", text.strip().casefold())
    return sha256(normalized.encode("utf-8")).hexdigest()


def _safe_rating(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if 1 <= value <= 5 else None


def _save_source_reviews(
    db: Session,
    analysis: AnalysisJob,
    source: ReviewSource,
    reviews: list[CollectedReview],
) -> int:
    existing = db.execute(
        select(Review.fingerprint, Review.external_review_id).where(
            Review.source_id == source.id,
        )
    ).all()
    fingerprints = {fingerprint for fingerprint, _ in existing}
    external_ids = {external_id for _, external_id in existing if external_id is not None}
    inserted = 0
    for item in reviews:
        text = item.text.strip()
        if not text:
            continue
        fingerprint = _review_fingerprint(text)
        if fingerprint in fingerprints or (
            item.external_review_id is not None and item.external_review_id in external_ids
        ):
            continue
        db.add(
            Review(
                analysis_id=analysis.id,
                source_id=source.id,
                external_review_id=item.external_review_id,
                fingerprint=fingerprint,
                text=text,
                rating=_safe_rating(item.rating),
                review_date=item.review_date,
                product_version=item.product_version,
                review_url=item.review_url,
                provenance="collected",
                is_demo=False,
            )
        )
        fingerprints.add(fingerprint)
        if item.external_review_id is not None:
            external_ids.add(item.external_review_id)
        inserted += 1
    return inserted


def _status_for_collection_error(error: CollectionUnavailable) -> str:
    if any(
        phrase in str(error).casefold()
        for phrase in (
            "configure",
            "requires",
            "required",
            "enter the",
            "not configured",
            "invalid",
        )
    ):
        return "not_configured"
    return "unavailable"


def run_review_collection(analysis_id: str, engine: Engine) -> None:
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as db:
        analysis = db.scalar(
            select(AnalysisJob)
            .options(selectinload(AnalysisJob.sources))
            .where(AnalysisJob.id == analysis_id)
        )
        if analysis is None:
            logger.error("Queued review collection references missing analysis %s", analysis_id)
            return

        collected_count = 0
        for source in analysis.sources:
            if source.platform not in ONLINE_PLATFORMS or source.status != "collecting":
                continue
            try:
                with _http_client() as client:
                    reviews = collect_source(source.platform, analysis, client)
                inserted = _save_source_reviews(db, analysis, source, reviews)
                db.flush()
                source.reviews_found = (
                    db.scalar(select(func.count(Review.id)).where(Review.source_id == source.id)) or 0
                )
                source.status = "collected" if source.reviews_found else "no_reviews"
                source.error_message = (
                    None if source.reviews_found else "The provider returned no matching reviews for this period."
                )
                collected_count += inserted
                db.commit()
            except CollectionUnavailable as exc:
                source.status = _status_for_collection_error(exc)
                source.error_message = str(exc)
                db.commit()
            except (
                httpx.HTTPError,
                ValueError,
                KeyError,
                TypeError,
                AttributeError,
                IndexError,
                OSError,
                OverflowError,
            ):
                logger.exception("Review collection failed for source %s", source.platform)
                source.status = "failed"
                source.error_message = "The provider response could not be processed. Check source configuration and try again."
                db.commit()

        total_reviews = db.scalar(
            select(func.count(Review.id)).where(Review.analysis_id == analysis_id)
        ) or 0
        if total_reviews:
            analysis.status = "reviews_imported"
        elif collected_count == 0:
            analysis.status = "awaiting_collection"
        db.commit()


def _http_client() -> httpx.Client:
    return httpx.Client(timeout=httpx.Timeout(15.0), follow_redirects=False)
