#include "MurmurationAudioStream.h"
#include "MurmurationPortableAdapter.h"

int main() {
  murmuration_teensy::PortableEngineAdapter engine;
  murmuration_teensy::MurmurationAudioStream stream(engine);
  murmuration_teensy::Parameters parameters;
  stream.setParameters(parameters);
  stream.requestReset();
  if (!stream.begin()) {
    return 1;
  }
  stream.update();
  return stream.isReady() ? 0 : 2;
}
