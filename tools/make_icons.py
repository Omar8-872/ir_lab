"""Developer tool (needs Pillow): draws the UI icon set and writes ../icons_data.py (PNG, base64). The app itself needs NO image files and no Pillow.
Run:  python tools/make_icons.py      Preview sheet: python tools/make_icons.py --sheet sheet.png
Icons are 24x24 line icons (stroke 1.8, round caps) drawn 8x larger and shrunk (anti-aliased); sizes 16 / 24 / 32 px for 100% / 150% / 200% screens."""
import base64, io, os, sys
from PIL import Image, ImageDraw

COLORS = {"sub": "#5a6577", "ink": "#0f172a", "white": "#ffffff", "accent": "#2563eb", "gold": "#f5a524", "navy": "#0b1a38", "ok": "#15803d", "warn": "#b45309", "mute": "#94a3b8", "bad": "#b91c1c", "soft": "#bcd0fb", "teal": "#0f9d8a", "violet": "#7c3aed", "orange": "#ea580c", "rose": "#e11d48", "sky": "#0ea5e9"}
SIZES = (16, 24, 32)
K = 16   # supersampling

def P(*pts): return [(x * K, y * K) for x, y in pts]

def draw(name, d, col, w):
    L = lambda pts, **k: d.line(P(*pts), fill=col, width=w, joint="curve", **k)
    def cap(x, y): d.ellipse([(x - .9) * K, (y - .9) * K, (x + .9) * K, (y + .9) * K], fill=col)
    def ring(cx, cy, r): d.ellipse([(cx - r) * K, (cy - r) * K, (cx + r) * K, (cy + r) * K], outline=col, width=w)
    def poly(pts, close=True):
        pts = list(pts) + ([pts[0]] if close else []); L(pts)
        for p in pts: cap(*p)
    def rrect(x0, y0, x1, y1, r): d.rounded_rectangle([x0 * K, y0 * K, x1 * K, y1 * K], radius=r * K, outline=col, width=w)
    if name == "search": ring(10.5, 10.5, 6.5); L([(15.5, 15.5), (20.5, 20.5)]); cap(20.5, 20.5)
    elif name == "x": L([(6, 6), (18, 18)]); L([(18, 6), (6, 18)]); [cap(*p) for p in ((6, 6), (18, 18), (18, 6), (6, 18))]
    elif name == "folder": poly([(3, 7), (3, 18.5), (4.5, 20), (19.5, 20), (21, 18.5), (21, 9.5), (19.5, 8), (11.5, 8), (9.5, 5.5), (4.5, 5.5), (3, 7)], False)
    elif name == "download": L([(12, 4), (12, 15)]); L([(7, 10.5), (12, 15.5), (17, 10.5)]); L([(4.5, 19.5), (19.5, 19.5)]); [cap(*p) for p in ((12, 4), (7, 10.5), (17, 10.5), (4.5, 19.5), (19.5, 19.5))]
    elif name == "help": ring(12, 12, 9); L([(9.5, 9.5), (9.8, 8.3), (10.8, 7.5), (12, 7.3), (13.2, 7.5), (14.2, 8.3), (14.5, 9.5), (14.2, 10.6), (13.3, 11.3), (12.4, 11.9), (12, 13), (12, 13.6)]); cap(12, 16.7)
    elif name == "copy": rrect(8.5, 8.5, 20, 20, 2.2); L([(15.5, 8.5), (15.5, 6), (14, 4.5), (6, 4.5), (4.5, 6), (4.5, 14), (6, 15.5), (8.5, 15.5)])
    elif name == "check": poly([(5, 12.5), (10, 17.5), (19.5, 7)], False)
    elif name == "arrow_right": L([(4.5, 12), (19.5, 12)]); poly([(13.5, 6), (19.5, 12), (13.5, 18)], False); cap(4.5, 12)
    elif name == "arrow_left": L([(19.5, 12), (4.5, 12)]); poly([(10.5, 6), (4.5, 12), (10.5, 18)], False); cap(19.5, 12)
    elif name == "chevron_down": poly([(6, 9.5), (12, 15.5), (18, 9.5)], False)
    elif name == "sliders":
        for y, kx in ((6.5, 15), (12, 8), (17.5, 13)): L([(4, y), (20, y)]); d.ellipse([(kx - 2.3) * K, (y - 2.3) * K, (kx + 2.3) * K, (y + 2.3) * K], fill=(255, 255, 255, 255), outline=col, width=w)
    elif name == "bolt": poly([(13.5, 3), (5.5, 13.5), (11.5, 13.5), (10.5, 21), (18.5, 10.5), (12.5, 10.5)])
    elif name == "chart": L([(4, 4), (4, 20), (20, 20)]); [L([(x, 17), (x, y)]) for x, y in ((8.5, 12), (13, 8), (17.5, 14))]; [cap(*p) for p in ((4, 4), (20, 20), (8.5, 12), (13, 8), (17.5, 14))]
    elif name == "file": poly([(6, 3.5), (14, 3.5), (19, 8.5), (19, 20.5), (6, 20.5)]); L([(14, 3.5), (14, 8.5), (19, 8.5)]); L([(9, 13), (16, 13)]); L([(9, 16.5), (16, 16.5)])
    elif name == "bulb": ring(12, 10, 6); L([(9.5, 17), (14.5, 17)]); L([(10, 20), (14, 20)]); L([(9.8, 15.2), (9.8, 17)]); L([(14.2, 15.2), (14.2, 17)]); [cap(*p) for p in ((9.5, 17), (14.5, 17), (10, 20), (14, 20))]
    elif name == "alert": poly([(12, 3.8), (21, 19.5), (3, 19.5)]); L([(12, 10), (12, 14.5)]); cap(12, 14.5); cap(12, 17.3)
    elif name == "star": poly([(12, 3.5), (14.7, 9), (20.7, 9.8), (16.3, 14), (17.4, 20), (12, 17.1), (6.6, 20), (7.7, 14), (3.3, 9.8), (9.3, 9)])
    elif name == "history": ring(12, 12, 8.5); L([(12, 7), (12, 12), (15.5, 14)]); cap(12, 7); cap(15.5, 14)
    elif name == "sparkle": poly([(12, 3), (13.8, 9.2), (20, 11), (13.8, 12.8), (12, 19), (10.2, 12.8), (4, 11), (10.2, 9.2)])
    elif name == "dot": d.ellipse([7 * K, 7 * K, 17 * K, 17 * K], fill=col)
    elif name == "user": ring(12, 8, 4); L([(4.5, 20), (5.2, 17.2), (7.4, 15), (12, 14), (16.6, 15), (18.8, 17.2), (19.5, 20)]); cap(4.5, 20); cap(19.5, 20)
    elif name == "users": ring(9, 8.5, 3.5); L([(2.5, 19.5), (3.2, 16.8), (5.3, 14.8), (9, 14), (12.7, 14.8), (14.8, 16.8), (15.5, 19.5)]); cap(2.5, 19.5); cap(15.5, 19.5); L([(15, 5.2), (17.2, 5.6), (18.6, 7.5), (18.2, 9.8), (16, 11.3)]); L([(17.5, 14.2), (20, 15.6), (21.3, 18), (21.5, 19.5)]); [cap(*p) for p in ((15, 5.2), (16, 11.3), (17.5, 14.2), (21.5, 19.5))]
    elif name == "lock": rrect(5, 10.5, 19, 20.5, 2); L([(8, 10.5), (8, 7.5), (9.1, 5), (12, 3.8), (14.9, 5), (16, 7.5), (16, 10.5)]); cap(12, 15.5)
    elif name == "logout": L([(10, 4), (6, 4), (4, 6), (4, 18), (6, 20), (10, 20)]); L([(10, 12), (20, 12)]); poly([(16, 8), (20, 12), (16, 16)], False); [cap(*p) for p in ((10, 4), (10, 20), (10, 12))]
    elif name == "shield": poly([(12, 3), (19.5, 6), (19.5, 11.5), (17.8, 16.2), (12, 21), (6.2, 16.2), (4.5, 11.5), (4.5, 6)]); poly([(8.8, 12), (11, 14.2), (15.5, 9.6)], False)
    elif name == "key": ring(8, 16, 4); L([(10.9, 13.1), (20, 4)]); L([(17, 7), (19.5, 9.5)]); L([(14.3, 9.7), (16.3, 11.7)]); [cap(*p) for p in ((20, 4), (19.5, 9.5), (16.3, 11.7))]
    elif name == "plus": L([(12, 5), (12, 19)]); L([(5, 12), (19, 12)]); [cap(*p) for p in ((12, 5), (12, 19), (5, 12), (19, 12))]
    elif name == "refresh": d.arc([4 * K, 4 * K, 20 * K, 20 * K], start=35, end=320, fill=col, width=w); poly([(19.2, 3.4), (18.4, 7.4), (14.4, 6.8)], False)
    elif name == "eye": L([(2.5, 12), (5, 8.6), (8.5, 6.4), (12, 5.7), (15.5, 6.4), (19, 8.6), (21.5, 12), (19, 15.4), (15.5, 17.6), (12, 18.3), (8.5, 17.6), (5, 15.4), (2.5, 12)]); ring(12, 12, 3)
    elif name == "trash": L([(4, 6.5), (20, 6.5)]); poly([(6, 6.5), (7, 20), (17, 20), (18, 6.5)], False); L([(9.5, 6.5), (9.5, 4), (14.5, 4), (14.5, 6.5)]); L([(10, 10.5), (10, 16)]); L([(14, 10.5), (14, 16)]); [cap(*p) for p in ((4, 6.5), (20, 6.5), (10, 10.5), (10, 16), (14, 10.5), (14, 16))]
    elif name == "globe": ring(12, 12, 9); L([(3, 12), (21, 12)]); d.ellipse([7.6 * K, 3 * K, 16.4 * K, 21 * K], outline=col, width=w); L([(4.6, 7.5), (19.4, 7.5)]); L([(4.6, 16.5), (19.4, 16.5)])
    elif name == "gear":
        import math
        ring(12, 12, 3.2); ring(12, 12, 7)
        for k in range(8):
            a = k * math.pi / 4; L([(12 + 7 * math.cos(a), 12 + 7 * math.sin(a)), (12 + 9.8 * math.cos(a), 12 + 9.8 * math.sin(a))]); cap(12 + 9.8 * math.cos(a), 12 + 9.8 * math.sin(a))
    elif name == "pulse": L([(2.5, 12), (7.5, 12), (10, 5.5), (14, 18.5), (16.5, 12), (21.5, 12)]); [cap(*p) for p in ((2.5, 12), (21.5, 12), (10, 5.5), (14, 18.5))]
    elif name == "database":
        d.ellipse([5 * K, 3.5 * K, 19 * K, 8.5 * K], outline=col, width=w); L([(5, 6), (5, 18)]); L([(19, 6), (19, 18)])
        d.arc([5 * K, 6.5 * K, 19 * K, 11.5 * K], start=0, end=180, fill=col, width=w); d.arc([5 * K, 11 * K, 19 * K, 16 * K], start=0, end=180, fill=col, width=w); d.arc([5 * K, 15.5 * K, 19 * K, 20.5 * K], start=0, end=180, fill=col, width=w)
    elif name == "info": ring(12, 12, 9); L([(12, 11), (12, 16.5)]); cap(12, 11); cap(12, 16.5); cap(12, 7.7)
    elif name == "filter": poly([(4, 5), (20, 5), (14, 12.5), (14, 19), (10, 17), (10, 12.5)])
    elif name == "layers": poly([(12, 4), (21, 9), (12, 14), (3, 9)]); L([(3, 13), (12, 18), (21, 13)]); L([(3, 16.8), (12, 21.8), (21, 16.8)]); [cap(*p) for p in ((3, 13), (21, 13), (3, 16.8), (21, 16.8))]
    elif name == "book": poly([(12, 6.5), (7.5, 5), (3.5, 5.5), (3.5, 18.5), (7.5, 18), (12, 19.5)], False); poly([(12, 6.5), (16.5, 5), (20.5, 5.5), (20.5, 18.5), (16.5, 18), (12, 19.5)], False); L([(12, 6.5), (12, 19.5)])
    else: raise KeyError(name)

NAMES = ["search", "x", "folder", "download", "help", "copy", "check", "arrow_right", "arrow_left", "chevron_down", "sliders", "bolt", "chart", "file", "bulb", "alert", "star", "history", "sparkle", "dot", "user", "users", "lock", "logout", "shield", "key", "plus", "refresh", "eye", "trash", "globe", "gear", "pulse", "database", "info", "filter", "layers", "book"]

def render(name, color, size):
    base = 24 * K; im = Image.new("RGBA", (base, base), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    hexc = COLORS[color]; rgb = tuple(int(hexc[i:i + 2], 16) for i in (1, 3, 5)) + (255,)
    # white 'knob' fill inside sliders must follow the background; use transparent instead so it works on any surface
    draw(name, d, rgb, int(1.8 * K))
    return im.resize((size, size), Image.LANCZOS)

def sheet(path):
    cols = list(COLORS); W = 56; im = Image.new("RGBA", (W * len(NAMES) + 70, W * len(cols) + 8), "#e5e7eb")
    for r, c in enumerate(cols):
        bg = Image.new("RGBA", (W * len(NAMES), W), "#0f172a" if c == "white" else "#ffffff"); im.paste(bg, (70, 4 + r * W))
        for i, n in enumerate(NAMES): ic = render(n, c, 32); im.alpha_composite(ic, (70 + i * W + 12, 4 + r * W + 12)) if False else im.paste(ic, (70 + i * W + 12, 4 + r * W + 12), ic)
    im.save(path)

if __name__ == "__main__":
    if "--sheet" in sys.argv: sheet(sys.argv[sys.argv.index("--sheet") + 1]); sys.exit()
    used = {   # which colours each icon needs (keeps the file small)
        "search": ["sub", "accent", "teal", "violet", "orange", "rose", "sky", "white"], "x": ["sub", "mute", "white"], "folder": ["sub", "accent", "teal", "violet", "orange", "rose", "sky", "white"], "download": ["sub", "white"], "help": ["sub", "white"], "copy": ["sub", "white"], "check": ["ok", "sub", "white"],
        "arrow_right": ["sub", "white"], "arrow_left": ["sub", "white"], "chevron_down": ["sub"], "sliders": ["sub", "accent", "teal", "violet", "orange", "rose", "sky", "white"], "bolt": ["sub", "accent", "teal", "violet", "orange", "rose", "sky", "white"], "chart": ["sub", "accent", "teal", "violet", "orange", "rose", "sky", "white"],
        "file": ["sub", "accent", "teal", "violet", "orange", "rose", "sky", "white"], "bulb": ["gold", "warn"], "alert": ["warn", "bad", "white"], "star": ["gold"], "history": ["sub", "accent", "teal", "violet", "orange", "rose", "sky", "white"], "sparkle": ["accent", "white"], "dot": ["accent"],
        "user": ["sub", "white", "accent", "soft"], "users": ["sub", "accent", "teal", "violet", "orange", "rose", "sky", "white"], "lock": ["sub", "accent", "white", "warn"], "logout": ["sub"], "shield": ["ok", "sub", "accent", "teal", "violet", "orange", "rose", "sky", "white"],
        "key": ["sub", "accent", "white"], "plus": ["sub", "white"], "refresh": ["sub", "white"], "eye": ["sub", "mute"], "trash": ["sub", "bad", "white"], "globe": ["white", "sub", "soft"], "gear": ["sub", "white", "accent", "teal", "violet", "orange", "rose", "sky"], "pulse": ["sub", "white", "accent", "teal", "violet", "orange", "rose", "sky"], "database": ["sub", "white", "accent", "teal", "violet", "orange", "rose", "sky"], "info": ["sub", "white", "accent", "teal", "violet", "orange", "rose", "sky"], "filter": ["sub", "white", "accent", "teal", "violet", "orange", "rose", "sky"], "layers": ["sub", "white", "accent", "teal", "violet", "orange", "rose", "sky"], "book": ["sub", "white", "accent", "teal", "violet", "orange", "rose", "sky"]}
    out = {}
    for n in NAMES:
        for c in used[n]:
            for s in SIZES:
                b = io.BytesIO(); render(n, c, s).save(b, "PNG", optimize=True); out.setdefault(n, {}).setdefault(c, {})[s] = base64.b64encode(b.getvalue()).decode()
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(here, "icons_data.py"), "w", encoding="utf-8") as f:
        f.write('"""UI icons (PNG, base64). Generated by tools/make_icons.py - do not edit by hand. ICONS[name][colour][size_px]"""\nICONS = {\n')
        for n, cs in out.items(): f.write(f"    {n!r}: {cs!r},\n")
        f.write("}\n")
    print("icons:", len(NAMES), "files:", sum(len(v) for c in out.values() for v in c.values()), "bytes:", os.path.getsize(os.path.join(here, "icons_data.py")))
