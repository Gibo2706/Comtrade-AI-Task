from __future__ import annotations

from pathlib import Path

from .models import PageText


def load_pdf_pages(pdf_path: Path, doc_id: str) -> list[PageText]:
    try:
        import pymupdf
    except ImportError as exc:
        raise RuntimeError(
            "PyMuPDF is required for PDF extraction. Install dependencies with "
            "`python3 -m pip install -r requirements.txt`."
        ) from exc

    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF does not exist: {pdf_path}")

    pages: list[PageText] = []
    with pymupdf.open(pdf_path) as document:
        for page_index in range(len(document)):
            page = document.load_page(page_index)
            raw_text = page.get_text("text", sort=True) or ""
            pages.append(
                PageText(
                    doc_id=doc_id,
                    page_number=page_index + 1,
                    raw_text=raw_text,
                )
            )
    return pages
