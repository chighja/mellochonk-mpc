#!/usr/bin/env python3
"""Preprocess the Mellotron samples: DC removal, level match, phase-aligned loop points; writes Content/ + tapes.txt."""
import glob, os, re, sys, wave
import numpy as np
SRC = "/mnt/user-data/uploads/mello"
OUT = sys.argv[1]
SR = 44100
TAPES = [("choir", "8 Choir", "Mellotron 8 Choir 88 Click"),
         ("cello", "Cello", "Mellotron Cello 88 Click"),
         ("flute", "MkII Flute", "Mellotron MkII Flute 88 Click"),
         ("violins", "MkII Violins", "Mellotron MkII Violins 88 Click")]
TARGET_RMS = 10 ** (-18 / 20)

def rd(f):
    w = wave.open(f); assert w.getframerate() == SR and w.getnchannels() == 1 and w.getsampwidth() == 2
    return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float64) / 32768.0

def wr(f, x):
    x = np.clip(np.round(x * 32767.0), -32768, 32767).astype("<i2")
    w = wave.open(f, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(x.tobytes()); w.close()

def loop_points(s):
    n = len(s); X = int(0.8 * SR)
    le = n - int(0.10 * SR)
    a = s[le - X:le]
    lo, hi = int(1.6 * SR), min(int(4.0 * SR), le - X - 1)
    if hi <= lo: lo, hi = int(0.8 * SR), le - X - 1
    seg = s[le - X - hi: le - X - lo + X]          # candidate source region (covers every lag)
    m = len(seg) - X + 1                            # number of lags
    nf = 2 ** int(np.ceil(np.log2(len(seg) + X)))
    fa = np.fft.rfft(a, nf)
    fs = np.fft.rfft(seg, nf)
    cc = np.fft.irfft(fs * np.conj(fa), nf)[:m]         # cc[k] = sum a[i] * seg[k+i]
    e = np.cumsum(np.concatenate([[0], seg ** 2]))
    den = np.sqrt((a ** 2).sum() * (e[X:X + m] - e[:m]) + 1e-12)
    r = cc / den
    k = int(np.argmax(r))
    L = (le - X - (le - X - hi + k)) if False else hi - k   # lag: seg starts at le-X-hi, window k starts at le-X-hi+k -> lag = hi-k
    return le, L, X, float(r[k])

os.makedirs(OUT, exist_ok=True)
lines = []
for slug, pre, folder in TAPES:
    d = os.path.join(OUT, "Tapes", slug); os.makedirs(d, exist_ok=True)
    notes = {}
    for f in sorted(glob.glob(os.path.join(SRC, folder, pre + " [0-9][0-9][0-9] * L.wav"))):
        m = re.search(r" (\d{3}) ", os.path.basename(f)); notes[int(m.group(1))] = f
    assert len(notes) == 35, (slug, len(notes))
    clicks = sorted(glob.glob(os.path.join(SRC, folder, "Mello Click *.wav")))
    assert len(clicks) == 8
    lines.append("tape %s" % slug)
    for midi, f in sorted(notes.items()):
        s = rd(f); s -= s.mean()
        rms = np.sqrt((s ** 2).mean()); g = TARGET_RMS / rms
        s *= g
        pk = np.abs(s).max()
        if pk > 0.95: s *= 0.95 / pk
        le, L, X, r = loop_points(s)
        wr(os.path.join(d, "%d.wav" % midi), s)
        lines.append("note %d %d %d %d %.3f" % (midi, le, L, X, r))
    for i, f in enumerate(clicks, 1):
        c = rd(f); c -= c.mean(); pk = np.abs(c).max()
        wr(os.path.join(d, "click%d.wav" % i), c * (0.9 / pk) if pk > 0 else c)
open(os.path.join(OUT, "tapes.txt"), "w").write("\n".join(lines) + "\n")
rs = [float(l.split()[5]) for l in lines if l.startswith("note")]
print("notes", len(rs), "loop corr min/median/max", round(min(rs), 2), round(float(np.median(rs)), 2), round(max(rs), 2))
