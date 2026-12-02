"""Create PDFs: from text/markdown, from a table, or from images and screenshots.

Uses PyMuPDF, so no external binary is needed. A Unicode font is picked
automatically when one is installed, which is what makes Bengali/Hindi text
render instead of showing empty boxes.
"""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

from ..config import app_dir
from ..runtime import cfg
from .registry import ARR, I, OBJ, S, tool

A4 = (595, 842)
MARGIN = 50

FONT_CANDIDATES = [
    r"C:\Windows\Fonts\Nirmala.ttf",
    r"C:\Windows\Fonts\NirmalaB.ttf",
    r"C:\Windows\Fonts\arialuni.ttf",
    r"C:\Windows\Fonts\Arial.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansBengali-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
]


def _font_file() -> str:
    configured = (cfg().get("pdf_font") or "").strip()
    if configured and Path(os.path.expandvars(configured)).is_file():
        return os.path.expandvars(configured)
    for candidate in FONT_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    return ""


def _out_path(path: str, default_name: str) -> Path:
    if path.strip():
        out = Path(os.path.expandvars(os.path.expanduser(path.strip())))
        if out.suffix.lower() != ".pdf":
            out = out.with_suffix(".pdf")
    else:
        folder = Path(cfg().get("workspace_dir") or app_dir()) / "pdf"
        out = folder / default_name
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


class _Writer:
    """Very small text flow engine on top of PyMuPDF."""

    def __init__(self, font_file: str) -> None:
        import fitz

        self.fitz = fitz
        self.doc = fitz.open()
        self.font_file = font_file
        self.font_name = "F0" if font_file else "helv"
        self.page = None
        self.y = MARGIN
        self._new_page()

    def _new_page(self) -> None:
        self.page = self.doc.new_page(width=A4[0], height=A4[1])
        self.y = MARGIN

    def _insert(self, text: str, size: float, indent: float = 0, color: tuple = (0, 0, 0)) -> float:
        rect = self.fitz.Rect(MARGIN + indent, self.y, A4[0] - MARGIN, A4[1] - MARGIN)
        kwargs = {"fontsize": size, "fontname": self.font_name, "color": color, "lineheight": 1.35}
        if self.font_file:
            kwargs["fontfile"] = self.font_file
        return self.page.insert_textbox(rect, text, **kwargs)

    def write(self, text: str, size: float = 11, indent: float = 0, color: tuple = (0, 0, 0),
              space_after: float = 6) -> None:
        if not text.strip():
            self.y += space_after
            return
        for _guard in range(40):
            left = self._insert(text, size, indent, color)
            if left >= 0:
                self.y = (A4[1] - MARGIN) - left + space_after
                return
            self._new_page()
        self.y += space_after

    def heading(self, text: str, level: int = 1) -> None:
        size = {1: 18, 2: 15, 3: 13}.get(level, 12)
        self.write(text, size=size, color=(0.1, 0.2, 0.45), space_after=8)

    def bullet(self, text: str) -> None:
        self.write("- " + text, indent=8)

    def page_break(self) -> None:
        self._new_page()

    def save(self, path: Path) -> None:
        self.doc.save(str(path))
        self.doc.close()


def _render_markdown(writer: _Writer, content: str) -> None:
    in_code = False
    for raw in content.splitlines():
        line = raw.rstrip()
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            writer.write(line or " ", size=8.5, indent=10, color=(0.25, 0.25, 0.25), space_after=0)
            continue
        if not line.strip():
            writer.y += 4
        elif line.startswith("### "):
            writer.heading(line[4:], 3)
        elif line.startswith("## "):
            writer.heading(line[3:], 2)
        elif line.startswith("# "):
            writer.heading(line[2:], 1)
        elif line.lstrip().startswith(("- ", "* ")):
            writer.bullet(line.lstrip()[2:])
        elif line.lstrip().startswith("|"):
            writer.write(line, size=9)
        else:
            writer.write(line)


@tool(
    "make_pdf",
    "Turn text or markdown into a clean PDF (A4, headings, bullets, code blocks). "
    "Perfect for reports, notes, assignment answers.",
    OBJ(
        {
            "content": S("The text / markdown to put in the PDF"),
            "path": S("Where to save (optional, default: workspace/pdf/note-<time>.pdf)"),
            "title": S("Optional title line at the top"),
        },
        required=["content"],
    ),
)
def make_pdf(content: str, path: str = "", title: str = "") -> dict[str, Any]:
    try:
        import fitz  # noqa: F401
    except ImportError:
        return {"error": "PyMuPDF nei: pip install pymupdf"}

    out = _out_path(path, f"note-{time.strftime('%Y%m%d-%H%M%S')}.pdf")
    writer = _Writer(_font_file())
    if title.strip():
        writer.heading(title.strip(), 1)
    _render_markdown(writer, content)
    writer.save(out)
    return {"saved": str(out), "pages": _pages(out), "size_kb": round(out.stat().st_size / 1024, 1)}


@tool(
    "table_to_pdf",
    "Draw a real table (with borders) into a PDF - good for query results, marks, "
    "attendance sheets, price lists.",
    OBJ(
        {
            "headers": ARR("Column names"),
            "rows": ARR("Rows, each a list of cell values", ARR("cell", S("value"))),
            "path": S("Where to save (optional)"),
            "title": S("Optional title"),
        },
        required=["headers", "rows"],
    ),
)
def table_to_pdf(headers: list[str], rows: list[list[Any]], path: str = "", title: str = "") -> dict[str, Any]:
    try:
        import fitz
    except ImportError:
        return {"error": "PyMuPDF nei: pip install pymupdf"}

    out = _out_path(path, f"table-{time.strftime('%Y%m%d-%H%M%S')}.pdf")
    font_file = _font_file()
    font_name = "F0" if font_file else "helv"
    doc = fitz.open()

    cols = max(1, len(headers))
    usable = A4[0] - 2 * MARGIN
    col_w = usable / cols
    row_h = 22.0

    def new_page():
        page = doc.new_page(width=A4[0], height=A4[1])
        return page

    page = new_page()
    y = MARGIN
    if title.strip():
        kwargs = {"fontsize": 15, "fontname": font_name, "color": (0.1, 0.2, 0.45)}
        if font_file:
            kwargs["fontfile"] = font_file
        page.insert_textbox(fitz.Rect(MARGIN, y, A4[0] - MARGIN, y + 30), title.strip(), **kwargs)
        y += 36

    def draw_row(values: list[str], bold: bool) -> None:
        nonlocal page, y
        if y + row_h > A4[1] - MARGIN:
            page = new_page()
            y = MARGIN
        for index in range(cols):
            x0 = MARGIN + index * col_w
            rect = fitz.Rect(x0, y, x0 + col_w, y + row_h)
            if bold:
                page.draw_rect(rect, color=(0.6, 0.6, 0.6), fill=(0.9, 0.93, 0.98), width=0.6)
            else:
                page.draw_rect(rect, color=(0.75, 0.75, 0.75), width=0.4)
            text = str(values[index])[:60] if index < len(values) else ""
            kwargs = {"fontsize": 8.5, "fontname": font_name}
            if font_file:
                kwargs["fontfile"] = font_file
            page.insert_textbox(fitz.Rect(x0 + 4, y + 5, x0 + col_w - 4, y + row_h - 3), text, **kwargs)
        y += row_h

    draw_row([str(h) for h in headers], bold=True)
    for row in rows:
        cells = [row[i] if i < len(row) else "" for i in range(cols)]
        draw_row([str(c) for c in cells], bold=False)

    doc.save(str(out))
    doc.close()
    return {"saved": str(out), "rows": len(rows), "pages": _pages(out)}


@tool(
    "images_to_pdf",
    "Combine images or screenshots into one PDF (one page per image, A4, aspect kept). "
    "Use it after screenshot_screen or when the user gives photos of pages.",
    OBJ(
        {
            "images": ARR("Image file paths, in order"),
            "path": S("Where to save (optional)"),
        },
        required=["images"],
    ),
)
def images_to_pdf(images: list[str], path: str = "") -> dict[str, Any]:
    try:
        import fitz
    except ImportError:
        return {"error": "PyMuPDF nei: pip install pymupdf"}

    out = _out_path(path, f"images-{time.strftime('%Y%m%d-%H%M%S')}.pdf")
    doc = fitz.open()
    used: list[str] = []
    for item in images:
        p = Path(os.path.expandvars(os.path.expanduser(str(item))))
        if not p.is_file():
            continue
        page = doc.new_page(width=A4[0], height=A4[1])
        page.insert_image(fitz.Rect(20, 20, A4[0] - 20, A4[1] - 20), filename=str(p), keep_proportion=True)
        used.append(str(p))
    if not used:
        doc.close()
        return {"error": "kono image pai ni"}
    doc.save(str(out))
    doc.close()
    return {"saved": str(out), "images": len(used), "pages": _pages(out)}


@tool(
    "pdf_info",
    "How many pages a PDF has and whether it has real text or is a scan.",
    OBJ({"path": S("PDF path")}, required=["path"]),
)
def pdf_info(path: str) -> dict[str, Any]:
    try:
        import fitz
    except ImportError:
        return {"error": "PyMuPDF nei: pip install pymupdf"}

    p = Path(os.path.expandvars(os.path.expanduser(path)))
    if not p.is_file():
        return {"error": f"file nei: {p}"}
    doc = fitz.open(str(p))
    thin = sum(1 for i in range(min(doc.page_count, 10)) if len(doc[i].get_text().strip()) < 50)
    pages = doc.page_count
    doc.close()
    return {"path": str(p), "pages": pages, "scanned_like_pages": thin,
            "text_layer": "scan" if thin and thin >= min(pages, 10) else "text"}


def _pages(path: Path) -> int:
    try:
        import fitz

        doc = fitz.open(str(path))
        n = doc.page_count
        doc.close()
        return n
    except Exception:  # noqa: BLE001
        return 0
