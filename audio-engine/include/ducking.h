#ifndef DOCSHORT_DUCKING_H
#define DOCSHORT_DUCKING_H

namespace docshort {
namespace audio {

struct DuckingConfig {
    float reduction_db;
    float attack_ms;
    float release_ms;
    float threshold_db;
    int sample_rate;
};

class DuckingProcessor {
public:
    void process(float* target, int num_samples, const float* sidechain, int sidechain_samples, const DuckingConfig& config);
};

}  // namespace audio
}  // namespace docshort

#endif /* DOCSHORT_DUCKING_H */
