# Murmuration Sequencer

An experimental real-time audio sequencer for Teensy 4.1 / O_C T4.1 with a
browser simulator.

It processes incoming sound rather than triggering samples. The two targets
share controls and musical rules, while using separate DSP implementations.

## Modes

### Murmuration

Three delayed voices move around the input. Filtered feedback, frequency
displacement, and slowly changing convergence create buzzing and beating.
The voices periodically meet at unison, fifth, or octave before separating
into inharmonic motion.

### Phrygian

The input is shifted through the relative Phrygian intervals:

```text
0, 1, 3, 5, 7, 8, 10, 12 semitones
```

No pitch detection is required. The scale is relative to the incoming sound,
so voices, chords, percussion, and noise can all be processed.

## Layout

- `core/` — portable C++17 DSP and sequencer state.
- `teensy/` — Teensy Audio Library adapter and O_C T4.1 I2S2 sketch.
- `web/` — zero-build Web Audio simulator.
- `tests/` — native DSP and browser contract tests.
- `docs/dsp-contract.md` — shared behavior and parameter contract.

## Browser

Serve the repository over HTTP:

```bash
python3 -m http.server 4173
```

Open `http://localhost:4173/web/`. Press Start Audio, then choose the test
source, a local audio file, or microphone input. Microphone access requires
localhost or HTTPS and a user gesture.

Use headphones at low volume. Feedback is limited, but resonant settings can
still sound intense.

## Native DSP tests

The test binary only needs a C++17 compiler:

```bash
./scripts/test.sh
```

## Teensy 4.1

Open `teensy/MurmurationSequencer/MurmurationSequencer.ino` in Teensyduino.
Select Teensy 4.1 and build with the Teensy Audio Library installed. The sketch
uses the O_C T4.1 `AudioInputI2S2` and `AudioOutputI2S2` path and exposes
parameters over USB Serial.

The local O_C T4.1 hardware repository does not include Phazerville firmware,
so this project provides a standalone sketch rather than a Phazerville applet.
See `teensy/README.md` for commands and wiring assumptions.

## Signal safety

Start with low monitor gain. The engine clamps feedback below unity, filters
the feedback loop, replaces invalid samples with silence, and applies a soft
limiter. Bypass remains available in both targets.
