"""egw2-research MCP server (stdio, Python standard library only).

Lets an MCP client such as Claude search, read and quote Ellen G. White's
writings from a local index (egw2.sqlite) built by build_index.py from the
EPUB books of the Ellen G. White Estate (egwwritings.org) kept in data/.

Adapted from egw-research-mcp-server (the EGW Research 2008 CD-ROM edition);
the tools are named egw2_* so both servers can run side by side.

Run by the client, not by hand:  python server.py
Environment: EGW2_DB  path to the index (default: egw2.sqlite beside this file).
If egw2.sqlite.new exists at start-up it replaces egw2.sqlite first.
"""
import json
import os
import re
import sqlite3
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("EGW2_DB", os.path.join(HERE, "egw2.sqlite"))
SERVER_INFO = {"name": "egw2-research", "version": "2.6.0"}
PROTOCOLS = ["2025-06-18", "2025-03-26", "2024-11-05"]
MAX_OUT = 60000          # characters per tool result

_db = None


def db():
    global _db
    if _db is None:
        new = DB_PATH + ".new"
        if os.path.exists(new):          # a rebuilt index waiting to be swapped in
            try:
                os.replace(new, DB_PATH)
            except OSError as e:
                print("Could not install %s: %s" % (new, e), file=sys.stderr)
        if not os.path.exists(DB_PATH):
            raise RuntimeError("Index not found at %s. Run build_index.py first." % DB_PATH)
        uri = "file:" + DB_PATH.replace("\\", "/") + "?mode=ro"
        _db = sqlite3.connect(uri, uri=True, check_same_thread=False)
        _db.row_factory = sqlite3.Row
        cols = [r[1] for r in _db.execute("PRAGMA table_info(works)")]
        if "library" not in cols:
            raise RuntimeError("The index is from an older version. Rebuild it with build_index.py.")
    return _db


# ------------------------------------------------------------------ argument helpers
def arg_int(a, key, default, lo=None, hi=None):
    v = a.get(key, default)
    if v is None or v == "":
        v = default
    try:
        v = int(v)
    except (TypeError, ValueError):
        raise ValueError("%s must be a whole number, got %r" % (key, a.get(key)))
    if lo is not None:
        v = max(lo, v)
    if hi is not None:
        v = min(hi, v)
    return v


def arg_bool(a, key, default=False):
    v = a.get(key, default)
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes", "y", "on")
    return bool(v)


def arg_list(a, key):
    v = a.get(key)
    if not v:
        return None
    if isinstance(v, str):
        v = [c for c in re.split(r"[,;\s]+", v) if c]
    return [str(c).strip() for c in v if str(c).strip()]


def clip(text):
    if len(text) <= MAX_OUT:
        return text
    return text[:MAX_OUT] + "\n\n[Output cut at %d characters. Ask for fewer results or use offset.]" % MAX_OUT


# ------------------------------------------------------------------ formatting
MONTHS = "January February March April May June July August September October November December".split()
MON_ABBR = {m[:3].lower(): i for i, m in enumerate(MONTHS, 1)}


LIB_NAMES = {"EGW": "Ellen G. White writings", "BIO": "Ellen G. White Biography",
             "REF": "Ellen G. White Reference Works", "DOC": "White Estate Research Documents",
             "STOR": "Stories about Ellen G. White", "SG": "Study Guides",
             "APL": "Words of the Adventist Pioneers", "HIST": "Historical Reference Works"}
LIB_ORDER = ["EGW", "BIO", "REF", "DOC", "STOR", "SG", "APL", "HIST"]
LIB_SORT = "CASE %s " % " ".join("WHEN '%s' THEN %d" % (l, i) for i, l in enumerate(LIB_ORDER)) + "ELSE 9 END"
LIB_ALIASES = {"egw": "EGW", "white": "EGW", "ellen white": "EGW", "writings": "EGW",
               "bio": "BIO", "biography": "BIO", "biographies": "BIO",
               "ref": "REF", "reference": "REF", "references": "REF", "reference works": "REF",
               "doc": "DOC", "docs": "DOC", "documents": "DOC", "research documents": "DOC",
               "stor": "STOR", "stories": "STOR", "story": "STOR", "children's stories": "STOR",
               "sg": "SG", "study guides": "SG", "study guide": "SG", "guides": "SG",
               "apl": "APL", "pioneer": "APL", "pioneers": "APL", "adventist pioneers": "APL",
               "hist": "HIST", "historical": "HIST", "history": "HIST", "historical works": "HIST"}
PAGED = set()      # every EPUB work is cited by page where it has pages


def author_of(r):
    keys = r.keys()
    if "library" in keys and r["library"] == "EGW":
        return None
    a = r["author"] if "author" in keys else None
    if not a and "wauthor" in keys:
        a = r["wauthor"]
    return a


def place(r):
    parts = [r["title"]]
    a = author_of(r)
    if a:
        parts.insert(0, a)
    if r["heading"]:
        parts.append(r["heading"])
    if r["subheading"]:
        parts.append(r["subheading"])
    if "library" in r.keys() and r["library"] in PAGED and r["page"]:
        parts.append("p. %d" % r["page"])
    return " · ".join(parts)


def cite(r):
    if r["ref"]:
        ref = "{%s}" % r["ref"]
    elif "page_label" in r.keys() and r["page_label"]:
        ref = "(unnumbered line, %s p. %s)" % (r["ref_code"] or "", r["page_label"])
    else:
        ref = "(unnumbered line)"
    return "%s — %s" % (ref, place(r))


def source_of(r):
    s = r["source"] if "source" in r.keys() else None
    return ("\n   Source: %s" % s) if s else ""


def fmt_para(r):
    if r["main"]:
        tag = ""
    elif r["library"] == "EGW":
        tag = " [editorial / not EGW text]"
    elif r["library"] == "APL":
        tag = " [library note / not the pioneer's text]"
    else:
        tag = " [no reference]"
    return "%s%s\n%s%s" % (cite(r), tag, r["text"], source_of(r))


# ------------------------------------------------------------------ works
def find_work_ids(codes):
    """Map user-supplied work codes to work ids (exact case first, then any case)."""
    if not codes:
        return None
    ids, bad = [], []
    for c in codes:
        rows = db().execute("SELECT id FROM works WHERE code=?", (c,)).fetchall()
        if not rows:
            rows = db().execute("SELECT id FROM works WHERE code=? COLLATE NOCASE", (c,)).fetchall()
        if not rows:
            bad.append(c)
        ids += [r[0] for r in rows]
    if bad:
        raise ValueError("No work with code %s. Use egw2_list_works to find codes." % ", ".join(bad))
    return ids


# ------------------------------------------------------------------ search query
def fts_query(q, mode, distance=10):
    q = (q or "").strip()
    if not q:
        raise ValueError("The query is empty.")
    if mode == "fts":
        return q
    if mode == "phrase":
        words = re.findall(r"[\w]+", q)
        if not words:
            raise ValueError("The phrase has no words.")
        return '"%s"' % " ".join(words)
    terms = []
    for quoted, tok in re.findall(r'"([^"]+)"|(\S+)', q):
        if quoted:
            words = re.findall(r"\w+", quoted)
            if words:
                terms.append('"%s"' % " ".join(words))
            continue
        star = tok.endswith("*")
        words = re.findall(r"\w+", tok)
        if not words:
            continue
        if len(words) > 1:                    # self-denial, God's -> a phrase
            terms.append('"%s"' % " ".join(words) + ("*" if star else ""))
        else:
            terms.append('"%s"' % words[0] + ("*" if star else ""))
    if not terms:
        raise ValueError("The query has no searchable words.")
    if mode == "any":
        return " OR ".join(terms)
    if mode == "near":
        if len(terms) < 2:
            return terms[0]
        return "NEAR(%s, %d)" % (" ".join(terms), int(distance))
    return " AND ".join(terms)


YEAR = "COALESCE(CAST(substr(p.pdate,1,4) AS INTEGER), w.year)"
DATE_ORDER = ("COALESCE(p.pdate, CAST(w.year AS TEXT)) IS NULL, "   # undated items last
              "COALESCE(p.pdate, CAST(w.year AS TEXT)), p.id")
BASE = ("SELECT p.*, w.code AS wcode, w.title, w.year, w.section, w.library, w.author AS wauthor "
        "FROM paras p JOIN works w ON w.id=p.work_id ")


def libraries(a, works_given):
    """The libraries to search: EGW by default, unless the works chosen say otherwise."""
    v = a.get("library")
    if v in (None, "", []):
        return None if works_given else ["EGW"]
    vals = v if isinstance(v, list) else re.split(r"[,;]+", str(v))
    out = []
    for x in vals:
        x = str(x).strip()
        if not x:
            continue
        if x.lower() == "all":
            return None
        lib = LIB_ALIASES.get(x.lower()) or (x.upper() if x.upper() in LIB_NAMES else None)
        if not lib:
            raise ValueError("Unknown library %r. Use EGW (her writings), BIO (biography), REF (reference works), "
                             "DOC (research documents), STOR (stories), SG (study guides), APL (Adventist Pioneers), HIST "
                             "(historical works), or all." % x)
        out.append(lib)
    return out or ["EGW"]


def filters(a, where, params):
    ids = find_work_ids(arg_list(a, "works"))
    if ids:
        where.append("p.work_id IN (%s)" % ",".join("?" * len(ids)))
        params += ids
    libs = libraries(a, bool(ids))
    if libs:
        where.append("w.library IN (%s)" % ",".join("?" * len(libs)))
        params += libs
    if a.get("section"):
        where.append("w.section = ? COLLATE NOCASE")
        params.append(a["section"])
    if not arg_bool(a, "include_editorial"):
        where.append("p.main = 1")
    if a.get("year_from") not in (None, ""):
        where.append(YEAR + " >= ?")
        params.append(arg_int(a, "year_from", 0))
    if a.get("year_to") not in (None, ""):
        where.append(YEAR + " <= ?")
        params.append(arg_int(a, "year_to", 9999))


def run_fts(sql, params):
    try:
        return db().execute(sql, params)
    except sqlite3.OperationalError as e:
        raise ValueError("Search syntax problem (%s). Try mode 'all' or 'phrase'." % e)


# ------------------------------------------------------------------ references
REF_SPLIT = re.compile(r"[;\n]+")
APL_REF = re.compile(r"^(.*\S) ?, ([A-Za-z][\w/]*) ([0-9A-Za-z]{1,6})(?:[.:](\d+)(?: ?- ?(\d+))?)?$")


# Letters and Manuscripts, the 25 bound volumes: "Lt 70, 1891, par. 1", "Ms 75, 1897, pars. 2-4",
# "Letter 86, 1906" (the whole document), "7LtMs, Lt 70, 1891, par. 1" (the volume is optional: the year
# names it). Compilations cite "Letter 86, 1906, 3" or "Ms 75, 1897, pp. 1, 2": there the number after
# the year is the page of the original, which these volumes do not number, so the whole document is shown.
LTMS_REF = re.compile(
    r"^(?:(\d{1,2}) ?LtMs,? )?(Lt|Ltr|Letter|Ms|MS|Manuscript)\.? (\d+[A-Za-z]?),? (\d{4})"
    r"(?:(?:,? ?(?:pars?\.?|paragraphs?|\u00b6) ?(\d+)(?: ?- ?(\d+))?)|(,? ?(?:pp?\.? ?)?\d+(?:(?: ?- ?|, ?)\d+)*))?\.?$",
    re.I)
LTMS_VOLUMES = [(1, 1844, 1868), (2, 1869, 1875), (3, 1876, 1882), (4, 1883, 1886), (5, 1887, 1888),
                (6, 1889, 1890), (7, 1891, 1892)] + [(v, 1885 + v, 1885 + v) for v in range(8, 25)] + \
               [(25, 1910, 1915)]


def ltms_parse(s):
    """(volume code, document "Lt 70, 1891", par1, par2, page_note) for a Letters and Manuscripts reference."""
    m = LTMS_REF.match(s)
    if not m:
        return None
    vol, kind, num, year, p1, p2, pages = m.groups()
    kind = "Lt" if kind.lower().startswith("l") else "Ms"
    y = int(year)
    if vol is None:
        vol = next((v for v, a, b in LTMS_VOLUMES if a <= y <= b), None)
        if vol is None:
            raise ValueError("%s: Ellen White's letters and manuscripts run from 1844 to 1915; no volume "
                             "covers %d." % (s, y))
    return "%sLtMs" % int(vol), "%s %s, %d" % (kind, num.lower(), y), p1, p2, bool(pages)


def ltms_where(parsed):
    code, doc, p1, p2, _ = parsed
    prefix = "%s, %s, par. " % (code, doc)
    where, params = "p.ref_code=? AND p.ref >= ? AND p.ref < ?", [code, prefix, prefix + "\uffff"]
    if p1:
        where += " AND p.para BETWEEN ? AND ?"
        params += [int(p1), int(p2 or p1)]
    return where, params, "letter"


def ref_where(ref):
    """Turn one user reference into (where, params, kind)."""
    s = ref.strip().strip("{}").strip()
    s = s.replace("\u2013", "-").replace("\u2014", "-")
    s = re.sub(r"\s+", " ", s)
    lt = ltms_parse(s)
    if lt:
        return ltms_where(lt)
    # Periodical: "RH, November 21, 1907 par. 3" / "RH Nov 21 1907" / "RH, Nov. 21, 1907, par 3-5"
    m = re.match(r"^(.+?),? ([A-Za-z]{3,9})\.? (\d{1,2}),? (\d{4})(?:,? ?(?:par\.?|p\.?|¶) ?(\d+)(?: ?- ?(\d+))?)?$", s)
    if m and m.group(2)[:3].lower() in MON_ABBR:
        code, mon, day, year, p1, p2 = m.groups()
        mon_n = MON_ABBR[mon[:3].lower()]
        iso = "%s-%02d-%02d" % (year, mon_n, int(day))
        where, params = "p.ref_code=? COLLATE NOCASE AND p.pdate=?", [code.strip(), iso]
        if p1:
            where += " AND p.para BETWEEN ? AND ?"
            params += [int(p1), int(p2 or p1)]
        return where, params, "periodical"
    # Periodical with ISO date: "ST 1893-01-02 par 3"
    m = re.match(r"^(.+?),? (\d{4})-(\d{2})-(\d{2})(?:,? ?(?:par\.?|p\.?) ?(\d+)(?: ?- ?(\d+))?)?$", s)
    if m:
        code, y, mo, d, p1, p2 = m.groups()
        where, params = "p.ref_code=? COLLATE NOCASE AND p.pdate=?", [code.strip(), "%s-%s-%s" % (y, mo, d)]
        if p1:
            where += " AND p.para BETWEEN ? AND ?"
            params += [int(p1), int(p2 or p1)]
        return where, params, "periodical"
    # Adventist Pioneer, as the CD-ROM cites it: "1846 ORLC, LOM 36.1", "November 6, 1856 UrSe, ARSH 4.1-3",
    # "February 1851 JWe, ARSH 41.2", "ND JNA, DSD 4.1", "October 1895 LTNe, GCB 578a.25" (matched on the stored ref)
    m = APL_REF.match(s)
    if m:
        prefix, code, page, p1, p2 = m.groups()
        likes = [("%s%s%s %s." % (prefix, sep, code, page)).replace("\\", "\\\\").replace("%", "\\%")
                 .replace("_", "\\_") + "%" for sep in (", ", " , ")]   # the CD sometimes has "1896 , GCB"
        where, params = "p.ref_code=? AND (p.ref LIKE ? ESCAPE '\\' OR p.ref LIKE ? ESCAPE '\\')", [code] + likes
        if p1:
            where += " AND p.para BETWEEN ? AND ?"
            params += [int(p1), int(p2 or p1)]
        return where, params, "book"
    # Book range across pages: "DA 123.2-124.3"
    m = re.match(r"^(.+?) (\d+)[.:](\d+) ?- ?(\d+)[.:](\d+)$", s)
    if m:
        code, pg1, pa1, pg2, pa2 = m.groups()
        return ("p.ref_code=? AND (p.page*10000+p.para) BETWEEN ? AND ?",
                [code, int(pg1) * 10000 + int(pa1), int(pg2) * 10000 + int(pa2)], "book")
    s = re.sub(r":[k0]$", "", s)          # index forms 'LHU 47:k' (key passage) and 'PM 193:0'
    # Book: "DA 123.2", "DA 123.2-5", "DA 123", "DA 123-125", "1MR 45.3", "GC88 a.1", "DA 123:2"
    m = re.match(r"^(.+?) (?:p\.? ?)?([0-9A-Za-z]{1,6})(?:[.:](\d+)(?: ?- ?(\d+))?)?(?: ?- ?(\d+))?$", s)
    if m:
        code, page, p1, p2, page2 = m.groups()
        code = code.strip().rstrip(",")
        if page.isdigit():
            if page2 and not p1 and int(page2) < int(page):       # 'DA 281-9' means 281-289
                page2 = page[:len(page) - len(page2)] + page2
            if p1:
                return ("p.ref_code=? AND p.page=? AND p.para BETWEEN ? AND ?",
                        [code, int(page), int(p1), int(p2 or p1)], "book")
            return ("p.ref_code=? AND p.page BETWEEN ? AND ?",
                    [code, int(page), int(page2 or page)], "book")
        where, params = "p.ref_code=? AND p.page_label=?", [code, page]
        if p1:
            where += " AND p.para BETWEEN ? AND ?"
            params += [int(p1), int(p2 or p1)]
        return where, params, "book"
    raise ValueError("Could not read reference %r. Examples: 'DA 123.2', 'DA 123', 'GC 588.1-3', "
                     "'DA 123.2-124.1', 'RH, November 21, 1907 par. 3', 'ST Jan 2 1893'." % ref)


def expand_refs(text):
    """'PP 317, 320-3; 3T 296, 299-300; PM 193:0; 323:3' -> ['PP 317', 'PP 320-3', '3T 296', ...].
    Index entries carry the work code once; the pages after it belong to the same work."""
    out, code = [], None
    for part in REF_SPLIT.split(text):
        part = part.strip().strip(".")
        if not part:
            continue
        if LTMS_REF.match(re.sub(r"\s+", " ", part.strip("{}").replace("\u2013", "-"))):   # "Lt 70, 1891": one reference
            out.append(part)
            code = None
            continue
        if code and re.match(r"^\d[\dk\-\u2013:.]*(?:,\s*\d[\dk\-\u2013:.]*)*$", part):   # pages only
            part = code + " " + part
        m = re.match(r"^(.+?) (\d[\dk\-\u2013:.]*(?:,\s*\d[\dk\-\u2013:.]*)+)$", part)
        if m and not re.search(r"[A-Za-z]{3,9}\.? \d{1,2},? \d{4}", part):   # not a periodical date
            code = m.group(1)
            out += ["%s %s" % (code, x.strip()) for x in m.group(2).split(",") if x.strip()]
            continue
        cm = re.match(r"^(.+?) [\dA-Za-z]{1,6}(?:[.:]|$|\s*-)", part)
        if cm and not re.search(r"\d{4}", cm.group(1)):
            code = cm.group(1)
        out.append(part)
    return out


def lookup(ref, limit=300):
    exact = re.sub(r"\s+", " ", ref.strip().strip("{}").strip())
    rows = db().execute(BASE + "WHERE p.ref=? ORDER BY p.id LIMIT ?", (exact, limit)).fetchall()
    if rows:
        return rows
    where, params, kind = ref_where(ref.replace("\u00b6", " "))
    sql = BASE + "WHERE " + where + " ORDER BY p.id LIMIT ?"
    rows = db().execute(sql, params + [limit]).fetchall()
    if not rows and kind == "book":
        sql2 = sql.replace("p.ref_code=?", "p.ref_code=? COLLATE NOCASE", 1)
        rows = db().execute(sql2, params + [limit]).fetchall()
    return rows


def unique(rows):
    seen, out = set(), []
    for r in rows:
        key = (r["ref"], r["text"])
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out


# ------------------------------------------------------------------ tools
def t_search(a):
    mode = a.get("mode") or "all"
    limit = arg_int(a, "limit", 20, 1, 100)
    offset = arg_int(a, "offset", 0, 0)
    fq = fts_query(a.get("query"), mode, arg_int(a, "distance", 10, 1, 100))
    where, params = ["paras_fts MATCH ?"], [fq]
    filters(a, where, params)
    frm = ("FROM paras_fts f JOIN paras p ON p.id=f.rowid JOIN works w ON w.id=p.work_id WHERE "
           + " AND ".join(where))
    total = run_fts("SELECT count(*) " + frm, params).fetchone()[0]
    sort = a.get("sort") or "relevance"
    order = {"relevance": "f.rank", "chronological": DATE_ORDER, "canonical": "p.id"}.get(sort, "f.rank")
    full = arg_bool(a, "full_text")
    sql = ("SELECT p.*, w.title, w.year, w.library, w.author AS wauthor, "
           "snippet(paras_fts, 0, '«', '»', ' … ', 40) AS snip "
           + frm + " ORDER BY " + order + " LIMIT ? OFFSET ?")
    rows = run_fts(sql, params + [limit, offset]).fetchall()
    if not total:
        return "No paragraphs match %s.%s" % (fq, "" if arg_bool(a, "include_editorial") else
                                              " (Editorial text was excluded; set include_editorial to search it too.)")
    out = ["%d paragraphs match %s (showing %d-%d, sorted by %s)."
           % (total, fq, offset + 1 if rows else 0, offset + len(rows), sort)]
    for i, r in enumerate(rows, offset + 1):
        out.append("%d. %s%s\n   %s%s" % (i, cite(r), "" if r["main"] else " [editorial]",
                                         r["text"] if full else r["snip"], source_of(r)))
    if total > offset + len(rows):
        out.append("More results: call again with offset=%d." % (offset + len(rows)))
    return "\n".join(out)


def t_count(a):
    fq = fts_query(a.get("query"), a.get("mode") or "all", arg_int(a, "distance", 10, 1, 100))
    where, params = ["paras_fts MATCH ?"], [fq]
    filters(a, where, params)
    frm = ("FROM paras_fts f JOIN paras p ON p.id=f.rowid JOIN works w ON w.id=p.work_id WHERE "
           + " AND ".join(where))
    rows = run_fts("SELECT w.code, w.title, w.section, w.library, count(*) n " + frm +
                   " GROUP BY w.id ORDER BY n DESC", params).fetchall()
    total = sum(r["n"] for r in rows)
    if not total:
        return "No paragraphs match %s." % fq
    by_sec = {}
    multi = len({r["library"] for r in rows}) > 1
    for r in rows:
        key = ("%s %s" % (r["library"], r["section"])) if multi else r["section"]
        by_sec[key] = by_sec.get(key, 0) + r["n"]
    lim = arg_int(a, "limit", 40, 1, 500)
    out = ["%d matching paragraphs in %d works for %s." % (total, len(rows), fq),
           "By collection: " + ", ".join("%s %d" % kv for kv in sorted(by_sec.items(), key=lambda x: -x[1]))]
    out += ["%5d  %s%s - %s" % (r["n"], (r["library"] + ":") if multi else "", r["code"], r["title"])
            for r in rows[:lim]]
    if len(rows) > lim:
        out.append("(%d more works; raise limit to see them)" % (len(rows) - lim))
    if arg_bool(a, "by_decade"):
        dec = run_fts("SELECT (" + YEAR + "/10)*10 d, count(*) n " + frm +
                      " GROUP BY d ORDER BY d", params).fetchall()
        out.append("By decade (the date of a periodical issue, letter or manuscript, else the work's publication year): " +
                   ", ".join("%ss %d" % (r["d"], r["n"]) for r in dec if r["d"]))
        out.append("Note: compilations carry their compilation year, not the year she wrote the passage.")
    return "\n".join(out)


def t_get(a):
    refs = a.get("refs") or a.get("ref") or ""
    if isinstance(refs, list):
        refs = ";".join(str(x) for x in refs)
    refs = expand_refs(refs)
    if not refs:
        raise ValueError("Give at least one reference, e.g. 'DA 123.2'.")
    out = []
    for ref in refs[:50]:
        try:
            rows = unique(lookup(ref))
        except ValueError as e:
            out.append(str(e))
            continue
        if not rows:
            out.append("%s: not found. Check the work code with egw2_list_works, or search for the words."
                       % ref.strip())
            continue
        lt = ltms_parse(re.sub(r"\s+", " ", ref.strip().strip("{}").replace("\u2013", "-")))
        if lt and lt[4]:
            out.append("Note: in \u201c%s\u201d the number after the year is a page of the original %s, which "
                       "Letters and Manuscripts does not number; here is the whole document (%d paragraphs). "
                       "Search within it for the words to find the passage." % (ref.strip(), lt[1].split()[0] == "Lt"
                                                                             and "letter" or "manuscript", len(rows)))
        out += [fmt_para(r) for r in rows]
        if len(rows) >= 300:
            out.append("(Stopped at 300 paragraphs.)")
    return clip("\n\n".join(out))


def t_context(a):
    if not a.get("ref"):
        raise ValueError("ref is required, e.g. 'DA 123.2'.")
    rows = lookup(a["ref"], limit=5)
    if not rows:
        return "%s: not found." % a["ref"]
    before = arg_int(a, "before", 3, 0, 40)
    after = arg_int(a, "after", 3, 0, 40)
    out = []
    if len(unique(rows)) > 1:
        out.append("Note: %s occurs %d times; showing context for the first." % (a["ref"], len(unique(rows))))
    r = rows[0]
    ctx = db().execute(BASE + "WHERE p.work_id=? AND p.seq BETWEEN ? AND ? ORDER BY p.seq",
                       (r["work_id"], r["seq"] - before, r["seq"] + after)).fetchall()
    out += [("▶ " if c["id"] == r["id"] else "") + fmt_para(c) for c in ctx]
    return clip("\n\n".join(out))


def t_read(a):
    if not a.get("work"):
        raise ValueError("work is required, e.g. 'SC'.")
    ids = find_work_ids([a["work"]])
    limit = arg_int(a, "count", 25, 1, 80)
    if a.get("heading"):
        h = db().execute("SELECT work_id, seq FROM paras WHERE work_id IN (%s) AND "
                         "(heading LIKE ? OR subheading LIKE ?) ORDER BY id LIMIT 1"
                         % ",".join("?" * len(ids)),
                         ids + ["%" + a["heading"] + "%"] * 2).fetchone()
        if not h:
            return "No heading containing %r in %s. Use egw2_outline to list headings." % (a["heading"], a["work"])
        wid, start = h["work_id"], h["seq"]
    elif a.get("from_ref"):
        rows = lookup(a["from_ref"], limit=1)
        if not rows:
            return "%s: not found." % a["from_ref"]
        wid, start = rows[0]["work_id"], rows[0]["seq"]
    else:
        wid, start = ids[0], arg_int(a, "start", 1, 1)
    rows = db().execute(BASE + "WHERE p.work_id=? AND p.seq>=? ORDER BY p.seq LIMIT ?",
                        (wid, start, limit)).fetchall()
    if not rows:
        return "Nothing to read there (the work has fewer paragraphs)."
    out, last_h, last_s = ["%s - %s" % (rows[0]["wcode"], rows[0]["title"])], object(), object()
    for r in rows:
        if r["heading"] != last_h:
            out.append("## %s" % (r["heading"] or "(untitled)"))
            last_h, last_s = r["heading"], object()
        if r["subheading"] != last_s:
            if r["subheading"]:
                out.append("### %s" % r["subheading"])
            last_s = r["subheading"]
        out.append(("{%s} " % r["ref"] if r["ref"] else "[no reference] ") + r["text"])
    nxt = db().execute("SELECT 1 FROM paras WHERE work_id=? AND seq>?", (wid, rows[-1]["seq"])).fetchone()
    if nxt:
        out.append("(continue: egw2_read work=%s start=%d)" % (rows[0]["wcode"], rows[-1]["seq"] + 1))
    else:
        out.append("(end of work)")
    return clip("\n\n".join(out))


def t_list_works(a):
    where, params = [], []
    libs = libraries(a, False) if a.get("library") else None
    if libs:
        where.append("library IN (%s)" % ",".join("?" * len(libs)))
        params += libs
    if a.get("section"):
        where.append("section=? COLLATE NOCASE")
        params.append(a["section"])
    if a.get("query"):
        where.append("(title LIKE ? OR code LIKE ? OR author LIKE ?)")
        params += ["%" + a["query"] + "%"] * 3
    rows = db().execute("SELECT * FROM works" + (" WHERE " + " AND ".join(where) if where else "")
                        + " ORDER BY " + LIB_SORT.replace("CASE", "CASE library", 1) + ", "
                        "(SELECT min(id) FROM works w2 WHERE w2.library=works.library AND w2.section=works.section), id",
                        params).fetchall()
    if not rows:
        return "No works match."
    out, sec = ["%d works" % len(rows)], None
    for r in rows:
        if (r["library"], r["section"]) != sec:
            sec = (r["library"], r["section"])
            out.append("\n# %s — %s" % (LIB_NAMES.get(r["library"], r["library"]), r["section"]))
        by = (" — %s" % r["author"]) if r["author"] and r["library"] != "EGW" else ""
        yr = (" (%s)" % r["year"]) if r["year"] and r["library"] != "EGW" and str(r["year"]) not in r["title"] else ""
        out.append("%s - %s%s%s  [%d paragraphs]" % (r["code"], r["title"], yr, by, r["n_paras"]))
    return clip("\n".join(out))


def t_outline(a):
    if not a.get("work"):
        raise ValueError("work is required, e.g. 'DA' or 'RH'.")
    ids = find_work_ids([a["work"]])
    limit = arg_int(a, "limit", 150, 1, 1000)
    offset = arg_int(a, "offset", 0, 0)
    out = []
    for wid in ids:
        w = db().execute("SELECT * FROM works WHERE id=?", (wid,)).fetchone()
        where, params = ["work_id=?"], [wid]
        if a.get("year"):
            where.append("substr(pdate,1,4)=?")
            params.append(str(arg_int(a, "year", 0)))
        if a.get("contains"):
            where.append("heading LIKE ?")
            params.append("%" + a["contains"] + "%")
        groups = db().execute(
            "SELECT heading, min(seq) s, count(*) n, min(CASE WHEN ref IS NOT NULL THEN id END) fid "
            "FROM paras WHERE " + " AND ".join(where) + " GROUP BY heading ORDER BY s", params).fetchall()
        out.append("%s - %s (%s, %s): %d sections%s" % (w["code"], w["title"], w["library"], w["section"], len(groups),
                                                   " (showing %d-%d)" % (offset + 1, min(len(groups), offset + limit))
                                                   if len(groups) > limit else ""))
        for g in groups[offset:offset + limit]:
            first = db().execute("SELECT ref FROM paras WHERE id=?", (g["fid"],)).fetchone() if g["fid"] else None
            out.append("  %s  — %d paras, starts %s (seq %d)" % (
                g["heading"] or "(untitled)", g["n"], "{%s}" % first[0] if first else "-", g["s"]))
        if len(groups) > offset + limit:
            out.append("  ... more: offset=%d (or filter with year / contains)" % (offset + limit))
    return clip("\n".join(out))


EXTRA_BIBLE = {"jn": "John", "jno": "John", "mt": "Matthew", "mk": "Mark", "lk": "Luke",
               "ac": "Acts", "ro": "Romans", "re": "Revelation", "gn": "Genesis",
               "pss": "Psalms", "song": "Song of Solomon", "sos": "Song of Solomon",
               "qoh": "Ecclesiastes", "apoc": "Revelation"}
_BIBLE = None


def bible():
    global _BIBLE
    if _BIBLE is None:
        sys.path.insert(0, HERE)
        from build_index import ALIAS, BOOKS
        _BIBLE = (dict(ALIAS, **EXTRA_BIBLE), [b for b, _ in BOOKS])
    return _BIBLE


def parse_bible(ref):
    alias, canon = bible()
    s = (ref or "").strip().replace("\u2013", "-")
    m = re.match(r"^((?:[123]|I{1,3})\s*[A-Za-z][A-Za-z ]*?|[A-Za-z][A-Za-z ]*?)\.?\s*(\d+)"
                 r"(?:\s*:\s*(\d+)(?:\s*-\s*(\d+))?)?\s*$", s)
    if not m:
        raise ValueError("Could not read Bible reference %r (try 'John 3:16', 'Rev 14:6-12', 'Daniel 8')." % ref)
    raw = re.sub(r"\s+", " ", m.group(1)).strip().lower()
    raw = re.sub(r"^(iii|ii|i) ", lambda x: {"i": "1 ", "ii": "2 ", "iii": "3 "}[x.group(1)], raw)
    raw = re.sub(r"^([123])(?=[a-z])", r"\1 ", raw)
    book = alias.get(raw)
    if not book:
        cands = [b for b in canon if b.lower().startswith(raw)]
        if len(cands) != 1:
            raise ValueError("Unknown or ambiguous Bible book %r%s." % (
                m.group(1), (" (could be %s)" % ", ".join(cands)) if cands else ""))
        book = cands[0]
    ch = int(m.group(2))
    v1 = int(m.group(3)) if m.group(3) else None
    v2 = int(m.group(4)) if m.group(4) else v1
    if v1 is not None and v2 < v1:
        v1, v2 = v2, v1
    return book, ch, v1, v2


def has_table(name):
    return db().execute("SELECT 1 FROM sqlite_master WHERE name=?", (name,)).fetchone() is not None


def scripture_index(book, ch, v1, v2):
    """Entries of the White Estate's Scripture Index for a passage (verse ranges that overlap it,
    whole-chapter entries, and whole-book entries)."""
    if not has_table("sindex"):
        return []
    if v1 is None:
        sql = "SELECT * FROM sindex WHERE book=? AND (chapter=? OR chapter=0) ORDER BY chapter=0 DESC, id"
        return db().execute(sql, (book, ch)).fetchall()
    sql = ("SELECT * FROM sindex WHERE book=? AND ((chapter=? AND v1<=? AND v2>=?) OR chapter=0) "
           "ORDER BY chapter=0 DESC, (v2-v1)=999 DESC, id")
    return db().execute(sql, (book, ch, v2, v1)).fetchall()


def t_scripture(a):
    book, ch, v1, v2 = parse_bible(a.get("reference"))
    limit = arg_int(a, "limit", 25, 1, 100)
    offset = arg_int(a, "offset", 0, 0)
    libs = libraries(a, bool(a.get("works")))
    head = []
    if arg_bool(a, "index", True) and offset == 0 and (libs is None or "EGW" in libs):
        ix = scripture_index(book, ch, v1, v2)
        if ix:
            head.append("Scripture Index (Ellen G. White Estate, 4 vols.): where Ellen White comments on "
                        "this passage, by page. ':k' marks a key passage. Fetch any of these with egw2_get.")
            for r in ix:
                if not r["chapter"]:
                    label = "%s (whole book)" % r["book"]
                elif r["v2"] - r["v1"] >= 999:
                    label = "%s %d (whole chapter)" % (r["book"], r["chapter"])
                else:
                    label = r["label"]
                head.append("  %s%s: %s" % (label, " [%s]" % r["note"] if r["note"] else "", r["refs"]))
            head.append("")
    where, params = ["s.book=?", "s.chapter=?"], [book, ch]
    if v1 is not None:
        where.append("s.v1<=? AND s.v2>=?")
        params += [v2, v1]
    filters(a, where, params)
    frm = ("FROM scripture s JOIN paras p ON p.id=s.para_id JOIN works w ON w.id=p.work_id WHERE "
           + " AND ".join(where))
    total = db().execute("SELECT count(DISTINCT p.id) " + frm, params).fetchone()[0]
    order = DATE_ORDER if a.get("sort") == "chronological" else "w.section!='BOOKS', p.id"
    rows = db().execute("SELECT DISTINCT p.*, w.title, w.year, w.section, w.library, w.author AS wauthor " + frm +
                        " ORDER BY " + order + " LIMIT ? OFFSET ?", params + [limit, offset]).fetchall()
    label = "%s %d%s" % (book, ch, (":%d" % v1 + ("-%d" % v2 if v2 != v1 else "")) if v1 else "")
    if not total:
        return clip("\n".join(head + ["No paragraphs cite %s with a chapter:verse reference." % label]))
    out = head + ["%d paragraphs cite %s (showing %d-%d)." % (total, label, offset + 1, offset + len(rows))]
    if arg_bool(a, "full_text", True):
        out += [fmt_para(r) for r in rows]
        sep = "\n\n"
    else:
        out += ["%d. %s" % (i, cite(r)) for i, r in enumerate(rows, offset + 1)]
        sep = "\n"
    if total > offset + len(rows):
        out.append("More: offset=%d" % (offset + len(rows)))
    return clip(sep.join(out))


def t_topic(a):
    """The Comprehensive Index to the Writings of Ellen G. White (Topical Index)."""
    if not has_table("topics"):
        raise ValueError("This index has no Topical Index. Export it and rebuild (see data/README.md).")
    limit = arg_int(a, "limit", 120, 1, 500)
    offset = arg_int(a, "offset", 0, 0)
    topic = (a.get("topic") or "").strip()
    search = (a.get("search") or "").strip()
    contains = (a.get("contains") or "").strip()
    if not topic and not search:
        raise ValueError("Give a topic (e.g. 'Sabbath') or search words found in the index entries.")
    if search and not topic:
        q = fts_query(search, a.get("mode") or "all")
        total = db().execute("SELECT count(*) FROM topic_fts WHERE topic_fts MATCH ?", (q,)).fetchone()[0]
        rows = db().execute("SELECT t.name, l.entry, l.refs, l.supplement FROM topic_fts f "
                            "JOIN topic_lines l ON l.id=f.rowid JOIN topics t ON t.id=l.topic_id "
                            "WHERE topic_fts MATCH ? ORDER BY t.name COLLATE NOCASE, l.id LIMIT ? OFFSET ?",
                            (q, limit, offset)).fetchall()
        if not total:
            return "No index entries contain %r." % search
        out = ["%d index entries contain %r (showing %d-%d). Format: Topic › entry — references."
               % (total, search, offset + 1, offset + len(rows))]
        out += ["%s › %s%s — %s" % (r[0], r[1], " [Supplement]" if r[3] else "", r[2] or "(see entries below it)")
                for r in rows]
        if total > offset + len(rows):
            out.append("More: offset=%d" % (offset + len(rows)))
        return clip("\n".join(out))
    tops = db().execute("SELECT * FROM topics WHERE name=? COLLATE NOCASE ORDER BY id", (topic,)).fetchall()
    if not tops:
        tops = db().execute("SELECT * FROM topics WHERE name LIKE ? ORDER BY name COLLATE NOCASE, id LIMIT 60",
                            (topic + "%",)).fetchall()
        if not tops:
            tops = db().execute("SELECT * FROM topics WHERE name LIKE ? ORDER BY name COLLATE NOCASE LIMIT 60",
                                ("%" + topic + "%",)).fetchall()
        if not tops:
            return ("No topic %r. Try a shorter word, or search=... to find it inside entries." % topic)
        if len(tops) > 1 and not any(t["name"].lower() == topic.lower() for t in tops):
            names = sorted({t["name"] for t in tops}, key=str.lower)
            return ("%d topics start with or contain %r; ask for one of them:\n" % (len(names), topic) +
                    "\n".join("  %s" % n for n in names))
    out = []
    for t in tops:
        where, params = "topic_id=?", [t["id"]]
        if contains:
            where += " AND entry LIKE ?"
            params.append("%" + contains + "%")
        n = db().execute("SELECT count(*) FROM topic_lines WHERE " + where, params).fetchone()[0]
        rows = db().execute("SELECT * FROM topic_lines WHERE " + where + " ORDER BY seq LIMIT ? OFFSET ?",
                            params + [limit, offset]).fetchall()
        out.append("# %s — %d entries%s (showing %d-%d)" % (t["name"], n, " containing %r" % contains if contains
                                                            else "", offset + 1 if rows else 0, offset + len(rows)))
        supp = False
        for r in rows:
            if r["supplement"] and not supp:
                out.append("  Supplement (later compilations, cited page:paragraph):")
                supp = True
            out.append("  %s%s" % (r["entry"], " — " + r["refs"] if r["refs"] else ""))
        if n > offset + len(rows):
            out.append("  More: offset=%d" % (offset + len(rows)))
    out.append("\nReferences are to pages (e.g. 'DA 281-9' = pages 281-289; '3SM 339:1' = page 339, "
               "paragraph 1). Pass them to egw2_get as written.")
    return clip("\n".join(out))


def t_bibliography(a):
    if not has_table("biblio"):
        raise ValueError("This index has no Bibliography. Export it and rebuild (see data/README.md).")
    q = (a.get("query") or "").strip()
    where, params = [], []
    if q:
        where.append("(code=? OR title LIKE ? OR details LIKE ?)")
        params += [q, "%" + q + "%", "%" + q + "%"]
    if a.get("section"):
        where.append("section LIKE ?")
        params.append(a["section"] + "%")
    rows = db().execute("SELECT * FROM biblio" + (" WHERE " + " AND ".join(where) if where else "") +
                        " ORDER BY code=? DESC, id LIMIT 200", params + [q]).fetchall()
    if not rows:
        return "No bibliography entries match %r." % q
    out = ["%d entries (Bibliography of the Complete Published Ellen G. White Writings). "
           "Books and pamphlets: title, year first published, publisher and edition, pages, [code]." % len(rows)]
    sec = None
    for r in rows:
        if r["section"] != sec:
            sec = r["section"]
            out.append("\n# %s" % sec)
        title = r["title"] if r["title"][-1:] in "?!" else r["title"] + "."
        out.append("%s  %s%s" % (title, r["details"], "  [%s]" % r["code"] if r["code"] else ""))
    return clip("\n".join(out))


_WEB_PARTIAL = None


def webster_partial():
    """True when the index holds only the EPUB's A-E entries."""
    global _WEB_PARTIAL
    if _WEB_PARTIAL is None:
        r = db().execute("SELECT max(upper(substr(headword, 1, 1))) FROM webster").fetchone()
        _WEB_PARTIAL = not r[0] or r[0] <= "E"
    return _WEB_PARTIAL


def t_define(a):
    if not has_table("webster"):
        raise ValueError("This index has no Webster's 1828 Dictionary. Export it and rebuild (see data/README.md).")
    word = (a.get("word") or "").strip()
    search = (a.get("search") or "").strip()
    limit = arg_int(a, "limit", 10, 1, 50)
    if not word and not search:
        raise ValueError("Give a word to define, or search words to find in definitions.")
    if word:
        rows = db().execute("SELECT * FROM webster WHERE headword=? COLLATE NOCASE ORDER BY id LIMIT ?",
                            (word, limit)).fetchall()
        note = ""
        if not rows:
            rows = db().execute("SELECT * FROM webster WHERE headword LIKE ? ORDER BY length(headword), id LIMIT ?",
                                (word + "%", limit)).fetchall()
            note = "No entry for %r; entries starting with it:\n\n" % word if rows else ""
        if not rows:
            if webster_partial() and word[:1].upper() > "E":
                return ("%r is not in this index's Webster's 1828, which has the letters A to E only (the "
                        "White Estate's EPUB). Run webster_from_cdrom.py and rebuild for the whole dictionary, or "
                        "use the egw-research connector's egw_define." % word)
            return "%r is not in Webster's 1828 Dictionary. Try search=... to look inside definitions." % word
    else:
        q = fts_query(search, a.get("mode") or "all")
        rows = db().execute("SELECT w.* FROM webster_fts f JOIN webster w ON w.id=f.rowid WHERE webster_fts "
                            "MATCH ? ORDER BY rank LIMIT ?", (q, limit)).fetchall()
        note = "Definitions containing %r:\n\n" % search if rows else ""
        if not rows:
            return "No definitions contain %r." % search
    out = ["%s%s\n%s" % (r["headword"].upper(),
                          ", " + r["pos"] if r["pos"] and not r["text"].startswith(r["pos"]) else "", r["text"])
           for r in rows]
    return clip(note + "\n\n".join(out) + "\n\n(Noah Webster, An American Dictionary of the English Language, 1828)")


def t_about(a):
    m = dict(db().execute("SELECT key, value FROM meta").fetchall())
    ns = db().execute("SELECT count(*) FROM scripture").fetchone()[0]
    out = ["EGW2 Research index (schema %s) built %s from %s. %d Bible citations."
           % (m.get("schema", "1"), m.get("built"), m.get("source"), ns)]
    for lib in db().execute("SELECT DISTINCT library FROM works ORDER BY " + LIB_SORT.replace("CASE", "CASE library", 1)):
        lib = lib[0]
        n = db().execute("SELECT count(*), sum(p.main), sum(p.ref IS NOT NULL) FROM paras p JOIN works w "
                         "ON w.id=p.work_id WHERE w.library=?", (lib,)).fetchone()
        out.append("\n%s (library=%s): %d paragraphs, %d with references" % (LIB_NAMES.get(lib, lib), lib, n[0], n[2]))
        for r in db().execute("SELECT section, count(*), sum(n_paras) FROM works WHERE library=? "
                              "GROUP BY section ORDER BY 3 DESC", (lib,)):
            out.append("  %s: %d works, %d paragraphs" % tuple(r))
    extra = []
    for t, label in (("topics", "Topical Index topics (egw2_topic)"), ("topic_lines", "Topical Index entries"),
                     ("sindex", "Scripture Index entries (in egw2_scripture)"),
                     ("biblio", "Bibliography entries (egw2_bibliography)"),
                     ("webster", "Webster's 1828 Dictionary entries (egw2_define)")):
        n = db().execute("SELECT count(*) FROM %s" % t).fetchone()[0] if has_table(t) else 0
        if n:
            extra.append("  %s: %d" % (label, n))
    if extra:
        out.append("\nIndexes and reference:")
        out += extra
    return ("\n".join(out) + "\n\nSearches cover the Ellen White writings unless library is set." +
            "\nSource: EPUB books of the Ellen G. White Estate (egwwritings.org). Cite quotations by the "
            "{reference} shown with each paragraph: page.paragraph as printed ({AH 21.3}), date and "
            "paragraph for periodicals ({RH, November 21, 1907 par. 3}), document and paragraph for her "
            "letters and manuscripts ({7LtMs, Lt 70, 1891, par. 1}; 'Lt 70, 1891, par. 1' finds it too), or "
            "work code and paragraph number for the few works without page numbers ({HRSC \u00b612}). "
            "The letters and manuscripts were made into EPUBs by ltms2epub.py from the White Estate's own "
            "content packages, which the site offers instead of EPUBs. Paragraphs of compilations "
            "show their original source when the book gives one; egw2_from_source searches those." +
            ("\nThe Words of the Adventist Pioneers keep the EGW Research 2008 CD-ROM's references: year or date, "
             "author, work code and page.paragraph, e.g. {1846 ORLC, LOM 36.1} or {November 6, 1856 UrSe, ARSH 4.1}. "
             "Their books and pamphlets have egwwritings.org's newer, edited text (aplsite2epub.py), with each "
             "footnote at the end of its paragraph as [Note: ...]; the periodicals and five titles are the "
             "CD-ROM's own (apl2epub.py)."
             if db().execute("SELECT 1 FROM works WHERE library='APL' LIMIT 1").fetchone() else ""))


FROM_CODE_RE = re.compile(r"^\s*(\d{0,2})([A-Za-z][A-Za-z]{0,6})\s+(\d+[a-z]?)(?:\.\d+)?\s*$")
FROM_STOP = {"the", "of", "and", "for", "to", "in", "a", "an", "on", "p", "pp", "page", "pages", "vol", "no", "par"}


def expand_source_code(q):
    """'7T 14' -> 'Testimonies for the Church 7:14'; 'MH 349' -> 'The Ministry of Healing, 349'."""
    m = FROM_CODE_RE.match(q)
    if not m:
        return None
    vol, code, page = m.groups()
    if vol and code == "T":
        return "Testimonies for the Church %s:%s" % (vol, page)
    if vol and code == "SM":
        return "Selected Messages %s:%s" % (vol, page)
    if vol and code == "MR":
        return "Manuscript Releases %s:%s" % (vol, page)
    row = db().execute("SELECT title FROM works WHERE code=? AND library='EGW'", (vol + code,)).fetchone()
    if not row:
        return None
    title = re.sub(r"\s*\[[^\]]*\]", "", row["title"])
    title = re.sub(r"\s*\((?:c\. ?)?\d{4}[^)]*\)", "", title).strip()
    return "%s, %s" % (title, page)


SOURCE_NORM = ("(' ' || replace(replace(replace(replace(replace(replace(replace(replace(p.source, char(8217), char(39)), "
               "',', ' '), '.', ' '), ';', ' '), ':', ' '), '(', ' '), ')', ' '), '  ', ' ') || ' ')")
SOURCE_NORM = "replace(replace(%s, '  ', ' '), '  ', ' ')" % SOURCE_NORM
LTMS_KINDS = {"Ms": ("Manuscript", "Ms"), "Lt": ("Letter", "Lt", "Ltr")}


def ltms_original(lt):
    """(heading, paragraphs, editors' notes) of a letter or manuscript in the Letters and Manuscripts
    volumes, or None when it is not there."""
    code, doc = lt[0], lt[1]
    prefix = "%s, %s, par. " % (code, doc)
    row = db().execute("SELECT p.work_id, p.heading, count(*) AS n FROM paras p WHERE p.ref_code=? AND p.ref >= ? "
                       "AND p.ref < ? GROUP BY p.work_id, p.heading ORDER BY n DESC LIMIT 1",
                       (code, prefix, prefix + "\uffff")).fetchone()
    if not row:
        return None
    notes = [r[0] for r in db().execute(
        "SELECT text FROM paras WHERE work_id=? AND heading=? AND ref IS NULL AND main=0 ORDER BY id",
        (row["work_id"], row["heading"])) if re.search(r"published in|Formerly|used in", r[0])]
    return row["heading"], row["n"], notes


def from_letter(a, asked, lt, limit, offset, ids):
    """egw2_from_source for 'Manuscript 15, 1906' or 'Letter 86, 1906, 3': the original in the Letters and
    Manuscripts volumes, then the compilation paragraphs that cite it, whether the note says Manuscript,
    Ms or MS (Letter, Lt or Ltr)."""
    code, doc = lt[0], lt[1]
    kind, rest = doc.split(" ", 1)                       # "Ms", "15, 1906"
    num, year = [x.strip() for x in rest.split(",")]
    out = []
    orig = ltms_original(lt)
    if orig:
        heading, n, notes = orig
        vol = int(re.match(r"\d+", code).group())
        out.append("The original: {%s, %s} %s (Letters and Manuscripts, volume %d; %d paragraphs). Read it "
                   "with egw2_get '%s' or egw2_read work=%s heading='%s'."
                   % (code, doc, heading.split(" \u2014 ", 1)[1] if " \u2014 " in heading else heading,
                      vol, n, doc, code, doc))
        for t in notes:
            out.append("Editors' note: " + t)
    else:
        out.append("%s is not in the Letters and Manuscripts volumes of this index." % doc)
    conds = ["%s LIKE ?" % SOURCE_NORM for _ in LTMS_KINDS[kind]]
    params = ["%% %s %s %s %%" % (k, num, year) for k in LTMS_KINDS[kind]]
    where = ["p.source IS NOT NULL", "(" + " OR ".join(conds) + ")"]
    if ids:
        where.append("p.work_id IN (%s)" % ",".join("?" * len(ids)))
        params += ids
    frm = "FROM paras p JOIN works w ON w.id=p.work_id WHERE " + " AND ".join(where)
    total = db().execute("SELECT count(*) " + frm, params).fetchone()[0]
    if not total:
        out.append("No compilation paragraph in this index gives %s as its source." % doc)
        return "\n\n".join(out)
    rows = db().execute("SELECT p.*, w.code AS wcode, w.title, w.year, w.section, w.library, w.author AS wauthor "
                        + frm + " ORDER BY p.id LIMIT ? OFFSET ?", params + [limit, offset]).fetchall()
    full = arg_bool(a, "full_text", True)
    out.append("%d paragraphs give %s as their source (%s; showing %d-%d)."
               % (total, doc, " or ".join("%s %s, %s" % (k, num, year) for k in LTMS_KINDS[kind]),
                  offset + 1, offset + len(rows)))
    for r in rows:
        out.append(fmt_para(r) if full else "%s\n   Source: %s" % (cite(r), r["source"]))
    if total > offset + len(rows):
        out.append("More: offset=%d" % (offset + len(rows)))
    return clip(("\n\n" if full else "\n").join(out))


def t_from_source(a):
    """Paragraphs of compilations whose printed source matches, e.g. 'Ministry of Healing, 349' or 'RH June 10, 1902'."""
    q = (a.get("source") or "").strip()
    if not q:
        raise ValueError("Give a source, e.g. 'The Ministry of Healing, 349' or 'Review and Herald, June 10, 1902'.")
    limit = arg_int(a, "limit", 30, 1, 100)
    offset = arg_int(a, "offset", 0, 0)
    ids = find_work_ids(arg_list(a, "works"))
    asked = q
    lt = None
    try:
        lt = ltms_parse(re.sub(r"\s+", " ", q.strip(" .").replace("\u2013", "-")))
    except ValueError:
        pass
    if lt:
        return from_letter(a, asked, lt, limit, offset, ids)
    read_as = expand_source_code(q)
    if read_as:
        q = read_as
    q = q.replace("\u2019", "'")
    # the source note with punctuation turned to spaces, padded, so " 7 14 " finds "7:14" but not "5:146"
    norm = ("(' ' || replace(replace(replace(replace(replace(replace(replace(replace(p.source, char(8217), char(39)), "
            "',', ' '), '.', ' '), ';', ' '),"
            " ':', ' '), '(', ' '), ')', ' '), '  ', ' ') || ' ')")
    norm = "replace(replace(%s, '  ', ' '), '  ', ' ')" % norm

    def run(conds, params):
        where = ["p.source IS NOT NULL"] + conds
        if ids:
            where.append("p.work_id IN (%s)" % ",".join("?" * len(ids)))
            params = params + ids
        frm = "FROM paras p JOIN works w ON w.id=p.work_id WHERE " + " AND ".join(where)
        return frm, params, db().execute("SELECT count(*) " + frm, params).fetchone()[0]

    # 1. the citation as written (punctuation and a leading "The" ignored), e.g. "Review and Herald, July 9, 1901"
    phrase = re.sub(r"^the\s+", "", re.sub(r"[\s,.;:()]+", " ", q).strip(), flags=re.I)
    frm, params, total = run([norm + " LIKE ?"], ["% " + phrase + " %"])
    how = "the citation"
    if not total:
        # 2. every word, and every number as a whole number: "7:14" stays volume 7, page 14
        conds, params2 = [], []
        for num in re.findall(r"\d+(?:\s*:\s*\d+)?", q):
            # a whole number, colon kept: "7:14" finds "7:14 (1902)" and "7:14, 15", not "5:146" or "Dec. 7, 14"
            conds.append("(' ' || p.source || ' ') GLOB ?")
            params2.append("*[^0-9]" + re.sub(r"\s*:\s*", ":", num) + "[^0-9]*")
        for word in re.findall(r"[^\W\d_][\w\u2019'.-]*", q):
            word = word.strip(".")
            if word.lower() in FROM_STOP or len(word) < 2:
                continue
            conds.append(norm + " LIKE ?")
            params2.append("% " + word + "%")
        if conds:
            frm, params, total = run(conds, params2)
        how = "all the words"
    if not total:
        return "No paragraph gives a source matching %r%s." % (asked, " (read as %r)" % read_as if read_as else "")
    rows = db().execute("SELECT p.*, w.code AS wcode, w.title, w.year, w.section, w.library, w.author AS wauthor "
                        + frm + " ORDER BY p.id LIMIT ? OFFSET ?", params + [limit, offset]).fetchall()
    full = arg_bool(a, "full_text", True)
    parts = (["read as %r" % read_as] if read_as else []) + \
        (["the citation"] if how == "the citation" else
         ["no note gives that citation exactly, so these are notes that contain all its words, and its numbers "
          "as written (7:14 is volume 7, page 14)"])
    out = ["%d paragraphs give a source matching %r (%s; showing %d-%d)."
           % (total, asked, "; ".join(parts), offset + 1, offset + len(rows))]
    for r in rows:
        out.append(fmt_para(r) if full else "%s\n   Source: %s" % (cite(r), r["source"]))
    if total > offset + len(rows):
        out.append("More: offset=%d" % (offset + len(rows)))
    return clip(("\n\n" if full else "\n").join(out))


STR, INT, BOOL = {"type": "string"}, {"type": "integer"}, {"type": "boolean"}
WORKS = {"type": "array", "items": {"type": "string"},
         "description": "Limit to these work codes, e.g. [\"DA\",\"GC\",\"RH\"]."}
SECTION = dict(STR, description="Collection within a library: BOOKS, PERIODICALS, PAMPHLETS, MANUSCRIPT RELEASES, "
                                 "LETTERS AND MANUSCRIPTS, MISCELLANEOUS COLLECTIONS (Ellen White); BIOGRAPHY; REFERENCE WORKS, "
                                 "ADVENTIST BELIEFS, COUNSELS FOR YOUTH; RESEARCH "
                                 "DOCUMENTS; STORIES; STUDY GUIDES; HISTORICAL WORKS; and for the pioneers BOOKS, "
                                 "PAMPHLETS, PERIODICALS, LETTERS, SERMONS, STUDY GUIDES.")
LIBRARY = dict(STR, description="Which writings: EGW = Ellen G. White (default; books, her SDA Bible Commentary "
                                "comments, periodicals, pamphlets, "
                                "Manuscript Releases, her letters and manuscripts 1844-1915 (the 25 bound volumes), the original "
                                "Testimony pamphlets, the annotated Letters and Manuscripts and modern adaptations); BIO = "
                                "her biography (A. L. White's 6 volumes, Woman of Vision, EGW in Europe); REF = "
                                "reference works about her ministry (Messenger of the Lord, Her Critics, the Pocket EGW "
                                "Dictionary, the letters and manuscripts file indexes ...), the White Estate's Adventist "
                                "Beliefs studies (My Journey to Life) and Counsels for Youth; DOC = "
                                "White Estate research documents (sanctuary, 1888, tithe, shut door ...); STOR = "
                                "stories about her; SG = study guides to her books; APL = Words of the Adventist Pioneers "
                                "(James White, Bates, Andrews, Uriah Smith, Loughborough, Waggoner, Jones and others, "
                                "with the Review and Herald, Signs and other early periodicals); HIST = Historical Reference Works "
                                "(D'Aubigne, Edersheim, Foxe, Luther, Wylie); or all. Several may be comma-separated, "
                                "e.g. \"EGW,BIO\". When works are given, the default is every library those works "
                                "belong to.")
COMMON = {"library": LIBRARY, "works": WORKS, "section": SECTION,
          "year_from": dict(INT, description="Year of a periodical issue, letter or manuscript, else the work's publication year."),
          "year_to": dict(INT, description="Up to this year (periodical issue, letter or manuscript, else the work's publication year)."),
          "include_editorial": dict(BOOL, description="Also search prefaces, forewords and compilers' notes (default false).")}

TOOLS = [
    ("egw2_search", t_search,
     "Full-text search of Ellen G. White's writings as published today by the White Estate (egwwritings.org "
     "EPUB editions; default) and, with library, her biography, reference works about her ministry, White "
     "Estate research documents, stories about her, study guides, the Words of the Adventist Pioneers and "
     "the Historical Reference Works. Returns "
     "paragraphs with their exact {references}, and the original source of compilation paragraphs.",
     dict({"query": dict(STR, description="Words to find. Quote a phrase inside the query; add * for a prefix (sanctif*)."),
           "mode": dict(STR, enum=["all", "phrase", "any", "near", "fts"],
                        description="all words (default), exact phrase, any word, words near each other, or raw SQLite FTS5 syntax."),
           "distance": dict(INT, description="For mode=near: max words apart (default 10)."),
           "sort": dict(STR, enum=["relevance", "chronological", "canonical"],
                        description="relevance (default); chronological = oldest first by issue date or publication "
                                    "year; canonical = book order."),
           "full_text": dict(BOOL, description="Return whole paragraphs instead of snippets."),
           "limit": dict(INT, description="1-100, default 20."),
           "offset": dict(INT, description="Skip this many results, to page on (default 0).")}, **COMMON),
     ["query"]),
    ("egw2_count", t_count,
     "Count how often a word or phrase occurs, broken down by work, collection and optionally decade. "
     "Set library to compare Ellen White with the pioneers, her biography or other libraries. "
     "Compilations count under their compilation year, periodicals under the issue date.",
     dict({"query": dict(STR, description="Word or phrase to count; same syntax as egw2_search."),
           "mode": dict(STR, enum=["all", "phrase", "any", "near", "fts"], description="As in egw2_search (default all)."),
           "distance": dict(INT, description="For mode=near: max words apart (default 10)."),
           "by_decade": dict(BOOL, description="Add a breakdown by decade."),
           "limit": dict(INT, description="Works to list (default 40).")}, **COMMON),
     ["query"]),
    ("egw2_get", t_get,
     "Get the exact text of paragraphs by reference: 'DA 123.2', 'DA 123.2-4', 'DA 123' (whole page), "
     "'DA 123-125', 'DA 123.2-124.1', '1MR 45.3', 'RH, November 21, 1907 par. 3', 'ST Jan 2 1893' "
     "(whole article). Biography as '1BIO 123.4'; research documents and reference works by page too, "
     "e.g. 'MOL 145.2'; the few works without page numbers as 'IRI ¶1'; the Pocket EGW Dictionary by headword, 'EGWD abstemious.2'. Adventist Pioneers as the CD-ROM "
     "cites them, '1846 ORLC, LOM 36.1' or 'November 6, 1856 UrSe, ARSH 4.1', or simply 'LOM 36.1'. "
     "Ellen White's letters and manuscripts as 'Lt 70, 1891, par. 1', 'Ms 75, 1897, pars. 2-4' or 'Lt 70, 1891' "
     "(the whole document), with or without the volume ('7LtMs, Lt 70, 1891, par. 1'). "
     "Index-style lists such as 'PP 317, 320-3; 3T 296' work too. "
     "Separate several refs with ';'. Use this to verify a quotation.",
     {"refs": dict(STR, description="One or more references separated by ';'.")}, ["refs"]),
    ("egw2_context", t_context,
     "Show the paragraphs before and after a reference, to read a quotation in context.",
     {"ref": dict(STR, description="A reference, e.g. 'SC 57.2' or 'RH, November 21, 1907 par. 2'."),
      "before": dict(INT, description="Default 3, max 40."),
      "after": dict(INT, description="Default 3, max 40.")}, ["ref"]),
    ("egw2_read", t_read,
     "Read a work in order: from a chapter/article heading, from a reference, or from a paragraph number.",
     {"work": dict(STR, description="Work code, e.g. DA, GC, 1T, RH."),
      "heading": dict(STR, description="Text contained in the chapter or article heading."),
      "from_ref": dict(STR, description="Start at this reference, e.g. 'SC 57.1'."),
      "start": dict(INT, description="Paragraph sequence number in the work (default 1)."),
      "count": dict(INT, description="Paragraphs to return, max 80, default 25.")}, ["work"]),
    ("egw2_list_works", t_list_works,
     "List works with their codes, by library: Ellen White's writings, her biography, reference works, "
     "research documents, stories, study guides, the Adventist Pioneers and the Historical Reference Works. "
     "Search by title, code "
     "or author.",
     {"library": dict(STR, description="EGW, BIO, REF, DOC, STOR, SG, APL, HIST or all (default all)."), "section": SECTION,
      "query": dict(STR, description="Text in the title, code or author name.")}, []),
    ("egw2_outline", t_outline,
     "List the chapters of a book, or the articles of a periodical, with the reference each starts at.",
     {"work": dict(STR, description="Work code, e.g. DA or RH."),
      "year": dict(INT, description="Periodicals: only articles from this year."),
      "contains": dict(STR, description="Only headings containing this text."),
      "limit": dict(INT, description="Headings to show, default 150."),
      "offset": dict(INT, description="Skip this many headings, to page on.")}, ["work"]),
    ("egw2_scripture", t_scripture,
     "Find the paragraphs that cite a Bible passage by chapter and verse, e.g. 'John 3:16', "
     "'Rev 14:6-12', 'Daniel 8'. Set library for the pioneers, the biography and other libraries.",
     dict({"reference": dict(STR, description="A Bible reference: 'John 3:16', 'Jn 3:16', 'I John 4:8', 'Rev 14:6-12', "
                                               "'Daniel 8' (whole chapter)."),
           "sort": dict(STR, enum=["books_first", "chronological"],
                        description="books_first (default): books, then other collections; chronological: oldest first."),
           "full_text": dict(BOOL, description="Whole paragraphs (default true) or just references."),
           "limit": dict(INT, description="1-100, default 25."),
           "offset": dict(INT, description="Skip this many results, to page on.")}, **COMMON), ["reference"]),
    ("egw2_define", t_define,
     "Define a word from Noah Webster's 1828 American Dictionary, the meaning English words had in Ellen "
     "White's day (e.g. 'conversation', 'prevent', 'peculiar'). The whole dictionary when the index was "
     "built with webster_from_cdrom.py (egw2_about says which); otherwise the EPUB's letters A to E only.",
     {"word": dict(STR, description="The word to define."),
      "search": dict(STR, description="Words to find inside definitions (instead of word)."),
      "mode": dict(STR, enum=["all", "phrase", "any"], description="For search: how words must match (default all)."),
      "limit": dict(INT, description="Entries to show, default 10.")}, []),
    ("egw2_from_source", t_from_source,
     "Find the paragraphs of compilations that were drawn from a given original, using the source each "
     "paragraph cites, e.g. 'The Ministry of Healing, 349', 'Review and Herald, June 10, 1902', 'Manuscript 12, 1894'. "
     "The exact citation is matched first; if none, any source note containing all its words and its numbers "
     "as written ('7:14' is volume 7, page 14, never 5:146). Shows where a passage was reprinted. A source "
     "printed at the end of the paragraph itself ('...\u2014Testimonies for the Church 7:14 (1902).' or, as in "
     "the Bible Commentary, '... (MS 15, 1906).') counts too. A book code with a page, such as '7T 14' or "
     "'MH 349', is read as its title. For a letter or manuscript ('Manuscript 15, 1906', 'Letter 86, 1906, 3') "
     "the original in the Letters and Manuscripts volumes is named first, with the editors' note on where it "
     "was published, and Manuscript, Ms and MS (Letter, Lt and Ltr) are taken as the same.",
     {"source": dict(STR, description="Words of the source, e.g. 'Signs of the Times, August 5, 1875'."),
      "works": WORKS, "full_text": dict(BOOL, description="Whole paragraphs (default true) or just references."),
      "limit": dict(INT, description="1-100, default 30."),
      "offset": dict(INT, description="Skip this many results, to page on.")}, ["source"]),
    ("egw2_about", t_about, "Describe the local index: libraries, build date and contents.", {}, []),
]
TOOL_MAP = {t[0]: t[1] for t in TOOLS}


def tool_list():
    return [{"name": n, "description": d,
             "inputSchema": {"type": "object", "properties": props, "required": req},
             "annotations": {"readOnlyHint": True, "openWorldHint": False}}
            for n, _, d, props, req in TOOLS]


# ------------------------------------------------------------------ JSON-RPC over stdio
def send(msg):
    sys.stdout.buffer.write(json.dumps(msg, ensure_ascii=False).encode("utf-8") + b"\n")
    sys.stdout.buffer.flush()


def handle(req):
    if not isinstance(req, dict):
        send({"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}})
        return
    method, rid = req.get("method"), req.get("id")
    if rid is None:
        return  # notification
    try:
        if method == "initialize":
            want = (req.get("params") or {}).get("protocolVersion")
            result = {"protocolVersion": want if want in PROTOCOLS else PROTOCOLS[0],
                      "capabilities": {"tools": {"listChanged": False}},
                      "serverInfo": SERVER_INFO,
                      "instructions": "Local search of Ellen G. White's writings from the White Estate's EPUB "
                                      "editions. Quote only text returned by these tools and give its {reference}."}
        elif method == "tools/list":
            result = {"tools": tool_list()}
        elif method == "tools/call":
            p = req.get("params") or {}
            fn = TOOL_MAP.get(p.get("name"))
            if not fn:
                send({"jsonrpc": "2.0", "id": rid,
                      "error": {"code": -32602, "message": "Unknown tool %s" % p.get("name")}})
                return
            args = p.get("arguments") or {}
            if not isinstance(args, dict):
                args = {}
            try:
                result = {"content": [{"type": "text", "text": fn(args)}]}
            except Exception as e:  # reported to the model as a tool error
                if not isinstance(e, ValueError):
                    traceback.print_exc(file=sys.stderr)
                result = {"content": [{"type": "text", "text": "Error: %s" % e}], "isError": True}
        elif method == "ping":
            result = {}
        elif method in ("resources/list", "prompts/list"):
            result = {"resources": []} if method == "resources/list" else {"prompts": []}
        else:
            send({"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "Method not found"}})
            return
        send({"jsonrpc": "2.0", "id": rid, "result": result})
    except Exception as e:
        traceback.print_exc(file=sys.stderr)
        send({"jsonrpc": "2.0", "id": rid, "error": {"code": -32603, "message": str(e)}})


def main():
    for line in sys.stdin.buffer:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line.decode("utf-8"))
        except Exception:
            send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
            continue
        if isinstance(req, list):
            for r in req:
                handle(r)
        else:
            handle(req)


if __name__ == "__main__":
    main()
