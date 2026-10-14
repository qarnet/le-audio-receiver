cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(independent_lc3_decode)
file(CREATE_LINK "${CMAKE_BINARY_DIR}/compile_commands.json"
  "${CMAKE_CURRENT_SOURCE_DIR}/compile_commands.json" SYMBOLIC)
target_sources(app PRIVATE src/main.c
  ../../../src/audio_decode.c ../../../src/audio_stats.c
  ../../../src/audio_stream_session.c ../../../src/audio_modea.c
  ../../../src/audio_iso_seq.c)
target_include_directories(app PRIVATE ../../../src)
target_compile_options(app PRIVATE -Wall -Werror)
# Keep Nix libc fortification enabled: its headers require optimization.
target_compile_options(native_simulator INTERFACE -O2 -Werror)
option(PB044_STRICT_FP "Diagnostic compiler arithmetic isolation, not production acceptance" OFF)
if(PB044_STRICT_FP)
  # Zephyr's module flags arrive through linked interface libraries, after
  # PRIVATE options. Add a final interface rather than silently letting the
  # module's later -ffast-math override this diagnostic isolation.
  add_library(pb044_strict_fp INTERFACE)
  target_compile_options(pb044_strict_fp INTERFACE -fno-fast-math -ffp-contract=off)
  target_link_libraries(liblc3 PRIVATE pb044_strict_fp)
endif()
option(PB044_SYNTHESIS_TRACE "Bounded passthrough IMDCT arithmetic diagnosis" OFF)
if(PB044_SYNTHESIS_TRACE)
  target_sources(app PRIVATE src/synthesis_trace.c)
  target_include_directories(app PRIVATE ${ZEPHYR_LIBLC3_MODULE_DIR}/src)
  target_compile_definitions(app PRIVATE LC3_PLUS=0 LC3_PLUS_HR=0)
  target_link_options(app PUBLIC -Wl,--wrap=lc3_mdct_inverse -Wl,--wrap=lc3_sns_synthesize)
endif()
option(PB044_STAGE_TRACE "Bounded passthrough codec-stage diagnosis, not acceptance" OFF)
if(PB044_STAGE_TRACE)
  target_sources(app PRIVATE src/stage_trace.c)
  target_include_directories(app PRIVATE ${ZEPHYR_LIBLC3_MODULE_DIR}/src)
  target_compile_definitions(app PRIVATE LC3_PLUS=0 LC3_PLUS_HR=0)
  target_link_options(app PUBLIC -Wl,--wrap=lc3_tns_synthesize)
endif()
