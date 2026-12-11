"""Part 1 / core: result types, limits, text cleaning, encoding detection, format sniffing.

Design rules
  * Pure standard library for the common formats (so the .exe stays small and works offline).
  * Optional helpers (pypdf, pytesseract, Pillow, pypdfium2, chardet) are used only when installed.
  * Reading NEVER raises: every problem becomes a ReadResult with status/error, so one bad file
    can never stop an indexing run (the admin page lists these problems and can retry them).
"""
import re, unicodedata
from dataclasses import dataclass, field


@dataclass
class Limits:
    max_file_mb: int = 200          # bigger files are skipped (status "skipped")
    max_chars: int = 5_000_000      # text is cut after this many characters (a warning is added)
    max_zip_members: int = 2000     # archive bomb protection
    max_zip_total_mb: int = 500
    max_depth: int = 3              # archives inside archives
    ocr_max_pages: int = 60         # scanned PDFs: pages to OCR
    office_timeout: int = 90        # seconds for LibreOffice conversion of legacy files
    ocr_timeout: int = 120          # seconds per image / page


@dataclass
class Doc:
    title: str
    text: str
    name: str = ""                                   # inner name for archive members / attachments
    meta: dict = field(default_factory=dict)         # author, pages, sheets ...
    warnings: list = field(default_factory=list)

    def __post_init__(self):
        self.title, self.name = safe_str(self.title), safe_str(self.name); self.text = safe_str(self.text)


@dataclass
class ReadResult:
    path: str
    kind: str = "unknown"            # pdf, docx, xlsx, text, image, archive ...
    status: str = "ok"               # ok | empty | error | skipped
    method: str = ""                 # how the text was obtained (e.g. "pdftotext", "ocr", "strings")
    docs: list = field(default_factory=list)
    error: str = ""
    warnings: list = field(default_factory=list)
    size: int = 0
    seconds: float = 0.0

    @property
    def chars(self): return sum(len(d.text) for d in self.docs)


# ------------------------------------------------------------------ surrogate-safe strings
def safe_str(s):
    """Make a string encodable as UTF-8. Lone UTF-16 surrogates (half an emoji, e.g. '\\ud83d') come from PDF/Office extractors,
    odd file names and text cut in the middle of an emoji. A valid pair is joined back into the emoji; a lone half becomes U+FFFD."""
    if not isinstance(s, str): return s
    try: s.encode("utf-8"); return s
    except UnicodeEncodeError: pass
    try: return s.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    except Exception: return s.encode("utf-8", "replace").decode("utf-8")


# ------------------------------------------------------------------ text cleaning
_AR_DIGITS = {**{0x0660 + i: ord("0") + i for i in range(10)}, **{0x06F0 + i: ord("0") + i for i in range(10)}}
_DROP = dict.fromkeys(list(range(0x200B, 0x2010)) + list(range(0x202A, 0x202F)) + list(range(0x2060, 0x206A))
                      + [0xFEFF, 0x00AD, 0x061C, 0xFFFC, 0xFFFD, 0x0000], None)
_CTRL = re.compile(r"[\x01-\x08\x0b\x0c\x0e-\x1f\x7f]")
_PRES = re.compile("[\uFB00-\uFB06\uFB50-\uFDFF\uFE70-\uFEFF]")   # Latin ligatures + Arabic presentation forms
_AR_LET = re.compile(r"[\u0621-\u064A]")


def clean_text(s):
    """Normalise extracted text: Arabic presentation forms -> base letters, Arabic-Indic digits -> 0-9,
    bidi/zero-width marks and control characters removed, whitespace tidied."""
    if not s: return ""
    s = safe_str(s)
    s = s.replace("\r\n", "\n").replace("\r", "\n").replace("\u2028", "\n").replace("\u2029", "\n").replace("\xa0", " ")
    s = _PRES.sub(lambda m: unicodedata.normalize("NFKC", m.group()), s)
    s = _CTRL.sub(" ", s.translate(_DROP).translate(_AR_DIGITS))
    s = re.sub(r"[ \t\f\v]+", " ", s)
    s = re.sub(r" ?\n ?", "\n", s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


_COMMON_AR = ("في", "من", "على", "الى", "إلى", "عن", "ان", "أن", "هذا", "التي", "الذي", "مع", "كان", "عند")


def fix_visual_arabic(text):
    """Some PDFs store Arabic in visual (reversed) order, so extraction gives 'ني' instead of 'في'.
    If common Arabic words appear mostly reversed, every Arabic line is reversed back
    (Latin words / numbers inside the line keep their direction). Heuristic, returns (text, changed)."""
    words = re.findall(r"[\u0621-\u064A]+", text)
    if len(words) < 8: return text, False
    fwd = sum(1 for w in words if w in _COMMON_AR)
    rev = sum(1 for w in words if w[::-1] in _COMMON_AR)
    if rev < 4 or rev < 2 * max(fwd, 1): return text, False
    def line(l):
        if not _AR_LET.search(l): return l
        l = l[::-1]
        return re.sub(r"[A-Za-z0-9][A-Za-z0-9.,:/\-]*[A-Za-z0-9]|[A-Za-z0-9]", lambda m: m.group()[::-1], l)
    return "\n".join(line(l) for l in text.split("\n")), True


def cap(text, limits, warnings):
    if len(text) > limits.max_chars:
        warnings.append(f"text cut at {limits.max_chars:,} characters")
        return text[:limits.max_chars]
    return text


# ------------------------------------------------------------------ encodings
def _ar_ratio(s):
    letters = sum(1 for c in s if c.isalpha())
    return (len(_AR_LET.findall(s)) / letters) if letters else 0.0


def _printable_ratio(t):
    return sum(1 for c in t if c.isprintable() or c in "\n\r\t") / len(t) if t else 0.0


def _guess_utf16(sample):
    """UTF-16 without BOM: Latin text has NUL in every second byte, Arabic has 0x06 in every second byte.
    Accepted only when the decoded text really looks like text (random binary also contains many NULs)."""
    if len(sample) < 8: return None
    even, odd = sample[0::2], sample[1::2]
    for enc, hi in (("utf-16-le", odd), ("utf-16-be", even)):
        if (hi.count(0) + hi.count(6) + hi.count(4)) > len(hi) * 0.6:
            t = sample[:len(sample) // 2 * 2].decode(enc, "replace")
            if _printable_ratio(t) > 0.95: return enc
    return None


def decode_bytes(b):
    """bytes -> (text, encoding). Handles BOMs, UTF-16 without BOM, UTF-8, Windows-1256 (old Arabic files),
    Windows-1252; chardet is used as a tie-breaker when installed."""
    if b.startswith(b"\xef\xbb\xbf"): return b[3:].decode("utf-8", "replace"), "utf-8-sig"
    if b.startswith((b"\xff\xfe", b"\xfe\xff")): return b.decode("utf-16", "replace"), "utf-16"
    enc16 = _guess_utf16(b[:4096])
    if enc16: return b.decode(enc16, "replace"), enc16
    try: return b.decode("utf-8"), "utf-8"
    except UnicodeDecodeError: pass
    guess = None
    try:
        import chardet
        g = chardet.detect(b[:200000]); guess = (g.get("encoding") or "").lower() if g.get("confidence", 0) > .6 else None
    except Exception: pass
    if guess and guess not in ("ascii", "utf-8"):
        try: return b.decode(guess), guess
        except (LookupError, UnicodeDecodeError): pass
    t1256 = b.decode("cp1256", "replace")
    if _ar_ratio(t1256) > 0.3: return t1256, "cp1256"
    try: return b.decode("cp1252"), "cp1252"
    except UnicodeDecodeError: return b.decode("latin-1"), "latin-1"


def looks_like_text(b, n=8192):
    """True when the start of the data is mostly printable text (any common encoding)."""
    s = b[:n]
    if not s: return True
    if s.startswith((b"\xef\xbb\xbf", b"\xff\xfe", b"\xfe\xff")): return True
    if _guess_utf16(s): return True
    bad = sum(1 for c in s if c < 9 or (13 < c < 32))
    return bad / len(s) < 0.02


# ------------------------------------------------------------------ format sniffing
EXT_KIND = {}
def _reg(kind, exts):
    for e in exts.split(): EXT_KIND[e] = kind
_reg("text", "txt text md markdown log ini cfg conf yaml yml toml tex rst py js ts java c cpp h cs go rb php sql sh bat ps1 css vcf ics nfo asc")
_reg("subtitle", "srt vtt ass ssa sub")
_reg("csv", "csv tsv")
_reg("json", "json jsonl ndjson ipynb")
_reg("html", "html htm xhtml xml svg mht")
_reg("pdf", "pdf")
_reg("docx", "docx docm dotx dotm")
_reg("xlsx", "xlsx xlsm xltx xltm")
_reg("pptx", "pptx pptm potx ppsx")
_reg("odf", "odt ods odp odg")
_reg("epub", "epub")
_reg("rtf", "rtf")
_reg("legacy", "doc xls ppt wps msg pub vsd")
_reg("image", "png jpg jpeg gif bmp tif tiff webp jfif")
_reg("email", "eml")
_reg("archive", "zip tar tgz gz")


def _is_bmp(d):
    """'BM' alone is not enough ('BM25 ranking...' is text): check the BMP header fields too."""
    return len(d) > 30 and d[:2] == b"BM" and d[6:10] == b"\x00\x00\x00\x00" and d[14] in (12, 40, 52, 56, 64, 108, 124) and d[15:18] == b"\x00\x00\x00"


def sniff(data, name=""):
    """Decide the real format from the content (extensions are often wrong). Returns a kind string."""
    ext = name.lower().rsplit(".", 1)[-1] if "." in name else ""
    h = data[:16]
    if h.startswith(b"%PDF"): return "pdf"
    if h.startswith(b"{\\rtf"): return "rtf"
    if h.startswith(b"\x89PNG") or h.startswith(b"\xff\xd8\xff") or h[:4] in (b"GIF8", b"II*\x00", b"MM\x00*") or _is_bmp(data) \
            or (h[:4] == b"RIFF" and data[8:12] == b"WEBP"): return "image"
    if h.startswith(b"\xd0\xcf\x11\xe0"): return "legacy"
    if h.startswith(b"\x1f\x8b"): return "archive"
    if h.startswith(b"PK\x03\x04") or h.startswith(b"PK\x05\x06"):
        return "zip-sniff"           # resolved by the zip reader from the member names
    if len(data) > 262 and data[257:262] == b"ustar": return "archive"
    k = EXT_KIND.get(ext)
    if k in ("pdf", "docx", "xlsx", "pptx", "odf", "epub", "rtf", "legacy", "image") and not looks_like_text(data):
        return "binary"              # extension lies and the data is not text
    if k: return k
    return "text" if looks_like_text(data) else "binary"
