"""Try the universal reader:  python read_any.py <file or folder>"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from readers import read_file, capabilities
from readers.scan import scan_folder

if len(sys.argv) < 2:
    c = capabilities(); print("OCR:", "yes" if c["ocr"] else "no", "| Arabic OCR:", "yes" if c["ocr_arabic"] else "no", "| LibreOffice:", c["libreoffice"], "| pdftotext:", c["pdftotext"]); sys.exit(0)
p = sys.argv[1]
if os.path.isdir(p):
    rep = scan_folder(p); print(rep.summary())
    for r in rep.problems[:20]: print(" !", r.path, r.status, r.error or "; ".join(r.warnings))
else:
    r = read_file(p); print(r.kind, r.status, r.method, f"{r.chars} chars", r.error or "", r.warnings)
    for d in r.docs[:3]: print("-", d.name or "(main)", "|", d.title, "|", d.text[:300].replace("\n", " "))
