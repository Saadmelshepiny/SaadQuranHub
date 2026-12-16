# -*- coding: utf-8 -*-
"""3.4: Saad Quran Hub on Saad Core (optional).

Saad Core is the shared core of the Saad plugins (/usr/lib/enigma2/python/Plugins/Extensions/SaadCore):
one web page on port 8787 behind one login code, one Telegram bot, settings, secrets, logs and events
between the plugins.  Without it nothing changes: every call here is inside try and does nothing.

What Quran Hub gives the core:
  name          quran
  capabilities  quran.play, quran.now_playing, quran.quiz, quran.khatma
  web           /quran (what plays now, pause / stop / next), /quran/api/now (JSON)
  bot           /quran (what plays now), /quran_pause, /quran_stop, /ayah (ayah of the day)
  events        quran.now_playing  {"playing", "paused", "title", "reciter", "surah", "live", "source"}
  ports         8085 phone page, 8087 home radio, 8088 DLNA, 8089 house sync (declared, still its own)
  secrets       bot_token (copy of the plugin's own Telegram token; the plugin keeps its copy too)
"""
import html
import threading
import time

try:
    from Plugins.Extensions.SaadCore import core as saadcore, utils as saadutils
except Exception:                       # not installed (or broken): the plugin works as before
    saadcore = saadutils = None

NAME = "quran"
CAPS = ("quran.play", "quran.now_playing", "quran.quiz", "quran.khatma")
PORTS = ((8085, u"صفحة الجوال (رمز 6 أرقام) - تطبيق كامل بأزرار وصفحات"),
         (8087, u"إذاعة البيت: بث mp3 متواصل لا يمر بصفحة ويب"),
         (8088, u"DLNA/UPnP: يحتاج منفذاً وبث SSDP خاصاً به"),
         (8089, u"مزامنة أجهزة البيت (UDP)"))

SC = None
STATE = {"error": None, "migrated": False, "last_np": None}
_HOOKS = {}                              # set by plugin.py: functions of the plugin the core may call


def available():
    return SC is not None


def setup(version, hooks, log=None):
    """Register with Saad Core.  Called once, on a thread (the core reads its files on first use).
    hooks: {"now": () -> dict, "pause": fn, "stop": fn, "next": fn, "ayah": () -> str,
            "now_text": () -> str, "token": () -> str, "on_ready": fn}"""
    global SC
    if saadcore is None:
        return False
    _HOOKS.update(hooks or {})
    try:
        p = saadcore.register(NAME, version=version, title=u"Saad Quran Hub",
                              capabilities=CAPS, package="enigma2-plugin-extensions-saadquranhub")
        for port, why in PORTS:
            p.declare_port(port, why)
        p.web.page("/", web_home, title=u"القرآن الكريم")
        p.web.route("/action", web_action, methods=("POST",))
        p.web.route("/api/now", web_now)
        p.bot.command("quran", bot_now, help=u"القرآن: ما يُتلى الآن", main_thread=True)
        p.bot.command("quran_pause", bot_pause, help=u"القرآن: إيقاف مؤقت / متابعة", main_thread=True)
        p.bot.command("quran_stop", bot_stop, help=u"القرآن: إيقاف التلاوة", main_thread=True)
        p.bot.command("ayah", bot_ayah, help=u"آية اليوم مع تفسيرها", main_thread=True)
        migrate_secrets(p)
        p.log.info("Saad Quran Hub %s connected to Saad Core", version)
        SC = p                            # last: from here on the plugin uses the core
        return True
    except Exception as e:
        STATE["error"] = repr(e)
        if log:
            log("saad core: %r" % (e,))
        SC = None
        return False


# ------------------------------------------------------------------ secrets
def migrate_secrets(p=None):
    """Copy the plugin's Telegram token into the core's secrets once.  The plugin's own copy stays
    until a later version (rule: never delete old settings before the move is known to work)."""
    p = p or SC
    if p is None:
        return False
    tok = (_HOOKS.get("token") or (lambda: u""))() or u""
    try:
        if tok and p.secrets.get("bot_token") != tok:
            p.secrets.set("bot_token", tok)
        STATE["migrated"] = bool(tok) and p.secrets.get("bot_token") == tok
    except Exception as e:
        STATE["error"] = repr(e)
    return STATE["migrated"]


def secret_token():
    try:
        return SC.secrets.get("bot_token") if SC is not None else None
    except Exception:
        return None


def save_token(tok):
    try:
        if SC is not None and tok:
            SC.secrets.set("bot_token", tok)
    except Exception:
        pass


# ------------------------------------------------------------------ log
def log_error(line):
    """Mirror an error line into the core's log (the core masks secrets).  Never raises."""
    try:
        if SC is not None:
            SC.log.error("%s", line)
    except Exception:
        pass


# ------------------------------------------------------------------ events
def now_playing(info):
    """Publish quran.now_playing when it changed (GUI thread; the core delivers on the main thread)."""
    if SC is None:
        return
    try:
        key = (info.get("playing"), info.get("paused"), info.get("title"))
        if key == STATE["last_np"]:
            return
        STATE["last_np"] = key
        SC.events.publish("quran.now_playing", dict(info, time=int(time.time())))
    except Exception:
        pass


def can_restart_gui(reason):
    """(ok, why) before restarting the GUI: no recording now or within 10 minutes, and no plugin
    says no to gui.restart.  Without the core: (True, "")."""
    if saadutils is None:
        return True, u""
    try:
        ok, why = saadutils.can_interrupt(10)
        if not ok:
            return False, u"تسجيل يعمل أو يبدأ خلال 10 دقائق"
        if SC is not None:
            allowed, vetoes = SC.events.ask("gui.restart", {"reason": reason})
            if not allowed:
                return False, u"، ".join(u"%s: %s" % (p, r or u"رفض") for p, r in vetoes)
        return True, u""
    except Exception:
        return True, u""


def restart_gui(session):
    """A clean GUI restart through the core (TryQuitMainloop).  -> True when it was done here."""
    if saadutils is None:
        return False
    try:
        done, _why = saadutils.restart_gui(session, force=True)
        return bool(done)
    except Exception:
        return False


def recording_now():
    """True / False, or None when unknown (no core)."""
    if saadutils is None:
        return None
    try:
        return saadutils.is_recording_active()
    except Exception:
        return None


# ------------------------------------------------------------------ web (runs on the main thread: quick)
def _now():
    try:
        return (_HOOKS.get("now") or (lambda: {}))() or {}
    except Exception:
        return {}


def web_now(req):
    return _now()


def web_home(req):
    n = _now()
    e = html.escape
    if n.get("playing"):
        head = u"<h2>%s %s</h2>" % (u"⏸" if n.get("paused") else u"▶️", e(n.get("title") or u""))
        if n.get("ayah_text"):
            head += u"<p style='font-size:1.3em;line-height:2'>﴿%s﴾ <small>(%s)</small></p>" % (
                e(n["ayah_text"]), e(n.get("ayah_ref") or u""))
        if n.get("time"):
            head += u"<p dir='ltr'>%s</p>" % e(n["time"])
    else:
        head = u"<h2>⏹ لا يوجد تشغيل الآن</h2>"
    csrf = req.csrf_field()
    btn = u"".join(
        u"<form method='post' action='/quran/action' style='display:inline'>%s"
        u"<input type='hidden' name='do' value='%s'><button style='font-size:1.2em;margin:4px'>%s</button></form>"
        % (csrf, k, lab) for k, lab in (("pause", u"⏯ إيقاف مؤقت / متابعة"), ("next", u"⏭ التالي"),
                                         ("stop", u"⏹ إيقاف")))
    body = (u"<div dir='rtl'>%s%s<hr><p>صفحة التحكم الكاملة (القراء والسور والمصحف) ما زالت على "
            u"<b dir='ltr'>:8085</b> برمزها الخاص.</p><p><a href='/'>رجوع</a></p></div>" % (head, btn))
    try:
        from Plugins.Extensions.SaadCore import web as _w
        return _w._page(u"القرآن الكريم", body)
    except Exception:
        return u"<html><meta charset='utf-8'><body>%s</body></html>" % body


def web_action(req):
    what = req.arg("do", "")
    fn = _HOOKS.get({"pause": "pause", "stop": "stop", "next": "next"}.get(what, ""))
    if fn:
        try:
            fn()
        except Exception as e:
            log_error(u"web action %s: %r" % (what, e))
    try:
        from Plugins.Extensions.SaadCore import web as _w
        return _w.Response.redirect("/quran")
    except Exception:
        return {"ok": True}


# ------------------------------------------------------------------ bot (main_thread=True)
def bot_now(ctx):
    return (_HOOKS.get("now_text") or (lambda: u""))() or u"⏹ لا يوجد تشغيل الآن"


def bot_pause(ctx):
    n = _now()
    if not n.get("playing"):
        return u"⏹ لا يوجد تشغيل الآن"
    _HOOKS["pause"]()
    return u"⏯ " + (u"متابعة" if n.get("paused") else u"إيقاف مؤقت")


def bot_stop(ctx):
    _HOOKS["stop"]()
    return u"⏹ تم إيقاف التلاوة"


def bot_ayah(ctx):
    return (_HOOKS.get("ayah") or (lambda: u""))() or u"تعذّرت قراءة آية اليوم"
