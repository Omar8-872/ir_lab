"""Universal file reader (Part 1).

    from readers import read_file, capabilities, SUPPORTED_NOTE
    r = read_file("contract.pdf")           # -> ReadResult (never raises)
    for d in r.docs: print(d.title, len(d.text))

Reads: text/code/markdown/log, csv/tsv, json/jsonl/ipynb, html/xml, pdf (text or scanned via OCR),
docx, xlsx, pptx, odt/ods/odp, epub, rtf, eml, subtitles, images (OCR), zip/tar/gz (members are read too),
and legacy doc/xls/ppt (via LibreOffice when installed, otherwise readable-text extraction).
Wrong extensions are corrected from the file content. Anything unreadable stays findable by file name.
"""
import io, os, time, zipfile, tarfile, gzip
from .core import safe_str, Limits, Doc, ReadResult, clean_text, cap, sniff, looks_like_text, decode_bytes, EXT_KIND
from . import formats as F
from .ocr import OCR

__all__ = ["read_file", "read_bytes", "capabilities", "Limits", "Doc", "ReadResult", "get_ocr", "set_ocr"]
_OCR = None


def get_ocr():
    global _OCR
    if _OCR is None: _OCR = OCR()
    return _OCR


def set_ocr(o):
    """Replace the OCR engine (tests, or None to switch OCR off)."""
    global _OCR; _OCR = o if o is not None else _NoOCR()


class _NoOCR:
    available = arabic = False; langs = []; error = "OCR switched off"
    def warnings(self): return []


def capabilities():
    """What this machine can read right now (shown on the admin page)."""
    o = get_ocr(); mods = {}
    for m in ("pypdf", "pypdfium2", "pytesseract", "PIL", "chardet"):
        try: __import__(m); mods[m] = True
        except Exception: mods[m] = False
    import shutil
    return {"ocr": o.available, "ocr_arabic": o.arabic, "ocr_langs": list(o.langs), "ocr_note": "" if o.available else o.error,
            "pdftotext": bool(shutil.which("pdftotext")), "libreoffice": bool(shutil.which("soffice") or shutil.which("libreoffice")),
            "python_packages": mods, "formats": sorted(set(EXT_KIND.values()))}


def _zip_kind(z):
    n = z.namelist()
    if "word/document.xml" in n: return "docx"
    if "xl/workbook.xml" in n: return "xlsx"
    if any(x.startswith("ppt/slides/") for x in n): return "pptx"
    if "mimetype" in n and z.read("mimetype")[:40].startswith(b"application/vnd.oasis.opendocument"): return "odf"
    if "mimetype" in n and z.read("mimetype")[:20] == b"application/epub+zip": return "epub"
    if "content.xml" in n: return "odf"
    return "archive"


def _read_archive(data, name, lim, depth):
    docs, warns = [], []
    def member(inner, payload):
        r = read_bytes(inner, payload, lim, depth + 1)
        for d in r.docs: d.name = f"{inner}" + (f"::{d.name}" if d.name else ""); docs.append(d)
        if r.status == "error": warns.append(f"{inner}: {r.error}")
        warns.extend(f"{inner}: {x}" for x in r.warnings)
    if depth >= lim.max_depth: return [], "archive", [f"archive nesting deeper than {lim.max_depth}: skipped"]
    low = name.lower(); total = 0
    if low.endswith((".gz",)) and not low.endswith((".tar.gz",)):
        inner = name[:-3] or "content"
        member(inner, gzip.decompress(data)[:lim.max_zip_total_mb * 1024 * 1024]); return docs, "gzip", warns
    if data[:2] == b"\x1f\x8b" and (low.endswith((".tar.gz", ".tgz"))) or data[257:262] == b"ustar":
        with tarfile.open(fileobj=io.BytesIO(data)) as t:
            for i, m in enumerate(t.getmembers()):
                if i >= lim.max_zip_members: warns.append("too many files in archive: rest skipped"); break
                if not m.isfile() or m.size > lim.max_file_mb * 1024 * 1024: continue
                total += m.size
                if total > lim.max_zip_total_mb * 1024 * 1024: warns.append("archive too large: rest skipped"); break
                member(m.name, t.extractfile(m).read())
        return docs, "tar", warns
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for i, info in enumerate(z.infolist()):
            if info.is_dir(): continue
            if i >= lim.max_zip_members: warns.append("too many files in archive: rest skipped"); break
            total += info.file_size
            if total > lim.max_zip_total_mb * 1024 * 1024 or info.file_size > lim.max_file_mb * 1024 * 1024:
                warns.append(f"{info.filename}: too large, skipped"); continue
            if info.flag_bits & 0x1: warns.append(f"{info.filename}: password-protected, skipped"); continue
            try: member(info.filename.replace("\\", "/"), z.read(info))
            except Exception as e: warns.append(f"{info.filename}: {e}")
    return docs, "zip", warns


def read_bytes(name, data, limits=None, depth=0):
    """Read in-memory data (used for archive members and e-mail attachments). Never raises."""
    lim = limits or Limits(); t0 = time.time()
    res = ReadResult(path=name, size=len(data))
    try:
        if len(data) > lim.max_file_mb * 1024 * 1024:
            res.status, res.error = "skipped", f"file is larger than {lim.max_file_mb} MB"; return res
        kind = sniff(data, name)
        if kind == "zip-sniff":
            try: kind = _zip_kind(zipfile.ZipFile(io.BytesIO(data)))
            except zipfile.BadZipFile: kind = "binary"
        res.kind = kind; ocr = get_ocr()
        if kind == "text": docs, m, w = F.read_text(data, name, lim)
        elif kind == "subtitle": docs, m, w = F.read_subtitle(data, name, lim)
        elif kind == "csv": docs, m, w = F.read_csv(data, name, lim)
        elif kind == "json": docs, m, w = F.read_json(data, name, lim)
        elif kind == "html": docs, m, w = F.read_html(data, name, lim)
        elif kind == "pdf": docs, m, w = F.read_pdf(data, name, lim, ocr)
        elif kind == "docx": docs, m, w = F.read_docx(data, name, lim)
        elif kind == "xlsx": docs, m, w = F.read_xlsx(data, name, lim)
        elif kind == "pptx": docs, m, w = F.read_pptx(data, name, lim)
        elif kind == "odf": docs, m, w = F.read_odf(data, name, lim)
        elif kind == "epub": docs, m, w = F.read_epub(data, name, lim)
        elif kind == "rtf": docs, m, w = F.read_rtf(data, name, lim)
        elif kind == "email": docs, m, w = F.read_eml(data, name, lim, depth, lambda n, b, d: read_bytes(n, b, lim, d))
        elif kind == "archive": docs, m, w = _read_archive(data, name, lim, depth)
        elif kind == "image":
            if ocr.available:
                text, w = ocr.ocr_bytes(data, lim); docs, m = [Doc("", clean_text(text))], "ocr"
            else: docs, m, w = [Doc("", "")], "none", ["image: OCR is not available, only the file name is searchable"]
        elif kind == "legacy":
            conv = F.office_convert(data, name, lim)
            if conv:
                inner = read_bytes(conv[1], conv[0], lim, depth + 1); docs, m, w = inner.docs, "libreoffice->" + inner.method, inner.warnings
            else:
                txt = F.printable_runs(data); docs, m = [Doc("", clean_text(txt))], "strings"
                w = ["old Office file read without LibreOffice: text may be partial (open and save it as .docx/.xlsx for best results)"]
        else:  # binary / unknown
            txt = F.printable_runs(data); docs, m = [Doc("", clean_text(txt))], "strings"
            ext = name.lower().rsplit(".", 1)[-1] if "." in name else ""
            w = [f"the file is named .{ext} but is not a valid {EXT_KIND[ext]} file (damaged?): readable text fragments only"] if EXT_KIND.get(ext) in ("pdf", "docx", "xlsx", "pptx", "odf", "epub", "rtf", "image") else ["unknown binary format: readable text fragments only"]
        for d in docs:
            ws = []; d.text = cap(safe_str(d.text), lim, ws); d.title, d.name = safe_str(d.title), safe_str(d.name); d.warnings += ws
        res.docs, res.method, res.warnings = docs, m, [safe_str(x) for x in w]
        res.status = "ok" if res.chars >= 1 else "empty"
        if res.status == "empty" and not res.warnings: res.warnings.append("no text found in this file")
    except Exception as e:
        res.status, res.error = "error", safe_str(f"{type(e).__name__}: {e}")
    res.seconds = round(time.time() - t0, 3)
    return res


def read_file(path, limits=None):
    """Read one file from disk. Never raises: look at .status ('ok' | 'empty' | 'error' | 'skipped')."""
    lim = limits or Limits()
    try:
        size = os.path.getsize(path)
        if size > lim.max_file_mb * 1024 * 1024:
            return ReadResult(path=path, status="skipped", size=size, error=f"file is larger than {lim.max_file_mb} MB")
        with open(path, "rb") as f: data = f.read()
    except OSError as e:
        return ReadResult(path=path, status="error", error=f"cannot open: {e}")
    r = read_bytes(os.path.basename(path), data, lim); r.path = path
    base = os.path.splitext(os.path.basename(path))[0]
    for d in r.docs:
        if not d.title: d.title = base if not d.name else os.path.splitext(os.path.basename(d.name))[0]
    return r
