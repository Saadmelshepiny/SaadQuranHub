#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Add the timings a user exported with /timings to the shared library (timings/).
   python3 tools/add_timings.py saadquranhub_timings.json [...]
Every record is checked: surah number, one entry per ayah in order, times rising, inside the file."""
import importlib.util, json, os, re, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PD = os.path.join(ROOT, "src", "usr", "lib", "enigma2", "python", "Plugins", "Extensions", "SaadQuranHub")
COUNTS = None


def counts():
    """Number of ayat of each surah, from the Quran text of the package."""
    global COUNTS
    if COUNTS is None:
        import gzip
        q = json.loads(gzip.open(os.path.join(PD, "qdata", "quran.json.gz")).read().decode("utf-8"))
        COUNTS = [len(q[str(n)]) if isinstance(q, dict) else len(q[n - 1]) for n in range(1, 115)]
    return COUNTS


def valid(v):
    try:
        t = v["t"]
        n = int(v["n"])
        if not (1 <= n <= 114) or float(v["dur"]) <= 0 or not t:
            return "bad header"
        c = counts()
        if c and len(c) == 114 and len(t) != c[n - 1]:
            return "surah %d has %d ayat, the timing has %d" % (n, c[n - 1], len(t))
        last = -1
        for i, (a, s, e) in enumerate(t):
            if int(a) != i + 1 or s < last or e <= s:
                return "times out of order at ayah %d" % (i + 1)
            last = s
        if t[-1][2] > float(v["dur"]) * 1000 * 1.02 + 2000:
            return "runs past the end of the file"
        return None
    except Exception as e:
        return "unreadable: %r" % (e,)


def main(files):
    lib = os.path.join(ROOT, "timings")
    idx_path = os.path.join(lib, "index.json")
    keys = set(json.load(open(idx_path)).get("keys") or [])
    added = skipped = 0
    for f in files:
        recs = json.load(open(f, encoding="utf-8")).get("timings") or {}
        for k, v in sorted(recs.items()):
            if not re.match(r"^[0-9a-f]{32}$", k):
                print("skip %s: bad key" % k); skipped += 1; continue
            why = valid(v)
            if why:
                print("skip %s (surah %s): %s" % (k, v.get("n"), why)); skipped += 1; continue
            d = os.path.join(lib, k[:2])
            os.makedirs(d, exist_ok=True)
            out = {"n": int(v["n"]), "dur": float(v["dur"]), "t": [[int(a), int(s), int(e)] for a, s, e in v["t"]],
                   "src": v.get("src", "tap"), "q": v.get("q", 1.0), "u": v.get("u", "")}
            json.dump(out, open(os.path.join(d, k + ".json"), "w"))
            keys.add(k); added += 1
    json.dump({"keys": sorted(keys)}, open(idx_path, "w"))
    print("added %d, skipped %d, library now has %d timings" % (added, skipped, len(keys)))


if __name__ == "__main__":
    main(sys.argv[1:])
