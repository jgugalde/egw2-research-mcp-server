r"""Write EPUBs for the English titles that egwwritings.org shows but offers no EPUB of,
from the White Estate's own content packages (the text and references its reader
downloads).

    python site2epub.py [--catalogue] [--download] [--update-works] [--codes CODE,CODE] [data]

--catalogue  asks the site for every English title, and lists in
             data/site_json/catalogue.json those without an EPUB in the EGW Writings
             and Reference collections. Titles the site sells or keeps for signed-in
             users are left out; so are the 25 Letters and Manuscripts volumes,
             which ltms2epub.py makes.
--download   fetches each listed title's package into data/site_json/CODE.zip and
             checks it against the hash the site gives for it.
Then each title becomes data/en_CODE.epub, unless the package holds no text of its
own (Christ Our Saviour only points to The Story of Jesus).
--update-works adds or refreshes the titles' entries in works.json (PLACE says which
library and collection each goes in; the Topical Index is listed but skipped).

Every paragraph keeps the site's reference as data attributes (data-ref, page and
paragraph, or the issue date for a periodical), with its chapter and subheading;
build_index.py reads them for works marked "refs": "embedded" in works.json. The
site's notes become EPUB footnotes. Paragraphs under a Preface, Foreword or similar
heading, or wholly in the White Estate's editorial spans, are marked data-main="0".

The text is (c) the Ellen G. White Estate and its publishers and is for your
personal use: the files stay in the git-ignored data/ folder.
"""
import hashlib
import json
import os
import re
import sys
import urllib.request
import zipfile
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ltms2epub import CONTAINER, clean, esc, iso_date, plain, read_volume   # noqa: E402

SITE, API = "https://egwwritings.org", "https://a.egwwritings.org"
UA = {"User-Agent": "Mozilla/5.0 (egw2-research build script)"}   # the media host refuses Python's default
PER_FILE = 1500
COLLECTIONS = ("EGW Writings", "Reference")
EDITORIAL_HEAD_RE = re.compile(r"^(?:preface|foreword|introduction|introductory|to the reader|"
                               r"publishers?'? ?(?:preface|note|foreword)|editors?'? ?note|"
                               r"(?:a )?word to the reader|acknowledg(?:e)?ments?|about this book|"
                               r"information about this book)\b", re.I)
NON_EGW = re.compile(r'<span class="non-egw-[a-z]+">.*?</span>', re.S)
MONTHS = "January February March April May June July August September October November December".split()


# Where each title goes in works.json: (library, section), by the site's collection, with the
# exceptions after it. The adaptations say so in brackets after their title, as their forewords do.
PLACE = {"EGW Writings › Books": ("EGW", "BOOKS"), "EGW Writings › Devotionals": ("EGW", "BOOKS"),
         "EGW Writings › Modern English": ("EGW", "BOOKS"), "EGW Writings › The Conflict": ("EGW", "BOOKS"),
         "EGW Writings › Pamphlets": ("EGW", "PAMPHLETS"), "EGW Writings › Periodicals": ("EGW", "PERIODICALS"),
         "EGW Writings › Letters & Manuscripts › Annotated": ("EGW", "LETTERS AND MANUSCRIPTS"),
         "EGW Writings › Letters & Manuscripts › Indexes": ("REF", "REFERENCE WORKS"),
         "Reference › Adventist Beliefs": ("REF", "ADVENTIST BELIEFS"),
         "Reference › Counsels for Youth": ("REF", "COUNSELS FOR YOUTH"),
         "Reference › Dictionary": ("REF", "REFERENCE WORKS"),
         "Reference › EGW Reference Works": ("REF", "REFERENCE WORKS"),
         "Reference › EGW Research Documents": ("DOC", "RESEARCH DOCUMENTS"),
         "Reference › Historical Reference Works": ("HIST", "HISTORICAL WORKS"),
         "Reference › EGW Topical Index": ("REF", "REFERENCE WORKS")}
LABELS = {"1TC": "Adaptation in today's language of Patriarchs and Prophets - not her exact words",
          "2TC": "Adaptation in today's language of Prophets and Kings - not her exact words",
          "3TC": "Adaptation in today's language of The Desire of Ages - not her exact words",
          "4TC": "Adaptation in today's language of The Acts of the Apostles - not her exact words",
          "5TC": "Adaptation in today's language of The Great Controversy - not her exact words",
          "SH": "Selected and adapted from The Story of Redemption",
          "SRE": "Easy English edition of The Story of Redemption - not her exact words",
          "2ChS": "formerly Welfare Ministry, with new pages"}
SKIP = {"TopIndex": "the Topical Index (an index, not text; egw-research has it as egw_topic)"}


def works_entries(titles, data):
    out = []
    for t in titles:
        fn = "en_%s.epub" % safe(t["code"])
        if t["code"] not in SKIP and not os.path.exists(os.path.join(data, fn)):
            continue                                  # no text of its own (Christ Our Saviour)
        if t["folder"] not in PLACE:
            sys.exit("%s is in the site's collection %r, which PLACE does not list yet: add it, with the library "
                     "and collection it goes in." % (t["code"], t["folder"]))
        lib, sec = PLACE[t["folder"]]
        title = t["title"]
        year = int(t["pub_year"]) if str(t.get("pub_year") or "").isdigit() else None
        if year and not re.search(r"\(\d{4}", title):
            title = "%s (%d)" % (title, year)
        if t["code"] in LABELS:
            title += " [%s]" % LABELS[t["code"]]
        author = {"Ellen Gould White": "Ellen G. White"}.get(t.get("author"), t.get("author"))
        if t["code"] in ("LtsIdx", "MssIdx"):              # the White Estate's indexes of her files
            author = "Ellen G. White Estate"
        out.append({"file": fn, "code": t["code"], "title": title, "library": lib, "section": sec, "year": year,
                    "author": author, "old_code": None, "skip": SKIP.get(t["code"]), "refs": "embedded",
                    "notes": "sources",
                    "rebuilt_from": "egwwritings.org content package, book %d (site2epub.py)" % t["book_id"]})
    return out


def safe(code):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", code)


def token():
    req = urllib.request.Request(SITE + "/api/getToken", headers=UA)
    return json.load(urllib.request.urlopen(req, timeout=30))["access_token"]


def api(path, tok):
    req = urllib.request.Request(path if path.startswith("http") else API + path,
                                 headers=dict(UA, Authorization="Bearer " + tok))
    return json.load(urllib.request.urlopen(req, timeout=60))


# ---------------------------------------------------------------- the list of titles
def catalogue(dst):
    tok = token()
    names = {}

    def walk(nodes, path):
        for n in nodes:
            p = path + [n["name"]]
            names[n["folder_id"]] = p
            walk(n.get("children") or [], p)
    walk(api("/content/languages/en/folders", tok), [])
    books, url = [], "/content/books?lang=en&limit=100&page=1"
    while url:
        r = api(url, tok)
        books += r["results"]
        url = r["next"]
    out = []
    for b in books:
        path = names.get(b["folder_id"], ["?"])
        if (b.get("files") or {}).get("epub") or not b.get("download") or b["permission_required"] != "public":
            continue
        if path[0] not in COLLECTIONS or "Bound Volumes" in path:
            continue
        out.append({k: b.get(k) for k in ("book_id", "code", "title", "type", "subtype", "pub_year", "author",
                                          "publisher", "description", "download", "last_modified", "npages")}
                   | {"folder": " › ".join(path)})
    os.makedirs(dst, exist_ok=True)
    json.dump(out, open(os.path.join(dst, "catalogue.json"), "w", encoding="utf8"), ensure_ascii=False, indent=0)
    print("%d English titles; %d without an EPUB in %s" % (len(books), len(out), " and ".join(COLLECTIONS)))
    return out


def download(dst, titles):
    tok = token()

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    opener = urllib.request.build_opener(NoRedirect)
    for b in titles:
        want = re.search(r"hash=([0-9a-f]{32})", b["download"]).group(1)
        path = os.path.join(dst, safe(b["code"]) + ".zip")
        if os.path.exists(path) and hashlib.md5(open(path, "rb").read()).hexdigest() == want:
            continue
        req = urllib.request.Request("%s/content/books/%d/download" % (API, b["book_id"]),
                                     headers=dict(UA, Authorization="Bearer " + tok))
        try:
            opener.open(req, timeout=60)
            sys.exit("%s: the site did not redirect to the package" % b["code"])
        except urllib.error.HTTPError as e:
            loc = e.headers.get("Location")
            if e.code not in (301, 302, 303, 307) or not loc:
                raise
        data = urllib.request.urlopen(urllib.request.Request(loc, headers=UA), timeout=180).read()
        if hashlib.md5(data).hexdigest() != want:
            sys.exit("%s: download does not match its hash" % b["code"])
        open(path, "wb").write(data)
        print("%-9s %9d bytes" % (b["code"], len(data)))


# ---------------------------------------------------------------- references
def reference(code, rs, periodical):
    """The site's refcode_short as embedded attributes, or None for an unnumbered line."""
    if not rs:
        return None
    if periodical:      # "LifeBoat September 1,  1909.3" -> "LifeBoat, September 1, 1909 par. 3"
        m = re.match(r"^\S+ ([A-Z][a-z]+) (\d{1,2}),\s+(\d{4})\.(\d+)$", rs)
        if m and m.group(1) in MONTHS and int(m.group(4)) >= 1:
            mon, day, year, para = m.groups()
            return {"data-ref": "%s, %s %d, %s par. %s" % (code, mon, int(day), year, para), "data-para": para,
                    "data-date": "%s-%02d-%02d" % (year, MONTHS.index(mon) + 1, int(day))}
        return None
    m = re.match(r"^\S+ ([0-9]+|[ivxlcdm]+)\.(\d+)$", rs)           # "CR 5.2", "FJAJ i.3"
    if m and int(m.group(2)) >= 1:
        pg, para = m.groups()
        a = {"data-ref": rs, "data-plabel": pg, "data-para": para}
        if pg.isdigit():
            a["data-page"] = pg
        return a
    m = re.match(r"^\S+ (.*)\.(\d+)$", rs)           # "EGWD abstemious.1", "TopIndex .Aaron.28"
    if m and int(m.group(2)) >= 1:
        return {"data-ref": rs, "data-plabel": m.group(1), "data-para": m.group(2)}
    return None                                       # "PH077 .0", "LtsIdx", "CR 5" (a heading's page)


def is_editorial_text(content):
    """All of the paragraph's text is in the White Estate's editorial spans."""
    rest = NON_EGW.sub("", re.sub(r'<sup class="footnote">.*?</a></sup>', "", content or "", flags=re.S))
    return bool(plain(content)) and not plain(rest).strip(" []().,;:")


# ---------------------------------------------------------------- one title
def write_epub(dst, info, order, cover, meta, fix=None, extra=None):
    """fix(p, attrs) -> attrs may rewrite a paragraph's attributes; extra(p) -> [(attrs, text)] gives
    paragraphs to add after element p (aplsite2epub.py uses both for the Adventist Pioneers)."""
    code, title = info["code"], info["title"]
    periodical = info.get("type") == "periodical"
    files, cur = [], []
    heads = {}                    # level -> text of the latest heading at that level
    editorial_level = None        # the heading level that made the following text editorial
    issue_date = None
    nav = []
    stats = {"paras": 0, "refs": 0, "notes": 0, "editorial": 0, "dup_refs": 0}
    seen = set()

    def body_count():
        return sum(1 for x in cur if x[0] == "p")

    def add_extra(p):
        for xa, xtext in (extra(p) if extra else ()):
            a = "".join(' %s="%s"' % (k, esc(str(v))) for k, v in xa.items() if v not in (None, ""))
            cur.append(("p", '<p class="standard-indented"%s>%s</p>' % (a, esc(xtext)), []))
            stats["paras"] += 1

    for p in order:
        et, st = p["element_type"], p["element_subtype"] or ""
        body, notes = clean(p["content"])
        if re.fullmatch(r"h[1-6]", et):
            lvl = int(et[1])
            text = plain(p["content"])
            if lvl >= 2 and ((lvl <= 3 and body_count() >= 300) or body_count() >= PER_FILE):
                files.append(list(cur))
                cur.clear()
            for k in [k for k in heads if k >= lvl]:
                del heads[k]
            heads[lvl] = text
            if editorial_level is not None and lvl <= editorial_level:
                editorial_level = None
            if lvl >= 2 and EDITORIAL_HEAD_RE.match(text):
                editorial_level = lvl
            if periodical:
                d = iso_date(text)
                if d and len(d) == 10:
                    issue_date = d
            hid = "h%s" % p["para_id"].split(".")[1]
            if 2 <= lvl <= 3:
                nav.append([lvl, text, len(files), hid])
            cls = ' class="%s"' % st if st else ""
            cur.append(("h", '<%s id="%s"%s>%s</%s>' % (et, hid, cls, body, et), notes))
            add_extra(p)
            continue
        # paragraphs, tables and lists
        chapter = " — ".join(heads[k] for k in sorted(heads) if 2 <= k <= 3) or None
        sub = " — ".join(heads[k] for k in sorted(heads) if k >= 4) or None
        attrs = reference(code, p["refcode_short"], periodical) or {}
        if attrs.get("data-ref"):
            stats["refs"] += 1
            if attrs["data-ref"] in seen:
                stats["dup_refs"] += 1
            seen.add(attrs["data-ref"])
            attrs["data-code"] = code
        main = 0 if (editorial_level is not None or is_editorial_text(p["content"]) or st == "periodicalauthor"
                     or (periodical and not issue_date)) else 1
        stats["editorial"] += 1 - main
        attrs.update({"data-heading": chapter, "data-sub": sub, "data-main": str(main)})
        if periodical and issue_date:
            attrs.setdefault("data-date", issue_date)
        if fix:
            attrs = fix(p, attrs)
        a = "".join(' %s="%s"' % (k, esc(v)) for k, v in attrs.items() if v not in (None, ""))
        cls = st or "standard-indented"
        if et == "table":
            inner = body if body.lstrip().startswith("<tbody") else "<tbody>%s</tbody>" % body
            cur.append(("p", '<table class="%s"%s>%s</table>' % (cls, a, inner), notes))
        elif et in ("ul", "ol") and "<li" in body:
            # the reader takes each list item as a block: the list's reference goes on its first item
            rest = "".join(' %s="%s"' % (k, esc(v)) for k, v in attrs.items()
                           if v not in (None, "") and k not in ("data-ref", "data-para", "data-page", "data-plabel"))
            n = [0]

            def li(m):
                n[0] += 1
                return "<li%s%s>" % (m.group(1), a if n[0] == 1 else rest)
            cur.append(("p", '<%s class="%s">%s</%s>' % (et, cls, re.sub(r"<li((?: [^>]*)?)>", li, body), et), notes))
        else:
            cur.append(("p", '<p class="%s"%s>%s</p>' % (cls, a, body), notes))
        stats["paras"] += 1
        add_extra(p)
    if cur:
        files.append(cur)

    manifest, spine = [], []
    with zipfile.ZipFile(dst, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", CONTAINER, compress_type=zipfile.ZIP_DEFLATED)
        for i, part in enumerate(files):
            lines, foot, k = [], [], 0
            for kind, markup, notes in part:
                for j, note in enumerate(notes):        # footnotes, and chapter endnotes (sources)
                    k += 1
                    kind = getattr(note, "kind", "footnote")
                    nid = "%02d_%d" % (i, k)               # ids unique in the whole book, as the notes are matched by id
                    markup = markup.replace("\x00NOTE%d\x00" % j, '<sup class="%s"><a class="%s" id="ft%s" '
                                            'href="#fn%s">%d</a></sup>' % (kind, kind, nid, nid, k), 1)
                    foot.append('\t<p class="%s"><sup class="%s"><a class="%s" id="fn%s" href="#ft%s">%d</a>'
                                '</sup> %s</p>' % (kind, kind, kind, nid, nid, k, note))
                    stats["notes"] += 1
                lines.append("\t" + markup)
            if foot:
                lines += ['\t<hr class="footnote" />'] + foot
            name = "content%02d.xhtml" % i
            z.writestr("OEBPS/" + name, '<?xml version="1.0" encoding="utf-8" ?>\n<html xmlns="http://www.w3.org/'
                       '1999/xhtml">\n<head><title>%s</title></head>\n<body>\n<div class="chapter" id="c%02d">\n%s\n'
                       "</div>\n</body></html>" % (esc(title), i, "\n".join(lines)), compress_type=zipfile.ZIP_DEFLATED)
            manifest.append('<item id="c%02d" href="%s" media-type="application/xhtml+xml"/>' % (i, name))
            spine.append('<itemref idref="c%02d"/>' % i)
        items = []
        for lvl, text, fi, hid in nav:
            link = '<a href="content%02d.xhtml#%s">%s</a>' % (fi, hid, esc(text) or "&#8203;")
            items.append((lvl, link))
        nav_html = build_nav(items)
        z.writestr("OEBPS/nav.xhtml", '<?xml version="1.0" encoding="utf-8"?>\n<html xmlns="http://www.w3.org/1999/'
                   'xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>%s</title></head><body><nav '
                   'epub:type="toc" id="toc"><h1>%s</h1>%s</nav></body></html>' % (esc(title), esc(title), nav_html),
                   compress_type=zipfile.ZIP_DEFLATED)
        manifest.append('<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>')
        cover_meta = ""
        if cover:
            z.writestr("OEBPS/cover.jpg", cover, compress_type=zipfile.ZIP_STORED)
            manifest.append('<item id="cover" href="cover.jpg" media-type="image/jpeg" properties="cover-image"/>')
            cover_meta = '<meta name="cover" content="cover"/>'
        z.writestr("OEBPS/content.opf", (
            '<?xml version="1.0" encoding="utf-8"?>\n<package xmlns="http://www.idpf.org/2007/opf" '
            'unique-identifier="uuid" version="3.0">\n<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">\n'
            "<dc:title>%s</dc:title><dc:creator>%s</dc:creator><dc:language>en</dc:language>\n"
            "<dc:date>%s</dc:date><dc:publisher>%s</dc:publisher>\n"
            '<dc:identifier id="uuid">egwwritings-%s-%s</dc:identifier>\n'
            "<dc:source>egwwritings.org, book %s (%s)</dc:source>\n<dc:description>%s</dc:description>\n"
            '<meta property="dcterms:modified">%s</meta>%s\n</metadata>\n<manifest>%s</manifest>\n'
            "<spine>%s</spine></package>"
            % (esc(title), esc(info.get("author") or ""), esc(info.get("pub_year") or ""),
               esc(info.get("publisher") or "Ellen G. White Estate"), info["book_id"], esc(code), info["book_id"],
               esc(meta.get("folder") or ""), esc(re.sub(r"<[^>]+>", " ", info.get("description") or "")),
               datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), cover_meta, "".join(manifest), "".join(spine))),
            compress_type=zipfile.ZIP_DEFLATED)
    return stats


def build_nav(items):
    """Nested <ol> from (level, link) pairs, levels 2 and 3."""
    if not items:
        return "<ol><li><a href=\"content00.xhtml\">Text</a></li></ol>"
    top = min(l for l, _ in items)
    out, open_sub = ["<ol>"], False
    for i, (lvl, link) in enumerate(items):
        if lvl == top:
            if open_sub:
                out.append("</ol></li>")
                open_sub = False
            elif i:
                out.append("</li>")
            out.append("<li>" + link)
        else:
            if not open_sub:
                if i == 0:
                    out.append("<li><a href=\"content00.xhtml\">&#8203;</a>")
                out.append("<ol>")
                open_sub = True
            out.append("<li>%s</li>" % link)
    out.append("</ol></li></ol>" if open_sub else "</li></ol>")
    return "".join(out)


def has_text(order):
    """False for a package that only points elsewhere ("Please see Story of Jesus")."""
    body = [p for p in order if p["element_type"] not in ("h1",)]
    return not (len(body) <= 1 and all(len(plain(p["content"])) < 80 and "see" in plain(p["content"]).lower()
                                       for p in body))


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    codes = None
    if "--codes" in argv:
        codes = set(argv[argv.index("--codes") + 1].split(","))
        args = [a for a in args if a != argv[argv.index("--codes") + 1]]
    out = args[0] if args else os.path.join(HERE, "data")
    src = os.path.join(out, "site_json")
    titles = catalogue(src) if "--catalogue" in argv else json.load(open(os.path.join(src, "catalogue.json"),
                                                                         encoding="utf8"))
    if codes:
        titles = [t for t in titles if t["code"] in codes]
    if "--download" in argv:
        download(src, titles)
    total = {"titles": 0, "paras": 0, "refs": 0, "notes": 0}
    skipped = []
    for t in titles:
        path = os.path.join(src, safe(t["code"]) + ".zip")
        if not os.path.exists(path):
            sys.exit("Missing %s: run with --download first." % path)
        info, order, cover = read_volume(path)
        if not has_text(order):
            skipped.append("%s (%s)" % (t["code"], plain(order[-1]["content"])))
            continue
        st = write_epub(os.path.join(out, "en_%s.epub" % safe(t["code"])), info, order, cover, t)
        total["titles"] += 1
        for k in ("paras", "refs", "notes"):
            total[k] += st[k]
        print("en_%-12s %7d paragraphs %7d references %5d notes %5d editorial%s" % (
            safe(t["code"]) + ".epub", st["paras"], st["refs"], st["notes"], st["editorial"],
            "  (%d references repeated, as on the site)" % st["dup_refs"] if st["dup_refs"] else ""))
    print("Wrote %d EPUBs: %d paragraphs, %d with references, %d notes"
          % (total["titles"], total["paras"], total["refs"], total["notes"]))
    for s in skipped:
        print("No EPUB for %s: the package has no text of its own." % s)
    if "--update-works" in argv:
        path = os.path.join(HERE, "works.json")
        cat = json.load(open(path, encoding="utf8"))
        new = works_entries(titles, out)
        codes = {e["code"] for e in new}
        keep = [e for e in cat if not (e["code"] in codes and e.get("refs") == "embedded" and e["library"] != "APL")]
        json.dump(keep + new, open(path, "w", encoding="utf8"), indent=1, ensure_ascii=False)
        print("works.json: %d entries (%d from site2epub.py)" % (len(keep) + len(new), len(new)))


if __name__ == "__main__":
    main(sys.argv[1:])
