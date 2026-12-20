"""Copy the full Webster's 1828 Dictionary from the egw-research index into data/.

The White Estate's EPUB of Webster's 1828 (en_NWAD.epub) holds only the letters
A to E. The EGW Research 2008 CD-ROM has the whole dictionary (about 70,000
entries), and egw-research-mcp-server indexes it. This script writes those
entries to data/webster1828.jsonl.gz, which build_index.py loads in place of
the EPUB when it is there.

    python webster_from_cdrom.py ..\\egw-research-mcp-server\\egw.sqlite [data]

The file is built from your own CD-ROM, for personal use: like everything else
in data/, it is git-ignored and must not be committed.
"""
import gzip
import json
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_NAME = "webster1828.jsonl.gz"


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    src = argv[0]
    data = argv[1] if len(argv) > 1 else os.path.join(HERE, "data")
    if not os.path.exists(src):
        print("Not found: %s" % src)
        return 1
    db = sqlite3.connect("file:%s?mode=ro" % src.replace("\\", "/"), uri=True)
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='webster'").fetchone():
        print("%s has no Webster table. Rebuild egw-research with data/nwad.txt first." % src)
        return 1
    rows = db.execute("SELECT headword, pos, text FROM webster ORDER BY id").fetchall()
    os.makedirs(data, exist_ok=True)
    out = os.path.join(data, OUT_NAME)
    tmp = out + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf8") as fh:
        for head, pos, text in rows:
            fh.write(json.dumps({"headword": head, "pos": pos, "text": text}, ensure_ascii=False) + "\n")
    os.replace(tmp, out)
    letters = sorted({(h or "?")[0].upper() for h, _, _ in rows})
    print("Wrote %s: %d entries, letters %s-%s" % (out, len(rows), letters[0], letters[-1]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
