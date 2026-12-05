"""Bounded local document text extraction, including an OCR adapter.

The upload is processed in memory. Only a hash, source quotes and the user's
confirmed values are ever written to the profile.
"""

from __future__ import annotations

import io
import re
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from shutil import which
from typing import Protocol

from opportunity_hunter.domain.models.document import (
    DocumentExtraction,
    DocumentFieldProposal,
    DocumentPage,
    DocumentProfileBundle,
    DocumentText,
    ProposedPreferenceDraft,
    ProposedProfileField,
    quote_supported,
)
from opportunity_hunter.domain.models.opportunity import CommunicationLoad, OpportunityType
from opportunity_hunter.domain.models.preferences import WorkModePreference
from opportunity_hunter.domain.models.profile import FactValue, ProfileField
from opportunity_hunter.domain.services.preferences import CATEGORY_TERMS, PreferenceParser

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_PDF_PAGES = 20
MIN_PAGE_TEXT_CHARS = 30
SUPPORTED_EXTENSIONS = frozenset({".pdf", ".docx", ".txt", ".md", ".png", ".jpg", ".jpeg", ".tif", ".tiff"})
SUPPORTED_MEDIA_TYPES = frozenset({
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/plain",
    "text/markdown",
    "image/png",
    "image/jpeg",
    "image/tiff",
})


class DocumentExtractionError(ValueError):
    """A safe, user-facing failure with no fabricated replacement text."""


class OcrEngine(Protocol):
    def text_from_image(self, image_bytes: bytes) -> str: ...


class TesseractOcr:
    """Tesseract adapter; the system binary is an explicit deployment prerequisite."""

    def __init__(self) -> None:
        if which("tesseract") is None:
            raise DocumentExtractionError(
                "This document appears to be scanned or image-only. OCR needs the "
                "Tesseract program. Install it (for example, `brew install tesseract`) "
                "and try again. Nothing was extracted or saved."
            )

    def text_from_image(self, image_bytes: bytes) -> str:
        try:
            import pytesseract
            from PIL import Image

            with Image.open(io.BytesIO(image_bytes)) as image:
                return pytesseract.image_to_string(image).strip()
        except DocumentExtractionError:
            raise
        except Exception:
            raise DocumentExtractionError(
                "OCR could not read this image. Nothing was extracted or saved."
            ) from None


def extract_document(
    *, file_name: str, data: bytes, media_type: str, ocr: OcrEngine | None = None,
    now: datetime | None = None,
) -> DocumentText:
    """Extract page text from a supported upload without saving the raw bytes."""
    name = Path(file_name).name.strip()
    extension = Path(name).suffix.lower()
    if not name or extension not in SUPPORTED_EXTENSIONS:
        raise DocumentExtractionError(
            "Supported documents are PDF, DOCX, TXT, Markdown, PNG, JPEG and TIFF."
        )
    if not data:
        raise DocumentExtractionError("The uploaded document is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise DocumentExtractionError("The uploaded document is larger than 10 MB.")
    normalized_type = media_type.split(";", 1)[0].strip().lower()
    if normalized_type and normalized_type not in SUPPORTED_MEDIA_TYPES:
        # Extension is still checked above; some browsers send a generic type.
        if normalized_type not in {"application/octet-stream", ""}:
            raise DocumentExtractionError("This file type is not supported for extraction.")

    extracted_at = now or datetime.now(timezone.utc)
    content_hash = sha256(data).hexdigest()
    engine = ocr

    if extension == ".pdf":
        pages = _extract_pdf(data, engine)
    elif extension == ".docx":
        pages = _extract_docx(data)
    elif extension in {".txt", ".md"}:
        pages = (_page(1, _decode_text(data)),)
    else:
        if engine is None:
            engine = TesseractOcr()
        pages = (_page(1, _ocr_image(data, engine), ocr_used=True),)

    if not any(page.text.strip() for page in pages):
        raise DocumentExtractionError(
            "No readable text was found. Nothing was extracted or saved. "
            "For a scanned document, confirm that OCR is installed."
        )
    return DocumentText.build(
        file_name=name,
        media_type=normalized_type or _media_type_for(extension),
        size_bytes=len(data),
        content_hash=content_hash,
        pages=pages,
        extracted_at=extracted_at,
    )


def propose_profile_fields(document: DocumentText) -> DocumentExtraction:
    """Extract only explicit, quote-supported profile values.

    The deterministic parser deliberately ignores anything it cannot tie to a
    literal quote. A user may add missing facts manually in Profile; this
    feature never infers them from a job title, date arithmetic or a model.
    """
    proposals: list[ProposedProfileField] = []
    seen: set[ProfileField] = set()

    def add(field: ProfileField, value: FactValue, quote: str, page_number: int, method: str) -> None:
        if field in seen or not quote.strip():
            return
        page = document.page_for(page_number)
        if page is None or not quote_supported(quote, page.text):
            return
        from opportunity_hunter.domain.models.profile import validate_fact_value

        try:
            validate_fact_value(field, value)
            proposal = ProposedProfileField(
                field=field, proposed_value=value, quote=quote,
                page_number=page_number, method=method,
            )
        except ValueError:
            return
        proposals.append(proposal)
        seen.add(field)

    for page in document.pages:
        text = page.text
        lines = [_clean_line(line) for line in text.splitlines()]
        lines = [line for line in lines if line]

        for label in (r"country", r"residence"):
            match = re.search(rf"(?im)^\s*(?:{label})\s*[:\-]\s*(.+)$", text)
            if match:
                value = match.group(1).strip().rstrip(".")
                # A country proposal requires an explicit country-like value, not a city guess.
                if 2 <= len(value) <= 80 and not re.search(r"\d", value):
                    add(
                        ProfileField.COUNTRY, value, match.group(0).strip(),
                        page.page_number, "labelled value",
                    )

        for field, labels in (
            (ProfileField.EDUCATION_LEVEL, r"education level|degree level|level of study|education"),
            (ProfileField.FIELD_OF_STUDY, r"field of study|major|speciali[sz]ation|education|degree"),
            (ProfileField.RESEARCH_AREAS, r"research areas?|research interests?"),
            (ProfileField.INTERESTS, r"interests?"),
            (ProfileField.SKILLS, r"skills?|technical skills?|core competencies"),
        ):
            section = _section(text, labels)
            if section is None:
                continue
            quote, content = section
            if field == ProfileField.EDUCATION_LEVEL:
                value = _education_level(content)
                if value:
                    add(field, value, quote, page.page_number, "education wording")
            elif field == ProfileField.FIELD_OF_STUDY:
                value = _field_of_study(content)
                if value:
                    add(field, value, quote, page.page_number, "education wording")
            else:
                values = _list_values(content)
                if values:
                    add(field, values, quote, page.page_number, "section list")

        # Explicit graduation year near graduation/expected/class wording.
        year_match = re.search(
            r"(?im)^.*(?:graduat\w*|expected|class of|batch of).{0,80}?\b(20\d{2})\b.*$", text,
        )
        if year_match:
            add(
                ProfileField.GRADUATION_YEAR, int(year_match.group(1)),
                year_match.group(0).strip(), page.page_number, "explicit graduation year",
            )

        # Percentage only; a CGPA is not silently converted.
        marks_match = re.search(
            r"(?im)^.*(?:percentage|marks?|aggregate|score)\s*[:\-]?\s*(\d{1,3}(?:\.\d+)?)\s*%.*$",
            text,
        )
        if marks_match:
            value = float(marks_match.group(1))
            if 0 <= value <= 100:
                add(
                    ProfileField.MARKS_PERCENTAGE, value,
                    marks_match.group(0).strip(), page.page_number, "explicit percentage",
                )

        experience = re.search(
            r"(?im)^.*\b(\d{1,2})\s*(months?|years?|yrs?)\b.{0,40}\bexperience\b.*$", text,
        )
        if experience:
            amount = int(experience.group(1))
            months = amount * 12 if experience.group(2).lower().startswith(("year", "yr")) else amount
            if 0 <= months <= 600:
                add(
                    ProfileField.EXPERIENCE_MONTHS, months,
                    experience.group(0).strip(), page.page_number, "explicit experience duration",
                )

        hours = re.search(
            r"(?im)^.*\b(\d{1,3})\s*(?:hours?|hrs?)\s*(?:per|/|a)\s*week\b.*$", text,
        )
        if hours:
            value = int(hours.group(1))
            if 0 <= value <= 168:
                add(
                    ProfileField.HOURS_PER_WEEK, value,
                    hours.group(0).strip(), page.page_number, "explicit weekly hours",
                )

        auth = re.search(
            r"(?im)^\s*(?:work authorization|authorized to work in|work permit)\s*[:\-]\s*(.+)$",
            text,
        )
        if auth:
            countries = _list_values(auth.group(1))
            if countries:
                add(
                    ProfileField.WORK_AUTHORIZATION_COUNTRIES, countries,
                    auth.group(0).strip(), page.page_number, "labelled authorization",
                )

        student = re.search(r"(?im)^.*\b(?:currently (?:a |an )?student|pursuing (?:a |an )?(?:bachelor|master|degree))\b.*$", text)
        if student:
            add(
                ProfileField.IS_STUDENT, True, student.group(0).strip(),
                page.page_number, "explicit student wording",
            )

    return DocumentExtraction(document=document, proposals=tuple(proposals))


def propose_document_bundle_deterministic(
    documents: tuple[DocumentText, ...],
) -> DocumentProfileBundle:
    """Combine deterministic, quote-supported profile and preference hints across documents."""
    if not documents:
        raise DocumentExtractionError("Upload at least one readable document first.")
    proposals: list[DocumentFieldProposal] = []
    seen_fields: set[ProfileField] = set()
    for document in documents:
        extraction = propose_profile_fields(document)
        for proposal in extraction.proposals:
            if proposal.field in seen_fields:
                continue
            seen_fields.add(proposal.field)
            proposals.append(DocumentFieldProposal(
                file_name=document.file_name,
                content_hash=document.content_hash,
                field=proposal.field,
                proposed_value=proposal.proposed_value,
                quote=proposal.quote,
                page_number=proposal.page_number,
                method=proposal.method,
            ))

    display_name, display_name_quote = _extract_display_name(documents)
    goals, goals_quotes = _extract_goals(documents)
    preferences = _extract_preferences_deterministic(documents, goals)
    return DocumentProfileBundle(
        documents=documents,
        display_name=display_name,
        display_name_quote=display_name_quote,
        goals=goals,
        goals_quotes=goals_quotes,
        proposals=tuple(proposals),
        preferences=preferences,
        engine="Local deterministic parser",
        notes=(
            "Extracted locally using explicit headings and patterns without an AI model.",
        ),
    )


def _extract_display_name(documents: tuple[DocumentText, ...]) -> tuple[str | None, str | None]:
    for document in documents:
        text = document.pages[0].text
        labelled = re.search(r"(?im)^\s*(?:name|candidate|applicant)\s*[:\-]\s*(.+)$", text)
        if labelled:
            candidate = labelled.group(1).strip()
            if 2 <= len(candidate) <= 80 and not re.search(r"\d|@", candidate):
                return candidate, labelled.group(0).strip()
        for raw in text.splitlines()[:5]:
            line = _clean_line(raw)
            if not line or _HEADING_WORDS.match(line):
                continue
            if (
                2 <= len(line.split()) <= 4
                and len(line) <= 50
                and not re.search(r"[:\d@/|]", line)
                and all(part[:1].isupper() for part in line.split())
            ):
                return line, raw.strip()
    return None, None


def _extract_goals(documents: tuple[DocumentText, ...]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    goals: list[str] = []
    quotes: list[str] = []
    for document in documents:
        text = document.full_text
        section = _section(text, r"goals?|opportunity interests?|career objective|objective|summary")
        search_area = section[1] if section else text
        for category, pattern in CATEGORY_TERMS.items():
            if re.search(pattern, search_area, flags=re.IGNORECASE):
                label = category.value.replace("_", " ") + "s"
                if label not in goals:
                    goals.append(label)
        if section and section[0] not in quotes:
            quotes.append(section[0])
    return tuple(goals[:8]), tuple(quotes[:3])


def _extract_preferences_deterministic(
    documents: tuple[DocumentText, ...], goals: tuple[str, ...],
) -> ProposedPreferenceDraft | None:
    combined = "\n".join(doc.full_text for doc in documents)
    try:
        draft = PreferenceParser().parse(combined)
    except ValueError:
        return None
    has_signal = bool(
        draft.priority_categories
        or draft.work_mode != WorkModePreference.UNKNOWN
        or draft.min_hours_per_week is not None
        or draft.max_hours_per_week is not None
        or draft.meeting_load != CommunicationLoad.UNSPECIFIED
    )
    if not has_signal and not goals:
        return None
    snippets: list[str] = []
    if draft.priority_categories:
        snippets.append(
            "Categories: " + ", ".join(item.value.replace("_", " ") for item in draft.priority_categories)
        )
    elif goals:
        snippets.append("Interests: " + ", ".join(goals))
    if draft.work_mode != WorkModePreference.UNKNOWN:
        snippets.append(f"Work mode: {draft.work_mode.value}")
    if draft.min_hours_per_week is not None or draft.max_hours_per_week is not None:
        if draft.min_hours_per_week and draft.max_hours_per_week:
            snippets.append(f"{draft.min_hours_per_week}-{draft.max_hours_per_week} hours per week")
        elif draft.max_hours_per_week:
            snippets.append(f"Up to {draft.max_hours_per_week} hours per week")
        elif draft.min_hours_per_week:
            snippets.append(f"At least {draft.min_hours_per_week} hours per week")
    if draft.meeting_load != CommunicationLoad.UNSPECIFIED:
        snippets.append(f"Meeting load: {draft.meeting_load.value}")
    if not snippets:
        return None
    return ProposedPreferenceDraft(
        raw_notes=". ".join(snippets) + ".",
        priority_categories=draft.priority_categories,
        work_mode=draft.work_mode,
        min_hours_per_week=draft.min_hours_per_week,
        max_hours_per_week=draft.max_hours_per_week,
        meeting_load=draft.meeting_load,
        evidence_quotes=(),
        method="local preference parser",
    )


def _extract_pdf(data: bytes, ocr: OcrEngine | None) -> tuple[DocumentPage, ...]:
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise DocumentExtractionError("Password-protected PDFs are not supported.")
        if len(reader.pages) > MAX_PDF_PAGES:
            raise DocumentExtractionError(f"PDFs are limited to {MAX_PDF_PAGES} pages.")
        pages: list[DocumentPage] = []
        needs_ocr: list[int] = []
        for index, page in enumerate(reader.pages, start=1):
            try:
                text = page.extract_text() or ""
            except Exception:
                text = ""
            if len(text.strip()) < MIN_PAGE_TEXT_CHARS:
                needs_ocr.append(index)
            pages.append(_page(index, text))
        if needs_ocr:
            if ocr is None:
                ocr = TesseractOcr()
            addressed = set(needs_ocr)
            pages = [
                _page(page.page_number, _ocr_pdf_page(data, page.page_number - 1, ocr), ocr_used=True)
                if page.page_number in addressed else page
                for page in pages
            ]
        return tuple(pages)
    except DocumentExtractionError:
        raise
    except Exception:
        raise DocumentExtractionError(
            "The PDF could not be read. It may be damaged or use an unsupported format. "
            "Nothing was extracted or saved."
        ) from None


def _ocr_pdf_page(data: bytes, page_index: int, ocr: OcrEngine) -> str:
    try:
        import pypdfium2 as pdfium

        document = pdfium.PdfDocument(data)
        try:
            page = document[page_index]
            try:
                bitmap = page.render(scale=2.0)
                image = bitmap.to_pil()
                buffer = io.BytesIO()
                image.save(buffer, format="PNG")
                return _ocr_image(buffer.getvalue(), ocr)
            finally:
                page.close()
        finally:
            document.close()
    except DocumentExtractionError:
        raise
    except Exception:
        raise DocumentExtractionError(
            "The scanned PDF page could not be rendered for OCR. Nothing was extracted or saved."
        ) from None


def _ocr_image(data: bytes, ocr: OcrEngine) -> str:
    text = ocr.text_from_image(data)
    if not text.strip():
        raise DocumentExtractionError(
            "OCR found no readable text on this page. Nothing was extracted or saved."
        )
    return text


def _extract_docx(data: bytes) -> tuple[DocumentPage, ...]:
    try:
        from docx import Document as DocxDocument

        document = DocxDocument(io.BytesIO(data))
        chunks = [paragraph.text for paragraph in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if cells:
                    chunks.append(" | ".join(cells))
        text = "\n".join(chunk for chunk in chunks if chunk.strip())
        if not text.strip():
            raise DocumentExtractionError(
                "The DOCX contains no readable paragraphs. Nothing was extracted or saved."
            )
        return (_page(1, text),)
    except DocumentExtractionError:
        raise
    except Exception:
        raise DocumentExtractionError(
            "The DOCX could not be read. Nothing was extracted or saved."
        ) from None


def _decode_text(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _page(number: int, text: str, *, ocr_used: bool = False) -> DocumentPage:
    cleaned = text.replace("\x00", "").strip()
    if not cleaned:
        cleaned = "No readable text was found on this page."
    return DocumentPage(page_number=number, text=cleaned, ocr_used=ocr_used)


def _media_type_for(extension: str) -> str:
    return {
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".txt": "text/plain",
        ".md": "text/markdown",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".tif": "image/tiff",
        ".tiff": "image/tiff",
    }[extension]


def _clean_line(value: str) -> str:
    return re.sub(r"^[\s•·▪◦*\-–—]+", "", value).strip()


_HEADING_WORDS = re.compile(
    r"(?i)^(education|experience|work experience|projects?|skills?|technical skills?|"
    r"interests?|research|awards?|certifications?|publications?|summary|profile|"
    r"contact|references?|languages?)\b"
)


def _section(text: str, label_pattern: str) -> tuple[str, str] | None:
    lines = text.splitlines()
    for index, raw in enumerate(lines):
        line = _clean_line(raw)
        if not line:
            continue
        match = re.match(rf"(?i)^(?:{label_pattern})(?:\s*[:\-]\s*(.*)|\s*)$", line)
        if match:
            inline = (match.group(1) or "").strip()
            following: list[str] = []
            raw_following: list[str] = []
            for next_raw in lines[index + 1:]:
                next_line = _clean_line(next_raw)
                if not next_line:
                    if following:
                        break
                    continue
                heading = _HEADING_WORDS.match(next_line)
                if heading and not re.match(rf"(?i)^(?:{label_pattern})\b", next_line):
                    break
                following.append(next_line)
                raw_following.append(next_raw.strip())
                if len(following) >= 8:
                    break
            content = "\n".join(([inline] if inline else []) + following).strip()
            if content:
                quote = "\n".join([raw.strip(), *raw_following])
                return quote, content
    return None


def _list_values(content: str) -> tuple[str, ...]:
    parts = re.split(r"[,;|•·:\n]+", content)
    values: list[str] = []
    for part in parts:
        cleaned = part.strip(" .-\t")
        if not cleaned or len(cleaned) > 60:
            continue
        if cleaned.casefold() in {"and", "etc", "others"}:
            continue
        if len(cleaned.split()) > 5:
            continue
        if cleaned not in values:
            values.append(cleaned)
    return tuple(values[:20])


def _education_level(content: str) -> str | None:
    lower = content.casefold()
    if re.search(r"\b(ph\.?d|doctorate|doctoral)\b", lower):
        return "doctoral"
    if re.search(r"\b(master|m\.?\s?tech|m\.?\s?sc|mba|postgraduate)\b", lower):
        return "postgraduate"
    if re.search(r"\b(bachelor|b\.?\s?tech|b\.?\s?sc|undergraduate)\b", lower):
        return "undergraduate"
    if re.search(r"\b(high school|secondary|12th|class 12)\b", lower):
        return "secondary"
    return None


def _field_of_study(content: str) -> str | None:
    match = re.search(
        r"(?i)\bin\s+([A-Za-z][A-Za-z &/.-]{2,60})"
        r"(?=\s*(?:,|\bat\b|\bfrom\b|\||\n|$))",
        content,
    )
    if not match:
        match = re.search(
            r"(?i)\bof\s+([A-Za-z][A-Za-z &/.-]{2,60})"
            r"(?=\s*(?:,|\bat\b|\bfrom\b|\||\n|$))",
            content,
        )
    if not match:
        return None
    value = match.group(1).strip(" .")
    if len(value.split()) > 6:
        return None
    return value


