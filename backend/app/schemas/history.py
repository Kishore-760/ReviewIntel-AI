from datetime import datetime

from pydantic import BaseModel

from app.schemas.analysis import AnalysisRead


class AnalysisHistoryItem(AnalysisRead):
    review_count: int


class AnalysisHistoryRead(BaseModel):
    items: list[AnalysisHistoryItem]
    page: int
    page_size: int
    total_items: int
    total_pages: int


class AnalysisDeleteRead(BaseModel):
    analysis_id: str
    deleted: bool
    deleted_at: datetime
