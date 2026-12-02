"""Read almost any file, and let the model *look* at images and scans."""
from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path
from typing import Any

from ..runtime import cfg, llm
from .files import _p
from .registry import B, I, OBJ, S, tool

TEXT_SUFFIXES = {
    ".txt", ".md", ".rst", ".log", ".ini", ".cfg", ".conf", ".env", ".yaml", ".yml",
    ".json", ".xml", ".html", ".htm", ".css", ".js", ".ts", ".jsx", ".tsx", ".py",
    ".java", ".c", ".h", ".cpp", ".cs", ".go", ".rs", ".php", ".rb", ".sh", ".bat",
    ".ps1", ".sql", ".ipynb", ".toml", ".csv", ".tsv", ".srt", ".tex",
}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff"}

VISION_PROMPT = (
    "You are a precise vision and OCR assistant. Read the image completely: transcribe all "
    "visible text exactly (keep tables as tables, keep numbers exact), then answer the "
    "question. If it is a screenshot of an app, describe the window, menus and data you see."
)


def _vision(path: str | Path, question: str) -> str:
    from ..llm import image_part

    reply = llm().chat(
        [{"role": "user", "text": question, "images": [image_part(path)]}],
        system=VISION_PROMPT,
        vision=True,
    )
    return (reply.get("text") or "").strip()


# ------------------------------------------------------------------ text
def _pdf_text(path: Path, max_chars: int, max_pages: int = 0) -> dict[str, Any]:
    try:
        import fitz  # PyMuPDF
    except ImportError:
        return {"error": "PyMuPDF nei: pip install pymupdf"}

    doc = fitz.open(str(path))
    pages = doc.page_count
    limit = pages if not max_pages else min(pages, max_pages)
    chunks: list[str] = []
    thin = 0
    for index in range(limit):
        text = doc[index].get_text().strip()
        if len(text) < 50:
            thin += 1
        chunks.append(f"--- page {index + 1} ---\n{text}")
    doc.close()
    body = "\n\n".join(chunks)
    return {
        "kind": "pdf",
        "pages": pages,
        "pages_read": limit,
        "scanned_pages": thin,
        "text": body[:max_chars],
        "truncated": len(body) > max_chars,
        "note": "ei PDF e onek page scan (text nei) - ocr_pdf diye poro" if thin else "",
    }


def _docx_text(path: Path, max_chars: int) -> dict[str, Any]:
    try:
        import docx
    except ImportError:
        return {"error": "python-docx nei: pip install python-docx"}

    document = docx.Document(str(path))
    parts = [p.text for p in document.paragraphs if p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text.strip() for cell in row.cells))
    body = "\n".join(parts)
    return {"kind": "docx", "text": body[:max_chars], "truncated": len(body) > max_chars}


def _xlsx_text(path: Path, max_chars: int, max_rows: int = 200) -> dict[str, Any]:
    try:
        import openpyxl
    except ImportError:
        return {"error": "openpyxl nei: pip install openpyxl"}

    if path.suffix.lower() == ".csv":
        body = path.read_text(encoding="utf-8", errors="replace")
        lines = body.splitlines()[:max_rows]
        return {"kind": "csv", "text": "\n".join(lines)[:max_chars], "rows": len(lines)}

    wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    chunks: list[str] = []
    for sheet in wb.worksheets:
        chunks.append(f"--- sheet: {sheet.title} ---")
        for index, row in enumerate(sheet.iter_rows(values_only=True)):
            if index >= max_rows:
                chunks.append("...(truncated)")
                break
            cells = ["" if c is None else str(c) for c in row]
            if any(cells):
                chunks.append(" | ".join(cells))
    wb.close()
    body = "\n".join(chunks)
    return {"kind": "xlsx", "sheets": len(wb.sheetnames), "text": body[:max_chars],
            "truncated": len(body) > max_chars}


def _pptx_text(path: Path, max_chars: int) -> dict[str, Any]:
    try:
        from pptx import Presentation
    except ImportError:
        return {"error": "python-pptx nei: pip install python-pptx"}

    prs = Presentation(str(path))
    chunks: list[str] = []
    for index, slide in enumerate(prs.slides, start=1):
        chunks.append(f"--- slide {index} ---")
        for shape in slide.shapes:
            if shape.has_text_frame and shape.text_frame.text.strip():
                chunks.append(shape.text_frame.text.strip())
    body = "\n".join(chunks)
    return {"kind": "pptx", "slides": len(prs.slides), "text": body[:max_chars],
            "truncated": len(body) > max_chars}


# ------------------------------------------------------------- main tool
@tool(
    "read_file",
    "Read any file on this PC and return its text: txt/code/csv, PDF, Word (.docx), "
    "Excel (.xlsx), PowerPoint (.pptx). For an image it tells you to use look_at_image. "
    "Use this before answering questions about a document or an assignment.",
    OBJ(
        {
            "path": S("Full path of the file"),
            "max_chars": I("How much text to return (default 12000)"),
            "pages": I("For PDFs: how many pages (0 = all)"),
        },
        required=["path"],
    ),
)
def read_file(path: str, max_chars: int = 12000, pages: int = 0) -> dict[str, Any]:
    p = _p(path)
    if p.is_dir():
        return {"error": "eta folder, file na. list_dir use koro."}
    suffix = p.suffix.lower()

    if suffix in IMAGE_SUFFIXES:
        return {
            "kind": "image",
            "path": str(p),
            "size_kb": round(p.stat().st_size / 1024, 1),
            "note": "chhobi - look_at_image(path, question) diye dekho",
        }
    if suffix == ".pdf":
        return _pdf_text(p, max_chars, pages)
    if suffix == ".docx":
        return _docx_text(p, max_chars)
    if suffix in (".xlsx", ".xlsm", ".csv", ".tsv"):
        return _xlsx_text(p, max_chars)
    if suffix == ".pptx":
        return _pptx_text(p, max_chars)

    try:
        body = p.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return {"error": str(exc)}
    return {
        "kind": "text",
        "path": str(p),
        "chars": len(body),
        "text": body[:max_chars],
        "truncated": len(body) > max_chars,
    }


@tool(
    "look_at_image",
    "Look at an image / screenshot / photo with the vision model and answer a question "
    "about it. Reads text and tables inside the image too.",
    OBJ(
        {
            "path": S("Image file path"),
            "question": S("What to find out (default: transcribe everything)"),
        },
        required=["path"],
    ),
)
def look_at_image(path: str, question: str = "") -> dict[str, Any]:
    p = _p(path)
    ask = question.strip() or (
        "Sob text ar table hubohu likho, tarpor bolo ei chhobite ki ki ache."
    )
    answer = _vision(p, ask)
    return {"path": str(p), "answer": answer}


@tool(
    "ocr_pdf",
    "Read a scanned PDF (photos of pages, question papers, books) by rendering the pages "
    "and asking the vision model. Slow but works on scans.",
    OBJ(
        {
            "path": S("PDF path"),
            "pages": I("How many pages to read from the start (default 3, max 10)"),
            "question": S("What to extract (default: full text)"),
        },
        required=["path"],
    ),
)
def ocr_pdf(path: str, pages: int = 3, question: str = "") -> dict[str, Any]:
    try:
        import fitz
    except ImportError:
        return {"error": "PyMuPDF nei: pip install pymupdf"}

    p = _p(path)
    doc = fitz.open(str(p))
    limit = max(1, min(int(pages or 3), 10, doc.page_count))
    ask = question.strip() or "Ei page er sob text, table ar prosno hubohu likho."
    out: list[dict[str, Any]] = []
    tmpdir = Path(tempfile.mkdtemp(prefix="sakha-ocr-"))
    for index in range(limit):
        pix = doc[index].get_pixmap(dpi=150)
        shot = tmpdir / f"page-{index + 1}.png"
        pix.save(str(shot))
        try:
            out.append({"page": index + 1, "text": _vision(shot, ask)})
        except Exception as exc:  # noqa: BLE001
            out.append({"page": index + 1, "error": str(exc)})
    total = doc.page_count
    doc.close()
    return {"path": str(p), "pages_in_file": total, "pages_read": limit, "pages": out}


@tool(
    "screen_and_ask",
    "Take a screenshot of the whole screen and ask the vision model about it - "
    "'ei window e ki ache', 'ei error ta ki bolche', 'table ta poro'.",
    OBJ({"question": S("What to look for on the screen")}, required=["question"]),
)
def screen_and_ask(question: str) -> dict[str, Any]:
    from .extra import screenshot_screen

    shot = screenshot_screen("")
    if "error" in shot:
        return shot
    try:
        answer = _vision(shot["saved"], question)
    except Exception as exc:  # noqa: BLE001
        return {"saved": shot["saved"], "error": f"vision fail: {exc}"}
    return {"saved": shot["saved"], "answer": answer}


@tool(
    "screen_region_ask",
    "Screenshot only a part of the screen and ask about it - a table, a chart, an error box. "
    "Give width/height 0 to use the whole screen.",
    OBJ(
        {
            "question": S("What to find out about that part"),
            "x": I("Left edge in pixels"),
            "y": I("Top edge in pixels"),
            "width": I("Width in pixels (0 = whole screen)"),
            "height": I("Height in pixels (0 = whole screen)"),
        },
        required=["question"],
    ),
)
def screen_region_ask(question: str, x: int = 0, y: int = 0,
                      width: int = 0, height: int = 0) -> dict[str, Any]:
    try:
        from PIL import ImageGrab
    except ImportError:
        return {"error": "Pillow nei: pip install Pillow"}

    from ..config import app_dir

    shots = app_dir() / "screenshots"
    shots.mkdir(parents=True, exist_ok=True)
    path = shots / f"region-{time.strftime('%Y%m%d-%H%M%S')}.png"
    box = (x, y, x + width, y + height) if width > 0 and height > 0 else None
    try:
        ImageGrab.grab(bbox=box).save(path)
    except Exception as exc:  # noqa: BLE001
        return {"error": f"screenshot fail: {exc}"}
    try:
        answer = _vision(path, question)
    except Exception as exc:  # noqa: BLE001
        return {"saved": str(path), "error": f"vision fail: {exc}"}
    return {"saved": str(path), "region": box, "answer": answer}


@tool(
    "file_summary",
    "Quick facts about a document without dumping all of it: pages, words, first lines.",
    OBJ({"path": S("File path")}, required=["path"]),
)
def file_summary(path: str) -> dict[str, Any]:
    data = read_file(path, max_chars=1200)
    if "error" in data:
        return data
    text = data.get("text", "")
    return {
        "kind": data.get("kind"),
        "pages": data.get("pages") or data.get("slides") or data.get("sheets"),
        "words": len(text.split()),
        "preview": text[:600],
    }
