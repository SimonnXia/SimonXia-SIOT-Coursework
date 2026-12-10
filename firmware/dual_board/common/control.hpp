#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
namespace dual {
inline bool action_allowed(const char *s) {
  return s && (!strcmp(s, "nod") || !strcmp(s, "center") || !strcmp(s, "stop"));
}
inline bool due(uint32_t now, uint32_t deadline) {
  return static_cast<int32_t>(now - deadline) >= 0;
}
// Never re-emit a feature from before an invalid record or a previous emission.
inline bool new_feature(uint32_t sample, uint32_t last_sent, uint32_t now) {
  return now - sample < 1500 && static_cast<int32_t>(sample - last_sent) > 0;
}
// Accessed only by the UART task; immutable snapshots are published atomically.
struct SessionGate {
  uint32_t own = 0, peer = 0, seq = 0, ticket = 0, last = 0;
  bool ready = false;
  void reset() {
    peer = seq = ticket = last = 0;
    ready = false;
  }
  bool hello(uint32_t session, uint32_t next, uint32_t echo, uint32_t lease,
             uint32_t now) {
    if (!session || !next || !lease)
      return false;
    if (peer != session) {
      reset();
      peer = session;
    }
    if (next <= seq)
      return false;
    seq = next;
    ticket = lease;
    last = now;
    ready = echo == own;
    return true;
  }
  bool data(uint32_t session, uint32_t next, uint32_t now) {
    if (!ready || session != peer || next <= seq)
      return false;
    seq = next;
    last = now;
    return true;
  }
  bool expire(uint32_t now) {
    if (peer && now - last > 3000) {
      reset();
      return true;
    }
    return false;
  }
};
inline bool lease_authorized(bool ready, uint32_t own, uint32_t lease,
                             uint32_t target, uint32_t ticket) {
  return ready && own && lease && target == own && ticket == lease;
}
// State advances only on actual sensor readings, never by replaying a stale
// value.
class LightRule {
  std::array<float, 5> samples{};
  unsigned n = 0, index = 0, held = 0;
  bool dark = false, fired = false;
  uint32_t last = 0, cooldown = 0;
  bool seen = false;

public:
  void reset_window() {
    n = index = held = 0;
    dark = false;
    seen = false;
  }
  bool feed(uint32_t now, float lux, bool valid, bool eligible) {
    if (!valid || !std::isfinite(lux) || lux < 0 || lux > 55000) {
      reset_window();
      return false;
    }
    if (seen && (now - last > 1500 || now - last < 500)) {
      reset_window();
    }
    seen = true;
    last = now;
    samples[index++ % 5] = lux;
    if (n < 5)
      ++n;
    if (n < 5)
      return false;
    auto a = samples;
    std::sort(a.begin(), a.end());
    if (a[2] >= 160) {
      dark = false;
      fired = false;
      held = 0;
    } else if (a[2] <= 120)
      dark = true;
    held = (dark && eligible) ? held + 1 : 0;
    if (held >= 10 && !fired && due(now, cooldown)) {
      fired = true;
      cooldown = now + 120000;
      return true;
    }
    return false;
  }
};
// Host-tested, sample-count based 100 ms feature at the audited 16 kHz input.
struct Feature {
  float dbfs = -120;
  bool valid = false;
  uint32_t at = 0;
};
class SoundWindow {
  unsigned n = 0;
  double sum = 0, sq = 0;
  bool clean = true;

public:
  void reset() {
    n = 0;
    sum = sq = 0;
    clean = true;
  }
  template <class Emit>
  void feed(const int16_t *pcm, size_t count, int channels, int rate,
            uint32_t at, bool usable, Emit emit) {
    if (!pcm || rate != 16000 || channels < 1 || channels > 2 ||
        count % channels) {
      reset();
      return;
    }
    for (size_t i = 0; i < count; i += channels) {
      double x = pcm[i] / 32768.;
      sum += x;
      sq += x * x;
      clean = clean && usable && pcm[i] < 32767 && pcm[i] > -32767;
      if (++n == 1600) {
        double p = std::max(0., sq / n - (sum / n) * (sum / n));
        emit(Feature{float(10 * std::log10(std::max(p, 1e-12))), clean, at});
        reset();
      }
    }
  }
};
} // namespace dual
