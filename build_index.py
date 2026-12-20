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


# Verses in each chapter (KJV versification: 66 books, 1,189 chapters, 31,102 verses), so a verse list
# such as "Ex. 20:18, 241" stops at the chapter's last verse instead of taking a page number as a verse.
VERSES = {b: [int(n) for n in s.split(",")] for b, s in {
    "Genesis": "31,25,24,26,32,22,24,22,29,32,32,20,18,24,21,16,27,33,38,18,34,24,20,67,34,35,46,22,35,43,55,32,20,31,29,43,36,30,23,23,57,38,34,34,28,34,31,22,33,26",
    "Exodus": "22,25,22,31,23,30,25,32,35,29,10,51,22,31,27,36,16,27,25,26,36,31,33,18,40,37,21,43,46,38,18,35,23,35,35,38,29,31,43,38",
    "Leviticus": "17,16,17,35,19,30,38,36,24,20,47,8,59,57,33,34,16,30,37,27,24,33,44,23,55,46,34",
    "Numbers": "54,34,51,49,31,27,89,26,23,36,35,16,33,45,41,50,13,32,22,29,35,41,30,25,18,65,23,31,40,16,54,42,56,29,34,13",
    "Deuteronomy": "46,37,29,49,33,25,26,20,29,22,32,32,18,29,23,22,20,22,21,20,23,30,25,22,19,19,26,68,29,20,30,52,29,12",
    "Joshua": "18,24,17,24,15,27,26,35,27,43,23,24,33,15,63,10,18,28,51,9,45,34,16,33",
    "Judges": "36,23,31,24,31,40,25,35,57,18,40,15,25,20,20,31,13,31,30,48,25",
    "Ruth": "22,23,18,22",
    "1 Samuel": "28,36,21,22,12,21,17,22,27,27,15,25,23,52,35,23,58,30,24,42,15,23,29,22,44,25,12,25,11,31,13",
    "2 Samuel": "27,32,39,12,25,23,29,18,13,19,27,31,39,33,37,23,29,33,43,26,22,51,39,25",
    "1 Kings": "53,46,28,34,18,38,51,66,28,29,43,33,34,31,34,34,24,46,21,43,29,53",
    "2 Kings": "18,25,27,44,27,33,20,29,37,36,21,21,25,29,38,20,41,37,37,21,26,20,37,20,30",
    "1 Chronicles": "54,55,24,43,26,81,40,40,44,14,47,40,14,17,29,43,27,17,19,8,30,19,32,31,31,32,34,21,30",
    "2 Chronicles": "17,18,17,22,14,42,22,18,31,19,23,16,22,15,19,14,19,34,11,37,20,12,21,27,28,23,9,27,36,27,21,33,25,33,27,23",
    "Ezra": "11,70,13,24,17,22,28,36,15,44",
    "Nehemiah": "11,20,32,23,19,19,73,18,38,39,36,47,31",
    "Esther": "22,23,15,17,14,14,10,17,32,3",
    "Job": "22,13,26,21,27,30,21,22,35,22,20,25,28,22,35,22,16,21,29,29,34,30,17,25,6,14,23,28,25,31,40,22,33,37,16,33,24,41,30,24,34,17",
    "Psalms": "6,12,8,8,12,10,17,9,20,18,7,8,6,7,5,11,15,50,14,9,13,31,6,10,22,12,14,9,11,12,24,11,22,22,28,12,40,22,13,17,13,11,5,26,17,11,9,14,20,23,19,9,6,7,23,13,11,11,17,12,8,12,11,10,13,20,7,35,36,5,24,20,28,23,10,12,20,72,13,19,16,8,18,12,13,17,7,18,52,17,16,15,5,23,11,13,12,9,9,5,8,28,22,35,45,48,43,13,31,7,10,10,9,8,18,19,2,29,176,7,8,9,4,8,5,6,5,6,8,8,3,18,3,3,21,26,9,8,24,13,10,7,12,15,21,10,20,14,9,6",
    "Proverbs": "33,22,35,27,23,35,27,36,18,32,31,28,25,35,33,33,28,24,29,30,31,29,35,34,28,28,27,28,27,33,31",
    "Ecclesiastes": "18,26,22,16,20,12,29,17,18,20,10,14",
    "Isaiah": "31,22,26,6,30,13,25,22,21,34,16,6,22,32,9,14,14,7,25,6,17,25,18,23,12,21,13,29,24,33,9,20,24,17,10,22,38,22,8,31,29,25,28,28,25,13,15,22,26,11,23,15,12,17,13,12,21,14,21,22,11,12,19,12,25,24",
    "Jeremiah": "19,37,25,31,31,30,34,22,26,25,23,17,27,22,21,21,27,23,15,18,14,30,40,10,38,24,22,17,32,24,40,44,26,22,19,32,21,28,18,16,18,22,13,30,5,28,7,47,39,46,64,34",
    "Lamentations": "22,22,66,22,22",
    "Ezekiel": "28,10,27,17,17,14,27,18,11,22,25,28,23,23,8,63,24,32,14,49,32,31,49,27,17,21,36,26,21,26,18,32,33,31,15,38,28,23,29,49,26,20,27,31,25,24,23,35",
    "Daniel": "21,49,30,37,31,28,28,27,27,21,45,13",
    "Hosea": "11,23,5,19,15,11,16,14,17,15,12,14,16,9",
    "Joel": "20,32,21",
    "Amos": "15,16,15,13,27,14,17,14,15",
    "Obadiah": "21",
    "Jonah": "17,10,10,11",
    "Micah": "16,13,12,13,15,16,20",
    "Nahum": "15,13,19",
    "Habakkuk": "17,20,19",
    "Zephaniah": "18,15,20",
    "Haggai": "15,23",
    "Zechariah": "21,13,10,14,11,15,14,23,17,12,17,14,9,21",
    "Malachi": "14,17,18,6",
    "Matthew": "25,23,17,25,48,34,29,34,38,42,30,50,58,36,39,28,27,35,30,34,46,46,39,51,46,75,66,20",
    "Mark": "45,28,35,41,43,56,37,38,50,52,33,44,37,72,47,20",
    "Luke": "80,52,38,44,39,49,50,56,62,42,54,59,35,35,32,31,37,43,48,47,38,71,56,53",
    "John": "51,25,36,54,47,71,53,59,41,42,57,50,38,31,27,33,26,40,42,31,25",
    "Acts": "26,47,26,37,42,15,60,40,43,48,30,25,52,28,41,40,34,28,41,38,40,30,35,27,27,32,44,31",
    "Romans": "32,29,31,25,21,23,25,39,33,21,36,21,14,23,33,27",
    "1 Corinthians": "31,16,23,21,13,20,40,13,27,33,34,31,13,40,58,24",
    "2 Corinthians": "24,17,18,18,21,18,16,24,15,18,33,21,14",
    "Galatians": "24,21,29,31,26,18",
    "Ephesians": "23,22,21,32,33,24",
    "Philippians": "30,30,21,23",
    "Colossians": "29,23,25,18",
    "1 Thessalonians": "10,20,13,18,28",
    "2 Thessalonians": "12,17,18",
    "1 Timothy": "20,15,16,16,25,21",
    "2 Timothy": "18,26,17,22",
    "Titus": "16,15,15",
    "Philemon": "25",
    "Hebrews": "14,18,19,16,14,20,28,13,28,39,40,29,25",
    "James": "27,26,18,17,20",
    "1 Peter": "25,25,22,19,14",
    "2 Peter": "21,22,18",
    "1 John": "10,29,24,21,21",
    "2 John": "13",
    "3 John": "14",
    "Jude": "25",
    "Revelation": "20,29,22,11,14,17,17,13,21,11,19,17,18,20,8,21,18,24,21,15,27,21",
    "Song of Solomon": "17,17,11,16,16,13,13,14",
}.items()}


def last_verse(book, chapter):
    v = VERSES.get(book)
    return v[chapter - 1] if v and 1 <= chapter <= len(v) else None


VERSE_HEAD_RE = re.compile(r"^(.+?), (?:Chapter|Psalm) (\d+)\b")
VERSE_LEAD_RE = re.compile(r"^(\d{1,3}(?:\s*[-\u2013]\s*\d{1,3})?(?:\s*,\s*\d{1,3}(?:\s*[-\u2013]\s*\d{1,3})?)*)(?=\.|\s*\(|\s+[A-Z])")
VERSE_PART_RE = re.compile(r"(\d{1,3})(?:\s*[-\u2013]\s*(\d{1,3}))?")

# Works whose text runs footnote numbers into the verse ("Matthew 28:99" = 28:9, note 9): there two
# digits past the chapter's end are split too.
NOTES_RUN_IN = {"CIS"}


def scripture_refs(text, notes_run_in=False):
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
        last = last_verse(canon, ch)
        if last and v1 > last:
            # A footnote number or a lost hyphen run into the verse: "John 19:3414" (verse 34, note 14),
            # "Isa. 13:911" (13:9-11). With three or more digits, keep the longest leading part that is
            # a verse of the chapter; two digits past the end are left as printed (often the author's slip).
            run = re.match(r"\d+", text[m.start(4):]).group()
            if len(run) >= (2 if notes_run_in else 3):
                for k in range(len(run) - 1, 0, -1):
                    if 1 <= int(run[:k]) <= last:
                        v1 = v2 = int(run[:k])
                        break
        elif last and v1 <= last < v2:
            s2 = str(v2)
            span = [(int(s2[:k]), int(s2[k:])) for k in range(1, len(s2))]
            span = [(c2, x) for c2, x in span if c2 == ch + 1 and 1 <= x <= (last_verse(canon, c2) or 0)]
            if span:          # "2 Kings 6:24-720": 6:24 to 7:20, the second colon lost
                out.append((canon, span[0][0], 1, span[0][1]))
                v2 = last
            else:             # "Ex. 20:18-241": verses 18-24 and footnote 1; else to the chapter's end
                while len(s2) > 1 and int(s2) > last:
                    s2 = s2[:-1]
                v2 = int(s2) if v1 < int(s2) <= last else last
        rest = text[m.end():m.end() + 200]
        vl = VLIST_RE.match(rest)
        while vl and (last is None or int(vl.group(1)) <= last):   # a list of verses, not a page number
            v2 = max(v2, int(vl.group(1)))
            rest = rest[vl.end():]
            vl = VLIST_RE.match(rest)
        out.append((canon, ch, v1, max(v1, v2)))
        while True:
            c = CONT_RE.match(rest)
            if not c:
                break
            x, y = int(c.group(2)), int(c.group(3) or c.group(2))
            last2 = last_verse(canon, int(c.group(1)))
            if last2 and x <= last2 < y:
                s2 = str(y)
                while len(s2) > 1 and int(s2) > last2:
                    s2 = s2[:-1]
                y = int(s2) if x < int(s2) <= last2 else last2
            out.append((canon, int(c.group(1)), x, max(x, y)))
            rest = rest[c.end():]
    return [r for r in out if r[1] >= 1 and r[2] >= 1]     # misprints such as "Rev. 0:1" or "Joel 3:0"


# Bible citations misprinted in the source, by paragraph reference: (as printed, as meant). Only the
# Bible-citation index uses the correction; the paragraph's text stays as the source prints it.
# (The CD-ROM's "Rev. 0:1" in 1905 SNH, SSP 101.2 reads "Revelation 5:1" in the site's text, which the
# Pioneer books now come from.)
SCRIPTURE_FIXES = {
    # quotes Joel 3:9 ("Prepare war, wake up the mighty men"), 3:11 and 3:16
    "December 20, 1898 ATJ, ARSH 824.2": ("Joel 3:0=16", "Joel 3:9-16"),
    # Jones's own earlier printing of this sentence reads "Rom. 13:9" (January 16, 1889 ATJ, TTL 1.13)
    "February 13, 1889 ATJ, AMS 27.10": ("Rom. 13:0", "Rom. 13:9"),
    # the sanctuary as "a figure" is Heb. 9:9, cited again in the next sentence
    "July 20, 1888 ATJ, SITI 441.17": ("Heb. 9:0, 11, 23", "Heb. 9:9, 11, 23"),
}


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
    (the Adventist Pioneers, written by apl2epub.py from the CD-ROM index, and Ellen White's
    Letters and Manuscripts, written by ltms2epub.py from the White Estate's content packages).
    Footnotes (class "footnote") are notes on a paragraph, not paragraphs of their own. Works marked
    "notes": "sources" (the White Estate's titles written by site2epub.py) take their notes as the
    paragraph's source, as section 5's books do, and Ellen White's text its printed source too. Works
    marked "notes": "inline" (the Pioneers refreshed from the site by aplsite2epub.py) keep their notes
    in the paragraph's text, "[Note: ...]", as the CD-ROM printed them, so they can still be searched."""
    def num(v):
        return int(v) if v not in (None, "") and str(v).lstrip("-").isdigit() else None
    notes = collect_notes(blocks) if w.get("notes") in ("sources", "inline") else {}
    inline = w.get("notes") == "inline"
    egw_lib = w.get("library") == "EGW"
    seq = n = 0
    for b in blocks:
        if not isinstance(b, Block) or b.kind != "para" or b.cls in NOTE_CLASSES:
            continue
        text = block_text(b.parts)
        if not text:
            continue
        a = b.attrs
        seq += 1
        ref = a.get("data-ref") or None
        main = num(a.get("data-main")) if a.get("data-main") not in (None, "") else 1
        src = None
        if inline:
            text += "".join(" [Note: %s]" % t for t in dict.fromkeys(notes[i] for i in b.notes if i in notes))
        elif notes:
            src = "; ".join(dict.fromkeys(notes[i] for i in b.notes if i in notes)) or None
            if not src and egw_lib and main:
                src = inline_source(text)
        writer.add(wid, seq, ref, a.get("data-code") or (w["code"] if ref else None), num(a.get("data-page")),
                   a.get("data-plabel") or None, num(a.get("data-para")), a.get("data-date") or None,
                   a.get("data-heading") or None, a.get("data-sub") or None, main,
                   a.get("data-author") or None, text, src)
        n += 1 if ref else 0
    return n


# ---------------------------------------------------------------- one work
# ---------------------------------------------------------------- sources printed in the text
# Compilations often print the source at the end of the paragraph itself, after a dash:
# "...the steady tread of the events.—Testimonies for the Church 7:14 (1902)." The EPUB then has
# no separate source note, so the trailing citation is taken as the paragraph's source.
SRC_TAIL_RE = re.compile(r"(?:\u2014|--)\s*([^\u2014]{3,220}?)[\s.]*$")
SRC_HEADS_FIXED = [
    "Letter", "Lt", "Manuscript", "Ms", "MS", "Testimonies", "Testimony", "Selected Messages",
    "Manuscript Releases", "Unpublished Testimonies", "Special Testimonies", "The S.D.A. Bible Commentary",
    "S.D.A. Bible Commentary", "SDA Bible Commentary", "The SDA Bible Commentary",
    "The Seventh-day Adventist Bible Commentary", "Seventh-day Adventist Bible Commentary",
    "Review and Herald", "The Review and Herald", "Advent Review", "Signs of the Times",
    "The Signs of the Times", "Youth's Instructor", "The Youth's Instructor", "Bible Echo", "The Bible Echo",
    "General Conference Bulletin", "General Conference Daily Bulletin", "The General Conference Bulletin",
    "Pacific Union Recorder", "Australasian Union Conference Record", "Union Conference Record",
    "Southern Watchman", "The Southern Watchman", "Health Reformer", "The Health Reformer",
    "Medical Missionary", "The Medical Missionary", "Christian Educator", "The Christian Educator",
    "Gospel Herald", "The Gospel Herald", "Atlantic Union Gleaner", "Lake Union Herald", "Present Truth",
    "The Present Truth", "Sermons and Talks", "Diary", "Spalding and Magan", "Notebook Leaflets",
    "The Paulson Collection", "Paulson Collection", "Life Sketches", "Historical Sketches", "Spiritual Gifts",
    "Spirit of Prophecy", "The Spirit of Prophecy", "Testimonies to Ministers", "Ellen G. White Letter",
    "Ellen G. White Manuscript", "Pamphlet", "Special Instruction", "The Watchman", "Indiana Reporter",
    "Kansas Worker", "Southern Review", "Northern Union Reporter", "Canadian Union Messenger",
    "Pacific Health Journal", "Good Health", "Life and Health", "The Church Officers' Gazette",
    "How to Live", "Mount of Blessing", "Thoughts From the Mount of Blessing", "Counsels to Teachers",
    "Counsels to Editors", "Sabbath-School Worker", "The Sabbath-School Worker", "Unpub.", "Unpublished",
    "R. & H.", "R. and H.", "R. & H", "Review", "Signs", "Y. I.", "P.C.", "Paulson", "\u201cTestimony",
    "Redemption", "Educational Messenger", "The Educational Messenger", "Bible Training School",
    "Christian Education", "Special Testimonies to Ministers", "General Conference Daily Bulletin",
    "Australasian) Union Conference Record",
]
SRC_HEADS = set()
SRC_HEADS_SORTED = []
SRC_CODES = set()
BIBLE_HEAD_RE = None


def setup_inline_sources(catalog):
    """Book titles and codes from works.json that a printed source can start with."""
    global BIBLE_HEAD_RE
    heads = set(SRC_HEADS_FIXED)
    for e in catalog:
        if e.get("library") != "EGW":
            continue
        t = e.get("title") or ""
        t = re.sub(r"\s*\[[^\]]*\]", "", t)
        t = re.sub(r"\s*\((?:\d{4}|c\. ?\d{4})[^)]*\)", "", t).strip()
        t = t.replace("\u2019", "'")
        if len(t) >= 4:
            heads.add(t)
            if t.startswith("The "):
                heads.add(t[4:])
            else:
                heads.add("The " + t)
            heads.add(re.sub(r",? vol(?:ume)?\.? .*$", "", t, flags=re.I))
        if e.get("code") and re.search(r"[A-Za-z]", e["code"]):
            SRC_CODES.add(e["code"])
    SRC_HEADS.clear()
    SRC_HEADS.update(h.lower() for h in heads if len(h) >= 4 or h in ("Lt", "Ms", "MS"))
    SRC_HEADS_SORTED[:] = sorted(SRC_HEADS, key=len, reverse=True)
    names = sorted({n for _, al in BOOKS for n in al}, key=len, reverse=True)
    BIBLE_HEAD_RE = re.compile(r"^(?:See |Compare |Cf\. )?(?:%s)\.? \d" % "|".join(re.escape(n) for n in names))


# The Bible Commentary's Ellen G. White comments, Lift Him Up and a few others print the source in
# parentheses at the end instead: "...would not longer restrain Himself (MS 15, 1906)." The same tests
# apply to what is inside the parentheses, so "(Psalm 119:126)." is still not taken for a source.
SRC_PAREN_RE = re.compile(r"\(([^()]{3,200})\)[\s.?!\u201d\"]*$")


def inline_source(text, paren=False):
    """The source printed after a dash at the end of a paragraph (or, with paren, in parentheses
    at its end), or None."""
    src = dash_source(text)
    if src is None and paren and text.rstrip().rstrip(".?!\u201d\" ").endswith(")"):
        m = SRC_PAREN_RE.search(text)
        if m:
            src = dash_source("\u2014" + m.group(1))
    return src


def dash_source(text):
    """The source printed after a dash at the end of a paragraph, or None."""
    if "\u2014" not in text and "--" not in text:
        return None
    m = SRC_TAIL_RE.search(text)
    if not m:
        return None
    tail = m.group(1).strip()
    if tail.startswith("(") and tail.endswith(")"):
        tail = tail[1:-1].strip()
    tail = tail.rstrip(" .")
    if not re.search(r"\d", tail) or len(tail) > 200:
        return None
    if tail.count("(") != tail.count(")") or tail.count("[") != tail.count("]"):
        return None
    norm = tail.replace("\u2019", "'")
    norm = re.sub(r"^(?:1[89]\d\d|19\d\d), ", "", norm)      # "1904, Testimonies for the Church 8:174"
    norm = norm.lstrip("[(")                                 # "[Christian Temperance ..., 41] Counsels on Health, 107"
    norm = re.sub(r"^From ", "", norm)                       # "From The Review and Herald, August 21, 1894"
    if not norm[:1].isupper() and not norm[:1].isdigit() and not norm.startswith("\u201c"):
        return None
    if BIBLE_HEAD_RE is not None and BIBLE_HEAD_RE.match(norm):
        return None
    cm = re.match(r"^(\d?[A-Za-z][A-Za-z0-9]{0,6}),? \d", norm)
    if cm and cm.group(1) in SRC_CODES:
        return tail
    low = norm.lower()
    for h in SRC_HEADS_SORTED:
        if low.startswith(h) and (len(low) == len(h) or h.endswith(".") or low[len(h)] in " ,.:;\u201d\"]"):
            return tail
    return None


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
    join_heads = w.get("headings") == "section+chapter"   # chapters restart in every section

    def set_page(label):
        nonlocal page, first_marker
        page = label
        if first_marker is None:
            first_marker = label

    def ctx():
        if periodical:
            return {"heading": " ".join(x for x in (issue_label, ptitle) if x) or chapter,
                    "sub": sub, "issue": issue_label, "pdate": pdate}
        if join_heads and section and chapter:     # "Genesis, Chapter 3" (SDA Bible Commentary)
            return {"heading": "%s, %s" % (section, chapter), "sub": sub, "issue": None, "pdate": None}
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
        src = ("cls=%s" % it["cls"]) if DEBUG_CLS else \
            (it["src"] or (inline_source(it["text"], paren=not periodical and w.get("section") != "LETTERS AND MANUSCRIPTS")
                          if egw_lib and it["main"] else None))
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

WEBSTER_FULL = "webster1828.jsonl.gz"


def load_webster_full(path, writer):
    """The whole dictionary, copied from the EGW Research CD-ROM by webster_from_cdrom.py."""
    import gzip
    n = 0
    with gzip.open(path, "rt", encoding="utf8") as fh:
        for line in fh:
            e = json.loads(line)
            writer.webster.append((len(writer.webster) + 1, e["headword"], e.get("pos"), e["text"]))
            n += 1
    return n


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
        self.fixed = set()             # SCRIPTURE_FIXES applied
        self.verse_works = set()       # work ids whose comments are headed by verse numbers
        self._verse = None             # (work, heading, [(book, chapter, v1, v2)]) of the comment in progress
        self.pid = 0

    def new_work(self, code, title, year, section, library, author, file):
        wid = len(self.works) + 1
        self.works.append([wid, code, title, year, section, None, library, author, 0, file, None])
        return wid

    def add(self, work_id, seq, ref, code, page, plabel, para, pdate, heading, sub, main, author, text, source):
        self.pid += 1
        self.rows.append((self.pid, work_id, seq, ref, code, page, plabel, para, pdate,
                          heading, sub, main, author, text, source))

    def commented_verses(self, wid, heading, text):
        """The verses a Bible-commentary paragraph comments on: its heading names the book and chapter
        ("Genesis, Chapter 3", "Psalms, Psalm 104") and the comment opens with the verse numbers
        ("15.", "1-3, 14 (Philippians 2:5-8)"); the paragraphs after it continue the same comment."""
        m = VERSE_HEAD_RE.match(heading or "")
        canon = ALIAS.get(m.group(1).lower()) if m else None
        if not canon:
            self._verse = None
            return []
        ch = int(m.group(2))
        last = last_verse(canon, ch)
        lead = VERSE_LEAD_RE.match(text)
        if lead and last:
            out = []
            for a, b in VERSE_PART_RE.findall(lead.group(1)):
                v1, v2 = int(a), int(b or a)
                if 1 <= v1 <= last:
                    out.append((canon, ch, v1, min(max(v1, v2), last)))
            if out:
                self._verse = (wid, heading, out)
                return out
        if self._verse and self._verse[:2] == (wid, heading):
            return self._verse[2]
        return []

    def end_work(self):
        if len(self.rows) >= 20000:
            self._flush_rows()

    def _flush_rows(self):
        for r in self.rows:
            text = r[13]
            fix = SCRIPTURE_FIXES.get(r[3])
            if fix and fix[0] in text:
                text = text.replace(fix[0], fix[1])
                self.fixed.add(r[3])
            for b in scripture_refs(text, self.works[r[1] - 1][1] in NOTES_RUN_IN):
                self.srows.append((r[0],) + b)
            if r[1] in self.verse_works and r[3]:
                for b in self.commented_verses(r[1], r[9], r[13]):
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
    setup_inline_sources(cat)
    tmp = out + ".new"
    w = Writer(tmp)
    warn, t0 = [], time.time()
    stats = Counter()
    skipped, missing_apl, missing_ltms = [], 0, 0
    for e in cat:
        if only and e["code"] not in only:
            continue
        path = os.path.join(DATA, e["file"])
        if e["code"] == "NWAD" and not e.get("skip_webster"):
            full = os.path.join(DATA, WEBSTER_FULL)
            if os.path.exists(full):
                n = load_webster_full(full, w)
                print("  Webster 1828: %d entries (whole dictionary, from %s)" % (n, WEBSTER_FULL))
            elif os.path.exists(path):
                n = parse_webster(path, w)
                print("  Webster 1828: %d entries (A-E only, from %s; for the whole dictionary run "
                      "webster_from_cdrom.py)" % (n, e["file"]))
            continue
        if e.get("skip"):
            skipped.append("%s (%s)" % (e["file"], e["skip"]))
            continue
        if not os.path.exists(path):
            if e.get("refs") == "embedded" and e.get("library") == "APL":
                missing_apl += 1
            elif e.get("refs") == "embedded":
                missing_ltms += 1
            else:
                skipped.append("%s (file missing)" % e["file"])
            continue
        title = e.get("title") or e["code"]
        if e.get("year") and not re.search(r"\(\d{4}", title):
            title = "%s (%s)" % (title, e["year"])
        wid = w.new_work(e["code"], title, e.get("year"), e.get("section"), e.get("library"),
                         e.get("author"), e["file"])
        if e.get("headings") == "section+chapter":
            w.verse_works.add(wid)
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
              (" and the Words of the Adventist Pioneers (egwwritings.org and the EGW Research 2008 CD-ROM)"
               if stats.get("APL") else "") +
              ", data/",
              "built": time.strftime("%Y-%m-%d %H:%M"), "schema": SCHEMA})
    if os.path.exists(out):
        os.remove(out)
    os.replace(tmp, out)
    print("Built %s in %.0fs" % (out, time.time() - t0))
    for k, v in sorted(stats.items()):
        print("  %-5s %8d paragraphs" % (k, v))
    if missing_ltms:
        print("Not built: %d volumes of Letters and Manuscripts (en_NLtMs.epub) are not in data/. Make them "
              "with: python ltms2epub.py --download" % missing_ltms)
    if missing_apl:
        print("Not built: %d Adventist Pioneer EPUBs (apl_*.epub) are not in data/. Make them from the "
              "egw-research index with: python apl2epub.py ../egw-research-mcp-server/egw.sqlite" % missing_apl)
    if skipped:
        print("Skipped %d files:" % len(skipped))
        for s in skipped:
            print("  " + s)
    unused = sorted(set(SCRIPTURE_FIXES) - w.fixed) if not only and stats.get("APL") else []
    if unused:
        warn.append("Bible-citation corrections not applied (text not found): " + "; ".join(unused))
    if warn:
        print("Warnings:")
        for s in warn[:50]:
            print("  " + s)


if __name__ == "__main__":
    main(sys.argv[1:])
