"""Thorough tests of server.py over stdio: protocol, every tool, reference formats,
bad input, paging, limits and timing.   python tests/test_tools.py [egw2.sqlite]"""
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
env = os.environ.copy()
if len(sys.argv) > 1:
    env["EGW2_DB"] = sys.argv[1]
FAILS, SLOW = [], []


class Server:
    def __init__(self):
        self.p = subprocess.Popen([sys.executable, os.path.join(ROOT, "server.py")], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        self.n = 0

    def raw(self, line):
        self.p.stdin.write(line.encode("utf8") + b"\n")
        self.p.stdin.flush()

    def read(self):
        return json.loads(self.p.stdout.readline())

    def call(self, method, params=None, notify=False):
        msg = {"jsonrpc": "2.0", "method": method, "params": params or {}}
        if not notify:
            self.n += 1
            msg["id"] = self.n
        self.raw(json.dumps(msg))
        return None if notify else self.read()

    def tool(self, name, **args):
        t = time.time()
        r = self.call("tools/call", {"name": name, "arguments": args})
        dt = time.time() - t
        if dt > 3:
            SLOW.append((name, args, round(dt, 1)))
        if "error" in r:
            return {"error": r["error"], "text": json.dumps(r["error"]), "dt": dt}
        res = r["result"]
        return {"text": res["content"][0]["text"], "is_error": res.get("isError", False), "dt": dt}


def check(label, cond, detail=""):
    print("%s  %s" % ("PASS" if cond else "FAIL", label))
    if not cond:
        FAILS.append(label)
        if detail:
            print("        " + str(detail)[:700].replace("\n", "\n        "))


def has(label, r, *needles, absent=(), error=False):
    t = r["text"]
    ok = all(n in t for n in needles) and not any(a in t for a in absent) and bool(r.get("is_error")) == error
    check(label, ok, t)


s = Server()
# ------------------------------------------------------------------ protocol
init = s.call("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t"}})
check("initialize returns server info", init["result"]["serverInfo"]["name"] == "egw2-research")
check("initialize keeps a supported protocol version", init["result"]["protocolVersion"] == "2025-06-18")
s.call("notifications/initialized", notify=True)
old = s.call("initialize", {"protocolVersion": "2024-11-05"})
check("older protocol version accepted", old["result"]["protocolVersion"] == "2024-11-05")
unk = s.call("initialize", {"protocolVersion": "1999-01-01"})
check("unknown protocol version answered with the latest", unk["result"]["protocolVersion"] == "2025-06-18")
check("ping", s.call("ping").get("result") == {})
tl = s.call("tools/list")["result"]["tools"]
names = [t["name"] for t in tl]
check("11 tools, all egw2_*", len(names) == 11 and all(n.startswith("egw2_") for n in names), names)
check("every tool has a description and an object schema",
      all(t["description"] and t["inputSchema"]["type"] == "object" for t in tl))
check("required fields are declared properties",
      all(set(t["inputSchema"]["required"]) <= set(t["inputSchema"]["properties"]) for t in tl))
check("tools are marked read-only", all(t["annotations"]["readOnlyHint"] for t in tl))
check("unknown method -> -32601", s.call("foo/bar").get("error", {}).get("code") == -32601)
r = s.call("tools/call", {"name": "egw2_nope", "arguments": {}})
check("unknown tool -> JSON-RPC error", "error" in r)
s.raw("{not json")
check("malformed JSON -> parse error", s.read().get("error", {}).get("code") == -32700)
s.raw(json.dumps([{"jsonrpc": "2.0", "id": 901, "method": "ping"}, {"jsonrpc": "2.0", "id": 902, "method": "ping"}]))
a, b = s.read(), s.read()
check("batch request answered in order", (a["id"], b["id"]) == (901, 902))
r = s.call("tools/call", {"name": "egw2_get", "arguments": "DA 123.2"})
check("non-object arguments handled without crashing", "result" in r or "error" in r)
check("resources/list and prompts/list empty",
      s.call("resources/list")["result"] == {"resources": []} and s.call("prompts/list")["result"] == {"prompts": []})

# ------------------------------------------------------------------ egw2_get: reference formats
G = lambda refs: s.tool("egw2_get", refs=refs)
has("book page.para", G("AH 21.3"), "{AH 21.3}", "Clean, Neat, Orderly")
has("curly braces as copied from a citation", G("{AH 21.3}"), "{AH 21.3}")
has("paragraph range on a page", G("AH 21.2-4"), "{AH 21.2}", "{AH 21.3}", "{AH 21.4}")
has("whole page", G("AH 21"), "{AH 21.1}", "{AH 21.4}")
has("page range", G("SC 57-58"), "{SC 57.1}", "{SC 58.1}")
has("range across pages", G("SC 57.2-58.1"), "{SC 57.2}", "{SC 58.1}", absent=("{SC 57.1}",))
has("index shorthand 'DA 281-3' = 281-283", G("DA 281-3"), "{DA 281.1}", "{DA 283.1}")
has("colon instead of dot", G("DA 123:2"), "{DA 123.2}")
has("lower-case code", G("da 123.2"), "{DA 123.2}")
has("en dash in range", G("AH 21.2\u20134"), "{AH 21.4}")
has("roman page", G("ApM iii.2"), "{ApM iii.2}", "editorial")
has("code with digits", G("1MR 45.1"), "{1MR 45.1}")
has("biography", G("1BIO 52.3"), "{1BIO 52.3}", "White, Arthur L.")
has("Testimonies volume", G("3T 296.1"), "{3T 296.1}")
has("periodical full form", G("RH, November 21, 1907 par. 3"), "{RH, November 21, 1907 par. 3}")
has("periodical without comma before par", G("RH November 21, 1907, par. 3"), "{RH, November 21, 1907 par. 3}")
has("periodical abbreviated month", G("RH Nov. 21, 1907 par. 3"), "{RH, November 21, 1907 par. 3}")
has("periodical whole issue", G("RH Nov 21 1907"), "par. 1}", "par. 2}")
has("periodical par range", G("RH, November 21, 1907 par. 2-3"), "par. 2}", "par. 3}", absent=("par. 1}",))
has("periodical ISO date", G("ST 1893-01-02 par 1"), "{ST, January 2, 1893 par. 1}")
has("paragraph-numbered work (\u00b6)", G("IRI \u00b61"), "{IRI \u00b61}")
has("several refs with ;", G("AH 21.3; SC 57.1; RH Nov 21 1907 par 1"), "{AH 21.3}", "{SC 57.1}", "par. 1}")
has("index list 'PP 317, 320-3; 3T 296'", G("PP 317, 320-3; 3T 296"), "{PP 317.1}", "{PP 320.1}", "{3T 296.1}")
has("rebuilt pamphlet PH083", G("PH083 1.1"), "{PH083 1.1}", "In my last vision")
has("rebuilt pamphlet PH045 4.1", G("PH045 4.1"), "The world is leagued")
has("source shown for compilation paragraph", G("AH 21.3"), "Source: The Signs of the Times, August 5, 1875")
has("unknown work", G("XYZ 1.1"), "not found")
has("page that does not exist", G("SC 9999.1"), "not found")
has("unreadable reference -> clear message", G("???"), "Could not read reference")
has("words instead of a reference -> not found", G("hello world"), "not found")
has("empty refs -> error", G(""), "Give at least one reference", error=True)
r = G("DA 1-800")
check("huge request is clipped near 60,000 chars", len(r["text"]) <= 60200 and "Output cut" in r["text"], len(r["text"]))

# ------------------------------------------------------------------ egw2_search
S = lambda **a: s.tool("egw2_search", **a)
has("search all words", S(query="faith works love", limit=3), "paragraphs match", "1. {")
has("search phrase", S(query="righteousness by faith", mode="phrase", limit=2), "paragraphs match")
has("search quoted phrase inside all-mode", S(query='"the third angel" Sabbath', limit=2), "paragraphs match")
has("search any", S(query="xyzzyq righteousness", mode="any", limit=2), "paragraphs match")
has("search near", S(query="faith obedience", mode="near", distance=5, limit=2), "paragraphs match")
has("search prefix*", S(query="sanctif*", limit=2), "paragraphs match")
has("search raw fts", S(query='faith NOT works', mode="fts", limit=2), "paragraphs match")
has("bad fts syntax -> friendly error", S(query='faith AND (', mode="fts"), "Search syntax problem", error=True)
has("search punctuation-only query -> error", S(query="!!!"), "no searchable words", error=True)
has("search empty -> error", S(query=""), "empty", error=True)
has("search no results", S(query="qwzxjkv"), "No paragraphs match")
has("search full_text", S(query="Clean, Neat, Orderly", mode="phrase", full_text=True, limit=1), "Cleanliness, neatness")
has("search chronological sort", S(query="health reform", mode="phrase", sort="chronological", limit=2), "paragraphs match")
has("search canonical sort", S(query="health reform", mode="phrase", sort="canonical", limit=2), "paragraphs match")
has("search works filter", S(query="faith", works=["SC"], limit=2), "{SC ", absent=("{DA ",))
has("search works filter as string", S(query="faith", works="SC,DA", limit=5), "paragraphs match")
has("search unknown work code -> error", S(query="faith", works=["NOPE"]), "No work with code NOPE", error=True)
has("search section filter", S(query="faith", section="PERIODICALS", limit=2), "par. ")
has("search year range", S(query="faith", works=["RH"], year_from=1888, year_to=1888, limit=3), "1888 par.")
has("search year as string", S(query="faith", works=["RH"], year_from="1890", limit=1), "paragraphs match")
has("search bad year -> error", S(query="faith", year_from="abc"), "whole number", error=True)
has("search library alias 'biography'", S(query="Elmshaven", library="biography", limit=2), "BIO ")
has("search library 'all'", S(query="Waldenses", library="all", limit=2), "paragraphs match")
has("search library list", S(query="Waldenses", library="EGW,HIST", limit=2), "paragraphs match")
has("search study guides library", S(query="faith", library="SG", limit=2), "-SG ")
has("search unknown library -> error", S(query="faith", library="pioneers2"), "Unknown library", error=True)
has("search include_editorial", S(query="compilation", include_editorial=True, limit=2), "paragraphs match")
r1, r2 = S(query="faith", limit=5, offset=0), S(query="faith", limit=5, offset=5)
check("search paging gives different results", r1["text"].split("\n")[1] != r2["text"].split("\n")[1])
has("search limit clamped to 100", S(query="faith", limit=1000), "showing 1-100")
has("search negative offset clamped", S(query="faith", limit=1, offset=-5), "showing 1-1")
has("search diacritics folded (Aubigne)", S(query="Aubigne", library="HIST", limit=1), "paragraphs match")

# ------------------------------------------------------------------ Adventist Pioneers
has("pioneer ref as the CD-ROM cites it", s.tool("egw2_get", refs="1846 ORLC, LOM 36.1"),
    "{1846 ORLC, LOM 36.1}", "Crosier", "I believe the Sanctuary")
has("pioneer periodical ref with range", s.tool("egw2_get", refs="November 6, 1856 UrSe, ARSH 4.1-3"),
    "{November 6, 1856 UrSe, ARSH 4.1}", "{November 6, 1856 UrSe, ARSH 4.3}", "Smith, Uriah")
has("pioneer ref with month only and odd spacing", s.tool("egw2_get", refs="April 1896, GCB 730.4"),
    "{April 1896 , GCB 730.4}")
has("pioneer undated ref", s.tool("egw2_get", refs="ND JNA, DSD 4.1"), "{ND JNA, DSD 4.1}")
has("pioneer roman page", s.tool("egw2_get", refs="1853 SB, MWM iii.1"), "{1853 SB, MWM iii.1}")
has("pioneer short ref", s.tool("egw2_get", refs="LOM 37.2"), "{1846 ORLC, LOM 37.2}", "Remember ye the Law of Moses")
has("pioneer library note unnumbered", s.tool("egw2_read", work="CRBJ", count=2), "[no reference] Adventist Pioneer Library")
has("search pioneers", S(query="cleansing of the sanctuary", mode="phrase", library="pioneers", limit=5), "{", "ARSH")
has("search pioneers by author work", S(query="Sabbath", works=["CRBJ", "FDNS"], limit=3), "Andrews, John Nevins")
has("search default stays Ellen White", S(query="cleansing of the sanctuary", mode="phrase", limit=20), "{")
has("list pioneer works", s.tool("egw2_list_works", library="APL", query="Andrews"),
    "Words of the Adventist Pioneers", "CRBJ")
has("outline pioneer periodical", s.tool("egw2_outline", work="ARSH", year=1856, limit=5), "ARSH")
has("context pioneer", s.tool("egw2_context", ref="1846 ORLC, LOM 36.2", before=1, after=1),
    "\u25b6 {1846 ORLC, LOM 36.2}", "{1846 ORLC, LOM 36.1}")
has("scripture in pioneers", s.tool("egw2_scripture", reference="Daniel 8:14", library="APL", limit=3), "{")
has("misprinted citation indexed as meant (Rev. 0:1 -> 5:1)",
    s.tool("egw2_scripture", reference="Revelation 5:1", library="APL", full_text=False, limit=100), "SSP 101.2")
has("misprinted citation indexed as meant (Joel 3:0=16 -> 3:9-16)",
    s.tool("egw2_scripture", reference="Joel 3:12", library="APL", full_text=False, limit=100), "ARSH 824.2")
has("range across chapters with its colon lost (2 Kings 6:24-720 = 6:24-7:20)",
    s.tool("egw2_scripture", reference="2 Kings 7:16", library="HIST", full_text=False, limit=100), "BHOTV6 p. 153")
# ------------------------------------------------------------------ SDA Bible Commentary (EGW comments)
has("Bible Commentary reference", s.tool("egw2_get", refs="1BC 1081.1"), "{1BC 1081.1}", "Genesis, Chapter 1", "A Reservoir of Means")
has("Bible Commentary outline names the Bible book", s.tool("egw2_outline", work="7BC", contains="Revelation", limit=3),
    "Revelation, Chapter 1")
has("Bible Commentary comment found by the verse it is on",
    s.tool("egw2_scripture", reference="Genesis 3:15", works=["1BC"], full_text=False), "1BC")
has("Bible Commentary continuation paragraph keeps its verse",
    s.tool("egw2_scripture", reference="John 1:14", works=["5BC"], full_text=False, limit=100), "5BC 1126.8")
has("Christian Service", s.tool("egw2_get", refs="ChS 7.1"), "{ChS 7.1}", "Christian Service")
has("about lists the pioneers", s.tool("egw2_about"), "Words of the Adventist Pioneers (library=APL)")

# ------------------------------------------------------------------ other tools
has("count by work and decade", s.tool("egw2_count", query="health reform", mode="phrase", by_decade=True),
    "matching paragraphs", "By collection", "By decade")
has("count across libraries shows library", s.tool("egw2_count", query="sanctuary", library="all", limit=40),
    "EGW:", "APL:")
has("count no match", s.tool("egw2_count", query="qwzxjkv"), "No paragraphs match")
has("context default", s.tool("egw2_context", ref="SC 57.2"), "\u25b6 {SC 57.2}", "{SC 57.1}", "{SC 58.1}")
has("context periodical", s.tool("egw2_context", ref="RH, November 21, 1907 par. 2", before=1, after=1),
    "\u25b6 {RH, November 21, 1907 par. 2}")
has("context bounds clamped", s.tool("egw2_context", ref="SC 57.2", before=500, after=-3), "\u25b6 {SC 57.2}")
has("context missing ref -> error", s.tool("egw2_context"), "ref is required", error=True)
has("context not found", s.tool("egw2_context", ref="SC 9999.1"), "not found")
has("read by heading", s.tool("egw2_read", work="SC", heading="Faith and Acceptance", count=2), "## ", "{SC ")
has("read from ref", s.tool("egw2_read", work="SC", from_ref="SC 57.1", count=2), "{SC 57.1}")
has("read from start", s.tool("egw2_read", work="SC", count=2), "SC - ", "continue: egw2_read")
has("read end of work", s.tool("egw2_read", work="PH045", start=1, count=80), "(end of work)")
has("read unknown heading", s.tool("egw2_read", work="SC", heading="zzzz"), "No heading")
has("read missing work -> error", s.tool("egw2_read"), "work is required", error=True)
has("outline book", s.tool("egw2_outline", work="SC"), "SC - ", "starts {SC")
has("outline periodical year", s.tool("egw2_outline", work="RH", year=1888, limit=3), "RH - ", "more: offset=")
has("outline contains", s.tool("egw2_outline", work="DA", contains="Gethsemane"), "Gethsemane")
has("outline unknown work -> error", s.tool("egw2_outline", work="NOPE"), "No work with code", error=True)
has("list works all", s.tool("egw2_list_works"), "works", "# Ellen G. White writings")
has("list works query", s.tool("egw2_list_works", query="Desire of Ages"), "DA - The Desire of Ages")
has("list works by author", s.tool("egw2_list_works", query="Wylie"), "HOPV1")
has("list works section", s.tool("egw2_list_works", library="EGW", section="MANUSCRIPT RELEASES"), "1MR")
has("list works no match", s.tool("egw2_list_works", query="qwzxjkv"), "No works match")
has("scripture verse", s.tool("egw2_scripture", reference="John 3:16", limit=2), "paragraphs cite John 3:16")
has("scripture abbreviation", s.tool("egw2_scripture", reference="Jn 3:16", limit=1, full_text=False), "John 3:16")
has("scripture roman numeral book", s.tool("egw2_scripture", reference="I John 4:8", limit=1, full_text=False), "1 John 4:8")
has("scripture range", s.tool("egw2_scripture", reference="Rev 14:6-12", limit=1, full_text=False), "Revelation 14:6-12")
has("scripture chapter", s.tool("egw2_scripture", reference="Daniel 8", limit=1, full_text=False), "Daniel 8")
has("scripture other library", s.tool("egw2_scripture", reference="Daniel 8:14", library="DOC", limit=1, full_text=False),
    "paragraphs cite")
has("scripture chronological", s.tool("egw2_scripture", reference="Matthew 24:14", sort="chronological", limit=1,
                                      full_text=False), "paragraphs cite")
has("scripture bad book -> error", s.tool("egw2_scripture", reference="Hezekiah 3:1"), "Unknown", error=True)
has("scripture ambiguous book -> error", s.tool("egw2_scripture", reference="J 3:1"), "ambiguous", error=True)
has("from_source", s.tool("egw2_from_source", source="Ministry of Healing, 349", full_text=False), "{AH 15.1}")
has("from_source periodical", s.tool("egw2_from_source", source="Signs of the Times, August 5, 1875", full_text=False),
    "{AH 21.3}")
has("from_source within works", s.tool("egw2_from_source", source="Review and Herald", works=["AH"], limit=2,
                                       full_text=False), "{AH ")
has("from_source none", s.tool("egw2_from_source", source="qwzxjkv"), "No paragraph gives a source")
has("from_source: source printed at the end of the paragraph",
    s.tool("egw2_from_source", source="Testimonies for the Church 7:14", full_text=False), "{LDE 15.1}")
has("from_source: book code read as its title", s.tool("egw2_from_source", source="7T 14", full_text=False),
    "read as 'Testimonies for the Church 7:14'", "{LDE 15.1}")
has("from_source: numbers kept whole (7:14 is not 5:146)",
    s.tool("egw2_from_source", source="Testimonies 7:14", full_text=False, limit=100), "{LDE 15.1}",
    absent=("{AH 333.4}", "5:146"))
has("list works: adaptation labeled", s.tool("egw2_list_works", query="Humble Hero"),
    "Adaptation in today's language of The Desire of Ages", "(2009)")
has("list works: condensation labeled", s.tool("egw2_list_works", query="From Eternity Past"),
    "Condensation of Patriarchs and Prophets", "(1983)")
has("list works: the paraphrase and its original", s.tool("egw2_list_works", query="Call to Stand Apart"),
    "Paraphrase in today's language", "original wording of the paraphrase")
has("year filter finds a book that had no year", s.tool("egw2_search", query="cities", works=["MTC"],
    year_from=2012, year_to=2012, limit=1), "{MTC ")
has("from_source missing -> error", s.tool("egw2_from_source"), "Give a source", error=True)
has("define word", s.tool("egw2_define", word="conversation"), "CONVERSATION", "Webster")
has("define prefix fallback", s.tool("egw2_define", word="abase"), "ABASE")
has("define F-Z (whole dictionary from the CD-ROM)", s.tool("egw2_define", word="peculiar"), "PECULIAR", "Webster")
has("define prevent: the 1828 sense", s.tool("egw2_define", word="prevent"), "PREVENT", "To go before")
has("define unknown word", s.tool("egw2_define", word="qwzxjkv"), "not in Webster")
has("define search", s.tool("egw2_define", search="behavior deportment", limit=2), "Definitions containing")
has("define nothing -> error", s.tool("egw2_define"), "Give a word", error=True)
# ------------------------------------------------------------------ Letters and Manuscripts (2.4.0)
G = lambda refs: s.tool("egw2_get", refs=refs)                                       # noqa: E731
has("letter by reference", G("Lt 70, 1891, par. 1"), "{7LtMs, Lt 70, 1891, par. 1}", "Petoskey, Michigan",
    "Letters and Manuscripts — Volume 7")
has("letter with its volume", G("7LtMs, Lt 70, 1891, par. 2"), "{7LtMs, Lt 70, 1891, par. 2}", "Our trunks")
has("letter as {cited}", G("{7LtMs, Lt 70, 1891, par. 2}"), "{7LtMs, Lt 70, 1891, par. 2}")
has("manuscript paragraph range", G("Ms 75, 1897, pars. 2-3"), "{12LtMs, Ms 75, 1897, par. 2}",
    "{12LtMs, Ms 75, 1897, par. 3}", "The Position God’s People Should Occupy", absent=("par. 4}",))
has("Letter/Manuscript spelled out", G("Manuscript 75, 1897, par. 2"), "{12LtMs, Ms 75, 1897, par. 2}")
has("whole document", G("Letter 86, 1906"), "{21LtMs, Lt 86, 1906, par. 1}", "{21LtMs, Lt 86, 1906, par. 9}",
    "Butler, G. I.", absent=("par. 10}",))
has("compilation-style page number shows the whole document", G("Letter 86, 1906, 3"),
    "the number after the year is a page of the original letter", "{21LtMs, Lt 86, 1906, par. 1}")
has("a letter suffix (Lt 2a)", G("Lt 2a, 1856, par. 1"), "{1LtMs, Lt 2a, 1856, par. 1}")
has("letters mixed with other references", G("Lt 70, 1891, par. 1; DA 123.2"), "{7LtMs, Lt 70, 1891, par. 1}",
    "{DA 123.2}")
has("year outside the volumes", G("Lt 1, 1843"), "run from 1844 to 1915")
has("letter not found", G("Lt 9999, 1891"), "not found")
has("context of a letter: the addressee lines are editorial", s.tool("egw2_context", ref="Lt 3, 1847, par. 1",
    before=3, after=0), "Bates, Joseph", "[editorial / not EGW text]", "▶ {1LtMs, Lt 3, 1847, par. 1}")
has("read a letter by its heading", s.tool("egw2_read", work="7LtMs", heading="Lt 70, 1891", count=6),
    "## Lt 70, 1891 — White, W. C. — Petoskey, Michigan — May 1891", "{7LtMs, Lt 70, 1891, par. 1}")
has("letters searched by default", s.tool("egw2_search", query="has instructed me that the Message must go",
    limit=3, full_text=True), "{1LtMs, Ms 1, 1851, par. 3}", "<has instructed>")
has("letter dates for year filters", s.tool("egw2_search", query="nest of dry goods boxes", year_from=1891,
    year_to=1891, limit=2), "{7LtMs, Lt 70, 1891, par. 1}")
has("letters sorted by their own date", s.tool("egw2_search", query="vision", works=["1LtMs"],
    sort="chronological", limit=1), "{1LtMs, Lt 3, 1847, par. 3}")
has("notes are not paragraphs", s.tool("egw2_search", query='"handwritten interlineations which may be viewed"',
    include_editorial=True, works=["14LtMs"]), "No paragraphs match")
has("count by collection shows the letters", s.tool("egw2_count", query="righteousness by faith", limit=3),
    "LETTERS AND MANUSCRIPTS")
has("list the 25 volumes", s.tool("egw2_list_works", section="LETTERS AND MANUSCRIPTS", limit=30),
    "1LtMs", "25LtMs - Letters and Manuscripts — Volume 25 (1910 - 1915)")
has("Bible citations in the letters", s.tool("egw2_scripture", reference="Matthew 4:10", works=["1LtMs"],
    full_text=False, limit=20), "1LtMs, Lt 15, 1859, par. 7")
# ------------------------------------------------------------------ titles made by site2epub.py (2.4.0)
has("site title by page.paragraph", G("CR 5.5"), "{CR 5.5}", "Counsels on Relationships", "Stay Positive")
has("compilation endnote kept as the source", G("PCL 20.1"), "{PCL 20.1}", "Source: PP 190, 191 (1890)")
has("from_source finds the new compilations", s.tool("egw2_from_source", source="Letter 26, 1900", full_text=False,
    limit=50), "{PCL 20.3}")
has("dictionary entry by its headword", G("EGWD abstemious.2"), "{EGWD abstemious.2}", "abstemiousness")
has("adaptation labeled", s.tool("egw2_list_works", query="The Hero"), "Adaptation in today's language of The "
    "Desire of Ages - not her exact words")
has("Counsels for Youth collection", s.tool("egw2_list_works", library="REF", section="COUNSELS FOR YOUTH",
    limit=20), "11 works", "CR - Counsels on Relationships")
has("Adventist Beliefs collection", s.tool("egw2_list_works", library="REF", section="ADVENTIST BELIEFS",
    limit=40), "31 works", "JTL28")
has("letters file index searchable", s.tool("egw2_search", query="Belden", library="REF", works=["LtsIdx"],
    limit=2), "Letters File Index", "File #")
has("annotated letters among the letters", s.tool("egw2_list_works", section="LETTERS AND MANUSCRIPTS",
    limit=30), "26 works", "1EGWLM")
has("Josephus in the historical works", s.tool("egw2_list_works", library="HIST", query="Josephus"), "FJAJ", "FJWJ")
has("about", s.tool("egw2_about"), "EGW2 Research index", "Study Guides", "egw2_from_source",
    "LETTERS AND MANUSCRIPTS: 26 works", "COUNSELS FOR YOUTH: 11 works", "ADVENTIST BELIEFS: 31 works")
# ------------------------------------------------------------------ Pioneers refreshed from egwwritings.org (2.5.0)
has("refreshed Pioneer keeps the CD-ROM reference", G("1865 JNA, CRBJ 5.2"), "{1865 JNA, CRBJ 5.2}",
    "\u201cThe Sealed Book of Daniel Opened.\u201d")
has("refreshed Pioneer by page.paragraph alone", G("CRBJ 5.2"), "{1865 JNA, CRBJ 5.2}")
has("footnote kept in the paragraph", G("PFF3 11.2"), "{1946 LEF, PFF3 11.2}", "[Note: ")
has("page labels like 76A", G("HEVI 76A.1"), "{1984 JNL, HEVI 76A.1}", "Assembled largely by J. N. Loughborough")
has("new Pioneer title", G("WOR 4.1"), "{1896 EJW, WOR 4.1}", "Epistle to the Romans")
has("new titles listed", s.tool("egw2_list_works", library="APL", query="Waggoner on Romans"), "WOR")
has("1909 Daniel and the Revelation beside the CD-ROM's 1897", s.tool("egw2_list_works", library="APL",
    query="Daniel and The Revelation"), "DAR1909", "DAR ")
has("periodicals still the CD-ROM's", G("November 6, 1856 UrSe, ARSH 4.1"), "{November 6, 1856 UrSe, ARSH 4.1}")
has("CD-ROM text the site lacks is kept", s.tool("egw2_search", query="Richard Julian Hammond", library="APL",
    include_editorial=True, limit=2), "The Commandment to Restore and to Build Jerusalem", "[editorial]")
has("about the Pioneers", s.tool("egw2_about"), "aplsite2epub.py", "[Note: ...]")
# ------------------------------------------------------------------ from_source and the letters and manuscripts (2.6.0)
has("from_source names the original manuscript", s.tool("egw2_from_source", source="Manuscript 15, 1906", full_text=False),
    "The original: {21LtMs, Ms 15, 1906}", "It is Time for Thee, Lord, to Work", "Editors' note:", "3BC 1153",
    "{3BC 1153.1}", "{3BC 1153.3}")
has("from_source: Ms, MS and Manuscript are one", s.tool("egw2_from_source", source="MS 69, 1896", full_text=False),
    "{11LtMs, Ms 69, 1896}", "{3BC 1152.9}", "{1SM 115.3}")
has("from_source: a letter with pages", s.tool("egw2_from_source", source="Letter 86, 1906, 3", full_text=False),
    "{21LtMs, Lt 86, 1906}", "{3SM 36.3}")
check("from_source: no loose match for a manuscript (Romans 15 is not Ms 15)",
      "7MR 271.3" not in s.tool("egw2_from_source", source="Manuscript 15, 1906", full_text=False, limit=100))
has("from_source: a manuscript the volumes lack", s.tool("egw2_from_source", source="Ms 999, 1906"),
    "not in the Letters and Manuscripts volumes")
has("source in parentheses at the end (Bible Commentary)", G("3BC 1153.1"), "Source: MS 15, 1906")
check("a Bible text in parentheses is not a source", "Source:" not in G("5T 135.4"))
s.p.stdin.close()
s.p.wait(timeout=10)
err = s.p.stderr.read().decode("utf8", "replace")
check("server wrote no tracebacks to stderr", "Traceback" not in err, err[-1500:])

print("\nSlow calls (>3 s):", SLOW or "none")
print("%d failure(s)%s" % (len(FAILS), (": " + "; ".join(FAILS)) if FAILS else ""))
sys.exit(len(FAILS))
