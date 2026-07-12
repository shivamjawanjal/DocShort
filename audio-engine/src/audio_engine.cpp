#include "audio_engine.h"
#include <cstdlib>
#include <cstring>

struct AudioEngine {
    int sample_rate;
    int channels;
};

AudioEngine* audio_engine_create(int sample_rate, int channels) {
    AudioEngine* engine = (AudioEngine*)std::malloc(sizeof(AudioEngine));
    engine->sample_rate = sample_rate;
    engine->channels = channels;
    return engine;
}

float* audio_engine_decode(AudioEngine* engine, const char* path, int* out_num_samples, int* out_channels, int* out_sample_rate) {
    (void)engine;
    (void)path;
    *out_num_samples = 0;
    *out_channels = 0;
    *out_sample_rate = 0;
    return nullptr;
}

void audio_engine_free_buffer(float* buffer) {
    std::free(buffer);
}

float* audio_engine_mix(AudioEngine* engine, const float** buffers, const float* gains, int count, int num_samples, int channels) {
    (void)engine;
    (void)buffers;
    (void)gains;
    (void)count;
    (void)num_samples;
    (void)channels;
    return nullptr;
}

void audio_engine_duck(float* target, int target_samples, const float* sidechain, int sidechain_samples, float reduction_db, float attack_ms, float release_ms, float threshold_db, int sample_rate) {
    (void)target;
    (void)target_samples;
    (void)sidechain;
    (void)sidechain_samples;
    (void)reduction_db;
    (void)attack_ms;
    (void)release_ms;
    (void)threshold_db;
    (void)sample_rate;
}

void audio_engine_fade(float* buffer, int num_samples, int fade_samples, int fade_in) {
    (void)buffer;
    (void)num_samples;
    (void)fade_samples;
    (void)fade_in;
}

void audio_engine_destroy(AudioEngine* engine) {
    std::free(engine);
}
