import os
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "boot.py")).read())
from Plugins.Extensions.SaadQuranHub import quiz, extras, studio, data
ok = fail = 0
def check(c, m):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL:", m)
seen = {}
for lv in (1, 2, 3):
    for i in range(120):
        q = quiz.make(lv, seed=lv * 1000 + i)
        check(q is not None, "question %d/%d" % (lv, i))
        if not q: continue
        seen[q["kind"]] = seen.get(q["kind"], 0) + 1
        check(len(set(q["opts"])) == len(q["opts"]) and 2 <= len(q["opts"]) <= 4, "distinct options %r" % (q["opts"],))
        check(0 <= q["ok"] < len(q["opts"]), "ok index")
        t, o, w = quiz.for_poll(q)
        check(len(t) <= 300 and all(1 <= len(x) <= 100 for x in o) and len(w) <= 200, "poll limits")
print(seen)
# truth checks
for i in range(60):
    q = quiz.make(2, kind="surah", seed=i)
    n, a = q["ref"]
    check(q["opts"][q["ok"]] == u"سورة " + data.surah_name(n), "surah answer")
    vs = dict(extras.local_verses(n))
    check(quiz.plain(vs[a]).startswith(q["ayah"].replace(u" ...", u"")[:30]), "ayah from that surah")
    q = quiz.make(3, kind="complete", seed=i)
    n, a = q["ref"]; full = quiz.plain(dict(extras.local_verses(n))[a])
    check((q["ayah"][:-4] + u" " + q["opts"][q["ok"]].replace(u" ...", u"")) in full, "complete answer is the real ending")
    q = quiz.make(1, kind="count", seed=i); n = q["ref"][0]
    check(q["opts"][q["ok"]] == u"%s آية" % quiz.ar(studio.ayah_counts()[n - 1]), "count")
    q = quiz.make(2, kind="next", seed=i)
    if q:
        n, a = q["ref"]; nx = quiz.plain(dict(extras.local_verses(n))[a])
        check(nx.startswith(q["opts"][q["ok"]].replace(u" ...", u"")), "next ayah")
cfg = {}
quiz.score(cfg, u"سعد", True, 2); quiz.score(cfg, u"سعد", False, 2); quiz.score(cfg, u"أحمد", True, 1)
r = quiz.top(cfg["quiz"]["weekly"])
check(r[0][0] == u"سعد" and r[0][1] == 2 and r[0][2] == 2 and r[1][1] == 1, "scores %r" % (r,))
print(quiz.board_text(cfg))
q = quiz.make(1, seed=5); print(q["q"], q.get("ayah"), q["opts"], q["ok"])
print("quiz tests: %d OK, %d FAIL" % (ok, fail))
