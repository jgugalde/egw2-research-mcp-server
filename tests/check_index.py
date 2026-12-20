"""Integrity checks of egw2.sqlite. python tests/check_index.py [egw2.sqlite]"""
import os
import re
import sqlite3
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
db = sqlite3.connect(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "egw2.sqlite"))
db.create_function("REGEXP", 2, lambda pat, s: s is not None and re.search(pat, s) is not None, deterministic=True)
FAILS = 0


def check(label, sql, expect_zero=True, show=8):
    global FAILS
    rows = db.execute(sql).fetchall()
    n = rows[0][0] if rows and len(rows[0]) == 1 and isinstance(rows[0][0], int) and not show else len(rows)
    ok = (n == 0) if expect_zero else True
    print("%s  %-62s %s" % ("PASS" if ok else "FAIL", label, n))
    if not ok:
        FAILS += 1
        for r in rows[:show]:
            print("        ", tuple(str(x)[:90] if isinstance(x, str) else x for x in r))


print("works %d, paragraphs %d, numbered %d" % (
    db.execute("SELECT count(*) FROM works").fetchone()[0],
    db.execute("SELECT count(*) FROM paras").fetchone()[0],
    db.execute("SELECT count(*) FROM paras WHERE ref IS NOT NULL").fetchone()[0]))

APL = "(SELECT id FROM works WHERE library='APL')"
# Works whose references come from the site or the CD-ROM as they are (embedded), not rebuilt here
EMB = "(SELECT id FROM works WHERE cited_by='embedded')"
SITE = "(SELECT id FROM works WHERE cited_by='embedded' AND library!='APL')"
check("duplicate references", "SELECT ref, count(*) FROM paras WHERE ref IS NOT NULL AND work_id NOT IN %s "
      "GROUP BY ref HAVING count(*)>1" % EMB)
check("(info) references egwwritings.org itself repeats",
      "SELECT ref FROM paras WHERE work_id IN %s AND ref IS NOT NULL GROUP BY ref HAVING count(*)>1" % SITE,
      expect_zero=False, show=0)
check("(info) Adventist Pioneer references the CD-ROM itself repeats",
      "SELECT ref FROM paras WHERE work_id IN %s AND ref IS NOT NULL GROUP BY ref HAVING count(*)>1" % APL,
      expect_zero=False, show=0)
# The site numbers none of these: The Life Boat (every paragraph ".0") and the two file indexes
check("works with no numbered paragraph",
      "SELECT code, title FROM works w WHERE code NOT IN ('LifeBoat', 'LtsIdx', 'MssIdx') AND NOT EXISTS "
      "(SELECT 1 FROM paras p WHERE p.work_id=w.id AND p.ref IS NOT NULL)")
check("duplicate work codes within a library",
      "SELECT library, code, count(*) FROM works GROUP BY library, code HAVING count(*)>1")
check("(info) codes used both by Ellen White's works and by the pioneers",
      "SELECT code FROM works GROUP BY code HAVING count(DISTINCT library)>1", expect_zero=False, show=0)
check("empty paragraph text", "SELECT ref, work_id FROM paras WHERE text IS NULL OR trim(text)=''")
# Letters and Manuscripts print words she wrote in between the lines in angle brackets ("The Lord
# <has instructed> me"), so "<word>" there is the text, not a leftover tag; so does GP 44.4, which
# quotes a translation that marks added words that way ("increased <some of> the spirit").
check("leftover HTML tags or entities in text",
      "SELECT ref, text FROM paras WHERE (text GLOB '*<[a-z/]*>*' AND COALESCE(ref, '') != 'GP 44.4' "
      "AND work_id NOT IN (SELECT id FROM works WHERE section='LETTERS AND MANUSCRIPTS')) "
      "OR text LIKE '%&amp;%' OR text LIKE '%&#%' OR text LIKE '%&nbsp;%'")
check("(info) Letters and Manuscripts paragraphs with interlineations in <angle brackets>",
      "SELECT ref FROM paras WHERE work_id IN (SELECT id FROM works WHERE section='LETTERS AND MANUSCRIPTS') "
      "AND text GLOB '*<*>*'", expect_zero=False, show=0)
check("leftover page markers: [n] equal to the paragraph's page or the next",
      "SELECT ref, substr(text, max(1, instr(text,'[')-30), 70) FROM paras WHERE page IS NOT NULL AND "
      "(instr(text, '[' || page || ']') > 0 OR instr(text, '[' || (page+1) || ']') > 0)")
check("reference does not match its fields",
      "SELECT ref, ref_code, page_label, para, pdate FROM paras WHERE ref IS NOT NULL AND NOT ("
      " ref = ref_code || ' ' || page_label || '.' || para OR ref = ref_code || ' \u00b6' || para OR"
      " ref = ref_code || ' .' || para OR"
      " ref LIKE ref_code || ', %% par. ' || para OR"
      " (work_id IN %s AND ref GLOB '*, ' || ref_code || ' ' || COALESCE(page_label, page) || '.' || para))" % APL)
check("periodical paragraph without a date",
      "SELECT p.ref, w.code FROM paras p JOIN works w ON w.id=p.work_id WHERE w.cited_by='date' AND p.ref IS NOT NULL AND p.pdate IS NULL")
check("periodical paragraphs before the first issue that count as EGW text",
      "SELECT w.code, count(*) FROM paras p JOIN works w ON w.id=p.work_id WHERE w.cited_by='date' AND p.pdate IS NULL "
      "AND p.main=1 AND w.library='EGW' GROUP BY w.code")
check("(info) periodical paragraphs with no issue date",
      "SELECT w.code, count(*) FROM paras p JOIN works w ON w.id=p.work_id WHERE w.cited_by='date' AND p.ref IS NULL "
      "AND p.pdate IS NULL GROUP BY w.code", expect_zero=False, show=0)
check("paragraph numbers with gaps on a page (1,2,4...)",
      "SELECT ref_code, page_label, group_concat(para) FROM paras WHERE ref IS NOT NULL AND page_label IS NOT NULL "
      "AND work_id NOT IN %s GROUP BY ref_code, page_label HAVING max(para) != count(*)" % EMB)
check("arabic pages going backwards inside a work (page order)",
      "SELECT w.code, a.ref, b.ref FROM paras a JOIN paras b ON b.work_id=a.work_id AND b.seq=a.seq+1 "
      "JOIN works w ON w.id=a.work_id WHERE a.page IS NOT NULL AND b.page IS NOT NULL AND w.cited_by='page' "
      "AND b.page < a.page")
check("FTS index row count differs from paras",
      "SELECT (SELECT count(*) FROM paras) - (SELECT count(*) FROM paras_fts) WHERE "
      "(SELECT count(*) FROM paras) != (SELECT count(*) FROM paras_fts)")
check("scripture rows pointing at missing paragraphs",
      "SELECT s.para_id FROM scripture s LEFT JOIN paras p ON p.id=s.para_id WHERE p.id IS NULL")
check("scripture rows with impossible verses (v2<v1 or 0)",
      "SELECT para_id, book, chapter, v1, v2 FROM scripture WHERE v2<v1 OR v1<1 OR chapter<1")
check("works without library or section", "SELECT code FROM works WHERE library IS NULL OR section IS NULL")
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
from build_index import last_verse, SCRIPTURE_FIXES   # noqa: E402
db.create_function("LASTV", 2, last_verse, deterministic=True)
check("Bible citations whose range runs past the chapter's last verse",
      "SELECT p.ref, s.book, s.chapter, s.v1, s.v2 FROM scripture s JOIN paras p ON p.id=s.para_id "
      "WHERE LASTV(s.book, s.chapter) IS NOT NULL AND s.v1 <= LASTV(s.book, s.chapter) AND s.v2 > LASTV(s.book, s.chapter)")
check("misprinted citations corrected (SCRIPTURE_FIXES) that are not in the index",
      "SELECT ref FROM paras WHERE ref IN (%s) AND id NOT IN (SELECT para_id FROM scripture s WHERE "
      "(s.book, s.chapter, s.v1) IN (('Revelation',5,1),('Joel',3,9),('Romans',13,9),('Hebrews',9,9)))"
      % ",".join("'%s'" % r for r in SCRIPTURE_FIXES))
check("(info) citations left as printed: a chapter or first verse that does not exist (the author's slip)",
      "SELECT p.ref FROM scripture s JOIN paras p ON p.id=s.para_id "
      "WHERE LASTV(s.book, s.chapter) IS NULL OR s.v1 > LASTV(s.book, s.chapter)", expect_zero=False, show=0)
check("(info) note numbers left in text (e.g. 'Live.588 H')",
      "SELECT ref, text FROM paras WHERE source IS NOT NULL AND text REGEXP '[a-z][.,;”][0-9]{1,3}( |$)'",
      expect_zero=False, show=0)
check("suspicious joined words from page breaks ('wordWord')",
      "SELECT ref, text FROM paras WHERE text REGEXP '[a-z]{3}[A-Z][a-z]{3}' AND ref_code NOT IN ('HRSCV1','HOPV1') "
      "LIMIT 2000", expect_zero=False, show=0)
check("very long numbered paragraphs (> 15,000 chars) other than known tables/lists",
      "SELECT ref, length(text) FROM paras WHERE ref IS NOT NULL AND length(text) > 15000 "
      "AND ref NOT IN ('EGWC 684.5', 'HOPV3 648.1', 'FJWJ 3.109')")
check("(info) EGW works over 50% editorial (as marked by the White Estate)",
      "SELECT w.code, sum(p.main=0)*100/count(*) FROM paras p JOIN works w ON w.id=p.work_id WHERE w.library='EGW' "
      "GROUP BY w.id HAVING sum(p.main=0)*2 > count(*)", expect_zero=False, show=0)
print("\n%d failure(s)" % FAILS)
sys.exit(FAILS)
