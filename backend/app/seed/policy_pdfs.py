"""Generate HR policy PDFs from structured content using ReportLab.

These PDFs are ingested into Chroma for the Employee Relations agent's
policy RAG capability. The content is defined in policy_content.py.
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    PageTemplate,
    Paragraph,
    Spacer,
)

from app.seed.policy_content import POLICY_DOCUMENTS, PolicyDocument


def _build_styles():
    """Create custom paragraph styles for policy documents."""
    styles = getSampleStyleSheet()

    styles.add(
        ParagraphStyle(
            name="PolicyTitle",
            parent=styles["Title"],
            fontSize=18,
            leading=22,
            spaceAfter=6,
            alignment=TA_LEFT,
        )
    )
    styles.add(
        ParagraphStyle(
            name="PolicyMeta",
            parent=styles["Normal"],
            fontSize=10,
            leading=13,
            textColor="#555555",
            spaceAfter=12,
        )
    )
    styles.add(
        ParagraphStyle(
            name="SectionHeading",
            parent=styles["Heading2"],
            fontSize=13,
            leading=16,
            spaceBefore=14,
            spaceAfter=6,
            textColor="#1a3c5e",
        )
    )
    styles.add(
        ParagraphStyle(
            name="PolicyBody",
            parent=styles["Normal"],
            fontSize=10.5,
            leading=14,
            spaceAfter=6,
            alignment=TA_LEFT,
        )
    )
    styles.add(
        ParagraphStyle(
            name="BulletPoint",
            parent=styles["Normal"],
            fontSize=10.5,
            leading=14,
            leftIndent=18,
            bulletIndent=6,
            spaceAfter=3,
            alignment=TA_LEFT,
        )
    )
    return styles


def _build_story(doc: PolicyDocument, styles) -> list:
    """Build the platypus story (flowables) for a policy document."""
    story = []

    # Title
    story.append(Paragraph(doc.title, styles["PolicyTitle"]))

    # Metadata line
    meta = f"Version {doc.version}  |  Owner: {doc.owner}  |  Effective: {doc.effective_date}"
    story.append(Paragraph(meta, styles["PolicyMeta"]))
    story.append(Spacer(1, 6))

    # Sections
    for section in doc.sections:
        if section.heading:
            story.append(Paragraph(section.heading, styles["SectionHeading"]))

        for para in section.paragraphs:
            story.append(Paragraph(para, styles["PolicyBody"]))

        for bullet in section.bullets:
            story.append(Paragraph(f"• {bullet}", styles["BulletPoint"]))

    return story


def _create_pdf(doc: PolicyDocument, output_path: Path) -> None:
    """Generate a single policy PDF."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    page_width, page_height = A4
    margin = 2 * cm

    doc_template = BaseDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=margin,
        bottomMargin=margin,
        title=doc.title,
        author=doc.owner,
        subject="HR Policy",
    )

    frame = Frame(
        margin,
        margin,
        page_width - 2 * margin,
        page_height - 2 * margin,
        id="policy_frame",
    )
    template = PageTemplate(id="policy", frames=[frame])
    doc_template.addPageTemplates([template])

    styles = _build_styles()
    story = _build_story(doc, styles)
    doc_template.build(story)


def generate_all_policy_pdfs(output_dir: Path | None = None) -> list[Path]:
    """Generate all policy PDFs from the structured content.

    Args:
        output_dir: Directory to write PDFs. Defaults to config policy_dir.

    Returns:
        List of generated PDF paths.
    """
    from app.core.config import get_settings

    target_dir = output_dir or get_settings().resolved_policy_dir
    target_dir.mkdir(parents=True, exist_ok=True)

    generated: list[Path] = []
    for policy_doc in POLICY_DOCUMENTS:
        output_path = target_dir / policy_doc.file_name
        _create_pdf(policy_doc, output_path)
        generated.append(output_path)

    return generated


if __name__ == "__main__":
    # Allow running as a script: python -m app.seed.policy_pdfs
    paths = generate_all_policy_pdfs()
    for p in paths:
        print(f"Generated: {p}")