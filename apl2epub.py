r"""Write the Words of the Adventist Pioneers as EPUBs, one per work, from the
egw-research-mcp-server index (built from your own EGW Research 2008 CD-ROM).

    python apl2epub.py ..\egw-research-mcp-server\egw.sqlite [data] [--update-works]

Each work becomes data/apl_CODE.epub (the prefix keeps codes such as GCB apart
from the White Estate's EPUBs). The pioneers' references ("1846 ORLC, LOM 36.1",
"November 6, 1856 UrSe, ARSH 4.1") are not rebuilt from page breaks: each
paragraph carries the CD-ROM's own reference, date, author and headings as
data attributes, which build_index.py reads for works marked "refs": "embedded"
in works.json. --update-works adds or refreshes those works.json entries.

aplsite2epub.py then rebuilds the books and pamphlets among them from egwwritings.org's newer
text, keeping these references, and moves the CD-ROM's EPUBs it replaces to data/apl_cdrom/.
Run it again after this script; --update-works here leaves the entries it wrote as they are.

The text is © the Adventist Pioneer Library (form and format) and is for your
personal use: the files stay in the git-ignored data/ folder.
"""
import html
import json
import os
import re
import sqlite3
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PER_FILE = 1500            # paragraphs per chapter file inside an EPUB

CONTAINER = """<?xml version="1.0"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>"""


XML_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")   # not allowed in XML 1.0


def esc(s):
    """Escape for XHTML; characters XML forbids (one form feed in AMS) become spaces."""
    return html.escape(XML_BAD.sub(" ", s or ""), quote=True)


def safe_name(code):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", code)


def write_epub(dst, work, rows):
    wid, code, title, year, section, author = work
    files, cur, n = [], [], 0
    last_head = object()
    for r in rows:
        ref, rcode, page, plabel, para, pdate, heading, sub, main, pauthor, text = r
        if len(cur) >= PER_FILE and heading != last_head:
            files.append(cur)
            cur = []
        if heading != last_head:
            cur.append('\t<h2 class="chapterhead">%s</h2>' % esc(heading or title))
            last_head = heading
        attrs = {"data-ref": ref, "data-code": rcode, "data-page": page, "data-plabel": plabel,
                 "data-para": para, "data-date": pdate, "data-heading": heading, "data-sub": sub,
                 "data-main": main, "data-author": pauthor}
        a = " ".join('%s="%s"' % (k, esc(str(v))) for k, v in attrs.items() if v is not None and v != "")
        cls = "standard-indented" if ref else "center"
        cur.append('\t<p class="%s" %s>%s</p>' % (cls, a, esc(text)))
        n += 1
    if cur:
        files.append(cur)
    manifest, spine = [], []
    with zipfile.ZipFile(dst, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", CONTAINER, compress_type=zipfile.ZIP_DEFLATED)
        for i, body in enumerate(files):
            name = "content%02d.xhtml" % i
            doc = ('<?xml version="1.0" encoding="utf-8" ?>\n<html xmlns="http://www.w3.org/1999/xhtml">\n'
                   "<head><title>%s</title></head>\n<body>\n<div class=\"chapter\" id=\"c%02d\">\n%s\n</div>\n"
                   "</body></html>" % (esc(title), i, "\n".join(body)))
            z.writestr("OEBPS/" + name, doc, compress_type=zipfile.ZIP_DEFLATED)
            manifest.append('<item id="c%02d" href="%s" media-type="application/xhtml+xml"/>' % (i, name))
            spine.append('<itemref idref="c%02d"/>' % i)
        opf = ('<?xml version="1.0" encoding="utf-8"?>\n'
               '<package xmlns="http://www.idpf.org/2007/opf" unique-identifier="uuid" version="3.0">\n'
               '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">\n'
               "<dc:title>%s</dc:title><dc:creator>%s</dc:creator><dc:language>en</dc:language>\n"
               "<dc:date>%s</dc:date><dc:publisher>Adventist Pioneer Library</dc:publisher>\n"
               '<dc:identifier id="uuid">apl-%s</dc:identifier>\n'
               "<dc:source>Words of the Adventist Pioneers, EGW Research 2008 CD-ROM</dc:source>\n"
               "</metadata>\n<manifest>%s</manifest>\n<spine>%s</spine></package>"
               % (esc(title), esc(author or ""), year or "", esc(code), "".join(manifest), "".join(spine)))
        z.writestr("OEBPS/content.opf", opf, compress_type=zipfile.ZIP_DEFLATED)
    return n


def main(argv):
    if not argv:
        sys.exit(__doc__)
    src = argv[0]
    out = argv[1] if len(argv) > 1 and not argv[1].startswith("--") else os.path.join(HERE, "data")
    db = sqlite3.connect("file:%s?mode=ro" % src.replace("\\", "/"), uri=True)
    works = db.execute("SELECT id, code, title, year, section, author FROM works WHERE library='APL' "
                       "ORDER BY id").fetchall()
    if not works:
        sys.exit("No Adventist Pioneer works in %s." % src)
    entries, total = [], 0
    for w in works:
        rows = db.execute("SELECT ref, ref_code, page, page_label, para, pdate, heading, subheading, main, "
                          "author, text FROM paras WHERE work_id=? ORDER BY seq", (w[0],)).fetchall()
        fn = "apl_%s.epub" % safe_name(w[1])
        n = write_epub(os.path.join(out, fn), w, rows)
        total += n
        entries.append({"file": fn, "code": w[1], "title": w[2], "library": "APL", "section": w[4],
                        "year": w[3], "author": w[5], "old_code": w[1], "skip": None, "refs": "embedded",
                        "rebuilt_from": "apl-wap.txt (EGW Research 2008 CD-ROM, via egw-research egw.sqlite)"})
    print("Wrote %d EPUBs with %d paragraphs to %s" % (len(entries), total, out))
    if "--update-works" in argv:
        path = os.path.join(HERE, "works.json")
        cat = json.load(open(path, encoding="utf8"))
        # titles aplsite2epub.py rebuilt from egwwritings.org keep their entries (run it again after this)
        site = {e["code"] for e in cat if "aplsite2epub" in (e.get("rebuilt_from") or "")}
        keep = [e for e in cat if e.get("library") != "APL" or e.get("refs") != "embedded" or e["code"] in site]
        entries = [e for e in entries if e["code"] not in site]
        json.dump(keep + entries, open(path, "w", encoding="utf8"), indent=1, ensure_ascii=False)
        print("works.json: %d entries (%d Pioneer works)" % (len(keep) + len(entries), len(entries)))


if __name__ == "__main__":
    main(sys.argv[1:])
