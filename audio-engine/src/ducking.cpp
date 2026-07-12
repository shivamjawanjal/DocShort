#include "ducking.h"

namespace docshort {
namespace audio {

void DuckingProcessor::process(float* target, int num_samples, const float* sidechain, int sidechain_samples, const DuckingConfig& config) {
    (void)target;
    (void)num_samples;
    (void)sidechain;
    (void)sidechain_samples;
    (void)config;
}

}  // namespace audio
}  // namespace docshort
