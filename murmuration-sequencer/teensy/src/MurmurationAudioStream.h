#pragma once

#include <Arduino.h>
#include <AudioStream.h>

#include "MurmurationEngineApi.h"

namespace murmuration_teensy {

class MurmurationAudioStream final : public AudioStream {
 public:
  explicit MurmurationAudioStream(EngineAdapter& engine);

  bool begin(float sampleRate = AUDIO_SAMPLE_RATE_EXACT);
  void setParameters(const Parameters& parameters);
  Parameters parameters();
  void requestReset();
  bool isReady() const { return ready_; }

  void update() override;

 private:
  static int16_t floatToInt16(float sample);

  EngineAdapter& engine_;
  audio_block_t* inputQueue_[2];
  Parameters pendingParameters_;
  volatile bool parametersDirty_ = true;
  volatile bool resetRequested_ = false;
  volatile bool ready_ = false;

  // Persistent work buffers keep update() allocation-free except for the two
  // output audio_block_t objects required by the Teensy Audio Library.
  float mono_[AUDIO_BLOCK_SAMPLES];
  float left_[AUDIO_BLOCK_SAMPLES];
  float right_[AUDIO_BLOCK_SAMPLES];
};

}  // namespace murmuration_teensy
