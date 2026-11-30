# -*- coding: utf-8 -*-
"""3.2: what keeps the plugin trustworthy.

  * StallWatch  - finds every moment the screen stops: a heartbeat on the GUI thread, a watcher thread
                  that notes which line was running when the heartbeat is late (no guessing any more);
  * the seal    - SHA-256 of every Quran data file made when the package is built, checked on the
                  receiver: one changed byte of the Quran text is found at once;
  * features    - a switch for each big feature, and the safe mode that turns the heavy ones off after
                  the plugin crashed the receiver twice;
  * stats       - counters of the week (crashes, stalls, errors...) for the weekly report.
"""
import hashlib
import json
import os
import sys
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
SEAL_FILE = os.path.join(HERE, "seal.json")
SEALED_DIRS = ("qdata", "qtext", "fonts")

# key, label, on by default, turned off by the safe mode
FEATURES = (
    ("live_verse", u"عرض الآية الجارية على الشاشة الرئيسية", True, True),
    ("player_wave", u"موجة الصوت في المشغّل الكبير", True, True),
    ("auto_sync", u"التزامن التلقائي للآيات (ffmpeg)", True, True),
    ("lib_timings", u"تنزيل توقيتات الآيات من المكتبة المشتركة", True, True),
    ("daily_quiz", u"السؤال اليومي على تليجرام", True, False),
    ("mushaf_pre", u"تجهيز صفحات المصحف أثناء الاستعداد", True, True),
    ("mem_guard", u"حارس الذاكرة", True, False),
    ("stall_watch", u"كاشف التهنيج", True, False),
    ("blackbox", u"الصندوق الأسود (تقارير الانهيار)", True, False),
    ("weekly_report", u"التقرير الأسبوعي على تليجرام", True, False),
)
_FEAT = dict((k, (lab, d, s)) for k, lab, d, s in FEATURES)


def feat(cfg, key):
    """Is this feature on?  (its switch, and not turned off by the safe mode)"""
    lab, default, safe_off = _FEAT.get(key, (u"", True, False))
    if safe_off and cfg.get("safe_mode"):
        return False
    return bool(cfg.get(key, default))


def feat_rows(cfg):
    return [(k, lab, bool(cfg.get(k, d)), bool(s and cfg.get("safe_mode"))) for k, lab, d, s in FEATURES]


# ------------------------------------------------------------------ safe mode
def note_own_crash(cfg, when):
    """A crash of the receiver whose log names the plugin.  -> True when the safe mode just went on."""
    lst = [t for t in (cfg.get("our_crashes") or []) if when - t < 86400] + [when]
    cfg["our_crashes"] = lst[-10:]
    if len(lst) >= 2 and not cfg.get("safe_mode") and when > float(cfg.get("safe_off_at", 0) or 0):
        cfg["safe_mode"] = True
        cfg["safe_since"] = int(when)
        return True
    return False


def safe_off(cfg):
    cfg["safe_mode"] = False
    cfg["safe_off_at"] = int(time.time())
    cfg["our_crashes"] = []


# ------------------------------------------------------------------ stalls
class StallWatch(object):
    """beat() is called by a timer of the GUI thread 4 times a second.  The watcher thread sees a
    late beat, takes the stack of the GUI thread (which line is busy) and, when the beat comes back,
    records how long the screen stood still."""
    LIMIT = 0.7
    KEEP = 40

    def __init__(self, log=None):
        self.main = threading.current_thread().ident
        self.t = time.monotonic()
        self.on = True
        self.cur = None
        self.events = []                 # (wall time, seconds, ours, where, stack)
        self.count = 0
        self.longest = 0.0
        self.log = log
        self.thread = None
        self.new = []                    # events not yet counted by the plugin

    def beat(self):
        self.t = time.monotonic()

    def start(self):
        if self.thread is None or not self.thread.is_alive():
            self.thread = threading.Thread(target=self._loop)
            self.thread.daemon = True
            self.thread.start()

    def _stack(self):
        fr = sys._current_frames().get(self.main)
        if fr is None:
            return []
        return traceback.extract_stack(fr)[-10:]

    def _loop(self):
        while True:
            time.sleep(0.25)
            try:
                self.step(time.monotonic())
            except Exception:
                pass

    def step(self, now):
        if not self.on:
            self.cur = None
            self.t = now
            return
        late = now - self.t
        if self.cur is None:
            if late > self.LIMIT:
                self.cur = {"m": self.t, "wall": time.time() - late, "stack": self._stack()}
        elif late < 0.4:
            dur = self.t - self.cur["m"]
            cur, self.cur = self.cur, None
            if 0 < dur < 300:              # longer: the receiver slept / was suspended, not a stall
                self._record(cur, dur)

    def _record(self, cur, dur):
        st = cur["stack"]
        ours = [f for f in st if "SaadQuranHub" in (f[0] or "")]
        top = ours[-1] if ours else (st[-1] if st else None)
        where = u"%s:%s %s" % (os.path.basename(top[0]), top[1], top[2]) if top else u"?"
        chain = u" < ".join(u"%s:%s %s" % (os.path.basename(f[0]), f[1], f[2]) for f in reversed(st[-6:]))
        ev = (cur["wall"], round(dur, 2), bool(ours), where, chain)
        self.events.append(ev)
        del self.events[:-self.KEEP]
        self.new.append(ev)
        self.count += 1
        self.longest = max(self.longest, dur)
        if self.log and (ours or dur >= 2.0):
            try:
                self.log(u"STALL %.1fs %s at %s  [%s]" % (dur, u"(plugin)" if ours else u"(receiver)", where, chain))
            except Exception:
                pass

    def take_new(self):
        n, self.new = self.new, []
        return n

    def text(self, k=8):
        if not self.events:
            return u"لم تتوقف الشاشة منذ تشغيل الجهاز ✅"
        out = [u"توقفات الشاشة منذ تشغيل الجهاز: %d (أطولها %.1f ث)" % (self.count, self.longest)]
        for wall, dur, ours, where, _c in self.events[-k:]:
            out.append(u"• %s  %.1f ث  %s  %s" % (time.strftime("%H:%M:%S", time.localtime(wall)), dur,
                                                 u"البلاجين" if ours else u"الجهاز", where))
        return u"\n".join(out)


# ------------------------------------------------------------------ the seal of the Quran data
def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(1 << 16)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def seal_make(base=HERE):
    """(build time) {"files": {relative path: sha256}} of the Quran data, the letter pictures, the fonts."""
    files = {}
    for d in SEALED_DIRS:
        root = os.path.join(base, d)
        for dp, _dn, fn in os.walk(root):
            for f in sorted(fn):
                if f.endswith((".pyc", ".tmp")):
                    continue
                p = os.path.join(dp, f)
                files[os.path.relpath(p, base).replace(os.sep, "/")] = _sha(p)
    return {"made": time.strftime("%Y-%m-%d"), "files": files}


def seal_verify(base=HERE, seal_file=None):
    """-> (checked, [changed files], [missing files], state)  state: "ok" | "bad" | "noseal".
    Missing files are normal on the lite package (tafsirs / big letters come as packs)."""
    try:
        with open(seal_file or os.path.join(base, "seal.json")) as f:
            seal = json.load(f)["files"]
    except Exception:
        return 0, [], [], "noseal"
    bad, missing, n = [], [], 0
    for rel, sha in sorted(seal.items()):
        p = os.path.join(base, rel)
        if not os.path.exists(p):
            missing.append(rel)
            continue
        n += 1
        try:
            if _sha(p) != sha:
                bad.append(rel)
        except Exception:
            bad.append(rel)
        time.sleep(0.001)
    return n, bad, missing, ("bad" if bad else "ok")


# ------------------------------------------------------------------ the numbers of the week
def _week():
    import datetime
    y, w, _d = datetime.date.today().isocalendar()[:3]
    return u"%d-%02d" % (y, w)


def bump(cfg, key, n=1, peak=None):
    st = cfg.setdefault("stats", {})
    wk = _week()
    if st.get("week") != wk:
        if st.get("now"):
            st["prev"] = st["now"]
        st["week"], st["now"] = wk, {}
    now = st.setdefault("now", {})
    now[key] = now.get(key, 0) + n
    if peak is not None:
        now[key + "_max"] = max(now.get(key + "_max", 0), peak)


ROWS = (("crashes", u"انهيارات واجهة الجهاز"), ("our_crashes", u"منها بسبب البلاجين"), ("stalls", u"توقفات الشاشة بسبب البلاجين"),
        ("errors", u"أخطاء مسجّلة"), ("mem_low", u"مرات انخفاض الذاكرة"), ("synced", u"تلاوات ضُبط تزامنها"),
        ("quiz", u"إجابات في المسابقة"), ("plays", u"تلاوات شُغّلت"))


def weekly_text(cfg, version=u""):
    st = cfg.get("stats") or {}
    now, prev = st.get("now") or {}, st.get("prev") or {}
    out = [u"📊 تقرير الأسبوع - Saad Quran Hub %s" % version]
    bad = now.get("our_crashes", 0) + now.get("stalls", 0)
    out.append(u"الحالة: %s" % (u"ممتاز ✅" if bad == 0 and not now.get("crashes") else
                                (u"جيد 🟡" if now.get("our_crashes", 0) == 0 else u"يحتاج مراجعة 🔴")))
    for k, lab in ROWS:
        v, p = now.get(k, 0), prev.get(k)
        line = u"• %s: %d" % (lab, v)
        if p is not None and p != v:
            line += u"  (الأسبوع الماضي %d %s)" % (p, u"⬇" if v < p else u"⬆")
        out.append(line)
    if now.get("stalls_max"):
        out.append(u"• أطول توقف: %.1f ثانية" % now["stalls_max"])
    if cfg.get("safe_mode"):
        out.append(u"⚠️ الوضع الآمن يعمل")
    return u"\n".join(out)
