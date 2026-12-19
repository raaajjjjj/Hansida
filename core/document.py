"""Multi-format document ingestion without heavy OpenCV/PyTorch dependencies."""

import json
import os

import fitz
import pandas as pd
import pdfplumber
from PIL import Image, ImageOps
import pytesseract
from docx import Document
from pptx import Presentation

from utils.cleaner import clean_text


def process_document(file_path: str) -> str:
    ext = os.path.splitext(file_path)[1].lower()
    handlers = {
        ".pdf": read_pdf,
        ".docx": read_docx,
        ".doc": read_docx,
        ".pptx": read_pptx,
        ".ppt": read_pptx,
        ".csv": read_csv,
        ".xlsx": read_excel,
        ".xls": read_excel,
        ".txt": read_txt,
        ".md": read_txt,
        ".json": read_json,
        ".png": read_image,
        ".jpg": read_image,
        ".jpeg": read_image,
        ".webp": read_image,
        ".bmp": read_image,
    }
    handler = handlers.get(ext)
    if not handler:
        return f"Unsupported file type: {ext}"
    print(f"[DOC] Processing {ext} file...")
    return clean_text(handler(file_path))


def read_pdf(file_path: str) -> str:
    parts: list[str] = []
    with pdfplumber.open(file_path) as pdf:
        for page in pdf.pages:
            extracted = page.extract_text()
            if extracted:
                parts.append(extracted)
            for table in page.extract_tables() or []:
                for row in table:
                    row_txt = " | ".join(str(cell) for cell in row if cell)
                    if row_txt:
                        parts.append(row_txt)

    text = "\n".join(parts)
    if not text.strip():
        print("[DOC] Scanned PDF detected, running OCR...")
        text = ocr_pdf(file_path)
    return text


def ocr_pdf(file_path: str) -> str:
    parts: list[str] = []
    doc = fitz.open(file_path)
    for page in doc:
        pix = page.get_pixmap(dpi=250)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        parts.append(pytesseract.image_to_string(img))
    return "\n".join(parts)


def read_docx(file_path: str) -> str:
    doc = Document(file_path)
    parts = [p.text for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text.strip() for cell in row.cells))
    return "\n".join(parts)


def read_pptx(file_path: str) -> str:
    prs = Presentation(file_path)
    parts: list[str] = []
    for i, slide in enumerate(prs.slides, 1):
        parts.append(f"\n--- Slide {i} ---")
        for shape in slide.shapes:
            if shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    if para.text.strip():
                        parts.append(para.text)
            if shape.has_table:
                for row in shape.table.rows:
                    parts.append(" | ".join(cell.text.strip() for cell in row.cells))
    return "\n".join(parts)


def read_image(file_path: str) -> str:
    img = Image.open(file_path)
    gray = ImageOps.grayscale(img)
    contrasted = ImageOps.autocontrast(gray)
    return pytesseract.image_to_string(contrasted, lang="eng", config="--psm 6")


def read_csv(file_path: str) -> str:
    df = pd.read_csv(file_path)
    return (
        f"Dataset: {len(df)} rows, {len(df.columns)} columns\n"
        f"Columns: {', '.join(str(c) for c in df.columns)}\n\n"
        f"Statistics:\n{df.describe()}\n\n"
        f"Sample Data:\n{df.head(10).to_string()}"
    )


def read_excel(file_path: str) -> str:
    xl = pd.ExcelFile(file_path)
    parts: list[str] = []
    for sheet in xl.sheet_names:
        df = pd.read_excel(file_path, sheet_name=sheet)
        parts.append(f"\n--- Sheet: {sheet} ---")
        parts.append(f"Columns: {', '.join(str(c) for c in df.columns)}")
        parts.append(df.head(10).to_string())
    return "\n".join(parts)


def read_txt(file_path: str) -> str:
    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def read_json(file_path: str) -> str:
    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
        data = json.load(f)
    return json.dumps(data, indent=2)
