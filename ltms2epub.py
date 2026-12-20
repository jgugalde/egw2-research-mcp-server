r"""Write Ellen White's Letters and Manuscripts, the 25 bound volumes (1LtMs to 25LtMs),
as EPUBs, one per volume, from the White Estate's own content packages.

    python ltms2epub.py [--download] [--update-works] [data]

egwwritings.org offers no EPUB of these volumes, but its reader downloads each one
as a package of JSON (the same text and references the site shows). --download
fetches the 25 packages into data/ltms_json/ (about 50 MB) and checks each against
the hash the site gives for it; without --download the packages already there are
used. Each volume becomes data/en_NLtMs.epub. --update-works adds or refreshes the
volumes' entries in works.json (library EGW, section LETTERS AND MANUSCRIPTS).

Every numbered paragraph keeps the site's own reference as data attributes
("1LtMs, Lt 3, 1847, par. 1": volume, document, paragraph), with the document
(Lt 3, 1847), its title or addressee, place and date, which build_index.py reads
for works marked "refs": "embedded" in works.json. Headings, the addressee, place,
date and publication notes stay in the text without a reference, as on the site;
the site's notes become EPUB footnotes.

The text is (c) the Ellen G. White Estate and is for your personal use: the files
stay in the git-ignored data/ folder.
"""
import hashlib
import html
import json
import os
import re
import sys
import urllib.request
import zipfile
from datetime import datetime
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = "https://egwwritings.org"
API = "https://a.egwwritings.org"
FIRST_BOOK, VOLUMES = 13961, 25          # 1LtMs is book 13961; 2LtMs..25LtMs are 14052..14075
PER_FILE = 1500                          # paragraphs per content file, split between documents

CONTAINER = """<?xml version="1.0"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>"""
XML_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
DOC_RE = re.compile(r"^(?:\d+LtMs, )?((?:Lt|Ms) \d+[a-z]?, \d{4})(?:, par\. (\d+))?$")


def book_id(vol):
    return FIRST_BOOK if vol == 1 else 14050 + vol


def esc(s):
    return html.escape(XML_BAD.sub(" ", s or ""), quote=True)


# ---------------------------------------------------------------- download
def download(dst):
    os.makedirs(dst, exist_ok=True)
    ua = {"User-Agent": "Mozilla/5.0 (egw2-research build script)"}   # the media host refuses Python's default
    tok = json.load(urllib.request.urlopen(urllib.request.Request(SITE + "/api/getToken", headers=ua),
                                           timeout=30))["access_token"]
    for vol in range(1, VOLUMES + 1):
        bid = book_id(vol)
        req = urllib.request.Request("%s/content/books/%d/download" % (API, bid),
                                     headers=dict(ua, Authorization="Bearer " + tok))
        with urllib.request.urlopen(req, timeout=120) as r:      # redirects to the package itself
            data, url = r.read(), r.geturl()
        want = re.search(r"-([0-9a-f]{32})\.zip", url)
        got = hashlib.md5(data).hexdigest()
        if want and want.group(1) != got:
            sys.exit("%dLtMs: download does not match its hash (%s, %s)" % (vol, want.group(1), got))
        open(os.path.join(dst, "%dLtMs.zip" % vol), "wb").write(data)
        print("%dLtMs  %8d bytes  md5 %s" % (vol, len(data), got))


# ---------------------------------------------------------------- one paragraph's markup
NOTE_KINDS = ("footnote", "chapterendnote", "bookendnote")


class Note(str):
    """A note's markup; .kind is footnote, chapterendnote or bookendnote (a compilation's source)."""
    kind = "footnote"


class Clean(HTMLParser):
    """Rebuild the site's paragraph markup as well-formed XHTML. Notes (<sup class="footnote">,
    "chapterendnote" or "bookendnote") are taken out and returned separately; links keep their class
    and title, not the site's ids."""
    KEEP = {"em", "strong", "i", "b", "u", "sub", "sup", "small", "span", "a", "br",
            "table", "tbody", "thead", "tr", "td", "th", "ul", "ol", "li"}
    ATTRS = ("class", "title", "value", "start", "colspan", "rowspan")

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.notes, self.stack = [], [], []
        self.note = None          # parts of the note being read
        self.note_kind = None
        self.skip = 0             # inside the note's marker text ("1", "*", "Note")
        self.note_paras = 0       # paragraphs inside the note body

    def _sink(self):
        return self.note if self.note is not None else self.out

    def _attrs(self, tag, attrs):
        keep = [(k, v) for k, v in attrs if k in self.ATTRS and v is not None]
        if tag == "a":
            href = dict(attrs).get("href") or ""
            if href.startswith("http"):
                keep.append(("href", href))
        return "".join(' %s="%s"' % (k, esc(v)) for k, v in keep)

    def handle_starttag(self, tag, attrs):
        cls = (dict(attrs).get("class") or "").split()
        kind = next((k for k in NOTE_KINDS if k in cls), None)
        if tag == "sup" and kind and self.note is None:
            self.note, self.note_kind, self.note_paras = [], kind, 0
            self.stack.append(("sup-note", False))
            return
        if self.note is not None:
            if tag == "span" and kind and not any(n == "note-body" for n, _ in self.stack):
                self.stack.append(("note-body", False))
                self.skip = 0
                return
            if tag == "a" and kind:
                self.stack.append(("note-a", False))
                self.skip = 1
                return
            if tag == "p":                       # paragraphs inside a note: a line break between them
                if self.note_paras:
                    self.note.append("<br />")
                self.note_paras += 1
                self.stack.append(("p", False))
                return
        if tag == "br":
            self._sink().append("<br />")
            return
        emit = tag in self.KEEP and not (tag == "a" and not self._attrs(tag, attrs))
        self.stack.append((tag, emit))
        if emit:
            self._sink().append("<%s%s>" % (tag, self._attrs(tag, attrs)))

    def handle_startendtag(self, tag, attrs):
        if tag == "br":
            self._sink().append("<br />")

    def handle_endtag(self, tag):
        if tag == "br" or not self.stack:
            return
        pairs = {"sup": "sup-note", "span": "note-body", "a": "note-a"}
        if not any(n == tag or n == pairs.get(tag) for n, _ in self.stack):
            return                                  # a stray end tag in the source
        while self.stack:
            name, emit = self.stack.pop()
            if name == "sup-note":
                note = Note("".join(self.note).strip())
                note.kind = self.note_kind
                self.notes.append(note)
                self.note = None
                self.out.append("\x00NOTE%d\x00" % (len(self.notes) - 1))
            elif name == "note-a":
                self.skip = 0
            elif name == "note-body":
                self.skip = 1                      # anything after the note body is marker text
            elif emit:
                self._sink().append("</%s>" % name)
            if name == tag or name == pairs.get(tag):
                break

    def handle_data(self, data):
        if self.note is not None:
            if not self.skip:
                self.note.append(esc(data))
            return
        self.out.append(esc(data))


def clean(content):
    c = Clean()
    c.feed(content or "")
    c.close()
    while c.stack:                                  # close anything left open
        name, emit = c.stack.pop()
        if emit:
            c._sink().append("</%s>" % name)
    body = re.sub(r"\s+", " ", "".join(c.out).replace("\r", " ")).strip()
    return body, c.notes


class _Text(HTMLParser):
    """Text of a paragraph, ignoring notes: the check against which the EPUBs are compared."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        cls = (dict(attrs).get("class") or "").split()
        if self.skip:
            self.skip += 0 if tag == "br" else 1
            return
        if tag == "sup" and any(k in cls for k in NOTE_KINDS):
            self.skip = 1
            return
        if tag in ("br", "td", "th", "li"):
            self.parts.append(" ")

    def handle_startendtag(self, tag, attrs):
        if not self.skip and tag == "br":
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if self.skip and tag != "br":
            self.skip -= 1
        elif tag in ("td", "th", "li"):
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def plain(content):
    """The paragraph's text without markup or notes, for checking the EPUB against the source."""
    t = _Text()
    t.feed(content or "")
    t.close()
    return re.sub(r"\s+", " ", "".join(t.parts)).strip()


def iso_date(text):
    t = re.sub(r"\s+", " ", (text or "").strip().rstrip("."))
    for fmt in ("%B %d, %Y", "%b %d, %Y", "%B %Y", "%Y"):
        try:
            d = datetime.strptime(t, fmt)
            return d.strftime({"%B %Y": "%Y-%m", "%Y": "%Y"}.get(fmt, "%Y-%m-%d"))
        except ValueError:
            pass
    m = re.match(r"([A-Z][a-z]+)\.? \d{1,2}\b.*?(\d{4})$", t)      # "April 31, 1898" (no such day): the month
    if m:
        try:
            return datetime.strptime("%s %s" % (m.group(1), m.group(2)), "%B %Y").strftime("%Y-%m")
        except ValueError:
            pass
    return None


def doc_meta(order):
    """For each document (h4, "Lt 70, 1891"): its heading line and date, from the addressee or title,
    place and date paragraphs after it. Undated documents ("ND") take the year they are filed under."""
    out, cur = {}, None
    for p in order:
        if p["element_type"] == "h4":
            cur = out.setdefault(p["para_id"], {"doc": plain(p["content"])})
            continue
        if cur is None or p["element_type"] != "p":
            continue
        st = p["element_subtype"]
        if st in ("ltaddressee", "msaddressee", "addressee", "mstitle") and "sub" not in cur:
            cur["sub"] = plain(p["content"])
        elif st in ("ltplace", "msplace") and "place" not in cur:
            cur["place"] = plain(p["content"])
        elif st in ("ltdate", "msdate") and "date" not in cur:
            m = re.search(r'start="([^"]*)"', p["content"])
            cur["date_text"] = plain(p["content"])
            cur["date"] = iso_date(m.group(1) if m else cur["date_text"])
    for d in out.values():
        if not d.get("date"):
            y = re.search(r"\d{4}$", d["doc"])
            d["date"] = y.group(0) if y else None
        place = d.get("place") if d.get("place") not in ("NP", "N.P.") else None
        when = d.get("date_text") if d.get("date_text") not in (None, "", "ND", "N.D.") else None
        d["heading"] = " — ".join(x for x in (d["doc"], d.get("sub"), place, when) if x)
    return out


# ---------------------------------------------------------------- one volume
def read_volume(path):
    z = zipfile.ZipFile(path)
    info = json.loads(z.read("info.json"))
    paras = {}
    for name in z.namelist():
        if re.fullmatch(r"\d+\.\d+\.json", name):
            for p in json.loads(z.read(name)):
                paras[p["para_id"]] = p
    order, pid = [], info["first_para"]
    while pid:
        order.append(paras[pid])
        pid = paras[pid]["id_next"]
    if len(order) != len(paras):
        sys.exit("%s: %d paragraphs linked, %d in the package" % (path, len(order), len(paras)))
    cover = z.read("large.jpg") if "large.jpg" in z.namelist() else None
    return info, order, cover


def write_epub(dst, info, order, cover):
    code, title = info["code"], info["title"]
    files, cur, n_ref = [], [], 0
    nav, year, doc = [], None, None
    sub = None                         # the current h5/h6 heading inside a document
    stats = {"paras": 0, "refs": 0, "notes": 0}
    expected = []                      # (ref or None, plain text) per paragraph written, in order
    docs = doc_meta(order)
    dm = {}                            # the current document's heading and date

    def new_file():
        if cur:
            files.append(list(cur))
            cur.clear()

    for p in order:
        et, st = p["element_type"], p["element_subtype"]
        body, notes = clean(p["content"])
        if et == "h2":                           # a year
            new_file() if sum(1 for x in cur if x[0] == "p") >= 1 else None
            year = plain(p["content"])
            nav.append([year, len(files), "y%s" % p["para_id"].split(".")[1], []])
            cur.append(("h", '<h2 class="chapterhead" id="y%s">%s</h2>' % (p["para_id"].split(".")[1], body), notes))
            continue
        if et == "h4":                           # a document: Lt 1, 1845
            if sum(1 for x in cur if x[0] == "p") >= PER_FILE:
                new_file()
            doc, sub = plain(p["content"]), None
            dm = docs[p["para_id"]]
            hid = "d%s" % p["para_id"].split(".")[1]
            if nav:
                nav[-1][3].append([doc, len(files), hid])
            cur.append(("h", '<h4 id="%s">%s</h4>' % (hid, body), notes))
            continue
        if et in ("h1", "h3", "h5", "h6"):
            if et in ("h5", "h6"):
                sub = plain(p["content"]) or None
            cls = ' class="%s"' % st if st else ""
            cur.append(("h", "<%s%s>%s</%s>" % (et, cls, body, et), notes))
            continue
        # paragraphs (and the one table). Numbered paragraphs are her text; the addressee, place,
        # date and publication notes have no number and count as editorial, as headings do.
        ref = p["refcode_short"] if et == "p" else ""
        m = DOC_RE.match(ref) if ref else None
        if m and m.group(2):
            attrs = {"data-ref": ref, "data-code": code, "data-para": m.group(2), "data-doc": m.group(1),
                     "data-date": dm.get("date"), "data-heading": dm.get("heading"), "data-sub": sub,
                     "data-main": "1"}
            stats["refs"] += 1
        else:
            attrs = {"data-doc": doc, "data-date": dm.get("date"), "data-heading": dm.get("heading"),
                     "data-sub": sub, "data-main": "0"} if doc else {"data-main": "0"}
        a = "".join(' %s="%s"' % (k, esc(v)) for k, v in attrs.items() if v not in (None, ""))
        cls = st or "standard-indented"
        if et == "table":
            cur.append(("p", '<table class="%s"%s>%s</table>' % (cls, a, body), notes))
        else:
            cur.append(("p", '<p class="%s"%s>%s</p>' % (cls, a, body), notes))
        expected.append((attrs.get("data-ref"), plain(p["content"])))
        stats["paras"] += 1
    new_file()

    manifest, spine, nav_items = [], [], []
    with zipfile.ZipFile(dst, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", CONTAINER, compress_type=zipfile.ZIP_DEFLATED)
        for i, body in enumerate(files):
            lines, foot, k = [], [], 0
            for kind, markup, notes in body:
                for j, note in enumerate(notes):
                    k += 1
                    mark = ('<sup class="footnote"><a class="footnote" id="ft%d" href="#fn%d">*</a></sup>'
                            % (k, k))
                    markup = markup.replace("\x00NOTE%d\x00" % j, mark, 1)
                    foot.append('\t<p class="footnote"><sup class="footnote"><a class="footnote" id="fn%d" '
                                'href="#ft%d">*</a></sup>%s</p>' % (k, k, note))
                    stats["notes"] += 1
                lines.append("\t" + markup)
            if foot:
                lines.append('\t<hr class="footnote" />')
                lines.extend(foot)
            name = "content%02d.xhtml" % i
            doc_x = ('<?xml version="1.0" encoding="utf-8" ?>\n<html xmlns="http://www.w3.org/1999/xhtml">\n'
                     "<head><title>%s</title></head>\n<body>\n<div class=\"chapter\" id=\"c%02d\">\n%s\n</div>\n"
                     "</body></html>" % (esc(title), i, "\n".join(lines)))
            z.writestr("OEBPS/" + name, doc_x, compress_type=zipfile.ZIP_DEFLATED)
            manifest.append('<item id="c%02d" href="%s" media-type="application/xhtml+xml"/>' % (i, name))
            spine.append('<itemref idref="c%02d"/>' % i)
        for yname, fi, yid, docs in nav:
            inner = "".join('<li><a href="content%02d.xhtml#%s">%s</a></li>' % (f, h, esc(d)) for d, f, h in docs)
            nav_items.append('<li><a href="content%02d.xhtml#%s">%s</a>%s</li>'
                             % (fi, yid, esc(yname), "<ol>%s</ol>" % inner if inner else ""))
        z.writestr("OEBPS/nav.xhtml",
                   '<?xml version="1.0" encoding="utf-8"?>\n<html xmlns="http://www.w3.org/1999/xhtml" '
                   'xmlns:epub="http://www.idpf.org/2007/ops"><head><title>%s</title></head><body>'
                   '<nav epub:type="toc" id="toc"><h1>%s</h1><ol>%s</ol></nav></body></html>'
                   % (esc(title), esc(title), "".join(nav_items)), compress_type=zipfile.ZIP_DEFLATED)
        manifest.append('<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>')
        cover_meta = ""
        if cover:
            z.writestr("OEBPS/cover.jpg", cover, compress_type=zipfile.ZIP_STORED)
            manifest.append('<item id="cover" href="cover.jpg" media-type="image/jpeg" properties="cover-image"/>')
            cover_meta = '<meta name="cover" content="cover"/>'
        opf = ('<?xml version="1.0" encoding="utf-8"?>\n'
               '<package xmlns="http://www.idpf.org/2007/opf" unique-identifier="uuid" version="3.0">\n'
               '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">\n'
               "<dc:title>%s</dc:title><dc:creator>Ellen G. White</dc:creator><dc:language>en</dc:language>\n"
               "<dc:date>%s</dc:date><dc:publisher>Ellen G. White Estate</dc:publisher>\n"
               '<dc:identifier id="uuid">egwwritings-%s-%s</dc:identifier>\n'
               "<dc:source>egwwritings.org, book %s (content package of %s)</dc:source>\n"
               '<dc:description>%s</dc:description>\n<meta property="dcterms:modified">%s</meta>%s\n'
               "</metadata>\n<manifest>%s</manifest>\n<spine>%s</spine></package>"
               % (esc(title), esc(info.get("pub_year") or ""), info["book_id"], esc(code), info["book_id"],
                  esc((info.get("last_modified") or "")[:10] or "the site"), esc(info.get("description") or ""),
                  datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), cover_meta,
                  "".join(manifest), "".join(spine)))
        z.writestr("OEBPS/content.opf", opf, compress_type=zipfile.ZIP_DEFLATED)
    return stats, expected


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    out = args[0] if args else os.path.join(HERE, "data")
    src = os.path.join(out, "ltms_json")
    if "--download" in argv:
        download(src)
    total, entries = {"paras": 0, "refs": 0, "notes": 0}, []
    for vol in range(1, VOLUMES + 1):
        path = os.path.join(src, "%dLtMs.zip" % vol)
        if not os.path.exists(path):
            sys.exit("Missing %s: run with --download first." % path)
        info, order, cover = read_volume(path)
        stats, _ = write_epub(os.path.join(out, "en_%s.epub" % info["code"]), info, order, cover)
        entries.append({"file": "en_%s.epub" % info["code"], "code": info["code"], "title": info["title"],
                        "library": "EGW", "section": "LETTERS AND MANUSCRIPTS",
                        "year": int(info["pub_year"]) if str(info.get("pub_year", "")).isdigit() else None,
                        "author": "Ellen G. White", "old_code": None, "skip": None, "refs": "embedded",
                        "rebuilt_from": "egwwritings.org content package, book %d (ltms2epub.py)" % info["book_id"]})
        for k in total:
            total[k] += stats[k]
        print("en_%s.epub  %6d paragraphs  %6d references  %4d notes" % (info["code"], stats["paras"],
                                                                        stats["refs"], stats["notes"]))
    print("Wrote %d EPUBs: %d paragraphs, %d with references, %d notes"
          % (VOLUMES, total["paras"], total["refs"], total["notes"]))
    if "--update-works" in argv:
        path = os.path.join(HERE, "works.json")
        cat = json.load(open(path, encoding="utf8"))
        keep = [e for e in cat if not re.fullmatch(r"\d+LtMs", e.get("code") or "")]
        json.dump(keep + entries, open(path, "w", encoding="utf8"), indent=1, ensure_ascii=False)
        print("works.json: %d entries (%d volumes of Letters and Manuscripts)" % (len(keep) + len(entries),
                                                                                  len(entries)))


if __name__ == "__main__":
    main(sys.argv[1:])
