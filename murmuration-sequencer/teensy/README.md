# Teensy 4.1 / O_C T4.1 integration

This directory is an Arduino 1.5-format library for the Teensy Audio Library.
It has no Phazerville dependency. The `MurmurationT41` example receives stereo
audio through `AudioInputI2S2`, sums it to mono, runs the portable DSP engine,
and sends the engine's stereo output through `AudioOutputI2S2`.

## Layout

- `src/MurmurationEngineApi.h`: stable interface used by the AudioStream node.
- `src/MurmurationPortableAdapter.h`: binding to the portable engine.
- `src/MurmurationAudioStream.{h,cpp}`: two-input, two-output AudioStream node.
- `examples/MurmurationT41/MurmurationT41.ino`: complete serial-controlled
  Teensy 4.1 sketch.
- `library.properties` and `keywords.txt`: Arduino/Teensyduino metadata.

Install both `core/` and `teensy/` as Arduino libraries (for example, symlink
them into `Arduino/libraries/MurmurationSequencerCore` and
`Arduino/libraries/MurmurationSequencerTeensy`). Select **Teensy 4.1** and
build the `MurmurationT41` example.

## Portable engine integration

`MurmurationPortableAdapter.h` uses the public `<murmuration/Engine.h>`
wrapper supplied by `core/`:

```cpp
namespace murmuration {
enum class Mode { Murmuration, Phrygian };
enum class Consonance { Unison, Fifth, Octave };
enum class Direction { Forward, Reverse, PingPong };

struct Parameters {
  Mode mode;
  Consonance consonance;
  Direction direction;
  float bpm, mix, delayMs, delaySpreadMs, feedback, shiftHz;
  float convergence, motion, glide, gate;
  bool bypass;
};

class Engine {
 public:
  bool prepare(float sampleRate, uint16_t maximumBlockSize);
  void setParameters(const Parameters&);
  void reset();
  void process(const float* monoInput, float* leftOutput,
               float* rightOutput, uint16_t frameCount);
};
}
```

If the header is installed elsewhere, define
`MURMURATION_PORTABLE_ENGINE_HEADER` to an include token before including
`MurmurationPortableAdapter.h`. The AudioStream node itself depends solely on
`EngineAdapter`.

The portable engine must:

- accept 44.1 kHz and blocks of `AUDIO_BLOCK_SAMPLES` frames;
- perform all required control smoothing, wet/dry mixing, bypass transition,
  feedback filtering/clamping, and final soft limiting;
- produce finite normalized floating-point samples;
- reserve all delay lines and work memory in `prepare()` and perform no heap
  allocation, locking, logging, or blocking inside the other audio-thread
  calls; and
- tolerate parameter updates without resetting clock phase. `reset()` is the
  only explicit phase/state reset.

Parameter setters and reset requests from `loop()` are copied into a small
interrupt-protected mailbox. The portable engine is touched only from
`AudioStream::update()`, so it does not need to be thread-safe.

## Audio hardware

The sketch deliberately uses the Teensy 4.x secondary I2S peripheral
(`AudioInputI2S2` / `AudioOutputI2S2`) required by the O_C T4.1 path. Connect
the O_C T4.1 audio hardware or an external codec to the Teensy 4.1 I2S2 pins
according to that hardware's schematic and configure its analog levels
separately. No SGTL5000 control object is instantiated because the standard
Teensy Audio Shield is an I2S1 device.

`AudioMemory(80)` is a conservative starting point. Use `status` while running
representative material, then tune the pool with margin above the reported
maximum. The adapter itself owns three fixed 128-sample float buffers. Its
audio update allocates only the two Teensy output `audio_block_t` objects.

## Serial commands

Open the USB serial port at 115200 baud. Commands are one per line:

```text
mode murmuration|phrygian
bpm 30..240
mix 0..1
delay 5..600
spread 0..200
feedback 0..0.92
shift 0..240
convergence 0..1
motion 0..1
consonance unison|fifth|octave
direction forward|reverse|pingpong
glide 0..1
gate 0.05..1
bypass on|off
reset
status
cpu-reset
help
```

`status` prints every parameter plus current/maximum Teensy Audio CPU usage and
audio-block memory usage. `cpu-reset` clears both high-water marks.

## Host-side static check

When Teensyduino is unavailable, the adapter can be compiled against the real
portable core and minimal Teensy API stubs:

```sh
g++ -std=c++17 -Wall -Wextra -Werror -pedantic \
  -Icore -Iteensy/tests/stubs -Iteensy/src \
  core/dsp_engine.cpp teensy/src/MurmurationAudioStream.cpp \
  teensy/tests/static_compile.cpp \
  -o /tmp/murmuration_teensy_static
g++ -x c++ -std=c++17 -Wall -Wextra -Werror -pedantic \
  -Icore -Iteensy/tests/stubs -Iteensy/src \
  -c teensy/examples/MurmurationT41/MurmurationT41.ino \
  -o /tmp/MurmurationT41.o
```

This catches C++ and assumed-interface drift, but it does not replace a build
with the Teensy Audio Library or a hardware test of I2S2 pin routing.
