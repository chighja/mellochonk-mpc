# MelloChonk (BIG1990)

A tape-replay keyboard for the Akai MPC, built from four Mellotron tapes: **Choir**, **Cello**, **Flute** and **Violins**. Charcoal panel, cream legends, three pages (TAPE, FX 1, FX 2).

## Sound engine
- **Tapes:** 35 notes per tape (G2 to F5), nearest-note resampling outside that range, 4-point Hermite interpolation. The tapes have no sustain loops, so a held note crossfades its tail back into earlier tape (equal power). **Loop / One Shot** switches that off.
- **Poly** 1 to 40 voices. **Level**, **Tune**, **Bend Range**, **Sample Start**, **Cutoff**.
- **Key Noise** with separate **Key On** / **Key Off** switches: eight click samples per tape, picked at random.
- **Clean** (rumble high-pass and a gentle high-frequency cut), **Formant** (peak plus tilt, bipolar), **Age** (wow, flutter and drift per voice).
- **Amp:** Attack, Release, Vel > Amp. **Vibrato:** Speed, MW Vib, AT Vib (mod wheel and channel aftertouch).
- **FX 1:** compressor (Threshold, Ratio, Attack, Release, Gain), 4-band EQ, **Flavour** (Radio / Phone / Tape with Depth, Distortion, Noise, Flutter).
- **FX 2:** delay (Time, L:R, Feedback, Mix) and a spring-style reverb (Pre-Delay, Time, Lo Cut, Diffusion, Width, Mix).

## Programs (30)
Choirs, Strings, Flutes, Pads, Tape and Cinematic, level-matched. Program Change or CC 3 selects a program.

## Samples
The tape recordings (Content/) are not in this repository. `tools/prep.py` turns a folder of Mellotron note WAVs into the Content/ layout (level match, DC removal, loop points, `tapes.txt`). The release zips include the samples the plugin was built with.

The samples load in the background when the plugin opens (about 84 MB), so the first notes can be silent for a moment.

## Install
Copy the "BIG1990 - VST - MelloChonk" folder into a "VST2 Plugins" folder on your MPC drive. MPC OS 3.10.1 or later with External plugins enabled. Instrument: does not run on the MPC Sample.

## Build
Copy this folder to `plugins/MelloChonk` in the MPC Plugin SDK, add a `Content/` folder, and run `python3 tools/build.py plugins/MelloChonk --target all`.

## 1.0.0
First release.
