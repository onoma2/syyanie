#include "dsp_engine.h"

#include <algorithm>
#include <cmath>
#include <limits>

namespace murmuration {
namespace {
constexpr float kPi = 3.14159265358979323846f;
constexpr float kTwoPi = 2.0f * kPi;
constexpr float kGranularWindowMs = 60.0f;

float consonanceRatio(Consonance consonance) {
  switch (consonance) {
    case Consonance::Fifth:
      return std::pow(2.0f, 7.0f / 12.0f);
    case Consonance::Octave:
      return 2.0f;
    default:
      return 1.0f;
  }
}
}  // namespace

void StepClock::prepare(double sampleRate) {
  sampleRate_ = std::max(1.0, sampleRate);
}

void StepClock::reset(std::uint8_t step) {
  phase_ = 0.0;
  step_ = static_cast<std::uint8_t>(step & 7U);
  ticks_ = step_;
}

void StepClock::setBpm(float bpm) {
  bpm_ = std::max(30.0, std::min(240.0, static_cast<double>(bpm)));
}

bool StepClock::tick() {
  phase_ += bpm_ / (30.0 * sampleRate_);
  if (phase_ < 1.0) return false;
  phase_ -= 1.0;
  step_ = static_cast<std::uint8_t>((step_ + 1U) & 7U);
  ++ticks_;
  return true;
}

double StepClock::samplesPerStep() const {
  return 30.0 * sampleRate_ / bpm_;
}

void DspEngine::Smoother::prepare(double sampleRate, float milliseconds) {
  const double samples = std::max(1.0, sampleRate * milliseconds * 0.001);
  coefficient = static_cast<float>(1.0 - std::exp(-1.0 / samples));
}

void DspEngine::Smoother::reset(float value) {
  current = value;
  target = value;
}

float DspEngine::Smoother::next() {
  current += (target - current) * coefficient;
  return current;
}

DspEngine::DspEngine(double sampleRate) { prepare(sampleRate); }

void DspEngine::prepare(double sampleRate) {
  sampleRate_ = std::max(8000.0, sampleRate);
  // Base delay + spread + granular excursion + interpolation guard.
  const double capacityMs = 600.0 + 2.0 * 200.0 + kGranularWindowMs + 10.0;
  const std::size_t capacity =
      static_cast<std::size_t>(std::ceil(sampleRate_ * capacityMs * 0.001)) + 8U;
  delayBuffer_.assign(capacity, 0.0f);
  maxDelaySamples_ = static_cast<float>(capacity - 4U);
  constexpr std::size_t hilbertCenter = kHilbertTaps / 2U;
  for (std::size_t tap = 0; tap < kHilbertTaps; ++tap) {
    const int offset =
        static_cast<int>(tap) - static_cast<int>(hilbertCenter);
    if (offset == 0 || (offset & 1) == 0) {
      hilbertCoefficients_[tap] = 0.0f;
      continue;
    }
    const float window =
        0.54f - 0.46f *
                    std::cos(kTwoPi * static_cast<float>(tap) /
                             static_cast<float>(kHilbertTaps - 1U));
    hilbertCoefficients_[tap] =
        2.0f * window / (kPi * static_cast<float>(offset));
  }

  clock_.prepare(sampleRate_);
  bpm_.prepare(sampleRate_, 20.0f);
  mix_.prepare(sampleRate_, 10.0f);
  delayMs_.prepare(sampleRate_, 35.0f);
  spreadMs_.prepare(sampleRate_, 35.0f);
  feedback_.prepare(sampleRate_, 25.0f);
  shiftHz_.prepare(sampleRate_, 35.0f);
  convergence_.prepare(sampleRate_, 35.0f);
  motion_.prepare(sampleRate_, 35.0f);
  glide_.prepare(sampleRate_, 20.0f);
  gate_.prepare(sampleRate_, 10.0f);
  reset();
}

void DspEngine::reset() {
  std::fill(delayBuffer_.begin(), delayBuffer_.end(), 0.0f);
  writeIndex_ = 0;
  clock_.reset();
  clock_.setBpm(target_.bpm);
  bpm_.reset(clamp(target_.bpm, 30.0f, 240.0f));
  mix_.reset(clamp(target_.mix, 0.0f, 1.0f));
  delayMs_.reset(clamp(target_.delayMs, 5.0f, 600.0f));
  spreadMs_.reset(clamp(target_.delaySpreadMs, 0.0f, 200.0f));
  feedback_.reset(clamp(target_.feedback, 0.0f, 0.92f));
  shiftHz_.reset(clamp(target_.shiftHz, 0.0f, 240.0f));
  convergence_.reset(clamp(target_.convergence, 0.0f, 1.0f));
  motion_.reset(clamp(target_.motion, 0.0f, 1.0f));
  glide_.reset(clamp(target_.glide, 0.0f, 1.0f));
  gate_.reset(clamp(target_.gate, 0.05f, 1.0f));
  voicePhase_ = {{0.0f, 0.333333f, 0.666667f}};
  phrygianPhase_ = 0.0f;
  ringPhase_ = {{0.0f, 0.0f, 0.0f}};
  for (auto& history : hilbertHistory_) history.fill(0.0f);
  hilbertIndex_ = 0;
  feedbackLp_ = feedbackHpState_ = feedbackHpInput_ = 0.0f;
  lastPhrygianRatio_ = 1.0f;
}

void DspEngine::setParameters(const Parameters& parameters) {
  target_ = parameters;
  target_.bpm = clamp(target_.bpm, 30.0f, 240.0f);
  target_.mix = clamp(target_.mix, 0.0f, 1.0f);
  target_.delayMs = clamp(target_.delayMs, 5.0f, 600.0f);
  target_.delaySpreadMs = clamp(target_.delaySpreadMs, 0.0f, 200.0f);
  target_.feedback = clamp(target_.feedback, 0.0f, 0.92f);
  target_.shiftHz = clamp(target_.shiftHz, 0.0f, 240.0f);
  target_.convergence = clamp(target_.convergence, 0.0f, 1.0f);
  target_.motion = clamp(target_.motion, 0.0f, 1.0f);
  target_.glide = clamp(target_.glide, 0.0f, 1.0f);
  target_.gate = clamp(target_.gate, 0.05f, 1.0f);

  bpm_.set(target_.bpm);
  mix_.set(target_.mix);
  delayMs_.set(target_.delayMs);
  spreadMs_.set(target_.delaySpreadMs);
  feedback_.set(target_.feedback);
  shiftHz_.set(target_.shiftHz);
  convergence_.set(target_.convergence);
  motion_.set(target_.motion);
  glide_.set(target_.glide);
  gate_.set(target_.gate);
}

float DspEngine::readDelay(float delaySamples) const {
  delaySamples = clamp(delaySamples, 1.0f, maxDelaySamples_);
  float position = static_cast<float>(writeIndex_) - delaySamples;
  const float size = static_cast<float>(delayBuffer_.size());
  while (position < 0.0f) position += size;
  while (position >= size) position -= size;
  const std::size_t first = static_cast<std::size_t>(position);
  const std::size_t second = (first + 1U) % delayBuffer_.size();
  const float fraction = position - static_cast<float>(first);
  return delayBuffer_[first] +
         (delayBuffer_[second] - delayBuffer_[first]) * fraction;
}

float DspEngine::granularRead(float baseDelay, float ratio, float phase) const {
  const float window = static_cast<float>(sampleRate_ * kGranularWindowMs * 0.001);
  const float p1 = phase - std::floor(phase);
  const float p2 = p1 < 0.5f ? p1 + 0.5f : p1 - 0.5f;
  const float slope = 1.0f - ratio;
  const float delay1 = baseDelay + slope * (p1 - 0.5f) * window;
  const float delay2 = baseDelay + slope * (p2 - 0.5f) * window;
  const float w1 = 0.5f - 0.5f * std::cos(kTwoPi * p1);
  const float w2 = 0.5f - 0.5f * std::cos(kTwoPi * p2);
  const float normalization = std::max(0.001f, w1 + w2);
  return (readDelay(delay1) * w1 + readDelay(delay2) * w2) / normalization;
}

float DspEngine::singleSidebandShift(std::size_t voice, float sample,
                                     float phase) {
  auto& history = hilbertHistory_[voice];
  history[hilbertIndex_] = sample;
  constexpr std::size_t center = kHilbertTaps / 2U;
  const std::size_t inPhaseIndex =
      (hilbertIndex_ + kHilbertTaps - center) % kHilbertTaps;
  const float inPhase = history[inPhaseIndex];
  float quadrature = 0.0f;
  for (std::size_t tap = 0; tap < kHilbertTaps; ++tap) {
    const float coefficient = hilbertCoefficients_[tap];
    if (coefficient == 0.0f) continue;
    const std::size_t historyIndex =
        (hilbertIndex_ + kHilbertTaps - tap) % kHilbertTaps;
    quadrature += coefficient * history[historyIndex];
  }
  const float angle = kTwoPi * phase;
  return inPhase * std::cos(angle) - quadrature * std::sin(angle);
}

float DspEngine::processMurmuration(float input, float& side) {
  const float delay =
      delayMs_.next() * static_cast<float>(sampleRate_ * 0.001);
  const float spread =
      spreadMs_.next() * static_cast<float>(sampleRate_ * 0.001);
  const float convergence = convergence_.next();
  const float motion = motion_.next();
  const float shift = shiftHz_.next();
  const float harmonicRatio =
      1.0f + convergence * (consonanceRatio(target_.consonance) - 1.0f);
  const float orbitRate = 0.04f + motion * 0.7f;
  const float orbitDepth = motion * std::min(spread * 0.45f,
                                             static_cast<float>(sampleRate_ * .02));
  const std::array<float, 3> ringDirections{{-1.0f, 0.55f, 1.0f}};
  const std::array<float, 3> pans{{-0.65f, 0.0f, 0.65f}};

  float wet = 0.0f;
  side = 0.0f;
  for (std::size_t voice = 0; voice < 3; ++voice) {
    const float orbit =
        std::sin(kTwoPi * voicePhase_[voice]) * orbitDepth;
    const float voiceDelay = delay + spread * static_cast<float>(voice) + orbit;
    const float pitched =
        granularRead(voiceDelay, harmonicRatio, voicePhase_[voice]);
    ringPhase_[voice] +=
        ringDirections[voice] * shift / static_cast<float>(sampleRate_);
    ringPhase_[voice] -= std::floor(ringPhase_[voice]);
    const float inharmonic = singleSidebandShift(
        voice, readDelay(voiceDelay), ringPhase_[voice]);
    const float sample =
        inharmonic + convergence * (pitched - inharmonic);
    wet += sample * (1.0f / 3.0f);
    side += sample * pans[voice] * 0.22f;
    voicePhase_[voice] += orbitRate / static_cast<float>(sampleRate_);
    voicePhase_[voice] -= std::floor(voicePhase_[voice]);
  }
  hilbertIndex_ = (hilbertIndex_ + 1U) % kHilbertTaps;

  // The feedback path is deliberately band-limited before saturation.
  const float lowPassCoefficient =
      static_cast<float>(1.0 - std::exp(-kTwoPi * 6500.0 / sampleRate_));
  feedbackLp_ += lowPassCoefficient * (wet - feedbackLp_);
  const float highPassCoefficient =
      static_cast<float>(std::exp(-kTwoPi * 35.0 / sampleRate_));
  const float highPassed =
      highPassCoefficient *
      (feedbackHpState_ + feedbackLp_ - feedbackHpInput_);
  feedbackHpInput_ = feedbackLp_;
  feedbackHpState_ = highPassed;
  const float feedbackSample =
      std::tanh(highPassed) * clamp(feedback_.next(), 0.0f, 0.92f);
  delayBuffer_[writeIndex_] = finiteOrZero(input + feedbackSample);
  return wet;
}

float DspEngine::processPhrygian(float input, float& side) {
  const int interval = currentInterval();
  const float targetRatio = std::pow(2.0f, static_cast<float>(interval) / 12.0f);
  const float glide = glide_.next();
  if (glide < 0.0001f) {
    lastPhrygianRatio_ = targetRatio;
  } else {
    const double glideSamples =
        std::max(1.0, clock_.samplesPerStep() * (0.01 + 0.89 * glide));
    const float amount = static_cast<float>(1.0 - std::exp(-1.0 / glideSamples));
    lastPhrygianRatio_ += (targetRatio - lastPhrygianRatio_) * amount;
  }

  const float baseDelay = static_cast<float>(sampleRate_ * 0.075);
  float wet = granularRead(baseDelay, lastPhrygianRatio_, phrygianPhase_);
  const float gate = gate_.next();
  const float stepPhase = static_cast<float>(clock_.phase());
  const float fade = std::min(0.08f, gate * 0.25f);
  float envelope = 0.0f;
  if (stepPhase < gate) {
    const float attack = clamp(stepPhase / std::max(0.001f, fade), 0.0f, 1.0f);
    const float release =
        clamp((gate - stepPhase) / std::max(0.001f, fade), 0.0f, 1.0f);
    envelope = std::min(attack, release);
  }
  wet *= envelope;
  side = wet * 0.08f * std::sin(kTwoPi * phrygianPhase_);
  delayBuffer_[writeIndex_] = input;
  phrygianPhase_ +=
      1.0f / static_cast<float>(sampleRate_ * kGranularWindowMs * 0.001);
  phrygianPhase_ -= std::floor(phrygianPhase_);
  return wet;
}

void DspEngine::process(const float* monoIn, float* leftOut, float* rightOut,
                        std::size_t frames) {
  if (monoIn == nullptr || leftOut == nullptr || rightOut == nullptr) return;
  for (std::size_t i = 0; i < frames; ++i)
    processSample(monoIn[i], leftOut[i], rightOut[i]);
}

void DspEngine::processSample(float input, float& left, float& right) {
  input = finiteOrZero(input);
  clock_.setBpm(bpm_.next());
  clock_.tick();

  float side = 0.0f;
  const float wet = target_.mode == Mode::Murmuration
                        ? processMurmuration(input, side)
                        : processPhrygian(input, side);
  writeIndex_ = (writeIndex_ + 1U) % delayBuffer_.size();

  if (target_.bypass) {
    left = right = input;
    return;
  }
  const float mix = mix_.next();
  left = softLimit(finiteOrZero(input + mix * ((wet - side) - input)));
  right = softLimit(finiteOrZero(input + mix * ((wet + side) - input)));
}

int DspEngine::intervalForStep(std::uint8_t clockStep, Direction direction) {
  const int position = static_cast<int>(clockStep);
  const int step = position & 7;
  int index = step;
  if (direction == Direction::Reverse) index = 7 - step;
  if (direction == Direction::PingPong) {
    const int pingPongPosition = position % 14;
    index = pingPongPosition <= 7 ? pingPongPosition : 14 - pingPongPosition;
  }
  return kPhrygianIntervals[static_cast<std::size_t>(index)];
}

int DspEngine::currentInterval() const {
  return intervalForStep(static_cast<std::uint8_t>(clock_.ticks() % 112U),
                         target_.direction);
}

float DspEngine::clamp(float value, float low, float high) {
  return std::max(low, std::min(high, value));
}

float DspEngine::finiteOrZero(float value) {
  return std::isfinite(value) ? value : 0.0f;
}

float DspEngine::softLimit(float value) {
  if (!std::isfinite(value)) return 0.0f;
  if (std::fabs(value) <= 1.0f) return value;
  return std::copysign(1.0f + std::tanh(std::fabs(value) - 1.0f) * 0.25f,
                       value);
}

}  // namespace murmuration
