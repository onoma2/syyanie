#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <vector>

namespace murmuration {

enum class Mode { Murmuration, Phrygian };
enum class Consonance { Unison, Fifth, Octave };
enum class Direction { Forward, Reverse, PingPong };

struct Parameters {
  Mode mode = Mode::Murmuration;
  float bpm = 120.0f;
  float mix = 1.0f;
  bool bypass = false;

  float delayMs = 180.0f;
  float delaySpreadMs = 35.0f;
  float feedback = 0.35f;
  float shiftHz = 55.0f;
  float convergence = 0.0f;
  Consonance consonance = Consonance::Unison;
  float motion = 0.35f;

  Direction direction = Direction::Forward;
  float glide = 0.15f;
  float gate = 0.8f;
};

class StepClock {
 public:
  void prepare(double sampleRate);
  void reset(std::uint8_t step = 0);
  void setBpm(float bpm);
  bool tick();

  std::uint8_t step() const { return step_; }
  std::uint64_t ticks() const { return ticks_; }
  double phase() const { return phase_; }
  double samplesPerStep() const;

 private:
  double sampleRate_ = 44100.0;
  double bpm_ = 120.0;
  double phase_ = 0.0;
  std::uint8_t step_ = 0;
  std::uint64_t ticks_ = 0;
};

class DspEngine {
 public:
  static constexpr std::array<int, 8> kPhrygianIntervals{
      0, 1, 3, 5, 7, 8, 10, 12};

  explicit DspEngine(double sampleRate = 44100.0);

  // Allocates all storage. Call outside the audio thread.
  void prepare(double sampleRate);
  void reset();
  void setParameters(const Parameters& parameters);
  const Parameters& parameters() const { return target_; }

  void process(const float* monoIn, float* leftOut, float* rightOut,
               std::size_t frames);
  void processSample(float input, float& left, float& right);

  std::uint8_t clockStep() const { return clock_.step(); }
  int currentInterval() const;
  static int intervalForStep(std::uint8_t clockStep, Direction direction);

 private:
  struct Smoother {
    float current = 0.0f;
    float target = 0.0f;
    float coefficient = 0.0f;
    void prepare(double sampleRate, float milliseconds);
    void reset(float value);
    void set(float value) { target = value; }
    float next();
  };

  float readDelay(float delaySamples) const;
  float granularRead(float baseDelay, float ratio, float phase) const;
  float singleSidebandShift(std::size_t voice, float sample, float phase);
  float processMurmuration(float input, float& side);
  float processPhrygian(float input, float& side);
  void advanceGranularPhases();
  static float clamp(float value, float low, float high);
  static float finiteOrZero(float value);
  static float softLimit(float value);

  double sampleRate_ = 44100.0;
  std::vector<float> delayBuffer_;
  std::size_t writeIndex_ = 0;
  float maxDelaySamples_ = 1.0f;

  Parameters target_{};
  StepClock clock_{};
  Smoother bpm_, mix_, delayMs_, spreadMs_, feedback_, shiftHz_;
  Smoother convergence_, motion_, glide_, gate_;

  std::array<float, 3> voicePhase_{{0.0f, 0.333333f, 0.666667f}};
  float phrygianPhase_ = 0.0f;
  std::array<float, 3> ringPhase_{{0.0f, 0.0f, 0.0f}};
  static constexpr std::size_t kHilbertTaps = 31;
  std::array<std::array<float, kHilbertTaps>, 3> hilbertHistory_{};
  std::array<float, kHilbertTaps> hilbertCoefficients_{};
  std::size_t hilbertIndex_ = 0;
  float feedbackLp_ = 0.0f;
  float feedbackHpState_ = 0.0f;
  float feedbackHpInput_ = 0.0f;
  float lastPhrygianRatio_ = 1.0f;
};

}  // namespace murmuration
