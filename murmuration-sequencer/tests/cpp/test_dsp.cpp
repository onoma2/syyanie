#include "dsp_engine.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <new>
#include <string>
#include <vector>

namespace {
std::size_t gAllocations = 0;
int gFailures = 0;

void check(bool condition, const std::string& message) {
  if (!condition) {
    ++gFailures;
    std::cerr << "FAIL: " << message << '\n';
  }
}

void checkNear(float actual, float expected, float tolerance,
               const std::string& message) {
  check(std::fabs(actual - expected) <= tolerance,
        message + " (actual " + std::to_string(actual) + ", expected " +
            std::to_string(expected) + ")");
}

void testClockTiming() {
  murmuration::StepClock clock;
  clock.prepare(1000.0);
  clock.setBpm(120.0f);
  checkNear(static_cast<float>(clock.samplesPerStep()), 250.0f, 0.001f,
            "120 BPM eighth-note length");
  for (int sample = 0; sample < 249; ++sample)
    check(!clock.tick(), "clock does not trigger early");
  check(clock.step() == 0, "clock remains on first step before boundary");
  check(clock.tick(), "clock triggers on exact step boundary");
  check(clock.step() == 1, "clock advances one step");

  for (int sample = 0; sample < 250 * 7; ++sample) clock.tick();
  check(clock.step() == 0, "clock wraps after eight steps");
  const double phaseBefore = clock.phase();
  clock.setBpm(240.0f);
  checkNear(static_cast<float>(clock.phase()), static_cast<float>(phaseBefore),
            1.0e-7f, "tempo change preserves phase");
  checkNear(static_cast<float>(clock.samplesPerStep()), 125.0f, 0.001f,
            "240 BPM eighth-note length");
}

void testIntervalsAndDirections() {
  using murmuration::Direction;
  using murmuration::DspEngine;
  const int expected[] = {0, 1, 3, 5, 7, 8, 10, 12};
  for (int i = 0; i < 8; ++i) {
    check(DspEngine::intervalForStep(static_cast<std::uint8_t>(i),
                                     Direction::Forward) == expected[i],
          "forward Phrygian interval");
    check(DspEngine::intervalForStep(static_cast<std::uint8_t>(i),
                                     Direction::Reverse) == expected[7 - i],
          "reverse Phrygian interval");
  }
  const int pingPong[] = {0, 1, 3, 5, 7, 8, 10, 12, 10, 8, 7, 5, 3, 1, 0};
  for (int i = 0; i < 15; ++i)
    check(DspEngine::intervalForStep(static_cast<std::uint8_t>(i),
                                     Direction::PingPong) == pingPong[i],
          "ping-pong Phrygian interval");
}

void testImpulseDelay() {
  constexpr double sampleRate = 44100.0;
  murmuration::DspEngine engine(sampleRate);
  murmuration::Parameters p;
  p.mode = murmuration::Mode::Murmuration;
  p.mix = 1.0f;
  p.delayMs = 5.0f;
  p.delaySpreadMs = 0.0f;
  p.feedback = 0.0f;
  p.shiftHz = 0.0f;
  p.convergence = 1.0f;
  p.consonance = murmuration::Consonance::Unison;
  p.motion = 0.0f;
  engine.setParameters(p);
  engine.reset();

  float left = 0.0f, right = 0.0f;
  for (int i = 0; i < 220; ++i) {
    engine.processSample(i == 0 ? 1.0f : 0.0f, left, right);
    check(std::fabs(left) < 1.0e-6f, "impulse is silent before delay");
  }
  engine.processSample(0.0f, left, right);
  checkNear(left, 0.5f, 0.002f, "fractional impulse starts at delay");
  checkNear(right, 0.5f, 0.002f, "unison delay is centered");
  engine.processSample(0.0f, left, right);
  checkNear(left, 0.5f, 0.002f, "fractional delay interpolates impulse");
}

void testBypassAndDryMix() {
  murmuration::DspEngine engine(44100.0);
  murmuration::Parameters p;
  p.bypass = true;
  p.feedback = 0.92f;
  engine.setParameters(p);
  engine.reset();
  const float values[] = {-0.8f, -0.1f, 0.0f, 0.25f, 0.9f};
  for (float input : values) {
    float left = 0.0f, right = 0.0f;
    engine.processSample(input, left, right);
    check(left == input && right == input, "bypass is bit-transparent");
  }
  float left = 1.0f, right = 1.0f;
  engine.processSample(std::numeric_limits<float>::infinity(), left, right);
  check(left == 0.0f && right == 0.0f,
        "bypass sanitizes non-finite input");

  p.bypass = false;
  p.mix = 0.0f;
  engine.setParameters(p);
  engine.reset();
  engine.processSample(0.375f, left, right);
  check(left == 0.375f && right == 0.375f, "zero mix is dry");
}

void testFiniteOutputAndFeedbackBounds() {
  for (murmuration::Mode mode :
       {murmuration::Mode::Murmuration, murmuration::Mode::Phrygian}) {
    murmuration::DspEngine engine(44100.0);
    murmuration::Parameters p;
    p.mode = mode;
    p.mix = 1.0f;
    p.feedback = 4.0f;  // Must clamp to the contract maximum.
    p.shiftHz = 10000.0f;
    p.delayMs = -100.0f;
    p.delaySpreadMs = 10000.0f;
    p.glide = 1.0f;
    p.gate = 0.05f;
    engine.setParameters(p);
    engine.reset();
    float maximum = 0.0f;
    double lateEnergy = 0.0;
    for (int i = 0; i < 200000; ++i) {
      float input = i == 0 ? 1.0f : 0.0f;
      if (i == 100) input = std::numeric_limits<float>::quiet_NaN();
      float left = 0.0f, right = 0.0f;
      engine.processSample(input, left, right);
      check(std::isfinite(left) && std::isfinite(right),
            "all output remains finite");
      maximum = std::max(maximum, std::max(std::fabs(left), std::fabs(right)));
      if (i > 150000) lateEnergy += left * left + right * right;
    }
    check(maximum <= 1.251f, "soft limiter bounds peak output");
    check(lateEnergy < 1000.0, "feedback cannot run away");
  }
}

void testNoProcessAllocation() {
  murmuration::DspEngine engine(48000.0);
  std::vector<float> input(257, 0.1f);
  std::vector<float> left(257), right(257);
  const std::size_t before = gAllocations;
  engine.process(input.data(), left.data(), right.data(), input.size());
  const bool allocationFree = gAllocations == before;
  check(allocationFree, "block process performs no heap allocation");
}
}  // namespace

void* operator new(std::size_t size) {
  ++gAllocations;
  if (void* pointer = std::malloc(size)) return pointer;
  throw std::bad_alloc();
}

void operator delete(void* pointer) noexcept { std::free(pointer); }
void operator delete(void* pointer, std::size_t) noexcept { std::free(pointer); }

int main() {
  testClockTiming();
  testIntervalsAndDirections();
  testImpulseDelay();
  testBypassAndDryMix();
  testFiniteOutputAndFeedbackBounds();
  testNoProcessAllocation();
  if (gFailures != 0) {
    std::cerr << gFailures << " test assertion(s) failed\n";
    return EXIT_FAILURE;
  }
  std::cout << "All DSP tests passed\n";
  return EXIT_SUCCESS;
}
