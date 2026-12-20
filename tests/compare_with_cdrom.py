"""Compare references in the EPUB index with the EGW Research 2008 CD-ROM index
(egw-research-mcp-server's egw.sqlite): for every work in both, how many of the
CD-ROM's page and periodical references point to the same paragraph here.

    python tests/compare_with_cdrom.py egw2.sqlite ../egw-research-mcp-server/egw.sqlite [CODE ...]
"""
import sqlite3,sys,re,unicodedata
from collections import defaultdict
new=sqlite3.connect(sys.argv[1]); old=sqlite3.connect('file:%s?mode=ro'%sys.argv[2],uri=True)
only=set(sys.argv[3:])
def key(t):
    t=unicodedata.normalize('NFKD',t or '').lower()
    t=re.sub(r'[^a-z]','',t)
    return t
def sim(a,b):
    a,b=key(a),key(b)
    if not a or not b: return 0
    n=min(len(a),len(b),60)
    return a[:n]==b[:n] or a[-40:]==b[-40:] or a[:30] in b or b[:30] in a
rows=[]
tot=[0,0,0]
for code,lib,cb in new.execute("SELECT code,library,cited_by FROM works"):
    if only and code not in only: continue
    if cb in ("paragraph", "embedded"): continue   # the Pioneers: tests/compare_apl.py
    o=[x for x in old.execute("SELECT ref,text,main FROM paras p JOIN works w ON w.id=p.work_id WHERE p.ref_code=? AND w.library=? AND p.ref IS NOT NULL",(code,lib)).fetchall() if "\u00b6" not in x[0]]
    if not o: continue
    nw={r:t for r,t in new.execute("SELECT p.ref,p.text FROM paras p JOIN works w ON w.id=p.work_id WHERE p.ref_code=? AND w.library=?",(code,lib))}
    ok=miss=bad=0; ex=[]
    for r,t,m in o:
        r2=r
        if r2 not in nw:
            miss+=1
            if len(ex)<3: ex.append(('missing',r,t[:50]))
        elif sim(t,nw[r2]): ok+=1
        else:
            bad+=1
            if len(ex)<3: ex.append(('differs',r,t[:50],nw[r2][:50]))
    n=len(o); rows.append((ok/n,code,n,ok,miss,bad,len(nw),ex))
    tot[0]+=n; tot[1]+=ok; tot[2]+=len(nw)
rows.sort()
for r in rows[:60]:   # the 60 works that match least
    print('%5.1f%% %-10s old=%-6d ok=%-6d missing=%-5d differs=%-5d new=%d'%(r[0]*100,r[1],r[2],r[3],r[4],r[5],r[6]))
    for e in r[7]: print('        ',e)
print('TOTAL works=%d old refs=%d matched=%d (%.2f%%)'%(len(rows),tot[0],tot[1],100*tot[1]/max(1,tot[0])))
print('works >=99%%: %d, 90-99%%: %d, <90%%: %d'%(sum(r[0]>=.99 for r in rows),sum(.9<=r[0]<.99 for r in rows),sum(r[0]<.9 for r in rows)))
