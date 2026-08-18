#pragma once

#include <stddef.h>
#include <stdint.h>

namespace murmuration_teensy {

enum class Mode : uint8_t {
  Murmuration,
  Phrygian,
};

enum class Consonance : uint8_t {
  Unison,
  Fifth,
  Octave,
};

enum class Direction : uint8_t {
  Forward,
  Reverse,
  PingPong,
};

struct Parameters {
  Mode mode = Mode::Murmuration;
  Consonance consonance = Consonance::Unison;
  Direction direction = Direction::Forward;

  float bpm = 120.0f;
  float mix = 0.5f;
  float delayMs = 180.0f;
  float delaySpreadMs = 35.0f;
  float feedback = 0.35f;
  float shiftHz = 45.0f;
  float convergence = 0.5f;
  float motion = 0.5f;
  float glide = 0.25f;
  float gate = 0.8f;
  bool bypass = false;
};

// Narrow boundary between the Teensy Audio Library and the portable DSP core.
// Calls to setParameters(), reset(), and process() are made only by the audio
// update interrupt.
class EngineAdapter {
 public:
  virtual ~EngineAdapter() = default;

  virtual bool prepare(float sampleRate, uint16_t maximumBlockSize) = 0;
  virtual void setParameters(const Parameters& parameters) = 0;
  virtual void reset() = 0;
  virtual void process(const float* monoInput,
                       float* leftOutput,
                       float* rightOutput,
                       uint16_t frameCount) = 0;
};

}  // namespace murmuration_teensy
