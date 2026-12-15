# MetalGuy

A Rockman X100 style insert effect for the **Akai MPC Key 37 (Gen 1)** standalone mode (native VST2 `.so`, ARM Linux).
Freestanding build: no libc, no external dependencies.

## Signal chain

`Hi-Z comp > Gate > Compressor > Octaver > Boost > Amp > Cab > RAD chorus > Halo delay > WET reverb`

The strobe tuner taps the signal after the Hi-Z stage and mutes the output while it is on.
Every effect has its own on/off button.

| Section | What it is |
|---|---|
| Amps | **REKT** (modern rectifier), **ALT** (90s crunch), **SLO** (80s lead), **CLEAN**. Each has its own filter-based speaker-cab simulation (not an IR). AMP and CAB can each be switched off. |
| Hi-Z | Compensates for the MPC's missing instrument-level input (restores the top end a loaded pickup loses), plus In Gain. |
| Gate | Look-ahead noise gate with threshold and release. |
| Compressor | One knob (threshold, ratio and make-up move together). |
| Octaver | Exactly three levels: **Dry**, **Octave Down**, **Octave Up**. Modes POLY (polyphonic), CLASSIC (OC-5 style flip-flop/rectifier), DRIVE. |
| Boost | EP-booster style, with EP and TIGHT voicings. |
| RAD | Rockman style stereo chorus. |
| Delay | Keeley Halo style dual-voice delay. |
| Reverb | Neunaber WET v3 style plate with Depth, Mix and **Tone** (darker to brighter). |
| Tuner | Strobe display, sub-cent resolution. |

## Install

1. Download `release/MetalGuy-1.0.0.zip` (or `MetalGuy-1.0.0-mpc-sdk.zip`, the single-folder format open-mpc uses) and unzip it.
2. Copy the `VST2 Plugins/Doctor Disco - VST - MetalGuy` folder into the `VST2 Plugins` folder on your MPC's storage, following the same layout as your other external plugins.
3. Restart the MPC and add **MetalGuy** as an insert.

## Build

Needs clang + lld. `./build.sh` builds ARM32 and ARM64 `.so` files and a native test library; `python3 tests/run_tests.py` runs the DSP tests (numpy/scipy); `python3 tools/package.py` builds the release zip.

## Honest status

- **Not tested on real hardware.** The DSP was tested only in a native test host (52 automated checks: pitch accuracy, levels, gate, tuner accuracy, stability fuzz). Nobody has listened to the tones yet, so expect to tweak voicings by ear.
- The plugin folder layout, `plugin.json`, and skin/Q-Link JSON are modeled on an earlier working plugin, not verified against an official spec, and no `version.xml` is included. The open-mpc catalog tooling generates its own packaging and may need adjustments.
- The strobe display refresh depends on how often the MPC polls parameters.
- The octaver uses time-domain pitch shifting: good on chords, slightly artifacty on the lowest notes.
- Which ARM variant the Key 37 Gen 1 loads (32-bit vs 64-bit) is assumed; both are included.

MIT licensed.
