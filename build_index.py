"""Build the search index (egw2.sqlite) from the EPUB books published by the
Ellen G. White Estate (egwwritings.org), kept in data/ as en_<CODE>.epub.

    python build_index.py                 # data/ + works.json -> egw2.sqlite
    python build_index.py --only AH,DA    # a quick test build of a few works

works.json lists every EPUB with its library, collection, year and author.
Edit it to correct a classification, or set "skip" to leave a file out.

How references are made
  * Books with page markers ([22] in the text): CODE page.paragraph, counting
    the paragraphs that begin on each page, as printed: {AH 21.3}.
  * Books without page markers: CODE ¶n, numbering paragraphs in order.
  * Periodicals: CODE, Month D, YYYY par. n, numbering paragraphs within each
    issue: {RH, November 21, 1907 par. 3}.
  * Source notes at the end of a chapter or book ("The Ministry of Healing,
    349") are not counted as paragraphs; they are kept with the paragraph
    that cites them, in the column `source`.

Needs only the Python standard library (3.9+, SQLite with FTS5).
"""
import html
import json
import os
import posixpath
import re
import sqlite3
import sys
import time
import zipfile
from collections import Counter
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
SCHEMA = "5-epub"

MONTHS = {m: i for i, m in enumerate(
    "January February March April May June July August September October "
    "November December".split(), 1)}
DATE_RE = re.compile(r"^(January|February|March|April|May|June|July|August|September|October|"
                     r"November|December)\s+(\d{1,2}),?\s+(\d{4})\b")
YEAR_ONLY_RE = re.compile(r"^(\d{4})$")
EDITORIAL_HEAD_RE = re.compile(r"^(?:preface|foreword|introduction|introductory|"
                               r"information about this book|contents|table of contents|"
                               r"to the reader|about this book|a word to the reader|"
                               r"historical foreword|historical introduction)\b", re.I)
NOTE_CLASSES = {"chapterendnote", "bookendnote", "footnote"}
SKIP_CLASSES = {"thoughtbreak", "picture"}
# How lines that are not ordinary paragraphs are treated (measured against the
# references printed on egwwritings.org):
#   unnumbered: kept and searchable, but given no paragraph number
#   join:       continuation of the paragraph before (text after a page break,
#               poem lines quoted inside a paragraph)
#   prefix:     joined to the start of the next paragraph ("Dear Brother:")
RULES = {
    "unnumbered": {"center", "bibletext", "poem-source", "signaturesource", "right", "table", "table1",
                   "introquote", "date", "place", "addressee", "signatureline", "egwsignatureline",
                   "signaturedate", "signatureplace"},
    "join": {"standard-noindent", "poem-noindent", "poem-indented", "blockquote-noindent"},
    "prefix": {"salutation"},
}
if os.environ.get("EGW2_RULES"):
    _r = json.loads(os.environ["EGW2_RULES"])
    RULES.update({k: set(v) for k, v in _r.items()})
SCRIPTURE_ONLY_RE = re.compile(r"^(?:[123] )?[A-Z][a-z]+(?: of Solomon)? \d{1,3}(?::\d{1,3})?(?:[-\u2013,; ]+[\d:]+)*\.?$")
SOURCE_LINE_RE = re.compile(r"^(?:\u2014|--)?\s*(?:Letter|Manuscript|Lt|Ms|MS)\.? \d+[a-z]?, \d{4}\b")
DEBUG_CLS = bool(os.environ.get("EGW2_DEBUG_CLS"))
SKIP_FILES = re.compile(r"(?:^|/)(?:cover|titlepage|toc|aboutbook|nav)\.x?html$", re.I)

# ---------------------------------------------------------------- Bible refs
# (same detector as egw-research-mcp-server)
BOOKS = [
    ("Genesis", ["Genesis", "Gen"]), ("Exodus", ["Exodus", "Ex", "Exod"]),
    ("Leviticus", ["Leviticus", "Lev"]), ("Numbers", ["Numbers", "Num"]),
    ("Deuteronomy", ["Deuteronomy", "Deut"]), ("Joshua", ["Joshua", "Josh"]),
    ("Judges", ["Judges", "Judg"]), ("Ruth", ["Ruth"]),
    ("1 Samuel", ["1 Samuel", "1 Sam"]), ("2 Samuel", ["2 Samuel", "2 Sam"]),
    ("1 Kings", ["1 Kings", "1 Ki"]), ("2 Kings", ["2 Kings", "2 Ki"]),
    ("1 Chronicles", ["1 Chronicles", "1 Chron", "1 Chr"]),
    ("2 Chronicles", ["2 Chronicles", "2 Chron", "2 Chr"]),
    ("Ezra", ["Ezra"]), ("Nehemiah", ["Nehemiah", "Neh"]),
    ("Esther", ["Esther", "Esth"]), ("Job", ["Job"]),
    ("Psalms", ["Psalms", "Psalm", "Ps", "Psa"]),
    ("Proverbs", ["Proverbs", "Prov"]),
    ("Ecclesiastes", ["Ecclesiastes", "Eccl", "Eccles"]),
    ("Song of Solomon", ["Song of Solomon", "Song of Songs", "Cant", "Canticles"]),
    ("Isaiah", ["Isaiah", "Isa"]), ("Jeremiah", ["Jeremiah", "Jer"]),
    ("Lamentations", ["Lamentations", "Lam"]),
    ("Ezekiel", ["Ezekiel", "Eze", "Ezek"]), ("Daniel", ["Daniel", "Dan"]),
    ("Hosea", ["Hosea", "Hos"]), ("Joel", ["Joel"]), ("Amos", ["Amos"]),
    ("Obadiah", ["Obadiah", "Obad"]), ("Jonah", ["Jonah"]),
    ("Micah", ["Micah", "Mic"]), ("Nahum", ["Nahum", "Nah"]),
    ("Habakkuk", ["Habakkuk", "Hab"]), ("Zephaniah", ["Zephaniah", "Zeph"]),
    ("Haggai", ["Haggai", "Hag"]), ("Zechariah", ["Zechariah", "Zech"]),
    ("Malachi", ["Malachi", "Mal"]),
    ("Matthew", ["Matthew", "Matt", "Mat"]), ("Mark", ["Mark"]),
    ("Luke", ["Luke"]), ("John", ["John"]), ("Acts", ["Acts"]),
    ("Romans", ["Romans", "Rom"]),
    ("1 Corinthians", ["1 Corinthians", "1 Cor"]),
    ("2 Corinthians", ["2 Corinthians", "2 Cor"]),
    ("Galatians", ["Galatians", "Gal"]), ("Ephesians", ["Ephesians", "Eph"]),
    ("Philippians", ["Philippians", "Phil"]),
    ("Colossians", ["Colossians", "Col"]),
    ("1 Thessalonians", ["1 Thessalonians", "1 Thess", "1 Thes"]),
    ("2 Thessalonians", ["2 Thessalonians", "2 Thess", "2 Thes"]),
    ("1 Timothy", ["1 Timothy", "1 Tim"]), ("2 Timothy", ["2 Timothy", "2 Tim"]),
    ("Titus", ["Titus"]), ("Philemon", ["Philemon", "Philem"]),
    ("Hebrews", ["Hebrews", "Heb"]), ("James", ["James", "Jas"]),
    ("1 Peter", ["1 Peter", "1 Pet"]), ("2 Peter", ["2 Peter", "2 Pet"]),
    ("1 John", ["1 John"]), ("2 John", ["2 John"]), ("3 John", ["3 John"]),
    ("Jude", ["Jude"]), ("Revelation", ["Revelation", "Rev"]),
]
ALIAS = {}
for canon, names in BOOKS:
    for n in names:
        ALIAS[n.lower()] = canon
        for roman, num in (("I ", "1 "), ("II ", "2 "), ("III ", "3 ")):
            if n.startswith(num):
                ALIAS[(roman + n[2:]).lower()] = canon
SCRIP_RE = re.compile(
    r"(?<![A-Za-z])((?:[123]|I{1,3})\s*)?([A-Z][a-z]+(?: of (?:Solomon|Songs))?)\.?\s+"
    r"(\d{1,3}):(\d{1,3})(?:\s*[-\u2013]\s*(\d{1,3}))?")
CONT_RE = re.compile(r"^\s*[;,]\s*(\d{1,3}):(\d{1,3})(?:\s*[-\u2013]\s*(\d{1,3}))?")
VLIST_RE = re.compile(r"^\s*,\s*(\d{1,3})(?![\d:])")
HAS_CV = re.compile(r"\d:\d")


def scripture_refs(text):
    out = []
    if not HAS_CV.search(text):
        return out
    for m in SCRIP_RE.finditer(text):
        num = m.group(1)
        if num:
            num = num.strip()
            num = {"I": "1", "II": "2", "III": "3"}.get(num, num) + " "
        canon = ALIAS.get(((num or "") + m.group(2)).lower())
        if not canon:
            continue
        ch, v1 = int(m.group(3)), int(m.group(4))
        v2 = int(m.group(5)) if m.group(5) else v1
        rest = text[m.end():m.end() + 200]
        vl = VLIST_RE.match(rest)
        while vl:
            v2 = max(v2, int(vl.group(1)))
            rest = rest[vl.end():]
            vl = VLIST_RE.match(rest)
        out.append((canon, ch, v1, max(v1, v2)))
        while True:
            c = CONT_RE.match(rest)
            if not c:
                break
            x, y = int(c.group(2)), int(c.group(3) or c.group(2))
            out.append((canon, int(c.group(1)), x, max(x, y)))
            rest = rest[c.end():]
    return [r for r in out if r[1] >= 1 and r[2] >= 1]     # misprints such as "Rev. 0:1" or "Joel 3:0"


# ---------------------------------------------------------------- pages
ROMAN = [(1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"), (50, "l"),
         (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")]


def roman_to_int(s):
    vals = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100, "d": 500, "m": 1000}
    n, prev = 0, 0
    for ch in reversed(s.lower()):
        v = vals[ch]
        n = n - v if v < prev else n + v
        prev = max(prev, v)
    return n


def int_to_roman(n):
    out = ""
    for v, sym in ROMAN:
        while n >= v:
            out += sym
            n -= v
    return out


def page_before(label):
    """The page before a page label: '5' -> '4', 'iv' -> 'iii'."""
    if label.isdigit():
        return str(int(label) - 1) if int(label) > 1 else None
    if re.fullmatch(r"[ivxlcdm]+", label, re.I):
        n = roman_to_int(label)
        return int_to_roman(n - 1) if n > 1 else None
    return None


PAGE_TEXT_RE = re.compile(r"^\s*\[?\s*([0-9]{1,4}[a-z]?|[ivxlcdm]{1,8})\s*\]?\s*$", re.I)


# ---------------------------------------------------------------- HTML -> blocks
class Block:
    __slots__ = ("kind", "tag", "cls", "parts", "notes", "anchors", "page_at_start", "ids", "attrs")

    def __init__(self, kind, tag, cls, attrs=None):
        self.kind, self.tag, self.cls = kind, tag, cls
        self.attrs = attrs or {}
        self.parts = []          # list of ("text", str, egw_flag) | ("page", label)
        self.notes = []          # note ids cited
        self.anchors = []        # ids defined inside (for notes)
        self.ids = []


class Extractor(HTMLParser):
    """Turns one XHTML file into a list of blocks and page events."""

    BLOCK_TAGS = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "table", "li", "blockquote", "pre", "dt", "dd"}

    def __init__(self, page_ids):
        super().__init__(convert_charrefs=True)
        self.page_ids = page_ids      # element id -> page label (from page-map)
        self.out = []                 # Block | ("page", label)
        self.cur = None
        self.depth = 0                # nesting depth inside current block
        self.stack = []               # (tag, flags) inside block
        self.skip_depth = 0           # inside pagebreak span or note marker
        self.capture_page = None      # collecting text of an old-style pagebreak span
        self.page_buf = ""
        self.non_egw = 0

    # helpers
    def _page(self, label):
        label = label.strip().strip("[]").strip()
        if not label:
            return
        if self.cur is not None:
            self.cur.parts.append(("page", label))
        else:
            self.out.append(("page", label))

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class", "") or ""
        eid = a.get("id")
        if eid and eid in self.page_ids and not ("pagebreak" in cls):
            self._page(self.page_ids[eid])
        if self.skip_depth:
            self.skip_depth += 1
            if eid and self.cur is not None:
                self.cur.anchors.append(eid)
            href = a.get("href", "")
            if tag == "a" and href.startswith("#") and self.cur is not None and getattr(self, "_sup_cls", None):
                self.cur.notes.append(href[1:])
            return
        if tag == "span" and "pagebreak" in cls.split():
            label = a.get("title")
            if label:
                self._page(label)
                self.skip_depth = 1
            else:
                self.capture_page = ""
                self.skip_depth = 1
            return
        if tag == "sup" and cls in ("chapterendnote", "bookendnote", "footnote"):
            self.skip_depth = 1
            self._sup_cls = cls
            return
        if self.cur is None:
            if tag in self.BLOCK_TAGS:
                kind = "head" if re.fullmatch(r"h\d", tag) else "para"
                self.cur = Block(kind, tag, cls, {k: v for k, v in a.items() if k.startswith("data-")})
                if eid:
                    self.cur.ids.append(eid)
                self.depth = 1
                self.non_egw = 0
            return
        self.depth += 1
        if eid:
            self.cur.anchors.append(eid)
        if tag == "a" and a.get("href", "").startswith("#") and cls in ("chapterendnote", "bookendnote", "footnote"):
            self.cur.notes.append(a["href"][1:])
        flag = 0
        if tag == "span" and "non-egw-comment" in cls:
            flag = 1
            self.non_egw += 1
        if tag in ("br",):
            self.cur.parts.append(("text", " ", self.non_egw > 0))
            self.depth -= 1
            return
        if tag in ("td", "th"):
            self.cur.parts.append(("text", " ", self.non_egw > 0))
        self.stack.append((tag, flag))

    def handle_startendtag(self, tag, attrs):
        a = dict(attrs)
        eid = a.get("id")
        if eid and eid in self.page_ids:
            self._page(self.page_ids[eid])
        if tag == "br" and self.cur is not None and not self.skip_depth:
            self.cur.parts.append(("text", " ", self.non_egw > 0))

    def handle_endtag(self, tag):
        if self.skip_depth:
            self.skip_depth -= 1
            if self.skip_depth == 0:
                self._sup_cls = None
            if self.skip_depth == 0 and self.capture_page is not None:
                m = PAGE_TEXT_RE.match(self.capture_page)
                if m:
                    self._page(m.group(1))
                self.capture_page = None
            return
        if self.cur is None:
            return
        self.depth -= 1
        if self.depth <= 0:
            self.out.append(self.cur)
            self.cur = None
            self.stack = []
            return
        if self.stack:
            t, flag = self.stack.pop()
            if flag:
                self.non_egw -= 1

    def handle_data(self, data):
        if self.skip_depth:
            if self.capture_page is not None:
                self.capture_page += data
            elif getattr(self, "_sup_cls", None):
                pass
            return
        if self.cur is not None:
            self.cur.parts.append(("text", data, self.non_egw > 0))


def block_text(parts):
    return re.sub(r"\s+", " ", "".join(p[1] for p in parts if p[0] == "text")).strip()


# ---------------------------------------------------------------- EPUB reading
def epub_spine(z):
    names = set(z.namelist())
    opf = None
    if "META-INF/container.xml" in names:
        m = re.search(r'full-path="([^"]+)"', z.read("META-INF/container.xml").decode("utf8", "replace"))
        if m and m.group(1) in names:
            opf = m.group(1)
    if not opf:
        opf = next((n for n in names if n.endswith(".opf")), None)
    if not opf:
        files = sorted(n for n in names if re.search(r"content\d+\.x?html$", n))
        return files, {}
    base = posixpath.dirname(opf)
    x = z.read(opf).decode("utf8", "replace")
    items = {}
    pagemap = None
    for it in re.findall(r"<item\b[^>]*>", x):
        iid = re.search(r'\bid="([^"]+)"', it)
        href = re.search(r'\bhref="([^"]+)"', it)
        if not (iid and href):
            continue
        path = posixpath.normpath(posixpath.join(base, html.unescape(href.group(1))))
        items[iid.group(1)] = path
        if "page-map" in it:
            pagemap = path
    spine = [items[i] for i in re.findall(r'<itemref\b[^>]*idref="([^"]+)"', x) if i in items]
    spine = [s for s in spine if s in names and not SKIP_FILES.search(s)]
    if not spine:
        spine = sorted(n for n in names if re.search(r"content\d+\.x?html$", n))
    page_ids = {}
    if pagemap and pagemap in names:
        pm = z.read(pagemap).decode("utf8", "replace")
        for name, href in re.findall(r'<page\b[^>]*name="([^"]+)"[^>]*href="([^"]+)"', pm):
            f, _, frag = href.partition("#")
            f = posixpath.normpath(posixpath.join(posixpath.dirname(pagemap), f))
            if frag:
                page_ids.setdefault(f, {})[frag] = name
    return spine, page_ids


def read_blocks(z, spine, page_ids):
    """Every block of the book in reading order, with ('file', path) markers."""
    for path in spine:
        try:
            x = z.read(path).decode("utf8", "replace")
        except KeyError:
            continue
        body = x.split("<body", 1)[-1]
        ex = Extractor(page_ids.get(path, {}))
        ex.feed("<body" + body)
        ex.close()
        yield ("file", path)
        for b in ex.out:
            yield b


def collect_notes(blocks):
    """Note id -> note text, for chapter/book end notes and footnotes."""
    notes = {}
    for b in blocks:
        if isinstance(b, Block) and b.kind == "para" and b.cls in NOTE_CLASSES:
            text = block_text(b.parts)
            text = re.sub(r"^\s*\d{1,4}[.)]?\s*", "", text).strip()
            for i in b.anchors + b.ids:
                notes[i] = text
    return notes


# ---------------------------------------------------------------- works with embedded references
def parse_embedded(w, blocks, writer, wid):
    """Works whose paragraphs carry their own reference and fields as data attributes
    (the Adventist Pioneers, written by apl2epub.py from the CD-ROM index)."""
    def num(v):
        return int(v) if v not in (None, "") and str(v).lstrip("-").isdigit() else None
    seq = n = 0
    for b in blocks:
        if not isinstance(b, Block) or b.kind != "para":
            continue
        text = block_text(b.parts)
        if not text:
            continue
        a = b.attrs
        seq += 1
        ref = a.get("data-ref") or None
        writer.add(wid, seq, ref, a.get("data-code") or (w["code"] if ref else None), num(a.get("data-page")),
                   a.get("data-plabel") or None, num(a.get("data-para")), a.get("data-date") or None,
                   a.get("data-heading") or None, a.get("data-sub") or None,
                   num(a.get("data-main")) if a.get("data-main") not in (None, "") else 1,
                   a.get("data-author") or None, text, None)
        n += 1 if ref else 0
    return n


# ---------------------------------------------------------------- one work
def parse_work(w, path, writer, wid, warn):
    z = zipfile.ZipFile(path)
    spine, page_ids = epub_spine(z)
    blocks = list(read_blocks(z, spine, page_ids))
    if w.get("refs") == "embedded":
        return parse_embedded(w, blocks, writer, wid), w.get("section") != "PERIODICALS"
    notes = collect_notes(blocks)
    code = w["code"]
    periodical = w.get("section") == "PERIODICALS"
    has_pages = any((isinstance(b, tuple) and b[0] == "page") or
                    (isinstance(b, Block) and any(p[0] == "page" for p in b.parts)) for b in blocks)
    if periodical:
        has_pages = False
    egw_lib = w.get("library") == "EGW"

    page = None                  # current page label
    first_marker = None          # first page label seen (to date text before it)
    section = chapter = sub = None
    editorial = False
    pdate = ptitle = issue_label = None
    items = []                   # every paragraph, in order, before references are given
    prefix = []                  # salutation waiting to join the next paragraph
    since_head = True            # a heading came after the last paragraph
    is_bio = w.get("library") == "BIO"

    def set_page(label):
        nonlocal page, first_marker
        page = label
        if first_marker is None:
            first_marker = label

    def ctx():
        if periodical:
            return {"heading": " ".join(x for x in (issue_label, ptitle) if x) or chapter,
                    "sub": sub, "issue": issue_label, "pdate": pdate}
        return {"heading": chapter or section, "sub": sub, "issue": None, "pdate": None}

    for b in blocks:
        if isinstance(b, tuple):
            if b[0] == "page":
                set_page(b[1])
            continue
        # a page marker before any text of the block: the block begins on that page
        for p in b.parts:
            if p[0] == "page":
                set_page(p[1])
                continue
            if p[1].strip():
                break
        start_page = page
        last_page = None
        for p in b.parts:
            if p[0] == "page":
                last_page = p[1]
        text = block_text(b.parts)
        try:
            if b.kind == "head":
                if not text:
                    continue
                since_head = True
                if periodical:
                    m = DATE_RE.match(text)
                    if m:
                        mon, day, year = m.groups()
                        issue_label = "%s %d, %s" % (mon, int(day), year)
                        pdate = "%s-%02d-%02d" % (year, MONTHS[mon], int(day))
                        ptitle = sub = None
                        rest = text[m.end():].strip(" .,-\u2014")
                        if rest:
                            ptitle = rest
                    elif b.tag == "h1" and YEAR_ONLY_RE.match(text):
                        pass
                    elif b.tag in ("h5", "h6"):
                        sub = text
                    else:
                        ptitle, sub = text, None
                else:
                    if b.tag == "h1":
                        section, chapter, sub = text, None, None
                    elif b.tag == "h2":
                        chapter, sub = text, None
                    else:
                        sub = text
                    if b.tag in ("h1", "h2"):
                        editorial = bool(EDITORIAL_HEAD_RE.match(text))
                continue
            if b.cls in NOTE_CLASSES or b.cls in SKIP_CLASSES:
                continue
            if not text or re.fullmatch(r"[\s*\u2022\u00b7.\u2014\-_=]+", text) or PAGE_TEXT_RE.match(text):
                continue
            if periodical and b.cls == "periodicalauthor":
                continue
            if b.cls in RULES["prefix"]:
                prefix.append(text)
                continue
            tparts = [p for p in b.parts if p[0] == "text" and p[1].strip()]
            all_non_egw = bool(tparts) and all(p[2] for p in tparts)
            main = 0 if (egw_lib and (editorial or all_non_egw or (periodical and not issue_label))) else 1
            src = "; ".join(dict.fromkeys(notes[n] for n in b.notes if n in notes)) or None
            prev = next((it for it in reversed(items) if it["numbered"]), None)
            # continuation of the paragraph before: noindent text, poem lines, a lone source line
            joinable = (b.cls in RULES["join"] and not (is_bio and b.cls == "standard-noindent")) \
                or (SOURCE_LINE_RE.match(text) and len(text) < 300)
            if joinable and prev is not None and not since_head and not prefix:
                prev["text"] += " " + text
                if src:
                    prev["src"] = "; ".join(x for x in (prev["src"], src) if x)
                prev["cls"] += "+" + b.cls
                continue
            if prefix:
                text = " ".join(prefix + [text])
                prefix.clear()
            numbered = b.cls not in RULES["unnumbered"]
            if b.cls == "devotionaltext" and SCRIPTURE_ONLY_RE.match(text):
                numbered = False      # the day's passage, e.g. "Genesis 1:26-31"
            items.append(dict(text=text, page=start_page, main=main, src=src, numbered=numbered,
                              cls=b.cls, **ctx()))
            if numbered:
                since_head = False
        finally:
            if last_page:
                set_page(last_page)

    # ---- give references
    if has_pages:
        before = page_before(first_marker) if first_marker else None
        for it in items:
            if it["page"] is None:
                it["page"] = before or first_marker or "1"
    count = Counter()
    seq = 0
    for it in items:
        seq += 1
        ref = rcode = para = pg = plabel = None
        if it["numbered"]:
            if periodical:
                if it["issue"]:
                    count[it["issue"]] += 1
                    para = count[it["issue"]]
                    ref, rcode = "%s, %s par. %d" % (code, it["issue"], para), code
            elif has_pages:
                plabel = it["page"]
                count[plabel] += 1
                para = count[plabel]
                ref, rcode = "%s %s.%d" % (code, plabel, para), code
                pg = int(plabel) if plabel.isdigit() else None
            else:
                count["\u00b6"] += 1
                para = count["\u00b6"]
                ref, rcode, pg = "%s \u00b6%d" % (code, para), code, para
        else:
            rcode = code
            if has_pages:
                plabel = it["page"]
                pg = int(plabel) if plabel.isdigit() else None
        src = ("cls=%s" % it["cls"]) if DEBUG_CLS else it["src"]
        writer.add(wid, seq, ref, rcode, pg, plabel, para, it["pdate"], it["heading"], it["sub"],
                   it["main"], None, it["text"], src)
    return sum(1 for it in items if it["numbered"]), has_pages


# ---------------------------------------------------------------- Webster 1828
def parse_webster(path, writer):
    z = zipfile.ZipFile(path)
    spine, _ = epub_spine(z)
    n = 0
    head = None
    buf = []

    def flush():
        nonlocal n
        if head and buf:
            text = " ".join(buf)
            pos = None
            m = re.match(r"^\s*,?\s*(?:(?:part|pp|ppr|pret)\.?,?\s*)*([a-z]{1,6}\.(?:\s?[a-z]{1,6}\.)*)", text)
            if m:
                pos = m.group(1)
            writer.webster.append((len(writer.webster) + 1, head, pos, text))
            n += 1

    for b in read_blocks(z, spine, {}):
        if not isinstance(b, Block):
            continue
        text = block_text(b.parts)
        if not text:
            continue
        if b.kind == "head":
            flush()
            m = WEB_HEAD_RE.match(text.strip())
            if m:
                head = m.group(1).strip()
                rest = m.group(2).strip().lstrip(",").strip()
                buf = [rest] if rest else []
            else:
                head, buf = text.strip(), []
        else:
            buf.append(text)
    flush()
    return n


WEB_HEAD_RE = re.compile(r"^([A-Z][A-Z'\-]*(?:[ -][A-Z][A-Z'\-]*)*)(?=[,.\s\[]|$)(.*)$", re.S)


# ---------------------------------------------------------------- writer
class Writer:
    def __init__(self, dst):
        if os.path.exists(dst):
            os.remove(dst)
        self.db = sqlite3.connect(dst)
        self.db.executescript("""
        PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;
        CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE works(id INTEGER PRIMARY KEY, code TEXT, title TEXT, year INTEGER,
            section TEXT, subgroup TEXT, library TEXT, author TEXT, n_paras INTEGER DEFAULT 0,
            file TEXT, cited_by TEXT);
        CREATE TABLE paras(id INTEGER PRIMARY KEY, work_id INTEGER, seq INTEGER,
            ref TEXT, ref_code TEXT, page INTEGER, page_label TEXT, para INTEGER, pdate TEXT,
            heading TEXT, subheading TEXT, main INTEGER, author TEXT, text TEXT, source TEXT);
        CREATE TABLE scripture(para_id INTEGER, book TEXT, chapter INTEGER, v1 INTEGER, v2 INTEGER);
        CREATE TABLE topics(id INTEGER PRIMARY KEY, name TEXT, n_lines INTEGER);
        CREATE TABLE topic_lines(id INTEGER PRIMARY KEY, topic_id INTEGER, seq INTEGER,
            entry TEXT, refs TEXT, supplement INTEGER);
        CREATE TABLE sindex(id INTEGER PRIMARY KEY, book TEXT, chapter INTEGER, v1 INTEGER, v2 INTEGER,
            label TEXT, note TEXT, refs TEXT);
        CREATE TABLE biblio(id INTEGER PRIMARY KEY, section TEXT, title TEXT, details TEXT, code TEXT);
        CREATE TABLE webster(id INTEGER PRIMARY KEY, headword TEXT, pos TEXT, text TEXT);
        """)
        self.works, self.rows, self.srows, self.webster = [], [], [], []
        self.pid = 0

    def new_work(self, code, title, year, section, library, author, file):
        wid = len(self.works) + 1
        self.works.append([wid, code, title, year, section, None, library, author, 0, file, None])
        return wid

    def add(self, work_id, seq, ref, code, page, plabel, para, pdate, heading, sub, main, author, text, source):
        self.pid += 1
        self.rows.append((self.pid, work_id, seq, ref, code, page, plabel, para, pdate,
                          heading, sub, main, author, text, source))

    def end_work(self):
        if len(self.rows) >= 20000:
            self._flush_rows()

    def _flush_rows(self):
        for r in self.rows:
            for b in scripture_refs(r[13]):
                self.srows.append((r[0],) + b)
        self.db.executemany("INSERT INTO paras VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", self.rows)
        self.db.executemany("INSERT INTO scripture VALUES (?,?,?,?,?)", self.srows)
        self.rows, self.srows = [], []

    def finish(self, meta):
        self._flush_rows()
        db = self.db
        db.executemany("INSERT INTO works VALUES (?,?,?,?,?,?,?,?,?,?,?)", self.works)
        db.executemany("INSERT INTO webster VALUES (?,?,?,?)", self.webster)
        db.executescript("""
        CREATE INDEX paras_work ON paras(work_id, seq);
        UPDATE works SET n_paras=(SELECT count(*) FROM paras p WHERE p.work_id=works.id);
        DELETE FROM works WHERE n_paras=0;
        CREATE INDEX paras_ref ON paras(ref_code, page, para);
        CREATE INDEX paras_plabel ON paras(ref_code, page_label, para);
        CREATE INDEX paras_refstr ON paras(ref);
        CREATE INDEX paras_date ON paras(ref_code, pdate, para);
        CREATE INDEX paras_head ON paras(work_id, heading);
        CREATE INDEX scrip_idx ON scripture(book, chapter, v1, v2);
        CREATE INDEX scrip_para ON scripture(para_id);
        CREATE INDEX works_code ON works(code);
        CREATE INDEX topics_name ON topics(name COLLATE NOCASE);
        CREATE INDEX topic_lines_t ON topic_lines(topic_id, seq);
        CREATE INDEX sindex_bcv ON sindex(book, chapter, v1, v2);
        CREATE INDEX webster_hw ON webster(headword COLLATE NOCASE);
        CREATE VIRTUAL TABLE topic_fts USING fts5(entry, content='topic_lines',
            content_rowid='id', tokenize='unicode61 remove_diacritics 2');
        CREATE VIRTUAL TABLE webster_fts USING fts5(headword, text, content='webster',
            content_rowid='id', tokenize='unicode61 remove_diacritics 2');
        INSERT INTO webster_fts(rowid, headword, text) SELECT id, headword, text FROM webster;
        CREATE VIRTUAL TABLE paras_fts USING fts5(text, content='paras',
            content_rowid='id', tokenize='unicode61 remove_diacritics 2');
        INSERT INTO paras_fts(rowid, text) SELECT id, text FROM paras;
        INSERT INTO paras_fts(paras_fts) VALUES('optimize');
        """)
        for k, v in meta.items():
            db.execute("INSERT INTO meta VALUES(?, ?)", (k, str(v)))
        db.commit()
        db.execute("VACUUM")
        db.close()


# ---------------------------------------------------------------- main
def main(argv):
    only = None
    out = os.path.join(HERE, "egw2.sqlite")
    if "--only" in argv:
        only = set(argv[argv.index("--only") + 1].split(","))
    if "--out" in argv:
        out = argv[argv.index("--out") + 1]
    cat = json.load(open(os.path.join(HERE, "works.json"), encoding="utf8"))
    tmp = out + ".new"
    w = Writer(tmp)
    warn, t0 = [], time.time()
    stats = Counter()
    skipped, missing_apl = [], 0
    for e in cat:
        if only and e["code"] not in only:
            continue
        path = os.path.join(DATA, e["file"])
        if e["code"] == "NWAD" and not e.get("skip_webster"):
            if os.path.exists(path):
                n = parse_webster(path, w)
                print("  Webster 1828: %d entries" % n)
            continue
        if e.get("skip"):
            skipped.append("%s (%s)" % (e["file"], e["skip"]))
            continue
        if not os.path.exists(path):
            if e.get("refs") == "embedded":
                missing_apl += 1
            else:
                skipped.append("%s (file missing)" % e["file"])
            continue
        title = e.get("title") or e["code"]
        if e.get("year") and not re.search(r"\(\d{4}", title):
            title = "%s (%s)" % (title, e["year"])
        wid = w.new_work(e["code"], title, e.get("year"), e.get("section"), e.get("library"),
                         e.get("author"), e["file"])
        try:
            n, paged = parse_work(e, path, w, wid, warn)
        except Exception as ex:   # keep going; report at the end
            warn.append("%s: %r" % (e["file"], ex))
            continue
        w.end_work()
        w.works[wid - 1][10] = ("embedded" if e.get("refs") == "embedded" else
                                "date" if e.get("section") == "PERIODICALS" else ("page" if paged else "paragraph"))
        stats[e.get("library")] += n
    w.finish({"source": "EPUB books from egwwritings.org (Ellen G. White Estate)" +
              (" and the Words of the Adventist Pioneers (EGW Research 2008 CD-ROM)" if stats.get("APL") else "") +
              ", data/",
              "built": time.strftime("%Y-%m-%d %H:%M"), "schema": SCHEMA})
    if os.path.exists(out):
        os.remove(out)
    os.replace(tmp, out)
    print("Built %s in %.0fs" % (out, time.time() - t0))
    for k, v in sorted(stats.items()):
        print("  %-5s %8d paragraphs" % (k, v))
    if missing_apl:
        print("Not built: %d Adventist Pioneer EPUBs (apl_*.epub) are not in data/. Make them from the "
              "egw-research index with: python apl2epub.py ../egw-research-mcp-server/egw.sqlite" % missing_apl)
    if skipped:
        print("Skipped %d files:" % len(skipped))
        for s in skipped:
            print("  " + s)
    if warn:
        print("Warnings:")
        for s in warn[:50]:
            print("  " + s)


if __name__ == "__main__":
    main(sys.argv[1:])
