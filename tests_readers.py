"""Part 1 tests: universal reader. Run: python tests_readers.py
Fixtures are generated on the fly (real files made with python-docx / openpyxl / python-pptx when installed,
hand-built ones otherwise), so nothing binary is stored in the repo."""
import os, sys, io, json, gzip, tarfile, zipfile, tempfile, random, shutil, traceback, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import readers
from readers import read_file, read_bytes, Limits
from readers.core import clean_text, fix_visual_arabic, decode_bytes, sniff
from readers.scan import scan_folder

T = tempfile.mkdtemp(prefix="irtest_"); P = F = 0; SKIPPED = []
AR = "العقد الإيجاري بين المالك والمستأجر ينتهي بتاريخ ١٥ مارس ٢٠٢٦"          # real Arabic with Arabic-Indic digits
AR2 = "فسخ العقد قبل انتهاء المدة يوجب التعويض"

def w(name, data, mode="wb"):
    p = os.path.join(T, name); os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, mode if isinstance(data, bytes) else "w", **({} if isinstance(data, bytes) else {"encoding": "utf-8"})) as f: f.write(data)
    return p

def check(name, cond, info=""):
    global P, F
    if cond: P += 1; print("PASS", name)
    else: F += 1; print("FAIL", name, info)

def skip(name, why): SKIPPED.append((name, why)); print("SKIP", name, "-", why)

def txt(path): r = read_file(path); return r, " ".join(d.text + " " + d.title for d in r.docs)

def have(m):
    try: __import__(m); return True
    except Exception: return False

# ---------------------------------------------------------------- cleaning / encodings
check("clean: Arabic-Indic digits -> ASCII", clean_text("رقم ١٢٣ و ۴۵۶") == "رقم 123 و 456")
check("clean: presentation forms -> base letters", "لا" in clean_text("\uFEFB") and "\uFEFB" not in clean_text("\uFEFB"))
check("clean: zero-width/bidi/control removed", clean_text("a\u200bb\u202ac\x00d\x07e") == "ab c d e".replace(" ", "") or clean_text("a\u200bb\u202ac\x00d\x07e").replace(" ", "") == "abcde")
check("clean: whitespace tidy", clean_text("a   b\r\n\r\n\r\n\r\nc") == "a b\n\nc")
for enc in ("utf-8", "utf-8-sig", "utf-16", "cp1256"):
    t, e = decode_bytes((AR2 if enc != "utf-8-sig" else AR2).encode(enc)); check(f"decode {enc}", AR2 in t, e)
t, e = decode_bytes("café résumé naïve".encode("cp1252")); check("decode cp1252", "café" in t, e)
t, e = decode_bytes(AR2.encode("utf-16-le")); check("decode utf-16 without BOM", AR2 in t, e)

# ---------------------------------------------------------------- plain text family
r = read_file(w("a/plain.txt", "Contract basics\nThe tenant must pay rent monthly.\nSecond line."))
check("txt: first line is the title", r.docs[0].title == "Contract basics" and r.docs[0].text.startswith("The tenant"))
r = read_file(w("a/one.txt", "A single sentence document without title."))
check("txt: one-line file keeps full text, title = file name", r.docs[0].title == "one" and "single sentence" in r.docs[0].text)
r, t = txt(w("a/ar1256.txt", AR2.encode("cp1256"))); check("txt: Windows-1256 Arabic file", AR2 in t)
r, t = txt(w("a/md.md", "# Notes\n\nSome **bold** text")); check("md read", "Some **bold** text" in t)
r, t = txt(w("a/code.py", "def hello():\n    return 'مرحبا'\n")); check("code file read", "hello" in t and "مرحبا" in t)
r, t = txt(w("a/s.srt", "1\n00:00:01,000 --> 00:00:03,000\nHello there\n\n2\n00:00:04,000 --> 00:00:05,000\nمرحبا بك\n"))
check("srt: timestamps removed", "Hello there" in t and "-->" not in t and "مرحبا بك" in t)
r, t = txt(w("a/e.csv", "اسم;مبلغ\nأحمد;١٠٠\nمحمود;200\n")); check("csv: ; delimiter + Arabic", "أحمد | 100" in t, t)
r, t = txt(w("a/e.tsv", "a\tb\nx\ty\n")); check("tsv", "x | y" in t)
r, t = txt(w("a/j.json", json.dumps({"client": "شركة النور", "items": [{"n": "pen"}, {"n": "ink"}]}, ensure_ascii=False)))
check("json flattened", "شركة النور" in t and "n: ink" in t)
r, t = txt(w("a/j.jsonl", '{"q":"alpha"}\n{"q":"beta"}\n')); check("jsonl", "alpha" in t and "beta" in t)
r, t = txt(w("a/bad.json", "{not valid json")); check("invalid json -> plain text + warning", "not valid json" in t and r.warnings)
nb = {"cells": [{"cell_type": "markdown", "source": ["# Title\n", "intro"]}, {"cell_type": "code", "source": ["print(1)"], "outputs": [{"text": ["output-xyz"]}]}]}
r, t = txt(w("a/n.ipynb", json.dumps(nb))); check("ipynb cells + outputs", "intro" in t and "output-xyz" in t)
html = '<html><head><meta charset="windows-1256"><title>صفحة</title><style>.x{}</style><script>var secret=1</script></head><body><h1>Head</h1><p>Para one</p><table><tr><td>c1</td><td>c2</td></tr></table></body></html>'
r, t = txt(w("a/p.html", html.replace("صفحة", "page").encode("cp1256"))); check("html: script/style dropped, table kept", "Para one" in t and "secret" not in t and "c1 | c2" in t and r.docs[0].title == "page")
r, t = txt(w("a/ar.html", f"<html><head><meta charset='utf-8'><title>{AR2}</title></head><body><p>{AR}</p></body></html>".encode())); check("html: Arabic utf-8", AR2 in t and "15 مارس 2026" in t)

# ---------------------------------------------------------------- Office (OOXML)
if have("docx"):
    import docx
    d = docx.Document(); d.add_heading("Lease agreement", 1); d.add_paragraph(AR)
    tb = d.add_table(rows=2, cols=2); tb.cell(0, 0).text = "Rent"; tb.cell(0, 1).text = "5000"; tb.cell(1, 0).text = "الإيجار"; tb.cell(1, 1).text = "٦٠٠٠"
    d.sections[0].header.paragraphs[0].text = "HEADER-TEXT"; d.sections[0].footer.paragraphs[0].text = "FOOTER-TEXT"; d.core_properties.title = "Lease doc title"
    p = os.path.join(T, "o/lease.docx"); os.makedirs(os.path.dirname(p), exist_ok=True); d.save(p)
    r, t = txt(p)
    check("docx: paragraphs + Arabic digits", "Lease agreement" in t and "15 مارس 2026" in t)
    check("docx: table cells", "5000" in t and "الإيجار" in t and "6000" in t)
    check("docx: header/footer", "HEADER-TEXT" in t and "FOOTER-TEXT" in t)
    check("docx: title from properties", r.docs[0].title == "Lease doc title")
else: skip("docx (python-docx fixtures)", "python-docx not installed")
mini = io.BytesIO()
with zipfile.ZipFile(mini, "w") as z:
    z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Hand made</w:t></w:r><w:r><w:tab/><w:t>docx</w:t></w:r></w:p></w:body></w:document>')
r, t = txt(w("o/mini.docx", mini.getvalue())); check("docx: hand-built minimal file (no library needed)", "Hand made" in t and "docx" in t)
if have("openpyxl"):
    import openpyxl
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Clients"; ws.append(["الاسم", "المبلغ"]); ws.append(["شركة الأمل", 1500]); ws.append([None, None]); ws.append(["Acme", 99.5])
    ws2 = wb.create_sheet("Notes"); ws2["A1"] = "second sheet text"; ws2["B2"] = "=1+1"
    p = os.path.join(T, "o/book.xlsx"); wb.save(p); r, t = txt(p)
    check("xlsx: sheets, Arabic, numbers", "## Clients" in t and "شركة الأمل | 1500" in t and "Acme | 99.5" in t and "second sheet text" in t)
    check("xlsx: empty rows skipped", "\n\n\n" not in r.docs[0].text)
else: skip("xlsx", "openpyxl not installed")
if have("pptx"):
    import pptx
    pr = pptx.Presentation(); s = pr.slides.add_slide(pr.slide_layouts[1]); s.shapes.title.text = "Quarterly plan"; s.placeholders[1].text = "الهدف: زيادة المبيعات"
    s.notes_slide.notes_text_frame.text = "speaker note here"
    p = os.path.join(T, "o/deck.pptx"); pr.save(p); r, t = txt(p)
    check("pptx: slide text + Arabic + notes", "Quarterly plan" in t and "زيادة المبيعات" in t and "speaker note here" in t and "## Slide 1" in t)
else: skip("pptx", "python-pptx not installed")

# ---------------------------------------------------------------- OpenDocument / EPUB / RTF
def odf(mime, body_tag, inner):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("mimetype", mime)
        z.writestr("content.xml", '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"><office:body><office:%s>%s</office:%s></office:body></office:document-content>' % (body_tag, inner, body_tag))
        z.writestr("meta.xml", '<office:document-meta xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" xmlns:dc="http://purl.org/dc/elements/1.1/"><office:meta><dc:title>ODF title</dc:title></office:meta></office:document-meta>')
    return b.getvalue()
r, t = txt(w("o/a.odt", odf("application/vnd.oasis.opendocument.text", "text", f"<text:h>Heading</text:h><text:p>Line one <text:s/>spaced</text:p><text:p>{AR2}</text:p>")))
check("odt: paragraphs + Arabic + title", "Heading" in t and "Line one" in t and AR2 in t and r.docs[0].title == "ODF title")
r, t = txt(w("o/a.ods", odf("application/vnd.oasis.opendocument.spreadsheet", "spreadsheet", '<table:table><table:table-row><table:table-cell><text:p>k</text:p></table:table-cell><table:table-cell><text:p>v1</text:p></table:table-cell></table:table-row></table:table>')))
check("ods: rows", "k | v1" in t)
eb = io.BytesIO()
with zipfile.ZipFile(eb, "w") as z:
    z.writestr("mimetype", "application/epub+zip")
    z.writestr("META-INF/container.xml", '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/c.opf"/></rootfiles></container>')
    z.writestr("OEBPS/c.opf", '<package xmlns="http://www.idpf.org/2007/opf" xmlns:dc="http://purl.org/dc/elements/1.1/"><metadata><dc:title>Book title</dc:title></metadata><manifest><item id="b" href="2.xhtml"/><item id="a" href="1.xhtml"/></manifest><spine><itemref idref="a"/><itemref idref="b"/></spine></package>')
    z.writestr("OEBPS/1.xhtml", "<html><body><p>first chapter</p></body></html>"); z.writestr("OEBPS/2.xhtml", f"<html><body><p>{AR2}</p></body></html>")
r, t = txt(w("o/b.epub", eb.getvalue())); check("epub: spine order + title + Arabic", t.index("first chapter") < t.index("فسخ") and r.docs[0].title == "Book title")
rtf = r"{\rtf1\ansi\ansicpg1256{\fonttbl{\f0 Arial;}}{\colortbl;\red0\green0\blue0;}\pard Hello \b world\b0\par Second \'e3\'d1\'cd\'c8\'c7 line\par \u1605?\u1585?\u1581?\u1576?\u1575? uni{\*\generator Skip;}}"
r, t = txt(w("o/r.rtf", rtf)); check("rtf: text, cp1256 hex escapes, \\u unicode, skips font table/generator", "Hello world" in t and "مرحبا" in t and "Arial" not in t and "Skip" not in t and "uni" in t, t)

# ---------------------------------------------------------------- e-mail
import email.message
m = email.message.EmailMessage(); m["Subject"] = "عرض سعر"; m["From"] = "a@x.com"; m["To"] = "b@y.com"; m.set_content("Dear client, see the attached quote.")
m.add_attachment(b"Attachment content: invoice 77", maintype="text", subtype="plain", filename="inv.txt")
r = read_file(w("m/q.eml", m.as_bytes())); t = " ".join(d.text for d in r.docs)
check("eml: headers + body + attachment as extra doc", "Subject: عرض سعر" in t and "see the attached quote" in t and any("invoice 77" in d.text for d in r.docs) and len(r.docs) == 2)

# ---------------------------------------------------------------- archives
zb = io.BytesIO()
with zipfile.ZipFile(zb, "w") as z:
    z.writestr("one.txt", "Title one\nfirst file text"); z.writestr("sub/two.csv", "a,b\n1,2"); z.writestr("sub/bad.docx", b"this is not a docx")
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, "w") as z2: z2.writestr("deep.txt", "Deep\nnested archive text")
    z.writestr("nested.zip", inner.getvalue())
r = read_file(w("z/pack.zip", zb.getvalue())); t = " ".join(d.text for d in r.docs); names = [d.name for d in r.docs]
check("zip: members + nested zip read", "first file text" in t and "1 | 2" in t and "nested archive text" in t, names)
check("zip: names are 'inner::path' style", any(n.endswith("deep.txt") for n in names) and r.status == "ok")
check("zip: corrupt member does not stop the rest", "first file text" in t)
tb = io.BytesIO()
with tarfile.open(fileobj=tb, mode="w:gz") as tf:
    d_ = b"tar member text"; ti = tarfile.TarInfo("t.txt"); ti.size = len(d_); tf.addfile(ti, io.BytesIO(d_))
r, t = txt(w("z/p.tar.gz", tb.getvalue())); check("tar.gz members", "tar member text" in t)
r, t = txt(w("z/notes.txt.gz", gzip.compress(b"gzip inner text here"))); check("single .gz", "gzip inner text" in t)
bomb = io.BytesIO()
with zipfile.ZipFile(bomb, "w") as z:
    for i in range(30): z.writestr(f"f{i}.txt", "x" * 10)
r = read_bytes("bomb.zip", bomb.getvalue(), Limits(max_zip_members=5)); check("zip: too many members -> capped with warning", len(r.docs) == 5 and any("too many" in x for x in r.warnings))
deep = b"leaf\nbottom text"; nm = "leaf.txt"
for i in range(6):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z: z.writestr(nm, deep)
    deep, nm = b.getvalue(), f"l{i}.zip"
r = read_bytes("deep.zip", deep, Limits(max_depth=3)); check("zip: nesting limit stops recursion", r.status in ("ok", "empty") and any("nesting" in x for x in r.warnings), r.warnings)
enc = io.BytesIO()
with zipfile.ZipFile(enc, "w") as z: z.writestr("s.txt", "secret")
raw = bytearray(enc.getvalue())
i = raw.index(b"PK\x01\x02"); raw[i + 8] |= 1          # set the 'encrypted' flag in the central directory
r = read_bytes("enc.zip", bytes(raw)); check("zip: password-protected member skipped, no crash", r.status in ("ok", "empty", "error") and not any("secret" in d.text for d in r.docs))

# ---------------------------------------------------------------- PDF + images (OCR)
def make_text_pdf(path, lines):
    objs = []; content = "BT /F1 14 Tf 50 750 Td 18 TL " + " ".join("(%s) Tj T*" % l.replace("(", "\\(").replace(")", "\\)") for l in lines) + " ET"
    objs.append("<< /Type /Catalog /Pages 2 0 R >>"); objs.append("<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    objs.append("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>")
    objs.append("<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content)); objs.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out = b"%PDF-1.4\n"; offs = []
    for i, o in enumerate(objs, 1): offs.append(len(out)); out += ("%d 0 obj\n%s\nendobj\n" % (i, o)).encode()
    x = len(out); out += ("xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)).encode() + "".join("%010d 00000 n \n" % o for o in offs).encode()
    out += ("trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objs) + 1, x)).encode()
    open(path, "wb").write(out)
os.makedirs(os.path.join(T, "pdf"), exist_ok=True)
make_text_pdf(os.path.join(T, "pdf/eng.pdf"), ["Termination clause", "The landlord may terminate the lease with thirty days notice."])
r, t = txt(os.path.join(T, "pdf/eng.pdf")); check("pdf: text layer", "thirty days notice" in t and r.method in ("pdftotext", "pypdf"), (r.method, r.error, t[:80]))
check("pdf: corrupt file -> error status, no exception", read_file(w("pdf/broken.pdf", b"%PDF-1.4 garbage garbage")).status in ("error", "empty"))
ocr = readers.get_ocr()
if have("PIL"):
    from PIL import Image, ImageDraw, ImageFont
    def text_image(path, lines, size=(1400, 500)):
        im = Image.new("RGB", size, "white"); dr = ImageDraw.Draw(im)
        try: f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 56)
        except Exception: f = ImageFont.load_default()
        for i, l in enumerate(lines): dr.text((40, 40 + i * 90), l, fill="black", font=f)
        im.save(path); return path
    img = text_image(os.path.join(T, "pdf/scan.png"), ["Invoice number 4471", "Total amount due"])
    if ocr.available:
        r, t = txt(img); check("image: OCR (English)", "4471" in t and r.method == "ocr", t)
        if have("img2pdf"):
            import img2pdf
            open(os.path.join(T, "pdf/scanned.pdf"), "wb").write(img2pdf.convert(img))
            r, t = txt(os.path.join(T, "pdf/scanned.pdf")); check("pdf: scanned pages go through OCR", "4471" in t and r.method == "ocr", (r.method, r.warnings, t[:80]))
        else: skip("scanned pdf OCR", "img2pdf not installed")
        check("ocr: Arabic pack missing is reported", ocr.arabic or any("Arabic OCR pack" in x for x in read_file(img).warnings))
    else: skip("OCR tests", ocr.error)
    readers.set_ocr(None)
    r = read_file(img); check("image without OCR: no crash, 'name only' warning", r.status == "empty" and any("OCR is not available" in x for x in r.warnings))
    if have("img2pdf") and ocr.available:
        r = read_file(os.path.join(T, "pdf/scanned.pdf")); check("scanned pdf without OCR: warns, no crash", r.status in ("empty", "ok") and any("OCR is not available" in x for x in r.warnings), r.warnings)
    readers.set_ocr(ocr)
else: skip("image/pdf OCR", "Pillow not installed")

# Arabic PDF made by LibreOffice (real fonts, real shaping) -> tests presentation forms + visual order handling
if have("docx") and shutil.which("soffice"):
    d = docx.Document(); p_ = d.add_paragraph(AR2 + " " + AR); p_.alignment = 2
    d.add_paragraph("عقد الايجار في المدينة من المالك على المستأجر مع الاتفاق عن هذا الشرط الذي كان عند التوقيع")
    src = os.path.join(T, "pdf/arabic_src.docx"); d.save(src)
    try:
        subprocess.run(["soffice", "--headless", "-env:UserInstallation=file://" + T + "/lo", "--convert-to", "pdf", "--outdir", os.path.join(T, "pdf"), src], capture_output=True, timeout=120)
    except Exception: pass
    pp = os.path.join(T, "pdf/arabic_src.pdf")
    if os.path.exists(pp):
        r, t = txt(pp); words = set(t.split())
        ok = ("فسخ" in t and "العقد" in t) or ("خسف" in t)
        check("pdf: Arabic PDF is readable in the right order", "فسخ" in t and "العقد" in t and "خسف" not in t, t[:120])
    else: skip("Arabic PDF", "LibreOffice could not convert in this sandbox")
else: skip("Arabic PDF", "needs python-docx + LibreOffice")
rev = "\n".join(l[::-1] for l in ["هذا العقد مبرم بين الطرفين في القاهرة", "على أن يلتزم المستأجر بدفع الإيجار الى المالك", "وان كان عن عذر مع الاشعار الذي ارسل من الطرف"])
fixed, changed = fix_visual_arabic(rev); check("visual-order repair: reversed lines are fixed", changed and "هذا العقد مبرم" in fixed)
ok_text = "هذا العقد مبرم بين الطرفين في القاهرة\nعلى أن يلتزم المستأجر بدفع الإيجار الى المالك\nوان كان عن عذر مع الاشعار الذي ارسل من الطرف"
check("visual-order repair: correct text untouched", fix_visual_arabic(ok_text) == (ok_text, False))
import re as _re
def visual(line):   # how a PDF extractor emits a right-to-left line: reversed, but Latin/digit runs stay left-to-right
    return _re.sub(r"[A-Za-z0-9][A-Za-z0-9.,:/\-]*[A-Za-z0-9]|[A-Za-z0-9]", lambda m: m.group()[::-1], line[::-1])
logical = ["هذا العقد رقم ABC-123 في القاهرة", "على أن يلتزم من الى عن"] * 3
f2, c2 = fix_visual_arabic("\n".join(visual(l) for l in logical)); check("visual-order repair: Latin/digits inside line keep direction", c2 and f2.split("\n") == logical, f2[:60])

# ---------------------------------------------------------------- wrong extensions, binaries, broken files
r, t = txt(w("x/really_docx.txt", mini.getvalue())); check("sniff: .docx content named .txt is read as docx", "Hand made" in t and r.kind == "docx", r.kind)
r, t = txt(w("x/noext", "plain content with no extension at all")); check("file without extension", "no extension" in t)
r, t = txt(w("x/pdf_as.bin", open(os.path.join(T, "pdf/eng.pdf"), "rb").read())); check("sniff: pdf with .bin extension", "thirty days" in t)
r = read_file(w("x/empty.txt", b"")); check("empty file -> status empty, no crash", r.status == "empty")
r = read_file(w("x/blob.dat", bytes(random.Random(1).randrange(256) for _ in range(5000)))); check("random binary -> no crash", r.status in ("ok", "empty"))
blob = b"\x00\x01\x02" * 50 + "Quarterly budget مراجعة الميزانية".encode("utf-16-le") + b"\x00\xff" * 40
r = read_file(w("x/legacy.dat", blob)); check("binary: readable fragments are extracted", "Quarterly budget" in " ".join(d.text for d in r.docs) and r.method == "strings", r.method)
r = read_file(w("x/broken.docx", zipfile.ZipFile(io.BytesIO(mini.getvalue())).read("word/document.xml")[:60])); check("corrupt docx -> clean error", r.status in ("error", "empty") and r.docs == [] or r.status == "empty")
r = read_file(os.path.join(T, "does_not_exist.txt")); check("missing file -> error status", r.status == "error" and "cannot open" in r.error)
r = read_bytes("big.txt", b"x" * 3000, Limits(max_file_mb=0)); check("size limit -> skipped", r.status == "skipped")
r = read_bytes("long.txt", ("word " * 5000).encode(), Limits(max_chars=1000)); check("text cap -> cut with warning", len(r.docs[0].text) <= 1000 and r.docs[0].warnings)

# ---------------------------------------------------------------- folder scan + engine
src = os.path.join(T, "folder"); shutil.copytree(os.path.join(T, "o"), os.path.join(src, "Office")); shutil.copytree(os.path.join(T, "a"), os.path.join(src, "Text"))
shutil.copytree(os.path.join(T, "z"), os.path.join(src, "Zips")); w("folder/Text/Thumbs.db", b"junk"); w("folder/Text/~$lock.docx", b"junk"); w("folder/.git/config", "x"); w("folder/Text/dup/plain.txt", "Other plain\nanother body")
w("folder/Images/scan2.png", open(os.path.join(T, "pdf/scan.png"), "rb").read() if os.path.exists(os.path.join(T, "pdf/scan.png")) else b"\x89PNG\r\n\x1a\n")
rep = scan_folder(src, workers=3); s = rep.summary()
check("scan: skip rules (Thumbs.db, ~$ lock, .git)", not any("Thumbs" in d["path"] or "~$" in d["path"] or ".git" in d["path"] for d in rep.docs.values()))
check("scan: duplicate stems get path ids, unique stems keep stem", "Text/plain.txt" in rep.docs and "Text/dup/plain.txt" in rep.docs and "mini" in rep.docs, list(rep.docs)[:8])
check("scan: archive members become documents", any("::" in k for k in rep.docs))
check("scan: summary counts", s["files"] > 15 and s["docs"] >= s["files"] - 3 and "docx" in s["by_kind"])
check("scan: unreadable files stay findable by name", all(d["text"].strip() for d in rep.docs.values()))
import engine as E
ix = E.Index({k: {"title": v["title"], "text": v["text"]} for k, v in rep.docs.items()})
top = [d for d, _, _ in E.bm25(ix, "فسخ العقد")][:3]; check("engine: Arabic query finds the .odt/.docx content", any(rep.docs[d]["kind"] in ("odf", "docx", "text", "epub") for d in top), top)
top = [d for d, _, _ in E.bm25(ix, "شركة الأمل")][:1]; check("engine: query finds a cell inside an .xlsx", top and rep.docs[top[0]]["kind"] == "xlsx", top)
top = [d for d, _, _ in E.bm25(ix, "speaker note")][:1]; check("engine: query finds pptx speaker notes", top and rep.docs[top[0]]["kind"] == "pptx", top)
top = [d for d, _, _ in E.bm25(ix, "15 مارس 2026")][:3]; check("engine: Arabic-Indic date typed with ASCII digits matches", any(rep.docs[d]["kind"] == "docx" for d in top), top)

# the project's own 110-document collection must load identically through the new reader (old qrels.json stays valid)
here = os.path.dirname(os.path.abspath(__file__)); old = E.load_docs(os.path.join(here, "docs")); new = scan_folder(os.path.join(here, "docs")).docs
check("compat: same ids as the old loader (110 docs)", set(old) == set(new) and len(new) == 110)
check("compat: same titles and texts as the old loader", all(old[k]["title"] == new[k]["title"] and old[k]["text"] == new[k]["text"] for k in old), [k for k in old if old[k]["text"] != new[k]["text"]][:3])
qs = json.load(open(os.path.join(here, "qrels.json"), encoding="utf-8"))
m1 = E.benchmark(old, qs, 3); m2 = E.benchmark({k: {"title": v["title"], "text": v["text"]} for k, v in new.items()}, qs, 3)
check("compat: benchmark numbers identical with the new reader", m1 == m2)

# ---------------------------------------------------------------- fuzz: nothing may raise
rng = random.Random(7); bad = 0
seeds = [mini.getvalue(), zb.getvalue(), open(os.path.join(T, "pdf/eng.pdf"), "rb").read(), eb.getvalue(), rtf.encode(), m.as_bytes()]
for i in range(300):
    b = bytearray(rng.choice(seeds)) if i % 3 else bytearray(rng.randrange(256) for _ in range(rng.randrange(0, 600)))
    for _ in range(rng.randrange(0, 12)):
        if b: b[rng.randrange(len(b))] = rng.randrange(256)
    if i % 5 == 0: b = b[:rng.randrange(0, len(b) + 1)]
    name = rng.choice(["a.docx", "a.pdf", "a.zip", "a.xlsx", "a.epub", "a.rtf", "a.eml", "a.txt", "a.png", "a.doc", "a"])
    try: r = read_bytes(name, bytes(b))
    except Exception: bad += 1; traceback.print_exc()
check("fuzz: 300 corrupted files never raise", bad == 0)

print(f"\n{'ALL ' + str(P) + ' TESTS PASSED' if F == 0 else str(F) + ' FAILED, ' + str(P) + ' passed'}" + (f"  ({len(SKIPPED)} skipped)" if SKIPPED else ""))
shutil.rmtree(T, ignore_errors=True)
sys.exit(1 if F else 0)
