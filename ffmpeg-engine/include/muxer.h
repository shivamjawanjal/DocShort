#ifndef DOCSHORT_MUXER_H
#define DOCSHORT_MUXER_H

#include <cstdint>
#include <string>

namespace docshort {
namespace ffmpeg {

class Muxer {
public:
    explicit Muxer(const std::string& output_path);
    ~Muxer();

    Muxer(const Muxer&) = delete;
    Muxer& operator=(const Muxer&) = delete;

    bool open();
    void close();
    bool write_video_packet(const uint8_t* data, int size, int64_t pts, int64_t dts);
    bool write_audio_packet(const uint8_t* data, int size, int64_t pts, int64_t dts);

private:
    std::string output_path_;
    void* fmt_ctx_ = nullptr;
    void* video_stream_ = nullptr;
    void* audio_stream_ = nullptr;
};

}  // namespace ffmpeg
}  // namespace docshort

#endif /* DOCSHORT_MUXER_H */
