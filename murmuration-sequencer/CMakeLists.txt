cmake_minimum_required(VERSION 3.16)
project(murmuration_sequencer_dsp LANGUAGES CXX)

add_library(murmuration_dsp STATIC
  core/dsp_engine.cpp
)
target_include_directories(murmuration_dsp PUBLIC
  "${CMAKE_CURRENT_SOURCE_DIR}/core"
)
target_compile_features(murmuration_dsp PUBLIC cxx_std_17)
set_target_properties(murmuration_dsp PROPERTIES
  CXX_EXTENSIONS OFF
)

if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
  target_compile_options(murmuration_dsp PRIVATE
    -Wall -Wextra -Wpedantic
  )
endif()

include(CTest)
if(BUILD_TESTING)
  add_executable(murmuration_dsp_tests
    tests/cpp/test_dsp.cpp
  )
  target_link_libraries(murmuration_dsp_tests PRIVATE murmuration_dsp)
  target_compile_features(murmuration_dsp_tests PRIVATE cxx_std_17)
  set_target_properties(murmuration_dsp_tests PROPERTIES CXX_EXTENSIONS OFF)
  if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(murmuration_dsp_tests PRIVATE
      -Wall -Wextra -Wpedantic
    )
  endif()
  add_test(NAME murmuration_dsp_tests COMMAND murmuration_dsp_tests)
endif()
