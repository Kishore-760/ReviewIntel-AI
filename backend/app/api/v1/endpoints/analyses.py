from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from datetime import date
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import engine, get_db
from app.models import GeneratedReport, User
from app.schemas.analytics import AnalysisAnalyticsRead
from app.schemas.analysis import AnalysisCreate, AnalysisRead, CsvImportRead
from app.schemas.insight import InsightGenerationRead, InsightResultsRead
from app.schemas.review import ReviewPageRead
from app.schemas.sentiment import SentimentResultsRead, SentimentRunRead
from app.schemas.report import ReportCreate, ReportListRead, ReportRead
from app.schemas.history import AnalysisDeleteRead, AnalysisHistoryRead
from app.services.auth import get_current_user
from app.services.reviews import get_review_page
from app.services.analytics import get_analysis_analytics
from app.services.insights import generate_insights, get_insight_results
from app.services.collection.csv_import import MAX_CSV_BYTES, import_csv_reviews
from app.services.collection.review_collection import queue_review_collection
from app.services.analysis.sentiment import get_model_info
from app.services.analysis.sentiment_jobs import (
    get_sentiment_results,
    queue_sentiment_analysis,
    run_sentiment_analysis,
)
from app.services.analysis.requests import (
    create_analysis_request,
    get_analysis_for_owner,
)
from app.services.reports import create_report, ensure_report_file, get_report_for_owner
from app.services.history import delete_analysis as delete_analysis_record
from app.services.history import get_analysis_history

router = APIRouter(prefix="/analyses", tags=["analyses"])


@router.get(
    "",
    response_model=AnalysisHistoryRead,
    summary="List and search saved analyses",
)
def list_analyses(
    page: int = 1,
    page_size: int = 20,
    search: str | None = None,
    analysis_status: str | None = None,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_user),
) -> AnalysisHistoryRead:
    if page < 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="page must be greater than or equal to 1.",
        )
    if not 1 <= page_size <= 100:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="page_size must be between 1 and 100.",
        )
    if search is not None and len(search) > 240:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="search must be at most 240 characters.",
        )
    if analysis_status is not None and len(analysis_status) > 32:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="analysis_status must be at most 32 characters.",
        )
    return AnalysisHistoryRead.model_validate(
        get_analysis_history(
            db,
            owner,
            page=page,
            page_size=page_size,
            search=search,
            status_filter=analysis_status,
        )
    )


@router.post(
    "",
    response_model=AnalysisRead,
    status_code=status.HTTP_201_CREATED,
    summary="Save a company or product analysis request",
)
def create_analysis(
    request: AnalysisCreate,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_user),
) -> AnalysisRead:
    return create_analysis_request(db, owner, request)


@router.get(
    "/{analysis_id}",
    response_model=AnalysisRead,
    summary="Get analysis request status",
)
def read_analysis(
    analysis_id: str,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_user),
) -> AnalysisRead:
    return get_analysis_for_owner(db, owner, analysis_id)


@router.post(
    "/{analysis_id}/reviews/collect",
    response_model=AnalysisRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start authorized collection from selected review sources",
)
def collect_analysis_reviews(
    analysis_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_user),
) -> AnalysisRead:
    analysis = queue_review_collection(db, owner, analysis_id, background_tasks, engine)
    return AnalysisRead.model_validate(analysis)


@router.delete(
    "/{analysis_id}",
    response_model=AnalysisDeleteRead,
    summary="Delete a saved analysis and its generated reports",
)
def remove_analysis(
    analysis_id: str,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_user),
) -> AnalysisDeleteRead:
    return AnalysisDeleteRead.model_validate(
        delete_analysis_record(db, owner, analysis_id)
    )


@router.post(
    "/{analysis_id}/reviews/import",
    response_model=CsvImportRead,
    status_code=status.HTTP_200_OK,
    summary="Import attributed customer reviews from a CSV file",
)
async def import_reviews_csv(
    analysis_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_user),
) -> CsvImportRead:
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Upload a .csv file.",
        )
    file_bytes = await file.read(MAX_CSV_BYTES + 1)
    await file.close()
    result = import_csv_reviews(db, owner, analysis_id, file_bytes)
    return CsvImportRead(
        imported_count=result.imported_count,
        duplicate_count=result.duplicate_count,
        skipped_outside_period_count=result.skipped_outside_period_count,
        skipped_undated_count=result.skipped_undated_count,
        total_reviews=result.total_reviews,
        source_counts=result.source_counts,
    )


@router.get(
    "/{analysis_id}/reviews",
    response_model=ReviewPageRead,
    summary="Search and filter reviews for an analysis",
)
def list_analysis_reviews(
    analysis_id: str,
    page: int = 1,
    page_size: int = 20,
    search: str | None = None,
    source: str | None = None,
    rating: float | None = None,
    sentiment: str | None = None,
    category: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_user),
) -> ReviewPageRead:
    if page < 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="page must be greater than or equal to 1.",
        )
    if not 1 <= page_size <= 100:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="page_size must be between 1 and 100.",
        )
    if rating is not None and not 1 <= rating <= 5:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="rating must be between 1 and 5.",
        )
    if sentiment is not None and sentiment not in {"positive", "negative", "neutral"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="sentiment must be positive, negative, or neutral.",
        )
    if date_from and date_to and date_from > date_to:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="date_from must be on or before date_to.",
        )

    result = get_review_page(
        db,
        owner,
        analysis_id,
        page=page,
        page_size=page_size,
        search=search,
        source=source,
        rating=rating,
        sentiment=sentiment,
        category=category,
        date_from=date_from,
        date_to=date_to,
    )
    return ReviewPageRead.model_validate(result)


@router.post(
    "/{analysis_id}/sentiment/analyze",
    response_model=SentimentRunRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Queue sentiment and category analysis for imported reviews",
)
def analyze_reviews_sentiment(
    analysis_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_user),
) -> SentimentRunRead:
    review_count = queue_sentiment_analysis(db, owner, analysis_id)
    model_info = get_model_info()
    background_tasks.add_task(run_sentiment_analysis, analysis_id, db.get_bind())
    return SentimentRunRead(
        analysis_id=analysis_id,
        status="analysis_queued",
        model_name=model_info["model_name"],
        total_reviews=review_count,
    )


@router.get(
    "/{analysis_id}/sentiment/results",
    response_model=SentimentResultsRead,
    summary="Get sentiment and category analysis results",
)
def read_sentiment_results(
    analysis_id: str,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_user),
) -> SentimentResultsRead:
    return SentimentResultsRead.model_validate(
        get_sentiment_results(db, owner, analysis_id)
    )


@router.get(
    "/{analysis_id}/analytics",
    response_model=AnalysisAnalyticsRead,
    summary="Get chart-ready metrics for an analysis",
)
def read_analysis_analytics(
    analysis_id: str,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_user),
) -> AnalysisAnalyticsRead:
    return AnalysisAnalyticsRead.model_validate(
        get_analysis_analytics(db, owner, analysis_id)
    )


@router.get(
    "/{analysis_id}/insights",
    response_model=InsightResultsRead,
    summary="Get evidence-linked findings and recommendations",
)
def read_analysis_insights(
    analysis_id: str,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_user),
) -> InsightResultsRead:
    return InsightResultsRead.model_validate(
        get_insight_results(db, owner, analysis_id)
    )


@router.post(
    "/{analysis_id}/reports",
    response_model=ReportRead,
    status_code=status.HTTP_201_CREATED,
    summary="Generate and persist a PDF or DOCX analysis report",
)
def generate_analysis_report(
    analysis_id: str,
    request: ReportCreate,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_user),
) -> ReportRead:
    report = create_report(db, owner, analysis_id, request)
    return ReportRead(
        id=report.id,
        analysis_id=report.analysis_id,
        format=report.format,
        status=report.status,
        options=report.options,
        error_message=report.error_message,
        created_at=report.created_at,
        updated_at=report.updated_at,
        download_url=f"/analyses/{analysis_id}/reports/{report.id}/download",
    )


@router.get(
    "/{analysis_id}/reports",
    response_model=ReportListRead,
    summary="List generated reports for an analysis",
)
def list_analysis_reports(
    analysis_id: str,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_user),
) -> ReportListRead:
    get_analysis_for_owner(db, owner, analysis_id)
    reports = list(
        db.scalars(
            select(GeneratedReport)
            .where(
                GeneratedReport.analysis_id == analysis_id,
                GeneratedReport.user_id == owner.id,
            )
            .order_by(GeneratedReport.created_at.desc())
        )
    )
    return ReportListRead(
        items=[
            ReportRead(
                id=report.id,
                analysis_id=report.analysis_id,
                format=report.format,
                status=report.status,
                options=report.options,
                error_message=report.error_message,
                created_at=report.created_at,
                updated_at=report.updated_at,
                download_url=(
                    f"/analyses/{analysis_id}/reports/{report.id}/download"
                    if report.status == "completed"
                    else None
                ),
            )
            for report in reports
        ],
        total_items=len(reports),
    )


@router.get(
    "/{analysis_id}/reports/{report_id}/download",
    response_class=FileResponse,
    summary="Download a generated PDF or DOCX report",
)
def download_analysis_report(
    analysis_id: str,
    report_id: str,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_user),
) -> FileResponse:
    report = get_report_for_owner(db, owner, report_id)
    if report.analysis_id != analysis_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report was not found.")
    if report.status != "completed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Report is not ready for download.")
    file_path = ensure_report_file(db, owner, report)
    media_type = (
        "application/pdf"
        if report.format == "pdf"
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    return FileResponse(
        path=file_path,
        media_type=media_type,
        filename=f"reviewintel-{analysis_id}.{report.format}",
    )


@router.post(
    "/{analysis_id}/insights/generate",
    response_model=InsightGenerationRead,
    summary="Generate evidence-linked insights from analyzed reviews",
)
def create_analysis_insights(
    analysis_id: str,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_user),
) -> InsightGenerationRead:
    return InsightGenerationRead.model_validate(
        generate_insights(db, owner, analysis_id)
    )
