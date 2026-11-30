import os
import sys, random
sys.path.insert(0, os.path.join(os.environ.get("SQH_EXT") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "usr", "lib", "enigma2", "python", "Plugins", "Extensions"), "SaadQuranHub"))
import syncpro as S
random.seed(4)
ok = fail = 0
def check(c, m):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL:", m)
for trial in range(40):
    N = random.choice([7, 20, 40, 110, 200])
    w = [random.randint(20, 300) for _ in range(N)]
    lead = 40
    speed = random.uniform(0.08, 0.12)
    t = lead * speed + random.uniform(0, 2)
    sils = [(t - 0.8, t)]
    truth = []
    for a in range(N):
        d = w[a] * speed * random.uniform(0.75, 1.3)
        s = t
        # waqf pauses inside long ayat
        if w[a] > 150 and random.random() < 0.7:
            m = s + d * random.uniform(0.3, 0.7); sils.append((m, m + random.uniform(0.35, 0.7)))
        t = s + d
        truth.append(s)
        pl = random.uniform(0.6, 1.5)
        sils.append((t, t + pl)); t += pl
    dur = t
    sils.sort()
    timing, q = S.align(N, w, dur, sils, lead)
    if not timing:
        check(False, "no timing N=%d" % N); continue
    errs = [abs(timing[a][1] / 1000.0 - truth[a]) for a in range(N)]
    good = sum(1 for e in errs if e < 1.6) / float(N)
    check(good >= 0.85, "N=%d correct=%.2f q=%.2f" % (N, good, q))
# quality must be low for random silences
w = [100] * 30
sils = [(i * 7.3 + 3, i * 7.3 + 3.5) for i in range(29)]
tm, q = S.align(30, w, 400.0, sils, 30)
check(q < 0.55 or tm is None, "random pauses rejected q=%.2f" % q)
d, s = S.parse_silences("Duration: 00:02:05.50, start\n[silencedetect @ 0x1] silence_start: 1.2\n[silencedetect @ 0x1] silence_end: 2.0 | silence_duration: 0.8\n[silencedetect] silence_start: 120.5\n")
check(abs(d - 125.5) < 0.01 and s == [(1.2, 2.0), (120.5, 125.5)], "parse %r %r" % (d, s))
tp = S.Tapper(1, 7, [(a, 10) for a in range(1, 8)])
for p in (0.5, 0.6, 4, 9): tp.tap(p)
tm = tp.timing(40.0)
check(len(tm) == 7 and tm[0][1] == 500 and tm[2][1] == 9000 and tm[-1][2] == 40000, "tapper %r" % (tm,))
print("align tests: %d OK, %d FAIL" % (ok, fail))
