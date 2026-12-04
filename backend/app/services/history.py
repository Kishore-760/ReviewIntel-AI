from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models import AnalysisJob, Company, GeneratedReport, Product, Review, User
from app.services.analysis.requests import get_analysis_for_owner
from app.services.reports import remove_report_file
from app.schemas.analysis import AnalysisRead
from app.schemas.history import AnalysisHistoryItem


def get_analysis_history(
    db: Session,
    owner: User,
    *,
    page: int,
    page_size: int,
    search: str | None,
    status_filter: str | None,
) -> dict[str, object]:
    conditions = [AnalysisJob.user_id == owner.id]
    if search:
        search_pattern = f"%{search.strip()}%"
        conditions.append(
            or_(
                AnalysisJob.subject_name.ilike(search_pattern),
                Company.name.ilike(search_pattern),
                Product.name.ilike(search_pattern),
            )
        )
    if status_filter:
        conditions.append(AnalysisJob.status == status_filter)

    total_items = int(
        db.scalar(
            select(func.count())
            .select_from(AnalysisJob)
            .outerjoin(Company, Company.id == AnalysisJob.company_id)
            .outerjoin(Product, Product.id == AnalysisJob.product_id)
            .where(*conditions)
        ) or 0
    )
    review_count = (
        select(func.count(Review.id))
        .where(Review.analysis_id == AnalysisJob.id)
        .correlate(AnalysisJob)
        .scalar_subquery()
    )
    rows = db.execute(
        select(AnalysisJob, review_count.label("review_count"))
        .options(selectinload(AnalysisJob.sources))
        .outerjoin(Company, Company.id == AnalysisJob.company_id)
        .outerjoin(Product, Product.id == AnalysisJob.product_id)
        .where(*conditions)
        .order_by(AnalysisJob.created_at.desc(), AnalysisJob.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": [
            AnalysisHistoryItem.model_validate(
                {
                    **AnalysisRead.model_validate(analysis).model_dump(),
                    "review_count": int(count),
                }
            )
            for analysis, count in rows
        ],
        "page": page,
        "page_size": page_size,
        "total_items": total_items,
        "total_pages": (total_items + page_size - 1) // page_size,
    }


def delete_analysis(db: Session, owner: User, analysis_id: str) -> dict[str, object]:
    analysis = get_analysis_for_owner(db, owner, analysis_id)
    reports = list(
        db.scalars(
            select(GeneratedReport).where(
                GeneratedReport.analysis_id == analysis_id,
                GeneratedReport.user_id == owner.id,
            )
        )
    )
    try:
        for report in reports:
            remove_report_file(report)
    except OSError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Analysis could not be deleted because a generated report file could not be removed.",
        ) from exc

    db.delete(analysis)
    db.commit()
    return {
        "analysis_id": analysis_id,
        "deleted": True,
        "deleted_at": datetime.now(timezone.utc),
    }
