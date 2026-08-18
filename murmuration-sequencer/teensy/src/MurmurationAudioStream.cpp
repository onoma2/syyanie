#include "MurmurationAudioStream.h"

#include <math.h>

namespace murmuration_teensy {

MurmurationAudioStream::MurmurationAudioStream(EngineAdapter& engine)
    : AudioStream(2, inputQueue_), engine_(engine) {}

bool MurmurationAudioStream::begin(float sampleRate) {
  AudioNoInterrupts();
  ready_ = engine_.prepare(sampleRate, AUDIO_BLOCK_SAMPLES);
  if (ready_) {
    engine_.setParameters(pendingParameters_);
    engine_.reset();
    parametersDirty_ = false;
    resetRequested_ = false;
  }
  AudioInterrupts();
  return ready_;
}

void MurmurationAudioStream::setParameters(const Parameters& parameters) {
  AudioNoInterrupts();
  pendingParameters_ = parameters;
  parametersDirty_ = true;
  AudioInterrupts();
}

Parameters MurmurationAudioStream::parameters() {
  AudioNoInterrupts();
  const Parameters result = pendingParameters_;
  AudioInterrupts();
  return result;
}

void MurmurationAudioStream::requestReset() {
  AudioNoInterrupts();
  resetRequested_ = true;
  AudioInterrupts();
}

int16_t MurmurationAudioStream::floatToInt16(float sample) {
  if (!isfinite(sample)) {
    return 0;
  }
  if (sample >= 1.0f) {
    return 32767;
  }
  if (sample <= -1.0f) {
    return -32768;
  }
  return static_cast<int16_t>(lrintf(sample * 32768.0f));
}

void MurmurationAudioStream::update() {
  audio_block_t* inputLeft = receiveReadOnly(0);
  audio_block_t* inputRight = receiveReadOnly(1);
  if (inputLeft == nullptr && inputRight == nullptr) {
    return;
  }

  audio_block_t* outputLeft = allocate();
  audio_block_t* outputRight = allocate();
  if (outputLeft == nullptr || outputRight == nullptr) {
    if (outputLeft != nullptr) {
      release(outputLeft);
    }
    if (outputRight != nullptr) {
      release(outputRight);
    }
    if (inputLeft != nullptr) {
      release(inputLeft);
    }
    if (inputRight != nullptr) {
      release(inputRight);
    }
    return;
  }

  constexpr float kInt16ToFloat = 1.0f / 32768.0f;
  for (uint16_t frame = 0; frame < AUDIO_BLOCK_SAMPLES; ++frame) {
    if (inputLeft != nullptr && inputRight != nullptr) {
      mono_[frame] =
          0.5f * static_cast<float>(inputLeft->data[frame] +
                                    inputRight->data[frame]) *
          kInt16ToFloat;
    } else {
      const audio_block_t* input =
          inputLeft != nullptr ? inputLeft : inputRight;
      mono_[frame] = static_cast<float>(input->data[frame]) * kInt16ToFloat;
    }
  }

  if (ready_) {
    if (parametersDirty_) {
      engine_.setParameters(pendingParameters_);
      parametersDirty_ = false;
    }
    if (resetRequested_) {
      engine_.reset();
      resetRequested_ = false;
    }
    engine_.process(mono_, left_, right_, AUDIO_BLOCK_SAMPLES);
  } else {
    for (uint16_t frame = 0; frame < AUDIO_BLOCK_SAMPLES; ++frame) {
      left_[frame] = mono_[frame];
      right_[frame] = mono_[frame];
    }
  }

  for (uint16_t frame = 0; frame < AUDIO_BLOCK_SAMPLES; ++frame) {
    outputLeft->data[frame] = floatToInt16(left_[frame]);
    outputRight->data[frame] = floatToInt16(right_[frame]);
  }

  transmit(outputLeft, 0);
  transmit(outputRight, 1);
  release(outputLeft);
  release(outputRight);
  if (inputLeft != nullptr) {
    release(inputLeft);
  }
  if (inputRight != nullptr) {
    release(inputRight);
  }
}

}  // namespace murmuration_teensy
