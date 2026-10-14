cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(audio_sdu_trace_tests)
target_sources(app PRIVATE src/main.c src/transport.c ../../../src/audio_sdu_trace.c
  ../../../src/audio_sdu_trace_adapter.c ../../../src/audio_sdu_trace_shell.c)
target_include_directories(app PRIVATE ../../../src)
target_compile_options(app PRIVATE -Wall -Werror)
target_compile_options(native_simulator INTERFACE -O2 -Werror)
file(CREATE_LINK "${CMAKE_BINARY_DIR}/compile_commands.json"
  "${CMAKE_CURRENT_SOURCE_DIR}/compile_commands.json" SYMBOLIC)
