import json
import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

import httpx
import jwt

from app.core.config import Settings, get_settings
from app.models import AnalysisJob

logger = logging.getLogger(__name__)

MAX_REVIEWS_PER_SOURCE = 100
GOOGLE_PUBLISHER_SCOPE = "https://www.googleapis.com/auth/androidpublisher"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_REVIEWS_URL = "https://androidpublisher.googleapis.com/androidpublisher/v3/applications"
APPLE_API_URL = "https://api.appstoreconnect.apple.com/v1/apps"
REDDIT_TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
REDDIT_API_URL = "https://oauth.reddit.com"
YOUTUBE_API_URL = "https://youtube.googleapis.com/youtube/v3"


class CollectionUnavailable(Exception):
    """Raised when a source cannot be collected with the current configuration."""


@dataclass(frozen=True)
class CollectedReview:
    external_review_id: str | None
    text: str
    rating: float | None
    review_date: datetime | None
    product_version: str | None
    review_url: str | None


def _secret(value: Any) -> str | None:
    return value.get_secret_value() if value is not None else None


def _response_items(payload: object, key: str) -> list[dict[str, Any]]:
    if not isinstance(payload, dict) or not isinstance(payload.get(key), list):
        raise ValueError(f"Provider response must include a {key} array.")
    items = payload[key]
    if any(not isinstance(item, dict) for item in items):
        raise ValueError(f"Provider response {key} entries must be objects.")
    return items


def _iso_datetime(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed


def _in_period(review: CollectedReview, analysis: AnalysisJob) -> bool:
    if review.review_date is None:
        return analysis.period_start is None and analysis.period_end is None
    review_day = review.review_date.astimezone(UTC).date()
    return not (
        (analysis.period_start is not None and review_day < analysis.period_start)
        or (analysis.period_end is not None and review_day > analysis.period_end)
    )


def _request(
    client: httpx.Client,
    method: str,
    url: str,
    **kwargs: Any,
) -> httpx.Response:
    try:
        response = client.request(method, url, **kwargs)
    except httpx.TimeoutException as exc:
        raise CollectionUnavailable("The source request timed out.") from exc
    except httpx.RequestError as exc:
        raise CollectionUnavailable("The source could not be reached.") from exc
    if response.is_error:
        logger.warning("Review provider returned HTTP %s", response.status_code)
        if response.status_code in {401, 403}:
            raise CollectionUnavailable(
                f"The provider denied access (HTTP {response.status_code}); check credentials and permissions."
            )
        raise CollectionUnavailable(f"The provider returned HTTP {response.status_code}.")
    return response


def _google_access_token(client: httpx.Client, settings: Settings) -> str:
    service_account_json = _secret(settings.google_play_service_account_json)
    if not service_account_json:
        raise CollectionUnavailable("Google Play service-account credentials are not configured.")
    try:
        account = json.loads(service_account_json)
        claims = {
            "iss": account["client_email"],
            "scope": GOOGLE_PUBLISHER_SCOPE,
            "aud": GOOGLE_TOKEN_URL,
            "iat": int(datetime.now(UTC).timestamp()),
            "exp": int(datetime.now(UTC).timestamp()) + 3600,
        }
        assertion = jwt.encode(claims, account["private_key"], algorithm="RS256")
    except (KeyError, TypeError, ValueError, json.JSONDecodeError, jwt.PyJWTError) as exc:
        raise CollectionUnavailable("Google Play service-account JSON is invalid.") from exc
    response = _request(
        client,
        "POST",
        GOOGLE_TOKEN_URL,
        data={
            "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
            "assertion": assertion,
        },
        headers={"Accept": "application/json"},
    )
    token = response.json().get("access_token")
    if not isinstance(token, str) or not token:
        raise CollectionUnavailable("Google did not return an access token.")
    return token


def collect_google_play(
    analysis: AnalysisJob,
    identifiers: dict[str, Any],
    settings: Settings,
    client: httpx.Client,
) -> list[CollectedReview]:
    package_name = identifiers.get("google_play_package_name") or settings.google_play_package_name
    if not package_name or not settings.google_play_service_account_json:
        raise CollectionUnavailable(
            "Configure a Google Play package name and an authorized Android Publisher service account."
        )
    token = _google_access_token(client, settings)
    url = f"{GOOGLE_REVIEWS_URL}/{package_name}/reviews"
    response = _request(
        client,
        "GET",
        url,
        params={"maxResults": 100, "translationLanguage": "en"},
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
    )
    output: list[CollectedReview] = []
    for item in _response_items(response.json(), "reviews"):
        comment = next(
            (
                entry.get("userComment")
                for entry in item.get("comments", [])
                if isinstance(entry.get("userComment"), dict)
            ),
            {},
        )
        text = str(comment.get("text") or "").strip()
        if not text:
            continue
        output.append(
            CollectedReview(
                external_review_id=str(item.get("reviewId") or "") or None,
                text=text,
                rating=comment.get("starRating"),
                review_date=_iso_datetime(comment.get("lastModified")),
                product_version=str(comment.get("appVersionName") or "") or None,
                review_url=f"https://play.google.com/store/apps/details?id={package_name}",
            )
        )
        if len(output) >= MAX_REVIEWS_PER_SOURCE:
            break
    return [review for review in output if _in_period(review, analysis)]


def _apple_token(settings: Settings) -> str:
    key = _secret(settings.apple_private_key)
    if key:
        key = key.replace("\\n", "\n")
    issuer = settings.apple_issuer_id
    key_id = settings.apple_key_id
    if not key or not issuer or not key_id:
        raise CollectionUnavailable(
            "Configure an App Store Connect issuer ID, key ID, and private API key."
        )
    now = int(datetime.now(UTC).timestamp())
    try:
        return jwt.encode(
            {"iss": issuer, "iat": now, "exp": now + 900, "aud": "appstoreconnect-v1"},
            key,
            algorithm="ES256",
            headers={"kid": key_id, "typ": "JWT"},
        )
    except (TypeError, ValueError) as exc:
        raise CollectionUnavailable("The App Store Connect private key is invalid.") from exc


def collect_app_store(
    analysis: AnalysisJob,
    identifiers: dict[str, Any],
    settings: Settings,
    client: httpx.Client,
) -> list[CollectedReview]:
    app_id = identifiers.get("app_store_id") or settings.apple_app_id
    if not app_id:
        raise CollectionUnavailable("Enter the numeric Apple App Store app ID.")
    token = _apple_token(settings)
    url = f"{APPLE_API_URL}/{app_id}/customerReviews"
    response = _request(
        client,
        "GET",
        url,
        params={"limit": 200, "sort": "-createdDate"},
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
    )
    output = []
    for item in _response_items(response.json(), "data"):
        attributes = item.get("attributes") or {}
        text = " ".join(
            part.strip()
            for part in (attributes.get("title") or "", attributes.get("body") or "")
            if part.strip()
        )
        if not text:
            continue
        output.append(
            CollectedReview(
                external_review_id=str(item.get("id") or "") or None,
                text=text,
                rating=attributes.get("rating"),
                review_date=_iso_datetime(attributes.get("createdDate")),
                product_version=str(attributes.get("appVersion") or "") or None,
                review_url=f"https://apps.apple.com/app/id{app_id}?see-all=reviews",
            )
        )
        if len(output) >= MAX_REVIEWS_PER_SOURCE:
            break
    return [review for review in output if _in_period(review, analysis)]


def _reddit_access_token(client: httpx.Client, settings: Settings) -> str:
    client_id = _secret(settings.reddit_client_id)
    client_secret = _secret(settings.reddit_client_secret)
    refresh_token = _secret(settings.reddit_refresh_token)
    if not client_id or not client_secret or not refresh_token:
        raise CollectionUnavailable(
            "Reddit OAuth client credentials and an authorized-user refresh token are required."
        )
    response = _request(
        client,
        "POST",
        REDDIT_TOKEN_URL,
        data={"grant_type": "refresh_token", "refresh_token": refresh_token},
        auth=(client_id, client_secret),
        headers={"User-Agent": settings.reddit_user_agent},
    )
    token = response.json().get("access_token")
    if not isinstance(token, str) or not token:
        raise CollectionUnavailable("Reddit did not return an access token.")
    return token


def collect_reddit(
    analysis: AnalysisJob,
    settings: Settings,
    client: httpx.Client,
) -> list[CollectedReview]:
    token = _reddit_access_token(client, settings)
    terms = [analysis.product_name, analysis.company_name, analysis.subject_name]
    query = " OR ".join(f'"{term}"' for term in dict.fromkeys(terms) if term)
    response = _request(
        client,
        "GET",
        f"{REDDIT_API_URL}/search",
        params={"q": query, "sort": "new", "t": "all", "limit": MAX_REVIEWS_PER_SOURCE},
        headers={"Authorization": f"Bearer {token}", "User-Agent": settings.reddit_user_agent},
    )
    output = []
    payload = response.json()
    data = payload.get("data") if isinstance(payload, dict) else None
    for child in _response_items(data, "children"):
        item = child.get("data") or {}
        text = "\n\n".join(
            part.strip() for part in (item.get("title") or "", item.get("selftext") or "") if part.strip()
        )
        if not text:
            continue
        created = item.get("created_utc")
        output.append(
            CollectedReview(
                external_review_id=str(item.get("id") or "") or None,
                text=text,
                rating=None,
                review_date=datetime.fromtimestamp(created, UTC) if isinstance(created, (int, float)) else None,
                product_version=None,
                review_url=str(item.get("url") or "") or None,
            )
        )
    return [review for review in output if _in_period(review, analysis)][:MAX_REVIEWS_PER_SOURCE]


def collect_youtube(
    analysis: AnalysisJob,
    identifiers: dict[str, Any],
    settings: Settings,
    client: httpx.Client,
) -> list[CollectedReview]:
    api_key = _secret(settings.youtube_api_key)
    if not api_key:
        raise CollectionUnavailable("A YouTube Data API key is not configured.")
    video_ids = list(identifiers.get("youtube_video_ids") or [])
    channel_id = identifiers.get("youtube_channel_id")
    if channel_id and not video_ids:
        response = _request(
            client,
            "GET",
            f"{YOUTUBE_API_URL}/commentThreads",
            params={
                "part": "snippet",
                "allThreadsRelatedToChannelId": channel_id,
                "maxResults": 100,
                "order": "time",
                "textFormat": "plainText",
                "key": api_key,
            },
        )
        output = []
        for item in _response_items(response.json(), "items"):
            comment = item.get("snippet", {}).get("topLevelComment", {})
            attributes = comment.get("snippet") or {}
            text = str(attributes.get("textDisplay") or "").strip()
            if not text:
                continue
            comment_id = str(comment.get("id") or item.get("id") or "")
            video_id = str(attributes.get("videoId") or "")
            output.append(
                CollectedReview(
                    external_review_id=comment_id or None,
                    text=text,
                    rating=None,
                    review_date=_iso_datetime(attributes.get("publishedAt")),
                    product_version=None,
                    review_url=(
                        f"https://www.youtube.com/watch?v={video_id}&lc={comment_id}"
                        if video_id
                        else None
                    ),
                )
            )
        return [review for review in output if _in_period(review, analysis)][:MAX_REVIEWS_PER_SOURCE]

    if not video_ids and not channel_id:
        response = _request(
            client,
            "GET",
            f"{YOUTUBE_API_URL}/search",
            params={
                "part": "snippet",
                "type": "video",
                "q": analysis.subject_name,
                "maxResults": 5,
                "key": api_key,
            },
        )
        video_ids = [
            item.get("id", {}).get("videoId")
            for item in _response_items(response.json(), "items")
            if item.get("id", {}).get("videoId")
        ]
    output = []
    for video_id in video_ids[:5]:
        response = _request(
            client,
            "GET",
            f"{YOUTUBE_API_URL}/commentThreads",
            params={
                "part": "snippet",
                "videoId": video_id,
                "maxResults": 20,
                "order": "time",
                "textFormat": "plainText",
                "key": api_key,
            },
        )
        for item in _response_items(response.json(), "items"):
            comment = item.get("snippet", {}).get("topLevelComment", {})
            attributes = comment.get("snippet") or {}
            text = str(attributes.get("textDisplay") or "").strip()
            if not text:
                continue
            comment_id = str(comment.get("id") or item.get("id") or "")
            output.append(
                CollectedReview(
                    external_review_id=comment_id or None,
                    text=text,
                    rating=None,
                    review_date=_iso_datetime(attributes.get("publishedAt")),
                    product_version=None,
                    review_url=f"https://www.youtube.com/watch?v={video_id}&lc={comment_id}",
                )
            )
            if len(output) >= MAX_REVIEWS_PER_SOURCE:
                break
        if len(output) >= MAX_REVIEWS_PER_SOURCE:
            break
    return [review for review in output if _in_period(review, analysis)][:MAX_REVIEWS_PER_SOURCE]


def collect_trustpilot(
    analysis: AnalysisJob,
    identifiers: dict[str, Any],
    settings: Settings,
    client: httpx.Client,
) -> list[CollectedReview]:
    api_key = _secret(settings.trustpilot_api_key)
    business_unit_id = identifiers.get("trustpilot_business_unit_id")
    if not api_key or not business_unit_id:
        raise CollectionUnavailable(
            "Trustpilot collection requires partner API access and a business unit ID."
        )
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", business_unit_id):
        raise CollectionUnavailable("The Trustpilot business unit ID is invalid.")
    base_url = settings.trustpilot_api_base_url.rstrip("/")
    parsed_base_url = urlparse(base_url)
    if (
        parsed_base_url.scheme != "https"
        or not parsed_base_url.hostname
        or parsed_base_url.username
        or parsed_base_url.password
    ):
        raise CollectionUnavailable("Trustpilot API URL must use HTTPS.")
    response = _request(
        client,
        "GET",
        f"{base_url}/business-units/{business_unit_id}/reviews",
        params={"apikey": api_key, "perPage": MAX_REVIEWS_PER_SOURCE, "page": 1},
        headers={"Accept": "application/json"},
    )
    payload = response.json()
    output = []
    for item in _response_items(payload, "reviews"):
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        review_id = str(item.get("id") or "") or None
        output.append(
            CollectedReview(
                external_review_id=review_id,
                text=text,
                rating=item.get("stars"),
                review_date=_iso_datetime(item.get("createdAt")),
                product_version=None,
                review_url=f"https://www.trustpilot.com/reviews/{review_id}" if review_id else None,
            )
        )
    return [review for review in output if _in_period(review, analysis)][:MAX_REVIEWS_PER_SOURCE]


def collect_authorized_website(
    analysis: AnalysisJob,
    identifiers: dict[str, Any],
    settings: Settings,
    client: httpx.Client,
) -> list[CollectedReview]:
    base_url = settings.review_provider_base_url
    api_key = _secret(settings.review_provider_api_key)
    entity_id = identifiers.get("authorized_website_entity_id")
    if not base_url or not api_key or not entity_id:
        raise CollectionUnavailable(
            "Authorized website collection requires a configured provider, API key, and entity ID."
        )
    parsed = urlparse(base_url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise CollectionUnavailable("Authorized review provider URL must be a plain HTTPS base URL.")
    response = _request(
        client,
        "GET",
        f"{base_url.rstrip('/')}/reviews",
        params={
            "entity_id": entity_id,
            "query": analysis.subject_name,
            "limit": MAX_REVIEWS_PER_SOURCE,
            "since": analysis.period_start.isoformat() if analysis.period_start else None,
            "until": analysis.period_end.isoformat() if analysis.period_end else None,
        },
        headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
    )
    output = []
    for item in _response_items(response.json(), "reviews"):
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        output.append(
            CollectedReview(
                external_review_id=str(item.get("id") or "") or None,
                text=text,
                rating=item.get("rating"),
                review_date=_iso_datetime(item.get("date")),
                product_version=str(item.get("product_version") or "") or None,
                review_url=str(item.get("url") or "") or None,
            )
        )
    return [review for review in output if _in_period(review, analysis)][:MAX_REVIEWS_PER_SOURCE]


def collect_source(
    platform: str,
    analysis: AnalysisJob,
    client: httpx.Client,
) -> list[CollectedReview]:
    settings = get_settings()
    identifiers = analysis.input_details.get("source_identifiers", {})
    if not isinstance(identifiers, dict):
        identifiers = {}
    collectors = {
        "google_play": lambda: collect_google_play(analysis, identifiers, settings, client),
        "apple_app_store": lambda: collect_app_store(analysis, identifiers, settings, client),
        "reddit": lambda: collect_reddit(analysis, settings, client),
        "youtube": lambda: collect_youtube(analysis, identifiers, settings, client),
        "trustpilot": lambda: collect_trustpilot(analysis, identifiers, settings, client),
        "authorized_website": lambda: collect_authorized_website(
            analysis, identifiers, settings, client
        ),
    }
    collector = collectors.get(platform)
    if collector is None:
        raise CollectionUnavailable("This source does not support online collection.")
    return collector()[:MAX_REVIEWS_PER_SOURCE]
