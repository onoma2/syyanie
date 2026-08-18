# Verification

## Automated checks

Run all checks with:

```bash
./scripts/test.sh
```

The suite performs:

- C++17 compilation with warnings treated as errors;
- native clock, interval, delay, bypass, feedback, finite-output, and
  allocation tests;
- Teensy AudioStream adapter compilation against the real portable core and
  minimal host stubs;
- standalone `.ino` syntax compilation against the same API;
- eight browser structure and DSP-contract tests.

The C++ suite also passes AddressSanitizer and UndefinedBehaviorSanitizer.
LeakSanitizer is disabled in this sandbox because it cannot operate under
ptrace.

## Resource model

At 44.1 kHz the shared C++ delay ring reserves approximately 1.07 seconds:
about 47,200 float samples, or 189 kB. Hilbert state and the Teensy adapter's
three 128-sample float blocks add less than 2 kB. The browser uses a longer
1.35-second ring.

The process functions allocate no heap memory. Core storage is reserved by
`prepare()`. The Teensy adapter only requests its two output audio blocks from
the Teensy Audio Library pool.

## Environment limitations

This environment has `g++` and Python, but no CMake, Node, Teensyduino,
Arduino CLI, or PlatformIO. Firefox is installed as a confined snap and cannot
start headlessly inside the sandbox. Static browser tests and local HTTP asset
checks pass, but microphone/audio playback requires opening the simulator in a
normal desktop browser.

A real Teensy 4.1 build and hardware measurements remain device checks:

- compile with the installed Teensy Audio Library;
- inspect `status` for current/maximum Audio CPU and memory;
- verify I2S2 input/output on O_C T4.1;
- test feedback at low monitor gain before increasing it.
