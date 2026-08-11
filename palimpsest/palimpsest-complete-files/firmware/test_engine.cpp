#include <assert.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>

#include "palimpsest_engine.h"

int main() {
  palimpsest::Engine engine;
  palimpsest::Controls controls;
  int fired = 0;
  int distinct = 0;
  bool seen[kPalimpsestCellCount]{};
  for (int tick = 0; tick < 512; ++tick) {
    controls.vector = 0.5f + 0.45f * sinf(tick * 0.071f);
    controls.variation = 0.2f + 0.55f * (0.5f + 0.5f * sinf(tick * 0.037f));
    const palimpsest::StepResult result = engine.Clock(controls, tick == 128);
    assert(result.cell < kPalimpsestCellCount);
    assert(result.gate_fraction > 0);
    fired += result.fire ? 1 : 0;
    if (!seen[result.cell]) {
      seen[result.cell] = true;
      ++distinct;
    }
  }
  uint8_t saved[palimpsest::Engine::WeightBytes()]{};
  engine.SaveWeights(saved, sizeof(saved));
  palimpsest::Engine restored;
  restored.LoadWeights(saved, sizeof(saved));
  assert(restored.weights()[engine.cell()] == engine.weights()[engine.cell()]);
  const int16_t sample_a = engine.WavetableSample(0u, 0u);
  const int16_t sample_b = engine.WavetableSample(0x80000000u, 32768u);
  assert(sample_a != sample_b);
  assert(fired > 80 && fired < 500);
  assert(distinct >= 8);
  printf("ticks=512 fired=%d distinct_cells=%d weight_bytes=%u\n", fired, distinct,
         palimpsest::Engine::WeightBytes());
  return 0;
}
