r"""Check that the Adventist Pioneer library in egw2.sqlite is the CD-ROM's, paragraph for paragraph.

    python tests/compare_apl.py ..\egw-research-mcp-server\egw.sqlite [egw2.sqlite]

Compares, work by work and in order, every paragraph's reference, text, date, page, paragraph
number, author, headings and editorial flag with the egw-research index it was converted from.
The works aplsite2epub.py rebuilt from egwwritings.org's newer text are not the CD-ROM's any more:
tests/check_aplsite.py checks those against the site and the CD-ROM. Here they are only counted.
"""
import json
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIELDS = "ref, ref_code, page, page_label, para, pdate, heading, subheading, main, author, text"


def ro(path):
    return sqlite3.connect("file:%s?mode=ro" % path.replace("\\", "/"), uri=True)


def main(argv):
    if not argv:
        sys.exit(__doc__)
    old = ro(argv[0])
    new = ro(argv[1] if len(argv) > 1 else os.path.join(HERE, "egw2.sqlite"))
    q = "SELECT id, code FROM works WHERE library='APL' ORDER BY code"
    a, b = dict((c, i) for i, c in old.execute(q)), dict((c, i) for i, c in new.execute(q))
    site = {w["code"] for w in json.load(open(os.path.join(HERE, "works.json"), encoding="utf8"))
            if w.get("library") == "APL" and "aplsite2epub" in (w.get("rebuilt_from") or "")}
    missing, extra = sorted(set(a) - set(b)), sorted(set(b) - set(a) - site)
    works = paras = bad = 0
    for code in sorted(set(a) & set(b) - site):
        sql = "SELECT %s FROM paras WHERE work_id=? ORDER BY seq" % FIELDS
        x = [r[:-1] + (r[-1].replace("\x0c", " "),) for r in old.execute(sql, (a[code],))]  # one form feed (AMS)
        y = new.execute(sql, (b[code],)).fetchall()
        works += 1
        paras += len(x)
        if x != y:
            bad += 1
            if bad <= 10:
                print("DIFF %s: %d paragraphs on the CD-ROM, %d here" % (code, len(x), len(y)))
                for i, (r, s) in enumerate(zip(x, y)):
                    if r != s:
                        for f, u, v in zip(FIELDS.split(", "), r, s):
                            if u != v:
                                print("   para %d %s: %r != %r" % (i + 1, f, str(u)[:80], str(v)[:80]))
                        break
    print("works compared %d, paragraphs %d, works that differ %d; missing here %s; extra here %s"
          % (works, paras, bad, missing or "none", extra or "none"))
    print("%d works rebuilt from egwwritings.org (%d of them new) not compared: see tests/check_aplsite.py"
          % (len(site), len(site - set(a))))
    sys.exit(1 if bad or missing or extra else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
