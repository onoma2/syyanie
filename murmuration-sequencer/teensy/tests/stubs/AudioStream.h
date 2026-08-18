#pragma once

#include <stdint.h>

#define AUDIO_BLOCK_SAMPLES 128
#define AUDIO_SAMPLE_RATE_EXACT 44100.0f

inline void AudioNoInterrupts() {}
inline void AudioInterrupts() {}

struct audio_block_t {
  int16_t data[AUDIO_BLOCK_SAMPLES];
};

class AudioStream {
 public:
  AudioStream(uint8_t, audio_block_t**) {}
  virtual ~AudioStream() = default;
  virtual void update() = 0;

 protected:
  audio_block_t* receiveReadOnly(uint32_t) { return nullptr; }
  audio_block_t* allocate() { return nullptr; }
  void release(audio_block_t*) {}
  void transmit(audio_block_t*, uint8_t = 0) {}
};
