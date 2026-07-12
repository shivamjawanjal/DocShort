#include "ffmpeg_engine.h"
#include <cstdlib>
#include <cstring>

VideoEncoder* video_encoder_create(int width, int height, int fps, const VideoConfig* config) {
    (void)width;
    (void)height;
    (void)fps;
    (void)config;
    return nullptr;
}

int video_encoder_send_frame(VideoEncoder* enc, const uint8_t* rgba_data, int64_t pts) {
    (void)enc;
    (void)rgba_data;
    (void)pts;
    return -1;
}

int video_encoder_receive_packet(VideoEncoder* enc, uint8_t* out_data, int* out_size, int64_t* out_pts) {
    (void)enc;
    (void)out_data;
    (void)out_size;
    (void)out_pts;
    return -1;
}

void video_encoder_destroy(VideoEncoder* enc) {
    std::free(enc);
}

AudioEncoder* audio_encoder_create(int sample_rate, int channels, const AudioConfig* config) {
    (void)sample_rate;
    (void)channels;
    (void)config;
    return nullptr;
}

int audio_encoder_send_samples(AudioEncoder* enc, const float* pcm_data, int num_samples) {
    (void)enc;
    (void)pcm_data;
    (void)num_samples;
    return -1;
}

int audio_encoder_receive_packet(AudioEncoder* enc, uint8_t* out_data, int* out_size, int64_t* out_pts) {
    (void)enc;
    (void)out_data;
    (void)out_size;
    (void)out_pts;
    return -1;
}

void audio_encoder_destroy(AudioEncoder* enc) {
    std::free(enc);
}

Muxer* muxer_create(const char* output_path, const VideoConfig* video_cfg, const AudioConfig* audio_cfg) {
    (void)output_path;
    (void)video_cfg;
    (void)audio_cfg;
    return nullptr;
}

int muxer_write_video_packet(Muxer* mux, const uint8_t* data, int size, int64_t pts, int64_t dts) {
    (void)mux;
    (void)data;
    (void)size;
    (void)pts;
    (void)dts;
    return -1;
}

int muxer_write_audio_packet(Muxer* mux, const uint8_t* data, int size, int64_t pts, int64_t dts) {
    (void)mux;
    (void)data;
    (void)size;
    (void)pts;
    (void)dts;
    return -1;
}

void muxer_close(Muxer* mux) {
    std::free(mux);
}
