from datetime import UTC, date, datetime
from types import SimpleNamespace

import httpx
import pytest

from app.core.config import Settings
from app.services.collection.connectors import collectors


def test_google_play_parses_review_timestamp(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(collectors, "_google_access_token", lambda *_: "test-access-token")
    response_payload = {
        "reviews": [
            {
                "reviewId": "review-1",
                "comments": [
                    {
                        "userComment": {
                            "text": "Actual Play Store review",
                            "lastModified": "2026-03-01T10:00:00Z",
                            "starRating": 5,
                            "appVersionName": "2.1",
                        }
                    }
                ],
            }
        ]
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer test-access-token"
        return httpx.Response(200, json=response_payload)

    analysis = SimpleNamespace(
        period_start=date(2026, 1, 1),
        period_end=date(2026, 12, 31),
    )
    settings = Settings(
        google_play_package_name="com.example.app",
        google_play_service_account_json="{}",
    )
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        reviews = collectors.collect_google_play(analysis, {}, settings, client)

    assert len(reviews) == 1
    assert reviews[0].text == "Actual Play Store review"
    assert reviews[0].rating == 5
    assert reviews[0].review_date == datetime(2026, 3, 1, 10, 0, tzinfo=UTC)


def test_youtube_channel_id_fetches_channel_comments_without_name_search() -> None:
    response_payload = {
        "items": [
            {
                "id": "comment-1",
                "snippet": {
                    "topLevelComment": {
                        "id": "comment-1",
                        "snippet": {
                            "videoId": "abcdefghijk",
                            "textDisplay": "Actual channel comment",
                            "publishedAt": "2026-03-02T10:00:00Z",
                        },
                    }
                },
            }
        ]
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/commentThreads")
        assert request.url.params["allThreadsRelatedToChannelId"] == "UC" + "a" * 22
        assert "q" not in request.url.params
        return httpx.Response(200, json=response_payload)

    analysis = SimpleNamespace(
        period_start=None,
        period_end=None,
    )
    settings = Settings(youtube_api_key="test-key")
    identifiers = {"youtube_channel_id": "UC" + "a" * 22}
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        reviews = collectors.collect_youtube(analysis, identifiers, settings, client)

    assert len(reviews) == 1
    assert reviews[0].text == "Actual channel comment"
    assert reviews[0].rating is None
    assert reviews[0].review_url.endswith("&lc=comment-1")
