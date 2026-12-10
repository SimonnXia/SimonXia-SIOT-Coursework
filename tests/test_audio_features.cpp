#include "../firmware/common/audio_features.hpp"
#include <cassert>
#include <cmath>
#include <iostream>
#include <vector>
int main() {
    using siot::audio_features;
    int16_t zeros[] = {0,0,0,0};
    auto f = audio_features(zeros,4);
    assert(f.valid && f.rms_ac == 0 && f.rms_dbfs == -120 && f.peak_dbfs == -120);
    int16_t dc[] = {1234,1234,1234,1234};
    f = audio_features(dc,4);
    assert(f.valid && f.mean_pcm == 1234 && f.rms_ac == 0 && f.rms_dbfs == -120);
    std::vector<int16_t> sine(1600);
    for (std::size_t i=0;i<sine.size();++i) sine[i]=static_cast<int16_t>(std::lround(16384*std::sin(2*3.141592653589793*1000*i/16000)));
    f=audio_features(sine.data(),sine.size());
    assert(f.valid && std::fabs(f.rms_dbfs - (-9.03089987)) < 0.002 && std::fabs(f.mean_pcm)<0.01);
    int16_t stereo[] = {-1000,32767,1000,-32768,-1000,32767,1000,-32768};
    f = audio_features(stereo,8,2,0);
    assert(f.valid && f.samples==4 && f.clipped_samples==0 && std::fabs(f.rms_ac-1000.0/32768)<1e-12);
    f = audio_features(stereo,8,2,1);
    assert(f.valid && f.clipped_samples==4 && f.mean_pcm==-0.5 && std::fabs(f.rms_ac-32767.5/32768)<1e-12);
    int16_t codec_rails[] = {-32767,32767};
    assert(audio_features(codec_rails,2).clipped_samples==2);
    assert(!audio_features(nullptr,4).valid);
    assert(!audio_features(zeros,0).valid);
    assert(!audio_features(zeros,1).valid);
    assert(!audio_features(zeros,4,0).valid);
    assert(!audio_features(zeros,4,2,2).valid);
    assert(!audio_features(zeros,3,2,0).valid);
    std::cout << "PASS: silence, DC removal, sine dBFS, MIC stride, clipping, invalid inputs\n";
}
