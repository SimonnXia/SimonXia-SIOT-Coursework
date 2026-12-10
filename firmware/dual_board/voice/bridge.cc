#include "application.h"
#include "control.hpp"
#include "link.hpp"
#include "mcp_server.h"
#include "prompt.h"
#include "siot/voice_hooks.h"
#include <atomic>
#include <esp_log.h>
#include <freertos/task.h>
using namespace dual;
namespace {
Link bus_link;
std::atomic<QueueHandle_t> features{nullptr};
SoundWindow window;
std::atomic<bool> quiet{false}, playing{false}, poll_pending{false};
std::atomic<uint32_t> quiet_at{0}, hold_until{0}, motor_until{0};
std::atomic<float> lux{-1};
std::atomic<uint32_t> lux_at{0}, lux_peer{0};
std::atomic<uint32_t> request_id{0}, last_reply_id{0}, last_reply_peer{0},
    cap_at{0}, cap_peer{0};
std::atomic<bool> servo_cap{false};
std::atomic<int> reply_state{
    0}; // 0 none, 1 accepted, 2 rejected, 3 completed, 4 cancelled
bool usable(uint32_t now) {
  return bus_link.ready() && cap_peer == bus_link.peer() &&
         now - cap_at.load() < 1500 && quiet && now - quiet_at.load() < 1500 &&
         !playing && due(now, hold_until) && due(now, motor_until);
}
void receive(const siot::Frame &f, const cJSON *j) {
  uint32_t now = now_ms();
  if (f.kind == "LUX") {
    auto v = cJSON_GetObjectItemCaseSensitive(j, "lux");
    auto ok = cJSON_GetObjectItemCaseSensitive(j, "valid");
    if (cJSON_IsTrue(ok) && cJSON_IsNumber(v) &&
        std::isfinite(v->valuedouble) && v->valuedouble >= 0 &&
        v->valuedouble <= 55000) {
      lux = v->valuedouble;
      lux_at = now;
      lux_peer = f.session;
    } else
      lux = -1;
  } else if (f.kind == "STATUS") {
    servo_cap =
        cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(j, "servo_enabled"));
    cap_at = now;
    cap_peer = f.session;
    if (cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(j, "moving")))
      motor_until = now + 1500;
  } else if (f.kind == "ACK" || f.kind == "DONE") {
    uint32_t id;
    if (uint_field(j, "id", id)) {
      last_reply_peer = f.session;
      last_reply_id = id;
      reply_state =
          f.kind == "DONE"
              ? (cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(j, "ok")) ? 3
                                                                         : 4)
              : (cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(j, "ok")) ? 1
                                                                         : 2);
    }
  } else if (f.kind == "EVENT" && bus_link.authorized(j) &&
             !strcmp(str_field(j, "event"), "low_light")) {
    const auto peer = f.session;
    Application::GetInstance().Schedule([now, peer]() {
      auto &app = Application::GetInstance();
      if (now_ms() - now < 1000 && bus_link.ready() &&
          bus_link.peer() == peer && app.CanEnterSleepMode()) {
        quiet = false;
        hold_until = now_ms() + 1000;
        app.Alert(
            "Low light", "Please turn on a desk lamp.", "neutral",
            std::string_view(reinterpret_cast<const char *>(low_light_ogg),
                             sizeof(low_light_ogg)));
      }
    });
  }
}
std::string status() {
  auto j = cJSON_CreateObject();
  bool fresh = bus_link.ready() && lux_peer == bus_link.peer() &&
               now_ms() - lux_at.load() < 2500 && lux >= 0;
  cJSON_AddBoolToObject(j, "connected", bus_link.ready());
  if (fresh)
    cJSON_AddNumberToObject(j, "lux", lux.load());
  else
    cJSON_AddNullToObject(j, "lux");
  if (bus_link.ready() && cap_peer == bus_link.peer() &&
      now_ms() - cap_at.load() < 2000)
    cJSON_AddBoolToObject(j, "servo_enabled", servo_cap);
  else
    cJSON_AddNullToObject(j, "servo_enabled");
  cJSON_AddNumberToObject(
      j, "last_reply_id",
      last_reply_peer == bus_link.peer() ? last_reply_id.load() : 0);
  const char *states[] = {"none", "accepted", "rejected",
                          "sequence_finished_unverified", "cancelled"};
  cJSON_AddStringToObject(
      j, "last_reply",
      states[last_reply_peer == bus_link.peer() ? reply_state.load() : 0]);
  return compact(j);
}
void worker(void *) {
  Feature latest;
  uint32_t last = 0, last_sent = 0;
  while (true) {
    auto q = features.load();
    Feature f;
    while (q && xQueueReceive(q, &f, 0) == pdTRUE)
      latest = f;
    uint32_t now = now_ms();
    if (now - last >= 1000) {
      last = now;
      bool good =
          latest.valid && new_feature(latest.at, last_sent, now) && usable(now);
      char p[150];
      if (good)
        snprintf(p, sizeof(p),
                 "{\"dbfs\":%.2f,\"valid\":true,\"uptime_ms\":%lu}",
                 latest.dbfs, (unsigned long)latest.at);
      else
        snprintf(p, sizeof(p),
                 "{\"dbfs\":null,\"valid\":false,\"uptime_ms\":%lu}",
                 (unsigned long)now);
      last_sent = good ? latest.at : now;
      bus_link.send("SOUND", p);
      if (!poll_pending.exchange(true))
        Application::GetInstance().Schedule([]() {
          auto &app = Application::GetInstance();
          quiet = app.CanEnterSleepMode();
          quiet_at = now_ms();
          char state[100];
          snprintf(state, sizeof(state), "{\"quiet\":%s,\"state\":%d}",
                   quiet ? "true" : "false", int(app.GetDeviceState()));
          bus_link.send("STATUS", state);
          poll_pending = false;
        });
    }
    vTaskDelay(pdMS_TO_TICKS(20));
  }
}
} // namespace
extern "C" void siot_voice_on_state(const char *s, int64_t) {
  if (strcmp(s, "idle"))
    quiet = false;
}
extern "C" void siot_voice_on_playback_write(int active, int64_t us) {
  playing = active;
  hold_until = uint32_t(us / 1000) + 500;
}
extern "C" void siot_voice_on_pcm(const int16_t *p, size_t n, int channels,
                                  int rate, int64_t us) {
  auto q = features.load();
  if (!q)
    return;
  uint32_t at = us / 1000;
  window.feed(p, n, channels, rate, at, usable(at),
              [q](Feature f) { xQueueOverwrite(q, &f); });
}
void siot_dual_start() {
#ifndef CONFIG_SIOT_DUAL_WIRING_VERIFIED
  ESP_LOGW("SIOT", "Bridge compiled but inactive: UART wiring not verified");
  return;
#endif
  if (!bus_link.start("voice", "robot", CONFIG_SIOT_DUAL_TX,
                      CONFIG_SIOT_DUAL_RX, receive))
    return;
  features = xQueueCreate(1, sizeof(Feature));
  auto &m = McpServer::GetInstance();
  m.AddTool(
      "self.desk.get_light",
      "Read live BH1750 lux. Null means unavailable; do not invent a reading.",
      PropertyList(),
      [](const PropertyList &) -> ReturnValue { return status(); });
  m.AddTool("self.robot.get_status",
            "Read connection and latest action acknowledgement. Sequence "
            "completion is not physical verification.",
            PropertyList(),
            [](const PropertyList &) -> ReturnValue { return status(); });
  m.AddTool("self.robot.perform_action",
            "Request nod, center or stop only. A queued request is not "
            "completed motion; servos may be disabled.",
            PropertyList({Property("action", kPropertyTypeString)}),
            [](const PropertyList &p) -> ReturnValue {
              auto action = p["action"].value<std::string>();
              if (!action_allowed(action.c_str()))
                return std::string("rejected: action not allowed");
              uint32_t id = ++request_id;
              auto j = bus_link.request(id);
              cJSON_AddStringToObject(j, "action", action.c_str());
              bool sent = bus_link.send("ACTION", compact(j));
              return std::string(sent ? "queued id=" : "unavailable id=") +
                     std::to_string(id);
            });
  if (xTaskCreate(worker, "siot_features", 6144, nullptr, 3, nullptr) != pdPASS)
    ESP_LOGE("SIOT", "Feature task failed");
}
