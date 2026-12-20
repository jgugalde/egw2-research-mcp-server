"""Refresh the Adventist Pioneer Library EPUBs from egwwritings.org, keeping the CD-ROM's references.

The 399 Pioneer EPUBs in data/ were first written by apl2epub.py from the EGW Research 2008 CD-ROM.
egwwritings.org has the same library in a newer, edited form: typographic quotes and dashes, Bible
books spelled out, footnotes as notes, and small corrections, on the same pages and paragraphs. This
script rebuilds the Pioneer books, pamphlets, study guides, letters and sermons from the site's content
packages, and adds the titles the site has that the CD-ROM did not:

  * Every reference keeps the CD-ROM's form, "1865 JNA, CRBJ 4.1": the year and author part comes from
    the CD-ROM paragraph with the same page and paragraph number (or the one before it).
  * Paragraphs of the CD-ROM edition that the site does not have (an author's biography, a book's index,
    a paragraph the site left out) are kept, after the site paragraph they followed.
  * The CD-ROM EPUBs that are replaced are moved to data/apl_cdrom/, not deleted.
  * Footnotes stay notes in the EPUB; build_index.py puts each at the end of its paragraph, "[Note: ...]",
    as the CD-ROM had them in the text, so they can still be searched ("notes": "inline" in works.json).
  * The periodicals stay as the CD-ROM has them: the site splits them into volumes and lacks some years
    (Present Truth [UK] 1900-1904, for one). So do a few titles where the site's text is another edition
    or a pointer to another work (see KEEP).

Run it after apl2epub.py has written the CD-ROM's 399 EPUBs into data/ (again after a new apl2epub.py run).

Usage:
    python aplsite2epub.py [--catalogue] [--download] [--resume] [--budget SECONDS] [--update-works] [data]

  --catalogue      fetch the list of the site's Adventist Pioneer Library (data/apl_json/catalogue.json)
  --download       download the content packages into data/apl_json/ (checked against the site's MD5)
  --resume         skip titles already written by an earlier run
  --budget N       stop starting new titles after N seconds (run again with --resume to go on)
  --update-works   write the refreshed and new titles' entries into works.json

The books, packages and index are for personal use only and are not part of the repository.
"""
import html
import json
import os
import re
import sys
import time
import unicodedata
import zipfile
from collections import Counter
from difflib import SequenceMatcher

import site2epub as s
from ltms2epub import clean, plain, read_volume

HERE = os.path.dirname(os.path.abspath(__file__))
COLLECTION = "Adventist Pioneer Library"
# the CD-ROM's code -> the site's code, where they differ
ALIAS = {"CHS": "ChSa", "SOAP": "SoAp", "SSW": "SASW", "WLF": "AWLF"}
# CD-ROM titles kept as they are, and why
KEEP = {
    "DAR": "the site's 1897 Daniel and the Revelation is another printing: its pages do not match the CD-ROM's",
    "RCAAS": "the site has only a note pointing to the American Sentinel",
    "MWSV2": "the site has one paragraph of it",
    "SPBI": "not on the site",
    "LRLFD": "not on the site",
}
# titles the site has that the CD-ROM did not: site book id -> section
NEW = {1613: "BOOKS",      # Waggoner on Romans (1896)
       1297: "BOOKS",      # Daniel and the Revelation (1909)
       14651: "BOOKS",     # The Divine-Human Family (1895)
       11270: "BOOKS",     # Footprints of Faith (1921)
       14083: "PAMPHLETS",  # Leadership (1875)
       11194: "BOOKS",     # Lessons on Faith (1977), A. T. Jones and E. J. Waggoner
       2738: "BOOKS",      # The Story of Our Health Message (1965)
       14121: "BOOKS",     # Passion, Purpose & Power (2013)
       12425: "BOOKS"}     # Communion With God (1997)
# Not made: the site's other titles are the CD-ROM's under other codes, volumes and author extracts of
# the periodicals, notes pointing to another work (Consistency, Thoughts on the Sabbath ...), a CD-ROM
# editor's note on the General Conference Bulletins, and Lessons on Faith under Waggoner's name (seven
# lines; the book is under Jones's).
P_RE = re.compile(r'<p class="[^"]*"((?: data-[a-z]+="[^"]*")*)>(.*?)</p>', re.S)
A_RE = re.compile(r' (data-[a-z]+)="([^"]*)"')
REF_RE = re.compile(r"^(.*?)(\S+) ([0-9]+[A-Za-z]?|[ivxlcdm]+|[IVXLCDM]+)\.(\d+)$")   # pages "76A", "III" too


def norm(t):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", t or "").lower())


BODIES = {"General Conference of SDA": "General Conference of Seventh-day Adventists",
          "General Conference of SDA - Ministerial Association": "General Conference Ministerial Association"}


def site_name(name):
    """'Ellet Joseph Waggoner' -> 'Waggoner, Ellet Joseph', as the CD-ROM names its authors."""
    if name in BODIES:
        return BODIES[name]
    parts = (name or "").split()
    return "%s, %s" % (parts[-1], " ".join(parts[:-1])) if len(parts) > 1 else name


# ---------------------------------------------------------------- the CD-ROM edition
def cdrom_rows(path):
    """The paragraphs of an apl2epub.py EPUB: [(attrs, text)] in order."""
    rows = []
    with zipfile.ZipFile(path) as z:
        for n in sorted(x for x in z.namelist() if re.search(r"content\d+\.xhtml$", x)):
            for m in P_RE.finditer(z.read(n).decode("utf8")):
                rows.append((dict((k, html.unescape(v)) for k, v in A_RE.findall(m.group(1))),
                             html.unescape(m.group(2))))
    return rows


def is_cdrom(path):
    with zipfile.ZipFile(path) as z:
        return b"EGW Research 2008 CD-ROM" in z.read("OEBPS/content.opf")


def author_prefixes(data):
    """Author -> the CD-ROM's abbreviation of the name ('Andrews, John Nevins' -> 'JNA')."""
    out = {}
    for d in (os.path.join(data, "apl_cdrom"), data):
        if not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            if fn.startswith("apl_") and fn.endswith(".epub") and is_cdrom(os.path.join(d, fn)):
                for a, _ in cdrom_rows(os.path.join(d, fn))[:400]:
                    m = REF_RE.match(a.get("data-ref") or "")
                    pre = m and re.match(r"^(?:\S+ )?(\S+), $", m.group(1))
                    if pre and a.get("data-author") and "," in a["data-author"]:
                        out.setdefault(a["data-author"], pre.group(1))
    return out


# ---------------------------------------------------------------- one title
def build(dst, pkg, code, rows, meta, default_prefix, author):
    """Write the site's text of one title, with CD-ROM-style references and the CD-ROM's own extra
    paragraphs (rows, which may be empty for a new title)."""
    info, order, cover = read_volume(pkg)
    info = dict(info, code=code, publisher="Adventist Pioneer Library (egwwritings.org)")
    # the site's text, as one string, to find where each CD-ROM paragraph is
    spans, buf, pos = [], [], 0
    keys = {}
    for p in order:
        t = norm(plain(p.get("content") or "") + " ".join(clean(p.get("content") or "")[1]))
        spans.append((pos, pos + len(t), p["para_id"]))
        buf.append(t)
        pos += len(t)
        m = REF_RE.match(re.sub(r"\s+", " ", p.get("refcode_short") or ""))
        if m and not m.group(1):
            keys.setdefault((m.group(3), m.group(4)), p["para_id"])
    whole = "".join(buf)

    def at(offset):
        for a, b, pid in spans:
            if a <= offset < b:
                return pid
        return spans[-1][2]

    index = {pid: i for i, (_, _, pid) in enumerate(spans)}

    def near(t, pid):
        """A site paragraph close to pid that is the same text edited (Bible books spelled out, say)."""
        i = index[pid]
        for j in range(max(0, i - 5), min(len(buf), i + 40)):
            c = buf[j]
            if c and abs(len(c) - len(t)) <= 0.35 * max(len(c), len(t)):
                m = SequenceMatcher(None, t, c, autojunk=False)
                if m.real_quick_ratio() >= 0.75 and m.quick_ratio() >= 0.75 and m.ratio() >= 0.75:
                    return spans[j][2]
        return None

    # where each CD-ROM paragraph is in the site's text; the rest are kept after the last one found
    known, after, kept, seen = {}, {}, 0, set()
    anchor = order[0]["para_id"]
    for a, text in rows:
        m = REF_RE.match(a.get("data-ref") or "")
        if m:
            known[(m.group(3), m.group(4))] = (m.group(1), a.get("data-author"), a.get("data-date"))
        k = (m.group(3), m.group(4)) if m else None
        t = norm(text)
        if k and k in keys:
            anchor = keys[k]
            continue
        i = whole.find(t) if len(t) >= 12 else -1
        if i >= 0:
            anchor = at(i)
            continue
        if len(t) < 3 or t in seen:
            continue
        pid = near(t, anchor) if len(t) >= 12 else None
        if pid:
            anchor = pid
            continue
        seen.add(t)
        after.setdefault(anchor, []).append((dict(a, **{"data-main": a.get("data-main") or "0"}), text))
        kept += 1

    state = {"prefix": default_prefix, "author": author, "date": meta.get("year")}

    def fix(p, attrs):
        if attrs.get("data-ref"):
            pg, para = attrs.get("data-plabel"), attrs.get("data-para")
            if (pg, para) in known:
                state["prefix"], au, date = known[(pg, para)]
                state["author"] = au or state["author"]
                state["date"] = date or state["date"]
            attrs["data-ref"] = "%s%s %s.%s" % (state["prefix"], code, pg, para)
            attrs["data-code"] = code
            attrs["data-main"] = "1"
        else:
            attrs["data-main"] = "0"
        attrs["data-author"] = state["author"]
        if state["date"]:
            attrs["data-date"] = str(state["date"])
        return attrs

    stats = s.write_epub(dst, info, order, cover, {"folder": meta.get("folder")}, fix=fix,
                         extra=lambda p: after.get(p["para_id"], ()))
    stats["kept"] = kept
    stats["found"] = sum(1 for a, _ in rows if REF_RE.match(a.get("data-ref") or "")) - sum(
        1 for v in after.values() for a, _ in v if REF_RE.match(a.get("data-ref") or ""))
    return stats


# ---------------------------------------------------------------- the library
def catalogue(dst):
    tok = s.token()
    names = {}

    def walk(nodes, path):
        for n in nodes:
            names[n["folder_id"]] = path + [n["name"]]
            walk(n.get("children") or [], path + [n["name"]])
    walk(s.api("/content/languages/en/folders", tok), [])
    books, url = [], "/content/books?lang=en&limit=100&page=1"
    while url:
        r = s.api(url, tok)
        books += r["results"]
        url = r["next"]
    out = [{k: b.get(k) for k in ("book_id", "code", "title", "type", "subtype", "pub_year", "author",
                                  "publisher", "description", "download", "last_modified", "npages")}
           | {"folder": " › ".join(names.get(b["folder_id"], ["?"]))}
           for b in books if names.get(b["folder_id"], ["?"])[0] == COLLECTION
           and b.get("download") and b["permission_required"] == "public"]
    os.makedirs(dst, exist_ok=True)
    json.dump(out, open(os.path.join(dst, "catalogue.json"), "w", encoding="utf8"), ensure_ascii=False, indent=0)
    print("%d titles in the site's %s" % (len(out), COLLECTION))
    return out


def chosen(cat, works):
    """(code, site title, entry or None) for each CD-ROM title to refresh, and the new titles."""
    by_code = {}
    for b in cat:
        by_code.setdefault(b["code"], []).append(b)
    refresh = []
    for w in works:
        if (w.get("library") != "APL" or w.get("section") == "PERIODICALS" or w["code"] in KEEP
                or "CD-ROM" not in (w.get("rebuilt_from") or "")):        # the CD-ROM's titles only
            continue
        cands = by_code.get(ALIAS.get(w["code"], w["code"]), [])
        if cands:
            refresh.append((w, max(cands, key=lambda b: b.get("npages") or 0)))
    new = [b for b in cat if b["book_id"] in NEW]
    return refresh, new


def main(argv):
    t0 = time.time()
    budget = float(argv[argv.index("--budget") + 1]) if "--budget" in argv else None
    argv = [a for i, a in enumerate(argv) if not (i and argv[i - 1] == "--budget")]
    resume = "--resume" in argv
    left = []
    data = next((a for a in argv if not a.startswith("--")), os.path.join(HERE, "data"))
    pkgs = os.path.join(data, "apl_json")
    old = os.path.join(data, "apl_cdrom")
    cat = catalogue(pkgs) if "--catalogue" in argv else json.load(
        open(os.path.join(pkgs, "catalogue.json"), encoding="utf8"))
    wpath = os.path.join(HERE, "works.json")
    works = json.load(open(wpath, encoding="utf8"))
    refresh, new = chosen(cat, works)
    if "--download" in argv:
        dl = [dict(b, code=str(b["book_id"])) for _, b in refresh] + [dict(b, code=str(b["book_id"])) for b in new]
        s.download(pkgs, dl)
    os.makedirs(old, exist_ok=True)
    abbr = None
    entries, total = {}, {"paras": 0, "refs": 0, "notes": 0, "kept": 0, "refreshed": 0, "new": 0}
    for w, b in refresh:
        fn = w["file"]
        src = os.path.join(old, fn)
        cur = os.path.join(data, fn)
        entries[w["code"]] = dict(w, notes="inline", rebuilt_from=(
            "egwwritings.org content package, book %d, with the EGW Research 2008 CD-ROM's references "
            "(aplsite2epub.py)" % b["book_id"]))
        if resume and os.path.exists(src) and os.path.exists(cur) and not is_cdrom(cur):
            continue
        if budget and time.time() - t0 > budget:
            left.append(w["code"])
            continue
        if os.path.exists(cur) and is_cdrom(cur):       # written by apl2epub.py, now or again
            os.replace(cur, src)
        elif not os.path.exists(src):
            sys.exit("%s: no CD-ROM EPUB in %s or %s (apl2epub.py writes them)" % (w["code"], data, old))
        rows = cdrom_rows(src)
        tmp = cur + ".part"
        pre = Counter(m.group(1) for m in (REF_RE.match(a.get("data-ref") or "") for a, _ in rows) if m)
        st = build(tmp, os.path.join(pkgs, "%d.zip" % b["book_id"]), w["code"], rows,
                   {"year": w.get("year"), "folder": b["folder"]}, pre.most_common(1)[0][0] if pre else "",
                   w.get("author"))
        os.replace(tmp, cur)
        total["refreshed"] += 1
        for k in total:
            total[k] += st.get(k, 0)
    added = []
    for b in new:
        code = b["code"]
        author = site_name(b.get("author"))
        if abbr is None:
            abbr = author_prefixes(data)
        year = int(b["pub_year"]) if str(b.get("pub_year") or "").isdigit() and int(b["pub_year"]) else None
        prefix = "%s%s, " % ("%d " % year if year else "ND ", abbr.get(author, "")) if abbr.get(author) else (
            "%s, " % year if year else "")
        fn = "apl_%s.epub" % re.sub(r"[^A-Za-z0-9_.-]", "_", code)
        added.append({"file": fn, "code": code, "title": b["title"].strip(), "library": "APL",
                      "section": NEW[b["book_id"]], "year": year, "author": author, "old_code": None,
                      "skip": None, "refs": "embedded", "notes": "inline",
                      "rebuilt_from": "egwwritings.org content package, book %d (aplsite2epub.py)" % b["book_id"]})
        if resume and os.path.exists(os.path.join(data, fn)):
            continue
        if budget and time.time() - t0 > budget:
            left.append(code)
            continue
        st = build(os.path.join(data, fn + ".part"), os.path.join(pkgs, "%d.zip" % b["book_id"]), code, [],
                   {"year": year, "folder": b["folder"]}, prefix, author)
        os.replace(os.path.join(data, fn + ".part"), os.path.join(data, fn))
        total["new"] += 1
        for k in total:
            total[k] += st.get(k, 0)
    if left:
        print("Out of time: %d titles left; run again with --resume." % len(left))
    print("Wrote %d refreshed Pioneer titles and %d new ones (%d of %d done before): %d paragraphs, %d references, "
          "%d notes; %d paragraphs of the CD-ROM edition kept where the site lacks them."
          % (total["refreshed"], total["new"], len(entries) + len(added) - total["refreshed"] - total["new"] - len(left),
             len(entries) + len(added), total["paras"], total["refs"], total["notes"], total["kept"]))
    print("Kept as the CD-ROM has them: the periodicals, and " + "; ".join("%s (%s)" % kv for kv in KEEP.items()))
    if "--update-works" in argv:
        made = set(entries) | {e["code"] for e in added}
        works = [e for e in works if not (e.get("library") == "APL" and "aplsite2epub" in (e.get("rebuilt_from") or "")
                                          and e["code"] not in made)]
        have = {e["code"] for e in works}
        out = [entries.get(e["code"], e) if e.get("library") == "APL" else e for e in works]
        out += [e for e in added if e["code"] not in have]
        out = [next((a for a in added if a["code"] == e["code"]), e) if e.get("library") == "APL" else e
               for e in out]
        json.dump(out, open(wpath, "w", encoding="utf8"), indent=1, ensure_ascii=False)
        print("works.json: %d entries (%d Pioneer works)" % (len(out), sum(e.get("library") == "APL" for e in out)))


if __name__ == "__main__":
    main(sys.argv[1:])
