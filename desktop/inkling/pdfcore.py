"""PDF reading, typesetting and editing for Inkling, on permissive licences only.

pdfium (the PDF engine in Chrome, BSD/Apache) through pypdfium2 (Apache/BSD) reads text with its fonts and
positions, removes and inserts page objects, embeds fonts, adds comments and attaches files. fontTools
(MIT) measures and subsets fonts. The paragraph typesetter (line breaking, justification, bold/italic runs)
is Inkling's own. This replaced PyMuPDF, whose AGPL licence doesn't allow closed-source sale.

Coordinates are top-left based (y grows downwards), in points, like the rest of pdf_fix.py.
"""
from __future__ import annotations

import ctypes
import io
import math
import os
import re

import logging

import pypdfium2 as pdfium
import pypdfium2.raw as R

logging.getLogger("fontTools").setLevel(logging.ERROR)

MARK = re.compile(r"^\s*(\(?[0-9]{1,2}(\.[0-9]{1,2}){0,3}[.)]?|\(?[a-z]{1,4}\)|\(?[A-Z]\)|[A-Z]\.)\s*$")


# ------------------------------------------------------------------ geometry
class Rect:
    __slots__ = ("x0", "y0", "x1", "y1")

    def __init__(self, *a):
        if len(a) == 1:
            a = tuple(a[0])
        self.x0, self.y0, self.x1, self.y1 = (float(v) for v in a)

    @property
    def width(self):
        return self.x1 - self.x0

    @property
    def height(self):
        return self.y1 - self.y0

    def __or__(self, o):
        return Rect(min(self.x0, o.x0), min(self.y0, o.y0), max(self.x1, o.x1), max(self.y1, o.y1))

    def __iter__(self):
        return iter((self.x0, self.y0, self.x1, self.y1))

    def __repr__(self):
        return f"Rect({self.x0:.1f}, {self.y0:.1f}, {self.x1:.1f}, {self.y1:.1f})"


def _wide(text: str):
    buf = ctypes.create_string_buffer((text + "\0").encode("utf-16-le"))
    return buf, ctypes.cast(buf, R.FPDF_WIDESTRING)


def _key(handle) -> int:
    return ctypes.cast(handle, ctypes.c_void_p).value or 0


# ------------------------------------------------------------------ fonts
FONT_DIRS = [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
             os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts"),
             "/usr/share/fonts/truetype/liberation", "/usr/share/fonts/truetype/liberation2",
             "/usr/share/fonts/truetype/crosextra", "/usr/share/fonts/truetype/dejavu", "/Library/Fonts",
             "/System/Library/Fonts/Supplemental"]
# Metric-compatible stand-ins when a Windows font isn't there (Liberation = Times/Arial widths, Carlito = Calibri).
STAND_IN = {
    "times.ttf": "LiberationSerif-Regular.ttf", "timesbd.ttf": "LiberationSerif-Bold.ttf",
    "timesi.ttf": "LiberationSerif-Italic.ttf", "timesbi.ttf": "LiberationSerif-BoldItalic.ttf",
    "arial.ttf": "LiberationSans-Regular.ttf", "arialbd.ttf": "LiberationSans-Bold.ttf",
    "ariali.ttf": "LiberationSans-Italic.ttf", "arialbi.ttf": "LiberationSans-BoldItalic.ttf",
    "calibri.ttf": "Carlito-Regular.ttf", "calibrib.ttf": "Carlito-Bold.ttf",
    "calibrii.ttf": "Carlito-Italic.ttf", "calibriz.ttf": "Carlito-BoldItalic.ttf",
    "cambria.ttc": "Caladea-Regular.ttf", "cambriab.ttf": "Caladea-Bold.ttf",
    "cambriai.ttf": "Caladea-Italic.ttf", "cambriaz.ttf": "Caladea-BoldItalic.ttf",
}
MAC_FONTS = {
    "times.ttf": "Times New Roman.ttf", "timesbd.ttf": "Times New Roman Bold.ttf",
    "timesi.ttf": "Times New Roman Italic.ttf", "timesbi.ttf": "Times New Roman Bold Italic.ttf",
    "arialbd.ttf": "Arial Bold.ttf", "ariali.ttf": "Arial Italic.ttf", "arialbi.ttf": "Arial Bold Italic.ttf",
}
LAST_RESORT = ("DejaVuSerif.ttf", "DejaVuSerif-Bold.ttf", "DejaVuSerif-Italic.ttf", "DejaVuSerif-BoldItalic.ttf")
_dir_cache: dict = {}


def _listing(d):
    if d not in _dir_cache:
        try:
            _dir_cache[d] = {f.lower(): os.path.join(d, f) for f in os.listdir(d)}
        except OSError:
            _dir_cache[d] = {}
    return _dir_cache[d]


def find_font(name: str):
    for n in (name, MAC_FONTS.get(name.lower()), STAND_IN.get(name.lower())):
        if not n:
            continue
        for d in FONT_DIRS:
            p = _listing(d).get(n.lower())
            if p:
                return p
    return None


def font_exists(name: str) -> bool:
    return find_font(name) is not None


class Face:
    """One font file: widths for layout, and the subset embedded into the PDF."""
    _cache: dict = {}

    @classmethod
    def get(cls, filename: str, slot: int = 0):
        path = find_font(filename) or find_font(STAND_IN["times.ttf" if slot == 0 else ("timesbd.ttf", "timesi.ttf", "timesbi.ttf")[slot - 1]]) \
            or find_font(LAST_RESORT[slot]) or find_font(LAST_RESORT[0]) or find_font("DejaVuSans.ttf")
        if path is None:
            raise FileNotFoundError(f"No usable font for {filename}")
        if path not in cls._cache:
            cls._cache[path] = cls(path)
        return cls._cache[path]

    def __init__(self, path):
        from fontTools.ttLib import TTFont
        self.path = path
        self.tt = TTFont(path, fontNumber=0, lazy=True) if path.lower().endswith(".ttc") else TTFont(path, lazy=True)
        self.upm = self.tt["head"].unitsPerEm
        self.cmap = self.tt.getBestCmap() or {}
        self.hmtx = self.tt["hmtx"]
        hh = self.tt["hhea"]
        self.asc, self.desc = hh.ascent / self.upm, abs(hh.descent) / self.upm
        self._w: dict = {}
        self.space = self.width(" ")

    def width(self, ch: str) -> float:
        w = self._w.get(ch)
        if w is None:
            g = self.cmap.get(ord(ch)) or ".notdef"
            try:
                w = self.hmtx[g][0] / self.upm
            except KeyError:
                w = 0.5
            self._w[ch] = w
        return w

    def text_width(self, s: str) -> float:
        return sum(self.width(c) for c in s)

    def subset_bytes(self, chars) -> bytes:
        from fontTools import subset
        from fontTools.ttLib import TTFont
        font = TTFont(self.path, fontNumber=0) if self.path.lower().endswith(".ttc") else TTFont(self.path)
        opt = subset.Options()
        opt.layout_features, opt.hinting, opt.notdef_outline = [], False, True
        opt.name_IDs, opt.name_languages, opt.legacy_kern = ["*"], ["*"], False
        opt.drop_tables += ["DSIG", "GSUB", "GPOS", "GDEF", "kern"]
        s = subset.Subsetter(opt)
        s.populate(unicodes={ord(c) for c in chars} | {32})
        s.subset(font)
        # a unique subset tag ("KQZRWT+Arial"): a PDF may already hold another cut of the same font under the plain name,
        # and viewers (pdfium included) would otherwise mix the two up and draw the wrong letters
        import random
        tag = "".join(random.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(6))
        for rec in font["name"].names:
            if rec.nameID in (1, 3, 4, 6):
                name = rec.toUnicode()
                rec.string = tag + "+" + (name.replace(" ", "") if rec.nameID == 6 else name)
        out = io.BytesIO()
        font.save(out)
        return out.getvalue()


class FontSet:
    """Regular, bold, italic and bold italic, from a tuple of file names."""

    def __init__(self, files):
        self.files = tuple(files)
        self.faces = [Face.get(f, i) for i, f in enumerate(self.files)]

    def face(self, bold, italic):
        return self.faces[(1 if bold else 0) + (2 if italic else 0)]


# ------------------------------------------------------------------ typesetting
class Laid:
    """A paragraph laid out in a box: lines of positioned pieces."""

    def __init__(self, lines, height, scale, size):
        self.lines, self.height, self.scale, self.size = lines, height, scale, size


def _words(styled):
    """[(text, (bold, italic))] -> words, each a list of (text, style); spaces collapse."""
    words, cur = [], []
    for text, st in styled:
        for part in re.split(r"(\s+)", text):
            if not part:
                continue
            if part.isspace():
                if cur:
                    words.append(cur)
                    cur = []
            else:
                cur.append((part, st))
    if cur:
        words.append(cur)
    return words


def layout(styled, fonts: FontSet, width, size, lh, align, indent=0.0, first_base=None, scale=1.0):
    sz = size * scale
    reg = fonts.face(False, False)
    space = reg.space * sz
    words = []
    for w in _words(styled):
        wd = sum(fonts.face(*st).text_width(t) * sz for t, st in w)
        words.append((w, wd))
    lines, cur, cur_w = [], [], 0.0
    avail = lambda first: width - (indent if first else 0.0)  # noqa: E731
    for w, wd in words:
        need = cur_w + (space if cur else 0.0) + wd
        if cur and need > avail(not lines) + 0.01:
            lines.append((cur, cur_w))
            cur, cur_w = [(w, wd)], wd
        else:
            cur.append((w, wd))
            cur_w = need
    if cur:
        lines.append((cur, cur_w))
    pitch = lh * sz
    base0 = first_base if first_base is not None else (pitch - (reg.asc + reg.desc) * sz) / 2 + reg.asc * sz
    out = []
    for n, (ws, natural) in enumerate(lines):
        first, last = n == 0, n == len(lines) - 1
        x0 = indent if first else 0.0
        room = avail(first) - natural
        gap = space
        if align == "right":
            x0 += room
        elif align == "center":
            x0 += room / 2
        elif align == "justify" and not last and len(ws) > 1 and room > 0:
            gap = space + room / (len(ws) - 1)
        pieces, x = [], x0
        for w, wd in ws:
            for t, st in w:
                pieces.append((x, t, st))
                x += fonts.face(*st).text_width(t) * sz
            x += gap
        out.append((base0 + n * pitch, pieces))
    height = (base0 + (len(lines) - 1) * pitch + reg.desc * sz) if lines else 0.0
    return Laid(out, height, scale, sz)


def fit(styled, fonts, rect: Rect, size, lh, align, indent=0.0, first_base=None, scale_low=1.0):
    """Lay out in the box, shrinking down to scale_low if needed. Returns (spare height, Laid)."""
    scale = 1.0
    while True:
        laid = layout(styled, fonts, rect.width, size, lh, align, indent, first_base, scale)
        spare = rect.height - laid.height
        if spare >= 0 or scale <= scale_low + 1e-6:
            return spare, laid
        scale = max(scale_low, scale - 0.025)


# ------------------------------------------------------------------ documents
class Page:
    def __init__(self, doc: "Pdf", raw: pdfium.PdfPage):
        self.doc, self.raw = doc, raw
        l, b, r, t = raw.get_mediabox()
        self.left, self.top = l, t
        self.W, self.H = r - l, t - b
        self.rect = Rect(0, 0, self.W, self.H)
        self._dict = None
        self.dirty = False

    # -- coordinates
    def box(self, l, b, r, t) -> Rect:
        return Rect(l - self.left, self.top - t, r - self.left, self.top - b)

    def obj_rect(self, obj) -> Rect:
        l, b, r, t = (ctypes.c_float() for _ in range(4))
        R.FPDFPageObj_GetBounds(obj, l, b, r, t)
        return self.box(l.value, b.value, r.value, t.value)

    # -- reading
    def text(self) -> str:
        tp = self.raw.get_textpage()
        try:
            return tp.get_text_range()
        finally:
            tp.close()

    def get_dict(self):
        if self._dict is None:
            self._dict = _extract(self)
        return self._dict

    def drawings(self):
        out = []
        for o in self.raw.get_objects(filter=(R.FPDF_PAGEOBJ_PATH,), max_depth=8):
            r = self.obj_rect(o.raw)
            fm, st = ctypes.c_int(), ctypes.c_int()
            R.FPDFPath_GetDrawMode(o.raw, fm, st)
            fill = color = None
            if fm.value:
                c = [ctypes.c_uint() for _ in range(4)]
                R.FPDFPageObj_GetFillColor(o.raw, *c)
                fill = tuple(round(v.value / 255, 3) for v in c[:3])
            if st.value:
                c = [ctypes.c_uint() for _ in range(4)]
                R.FPDFPageObj_GetStrokeColor(o.raw, *c)
                color = tuple(round(v.value / 255, 3) for v in c[:3])
            out.append(dict(rect=r, fill=fill, color=color))
        return out

    def images(self):
        return [dict(bbox=tuple(self.obj_rect(o.raw))) for o in self.raw.get_objects(filter=(R.FPDF_PAGEOBJ_IMAGE,), max_depth=8)]

    def words(self):
        """(x0, y0, x1, y1, word, block, line) like other PDF tools give."""
        out = []
        for bi, b in enumerate(self.get_dict()["blocks"]):
            for li, l in enumerate(b.get("lines", [])):
                cur, box = "", None
                for s in l["spans"]:
                    for ch, cb, _ in s["chars"]:
                        if ch.isspace() or cb is None:
                            if cur:
                                out.append((*box, cur, bi, li))
                            cur, box = "", None
                        else:
                            cur += ch
                            box = cb if box is None else (min(box[0], cb[0]), min(box[1], cb[1]), max(box[2], cb[2]), max(box[3], cb[3]))
                if cur:
                    out.append((*box, cur, bi, li))
        return out

    # -- editing
    def top_objects(self):
        n = R.FPDFPage_CountObjects(self.raw.raw)
        return [R.FPDFPage_GetObject(self.raw.raw, i) for i in range(n)]

    def remove(self, obj) -> bool:
        if R.FPDFPage_RemoveObject(self.raw.raw, obj):
            R.FPDFPageObj_Destroy(obj)
            self.dirty = True
            return True
        return False

    def draw_text(self, x, baseline, text, fonts: FontSet, style, size, color):
        """One run of text at (x, baseline) in page coordinates."""
        font = self.doc.font_handle(fonts.face(*style))
        obj = R.FPDFPageObj_CreateTextObj(self.doc.raw.raw, font, ctypes.c_float(size))
        buf, ws = _wide(text)
        R.FPDFText_SetText(obj, ws)
        R.FPDFPageObj_Transform(obj, 1, 0, 0, 1, x + self.left, self.top - baseline)
        R.FPDFPageObj_SetFillColor(obj, (color >> 16) & 255, (color >> 8) & 255, color & 255, 255)
        R.FPDFPage_InsertObject(self.raw.raw, obj)
        self.dirty = True

    def draw_laid(self, laid: Laid, rect: Rect, fonts: FontSet, color):
        for base, pieces in laid.lines:
            for x, t, st in pieces:
                self.draw_text(rect.x0 + x, rect.y0 + base, t, fonts, st, laid.size, color)

    def _annot(self, subtype, rect: Rect, title, content, rgb):
        a = R.FPDFPage_CreateAnnot(self.raw.raw, subtype)
        if not a:
            return None
        fr = R.FS_RECTF(rect.x0 + self.left, self.top - rect.y0, rect.x1 + self.left, self.top - rect.y1)
        R.FPDFAnnot_SetRect(a, fr)
        R.FPDFAnnot_SetColor(a, R.FPDFANNOT_COLORTYPE_Color, int(rgb[0] * 255), int(rgb[1] * 255), int(rgb[2] * 255), 255)
        for k, v in (("T", title), ("Contents", content)):
            b, ws = _wide(v)
            R.FPDFAnnot_SetStringValue(a, k.encode(), ws)
        self.dirty = True
        return a

    def add_highlight(self, rects, rgb, title, content):
        u = rects[0]
        for r in rects[1:]:
            u = u | r
        a = self._annot(R.FPDF_ANNOT_HIGHLIGHT, u, title, content, rgb)
        if a:
            for r in rects:
                x0, x1 = r.x0 + self.left, r.x1 + self.left
                yt, yb = self.top - r.y0, self.top - r.y1
                q = R.FS_QUADPOINTSF(x0, yt, x1, yt, x0, yb, x1, yb)
                R.FPDFAnnot_AppendAttachmentPoints(a, q)
            R.FPDFPage_CloseAnnot(a)

    def add_note(self, x, y, title, content):
        a = self._annot(R.FPDF_ANNOT_TEXT, Rect(x, y, x + 18, y + 18), title, content, (1, 0.85, 0.2))
        if a:
            R.FPDFPage_CloseAnnot(a)


class Pdf:
    def __init__(self, src=None):
        self.raw = pdfium.PdfDocument(src) if src is not None else pdfium.PdfDocument.new()
        self.pages = [Page(self, self.raw[i]) for i in range(len(self.raw))]
        self._fonts: dict = {}  # Face path -> (handle, buffer)
        self._chars: dict = {}  # Face path -> characters to embed
        self._keep: list = []
        self.objects: dict = {}  # page-object key -> handle, for the text objects behind each character

    def __len__(self):
        return len(self.pages)

    def __getitem__(self, i):
        return self.pages[i]

    def __iter__(self):
        return iter(self.pages)

    @property
    def needs_pass(self):
        return False  # pdfium raises on open for an encrypted file without its password

    def text(self):
        return "\n".join(p.text() for p in self.pages)

    # -- fonts: declare the characters first, so each embedded font carries only what it needs
    def need_chars(self, fonts: FontSet, styled):
        for t, st in styled:
            self._chars.setdefault(fonts.face(*st).path, set()).update(t)

    def font_handle(self, face: Face):
        h = self._fonts.get(face.path)
        if h is None:
            chars = self._chars.get(face.path) or set(map(chr, range(32, 127)))
            data = face.subset_bytes(chars)
            buf = (ctypes.c_uint8 * len(data)).from_buffer_copy(data)
            handle = R.FPDFText_LoadFont(self.raw.raw, buf, len(data), R.FPDF_FONT_TRUETYPE, 1)
            if not handle:
                raise RuntimeError(f"pdfium could not load {os.path.basename(face.path)}")
            self._keep.append(buf)
            h = self._fonts[face.path] = handle
        return h

    # -- pages
    def new_page(self, index, W, H):
        raw = self.raw.new_page(W, H, index=index)
        p = Page(self, raw)
        p.dirty = True
        self.pages.insert(index, p)
        return p

    def place_page_part(self, target: Page, src: "Pdf", src_index, keep):
        """Copy objects of page src_index into target. keep(rect) -> vertical shift (points, down) or None to drop."""
        scratch = pdfium.PdfDocument.new()
        R.FPDF_ImportPages(scratch.raw, src.raw.raw, str(src_index + 1).encode(), 0)
        sp = Page(None, scratch[0])
        n = 0
        for obj in sp.top_objects():
            dy = keep(sp.obj_rect(obj))
            if dy is None:
                R.FPDFPage_RemoveObject(sp.raw.raw, obj)
                R.FPDFPageObj_Destroy(obj)
            else:
                n += 1
                if dy:
                    R.FPDFPageObj_Transform(obj, 1, 0, 0, 1, 0, -dy)
        if n:
            sp.raw.gen_content()
            x = R.FPDF_NewXObjectFromPage(self.raw.raw, scratch.raw, 0)
            form = R.FPDF_NewFormObjectFromXObject(x)
            R.FPDFPage_InsertObject(target.raw.raw, form)
            R.FPDF_CloseXObject(x)
            target.dirty = True
        scratch.close()

    def attach(self, name, data: bytes, desc=""):
        b, ws = _wide(name)
        att = R.FPDFDoc_AddAttachment(self.raw.raw, ws)
        if not att:
            return False
        buf = (ctypes.c_uint8 * len(data)).from_buffer_copy(data)
        ok = R.FPDFAttachment_SetFile(att, self.raw.raw, buf, len(data))
        if desc:
            b2, ws2 = _wide(desc)
            R.FPDFAttachment_SetStringValue(att, b"Desc", ws2)
        return bool(ok)

    def to_bytes(self) -> bytes:
        for p in self.pages:
            if p.dirty:
                p.raw.gen_content()
                p.dirty = False
        out = io.BytesIO()
        self.raw.save(out)
        return out.getvalue()

    def save(self, path):
        data = self.to_bytes()
        with open(path, "wb") as f:
            f.write(data)

    def close(self):
        for p in self.pages:
            p.raw.close()
        self.raw.close()


# ------------------------------------------------------------------ text extraction
_BOLD = re.compile(r"bold|black|heavy|semibold|demi", re.I)
_ITAL = re.compile(r"italic|oblique", re.I)
_SERIF = re.compile(r"times|roman|serif|georgia|cambria|garamond|bookman|caladea|palatino|century|minion", re.I)


def _style_flags(name, desc_flags, weight):
    """MuPDF-style span flags: 2 italic, 4 serif, 8 monospaced, 16 bold."""
    f = 0
    plain = name.split("+")[-1]
    if _ITAL.search(plain) or desc_flags & 64:
        f |= 2
    if (desc_flags & 2 or _SERIF.search(plain)) and not re.search(r"sans", plain, re.I):
        f |= 4
    if desc_flags & 1 or re.search(r"mono|courier|consol", plain, re.I):
        f |= 8
    if _BOLD.search(plain) or desc_flags & (1 << 18) or weight >= 600:
        f |= 16
    return f


def _extract(page: Page):
    """Blocks -> lines -> spans, each span with its characters, boxes and owning page objects."""
    tp = page.raw.get_textpage()
    raw = tp.raw
    n = R.FPDFText_CountChars(raw)
    namebuf = ctypes.create_string_buffer(256)
    fl = ctypes.c_int()
    rect = R.FS_RECTF()
    ox, oy = ctypes.c_double(), ctypes.c_double()
    rr, gg, bb, aa = (ctypes.c_uint() for _ in range(4))
    lines, cur = [], None
    objects = page.doc.objects if page.doc is not None and hasattr(page.doc, "objects") else {}
    finfo_cache: dict = {}

    def close_line():
        nonlocal cur
        if cur and any(not c[0].isspace() for s in cur["spans"] for c in s["chars"]):
            lines.append(cur)
        cur = None

    for i in range(n):
        u = R.FPDFText_GetUnicode(raw, i)
        ch = chr(u) if u else ""
        gen = R.FPDFText_IsGenerated(raw, i) == 1
        if ch in ("\r", "\n", ""):
            if gen or ch:
                close_line()
            continue
        if gen and ch.isspace():
            if cur and cur["spans"]:
                s = cur["spans"][-1]
                s["text"] += " "
                s["chars"].append((" ", None, None))
            continue
        R.FPDFText_GetLooseCharBox(raw, i, rect)
        box = page.box(rect.left, rect.bottom, rect.right, rect.top)
        R.FPDFText_GetCharOrigin(raw, i, ox, oy)
        base = page.top - oy.value
        size = R.FPDFText_GetFontSize(raw, i)
        obj = R.FPDFText_GetTextObject(raw, i)
        okey = _key(obj)
        if okey:
            objects[okey] = obj
        R.FPDFText_GetFontInfo(raw, i, namebuf, 256, fl)
        fname = namebuf.value.decode("latin-1", "replace")
        fkey = (fname, fl.value)
        if fkey not in finfo_cache:
            finfo_cache[fkey] = _style_flags(fname, fl.value, R.FPDFText_GetFontWeight(raw, i))
        flags = finfo_cache[fkey]
        R.FPDFText_GetFillColor(raw, i, rr, gg, bb, aa)
        color = (rr.value << 16) | (gg.value << 8) | bb.value
        ang = R.FPDFText_GetCharAngle(raw, i)
        dirv = (round(math.cos(ang), 3), round(-math.sin(ang), 3)) if ang > 0 else (1.0, 0.0)
        cb = (box.x0, box.y0, box.x1, box.y1)
        if cur is not None:
            last = next((c for s in reversed(cur["spans"]) for c in reversed(s["chars"]) if c[1] is not None), None)
            new_line = abs(base - cur["base"]) > 0.35 * max(size, 1) or dirv != cur["dir"]
            if not new_line and last is not None and not ch.isspace():
                gapx = box.x0 - last[1][2]
                if gapx < -max(size, 1) or gapx > max(12.0, 1.4 * size):
                    new_line = True  # went backwards, or a wide gap (a tab stop or the next table cell)
            if new_line:
                close_line()
        if cur is None:
            cur = dict(spans=[], dir=dirv, base=base)
        sp = cur["spans"][-1] if cur["spans"] else None
        if sp is None or sp["font"] != fname or abs(sp["size"] - size) > 0.05 or sp["color"] != color or sp["flags"] != flags:
            sp = dict(text="", font=fname, size=size, color=color, flags=flags, chars=[], origin=(box.x0, base))
            cur["spans"].append(sp)
        sp["text"] += ch
        sp["chars"].append((ch, cb, okey))
    close_line()
    tp.close()

    for l in lines:
        for s in l["spans"]:
            boxes = [c[1] for c in s["chars"] if c[1] is not None]
            s["bbox"] = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)) if boxes else (0, 0, 0, 0)
        sps = [s for s in l["spans"] if any(c[1] is not None for c in s["chars"])]
        l["spans"] = [s for s in l["spans"] if s["chars"]]
        l["bbox"] = (min(s["bbox"][0] for s in sps), min(s["bbox"][1] for s in sps), max(s["bbox"][2] for s in sps), max(s["bbox"][3] for s in sps))
        l["size"] = max((s["size"] for s in sps), key=lambda z: z)

    blocks = []
    for l in lines:
        b = blocks[-1] if blocks else None
        join = False
        if b is not None:
            p = b["lines"][-1]
            pt = "".join(s["text"] for s in p["spans"])
            same_row = abs(l["base"] - p["base"]) < 2
            if same_row:
                join = bool(MARK.match(pt)) and len(b["lines"]) == 1 and l["bbox"][0] > p["bbox"][2]
            else:
                gap = l["bbox"][1] - p["bbox"][3]
                pitch = l["base"] - p["base"]
                overlap = min(l["bbox"][2], b["x1"]) - max(l["bbox"][0], b["x0"]) > 0
                body = [x for x in b["lines"] if not (MARK.match("".join(s["text"] for s in x["spans"])) and len(b["lines"]) > 1)]
                prev_pitch = b.get("pitch")
                short_end = (p["bbox"][2] < b["x1"] - 0.15 * max(b["x1"] - b["x0"], 1)) and re.search(r"[.:;!?”\"]\s*$", pt)
                lt = "".join(s["text"] for s in l["spans"])
                join = (overlap and -2 < gap <= 0.9 * l["size"] and abs(l["size"] - p["size"]) < 0.6
                        and not MARK.match(lt) and not short_end and len(body) > 0
                        and (prev_pitch is None or abs(pitch - prev_pitch) < 1.5))
                if join:
                    b["pitch"] = pitch if prev_pitch is None else prev_pitch
        if join:
            b["lines"].append(l)
            b["x0"], b["x1"] = min(b["x0"], l["bbox"][0]), max(b["x1"], l["bbox"][2])
        else:
            blocks.append(dict(type=0, lines=[l], x0=l["bbox"][0], x1=l["bbox"][2]))
    for b in blocks:
        ls = b["lines"]
        b["bbox"] = (min(x["bbox"][0] for x in ls), min(x["bbox"][1] for x in ls), max(x["bbox"][2] for x in ls), max(x["bbox"][3] for x in ls))
    # side by side on the same row: table cells (or columns), which keep amounts in figures and never grow
    for a in blocks:
        for b in blocks:
            if a is b:
                continue
            ov = min(a["bbox"][3], b["bbox"][3]) - max(a["bbox"][1], b["bbox"][1])
            h = min(a["bbox"][3] - a["bbox"][1], b["bbox"][3] - b["bbox"][1])
            if h > 0 and ov > 0.5 * h and (a["bbox"][2] <= b["bbox"][0] or b["bbox"][2] <= a["bbox"][0]):
                for x in a["lines"]:
                    x["cell"] = True
    for im in page.images():
        blocks.append(dict(type=1, bbox=im["bbox"], lines=[]))
    return dict(blocks=blocks, width=page.W, height=page.H)
