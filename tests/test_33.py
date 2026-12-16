# -*- coding: utf-8 -*-
"""3.3: strong codes and rate limits, the picture after a Telegram video, the audio cache size, version.py."""
import os
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "boot.py")).read())
import time, json, tempfile, threading, re
from Plugins.Extensions.SaadQuranHub import data, remote, localserve, version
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
pops = []; P.popup = lambda t, *a, **k: pops.append(t)
notes = []; BG.tg_notify = lambda t: notes.append(t)

# ---- version.py is the one place
src = open(os.path.join(PLUGDIR, "plugin.py"), encoding="utf-8").read()
check(P.PLUGIN_VERSION == version.VERSION and P.BUILD == version.BUILD, "plugin takes the version from version.py")
check(not re.search(r'^PLUGIN_VERSION = "', src, re.M) and not re.search(r"^BUILD = \d", src, re.M), "no second version number in plugin.py")
check(P.CHANGELOG[0][0] == version.BUILD, "the newest changelog entry is this build")

# ---- codes
pins = set(remote.new_pin(6) for _ in range(200))
check(all(len(x) == 6 and x.isdigit() for x in pins) and len(pins) > 190, "6-digit random codes")
check(remote.pin_ok("123456", "123456") and not remote.pin_ok("12345", "123456") and not remote.pin_ok("x", "") , "code compare")
L = remote.Limiter(tries=5, window=900)
for i in range(5): L.fail("1.2.3.4", now=1000 + i)
check(L.blocked("1.2.3.4", now=1010) and not L.blocked("5.6.7.8", now=1010), "5 wrong codes block that address only")
check(not L.blocked("1.2.3.4", now=1000 + 901), "the block ends after 15 minutes")

# the web server: 5 wrong -> 429, even the right code then waits
import urllib.request, urllib.error
srv = remote.RemoteServer(port=18085, pin="246810"); srv.start(); time.sleep(0.3)
def get(pin):
    try:
        return urllib.request.urlopen("http://127.0.0.1:18085/api/state?pin=%s" % pin, timeout=5).status
    except urllib.error.HTTPError as e:
        return e.code
check(get("246810") == 200, "right code")
codes = [get("%06d" % i) for i in range(5)]
check(codes == [403] * 5, "wrong codes refused %r" % codes)
check(get("246810") == 429, "then the address waits, even with the right code")
check(get("000000") == 429, "and no more guesses")
srv.limiter.bad.clear()
check(get("246810") == 200, "after the wait the right code works")

# the home radio stream
try:
    localserve.HomeRadio.PORT = 18087
    hr = localserve.HomeRadio([], "135790"); time.sleep(0.3)
    def rget(path):
        try:
            r = urllib.request.urlopen("http://127.0.0.1:18087%s" % path, timeout=3); st = r.status; r.close(); return st
        except urllib.error.HTTPError as e:
            return e.code
        except Exception as e:
            return repr(e)
    res = [rget("/radio/%06d.mp3" % i) for i in range(6)]
    check(res[:5] == [404] * 5 and hr.limiter.blocked("127.0.0.1"), "radio stream: wrong codes counted %r" % res)
except Exception as e:
    check(False, "radio server %r" % e)

# migration of the old 4-digit web code
BG.cfg["remote_pin"] = "1234"; BG.cfg["tg_owners"] = [{"id": 1}]
class FakeRemote(object):
    def __init__(self, pin=""): self.pin = pin
    def start(self): return True
remote_real = remote.RemoteServer
BG.radio_cache = [1]; BG.runner = None
P.remote.RemoteServer = FakeRemote; BG.remote = None
BG.remote_enable(True)
P.remote.RemoteServer = remote_real
check(len(BG.cfg["remote_pin"]) == 6 and BG.remote.pin == BG.cfg["remote_pin"], "4-digit web code replaced by 6 digits")
check(notes and BG.cfg["remote_pin"] in notes[-1], "the owner is told the new code")
n_ = len(notes); BG.remote = None; P.remote.RemoteServer = FakeRemote; BG.remote_enable(True); P.remote.RemoteServer = remote_real
check(len(notes) == n_, "only once")

# telegram pairing
class Bot(object):
    def __init__(self): self.out = []
    def send(self, chat, text, kb=None, reply_kb=None, done=None): self.out.append((chat, text))
bot = Bot(); BG.bot = bot; BG.cfg["tg_owners"] = []; BG.tg_bad = {}
BG.tg_pair(77, u"/start", {})
pin = BG.tg_pin
check(len(pin) == 6 and u"6 أرقام" in bot.out[-1][1] and BG.tg_pin_until - time.time() > 590, "6-digit code for 10 minutes")
for i in range(5):
    BG.tg_pair(77, u"%06d" % ((int(pin) + 1 + i) % 1000000), {})
check(u"انتظر ربع ساعة" in bot.out[-1][1], "fifth wrong code: wait")
n_ = len(bot.out)
BG.tg_pair(77, pin, {"from": {"first_name": u"x"}})
check(not BG.tg_owners() and len(bot.out) == n_, "a blocked chat cannot pair, even with the code")
for c in range(100, 104):
    for i in range(5):
        BG.tg_pair(c, u"%06d" % ((int(pin) + 7 + i) % 1000000), {})
check(BG.tg_pin is None and pops and u"محاولات" in pops[-1], "20 wrong codes from many chats: the code is spent")
BG.tg_pair(200, u"/start", {}); pin = BG.tg_pin
BG.tg_pair(200, pin, {"from": {"first_name": u"سعد"}})
check(BG.tg_is_owner(200), "the right code pairs")

# ---- the picture after a Telegram video
calls = []
class Nav(object):
    ref = None
    def getCurrentlyPlayingServiceReference(self): return self.ref
    def stopService(self): calls.append("stop")
    def playService(self, r): calls.append(("play", r))
class Ref(object):
    flags = 0; type = 1
    def __init__(self, s): self.s = s
    def toString(self): return self.s
sess = Session(); sess.nav = Nav(); BG.session = sess
P.Player.active = False
res = [(0, 0)]
P.video_res = lambda: res[0]
sess.nav.ref = Ref("1:0:19:1:1:1:C00000:0:0:0:")
BG.video_care(0); BG._vc_timer.fire()
check(calls[:1] == ["stop"], "black picture after the video: the channel is stopped")
BG._vc_timer2.fire()
check(calls[1:2] == [("play", sess.nav.ref)], "and started again")
res[0] = (1920, 1080); BG._vc_timer.fire()
check(len(calls) == 2, "picture back: done")
calls[:] = []; res[0] = (0, 0)
BG.video_care(0)
for _ in range(3):
    BG._vc_timer.fire()
    if BG._vc_tries <= 2 and calls and calls[-1] == "stop": BG._vc_timer2.fire()
check(calls.count("stop") == 2 and notes and u"صورة القناة" in notes[-1], "at most two restarts, then a message %r" % calls)
calls[:] = []; sess.nav.ref = Ref("1:0:2:1:1:1:C00000:0:0:0:"); BG.video_care(0); BG._vc_timer.fire()
check(not calls, "a radio channel has no picture: left alone")
calls[:] = []; sess.nav.ref = Ref("1:0:19:1:1:1:C00000:0:0:0:"); P.Player.active = True; BG.video_care(0); BG._vc_timer.fire()
check(not calls, "something else plays: left alone")
P.Player.active = False
# stop_play of a video starts the check; of audio it does not
started = []
BG.video_care = lambda step: started.append(step)
BG.cur_video = True; BG.stop_play()
BG.cur_video = False; BG.stop_play()
check(started == [0], "only a video's stop is checked %r" % started)

# ---- audio cache size
G = 1024 ** 3
P.AUDIO.total = lambda: 2 * G
class St(object):
    f_frsize = 4096
    def __init__(self, free): self.f_bavail = free // 4096
for free, want in ((100 * G, 10.2 * G), (1000 * G, 20 * G), (3 * G, 1 * G)):
    os_statvfs = os.statvfs
    os.statvfs = lambda p, f=free: St(f)
    got = P.audio_quota_bytes({})
    os.statvfs = os_statvfs
    check(abs(got - want) < 0.05 * G, "auto quota for %d GB free: %.1f GB" % (free // G, got / float(G)))
check(P.audio_quota_bytes({"audio_quota": 5}) == 5 * G, "a chosen size stays")
check(u"تلقائي" in P.audio_quota_label({}), "label")
print("3.3 tests: %d OK, %d FAIL" % (ok, fail))
sys.stdout.flush(); sys.stderr.flush(); os._exit(0 if not fail else 1)
