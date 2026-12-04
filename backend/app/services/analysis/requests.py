from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import AnalysisJob, Company, Product, ReviewSource, User
from app.schemas.analysis import AnalysisCreate
from app.services.collection.connectors.registry import ConnectorRegistry

SOURCE_PLATFORMS = {
    "google-play": "google_play",
    "app-store": "apple_app_store",
    "reddit": "reddit",
    "youtube": "youtube",
    "trustpilot": "trustpilot",
    "authorized-website": "authorized_website",
    "csv": "csv_upload",
}

def create_analysis_request(db: Session, owner: User, request: AnalysisCreate) -> AnalysisJob:
    company: Company | None = None
    product: Product | None = None

    if request.company_name:
        company = db.scalar(
            select(Company).where(
                Company.owner_id == owner.id,
                Company.name == request.company_name,
            )
        )
        if company is None:
            company = Company(
                owner=owner,
                name=request.company_name,
                website_url=str(request.website_url) if request.website_url else None,
                industry=request.industry,
            )
            db.add(company)
            db.flush()
        else:
            if request.website_url:
                company.website_url = str(request.website_url)
            if request.industry:
                company.industry = request.industry

        if request.product_name:
            product = db.scalar(
                select(Product).where(
                    Product.company_id == company.id,
                    Product.name == request.product_name,
                )
            )
            if product is None:
                product = Product(
                    company=company,
                    name=request.product_name,
                    category=request.product_category,
                    website_url=str(request.website_url) if request.website_url else None,
                )
                db.add(product)
            else:
                if request.product_category:
                    product.category = request.product_category
                if request.website_url:
                    product.website_url = str(request.website_url)

    job = AnalysisJob(
        user=owner,
        company=company,
        product=product,
        subject_name=request.product_name or request.company_name or "",
        input_details={
            "company_name": request.company_name,
            "product_name": request.product_name,
            "website_url": str(request.website_url) if request.website_url else None,
            "industry": request.industry,
            "product_category": request.product_category,
            "source_identifiers": request.source_identifiers.model_dump(exclude_none=True),
        },
        period_start=request.period_start,
        period_end=request.period_end,
        requested_sources=list(request.requested_sources),
        status="awaiting_collection",
    )

    connector_registry = ConnectorRegistry()
    for selected_source in request.requested_sources:
        connector_status = connector_registry.get_requested_status([selected_source])
        job.sources.append(
            ReviewSource(
                platform=SOURCE_PLATFORMS[selected_source],
                status=connector_status.status,
                error_message=connector_status.message,
            )
        )

    db.add(job)
    db.commit()
    return get_analysis_for_owner(db, owner, job.id)


def get_analysis_for_owner(db: Session, owner: User, analysis_id: str) -> AnalysisJob:
    job = db.scalar(
        select(AnalysisJob)
        .options(selectinload(AnalysisJob.sources))
        .where(AnalysisJob.id == analysis_id, AnalysisJob.user_id == owner.id)
    )
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis was not found.")
    return job
