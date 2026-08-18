const $ = selector => document.querySelector(selector);
const $$ = selector => [...document.querySelectorAll(selector)];

const ui = {
  start: $("#start-audio"),
  bypass: $("#bypass"),
  mute: $("#mute"),
  status: $("#audio-status"),
  error: $("#source-error"),
  fileInput: $("#audio-file"),
  replaceFile: $("#replace-file"),
  fileName: $("#file-name"),
  filePlayer: $("#file-player"),
  canvas: $("#visualizer"),
  meter: $("#level-meter"),
  stepNumber: $("#step-number"),
  stepInterval: $("#step-interval"),
  sequence: $$("#sequence li")
};

const state = {
  context: null,
  processor: null,
  analyser: null,
  externalNode: null,
  microphoneStream: null,
  fileNode: null,
  objectUrl: null,
  source: "sine",
  mode: "murmuration",
  view: "waveform",
  animationId: null
};

function showError(message = "") {
  ui.error.textContent = message;
  ui.error.hidden = !message;
}

function setPressed(button, pressed) {
  button.setAttribute("aria-pressed", String(pressed));
}

function setStatus(text, running = false) {
  ui.status.lastChild.textContent = ` ${text}`;
  ui.status.classList.toggle("running", running);
}

function formatControl(input) {
  const value = Number(input.value);
  if (["feedback", "convergence", "motion", "glide", "gate", "mix", "outputGain"].includes(input.id)) {
    return `${Math.round(value * 100)}%`;
  }
  if (input.id === "bpm") return `${Math.round(value)} BPM`;
  if (input.id === "delayMs" || input.id === "delaySpreadMs") return `${Math.round(value)} ms`;
  if (input.id === "shiftHz") return `${Math.round(value)} Hz`;
  return String(value);
}

function allParams() {
  return Object.fromEntries($$("[data-param]").map(input => [input.dataset.param, Number(input.value)]));
}

function post(message) {
  state.processor?.port.postMessage(message);
}

function openFilePicker() {
  // Clearing the value makes choosing the same file again emit `change`.
  ui.fileInput.value = "";
  ui.fileInput.click();
}

async function disconnectExternalSource() {
  state.externalNode?.disconnect();
  state.externalNode = null;
  if (state.microphoneStream) {
    state.microphoneStream.getTracks().forEach(track => track.stop());
    state.microphoneStream = null;
  }
  ui.filePlayer.pause();
}

async function connectSelectedSource() {
  if (!state.context || !state.processor) return;
  await disconnectExternalSource();
  showError();

  if (state.source === "microphone") {
    if (!navigator.mediaDevices?.getUserMedia) throw new Error("Microphone input is unavailable in this browser or insecure context.");
    state.microphoneStream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false }
    });
    state.externalNode = state.context.createMediaStreamSource(state.microphoneStream);
    state.externalNode.connect(state.processor);
    post({ type: "source", value: "external" });
  } else if (state.source === "file") {
    if (!ui.filePlayer.src) throw new Error("Choose an audio file before using file input.");
    state.fileNode ||= state.context.createMediaElementSource(ui.filePlayer);
    state.externalNode = state.fileNode;
    state.externalNode.connect(state.processor);
    post({ type: "source", value: "external" });
    await ui.filePlayer.play();
  } else {
    post({ type: "source", value: state.source });
  }
}

async function startAudio() {
  showError();
  ui.start.disabled = true;
  try {
    if (!state.context) {
      const AudioContextClass = window.AudioContext || window.webkitAudioContext;
      if (!AudioContextClass) throw new Error("This browser does not support Web Audio.");
      state.context = new AudioContextClass({ latencyHint: "interactive" });
      await state.context.audioWorklet.addModule("./dsp-worklet.js");

      state.processor = new AudioWorkletNode(state.context, "murmuration-processor", {
        numberOfInputs: 1,
        numberOfOutputs: 1,
        outputChannelCount: [2]
      });
      state.analyser = state.context.createAnalyser();
      state.analyser.fftSize = 2048;
      state.analyser.smoothingTimeConstant = 0.78;
      state.processor.connect(state.analyser).connect(state.context.destination);
      state.processor.port.onmessage = ({ data }) => {
        if (data?.type === "step") updateStep(data.index, data.interval);
      };
      post({ type: "params", values: allParams() });
      post({ type: "mode", value: state.mode });
      post({ type: "direction", value: $('input[name="direction"]:checked').value });
      post({ type: "consonance", value: Number($('input[name="consonance"]:checked').value) });
    }
    await state.context.resume();
    await connectSelectedSource();
    setStatus("Audio running", true);
    ui.start.textContent = "Audio running";
    ui.bypass.disabled = false;
    ui.mute.disabled = false;
    if (!state.animationId) drawVisualization();
  } catch (error) {
    setStatus("Audio stopped");
    ui.start.textContent = state.context ? "Resume audio" : "Start audio";
    showError(error instanceof Error ? error.message : String(error));
  } finally {
    ui.start.disabled = false;
  }
}

function updateStep(index, interval) {
  ui.stepNumber.textContent = String(index + 1);
  ui.stepInterval.textContent = `${interval} semitone${interval === 1 ? "" : "s"}`;
  ui.sequence.forEach((item, itemIndex) => {
    const active = itemIndex === index;
    item.classList.toggle("active", active);
    if (active) item.setAttribute("aria-current", "step");
    else item.removeAttribute("aria-current");
  });
}

function resizeCanvas() {
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  const rect = ui.canvas.getBoundingClientRect();
  const width = Math.max(1, Math.floor(rect.width * ratio));
  const height = Math.max(1, Math.floor(rect.height * ratio));
  if (ui.canvas.width !== width || ui.canvas.height !== height) {
    ui.canvas.width = width;
    ui.canvas.height = height;
  }
}

function canvasColors(context, width, height) {
  context.clearRect(0, 0, width, height);
  context.fillStyle = "#0c0f0d";
  context.fillRect(0, 0, width, height);
  context.strokeStyle = "#202521";
  context.lineWidth = 1;
  for (let row = 1; row < 4; row++) {
    context.beginPath();
    context.moveTo(0, height * row / 4);
    context.lineTo(width, height * row / 4);
    context.stroke();
  }
  const gradient = context.createLinearGradient(0, 0, width, 0);
  gradient.addColorStop(0, "#c8f35b");
  gradient.addColorStop(0.55, "#87e9bb");
  gradient.addColorStop(1, "#ff7657");
  return gradient;
}

function drawVisualization() {
  state.animationId = requestAnimationFrame(drawVisualization);
  if (!state.analyser) return;
  resizeCanvas();
  const context = ui.canvas.getContext("2d");
  const { width, height } = ui.canvas;
  const gradient = canvasColors(context, width, height);
  const buffer = new Uint8Array(state.analyser.frequencyBinCount);

  if (state.view === "spectrum") {
    state.analyser.getByteFrequencyData(buffer);
    const bars = Math.min(128, buffer.length);
    const barWidth = width / bars;
    context.fillStyle = gradient;
    for (let index = 0; index < bars; index++) {
      const sourceIndex = Math.floor((index / bars) ** 2 * (buffer.length - 1));
      const level = buffer[sourceIndex] / 255;
      context.fillRect(index * barWidth, height * (1 - level), Math.max(1, barWidth - 1), height * level);
    }
  } else {
    state.analyser.getByteTimeDomainData(buffer);
    context.strokeStyle = gradient;
    context.lineWidth = Math.max(2, width / 500);
    context.beginPath();
    buffer.forEach((value, index) => {
      const x = index / (buffer.length - 1) * width;
      const y = value / 255 * height;
      if (index === 0) context.moveTo(x, y);
      else context.lineTo(x, y);
    });
    context.stroke();
  }

  state.analyser.getByteTimeDomainData(buffer);
  let squareSum = 0;
  for (const value of buffer) squareSum += ((value - 128) / 128) ** 2;
  const rms = Math.sqrt(squareSum / buffer.length);
  const decibels = rms > 0 ? 20 * Math.log10(rms) : -60;
  ui.meter.style.width = `${Math.max(0, Math.min(100, (decibels + 60) / 60 * 100))}%`;
}

ui.start.addEventListener("click", startAudio);

ui.bypass.addEventListener("click", () => {
  const pressed = ui.bypass.getAttribute("aria-pressed") !== "true";
  setPressed(ui.bypass, pressed);
  post({ type: "bypass", value: pressed });
});

ui.mute.addEventListener("click", () => {
  const pressed = ui.mute.getAttribute("aria-pressed") !== "true";
  setPressed(ui.mute, pressed);
  post({ type: "mute", value: pressed });
  setStatus(pressed ? "Emergency mute active" : "Audio running", !pressed);
});

$$("[data-param]").forEach(input => {
  const output = $(`output[for="${input.id}"]`);
  const update = () => {
    output.value = formatControl(input);
    post({ type: "params", values: { [input.dataset.param]: Number(input.value) } });
  };
  input.addEventListener("input", update);
  update();
});

$$('input[name="mode"]').forEach(input => input.addEventListener("change", () => {
  if (!input.checked) return;
  state.mode = input.value;
  $("#murmuration-controls").hidden = state.mode !== "murmuration";
  $("#phrygian-controls").hidden = state.mode !== "phrygian";
  post({ type: "mode", value: state.mode });
}));

$$('input[name="consonance"]').forEach(input => input.addEventListener("change", () => {
  if (input.checked) post({ type: "consonance", value: Number(input.value) });
}));

$$('input[name="direction"]').forEach(input => input.addEventListener("change", () => {
  if (input.checked) post({ type: "direction", value: input.value });
}));

$$('input[name="source"]').forEach(input => input.addEventListener("change", async () => {
  if (!input.checked) return;
  state.source = input.value;
  $$(".source-card").forEach(card => card.classList.toggle("selected", card.contains(input)));
  if (state.source === "file" && !ui.filePlayer.src) {
    openFilePicker();
    return;
  }
  if (state.context?.state === "running") {
    try {
      await connectSelectedSource();
    } catch (error) {
      showError(error instanceof Error ? error.message : String(error));
    }
  }
}));

ui.replaceFile.addEventListener("click", openFilePicker);

ui.fileInput.addEventListener("change", async () => {
  const file = ui.fileInput.files?.[0];
  if (!file) return;
  ui.filePlayer.pause();
  if (state.objectUrl) URL.revokeObjectURL(state.objectUrl);
  state.objectUrl = URL.createObjectURL(file);
  ui.filePlayer.loop = true;
  ui.filePlayer.currentTime = 0;
  ui.filePlayer.src = state.objectUrl;
  ui.filePlayer.load();
  ui.fileName.textContent = file.name;
  state.source = "file";
  const radio = $('input[name="source"][value="file"]');
  radio.checked = true;
  $$(".source-card").forEach(card => card.classList.toggle("selected", card.contains(radio)));
  if (state.context?.state === "running") {
    try {
      await connectSelectedSource();
    } catch (error) {
      showError(error instanceof Error ? error.message : String(error));
    }
  }
});

$$("[data-view]").forEach(button => button.addEventListener("click", () => {
  state.view = button.dataset.view;
  $$("[data-view]").forEach(item => {
    const active = item === button;
    item.classList.toggle("active", active);
    item.setAttribute("aria-pressed", String(active));
  });
  ui.canvas.setAttribute("aria-label", state.view === "waveform" ? "Live output waveform" : "Live output spectrum");
}));

window.addEventListener("beforeunload", () => {
  state.microphoneStream?.getTracks().forEach(track => track.stop());
  if (state.objectUrl) URL.revokeObjectURL(state.objectUrl);
});
