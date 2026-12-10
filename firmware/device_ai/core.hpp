#pragma once
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
namespace device {
struct Debounce {
  bool stable = false, candidate = false;
  uint64_t changed = 0;
  bool update(bool raw, uint64_t now) {
    if (raw != candidate) {
      candidate = raw;
      changed = now;
    }
    if (candidate != stable && now - changed >= 40) {
      stable = candidate;
      return true;
    }
    return false;
  }
};
struct Pose {
  float yaw = 90, pitch = 90;
};
inline float step(float current, float target, float seconds) {
  float delta = std::clamp(target - current, -40.f * seconds, 40.f * seconds);
  return current + delta;
}
inline Pose bounded(Pose p, float ymin, float ymax, float pmin, float pmax) {
  return {std::clamp(p.yaw, ymin, ymax), std::clamp(p.pitch, pmin, pmax)};
}
inline bool emotion(const char *name, Pose &p, uint32_t &hold) {
  p = {90, 90};
  if (!strcmp(name, "sad")) {
    p.pitch = 60;
    hold = 1500;
  } else if (!strcmp(name, "angry")) {
    p.yaw = 30;
    hold = 1500;
  } else if (!strcmp(name, "happy") || !strcmp(name, "laughing")) {
    p.pitch = 120;
    hold = 1000;
  } else if (!strcmp(name, "crying")) {
    p.pitch = 45;
    hold = 2000;
  } else
    return false;
  return true;
}
struct Feature {
  float dbfs = -120;
  bool valid = false;
  uint64_t at = 0;
};
class SoundWindow {
  unsigned n = 0;
  double sum = 0, square = 0;
  bool clean = true;
  uint64_t last = 0;

public:
  void reset() {
    n = 0;
    sum = square = 0;
    clean = true;
  }
  template <class Emit>
  void feed(const int16_t *data, size_t count, int channels, int rate,
            uint64_t at, bool usable, Emit emit) {
    if (!data || rate != 16000 || channels < 1 || channels > 2 ||
        count % channels) {
      reset();
      return;
    }
    if (last && at - last > 150)
      reset();
    last = at;
    for (size_t i = 0; i < count; i += channels) {
      double x = data[i] / 32768.;
      sum += x;
      square += x * x;
      clean = clean && usable && data[i] < 32767 && data[i] > -32767;
      if (++n == 1600) {
        double power = std::max(0., square / n - (sum / n) * (sum / n));
        emit(
            Feature{float(10 * std::log10(std::max(power, 1e-12))), clean, at});
        reset();
      }
    }
  }
};
inline uint32_t crc32(const char *s, size_t n) {
  uint32_t c = ~0U;
  for (size_t i = 0; i < n; ++i) {
    c ^= uint8_t(s[i]);
    for (int j = 0; j < 8; ++j)
      c = (c >> 1) ^ (0xedb88320U & -(c & 1));
  }
  return ~c;
}
} // namespace device
