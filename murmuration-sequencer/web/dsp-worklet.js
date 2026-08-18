/* Murmuration Sequencer DSP. Musical time is advanced exclusively from process() sample frames. */
const TAU = Math.PI * 2;
const PHRYGIAN = [0, 1, 3, 5, 7, 8, 10, 12];

const clamp = (value, low, high) => Math.min(high, Math.max(low, value));
const finite = value => Number.isFinite(value) ? value : 0;
const softLimit = value => Math.tanh(finite(value) * 1.25) / Math.tanh(1.25);

class SmoothedValue {
  constructor(value, time = 0.025) {
    this.current = value;
    this.target = value;
    this.time = time;
  }

  set(value) {
    if (Number.isFinite(value)) this.target = value;
  }

  tick(rate) {
    const coefficient = 1 - Math.exp(-1 / Math.max(1, this.time * rate));
    this.current += (this.target - this.current) * coefficient;
    return this.current;
  }
}

class MurmurationProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.values = {
      delayMs: new SmoothedValue(180),
      delaySpreadMs: new SmoothedValue(52),
      feedback: new SmoothedValue(0.44),
      shiftHz: new SmoothedValue(42),
      convergence: new SmoothedValue(0.35),
      motion: new SmoothedValue(0.48),
      bpm: new SmoothedValue(108, 0.08),
      glide: new SmoothedValue(0.24),
      gate: new SmoothedValue(0.82),
      mix: new SmoothedValue(0.65),
      outputGain: new SmoothedValue(0.8)
    };
    this.mode = "murmuration";
    this.source = "sine";
    this.direction = "forward";
    this.consonance = 0;
    this.bypass = false;
    this.muted = false;
    this.oscillatorPhase = 0;
    this.noiseState = 0x52f7a91d;
    this.stepPhase = 0;
    this.stepCount = 0;
    this.lastDisplayedStep = -1;
    this.pitchRatio = 1;
    this.history = new Float32Array(Math.ceil(sampleRate * 1.35));
    this.writeIndex = 0;
    this.pitchPhases = [0, 0.31, 0.67, 0.13];
    this.orbitPhases = [0, TAU / 3, 2 * TAU / 3];
    this.shiftPhases = [0, 0, 0];
    this.hilbertLength = 31;
    this.hilbertIndex = 0;
    this.hilbertHistory = Array.from(
      { length: 3 },
      () => new Float32Array(this.hilbertLength)
    );
    this.hilbertCoefficients = new Float32Array(this.hilbertLength);
    const hilbertCenter = Math.floor(this.hilbertLength / 2);
    for (let tap = 0; tap < this.hilbertLength; tap++) {
      const offset = tap - hilbertCenter;
      if (offset === 0 || Math.abs(offset) % 2 === 0) continue;
      const window = 0.54 - 0.46 * Math.cos(TAU * tap / (this.hilbertLength - 1));
      this.hilbertCoefficients[tap] = 2 * window / (Math.PI * offset);
    }
    this.feedbackLow = 0;
    this.feedbackHigh = 0;
    this.feedbackPrevious = 0;
    this.feedbackHighCoefficient = Math.exp(-TAU * 35 / sampleRate);
    this.feedbackLowCoefficient = 1 - Math.exp(-TAU * 8000 / sampleRate);
    this.wetLeft = 0;
    this.wetRight = 0;

    this.port.onmessage = event => this.handleMessage(event.data || {});
  }

  handleMessage(message) {
    if (message.type === "params") {
      for (const [name, value] of Object.entries(message.values || {})) {
        if (this.values[name]) this.values[name].set(Number(value));
      }
    } else if (message.type === "mode" && (message.value === "murmuration" || message.value === "phrygian")) {
      this.mode = message.value;
    } else if (message.type === "source" && ["external", "sine", "noise"].includes(message.value)) {
      this.source = message.value;
    } else if (message.type === "direction" && ["forward", "reverse", "pingpong"].includes(message.value)) {
      this.direction = message.value;
    } else if (message.type === "consonance") {
      this.consonance = [0, 7, 12].includes(Number(message.value)) ? Number(message.value) : 0;
    } else if (message.type === "bypass") {
      this.bypass = Boolean(message.value);
    } else if (message.type === "mute") {
      this.muted = Boolean(message.value);
    }
  }

  builtInSource() {
    if (this.source === "sine") {
      this.oscillatorPhase = (this.oscillatorPhase + 220 / sampleRate) % 1;
      return Math.sin(TAU * this.oscillatorPhase) * 0.28;
    }
    if (this.source === "noise") {
      // xorshift32 gives a deterministic, allocation-free test source.
      let state = this.noiseState | 0;
      state ^= state << 13;
      state ^= state >>> 17;
      state ^= state << 5;
      this.noiseState = state;
      return (state / 2147483648) * 0.18;
    }
    return 0;
  }

  readDelay(delaySamples) {
    const length = this.history.length;
    let position = this.writeIndex - clamp(delaySamples, 1, length - 3);
    while (position < 0) position += length;
    const first = Math.floor(position) % length;
    const fraction = position - Math.floor(position);
    return this.history[first] * (1 - fraction) + this.history[(first + 1) % length] * fraction;
  }

  dualHeadPitch(index, ratio, baseDelay, windowSamples) {
    const window = Math.max(64, windowSamples);
    let phase = this.pitchPhases[index] + (1 - ratio) / window;
    phase -= Math.floor(phase);
    this.pitchPhases[index] = phase;

    const phaseB = (phase + 0.5) % 1;
    const headA = this.readDelay(baseDelay + phase * window);
    const headB = this.readDelay(baseDelay + phaseB * window);
    // Equal-power windows crossfade before either moving head wraps.
    const gainA = Math.sin(Math.PI * phase) ** 2;
    const gainB = Math.sin(Math.PI * phaseB) ** 2;
    const total = gainA + gainB || 1;
    return (headA * gainA + headB * gainB) / total;
  }

  singleSidebandShift(voice, sample, phase) {
    const history = this.hilbertHistory[voice];
    const length = this.hilbertLength;
    const center = Math.floor(length / 2);
    history[this.hilbertIndex] = sample;
    const inPhase = history[(this.hilbertIndex + length - center) % length];
    let quadrature = 0;
    for (let tap = 0; tap < length; tap++) {
      const coefficient = this.hilbertCoefficients[tap];
      if (coefficient === 0) continue;
      quadrature += coefficient * history[(this.hilbertIndex + length - tap) % length];
    }
    return inPhase * Math.cos(phase) - quadrature * Math.sin(phase);
  }

  sequenceIndex() {
    if (this.direction === "reverse") return 7 - (this.stepCount % 8);
    if (this.direction === "pingpong") {
      const position = this.stepCount % 14;
      return position <= 7 ? position : 14 - position;
    }
    return this.stepCount % 8;
  }

  advanceClock(bpm) {
    this.stepPhase += bpm / (120 * sampleRate);
    if (this.stepPhase >= 1) {
      const elapsed = Math.floor(this.stepPhase);
      this.stepPhase -= elapsed;
      this.stepCount += elapsed;
    }
    const index = this.sequenceIndex();
    if (index !== this.lastDisplayedStep) {
      this.lastDisplayedStep = index;
      this.port.postMessage({
        type: "step",
        index,
        interval: PHRYGIAN[index],
        frame: currentFrame
      });
    }
    return index;
  }

  phrygian(input, params, stepIndex) {
    const targetRatio = 2 ** (PHRYGIAN[stepIndex] / 12);
    if (params.glide < 0.005) {
      this.pitchRatio = targetRatio;
    } else {
      const glideSeconds = 0.008 + params.glide * 0.42;
      this.pitchRatio += (targetRatio - this.pitchRatio) * (1 - Math.exp(-1 / (glideSeconds * sampleRate)));
    }
    const shifted = this.dualHeadPitch(3, this.pitchRatio, sampleRate * 0.012, sampleRate * 0.05);
    const gateFraction = clamp(params.gate, 0.05, 1);
    const edge = Math.min(0.06, gateFraction * 0.3);
    let envelope = 0;
    if (this.stepPhase < gateFraction) {
      const attack = clamp(this.stepPhase / Math.max(edge, 0.001), 0, 1);
      const release = clamp((gateFraction - this.stepPhase) / Math.max(edge, 0.001), 0, 1);
      envelope = Math.min(attack, release);
    }
    this.wetLeft = shifted * envelope;
    this.wetRight = this.wetLeft;
  }

  murmuration(params) {
    let left = 0;
    let right = 0;
    const intervalRatio = 2 ** (this.consonance / 12);
    const motionRate = 0.025 + params.motion * 0.38;
    const motionDepth = 0.02 + params.motion * 0.18;

    for (let voice = 0; voice < 3; voice++) {
      this.orbitPhases[voice] = (this.orbitPhases[voice] + TAU * motionRate / sampleRate) % TAU;
      const orbit = Math.sin(this.orbitPhases[voice]);
      const delay = (params.delayMs + voice * params.delaySpreadMs) * sampleRate / 1000;
      const animatedDelay = delay * (1 + orbit * motionDepth);
      const pitched = this.dualHeadPitch(voice, intervalRatio, animatedDelay, sampleRate * 0.045);

      const shiftDirection = voice === 1 ? -1 : 1;
      const shiftFrequency = params.shiftHz * (0.72 + voice * 0.18) * shiftDirection;
      this.shiftPhases[voice] = (this.shiftPhases[voice] + TAU * shiftFrequency / sampleRate) % TAU;
      const frequencyShiftStyle = this.singleSidebandShift(
        voice,
        this.readDelay(animatedDelay),
        this.shiftPhases[voice]
      );
      const voiceSample = frequencyShiftStyle * (1 - params.convergence) + pitched * params.convergence;

      const pan = clamp(0.5 + 0.43 * Math.sin(this.orbitPhases[voice] + voice), 0, 1);
      left += voiceSample * Math.cos(pan * Math.PI / 2);
      right += voiceSample * Math.sin(pan * Math.PI / 2);
    }
    this.hilbertIndex = (this.hilbertIndex + 1) % this.hilbertLength;
    this.wetLeft = left * 0.47;
    this.wetRight = right * 0.47;
  }

  filteredFeedback(sample, gain) {
    // One-pole high-pass near 35 Hz followed by low-pass near 8 kHz.
    this.feedbackHigh = this.feedbackHighCoefficient * (this.feedbackHigh + sample - this.feedbackPrevious);
    this.feedbackPrevious = sample;
    this.feedbackLow += this.feedbackLowCoefficient * (this.feedbackHigh - this.feedbackLow);
    return softLimit(this.feedbackLow) * clamp(gain, 0, 0.92);
  }

  process(inputs, outputs) {
    const inputChannels = inputs[0] || [];
    const outputChannels = outputs[0];
    const frames = outputChannels[0]?.length || 0;
    // Reuse this block-local object; never allocate in the per-sample DSP path.
    const params = {};

    for (let frame = 0; frame < frames; frame++) {
      params.delayMs = this.values.delayMs.tick(sampleRate);
      params.delaySpreadMs = this.values.delaySpreadMs.tick(sampleRate);
      params.feedback = this.values.feedback.tick(sampleRate);
      params.shiftHz = this.values.shiftHz.tick(sampleRate);
      params.convergence = this.values.convergence.tick(sampleRate);
      params.motion = this.values.motion.tick(sampleRate);
      params.bpm = this.values.bpm.tick(sampleRate);
      params.glide = this.values.glide.tick(sampleRate);
      params.gate = this.values.gate.tick(sampleRate);
      params.mix = this.values.mix.tick(sampleRate);
      params.outputGain = this.values.outputGain.tick(sampleRate);

      let input = 0;
      if (this.source === "external" && inputChannels.length) {
        for (const channel of inputChannels) input += channel[frame] || 0;
        input /= inputChannels.length;
      } else {
        input = this.builtInSource();
      }
      input = finite(input);

      const stepIndex = this.advanceClock(clamp(params.bpm, 30, 240));
      if (this.mode === "phrygian") {
        this.phrygian(input, params, stepIndex);
      } else {
        this.murmuration(params);
      }

      const feedbackSignal = this.mode === "murmuration"
        ? this.filteredFeedback((this.wetLeft + this.wetRight) * 0.5, params.feedback)
        : 0;
      this.history[this.writeIndex] = finite(input + feedbackSignal);
      this.writeIndex = (this.writeIndex + 1) % this.history.length;

      const mix = clamp(params.mix, 0, 1);
      const gain = clamp(params.outputGain, 0, 1);
      for (let channel = 0; channel < outputChannels.length; channel++) {
        let sample = input;
        const wet = channel === 0 ? this.wetLeft : this.wetRight;
        if (!this.bypass) sample = input * (1 - mix) + wet * mix;
        sample = this.muted ? 0 : softLimit(sample * gain);
        outputChannels[channel][frame] = finite(sample);
      }
    }
    return true;
  }
}

registerProcessor("murmuration-processor", MurmurationProcessor);
