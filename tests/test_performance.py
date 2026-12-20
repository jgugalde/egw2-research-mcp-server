"""Worst-case timings of server.py.   python tests/test_performance.py [egw2.sqlite]"""
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
env = os.environ.copy()
if len(sys.argv) > 1:
    env["EGW2_DB"] = sys.argv[1]
t0 = time.time()
p = subprocess.Popen([sys.executable, os.path.join(ROOT, "server.py")], stdin=subprocess.PIPE,
                     stdout=subprocess.PIPE, env=env)
n = 0


def call(method, params):
    global n
    n += 1
    p.stdin.write((json.dumps({"jsonrpc": "2.0", "id": n, "method": method, "params": params}) + "\n").encode())
    p.stdin.flush()
    return json.loads(p.stdout.readline())


call("initialize", {"protocolVersion": "2025-06-18"})
print("start-up and initialize: %.2f s" % (time.time() - t0))
CASES = [
    ("first tool call (opens the 450 MB index)", "egw2_about", {}),
    ("search a very common word", "egw2_search", {"query": "the", "limit": 100}),
    ("search common word, every library, by date", "egw2_search", {"query": "God", "library": "all",
                                                                    "sort": "chronological", "limit": 100}),
    ("search common word, full text", "egw2_search", {"query": "love", "full_text": True, "limit": 100}),
    ("search deep page (offset 50,000)", "egw2_search", {"query": "the", "offset": 50000, "limit": 20}),
    ("phrase over everything", "egw2_search", {"query": "in the", "mode": "phrase", "library": "all"}),
    ("near query", "egw2_search", {"query": "faith works love", "mode": "near", "distance": 30}),
    ("prefix query", "egw2_search", {"query": "a*", "limit": 20}),
    ("count a common word with decades", "egw2_count", {"query": "the", "library": "all", "by_decade": True,
                                                         "limit": 500}),
    ("scripture: a whole chapter, every library", "egw2_scripture", {"reference": "Matthew 5", "library": "all",
                                                                     "limit": 100}),
    ("outline: every Review article", "egw2_outline", {"work": "RH", "limit": 1000}),
    ("read 80 paragraphs", "egw2_read", {"work": "GC", "count": 80}),
    ("get 300+ paragraphs", "egw2_get", {"refs": "DA 1-800"}),
    ("list every work", "egw2_list_works", {}),
    ("from_source common word", "egw2_from_source", {"source": "Review", "limit": 100}),
    ("define search", "egw2_define", {"search": "the", "limit": 50}),
]
worst = 0
for label, name, args in CASES:
    t = time.time()
    r = call("tools/call", {"name": name, "arguments": args})
    dt = time.time() - t
    worst = max(worst, dt)
    text = r["result"]["content"][0]["text"] if "result" in r else json.dumps(r)
    print("%6.2f s  %7d chars  %s%s" % (dt, len(text), label, "  [ERROR]" if r.get("result", {}).get("isError") else ""))
p.stdin.close()
p.wait()
print("slowest call: %.2f s" % worst)
sys.exit(1 if worst > 10 else 0)
