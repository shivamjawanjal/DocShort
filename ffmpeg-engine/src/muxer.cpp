#include "muxer.h"

namespace docshort {
namespace ffmpeg {

Muxer::Muxer(const std::string& output_path) : output_path_(output_path) {}

Muxer::~Muxer() {
    close();
}

bool Muxer::open() {
    // TODO: Initialize AVFormatContext, create streams
    return false;
}

void Muxer::close() {
    // TODO: Close AVFormatContext, free resources
}

bool Muxer::write_video_packet(const uint8_t* data, int size, int64_t pts, int64_t dts) {
    (void)data;
    (void)size;
    (void)pts;
    (void)dts;
    return false;
}

bool Muxer::write_audio_packet(const uint8_t* data, int size, int64_t pts, int64_t dts) {
    (void)data;
    (void)size;
    (void)pts;
    (void)dts;
    return false;
}

}  // namespace ffmpeg
}  // namespace docshort
