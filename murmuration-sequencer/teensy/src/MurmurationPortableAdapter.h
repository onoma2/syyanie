#pragma once

#include "MurmurationEngineApi.h"

// Override this macro when the portable core installs its public header under
// a different path.
#ifndef MURMURATION_PORTABLE_ENGINE_HEADER
#define MURMURATION_PORTABLE_ENGINE_HEADER <murmuration/Engine.h>
#endif
#include MURMURATION_PORTABLE_ENGINE_HEADER

namespace murmuration_teensy {

class PortableEngineAdapter final : public EngineAdapter {
 public:
  bool prepare(float sampleRate, uint16_t maximumBlockSize) override {
    return engine_.prepare(sampleRate, maximumBlockSize);
  }

  void setParameters(const Parameters& source) override {
    murmuration::Parameters target;
    target.mode = toPortable(source.mode);
    target.consonance = toPortable(source.consonance);
    target.direction = toPortable(source.direction);
    target.bpm = source.bpm;
    target.mix = source.mix;
    target.delayMs = source.delayMs;
    target.delaySpreadMs = source.delaySpreadMs;
    target.feedback = source.feedback;
    target.shiftHz = source.shiftHz;
    target.convergence = source.convergence;
    target.motion = source.motion;
    target.glide = source.glide;
    target.gate = source.gate;
    target.bypass = source.bypass;
    engine_.setParameters(target);
  }

  void reset() override { engine_.reset(); }

  void process(const float* monoInput,
               float* leftOutput,
               float* rightOutput,
               uint16_t frameCount) override {
    engine_.process(monoInput, leftOutput, rightOutput, frameCount);
  }

 private:
  static murmuration::Mode toPortable(Mode value) {
    return value == Mode::Phrygian ? murmuration::Mode::Phrygian
                                   : murmuration::Mode::Murmuration;
  }

  static murmuration::Consonance toPortable(Consonance value) {
    switch (value) {
      case Consonance::Fifth:
        return murmuration::Consonance::Fifth;
      case Consonance::Octave:
        return murmuration::Consonance::Octave;
      default:
        return murmuration::Consonance::Unison;
    }
  }

  static murmuration::Direction toPortable(Direction value) {
    switch (value) {
      case Direction::Reverse:
        return murmuration::Direction::Reverse;
      case Direction::PingPong:
        return murmuration::Direction::PingPong;
      default:
        return murmuration::Direction::Forward;
    }
  }

  murmuration::Engine engine_;
};

}  // namespace murmuration_teensy
