"""Part 1 / OCR: optional. Works when Tesseract is installed (Arabic needs the 'ara' language pack).
Search order for tesseract: PATH, folder 'tesseract' next to the program, default Windows install folders."""
import os, shutil, subprocess, sys, tempfile, io, glob

_WIN = [r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"]


def _find_tesseract():
    here = os.path.dirname(os.path.abspath(sys.argv[0] if sys.argv and sys.argv[0] else __file__))
    cands = [shutil.which("tesseract"), os.path.join(here, "tesseract", "tesseract.exe"), os.path.join(here, "tesseract", "tesseract")] + _WIN
    return next((c for c in cands if c and os.path.exists(c)), None)


class OCR:
    def __init__(self):
        self.exe = _find_tesseract(); self.langs = []; self.error = ""
        try:
            import pytesseract
            from PIL import Image  # noqa: F401
            self._pt, self._Image = pytesseract, Image
        except ImportError as e:
            self._pt = None; self.error = f"missing Python package: {e.name}"
        if self.exe and self._pt:
            self._pt.pytesseract.tesseract_cmd = self.exe
            try:
                out = subprocess.run([self.exe, "--list-langs"], capture_output=True, timeout=20).stdout.decode("utf-8", "replace")
                self.langs = [l.strip() for l in out.splitlines()[1:] if l.strip() and l.strip() != "osd"]
            except Exception as e: self.error = str(e)
        elif not self.exe: self.error = self.error or "Tesseract is not installed"

    @property
    def available(self): return bool(self.exe and self._pt and self.langs)
    @property
    def arabic(self): return "ara" in self.langs

    def lang(self):
        l = [x for x in ("ara", "eng") if x in self.langs]
        return "+".join(l) or (self.langs[0] if self.langs else "eng")

    def warnings(self):
        return [] if self.arabic or not self.available else ["Arabic OCR pack ('ara') is not installed: Arabic text in scans may be missed"]

    def ocr_image(self, img):
        w, h = img.size
        if max(w, h) < 1500:                       # small scans OCR much better when enlarged
            k = 1500 / max(w, h); img = img.resize((int(w * k), int(h * k)))
        if img.mode not in ("L", "RGB"): img = img.convert("RGB")
        return self._pt.image_to_string(img, lang=self.lang(), config="--psm 3", timeout=getattr(self, "timeout", 120))

    def ocr_bytes(self, data, lim):
        self.timeout = lim.ocr_timeout
        img = self._Image.open(io.BytesIO(data)); img.load()
        frames, texts = getattr(img, "n_frames", 1), []
        for i in range(min(frames, lim.ocr_max_pages)):
            try: img.seek(i)
            except EOFError: break
            texts.append(self.ocr_image(img.copy()))
        return "\n\n".join(texts), self.warnings()

    def _render_pdf(self, path, n, tmpdir):
        try:
            import pypdfium2 as pdfium
            pdf = pdfium.PdfDocument(path)
            for i in range(min(len(pdf), n)): yield pdf[i].render(scale=2.5).to_pil()
            return
        except ImportError: pass
        exe = shutil.which("pdftoppm")
        if not exe: raise RuntimeError("no way to render PDF pages (install pypdfium2 or poppler)")
        subprocess.run([exe, "-r", "200", "-l", str(n), "-png", path, os.path.join(tmpdir, "p")], capture_output=True, timeout=300)
        for f in sorted(glob.glob(os.path.join(tmpdir, "p*.png"))): yield self._Image.open(f)

    def ocr_pdf(self, path, lim, pages):
        self.timeout = lim.ocr_timeout; warns = list(self.warnings()); texts = []
        if pages > lim.ocr_max_pages: warns.append(f"OCR only on the first {lim.ocr_max_pages} of {pages} pages")
        with tempfile.TemporaryDirectory() as d:
            try:
                for im in self._render_pdf(path, lim.ocr_max_pages, d): texts.append(self.ocr_image(im))
            except Exception as e: warns.append(f"OCR stopped: {e}")
        return "\n\n".join(texts), warns
