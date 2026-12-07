// big_limiter.h - lookahead bus limiter for BIG1990 synths (original design).
//
// SPDX-License-Identifier: MIT
//
// The old bus limiter reacted within 0.3 ms with no lookahead, so on dense chords its gain moved at audio rate and
// added a fizzy, crispy edge. This one looks ~1 ms ahead, ramps the gain down smoothly before a peak arrives, and then
// lets it recover slowly, so the gain stays nearly constant across each waveform cycle and the tone is not altered.
#ifndef BIG_LIMITER_H
#define BIG_LIMITER_H

#include <algorithm>
#include <cmath>

namespace big {

class SmoothLimiter
{
public:
    static constexpr int A = 48;           // smoothing window (samples); the audio is delayed by A - 1 samples
    void prepare(double sr, float threshold, float releaseMs = 160.0f)
    {
        thr_ = threshold; rel_ = 1.0f - std::exp(-1.0f / (releaseMs * 0.001f * (float)sr)); reset();
    }
    void reset()
    {
        for (int i = 0; i < A; ++i) { dl_[i] = dr_[i] = 0.0f; gr_[i] = 1.0f; wm_[i] = 1.0f; }
        w_ = 0; sum_ = (float)A; r_ = 1.0f;
    }
    void process(float& l, float& r)
    {
        const float pk = std::fmax(std::fabs(l), std::fabs(r));
        const float req = pk > thr_ ? thr_ / pk : 1.0f;
        gr_[w_] = req;
        float mn = 1.0f; for (int i = 0; i < A; ++i) mn = std::fmin(mn, gr_[i]);        // min over the last A requests
        sum_ += mn - wm_[w_]; wm_[w_] = mn;                                              // moving average of that minimum
        const float m = sum_ * (1.0f / (float)A);
        r_ = std::fmin(m, r_ + (1.0f - r_) * rel_);                                       // instant down (already ramped), slow up
        const int rd = (w_ + 1) % A;                                                      // oldest sample = delayed by A - 1
        const float ol = dl_[rd], orr = dr_[rd];
        dl_[w_] = l; dr_[w_] = r;
        w_ = rd;
        l = ol * r_; r = orr * r_;
    }
    float gain() const { return r_; }
private:
    float thr_ = 0.85f, rel_ = 0.0003f, r_ = 1.0f, sum_ = (float)A;
    float dl_[A], dr_[A], gr_[A], wm_[A]; int w_ = 0;
};

// Transparent below 0.9, smooth knee to +-1: a safety net that normally never engages behind the limiter.
inline float safeOut(float x)
{
    const float a = std::fabs(x);
    if (a <= 0.9f) return x;
    const float y = 0.9f + 0.1f * std::tanh((a - 0.9f) * 10.0f);
    return x < 0.0f ? -y : y;
}

} // namespace big
#endif
