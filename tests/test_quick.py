"""Quick end-to-end test of server.py over stdio, as Claude Desktop runs it.

    python tests/test_quick.py       # uses egw2.sqlite beside server.py (or EGW2_DB)

Each check prints PASS or FAIL; the exit code is the number of failures.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Server:
    def __init__(self):
        self.p = subprocess.Popen([sys.executable, os.path.join(HERE, "server.py")], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=os.environ.copy())
        self.n = 0

    def call(self, method, params=None):
        self.n += 1
        msg = {"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}}
        self.p.stdin.write((json.dumps(msg) + "\n").encode())
        self.p.stdin.flush()
        line = self.p.stdout.readline()
        return json.loads(line)

    def tool(self, name, **args):
        r = self.call("tools/call", {"name": name, "arguments": args})
        if "error" in r:
            return "RPC ERROR " + json.dumps(r["error"])
        return r["result"]["content"][0]["text"]

    def close(self):
        self.p.stdin.close()
        self.p.wait(timeout=10)


FAILS = 0


def check(label, text, *needles, absent=()):
    global FAILS
    ok = all(n in text for n in needles) and not any(a in text for a in absent)
    print("%s  %s" % ("PASS" if ok else "FAIL", label))
    if not ok:
        FAILS += 1
        print("      wanted:", needles, "absent:", absent)
        print("      got:", text[:600].replace("\n", "\n           "))


def main():
    s = Server()
    init = s.call("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                 "clientInfo": {"name": "test", "version": "0"}})
    check("initialize", json.dumps(init), '"egw2-research"')
    tools = [t["name"] for t in s.call("tools/list")["result"]["tools"]]
    check("tools are egw2_*", " ".join(tools), "egw2_search", "egw2_get", "egw2_from_source", "egw2_define",
          absent=("egw2_topic", "egw2_bibliography", "egw_search "))

    check("get AH 21.3 (page.paragraph, with source)",
          s.tool("egw2_get", refs="AH 21.3"), "{AH 21.3}", "Cleanliness, neatness, and order", "Source: ")
    check("get ApM iii.2 (roman page before first marker)",
          s.tool("egw2_get", refs="ApM iii.2"), "{ApM iii.2}", "editorial")
    check("get 10MR 344.2 (source line inside the paragraph)",
          s.tool("egw2_get", refs="10MR 344.2"), "{10MR 344.2}", "Letter 86, 1906")
    check("get CCh 44 (paragraph split by a page break is rejoined)",
          s.tool("egw2_get", refs="CCh 44"), "But, in order to do this, we must place ourselves")
    check("periodical: RH, February 27, 1866 par. 1 skips '(Concluded.)'",
          s.tool("egw2_get", refs="RH, February 27, 1866 par. 1"),
          "upon his strong arm for strength and support", absent=("(Concluded.)\n",))
    check("periodical short form 'RH Nov 21 1907'",
          s.tool("egw2_get", refs="RH Nov 21 1907"), "RH, November 21, 1907 par. 1", "A Call to Consecration")
    check("unknown reference is reported",
          s.tool("egw2_get", refs="XYZ 1.1"), "not found")

    r = s.tool("egw2_search", query="righteousness by faith", mode="phrase", limit=3)
    check("search phrase", r, "paragraphs match", "«")
    r = s.tool("egw2_search", query="Waldenses", library="HIST", limit=2)
    check("search another library (HIST)", r, "paragraphs match", "Wylie")
    r = s.tool("egw2_count", query="health reform", mode="phrase", by_decade=True)
    check("count with decades", r, "matching paragraphs", "By decade")
    check("context", s.tool("egw2_context", ref="SC 57.1", before=1, after=1), "▶ {SC 57.1}")
    check("read from a heading", s.tool("egw2_read", work="SC", heading="Faith and Acceptance", count=3),
          "## ", "{SC")
    check("outline of a periodical year", s.tool("egw2_outline", work="RH", year=1888, limit=5), "RH - ")
    check("list works (study guides)", s.tool("egw2_list_works", library="SG"), "Study Guides", "DA-SG")
    check("scripture citations", s.tool("egw2_scripture", reference="John 3:16", limit=3, full_text=False),
          "paragraphs cite John 3:16")
    check("from_source finds reprints", s.tool("egw2_from_source", source="Ministry of Healing, 349", full_text=False),
          "paragraphs give a source matching", "{AH 15.1}")
    check("define (Webster 1828)", s.tool("egw2_define", word="conversation"), "CONVERSATION", "1828")
    check("about", s.tool("egw2_about"), "EGW2 Research index", "Study Guides", "Webster")
    s.close()
    print("\n%d failure(s)" % FAILS)
    sys.exit(FAILS)


if __name__ == "__main__":
    main()
