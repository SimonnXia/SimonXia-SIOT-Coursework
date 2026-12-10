#include "control.hpp"
#include "wire.hpp"
#include <cassert>
#include <iostream>
#include <limits>
#include <vector>
using namespace dual;
int main() {
  unsigned checks = 0;
  assert(new_feature(1900, 1000, 2000));
  assert(
      !new_feature(1900, 2000, 3000)); // invalid record superseded old feature
  assert(!new_feature(1900, 1900, 2000)); // do not repeat the same window
  assert(!new_feature(1000, 500, 2500));  // no stale capture
  checks++;
  {
    SessionGate a, b;
    a.own = 11;
    b.own = 22;
    assert(a.hello(22, 1, 0, 200, 0) && !a.ready);
    assert(!a.data(22, 2, 10));
    assert(b.hello(11, 1, 22, 100, 0) && b.ready);
    assert(a.hello(22, 2, 11, 200, 10) && a.ready);
    checks++;
    assert(a.data(22, 3, 20));
    assert(!a.data(22, 3, 21));
    assert(!a.data(33, 4, 22));
    checks++;
    assert(!a.expire(3020));
    assert(a.expire(3021) && !a.ready);
    assert(!a.data(22, 4, 3022));
    checks++;
    assert(a.hello(33, 1, 0, 300, 4000) && !a.ready);
    assert(a.hello(33, 2, 11, 300, 4010) && a.ready);
    assert(!a.data(22, 99, 4020));
    checks++;
    assert(lease_authorized(true, 11, 100, 11, 100));
    assert(!lease_authorized(true, 11, 101, 11, 100));
    assert(!lease_authorized(true, 11, 100, 12, 100));
    assert(!lease_authorized(false, 11, 100, 11, 100));
    checks++;
  }

  {
    LightRule r;
    int events = 0;
    for (uint32_t t = 0; t < 180000; t += 1000)
      events += r.feed(t, 80, true, true);
    assert(events == 1);
    checks++;
    for (uint32_t t = 180000; t < 185000; t += 1000)
      assert(!r.feed(t, 200, true, true));
    for (uint32_t t = 185000; t < 205000; t += 1000)
      events += r.feed(t, 80, true, true);
    assert(events == 2);
    checks++;
  }
  {
    LightRule r;
    for (uint32_t t = 0; t < 200000; t += 1000)
      assert(!r.feed(t, 80, true, false));
    checks++;
  }
  {
    LightRule r;
    for (uint32_t t = 0; t < 10000; t += 1000)
      assert(!r.feed(t, 80, true, true));
    assert(!r.feed(10000, 0, false, true));
    for (uint32_t t = 11000; t < 24000; t += 1000)
      assert(!r.feed(t, 80, true, true));
    assert(r.feed(24000, 80, true, true));
    checks++;
  }
  {
    LightRule r;
    for (uint32_t t = 0; t < 50000; t += 100)
      assert(!r.feed(t, 80, true, true));
    checks++;
  }
  {
    LightRule r;
    for (uint32_t t = 0; t < 50000; t += 2000)
      assert(!r.feed(t, 80, true, true));
    checks++;
  }
  {
    LightRule r;
    for (uint32_t t = 0; t < 50000; t += 1000)
      assert(!r.feed(t, std::numeric_limits<float>::quiet_NaN(), true, true));
    checks++;
  }
  {
    LightRule r;
    int events = 0;
    for (uint32_t t = 0; t < 30000; t += 1000)
      events += r.feed(t, (t == 5000 ? 1000 : 80), true, true);
    assert(events == 1);
    checks++;
  }
  assert(due(10, 0xfffffff0));
  assert(!due(0xfffffff0, 10));
  checks++;
  assert(action_allowed("nod") && action_allowed("center") &&
         action_allowed("stop"));
  assert(!action_allowed("rotate") && !action_allowed(nullptr));
  checks++;
  {
    SoundWindow w;
    std::vector<int16_t> pcm(1600);
    for (unsigned i = 0; i < pcm.size(); i++)
      pcm[i] = i % 2 ? 16384 : -16384;
    int n = 0;
    auto emit = [&](Feature f) {
      ++n;
      assert(f.valid);
      assert(std::abs(f.dbfs + 6.0206) < 0.001);
      assert(f.at == 100);
    };
    w.feed(pcm.data(), 800, 1, 16000, 100, true, emit);
    assert(n == 0);
    w.feed(pcm.data() + 800, 800, 1, 16000, 100, true, emit);
    assert(n == 1);
    checks++;
    w.feed(pcm.data(), 1600, 1, 16000, 200, false,
           [](Feature f) { assert(!f.valid); });
    checks++;
    pcm[0] = 32767;
    w.feed(pcm.data(), 1600, 1, 16000, 300, true,
           [](Feature f) { assert(!f.valid); });
    checks++;
    w.feed(pcm.data(), 1600, 1, 24000, 400, true,
           [&](Feature) { assert(false); });
    checks++;
    std::vector<int16_t> stereo(3200);
    for (int i = 0; i < 1600; i++) {
      stereo[2 * i] = i % 2 ? 8192 : -8192;
      stereo[2 * i + 1] = 32767;
    }
    w.feed(stereo.data(), 3200, 2, 16000, 500, true, [](Feature f) {
      assert(f.valid);
      assert(std::abs(f.dbfs + 12.0412) < 0.001);
    });
    checks++;
  }
  {
    siot::Frame f;
    f.session = 123;
    f.seq = 1;
    f.kind = "ACTION";
    f.payload = "{\"action\":\"nod\"}";
    auto line = siot::encode(f);
    siot::Frame decoded;
    assert(siot::decode(line, decoded));
    line[5] ^= 1;
    assert(!siot::decode(line, decoded));
    checks++;
    siot::OrderedCommands order;
    order.bind(123);
    assert(order.accept(f));
    assert(!order.accept(f));
    f.session = 124;
    f.seq = 2;
    assert(!order.accept(f));
    checks++;
    siot::Decoder d;
    for (int i = 0; i < 400; i++)
      assert(!d.feed('x', decoded));
    assert(!d.feed('\n', decoded));
    bool ok = false;
    for (char c : siot::encode(f))
      ok = d.feed(c, decoded) || ok;
    assert(ok);
    checks++;
  }
  std::cout
      << checks
      << " host checks passed; synthetic inputs only, no hardware proof\n";
}
