#ifndef DOCSHORT_AUDIO_ENGINE_H
#define DOCSHORT_AUDIO_ENGINE_H

#ifdef __cplusplus
extern "C" {
#endif

typedef struct AudioEngine AudioEngine;

AudioEngine* audio_engine_create(int sample_rate, int channels);
float* audio_engine_decode(AudioEngine* engine, const char* path, int* out_num_samples, int* out_channels, int* out_sample_rate);
void audio_engine_free_buffer(float* buffer);
float* audio_engine_mix(AudioEngine* engine, const float** buffers, const float* gains, int count, int num_samples, int channels);
void audio_engine_duck(float* target, int target_samples, const float* sidechain, int sidechain_samples, float reduction_db, float attack_ms, float release_ms, float threshold_db, int sample_rate);
void audio_engine_fade(float* buffer, int num_samples, int fade_samples, int fade_in);
void audio_engine_destroy(AudioEngine* engine);

#ifdef __cplusplus
}
#endif

#endif /* DOCSHORT_AUDIO_ENGINE_H */
