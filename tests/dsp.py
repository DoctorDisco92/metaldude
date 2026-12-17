"""Helpers for driving the native test host and analysing its output."""
import numpy as np, subprocess, os, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOST = os.path.join(ROOT, 'build', 'host')
LIB = os.path.join(ROOT, 'build', 'libmetalguy_native.so')
SR = 44100

# parameter indices (must match src/metalguy.cpp)
P = dict(TONE=0, RAD=1, RADMIX=2, RADRATE=3, DRIVE=4, LEVEL=5, GATE=6, GTHR=7, GREL=8,
         BASS=9, TREB=10, TUNER=11, BOOST=12, BGAIN=13, BVOICE=14, OCT=15, OMODE=16,
         OCT1=17, OCTUP=18, ODIR=19, DLY=20, DTIME=21, DFB=22, HALO=23, DMIX=24,
         RADDEPTH=25, INGAIN=26, HIZ=27, HIZAMT=28, AMP=29, CAB=30, REV=31, RMIX=32, RDEPTH=33, RTONE=34, COMPON=35, COMP=36, NOTE=37, CENTS=38, STROBE=39, BDRIVE=40, BBRIGHT=41, BGATE=42, RATDIST=43, RATFILT=44, RATLVL=45, RATGATE=46, ORDIST=47, ORTONE=48, ORLVL=49, ORGATE=50)

def run(x, params=None, sr=SR, block=128, left_only=False, prog=None, log=False, lib=LIB):
    """x mono float32 -> (L, R[, paramlog]). params: {name: normalised 0..1}."""
    d = tempfile.mkdtemp()
    fi, fo, fl = (os.path.join(d, n) for n in ('i', 'o', 'l'))
    np.asarray(x, np.float32).tofile(fi)
    args = [HOST, lib, fi, fo, str(sr), '-b', str(block)]
    if left_only: args.append('-l')
    if log: args += ['-p', fl]
    if prog is not None: args.append('prog=%d' % prog)
    for k, v in (params or {}).items():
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
