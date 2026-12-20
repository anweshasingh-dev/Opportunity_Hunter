"""Prepare reviewed text without sending original filenames or contact details."""
from hashlib import sha256
import re
from opportunity_hunter.domain.models.document import DocumentPage, DocumentText

def redact_contacts(text: str) -> str:
    text = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[email removed]", text)
    text = re.sub(r"https?://[^\s<>]+", "[link removed]", text)
    text = re.sub(r"(?m)^(?:Address|Home address|Postal address)\s*[:=-].*$", "[address removed]", text, flags=re.IGNORECASE)
    return re.sub(r"(?<![\w.])\+?\d[\d ()-]{7,}\d(?![\w.])", "[phone removed]", text)

def sharing_document(document: DocumentText, index: int, text: str | None = None,
                     *, redact: bool = True) -> DocumentText:
    pages = tuple(DocumentPage(page_number=page.page_number,
                              text=redact_contacts(page.text) if redact else page.text,
                              ocr_used=page.ocr_used) for page in document.pages)
    if text is not None:
        pages = (DocumentPage(page_number=1, text=text, ocr_used=False),)
    joined = "\n\n".join(page.text for page in pages)
    return DocumentText.build(file_name=f"document-{index}.txt", media_type="text/plain",
        size_bytes=max(1, len(joined.encode())), content_hash=sha256(joined.encode()).hexdigest(),
        pages=pages, extracted_at=document.extracted_at)
