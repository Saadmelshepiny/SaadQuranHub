# -*- coding: utf-8 -*-
"""3.2: the stall watch, the seal, the safe mode, feature switches, weekly numbers, the self-test,
sync confirmation and the shared timing library, the beta channel."""
import os
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "boot.py")).read())
import time, json, tempfile, shutil, threading
from Plugins.Extensions.SaadQuranHub import data, guard, syncpro, diag, quiz
from stubs import Session, eTimer
ok = fail = 0
def check(c, m):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL:", m)
def pump(t=0.5):
    t0 = time.time()
    while time.time() - t0 < t:
        for tm in list(eTimer.all):
            if tm.running: tm.fire()
        time.sleep(0.02)
BG = P.BG
BG.cfg = data.load_settings("/nonexistent"); BG.save = lambda *a, **k: None
BG.attach = lambda s: None
BG.runner = P.Runner(); BG.boot = time.time() - 600
sess = Session()
tmpd = tempfile.mkdtemp()
data.home_dir = lambda sub="": (os.makedirs(os.path.join(tmpd, sub), exist_ok=True) or os.path.join(tmpd, sub))
notes = []
BG.tg_notify = lambda t: notes.append(t)
P.popup = lambda *a, **k: None

# ---- the stall watch
logs = []
sw = guard.StallWatch(logs.append)
sw.beat(); sw.step(time.monotonic())
check(sw.cur is None and not sw.events, "no stall while the beat is fresh")
def busy_here():
    sw.t = time.monotonic() - 1.5            # the GUI thread has been busy for 1.5 s
    sw.step(time.monotonic())
busy_here()
check(sw.cur is not None, "late beat noticed")
time.sleep(0.3); sw.beat(); sw.step(time.monotonic())
check(len(sw.events) == 1 and 1.4 < sw.events[0][1] < 2.5, "stall recorded with its length %r" % (sw.events,))
check("test_32.py" in sw.events[0][4] or "busy_here" in sw.events[0][4], "the stack says where: %s" % sw.events[0][4][:80])
check(len(sw.take_new()) == 1 and not sw.take_new(), "new events are handed over once")
sw.on = False; sw.t = time.monotonic() - 5; sw.step(time.monotonic())
check(sw.cur is None, "switched off: nothing recorded")
sw.on = True; sw.t = time.monotonic() - 500; sw.step(time.monotonic()); sw.beat(); sw.step(time.monotonic())
check(len(sw.events) == 1, "a sleep of the receiver is not a stall")
# real threads: block the "GUI" for a second
sw2 = guard.StallWatch(logs.append); sw2.start()
t_end = time.time() + 2.6
while time.time() < t_end:
    if 0.6 < t_end - time.time() < 1.9:
        time.sleep(1.2)                       # the stall
    sw2.beat(); time.sleep(0.05)
check(len(sw2.events) == 1 and sw2.events[0][1] > 0.9, "real stall caught by the watcher thread %r" % ([e[1] for e in sw2.events],))
check(u"توقفات الشاشة" in sw2.text(), "stall text")

# ---- the seal
n, bad, missing, state = guard.seal_verify(PLUGDIR)
check(state == "ok" and n > 300 and not bad, "the package matches its seal (%d files, %s)" % (n, bad[:2]))
cp = tempfile.mkdtemp()
for d in ("qdata",):
    shutil.copytree(os.path.join(PLUGDIR, d), os.path.join(cp, d))
shutil.copy(os.path.join(PLUGDIR, "seal.json"), cp)
n2, bad2, miss2, st2 = guard.seal_verify(cp)
check(st2 == "ok" and miss2 and not bad2, "missing files (lite / packs) are not corruption")
with open(os.path.join(cp, "qdata", "quran.json.gz"), "r+b") as f:
    f.seek(1000); b = f.read(1); f.seek(1000); f.write(bytes([b[0] ^ 1]))
n2, bad2, miss2, st2 = guard.seal_verify(cp)
check(st2 == "bad" and bad2 == ["qdata/quran.json.gz"], "one changed bit of the Quran text is found %r" % (bad2,))
os.remove(os.path.join(cp, "seal.json"))
check(guard.seal_verify(cp)[3] == "noseal", "no seal file")
keep = guard.seal_verify
guard.seal_verify = lambda *a: (5, ["qdata/quran.json.gz"], [], "bad")
notes[:] = []
BG.seal_check(); pump(0.6)
check(notes and u"المصحف" in notes[0], "a broken seal alerts on Telegram")
guard.seal_verify = keep

# ---- features and the safe mode
cfg = BG.cfg
check(guard.feat(cfg, "live_verse") and guard.feat(cfg, "auto_sync"), "features on by default")
now = time.time()
check(not guard.note_own_crash(cfg, now - 100) and not cfg.get("safe_mode"), "one crash: no safe mode")
check(guard.note_own_crash(cfg, now) and cfg["safe_mode"], "two crashes in a day: safe mode")
check(not guard.feat(cfg, "live_verse") and not guard.feat(cfg, "auto_sync") and guard.feat(cfg, "mem_guard"),
      "safe mode turns the heavy features off, keeps the guards")
check([r for r in guard.feat_rows(cfg) if r[0] == "live_verse"][0][3], "menu shows 'off by safe mode'")
guard.safe_off(cfg)
check(guard.feat(cfg, "live_verse") and not guard.note_own_crash(cfg, now - 50), "safe mode off; old crashes do not bring it back")
cfg["our_crashes"] = [now - 90000]
check(not guard.note_own_crash(cfg, now + 5), "crashes a day apart do not count together")
cfg["auto_sync"] = False
check(not guard.feat(cfg, "auto_sync"), "a feature switch")
cfg.pop("auto_sync"); cfg["our_crashes"] = []; cfg["safe_mode"] = False

# crash log of ours -> counted, the second one starts the safe mode with a message
cd = tempfile.mkdtemp(); BG.CRASH_DIRS = (cd,)
cfg["crash_seen"] = time.time() - 50; cfg["safe_off_at"] = 0
body = "x\nTraceback (most recent call last):\n  File \"/usr/lib/enigma2/python/Plugins/Extensions/SaadQuranHub/plugin.py\", line 5\nKeyError: 'a'\n"
open(os.path.join(cd, "enigma2_crash_1.log"), "w").write(body)
notes[:] = []
BG.crash_check(); pump(0.6)
check(not cfg.get("safe_mode") and cfg["stats"]["now"]["our_crashes"] == 1, "first own crash counted")
time.sleep(1.1)
open(os.path.join(cd, "enigma2_crash_2.log"), "w").write(body)
BG.crash_check(); pump(0.6)
check(cfg.get("safe_mode") and any(u"الوضع الآمن" in n_ for n_ in notes), "second own crash: safe mode + message")
class Bot(object):
    error = None; sent = 3
    def __init__(self): self.out = []
    def send(self, chat, text, kb=None, reply_kb=None, done=None): self.out.append(text)
    def send_document(self, chat, path, caption=u"", done=None): self.out.append(("doc", path, caption))
bot = Bot(); BG.bot = bot
cfg["tg_owners"] = [{"id": 111, "name": u"سعد"}]
BG.tg_handle({"message": {"chat": {"id": 111, "type": "private"}, "text": u"/safe off"}})
check(not cfg.get("safe_mode") and u"متوقف" in bot.out[-1], "/safe off")

# ---- the numbers of the week
guard.bump(cfg, "stalls", 1, peak=2.5); guard.bump(cfg, "stalls", 1, peak=1.2)
txt = guard.weekly_text(cfg, "3.2")
check(u"توقفات الشاشة بسبب البلاجين: 2" in txt and u"2.5" in txt and u"🔴" in txt, "weekly text\n" + txt)
cfg["stats"]["week"] = "1999-01"
guard.bump(cfg, "plays", 3)
check(cfg["stats"]["prev"].get("stalls") == 2 and cfg["stats"]["now"] == {"plays": 3}, "a new week starts clean and keeps the last")
check(u"ممتاز" in guard.weekly_text(cfg), "a clean week")
BG.tg_handle({"message": {"chat": {"id": 111, "type": "private"}, "text": u"/report"}})
check(u"تقرير الأسبوع" in bot.out[-1], "/report")

# ---- tick32: counters, stall watch started on the GUI thread
P._ERRCOUNT[0] = 0; P._PLAYCOUNT[0] = 0
BG._t32 = None; BG.stallw = None
BG.stall = 0          # the live-radio stall counter of the player has the old name: no clash
BG.tick32(time.time())
check(BG.stallw is not None and BG.stall_timer.running, "the stall watch starts")
P.note_error("Traceback boom"); P._PLAYCOUNT[0] += 2; syncpro.AUTO.made = 1
BG.stallw.new.append((time.time(), 1.5, True, "plugin.py:1 f", "x"))
BG.stallw.new.append((time.time(), 3.5, False, "enigma", "x"))
before = dict(cfg["stats"]["now"])
BG.tick32(time.time())
st = cfg["stats"]["now"]
check(st.get("errors") == 1 and st.get("plays") == before.get("plays", 0) + 2 and st.get("synced") == 1 and st.get("stalls") == 1,
      "the week's counters %r" % (st,))
cfg["stall_watch"] = False; BG.tick32(time.time())
check(BG.stallw.on is False, "stall watch switch")
cfg.pop("stall_watch")

# ---- the self-test
rows = diag.check_deep()
by = dict((r[1], r) for r in rows)
check(by[u"ختم بيانات المصحف"][0] is True, "self-test: seal %r" % (by[u"ختم بيانات المصحف"],))
check(by[u"نص المصحف"][0] is True and u"6236" in by[u"نص المصحف"][2], "self-test: 6236 ayat")
check(by[u"المسابقة"][0] is True, "self-test: quiz")
check(any(u"سرعة رسم" in k for k in by), "self-test: drawing speed")
import shutil as _sh
if _sh.which("ffmpeg"):
    syncpro.FFMPEG_PATHS = (_sh.which("ffmpeg"),)
    rows = diag.check_deep(); by = dict((r[1], r) for r in rows)
    check(by[u"التزامن التلقائي (ffmpeg)"][0] is True, "self-test: ffmpeg hears the pause %r" % (by[u"التزامن التلقائي (ffmpeg)"],))
    real_run = syncpro._run
    syncpro._run = lambda cmd, t, want_stdout=False: ((b"", u"No such filter: 'silencedetect'") if any("silencedetect" in c for c in cmd) else real_run(cmd, t, want_stdout))
    rows = diag.check_deep(); by = dict((r[1], r) for r in rows)
    r_ = by[u"التزامن التلقائي (ffmpeg)"]
    check(r_[0] is True and u"داخل البلاجين" in r_[2], "self-test: ffmpeg without silencedetect still hears the pause %r" % (r_,))
    syncpro._run = real_run
BG.diag_enigma_checks = lambda: [(True, u"enigma", u"ok", u"")]
prow = BG.diag_plugin_checks()
pby = dict((r[1], r) for r in prow)
check(pby[u"شاشات المظاهر الخمسة"][0] is True, "self-test: every skin, with and without buttons %r" % (pby[u"شاشات المظاهر الخمسة"],))
check(u"بوت تليجرام" in pby and u"الوضع الآمن" in pby and u"الكتابة على القرص" in pby, "self-test: plugin rows")
diag.SITES = diag.SITES[:1]; diag.check_internet = lambda: []; diag.check_site = lambda *a: (True, a[0], u"ok", u"")
diag.check_reader = lambda: []
got = []
BG.self_test(got.append)
t0 = time.time()
while not got and time.time() - t0 < 60: pump(0.3)
check(got and got[0][0].startswith(u"🧪 الفحص الذاتي") and all(len(x) <= 4000 for x in got[0]), "self-test report for Telegram")
print(got[0][0][:700] if got else "no report")
scr = P.QHDiag(sess)
check(True, "the self-test screen builds")

# ---- sync: confirm / wrong / export / library
url = "http://server8.mp3quran.net/afs/112.mp3"
tl = [(1, 4000, 8000), (2, 8000, 11000), (3, 11000, 15000), (4, 15000, 20000)]
syncpro.put(url, 112, 20.0, tl, "silence", 0.9)
check(not syncpro.export_all(), "an unconfirmed automatic sync is not shared")
check(syncpro.confirm(url) and list(syncpro.export_all()) == [syncpro.key_of(url)], "confirmed -> exported")
BG.tg_handle({"message": {"chat": {"id": 111, "type": "private"}, "text": u"/timings"}})
doc = bot.out[-1]
check(doc[0] == "doc" and json.load(open(doc[1]))["timings"][syncpro.key_of(url)]["n"] == 112, "/timings sends the file")
syncpro.mark_bad(url, 112)
v = syncpro.get(url)
check(v["src"] == "bad" and not syncpro.usable(v, 112, 20.0) and not syncpro.export_all(), "marked wrong: unused, not shared")
check(not syncpro.AUTO.want(url, url, 112, 20.0, use_ffmpeg=True), "and never made again by itself")
check(syncpro.valid({"n": 112, "dur": 20.0, "t": tl}, 4) and not syncpro.valid({"n": 112, "dur": 20.0, "t": tl[:3]}, 4)
      and not syncpro.valid({"n": 112, "dur": 20.0, "t": [(1, 5, 4)]}) and not syncpro.valid({"n": 300, "dur": 2, "t": tl}), "validation of outside timings")
u2 = "http://server8.mp3quran.net/afs/113.mp3"; k2 = syncpro.key_of(u2)
tl5 = [(a, (a - 1) * 4000 + 3000, a * 4000 + 3000) for a in range(1, 6)]
calls = []
def fetch(u):
    calls.append(u)
    if u.endswith("index.json"): return json.dumps({"keys": [k2]})
    if u.endswith("%s/%s.json" % (k2[:2], k2)): return json.dumps({"n": 113, "dur": 23.0, "t": tl5, "src": "tap", "q": 1})
    raise IOError("404")
syncpro._LIB["keys"] = None
syncpro.surah_weights = lambda n: ([10] * 5, 4)
check(syncpro.AUTO.want(u2, u2, 113, 23.0, use_ffmpeg=False, fetch=fetch), "library asked")
while syncpro.AUTO.busy(): time.sleep(0.05)
v = syncpro.get(u2)
check(v and v["src"] == "lib" and len(v["t"]) == 5 and syncpro.AUTO.made == 1, "timing from the shared library stored")
n_calls = len(calls)
u3 = "http://server8.mp3quran.net/afs/114.mp3"
syncpro.AUTO.want(u3, u3, 114, 30.0, use_ffmpeg=False, fetch=fetch)
while syncpro.AUTO.busy(): time.sleep(0.05)
check(len(calls) == n_calls and syncpro.get(u3) is None, "a file not in the index costs no request")

# ---- the beta channel
cfg["beta_channel"] = True
P.private_edition = lambda: False
texts = {"version.json": json.dumps({"version": "9.0", "ipk": "s"}), "beta.json": json.dumps({"version": "9.1", "ipk": "b", "notes": u"n"})}
data.http_text = lambda u, t=15: texts[u.rsplit("/", 1)[1]]
BG.gh_check(); pump(0.6)
check(cfg["gh_latest"]["version"] == "9.1" and cfg["gh_latest"]["ipk"] == "b", "beta channel takes the newer beta")
cfg["beta_channel"] = False
BG.gh_check(); pump(0.6)
check(cfg["gh_latest"]["version"] == "9.0", "stable channel ignores the beta")
cfg["beta_channel"] = True; texts["beta.json"] = json.dumps({"version": "8.0", "ipk": "b"})
BG.gh_check(); pump(0.6)
check(cfg["gh_latest"]["version"] == "9.0", "an older beta is ignored")
print("3.2 tests: %d OK, %d FAIL" % (ok, fail))
sys.stdout.flush(); sys.stderr.flush(); os._exit(0 if not fail else 1)
