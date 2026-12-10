#include "control.hpp"
#include "link.hpp"
#include <atomic>
#include <driver/gpio.h>
#include <driver/i2c_master.h>
#include <driver/ledc.h>
#include <esp_log.h>
#include <freertos/task.h>
using namespace dual;
namespace {
Link bus_link;
LightRule rule;
struct Command {
  uint32_t id, peer, deadline;
  char action[12];
};
QueueHandle_t commands = nullptr;
std::atomic<bool> voice_quiet{false}, sound_valid{false};
std::atomic<uint32_t> voice_at{0}, sound_at{0}, activity_at{0};
std::atomic<bool> heard{false};
std::atomic<float> sound_db{-120};
i2c_master_dev_handle_t bh = nullptr;
bool servo = false, moving = false;
int step = 0;
uint32_t step_at = 0, motion_id = 0, motion_peer = 0, event_id = 0;
void reply(const char *type, uint32_t id, bool ok, const char *reason) {
  if (!id)
    return;
  char p[170];
  snprintf(p, sizeof(p), "{\"id\":%lu,\"ok\":%s,\"reason\":\"%s\"}",
           (unsigned long)id, ok ? "true" : "false", reason);
  bus_link.send(type, p);
}
void receive(const siot::Frame &f, const cJSON *j) {
  uint32_t now = now_ms();
  if (f.kind == "STATUS") {
    voice_quiet = cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(j, "quiet"));
    voice_at = now;
  } else if (f.kind == "SOUND") {
    auto v = cJSON_GetObjectItemCaseSensitive(j, "dbfs");
    bool valid = cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(j, "valid")) &&
                 cJSON_IsNumber(v) && std::isfinite(v->valuedouble) &&
                 v->valuedouble >= -120 && v->valuedouble <= 0;
    sound_valid = valid;
    sound_at = now;
    if (valid) {
      sound_db = v->valuedouble;
      if (v->valuedouble >= CONFIG_SIOT_SOUND_THRESHOLD) {
        activity_at = now;
        heard = true;
      }
    }
  } else if (f.kind == "ACTION") {
    uint32_t id;
    if (!uint_field(j, "id", id) || !id)
      return;
    auto action = str_field(j, "action");
    if (!bus_link.authorized(j) || !action_allowed(action)) {
      reply("ACK", id, false, "invalid_or_expired");
      return;
    }
    Command c{};
    c.id = id;
    c.peer = f.session;
    c.deadline = now + 1000;
    strncpy(c.action, action, sizeof(c.action) - 1);
    if (xQueueSend(commands, &c, 0) != pdTRUE)
      reply("ACK", id, false, "queue_full");
  }
}
bool pins_ok() {
  int pins[] = {CONFIG_SIOT_TX, CONFIG_SIOT_RX, CONFIG_SIOT_SDA,
                CONFIG_SIOT_SCL};
  for (int i = 0; i < 4; i++) {
    if (!GPIO_IS_VALID_OUTPUT_GPIO(pins[i]))
      return false;
    for (int j = 0; j < i; j++)
      if (pins[i] == pins[j])
        return false;
  }
  return CONFIG_SIOT_BH_ADDRESS == 35 || CONFIG_SIOT_BH_ADDRESS == 92;
}
void init_bh() {
  i2c_master_bus_config_t bus{};
  bus.i2c_port = I2C_NUM_0;
  bus.sda_io_num = gpio_num_t(CONFIG_SIOT_SDA);
  bus.scl_io_num = gpio_num_t(CONFIG_SIOT_SCL);
  bus.clk_source = I2C_CLK_SRC_DEFAULT;
  bus.glitch_ignore_cnt = 7;
  bus.flags.enable_internal_pullup = true;
  i2c_master_bus_handle_t handle = nullptr;
  if (i2c_new_master_bus(&bus, &handle) != ESP_OK)
    return;
  i2c_device_config_t dev{};
  dev.dev_addr_length = I2C_ADDR_BIT_LEN_7;
  dev.device_address = CONFIG_SIOT_BH_ADDRESS;
  dev.scl_speed_hz = 100000;
  if (i2c_master_bus_add_device(handle, &dev, &bh) != ESP_OK)
    bh = nullptr;
}
bool read_lux(float &lux) {
  if (!bh)
    return false;
  uint8_t command = 0x20, data[2]; // one-time high-resolution, default MTreg=69
  if (i2c_master_transmit(bh, &command, 1, 50) != ESP_OK)
    return false;
  vTaskDelay(pdMS_TO_TICKS(180));
  if (i2c_master_receive(bh, data, 2, 50) != ESP_OK)
    return false;
  uint16_t raw = (uint16_t(data[0]) << 8) | data[1];
  lux = raw / 1.2f;
  return raw != 65535; // saturated is invalid
}
void pulse(int us) {
  ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0,
                uint32_t(us) * 16384 / 20000);
  ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0);
}
void stop_motion(const char *reason) {
  if (servo)
    ledc_stop(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0, 0);
  if (moving && motion_id && bus_link.peer() == motion_peer)
    reply("DONE", motion_id, false, reason);
  moving = false;
  step = 0;
}
void init_servo() {
#ifdef CONFIG_SIOT_SERVO_VERIFIED
  const int pin = CONFIG_SIOT_SERVO_PIN, center = CONFIG_SIOT_SERVO_CENTER_US,
            delta = CONFIG_SIOT_SERVO_DELTA_US;
  if (!GPIO_IS_VALID_OUTPUT_GPIO(pin) || pin == CONFIG_SIOT_TX ||
      pin == CONFIG_SIOT_RX || pin == CONFIG_SIOT_SDA ||
      pin == CONFIG_SIOT_SCL || center - delta < CONFIG_SIOT_SERVO_MIN_US ||
      center + delta > CONFIG_SIOT_SERVO_MAX_US) {
    ESP_LOGE("SIOT", "Servo configuration rejected");
    return;
  }
  ledc_timer_config_t timer{};
  timer.speed_mode = LEDC_LOW_SPEED_MODE;
  timer.duty_resolution = LEDC_TIMER_14_BIT;
  timer.timer_num = LEDC_TIMER_0;
  timer.freq_hz = 50;
  timer.clk_cfg = LEDC_AUTO_CLK;
  if (ledc_timer_config(&timer) != ESP_OK)
    return;
  ledc_channel_config_t ch{};
  ch.gpio_num = pin;
  ch.speed_mode = LEDC_LOW_SPEED_MODE;
  ch.channel = LEDC_CHANNEL_0;
  ch.timer_sel = LEDC_TIMER_0;
  ch.duty = 0;
  servo = ledc_channel_config(&ch) == ESP_OK;
#endif
}
void act(const Command &c) {
  if (!bus_link.ready() || c.peer != bus_link.peer() ||
      due(now_ms(), c.deadline)) {
    reply("ACK", c.id, false, "expired");
    return;
  }
  if (!strcmp(c.action, "stop")) {
    stop_motion("stopped");
    reply("ACK", c.id, true, "stopped");
    reply("DONE", c.id, true, "pwm_disabled");
    return;
  }
  if (!servo) {
    reply("ACK", c.id, false, "servo_disabled");
    return;
  }
  if (moving) {
    reply("ACK", c.id, false, "busy");
    return;
  }
  motion_id = c.id;
  motion_peer = c.peer;
  moving = true;
  step = !strcmp(c.action, "nod") ? 0 : 4;
  step_at = now_ms() + 300;
  bus_link.send("STATUS", "{\"moving\":true,\"servo_enabled\":true}");
  reply("ACK", c.id, true, "accepted");
}
void advance() {
  if (!moving)
    return;
  if (!bus_link.ready() || motion_peer != bus_link.peer()) {
    stop_motion("link_lost");
    return;
  }
  if (!due(now_ms(), step_at))
    return;
  if (step == 0) {
    pulse(CONFIG_SIOT_SERVO_CENTER_US + CONFIG_SIOT_SERVO_DELTA_US);
    step = 1;
  } else if (step == 4) {
    pulse(CONFIG_SIOT_SERVO_CENTER_US);
    step = 3;
  } else if (step == 1) {
    pulse(CONFIG_SIOT_SERVO_CENTER_US - CONFIG_SIOT_SERVO_DELTA_US);
    step = 2;
  } else if (step == 2) {
    pulse(CONFIG_SIOT_SERVO_CENTER_US);
    step = 3;
  } else {
    moving = false;
    ledc_stop(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0, 0);
    if (motion_id)
      reply("DONE", motion_id, true, "sequence_finished_unverified");
  }
  step_at = now_ms() + 400;
}
} // namespace
extern "C" void app_main() {
#ifndef CONFIG_SIOT_WIRING_VERIFIED
  ESP_LOGW("SIOT",
           "Controller compiled but inactive: UART/I2C wiring not verified");
  return;
#endif
  if (!pins_ok()) {
    ESP_LOGE("SIOT", "Configure distinct verified UART/I2C GPIOs");
    return;
  }
  commands = xQueueCreate(8, sizeof(Command));
  if (!commands)
    return;
  if (!bus_link.start("robot", "voice", CONFIG_SIOT_TX, CONFIG_SIOT_RX,
                      receive))
    return;
  init_bh();
  init_servo();
  uint32_t sample = 0, telemetry = 0, previous_peer = 0;
  while (true) {
    uint32_t now = now_ms();
    if (!bus_link.ready() || previous_peer != bus_link.peer()) {
      voice_quiet = false;
      sound_valid = false;
      heard = false;
      rule.reset_window();
      previous_peer = bus_link.peer();
    }
    Command c;
    for (int i = 0; i < 8 && xQueueReceive(commands, &c, 0) == pdTRUE; i++)
      act(c);
    advance();
    if (due(now, telemetry)) {
      telemetry = now + 250;
      char p[100];
      snprintf(p, sizeof(p), "{\"moving\":%s,\"servo_enabled\":%s}",
               moving ? "true" : "false", servo ? "true" : "false");
      bus_link.send("STATUS", p);
    }
    if (!moving && due(now, sample)) {
      sample = now + 1000;
      float value = 0;
      bool valid = read_lux(value);
      now = now_ms();
      char p[150];
      if (valid)
        snprintf(p, sizeof(p),
                 "{\"lux\":%.1f,\"valid\":true,\"uptime_ms\":%lu}", value,
                 (unsigned long)now);
      else
        snprintf(p, sizeof(p),
                 "{\"lux\":null,\"valid\":false,\"uptime_ms\":%lu}",
                 (unsigned long)now);
      bus_link.send("LUX", p);
      bool eligible =
          bus_link.ready() && voice_quiet && now - voice_at.load() < 2000;
#ifdef CONFIG_SIOT_FUSION
      eligible = eligible && sound_valid && now - sound_at.load() < 2000 &&
                 heard && now - activity_at.load() < 20000;
#endif
      if (rule.feed(now, value, valid, eligible)) {
        auto j = bus_link.request(++event_id);
        cJSON_AddStringToObject(j, "event", "low_light");
        bus_link.send("EVENT", compact(j));
        if (servo) {
          Command local{};
          strcpy(local.action, "nod");
          local.peer = bus_link.peer();
          local.deadline = now + 1000;
          act(local);
        }
      }
    }
    vTaskDelay(pdMS_TO_TICKS(20));
  }
}
