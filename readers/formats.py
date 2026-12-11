"""Part 1 / formats: one function per file family. Each returns (docs, method, warnings) or raises.
Office / OpenDocument / EPUB are parsed with zipfile + xml (no third-party library needed)."""
import logging
logging.getLogger("pypdf").setLevel(logging.CRITICAL)
import csv, io, json, re, zipfile, shutil, subprocess, tempfile, os, email, email.policy
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from .core import Doc, Limits, decode_bytes, clean_text, cap, looks_like_text, fix_visual_arabic

NS_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
NS_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
NS_S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
NS_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def _zread(z, name, limit=300 * 1024 * 1024):
    info = z.getinfo(name)
    if info.file_size > limit: raise ValueError(f"{name} is too large inside the file")
    return z.read(name)


def _xml(z, name):
    return ET.fromstring(_zread(z, name))


def _core_title(z):
    for n in ("docProps/core.xml",):
        if n in z.namelist():
            try:
                for e in _xml(z, n).iter():
                    if e.tag.endswith("}title") and (e.text or "").strip(): return e.text.strip()
            except ET.ParseError: pass
    return ""


def _natkey(s): return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)]


# ------------------------------------------------------------------ plain text family
def split_title(text):
    """Project convention: a short first line followed by more text is the title."""
    first, _, rest = text.partition("\n")
    first = first.strip().lstrip("#").strip()
    if rest.strip() and 0 < len(first) <= 100 and not first.endswith((".", "،", ",", ";")): return first, rest.strip()
    return "", text


def read_text(data, name, lim):
    t, enc = decode_bytes(data)
    text = clean_text(t); title, body = split_title(text)
    return [Doc(title, body, meta={"encoding": enc})], f"text/{enc}", []


def read_subtitle(data, name, lim):
    t, enc = decode_bytes(data)
    t = re.sub(r"^\d+\s*$", "", t, flags=re.M)
    t = re.sub(r"\d\d:\d\d:\d\d[,.]\d+\s*-->\s*\d\d:\d\d:\d\d[,.]\d+.*", "", t)
    t = re.sub(r"^WEBVTT.*$|<[^>]+>|\{\\[^}]*\}", "", t, flags=re.M)
    return [Doc("", clean_text(t))], "subtitle", []


def read_csv(data, name, lim):
    t, enc = decode_bytes(data)
    try: dialect = csv.Sniffer().sniff(t[:20000], delimiters=",;\t|")
    except csv.Error: dialect = csv.excel_tab if name.lower().endswith("tsv") else csv.excel
    csv.field_size_limit(10_000_000)
    lines = [" | ".join(c.strip() for c in row if c.strip()) for row in csv.reader(io.StringIO(t), dialect)]
    return [Doc("", clean_text("\n".join(l for l in lines if l)))], "csv", []


def _flat(o, prefix="", out=None):
    out = [] if out is None else out
    if isinstance(o, dict):
        for k, v in o.items(): _flat(v, str(k), out)
    elif isinstance(o, list):
        for v in o: _flat(v, prefix, out)
    elif o is not None and str(o).strip():
        out.append(f"{prefix}: {o}" if prefix else str(o))
    return out


def read_json(data, name, lim):
    t, enc = decode_bytes(data)
    n = name.lower()
    try:
        if n.endswith((".jsonl", ".ndjson")):
            objs = [json.loads(l) for l in t.splitlines() if l.strip()]
            return [Doc("", clean_text("\n".join(_flat(objs))))], "jsonl", []
        o = json.loads(t)
        if n.endswith(".ipynb") and isinstance(o, dict):
            parts = []
            for c in o.get("cells", []):
                parts.append("".join(c.get("source", [])))
                for out in c.get("outputs", []):
                    parts.append("".join(out.get("text", [])) if "text" in out else "")
            return [Doc("", clean_text("\n\n".join(p for p in parts if p.strip())))], "ipynb", []
        return [Doc("", clean_text("\n".join(_flat(o))))], "json", []
    except json.JSONDecodeError:
        return [Doc("", clean_text(t))], "json-as-text", ["invalid JSON, read as plain text"]


# ------------------------------------------------------------------ HTML / XML
class _Html(HTMLParser):
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "table", "ul", "ol", "blockquote", "pre", "hr", "dt", "dd"}
    SKIP = {"script", "style", "noscript", "template", "head"}
    def __init__(s): super().__init__(convert_charrefs=True); s.out, s.skip, s.title, s.in_title = [], 0, "", False
    def handle_starttag(s, tag, a):
        if tag == "title": s.in_title = True
        if tag in s.SKIP: s.skip += 1
        if tag in s.BLOCK: s.out.append("\n")
        if tag in ("td", "th"): s.out.append(" | ")
    def handle_endtag(s, tag):
        if tag == "title": s.in_title = False
        if tag in s.SKIP and s.skip: s.skip -= 1
        if tag in s.BLOCK: s.out.append("\n")
    def handle_data(s, d):
        if s.in_title: s.title += d
        elif not s.skip: s.out.append(d)


def html_to_text(raw):
    p = _Html()
    try: p.feed(raw); p.close()
    except Exception: pass
    return clean_text("".join(p.out)), clean_text(p.title)


def read_html(data, name, lim):
    m = re.search(rb"charset=[\"']?([\w-]+)", data[:3000], re.I)
    t = None
    if m:
        try: t = data.decode(m.group(1).decode("ascii"))
        except (LookupError, UnicodeDecodeError): t = None
    if t is None: t, _ = decode_bytes(data)
    text, title = html_to_text(t)
    return [Doc(title, text)], "html", []


# ------------------------------------------------------------------ DOCX / XLSX / PPTX
def _w_paragraphs(root):
    out = []
    for p in root.iter(NS_W + "p"):
        parts = []
        for e in p.iter():
            if e.tag == NS_W + "t" and e.text: parts.append(e.text)
            elif e.tag == NS_W + "tab": parts.append("\t")
            elif e.tag in (NS_W + "br", NS_W + "cr"): parts.append("\n")
        out.append("".join(parts))
    return out


def read_docx(data, name, lim):
    z = zipfile.ZipFile(io.BytesIO(data)); names = z.namelist(); warns = []
    if "word/document.xml" not in names: raise ValueError("not a Word document (word/document.xml missing)")
    body = _w_paragraphs(_xml(z, "word/document.xml"))
    extra = []
    for n in sorted(names, key=_natkey):
        if re.match(r"word/(header|footer|footnotes|endnotes|comments)\d*\.xml$", n):
            try: extra += [p for p in _w_paragraphs(_xml(z, n)) if p.strip()]
            except ET.ParseError: warns.append(f"could not read {n}")
    text = clean_text("\n".join(body) + ("\n\n" + "\n".join(extra) if extra else ""))
    return [Doc(_core_title(z), text)], "docx/xml", warns


def _sheet_rows(z, path, shared):
    rows = []
    for _, el in ET.iterparse(io.BytesIO(_zread(z, path)), events=("end",)):
        if el.tag == NS_S + "row":
            cells = []
            for c in el.findall(NS_S + "c"):
                t = c.get("t"); v = c.find(NS_S + "v")
                if t == "s" and v is not None and v.text and v.text.isdigit() and int(v.text) < len(shared): val = shared[int(v.text)]
                elif t == "inlineStr": val = "".join(x.text or "" for x in c.iter(NS_S + "t"))
                elif v is not None and v.text is not None: val = v.text
                else: continue
                if str(val).strip(): cells.append(str(val).strip())
            if cells: rows.append(" | ".join(cells))
            el.clear()
    return rows


def read_xlsx(data, name, lim):
    z = zipfile.ZipFile(io.BytesIO(data)); names = z.namelist(); warns = []
    if "xl/workbook.xml" not in names: raise ValueError("not an Excel workbook (xl/workbook.xml missing)")
    shared = []
    if "xl/sharedStrings.xml" in names:
        for _, el in ET.iterparse(io.BytesIO(_zread(z, "xl/sharedStrings.xml")), events=("end",)):
            if el.tag == NS_S + "si": shared.append("".join(x.text or "" for x in el.iter(NS_S + "t"))); el.clear()
    rels = {}
    if "xl/_rels/workbook.xml.rels" in names:
        for r in _xml(z, "xl/_rels/workbook.xml.rels"):
            tgt = r.get("Target", ""); rels[r.get("Id")] = tgt.lstrip("/") if tgt.startswith("/") else "xl/" + tgt
    parts = []
    for i, sh in enumerate(_xml(z, "xl/workbook.xml").iter(NS_S + "sheet"), 1):
        path = rels.get(sh.get(NS_R + "id")) or f"xl/worksheets/sheet{i}.xml"
        if path not in names: warns.append(f"sheet '{sh.get('name')}' not found"); continue
        rows = _sheet_rows(z, path, shared)
        if rows: parts.append(f"## {sh.get('name')}\n" + "\n".join(rows))
    return [Doc(_core_title(z), clean_text("\n\n".join(parts)), meta={"sheets": len(parts)})], "xlsx/xml", warns


def read_pptx(data, name, lim):
    z = zipfile.ZipFile(io.BytesIO(data)); names = z.namelist()
    slides = sorted((n for n in names if re.match(r"ppt/slides/slide\d+\.xml$", n)), key=_natkey)
    if not slides: raise ValueError("not a PowerPoint file (no slides)")
    parts = []
    def paras(root): return [t for t in ("".join(x.text or "" for x in p.iter(NS_A + "t")) for p in root.iter(NS_A + "p")) if t.strip()]
    for i, n in enumerate(slides, 1):
        lines = paras(_xml(z, n)); notes = f"ppt/notesSlides/notesSlide{re.search(r'(\d+)', n.rsplit('/', 1)[1]).group(1)}.xml"
        if notes in names: lines += ["Notes: " + t for t in paras(_xml(z, notes))]
        if lines: parts.append(f"## Slide {i}\n" + "\n".join(lines))
    return [Doc(_core_title(z), clean_text("\n\n".join(parts)), meta={"slides": len(slides)})], "pptx/xml", []


# ------------------------------------------------------------------ OpenDocument / EPUB / RTF
def read_odf(data, name, lim):
    z = zipfile.ZipFile(io.BytesIO(data))
    if "content.xml" not in z.namelist(): raise ValueError("not an OpenDocument file (content.xml missing)")
    root = _xml(z, "content.xml"); lines = []
    end = lambda e, *names: e.tag.endswith(tuple("}" + n for n in names))
    def txt(e):
        s = [e.text or ""]
        for c in e:
            s.append(" " if end(c, "s") else "\n" if end(c, "line-break") else "\t" if end(c, "tab") else txt(c))
            s.append(c.tail or "")
        return "".join(s)
    def walk(e):
        if end(e, "table-row"):
            cells = [" ".join(txt(p) for p in c.iter() if end(p, "p", "h")).strip() for c in e if end(c, "table-cell")]
            cells = [c for c in cells if c]
            if cells: lines.append(" | ".join(cells))
        elif end(e, "p", "h"): lines.append(txt(e))
        else:
            for c in e: walk(c)
    for b in root.iter():
        if end(b, "text", "spreadsheet", "presentation") and "office" in b.tag:
            for c in b: walk(c)
    title = ""
    if "meta.xml" in z.namelist():
        for e in _xml(z, "meta.xml").iter():
            if end(e, "title") and (e.text or "").strip(): title = e.text.strip()
    return [Doc(title, clean_text("\n".join(l for l in lines if l.strip())))], "odf/xml", []


def read_epub(data, name, lim):
    z = zipfile.ZipFile(io.BytesIO(data)); names = z.namelist(); title = ""; order = []
    try:
        opf_path = next(e.get("full-path") for e in _xml(z, "META-INF/container.xml").iter() if e.tag.endswith("rootfile"))
        opf = _xml(z, opf_path); base = opf_path.rsplit("/", 1)[0] + "/" if "/" in opf_path else ""
        manifest = {e.get("id"): e.get("href") for e in opf.iter() if e.tag.endswith("}item")}
        order = [base + manifest[e.get("idref")] for e in opf.iter() if e.tag.endswith("}itemref") and e.get("idref") in manifest]
        for e in opf.iter():
            if e.tag.endswith("}title") and (e.text or "").strip(): title = e.text.strip(); break
    except Exception: pass
    order = [n for n in order if n in names] or sorted((n for n in names if n.lower().endswith((".xhtml", ".html", ".htm"))), key=_natkey)
    parts = [html_to_text(decode_bytes(_zread(z, n))[0])[0] for n in order]
    return [Doc(title, clean_text("\n\n".join(p for p in parts if p)), meta={"chapters": len(order)})], "epub/xml", []


_RTF_SKIP = {"fonttbl", "colortbl", "stylesheet", "info", "pict", "object", "header", "footer", "themedata", "colorschememapping", "latentstyles", "datastore", "xmlnstbl", "listtable", "listoverridetable", "rsidtbl", "generator", "fldinst"}


def rtf_to_text(raw, default_cp="cp1252"):
    """Small RTF reader: handles groups to skip, \\par, \\tab, \\'hh (code page) and \\uN unicode."""
    cp = default_cp; m = re.search(r"\\ansicpg(\d+)", raw)
    if m: cp = "cp" + m.group(1)
    out, i, n = [], 0, len(raw); stack, skip_depth, uc_skip = [], None, 1
    while i < n:
        c = raw[i]
        if c == "{": stack.append(uc_skip); i += 1; continue
        if c == "}":
            if skip_depth is not None and len(stack) <= skip_depth: skip_depth = None
            if stack: uc_skip = stack.pop()
            i += 1; continue
        if c == "\\":
            m = re.compile(r"\\([a-zA-Z]+)(-?\d+)? ?").match(raw, i)
            if m:
                w, arg = m.group(1), m.group(2); i = m.end()
                if skip_depth is None:
                    if w in _RTF_SKIP: skip_depth = len(stack)
                    elif w in ("par", "line", "row", "sect", "page"): out.append("\n")
                    elif w in ("tab", "cell"): out.append("\t" if w == "tab" else " | ")
                    elif w == "u" and arg is not None:
                        v = int(arg); out.append(chr(v + 65536 if v < 0 else v)); i += uc_skip if i + uc_skip <= n else 0
                    elif w == "uc" and arg is not None: uc_skip = int(arg)
                    elif w in ("emdash", "endash"): out.append("-")
                    elif w == "bullet": out.append("•")
                continue
            nx = raw[i + 1] if i + 1 < n else ""
            if nx == "'" and i + 3 < n + 0 and re.match(r"[0-9a-fA-F]{2}", raw[i + 2:i + 4]):
                if skip_depth is None:
                    try: out.append(bytes([int(raw[i + 2:i + 4], 16)]).decode(cp, "replace"))
                    except LookupError: out.append(bytes([int(raw[i + 2:i + 4], 16)]).decode("cp1252", "replace"))
                i += 4; continue
            if nx == "*" : skip_depth = skip_depth if skip_depth is not None else len(stack); i += 2; continue
            if nx in "\\{}" and skip_depth is None: out.append(nx)
            i += 2; continue
        if c in "\r\n": i += 1; continue
        if skip_depth is None: out.append(c)
        i += 1
    return "".join(out)


def read_rtf(data, name, lim):
    t, _ = decode_bytes(data)
    return [Doc("", clean_text(rtf_to_text(t)))], "rtf", []


# ------------------------------------------------------------------ e-mail
def read_eml(data, name, lim, depth=0, read_member=None):
    msg = email.message_from_bytes(data, policy=email.policy.default)
    head = [f"{h}: {msg[h]}" for h in ("Subject", "From", "To", "Cc", "Date") if msg[h]]
    body, atts = "", []
    for part in msg.walk():
        if part.is_multipart(): continue
        fn = part.get_filename()
        if fn: atts.append((fn, part.get_payload(decode=True) or b"")); continue
        if part.get_content_type() == "text/plain" and not body:
            try: body = part.get_content()
            except Exception: body = decode_bytes(part.get_payload(decode=True) or b"")[0]
        elif part.get_content_type() == "text/html" and not body:
            try: body = html_to_text(part.get_content())[0]
            except Exception: pass
    docs = [Doc(str(msg["Subject"] or ""), clean_text("\n".join(head) + "\n\n" + body), meta={"attachments": [a[0] for a in atts]})]
    if read_member and depth < 2:
        for fn, payload in atts:
            r = read_member(fn, payload, depth + 1)
            for d in r.docs: d.name = f"{fn}" + (f"::{d.name}" if d.name else ""); docs.append(d)
    return docs, "eml", []


# ------------------------------------------------------------------ PDF
def _pdf_text_cli(path):
    exe = shutil.which("pdftotext")
    if not exe: return None
    try:
        r = subprocess.run([exe, "-enc", "UTF-8", path, "-"], capture_output=True, timeout=120)
        return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None
    except Exception: return None


def _pdf_text_pypdf(path):
    try: from pypdf import PdfReader
    except ImportError: return None, 0, ""
    r = PdfReader(path)
    if r.is_encrypted:
        try: r.decrypt("")
        except Exception: raise ValueError("PDF is password-protected")
    pages = [(p.extract_text() or "") for p in r.pages]
    title = ""
    try: title = (r.metadata.title or "") if r.metadata else ""
    except Exception: pass
    return "\n\n".join(pages), len(pages), title


def pdf_pages_count(path):
    try:
        from pypdf import PdfReader
        return len(PdfReader(path).pages)
    except Exception: return 0


def read_pdf(data, name, lim, ocr=None):
    """Text layer first (pdftotext, then pypdf); pages without text are OCR'd when OCR is available."""
    tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
    try:
        tmp.write(data); tmp.close(); warns = []; method = ""; title = ""; text = None; pages = 0
        text = _pdf_text_cli(tmp.name)
        if text is not None: method = "pdftotext"
        try:
            t2, pages, title = _pdf_text_pypdf(tmp.name)
        except ValueError: raise
        except Exception as e:
            t2 = None
            if text is None: raise ValueError(f"PDF could not be parsed: {e}")
        if text is None or (t2 and len(re.sub(r"\s", "", t2)) > 1.5 * len(re.sub(r"\s", "", text)) + 50): text, method = t2, "pypdf"
        if text is None: raise ValueError("no PDF reader available (install pypdf or poppler)")
        pages = pages or pdf_pages_count(tmp.name) or max(1, text.count("\f"))
        chars = len(re.sub(r"\s", "", text))
        if ocr is not None and ocr.available and chars < 40 * max(pages, 1):
            o_text, o_warn = ocr.ocr_pdf(tmp.name, lim, pages)
            warns += o_warn
            if len(re.sub(r"\s", "", o_text)) > chars: text, method = o_text, "ocr"
        elif chars < 40 * max(pages, 1):
            warns.append("scanned PDF (no text layer) and OCR is not available: only the file name is searchable")
        text = clean_text(text); text, fixed = fix_visual_arabic(text)
        if fixed: warns.append("Arabic text order repaired (PDF stored it reversed)")
        return [Doc(clean_text(title), text, meta={"pages": pages})], method, warns
    finally:
        try: os.unlink(tmp.name)
        except OSError: pass


# ------------------------------------------------------------------ legacy Office (.doc .xls .ppt ...) and binaries
def office_convert(data, name, lim):
    """Convert a legacy Office file with LibreOffice if it is installed -> (bytes, new_name) or None."""
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if not exe: return None
    ext = name.lower().rsplit(".", 1)[-1] if "." in name else ""
    target = {"doc": "docx", "wps": "docx", "xls": "xlsx", "ppt": "pptx", "pub": "pdf"}.get(ext)
    if not target: return None
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "in." + ext); open(src, "wb").write(data)
        try:
            subprocess.run([exe, "--headless", "-env:UserInstallation=file://" + d + "/profile", "--convert-to", target, "--outdir", d, src],
                           capture_output=True, timeout=lim.office_timeout)
        except Exception: return None
        out = os.path.join(d, "in." + target)
        return (open(out, "rb").read(), "in." + target) if os.path.exists(out) else None


def printable_runs(data, min_len=6):
    """Last resort for unknown binaries / legacy files: readable text runs (ASCII, UTF-16LE incl. Arabic, cp1256)."""
    runs = []
    for m in re.finditer(rb"(?:[\x20-\x7e\t]\x00){%d,}" % min_len, data):
        runs.append(m.group().decode("utf-16-le", "ignore"))
    for m in re.finditer(rb"(?:(?:[\x20-\x7e]|[\xc0-\xfe]){%d,})" % (min_len + 2), data):
        s = m.group().decode("cp1256", "ignore")
        if len(re.findall(r"[A-Za-z\u0621-\u064A]", s)) > len(s) * 0.5 and re.search(r"[A-Za-z\u0621-\u064A]{3}", s): runs.append(s)
    for m in re.finditer(rb"(?:[\x00-\xff]\x06|[\x20\x2e]\x00){%d,}" % (min_len + 2), data):   # UTF-16LE Arabic block
        s = m.group().decode("utf-16-le", "ignore")
        if len(_ar := re.findall(r"[\u0621-\u064A]", s)) >= 4: runs.append(s)
    seen, out = set(), []
    for r in runs:
        r = r.strip()
        if r and r not in seen: seen.add(r); out.append(r)
    return "\n".join(out)
