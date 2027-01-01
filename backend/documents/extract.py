"""Text extraction. Each Unit keeps page/section so answers can cite where information came from."""
import csv, io, re
from dataclasses import dataclass
from typing import Optional
from errors import ApiError

@dataclass
class Unit:
    page: Optional[int]; section: Optional[str]; kind: str; text: str

class Extracted:
    def __init__(self): self.units, self.pages, self.warnings = [], None, []

def _decode(data):
    for enc in ("utf-8-sig", "utf-16") if data[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1252", "latin-1"):
        try: return data.decode(enc)
        except UnicodeDecodeError: continue
    return data.decode("utf-8", "replace")

def _md_table(rows):
    rows = [[(str(c) if c is not None else "").replace("\n", " ").strip() for c in r] for r in rows if any(c not in (None, "") for c in r)]
    return "\n".join(" | ".join(r) for r in rows)

def _pdf(data, s, ex):
    from pypdf import PdfReader
    try:
        r = PdfReader(io.BytesIO(data))
        if r.is_encrypted and not r.decrypt(""): raise ApiError("file_encrypted", "This PDF is password protected.", 422)
        n = len(r.pages)
    except ApiError: raise
    except Exception: raise ApiError("file_corrupt", "This PDF could not be read.", 422)
    if n > s.doc_max_pages: raise ApiError("too_many_pages", f"PDFs can have at most {s.doc_max_pages} pages.", 413)
    ex.pages = n; empty = 0
    for i, p in enumerate(r.pages, 1):
        try: t = (p.extract_text() or "").strip()
        except Exception: t = ""
        if t: ex.units.append(Unit(i, None, "text", t))
        else: empty += 1
    if not ex.units: raise ApiError("no_text", "No text found. This looks like a scanned PDF. Scanned PDFs are not supported yet; upload the pages as images instead.", 422)
    if empty: ex.warnings.append(f"{empty} page(s) had no extractable text (scanned or image-only).")

def _docx(data, s, ex):
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    try: d = docx.Document(io.BytesIO(data))
    except Exception: raise ApiError("file_corrupt", "This Word file could not be read.", 422)
    section, buf = None, []
    def flush():
        if buf: ex.units.append(Unit(None, section, "text", "\n".join(buf))); buf.clear()
    for ch in d.element.body.iterchildren():
        tag = ch.tag.rsplit("}", 1)[-1]
        if tag == "p":
            p = Paragraph(ch, d); t = p.text.strip()
            if not t: continue
            if (p.style.name or "").lower().startswith(("heading", "title")): flush(); section = t[:150]
            buf.append(t)
        elif tag == "tbl":
            flush(); tb = _md_table([[c.text for c in row.cells] for row in Table(ch, d).rows])
            if tb: ex.units.append(Unit(None, section, "table", tb))
    flush()

def _pptx(data, s, ex):
    from pptx import Presentation
    try: prs = Presentation(io.BytesIO(data))
    except Exception: raise ApiError("file_corrupt", "This PowerPoint file could not be read.", 422)
    ex.pages = len(prs.slides)
    if ex.pages > s.doc_max_pages: raise ApiError("too_many_pages", f"At most {s.doc_max_pages} slides.", 413)
    for i, sl in enumerate(prs.slides, 1):
        title = sl.shapes.title.text.strip()[:150] if sl.shapes.title is not None and sl.shapes.title.has_text_frame else None
        parts = []
        for sh in sl.shapes:
            if sh.has_text_frame and sh.text_frame.text.strip(): parts.append(sh.text_frame.text.strip())
            if getattr(sh, "has_table", False) and sh.has_table:
                tb = _md_table([[c.text for c in r.cells] for r in sh.table.rows])
                if tb: ex.units.append(Unit(i, title, "table", tb))
            if getattr(sh, "has_chart", False) and sh.has_chart:
                try:
                    ch = sh.chart; cats = [str(c) for c in ch.plots[0].categories][:20]
                    ser = "; ".join(f"{x.name}: {list(x.values)[:20]}" for x in ch.plots[0].series)
                    parts.append(f"[Chart type {ch.chart_type}. Categories: {cats}. Series: {ser}]")
                except Exception: parts.append("[A chart is present but its data could not be read]")
        if sl.has_notes_slide and sl.notes_slide.notes_text_frame.text.strip(): parts.append("Speaker notes: " + sl.notes_slide.notes_text_frame.text.strip())
        if parts: ex.units.append(Unit(i, title, "text", "\n".join(parts)))

def _xlsx(data, s, ex):
    import openpyxl
    try: wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception: raise ApiError("file_corrupt", "This Excel file could not be read.", 422)
    ex.pages = len(wb.sheetnames)
    for si, name in enumerate(wb.sheetnames[:50], 1):
        rows = []
        for r in wb[name].iter_rows(max_row=5000, max_col=50, values_only=True):
            rows.append(r)
        for i in range(0, len(rows), 40):
            body = rows[i:i + 40]
            txt = _md_table(([rows[0]] if i else []) + list(body))
            if txt: ex.units.append(Unit(si, f"Sheet: {name}", "table", txt))
    if len(wb.sheetnames) > 50: ex.warnings.append("Only the first 50 sheets were read.")

def _csv(data, s, ex):
    text = _decode(data)
    try: dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error: dialect = csv.excel
    rows = list(csv.reader(io.StringIO(text), dialect))[:20000]
    if not rows: raise ApiError("no_text", "The CSV file is empty.", 422)
    for i in range(0, len(rows), 40):
        body = rows[i:i + 40]
        ex.units.append(Unit(None, f"Rows {i + 1}-{i + len(body)}", "table", _md_table(([rows[0]] if i else []) + body)))
    if len(rows) >= 20000: ex.warnings.append("Only the first 20,000 rows were read.")

def _text(data, s, ex):
    text = _decode(data); section, buf = None, []
    def flush():
        if "".join(buf).strip(): ex.units.append(Unit(None, section, "text", "\n".join(buf).strip()))
        buf.clear()
    for line in text.splitlines():
        m = re.match(r"^#{1,6}\s+(.*)", line)
        if m: flush(); section = m.group(1)[:150]
        buf.append(line)
    flush()

def _image(data, s, ex):
    if not s.ocr_enabled: raise ApiError("ocr_unavailable", "OCR is disabled on this server.", 501)
    try:
        from PIL import Image
        import pytesseract
        Image.MAX_IMAGE_PIXELS = 50_000_000
        img = Image.open(io.BytesIO(data)); img.load()
        txt = pytesseract.image_to_string(img.convert("RGB"), lang=s.ocr_langs, timeout=40).strip()
    except ApiError: raise
    except Exception as e:
        if type(e).__name__ == "TesseractNotFoundError": raise ApiError("ocr_unavailable", "OCR (Tesseract) is not installed on this server.", 501)
        raise ApiError("file_corrupt", "This image could not be read.", 422)
    if len(txt) < 3: raise ApiError("no_text", "No readable text was found in the image. Upload a clearer image.", 422)
    ex.pages = 1; ex.units.append(Unit(1, None, "text", txt))
    ex.warnings.append("Text came from OCR and may contain errors. Charts and pictures are not interpreted.")

_FN = {"pdf": _pdf, "docx": _docx, "pptx": _pptx, "xlsx": _xlsx, "csv": _csv, "txt": _text, "md": _text}

def extract(ext, data, s):
    ex = Extracted()
    (_FN.get(ext) or _image)(data, s, ex)
    total = 0; kept = []
    for u in ex.units:
        total += len(u.text)
        if total > s.doc_max_chars: ex.warnings.append("The document is very long; only the first part was indexed."); break
        kept.append(u)
    ex.units = kept
    if not ex.units: raise ApiError("no_text", "No readable text was found in this file.", 422)
    return ex
