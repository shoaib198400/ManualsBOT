from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import fitz
from docx import Document
from openpyxl import load_workbook

from core.passwords import PasswordManager


@dataclass
class ParsedSection:
    text: str
    page: int | None
    section: str | None


SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".xlsx"}


def parse_document(path: Path, password_manager: PasswordManager, logger: Any) -> tuple[list[ParsedSection], bool]:
    extension = path.suffix.lower()
    if extension == ".pdf":
        return _parse_pdf(path, password_manager, logger)
    if extension == ".docx":
        return _parse_docx(path)
    if extension in {".txt", ".md"}:
        return _parse_text(path)
    if extension == ".xlsx":
        return _parse_xlsx(path)
    return ([], False)


def _parse_pdf(path: Path, password_manager: PasswordManager, logger: Any) -> tuple[list[ParsedSection], bool]:
    sections: list[ParsedSection] = []
    try:
        document = fitz.open(path)
    except Exception as ex:
        logger.warning("PDF parse failed: %s (%s)", path, ex)
        return ([], True)

    try:
        if document.needs_pass:
            logger.info("PDF password required: %s", path)
            unlocked = False
            for candidate in password_manager.get_pdf_passwords():
                try:
                    if document.authenticate(candidate):
                        unlocked = True
                        break
                except Exception:
                    continue
            if not unlocked:
                logger.warning("PDF password failed: %s", path)
                return ([], True)

        for index in range(document.page_count):
            page = document[index]
            text = page.get_text("text")
            if text and text.strip():
                sections.append(ParsedSection(text=text, page=index + 1, section=f"Page {index + 1}"))
        return (sections, False)
    finally:
        document.close()


def _parse_docx(path: Path) -> tuple[list[ParsedSection], bool]:
    sections: list[ParsedSection] = []
    document = Document(path)

    current_heading = "Document"
    buffer: list[str] = []

    for paragraph in document.paragraphs:
        text = (paragraph.text or "").strip()
        if not text:
            continue

        style_name = (paragraph.style.name or "").lower() if paragraph.style else ""
        is_heading = "heading" in style_name

        if is_heading:
            if buffer:
                sections.append(ParsedSection(text="\n".join(buffer), page=None, section=current_heading))
                buffer = []
            current_heading = text
        else:
            buffer.append(text)

    if buffer:
        sections.append(ParsedSection(text="\n".join(buffer), page=None, section=current_heading))

    return (sections, False)


def _parse_text(path: Path) -> tuple[list[ParsedSection], bool]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    if not text.strip():
        return ([], False)
    return ([ParsedSection(text=text, page=None, section=path.stem)], False)


def _parse_xlsx(path: Path) -> tuple[list[ParsedSection], bool]:
    sections: list[ParsedSection] = []
    workbook = load_workbook(filename=path, read_only=True, data_only=True)
    try:
        for sheet in workbook.worksheets:
            lines: list[str] = []
            for row in sheet.iter_rows(values_only=True):
                values = [str(value).strip() for value in row if value is not None and str(value).strip()]
                if values:
                    lines.append(" | ".join(values))
            if lines:
                sections.append(
                    ParsedSection(
                        text="\n".join(lines),
                        page=None,
                        section=f"Sheet: {sheet.title}",
                    )
                )
    finally:
        workbook.close()
    return (sections, False)
