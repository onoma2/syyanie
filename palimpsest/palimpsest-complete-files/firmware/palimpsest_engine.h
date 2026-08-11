#pragma once

#include <math.h>
#include <stdint.h>
#include <string.h>

#include "palimpsest_model.h"

namespace palimpsest {

struct Controls {
  // All controls are normalized to 0..1. Global pitch quantization remains
  // outside this engine, as required by the O_C/Phazerville architecture.
  float vector = 0.63f;
  float variation = 0.38f;
  float decay = 0.997f;
  float pitch_range = 0.72f;
};

struct StepResult {
  uint8_t cell = 0;
  int8_t pitch_semitones = 0;
  uint8_t gate_fraction = 0;
  uint16_t pressure = 0;
  bool fire = false;
};

class Engine {
 public:
  Engine() { Reset(); }

  void Reset(uint32_t seed = 0x50414C49u) {
    random_state_ = seed ? seed : 1u;
    cell_ = 0;
    pressure_ = 0.0f;
    for (uint8_t index = 0; index < kPalimpsestCellCount; ++index) {
      adaptive_weights_[index] = 4096u;
    }
  }

  StepResult Clock(const Controls& controls, bool feedback = false) {
    if (feedback) Reinforce();
    const float angle = controls.vector * 6.28318530718f;
    const float vector_x = cosf(angle);
    const float vector_y = sinf(angle);

    float weights[4];
    float weight_sum = 0.0f;
    for (uint8_t branch = 0; branch < 4; ++branch) {
      const uint8_t candidate = kPalimpsestNext[cell_][branch];
      const float direction_x = kPalimpsestDirection[candidate][0] / 127.0f;
      const float direction_y = kPalimpsestDirection[candidate][1] / 127.0f;
      const float alignment = 0.5f + 0.5f * (vector_x * direction_x + vector_y * direction_y);
      const float adaptive_weight = adaptive_weights_[candidate] / 65535.0f;
      const float stability = (1.0f - controls.variation) * adaptive_weight;
      const float exploration = controls.variation * (1.0f - adaptive_weight);
      const float relation = 0.02f + kPalimpsestProbability[cell_][branch] / 255.0f;
      weights[branch] = relation * (0.18f + 1.35f * alignment + stability + exploration);
      weight_sum += weights[branch];
    }

    float pick = Uniform() * weight_sum;
    uint8_t selected_branch = 3;
    for (uint8_t branch = 0; branch < 4; ++branch) {
      pick -= weights[branch];
      if (pick <= 0.0f) {
        selected_branch = branch;
        break;
      }
    }
    cell_ = kPalimpsestNext[cell_][selected_branch];

    const float direction_x = kPalimpsestDirection[cell_][0] / 127.0f;
    const float direction_y = kPalimpsestDirection[cell_][1] / 127.0f;
    const float alignment = vector_x * direction_x + vector_y * direction_y;
    const float mismatch = Clamp01((1.0f - alignment) * 0.5f);
    const float irregularity = kPalimpsestIrregularity[cell_] / 255.0f;
    pressure_ += 0.22f + 0.74f * mismatch + 0.18f * irregularity;
    const bool fire = pressure_ >= 1.0f;
    if (fire) {
      pressure_ -= 1.0f;
      const uint32_t strengthened = static_cast<uint32_t>(adaptive_weights_[cell_]) + 2294u;
      adaptive_weights_[cell_] = strengthened > 65535u ? 65535u : static_cast<uint16_t>(strengthened);
    }

    const float decay = controls.decay < 0.985f
                            ? 0.985f
                            : (controls.decay > 0.9999f ? 0.9999f : controls.decay);
    for (uint8_t index = 0; index < kPalimpsestCellCount; ++index) {
      adaptive_weights_[index] = static_cast<uint16_t>(adaptive_weights_[index] * decay);
    }

    StepResult result;
    result.cell = cell_;
    const float centered_pitch = kPalimpsestPitchSemitones[cell_] - 12.0f;
    result.pitch_semitones = static_cast<int8_t>(lroundf(12.0f + centered_pitch * Clamp01(controls.pitch_range)));
    result.gate_fraction = kPalimpsestGate[cell_];
    result.pressure = static_cast<uint16_t>(Clamp01(pressure_) * 65535.0f);
    result.fire = fire;
    return result;
  }

  void Reinforce() {
    const uint32_t strengthened = static_cast<uint32_t>(adaptive_weights_[cell_]) + 15728u;
    adaptive_weights_[cell_] = strengthened > 65535u ? 65535u : static_cast<uint16_t>(strengthened);
  }

  uint8_t cell() const { return cell_; }
  uint16_t pressure() const { return static_cast<uint16_t>(Clamp01(pressure_) * 65535.0f); }
  const uint16_t* weights() const { return adaptive_weights_; }
  static constexpr uint16_t WeightBytes() { return kPalimpsestCellCount * sizeof(uint16_t); }

  void LoadWeights(const uint8_t* data, uint16_t length) {
    if (data != nullptr && length == sizeof(adaptive_weights_)) {
      memcpy(adaptive_weights_, data, sizeof(adaptive_weights_));
    }
  }

  void SaveWeights(uint8_t* data, uint16_t length) const {
    if (data != nullptr && length == sizeof(adaptive_weights_)) {
      memcpy(data, adaptive_weights_, sizeof(adaptive_weights_));
    }
  }

  // Phase is a full uint32 cycle. Morph crossfades the current cell with its
  // most probable successor. This is suitable for an I2S audio callback.
  int16_t WavetableSample(uint32_t phase, uint16_t morph) const {
    const uint8_t target = kPalimpsestNext[cell_][0];
    const uint8_t index = static_cast<uint8_t>(phase >> 24);
    const uint8_t next_index = static_cast<uint8_t>(index + 1u);
    const uint16_t fraction = static_cast<uint16_t>((phase >> 8) & 0xFFFFu);
    const int32_t a0 = kPalimpsestWavetable[cell_][index];
    const int32_t a1 = kPalimpsestWavetable[cell_][next_index];
    const int32_t b0 = kPalimpsestWavetable[target][index];
    const int32_t b1 = kPalimpsestWavetable[target][next_index];
    const int32_t frame_a = a0 + (((a1 - a0) * fraction) >> 16);
    const int32_t frame_b = b0 + (((b1 - b0) * fraction) >> 16);
    return static_cast<int16_t>(frame_a + (((frame_b - frame_a) * morph) >> 16));
  }

 private:
  static float Clamp01(float value) {
    return value < 0.0f ? 0.0f : (value > 1.0f ? 1.0f : value);
  }

  uint32_t NextRandom() {
    uint32_t x = random_state_;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    random_state_ = x;
    return x;
  }

  float Uniform() { return (NextRandom() >> 8) * (1.0f / 16777216.0f); }

  uint32_t random_state_ = 1u;
  uint8_t cell_ = 0;
  float pressure_ = 0.0f;
  uint16_t adaptive_weights_[kPalimpsestCellCount]{};
};

}  // namespace palimpsest
