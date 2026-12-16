# MetalGuy

A Rockman X100 style insert effect for the **Akai MPC Key 37 (Gen 1)** standalone mode (native VST2 `.so`, ARM Linux).
Freestanding build: no libc, no external dependencies.

## Signal chain

`Hi-Z > Gate > Compressor > Octaver > Boost > Amp > Cab > RAD chorus > Halo delay > WET reverb`

The strobe tuner taps the signal after the Hi-Z EQ and mutes the output while it is on.

The screen uses three tabs (**AMP** with the tuner, **TONE + FX**, **PEDALS**); a fourth tab does not open on a Key 37.

| Section | What it is |
|---|---|
| Amps | **REKT** (Rectifier, modern metalcore), **ALT** (Mesa + Marshall alt rock), **SLO** (Soldano SLO 100 lead), **CLEAN** (Rockman X100 CLN2). Gain stages run 4x oversampled. Each has a filter-based speaker-cab simulation (not an IR). |
| Hi-Z | Adds instrument-level gain and restores the top end a pickup loses into a line input. |
| Gate | Look-ahead noise gate with threshold and release. |
| Compressor | One knob (threshold, ratio and make-up move together). |
| Octaver | **Dry**, **Octave Down**, **Octave Up**. Modes POLY, CLASSIC (OC-5 style), DRIVE (Turbo RAT style distortion with Dist, Filter, Level and its own Gate). |
| Boost | Horizon Devices Precision Drive style: Volume, Drive, Attack, Bright and its own Gate. |
| RAD | Rockman style stereo chorus. |
| Delay | Keeley Halo style dual-voice delay. |
| Reverb | Neunaber WET v3 style plate with Depth, Mix and Tone. |
| Tuner | Strobe display on the AMP page. |

## Install

1. Download `release/MetalGuy-1.1.0.zip` (or `MetalGuy-1.1.0-mpc-sdk.zip`, the single-folder format open-mpc uses) and unzip it.
2. Copy the `VST2 Plugins/Doctor Disco - VST - MetalGuy` folder into the `VST2 Plugins` folder on your MPC's storage, following the same layout as your other external plugins.
3. Restart the MPC and add **MetalGuy** as an insert.

## Build

Needs clang + lld. `./build.sh` builds ARM32 and ARM64 `.so` files and a native test library; `python3 tests/run_tests.py` runs the DSP tests (numpy/scipy); `python3 tools/package.py` builds the release zip.

## Honest status

- **Not tested on real hardware.** The DSP was tested only in a native test host (63 automated checks: pitch accuracy, levels, gate, tuner accuracy, stability fuzz). Nobody has listened to the tones yet, so expect to tweak voicings by ear.
- The plugin folder layout, `plugin.json`, and skin/Q-Link JSON are modeled on an earlier working plugin, not verified against an official spec, and no `version.xml` is included. The open-mpc catalog tooling generates its own packaging and may need adjustments.
- The strobe display refresh depends on how often the MPC polls parameters.
- The octaver uses time-domain pitch shifting: good on chords, slightly artifacty on the lowest notes.
- Which ARM variant the Key 37 Gen 1 loads (32-bit vs 64-bit) is assumed; both are included.

MIT licensed.
