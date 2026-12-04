from collections import defaultdict
from typing import TypedDict

import re

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import AIInsight, AnalysisJob, Review, SentimentResult, User

INSIGHT_METHOD = (
    "Evidence-grounded rules: observed items summarize persisted review sentiment and aspect tags. "
    "Recommendations are generated prioritization suggestions from repeated negative aspect feedback; "
    "they are not customer statements or a generative-language-model output."
)
EXPECTATION_MARKERS = (
    "wish ",
    "would like",
    "should ",
    "need ",
    "needs ",
    "expect ",
    "hope ",
)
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
USABILITY_CATEGORIES = {"user_interface", "user_experience", "login_registration"}
TECHNICAL_CATEGORIES = {"performance_speed", "reliability", "login_registration"}
HIGH_PRIORITY_CATEGORIES = {"security_privacy", "payment_transactions"}
RECOMMENDATION_TEMPLATES = {
    "user_interface": "Review the affected screens and test a clearer interface with customers who reported these issues.",
    "user_experience": "Map the reported task flow and validate a simplified experience with customers who reported friction.",
    "login_registration": "Reproduce the reported account-flow problems and validate a reliable, clear sign-in experience.",
    "performance_speed": "Reproduce the reported latency or stability problems, then verify fixes against real-device performance measurements.",
    "payment_transactions": "Prioritize investigation of the reported checkout or payment failures and verify transaction outcomes end to end.",
    "features_functionality": "Review the reported feature gaps and validate their frequency and value before changing the product roadmap.",
    "customer_support": "Review the cited support interactions and identify process changes that improve response and resolution.",
    "security_privacy": "Escalate the reported security or privacy concerns for qualified review; do not infer a confirmed vulnerability from review text alone.",
    "pricing": "Validate the reported pricing concerns with customers and review the clarity and fit of the current pricing model.",
    "reliability": "Investigate the reported outages or inconsistent behavior and track reliability against affected user scenarios.",
}


class Evidence(TypedDict):
    review: Review
    sentiment: str


class InsightDraft(TypedDict):
    kind: str
    title: str
    description: str
    priority: str | None
    is_ai_generated: bool
    category: str | None
    reviews: list[Review]


def get_insight_results(
    db: Session,
    owner: User,
    analysis_id: str,
) -> dict[str, object]:
    analysis = _get_analysis(db, owner, analysis_id)
    insights = _get_insights(db, analysis_id)
    ordered = sorted(insights, key=lambda item: (item.kind, item.title.casefold()))
    generated_at = max((insight.updated_at for insight in ordered), default=None)
    return {
        "analysis_id": analysis.id,
        "subject_name": analysis.subject_name,
        "status": "generated" if ordered else _insight_status(analysis, db),
        "generated_at": generated_at,
        "method": INSIGHT_METHOD,
        "observed_count": sum(not insight.is_ai_generated for insight in ordered),
        "recommendation_count": sum(insight.is_ai_generated for insight in ordered),
        "insights": [_serialize_insight(insight) for insight in ordered],
    }


def generate_insights(
    db: Session,
    owner: User,
    analysis_id: str,
) -> dict[str, object]:
    analysis = _get_analysis(db, owner, analysis_id)
    reviews = db.scalars(
        select(Review)
        .options(
            selectinload(Review.source),
            selectinload(Review.categories),
            selectinload(Review.sentiment_results),
        )
        .where(Review.analysis_id == analysis_id)
        .order_by(Review.review_date.desc().nullslast(), Review.created_at.desc(), Review.id)
    ).all()
    classified = [_latest_evidence(review) for review in reviews]
    classified = [item for item in classified if item is not None]
    if not classified:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Run sentiment analysis before generating evidence-linked insights.",
        )

    drafts = _build_insight_drafts(classified)
    previous_insights = db.scalars(
        select(AIInsight)
        .options(selectinload(AIInsight.supporting_reviews))
        .where(AIInsight.analysis_id == analysis_id)
    ).all()
    for insight in previous_insights:
        db.delete(insight)
    db.flush()
    for draft in drafts:
        db.add(
            AIInsight(
                analysis_id=analysis_id,
                kind=draft["kind"],
                title=draft["title"],
                description=draft["description"],
                priority=draft["priority"],
                is_ai_generated=draft["is_ai_generated"],
                supporting_reviews=draft["reviews"],
            )
        )
    analysis.status = "insights_generated"
    db.commit()
    return get_insight_results(db, owner, analysis_id)


def _get_analysis(db: Session, owner: User, analysis_id: str) -> AnalysisJob:
    analysis = db.scalar(
        select(AnalysisJob).where(
            AnalysisJob.id == analysis_id,
            AnalysisJob.user_id == owner.id,
        )
    )
    if analysis is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis was not found.")
    return analysis


def _get_insights(db: Session, analysis_id: str) -> list[AIInsight]:
    return db.scalars(
        select(AIInsight)
        .options(
            selectinload(AIInsight.supporting_reviews).selectinload(Review.source),
            selectinload(AIInsight.supporting_reviews).selectinload(Review.sentiment_results),
        )
        .where(AIInsight.analysis_id == analysis_id)
    ).unique().all()


def _insight_status(analysis: AnalysisJob, db: Session) -> str:
    if analysis.status == "insights_generated":
        return "generated"
    if analysis.status in {"analysis_queued", "analysis_running"}:
        return "sentiment_analysis_in_progress"
    analyzed_review = db.scalar(
        select(Review.id)
        .join(SentimentResult, SentimentResult.review_id == Review.id)
        .where(Review.analysis_id == analysis.id)
        .limit(1)
    )
    return "ready_to_generate" if analyzed_review else "sentiment_analysis_required"


def _latest_evidence(review: Review) -> Evidence | None:
    if not review.sentiment_results:
        return None
    result = max(review.sentiment_results, key=lambda item: (item.created_at, item.id))
    if result.label not in {"positive", "negative", "neutral"}:
        return None
    return {"review": review, "sentiment": result.label}


def _build_insight_drafts(classified: list[Evidence]) -> list[InsightDraft]:
    drafts: list[InsightDraft] = []
    category_groups: dict[str, dict[str, list[Review]]] = defaultdict(
        lambda: {"positive": [], "negative": [], "neutral": []}
    )
    uncategorized: dict[str, list[Review]] = defaultdict(list)
    expectations: list[Review] = []

    for item in classified:
        review = item["review"]
        sentiment = item["sentiment"]
        if not review.categories:
            uncategorized[sentiment].append(review)
        for category in review.categories:
            category_groups[category.normalized_name][sentiment].append(review)
        if _contains_expectation_marker(review.text):
            expectations.append(review)

    for normalized_name, sentiment_groups in sorted(category_groups.items()):
        category_name = CATEGORY_LABELS.get(
            normalized_name,
            next(
                (category.name for item in classified for category in item["review"].categories
                 if category.normalized_name == normalized_name),
                normalized_name.replace("_", " ").title(),
            ),
        )
        negative_reviews = _unique_reviews(sentiment_groups["negative"])
        positive_reviews = _unique_reviews(sentiment_groups["positive"])
        if negative_reviews:
            count = len(negative_reviews)
            drafts.append(
                _draft(
                    kind="customer_complaint",
                    title=f"Negative feedback about {category_name}",
                    description=(
                        f"Observed: {count} analyzed review{'s' if count != 1 else ''} in this analysis "
                        f"were classified as negative and tagged with {category_name}. "
                        "This is a review-level theme, not a claim that every customer shares it."
                    ),
                    priority=None,
                    generated=False,
                    category=category_name,
                    reviews=negative_reviews,
                )
            )
            if normalized_name in USABILITY_CATEGORIES:
                drafts.append(
                    _draft(
                        kind="usability_issue",
                        title=f"Usability feedback: {category_name}",
                        description=(
                            f"Observed usability-related feedback: {count} negative review"
                            f"{'s' if count != 1 else ''} matched this aspect."
                        ),
                        priority=None,
                        generated=False,
                        category=category_name,
                        reviews=negative_reviews,
                    )
                )
            if normalized_name in TECHNICAL_CATEGORIES:
                drafts.append(
                    _draft(
                        kind="technical_problem",
                        title=f"Technical feedback: {category_name}",
                        description=(
                            f"Observed technical or account-flow feedback: {count} negative review"
                            f"{'s' if count != 1 else ''} matched this aspect. The reviews do not independently verify root cause."
                        ),
                        priority=None,
                        generated=False,
                        category=category_name,
                        reviews=negative_reviews,
                    )
                )
            if count >= 2 or (count >= 1 and normalized_name in HIGH_PRIORITY_CATEGORIES):
                drafts.append(
                    _draft(
                        kind="priority_issue",
                        title=f"Priority review signal: {category_name}",
                        description=(
                            f"Prioritization signal: {count} negative analyzed review"
                            f"{'s' if count != 1 else ''} matched {category_name}. "
                            "This rule flags repeated feedback or a security/payment aspect for human review; it does not establish severity or a confirmed incident."
                        ),
                        priority="high" if normalized_name in HIGH_PRIORITY_CATEGORIES else "medium",
                        generated=True,
                        category=category_name,
                        reviews=negative_reviews,
                    )
                )
            drafts.append(
                _draft(
                    kind="recommendation",
                    title=f"Suggested follow-up: {category_name}",
                    description=(
                        f"Generated recommendation: {RECOMMENDATION_TEMPLATES.get(normalized_name, 'Review this theme with the customers who reported it and validate a targeted improvement.')}"
                    ),
                    priority="high" if normalized_name in HIGH_PRIORITY_CATEGORIES and count > 0 else None,
                    generated=True,
                    category=category_name,
                    reviews=negative_reviews,
                )
            )

        if positive_reviews:
            count = len(positive_reviews)
            drafts.append(
                _draft(
                    kind="appreciated_feature",
                    title=f"Positive feedback about {category_name}",
                    description=(
                        f"Observed: {count} analyzed review{'s' if count != 1 else ''} were classified "
                        f"as positive and tagged with {category_name}."
                    ),
                    priority=None,
                    generated=False,
                    category=category_name,
                    reviews=positive_reviews,
                )
            )

    for sentiment in ("negative", "positive"):
        fallback_reviews = _unique_reviews(uncategorized[sentiment])
        if fallback_reviews:
            label = "negative" if sentiment == "negative" else "positive"
            title = "General customer complaints" if sentiment == "negative" else "General customer praise"
            kind = "customer_complaint" if sentiment == "negative" else "appreciated_feature"
            drafts.append(
                _draft(
                    kind=kind,
                    title=title,
                    description=(
                        f"Observed: {len(fallback_reviews)} analyzed review"
                        f"{'s' if len(fallback_reviews) != 1 else ''} classified as {label} "
                        "did not match a configured aspect category."
                    ),
                    priority=None,
                    generated=False,
                    category=None,
                    reviews=fallback_reviews,
                )
            )

    if expectations:
        unique_expectations = _unique_reviews(expectations)
        drafts.append(
            _draft(
                kind="customer_expectation",
                title="Explicit requests and expectations",
                description=(
                    f"Observed: {len(unique_expectations)} review"
                    f"{'s contain' if len(unique_expectations) != 1 else ' contains'} language such as "
                    "“wish”, “would like”, “should”, “need”, “expect”, or “hope”. The excerpts below are the evidence."
                ),
                priority=None,
                generated=False,
                category=None,
                reviews=unique_expectations,
            )
        )
    return drafts


def _draft(
    *,
    kind: str,
    title: str,
    description: str,
    priority: str | None,
    generated: bool,
    category: str | None,
    reviews: list[Review],
) -> InsightDraft:
    return {
        "kind": kind,
        "title": title,
        "description": description,
        "priority": priority,
        "is_ai_generated": generated,
        "category": category,
        "reviews": _unique_reviews(reviews)[:5],
    }


def _unique_reviews(reviews: list[Review]) -> list[Review]:
    seen: set[str] = set()
    unique: list[Review] = []
    for review in reviews:
        if review.id not in seen:
            seen.add(review.id)
            unique.append(review)
    return unique


def _contains_expectation_marker(text: str) -> bool:
    markers = "|".join(re.escape(marker.strip()) for marker in EXPECTATION_MARKERS)
    return re.search(rf"\b(?:{markers})\b", text.casefold()) is not None


def _serialize_insight(insight: AIInsight) -> dict[str, object]:
    category = next(
        (
            candidate.name
            for review in insight.supporting_reviews
            for candidate in review.categories
            if candidate.name in insight.title
        ),
        None,
    )
    return {
        "id": insight.id,
        "kind": insight.kind,
        "title": insight.title,
        "description": insight.description,
        "priority": insight.priority,
        "is_ai_generated": insight.is_ai_generated,
        "category": category,
        "supporting_reviews": [
            {
                "review_id": review.id,
                "text_excerpt": _excerpt(review.text),
                "source": review.source.platform,
                "review_url": review.review_url,
                "review_date": review.review_date,
                "rating": review.rating,
                "sentiment": max(
                    review.sentiment_results,
                    key=lambda item: (item.created_at, item.id),
                ).label
                if review.sentiment_results
                else "unknown",
                "is_demo": review.is_demo,
            }
            for review in insight.supporting_reviews
        ],
    }


def _excerpt(text: str, limit: int = 480) -> str:
    normalized = " ".join(text.split())
    return normalized if len(normalized) <= limit else f"{normalized[:limit - 1].rstrip()}…"
