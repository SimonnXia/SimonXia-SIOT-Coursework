#include "link.hpp"
#include "control.hpp"
#include <cstring>
#include <driver/gpio.h>
#include <esp_log.h>
#include <esp_random.h>
#include <esp_timer.h>
namespace dual {
uint32_t now_ms() { return esp_timer_get_time() / 1000; }
static uint32_t nonce() {
  uint32_t n = 0;
  while (!n)
    n = esp_random();
  return n;
}
bool Link::start(const char *role, const char *other, int tx, int rx,
                 std::function<void(const siot::Frame &, const cJSON *)> cb) {
  if (tx < 0 || rx < 0 || tx == rx || !GPIO_IS_VALID_OUTPUT_GPIO(tx) ||
      !GPIO_IS_VALID_GPIO(rx)) {
    ESP_LOGW("DualLink", "UART inactive: verified GPIOs not configured");
    return false;
  }
  role_ = role;
  other_ = other;
  callback_ = cb;
  own_ = nonce();
  gate_.own = own_;
  lease_ = nonce();
  uart_config_t cfg{};
  cfg.baud_rate = 115200;
  cfg.data_bits = UART_DATA_8_BITS;
  cfg.parity = UART_PARITY_DISABLE;
  cfg.stop_bits = UART_STOP_BITS_1;
  cfg.flow_ctrl = UART_HW_FLOWCTRL_DISABLE;
  cfg.source_clk = UART_SCLK_DEFAULT;
  if (uart_param_config(port_, &cfg) != ESP_OK ||
      uart_set_pin(port_, tx, rx, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE) !=
          ESP_OK)
    return false;
  if (uart_driver_install(port_, 1024, 0, 0, nullptr, 0) != ESP_OK)
    return false;
  queue_ = xQueueCreate(16, sizeof(Out));
  if (!queue_) {
    uart_driver_delete(port_);
    return false;
  }
  if (xTaskCreate([](void *p) { static_cast<Link *>(p)->run(); }, "dual_uart",
                  6144, this, 4, nullptr) != pdPASS) {
    vQueueDelete(queue_);
    queue_ = nullptr;
    uart_driver_delete(port_);
    return false;
  }
  return true;
}
bool Link::send(const char *kind, const std::string &payload) {
  if (!ready() || !queue_ || strlen(kind) > 12 || payload.size() > 192)
    return false;
  Out x{};
  strcpy(x.kind, kind);
  strcpy(x.payload, payload.c_str());
  x.target = peer();
  x.deadline = now_ms() + 1000;
  return xQueueSend(queue_, &x, 0) == pdTRUE;
}
cJSON *Link::request(uint32_t id) const {
  auto j = cJSON_CreateObject();
  cJSON_AddNumberToObject(j, "id", id);
  cJSON_AddNumberToObject(j, "target", peer());
  cJSON_AddNumberToObject(j, "lease", remote_lease_.load());
  return j;
}
bool Link::authorized(const cJSON *j) const {
  uint32_t target, ticket;
  return ready() && uint_field(j, "target", target) &&
         uint_field(j, "lease", ticket) &&
         lease_authorized(ready(), own_, lease_.load(), target, ticket);
}
void Link::write(const char *kind, const char *payload) {
  if (seq_ == 0xffffffffu) {
    ready_ = false;
    return;
  }
  siot::Frame f;
  f.session = own_;
  f.seq = ++seq_;
  f.kind = kind;
  f.payload = payload;
  auto line = siot::encode(f);
  if (line.empty())
    return;
  uart_write_bytes(port_, line.data(), line.size());
  // USB/UART0 diagnostic copy: one source per port; Recorder ignores non-sensor
  // frames.
  if (f.kind == "LUX" || f.kind == "SOUND")
    printf("%s", line.c_str());
}
void Link::receive(const siot::Frame &f) {
  cJSON *j = cJSON_Parse(f.payload.c_str());
  if (!cJSON_IsObject(j)) {
    cJSON_Delete(j);
    return;
  }
  if (f.kind == "HELLO") {
    uint32_t echo = 0, ticket = 0;
    if (strcmp(str_field(j, "role"), other_) || !uint_field(j, "peer", echo) ||
        !uint_field(j, "lease", ticket) || !ticket) {
      cJSON_Delete(j);
      return;
    }
    if (gate_.hello(f.session, f.seq, echo, ticket, now_ms())) {
      ready_ = false;
      peer_ = gate_.peer;
      remote_lease_ = gate_.ticket;
      ready_ = gate_.ready;
    }
  } else if (gate_.data(f.session, f.seq, now_ms())) {
    callback_(f, j);
  }
  cJSON_Delete(j);
}
void Link::run() {
  siot::Decoder decoder;
  uint32_t hello = 0, rotate = 0;
  while (true) {
    const uint32_t now = now_ms();
    if (due(now, rotate)) {
      lease_ = nonce();
      rotate = now + 3000;
    }
    if (due(now, hello)) {
      char p[150];
      snprintf(p, sizeof(p), "{\"role\":\"%s\",\"peer\":%lu,\"lease\":%lu}",
               role_, (unsigned long)peer(), (unsigned long)lease_.load());
      write("HELLO", p);
      hello = now + 1000;
    }
    if (gate_.expire(now)) {
      ready_ = false;
      peer_ = 0;
      remote_lease_ = 0;
    }
    uint8_t data[128];
    int n = uart_read_bytes(port_, data, sizeof(data), pdMS_TO_TICKS(20));
    for (int i = 0; i < n; i++) {
      siot::Frame f;
      if (decoder.feed(data[i], f))
        receive(f);
    }
    Out out;
    for (int i = 0; i < 4 && xQueueReceive(queue_, &out, 0) == pdTRUE; i++)
      if (ready() && out.target == peer() && !due(now_ms(), out.deadline))
        write(out.kind, out.payload);
  }
}
} // namespace dual
