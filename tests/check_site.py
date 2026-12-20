r"""Check the EPUBs site2epub.py wrote (data/en_CODE.epub) against the White Estate's
content packages they come from (data/site_json/), through the same EPUB reader
build_index.py uses.

    python tests/check_site.py [data]

For every title: each file parses as XML; every paragraph, table and list item is
there, in order, with the same text; every heading is there; every numbered
paragraph carries the site's reference; every note is a footnote with the same text.
"""
import json
import os
import re
import sys
import zipfile
import xml.dom.minidom

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import build_index as bi        # noqa: E402
import ltms2epub as lt          # noqa: E402
import site2epub as se          # noqa: E402


def norm(s):
    return re.sub(r"\s+", " ", s or "").strip()


def expected(order, periodical, code):
    """(kind, text, ref) per block the reader should find, and the notes, in order."""
    blocks, notes = [], []
    for p in order:
        et = p["element_type"]
        notes += [norm(lt.plain(n)) for n in lt.clean(p["content"])[1]]
        if re.fullmatch(r"h[1-6]", et):
            blocks.append(("head", lt.plain(p["content"]), None))
        elif et in ("ul", "ol") and "<li" in p["content"]:
            items = re.findall(r"<li\b[^>]*>(.*?)</li>", p["content"], re.S)
            a = se.reference(code, p["refcode_short"], periodical)
            blocks += [("para", lt.plain(it), a and a["data-ref"] if i == 0 else None) for i, it in enumerate(items)]
        else:
            a = se.reference(code, p["refcode_short"], periodical)
            blocks.append(("para", lt.plain(p["content"]), a and a["data-ref"]))
    return blocks, notes


def check(data):
    cat = json.load(open(os.path.join(data, "site_json", "catalogue.json"), encoding="utf8"))
    fails = n = 0
    tot = {"paras": 0, "refs": 0, "notes": 0}
    for t in cat:
        src = os.path.join(data, "site_json", se.safe(t["code"]) + ".zip")
        epub = os.path.join(data, "en_%s.epub" % se.safe(t["code"]))
        info, order, _ = lt.read_volume(src)
        if not os.path.exists(epub):
            print("%-9s skip  no EPUB (%s)" % (t["code"], "no text of its own" if not se.has_text(order) else "MISSING"))
            fails += 0 if not se.has_text(order) else 1
            continue
        n += 1
        z = zipfile.ZipFile(epub)
        problems = []
        for name in z.namelist():
            if name.endswith((".xhtml", ".opf", ".xml")):
                try:
                    xml.dom.minidom.parseString(z.read(name))
                except Exception as e:      # noqa: BLE001
                    problems.append("%s: %s" % (name, e))
        spine, pages = bi.epub_spine(z)
        got = [b for b in bi.read_blocks(z, spine, pages) if isinstance(b, bi.Block)]
        got_notes = [norm(bi.block_text(b.parts)) for b in got
                     if b.kind == "para" and b.cls in bi.NOTE_CLASSES]
        got = [b for b in got if not (b.kind == "para" and b.cls in bi.NOTE_CLASSES)]
        want, want_notes = expected(order, info.get("type") == "periodical", info["code"])
        if len(got) != len(want):
            problems.append("blocks: %d in the EPUB, %d in the source" % (len(got), len(want)))
        refs = 0
        for b, (kind, text, ref) in zip(got, want):
            if b.kind != kind or norm(bi.block_text(b.parts)) != text:
                problems.append("differs: %s %r / %s %r" % (b.kind, norm(bi.block_text(b.parts))[:70], kind, text[:70]))
            if kind == "para" and (b.attrs.get("data-ref") or None) != ref:
                problems.append("reference: %r / %r" % (b.attrs.get("data-ref"), ref))
            refs += 1 if ref else 0
            if len(problems) > 6:
                break
        if got_notes != want_notes:
            problems.append("notes: %d in the EPUB, %d in the source" % (len(got_notes), len(want_notes)))
        paras = sum(1 for k, _, _ in want if k == "para")
        tot["paras"] += paras
        tot["refs"] += refs
        tot["notes"] += len(got_notes)
        print("%-9s %-4s %7d paragraphs %7d references %5d notes %3d files" % (
            t["code"], "ok" if not problems else "FAIL", paras, refs, len(got_notes), len(spine)))
        for pr in problems[:6]:
            print("          " + pr)
        fails += 1 if problems else 0
    print("%d EPUBs, %d failed: %d paragraphs, %d references, %d notes" % (n, fails, tot["paras"], tot["refs"],
                                                                       tot["notes"]))
    return fails


if __name__ == "__main__":
    sys.exit(1 if check(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "data")) else 0)
