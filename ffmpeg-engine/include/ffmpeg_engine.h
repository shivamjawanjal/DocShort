#ifndef DOCSHORT_FFMPEG_ENGINE_H
#define DOCSHORT_FFMPEG_ENGINE_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct VideoEncoder VideoEncoder;
typedef struct AudioEncoder AudioEncoder;
typedef struct Muxer Muxer;

typedef struct {
    int bitrate;
    int crf;
    const char* preset;
    const char* hwaccel;
} VideoConfig;

typedef struct {
    int bitrate;
} AudioConfig;

VideoEncoder* video_encoder_create(int width, int height, int fps, const VideoConfig* config);
int video_encoder_send_frame(VideoEncoder* enc, const uint8_t* rgba_data, int64_t pts);
int video_encoder_receive_packet(VideoEncoder* enc, uint8_t* out_data, int* out_size, int64_t* out_pts);
void video_encoder_destroy(VideoEncoder* enc);

AudioEncoder* audio_encoder_create(int sample_rate, int channels, const AudioConfig* config);
int audio_encoder_send_samples(AudioEncoder* enc, const float* pcm_data, int num_samples);
int audio_encoder_receive_packet(AudioEncoder* enc, uint8_t* out_data, int* out_size, int64_t* out_pts);
void audio_encoder_destroy(AudioEncoder* enc);

Muxer* muxer_create(const char* output_path, const VideoConfig* video_cfg, const AudioConfig* audio_cfg);
int muxer_write_video_packet(Muxer* mux, const uint8_t* data, int size, int64_t pts, int64_t dts);
int muxer_write_audio_packet(Muxer* mux, const uint8_t* data, int size, int64_t pts, int64_t dts);
void muxer_close(Muxer* mux);

#ifdef __cplusplus
}
#endif

#endif /* DOCSHORT_FFMPEG_ENGINE_H */
