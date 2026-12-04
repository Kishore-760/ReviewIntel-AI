import csv
from dataclasses import dataclass
from datetime import UTC, date, datetime
from hashlib import sha256
from io import StringIO
import re
from urllib.parse import urlparse

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import AnalysisJob, Review, ReviewSource, User
from app.services.analysis.sentiment_jobs import invalidate_analysis_results

MAX_CSV_BYTES = 5 * 1024 * 1024
MAX_CSV_ROWS = 10_000
REQUIRED_COLUMNS = {"text"}
OPTIONAL_COLUMNS = {
    "rating",
    "date",
    "source",
    "product_version",
    "review_url",
    "external_review_id",
}
SOURCE_ALIASES = {
    "google play": "google_play",
    "google-play": "google_play",
    "google_play": "google_play",
    "app store": "apple_app_store",
    "apple app store": "apple_app_store",
    "apple_app_store": "apple_app_store",
    "reddit": "reddit",
    "youtube": "youtube",
    "trustpilot": "trustpilot",
    "csv": "csv_upload",
    "csv upload": "csv_upload",
    "csv_upload": "csv_upload",
}


@dataclass(frozen=True)
class ImportedReview:
    text: str
    rating: float | None
    review_date: datetime | None
    platform: str
    product_version: str | None
    review_url: str | None
    external_review_id: str | None
    fingerprint: str


@dataclass(frozen=True)
class CsvImportResult:
    imported_count: int
    duplicate_count: int
    skipped_outside_period_count: int
    skipped_undated_count: int
    total_reviews: int
    source_counts: dict[str, int]


def _normalize_header(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", "_", value.strip().lower())


def _parse_review_date(value: str, row_number: int) -> datetime | None:
    normalized = value.strip()
    if not normalized:
        return None
    try:
        parsed_date = date.fromisoformat(normalized)
        return datetime.combine(parsed_date, datetime.min.time(), tzinfo=UTC)
    except ValueError:
        pass
    try:
        parsed_datetime = datetime.fromisoformat(normalized.replace("Z", "+00:00"))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Row {row_number}: date must use ISO 8601 format (YYYY-MM-DD or timestamp).",
        ) from exc
    if parsed_datetime.tzinfo is None:
        parsed_datetime = parsed_datetime.replace(tzinfo=UTC)
    return parsed_datetime


def _parse_rating(value: str, row_number: int) -> float | None:
    normalized = value.strip()
    if not normalized:
        return None
    try:
        rating = float(normalized)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Row {row_number}: rating must be a number from 1 to 5.",
        ) from exc
    if not 1 <= rating <= 5:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Row {row_number}: rating must be between 1 and 5.",
        )
    return rating


def _normalize_platform(value: str) -> str:
    normalized = value.strip().lower()
    if not normalized:
        return "csv_upload"
    if normalized in SOURCE_ALIASES:
        return SOURCE_ALIASES[normalized]
    slug = re.sub(r"[^a-z0-9]+", "_", normalized).strip("_")
    return f"imported_{slug}"[:80] or "csv_upload"


def _normalize_review_url(value: str, row_number: int) -> str | None:
    normalized = value.strip()
    if not normalized:
        return None
    parsed = urlparse(normalized)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Row {row_number}: review_url must be an absolute HTTP or HTTPS URL.",
        )
    return normalized[:2048]


def _read_csv(file_bytes: bytes) -> list[ImportedReview]:
    try:
        content = file_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="CSV must be encoded as UTF-8.",
        ) from exc

    reader = csv.DictReader(StringIO(content))
    if not reader.fieldnames:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="CSV must include a header row with a text column.",
        )

    normalized_headers = [_normalize_header(header) for header in reader.fieldnames]
    if len(set(normalized_headers)) != len(normalized_headers):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="CSV contains duplicate column names after normalization.",
        )

    headers = set(normalized_headers)
    missing_columns = REQUIRED_COLUMNS - headers
    if missing_columns:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"CSV is missing required columns: {', '.join(sorted(missing_columns))}.",
        )
    unknown_columns = headers - REQUIRED_COLUMNS - OPTIONAL_COLUMNS
    if unknown_columns:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"CSV contains unsupported columns: {', '.join(sorted(unknown_columns))}.",
        )

    normalized_rows: list[ImportedReview] = []
    for row_number, raw_row in enumerate(reader, start=2):
        if row_number - 1 > MAX_CSV_ROWS:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"CSV cannot contain more than {MAX_CSV_ROWS} data rows.",
            )
        if None in raw_row and raw_row[None]:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Row {row_number}: more values were provided than the header defines.",
            )
        row = {
            _normalize_header(header): (value or "").strip()
            for header, value in raw_row.items()
            if header is not None
        }
        text = row.get("text", "").strip()
        if not text:
            continue

        rating = _parse_rating(row.get("rating", ""), row_number)
        review_date = _parse_review_date(row.get("date", ""), row_number)
        platform = _normalize_platform(row.get("source", ""))
        review_url = _normalize_review_url(row.get("review_url", ""), row_number)
        external_review_id = row.get("external_review_id", "").strip() or None
        product_version = row.get("product_version", "").strip() or None
        fingerprint_payload = "\x1f".join(
            (
                platform,
                re.sub(r"\s+", " ", text).casefold(),
                str(rating) if rating is not None else "",
                review_date.isoformat() if review_date else "",
            )
        )
        fingerprint = sha256(fingerprint_payload.encode("utf-8")).hexdigest()

        normalized_rows.append(
            ImportedReview(
                text=text,
                rating=rating,
                review_date=review_date,
                platform=platform,
                product_version=product_version,
                review_url=review_url,
                external_review_id=external_review_id,
                fingerprint=fingerprint,
            )
        )

    if not normalized_rows:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="CSV does not contain any non-empty review text rows.",
        )
    return normalized_rows


def import_csv_reviews(
    db: Session,
    owner: User,
    analysis_id: str,
    file_bytes: bytes,
) -> CsvImportResult:
    if not file_bytes:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Uploaded CSV is empty.")
    if len(file_bytes) > MAX_CSV_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"CSV cannot exceed {MAX_CSV_BYTES // (1024 * 1024)} MB.",
        )

    rows = _read_csv(file_bytes)
    analysis = db.scalar(
        select(AnalysisJob).where(
            AnalysisJob.id == analysis_id,
            AnalysisJob.user_id == owner.id,
        )
    )
    if analysis is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis was not found.")

    eligible_rows: list[ImportedReview] = []
    skipped_outside_period_count = 0
    skipped_undated_count = 0
    for row in rows:
        if row.review_date is None:
            if analysis.period_start is not None or analysis.period_end is not None:
                skipped_undated_count += 1
                continue
        else:
            review_day = row.review_date.astimezone(UTC).date()
            if (
                (analysis.period_start is not None and review_day < analysis.period_start)
                or (analysis.period_end is not None and review_day > analysis.period_end)
            ):
                skipped_outside_period_count += 1
                continue
        eligible_rows.append(row)

    source_platforms = {row.platform for row in eligible_rows}
    if not source_platforms:
        total_reviews = db.scalar(
            select(func.count(Review.id)).where(Review.analysis_id == analysis.id)
        ) or 0
        return CsvImportResult(
            imported_count=0,
            duplicate_count=0,
            skipped_outside_period_count=skipped_outside_period_count,
            skipped_undated_count=skipped_undated_count,
            total_reviews=total_reviews,
            source_counts={},
        )

    sources = {
        source.platform: source
        for source in db.scalars(
            select(ReviewSource).where(
                ReviewSource.analysis_id == analysis.id,
                ReviewSource.platform.in_(source_platforms),
            )
        )
    }
    for platform in source_platforms - sources.keys():
        sources[platform] = ReviewSource(
            analysis=analysis,
            platform=platform,
            status="imported",
        )
        db.add(sources[platform])
    db.flush()

    source_ids = [source.id for source in sources.values()]
    existing_reviews = db.execute(
        select(Review.source_id, Review.fingerprint, Review.external_review_id).where(
            Review.source_id.in_(source_ids),
        )
    ).all()
    existing_fingerprints = {
        (source_id, fingerprint) for source_id, fingerprint, _ in existing_reviews
    }
    existing_external_ids = {
        (source_id, external_id)
        for source_id, _, external_id in existing_reviews
        if external_id is not None
    }
    imported_count = 0
    duplicate_count = 0
    source_counts: dict[str, int] = {}
    seen_in_file: set[tuple[str, str]] = set()
    seen_external_ids: set[tuple[str, str]] = set()

    for row in eligible_rows:
        source = sources[row.platform]
        source_counts[row.platform] = source_counts.get(row.platform, 0) + 1
        identity = (source.id, row.fingerprint)
        external_identity = (
            (source.id, row.external_review_id)
            if row.external_review_id is not None
            else None
        )
        if (
            identity in existing_fingerprints
            or identity in seen_in_file
            or (
                external_identity is not None
                and (
                    external_identity in existing_external_ids
                    or external_identity in seen_external_ids
                )
            )
        ):
            duplicate_count += 1
            continue
        seen_in_file.add(identity)
        if external_identity is not None:
            seen_external_ids.add(external_identity)
        db.add(
            Review(
                analysis_id=analysis.id,
                source=source,
                external_review_id=row.external_review_id,
                fingerprint=row.fingerprint,
                text=row.text,
                rating=row.rating,
                review_date=row.review_date,
                product_version=row.product_version,
                review_url=row.review_url,
                provenance="imported",
                is_demo=False,
            )
        )
        imported_count += 1

    db.flush()
    for platform, source in sources.items():
        if platform in source_counts:
            source.status = "imported"
            source.reviews_found = db.scalar(
                select(func.count(Review.id)).where(Review.source_id == source.id)
            )
            source.error_message = None

    if imported_count > 0:
        analysis.status = "reviews_imported"
        invalidate_analysis_results(db, analysis.id)
    db.commit()
    total_reviews = db.scalar(
        select(func.count(Review.id)).where(Review.analysis_id == analysis.id)
    ) or 0
    return CsvImportResult(
        imported_count=imported_count,
        duplicate_count=duplicate_count,
        skipped_outside_period_count=skipped_outside_period_count,
        skipped_undated_count=skipped_undated_count,
        total_reviews=total_reviews,
        source_counts=source_counts,
    )
