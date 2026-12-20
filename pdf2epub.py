r"""Rebuild an EPUB from an egwwritings.org PDF, for books whose EPUB came out empty.

    python pdf2epub.py data/en_PH045.pdf [more.pdf ...]   ->  data/en_PH045.epub
    python pdf2epub.py --reference ..\egw-research-mcp-server\egw.sqlite data/en_PH*.pdf

The White Estate's PDFs carry the printed page numbers as margin markers
([2], [3] ...), like the page breaks in their EPUBs. This script turns the
PDF's text into the same EPUB layout (paragraphs, headings, page breaks), so
build_index.py reads it like any other book and its references come out as
printed. When a marker falls on a paragraph's first line, the PDF cannot show
whether the page turned before that line or inside it; --reference gives an
index of the same work (the EGW Research CD-ROM's egw.sqlite) to settle it,
and without one the paragraph is taken to begin on the new page.

Needs pdftotext (Poppler) on the PATH. Line-end hyphens are resolved with the
vocabulary of egw2.sqlite when it exists ("unques-tioning" -> "unquestioning",
"self-denial" stays).
"""
import html
import os
import re
import sqlite3
import subprocess
import sys
import zipfile
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
MARK_L = re.compile(r"^(\s*)\[(\d{1,4}|[ivxlc]{1,7})\](\s+)")
MARK_R = re.compile(r"\s+\[(\d{1,4}|[ivxlc]{1,7})\]\s*$")
FOOTER = re.compile(r"^\s*(\d{1,4}|[ivxlc]{1,7})\s*$")
LEADERS = re.compile(r"(?:\. ){4,}")
WORD = re.compile(r"[A-Za-z]+")

_VOCAB = None
FIRST_LINE_RULE = os.environ.get("PDF2EPUB_FIRST_LINE", "new")


def vocab():
    """Word counts from the existing index, to decide line-end hyphens."""
    global _VOCAB
    if _VOCAB is None:
        _VOCAB = Counter()
        path = os.path.join(HERE, "egw2.sqlite")
        if os.path.exists(path):
            db = sqlite3.connect("file:%s?mode=ro" % path.replace("\\", "/"), uri=True)
            for (t,) in db.execute("SELECT text FROM paras WHERE id % 4 = 0"):
                for w in re.findall(r"[A-Za-z]+(?:-[A-Za-z]+)*", t):
                    _VOCAB[w.lower()] += 1
    return _VOCAB


def join_hyphen(left, right):
    """left ends with 'word-', right starts with 'rest'."""
    a = WORD.findall(left[:-1])[-1] if WORD.findall(left[:-1]) else ""
    b = WORD.match(right).group(0) if WORD.match(right) else ""
    v = vocab()
    joined, hyph = (a + b).lower(), (a + "-" + b).lower()
    if v and v[hyph] > v[joined]:
        return left + right            # a real compound: keep the hyphen
    return left[:-1] + right


ORACLE = {}


def oracle_page(first_line):
    """The page an existing index (e.g. the EGW Research CD-ROM's egw.sqlite) gives the paragraph."""
    key = re.sub(r"[^a-z]", "", first_line.lower())[:30]
    if len(key) < 12:
        return None
    for label, text in ORACLE["rows"]:
        if re.sub(r"[^a-z]", "", text.lower())[:30] == key:
            return label
    return None


def load_oracle(path, code):
    db = sqlite3.connect("file:%s?mode=ro" % path.replace("\\", "/"), uri=True)
    rows = db.execute("SELECT page_label, text FROM paras WHERE ref_code=? AND page_label IS NOT NULL",
                      (code,)).fetchall()
    ORACLE.clear()
    if rows:
        ORACLE.update(code=code, rows=rows)


def pdf_pages(path):
    out = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", path, "-"],
                         capture_output=True, check=True).stdout.decode("utf8")
    return out.split("\f")


def body_pages(pages):
    """Drop the title page, 'Information about this Book' and the contents."""
    start = 0
    for i, p in enumerate(pages):
        if "Information about this Book" in p or LEADERS.search(p) or re.search(r"Copyright ©", p):
            start = i + 1
    return pages[start:]


def lines_of(page, title):
    """Text lines of one page with their indents, markers taken out, running head/footer dropped."""
    raw = [l.rstrip() for l in page.split("\n")]
    raw = [l for l in raw if l.strip()]
    for _ in range(2):            # running head: page number and/or title (a long title wraps)
        if not raw:
            break
        h = raw[0]
        numbered = re.search(r"\s{4,}(\d{1,4}|[ivxlc]{1,7})\s*$", h) or re.match(r"^\s*(\d{1,4}|[ivxlc]{1,7})\s{4,}", h)
        if FOOTER.match(h) or (numbered and len(h.split()) <= 30) or \
                ((title[:20].lower() in h.lower() or h.strip() == "Contents") and len(h.split()) <= 30):
            raw = raw[1:]
        else:
            break
    if raw and FOOTER.match(raw[-1]):
        raw = raw[:-1]
    out = []
    for l in raw:
        page = None
        m = MARK_L.match(l)
        if m:
            page = m.group(2)
            l = " " * (m.end() - len(m.group(3))) + m.group(3) + l[m.end():]
        m = MARK_R.search(l)
        if m:
            page = m.group(1)
            l = l[:m.start()]
        if not l.strip():
            if page:
                out.append({"indent": 0, "text": "", "page": page, "width": 0})
            continue
        out.append({"indent": len(l) - len(l.lstrip()), "text": l.strip(), "page": page,
                    "width": len(l)})
    return out


def blocks_of(pages, title):
    """Paragraphs, headings and page breaks, in order."""
    blocks = []          # ("p"|"center"|"right"|"h3", [segments]) ; segment = str | ("page", n)
    cur = None
    for page in pages:
        lines = lines_of(page, title)
        body = [l for l in lines if l["text"]]
        if not body:
            continue
        ind = Counter(l["indent"] for l in body)
        base = min(i for i, n in ind.items() if n >= max(1, len(body) // 6)) if body else 0
        maxw = max(l["width"] for l in body)
        for l in lines:
            if not l["text"]:
                if l["page"] and cur:
                    cur[1].append(("page", l["page"]))
                continue
            off = l["indent"] - base
            short = len(l["text"]) < 0.75 * (maxw - base)
            if off >= 8 and short:
                # centred or right-aligned line: a heading, byline or signature
                kind = "right" if l["indent"] + len(l["text"]) >= maxw - 2 and off > 20 else "center"
                if kind == "center" and not re.search(r"[.,:;]$", l["text"]) and len(l["text"].split()) <= 12 \
                        and not re.match(r"^By\b", l["text"]):
                    kind = "h3"
                cur = (kind, [])
                blocks.append(cur)
                if l["page"]:
                    cur[1].append(("page", l["page"]))
                cur[1].append(l["text"])
                cur = None
                continue
            new_para = off >= 2 or cur is None
            if new_para:
                cur = ("p", [])
                blocks.append(cur)
                # A marker on a paragraph's first line: the page turns either before the line (the
                # paragraph begins on the new page) or inside it (it begins on the page before).
                # The PDF cannot tell which; a reference index of the same work can.
                starts_new = FIRST_LINE_RULE == "new"
                if l["page"] and ORACLE.get("code"):
                    known = oracle_page(l["text"])
                    if known is not None:
                        starts_new = known == l["page"]
                if l["page"] and starts_new:
                    cur[1].append(("page", l["page"]))
                cur[1].append(l["text"])
                if l["page"] and not starts_new:
                    cur[1].append(("page", l["page"]))
            else:
                last = cur[1][-1] if cur[1] and isinstance(cur[1][-1], str) else None
                if last is not None and re.search(r"[A-Za-z]-$", last) and re.match(r"[a-z]", l["text"]):
                    cur[1][-1] = join_hyphen(last, l["text"])
                elif last is not None and last.endswith("\u2014"):
                    cur[1][-1] = last + l["text"]
                else:
                    cur[1].append(l["text"])
                if l["page"]:
                    cur[1].append(("page", l["page"]))
    return blocks


def xhtml(title, blocks):
    out = ['<?xml version="1.0" encoding="utf-8" ?>',
           '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">',
           "<head><title>%s</title></head><body>" % html.escape(title),
           '<div class="chapter" id="content01">',
           '\t<h2 class="chapterhead">%s</h2>' % html.escape(title)]
    for kind, segs in blocks:
        parts, text_before = [], []
        for s in segs:
            if isinstance(s, tuple):
                parts.append('<span epub:type="pagebreak" id="p%s" title="%s" class="pagebreak">[%s]</span>'
                             % (s[1], s[1], s[1]))
            else:
                parts.append(html.escape(s))
        body = " ".join(parts)
        body = re.sub(r"\s+", " ", body).strip()
        if kind == "h3":
            out.append("\t<h3>%s</h3>" % body)
        else:
            cls = {"p": "standard-indented", "center": "center", "right": "right"}[kind]
            out.append('\t<p class="%s">%s</p>' % (cls, body))
    out += ["</div>", "</body></html>"]
    return "\n".join(out)


def write_epub(dst, title, author, content):
    opf = """<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" unique-identifier="uuid" version="3.0">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:title>%s</dc:title><dc:creator>%s</dc:creator><dc:language>en</dc:language>
<dc:publisher>Ellen G. White Estate, Inc.</dc:publisher>
<dc:identifier id="uuid">%s</dc:identifier>
<dc:source>Rebuilt from the egwwritings.org PDF by pdf2epub.py</dc:source>
</metadata>
<manifest><item id="content01" href="content01.xhtml" media-type="application/xhtml+xml"/></manifest>
<spine><itemref idref="content01"/></spine></package>""" % (html.escape(title), html.escape(author),
                                                             os.path.basename(dst))
    container = """<?xml version="1.0"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>"""
    with zipfile.ZipFile(dst, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", container, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/content.opf", opf, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/content01.xhtml", content, compress_type=zipfile.ZIP_DEFLATED)


def pdf_title(path):
    info = subprocess.run(["pdfinfo", path], capture_output=True).stdout.decode("utf8", "replace")
    m = re.search(r"^Title:\s*(.+)$", info, re.M)
    return m.group(1).strip() if m else os.path.basename(path)


def convert(pdf, reference=None):
    title = pdf_title(pdf)
    code = re.sub(r"^en_", "", os.path.splitext(os.path.basename(pdf))[0])
    ORACLE.clear()
    if reference and os.path.exists(reference):
        load_oracle(reference, code)
    blocks = blocks_of(body_pages(pdf_pages(pdf)), re.sub(r"\s*\(\d{4}\)$", "", title))
    dst = os.path.splitext(pdf)[0] + ".epub"
    write_epub(dst, re.sub(r"\s*\(\d{4}\)$", "", title), "Ellen G. White", xhtml(title, blocks))
    n = sum(1 for k, _ in blocks if k == "p")
    pages = sum(1 for _, s in blocks for x in s if isinstance(x, tuple))
    print("%s -> %s: %d paragraphs, %d page breaks%s" % (os.path.basename(pdf), os.path.basename(dst), n, pages,
          " (page turns checked against %s)" % os.path.basename(reference) if ORACLE else ""))
    return dst


if __name__ == "__main__":
    args = sys.argv[1:]
    ref = None
    if "--reference" in args:
        i = args.index("--reference")
        ref = args[i + 1]
        del args[i:i + 2]
    if not args:
        sys.exit(__doc__)
    for p in args:
        convert(p, ref)
