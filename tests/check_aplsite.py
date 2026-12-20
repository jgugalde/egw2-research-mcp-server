r"""Check the Pioneer EPUBs aplsite2epub.py wrote against the site's content packages
(data/apl_json/) and, for the refreshed titles, the CD-ROM edition they replace
(data/apl_cdrom/), through the same EPUB reader build_index.py uses.

    python tests/check_aplsite.py [data] [FIRST:LAST]     (FIRST:LAST checks a slice of the titles)

For every title: each file parses as XML; every paragraph, table and list item of the site
is there, in order, with the same text; every numbered paragraph carries the site's page and
paragraph in a CD-ROM-style reference, with the CD-ROM's year and author where the CD-ROM has
that paragraph; no reference is used twice; every note is there. For a refreshed title, every
paragraph of the CD-ROM edition is accounted for: at the same reference, as the same text
(or the same text edited) elsewhere in the site's, or kept as it was.
"""
import json
import os
import re
import sys
import unicodedata
import zipfile
import xml.dom.minidom
from difflib import SequenceMatcher

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import aplsite2epub as ap       # noqa: E402
import build_index as bi        # noqa: E402
import ltms2epub as lt          # noqa: E402
import site2epub as se          # noqa: E402


def ws(s):
    return re.sub(r"\s+", " ", s or "").strip()


def norm(t):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", t or "").lower())


def expected(order, code):
    """(text, page.para or None) per paragraph the site has, in order, and its notes."""
    blocks, notes = [], []
    for p in order:
        et = p["element_type"]
        notes += [ws(lt.plain(n)) for n in lt.clean(p["content"])[1]]
        if re.fullmatch(r"h[1-6]", et):
            continue
        a = se.reference(code, p["refcode_short"], False)
        key = a and "%s.%s" % (a["data-plabel"], a["data-para"])
        if et in ("ul", "ol") and "<li" in p["content"]:
            items = re.findall(r"<li\b[^>]*>(.*?)</li>", p["content"], re.S)
            blocks += [(ws(lt.plain(it)), key if i == 0 else None) for i, it in enumerate(items)]
        else:
            blocks.append((ws(lt.plain(p["content"])), key))
    return blocks, notes


def check(data, part=None):
    works = [w for w in json.load(open(os.path.join(ROOT, "works.json"), encoding="utf8"))
             if "aplsite2epub" in (w.get("rebuilt_from") or "")]
    if part:
        a, b = (int(x) if x else None for x in part.split(":"))
        works = works[a:b]
    fails = 0
    tot = {"paras": 0, "refs": 0, "notes": 0, "kept": 0, "cdrom": 0, "same_ref": 0, "moved": 0, "site_twice": 0}
    for w in works:
        bid = int(re.search(r"book (\d+)", w["rebuilt_from"]).group(1))
        info, order, _ = lt.read_volume(os.path.join(data, "apl_json", "%d.zip" % bid))
        z = zipfile.ZipFile(os.path.join(data, w["file"]))
        problems = []
        for name in z.namelist():
            if name.endswith((".xhtml", ".opf", ".xml")):
                try:
                    xml.dom.minidom.parseString(z.read(name))
                except Exception as e:      # noqa: BLE001
                    problems.append("%s: %s" % (name, e))
        spine, pages = bi.epub_spine(z)
        got = [b for b in bi.read_blocks(z, spine, pages) if isinstance(b, bi.Block) and b.kind == "para"]
        got_notes = [ws(bi.block_text(b.parts)) for b in got if b.cls in bi.NOTE_CLASSES]
        got = [(ws(bi.block_text(b.parts)), b.attrs) for b in got if b.cls not in bi.NOTE_CLASSES]
        want, want_notes = expected(order, info["code"])
        cdrom_path = os.path.join(data, "apl_cdrom", w["file"])
        rows = ap.cdrom_rows(cdrom_path) if os.path.exists(cdrom_path) else []
        prefix = {}
        for a, _ in rows:
            m = ap.REF_RE.match(a.get("data-ref") or "")
            if m:
                prefix["%s.%s" % (m.group(3), m.group(4))] = m.group(1)
        # the site's paragraphs, in order, among the EPUB's (the CD-ROM's kept ones come between them)
        i, extra, refs = 0, [], 0
        for text, a in got:
            ref = a.get("data-ref") or None
            m = ap.REF_RE.match(ref or "")
            if i < len(want) and text == want[i][0] and (
                    (want[i][1] is None and not ref) or (want[i][1] and m and "%s.%s" % m.group(3, 4) == want[i][1])):
                key = want[i][1]
                if key:
                    refs += 1
                    m = ap.REF_RE.match(ref or "")
                    if not m or "%s.%s" % (m.group(3), m.group(4)) != key or m.group(2) != w["code"]:
                        problems.append("reference %r for page.para %s" % (ref, key))
                    elif not m.group(1):
                        problems.append("reference %r has no year and author" % ref)
                    elif key in prefix and m.group(1) != prefix[key]:
                        problems.append("reference %r: the CD-ROM has %r" % (ref, prefix[key] + key))
                i += 1
            else:
                extra.append((text, a))
        if i != len(want):
            problems.append("site paragraph %d of %d not found in order: %r" % (i + 1, len(want), want[i][0][:70]))
        all_refs = [a.get("data-ref") for _, a in got if a.get("data-ref")]
        site_keys = [k for _, k in want if k]
        twice = (len(all_refs) - len(set(all_refs))) - (len(site_keys) - len(set(site_keys)))
        if twice:
            problems.append("%d references used twice" % twice)
        tot["site_twice"] += len(site_keys) - len(set(site_keys))
        if got_notes != want_notes:
            problems.append("notes: %d in the EPUB, %d in the source" % (len(got_notes), len(want_notes)))
        # the CD-ROM edition: every paragraph accounted for
        if rows:
            # the site's text with its notes, as aplsite2epub.py compares it, and the paragraphs kept
            site_text = [norm(lt.plain(p.get("content") or "") + " ".join(lt.clean(p.get("content") or "")[1]))
                         for p in order] + [norm(t) for t, _ in extra]
            whole = "".join(site_text)
            kept = {ws(t) for t, _ in extra}
            refs_here = set(all_refs)
            same = moved = 0
            for a, text in rows:
                t = norm(text)
                if a.get("data-ref") and a["data-ref"] in refs_here:
                    same += 1
                elif ws(text) in kept or len(t) < 3 or (len(t) >= 12 and t in whole):
                    moved += 1
                elif any(abs(len(c) - len(t)) <= 0.35 * max(len(c), len(t))
                         and SequenceMatcher(None, t, c, autojunk=False).ratio() >= 0.75 for c in site_text):
                    moved += 1
                else:
                    problems.append("CD-ROM paragraph missing: %s %r" % (a.get("data-ref"), text[:70]))
            tot["cdrom"] += len(rows)
            tot["same_ref"] += same
            tot["moved"] += moved
        for t, a in extra:
            if rows and ws(t) not in {ws(x) for _, x in rows}:
                problems.append("paragraph neither the site's nor the CD-ROM's: %r" % t[:70])
                break
        tot["paras"] += len(got)
        tot["refs"] += len(all_refs)
        tot["notes"] += len(got_notes)
        tot["kept"] += len(extra)
        print("%-9s %-4s %6d paragraphs %6d references %5d notes %4d kept from the CD-ROM" % (
            w["code"], "ok" if not problems else "FAIL", len(got), len(all_refs), len(got_notes), len(extra)))
        for pr in problems[:6]:
            print("          " + pr)
        fails += 1 if problems else 0
    print("%d EPUBs, %d failed: %d paragraphs, %d references, %d notes, %d paragraphs kept from the CD-ROM"
          % (len(works), fails, tot["paras"], tot["refs"], tot["notes"], tot["kept"]))
    print("References the site itself gives twice (kept as it has them): %d" % tot["site_twice"])
    print("CD-ROM edition: %d paragraphs, %d at the same reference, %d elsewhere in the site's text or kept"
          % (tot["cdrom"], tot["same_ref"], tot["moved"]))
    return fails


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if ":" not in a or os.path.sep in a]
    part = next((a for a in sys.argv[1:] if re.fullmatch(r"\d*:\d*", a)), None)
    sys.exit(1 if check(args[0] if args else os.path.join(ROOT, "data"), part) else 0)
