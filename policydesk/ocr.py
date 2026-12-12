"""Optional OCR for scanned PDFs.

Needs:  pip install -r requirements-ocr.txt   and the Tesseract program
(Windows: the UB Mannheim installer; macOS: `brew install tesseract`; Ubuntu: `sudo apt install tesseract-ocr`).

The baseline returns OCR text as-is. It does not record OCR confidence or flag
low-quality pages — if your card needs that, it is yours to add.
"""
import io


def ocr_pdf(path, language="eng"):
    import pytesseract
    from PIL import Image
    from pypdf import PdfReader

    pages = []
    for i, page in enumerate(PdfReader(str(path)).pages):
        texts = []
        for img in page.images:  # scanned PDFs carry one image per page
            im = Image.open(io.BytesIO(img.data))
            texts.append(pytesseract.image_to_string(im, lang=language))
        pages.append((f"page {i + 1} (OCR)", "\n".join(texts).strip()))
    return pages
