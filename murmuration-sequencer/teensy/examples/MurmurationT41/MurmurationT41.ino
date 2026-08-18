#include <Audio.h>
#include <MurmurationAudioStream.h>
#include <MurmurationPortableAdapter.h>

#include <stdlib.h>
#include <string.h>

using murmuration_teensy::Consonance;
using murmuration_teensy::Direction;
using murmuration_teensy::Mode;
using murmuration_teensy::MurmurationAudioStream;
using murmuration_teensy::Parameters;
using murmuration_teensy::PortableEngineAdapter;

AudioInputI2S2 audioInput;
PortableEngineAdapter portableEngine;
MurmurationAudioStream effect(portableEngine);
AudioOutputI2S2 audioOutput;

AudioConnection inputLeft(audioInput, 0, effect, 0);
AudioConnection inputRight(audioInput, 1, effect, 1);
AudioConnection outputLeft(effect, 0, audioOutput, 0);
AudioConnection outputRight(effect, 1, audioOutput, 1);

namespace {

constexpr size_t kCommandLength = 128;
char commandBuffer[kCommandLength];
size_t commandLength = 0;
Parameters parameters;

const char* modeName(Mode mode) {
  return mode == Mode::Phrygian ? "phrygian" : "murmuration";
}

const char* consonanceName(Consonance consonance) {
  switch (consonance) {
    case Consonance::Fifth:
      return "fifth";
    case Consonance::Octave:
      return "octave";
    default:
      return "unison";
  }
}

const char* directionName(Direction direction) {
  switch (direction) {
    case Direction::Reverse:
      return "reverse";
    case Direction::PingPong:
      return "pingpong";
    default:
      return "forward";
  }
}

bool parseFloatInRange(const char* text,
                       float minimum,
                       float maximum,
                       float& result) {
  if (text == nullptr) {
    return false;
  }
  char* end = nullptr;
  const float value = strtof(text, &end);
  if (end == text || *end != '\0' || !isfinite(value) || value < minimum ||
      value > maximum) {
    return false;
  }
  result = value;
  return true;
}

bool parseBoolean(const char* text, bool& result) {
  if (text == nullptr) {
    return false;
  }
  if (strcmp(text, "on") == 0 || strcmp(text, "1") == 0 ||
      strcmp(text, "true") == 0) {
    result = true;
    return true;
  }
  if (strcmp(text, "off") == 0 || strcmp(text, "0") == 0 ||
      strcmp(text, "false") == 0) {
    result = false;
    return true;
  }
  return false;
}

void applyParameters() {
  effect.setParameters(parameters);
  Serial.println("ok");
}

void printHelp() {
  Serial.println("Commands:");
  Serial.println("  mode murmuration|phrygian");
  Serial.println("  bpm 30..240        mix 0..1");
  Serial.println("  delay 5..600       spread 0..200");
  Serial.println("  feedback 0..0.92   shift 0..240");
  Serial.println("  convergence 0..1   motion 0..1");
  Serial.println("  consonance unison|fifth|octave");
  Serial.println("  direction forward|reverse|pingpong");
  Serial.println("  glide 0..1         gate 0.05..1");
  Serial.println("  bypass on|off      reset");
  Serial.println("  status              cpu-reset");
}

void printStatus() {
  Serial.printf("ready=%s bypass=%s mode=%s bpm=%.2f mix=%.3f\n",
                effect.isReady() ? "yes" : "no",
                parameters.bypass ? "on" : "off",
                modeName(parameters.mode),
                parameters.bpm,
                parameters.mix);
  Serial.printf(
      "delay=%.2f spread=%.2f feedback=%.3f shift=%.2f convergence=%.3f "
      "motion=%.3f consonance=%s\n",
      parameters.delayMs,
      parameters.delaySpreadMs,
      parameters.feedback,
      parameters.shiftHz,
      parameters.convergence,
      parameters.motion,
      consonanceName(parameters.consonance));
  Serial.printf("direction=%s glide=%.3f gate=%.3f\n",
                directionName(parameters.direction),
                parameters.glide,
                parameters.gate);
  Serial.printf("audio_cpu=%.2f%% max=%.2f%% blocks=%u max=%u\n",
                AudioProcessorUsage(),
                AudioProcessorUsageMax(),
                AudioMemoryUsage(),
                AudioMemoryUsageMax());
}

void processCommand(char* line) {
  char* save = nullptr;
  const char* command = strtok_r(line, " \t", &save);
  const char* value = strtok_r(nullptr, " \t", &save);
  const char* extra = strtok_r(nullptr, " \t", &save);
  if (command == nullptr) {
    return;
  }
  if (extra != nullptr) {
    Serial.println("error: too many arguments");
    return;
  }

  if (strcmp(command, "help") == 0 && value == nullptr) {
    printHelp();
  } else if (strcmp(command, "status") == 0 && value == nullptr) {
    printStatus();
  } else if (strcmp(command, "reset") == 0 && value == nullptr) {
    effect.requestReset();
    Serial.println("ok");
  } else if (strcmp(command, "cpu-reset") == 0 && value == nullptr) {
    AudioProcessorUsageMaxReset();
    AudioMemoryUsageMaxReset();
    Serial.println("ok");
  } else if (strcmp(command, "mode") == 0 && value != nullptr) {
    if (strcmp(value, "murmuration") == 0) {
      parameters.mode = Mode::Murmuration;
    } else if (strcmp(value, "phrygian") == 0) {
      parameters.mode = Mode::Phrygian;
    } else {
      Serial.println("error: mode must be murmuration or phrygian");
      return;
    }
    applyParameters();
  } else if (strcmp(command, "consonance") == 0 && value != nullptr) {
    if (strcmp(value, "unison") == 0) {
      parameters.consonance = Consonance::Unison;
    } else if (strcmp(value, "fifth") == 0) {
      parameters.consonance = Consonance::Fifth;
    } else if (strcmp(value, "octave") == 0) {
      parameters.consonance = Consonance::Octave;
    } else {
      Serial.println("error: consonance must be unison, fifth, or octave");
      return;
    }
    applyParameters();
  } else if (strcmp(command, "direction") == 0 && value != nullptr) {
    if (strcmp(value, "forward") == 0) {
      parameters.direction = Direction::Forward;
    } else if (strcmp(value, "reverse") == 0) {
      parameters.direction = Direction::Reverse;
    } else if (strcmp(value, "pingpong") == 0) {
      parameters.direction = Direction::PingPong;
    } else {
      Serial.println("error: direction must be forward, reverse, or pingpong");
      return;
    }
    applyParameters();
  } else if (strcmp(command, "bypass") == 0) {
    if (!parseBoolean(value, parameters.bypass)) {
      Serial.println("error: bypass must be on or off");
      return;
    }
    applyParameters();
  } else {
    float* target = nullptr;
    float minimum = 0.0f;
    float maximum = 1.0f;
    if (strcmp(command, "bpm") == 0) {
      target = &parameters.bpm;
      minimum = 30.0f;
      maximum = 240.0f;
    } else if (strcmp(command, "mix") == 0) {
      target = &parameters.mix;
    } else if (strcmp(command, "delay") == 0) {
      target = &parameters.delayMs;
      minimum = 5.0f;
      maximum = 600.0f;
    } else if (strcmp(command, "spread") == 0) {
      target = &parameters.delaySpreadMs;
      maximum = 200.0f;
    } else if (strcmp(command, "feedback") == 0) {
      target = &parameters.feedback;
      maximum = 0.92f;
    } else if (strcmp(command, "shift") == 0) {
      target = &parameters.shiftHz;
      maximum = 240.0f;
    } else if (strcmp(command, "convergence") == 0) {
      target = &parameters.convergence;
    } else if (strcmp(command, "motion") == 0) {
      target = &parameters.motion;
    } else if (strcmp(command, "glide") == 0) {
      target = &parameters.glide;
    } else if (strcmp(command, "gate") == 0) {
      target = &parameters.gate;
      minimum = 0.05f;
    }

    float parsed = 0.0f;
    if (target == nullptr ||
        !parseFloatInRange(value, minimum, maximum, parsed)) {
      Serial.println("error: unknown command or value outside allowed range");
      return;
    }
    *target = parsed;
    applyParameters();
  }
}

void readSerial() {
  while (Serial.available() > 0) {
    const char next = static_cast<char>(Serial.read());
    if (next == '\r') {
      continue;
    }
    if (next == '\n') {
      commandBuffer[commandLength] = '\0';
      processCommand(commandBuffer);
      commandLength = 0;
    } else if (commandLength + 1 < kCommandLength) {
      commandBuffer[commandLength++] = next;
    } else {
      commandLength = 0;
      Serial.println("error: command too long");
    }
  }
}

}  // namespace

void setup() {
  Serial.begin(115200);
  AudioMemory(80);
  parameters = Parameters{};
  effect.setParameters(parameters);

  if (!effect.begin()) {
    Serial.println("error: portable DSP engine failed to initialize");
  }
  delay(50);
  Serial.println("Murmuration Sequencer Teensy 4.1 ready; type help");
  printStatus();
}

void loop() {
  readSerial();
}
