# -*- coding: utf-8 -*-
import os
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "boot.py")).read())
import time, json, tempfile, xml.etree.ElementTree as ET
from Plugins.Extensions.SaadQuranHub import data, quiz, syncpro, studio, tgbot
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
sess = Session()
BG.attach = lambda s: None

class Bot(object):
    def __init__(self): self.out = []; self.polls = 0
    def send(self, chat, text, kb=None, reply_kb=None, done=None): self.out.append(("send", chat, text, kb))
    def send_quiz(self, chat, q, opts, ok_, why=u"", done=None):
        self.polls += 1; pid = "p%d" % self.polls
        self.out.append(("quiz", chat, q, opts, ok_, why))
        if done: done({"poll": {"id": pid}}, None)
    def answer(self, cid, text=u""): self.out.append(("answer", text))
    def edit(self, chat, mid, text, kb=None): self.out.append(("edit", chat, text, kb))
bot = Bot(); BG.bot = bot
BG.cfg["tg_owners"] = [{"id": 111, "name": u"سعد"}]

# ---- telegram quiz in private chat
BG.tg_handle({"message": {"chat": {"id": 111, "type": "private"}, "text": u"/quiz 2"}})
q = [x for x in bot.out if x[0] == "quiz"][-1]
check(q[1] == 111 and 2 <= len(q[3]) <= 4 and 0 <= q[4] < len(q[3]), "quiz poll sent %r" % (q[3],))
check(BG.cfg["quiz_polls"]["p1"][0] == q[4] and BG.cfg["quiz_polls"]["p1"][1] == 2, "poll remembered")
BG.tg_handle({"poll_answer": {"poll_id": "p1", "user": {"id": 5, "first_name": u"أحمد"}, "option_ids": [q[4]]}})
BG.tg_handle({"poll_answer": {"poll_id": "p1", "user": {"id": 6, "first_name": u"منى"}, "option_ids": [(q[4] + 1) % len(q[3])]}})
BG.tg_handle({"poll_answer": {"poll_id": "nope", "user": {"id": 6, "first_name": u"منى"}, "option_ids": [0]}})
w = BG.cfg["quiz"]["weekly"]
check(w[u"أحمد"] == [2, 1, 1] and w[u"منى"] == [0, 1, 0], "scores from poll answers %r" % (w,))
BG.tg_handle({"message": {"chat": {"id": 111, "type": "private"}, "text": u"/top"}})
check(u"أحمد" in bot.out[-1][2] and u"🥇" in bot.out[-1][2], "ranking text")
BG.tg_handle({"message": {"chat": {"id": 111, "type": "private"}, "text": u"🧠 مسابقة"}})
check(bot.out[-1][0] == "quiz", "keyboard button sends a question")

# ---- groups
n0 = len(bot.out)
BG.tg_handle({"message": {"chat": {"id": -100, "type": "group", "title": u"العائلة"}, "from": {"id": 999}, "text": u"/quiz"}})
check(len(bot.out) == n0, "unlinked group ignored")
BG.tg_handle({"message": {"chat": {"id": -100, "type": "group", "title": u"العائلة"}, "from": {"id": 999}, "text": u"/link"}})
check(not BG.tg_groups() and u"فقط صاحب" in bot.out[-1][2], "a stranger cannot link")
BG.tg_handle({"message": {"chat": {"id": -100, "type": "supergroup", "title": u"العائلة"}, "from": {"id": 111}, "text": u"/link@MyQuranBot"}})
check(BG.tg_group_linked(-100) and u"العائلة" in bot.out[-1][2], "owner links the group")
BG.tg_handle({"message": {"chat": {"id": -100, "type": "group"}, "from": {"id": 999}, "text": u"/quiz 3"}})
check(bot.out[-1][0] == "quiz" and bot.out[-1][1] == -100, "anyone plays in a linked group")
BG.tg_handle({"message": {"chat": {"id": -100, "type": "group"}, "from": {"id": 999}, "text": u"/stop"}})
check(bot.out[-1][0] == "quiz", "no player control from the group")
BG.tg_handle({"message": {"chat": {"id": -100, "type": "group"}, "from": {"id": 999}, "text": u"شكرا"}})
check(bot.out[-1][0] == "quiz", "plain chat in the group ignored")

# ---- khatma
BG.tg_handle({"message": {"chat": {"id": -100, "type": "group"}, "from": {"id": 999}, "text": u"/khatma"}})
s_ = bot.out[-1]
check(s_[0] == "send" and u"الختمة الجماعية" in s_[2] and len(s_[3]) == 6, "khatma message with 30 buttons")
def press(uid, name, j):
    BG.tg_handle({"callback_query": {"id": "c", "from": {"id": uid, "first_name": name}, "data": "K:%s" % j,
                                     "message": {"chat": {"id": -100}, "message_id": 7}}})
press(5, u"أحمد", 3)
check(BG.cfg["khatma_g"]["juz"]["3"][:2] == [u"أحمد", 5], "juz 3 claimed")
press(6, u"منى", 3)
check(u"محجوز" in [x for x in bot.out if x[0] == "answer"][-1][1], "taken by another")
press(5, u"أحمد", 3)
check(BG.cfg["khatma_g"]["juz"]["3"][2] is True, "juz 3 done")
check(u"٣✅" in json.dumps(bot.out[-1][3], ensure_ascii=False), "button shows done")
for j in range(1, 31):
    if j != 3:
        press(6, u"منى", j); press(6, u"منى", j)
check(BG.khatma_done(BG.cfg["khatma_g"]) and u"تمت الختمة" in bot.out[-1][2], "khatma complete")
check(any(b_["callback_data"] == "K:new" for r in bot.out[-1][3] for b_ in r), "new khatma button")
press(6, u"منى", "new")
check(BG.cfg["khatma_g"]["no"] == 2 and not BG.cfg["khatma_g"]["juz"], "new khatma")
BG.tg_handle({"callback_query": {"id": "c", "from": {"id": 6}, "data": "K:1", "message": {"chat": {"id": -555}, "message_id": 1}}})
check(not BG.cfg["khatma_g"]["juz"], "khatma buttons of an unlinked chat refused")

# ---- daily quiz
bot.out[:] = []
BG.quiz_daily()
check(sorted(x[1] for x in bot.out if x[0] == "quiz") == [-100, 111], "daily quiz to group + owner")
BG.cfg["fired31"] = {}
lt = time.localtime(); BG.cfg["quiz_time"] = "%02d:%02d" % (lt.tm_hour, lt.tm_min); BG.boot = time.time()
bot.out[:] = []; BG.tick31(time.time()); BG.tick31(time.time())
check(len([x for x in bot.out if x[0] == "quiz"]) == 2, "daily quiz fires once a day")

# ---- TV quiz screen
for ti in (0, 3):
    BG.cfg["theme"] = ti
    scr = P.QHContest(sess)
    root = ET.fromstring(scr.skin)
    names = [e.get("name") for e in root if e.get("name")]
    check(all(n in scr for n in names), "quiz widgets exist")
    for e in root:
        x, y = [int(v) for v in e.get("position").split(",")]; w_, h_ = [int(v) for v in e.get("size").split(",")]
        check(x + w_ <= P.p(1280) and y + h_ <= P.p(720), "on screen %s" % e.get("name"))
    scr.layout()
    q = scr.qz_q
    check(q is not None and scr["qz_q"].text == q["q"], "first question shown")
    scr.answer((q["ok"] + 1) % len(q["opts"]))
    check(scr.qz_done and u"❌" in scr["qz_why"].text and q["opts"][q["ok"]] in scr["qz_why"].text, "wrong answer shows the right one")
    scr.answer(q["ok"])
    check(scr.qz_round == [0, 1], "second press ignored")
    scr.next_q(); q = scr.qz_q
    scr.next_q()
    check(scr.qz_q is q, "OK waits for an answer")
    scr.answer(q["ok"])
    check(u"✅" in scr["qz_why"].text and scr.qz_round == [1, 2], "right answer")
st0 = studio.stars_of(BG.cfg)
# ---- sync: own timing
P.Player.active = True; P.BG.cur_live = False
BG.cur_url = "http://server8.mp3quran.net/afs/067.mp3"
BG.pl = [{"title": u"مشاري العفاسي - سورة الملك", "url": BG.cur_url}]; BG.pi = 0
P.Player.cur_title = u"مشاري العفاسي - سورة الملك"
BG.real_url = lambda u: u
BG.play_pos = lambda: (65.0, 400.0)
BG.timing_for = lambda n: (None, False)
BG.progress = lambda: (16, u"1:05 / 6:40")
tmpd = tempfile.mkdtemp()
data.home_dir = lambda sub="": os.path.join(tmpd, sub) if os.makedirs(os.path.join(tmpd, sub), exist_ok=True) is None else None
started = []
syncpro.AUTO.want = lambda url, src, n, length, **k: started.append((url, n, k)) or True
cur = BG.verse_now()
check(cur and cur[0] == 67 and not BG.verse_exact(), "estimate without timing")
check(started and started[0][1] == 67, "auto sync asked to listen")
tl = [(a, (a - 1) * 13000 + 5000, a * 13000 + 5000) for a in range(1, 31)]
syncpro.put(BG.cur_url, 67, 400.0, tl, "silence", 0.9)
cur = BG.verse_now()
check(cur == (67, 5) and BG.verse_exact(), "own timing is exact: %r" % (cur,))
check(BG.ayah_bounds(67, 5) == (57.0, 70.0), "bounds from own timing %r" % (BG.ayah_bounds(67, 5),))
syncpro.set_offset(BG.cfg, u"مشاري العفاسي", delta=8.0)
check(BG.verse_now() == (67, 6), "offset per reciter")
syncpro.set_offset(BG.cfg, u"مشاري العفاسي", value=0.0)
check(not BG.cfg.get("sync_off"), "offset reset")
BG.play_pos = lambda: (65.0, 300.0)
BG.verse_now(); check(not BG.verse_exact(), "another length: not used")
BG.play_pos = lambda: (65.0, 400.0)
syncpro._MEM.clear()
check(BG.verse_now() == (67, 5), "timing read back from the disk")
# tap sync on the player screen
pl = P.QHPlayer(sess)
seeks = []
BG.seek = lambda s: seeks.append(s); BG.is_paused = lambda: False
pl.tap_start()
check(pl.qp_tap is not None and seeks and seeks[0] == -65.0, "tap mode from the start")
for t_ in (3.0, 10.0, 20.0):
    BG.play_pos = (lambda v=t_: (v, 400.0))
    pl.key_ok()
check(len(pl.qp_tap.marks) == 3, "taps counted")
pl.key_cancel()
v = syncpro.get(BG.cur_url)
check(v and v["src"] == "tap" and v["t"][1][1] == 10000 and len(v["t"]) == 30, "tap sync saved %r" % ((v or {}).get("t", [])[:3],))
check(syncpro.put(BG.cur_url, 67, 400.0, tl, "silence", 0.9)["src"] == "tap", "auto sync never overwrites a tapped one")
BG.play_pos = lambda: (12.0, 400.0)
check(BG.verse_now() == (67, 2), "tapped timing used")
P.Player.active = False

# ---- black box
cd = tempfile.mkdtemp()
BG.CRASH_DIRS = (cd,)
BG.runner = P.Runner()
BG.cfg.pop("crash_seen", None)
open(os.path.join(cd, "enigma2_crash_1.log"), "w").write("old crash\n")
notes = []
BG.tg_notify = lambda t: notes.append(t)
BG.crash_check(); pump(0.6)
check(not notes and BG.cfg.get("crash_seen"), "old crashes at the first look are not reported")
time.sleep(1.1)
open(os.path.join(cd, "enigma2_crash_2.log"), "w").write("x\nTraceback (most recent call last):\n  File \"/usr/lib/enigma2/python/Plugins/Extensions/SaadQuranHub/plugin.py\", line 5\nKeyError: 'a'\n")
BG.crash_check(); pump(0.6)
check(notes and u"SaadQuranHub" in notes[0] and u"(السبب من البلاجين)" in notes[0], "new crash sent to Telegram")
BG.crash_check(); pump(0.6)
check(len(notes) == 1, "reported once")

# ---- memory guard
BG.mem_free_mb = staticmethod(lambda: 20)
P._UIPIX["x"] = 1
notes[:] = []
BG._t31 = {"crash": 0, "mem": 0, "low": False}
BG.mem_guard(); BG.mem_guard()
check(not P._UIPIX and len(notes) == 1, "memory guard cleans and warns once")
BG.mem_free_mb = staticmethod(lambda: 200)
check(BG.mem_guard() == 200 and not BG._t31["low"], "memory ok again")

# ---- health
data.http_get = lambda u, timeout=15: b"{}"
txt = P.health_report(BG.cfg)
check(u"الذاكرة" in txt and u"mp3quran" in txt and u"ffmpeg" in txt, "health report")
print(txt[:400])
print("3.1 tests: %d OK, %d FAIL" % (ok, fail))
sys.stdout.flush(); sys.stderr.flush(); os._exit(0)
