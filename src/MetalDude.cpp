// MetalDude - a Rockman-style insert effect for Akai MPC standalone hardware.
//
// Four amp voices (REKT / ALT / SLO / CLEAN) modelled on the Rockman X100
// approach: input compression with mode-dependent release, multi-stage
// shaping, fixed speaker-cabinet filtering, plus the X100's switchable
// bucket-brigade chorus (RAD). Added around it: a Smart-Gate style noise
// gate, a Keeley Halo style dual-voice delay, a plate/hall reverb and a
// strobe tuner.
//
// Signal path:
//   in -> tuner tap -> gate -> low cut -> drive -> pre EQ -> compressor
//      -> shape 1 -> interstage filters -> shape 2 -> cab -> presence
//      -> RAD chorus -> Halo delay -> reverb -> level -> out
//
// SPDX-License-Identifier: MIT

#include "mpc_plugin.h"
#include "dsp/math.h"
#include "dsp/biquad.h"
#include "dsp/delay_line.h"
#include "dsp/onepole.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <vector>

using namespace mpc::dsp;

namespace {

// ---------------------------------------------------------------------------
// Parameters. The order is part of the saved state: never reorder or rename.
// ---------------------------------------------------------------------------
enum ParamIndex
{
    kTone = 0,   // 0 REKT, 1 ALT, 2 SLO, 3 CLEAN
    kRad,        // chorus on/off
    kRadMix,
    kRadRate,
    kDrive,
    kLevel,
    kGateOn,
    kGateThr,
    kGateRel,
    kLowCut,
    kPresence,
    kTunerOn,
    kDlyOn,
    kDlyTime,
    kDlyFb,
    kHalo,
    kDlyMix,
    kRevOn,
    kRevSize,
    kRevTone,
    kRevMix,
    kNote,       // written by the tuner
    kCents,      // written by the tuner
    kStrobe,     // written by the tuner (strobe phase for the display)
    kInTune,     // written by the tuner
    kNumParams
};

constexpr int kMaxChannels = 2;

// ---------------------------------------------------------------------------
// One amp voice. Values are voicing constants, not user controls.
// ---------------------------------------------------------------------------
struct AmpMode
{
    float driveIn;        // input gain into the compressor
    float shape1;         // first gain stage
    float shape2;         // second gain stage
    float bias;           // asymmetry of the first stage
    float midHz, midDb, midQ;
    float hiDb;           // pre-shape high shelf
    float interHp, interLp;
    float cabHp, cabResHz, cabResDb, cabNotchHz, cabNotchDb, cabLp;
    float compThrDb, compRatio, compRelMs, compMakeupDb;
    float outDb;
};

// 0 REKT  - tight metalcore rhythm/lead, boosted mids, fast clamp
// 1 ALT   - '90s alt-rock crunch, mid-forward, looser
// 2 SLO   - '80s high-gain lead, smooth and singing
// 3 CLEAN - glassy compressed clean
const AmpMode kModes[4] = {
    // driveIn shape1 shape2 bias   midHz  midDb midQ  hiDb  interHp interLp cabHp cabRes cabResDb cabNotch cabNotchDb cabLp  thr   ratio rel  makeup outDb
    { 2.30f, 11.0f, 3.40f, -0.06f,  720.f, -2.5f, 0.9f, 2.4f, 250.f, 8200.f, 96.f, 122.f, 4.2f, 470.f, -3.4f, 5400.f, -20.f, 4.2f, 45.f, 4.0f, -7.5f },
    { 1.85f,  5.60f, 2.30f,  0.00f,  900.f,  2.6f, 1.0f, 1.2f, 185.f, 7400.f, 92.f, 112.f, 3.2f, 590.f, -2.4f, 6100.f, -23.f, 3.2f, 130.f, 3.0f, -5.5f },
    { 2.05f,  7.80f, 2.70f,  0.05f,  700.f, -2.8f, 0.8f, 2.6f, 165.f, 7100.f, 88.f, 106.f, 3.6f, 545.f, -2.2f, 5700.f, -24.f, 3.6f, 95.f, 3.4f, -6.5f },
    { 0.85f,  1.35f, 1.05f,  0.00f, 1200.f,  1.2f, 0.8f, 3.0f,  95.f, 10500.f, 82.f, 100.f, 2.0f, 400.f, -1.6f, 8200.f, -30.f, 2.3f, 300.f, 14.5f, 0.0f },
};

struct Mode  // resolved per block
{
    float pre = 1.0f, s1 = 1.0f, s2 = 1.0f, bias = 0.0f;
    float compThr = -20.0f, compRatio = 4.0f, compRelMs = 60.0f, compMakeup = 1.0f;
    float out = 1.0f;
};

// ---------------------------------------------------------------------------
// Small helpers
// ---------------------------------------------------------------------------
struct EnvFollower
{
    float env = 0.0f, atk = 0.01f, rel = 0.001f;

    void setTimes(float atkMs, float relMs, float sr)
    {
        atk = 1.0f - std::exp(-1.0f / (0.001f * atkMs * sr));
        rel = 1.0f - std::exp(-1.0f / (0.001f * relMs * sr));
    }
    float process(float x)
    {
        const float a = std::fabs(x);
        env += (a > env ? atk : rel) * (a - env);
        return env;
    }
    void reset() { env = 0.0f; }
};

// Peak gate with hold and hysteresis, modelled on the Rockman Smart Gate.
struct Gate
{
    EnvFollower det;
    float gain = 0.0f;
    float open_ = 0.0f, close_ = 0.0f;
    bool  isOpen = false;
    int   hold = 0, holdMax = 0;

    void setTimes(float sr, float closeMs)
    {
        det.setTimes(0.6f, 25.0f, sr);
        open_  = 1.0f - std::exp(-1.0f / (0.0015f * sr));
        close_ = 1.0f - std::exp(-1.0f / (0.001f * closeMs * sr));
        holdMax = (int)(0.045f * sr);
    }
    float process(float x, float threshold)
    {
        const float e = det.process(x);
        if (e > threshold) { isOpen = true; hold = holdMax; }
        else if (isOpen)
        {
            if (hold > 0) --hold;
            else if (e < threshold * 0.55f) isOpen = false;
        }
        const float target = isOpen ? 1.0f : 0.0f;
        gain += (target > gain ? open_ : close_) * (target - gain);
        return x * gain;
    }
    void reset() { det.reset(); gain = 0.0f; isOpen = false; hold = 0; }
};

// Bucket-brigade style stereo chorus: two modulated taps in anti-phase.
// Base delay sits in the 20-50 ms "doubler" region the Rockman used, which is
// what gives the X100 its wide shimmer rather than a tight pedal chorus.
class RadChorus
{
public:
    void prepare(double sr)
    {
        sr_ = (float)sr;
        for (auto& d : line_) d.prepare((int)(0.06f * sr_) + 4);
        for (auto& f : wetLp_) f.setCutoff(6800.0f, sr);
        base_ = 0.022f * sr_;
        depth_ = 0.0055f * sr_;
        phase_ = 0.0f;
        lfoPhase_[0] = 0.0f;
        lfoPhase_[1] = 0.5f;
    }
    void reset()
    {
        for (auto& d : line_) d.reset();
        for (auto& f : wetLp_) f.reset();
        phase_ = 0.0f;
        lfoPhase_[0] = 0.0f; lfoPhase_[1] = 0.5f;
    }
    void setRate(float hz, float sr)
    {
        inc_ = clamp(hz / sr, 0.0f, 0.5f);
    }
    void process(float& l, float& r, float mix, float rate, float sr)
    {
        inc_ = clamp(rate / sr, 0.0f, 0.5f);
        const float dryL = l, dryR = r;
        float wet[kMaxChannels] = { 0.0f, 0.0f };
        for (int ch = 0; ch < kMaxChannels; ++ch)
        {
            lfoPhase_[ch] += inc_;
            if (lfoPhase_[ch] >= 1.0f) lfoPhase_[ch] -= 1.0f;
            // Triangle: smooth, and the same shape a BBD clock sweep gives.
            const float tri = 4.0f * std::fabs(lfoPhase_[ch] - 0.5f) - 1.0f;
            const float d = base_ + depth_ * tri;
            line_[ch].write(ch == 0 ? dryL : dryR);
            float w = line_[ch].readLinear(d);
            w = wetLp_[ch].process(w);
            wet[ch] = fastTanh(w * 1.25f) * 0.82f;
        }
        l = dryL * (1.0f - mix * 0.5f) + wet[0] * mix;
        r = dryR * (1.0f - mix * 0.5f) + wet[1] * mix;
        phase_ += 0.0f;  // kept for clarity; the LFO phases carry the state
    }

private:
    DelayLine line_[kMaxChannels];
    OnePoleLP wetLp_[kMaxChannels];
    float sr_ = 44100.0f, base_ = 970.0f, depth_ = 240.0f;
    float inc_ = 0.00001f, phase_ = 0.0f;
    float lfoPhase_[kMaxChannels] = { 0.0f, 0.5f };
};

// Keeley Halo style delay: a main tap plus a second, slightly longer and
// slowly modulated tap. The Halo control brings the second voice in, which is
// what makes the repeats bloom instead of just repeating.
class HaloDelay
{
public:
    void prepare(double sr)
    {
        sr_ = (float)sr;
        for (auto& d : line_) d.prepare((int)(1.25f * sr_) + 8);
        for (auto& f : damp_) f.setCutoff(5600.0f, sr);
        for (auto& f : lowcut_) f.setCutoff(140.0f, sr);
        modPhase_[0] = 0.0f; modPhase_[1] = 0.25f;
    }
    void reset()
    {
        for (auto& d : line_) d.reset();
        for (auto& f : damp_) f.reset();
        for (auto& f : lowcut_) f.reset();
        modPhase_[0] = 0.0f; modPhase_[1] = 0.25f;
    }
    void process(float& l, float& r, float timeMs, float fb, float halo, float mix, float sr)
    {
        const float t = clamp(timeMs * 0.001f * sr, 32.0f, (float)line_[0].maxDelay() - 8.0f);
        const float modInc = 0.33f / sr;          // slow halo drift
        const float h = clamp(halo, 0.0f, 1.0f);
        const float modDepth = h * 0.0022f * sr;  // up to ~2.2 ms
        const float fbAmt = clamp(fb, 0.0f, 0.85f);

        float in[kMaxChannels] = { l, r };
        float wet[kMaxChannels] = { 0.0f, 0.0f };

        for (int ch = 0; ch < kMaxChannels; ++ch)
        {
            // Right channel runs a hair longer for stereo spread.
            const float chScale = ch == 0 ? 1.0f : 1.013f;
            modPhase_[ch] += modInc;
            if (modPhase_[ch] >= 1.0f) modPhase_[ch] -= 1.0f;
            const float mod = std::sin(6.2831853f * modPhase_[ch]);

            const float d1 = clamp(t * chScale, 4.0f, (float)line_[ch].maxDelay() - 4.0f);
            const float d2 = clamp(t * chScale * (1.0f + 0.115f * h) + mod * modDepth,
                                   4.0f, (float)line_[ch].maxDelay() - 4.0f);

            float a = line_[ch].readLinear(d1);
            float b = line_[ch].readLinear(d2);

            const float voice = a + b * (0.55f * h);
            wet[ch] = voice;

            // Warm, slightly saturated feedback so long tails stay musical.
            float fbs = lowcut_[ch].process(damp_[ch].process(voice));
            fbs = softClip(fbs * 1.15f) * 0.87f;
            line_[ch].write(in[ch] + fbs * fbAmt);
        }

        l = in[0] + wet[0] * mix;
        r = in[1] + wet[1] * mix;
    }

private:
    DelayLine line_[kMaxChannels];
    OnePoleLP damp_[kMaxChannels];
    OnePoleHP lowcut_[kMaxChannels];
    float sr_ = 44100.0f;
    float modPhase_[kMaxChannels] = { 0.0f, 0.25f };
};

// Compact Freeverb-derived plate/hall: 8 damped combs plus 4 allpasses per
// channel, with a short pre-delay and slightly different comb lengths L/R so
// the tail is wide without sounding phasey.
class PlateReverb
{
public:
    void prepare(double sr)
    {
        sr_ = (float)sr;
        const float scale = (float)sr / 44100.0f;
        static const int combLen[8] = { 1116, 1188, 1277, 1356, 1422, 1491, 1557, 1617 };
        static const int apLen[4]   = { 556, 441, 341, 225 };
        for (int ch = 0; ch < kMaxChannels; ++ch)
        {
            for (int i = 0; i < 8; ++i)
            {
                const int len = (int)(combLen[i] * scale) + (ch == 1 ? 23 : 0);
                comb_[ch][i].prepare(len + 4);
                combLen_[ch][i] = len;
                combZ_[ch][i] = 0.0f;
            }
            for (int i = 0; i < 4; ++i)
            {
                const int len = (int)(apLen[i] * scale) + (ch == 1 ? 11 : 0);
                ap_[ch][i].prepare(len + 4);
                apLen_[ch][i] = len;
            }
            pre_[ch].prepare((int)(0.05f * sr_) + 4);
        }
    }
    void reset()
    {
        for (int ch = 0; ch < kMaxChannels; ++ch)
        {
            for (int i = 0; i < 8; ++i) { comb_[ch][i].reset(); combZ_[ch][i] = 0.0f; }
            for (int i = 0; i < 4; ++i) ap_[ch][i].reset();
            pre_[ch].reset();
        }
    }
    void process(float& l, float& r, float size, float tone, float mix, float sr)
    {
        const float fb = 0.72f + clamp(size, 0.0f, 1.0f) * 0.255f;
        const float damp = 0.18f + clamp(tone, 0.0f, 1.0f) * 0.62f;
        const float preSamples = 0.016f * sr;
        float in[kMaxChannels] = { l, r };
        float out[kMaxChannels] = { 0.0f, 0.0f };

        for (int ch = 0; ch < kMaxChannels; ++ch)
        {
            pre_[ch].write(in[ch]);
            const float x = pre_[ch].readLinear(preSamples);
            float acc = 0.0f;
            for (int i = 0; i < 8; ++i)
            {
                const float y = comb_[ch][i].readInt(combLen_[ch][i]);
                combZ_[ch][i] = y * (1.0f - damp) + combZ_[ch][i] * damp;
                comb_[ch][i].write(x * 0.15f + combZ_[ch][i] * fb);
                acc += y;
            }
            for (int i = 0; i < 4; ++i)
            {
                const float bufout = ap_[ch][i].readInt(apLen_[ch][i]);
                ap_[ch][i].write(acc + bufout * 0.5f);
                acc = bufout - acc;
            }
            out[ch] = acc;
        }
        l = in[0] + out[0] * mix;
        r = in[1] + out[1] * mix;
    }

private:
    DelayLine comb_[kMaxChannels][8];
    DelayLine ap_[kMaxChannels][4];
    DelayLine pre_[kMaxChannels];
    int   combLen_[kMaxChannels][8] = {};
    int   apLen_[kMaxChannels][4] = {};
    float combZ_[kMaxChannels][8] = {};
    float sr_ = 44100.0f;
};

// YIN style monophonic pitch detector for the strobe tuner.
class Tuner
{
public:
    void prepare(double sr)
    {
        srcSr_ = (float)sr;
        decSr_ = srcSr_ * 0.5f;
        buf_.assign(kWindow + kTauMax + 8, 0.0f);
        idx_ = 0;
        filled_ = 0;
        lp_.setCutoff(2600.0f, sr);
        decPhase_ = 0;
        sinceAnalysis_ = 0;
        hz_ = 0.0f;
        cents_ = 0.0f;
        note_ = 0;
        inTune_ = false;
        confidence_ = 0.0f;
    }
    void reset()
    {
        std::fill(buf_.begin(), buf_.end(), 0.0f);
        idx_ = 0; filled_ = 0; decPhase_ = 0; sinceAnalysis_ = 0;
        hz_ = 0.0f; cents_ = 0.0f; note_ = 0; inTune_ = false;
        lp_.reset();
    }

    // Feed one sample of the raw input. Returns true when a new estimate exists.
    bool push(float x)
    {
        const float lp = lp_.process(x);
        if (++decPhase_ < 2) return false;
        decPhase_ = 0;
        buf_[(size_t)idx_] = lp;
        idx_ = (idx_ + 1) % (int)buf_.size();
        if (filled_ < (int)buf_.size()) ++filled_;
        if (++sinceAnalysis_ < 2205) return false;  // ~100 ms between estimates
        sinceAnalysis_ = 0;
        if (filled_ < kWindow + kTauMax) return false;
        return analyze();
    }

    float hz() const { return hz_; }
    float cents() const { return cents_; }
    int   note() const { return note_; }           // 0 none, 1..12 = C..B
    bool  inTune() const { return inTune_; }

private:
    static constexpr int kWindow = 1024;
    static constexpr int kTauMax = 400;

    float at(int i) const   // i = 0 is the oldest sample
    {
        const int n = (int)buf_.size();
        int p = idx_ - (filled_ < n ? filled_ : n) + i;
        while (p < 0) p += n;
        return buf_[(size_t)(p % n)];
    }

    bool analyze()
    {
        // Most recent kWindow + kTauMax samples, oldest first: the YIN
        // difference function needs the extra kTauMax samples after the window.
        const int start = filled_ - (kWindow + kTauMax);
        float mean = 0.0f;
        for (int i = 0; i < kWindow; ++i) mean += at(start + i);
        mean /= (float)kWindow;
        float energy = 0.0f;
        for (int i = 0; i < kWindow; ++i) { const float v = at(start + i) - mean; energy += v * v; }
        energy = std::sqrt(energy / (float)kWindow);
        if (energy < 0.0016f) { hz_ = 0.0f; cents_ = 0.0f; note_ = 0; inTune_ = false; confidence_ = 0.0f; return true; }

        static float diff[kTauMax + 2];
        for (int tau = 1; tau <= kTauMax; ++tau)
        {
            float sum = 0.0f;
            for (int i = 0; i < kWindow; ++i)
            {
                const float d = at(start + i) - at(start + i + tau);
                sum += d * d;
            }
            diff[tau] = sum;
        }
        float running = 0.0f;
        diff[0] = 1.0f;
        for (int tau = 1; tau <= kTauMax; ++tau)
        {
            running += diff[tau];
            diff[tau] = running > 0.0f ? diff[tau] * (float)tau / running : 1.0f;
        }

        const int tauMin = 18;   // ~1225 Hz ceiling at 22050
        int best = -1;
        for (int tau = tauMin; tau < kTauMax; ++tau)
        {
            if (diff[tau] < 0.16f)
            {
                while (tau + 1 < kTauMax && diff[tau + 1] < diff[tau]) ++tau;
                best = tau;
                break;
            }
        }
        if (best < 0)
        {
            float minVal = 1.0f;
            for (int tau = tauMin; tau < kTauMax; ++tau)
                if (diff[tau] < minVal) { minVal = diff[tau]; best = tau; }
            if (best < 0 || minVal > 0.42f)
            {
                hz_ = 0.0f; cents_ = 0.0f; note_ = 0; inTune_ = false; confidence_ = 0.0f;
                return true;
            }
        }

        // Parabolic interpolation around the minimum.
        float betterTau = (float)best;
        if (best > 1 && best + 1 < kTauMax)
        {
            const float s0 = diff[best - 1], s1 = diff[best], s2 = diff[best + 1];
            const float denom = 2.0f * (2.0f * s1 - s2 - s0);
            if (std::fabs(denom) > 1e-9f) betterTau = (float)best + (s2 - s0) / denom;
        }
        confidence_ = clamp(1.0f - diff[best], 0.0f, 1.0f);
        if (betterTau <= 1.0f) { hz_ = 0.0f; return true; }

        const float f = decSr_ / betterTau;
        if (f < 38.0f || f > 1300.0f) { hz_ = 0.0f; cents_ = 0.0f; note_ = 0; inTune_ = false; return true; }

        hz_ = hz_ * 0.4f + f * 0.6f;   // gentle smoothing
        const float midi = 69.0f + 12.0f * std::log2(hz_ / 440.0f);
        const int nearest = (int)std::lround(midi);
        cents_ = (midi - (float)nearest) * 100.0f;
        // 0 = no note, 1..12 = C..B
        note_ = ((nearest % 12) + 12) % 12 + 1;
        inTune_ = std::fabs(cents_) < 2.0f;
        return true;
    }

    std::vector<float> buf_;
    OnePoleLP lp_;
    float srcSr_ = 44100.0f, decSr_ = 22050.0f;
    int idx_ = 0, filled_ = 0, decPhase_ = 0, sinceAnalysis_ = 0;
    float hz_ = 0.0f, cents_ = 0.0f, confidence_ = 0.0f;
    int note_ = 0;
    bool inTune_ = false;
};

} // namespace

// ---------------------------------------------------------------------------
// The plugin
// ---------------------------------------------------------------------------
class MetalDude : public mpc::Plugin
{
public:
    MetalDude() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        addParam(choiceParam("tone",   "Tone",     {"REKT", "ALT", "SLO", "CLEAN"}, 0));
        addParam(boolParam ("rad",    "Rad",      false));
        addParam(floatParam("radmix", "Rad Mix",  0.0f, 100.0f, 55.0f, "%", 0));
        addParam(floatParam("radrate","Rad Rate", 0.1f, 2.0f, 0.42f, "Hz", 2));
        addParam(floatParam("drive",  "Drive",    0.0f, 100.0f, 50.0f, "%", 0));
        addParam(floatParam("level",  "Level",   -24.0f, 12.0f, 0.0f, "dB", 1));
        addParam(boolParam ("gate",   "Gate",     true));
        addParam(floatParam("gthr",   "Gate Thr",-80.0f, -20.0f, -58.0f, "dB", 0));
        addParam(floatParam("grel",   "Gate Rel", 10.0f, 500.0f, 120.0f, "ms", 0));
        addParam(floatParam("lowcut", "Low Cut",  30.0f, 350.0f, 70.0f, "Hz", 0));
        addParam(floatParam("pres",   "Presence", 0.0f, 100.0f, 50.0f, "%", 0));
        addParam(boolParam ("tuner",  "Tuner",    true));

        addParam(boolParam ("dly",    "Delay",    false));
        addParam(logParam  ("dlytime","Dly Time", 40.0f, 900.0f, 380.0f, "ms", 0));
        addParam(floatParam("dlyfb",  "Dly Fdbk", 0.0f, 85.0f, 38.0f, "%", 0));
        addParam(floatParam("halo",   "Halo",     0.0f, 100.0f, 45.0f, "%", 0));
        addParam(floatParam("dlymix", "Dly Mix",  0.0f, 60.0f, 22.0f, "%", 0));

        addParam(boolParam ("rev",    "Reverb",   false));
        addParam(floatParam("revsize","Rev Size", 0.0f, 100.0f, 45.0f, "%", 0));
        addParam(floatParam("revtone","Rev Tone", 0.0f, 100.0f, 50.0f, "%", 0));
        addParam(floatParam("revmix", "Rev Mix",  0.0f, 60.0f, 18.0f, "%", 0));

        addParam(choiceParam("note",  "Note", {"--", "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"}, 0));
        addParam(floatParam("cents",  "Cents",   -50.0f, 50.0f, 0.0f, "ct", 1));
        addParam(floatParam("strobe", "Strobe",    0.0f, 1.0f, 0.0f, "", 2));
        addParam(boolParam ("intune", "In Tune",  false));

        if (numParams() != kNumParams) mpc::log("MetalDude: parameter count mismatch");

        // Presets: the four voices plus a Halo lead.
        std::vector<float> base;
        for (int i = 0; i < numParams(); ++i) base.push_back(get(i));
        auto set = [&base](int i, float v) { base[(size_t)i] = v; };

        set(kTone, 0.0f); set(kDrive, 62.0f); set(kGateOn, 1.0f); set(kGateThr, -54.0f);
        set(kPresence, 55.0f); set(kLowCut, 85.0f);
        addProgram("REKT", base);

        set(kTone, 1.0f); set(kDrive, 54.0f); set(kGateThr, -58.0f); set(kLowCut, 70.0f);
        set(kPresence, 52.0f);
        addProgram("ALT", base);

        set(kTone, 2.0f); set(kDrive, 56.0f); set(kGateThr, -60.0f); set(kLowCut, 62.0f);
        set(kRad, 1.0f); set(kRadMix, 50.0f); set(kPresence, 58.0f);
        addProgram("SLO", base);

        set(kTone, 3.0f); set(kDrive, 26.0f); set(kGateThr, -64.0f); set(kLowCut, 55.0f);
        set(kRad, 1.0f); set(kRadMix, 45.0f); set(kRevOn, 1.0f); set(kRevMix, 20.0f);
        set(kPresence, 48.0f);
        addProgram("CLEAN", base);

        set(kTone, 2.0f); set(kDrive, 60.0f); set(kDlyOn, 1.0f); set(kDlyTime, 420.0f);
        set(kDlyMix, 26.0f); set(kHalo, 62.0f); set(kDlyFb, 42.0f);
        set(kRevOn, 1.0f); set(kRevMix, 26.0f); set(kRevSize, 62.0f);
        addProgram("HALO LEAD", base);
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        sr_ = (float)sampleRate;
        chorus_.prepare(sampleRate);
        delay_.prepare(sampleRate);
        reverb_.prepare(sampleRate);
        tuner_.prepare(sampleRate);
        lowCut_[0].setCoeffs(BiquadCoeffs::highpass(sr_, get(kLowCut), 0.7f));
        lowCut_[1].setCoeffs(BiquadCoeffs::highpass(sr_, get(kLowCut), 0.7f));

        gate_.setTimes(sr_, get(kGateRel));
        gate_.reset();
        compEnv_.setTimes(4.0f, 80.0f, sr_);
        compGain_ = 1.0f;

        for (int ch = 0; ch < 2; ++ch)
        {
            for (auto* f : { &chDc_[ch], &ampDc_[ch] }) f->prepare(sr_);
        }
        masterGain_ = dbToGain(get(kLevel));
        cachedTone_ = -1.0f;
        cachedPres_ = -1.0f;
        cachedLowCut_ = -1.0f;
        strobePhase_ = 0.0f;
        uiCounter_ = 0;
        reset();
    }

    void reset() override
    {
        chorus_.reset();
        delay_.reset();
        reverb_.reset();
        tuner_.reset();
        gate_.reset();
        for (int ch = 0; ch < 2; ++ch)
        {
            lowCut_[ch].reset();
            for (auto& b : eq_[ch]) b.reset();
            chDc_[ch].reset();
            ampDc_[ch].reset();
        }
        compEnv_.reset();
        compGain_ = 1.0f;
        masterGain_ = dbToGain(get(kLevel));
        strobePhase_ = 0.0f;
    }

    void process(mpc::ProcessContext& ctx) override
    {
        const int n = ctx.numFrames;
        if (n <= 0) return;

        const int nIn = ctx.numInputs;
        const int nOut = ctx.numOutputs;
        if (nOut <= 0) return;

        const float* inL = (ctx.inputs && nIn > 0 && ctx.inputs[0]) ? ctx.inputs[0] : nullptr;
        const float* inR = (ctx.inputs && nIn > 1 && ctx.inputs[1]) ? ctx.inputs[1] : inL;
        float* outL = ctx.outputs[0];
        float* outR = (nOut > 1 && ctx.outputs[1]) ? ctx.outputs[1] : outL;

        const int tone = clamp(getInt(kTone), 0, 3);
        const float drive = clamp(get(kDrive), 0.0f, 100.0f) * 0.01f;
        const float pres = clamp(get(kPresence), 0.0f, 100.0f) * 0.01f;
        const float lowCut = clamp(get(kLowCut), 30.0f, 350.0f);
        const bool gateOn = getBool(kGateOn);
        const float gateThr = dbToGain(clamp(get(kGateThr), -80.0f, -20.0f));
        const bool radOn = getBool(kRad);
        const float radMix = clamp(get(kRadMix), 0.0f, 100.0f) * 0.01f;
        const float radRate = clamp(get(kRadRate), 0.1f, 2.0f);
        const bool dlyOn = getBool(kDlyOn);
        const bool revOn = getBool(kRevOn);
        const float level = dbToGain(clamp(get(kLevel), -24.0f, 12.0f));
        const bool tunerOn = getBool(kTunerOn);

        if (std::fabs(get(kGateRel) - cachedGateRel_) > 0.01f)
        {
            cachedGateRel_ = get(kGateRel);
            gate_.setTimes(sr_, cachedGateRel_);
        }

        // Resolve the voice and refresh the fixed filters when anything moves.
        Mode md;
        {
            const AmpMode& m = kModes[tone];
            md.pre = m.driveIn * (0.55f + drive * 1.10f);
            md.s1 = m.shape1;
            md.s2 = m.shape2;
            md.bias = m.bias;
            md.compThr = m.compThrDb;
            md.compRatio = m.compRatio;
            md.compRelMs = m.compRelMs;
            md.compMakeup = dbToGain(m.compMakeupDb);
            md.out = dbToGain(m.outDb);
        }
        compEnv_.setTimes(4.0f, md.compRelMs, sr_);

        if (tone != (int)cachedTone_ || std::fabs(pres - cachedPres_) > 0.001f)
        {
            cachedTone_ = (float)tone;
            cachedPres_ = pres;
            updateAmpEq(tone, pres);
        }
        if (std::fabs(lowCut - cachedLowCut_) > 0.5f)
        {
            cachedLowCut_ = lowCut;
            lowCut_[0].setCoeffs(BiquadCoeffs::highpass(sr_, lowCut, 0.7f));
            lowCut_[1].setCoeffs(BiquadCoeffs::highpass(sr_, lowCut, 0.7f));
        }

        const float driveCompThr = md.compThr - drive * 6.0f;   // more input gain, more squash

        for (int i = 0; i < n; ++i)
        {
            float l = inL ? inL[i] : 0.0f;
            float r = inR ? inR[i] : 0.0f;

            if (tunerOn) tuner_.push(0.5f * (l + r));

            // ---- gate -----------------------------------------------------
            if (gateOn)
            {
                gate_.process(0.5f * (l + r), gateThr);
                l *= gate_.gain;
                r *= gate_.gain;
            }

            // ---- amp voice -------------------------------------------------
            float aL = lowCut_[0].process(l);
            float aR = lowCut_[1].process(r);
            aL *= md.pre;
            aR *= md.pre;

            aL = eq_[0][0].process(aL); aR = eq_[1][0].process(aR);   // mid
            aL = eq_[0][1].process(aL); aR = eq_[1][1].process(aR);   // high shelf

            // compressor (stereo linked, control rate every 16 samples)
            {
                const float det = mpc::dsp::clamp(std::fabs(aL) > std::fabs(aR) ? std::fabs(aL) : std::fabs(aR), 0.0f, 8.0f);
                compEnv_.process(det);
                if ((i & 15) == 0)
                {
                    const float envDb = 20.0f * std::log10(compEnv_.env + 1e-9f);
                    float over = envDb - driveCompThr;
                    if (over < 0.0f) over = 0.0f;
                    const float gr = over * (1.0f - 1.0f / md.compRatio);
                    compTarget_ = dbToGain(-gr) * md.compMakeup;
                }
                const float c = 0.35f;
                compGain_ += c * (compTarget_ - compGain_);
                aL *= compGain_;
                aR *= compGain_;
            }

            const float biasN = fastTanh(md.bias);
            aL = fastTanh(aL * md.s1 + md.bias) - biasN;
            aR = fastTanh(aR * md.s1 + md.bias) - biasN;
            aL = eq_[0][2].process(aL); aR = eq_[1][2].process(aR);   // interstage HP
            aL = eq_[0][3].process(aL); aR = eq_[1][3].process(aR);   // interstage LP
            aL = fastTanh(aL * md.s2);
            aR = fastTanh(aR * md.s2);

            // ---- cabinet + presence ---------------------------------------
            aL = eq_[0][4].process(aL); aR = eq_[1][4].process(aR);   // cab HP
            aL = eq_[0][5].process(aL); aR = eq_[1][5].process(aR);   // cab resonance
            aL = eq_[0][6].process(aL); aR = eq_[1][6].process(aR);   // cab notch
            aL = eq_[0][7].process(aL); aR = eq_[1][7].process(aR);   // cab LP 1
            aL = eq_[0][8].process(aL); aR = eq_[1][8].process(aR);   // cab LP 2
            aL = eq_[0][9].process(aL); aR = eq_[1][9].process(aR);   // presence
            aL = ampDc_[0].process(aL) * md.out;
            aR = ampDc_[1].process(aR) * md.out;

            l = aL;
            r = aR;

            // ---- RAD chorus ------------------------------------------------
            if (radOn) chorus_.process(l, r, radMix, radRate, sr_);
            if (dlyOn)
                delay_.process(l, r, clamp(get(kDlyTime), 40.0f, 900.0f),
                               clamp(get(kDlyFb), 0.0f, 85.0f) * 0.01f,
                               clamp(get(kHalo), 0.0f, 100.0f) * 0.01f,
                               clamp(get(kDlyMix), 0.0f, 60.0f) * 0.01f, sr_);
            if (revOn)
                reverb_.process(l, r,
                                clamp(get(kRevSize), 0.0f, 100.0f) * 0.01f,
                                clamp(get(kRevTone), 0.0f, 100.0f) * 0.01f,
                                clamp(get(kRevMix), 0.0f, 60.0f) * 0.01f, sr_);

            l = chDc_[0].process(l) * level;
            r = chDc_[1].process(r) * level;
            outL[i] = l;
            if (nOut > 1) outR[i] = r;

            // strobe phase for the tuner display
            if (tunerOn)
            {
                const float c = tuner_.cents();
                if (std::fabs(c) > 0.8f) strobePhase_ += c * 0.03f / sr_;
                if (strobePhase_ >= 1.0f) strobePhase_ -= std::floor(strobePhase_);
                if (strobePhase_ < 0.0f) strobePhase_ += 1.0f;
            }
        }

        masterGain_ = level;

        // ---- readouts ------------------------------------------------------
        if (tunerOn)
        {
            uiCounter_ += n;
            if (uiCounter_ >= 1024)
            {
                uiCounter_ = 0;
                setNormalised(kNote, (float)tuner_.note() / 12.0f);
                set(kCents, tuner_.cents());
                setNormalised(kStrobe, strobePhase_);
                setNormalised(kInTune, tuner_.inTune() ? 1.0f : 0.0f);
            }
        }
    }

    void parameterChanged(int index, float plainValue) override
    {
        if (index == kLevel) masterGain_ = dbToGain(plainValue);
        if (index == kGateRel) gate_.setTimes(sr_, clamp(plainValue, 10.0f, 500.0f));
    }

private:
    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo info;
        info.name = "MetalDude";
        info.vendor = "Doctor Disco";
        info.uniqueId = MPC_FOURCC('D', 'd', 'M', 'd');
        info.version = 1000;
        info.isInstrument = false;
        info.numInputs = 2;
        info.numOutputs = 2;
        info.tailSamples = 1;
        return info;
    }

    void updateAmpEq(int tone, float presence)
    {
        const AmpMode& m = kModes[tone];
        for (int ch = 0; ch < 2; ++ch)
        {
            eq_[ch][0].setCoeffs(BiquadCoeffs::peak(sr_, m.midHz, m.midQ, m.midDb));
            eq_[ch][1].setCoeffs(BiquadCoeffs::highShelf(sr_, 3200.0f, 0.7f, m.hiDb));
            eq_[ch][2].setCoeffs(BiquadCoeffs::highpass(sr_, m.interHp, 0.8f));
            eq_[ch][3].setCoeffs(BiquadCoeffs::lowpass(sr_, m.interLp, 0.75f));
            eq_[ch][4].setCoeffs(BiquadCoeffs::highpass(sr_, m.cabHp, 0.7f));
            eq_[ch][5].setCoeffs(BiquadCoeffs::peak(sr_, m.cabResHz, 1.1f, m.cabResDb));
            eq_[ch][6].setCoeffs(BiquadCoeffs::peak(sr_, m.cabNotchHz, 1.2f, m.cabNotchDb));
            eq_[ch][7].setCoeffs(BiquadCoeffs::lowpass(sr_, m.cabLp, 0.72f));
            eq_[ch][8].setCoeffs(BiquadCoeffs::lowpass(sr_, m.cabLp * 1.15f, 0.6f));
            eq_[ch][9].setCoeffs(BiquadCoeffs::highShelf(sr_, 2600.0f, 0.7f, (presence - 0.5f) * 9.0f));
        }
    }

    float sr_ = 44100.0f;
    Gate gate_;
    EnvFollower compEnv_;
    RadChorus chorus_;
    HaloDelay delay_;
    PlateReverb reverb_;
    Tuner tuner_;

    Biquad lowCut_[kMaxChannels];
    Biquad eq_[kMaxChannels][10];
    DCBlocker chDc_[kMaxChannels];
    DCBlocker ampDc_[kMaxChannels];

    float compGain_ = 1.0f, compTarget_ = 1.0f, masterGain_ = 1.0f;
    float cachedTone_ = -1.0f, cachedPres_ = -1.0f, cachedLowCut_ = -1.0f, cachedGateRel_ = -1.0f;
    float strobePhase_ = 0.0f;
    int   uiCounter_ = 0;
};

MPC_PLUGIN_ENTRY(MetalDude)
