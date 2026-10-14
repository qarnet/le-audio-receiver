cmake_minimum_required(VERSION 3.20.0)
get_filename_component(REPOSITORY "${CMAKE_CURRENT_SOURCE_DIR}/../../.." ABSOLUTE)
set(KCONFIG_ROOT "${REPOSITORY}/Kconfig")
set(DTC_OVERLAY_FILE "${REPOSITORY}/boards/nrf54l15dk_nrf54l15_cpuapp.overlay")
list(APPEND EXTRA_DTC_OVERLAY_FILE "${CMAKE_CURRENT_SOURCE_DIR}/isolation.overlay")
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(independent_audio_words)
if(NOT WORD_FIXTURE OR NOT EXISTS "${WORD_FIXTURE}/word_vectors.h")
  message(FATAL_ERROR "WORD_FIXTURE must identify an external generated word fixture")
endif()
file(CREATE_LINK "${CMAKE_BINARY_DIR}/compile_commands.json"
  "${CMAKE_CURRENT_SOURCE_DIR}/compile_commands.json" SYMBOLIC)
configure_file("${WORD_FIXTURE}/word_vectors.h" "${CMAKE_BINARY_DIR}/word_vectors.h" COPYONLY)
configure_file("${WORD_FIXTURE}/fixture.json" "${CMAKE_BINARY_DIR}/fixture.json" COPYONLY)
set(WORD_SOURCES ${CMAKE_CURRENT_SOURCE_DIR}/src/main.c
  ${REPOSITORY}/src/audio_i2s.c ${REPOSITORY}/src/audio_asrc.c
  ${REPOSITORY}/src/audio_rate_convert.c ${REPOSITORY}/src/audio_clock_actuator_none.c
  ${REPOSITORY}/src/audio_timing_none.c ${REPOSITORY}/src/audio_stats.c
  ${REPOSITORY}/src/audio_perf.c)
target_sources(app PRIVATE ${WORD_SOURCES})
file(GLOB WORD_HEADERS CONFIGURE_DEPENDS "${REPOSITORY}/src/*.h")
set(WORD_PROVENANCE ${WORD_SOURCES} ${WORD_HEADERS}
  ${REPOSITORY}/Kconfig ${REPOSITORY}/boards/nrf54l15dk_nrf54l15_cpuapp.overlay
  ${CMAKE_CURRENT_SOURCE_DIR}/isolation.overlay ${CMAKE_CURRENT_SOURCE_DIR}/prj.conf
  ${CMAKE_CURRENT_SOURCE_DIR}/CMakeLists.txt)
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS ${WORD_PROVENANCE})
set(WORD_HASHES "{\n")
foreach(path IN LISTS WORD_PROVENANCE)
  file(SHA256 "${path}" digest)
  file(RELATIVE_PATH relative "${REPOSITORY}" "${path}")
  string(APPEND WORD_HASHES "  \"${relative}\": \"${digest}\",\n")
endforeach()
string(REGEX REPLACE ",\n$" "\n" WORD_HASHES "${WORD_HASHES}")
string(APPEND WORD_HASHES "}\n")
file(WRITE "${CMAKE_BINARY_DIR}/source-hashes.json" "${WORD_HASHES}")
target_include_directories(app PRIVATE ${REPOSITORY}/src "${CMAKE_BINARY_DIR}")
target_compile_options(app PRIVATE -Wall -Werror)
