#ifndef DOCSHORT_MIXER_H
#define DOCSHORT_MIXER_H

#include <vector>

namespace docshort {
namespace audio {

class Mixer {
public:
    void add_stream(const float* buffer, int num_samples, float gain);
    std::vector<float> mix(int total_samples, int channels);
};

}  // namespace audio
}  // namespace docshort

#endif /* DOCSHORT_MIXER_H */
