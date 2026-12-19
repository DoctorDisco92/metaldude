"""Helpers for driving the native test host and analysing its output."""
import numpy as np, subprocess, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOST = os.path.join(ROOT, 'build', 'host')
LIB = os.path.join(ROOT, 'build', 'libmetalguy_native.so')
SR = 44100

# parameter indices come from the Param enum in src/metalguy.cpp
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from params import P, COUNT
# per-amp knobs: DRIVE/BASS/MID/TREB/VOL/GTHR address the amp selected by TONE (REV 0, NU 1/3, FRIED 2/3, CLEAN 1);
# the explicit DRIVE0..GTHR3 names always work too.
_CHAN = dict(DRIVE='DRIVE', BASS='BASS', MID='MID', TREB='TREB', VOL='VOL', LEVEL='VOL', GTHR='GTHR')

def run(x, params=None, sr=SR, block=128, left_only=False, prog=None, log=False, lib=LIB):
    """x mono float32 -> (L, R[, paramlog]). params: {name: normalised 0..1}."""
    d = tempfile.mkdtemp()
    fi, fo, fl = (os.path.join(d, n) for n in ('i', 'o', 'l'))
    np.asarray(x, np.float32).tofile(fi)
    args = [HOST, lib, fi, fo, str(sr), '-b', str(block), '-t', '%d,%d,%d' % (P['NOTE'], P['CENTS'], P['STROBE'])]
    if left_only: args.append('-l')
    if log: args += ['-p', fl]
    if prog is not None: args.append('prog=%d' % prog)
    params = dict(params or {})
    ch = int(round(params.get('TONE', 0.0) * 3))
    for k, v in params.items():
        if k.startswith('@'): k = k[1:]          # raw index: the selected-amp knob itself
        elif k in _CHAN: k = '%s%d' % (_CHAN[k], ch)
        args.append('%d=%.6f' % (P[k], v))
    subprocess.run(args, check=True)
    o = np.fromfile(fo, np.float32).reshape(-1, 2)
    if log:
        lg = np.loadtxt(fl)
        return o[:, 0], o[:, 1], lg
    return o[:, 0], o[:, 1]

def tone(f, dur, amp=0.3, sr=SR, harm=(1.0, .5, .33, .25, .2)):
    t = np.arange(int(dur * sr)) / sr
    y = sum(a * np.sin(2 * np.pi * f * (i + 1) * t) for i, a in enumerate(harm))
    return (amp * y / max(harm) / 1.5).astype(np.float32)

def pluck(f, dur, sr=SR, amp=0.35, seed=0):
    """Karplus-Strong pluck."""
    rng = np.random.default_rng(seed)
    n = int(dur * sr); N = int(round(sr / f))
    buf = rng.uniform(-1, 1, N); out = np.zeros(n)
    for i in range(n):
        out[i] = buf[i % N]
        buf[i % N] = 0.5 * (buf[i % N] + buf[(i + 1) % N]) * 0.9985
    return (amp * out / np.max(np.abs(out))).astype(np.float32)

def rms_db(x):
    return 20 * np.log10(np.sqrt(np.mean(np.square(x))) + 1e-12)

def spec(x, sr=SR, n=None):
    n = n or len(x)
    w = np.hanning(n)
    s = np.abs(np.fft.rfft(x[:n] * w)) / (n / 4)
    return np.fft.rfftfreq(n, 1 / sr), s
