import os
import json
import pandas as pd
import pdfplumber
import fitz
import pytesseract
import cv2
import numpy as np
from PIL import Image
from docx import Document
from pptx import Presentation

# ── Master handler ────────────────────────────────────────
def process_document(file_path: str) -> str:
    ext = os.path.splitext(file_path)[1].lower()

    handlers = {
        '.pdf':  read_pdf,
        '.docx': read_docx,
        '.doc':  read_docx,
        '.pptx': read_pptx,
        '.ppt':  read_pptx,
        '.csv':  read_csv,
        '.xlsx': read_excel,
        '.xls':  read_excel,
        '.txt':  read_txt,
        '.json': read_json,
        '.png':  read_image,
        '.jpg':  read_image,
        '.jpeg': read_image,
        '.webp': read_image,
        '.bmp':  read_image,
    }

    handler = handlers.get(ext)
    if handler:
        print(f"[DOC] Processing {ext} file...")
        text = handler(file_path)
        return clean_text(text)
    else:
        return f"❌ Unsupported file type: {ext}"


# ── PDF ───────────────────────────────────────────────────
def read_pdf(file_path: str) -> str:
    text = ""
    with pdfplumber.open(file_path) as pdf:
        for page in pdf.pages:
            extracted = page.extract_text()
            if extracted:
                text += extracted + "\n"
            tables = page.extract_tables()
            for table in tables:
                for row in table:
                    text += " | ".join(
                        str(cell) for cell in row if cell
                    ) + "\n"

    if not text.strip():
        print("[DOC] Scanned PDF detected, using OCR...")
        text = ocr_pdf(file_path)

    return text

def ocr_pdf(file_path: str) -> str:
    text = ""
    doc = fitz.open(file_path)
    for page in doc:
        pix = page.get_pixmap(dpi=300)
        img = Image.frombytes(
            "RGB", [pix.width, pix.height], pix.samples
        )
        text += pytesseract.image_to_string(img) + "\n"
    return text


# ── Word ──────────────────────────────────────────────────
def read_docx(file_path: str) -> str:
    doc = Document(file_path)
    text = ""
    for para in doc.paragraphs:
        if para.text.strip():
            text += para.text + "\n"
    for table in doc.tables:
        for row in table.rows:
            text += " | ".join(
                cell.text for cell in row.cells
            ) + "\n"
    return text


# ── PowerPoint ────────────────────────────────────────────
def read_pptx(file_path: str) -> str:
    prs = Presentation(file_path)
    text = ""
    for i, slide in enumerate(prs.slides, 1):
        text += f"\n--- Slide {i} ---\n"
        for shape in slide.shapes:
            if shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    if para.text.strip():
                        text += para.text + "\n"
            if shape.has_table:
                for row in shape.table.rows:
                    text += " | ".join(
                        cell.text for cell in row.cells
                    ) + "\n"
    return text


# ── Image ─────────────────────────────────────────────────
def read_image(file_path: str) -> str:
    img_cv = cv2.imread(file_path)
    gray = cv2.cvtColor(img_cv, cv2.COLOR_BGR2GRAY)
    denoised = cv2.fastNlMeansDenoising(gray)
    thresh = cv2.threshold(
        denoised, 0, 255,
        cv2.THRESH_BINARY + cv2.THRESH_OTSU
    )[1]
    text = pytesseract.image_to_string(
        thresh, lang='eng', config='--psm 6'
    )
    if len(text.strip()) < 20:
        print("[DOC] Trying handwriting OCR...")
        text = read_handwritten(file_path)
    return text

def read_handwritten(image_path: str) -> str:
    try:
        from transformers import TrOCRProcessor, VisionEncoderDecoderModel
        processor = TrOCRProcessor.from_pretrained(
            'microsoft/trocr-base-handwritten'
        )
        model = VisionEncoderDecoderModel.from_pretrained(
            'microsoft/trocr-base-handwritten'
        )
        image = Image.open(image_path).convert("RGB")
        pixel_values = processor(
            image, return_tensors="pt"
        ).pixel_values
        generated_ids = model.generate(pixel_values)
        return processor.batch_decode(
            generated_ids, skip_special_tokens=True
        )[0]
    except Exception as e:
        print(f"[DOC] Handwriting OCR failed: {e}")
        return ""


# ── CSV ───────────────────────────────────────────────────
def read_csv(file_path: str) -> str:
    df = pd.read_csv(file_path)
    text  = f"Dataset: {len(df)} rows, {len(df.columns)} columns\n"
    text += f"Columns: {', '.join(df.columns)}\n\n"
    text += "Statistics:\n" + str(df.describe()) + "\n\n"
    text += "Sample Data:\n" + df.head(10).to_string()
    return text


# ── Excel ─────────────────────────────────────────────────
def read_excel(file_path: str) -> str:
    xl = pd.ExcelFile(file_path)
    text = ""
    for sheet in xl.sheet_names:
        df = pd.read_excel(file_path, sheet_name=sheet)
        text += f"\n--- Sheet: {sheet} ---\n"
        text += f"Columns: {', '.join(str(c) for c in df.columns)}\n"
        text += df.head(10).to_string() + "\n"
    return text


# ── TXT ───────────────────────────────────────────────────
def read_txt(file_path: str) -> str:
    with open(file_path, 'r', encoding='utf-8') as f:
        return f.read()


# ── JSON ──────────────────────────────────────────────────
def read_json(file_path: str) -> str:
    with open(file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return json.dumps(data, indent=2)


# ── Cleaner ───────────────────────────────────────────────
from utils.cleaner import clean_text