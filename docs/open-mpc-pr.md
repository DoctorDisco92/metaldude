# PR title
Add MetalGuy (effect, tested on MPC Key 37)

# PR body

## What and why
Adds `catalog/plugins/metalguy.json`: MetalGuy, a guitar insert effect for the MPC Key 37 (Gen 1) and other MPCs, in the style of a Rockman X100. Four amp voices (REKT, ALT, SLO, CLEAN) through a modeled oversized 4x12 cab (V30 and Greenback style blend), Hi-Z input compensation, noise gate, one-knob compressor, octaver (Dry / Down / Up, with Angry Orange and Super Rodent style distortion modes, each with its own gate), Precision Drive style boost, stereo chorus, dual-voice delay, plate reverb with a Tone knob, and a strobe tuner. MIT, source in the repo. No ROMs, samples or third-party content.

**Testing.** 74 automated DSP checks pass in a native test host, and the author tested 1.1.0 on an MPC Key 37; 1.2.0 is awaiting a hardware test (see `tested.json`). No other MPC models have been tried.

Distribution: the release carries only `MetalGuy-1.2.0-mpc-sdk.zip` (one `Doctor Disco - VST - MetalGuy/` folder with `plugin.json`, `version.xml`, `VST/` with arm32 and arm64 builds, `Plugin Skins/`, `Q-Links.json`), so the entry has no `asset_pattern` and the catalog converts it. The binaries are freestanding (no libc, no NEEDED libraries) and build from `src/metalguy.cpp` with `build.sh`.

Naming and branding: the name and skin art are original (MetalGuy logo, generic stamped labels). "Rockman X100 style" appears only as a description in the summary. No manufacturer logos are in the skin or screenshot. Pedal and amp references appear only as style descriptions. The screenshot is an offline render of the skin, not a device capture (knobs are placeholders), and is pinned to a commit.

## Checks
- [x] Offline: native DSP tests (`tests/run_tests.py`, 74 checks) and an offline skin render
- [x] Device-tested by the author on an MPC Key 37
- [ ] `catalog_check.py --catalog` has not been re-run for 1.2.0 (leaving this to CI)
- [x] No manufacturer logos in the skin art, screenshot or plugin name
- [x] `style` is `multi-fx`; 8 tags from `catalog/tags.json`
- [x] One entry, screenshot pinned to a commit

SHA-256 of `MetalGuy-1.2.0-mpc-sdk.zip` (the release asset): `cb39b720ab78cb3025b7a6f4295e8a0a379b616cb064cb1756b49d4ff1302928`
