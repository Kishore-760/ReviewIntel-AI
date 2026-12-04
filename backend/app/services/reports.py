import io
import logging
import os
from collections import Counter, defaultdict
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from statistics import mean
from uuid import uuid4

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor
from fastapi import HTTPException, status
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image as PdfImage,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.models import AnalysisJob, GeneratedReport, Review, ReviewSource, User
from app.models.insight import AIInsight
from app.schemas.report import ReportCreate
from app.services.analysis.requests import get_analysis_for_owner

logger = logging.getLogger(__name__)

SENTIMENTS = ("positive", "negative", "neutral")
SENTIMENT_LABELS = {"positive": "Positive", "negative": "Negative", "neutral": "Neutral"}
SOURCE_LABELS = {
    "google_play": "Google Play",
    "apple_app_store": "Apple App Store",
    "csv_upload": "CSV upload",
    "reddit": "Reddit",
    "youtube": "YouTube",
    "trustpilot": "Trustpilot",
}
SECTION_TITLES = {
    "executive_summary": "Executive Summary",
    "company_overview": "Company and Product Overview",
    "methodology": "Data Collection Methodology",
    "source_summary": "Review Source Summary",
    "rating_analysis": "Overall Rating Analysis",
    "sentiment_analysis": "Sentiment Analysis",
    "category_analysis": "Category-wise Review Analysis",
    "positive_feedback": "Positive Customer Feedback",
    "negative_feedback": "Negative Customer Feedback",
    "neutral_feedback": "Neutral Customer Feedback",
    "major_complaints": "Major Customer Complaints",
    "customer_experience": "Customer Experience Analysis",
    "product_strengths": "Product Strengths",
    "areas_for_improvement": "Areas Requiring Improvement",
    "recommendations": "Recommendations",
    "conclusion": "Conclusion",
    "appendix": "Appendix: Sample Reviews and Source References",
}
OBSERVED_SECTIONS = {
    "positive_feedback": "positive",
    "negative_feedback": "negative",
    "neutral_feedback": "neutral",
}


def _report_directory() -> Path:
    directory = Path(get_settings().report_storage_dir).expanduser()
    if not directory.is_absolute():
        directory = Path.cwd() / directory
    directory.mkdir(parents=True, exist_ok=True)
    return directory.resolve()


def _source_name(platform: str) -> str:
    return SOURCE_LABELS.get(platform, platform.replace("_", " ").title())


def _review_sentiment(review: Review) -> str | None:
    if not review.sentiment_results:
        return None
    result = max(review.sentiment_results, key=lambda item: item.created_at)
    return result.label if result.label in SENTIMENTS else None


def _format_period(start: object | None, end: object | None) -> str:
    if start and end:
        return f"{start} to {end}"
    if start:
        return f"From {start}"
    if end:
        return f"Through {end}"
    return "All available review dates"


def _chart_png(labels: list[str], values: list[int], title: str) -> bytes:
    width, height = 900, 390
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default()
    draw.text((40, 24), title, fill="#14233B", font=font)
    left, top, chart_width, chart_height = 70, 75, 790, 245
    draw.line((left, top, left, top + chart_height), fill="#AEB9C8", width=2)
    draw.line((left, top + chart_height, left + chart_width, top + chart_height), fill="#AEB9C8", width=2)
    max_value = max(values, default=0) or 1
    bar_gap = 24
    bar_width = max(24, (chart_width - bar_gap * (len(values) + 1)) // max(1, len(values)))
    palette = ["#2F6FED", "#E26D5A", "#36A989", "#F2B84B", "#8A75D6", "#45A3C6"]
    for index, (label, value) in enumerate(zip(labels, values, strict=True)):
        x = left + bar_gap + index * (bar_width + bar_gap)
        bar_height = int((value / max_value) * (chart_height - 25))
        y = top + chart_height - bar_height
        if bar_height:
            draw.rounded_rectangle((x, y, x + bar_width, top + chart_height - 1), radius=8, fill=palette[index % len(palette)])
        draw.text((x, max(top - 18, y - 18)), str(value), fill="#14233B", font=font)
        draw.text((x, top + chart_height + 12), label[:16], fill="#42516A", font=font)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _filtered_reviews(db: Session, analysis: AnalysisJob, request: ReportCreate) -> list[Review]:
    statement = (
        select(Review)
        .options(
            selectinload(Review.source),
            selectinload(Review.sentiment_results),
            selectinload(Review.categories),
        )
        .where(Review.analysis_id == analysis.id)
        .order_by(Review.review_date.asc(), Review.created_at.asc())
    )
    period_start = request.period_start or analysis.period_start
    period_end = request.period_end or analysis.period_end
    if period_start:
        lower_bound = datetime.combine(period_start, time.min, tzinfo=timezone.utc)
        statement = statement.where(Review.review_date >= lower_bound)
    if period_end:
        upper_bound = datetime.combine(period_end + timedelta(days=1), time.min, tzinfo=timezone.utc)
        statement = statement.where(Review.review_date < upper_bound)
    if request.sources:
        statement = statement.join(ReviewSource).where(ReviewSource.platform.in_(request.sources))
    return list(db.scalars(statement).unique())


def _paragraph_text(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("\n", "<br/>")
    )


def _build_pdf(path: Path, context: dict[str, object]) -> None:
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="ReportTitle", parent=styles["Title"], fontSize=26, leading=31, textColor=colors.HexColor("#14233B"), alignment=TA_CENTER, spaceAfter=12))
    styles.add(ParagraphStyle(name="ReportSection", parent=styles["Heading2"], fontSize=15, leading=19, textColor=colors.HexColor("#174EA6"), spaceBefore=12, spaceAfter=7))
    styles.add(ParagraphStyle(name="ReportBody", parent=styles["BodyText"], fontSize=9, leading=13, spaceAfter=5))
    story: list[object] = [
        Spacer(1, 50 * mm),
        Paragraph("ReviewIntel AI", styles["ReportTitle"]),
        Paragraph(_paragraph_text(str(context["subject"])), styles["ReportTitle"]),
        Paragraph("Customer Review Intelligence Report", styles["Heading2"]),
        Spacer(1, 6 * mm),
        Paragraph(_paragraph_text(str(context["period"])), styles["BodyText"]),
        Paragraph(f"Generated {context['generated_at']}", styles["BodyText"]),
        Spacer(1, 10 * mm),
        Paragraph(
            "Evidence-based analysis of available reviews. Demo, imported, and collected records retain their original provenance.",
            styles["Italic"],
        ),
        PageBreak(),
    ]

    def heading(section: str) -> None:
        story.append(Paragraph(SECTION_TITLES[section], styles["ReportSection"]))

    def body(text: str) -> None:
        story.append(Paragraph(_paragraph_text(text), styles["ReportBody"]))

    def table(headers: list[str], rows: list[list[str]]) -> None:
        data = [[Paragraph(_paragraph_text(cell), styles["ReportBody"]) for cell in row] for row in [headers, *rows]]
        item = Table(data, repeatRows=1, hAlign="LEFT")
        item.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EAF0FA")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#14233B")),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D7DFEA")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.extend([item, Spacer(1, 4 * mm)])

    sections = context["sections"]
    assert isinstance(sections, list)
    for section in sections:
        heading(section)
        if section == "executive_summary":
            body(str(context["executive_summary"]))
        elif section == "company_overview":
            for key, value in context["overview"].items():
                body(f"{key}: {value}")
        elif section == "methodology":
            body("This report summarizes records stored for the selected analysis and applies the requested date and source filters. Sentiment labels and categories are included only when present in stored analysis results. No inaccessible source data is inferred.")
            body(f"Selected period: {context['period']}. Unclassified reviews remain unclassified.")
        elif section == "source_summary":
            table(["Source", "Collected", "Analysis status"], context["source_rows"])
        elif section == "rating_analysis":
            body(str(context["rating_summary"]))
            table(["Rating", "Review count"], context["rating_rows"])
        elif section == "sentiment_analysis":
            body(str(context["sentiment_summary"]))
            table(["Sentiment", "Reviews", "Share of classified reviews"], context["sentiment_rows"])
        elif section == "category_analysis":
            table(["Feedback category", "Positive", "Negative", "Neutral", "Total"], context["category_rows"] or [["No categories", "0", "0", "0", "0"]])
        elif section in OBSERVED_SECTIONS:
            body("Up to 12 observed review examples are shown; source and date are retained where available.")
            rows = context["feedback_rows"][OBSERVED_SECTIONS[section]]
            if rows:
                for review_text, metadata in rows:
                    body(f"“{review_text}”")
                    body(metadata)
            else:
                body("No classified reviews are available for this sentiment in the selected data.")
        elif section == "major_complaints":
            rows = context["complaint_rows"]
            if rows:
                for title, description, evidence in rows:
                    body(f"{title} — {description}")
                    if evidence:
                        body(f"Supporting evidence: {evidence}")
            else:
                body("No persisted customer-complaint insights are available for this analysis.")
        elif section == "customer_experience":
            body(f"{context['experience_summary']} Customer experience is summarized only from stored customer ratings and classified review text.")
        elif section == "product_strengths":
            _append_insights(story, context["strength_rows"], body)
        elif section == "areas_for_improvement":
            _append_insights(story, context["improvement_rows"], body)
        elif section == "recommendations":
            _append_insights(story, context["recommendation_rows"], body)
        elif section == "conclusion":
            body(str(context["conclusion"]))
        elif section == "appendix":
            if context["include_charts"]:
                for title, png in context["charts"]:
                    story.extend([Paragraph(title, styles["ReportBody"]), PdfImage(io.BytesIO(png), width=165 * mm, height=72 * mm), Spacer(1, 4 * mm)])
            if context["include_sample_reviews"]:
                reviews = context["sample_reviews"]
                if reviews:
                    for text, metadata in reviews:
                        body(f"“{text}”")
                        body(metadata)
                else:
                    body("No review text is available for the selected filters.")
            body("Only source links present in the stored review records are shown. Demo records are explicitly labelled.")
            for _, _, review_url, source, is_demo in context["sample_reference_rows"]:
                if review_url:
                    body(f"{_source_name(source)}{' (demo)' if is_demo else ''}: {review_url}")

    doc = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"ReviewIntel AI — {context['subject']}",
        author="ReviewIntel AI",
    )

    def footer(canvas, _document) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#68768B"))
        canvas.drawString(18 * mm, 10 * mm, "ReviewIntel AI · Evidence-based customer feedback")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {_document.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)


def _append_insights(story: list[object], rows: list[tuple[str, str, str]], body) -> None:
    if not rows:
        body("No matching persisted insight records are available. Recommendations are not generated as part of report creation.")
        return
    for title, description, evidence in rows:
        body(f"{title}: {description}")
        if evidence:
            body(f"Supporting review references: {evidence}")


def _build_docx(path: Path, context: dict[str, object]) -> None:
    document = Document()
    section = document.sections[0]
    section.top_margin = Inches(0.7)
    section.bottom_margin = Inches(0.7)
    section.left_margin = Inches(0.8)
    section.right_margin = Inches(0.8)
    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run("ReviewIntel AI")
    run.bold = True
    run.font.size = Pt(16)
    run.font.color.rgb = RGBColor(23, 78, 166)
    cover = document.add_paragraph()
    cover.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cover.add_run(str(context["subject"])).bold = True
    cover.add_run("\nCustomer Review Intelligence Report").italic = True
    cover.add_run(f"\n{context['period']}\nGenerated {context['generated_at']}")
    document.add_paragraph("Evidence-based analysis of available reviews. Demo, imported, and collected records retain their original provenance.")
    document.add_page_break()

    def add_table(headers: list[str], rows: list[list[str]]) -> None:
        table = document.add_table(rows=1, cols=len(headers))
        table.style = "Light Shading Accent 1"
        for cell, value in zip(table.rows[0].cells, headers, strict=True):
            cell.text = value
        for row in rows:
            cells = table.add_row().cells
            for cell, value in zip(cells, row, strict=True):
                cell.text = value

    def add_bullet(text: str) -> None:
        document.add_paragraph(text, style="List Bullet")

    sections = context["sections"]
    assert isinstance(sections, list)
    for section_name in sections:
        document.add_heading(SECTION_TITLES[section_name], level=1)
        if section_name == "executive_summary":
            document.add_paragraph(str(context["executive_summary"]))
        elif section_name == "company_overview":
            for key, value in context["overview"].items():
                add_bullet(f"{key}: {value}")
        elif section_name == "methodology":
            document.add_paragraph("This report summarizes records stored for the selected analysis and applies the requested date and source filters. Sentiment labels and categories are included only when present in stored analysis results. No inaccessible source data is inferred.")
            document.add_paragraph(f"Selected period: {context['period']}. Unclassified reviews remain unclassified.")
        elif section_name == "source_summary":
            add_table(["Source", "Collected", "Analysis status"], context["source_rows"])
        elif section_name == "rating_analysis":
            document.add_paragraph(str(context["rating_summary"]))
            add_table(["Rating", "Review count"], context["rating_rows"])
        elif section_name == "sentiment_analysis":
            document.add_paragraph(str(context["sentiment_summary"]))
            add_table(["Sentiment", "Reviews", "Share of classified reviews"], context["sentiment_rows"])
        elif section_name == "category_analysis":
            add_table(["Feedback category", "Positive", "Negative", "Neutral", "Total"], context["category_rows"] or [["No categories", "0", "0", "0", "0"]])
        elif section_name in OBSERVED_SECTIONS:
            sentiment = OBSERVED_SECTIONS[section_name]
            document.add_paragraph("Up to 12 observed review examples follow, with source and date retained where available.")
            rows = context["feedback_rows"][sentiment]
            if rows:
                for review_text, metadata in rows:
                    document.add_paragraph(f"“{review_text}”")
                    document.add_paragraph(metadata)
            else:
                document.add_paragraph("No classified reviews are available for this sentiment in the selected data.")
        elif section_name == "major_complaints":
            rows = context["complaint_rows"]
            if rows:
                for title_text, description, evidence in rows:
                    document.add_paragraph(f"{title_text} — {description}")
                    if evidence:
                        document.add_paragraph(f"Supporting evidence: {evidence}")
            else:
                document.add_paragraph("No persisted customer-complaint insights are available for this analysis.")
        elif section_name == "customer_experience":
            document.add_paragraph(f"{context['experience_summary']} Customer experience is summarized only from stored customer ratings and classified review text.")
        elif section_name in {"product_strengths", "areas_for_improvement", "recommendations"}:
            key = {
                "product_strengths": "strength_rows",
                "areas_for_improvement": "improvement_rows",
                "recommendations": "recommendation_rows",
            }[section_name]
            rows = context[key]
            if rows:
                for title_text, description, evidence in rows:
                    document.add_paragraph(f"{title_text}: {description}")
                    if evidence:
                        document.add_paragraph(f"Supporting review references: {evidence}")
            else:
                document.add_paragraph("No matching persisted insight records are available. Recommendations are not generated as part of report creation.")
        elif section_name == "conclusion":
            document.add_paragraph(str(context["conclusion"]))
        elif section_name == "appendix":
            if context["include_charts"]:
                for title_text, png in context["charts"]:
                    document.add_paragraph(title_text)
                    document.add_picture(io.BytesIO(png), width=Inches(6.2))
            if context["include_sample_reviews"]:
                samples = context["sample_reviews"]
                if samples:
                    for review_text, metadata in samples:
                        document.add_paragraph(f"“{review_text}”")
                        document.add_paragraph(metadata)
                else:
                    document.add_paragraph("No review text is available for the selected filters.")
            document.add_paragraph("Only source links present in the stored review records are shown. Demo records are explicitly labelled.")
            for _, _, review_url, source, is_demo in context["sample_reference_rows"]:
                if review_url:
                    document.add_paragraph(f"{_source_name(source)}{' (demo)' if is_demo else ''}: {review_url}")

    document.save(path)


def _compose_context(
    db: Session,
    analysis: AnalysisJob,
    request: ReportCreate,
    reviews: list[Review],
) -> dict[str, object]:
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    sentiments = [_review_sentiment(review) for review in reviews]
    sentiment_counts = Counter(value for value in sentiments if value is not None)
    classified_count = sum(sentiment_counts.values())
    ratings = [review.rating for review in reviews if review.rating is not None]
    average_rating = mean(ratings) if ratings else None
    rating_counts = Counter(int(round(rating)) for rating in ratings if 1 <= rating <= 5)
    source_counts = Counter(review.source.platform for review in reviews)
    source_records = list(db.scalars(select(ReviewSource).where(ReviewSource.analysis_id == analysis.id)))
    source_rows = [
        [
            _source_name(source.platform),
            str(source_counts.get(source.platform, 0)),
            source.status.replace("_", " ").title(),
        ]
        for source in source_records
        if not request.sources or source.platform in request.sources
    ]
    for platform, count in source_counts.items():
        if platform not in {source.platform for source in source_records}:
            source_rows.append([_source_name(platform), str(count), "Review records available"])

    category_totals: dict[str, Counter[str]] = defaultdict(Counter)
    for review, sentiment in zip(reviews, sentiments, strict=True):
        if sentiment:
            for category in review.categories:
                category_totals[category.name][sentiment] += 1
    category_rows = [
        [name, str(counts["positive"]), str(counts["negative"]), str(counts["neutral"]), str(sum(counts.values()))]
        for name, counts in sorted(category_totals.items(), key=lambda item: (-sum(item[1].values()), item[0].lower()))
    ]
    feedback_rows: dict[str, list[tuple[str, str]]] = {sentiment: [] for sentiment in SENTIMENTS}
    for review, sentiment in zip(reviews, sentiments, strict=True):
        if sentiment and len(feedback_rows[sentiment]) < 12:
            metadata = f"{_source_name(review.source.platform)} · {review.review_date.date() if review.review_date else 'Date unavailable'} · Rating: {review.rating if review.rating is not None else 'Not provided'}"
            feedback_rows[sentiment].append((review.text[:700], metadata))

    insights = list(
        db.scalars(
            select(AIInsight)
            .options(selectinload(AIInsight.supporting_reviews).selectinload(Review.source))
            .where(AIInsight.analysis_id == analysis.id)
            .order_by(AIInsight.created_at.asc())
        )
    )
    in_scope_review_ids = {review.id for review in reviews}

    def insight_rows(kinds: set[str]) -> list[tuple[str, str, str]]:
        result: list[tuple[str, str, str]] = []
        for insight in insights:
            if insight.kind not in kinds or (insight.kind == "recommendation" and not request.include_recommendations):
                continue
            supporting_review_ids = {review.id for review in insight.supporting_reviews}
            if not supporting_review_ids or not supporting_review_ids.issubset(in_scope_review_ids):
                continue
            evidence = [
                f"{_source_name(review.source.platform)} ({review.review_url})"
                if review.review_url
                else f"{_source_name(review.source.platform)} review {review.id[:8]}"
                for review in insight.supporting_reviews
                if review.id in in_scope_review_ids
            ]
            result.append((insight.title, insight.description, "; ".join(evidence[:5])))
        return result

    complaint_rows = insight_rows({"customer_complaint", "priority_issue"})
    strength_rows = insight_rows({"appreciated_feature"})
    improvement_rows = insight_rows({"usability_issue", "technical_problem", "customer_expectation", "priority_issue"})
    recommendation_rows = insight_rows({"recommendation"})

    sampled_reviews = reviews[:12] if request.include_sample_reviews else []
    sample_reviews = [(review.text[:700], f"{_source_name(review.source.platform)} · {review.review_date.date() if review.review_date else 'Date unavailable'} · {review.review_url or 'Source URL unavailable'}{' · DEMO DATA' if review.is_demo else ''}") for review in sampled_reviews]
    sample_reference_rows = [
        (review.id, review.text, review.review_url, review.source.platform, review.is_demo)
        for review in sampled_reviews
    ]
    period = _format_period(request.period_start or analysis.period_start, request.period_end or analysis.period_end)
    source_filter_text = ", ".join(_source_name(source) for source in request.sources) if request.sources else "all recorded sources"
    executive_summary = (
        f"Analysis covers {len(reviews)} reviews from {source_filter_text}. "
        f"{classified_count} have stored sentiment labels"
        + (f" ({sentiment_counts['positive']} positive, {sentiment_counts['negative']} negative, {sentiment_counts['neutral']} neutral)." if classified_count else "; sentiment analysis has not been run or produced no labels.")
        + (f" Average customer rating is {average_rating:.2f} out of 5 from {len(ratings)} rated reviews." if average_rating is not None else " No customer ratings are available.")
        + (" This analysis includes clearly marked demo records." if any(review.is_demo for review in reviews) else "")
    )
    rating_summary = (
        f"Average rating: {average_rating:.2f}/5 across {len(ratings)} rated reviews."
        if average_rating is not None
        else "No ratings were available in the selected review data."
    )
    sentiment_summary = (
        f"{classified_count} of {len(reviews)} reviews have a stored sentiment result; unclassified reviews are excluded from sentiment percentages."
        if classified_count
        else f"No stored sentiment labels are available across {len(reviews)} reviews."
    )
    sentiment_rows = [
        [
            SENTIMENT_LABELS[sentiment],
            str(sentiment_counts[sentiment]),
            f"{(sentiment_counts[sentiment] / classified_count * 100):.1f}%" if classified_count else "N/A",
        ]
        for sentiment in SENTIMENTS
    ]
    rating_rows = [[f"{rating} star{'s' if rating != 1 else ''}", str(rating_counts[rating])] for rating in range(1, 6)]
    charts = [
        ("Sentiment distribution", _chart_png([SENTIMENT_LABELS[s] for s in SENTIMENTS], [sentiment_counts[s] for s in SENTIMENTS], "Sentiment distribution (classified reviews)")),
        ("Rating distribution", _chart_png([f"{rating} star" for rating in range(1, 6)], [rating_counts[rating] for rating in range(1, 6)], "Rating distribution (rated reviews)")),
    ]
    selected_sections = list(request.sections)
    if not request.include_recommendations:
        selected_sections = [section for section in selected_sections if section != "recommendations"]
    subject = analysis.subject_name
    overview = {
        "Company": analysis.company_name or "Not provided",
        "Product or service": analysis.product_name or analysis.subject_name,
        "Website": analysis.website_url or "Not provided",
        "Industry": analysis.industry or "Not provided",
        "Product category": analysis.product_category or "Not provided",
        "Analysis period": period,
        "Records in report": str(len(reviews)),
    }
    return {
        "subject": subject,
        "generated_at": generated_at,
        "period": period,
        "sections": selected_sections,
        "include_charts": request.include_charts,
        "include_sample_reviews": request.include_sample_reviews,
        "executive_summary": executive_summary,
        "overview": overview,
        "source_rows": source_rows or [["No source records", "0", "Unavailable"]],
        "rating_summary": rating_summary,
        "rating_rows": rating_rows,
        "sentiment_summary": sentiment_summary,
        "sentiment_rows": sentiment_rows,
        "category_rows": category_rows,
        "feedback_rows": feedback_rows,
        "complaint_rows": complaint_rows,
        "strength_rows": strength_rows,
        "improvement_rows": improvement_rows,
        "recommendation_rows": recommendation_rows,
        "experience_summary": f"{len(reviews)} reviews were in scope; {len(ratings)} included a customer rating and {classified_count} had classified sentiment.",
        "conclusion": f"The selected analysis contains {len(reviews)} review records for {subject}. Results are limited to the selected period and sources; source availability and missing fields can affect coverage. No unavailable customer feedback has been inferred.",
        "sample_reviews": sample_reviews if request.include_sample_reviews else [],
        "sample_reference_rows": sample_reference_rows,
        "charts": charts if request.include_charts else [],
    }


def _write_report_file(
    db: Session,
    owner: User,
    report: GeneratedReport,
) -> Path:
    analysis = get_analysis_for_owner(db, owner, report.analysis_id)
    request = ReportCreate.model_validate(report.options)
    reviews = _filtered_reviews(db, analysis, request)
    context = _compose_context(db, analysis, request, reviews)
    suffix = ".pdf" if report.format == "pdf" else ".docx"
    report_path = _report_directory() / f"{report.id}{suffix}"
    temporary_path = report_path.with_name(f".{report.id}.{uuid4().hex}.tmp{suffix}")
    try:
        if report.format == "pdf":
            _build_pdf(temporary_path, context)
        else:
            _build_docx(temporary_path, context)
        os.replace(temporary_path, report_path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()
    return report_path


def create_report(db: Session, owner: User, analysis_id: str, request: ReportCreate) -> GeneratedReport:
    analysis = get_analysis_for_owner(db, owner, analysis_id)
    report = GeneratedReport(
        analysis_id=analysis.id,
        user_id=owner.id,
        format=request.format,
        status="generating",
        options=request.model_dump(mode="json"),
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    report_path: Path | None = None
    try:
        report_path = _write_report_file(db, owner, report)
        report.storage_key = report_path.name
        report.status = "completed"
        report.error_message = None
        db.commit()
        db.refresh(report)
        return report
    except Exception as exc:
        db.rollback()
        failed_report = db.get(GeneratedReport, report.id)
        if failed_report is not None:
            failed_report.status = "failed"
            failed_report.error_message = "Report generation failed. Check the backend logs for details."
            db.commit()
        if report_path and report_path.exists():
            report_path.unlink()
        logger.exception("Report generation failed for report_id=%s", report.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Report generation failed. Please try again or check the backend logs.",
        ) from exc


def get_report_for_owner(db: Session, owner: User, report_id: str) -> GeneratedReport:
    report = db.scalar(
        select(GeneratedReport).where(
            GeneratedReport.id == report_id,
            GeneratedReport.user_id == owner.id,
        )
    )
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report was not found.")
    return report


def get_report_path(report: GeneratedReport) -> Path:
    if not report.storage_key or Path(report.storage_key).name != report.storage_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report file is not available.")
    base = _report_directory()
    path = (base / report.storage_key).resolve()
    if path.parent != base:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report file is not available.")
    return path


def ensure_report_file(db: Session, owner: User, report: GeneratedReport) -> Path:
    path = get_report_path(report)
    if path.is_file():
        return path
    try:
        return _write_report_file(db, owner, report)
    except Exception as exc:
        logger.exception("Could not regenerate report file for report_id=%s", report.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The report file could not be regenerated from its saved analysis.",
        ) from exc


def remove_report_file(report: GeneratedReport) -> None:
    if not report.storage_key:
        return
    if Path(report.storage_key).name != report.storage_key:
        raise OSError("Stored report key is invalid.")
    base = _report_directory()
    path = (base / report.storage_key).resolve()
    if path.parent != base:
        raise OSError("Stored report path is outside the configured report directory.")
    if path.exists():
        path.unlink()
