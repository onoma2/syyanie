#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
build="$root/build"
mkdir -p "$build"

cxx="${CXX:-g++}"
common=(-std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror)

"$cxx" "${common[@]}" -I"$root/core" \
  "$root/core/dsp_engine.cpp" "$root/tests/cpp/test_dsp.cpp" \
  -o "$build/murmuration_dsp_tests"
"$build/murmuration_dsp_tests"

"$cxx" "${common[@]}" -I"$root/core" -I"$root/teensy/tests/stubs" \
  -I"$root/teensy/src" "$root/core/dsp_engine.cpp" \
  "$root/teensy/src/MurmurationAudioStream.cpp" \
  "$root/teensy/tests/static_compile.cpp" \
  -o "$build/murmuration_teensy_static"
"$build/murmuration_teensy_static"

"$cxx" -x c++ "${common[@]}" -I"$root/core" \
  -I"$root/teensy/tests/stubs" -I"$root/teensy/src" \
  -c "$root/teensy/examples/MurmurationT41/MurmurationT41.ino" \
  -o "$build/MurmurationT41.o"

python3 "$root/tests/browser/test_browser_contract.py"
