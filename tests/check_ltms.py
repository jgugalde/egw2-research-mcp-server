r"""Check the Letters and Manuscripts EPUBs (data/en_NLtMs.epub) against the White Estate's
content packages they were written from (data/ltms_json/), through the same EPUB reader
build_index.py uses.

    python tests/check_ltms.py [data]

For every volume: each file parses as XML; every paragraph is there, in order, with the
same text; every numbered paragraph carries its reference; every note is a footnote with
the same text; every document heading (Lt 1, 1845) is there.
"""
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


def norm(s):
    return re.sub(r"\s+", " ", s or "").strip()


def check(data):
    fails, totals = 0, {"paras": 0, "refs": 0, "notes": 0, "docs": 0}
    for vol in range(1, lt.VOLUMES + 1):
        src = os.path.join(data, "ltms_json", "%dLtMs.zip" % vol)
        epub = os.path.join(data, "en_%dLtMs.epub" % vol)
        info, order, _ = lt.read_volume(src)
        z = zipfile.ZipFile(epub)
        bad_xml = []
        for n in z.namelist():
            if n.endswith((".xhtml", ".opf", ".xml")):
                try:
                    xml.dom.minidom.parseString(z.read(n))
                except Exception as e:      # noqa: BLE001
                    bad_xml.append("%s: %s" % (n, e))
        spine, pages = bi.epub_spine(z)
        blocks = [b for b in bi.read_blocks(z, spine, pages) if isinstance(b, bi.Block)]
        paras = [b for b in blocks if b.kind == "para" and b.cls not in bi.NOTE_CLASSES]
        notes = [b for b in blocks if b.kind == "para" and b.cls in bi.NOTE_CLASSES]
        heads = [norm(bi.block_text(b.parts)) for b in blocks if b.kind == "head" and b.tag == "h4"]

        want = [p for p in order if p["element_type"] in ("p", "table")]
        want_notes = []
        for p in order:
            want_notes += [norm(lt.plain(n)) for n in lt.clean(p["content"])[1]]
        want_docs = [lt.plain(p["content"]) for p in order if p["element_type"] == "h4"]
        problems = list(bad_xml)
        if len(paras) != len(want):
            problems.append("paragraphs: %d in the EPUB, %d in the source" % (len(paras), len(want)))
        refs = 0
        for i, (b, p) in enumerate(zip(paras, want)):
            got, exp = norm(bi.block_text(b.parts)), lt.plain(p["content"])
            if got != exp:
                problems.append("text differs at %s: %r / %r" % (p["para_id"], got[:80], exp[:80]))
            ref = p["refcode_short"] if p["element_type"] == "p" and ", par. " in p["refcode_short"] else None
            if (b.attrs.get("data-ref") or None) != ref:
                problems.append("reference differs at %s: %r / %r" % (p["para_id"], b.attrs.get("data-ref"), ref))
            refs += 1 if ref else 0
            if len(problems) > 8:
                break
        got_notes = [norm(re.sub(r"^\*\s*", "", bi.block_text(b.parts))) for b in notes]
        if got_notes != want_notes:
            problems.append("notes: %d in the EPUB, %d in the source%s" % (
                len(got_notes), len(want_notes),
                "" if len(got_notes) != len(want_notes) else " (text differs)"))
        if heads != want_docs:
            problems.append("document headings: %d in the EPUB, %d in the source" % (len(heads), len(want_docs)))
        totals["paras"] += len(paras)
        totals["refs"] += refs
        totals["notes"] += len(got_notes)
        totals["docs"] += len(heads)
        status = "ok" if not problems else "FAIL"
        print("%-7s %-4s %6d paragraphs %6d references %4d notes %5d documents %2d files"
              % (info["code"], status, len(paras), refs, len(got_notes), len(heads), len(spine)))
        for pr in problems[:8]:
            print("        " + pr)
        fails += 1 if problems else 0
    print("%d volumes, %d failed: %d paragraphs, %d references, %d notes, %d documents"
          % (lt.VOLUMES, fails, totals["paras"], totals["refs"], totals["notes"], totals["docs"]))
    return fails


if __name__ == "__main__":
    sys.exit(1 if check(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "data")) else 0)
