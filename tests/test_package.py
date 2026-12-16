# -*- coding: utf-8 -*-
"""What must never reach GitHub or break a release: no bot token / private bot name anywhere,
the seal matches the files, every module compiles, the versions agree."""
import ast, hashlib, json, os, re, subprocess, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
PD = os.path.join(ROOT, "src", "usr", "lib", "enigma2", "python", "Plugins", "Extensions", "SaadQuranHub")
ok = fail = 0
def check(c, m):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL:", m)
TOKEN = re.compile(rb"\d{8,10}:AA[A-Za-z0-9_-]{30,}")
hits = []
for dp, dn, fn in os.walk(ROOT):
    if ".git" in dp.split(os.sep): continue
    for f in fn:
        p = os.path.join(dp, f)
        if f == "bot.conf": hits.append(p); continue
        try: b = open(p, "rb").read()
        except Exception: continue
        if TOKEN.search(b): hits.append(p)
check(not hits, "no bot token / bot.conf in the repository: %r" % hits[:3])
for f in sorted(os.listdir(PD)):
    if f.endswith(".py"):
        try: ast.parse(open(os.path.join(PD, f), encoding="utf-8").read())
        except SyntaxError as e: check(False, "%s: %s" % (f, e))
        else: check(True, f)
seal = json.load(open(os.path.join(PD, "seal.json")))["files"]
bad = [r for r, h in seal.items() if not os.path.exists(os.path.join(PD, r)) or hashlib.sha256(open(os.path.join(PD, r), "rb").read()).hexdigest() != h]
check(len(seal) > 300 and not bad, "seal.json matches the Quran data (%d files) %r" % (len(seal), bad[:3]))
check("qdata/quran.json.gz" in seal, "the Quran text is sealed")
ver = re.search(r'^VERSION = "([^"]+)"', open(os.path.join(PD, "version.py"), encoding="utf-8").read(), re.M).group(1)
check("from .version import VERSION as PLUGIN_VERSION" in open(os.path.join(PD, "plugin.py"), encoding="utf-8").read(),
      "plugin.py takes its version from version.py")
ctl = re.search(r"^Version: (.+)$", open(os.path.join(ROOT, "src", "CONTROL", "control")).read(), re.M).group(1)
check(ver == ctl, "version.py %s = control %s (run tools/build_ipk.sh)" % (ver, ctl))
for name in ("version.json", "beta.json"):
    p = os.path.join(ROOT, name)
    if not os.path.exists(p): continue
    j = json.load(open(p))
    f = os.path.join(ROOT, j["ipk"].split("/main/", 1)[1])
    check(os.path.exists(f) and hashlib.sha256(open(f, "rb").read()).hexdigest() == j["sha256"], "%s points to an ipk with the right SHA-256" % name)
idx = json.load(open(os.path.join(ROOT, "timings", "index.json")))["keys"]
check(all(os.path.exists(os.path.join(ROOT, "timings", k[:2], k + ".json")) for k in idx), "every timing of the index exists")

# no new background mixin may reuse a name another part of the background already uses
# (3.2: "stall" was both the stall watch and the radio stall counter -> AttributeError every minute)
import collections
tree = ast.parse(open(os.path.join(PD, "plugin.py"), encoding="utf-8").read())
defs = collections.defaultdict(set)
for c in [n for n in tree.body if isinstance(n, ast.ClassDef)]:
    for n in ast.walk(c):
        if isinstance(n, ast.FunctionDef) and n in c.body:
            defs[n.name].add(c.name)
        if isinstance(n, ast.Assign):
            for tg in n.targets:
                for x in ast.walk(tg):
                    if isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name) and x.value.id == "self":
                        defs[x.attr].add(c.name)
                    if isinstance(x, ast.Name) and n in c.body:
                        defs[x.id].add(c.name)
bases = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Background"][0].bases
mix = set(b.id for b in bases if isinstance(b, ast.Name)) | {"Background"}
new = set(n for n in mix if n.startswith("Hub") and int(n[3:5]) >= 31)
clash = sorted(name for name, cls in defs.items() if name not in ("cfg", "diag_rows") and len(cls & mix) > 1 and cls & new)
check(not clash, "background names used twice: %r" % clash)

# the Saad Core link belongs to the owner's private edition only (decided 2026-12-16)
pub = [f for f in os.listdir(PD) if f.endswith(".py") and ("SaadCore" in open(os.path.join(PD, f), encoding="utf-8").read()
                                                          or f == "coreglue.py")]
check(not pub, "the public edition has no Saad Core link: %r" % pub)
print("package tests: %d OK, %d FAIL" % (ok, fail))
sys.exit(1 if fail else 0)
