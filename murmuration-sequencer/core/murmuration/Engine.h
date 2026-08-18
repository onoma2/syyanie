#pragma once

#include "../dsp_engine.h"

#include <cstdint>

namespace murmuration {

class Engine {
 public:
  bool prepare(float sampleRate, std::uint16_t maximumBlockSize) {
    if (!(sampleRate > 0.0f) || maximumBlockSize == 0) return false;
    engine_.prepare(sampleRate);
    return true;
  }

  void setParameters(const Parameters& parameters) {
    engine_.setParameters(parameters);
  }

  void reset() { engine_.reset(); }

  void process(const float* monoInput, float* leftOutput, float* rightOutput,
               std::uint16_t frameCount) {
    engine_.process(monoInput, leftOutput, rightOutput, frameCount);
  }

 private:
  DspEngine engine_;
};

}  // namespace murmuration
