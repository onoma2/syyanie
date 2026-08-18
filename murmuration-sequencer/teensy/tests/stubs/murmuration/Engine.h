#pragma once

#include <stdint.h>

namespace murmuration {

enum class Mode { Murmuration, Phrygian };
enum class Consonance { Unison, Fifth, Octave };
enum class Direction { Forward, Reverse, PingPong };

struct Parameters {
  Mode mode;
  Consonance consonance;
  Direction direction;
  float bpm;
  float mix;
  float delayMs;
  float delaySpreadMs;
  float feedback;
  float shiftHz;
  float convergence;
  float motion;
  float glide;
  float gate;
  bool bypass;
};

class Engine {
 public:
  bool prepare(float, uint16_t) { return true; }
  void setParameters(const Parameters&) {}
  void reset() {}
  void process(const float* input,
               float* left,
               float* right,
               uint16_t frameCount) {
    for (uint16_t frame = 0; frame < frameCount; ++frame) {
      left[frame] = input[frame];
      right[frame] = input[frame];
    }
  }
};

}  // namespace murmuration
