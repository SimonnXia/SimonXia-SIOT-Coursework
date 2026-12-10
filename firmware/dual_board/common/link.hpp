#pragma once
#include "control.hpp"
#include "wire.hpp"
#include <atomic>
#include <cJSON.h>
#include <cmath>
#include <driver/uart.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>
#include <functional>
namespace dual {
uint32_t now_ms();
inline bool uint_field(const cJSON *j, const char *k, uint32_t &out) {
  auto v = cJSON_GetObjectItemCaseSensitive(j, k);
  if (!cJSON_IsNumber(v) || !std::isfinite(v->valuedouble) ||
      v->valuedouble < 0 || v->valuedouble > 4294967295. ||
      v->valuedouble != static_cast<uint32_t>(v->valuedouble))
    return false;
  out = v->valuedouble;
  return true;
}
inline const char *str_field(const cJSON *j, const char *k) {
  auto v = cJSON_GetObjectItemCaseSensitive(j, k);
  return cJSON_IsString(v) ? v->valuestring : "";
}
inline std::string compact(cJSON *j) {
  char *p = cJSON_PrintUnformatted(j);
  std::string s = p ? p : "";
  cJSON_free(p);
  cJSON_Delete(j);
  return s;
}
class Link {
  struct Out {
    char kind[13], payload[193];
    uint32_t target, deadline;
  };
  QueueHandle_t queue_ = nullptr;
  uart_port_t port_ = UART_NUM_1;
  std::atomic<uint32_t> peer_{0}, lease_{0}, remote_lease_{0};
  std::atomic<bool> ready_{false};
  SessionGate gate_;
  uint32_t own_ = 0, seq_ = 0;
  const char *role_ = nullptr;
  const char *other_ = nullptr;
  std::function<void(const siot::Frame &, const cJSON *)> callback_;
  void run();
  void write(const char *, const char *);
  void receive(const siot::Frame &);

public:
  bool start(const char *role, const char *other, int tx, int rx,
             std::function<void(const siot::Frame &, const cJSON *)> cb);
  bool send(const char *kind, const std::string &payload);
  bool ready() const { return ready_.load(); }
  uint32_t peer() const { return peer_.load(); }
  uint32_t session() const { return own_; }
  bool authorized(const cJSON *j) const;
  cJSON *request(uint32_t id) const;
};
} // namespace dual
