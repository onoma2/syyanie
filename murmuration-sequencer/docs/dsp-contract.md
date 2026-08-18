# Murmuration Sequencer DSP contract

The project has two implementations: a portable C++ engine for Teensy 4.1 and
a JavaScript AudioWorklet for browser auditioning. They share musical behavior
and parameter ranges, not sample-identical output.

## Audio

- Sample rate: supplied by the host; 44.1 kHz is the Teensy target.
- Processing: mono input to stereo output. Stereo sources are summed before DSP.
- Every continuous control is smoothed to avoid zipper noise.
- `mix = 0` is dry input; `mix = 1` is the fully processed signal.
- Output must stay finite and pass through a soft limiter.

## Clock

- Range: 30–240 BPM.
- Eight steps per cycle, one eighth-note per step.
- Parameter changes do not reset phase unless explicitly requested.

## Murmuration

Three delayed voices orbit around the input.

- `delayMs`: 5–600 ms base delay.
- `delaySpreadMs`: 0–200 ms separation between voices.
- `feedback`: 0–0.92, filtered and limited in the feedback path.
- `shiftHz`: 0–240 Hz maximum inharmonic frequency displacement.
- `convergence`: 0–1. At 1 the voices converge to the selected consonant
  interval; at 0 they use opposing, inharmonic frequency shifts.
- `consonance`: unison, fifth, or octave.
- `motion`: 0–1 controls the speed and depth of the orbit.

The engine does not assume a pitched source. Unison is meaningful for every
signal. Fifth and octave preserve spectral ratios on tonal/polyphonic input;
noise and percussion produce related textures rather than detected notes.

## Phrygian

The incoming signal is transposed relative to itself. No pitch detector or
absolute root note is used.

- Step intervals in semitones: `0, 1, 3, 5, 7, 8, 10, 12`.
- `direction`: forward, reverse, or ping-pong.
- `glide`: 0–1, from hard steps to near-continuous movement.
- `gate`: 0.05–1 controls the wet envelope within a step.
- Pitch shifting uses two crossfaded delay read heads.

## Safety

- Feedback is high-pass and low-pass filtered before recirculation.
- Feedback gain is clamped below unity.
- Non-finite samples are replaced with silence.
- A soft limiter protects browser output and the O_C T4.1 audio DAC.
