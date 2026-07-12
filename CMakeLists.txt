cmake_minimum_required(VERSION 3.20)
project(DocShort VERSION 0.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)

# Find FFmpeg
find_package(PkgConfig REQUIRED)
pkg_check_modules(AVCODEC REQUIRED libavcodec>=58)
pkg_check_modules(AVFORMAT REQUIRED libavformat>=58)
pkg_check_modules(AVUTIL REQUIRED libavutil>=56)
pkg_check_modules(SWRESAMPLE REQUIRED libswresample>=3)

# Audio Engine
add_library(audio_engine STATIC
    audio-engine/src/audio_engine.cpp
    audio-engine/src/mixer.cpp
    audio-engine/src/ducking.cpp
    audio-engine/src/decoder.cpp
    audio-engine/src/encoder.cpp
)
target_include_directories(audio_engine PUBLIC audio-engine/include)
target_link_libraries(audio_engine PUBLIC
    ${AVCODEC_LIBRARIES}
    ${AVFORMAT_LIBRARIES}
    ${AVUTIL_LIBRARIES}
    ${SWRESAMPLE_LIBRARIES}
)
target_compile_options(audio_engine PUBLIC ${AVCODEC_CFLAGS} ${AVFORMAT_CFLAGS} ${AVUTIL_CFLAGS} ${SWRESAMPLE_CFLAGS})

# FFmpeg Engine
add_library(ffmpeg_engine STATIC
    ffmpeg-engine/src/ffmpeg_engine.cpp
    ffmpeg-engine/src/transcoder.cpp
    ffmpeg-engine/src/hwaccel.cpp
    ffmpeg-engine/src/muxer.cpp
)
target_include_directories(ffmpeg_engine PUBLIC ffmpeg-engine/include)
target_link_libraries(ffmpeg_engine PUBLIC
    ${AVCODEC_LIBRARIES}
    ${AVFORMAT_LIBRARIES}
    ${AVUTIL_LIBRARIES}
)
target_compile_options(ffmpeg_engine PUBLIC ${AVCODEC_CFLAGS} ${AVFORMAT_CFLAGS} ${AVUTIL_CFLAGS})

# Tests
enable_testing()
add_subdirectory(audio-engine/tests)
add_subdirectory(ffmpeg-engine/tests)
