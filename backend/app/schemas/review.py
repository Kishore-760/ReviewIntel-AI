from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ReviewRead(BaseModel):
    id: str
    text: str
    rating: float | None
    review_date: datetime | None
    source: str
    review_url: str | None
    product_version: str | None
    provenance: str
    is_demo: bool
    sentiment: str | None
    categories: list[str]


class ReviewPageRead(BaseModel):
    items: list[ReviewRead]
    page: int
    page_size: int
    total_items: int
    total_pages: int
    available_sources: list[str]
    available_categories: list[str]
    available_sentiments: list[str]

    model_config = ConfigDict(from_attributes=True)
