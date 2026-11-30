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
print("ffmpeg sync tests: %d OK, %d FAIL" % (ok, fail))
