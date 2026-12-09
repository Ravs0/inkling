"""Correct a PDF.

fix_pdf() (fast, about a second): edits the PDF in place (through pdfcore.py: pdfium + Inkling's own typesetter). Only the paragraphs that need a fix are rewritten,
in the same spot, font, size, colour and alignment; everything else (logos, signatures, tables, stamps) is
untouched. Legal risks are added as highlighted PDF comments.

rewrite_pdf() (thorough, slower): opens the PDF in Word, redrafts it in formal legal language with Claude
(optional), formats it like a finished contract, then saves a PDF again with the editable Word file attached
inside, so the PDF carries its own source.
"""
from __future__ import annotations

import difflib
import json
import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor

from .pdfcore import FontSet, Pdf, Rect, fit, font_exists, layout

log = logging.getLogger("inkling")
FONT_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
# a word in the PDF's font name -> Windows font files (regular, bold, italic, bold italic)
FAMILIES = [
    ("liberationserif", ("times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf")),
    ("liberationsans", ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf")),
    ("carlito", ("calibri.ttf", "calibrib.ttf", "calibrii.ttf", "calibriz.ttf")),
    ("caladea", ("cambria.ttc", "cambriab.ttf", "cambriai.ttf", "cambriaz.ttf")),
    ("times", ("times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf")),
    ("roman", ("times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf")),
    ("arialnarrow", ("ARIALN.TTF", "ARIALNB.TTF", "ARIALNI.TTF", "ARIALNBI.TTF")),
    ("arial", ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf")),
    ("helvetica", ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf")),
    ("calibri", ("calibri.ttf", "calibrib.ttf", "calibrii.ttf", "calibriz.ttf")),
    ("cambria", ("cambria.ttc", "cambriab.ttf", "cambriai.ttf", "cambriaz.ttf")),
    ("georgia", ("georgia.ttf", "georgiab.ttf", "georgiai.ttf", "georgiaz.ttf")),
    ("garamond", ("GARA.TTF", "GARABD.TTF", "GARAIT.TTF", "GARABD.TTF")),
    ("bookman", ("BOOKOS.TTF", "BOOKOSB.TTF", "BOOKOSI.TTF", "BOOKOSBI.TTF")),
    ("verdana", ("verdana.ttf", "verdanab.ttf", "verdanai.ttf", "verdanaz.ttf")),
    ("segoe", ("segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf", "segoeuiz.ttf")),
]
SERIF = FAMILIES[0][1]
SANS = FAMILIES[3][1]
MARK = re.compile(r"^\s*(\(?[0-9]{1,2}(\.[0-9]{1,2}){0,3}[.)]?|\(?[a-z]{1,4}\)|\(?[A-Z]\)|[A-Z]\.)\s*$")
VIEWERS = {"acrord32.exe", "acrobat.exe", "sumatrapdf.exe", "foxitpdfreader.exe", "foxitphantompdf.exe", "pdfxedit.exe",
           "nitropdf.exe", "pdfgear.exe", "msedge.exe", "chrome.exe", "firefox.exe", "brave.exe", "opera.exe"}


def out_path(path, tag="Inkling", ext=".pdf"):
    base = os.path.splitext(os.path.basename(path))[0]
    base = re.sub(r" \((Inkling|Inkling rewrite)\)$", "", base)
    for folder in (os.path.dirname(path), os.path.join(os.path.expanduser("~"), "Documents", "Inkling", "PDFs")):
        try:
            os.makedirs(folder, exist_ok=True)
            test = os.path.join(folder, ".inkling-write-test")
            open(test, "w").close()
            os.remove(test)
            return os.path.join(folder, f"{base} ({tag}){ext}")
        except OSError:
            continue
    raise OSError("no writable folder")


# ------------------------------------------------------------------ fast: edit inside the PDF
def _fonts_for(name: str, flags: int):
    n = re.sub(r"[^a-z]", "", (name or "").lower().split("+")[-1])
    for key, files in FAMILIES:
        if key in n and font_exists(files[0]):
            return files
    return SERIF if flags & 4 else SANS  # bit 4 = serif


def _styled(old: str, styles: list, new: str) -> list:
    """Carry bold/italic from the old text onto the corrected text, character by character."""
    out_styles = []
    sm = difflib.SequenceMatcher(None, old, new, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            out_styles += styles[i1:i2]
        else:
            st = styles[i1] if i1 < len(styles) else (styles[-1] if styles else (False, False))
            out_styles += [st] * (j2 - j1)
    parts, cur, buf = [], None, ""
    for ch, st in zip(new, out_styles):
        if st != cur and buf:
            parts.append((cur, buf))
            buf = ""
        cur = st
        buf += ch
    if buf:
        parts.append((cur, buf))
    return [(t, st or (False, False)) for st, t in parts]


def _alignment(lines, bx0, bx1, page_w, left=72.0, right=None):
    right = right or page_w - left
    if len(lines) == 1:
        x0, x1 = lines[0]["bbox"][0], lines[0]["bbox"][2]
        if x0 > left + 20 and abs((x0 - left) - (right - x1)) < 6:
            return "center"
        return "left"
    body = lines[:-1]
    right = all(abs(l["bbox"][2] - bx1) < 3 for l in body)
    left = all(abs(l["bbox"][0] - bx0) < 3 for l in lines[1:])
    if right and left:
        return "justify"
    if all(abs((l["bbox"][0] + l["bbox"][2]) / 2 - (bx0 + bx1) / 2) < 3 for l in lines) and not left:
        return "center"
    if right and not left:
        return "right"
    return "left"


def _fits(j, rect, scale_low=1.0, styled=None):
    """Spare height when the job's text is laid out in rect (negative if it doesn't fit)."""
    return fit(styled or j["styled"], j["fonts"], rect, j["size"], j["lh"], j["align"], j["indent"], j["base"], scale_low)[0]


def _height(j, width, styled):
    """Height the text needs at this width."""
    return layout(styled, j["fonts"], width, j["size"], j["lh"], j["align"], j["indent"], j["base"]).height


def _segments(line):
    """Split a line where there is a wide gap between pieces of text (table cells, tab stops)."""
    segs, cur = [], []
    for s in line["spans"]:
        if cur and s["text"].strip():
            prev = next((x for x in reversed(cur) if x["text"].strip()), None)
            if prev and s["bbox"][0] - prev["bbox"][2] > max(12.0, 1.4 * s["size"]):
                segs.append(cur)
                cur = []
        cur.append(s)
    if cur:
        segs.append(cur)
    out = []
    for sp in segs:
        if any(x["text"].strip() for x in sp):
            xs = [x for x in sp if x["text"].strip()]
            out.append(dict(spans=sp, dir=line["dir"],
                            bbox=(xs[0]["bbox"][0], min(x["bbox"][1] for x in xs), xs[-1]["bbox"][2], max(x["bbox"][3] for x in xs))))
    return out


def _paragraphs(page, d):
    """Text paragraphs on a page: (block, lines, marker line or None)."""
    out = []
    for b in d["blocks"]:
        if b.get("type") != 0:
            continue
        lines = [l for l in b["lines"] if any(s["text"].strip() for s in l["spans"]) and abs(l["dir"][1]) < 0.01]
        if not lines:
            continue
        split = [_segments(l) for l in lines]
        if any(len(sg) > 1 for sg in split) and not (len(split[0]) == 2 and MARK.match("".join(s["text"] for s in split[0][0]["spans"]))
                                                      and all(len(sg) == 1 for sg in split[1:])):
            for sg in split:  # a table row or tabbed columns: every piece is its own paragraph
                for seg in sg:
                    out.append((b, [dict(seg, cell=True)], None))
            continue
        if len(split[0]) == 2 and len(lines) == 1:  # "1.1 <tab> text" on one PDF line
            seg0, seg1 = split[0]
            if MARK.match("".join(s["text"] for s in seg0["spans"])):
                out.append((b, [seg1], seg0))
                continue
        rows = any(abs(lines[k + 1]["bbox"][1] - lines[k]["bbox"][1]) < 2 and lines[k + 1]["bbox"][0] > lines[k]["bbox"][2] + 12
                   for k in range(len(lines) - 1))
        first_is_mark = MARK.match("".join(s["text"] for s in lines[0]["spans"]))
        if rows and not (first_is_mark and not any(abs(lines[k + 1]["bbox"][1] - lines[k]["bbox"][1]) < 2 for k in range(1, len(lines) - 1))):
            for l in lines:  # cells of a table row (separate lines on the same row): each is its own paragraph
                out.append((b, [dict(l, cell=True)], None))
            continue
        marker = None
        t0 = "".join(s["text"] for s in lines[0]["spans"])
        if (len(lines) > 1 and MARK.match(t0) and abs(lines[1]["bbox"][1] - lines[0]["bbox"][1]) < 2
                and lines[1]["bbox"][0] > lines[0]["bbox"][2] + 3):
            marker, lines = lines[0], lines[1:]  # "1.1 <tab> text": the number sits apart; keep it where it is
        out.append((b, lines, marker))
    return out


LEAD = re.compile(r"^(\(?[0-9]{1,2}(?:\.[0-9]{1,2}){0,3}[.)]?|\([a-z]{1,4}\)|\([A-Z]\)|[A-Z]\.)\s+(?=\S)")


def paragraph_texts(path):
    """The text of every paragraph fix_pdf() will read, as it will read it (without clause numbers), so a caller
    can run the slow parts of the engine over all of them at once first."""
    doc = Pdf(path)
    out = []
    try:
        for page in doc.pages:
            for _b, lines, _m in _paragraphs(page, page.get_dict()):
                text = ""
                for li, l in enumerate(lines):
                    lt = "".join(sp["text"] for sp in l["spans"])
                    if li and text:
                        if text.endswith(("-", "\xad")) and lt[:1].islower():
                            text = text[:-1]
                        elif not text.endswith((" ", "\xa0")) and not lt.startswith((" ", "\xa0")):
                            text += " "
                    text += lt
                text = text.replace("\xa0", " ").replace("\u2011", "-").replace("\xad", "-").strip()
                m = LEAD.match(text)
                if len(text) >= 2:
                    out.append(text[m.end():] if m else text)
    finally:
        doc.close()
    return out


def _page_jobs(page, d, engine, lock):
    """Every paragraph on the page that needs a correction, with how it should be re-set."""
    from .engine import Fix
    W, H = page.W, page.H
    paras = _paragraphs(page, d)
    right_edge = max((l["bbox"][2] for _, ls, _ in paras for l in ls), default=W - 72)
    left_edge = min((l["bbox"][0] for _, ls, mk in paras for l in ([mk] if mk else []) + ls), default=72)
    drawings = [dr["rect"] for dr in page.drawings() if dr.get("rect") is not None]
    boxes = [r for r in drawings if r.width > 20 and r.height > 8]
    justified_page = False
    jobs = []
    for b, lines, marker in paras:
        text, styles, sizes, colors, fonts = "", [], {}, {}, {}
        for li, l in enumerate(lines):
            lt = "".join(s["text"] for s in l["spans"])
            if li and text:
                if text.endswith(("-", "­")) and lt[:1].islower():  # a word hyphenated across lines
                    text, styles = text[:-1], styles[:-1]
                elif not text.endswith((" ", "\xa0")) and not lt.startswith((" ", "\xa0")):
                    text += " "
                    styles.append(styles[-1] if styles else (False, False))
            for s in l["spans"]:
                st = (bool(s["flags"] & 16) or "bold" in s["font"].lower(), bool(s["flags"] & 2) or "italic" in s["font"].lower())
                text += s["text"]
                styles += [st] * len(s["text"])
                n = len(s["text"].strip())
                key = (s["font"], s["flags"] & ~(16 | 2))
                sizes[round(s["size"], 1)] = sizes.get(round(s["size"], 1), 0) + n
                colors[s["color"]] = colors.get(s["color"], 0) + n
                fonts[key] = fonts.get(key, 0) + n
        text = text.replace("\xa0", " ").replace("‑", "-").replace("­", "-")
        lead = len(text) - len(text.lstrip())
        text, styles = text.strip(), styles[lead:lead + len(text.strip())]
        if len(text) < 2 or not sizes:
            continue
        bx0 = min(l["bbox"][0] for l in lines)
        bx1 = max(l["bbox"][2] for l in lines)
        align = _alignment(lines, bx0, bx1, W, left_edge, right_edge)
        if align == "justify":
            justified_page = True
        m = LEAD.match(text)  # an inline clause number ("1.1 the client…"): check the words after it as a sentence
        pre, body = (m.group(0), text[m.end():]) if m else ("", text)
        fixes: list = []
        mid = ((lines[0]["bbox"][1] + lines[-1]["bbox"][3]) / 2, bx0 + 1)
        cell = lines[0].get("cell") or any(r.y0 <= mid[0] <= r.y1 and r.x0 <= mid[1] <= r.x1 and r.width < 0.7 * (right_edge - left_edge)
                                           for r in boxes)
        with lock:
            from . import brain
            new = brain.proofread(body, engine, "contract", fixes, extra={"figures": cell})
            if engine.on.get("typography"):
                mm = re.match(r"(\s*[“\"‘(]?)([a-z])", new)
                if mm and len(new.split()) > 3:
                    new = mm.group(1) + mm.group(2).upper() + new[mm.end():]
                    w = new.split(" ")[0]
                    fixes.append(Fix("bcap", "typography", w.lower(), w, "Capital letter to start a sentence", "bcap|" + w.lower()))
        new = pre + new
        if new == text:
            continue
        size = max(sizes, key=sizes.get)
        fname, fflags = max(fonts, key=fonts.get)
        y0, y1 = min(l["bbox"][1] for l in lines), max(l["bbox"][3] for l in lines)
        lh = ((lines[-1]["bbox"][1] - lines[0]["bbox"][1]) / (len(lines) - 1) / size) if len(lines) > 1 else 1.15
        indent = (lines[0]["bbox"][0] - bx0) if len(lines) > 1 else 0.0
        first = next((s for s in lines[0]["spans"] if s["text"].strip()), lines[0]["spans"][0])
        files = _fonts_for(fname, fflags)
        jobs.append(dict(b=b, lines=lines, marker=marker, fixes=fixes, new=new, old=text, align=align, bx0=bx0, bx1=bx1,
                         y0=y0, y1=y1, size=size, lh=max(lh, 1.0), color=max(colors, key=colors.get), indent=indent,
                         base=first["origin"][1] - y0, files=files, fonts=FontSet(files), styles=styles,
                         single=len(lines) == 1))
    for j in jobs:
        if j["align"] == "left" and justified_page and j["single"] and j["bx0"] < W / 3 and j["bx1"] - j["bx0"] > (right_edge - left_edge) * 0.5:
            j["align"] = "justify"  # a one-line paragraph in a justified document wraps justified
        x1 = j["bx1"] if (not j["single"] and j["align"] in ("justify", "right", "center")) else max(j["bx1"], right_edge)
        mid = (j["y0"] + j["y1"]) / 2
        for r in drawings:  # stay inside a table cell or box, and stop before lines/text to the right
            if r.y0 - 1 <= mid <= r.y1 + 1:
                if r.x0 - 1 <= j["bx0"] and r.x1 > j["bx1"] - 0.5 and r.x1 - r.x0 > 4:
                    x1 = min(x1, r.x1 - 3)
                elif r.x0 >= j["bx1"] - 0.5:
                    x1 = min(x1, r.x0 - 3)
        for o in d["blocks"]:
            ob = Rect(o["bbox"])
            if o is not j["b"] and ob.y0 - 1 <= mid <= ob.y1 + 1 and ob.x0 >= j["bx1"] - 0.5:
                x1 = min(x1, ob.x0 - 4)
        j["x1"] = max(x1, j["bx1"])
        if j["align"] == "center" and j["single"]:
            j["bx0"], j["x1"] = min(j["bx0"], W - right_edge), max(j["x1"], right_edge)
        j["styled"] = _styled(j["old"], j["styles"], j["new"])
        width = j["x1"] - j["bx0"]
        h_old = _height(j, width, _styled(j["old"], j["styles"], j["old"]))
        h_new = _height(j, width, j["styled"])
        j["grow"] = max(0.0, h_new - h_old)
        j["box_h"] = (j["y1"] - j["y0"]) + 3
    return jobs


def _slices(page, d, jobs):
    """Cut the page body into horizontal slices at clean gaps (nothing crosses a cut). Header and footer stay put."""
    W, H = page.W, page.H
    items = [Rect(b["bbox"]) for b in d["blocks"] if b.get("type") == 1 or any(
        s["text"].strip() for l in b.get("lines", []) for s in l["spans"])]
    items += [dr["rect"] for dr in page.drawings() if dr.get("rect") is not None
              and not (dr.get("fill") in ((1, 1, 1), (1.0, 1.0, 1.0)) and not dr.get("color"))]  # skip plain white backgrounds
    items += [Rect(i["bbox"]) for i in page.images()]
    items = [r for r in items if r.width > 0 or r.height > 0]
    foot = [r for r in items if r.y0 >= H - 72]
    bottom = (min(r.y0 for r in foot) - 4) if foot else H - 36
    head = [r for r in items if r.y1 <= min(0.075 * H, 62)]
    head_y = max((r.y1 for r in head), default=0)
    body = [r for r in items if r.y0 >= head_y - 0.1 and r.y1 <= bottom + 4 and r not in head and r not in foot]
    movable = not any(r.y0 < head_y - 1 and r.y1 > head_y + 1 or r.y0 < bottom - 1 and r.y1 > bottom + 1 or r.height > 0.6 * H
                      for r in items if r not in head and r not in foot)
    body.sort(key=lambda r: r.y0)
    slices = []
    for r in body:
        if slices and r.y0 < slices[-1]["y1"] - 1.0:
            s = slices[-1]
            s["y1"] = max(s["y1"], r.y1)
            s["items"].append(r)
        else:
            slices.append(dict(y0=r.y0, y1=r.y1, items=[r], jobs=[]))
    for j in jobs:
        for s in slices:
            if s["y0"] - 1 <= j["y0"] and j["y1"] <= s["y1"] + 1:
                s["jobs"].append(j)
                j["slice"] = s
                break
    gaps = []
    for k, s in enumerate(slices):
        s["gap"] = (s["y0"] - slices[k - 1]["y1"]) if k else 0.0
        if k and s["gap"] > 2:
            gaps.append(s["gap"])
        s["extra"] = 0.0
        # a paragraph can only grow if it is alone across its own height (not a table cell or a column)
        for j in s["jobs"]:
            jr = Rect(j["bx0"], j["y0"], j["x1"], j["y1"])
            others = [r for r in s["items"] if not (abs(r.y0 - Rect(j["b"]["bbox"]).y0) < 0.6 and abs(r.y1 - Rect(j["b"]["bbox"]).y1) < 0.6)
                      and min(r.y1, jr.y1) - max(r.y0, jr.y0) > 1.5]
            j["can_grow"] = len(s["jobs"]) == 1 and not others and abs(j["y1"] - s["y1"]) < 3
            if j["can_grow"]:
                s["extra"] = j["grow"]
    gaps.sort()
    median_gap = gaps[len(gaps) // 2] if gaps else 8.0
    top = slices[0]["y0"] if slices else head_y + 36
    return dict(slices=slices, top=top, bottom=bottom, movable=movable and bool(slices), gap=median_gap, W=W, H=H)


def fix_pdf(path, engine, lock, out=None, annotate=True):
    """Fix the PDF in place (a corrected copy). Returns a dict with out, fixes, flags, blocks, moved, noted, seconds."""
    from .engine import looks_title
    t0 = time.time()
    try:
        doc = Pdf(path)
    except Exception as e:
        if "password" in str(e).lower() or "security" in str(e).lower():
            raise ValueError("This PDF is password-protected.")
        raise
    full = doc.text().replace("\xa0", " ")
    if len(full.strip()) < 20:
        raise ValueError("This PDF is a scan (a picture of text), so there is no text to correct.")
    with lock:
        opening = [ln.strip() for ln in full.splitlines() if ln.strip()][:4]  # a header or footer may come first
        if any(looks_title(t) and re.search(r"\bagreement\b", t, re.I) for t in opening):
            engine.terms.add("Agreement")
            engine._term_key = ""
        engine.learn_terms(full)
    pobj = list(doc.pages)  # page objects as they are now (new pages get inserted later)
    pages = []
    for pno, page in enumerate(pobj):
        d = page.get_dict()
        jobs = _page_jobs(page, d, engine, lock)
        info = _slices(page, d, jobs)
        info.update(pno=pno, jobs=jobs)
        for s in info["slices"]:
            s["page"] = pno
        pages.append(info)
    all_fixes, changed, noted = [], 0, []

    # ---- lay the slices out again, page by page, letting grown paragraphs push text on to the next page
    def place(info, seq):
        cur, placed, k = None, [], 0
        for k, s in enumerate(seq):
            h = (s["y1"] - s["y0"]) + s["extra"]
            same = placed and placed[-1][0]["page"] == s["page"]
            gap = s["gap"] if same else (info["gap"] if placed else 0)  # original spacing on the same page, even if touching
            top = info["top"] if cur is None else cur + gap
            if placed and top + h > info["bottom"] + 0.5:
                return placed, seq[k:]
            placed.append((s, top))
            cur = top + h
        return placed, []

    layout_, carry = {}, []
    any_growth = any(s["extra"] > 0.5 for p in pages for s in p["slices"])
    if any_growth:
        for i, info in enumerate(pages):
            if not info["movable"]:
                if carry:  # can't pour text into this page: put the leftovers on a fresh page before it
                    break
                continue
            seq = carry + info["slices"]
            placed, carry = place(info, seq)
            layout_[info["pno"]] = placed
            if carry and (i + 1 >= len(pages) or not pages[i + 1]["movable"] or
                          abs(pages[i + 1]["W"] - info["W"]) > 1 or abs(pages[i + 1]["H"] - info["H"]) > 1):
                break
    moved_pages = set()
    for pno, placed in layout_.items():
        orig = pages[pno]["slices"]
        if len(placed) != len(orig) or any(s["page"] != pno or abs(t - s["y0"]) > 0.3 or s["extra"] > 0.5 for s, t in placed):
            moved_pages.add(pno)
    extra_pages = []
    if carry:  # still left over after the last page that could take it: add pages after it
        last = max(layout_) if layout_ else len(pages) - 1
        info = pages[last]
        while carry:
            placed, rest = place(info, carry)
            if not placed:
                break
            extra_pages.append((last, placed))
            carry = rest

    # which page objects hold each paragraph's text; text inside nested forms can't be taken out, so note those
    for info in pages:
        page = pobj[info["pno"]]
        top_level = {ctypes_key(o) for o in page.top_objects()}
        by_obj: dict = {}
        for b in page.get_dict()["blocks"]:
            for l in b.get("lines", []):
                for s in l["spans"]:
                    for ch, cb, ok in s["chars"]:
                        if cb is not None and ok and not ch.isspace():
                            by_obj.setdefault(ok, []).append((ch, cb, s))
        info["by_obj"] = by_obj
        for j in info["jobs"]:
            ids = set()
            for l in j["lines"]:
                for s in l["spans"]:
                    ids.update((ok, cb) for ch, cb, ok in s["chars"] if cb is not None and ok and not ch.isspace())
            j["ids"] = ids
            j["objs"] = {ok for ok, _ in ids}
            if not j["objs"] or not j["objs"] <= top_level:
                j["note_only"] = True

    # jobs that cannot grow where they are: shrink a little in their own space, or leave a comment
    for info in pages:
        page = pobj[info["pno"]]
        for j in info["jobs"]:
            if j.get("can_grow") and info["pno"] in layout_:
                continue
            if j["grow"] > 0.5 and not j.get("note_only"):
                below = [Rect(o["bbox"]).y0 for o in page.get_dict()["blocks"]
                         if o is not j["b"] and o["bbox"][1] >= j["y1"] - 1 and o["bbox"][0] < j["x1"] and o["bbox"][2] > j["bx0"]]
                for dr in page.drawings():  # cell borders and rules below the text, or the box it sits in
                    r = dr.get("rect")
                    if r is None or r.x1 < j["bx0"] or r.x0 > j["x1"]:
                        continue
                    if r.y0 >= j["y1"] - 1:
                        below.append(r.y0)
                    elif r.y0 <= j["y0"] + 1 and r.y1 >= j["y1"] - 1 and r.height > 2:
                        below.append(r.y1 - 1)
                room = min(below + [info["bottom"]]) - 1
                j["box_h"] = max(j["box_h"], room - j["y0"])
                j["scale"] = 0.85
                if _fits(j, Rect(j["bx0"], j["y0"], j["x1"], j["y0"] + j["box_h"]), 0.85) < 0:
                    j["note_only"] = True
            j["can_grow"] = False

    # 0. tell the fonts which characters they'll need (each embedded font carries only those)
    orphans = []
    for info in pages:
        live = [j for j in info["jobs"] if not j.get("note_only")]
        taken = set().union(*(j["ids"] for j in live)) if live else set()
        for j in live:
            doc.need_chars(j["fonts"], j["styled"])
        for ok in set().union(*(j["objs"] for j in live)) if live else ():
            for ch, cb, s in info["by_obj"].get(ok, []):
                if (ok, cb) not in taken:  # shares a text object with a corrected paragraph (a clause number, say): redraw it
                    fs = FontSet(_fonts_for(s["font"], s["flags"]))
                    st = (bool(s["flags"] & 16), bool(s["flags"] & 2))
                    doc.need_chars(fs, [(ch, st)])
                    orphans.append((info["pno"], ch, cb, s, fs, st))
        info["live"] = live
    # 1. take the old wording out
    for info in pages:
        page = pobj[info["pno"]]
        gone = set()
        for j in info["live"]:
            for ok in j["objs"] - gone:
                obj = doc.objects.get(ok)
                if obj is not None and page.remove(obj):
                    gone.add(ok)
    for pno, ch, cb, s, fs, st in orphans:
        pobj[pno].draw_text(cb[0], s["origin"][1], ch, fs, st, s["size"], s["color"])
    # 2. pages whose text moves: clear the body and lay the original slices back down in their new places
    if moved_pages or extra_pages:
        src = Pdf(doc.to_bytes())
        for pno in sorted(moved_pages):
            info = pages[pno]
            page = pobj[pno]
            for obj in page.top_objects():
                r = page.obj_rect(obj)
                cy = (r.y0 + r.y1) / 2
                if info["top"] - 0.5 <= cy <= info["bottom"] + 0.5:
                    page.remove(obj)
        targets = [(pobj[pno], layout_[pno]) for pno in sorted(moved_pages)]
        insert_at = (max(layout_) + 1) if layout_ else len(pobj)
        for k, (base, placed) in enumerate(extra_pages):
            np_ = doc.new_page(insert_at + k, pages[base]["W"], pages[base]["H"])
            targets.append((np_, placed))
        for page, placed in targets:
            by_src: dict = {}
            for s, top in placed:
                by_src.setdefault(s["page"], []).append((s, top))

            def keep(r, group=None):
                cy = (r.y0 + r.y1) / 2
                for s, top in group:
                    if s["y0"] - 1 <= cy <= s["y1"] + 1:
                        return top - s["y0"]
                return None
            for spno, group in by_src.items():
                doc.place_page_part(page, src, spno, lambda r, g=group: keep(r, g))
            for s, top in placed:
                for j in s["jobs"]:
                    j["dy"], j["page_obj"] = top - s["y0"], page
                    if j.get("note_only"):
                        continue
                    j["box_h"] = j["box_h"] + (s["extra"] if j.get("can_grow") else 0)
        src.close()
    # 3. write the corrected paragraphs
    for info in pages:
        for j in info["jobs"]:
            page = j.get("page_obj") or pobj[info["pno"]]
            if j.get("note_only"):
                page.add_note(min(j["x1"] + 4, page.W - 20), j["y0"] + j.get("dy", 0.0), "Inkling",
                              "Correction (no room for it on the page as it is; use the full rewrite):\n\n" + j["new"])
                noted.append(j["new"])
                continue
            dy = j.get("dy", 0.0)
            rect = Rect(j["bx0"], j["y0"] + dy, j["x1"], j["y0"] + dy + j["box_h"])
            spare, laid = fit(j["styled"], j["fonts"], rect, j["size"], j["lh"], j["align"], j["indent"], j["base"],
                              j.get("scale", 0.95))
            if spare < 0:
                log.info("pdf fix: a paragraph on page %d did not fit", info["pno"] + 1)
            page.draw_laid(laid, rect, j["fonts"], j["color"])
            for f in j["fixes"]:
                f.para = info["pno"]
            all_fixes += j["fixes"]
            changed += 1
    # read back what's on the pages now, so comments land on the corrected wording
    fixed = Pdf(doc.to_bytes())
    doc.close()
    fixed_text = fixed.text().replace("\xa0", " ")
    with lock:
        flags = engine.check_document(fixed_text)
    if annotate:
        _annotate(fixed, flags)
    out = out or out_path(path)
    fixed.save(out)
    fixed.close()
    return dict(out=out, fixes=all_fixes, flags=flags, blocks=changed, moved=len(moved_pages), added_pages=len(extra_pages),
                noted=noted, seconds=time.time() - t0)


def ctypes_key(handle):
    from .pdfcore import _key
    return _key(handle)


def _norm(w):
    return re.sub(r"[^0-9a-z%_]", "", w.lower())


def _find_words(page, needle, max_words=12):
    """Where a phrase sits on the page, from word positions (exact even on justified lines). One box per line."""
    want = [x for x in (_norm(w) for w in needle.split()) if x][:max_words]
    if not want:
        return []
    words = [w for w in page.words() if _norm(w[4])]
    keys = [_norm(w[4]) for w in words]
    n = len(want)
    for i in range(len(words) - n + 1):
        if keys[i:i + n] == want:
            boxes = {}
            for w in words[i:i + n]:
                k = (w[5], w[6])  # block, line
                r = Rect(w[:4])
                boxes[k] = boxes[k] | r if k in boxes else r
            return list(boxes.values())
    return []


def _annotate(doc, flags):
    """Legal checks become highlighted comments in the PDF (red for risks, yellow for things to check)."""
    seen = set()
    for f in flags:
        needle = re.sub(r"\s+", " ", (f.get("match") or "")).strip()
        if len(needle) < 4 or needle in seen:
            continue
        seen.add(needle)
        for page in doc:
            rects = _find_words(page, needle) or _find_words(page, needle.split(" ", 1)[-1])  # it may start mid-number
            if rects:
                page.add_highlight(rects, (1, 0.55, 0.5) if f["sev"] == "risk" else (1, 0.92, 0.4), "Inkling",
                                   f"{f['title']}\n\n{f['detail']}")
                break


# ------------------------------------------------------------------ thorough: through Word, with Claude
REWRITE = """{brief}

You are redrafting a whole contract, sent below as numbered paragraphs in a JSON object. Redraft each paragraph in formal Indian legal language under the rules above.
- Return ONLY a JSON object with exactly the same keys, each mapped to the redrafted paragraph.
- Do not merge, split, add or drop paragraphs. Leave titles, headings, clause numbers, party names, addresses, dates, amounts and signature lines as they are (apart from obvious errors).
- Keep the meaning and every agreed term. Do not invent facts.

Context (the surrounding contract, for defined terms; do not return it):
<<<
{context}
>>>

Paragraphs to redraft:
{chunk}"""


def _redraft_chunks(ai, paras: dict, context: str, progress=None, workers=4):
    from .legal_ai import BRIEF
    from .talk import parse_json
    keys = list(paras)
    chunks = [keys[i:i + 14] for i in range(0, len(keys), 14)]
    done = [0]

    def one(ks):
        chunk = json.dumps({k: paras[k] for k in ks}, ensure_ascii=False, indent=0)
        try:
            from . import knowledge
            notes = knowledge.brief_for(context)
            r = parse_json(ai.ask(REWRITE.format(brief=BRIEF + ("\n\n" + notes if notes else ""), context=context[:6000], chunk=chunk), timeout=300))
        except Exception as e:
            log.info("pdf rewrite chunk failed: %s", e)
            r = {}
        done[0] += 1
        if progress:
            progress(f"Redrafting… {done[0]}/{len(chunks)}")
        return {k: v for k, v in (r or {}).items() if k in ks and isinstance(v, str) and v.strip()}
    out = {}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for r in ex.map(one, chunks):
            out.update(r)
    return out


def pdf_contents(path):
    """The contract's paragraphs and tables, read from the PDF (headers, footers and page numbers left out).
    Returns a list of ("p", text) and ("table", [[cell, ...], ...])."""
    doc = Pdf(path)
    items = []
    for page in doc:
        d = page.get_dict()
        zone = _slices(page, d, [])
        top, bottom = zone["top"] - 1, zone["bottom"] + 1
        rows: dict = {}

        def flush():
            if rows:
                table = [[t for _, t in sorted(cells)] for _, cells in sorted(rows.items())]
                if items and items[-1][0] == "table" and len(items[-1][1][0]) == len(table[0]):
                    items[-1][1].extend(table)  # a table continued from the previous page
                else:
                    items.append(("table", table))
                rows.clear()
        for b, lines, marker in _paragraphs(page, d):
            y0 = lines[0]["bbox"][1]
            if y0 < top or y0 > bottom:
                continue
            text = ""
            for l in lines:
                lt = "".join(s["text"] for s in l["spans"]).replace("\xa0", " ").strip()
                if text.endswith(("-", "­")) and lt[:1].islower():
                    text = text[:-1] + lt
                else:
                    text = (text + " " + lt).strip()
            text = text.replace("­", "-").replace("‑", "-")
            if marker:
                text = "".join(s["text"] for s in marker["spans"]).strip() + " " + text
            if not text:
                continue
            if lines[0].get("cell"):
                key = next((k for k in rows if abs(k - y0) < 3), round(y0, 1))
                rows.setdefault(key, []).append((lines[0]["bbox"][0], text))
                continue
            flush()
            if (items and items[-1][0] == "p" and not re.search(r"[.;:!?)”\"]$", items[-1][1]) and text[:1].islower()):
                items[-1] = ("p", items[-1][1] + " " + text)  # a sentence carried over a page break
            else:
                items.append(("p", text))
        flush()
    doc.close()
    return items


def rewrite_pdf(path, engine, lock, ai=None, progress=None):
    """PDF → (Claude redraft) → Word, formatted as a finished contract → PDF with the .docx attached. Returns a dict."""
    import pythoncom
    import win32com.client as wc
    from .word_format import format_document
    t0 = time.time()
    say = progress or (lambda s: None)
    say("Reading the PDF…")
    items = pdf_contents(path)
    if not any(k == "p" for k, _ in items):
        raise ValueError("I couldn't find any text in this PDF (it may be a scan).")
    redrafted = 0
    if ai is not None:
        paras = {str(i): v for i, (k, v) in enumerate(items) if k == "p" and len(v.split()) >= 8}
        context = "\n".join(v for k, v in items if k == "p")
        say(f"Redrafting {len(paras)} paragraphs with Claude…")
        new = _redraft_chunks(ai, paras, context, say)
        for key, v in new.items():
            i = int(key)
            if v.strip() and v.strip() != items[i][1]:
                items[i] = ("p", v.strip())
                redrafted += 1
    pdf_out, docx_out = out_path(path, "Inkling rewrite"), out_path(path, "Inkling rewrite", ".docx")
    say("Formatting in Word…")
    pythoncom.CoInitialize()
    word = wc.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        doc = word.Documents.Add()
        try:
            first = True
            for kind, val in items:
                if kind == "p":
                    if first:
                        doc.Content.Text = val
                        first = False
                    else:
                        doc.Content.InsertParagraphAfter()
                        doc.Content.InsertAfter(val)
                else:
                    if first:
                        doc.Content.Text = ""
                        first = False
                    doc.Content.InsertParagraphAfter()
                    end = doc.Content
                    end.Collapse(0)
                    cols = max(len(r) for r in val)
                    t = doc.Tables.Add(end, len(val), cols)
                    t.Borders.Enable = True
                    for ri, row in enumerate(val, 1):
                        for ci, cell in enumerate(row, 1):
                            t.Cell(ri, ci).Range.Text = cell
            msg = format_document(word, doc, engine, lock)
            doc.SaveAs2(docx_out, 16)
            doc.ExportAsFixedFormat(pdf_out, 17)
        finally:
            doc.Close(0)
    finally:
        word.Quit(0)
    pdf = Pdf(pdf_out)  # carry the editable Word version inside the PDF
    with open(docx_out, "rb") as f:
        pdf.attach(os.path.basename(docx_out), f.read(), desc="Editable Word version (Inkling)")
    data = pdf.to_bytes()
    pdf.close()
    with open(pdf_out, "wb") as f:
        f.write(data)
    return dict(out=pdf_out, docx=docx_out, redrafted=redrafted, summary=msg, seconds=time.time() - t0)


# ------------------------------------------------------------------ which PDF is open right now?
BROWSERS = {"msedge.exe", "chrome.exe", "firefox.exe", "brave.exe", "opera.exe"}


def is_pdf_window(exe: str, title: str) -> bool:
    return exe in VIEWERS - BROWSERS or (exe in BROWSERS and ".pdf" in (title or "").lower())


def newest_recent_pdf() -> str | None:
    import glob
    import win32com.client as wc
    recent = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Recent")
    sh = wc.Dispatch("WScript.Shell")
    for ln in sorted(glob.glob(os.path.join(recent, "*.pdf.lnk")), key=os.path.getmtime, reverse=True)[:20]:
        try:
            t = sh.CreateShortcut(ln).TargetPath
        except Exception:
            continue
        if t and os.path.exists(t) and "(Inkling" not in t:
            return t
    return None

def acrobat_recent() -> list:
    """Files Adobe Acrobat / Reader opened most recently (newest first)."""
    import winreg
    out = []
    for product in ("Adobe Acrobat", "Acrobat Reader"):
        for ver in ("DC", "2020", "2017", "11.0"):
            key = rf"Software\Adobe\{product}\{ver}\AVGeneral\cRecentFiles"
            try:
                k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key)
            except OSError:
                continue
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(k, i)
                except OSError:
                    break
                i += 1
                try:
                    with winreg.OpenKey(k, sub) as sk:
                        v, _ = winreg.QueryValueEx(sk, "tDIText")
                except OSError:
                    continue
                m = re.match(r"^/([A-Za-z])/(.*)$", v or "")
                if m:
                    path = m.group(1) + ":\\" + m.group(2).replace("/", "\\")
                    if os.path.exists(path):
                        out.append((int(re.sub(r"\D", "", sub) or 99), path))
    return [p for _, p in sorted(out)]


def pdf_in_window(title: str) -> str | None:
    """Best guess at the file behind a PDF viewer's window title: Acrobat's own recent list, then Windows' Recent files."""
    t = (title or "").lower()
    for path in acrobat_recent():
        name = os.path.basename(path).lower()
        if name in t or os.path.splitext(name)[0] in t:
            return path
    import glob
    import win32com.client as wc
    recent = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Recent")
    links = sorted(glob.glob(os.path.join(recent, "*.pdf.lnk")), key=os.path.getmtime, reverse=True)[:60]
    sh = wc.Dispatch("WScript.Shell")
    title_l = (title or "").lower()
    newest = None
    for ln in links:
        try:
            target = sh.CreateShortcut(ln).TargetPath
        except Exception:
            continue
        if not target or not os.path.exists(target):
            continue
        newest = newest or target
        name = os.path.basename(target).lower()
        if name in title_l or os.path.splitext(name)[0] in title_l:
            return target
    if not title_l:
        return None
    for folder in ("Downloads", "Desktop", "Documents", os.path.join("OneDrive", "Documents"), os.path.join("OneDrive", "Desktop")):
        base = os.path.join(os.path.expanduser("~"), folder)
        for p in sorted(glob.glob(os.path.join(base, "*.pdf")), key=os.path.getmtime, reverse=True)[:80]:
            name = os.path.basename(p).lower()
            if name in title_l or (len(name) > 8 and os.path.splitext(name)[0] in title_l):
                return p
    return None
