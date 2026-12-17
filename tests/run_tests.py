import os, tempfile
#!/usr/bin/env python3
"""MetalGuy DSP regression tests. Drives the real VSTPluginMain entry point of
the native build (same source as the ARM binaries) through tests/host.cpp.
Run:  ./build.sh && clang++ -std=c++17 -O1 -o build/host tests/host.cpp -ldl && python3 tests/run_tests.py
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dsp import *
from scipy import signal

fails = []
def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('  [' + detail + ']' if detail else ''))
    if not ok: fails.append(name)

def peak_hz(y, lo, hi, n=65536, start=0):
    f, s = spec(y[start:start + n] if len(y) >= start + n else np.pad(y[start:], (0, n)), n=n)
    m = (f >= lo) & (f <= hi); return f[m][np.argmax(s[m])], s[m].max()

# ---------------------------------------------------------------- gate
rng = np.random.default_rng(3)
hiss = (rng.standard_normal(SR * 4) * 10 ** (-72 / 20)).astype(np.float32)
note = pluck(110, 1.2, seed=7, amp=0.3)
x = hiss.copy(); x[SR:SR + len(note)] += note
on, _ = run(x, dict(TONE=0, GATE=1.0, GTHR=0.55))                       # -58 dB
off, _ = run(x, dict(TONE=0, GATE=0.0))
gap = slice(int(3.0 * SR), int(3.9 * SR))
red = rms_db(off[gap]) - rms_db(on[gap])
check('gate: >=35 dB hiss reduction between notes', red >= 35, f'{red:.1f} dB')
a, b = slice(SR, SR + 2000), slice(SR, SR + 2000)
atk = rms_db(on[a]) - rms_db(off[a])
check('gate: pick attack passes (look-ahead)', atk > -1.5, f'{atk:+.2f} dB first 45 ms')
sus = rms_db(on[SR + 8000:SR + 30000]) - rms_db(off[SR + 8000:SR + 30000])
check('gate: sustain untouched', abs(sus) < 0.5, f'{sus:+.2f} dB')
# chatter: gate must not flutter during a decaying note
env = np.abs(on[SR + 30000:SR + 52000]); w = np.convolve(env, np.ones(441) / 441, 'valid')
check('gate: no chatter on decay', np.all(np.diff(w[::441]) < 0.02))

# ---------------------------------------------------------------- tuner
def tune(f, cents, harm=(1, .6, .4, .3), dur=3.0, sr=SR, left=False):
    ff = f * 2 ** (cents / 1200)
    xx = tone(ff, dur, amp=0.3, harm=harm, sr=sr)
    l, r, lg = run(xx, dict(TUNER=1.0), sr=sr, log=True, left_only=left)
    tail = lg[lg[:, 0] > 2.0 * sr]
    return (np.mean(tail[:, 2]) * 100 - 50), np.round(np.mean(tail[:, 1]) * 12), lg
NOTES = [('E2', 82.407, 5), ('A2', 110.0, 10), ('D3', 146.83, 3), ('G3', 196.0, 8), ('B3', 246.94, 12), ('E4', 329.63, 5)]
worst = 0.0; allok = True
for nm, f, idx in NOTES:
    for c in (-30, -10, -3, 0, 4, 12, 30):
        got, nn, _ = tune(f, c)
        err = abs(got - c); worst = max(worst, err)
        if nn != idx: allok = False; print('   wrong note', nm, c, nn)
check('tuner: correct note name on all strings/offsets', allok)
check('tuner: cents accuracy <= 1.0 ct (sines, +/-30 ct)', worst <= 1.0, f'worst {worst:.2f} ct')
got, nn, _ = tune(110.0, 7, harm=(0.35, 1.0, 0.7, 0.5))               # weak fundamental
check('tuner: weak-fundamental signal', abs(got - 7) < 2.0 and nn == 10, f'{got:+.1f} ct')
pk = pluck(110, 3.0, seed=2, amp=0.4); ps = np.interp(np.arange(0, len(pk) - 1, 2 ** (6 / 1200)), np.arange(len(pk)), pk).astype(np.float32)
l, r, lg = run(ps, dict(TUNER=1.0), log=True); tail = lg[(lg[:, 0] > 0.8 * SR) & (lg[:, 0] < 2.2 * SR)]
check('tuner: plucked string +6 ct', abs(np.mean(tail[:, 2]) * 100 - 50 - 6) < 2.5, f'{np.mean(tail[:,2])*100-50:+.1f} ct')
l, r, lg = run(np.zeros(SR * 2, np.float32), dict(TUNER=1.0), log=True)
check('tuner: silence shows no note', np.all(lg[:, 1] == 0))
got48, nn48, _ = tune(196.0, 9, sr=48000)
check('tuner: 48 kHz', abs(got48 - 9) <= 1.0 and nn48 == 8, f'{got48:+.2f} ct')
gotL, nnL, _ = tune(110.0, -8, left=True)
check('tuner: left-only (mono jack) input', abs(gotL + 8) <= 1.0, f'{gotL:+.2f} ct')
_, _, lg = run(tone(110 * 2 ** (6 / 1200), 4.0), dict(TUNER=1.0), log=True)
st = lg[lg[:, 0] > 2.0 * SR][:, 3]; d = np.diff(st); d[d < -0.5] += 1; d[d > 0.5] -= 1
_, _, lg2 = run(tone(110 * 2 ** (-6 / 1200), 4.0), dict(TUNER=1.0), log=True)
st2 = lg2[lg2[:, 0] > 2.0 * SR][:, 3]; d2 = np.diff(st2); d2[d2 < -0.5] += 1; d2[d2 > 0.5] -= 1
check('tuner: strobe drifts one way sharp, other way flat', np.sum(d) > 0 > np.sum(d2))
m, _ = run(tone(110, 1.0), dict(TUNER=1.0)); check('tuner: mutes output while on', rms_db(m[SR // 2:]) < -80)

def host_reports(x, params):
    path = os.path.join(tempfile.mkdtemp(), 'h'); os.environ['MG_HOSTLOG'] = path
    try: run(x, params)
    finally: del os.environ['MG_HOSTLOG']
    return [float(v) for v in open(path).read().split()]
h_ = host_reports(tone(110 * 2 ** (12 / 1200), 3.0), dict(TUNER=1.0))
check('tuner: tells the host the note changed', h_[0] >= 1 and round(h_[4] * 12) == 10)
check('tuner: tells the host the cents changed', h_[1] >= 1 and abs(h_[5] * 100 - 50 - 12) < 3)
check('tuner: keeps the strobe moving on screen', h_[2] > 10)
check('tuner: asks the host to redraw the text, rate limited', 1 <= h_[3] <= 35, f'{h_[3]:.0f} in 3 s')
h_ = host_reports(tone(110, 2.0), dict(TUNER=0.0))
check('tuner: silent towards the host while off', sum(h_[:4]) == 0)

# ---------------------------------------------------------------- octaver
base = dict(TONE=1.0, GATE=0, HIZ=0, AMP=0.0, OCT=1.0, ODIR=0.0, OCT1=0.0, OCTUP=0.0, DRIVE=0.1, OMODE=0.0)  # near-linear
n220 = tone(220, 2.0, amp=0.05, harm=(1, 0.3, 0.1))
s220 = tone(220, 2.0, amp=0.05, harm=(1,))
y, _ = run(n220, dict(base, OCT1=0.4)); f1, _ = peak_hz(y, 40, 300, start=SR // 2)
check('octaver POLY: down (220 -> 110 Hz)', abs(f1 - 110) < 3, f'{f1:.1f} Hz')
y, _ = run(s220, dict(base, OCTUP=0.4)); fu, _ = peak_hz(y, 300, 600, start=SR // 2)
check('octaver POLY: up (220 -> 440 Hz)', abs(fu - 440) < 6, f'{fu:.1f} Hz')
chord2 = (tone(196, 2.5, .05, harm=(1, .3)) + tone(247, 2.5, .05, harm=(1, .3)))
y, _ = run(chord2, dict(base, OCT1=0.6)); f, s = spec(y[SR // 2:SR // 2 + 65536], n=65536)
pk98 = s[(f > 95) & (f < 101)].max(); pk123 = s[(f > 120) & (f < 127)].max(); floor = np.median(s[(f > 60) & (f < 90)])
check('octaver POLY down: both chord notes (98 + 123.5 Hz)', pk98 > 8 * floor and pk123 > 8 * floor, f'{20*np.log10(pk98/floor):.0f}/{20*np.log10(pk123/floor):.0f} dB over floor')
y, _ = run(chord2, dict(base, OCTUP=0.6)); f, s = spec(y[SR // 2:SR // 2 + 65536], n=65536)
pk392 = s[(f > 388) & (f < 396)].max(); pk494 = s[(f > 489) & (f < 499)].max(); floor = np.median(s[(f > 300) & (f < 380)])
check('octaver POLY up: both chord notes (392 + 494 Hz)', pk392 > 8 * floor and pk494 > 8 * floor, f'{20*np.log10(pk392/floor):.0f}/{20*np.log10(pk494/floor):.0f} dB over floor')
# three independent levels: Dry, Down, Up
def band(y, lo, hi):
    f, s = spec(y[SR // 2:SR // 2 + 65536], n=65536); return 20 * np.log10(s[(f > lo) & (f < hi)].max() + 1e-12)
yd, _ = run(s220, dict(base, ODIR=1.0)); yD, _ = run(s220, dict(base, OCT1=0.6)); yU, _ = run(s220, dict(base, OCTUP=0.6))
d_dry = band(yd, 210, 230) - band(yd, 100, 120); check('level Dry: only the dry note', d_dry > 30, f'{d_dry:.0f} dB')
d_dn = band(yD, 100, 120) - band(yD, 210, 230); check('level Down: only the octave below (no dry)', d_dn > 15, f'{d_dn:.0f} dB')
d_up = band(yU, 430, 450) - band(yU, 210, 230); check('level Up: only the octave above (no dry)', d_up > 15, f'{d_up:.0f} dB')
l1, _ = run(s220, dict(base, OCT1=0.3)); l2, _ = run(s220, dict(base, OCT1=0.6))
gl = band(l2, 100, 120) - band(l1, 100, 120); check('level Down knob scales output (+6 dB for 2x)', 4.5 < gl < 7.5, f'{gl:+.1f} dB')
l1, _ = run(s220, dict(base, OCTUP=0.3)); l2, _ = run(s220, dict(base, OCTUP=0.6))
gl = band(l2, 430, 450) - band(l1, 430, 450); check('level Up knob scales output (+6 dB for 2x)', 4.5 < gl < 7.5, f'{gl:+.1f} dB')
y0, _ = run(n220, dict(base, OCT=0.0, ODIR=0.0)); yd, _ = run(n220, dict(base, OCT=1.0, ODIR=1.0))
check('octaver off passes direct; Dry=1 matches', abs(rms_db(y0[SR:]) - rms_db(yd[SR:])) < 0.3)

# ---------------------------------------------------------------- compressor
cb = dict(TONE=1.0, GATE=0, HIZ=0, AMP=0.0, CAB=0.0, DRIVE=0.1, OCT=0.0, BOOST=0.0)
loud_soft = np.concatenate([tone(196, 1.0, 0.3, harm=(1, .3)), tone(196, 1.0, 0.02, harm=(1, .3))])
c0, _ = run(loud_soft, dict(cb, COMPON=0.0)); c1, _ = run(loud_soft, dict(cb, COMPON=1.0, COMP=0.7))
r0 = rms_db(c0[int(.5*SR):SR]) - rms_db(c0[int(1.5*SR):]); r1 = rms_db(c1[int(.5*SR):SR]) - rms_db(c1[int(1.5*SR):])
check('compressor: reduces loud/soft dynamic range', r1 < r0 - 6, f'{r0:.1f} dB -> {r1:.1f} dB')
check('compressor: output level stays sane', -40 < rms_db(c1[int(.5*SR):SR]) < 0, f'{rms_db(c1[int(.5*SR):SR]):.1f} dB')
c2, _ = run(loud_soft, dict(cb, COMPON=0.0, COMP=1.0)); check('compressor off: knob has no effect (bit-exact)', np.array_equal(c0, c2))
c3, _ = run(loud_soft, dict(cb, COMPON=1.0, COMP=0.2)); r3 = rms_db(c3[int(.5*SR):SR]) - rms_db(c3[int(1.5*SR):])
check('compressor: more Comp = more squash', r1 < r3 < r0, f'{r0:.1f} / {r3:.1f} / {r1:.1f} dB')

# ---------------------------------------------------------------- Precision Drive boost
pb = dict(TONE=1.0, GATE=0, HIZ=0, AMP=0.0, CAB=0.0, OCT=0.0, BOOST=1.0, BGATE=0.0)
def harm_db(y):
    f, s_ = spec(y[SR // 2:SR // 2 + 65536], n=65536); fu_ = s_[(f > 190) & (f < 202)].max()
    return 20 * np.log10(np.sqrt((s_[(f > 300) & (f < 8000)] ** 2).sum()) / fu_)
sx = tone(196, 2.0, amp=0.03, harm=(1,))
lowx = tone(900, 1.5, amp=0.01, harm=(1,))
b0, _ = run(lowx, dict(pb, BDRIVE=0.0, BGAIN=0.0)); b1, _ = run(lowx, dict(pb, BDRIVE=0.0, BGAIN=1.0))
g = rms_db(b1[SR // 2:]) - rms_db(b0[SR // 2:]); check('PD: Volume gives 20 dB of range', 18 < g < 22, f'{g:+.1f} dB')
p0, _ = run(sx, dict(pb, BDRIVE=0.0)); p1, _ = run(sx, dict(pb, BDRIVE=1.0))
check('PD: clean at Drive 0, overdriven at Drive 100', harm_db(p0) < -60 and harm_db(p1) > -50, f'{harm_db(p0):.0f} / {harm_db(p1):.0f} dB harmonics')
def tilt(att):
    lo, _ = run(tone(90, 1.0, .01, harm=(1,)), dict(pb, BVOICE=att)); hi_, _ = run(tone(900, 1.0, .01, harm=(1,)), dict(pb, BVOICE=att))
    return rms_db(lo[SR // 2:]) - rms_db(hi_[SR // 2:])
check('PD: Attack tightens the low end', tilt(1.0) < tilt(0.0) - 10, f'{tilt(0.0):.1f} -> {tilt(1.0):.1f} dB')
def brt(k):
    y_, _ = run(tone(7000, 1.0, .01, harm=(1,)), dict(pb, BBRIGHT=k)); return rms_db(y_[SR // 2:])
check('PD: Bright opens the top end', brt(1.0) > brt(0.0) + 6, f'{brt(1.0)-brt(0.0):+.1f} dB at 7 kHz')
hz_ = (np.random.default_rng(1).standard_normal(SR * 2) * 10 ** (-66 / 20)).astype(np.float32)
q0, _ = run(hz_, dict(pb, BDRIVE=0.6, BGAIN=1.0)); q1, _ = run(hz_, dict(pb, BDRIVE=0.6, BGAIN=1.0, BGATE=0.55))
check('PD: its own gate shuts off hiss', rms_db(q0[SR:]) - rms_db(q1[SR:]) > 35)

# ---------------------------------------------------------------- Keeley modes (octaver ORANGE / RODENT)
rt = dict(TONE=1.0, GATE=0, HIZ=0, AMP=0.0, CAB=0.0, BOOST=0.0, OCT=1.0, OCT1=0.0, OCTUP=0.0, ODIR=1.0, OMODE=1.0, RATGATE=0.0, ORGATE=0.0)
r0, _ = run(sx, dict(rt, OMODE=0.0))
check('octaver POLY is clean', harm_db(r0) < -60, f'{harm_db(r0):.0f} dB')
for nm, om, filt, gate in (('ORANGE', 0.5, 'ORTONE', 'ORGATE'), ('RODENT', 1.0, 'RATFILT', 'RATGATE')):
    m = dict(rt, OMODE=om)
    r1, _ = run(sx, m)
    check(f'{nm}: heavily distorted', harm_db(r1) > -12, f'{harm_db(r1):.0f} dB')
    def hf(k, m=m, filt=filt):
        y_, _ = run(sx, dict(m, **{filt: k})); f, s_ = spec(y_[SR // 2:SR // 2 + 65536], n=65536); return 10 * np.log10((s_[f > 4000] ** 2).sum() / (s_ ** 2).sum())
    if nm == 'RODENT': check('RODENT: Filter darkens as it goes up', hf(1.0) < hf(0.0) - 10, f'{hf(0.0):.1f} -> {hf(1.0):.1f} dB')
    else: check('ORANGE: Tone brightens as it goes up', hf(1.0) > hf(0.0) + 6, f'{hf(0.0):.1f} -> {hf(1.0):.1f} dB')
    g0, _ = run(hz_, m); g1, _ = run(hz_, dict(m, **{gate: 0.6}))
    check(f'{nm}: its own gate shuts off hiss (main gate off)', rms_db(g0[SR:]) - rms_db(g1[SR:]) > 35, f'{rms_db(g0[SR:]) - rms_db(g1[SR:]):.0f} dB')
    g2, _ = run(sx, dict(m, **{gate: 0.5}))
    check(f'{nm}: gate stays open while playing', abs(rms_db(g2[SR:]) - rms_db(r1[SR:])) < 0.5)
    lo, _ = run(sx, dict(m, **{'ORDIST' if nm == 'ORANGE' else 'RATDIST': 0.1})); hi, _ = run(sx, dict(m, **{'ORDIST' if nm == 'ORANGE' else 'RATDIST': 1.0}))
    check(f'{nm}: gain knob adds distortion', harm_db(hi) > harm_db(lo) + 3, f'{harm_db(lo):.0f} -> {harm_db(hi):.0f} dB')

# ---------------------------------------------------------------- RAD chorus
cx = tone(196, 2.0, 0.1, harm=(1, .4, .2))
c_on_l, c_on_r = run(cx, dict(TONE=1.0, GATE=0, RAD=1.0, RADMIX=0.8, DRIVE=0.1))
c_of_l, c_of_r = run(cx, dict(TONE=1.0, GATE=0, RAD=0.0, DRIVE=0.1))
check('RAD off: dual mono', np.max(np.abs(c_of_l - c_of_r)) < 1e-6)
check('RAD on: true stereo (L != R)', rms_db(c_on_l[SR:] - c_on_r[SR:]) > rms_db(c_on_l[SR:]) - 22)
e = np.abs(signal.hilbert(c_on_l[SR // 2:])); e = e[::441]
check('RAD on: audible chorus movement', (e.max() - e.min()) / e.mean() > 0.04, f'{(e.max()-e.min())/e.mean():.2f}')

# ---------------------------------------------------------------- Halo delay
click = np.zeros(SR * 3, np.float32); click[1000:1000 + 300] = (np.hanning(300) * 0.3).astype(np.float32)
dl, dr = run(click, dict(TONE=1.0, GATE=0, HIZ=0, DRIVE=0.1, DLY=1.0, DTIME=0.5, DFB=0.5, HALO=0.0, DMIX=1.0))
tms = 40 * (900 / 40) ** 0.5                                    # normalised 0.5 on the log scale
env = np.abs(dl); lag = SR * tms / 1000
pk0 = np.argmax(env[:int(lag * 0.5)]); w1 = env[int(pk0 + lag - 600):int(pk0 + lag + 900)]; w2 = env[int(pk0 + 2 * lag - 600):int(pk0 + 2 * lag + 900)]
check('delay: first repeat at set time', abs((np.argmax(w1) - 600) / SR * 1000) < 6 and w1.max() > 0.01, f'{tms:.0f} ms, off by {(np.argmax(w1)-600)/SR*1000:+.1f} ms')
check('delay: feedback produces decaying 2nd repeat', 0.15 < w2.max() / w1.max() < 0.95, f'ratio {w2.max()/w1.max():.2f}')
dh, _ = run(click, dict(TONE=1.0, GATE=0, HIZ=0, DRIVE=0.1, DLY=1.0, DTIME=0.5, DFB=0.0, HALO=1.0, DMIX=1.0))
w = np.abs(dh[int(1000 + lag * 0.9):int(1000 + lag * 1.4)]); pks = signal.find_peaks(w, height=w.max() * 0.15, distance=300)[0]
check('Halo: second voice present after first', len(pks) >= 2, f'{len(pks)} peaks')
off_, _ = run(click, dict(TONE=1.0, GATE=0, HIZ=0, DRIVE=0.1, DLY=0.0, DMIX=1.0))
check('delay off: no repeats', np.max(np.abs(off_[int(1000 + lag - 600):int(1000 + lag + 900)])) < 1e-3)

# ---------------------------------------------------------------- Hi-Z compensation
rngn = np.random.default_rng(1); nz = (rngn.standard_normal(SR * 4) * 0.004).astype(np.float32)
def welch(par):
    l, _ = run(nz, dict(TONE=1.0, GATE=0, **par)); return signal.welch(l[SR:], SR, nperseg=4096)
def welch_clean(par):
    l, _ = run(nz, dict(TONE=1.0, GATE=0, AMP=0.0, BOOST=0.0, **par)); return signal.welch(l[SR:], SR, nperseg=4096)
f_, pof = welch_clean(dict(HIZ=0.0)); _, pon = welch_clean(dict(HIZ=1.0, HIZAMT=0.6))
dB_at = lambda hz: 10 * np.log10(pon[np.argmin(abs(f_ - hz))] / pof[np.argmin(abs(f_ - hz))])
check('Hi-Z: adds instrument-level gain (~9 dB at default)', 8 < dB_at(250) < 11, f'{dB_at(250):+.1f} dB')
check('Hi-Z: restores presence on top of that', dB_at(3400) - dB_at(250) > 5, f'{dB_at(3400)-dB_at(250):+.1f} dB at 3.4 kHz')

# ---------------------------------------------------------------- amp gain
tt = np.arange(SR * 2) / SR
def amp_range(i):
    o = [rms_db(run((a_ * np.sin(2 * np.pi * 440 * tt)).astype(np.float32), dict(TONE=i / 3, GATE=0, BOOST=0, DRIVE=0.5))[0][SR:]) for a_ in (0.01, 0.1)]
    return o[1] - o[0]
for i, nm in enumerate(('REKT', 'ALT', 'SLO')):
    v_ = amp_range(i); check(f'{nm}: saturated at guitar levels (20 dB in -> <2 dB out)', v_ < 2, f'{v_:.1f} dB')
y_, _ = run((0.063 * np.sin(2 * np.pi * 440 * tt)).astype(np.float32), dict(TONE=1.0, GATE=0, BOOST=0, DRIVE=0.5))
f, s_ = spec(y_[SR // 2:SR // 2 + 65536], n=65536); fu_ = s_[(f > 430) & (f < 450)].max()
thd_ = 100 * np.sqrt(sum(s_[(f > 440 * k - 15) & (f < 440 * k + 15)].max() ** 2 for k in range(2, 10))) / fu_
check('CLEAN: stays clean (<2% THD)', thd_ < 2, f'{thd_:.2f}%')

# ---------------------------------------------------------------- toggles / routing
t_ = pluck(110, 1.0, seed=9)
cab_on, _ = run(t_, dict(TONE=0, GATE=0, CAB=1.0)); cab_off, _ = run(t_, dict(TONE=0, GATE=0, CAB=0.0)); amp_off, _ = run(t_, dict(TONE=0, GATE=0, AMP=0.0))
cen = lambda y: (lambda f, s: np.sum(f * s) / np.sum(s))(*spec(y[4000:4000 + 32768]))
check('CAB toggle changes tone (cab off = brighter)', cen(cab_off) > cen(cab_on) * 1.3)
check('AMP toggle bypasses amp (cleaner than amp on)', rms_db(amp_off) != rms_db(cab_on) and cen(amp_off) < cen(cab_off))
mono_l, _ = run(t_, dict(TONE=2 / 3, GATE=0), left_only=True); mono_b, _ = run(t_, dict(TONE=2 / 3, GATE=0))
check('left-only input is level-matched to dual-mono', abs(rms_db(mono_l[4000:]) - rms_db(mono_b[4000:])) < 1.0, f'{rms_db(mono_l[4000:])-rms_db(mono_b[4000:]):+.2f} dB')

# ---------------------------------------------------------------- WET-style reverb
clk = np.zeros(SR * 10, np.float32); clk[1000:1300] = (np.hanning(300) * 0.3).astype(np.float32)
rb = dict(TONE=1.0, GATE=0, HIZ=0, AMP=0, REV=1.0, RMIX=1.0, DRIVE=0.1)
def rt60(l):
    e = np.cumsum((l.astype(np.float64) ** 2)[::-1])[::-1]; db = 10 * np.log10(e / e[0] + 1e-30)
    a, b = np.argmax(db < -5), np.argmax(db < -35); return (b - a) / SR * 2 if b > 0 else float('inf')
rts = []
for dep in (0.1, 0.5, 1.0):
    l, r = run(clk, dict(rb, RDEPTH=dep)); rts.append(rt60(l))
check('reverb: Depth lengthens the tail monotonically', rts[0] < rts[1] < rts[2], ' / '.join('%.1f s' % v for v in rts))
check('reverb: longest tail stays stable (<= 8 s)', rts[2] <= 8.0 and np.isfinite(rts[2]))
l, r = run(clk, dict(rb, RDEPTH=0.6)); check('reverb: decorrelated stereo tail', abs(np.corrcoef(l[SR:], r[SR:])[0, 1]) < 0.3)
wl, _ = run(clk, dict(rb, RDEPTH=0.6, RMIX=0.0)); d = l - 0.4 * wl
fe = np.argmax(np.abs(d[1000:]) > 0.002 * np.abs(d).max()) / SR * 1000
check('reverb: fixed pre-delay ~35 ms before the wash arrives', 25 < fe < 70, f'{fe:.0f} ms')
dk, _ = run(clk, dict(rb, RDEPTH=0.6, RTONE=0.0)); br, _ = run(clk, dict(rb, RDEPTH=0.6, RTONE=1.0))
hf = lambda y: (lambda f, s_: np.sum(s_[f > 4000] ** 2) / np.sum(s_ ** 2))(*spec(y[SR:SR + 65536], n=65536))
check('reverb: Tone darkens/brightens the tail', hf(br) > 3 * hf(dk), f'{10*np.log10(hf(br)/hf(dk)):.1f} dB more HF')
off, _ = run(clk, dict(rb, REV=0.0)); check('reverb off: no tail', rms_db(off[SR * 2:]) < -100)

# ---------------------------------------------------------------- tones differ & are level matched
chord = (pluck(82.41, 2.5, seed=1) + pluck(123.47, 2.5, seed=2) + pluck(164.81, 2.5, seed=3)) / 3 * 1.6
lv = []
for i in range(4):
    l, _ = run(chord, dict(TONE=i / 3, GATE=0, BOOST=0, DRIVE=0.5)); lv.append(rms_db(l[8000:100000]))
check('four tones level matched within 1.5 dB', max(lv) - min(lv) < 1.5, ' / '.join(f'{v:.1f}' for v in lv))

# ---------------------------------------------------------------- stability fuzz
rr = np.random.default_rng(42); bad = 0; total = 0
progs = [None, 0, 1, 2, 3, 4]
for it in range(36):
    sr_ = (44100, 48000, 96000)[it % 3]; blk = (1, 7, 64, 128, 333, 1024)[it % 6]
    kind = it % 4
    if kind == 0: xx = (rr.uniform(-1, 1, sr_ * 2)).astype(np.float32)
    elif kind == 1: xx = np.sign(np.sin(2 * np.pi * 330 * np.arange(sr_ * 2) / sr_)).astype(np.float32)
    elif kind == 2: xx = np.full(sr_ * 2, 0.9, np.float32)
    else: xx = pluck(110, 2.0, sr=sr_, seed=it)
    par = {k: float(rr.uniform(0, 1)) for k in P if k not in ('NOTE', 'CENTS', 'STROBE')}
    for kbool in ('TUNER',): par[kbool] = float(rr.integers(0, 2))
    l, r = run(xx, par, sr=sr_, block=blk, prog=progs[it % 6]); total += 1
    if not (np.isfinite(l).all() and np.isfinite(r).all() and np.abs(l).max() <= 1.0001 and np.abs(r).max() <= 1.0001):
        bad += 1; print('   bad case', it, sr_, blk, kind)
check('fuzz: 36 random settings/rates/block sizes stay finite and <= 0 dBFS', bad == 0, f'{total - bad}/{total}')
dc, _ = run(np.full(SR * 2, 0.5, np.float32), dict(TONE=0, GATE=0)); check('no DC leakage on DC input', abs(np.mean(dc[SR:])) < 0.01)

print('\n%d failed' % len(fails) if fails else '\nALL TESTS PASSED'); sys.exit(1 if fails else 0)
