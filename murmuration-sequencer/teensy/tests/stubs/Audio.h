#pragma once

#include <math.h>
#include <stddef.h>
#include <stdint.h>

#include "AudioStream.h"

class AudioInputI2S2 {};
class AudioOutputI2S2 {};

class AudioConnection {
 public:
  template <typename Source, typename Destination>
  AudioConnection(Source&, uint8_t, Destination&, uint8_t) {}
};

class SerialStub {
 public:
  void begin(uint32_t) {}
  int available() { return 0; }
  int read() { return -1; }
  void println(const char*) {}

  template <typename... Args>
  void printf(const char*, Args...) {}
};

extern SerialStub Serial;

inline void AudioMemory(uint16_t) {}
inline float AudioProcessorUsage() { return 0.0f; }
inline float AudioProcessorUsageMax() { return 0.0f; }
inline uint16_t AudioMemoryUsage() { return 0; }
inline uint16_t AudioMemoryUsageMax() { return 0; }
inline void AudioProcessorUsageMaxReset() {}
inline void AudioMemoryUsageMaxReset() {}
inline void delay(uint32_t) {}
