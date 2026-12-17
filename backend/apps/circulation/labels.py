"""QR images and A4 label PDFs for physical copies.

The barcode is the only content encoded. It never changes, so reprinting a label always
reuses the same QR code and the same physical item.
"""

from __future__ import annotations

import io
import logging
from collections.abc import Iterable
from pathlib import Path

import segno
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas

logger = logging.getLogger(__name__)

LABEL_COLUMNS = 3
LABEL_ROWS = 8
LOGO_TEXT = "ILMDAS"
LOGO_PATH = Path(__file__).resolve().parent / "assets" / "iqqo-logo.png"

_logo_reader: ImageReader | None = None
_logo_checked = False


def make_qr(content: str) -> segno.QRCode:
    return segno.make(content, error="m")


def qr_png(content: str, *, target_pixels: int = 1024) -> bytes:
    qr = make_qr(content)
    modules = len(qr.matrix) + 8  # four quiet-zone modules on each side
    scale = max(1, target_pixels // modules)
    buffer = io.BytesIO()
    qr.save(buffer, kind="png", scale=scale, border=4, dark="#000000", light="#ffffff")
    return buffer.getvalue()


def qr_svg(content: str, *, scale: int = 10) -> bytes:
    qr = make_qr(content)
    svg = qr.svg_inline(scale=scale, border=4, dark="#000000", light="#ffffff")
    return svg.encode("utf-8")


def _truncate(text: str, font: str, size: float, width: float) -> str:
    text = " ".join((text or "").split())
    if pdfmetrics.stringWidth(text, font, size) <= width:
        return text
    ellipsis = "…"
    while text and pdfmetrics.stringWidth(text + ellipsis, font, size) > width:
        text = text[:-1]
    return (text.rstrip() + ellipsis) if text else ""


def _wrap(text: str, font: str, size: float, width: float, max_lines: int) -> list[str]:
    words = (text or "").split()
    if not words:
        return []
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if pdfmetrics.stringWidth(candidate, font, size) <= width:
            current = candidate
            continue
        if current:
            lines.append(current)
        current = word
        if len(lines) == max_lines:
            break
    if current and len(lines) < max_lines:
        lines.append(current)
    if len(lines) == max_lines:
        lines[-1] = _truncate(lines[-1], font, size, width)
    return lines


def _get_logo() -> ImageReader | None:
    """Load the brand logo once, falling back to the wordmark when it is missing."""
    global _logo_reader, _logo_checked
    if not _logo_checked:
        _logo_checked = True
        if LOGO_PATH.exists():
            try:
                _logo_reader = ImageReader(str(LOGO_PATH))
            except Exception:  # noqa: BLE001 - a bad asset must not stop label printing
                _logo_reader = None
    return _logo_reader


def _draw_logo(pdf: canvas.Canvas, x: float, y: float, size: float) -> float:
    """Draw the logo if one is available, otherwise the ILMDAS wordmark."""
    reader = _get_logo()
    if reader is not None:
        try:
            pdf.drawImage(
                reader,
                x,
                y,
                width=size,
                height=size,
                mask="auto",
                preserveAspectRatio=True,
            )
            return size
        except Exception:  # noqa: BLE001 - fall back to text on a bad image
            logger.warning("Could not draw the label logo; using the wordmark.", exc_info=True)
    pdf.setFillColor(colors.HexColor("#1b5e4c"))
    pdf.setFont("Helvetica-Bold", 5.5)
    pdf.drawString(x, y + 1.5, LOGO_TEXT)
    return 5.5


def _draw_qr(pdf: canvas.Canvas, qr: segno.QRCode, x: float, y: float, size: float) -> None:
    matrix = qr.matrix
    count = len(matrix)
    cell = size / count
    pdf.setFillColor(colors.black)
    for row_index, row in enumerate(matrix):
        for column_index, value in enumerate(row):
            if value:
                pdf.rect(
                    x + column_index * cell,
                    y + (count - 1 - row_index) * cell,
                    cell,
                    cell,
                    stroke=0,
                    fill=1,
                )


def _draw_label(pdf: canvas.Canvas, item, x: float, y: float, width: float, height: float) -> None:
    resource = item.resource
    padding = 2 * mm
    qr_size = min(height - 2 * padding, 22 * mm)
    qr = make_qr(item.barcode)

    pdf.setStrokeColor(colors.HexColor("#c9d3cf"))
    pdf.setLineWidth(0.3)
    pdf.rect(x, y, width, height, stroke=1, fill=0)

    _draw_qr(pdf, qr, x + padding, y + (height - qr_size) / 2, qr_size)

    text_x = x + padding + qr_size + 1.5 * mm
    text_width = width - (text_x - x) - padding
    top = y + height - padding
    logo_height = 4 * mm
    _draw_logo(pdf, text_x, top - logo_height, logo_height)
    cursor = top - logo_height - 2

    pdf.setFillColor(colors.black)
    title_font = "Helvetica-Bold"
    title_size = 7
    title_lines = _wrap(resource.title, title_font, title_size, text_width, 2)
    pdf.setFont(title_font, title_size)
    for line in title_lines:
        pdf.drawString(text_x, cursor, line)
        cursor -= title_size + 1.6

    if resource.creator:
        pdf.setFont("Helvetica", 6)
        pdf.setFillColor(colors.HexColor("#3f4b47"))
        pdf.drawString(text_x, cursor, _truncate(resource.creator, "Helvetica", 6, text_width))
        cursor -= 8

    pdf.setFont("Helvetica", 5.8)
    pdf.setFillColor(colors.HexColor("#3f4b47"))
    if item.call_number:
        pdf.drawString(
            text_x,
            cursor,
            f"Call: {_truncate(item.call_number, 'Helvetica', 5.8, text_width - 22)}",
        )
        cursor -= 7
    pdf.setFont("Courier-Bold", 6.2)
    pdf.setFillColor(colors.black)
    pdf.drawString(text_x, cursor, item.barcode)


def label_pdf(items: Iterable) -> bytes:
    """A4 sheets of labels, 24 per page, in the order given."""
    items = list(items)
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    page_width, page_height = A4
    margin = 8 * mm
    gap_x = 3 * mm
    gap_y = 3 * mm
    label_width = (page_width - 2 * margin - (LABEL_COLUMNS - 1) * gap_x) / LABEL_COLUMNS
    label_height = (page_height - 2 * margin - (LABEL_ROWS - 1) * gap_y) / LABEL_ROWS
    per_page = LABEL_COLUMNS * LABEL_ROWS

    for index, item in enumerate(items):
        position = index % per_page
        if position == 0 and index:
            pdf.showPage()
        column = position % LABEL_COLUMNS
        row = position // LABEL_COLUMNS
        x = margin + column * (label_width + gap_x)
        y = page_height - margin - (row + 1) * label_height - row * gap_y
        _draw_label(pdf, item, x, y, label_width, label_height)

    if not items:
        # A valid empty document keeps the endpoint's content type predictable.
        pdf.setFont("Helvetica", 10)
        pdf.drawString(margin, page_height - margin, "No physical items selected.")
    pdf.save()
    return buffer.getvalue()
