cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(independent_lc3_target)
if(NOT LC3_DIAG_NONCE MATCHES "^[0-9a-f]+$" OR NOT DEFINED LC3_DIAG_NONCE)
  message(FATAL_ERROR "LC3_DIAG_NONCE must be a fresh 32-digit hex nonce")
endif()
set(REPO ${CMAKE_CURRENT_SOURCE_DIR}/../../..)
set(EMBED_ARGS --root ${REPO}/tests/fixtures/lc3_reference)
if(LC3_SQAM_ROOT)
  if(NOT LC3_SQAM_SOURCE OR NOT LC3_SQAM_PROFILE)
    message(FATAL_ERROR "Private SQAM requires explicit source and profile")
  endif()
  set(EMBED_ARGS --root ${LC3_SQAM_ROOT} --sqam --source ${LC3_SQAM_SOURCE} --profile ${LC3_SQAM_PROFILE})
endif()
execute_process(COMMAND ${Python3_EXECUTABLE} ${REPO}/scripts/lc3_decode_embed.py
  ${EMBED_ARGS} --nonce ${LC3_DIAG_NONCE}
  OUTPUT_FILE ${CMAKE_CURRENT_BINARY_DIR}/diagnostic_cases.h
  COMMAND_ERROR_IS_FATAL ANY)
target_sources(app PRIVATE src/main.c ${REPO}/src/audio_decode.c ${REPO}/src/audio_stats.c)
target_include_directories(app PRIVATE ${REPO}/src ${CMAKE_CURRENT_BINARY_DIR})
target_compile_options(app PRIVATE -Wall -Werror)
file(CREATE_LINK "${CMAKE_BINARY_DIR}/compile_commands.json"
  "${CMAKE_CURRENT_SOURCE_DIR}/compile_commands.json" SYMBOLIC)
