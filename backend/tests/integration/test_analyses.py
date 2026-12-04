from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from docx import Document
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.models import Review
from app.api.v1.endpoints import analyses as analyses_endpoint
from app.services.collection import review_collection
from app.services.collection.connectors.collectors import CollectedReview
from app.services.collection.connectors.registry import ConnectorRegistry


def test_create_and_read_company_product_analysis(client: TestClient) -> None:
    response = client.post(
        "/api/v1/analyses",
        json={
            "company_name": "  EasyStore ",
            "product_name": "EasyStore Mobile Application",
            "website_url": "https://example.com",
            "industry": "E-commerce",
            "product_category": "Shopping app",
            "period_start": "2026-01-01",
            "period_end": "2026-06-30",
            "requested_sources": ["google-play", "app-store"],
        },
    )

    assert response.status_code == 201
    created = response.json()
    assert created["subject_name"] == "EasyStore Mobile Application"
    assert created["company_name"] == "EasyStore"
    assert created["product_name"] == "EasyStore Mobile Application"
    assert created["website_url"] == "https://example.com/"
    assert created["status"] == "awaiting_collection"
    assert created["requested_sources"] == ["google-play", "app-store"]
    assert {source["platform"] for source in created["sources"]} == {
        "google_play",
        "apple_app_store",
    }
    assert all(source["status"] == "not_configured" for source in created["sources"])

    fetched = client.get(f"/api/v1/analyses/{created['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["id"] == created["id"]


def test_product_only_analysis_preserves_search_details(client: TestClient) -> None:
    response = client.post(
        "/api/v1/analyses",
        json={
            "product_name": "Standalone Product",
            "website_url": "https://example.com/product",
            "requested_sources": ["reddit"],
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["company_name"] is None
    assert body["product_name"] == "Standalone Product"
    assert body["website_url"] == "https://example.com/product"
    assert body["subject_name"] == "Standalone Product"


def test_source_identifiers_are_validated_and_saved(
    client: TestClient,
    test_session_factory: sessionmaker[Session],
) -> None:
    response = client.post(
        "/api/v1/analyses",
        json={
            "product_name": "ReviewIntel Demo App",
            "requested_sources": ["google-play", "youtube"],
            "source_identifiers": {
                "google_play_package_name": "com.example.reviewintel",
                "youtube_video_ids": ["abcdefghijk"],
            },
        },
    )

    assert response.status_code == 201
    with test_session_factory() as db:
        from app.models import AnalysisJob

        saved = db.get(AnalysisJob, response.json()["id"])
        assert saved is not None
        assert saved.input_details["source_identifiers"] == {
            "google_play_package_name": "com.example.reviewintel",
            "youtube_video_ids": ["abcdefghijk"],
        }


def test_source_identifiers_reject_invalid_provider_ids(client: TestClient) -> None:
    response = client.post(
        "/api/v1/analyses",
        json={
            "company_name": "Invalid source ID",
            "requested_sources": ["app-store"],
            "source_identifiers": {"app_store_id": "not-a-numeric-id"},
        },
    )

    assert response.status_code == 422
    assert "Apple App Store ID must contain only digits." in response.text


def test_collection_reports_unconfigured_sources_without_inventing_reviews(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    test_session_factory: sessionmaker[Session],
) -> None:
    monkeypatch.setattr(
        analyses_endpoint,
        "engine",
        test_session_factory.kw["bind"],
    )
    created = client.post(
        "/api/v1/analyses",
        json={
            "company_name": "Unconfigured providers",
            "requested_sources": [
                "google-play",
                "app-store",
                "reddit",
                "youtube",
                "trustpilot",
                "authorized-website",
            ],
        },
    ).json()

    response = client.post(f"/api/v1/analyses/{created['id']}/reviews/collect")

    assert response.status_code == 202
    fetched = client.get(f"/api/v1/analyses/{created['id']}").json()
    assert fetched["status"] == "awaiting_collection"
    assert all(source["status"] == "not_configured" for source in fetched["sources"])
    assert all(source["reviews_found"] == 0 for source in fetched["sources"])


def test_collection_persists_reviews_and_skips_duplicates(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    test_session_factory: sessionmaker[Session],
) -> None:
    monkeypatch.setattr(analyses_endpoint, "engine", test_session_factory.kw["bind"])
    monkeypatch.setattr(
        review_collection,
        "collect_source",
        lambda *_: [
            CollectedReview(
                external_review_id="review-1",
                text="  Actual customer review  ",
                rating=5,
                review_date=datetime(2026, 3, 1, tzinfo=UTC),
                product_version="2.1",
                review_url="https://reviews.example/review-1",
            )
        ],
    )
    created = client.post(
        "/api/v1/analyses",
        json={"company_name": "Collected Company", "requested_sources": ["google-play"]},
    ).json()

    for _ in range(2):
        response = client.post(f"/api/v1/analyses/{created['id']}/reviews/collect")
        assert response.status_code == 202

    fetched = client.get(f"/api/v1/analyses/{created['id']}").json()
    assert fetched["status"] == "reviews_imported"
    assert fetched["sources"][0]["status"] == "collected"
    assert fetched["sources"][0]["reviews_found"] == 1
    with test_session_factory() as db:
        reviews = db.scalars(
            select(Review).where(Review.analysis_id == created["id"])
        ).all()
    assert len(reviews) == 1
    assert reviews[0].text == "Actual customer review"
    assert reviews[0].provenance == "collected"
    assert reviews[0].is_demo is False


def test_analysis_request_requires_company_or_product_name(client: TestClient) -> None:
    response = client.post("/api/v1/analyses", json={"industry": "E-commerce"})

    assert response.status_code == 422
    assert "Enter a company name or a product name." in response.text


def test_analysis_request_rejects_reversed_period(client: TestClient) -> None:
    response = client.post(
        "/api/v1/analyses",
        json={
            "company_name": "Example Co",
            "period_start": "2026-06-01",
            "period_end": "2026-01-01",
        },
    )

    assert response.status_code == 422
    assert "Analysis start date must be on or before the end date." in response.text


def test_analysis_request_rejects_duplicate_sources(client: TestClient) -> None:
    response = client.post(
        "/api/v1/analyses",
        json={
            "company_name": "Example Co",
            "requested_sources": ["reddit", "reddit"],
        },
    )

    assert response.status_code == 422
    assert "Each review source can only be selected once." in response.text


def test_analysis_creation_requires_authentication_outside_development(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    get_settings.cache_clear()

    response = client.post(
        "/api/v1/analyses",
        json={"company_name": "Production Request"},
    )

    assert response.status_code == 401
    assert "sign in" in response.json()["detail"].lower()


def test_analysis_is_not_found_for_unknown_id(client: TestClient) -> None:
    response = client.get("/api/v1/analyses/unknown-analysis-id")

    assert response.status_code == 404
    assert response.json()["detail"] == "Analysis was not found."


def test_csv_import_preserves_source_and_deduplicates(client: TestClient) -> None:
    created = client.post(
        "/api/v1/analyses",
        json={"company_name": "Imported Company", "requested_sources": ["google-play"]},
    ).json()
    csv_content = (
        "text,rating,date,source,product_version,review_url,external_review_id\n"
        '"Quick and reliable",5,2026-03-01,Google Play,2.1,https://reviews.example/1,review-1\n'
        '"Quick and reliable",5,2026-03-01,Google Play,2.1,https://reviews.example/1,review-1\n'
        '"Edited duplicate",1,2026-03-03,Google Play,2.1,https://reviews.example/1,review-1\n'
        '"Payments fail sometimes",2,2026-03-02,Reddit,,https://reddit.example/post,post-2\n'
    )
    files = {"file": ("reviews.csv", csv_content.encode("utf-8"), "text/csv")}

    first_import = client.post(
        f"/api/v1/analyses/{created['id']}/reviews/import",
        files=files,
    )

    assert first_import.status_code == 200
    assert first_import.json() == {
        "imported_count": 2,
        "duplicate_count": 2,
        "skipped_outside_period_count": 0,
        "skipped_undated_count": 0,
        "total_reviews": 2,
        "source_counts": {"google_play": 3, "reddit": 1},
    }

    second_import = client.post(
        f"/api/v1/analyses/{created['id']}/reviews/import",
        files=files,
    )
    assert second_import.status_code == 200
    assert second_import.json()["imported_count"] == 0
    assert second_import.json()["duplicate_count"] == 4
    assert second_import.json()["total_reviews"] == 2

    analysis = client.get(f"/api/v1/analyses/{created['id']}").json()
    assert analysis["status"] == "reviews_imported"
    assert {source["platform"]: source["reviews_found"] for source in analysis["sources"]} == {
        "google_play": 1,
        "reddit": 1,
    }
    assert {source["platform"]: source["status"] for source in analysis["sources"]} == {
        "google_play": "imported",
        "reddit": "imported",
    }


def test_csv_import_rejects_bad_rows_without_partial_persistence(client: TestClient) -> None:
    created = client.post(
        "/api/v1/analyses",
        json={"product_name": "Bad Import Product"},
    ).json()
    files = {
        "file": (
            "reviews.csv",
            b"text,rating\nValid review,5\nInvalid rating,9\n",
            "text/csv",
        )
    }

    response = client.post(
        f"/api/v1/analyses/{created['id']}/reviews/import",
        files=files,
    )

    assert response.status_code == 422
    assert "rating must be between 1 and 5" in response.json()["detail"]
    analysis = client.get(f"/api/v1/analyses/{created['id']}").json()
    assert analysis["status"] == "awaiting_collection"
    assert analysis["sources"] == []


def test_csv_import_validates_required_columns_and_file_type(client: TestClient) -> None:
    created = client.post(
        "/api/v1/analyses",
        json={"company_name": "CSV Validation Company"},
    ).json()
    unsupported_file = client.post(
        f"/api/v1/analyses/{created['id']}/reviews/import",
        files={"file": ("reviews.txt", b"text\nreview", "text/plain")},
    )
    missing_text = client.post(
        f"/api/v1/analyses/{created['id']}/reviews/import",
        files={"file": ("reviews.csv", b"rating,source\n5,reddit\n", "text/csv")},
    )

    assert unsupported_file.status_code == 415
    assert missing_text.status_code == 422
    assert "missing required columns: text" in missing_text.json()["detail"]


def test_csv_import_excludes_reviews_outside_analysis_period(client: TestClient) -> None:
    created = client.post(
        "/api/v1/analyses",
        json={
            "company_name": "Period Filter Company",
            "period_start": "2026-03-01",
            "period_end": "2026-03-31",
        },
    ).json()
    files = {
        "file": (
            "reviews.csv",
            b"text,date\nIn period,2026-03-10\nBefore period,2026-02-28\nAfter period,2026-04-01\nUndated,\n",
            "text/csv",
        )
    }

    response = client.post(
        f"/api/v1/analyses/{created['id']}/reviews/import",
        files=files,
    )

    assert response.status_code == 200
    assert response.json() == {
        "imported_count": 1,
        "duplicate_count": 0,
        "skipped_outside_period_count": 2,
        "skipped_undated_count": 1,
        "total_reviews": 1,
        "source_counts": {"csv_upload": 1},
    }


def test_connector_registry_reports_configured_collection_access(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("YOUTUBE_API_KEY", "test-key-not-for-production")
    get_settings.cache_clear()

    registry = ConnectorRegistry()
    configured_provider = registry.get_status("youtube")
    csv_upload = registry.get_status("csv_upload")

    assert configured_provider.status == "ready"
    assert "start collection" in configured_provider.message.lower()
    assert csv_upload.status == "ready_for_upload"


def test_review_explorer_filters_and_paginates_imported_reviews(client: TestClient) -> None:
    created = client.post(
        "/api/v1/analyses",
        json={"company_name": "Explorer Company"},
    ).json()
    csv_content = (
        "text,rating,date,source,review_url,external_review_id\n"
        '"Fast helpful checkout",5,2026-03-10,Google Play,https://reviews.example/1,explorer-1\n'
        '"Payment failed twice",1,2026-03-11,Reddit,https://reviews.example/2,explorer-2\n'
        '"Checkout feels simple",4,2026-03-12,Google Play,https://reviews.example/3,explorer-3\n'
    )
    imported = client.post(
        f"/api/v1/analyses/{created['id']}/reviews/import",
        files={"file": ("reviews.csv", csv_content.encode(), "text/csv")},
    )
    assert imported.status_code == 200

    all_reviews = client.get(
        f"/api/v1/analyses/{created['id']}/reviews",
        params={"page": 1, "page_size": 2},
    )
    assert all_reviews.status_code == 200
    body = all_reviews.json()
    assert body["total_items"] == 3
    assert body["total_pages"] == 2
    assert len(body["items"]) == 2
    assert body["available_sources"] == ["google_play", "reddit"]
    assert body["available_categories"] == []
    assert body["available_sentiments"] == []
    assert body["items"][0]["review_url"] == "https://reviews.example/3"
    assert body["items"][0]["provenance"] == "imported"
    assert body["items"][0]["sentiment"] is None

    filtered = client.get(
        f"/api/v1/analyses/{created['id']}/reviews",
        params={
            "search": "checkout",
            "source": "google_play",
            "rating": 5,
            "date_from": "2026-03-10",
            "date_to": "2026-03-10",
        },
    )
    assert filtered.status_code == 200
    filtered_body = filtered.json()
    assert filtered_body["total_items"] == 1
    assert filtered_body["items"][0]["text"] == "Fast helpful checkout"


def test_review_explorer_rejects_bad_filters_and_unknown_analysis(client: TestClient) -> None:
    created = client.post(
        "/api/v1/analyses",
        json={"product_name": "Explorer Validation Product"},
    ).json()
    invalid_filter = client.get(
        f"/api/v1/analyses/{created['id']}/reviews",
        params={"page_size": 101, "sentiment": "mixed"},
    )
    invalid_period = client.get(
        f"/api/v1/analyses/{created['id']}/reviews",
        params={"date_from": "2026-06-01", "date_to": "2026-01-01"},
    )
    unknown_analysis = client.get("/api/v1/analyses/missing/reviews")

    assert invalid_filter.status_code == 422
    assert invalid_period.status_code == 422
    assert unknown_analysis.status_code == 404


def test_review_explorer_filters_sentiment_and_category(
    client: TestClient,
    test_session_factory: sessionmaker[Session],
) -> None:
    from app.models import Review, ReviewCategory, SentimentResult

    created = client.post(
        "/api/v1/analyses",
        json={"company_name": "Categorized Explorer Company"},
    ).json()
    csv_content = (
        "text,rating,source,external_review_id\n"
        '"The login flow is simple",5,Google Play,category-review-1\n'
    )
    imported = client.post(
        f"/api/v1/analyses/{created['id']}/reviews/import",
        files={"file": ("reviews.csv", csv_content.encode(), "text/csv")},
    )
    assert imported.status_code == 200

    with test_session_factory() as session:
        review = session.query(Review).one()
        category = ReviewCategory(
            analysis_id=created["id"],
            name="Login and Registration",
            normalized_name="login_registration",
        )
        review.categories.append(category)
        review.sentiment_results.append(
            SentimentResult(
                label="positive",
                confidence=0.95,
                model_name="test-model",
                model_version="test-1",
            )
        )
        session.commit()

    response = client.get(
        f"/api/v1/analyses/{created['id']}/reviews",
        params={"sentiment": "positive", "category": "login_registration"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total_items"] == 1
    assert body["available_sentiments"] == ["positive"]
    assert body["available_categories"] == ["login_registration"]
    assert body["items"][0]["sentiment"] == "positive"
    assert body["items"][0]["categories"] == ["login_registration"]


def test_sentiment_analysis_persists_results_and_category_metrics(client: TestClient) -> None:
    created = client.post(
        "/api/v1/analyses",
        json={"company_name": "Sentiment Analysis Company"},
    ).json()
    csv_content = (
        "text,rating,source,external_review_id\n"
        '"I love the fast checkout and friendly customer support",5,Google Play,sentiment-1\n'
        '"Not good, payment is broken and very slow",1,Google Play,sentiment-2\n'
        '"The interface has a confusing layout",3,Google Play,sentiment-3\n'
    )
    imported = client.post(
        f"/api/v1/analyses/{created['id']}/reviews/import",
        files={"file": ("reviews.csv", csv_content.encode(), "text/csv")},
    )
    assert imported.status_code == 200

    queued = client.post(f"/api/v1/analyses/{created['id']}/sentiment/analyze")
    assert queued.status_code == 202
    assert queued.json()["status"] == "analysis_queued"

    results = client.get(f"/api/v1/analyses/{created['id']}/sentiment/results")
    assert results.status_code == 200
    body = results.json()
    assert body["status"] == "sentiment_analyzed"
    assert body["total_reviews"] == body["analyzed_reviews"] == 3
    assert body["positive_count"] == 1
    assert body["negative_count"] == 2
    assert body["neutral_count"] == 0
    assert body["average_rating"] == 3
    assert body["model_name"] == "reviewintel-english-lexicon"
    assert {category["normalized_name"] for category in body["categories"]} == {
        "customer_support",
        "payment_transactions",
        "performance_speed",
        "user_experience",
        "user_interface",
    }

    filtered = client.get(
        f"/api/v1/analyses/{created['id']}/reviews",
        params={"sentiment": "negative", "category": "payment_transactions"},
    )
    assert filtered.status_code == 200
    assert filtered.json()["total_items"] == 1
    assert filtered.json()["items"][0]["text"] == "Not good, payment is broken and very slow"


def test_sentiment_analysis_requires_reviews_and_checks_analysis_ownership(client: TestClient) -> None:
    created = client.post(
        "/api/v1/analyses",
        json={"company_name": "Empty Sentiment Company"},
    ).json()

    empty = client.post(f"/api/v1/analyses/{created['id']}/sentiment/analyze")
    missing = client.get("/api/v1/analyses/not-a-real-analysis/sentiment/results")

    assert empty.status_code == 409
    assert missing.status_code == 404


def test_new_import_invalidates_old_sentiment_results(client: TestClient) -> None:
    created = client.post(
        "/api/v1/analyses",
        json={"company_name": "Sentiment Refresh Company"},
    ).json()
    initial_import = client.post(
        f"/api/v1/analyses/{created['id']}/reviews/import",
        files={
            "file": (
                "initial.csv",
                b"text,rating,source,external_review_id\nGreat checkout,5,Google Play,refresh-1\n",
                "text/csv",
            )
        },
    )
    assert initial_import.status_code == 200
    assert client.post(f"/api/v1/analyses/{created['id']}/sentiment/analyze").status_code == 202
    assert client.get(
        f"/api/v1/analyses/{created['id']}/sentiment/results"
    ).json()["analyzed_reviews"] == 1

    next_import = client.post(
        f"/api/v1/analyses/{created['id']}/reviews/import",
        files={
            "file": (
                "next.csv",
                b"text,rating,source,external_review_id\nThe screen is broken,1,Google Play,refresh-2\n",
                "text/csv",
            )
        },
    )
    assert next_import.status_code == 200
    results = client.get(f"/api/v1/analyses/{created['id']}/sentiment/results").json()
    assert results["status"] == "reviews_imported"
    assert results["total_reviews"] == 2
    assert results["analyzed_reviews"] == 0
    assert results["categories"] == []


def test_sentiment_worker_failure_is_persisted_and_visible(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created = client.post(
        "/api/v1/analyses",
        json={"company_name": "Sentiment Failure Company"},
    ).json()
    imported = client.post(
        f"/api/v1/analyses/{created['id']}/reviews/import",
        files={
            "file": (
                "reviews.csv",
                b"text,rating\nGreat checkout,5\n",
                "text/csv",
            )
        },
    )
    assert imported.status_code == 200

    def fail_analysis(_texts, _settings):
        raise RuntimeError("Configured model could not be loaded.")

    monkeypatch.setattr(
        "app.services.analysis.sentiment_jobs.analyze_sentiments",
        fail_analysis,
    )
    queued = client.post(f"/api/v1/analyses/{created['id']}/sentiment/analyze")
    results = client.get(f"/api/v1/analyses/{created['id']}/sentiment/results")

    assert queued.status_code == 202
    assert results.json()["status"] == "analysis_failed"
    assert "Configured model could not be loaded." in results.json()["error_message"]


def test_analytics_returns_chart_buckets_from_actual_reviews(client: TestClient) -> None:
    created = client.post(
        "/api/v1/analyses",
        json={"company_name": "Analytics Dashboard Company"},
    ).json()
    csv_content = (
        "text,rating,date,source,external_review_id\n"
        '"I love the fast checkout and friendly customer support",5,2026-03-10,Google Play,analytics-1\n'
        '"Not good, payment is broken and very slow",1,2026-03-11,Reddit,analytics-2\n'
        '"The interface has a confusing layout",3,2026-04-02,Google Play,analytics-3\n'
        '"A plain review without a rating",,2026-04-18,Reddit,analytics-4\n'
        '"No date was included",4,,Google Play,analytics-5\n'
    )
    imported = client.post(
        f"/api/v1/analyses/{created['id']}/reviews/import",
        files={"file": ("reviews.csv", csv_content.encode(), "text/csv")},
    )
    assert imported.status_code == 200
    assert imported.json()["imported_count"] == 5

    before_analysis = client.get(f"/api/v1/analyses/{created['id']}/analytics")
    assert before_analysis.status_code == 200
    assert before_analysis.json()["unanalyzed_reviews"] == 5
    assert before_analysis.json()["sentiment_distribution"][-1] == {
        "label": "Not analyzed",
        "count": 5,
    }

    analyzed = client.post(f"/api/v1/analyses/{created['id']}/sentiment/analyze")
    assert analyzed.status_code == 202
    response = client.get(f"/api/v1/analyses/{created['id']}/analytics")
    assert response.status_code == 200
    body = response.json()

    assert body["subject_name"] == "Analytics Dashboard Company"
    assert body["total_reviews"] == 5
    assert body["analyzed_reviews"] == 5
    assert body["unanalyzed_reviews"] == 0
    assert body["average_rating"] == 3.25
    assert body["rated_review_count"] == 4
    assert body["positive_count"] == 1
    assert body["negative_count"] == 2
    assert body["neutral_count"] == 2
    assert body["positive_percent"] + body["negative_percent"] + body["neutral_percent"] == 100
    assert body["rating_distribution"] == [
        {"rating": 1, "count": 1},
        {"rating": 2, "count": 0},
        {"rating": 3, "count": 1},
        {"rating": 4, "count": 1},
        {"rating": 5, "count": 1},
    ]
    assert body["source_distribution"] == [
        {"label": "google_play", "count": 3},
        {"label": "reddit", "count": 2},
    ]
    assert body["review_volume"] == [
        {
            "month": "2026-03",
            "total": 2,
            "positive": 1,
            "negative": 1,
            "neutral": 0,
            "unclassified": 0,
        },
        {
            "month": "2026-04",
            "total": 2,
            "positive": 0,
            "negative": 1,
            "neutral": 1,
            "unclassified": 0,
        },
    ]
    assert any(
        category["normalized_name"] == "payment_transactions"
        and category["review_count"] == 2
        for category in body["category_distribution"]
    )


def test_analytics_is_available_before_analysis_and_checks_unknown_id(client: TestClient) -> None:
    created = client.post(
        "/api/v1/analyses",
        json={"product_name": "Analytics Empty Product"},
    ).json()

    empty = client.get(f"/api/v1/analyses/{created['id']}/analytics")
    missing = client.get("/api/v1/analyses/unknown/analytics")

    assert empty.status_code == 200
    assert empty.json()["total_reviews"] == 0
    assert empty.json()["average_rating"] is None
    assert empty.json()["rating_distribution"] == [
        {"rating": rating, "count": 0} for rating in range(1, 6)
    ]
    assert missing.status_code == 404


def test_insights_separate_observed_feedback_from_linked_recommendations(
    client: TestClient,
) -> None:
    created = client.post(
        "/api/v1/analyses",
        json={"company_name": "Evidence Insights Company"},
    ).json()
    csv_content = (
        "text,rating,source,review_url,external_review_id\n"
        '"Checkout is broken and the payment failed",1,Google Play,https://reviews.example/complaint-1,insight-1\n'
        '"Payment is still broken; I wish checkout were more reliable",1,Reddit,https://reviews.example/complaint-2,insight-2\n'
        '"I love the friendly customer support",5,Trustpilot,https://reviews.example/praise-1,insight-3\n'
        '"A plain experience",3,Reddit,,insight-4\n'
    )
    imported = client.post(
        f"/api/v1/analyses/{created['id']}/reviews/import",
        files={"file": ("reviews.csv", csv_content.encode(), "text/csv")},
    )
    assert imported.status_code == 200
    no_sentiment = client.post(f"/api/v1/analyses/{created['id']}/insights/generate")
    assert no_sentiment.status_code == 409

    client.post(f"/api/v1/analyses/{created['id']}/sentiment/analyze")
    generated = client.post(f"/api/v1/analyses/{created['id']}/insights/generate")
    assert generated.status_code == 200
    body = generated.json()
    assert body["status"] == "generated"
    assert body["subject_name"] == "Evidence Insights Company"
    assert body["observed_count"] > 0
    assert body["recommendation_count"] > 0
    assert "not customer statements" in body["method"]

    complaint = next(
        insight for insight in body["insights"]
        if insight["kind"] == "customer_complaint"
        and insight["category"] == "Payment and Transactions"
    )
    assert complaint["is_ai_generated"] is False
    assert complaint["supporting_reviews"]
    assert all(item["sentiment"] == "negative" for item in complaint["supporting_reviews"])
    assert any(
        item["review_url"] == "https://reviews.example/complaint-1"
        for item in complaint["supporting_reviews"]
    )

    recommendation = next(
        insight for insight in body["insights"]
        if insight["kind"] == "recommendation"
        and insight["category"] == "Payment and Transactions"
    )
    assert recommendation["is_ai_generated"] is True
    assert recommendation["supporting_reviews"] == complaint["supporting_reviews"]
    assert any(insight["kind"] == "customer_expectation" for insight in body["insights"])

    persisted = client.get(f"/api/v1/analyses/{created['id']}/insights")
    assert persisted.status_code == 200
    assert persisted.json()["insights"] == body["insights"]
    regenerated = client.post(f"/api/v1/analyses/{created['id']}/insights/generate")
    assert regenerated.status_code == 200
    assert len(regenerated.json()["insights"]) == len(body["insights"])


def test_insights_require_analysis_ownership_and_invalidate_when_rerun(
    client: TestClient,
) -> None:
    created = client.post(
        "/api/v1/analyses",
        json={"company_name": "Insight Invalidation Company"},
    ).json()
    imported = client.post(
        f"/api/v1/analyses/{created['id']}/reviews/import",
        files={
            "file": (
                "reviews.csv",
                b"text,rating\nPayment is broken,1\n",
                "text/csv",
            )
        },
    )
    assert imported.status_code == 200
    client.post(f"/api/v1/analyses/{created['id']}/sentiment/analyze")
    assert client.post(f"/api/v1/analyses/{created['id']}/insights/generate").status_code == 200

    refreshed = client.post(f"/api/v1/analyses/{created['id']}/sentiment/analyze")
    stale = client.get(f"/api/v1/analyses/{created['id']}/insights")
    unknown = client.get("/api/v1/analyses/unknown/insights")

    assert refreshed.status_code == 202
    assert stale.status_code == 200
    assert stale.json()["status"] == "ready_to_generate"
    assert stale.json()["insights"] == []
    assert unknown.status_code == 404


def test_generate_and_download_pdf_and_docx_reports(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("REPORT_STORAGE_DIR", str(tmp_path))
    get_settings.cache_clear()
    created = client.post(
        "/api/v1/analyses",
        json={
            "company_name": "Report Test Company",
            "period_start": "2026-03-01",
            "period_end": "2026-03-31",
            "requested_sources": ["google-play"],
        },
    ).json()
    csv_content = (
        "text,rating,date,source,review_url\n"
        '"The app is fast and easy to use",5,2026-03-04,Google Play,https://reviews.example/positive\n'
        '"Payments fail and customer support is slow",1,2026-03-05,Reddit,https://reviews.example/negative\n'
    )
    imported = client.post(
        f"/api/v1/analyses/{created['id']}/reviews/import",
        files={"file": ("reviews.csv", csv_content.encode(), "text/csv")},
    )
    assert imported.status_code == 200
    assert client.post(f"/api/v1/analyses/{created['id']}/sentiment/analyze").status_code == 202

    report_ids: dict[str, str] = {}
    for output_format in ("pdf", "docx"):
        response = client.post(
            f"/api/v1/analyses/{created['id']}/reports",
            json={
                "format": output_format,
                "period_start": "2026-03-01",
                "period_end": "2026-03-31",
                "sources": ["google_play"],
                "sections": ["executive_summary", "appendix"],
                "include_charts": True,
                "include_recommendations": False,
                "include_sample_reviews": True,
            },
        )
        assert response.status_code == 201
        report = response.json()
        assert report["status"] == "completed"
        report_ids[output_format] = report["id"]

        downloaded = client.get(f"/api/v1{report['download_url']}")
        assert downloaded.status_code == 200
        assert downloaded.headers["content-type"].startswith(
            "application/pdf"
            if output_format == "pdf"
            else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        if output_format == "pdf":
            assert downloaded.content.startswith(b"%PDF-")
        else:
            document = Document(BytesIO(downloaded.content))
            text = "\n".join(paragraph.text for paragraph in document.paragraphs)
            assert "The app is fast and easy to use" in text
            assert "Google Play" in text

    report_list = client.get(f"/api/v1/analyses/{created['id']}/reports")
    assert report_list.status_code == 200
    assert report_list.json()["total_items"] == 2
    assert {item["id"] for item in report_list.json()["items"]} == set(report_ids.values())
    assert all(
        (tmp_path / f"{report_id}.{extension}").is_file()
        for extension, report_id in report_ids.items()
    )
    lost_pdf_path = tmp_path / f"{report_ids['pdf']}.pdf"
    lost_pdf_path.unlink()
    recovered_download = client.get(
        f"/api/v1/analyses/{created['id']}/reports/{report_ids['pdf']}/download"
    )
    assert recovered_download.status_code == 200
    assert recovered_download.content.startswith(b"%PDF-")
    assert lost_pdf_path.is_file()
    deleted = client.delete(f"/api/v1/analyses/{created['id']}")
    assert deleted.status_code == 200
    assert not any((tmp_path / f"{report_id}.{extension}").exists() for extension, report_id in report_ids.items())


def test_report_options_validate_period_and_sources(client: TestClient) -> None:
    created = client.post(
        "/api/v1/analyses",
        json={"company_name": "Invalid Report Test"},
    ).json()
    reversed_period = client.post(
        f"/api/v1/analyses/{created['id']}/reports",
        json={"format": "pdf", "period_start": "2026-04-01", "period_end": "2026-03-01"},
    )
    assert reversed_period.status_code == 422

    invalid_source = client.post(
        f"/api/v1/analyses/{created['id']}/reports",
        json={"format": "pdf", "sources": [" "]},
    )
    assert invalid_source.status_code == 422


def test_analysis_history_search_pagination_and_delete(client: TestClient) -> None:
    first = client.post(
        "/api/v1/analyses",
        json={"company_name": "History Alpha"},
    ).json()
    second = client.post(
        "/api/v1/analyses",
        json={"product_name": "History Beta"},
    ).json()
    imported = client.post(
        f"/api/v1/analyses/{first['id']}/reviews/import",
        files={"file": ("reviews.csv", b"text\nA real imported review\n", "text/csv")},
    )
    assert imported.status_code == 200

    history = client.get("/api/v1/analyses", params={"page": 1, "page_size": 1})
    assert history.status_code == 200
    assert history.json()["total_items"] == 2
    assert history.json()["total_pages"] == 2
    assert history.json()["items"][0]["id"] == second["id"]
    assert history.json()["items"][0]["review_count"] == 0

    searched = client.get("/api/v1/analyses", params={"search": "alpha"})
    assert searched.status_code == 200
    assert searched.json()["total_items"] == 1
    assert searched.json()["items"][0]["id"] == first["id"]
    assert searched.json()["items"][0]["review_count"] == 1

    deleted = client.delete(f"/api/v1/analyses/{first['id']}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert client.get(f"/api/v1/analyses/{first['id']}").status_code == 404
    assert client.delete("/api/v1/analyses/not-a-real-analysis").status_code == 404


def test_comparison_uses_same_period_and_reports_source_coverage(client: TestClient) -> None:
    first = client.post(
        "/api/v1/analyses",
        json={"company_name": "Compare Alpha"},
    ).json()
    second = client.post(
        "/api/v1/analyses",
        json={"company_name": "Compare Beta"},
    ).json()
    first_csv = (
        "text,rating,date,source,review_url\n"
        '"Fast and reliable checkout",5,2026-03-10,Google Play,https://reviews.example/alpha-1\n'
        '"Payment is broken and slow",1,2026-04-08,Google Play,https://reviews.example/alpha-2\n'
        '"Outside the comparison window",5,2026-05-01,Google Play,https://reviews.example/alpha-3\n'
        '"Review date is missing",4,,Google Play,https://reviews.example/alpha-4\n'
    )
    second_csv = (
        "text,rating,date,source,review_url\n"
        '"The app is easy to use",4,2026-03-15,Reddit,https://reviews.example/beta-1\n'
    )
    assert client.post(
        f"/api/v1/analyses/{first['id']}/reviews/import",
        files={"file": ("alpha.csv", first_csv.encode(), "text/csv")},
    ).status_code == 200
    assert client.post(
        f"/api/v1/analyses/{second['id']}/reviews/import",
        files={"file": ("beta.csv", second_csv.encode(), "text/csv")},
    ).status_code == 200
    assert client.post(f"/api/v1/analyses/{first['id']}/sentiment/analyze").status_code == 202
    assert client.post(f"/api/v1/analyses/{second['id']}/sentiment/analyze").status_code == 202

    response = client.post(
        "/api/v1/comparisons",
        json={
            "analysis_a_id": first["id"],
            "analysis_b_id": second["id"],
            "period_start": "2026-03-01",
            "period_end": "2026-04-30",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["analysis_a"]["total_reviews"] == 2
    assert body["analysis_a"]["average_rating"] == 3
    assert body["analysis_a"]["negative_count"] == 1
    assert body["analysis_b"]["total_reviews"] == 1
    assert body["analysis_b"]["average_rating"] == 4
    assert body["analysis_a"]["review_volume"] == [
        {
            "month": "2026-03",
            "total_reviews": 1,
            "average_rating": 5.0,
            "analyzed_reviews": 1,
            "positive_percent": 100.0,
            "negative_percent": 0.0,
            "neutral_percent": 0.0,
        },
        {
            "month": "2026-04",
            "total_reviews": 1,
            "average_rating": 1.0,
            "analyzed_reviews": 1,
            "positive_percent": 0.0,
            "negative_percent": 100.0,
            "neutral_percent": 0.0,
        },
    ]
    assert body["analysis_a"]["sources"] == [
        {"platform": "Google Play", "status": "imported", "review_count": 2}
    ]
    assert body["analysis_b"]["sources"] == [
        {"platform": "Reddit", "status": "imported", "review_count": 1}
    ]
    assert "same review-date window" in body["coverage_note"]


def test_comparison_rejects_same_analysis_invalid_period_and_unknown_owner(client: TestClient) -> None:
    created = client.post(
        "/api/v1/analyses",
        json={"company_name": "Compare Validation"},
    ).json()
    same_analysis = client.post(
        "/api/v1/comparisons",
        json={
            "analysis_a_id": created["id"],
            "analysis_b_id": created["id"],
            "period_start": "2026-03-01",
            "period_end": "2026-03-31",
        },
    )
    invalid_period = client.post(
        "/api/v1/comparisons",
        json={
            "analysis_a_id": created["id"],
            "analysis_b_id": "missing-analysis",
            "period_start": "2026-04-01",
            "period_end": "2026-03-31",
        },
    )
    missing_analysis = client.post(
        "/api/v1/comparisons",
        json={
            "analysis_a_id": created["id"],
            "analysis_b_id": "missing-analysis",
            "period_start": "2026-03-01",
            "period_end": "2026-03-31",
        },
    )
    assert same_analysis.status_code == 422
    assert invalid_period.status_code == 422
    assert missing_analysis.status_code == 404


def test_end_to_end_review_intelligence_workflow(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("REPORT_STORAGE_DIR", str(tmp_path))
    get_settings.cache_clear()
    analysis_a = client.post(
        "/api/v1/analyses",
        json={
            "company_name": "Workflow Alpha",
            "product_name": "Alpha Checkout",
            "period_start": "2026-03-01",
            "period_end": "2026-03-31",
            "requested_sources": ["google-play"],
        },
    ).json()
    analysis_b = client.post(
        "/api/v1/analyses",
        json={"company_name": "Workflow Beta", "requested_sources": ["reddit"]},
    ).json()

    upload_a = client.post(
        f"/api/v1/analyses/{analysis_a['id']}/reviews/import",
        files={
            "file": (
                "alpha.csv",
                b"text,rating,date,source,review_url\n"
                b'"The checkout is fast and easy",5,2026-03-12,Google Play,https://reviews.example/alpha\n'
                b'"Payment is broken and very slow",1,2026-03-19,Google Play,https://reviews.example/alpha-complaint\n',
                "text/csv",
            )
        },
    )
    upload_b = client.post(
        f"/api/v1/analyses/{analysis_b['id']}/reviews/import",
        files={
            "file": (
                "beta.csv",
                b"text,rating,date,source,review_url\n"
                b'"The payment is confusing and frustrating",2,2026-03-14,Reddit,https://reviews.example/beta\n',
                "text/csv",
            )
        },
    )
    assert upload_a.status_code == upload_b.status_code == 200
    assert upload_a.json()["imported_count"] == 2
    assert upload_b.json()["imported_count"] == 1

    assert client.post(f"/api/v1/analyses/{analysis_a['id']}/sentiment/analyze").status_code == 202
    assert client.post(f"/api/v1/analyses/{analysis_b['id']}/sentiment/analyze").status_code == 202
    sentiment = client.get(f"/api/v1/analyses/{analysis_a['id']}/sentiment/results")
    assert sentiment.status_code == 200
    assert sentiment.json()["analyzed_reviews"] == 2
    assert sentiment.json()["positive_count"] == 1
    assert sentiment.json()["negative_count"] == 1

    insights = client.post(f"/api/v1/analyses/{analysis_a['id']}/insights/generate")
    assert insights.status_code == 200
    assert insights.json()["status"] == "generated"
    assert any(
        review["review_url"] == "https://reviews.example/alpha-complaint"
        for insight in insights.json()["insights"]
        for review in insight["supporting_reviews"]
    )
    analytics = client.get(f"/api/v1/analyses/{analysis_a['id']}/analytics")
    assert analytics.status_code == 200
    assert analytics.json()["total_reviews"] == 2
    assert analytics.json()["average_rating"] == 3

    comparison = client.post(
        "/api/v1/comparisons",
        json={
            "analysis_a_id": analysis_a["id"],
            "analysis_b_id": analysis_b["id"],
            "period_start": "2026-03-01",
            "period_end": "2026-03-31",
        },
    )
    assert comparison.status_code == 200
    assert comparison.json()["analysis_a"]["total_reviews"] == 2
    assert comparison.json()["analysis_b"]["total_reviews"] == 1
    assert comparison.json()["analysis_a"]["sources"][0]["platform"] == "Google Play"
    assert comparison.json()["analysis_b"]["sources"][0]["platform"] == "Reddit"

    report = client.post(
        f"/api/v1/analyses/{analysis_a['id']}/reports",
        json={
            "format": "pdf",
            "period_start": "2026-03-01",
            "period_end": "2026-03-31",
            "sources": ["google_play"],
            "sections": ["executive_summary", "sentiment_analysis", "appendix"],
            "include_charts": True,
            "include_recommendations": True,
            "include_sample_reviews": True,
        },
    )
    assert report.status_code == 201
    assert report.json()["status"] == "completed"
    download = client.get(f"/api/v1{report.json()['download_url']}")
    assert download.status_code == 200
    assert download.content.startswith(b"%PDF-")

    history = client.get("/api/v1/analyses", params={"page_size": 10})
    assert history.status_code == 200
    assert history.json()["total_items"] == 2
    assert {item["id"] for item in history.json()["items"]} == {analysis_a["id"], analysis_b["id"]}
    subject_search = client.get("/api/v1/analyses", params={"search": "Alpha Checkout"})
    assert subject_search.status_code == 200
    assert subject_search.json()["total_items"] == 1
    assert subject_search.json()["items"][0]["id"] == analysis_a["id"]
    company_search = client.get("/api/v1/analyses", params={"search": "Workflow Alpha"})
    assert company_search.status_code == 200
    assert company_search.json()["total_items"] == 1
    assert company_search.json()["items"][0]["id"] == analysis_a["id"]

    deleted = client.delete(f"/api/v1/analyses/{analysis_a['id']}")
    assert deleted.status_code == 200
    assert not (tmp_path / f"{report.json()['id']}.pdf").exists()
    assert client.get(f"/api/v1/analyses/{analysis_a['id']}").status_code == 404
