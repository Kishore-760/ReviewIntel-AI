from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

from app.db.base import Base
from app.models import (
    AIInsight,
    AnalysisJob,
    Company,
    Product,
    Review,
    ReviewCategory,
    ReviewSource,
    SentimentResult,
    User,
)


def test_schema_creates_all_domain_tables() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)

    table_names = set(inspect(engine).get_table_names())
    assert {
        "users",
        "companies",
        "products",
        "analysis_jobs",
        "review_sources",
        "reviews",
        "sentiment_results",
        "review_categories",
        "review_category_links",
        "ai_insights",
        "insight_review_links",
        "generated_reports",
    } <= table_names


def test_company_product_relationships_persist() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        user = User(email="owner@example.test", display_name="Owner")
        company = Company(name="Example Co", owner=user)
        product = Product(name="Example App", company=company)
        session.add(product)
        session.commit()

        stored_product = session.query(Product).one()
        assert stored_product.company.name == "Example Co"
        assert stored_product.company.owner.email == "owner@example.test"


def test_review_evidence_relationships_persist() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        user = User(email="analyst@example.test")
        company = Company(name="Example Co", owner=user)
        product = Product(name="Example App", company=company)
        analysis = AnalysisJob(
            user=user,
            company=company,
            product=product,
            subject_name="Example App",
            requested_sources=["google_play"],
        )
        source = ReviewSource(analysis=analysis, platform="google_play", status="completed")
        review = Review(
            analysis=analysis,
            source=source,
            fingerprint="source-scoped-review-fingerprint",
            text="The app is easy to use.",
            provenance="imported",
        )
        category = ReviewCategory(
            analysis=analysis,
            name="Usability",
            normalized_name="usability",
        )
        review.categories.append(category)
        review.sentiment_results.append(
            SentimentResult(
                label="positive",
                confidence=0.93,
                model_name="test-model",
                model_version="1",
            )
        )
        insight = AIInsight(
            analysis=analysis,
            kind="strength",
            title="Easy to use",
            description="Review evidence points to positive usability feedback.",
            supporting_reviews=[review],
        )
        session.add(insight)
        session.commit()

        stored_review = session.query(Review).one()
        assert stored_review.source.platform == "google_play"
        assert stored_review.categories[0].normalized_name == "usability"
        assert stored_review.sentiment_results[0].label == "positive"
        assert stored_review.supported_insights[0].title == "Easy to use"
