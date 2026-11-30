# -*- coding: utf-8 -*-
"""3.1: exact ayah timing for recordings that have none.

Three sources, best first:
  * "tap"     - the listener pressed OK at the start of each ayah once (QHPlayer menu);
  * "silence" - the receiver listened to the file itself: ffmpeg finds the pauses between the ayat
                (silencedetect, in the background, lowest priority), and they are matched to the
                ayat by their expected lengths (dynamic programming), with a confidence check;
  * the official timing of mp3quran / quran.com (handled in plugin.py, not here).

Timings are kept for ever on the disk (QuranHub/sync/<md5 of the file>.json), with a copy in RAM.
A manual offset per reciter (+/- seconds) is applied on top of any timing.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time

try:
    from . import data, studio
except Exception:                      # tests
    data = studio = None

_MEM = {}
_LOCK = threading.Lock()
_JOBS = {"busy": None, "done": set(), "failed": {}}
FFMPEG_PATHS = ("/usr/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/bin/ffmpeg")


# ------------------------------------------------------------------ storage
def key_of(url):
    """Same file whatever the query string / local server port."""
    u = (url or u"").split("?")[0]
    m = re.search(r"/file/(.+)$", u)               # localserve urls carry the real path
    if m:
        u = m.group(1)
    return hashlib.md5(u.encode("utf-8")).hexdigest()


def _dir():
    try:
        return data.home_dir("sync")
    except Exception:
        return None


def get(url):
    """{"n","dur","t":[[a,s_ms,e_ms],...],"src","q"} for this file, or None."""
    k = key_of(url)
    if k in _MEM:
        return _MEM[k]
    v = None
    d = _dir()
    if d:
        try:
            with open(os.path.join(d, k + ".json")) as f:
                v = json.load(f)
        except Exception:
            v = None
    _MEM[k] = v
    return v


def put(url, n, dur, timing, src, q=1.0):
    v = {"n": int(n), "dur": float(dur), "t": [[int(a), int(s), int(e)] for a, s, e in timing],
         "src": src, "q": round(float(q), 3), "ts": int(time.time()),
         "u": (url or u"").split("?")[0][-200:]}
    k = key_of(url)
    old = get(url)
    if old and old.get("src") == "tap" and src != "tap":
        return old                                # the listener's own sync wins
    _MEM[k] = v
    d = _dir()
    if d:
        try:
            tmp = os.path.join(d, k + ".tmp")
            with open(tmp, "w") as f:
                json.dump(v, f)
            os.rename(tmp, os.path.join(d, k + ".json"))
        except Exception:
            pass
    return v


def confirm(url):
    """The listener says the highlight is right: keep it for good (and it may be shared)."""
    v = get(url)
    if not v or not v.get("t"):
        return False
    v["ok"] = True
    _write(key_of(url), v)
    return True


def mark_bad(url, n=0):
    """The listener says the automatic sync is wrong: drop it and never make it again by itself."""
    k = key_of(url)
    v = {"n": int(n), "dur": 0, "t": [], "src": "bad", "q": 0, "ts": int(time.time())}
    _MEM[k] = v
    _write(k, v)


def _write(k, v):
    d = _dir()
    if d:
        try:
            tmp = os.path.join(d, k + ".tmp")
            with open(tmp, "w") as f:
                json.dump(v, f)
            os.rename(tmp, os.path.join(d, k + ".json"))
        except Exception:
            pass


def valid(v, n_ayat=None):
    """A sane timing record (used for anything that comes from outside)."""
    try:
        t = v["t"]
        if not t or int(v["n"]) < 1 or int(v["n"]) > 114 or float(v["dur"]) <= 0:
            return False
        if n_ayat and len(t) != n_ayat:
            return False
        last = -1
        for i, (a, s_, e_) in enumerate(t):
            if int(a) != i + 1 or s_ < last or e_ <= s_:
                return False
            last = s_
        return t[-1][2] <= float(v["dur"]) * 1000 * 1.02 + 2000
    except Exception:
        return False


def export_all(trusted_only=True):
    """{key: record} of the timings made on this receiver (tapped, or automatic and confirmed)."""
    out = {}
    d = _dir()
    if not d:
        return out
    for f in sorted(os.listdir(d)):
        if not f.endswith(".json") or f.startswith("_"):
            continue
        try:
            with open(os.path.join(d, f)) as fh:
                v = json.load(fh)
        except Exception:
            continue
        if not v.get("t") or v.get("src") in ("bad", "lib"):
            continue
        if trusted_only and not (v.get("src") == "tap" or v.get("ok")):
            continue
        out[f[:-5]] = v
    return out


# ------------------------------------------------------------------ the shared library (GitHub)
LIB_BASE = "https://raw.githubusercontent.com/Saadmelshepiny/SaadQuranHub/main/timings/"
_LIB = {"keys": None, "at": 0}


def lib_keys(fetch, max_age=86400):
    """The keys the shared library has (fetched once a day; kept on the disk for offline days)."""
    now = time.time()
    if _LIB["keys"] is not None and now - _LIB["at"] < max_age:
        return _LIB["keys"]
    d = _dir()
    cache = os.path.join(d, "_index.json") if d else None
    try:
        if cache and now - os.path.getmtime(cache) < max_age:
            with open(cache) as f:
                _LIB["keys"], _LIB["at"] = set(json.load(f).get("keys") or []), now
                return _LIB["keys"]
    except Exception:
        pass
    try:
        idx = json.loads(fetch(LIB_BASE + "index.json"))
        _LIB["keys"], _LIB["at"] = set(idx.get("keys") or []), now
        if cache:
            with open(cache, "w") as f:
                json.dump({"keys": sorted(_LIB["keys"])}, f)
    except Exception:
        if _LIB["keys"] is None:
            _LIB["keys"], _LIB["at"] = set(), now - max_age + 3600      # try again in an hour
    return _LIB["keys"]


def lib_get(url, n, length, fetch, n_ayat=None):
    """The timing of this file from the shared library, checked, stored as "lib" -> record or None."""
    k = key_of(url)
    if k not in lib_keys(fetch):
        return None
    try:
        v = json.loads(fetch(LIB_BASE + "%s/%s.json" % (k[:2], k)))
    except Exception:
        return None
    if not valid(v, n_ayat) or not usable(v, n, length):
        return None
    return put(url, n, v["dur"], v["t"], "lib", v.get("q", 1.0))


def forget(url):
    k = key_of(url)
    _MEM[k] = None
    d = _dir()
    if d:
        try:
            os.remove(os.path.join(d, k + ".json"))
        except Exception:
            pass


def count():
    d = _dir()
    try:
        return len([f for f in os.listdir(d) if f.endswith(".json") and not f.startswith("_")]) if d else 0
    except Exception:
        return 0


# ------------------------------------------------------------------ using a timing
def usable(v, n, length):
    """Is this stored timing for this surah and (about) this length of file?"""
    if not v or int(v.get("n", 0)) != int(n) or not v.get("t"):
        return False
    if length and length > 0 and v.get("dur"):
        return abs(float(v["dur"]) - length) / float(v["dur"]) < 0.03
    return True


def ayah_at(v, pos_s, offset=0.0):
    ms = (pos_s + offset) * 1000.0
    t = v["t"]
    for a, s, e in t:
        if s <= ms < e:
            return max(1, a)
    if ms >= t[-1][2]:
        return max(1, t[-1][0])
    return max(1, t[0][0])


def bounds(v, a, offset=0.0):
    for aa, s, e in v["t"]:
        if aa == a:
            return max(0.0, s / 1000.0 - offset), e / 1000.0 - offset
    return None


def offset_for(cfg, reciter):
    try:
        return float((cfg.get("sync_off") or {}).get(reciter or u"", 0.0))
    except Exception:
        return 0.0


def set_offset(cfg, reciter, delta=None, value=None):
    offs = cfg.setdefault("sync_off", {})
    cur = float(offs.get(reciter or u"", 0.0))
    cur = value if value is not None else round(cur + (delta or 0.0), 2)
    cur = max(-10.0, min(10.0, cur))
    if abs(cur) < 0.01:
        offs.pop(reciter or u"", None)
    else:
        offs[reciter or u""] = cur
    return cur


# ------------------------------------------------------------------ tapping the ayat
class Tapper(object):
    """The listener presses OK at the start of each ayah.  start(n, first_pos) ... tap(pos) ...
    finish(dur) -> timing (the ayat not tapped are filled in by their expected lengths)."""

    def __init__(self, n, total, weights):
        self.n, self.total = n, total
        self.w = dict(weights)
        self.marks = []                  # [(ayah, start_s)]

    def next_ayah(self):
        return len(self.marks) + 1

    def tap(self, pos):
        if self.marks and pos <= self.marks[-1][1] + 0.3:
            return None                  # double press
        if len(self.marks) >= self.total:
            return None
        self.marks.append((len(self.marks) + 1, float(pos)))
        return self.marks[-1][0]

    def undo(self):
        if self.marks:
            self.marks.pop()

    def done(self):
        return len(self.marks) >= self.total

    def timing(self, dur):
        if not self.marks:
            return None
        starts = [s for _a, s in self.marks]
        rest = list(range(len(starts) + 1, self.total + 1))
        if rest:                          # spread the remaining ayat by their weights
            t0 = starts[-1]
            # the last tapped ayah also needs an end: share the remaining time by weight
            ws = [self.w.get(len(starts), 30)] + [self.w.get(a, 30) for a in rest]
            span = max(1.0, dur - t0)
            acc = t0
            tot = float(sum(ws))
            for i, a in enumerate(rest):
                acc += span * ws[i] / tot
                starts.append(acc)
        out = []
        for i, s in enumerate(starts):
            e = starts[i + 1] if i + 1 < len(starts) else dur
            out.append((i + 1, int(s * 1000), int(max(s + 0.2, e) * 1000)))
        return out


# ------------------------------------------------------------------ listening for the pauses
def ffmpeg_path():
    for p in FFMPEG_PATHS:
        if os.path.exists(p):
            return p
    return None


SIL_RE = re.compile(r"silence_(start|end): *(-?[0-9.]+)(?: \| silence_duration: *([0-9.]+))?")
DUR_RE = re.compile(r"Duration: *(\d+):(\d+):(\d+(?:\.\d+)?)")


def parse_silences(text):
    """ffmpeg silencedetect output -> (duration, [(start, end), ...])."""
    dur = 0.0
    m = DUR_RE.search(text)
    if m:
        dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    out, start = [], None
    for kind, v, _d in SIL_RE.findall(text):
        v = float(v)
        if kind == "start":
            start = max(0.0, v)
        elif start is not None:
            out.append((start, v))
            start = None
    if start is not None and dur:
        out.append((start, dur))
    return dur, out


LAST = {"how": None, "err": u""}          # how the last detect() heard the pauses (for the self-test)


def _run(cmd, timeout, want_stdout=False):
    """Run ffmpeg at the lowest priority -> (stdout bytes, stderr text)."""
    if os.path.exists("/usr/bin/nice"):
        cmd = ["/usr/bin/nice", "-n", "19"] + cmd
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE if want_stdout else subprocess.DEVNULL,
                         stderr=subprocess.PIPE)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        p.communicate()
        raise IOError("timeout")
    return out or b"", err.decode("utf-8", "ignore")


def detect(src, timeout=900, noise="-33dB", min_sil=0.3):
    """The pauses of a file or URL -> (duration, [(start, end)]).

    First ffmpeg's own silencedetect filter.  Some receiver images ship an ffmpeg built without that
    filter (or without the resampler): then ffmpeg only decodes the audio to raw 16-bit samples and
    the pauses are found here, in Python, on the loudness of every 20 ms."""
    ff = ffmpeg_path()
    if not ff:
        raise IOError("ffmpeg")
    _o, err = _run([ff, "-hide_banner", "-nostats", "-vn", "-i", src,
                    "-af", "silencedetect=noise=%s:d=%s" % (noise, min_sil), "-f", "null", "-"], timeout)
    LAST["err"] = u" ".join(l.strip() for l in err.splitlines()[-3:])
    dur, sils = parse_silences(err)
    if sils:
        LAST["how"] = "filter"
        return dur, sils
    # the fallback: raw samples, loudness here
    pcm, err2 = b"", u""
    for extra in (["-ac", "1", "-ar", "4000"], ["-ac", "1"], []):
        pcm, err2 = _run([ff, "-hide_banner", "-nostats", "-vn", "-i", src] + extra +
                         ["-f", "s16le", "-acodec", "pcm_s16le", "-"], timeout, want_stdout=True)
        if pcm:
            rate, chans = _pcm_format(err2, extra)
            if rate:
                break
    if not pcm:
        LAST["how"] = None
        LAST["err"] = (LAST["err"] + u" | " + u" ".join(l.strip() for l in err2.splitlines()[-2:]))[-400:]
        return dur, []
    LAST["how"] = "pcm"
    return pcm_silences(pcm, rate, chans, noise_db=float(noise.replace("dB", "")), min_sil=min_sil)


def _pcm_format(err, extra):
    """(sample rate, channels) of ffmpeg's output from what we asked or what it printed."""
    rate = int(extra[extra.index("-ar") + 1]) if "-ar" in extra else None
    chans = 1 if "-ac" in extra else None
    m = re.search(r"Output #0.*?Audio: pcm_s16le[^,]*, (\d+) Hz, (mono|stereo|(\d+) channels)", err, re.S)
    if m:
        rate = rate or int(m.group(1))
        if chans is None:
            chans = 1 if m.group(2) == "mono" else (2 if m.group(2) == "stereo" else int(m.group(3)))
    return rate, chans or 1


def pcm_silences(pcm, rate, chans=1, noise_db=-33.0, min_sil=0.3, frame_ms=20):
    """Pauses in raw 16-bit little-endian samples: frames of 20 ms whose loudest sample is below
    noise_db (dB of full scale) for at least min_sil seconds."""
    import array
    a = array.array("h")
    a.frombytes(pcm[:len(pcm) // 2 * 2])
    if sys.byteorder != "little":
        a.byteswap()
    step = max(1, chans)
    n = len(a) // step
    dur = n / float(rate)
    fl = max(1, int(rate * frame_ms / 1000.0))
    limit = 32768.0 * (10.0 ** (noise_db / 20.0))
    need = max(1, int(round(min_sil * 1000.0 / frame_ms)))
    out, run_start, quiet = [], None, 0
    nfr = n // fl
    for i in range(nfr):
        seg = a[i * fl * step:(i + 1) * fl * step]
        lo, hi = min(seg), max(seg)
        loud = max(hi, -lo)
        if loud < limit:
            if run_start is None:
                run_start = i
            quiet += 1
        else:
            if run_start is not None and quiet >= need:
                out.append((run_start * fl / float(rate), i * fl / float(rate)))
            run_start, quiet = None, 0
        if i % 2000 == 1999:
            time.sleep(0.001)                          # let the GUI thread run
    if run_start is not None and quiet >= need:
        out.append((run_start * fl / float(rate), dur))
    return dur, out


def align(n_ayat, weights, dur, sils, lead_weight=0.0):
    """Choose the pauses that end each ayah.

    weights: expected relative length of ayah 1..N; lead_weight: of what comes before ayah 1
    (isti'adha / basmala).  sils: [(start, end)] of the pauses.  Returns (timing [(a, s_ms, e_ms)],
    quality 0..1) or (None, 0).  The recitation can start after a lead-in: each of the first few
    pauses (or none) is tried as the end of the lead-in, the best fit wins."""
    N = n_ayat
    if N < 1 or dur <= 0:
        return None, 0.0
    cands = [((s + e) / 2.0, e - s, s, e) for s, e in sils if 0.5 < (s + e) / 2.0 < dur - 0.5]
    if N == 1:
        return [(1, 0, int(dur * 1000))], 0.5
    if len(cands) < N - 1:
        return None, 0.0
    best = (None, 1e18, 0.0)
    starts = [(0.0, None)] + [(c[3], i) for i, c in enumerate(cands[:4])]
    for t0, skip in starts:
        if lead_weight <= 0 and skip is not None:
            continue
        cs = [c for i, c in enumerate(cands) if (skip is None or i > skip) and c[0] > t0 + 0.3]
        if len(cs) < N - 1:
            continue
        r = _dp(weights, cs, t0, dur)
        if r and r[1] < best[1]:
            best = (r[0], r[1], t0)
    chosen, cost, t0 = best
    if chosen is None:
        return None, 0.0
    bnd = [t0] + [c[0] for c in chosen] + [dur]
    timing = [(a + 1, int(bnd[a] * 1000), int(bnd[a + 1] * 1000)) for a in range(N)]
    # quality: mean squared log-error of the ayah lengths (0 = perfect)
    q = max(0.0, min(1.0, 1.0 - cost / 0.35))
    return timing, q


def _dp(weights, cs, t0, dur, win=14):
    """Segment [t0, dur] at N-1 of the pauses `cs` so that each ayah lasts about its weight x the
    average speed: min sum (ln(len / expected))^2  - a small bonus for longer pauses.
    Local (ratio) costs, so a reciter slowing down or speeding up does not drift the match."""
    import math
    N, M = len(weights), len(cs)
    K = N - 1
    if M < K:
        return None
    sp = (dur - t0) / float(sum(weights))
    INF = 1e18
    T = [c[0] for c in cs]

    def seg(d, w):
        if d <= 0.05:
            return INF
        x = math.log(d / (w * sp))
        return x * x

    prev = None
    back = []
    for k in range(K):
        if k % 16 == 15:
            time.sleep(0.002)             # let the GUI thread run (the GIL)
        cur = [INF] * M
        arg = [-1] * M
        lo = k                          # boundary k needs k pauses before it
        hi = M - (K - k)                # and K-k-1 after it
        for j in range(lo, hi + 1):
            bonus = min(cs[j][1], 1.5) * 0.08
            if k == 0:
                c = seg(T[j] - t0, weights[0])
                if c < INF:
                    cur[j], arg[j] = c - bonus, -1
                continue
            bestc, besti = INF, -1
            for i in range(max(k - 1, j - win), j):
                if prev[i] >= INF:
                    continue
                c = prev[i] + seg(T[j] - T[i], weights[k])
                if c < bestc:
                    bestc, besti = c, i
            if besti >= 0:
                cur[j], arg[j] = bestc - bonus, besti
        back.append(arg)
        prev = cur
    # the last ayah runs to the end
    bestc, bj = INF, -1
    for j in range(M):
        if prev[j] < INF:
            c = prev[j] + seg(dur - T[j], weights[-1])
            if c < bestc:
                bestc, bj = c, j
    if bj < 0:
        return None
    chosen = []
    j = bj
    for k in range(K - 1, -1, -1):
        chosen.append(cs[j])
        j = back[k][j]
    chosen.reverse()
    bnd = [t0] + [c[0] for c in chosen] + [dur]
    err = sum(seg(bnd[a + 1] - bnd[a], weights[a]) for a in range(N)) / float(N)
    return chosen, err


def surah_weights(n):
    """(weights of ayah 1..N, weight of the lead-in) from studio.ayah_weights."""
    w = studio.ayah_weights(n)
    lead = sum(x for a, x in w if a == 0)
    return [x for a, x in w if a > 0], lead


class AutoSync(object):
    """One background job at a time: listen to a surah file and store its ayah timing."""

    def __init__(self):
        self.thread = None
        self.last = None
        self.made = 0                    # timings made / found since the last look (for the stats)

    def want(self, url, src, n, length, use_ffmpeg=True, fetch=None):
        """(GUI thread) a surah is playing without exact timing: look in the shared library (fetch),
        else listen to it in the background (ffmpeg)."""
        use_ffmpeg = bool(use_ffmpeg and ffmpeg_path())
        if not n or not url or not (use_ffmpeg or fetch):
            return False
        k = key_of(url)
        if k in _JOBS["done"] or _JOBS["failed"].get(k, 0) >= 2 or get(url):
            return False
        if self.thread is not None and self.thread.is_alive():
            return False
        _JOBS["busy"] = k

        def run():
            try:
                w, lead = surah_weights(n)
                if fetch is not None:
                    v = lib_get(url, n, length, fetch, len(w))
                    if v:
                        self.last = (n, v.get("q", 1.0), "lib")
                        _JOBS["done"].add(k)
                        self.made += 1
                        return
                if not use_ffmpeg:
                    _JOBS["failed"][k] = 2
                    return
                timing, q = None, 0.0
                # quiet studio recordings first; then for recordings with reverb / noise a higher floor
                for noise, ms in (("-33dB", 0.3), ("-28dB", 0.25), ("-24dB", 0.2)):
                    dur, sils = detect(src, noise=noise, min_sil=ms)
                    if length and (not dur or abs(dur - length) / max(1.0, length) > 0.05):
                        dur = dur or length
                    if len(sils) < len(w) - 1:
                        continue
                    t_, q_ = align(len(w), w, dur, sils, lead)
                    if t_ and q_ > q:
                        timing, q = t_, q_
                    if q >= 0.8:
                        break
                self.last = (n, q, len(sils))
                if timing and q >= 0.55:
                    put(url, n, dur, timing, "silence", q)
                    _JOBS["done"].add(k)
                    self.made += 1
                else:
                    _JOBS["failed"][k] = _JOBS["failed"].get(k, 0) + 2
            except Exception as e:
                self.last = (n, 0.0, repr(e))
                _JOBS["failed"][k] = _JOBS["failed"].get(k, 0) + 1
            finally:
                _JOBS["busy"] = None
        self.thread = threading.Thread(target=run)
        self.thread.daemon = True
        self.thread.start()
        return True

    def busy(self):
        return self.thread is not None and self.thread.is_alive()


AUTO = AutoSync()
