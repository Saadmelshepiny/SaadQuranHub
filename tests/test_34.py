# -*- coding: utf-8 -*-
"""3.4: Saad Core (optional).  Runs with the real Saad Core when its source is found
($SAADCORE_SRC = the folder that holds SaadCore/), otherwise only the "without the core" half."""
import os, sys, tempfile, shutil, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ.get("SAADCORE_SRC")
if SRC and not os.environ.get("SQH_EXTRA_EXT"):
    tmp = tempfile.mkdtemp()
    shutil.copytree(os.path.join(SRC, "SaadCore"), os.path.join(tmp, "SaadCore"))
    env = dict(os.environ, SQH_EXTRA_EXT=tmp)
    rc = subprocess.call([sys.executable, "-u", __file__], env=env)
    sys.exit(rc)
exec(open(os.path.join(HERE, "boot.py")).read())
import time, json
from Plugins.Extensions.SaadQuranHub import data, coreglue
from stubs import Session, eTimer
ok = fail = 0
def check(c, m):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL:", m)
BG = P.BG
FAKE_TOKEN = "123456789:" + "A" * 35          # built here so the repository scan finds no token
BG.cfg = data.load_settings("/nonexistent"); BG.save = lambda *a, **k: None
BG.attach = lambda s: None

if coreglue.saadcore is None:
    # ---- without the core: nothing changes, nothing raises
    check(not coreglue.available() and not coreglue.setup("x", {}), "no core: setup does nothing")
    coreglue.log_error("x"); coreglue.now_playing({"playing": True}); coreglue.save_token("t")
    check(coreglue.can_restart_gui("r") == (True, u"") and coreglue.recording_now() is None and not coreglue.restart_gui(None),
          "no core: restart allowed as before, recording unknown")
    BG._core_started = False; BG.core_start()
    check(not BG._core_started, "no core: no thread started")
    BG.cfg["tg_token"] = ""
    check(BG.bot_token() == (P.tgbot.default_token() or u"").strip(), "no core: token as before")
    rows = dict((r[1], r) for r in BG.diag_plugin_checks())
    check(u"غير مثبّتة" in rows[u"Saad Core"][2], "self-test says: not installed")
    print("3.4 tests: %d OK, %d FAIL (without Saad Core%s)" % (ok, fail, "" if SRC else "; set SAADCORE_SRC for the rest"))
    sys.stdout.flush(); os._exit(0 if not fail else 1)

# ---- with the real core
from Plugins.Extensions.SaadCore import core, web, shared
tmp = tempfile.mkdtemp()
sent = []
c = core.Core(base_dir=os.path.join(tmp, "etc"), log_dir=os.path.join(tmp, "logs"), hdd=os.path.join(tmp, "nohdd"),
              telegram_api=lambda m, p: sent.append((m, p)) or {})
c.events._dispatch = None
core._reset_for_tests(c)
got = []
c.events.subscribe("quran.now_playing", lambda ev: got.append(ev["data"]), plugin="radio", main_thread=False)
BG.cfg["tg_token"] = FAKE_TOKEN
BG._core_started = False
BG.core_start()
t0 = time.time()
while coreglue.SC is None and time.time() - t0 < 10: time.sleep(0.05)
check(coreglue.available(), "registered with Saad Core %r" % coreglue.STATE)
h = c.plugins.get("quran")
check(h and h.version == P.PLUGIN_VERSION and {"quran.play", "quran.now_playing", "quran.quiz", "quran.khatma"} <= h.capabilities,
      "name, version, capabilities")
check(sorted(h.ports) == [8085, 8087, 8088, 8089], "own ports declared %r" % sorted(h.ports))
routes = sorted((r.path, r.methods) for r in c.web.routes if r.plugin == "quran")
check(("/quran", ("GET",)) in routes and ("/quran/action", ("POST",)) in routes and ("/quran/api/now", ("GET",)) in routes, "routes %r" % routes)
check(all(r.auth for r in c.web.routes if r.plugin == "quran"), "every page behind the login code")
check(set(["quran", "quran_pause", "quran_stop", "ayah"]) <= set(k for k, v in c.bot.commands.items() if v.plugin == "quran"), "bot commands")
check(c.store.secret_namespace("quran").get("bot_token") == BG.cfg["tg_token"] and coreglue.STATE["migrated"], "token copied to the core's secrets")
check(BG.cfg.get("tg_token"), "and the plugin's own copy is kept")
BG.cfg["tg_token"] = ""
check(BG.bot_token() == FAKE_TOKEN, "token read back from the core when the plugin's copy is empty")

# web pages (login first)
c.sec.set("pin_hash", __import__("Plugins.Extensions.SaadCore.auth", fromlist=["x"]).hash_pin("482913"))
FORM = {"Content-Type": "application/x-www-form-urlencoded"}
r = c.web.handle(web.Request("POST", "/login", headers=FORM, body=b"pin=482913&next=/quran", client_ip="10.0.0.5"))
ck = r.cookies[0].split(";")[0]
P.Player.active = False
r = c.web.handle(web.Request("GET", "/quran", headers={"Cookie": ck}))
check(r.status == 200 and u"لا يوجد تشغيل".encode() in r.body, "home page: nothing plays")
r0 = c.web.handle(web.Request("GET", "/quran"))
check(r0.status == 303, "no cookie: to the login page")
P.Player.active = True; P.Player.cur_title = u"مشاري العفاسي - سورة الملك"; BG.cur_live = False
BG.is_paused = lambda: False; BG.progress = lambda: (10, u"0:40 / 6:40"); BG.verse_now = lambda: (67, 1); BG.verse_exact = lambda: True
r = c.web.handle(web.Request("GET", "/quran", headers={"Cookie": ck}))
check(r.status == 200 and u"سورة الملك".encode() in r.body and u"الملك 1".encode() in r.body and r.body.count(b"_csrf") == 3,
      "home page: what plays, the ayah, three buttons with CSRF")
check(b"<script" not in r.body.lower(), "no script on the page")
j = json.loads(c.web.handle(web.Request("GET", "/quran/api/now", headers={"Cookie": ck})).body)
check(j["playing"] and j["surah"] == 67 and j["reciter"] == u"مشاري العفاسي", "api/now %r" % j)
calls = []
BG.toggle_pause = lambda: calls.append("pause"); BG.stop_play = lambda: calls.append("stop"); BG.step = lambda d: calls.append(("step", d))
coreglue._HOOKS.update({"pause": BG.toggle_pause, "stop": BG.stop_play, "next": lambda: BG.step(1)})
sess = c.web.handle(web.Request("GET", "/api/session", headers={"Cookie": ck}))
csrf = json.loads(sess.body)["csrf"]
r = c.web.handle(web.Request("POST", "/quran/action", headers=dict(FORM, Cookie=ck), body=("do=pause&_csrf=%s" % csrf).encode()))
check(calls == ["pause"] and r.status == 303, "web pause %r %s" % (calls, r.status))
r = c.web.handle(web.Request("POST", "/quran/action", headers=dict(FORM, Cookie=ck), body=b"do=stop"))
check(calls == ["pause"], "no CSRF token: refused")
# bot
BG.work_text = lambda: u""; BG.get_volume = lambda: None   # set up by attach() on the receiver
c.cfg.set("telegram_chats", [{"id": 55}])
c.bot.handle_update({"message": {"chat": {"id": 55, "type": "private"}, "text": "/quran"}})
check(sent and u"سورة الملك" in sent[-1][1]["text"], "/quran in the core bot %r" % (sent[-1:],))
c.bot.handle_update({"message": {"chat": {"id": 55, "type": "private"}, "text": "/quran_stop"}})
check(calls[-1] == "stop" and u"إيقاف" in sent[-1][1]["text"], "/quran_stop")
c.bot.handle_update({"message": {"chat": {"id": 55, "type": "private"}, "text": "/ayah"}})
check(len(sent[-1][1]["text"]) > 20, "/ayah")
n_ = len(sent)
c.bot.handle_update({"message": {"chat": {"id": 99, "type": "private"}, "text": "/quran_stop"}})
check(calls[-1] == "stop" and calls.count("stop") == 1, "an unpaired chat cannot stop")
# events
got[:] = []; coreglue.STATE["last_np"] = None
BG.core_np(); BG.core_np()
check(len(got) == 1 and got[0]["playing"] and got[0]["surah"] == 67 and "ayah_text" not in got[0], "quran.now_playing once per change %r" % got)
P.Player.active = False; BG.core_np()
check(len(got) == 2 and not got[1]["playing"], "stop published")
# errors mirrored to the core's log
P.note_error("Traceback: test error " + FAKE_TOKEN + "")
for hd in list(__import__("logging").getLogger("saadcore.quran").handlers): hd.flush()
logtxt = u"".join(open(os.path.join(tmp, "logs", f), encoding="utf-8").read() for f in os.listdir(os.path.join(tmp, "logs")) if f.startswith("quran"))
check("test error" in logtxt and FAKE_TOKEN.split(":")[1] not in logtxt, "errors in the core's log, the token masked")
# a recording: no GUI restart without asking, no ffmpeg listening
coreglue.saadutils.can_interrupt = lambda m=10, **k: (False, "recording")
check(coreglue.can_restart_gui("t")[0] is False, "GUI restart: a recording says no")
coreglue.saadutils.can_interrupt = lambda m=10, **k: (True, "")
c.events.subscribe("gui.restart", lambda ev: "دش يتحرك", plugin="dish", main_thread=False)
okr, why = coreglue.can_restart_gui("t")
check(not okr and u"dish" in why, "GUI restart: another plugin says no %r" % why)
coreglue.saadutils.is_recording_active = lambda: True
asked = []
P.syncpro.AUTO.want = lambda url, src, n, length, use_ffmpeg=True, fetch=None: asked.append(use_ffmpeg) or False
BG.cfg["auto_sync"] = True
P.Player.active = True; BG.cur_live = False; BG.play_pos = lambda: (10.0, 300.0)
BG.sync_src = lambda: ("http://x/067.mp3", "http://x/067.mp3")
BG.auto_sync(67)
check(asked == [False], "no ffmpeg listening during a recording %r" % asked)
rows = dict((r[1], r) for r in BG.diag_plugin_checks())
check(u"متصل" in rows[u"Saad Core"][2], "self-test: connected")
print("3.4 tests: %d OK, %d FAIL (with Saad Core)" % (ok, fail))
sys.stdout.flush(); os._exit(0 if not fail else 1)
