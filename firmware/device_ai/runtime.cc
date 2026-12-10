#include "runtime.h"
#include "application.h"
#include "core.hpp"
#include "mcp_server.h"
#include "siot/voice_hooks.h"
#include <atomic>
#include <cJSON.h>
#include <cstdio>
#include <driver/gpio.h>
#include <driver/ledc.h>
#include <esp_random.h>
#include <esp_timer.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>
#include <freertos/task.h>
namespace {
using namespace device;
constexpr bool enabled =
#ifdef CONFIG_DEVICE_MOTION_ENABLED
    true;
#else
    false;
#endif
constexpr int ir_active =
#ifdef CONFIG_DEVICE_IR_ACTIVE_HIGH
    1;
#else
    0;
#endif
constexpr int touch_active =
#ifdef CONFIG_DEVICE_TOUCH_ACTIVE_LOW
    0;
#else
    1;
#endif
uint64_t now_ms() { return esp_timer_get_time() / 1000; }
struct Event {
  char name[32]{}, source[24]{};
  uint64_t at = 0;
};
struct Command {
  Pose request;
  uint32_t hold = 0, id = 0;
  uint64_t at = 0;
  char source[24]{};
};
QueueHandle_t events = nullptr, commands = nullptr, features = nullptr;
std::atomic<bool> ready{false}, quiet{false}, playing{false}, moving{false},
    poll_pending{false};
std::atomic<uint64_t> quiet_at{0}, speaker_until{0}, motor_until{0};
std::atomic<unsigned> drops{0}, feature_drops{0}, command_id{0};
std::atomic<float> current_yaw{90}, current_pitch{90};
SoundWindow window;
uint32_t boot = 0, sequence = 0;
bool clean(uint64_t now) {
  return quiet && now - quiet_at.load() < 800 && !playing &&
         now >= speaker_until && now >= motor_until;
}
void event(const char *name, const char *source, uint64_t at) {
  if (!ready)
    return;
  Event e;
  snprintf(e.name, sizeof(e.name), "%s", name);
  snprintf(e.source, sizeof(e.source), "%s", source);
  e.at = at;
  if (xQueueSend(events, &e, 0) != pdTRUE)
    ++drops;
}
void emit(cJSON *j) {
  char *raw = cJSON_PrintUnformatted(j);
  if (raw) {
    char prefix[64];
    snprintf(prefix, sizeof(prefix), "WL1|%lu|%lu|", (unsigned long)boot,
             (unsigned long)++sequence);
    std::string body = std::string(prefix) + raw;
    printf("%s|%08lx\n", body.c_str(),
           (unsigned long)crc32(body.data(), body.size()));
    fflush(stdout);
    cJSON_free(raw);
  }
  cJSON_Delete(j);
}
cJSON *base(const char *type, uint64_t at) {
  auto j = cJSON_CreateObject();
  cJSON_AddStringToObject(j, "type", type);
  cJSON_AddNumberToObject(j, "uptime_ms", now_ms());
  cJSON_AddNumberToObject(j, "observed_at_ms", at);
  return j;
}
void trace(const char *name, const char *source, uint64_t at,
           const Command *cmd = nullptr, const Pose *target = nullptr) {
  auto j = base("event", at);
  cJSON_AddStringToObject(j, "event", name);
  cJSON_AddStringToObject(j, "source", source);
  if (cmd) {
    cJSON_AddNumberToObject(j, "command_id", cmd->id);
    cJSON_AddNumberToObject(j, "requested_at_ms", cmd->at);
    cJSON_AddNumberToObject(j, "requested_yaw", cmd->request.yaw);
    cJSON_AddNumberToObject(j, "requested_pitch", cmd->request.pitch);
  }
  if (target) {
    cJSON_AddNumberToObject(j, "target_yaw", target->yaw);
    cJSON_AddNumberToObject(j, "target_pitch", target->pitch);
  }
  emit(j);
}
uint32_t enqueue(Pose pose, uint32_t hold, const char *source) {
  Command c;
  c.request = pose;
  c.hold = hold;
  c.id = ++command_id;
  c.at = now_ms();
  snprintf(c.source, sizeof(c.source), "%s", source);
  if (!ready || !enabled || xQueueSend(commands, &c, 0) != pdTRUE) {
    event(enabled ? "command_queue_full" : "motion_disabled", source, c.at);
    return 0;
  }
  return c.id;
}
void pwm(int channel, float degrees, bool reverse) {
  if (reverse)
    degrees = 180 - degrees;
  int pulse = 1000 + int(degrees * 1000 / 180.f);
  uint32_t duty = uint32_t(pulse * 16384 / 20000);
  ledc_set_duty(LEDC_LOW_SPEED_MODE, ledc_channel_t(channel), duty);
  ledc_update_duty(LEDC_LOW_SPEED_MODE, ledc_channel_t(channel));
}
void output(Pose p) {
  if (!enabled)
    return;
#ifdef CONFIG_DEVICE_YAW_REVERSED
  constexpr bool yr = true;
#else
  constexpr bool yr = false;
#endif
#ifdef CONFIG_DEVICE_PITCH_REVERSED
  constexpr bool pr = true;
#else
  constexpr bool pr = false;
#endif
  pwm(4, p.yaw, yr);
  pwm(5, p.pitch, pr);
}
void worker(void *) {
  boot = esp_random();
  if (!boot)
    boot = 1;
  trace("boot", "system", now_ms());
  Debounce ir12, ir13, touch;
  Pose current, target;
  Command active;
  bool busy = false, returning = false;
  uint64_t reached = 0, last = now_ms(), last_sample = 0, last_poll = 0,
           last_ir = 0, touch_at = 0;
  bool ptt = false;
  char state[32] = "starting";
  Feature latest;
  unsigned windows = 0, valid_windows = 0;
  uint64_t last_feature = 0;
  while (true) {
    uint64_t now = now_ms();
    float dt = std::min(0.05f, float(now - last) / 1000);
    last = now;
    if (now - last_poll >= 200 && !poll_pending.exchange(true)) {
      last_poll = now;
      Application::GetInstance().Schedule([]() {
        quiet = Application::GetInstance().CanEnterSleepMode();
        quiet_at = now_ms();
        poll_pending = false;
      });
    }
    Event e;
    while (xQueueReceive(events, &e, 0) == pdTRUE) {
      if (!strcmp(e.source, "voice_state"))
        snprintf(state, sizeof(state), "%s", e.name);
      trace(e.name, e.source, e.at);
    }
    Feature f;
    while (xQueueReceive(features, &f, 0) == pdTRUE) {
      latest = f;
      last_feature = f.at;
      ++windows;
      if (f.valid)
        ++valid_windows;
    }
    now = now_ms(); // Refresh after draining asynchronous observations.
    bool e12 = ir12.update(gpio_get_level(GPIO_NUM_12) == ir_active, now),
         e13 = ir13.update(gpio_get_level(GPIO_NUM_13) == ir_active, now);
    if (e12)
      trace(ir12.stable ? "active" : "inactive", "ir12", now);
    if (e13)
      trace(ir13.stable ? "active" : "inactive", "ir13", now);
    if (((e12 && ir12.stable) || (e13 && ir13.stable)) && quiet &&
        now - last_ir >= 2000) {
      last_ir = now;
      enqueue({ir12.stable && ir13.stable ? 90.f : (ir12.stable ? 120.f : 60.f),
               90},
              500, "ir_glance");
    }
    if (touch.update(gpio_get_level(GPIO_NUM_11) == touch_active, now)) {
      trace(touch.stable ? "press" : "release", "touch", now);
      if (touch.stable) {
        touch_at = now;
        ptt = false;
      } else if (ptt) {
        Application::GetInstance().StopListening();
        ptt = false;
        trace("push_to_talk_end", "touch", now);
      } else {
        Application::GetInstance().Schedule(
            []() { Application::GetInstance().Alert("Touch", "", "happy"); });
      }
    }
    if (touch.stable && !ptt && now - touch_at >= 600) {
      ptt = true;
      quiet = false;
      Application::GetInstance().StartListening();
      trace("push_to_talk_start", "touch", now);
    }
    if (!busy && xQueueReceive(commands, &active, 0) == pdTRUE) {
      if (now - active.at > 10000) {
        trace("command_expired", active.source, now, &active);
      } else {
        target = bounded(active.request, CONFIG_DEVICE_YAW_MIN,
                         CONFIG_DEVICE_YAW_MAX, CONFIG_DEVICE_PITCH_MIN,
                         CONFIG_DEVICE_PITCH_MAX);
        trace("command_started", active.source, now, &active, &target);
        busy = true;
        returning = false;
        reached = 0;
      }
    }
    if (busy) {
      current.yaw = step(current.yaw, target.yaw, dt);
      current.pitch = step(current.pitch, target.pitch, dt);
      output(current);
      current_yaw = current.yaw;
      current_pitch = current.pitch;
      moving = std::fabs(current.yaw - target.yaw) > .01f ||
               std::fabs(current.pitch - target.pitch) > .01f;
      motor_until = now + 1500;
      if (!moving) {
        if (!reached) {
          reached = now;
          trace("target_commanded_unverified", active.source, now, &active,
                &target);
        }
        if (!active.hold || returning) {
          trace("command_completed_unverified", active.source, now, &active,
                &target);
          busy = false;
        } else if (now - reached >= active.hold) {
          target = {90, 90};
          returning = true;
          reached = 0;
        }
      }
    } else
      moving = false;
    if (now - last_sample >= 1000) {
      last_sample = now;
      auto j = base("sample", now);
      cJSON_AddStringToObject(j, "firmware", "device-reconstruction-1");
      cJSON_AddBoolToObject(j, "ir12", ir12.stable);
      cJSON_AddBoolToObject(j, "ir13", ir13.stable);
      cJSON_AddBoolToObject(j, "touch", touch.stable);
      cJSON_AddStringToObject(j, "voice_state", state);
      cJSON_AddBoolToObject(j, "ambient_eligible", clean(now));
      bool ok = last_feature && now - last_feature < 500 && latest.valid &&
                clean(now);
      cJSON_AddBoolToObject(j, "audio_valid", ok);
      if (ok)
        cJSON_AddNumberToObject(j, "dbfs", latest.dbfs);
      else
        cJSON_AddNullToObject(j, "dbfs");
      cJSON_AddNumberToObject(j, "audio_windows", windows);
      cJSON_AddNumberToObject(j, "audio_valid_windows", valid_windows);
      if (last_feature)
        cJSON_AddNumberToObject(j, "audio_age_ms", now - last_feature);
      else
        cJSON_AddNullToObject(j, "audio_age_ms");
      cJSON_AddBoolToObject(j, "motion_enabled", enabled);
      cJSON_AddBoolToObject(j, "moving", moving.load());
      cJSON_AddNumberToObject(j, "yaw_command_deg", current.yaw);
      cJSON_AddNumberToObject(j, "pitch_command_deg", current.pitch);
      cJSON_AddNumberToObject(j, "queue_drops", drops.load());
      cJSON_AddNumberToObject(j, "feature_drops", feature_drops.load());
      emit(j);
      windows = valid_windows = 0;
    }
    vTaskDelay(pdMS_TO_TICKS(20));
  }
}
} // namespace
void device_init(i2c_master_bus_handle_t) {
  events = xQueueCreate(32, sizeof(Event));
  commands = xQueueCreate(4, sizeof(Command));
  features = xQueueCreate(32, sizeof(Feature));
  configASSERT(events && commands && features);
  gpio_config_t g = {};
  g.pin_bit_mask = (1ULL << 11) | (1ULL << 12) | (1ULL << 13);
  g.mode = GPIO_MODE_INPUT;
  g.pull_up_en = GPIO_PULLUP_DISABLE;
  g.pull_down_en = GPIO_PULLDOWN_DISABLE;
  ESP_ERROR_CHECK(gpio_config(&g));
  if (enabled) {
    ledc_timer_config_t t = {};
    t.speed_mode = LEDC_LOW_SPEED_MODE;
    t.duty_resolution = LEDC_TIMER_14_BIT;
    t.timer_num = LEDC_TIMER_2;
    t.freq_hz = 50;
    t.clk_cfg = LEDC_AUTO_CLK;
    ESP_ERROR_CHECK(ledc_timer_config(&t));
    for (int i = 0; i < 2; ++i) {
      ledc_channel_config_t c = {};
      c.gpio_num = i ? 39 : 38;
      c.speed_mode = LEDC_LOW_SPEED_MODE;
      c.channel = ledc_channel_t(4 + i);
      c.timer_sel = LEDC_TIMER_2;
      c.duty = 0;
      ESP_ERROR_CHECK(ledc_channel_config(&c));
    }
    output({90, 90});
  }
  ready = true;
  auto &m = McpServer::GetInstance();
  m.AddTool("self.device_robot.set_servo",
            "Queue yaw/pitch at 40 deg/s within calibrated limits. Returns an "
            "acceptance ID, not physical position confirmation.",
            PropertyList({Property("yaw", kPropertyTypeInteger, 0, 180),
                          Property("pitch", kPropertyTypeInteger, 0, 180)}),
            [](const PropertyList &p) -> ReturnValue {
              auto id = enqueue({float(p["yaw"].value<int>()),
                                 float(p["pitch"].value<int>())},
                                0, "mcp");
              return std::string("{\"accepted\":") + (id ? "true" : "false") +
                     ",\"command_id\":" + std::to_string(id) +
                     ",\"position_feedback\":false}";
            });
  m.AddTool("self.device_robot.center_servo",
            "Queue a return to calibrated logical centre.", PropertyList(),
            [](const PropertyList &) -> ReturnValue {
              auto id = enqueue({90, 90}, 0, "mcp_center");
              return std::string("{\"accepted\":") + (id ? "true" : "false") +
                     ",\"command_id\":" + std::to_string(id) + "}";
            });
  m.AddTool("self.device_robot.get_servo",
            "Get commanded angles, not measured physical position.",
            PropertyList(), [](const PropertyList &) -> ReturnValue {
              auto j = cJSON_CreateObject();
              cJSON_AddBoolToObject(j, "motion_enabled", enabled);
              cJSON_AddBoolToObject(j, "position_feedback", false);
              cJSON_AddNumberToObject(j, "yaw_command_deg", current_yaw);
              cJSON_AddNumberToObject(j, "pitch_command_deg", current_pitch);
              return j;
            });
}
void device_start() {
  configASSERT(xTaskCreate(worker, "device", 8192, nullptr, 3, nullptr) ==
               pdPASS);
}
void device_emotion(const char *name) {
  if (!name || !ready)
    return;
  Pose p;
  uint32_t hold;
  if (device::emotion(name, p, hold)) {
    event(name, "emotion", now_ms());
    enqueue(p, hold, "emotion");
  }
}
extern "C" void siot_voice_on_state(const char *s, int64_t us) {
  if (strcmp(s, "idle"))
    quiet = false;
  event(s, "voice_state", us / 1000);
}
extern "C" void siot_voice_on_playback_write(int active, int64_t us) {
  playing = active;
  speaker_until = us / 1000 + 500;
}
extern "C" void siot_voice_on_pcm(const int16_t *data, size_t count,
                                  int channels, int rate, int64_t us) {
  if (!ready)
    return;
  window.feed(data, count, channels, rate, us / 1000, clean(us / 1000),
              [](device::Feature f) {
                if (xQueueSend(features, &f, 0) != pdTRUE)
                  ++feature_drops;
              });
}
