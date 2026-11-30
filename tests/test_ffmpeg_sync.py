import sys, os, wave, struct, random, math, subprocess, time
sys.path.insert(0, os.path.join(os.environ.get("SQH_EXT") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "usr", "lib", "enigma2", "python", "Plugins", "Extensions"), "SaadQuranHub"))
import syncpro as S
import shutil
S.FFMPEG_PATHS = (shutil.which("ffmpeg") or "",) + S.FFMPEG_PATHS
random.seed(7)
import tempfile
TMP = tempfile.mkdtemp()
ok = fail = 0
def check(c, m):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL:", m)
for trial in range(4):
    N = random.choice([8, 15, 30])
    w = [random.randint(30, 250) for _ in range(N)]
    lead = 40
    sr = 8000; sp = 0.09
    samples = []; truth = []
    def tone(d):
        f0 = random.uniform(150, 300)
        for i in range(int(d * sr)):
            t = i / sr
            samples.append(0.5 * math.sin(2 * math.pi * f0 * t) * (0.6 + 0.4 * math.sin(2 * math.pi * 3 * t)) + random.uniform(-0.02, 0.02))
    def sil(d):
        for i in range(int(d * sr)): samples.append(random.uniform(-0.004, 0.004))
    sil(0.5); tone(lead * sp); sil(0.9)
    for a in range(N):
        truth.append(len(samples) / sr)
        d = w[a] * sp * random.uniform(0.8, 1.25)
        if w[a] > 180:
            tone(d * 0.5); sil(0.4); tone(d * 0.5)
        else:
            tone(d)
        sil(random.uniform(0.6, 1.3))
    wav = os.path.join(TMP, "syn%d.wav" % trial); mp3 = wav.replace(".wav", ".mp3")
    
    with wave.open(wav, "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(sr)
        f.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, x)) * 32000)) for x in samples))
    subprocess.check_call(["ffmpeg", "-loglevel", "error", "-y", "-i", wav, "-b:a", "64k", mp3])
    t0 = time.time()
    dur, sils = S.detect(mp3)
    timing, q = S.align(N, w, dur, sils, lead)
    errs = [abs(timing[a][1] / 1000.0 - truth[a]) for a in range(N)] if timing else [99]
    good = sum(1 for e in errs if e < 1.2) / float(N)
    check(timing and good >= 0.9, "N=%d good=%.2f q=%.2f sils=%d" % (N, good, q, len(sils)))
    print("N=%d dur=%.0fs pauses=%d correct=%.0f%% quality=%.2f (%.1fs)" % (N, dur, len(sils), good * 100, q, time.time() - t0))

# the receiver's ffmpeg may lack the silencedetect filter: the pauses are then found in Python
real_run = S._run
def no_filter(cmd, timeout, want_stdout=False):
    if any("silencedetect" in c for c in cmd):
        return b"", u"[AVFilterGraph] No such filter: 'silencedetect'\nError initializing filters"
    return real_run(cmd, timeout, want_stdout)
S._run = no_filter
for trial in range(2):
    mp3 = os.path.join(TMP, "syn%d.mp3" % trial)
    if not os.path.exists(mp3): continue
    S._run = real_run; d1, s1 = S.detect(mp3); h1 = S.LAST["how"]
    S._run = no_filter; d2, s2 = S.detect(mp3); h2 = S.LAST["how"]
    near = sum(1 for a in s1 if any(abs(a[0] - b[0]) < 0.15 and abs(a[1] - b[1]) < 0.15 for b in s2))
    check(h1 == "filter" and h2 == "pcm" and abs(d1 - d2) < 0.3 and near >= len(s1) - 1 and abs(len(s1) - len(s2)) <= 1,
          "python pauses = ffmpeg pauses (%d/%d, %s/%s)" % (near, len(s1), h1, h2))
S._run = lambda cmd, timeout, want_stdout=False: (b"", u"Unknown decoder")
d3, s3 = S.detect(os.path.join(TMP, "syn0.mp3"))
check(s3 == [] and S.LAST["how"] is None and "Unknown decoder" in S.LAST["err"], "no decoder: empty, the reason kept")
S._run = real_run
print("ffmpeg sync tests: %d OK, %d FAIL" % (ok, fail))
