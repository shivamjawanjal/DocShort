#include "mixer.h"

namespace docshort {
namespace audio {

void Mixer::add_stream(const float* buffer, int num_samples, float gain) {
    (void)buffer;
    (void)num_samples;
    (void)gain;
}

std::vector<float> Mixer::mix(int total_samples, int channels) {
    (void)channels;
    return std::vector<float>(total_samples, 0.0f);
}

}  // namespace audio
}  // namespace docshort
