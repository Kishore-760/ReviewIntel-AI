from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import User
from app.schemas.comparison import ComparisonCreate, ComparisonRead
from app.services.auth import get_current_user
from app.services.comparison import compare_analyses

router = APIRouter(prefix="/comparisons", tags=["comparisons"])


@router.post(
    "",
    response_model=ComparisonRead,
    summary="Compare two analyses over the same review-date window",
)
def create_comparison(
    request: ComparisonCreate,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_user),
) -> ComparisonRead:
    return ComparisonRead.model_validate(compare_analyses(db, owner, request))
