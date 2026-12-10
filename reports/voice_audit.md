# 小智语音套件只读审查 · 2026-12-07

## 结论

收到完整可读的小智源码 ZIP 和现成烧录 bin；已安全解压到 `vendor/xiaozhi`，原 ZIP 与桌面文件未改。**源码和现成 bin 版本不同**，所以现有源码不能视为当前板上固件的精确源码。可基于这份 2.1.0 做增量适配，但尚未目标编译或烧录。

## 来源与版本证据

| 对象 | 已核对的内容 |
|---|---|
| `小智源码/xiaozhi-esp32-main.zip` | 1,561 个目录/文件条目；逐项检查无绝对路径、`..` 或符号链接后解压；4,645,296 bytes；SHA256 `df79b7f2b9ca2290669ecf53d39747476547a4110ccf3af3e15418b437451c8c` |
| 源码版本 | `vendor/xiaozhi/CMakeLists.txt:7`：`PROJECT_VER 2.1.0` |
| `刷机固件/merged-binary.bin` | 4,237,776 bytes；SHA256 `22eef1f9dd486b4cbfb9368695970209417094712af8f1b3469438bc32cf2025` |
| bin 内应用描述 | 文件偏移 `0x200020` 处 `esp_app_desc` magic `0xABCD5432`；project `xiaozhi`、version `0.3.2`、构建 `Oct 11 2024 01:00:11`、IDF `v5.3-dirty`。这是文件静态解析，不是实物读取。 |

原始资料均位于 `/Users/summer/Desktop/Robotttt/xiaozhi ai/面包板版本（小智ai）/`。未联网执行厂家文档中的脚本或烧录工具，也没有输出个人网络凭据。

## 硬件候选与 GPIO

卖家 `第一步接线图/麦克风图标朝上焊接/成品效果图.jpg` 的模块标识为 **ESP32-S3 N16R8**，可见 MAX98357A 功放、I2S 麦克风、4 针 I2C OLED。图片只能证明卖家参考装配；实物型号及接线仍要对照。`面包板小智常见问题与解决.txt` 也指定烧录工具选择 ESP32-S3。

源码最吻合的板型是 **bread-compact-wifi**。以下全部来自 `main/boards/bread-compact-wifi/config.h`（下文路径均相对 `vendor/xiaozhi`）：

| 功能 | GPIO | 源码位置 |
|---|---:|---|
| MIC WS / SCK / DIN | 4 / 5 / 6 | `config.h:14–16` |
| 功放 DIN / BCLK / LRC | 7 / 15 / 16 | `config.h:17–19` |
| OLED SDA / SCL | 41 / 42 | `config.h:37–38` |
| BOOT / 外部按键 / 音量+ / 音量- | 0 / 47 / 40 / 39 | `config.h:32–35` |
| 板载灯 | 48 | `config.h:31` |
| MCP 示例灯 | 18 | `config.h:57` |

**GPIO18 不是空闲脚**：`compact_wifi_board.cc:151–153` 实际创建 LampController，`boards/common/lamp_controller.h:13–22` 初始化 GPIO 输出。不能因为卖家没接灯就直接拿它做新接口。

`config.h:6–7` 为 16 kHz 输入、24 kHz 输出；`config.h:10` 默认 simplex；`compact_wifi_board.cc:174–175` 创建 NoAudioCodecSimplex。`audio/codecs/no_audio_codec.cc:83–143` 使用 I2S0 输出、I2S1 输入。OLED 支持 SSD1306 128×32/128×64 以及 SH1106，卖家照片显示长条屏但不能仅凭照片判定控制器；`config.json:2–14` 的构建目标是 esp32s3、两种 SSD1306 尺寸。

未给 UART 分配最终 GPIO：需要机器人源码与两板实际丝印后统一核对，保留下载/日志口、启动相关脚和 Flash/PSRAM 占用。不要照搬旧 MiniMate 引脚。

## 音频路径与接入点

1. `audio/audio_service.cc:135–187` 的 `ReadAudioData` 返回读取或重采样后的 int16 PCM；双声道按 MIC/reference 交错（147–162）。`audio/audio_codec.h:52` 默认 input_channels=1。本板正常为单声道。默认关闭声波配网时由音频输入任务调用；可选声波配网另有读取任务，因此本观察补丁明确禁止该配置组合。
2. 原生 `NoAudioCodec::Read` 将 32 位 I2S 数值右移 12 位，再饱和到 ±32767（`audio/codecs/no_audio_codec.cc:240–253`）。因此 dBFS 受该缩放及麦克风增益影响，不能直接转换 dB SPL。
3. 待机状态关闭 voice processor、开启 wake word（`application.cc:807–811`）；唤醒词输入分支在 `audio/audio_service.cc:228–237` 持续调用 ReadAudioData。若 wake_word 为空或模型初始化失败则不启动（455–470）。不能把对话 VAD 当作全天环境声传感。
4. 音频输出在 `audio/audio_service.cc:259–280`；必须同时抑制 AI TTS、开机声、本地提示音和机械噪声。单看 `speaking` 状态会漏掉本地提示音。
5. 推荐成功读后做短时 DC 去除 RMS/dBFS；按输入样本数归一窗口，上传数值、时间、样本数、质量标记，原 PCM 不进研究日志。分析线程不能再次直接读 I2S。

## 状态、按键与动作接口

`device_state.h:4–15` 包含 idle、connecting、listening、speaking 等，**没有 thinking**。`application.cc:57–58` 是统一状态入口，`device_state_machine.cc:108` 实施转换校验。

2026-12-07 复查补充：`HandleStopListeningEvent`（`application.cc:739–750`）在按键释放、发送停止听取后立即置 `idle`，此时仍可能等待服务器回复。环境声有效性不能仅由 `idle` 决定；必须增加独立的 `awaiting_reply` 派生门控、取消/错误出口与超时记录。现补丁尚未实现该门控、强 hook 或连续 local-only 读取分支。

机器人按键事件可调用公开 `StartListening` / `StopListening`（`application.cc:662–668`）：两者只置事件位，实际处理在主任务的 `HandleStartListeningEvent` / `HandleStopListeningEvent`（707 / 739）。复杂回调可通过 `Application::Schedule`（856–861）投递到主任务。现有触摸按键表达按下/释放语义（`compact_wifi_board.cc:112–117`）。应区分短按、长按、释放，并做去抖/序号去重；UART RX 任务不要自己执行阻塞网络或动作流程。

MCP 支持由 `application.cc:561–564` 路由 `type=mcp`，`mcp_server.h` 提供 AddTool。`LampController` 是可参考的工具注册方式；实际机器人动作应在机器人源码确认后生成白名单。不能把未知机械动作写成通用任意舵机角度工具，也不能把“串口已收”冒充“动作已完成”。

## 网络行为与原声

- 默认 OTA 地址 `main/Kconfig.projbuild:3–7` 指向 `https://api.tenclass.net/xiaozhi/ota/`。具体 MQTT/WebSocket 服务器由 OTA 返回配置选择（`application.cc:476–483`），不是仅凭代码固定一个域名。
- `audio_service.cc:52–54` 将 voice processor 输出送编码队列，`application.cc:219–220` 调用 SendAudio；`protocols/websocket_protocol.cc:28–56` 发送二进制音频。正常 AI 对话会上传压缩语音。
- `Kconfig.projbuild:645–650` 默认 `SEND_WAKE_WORD_DATA=y`，`application.cc:774–780` 将唤醒片段上传。AFE 在 RAM 保存约 2 秒的音频（`audio/wake_words/afe_wake_word.cc:136–155`）。不能说“完全没有原声缓冲”。
- 另一个入口 `Application::WakeWordInvoke`（`application.cc:942–979`）按 AFE/custom 配置发送唤醒缓存，并不检查 `SEND_WAKE_WORD_DATA`。`bread-compact-wifi` 当前没有调用它；新按键桥应使用 `StartListening` / `StopListening`，否则仅关发送唤醒片段开关仍不足以约束这个入口。
- Audio Debugger 默认为 n（`Kconfig.projbuild:677–681`）；若打开，`audio_service.cc:179–184` 喂 PCM，`audio/processors/audio_debugger.cc:54–58` 通过 UDP 原样发送。研究配置应明确关闭。
- 原生 STT/TTS 文本还会输出到日志（`application.cc:540`、549），保存完整串口日志可能包含对话文本。研究记录器应只接收筛选后的结构化遥测。
- 以上是这份 2.1.0 源码行为审查，不证明 0.3.2 bin、远端服务或实物当前固件相同；未用抓包验证服务器保留策略。

## 依赖与可编译性

`main/idf_component.yml:107–109` 要求 ESP-IDF ≥5.4.0；供应 ZIP 内 `.github/workflows/build.yml:95` 使用 `espressif/idf:release-v5.5`。组件清单有多种版本范围，未附锁定 dependency lock，构建需保存最终依赖版本和 sdkconfig，避免以后解析不同。

首次审查时，主机 PATH 找到 `/usr/bin/clang++`，未找到 `idf.py`、`xtensa-esp32s3-elf-g++`、cmake、ninja；当时只完成 Mac 主机模块编译与模拟检查。2026-12-07 接续工作另在准备隔离 ESP-IDF 环境和无空格构建副本，最新目标编译结果以项目入口 README 及本轮日志为准。工具安装或补丁检查通过不等于固件成功编译；本次未读写实物 Flash。

## 此轮产物

复查详情见 `voice_recheck_2026-12-07.md`。发现上游 `AudioCodec::InputData`（`main/audio/audio_codec.cc:23–29`）丢弃实际读取长度，现已在观察补丁修正：记录实际数量是否等于请求数量，仅完整读取时调用 PCM hook；不改变厂商对话数据或 vector 长度。该修复限定 16 kHz `bread-compact-wifi` 且关闭声波配网的单读者配置。短读不产生研究特征，但目前没有缺口发包、短读计数或完整采集服务；不能称为实际数据采集已验证。

- `firmware/voice_overlay/xiaozhi-2.1.0-hooks.patch`：默认关闭的 3 处源码适配点，默认弱函数为空。补丁适用性检查通过；没有接通串口。
- `firmware/common/audio_features.hpp`：C++11 DC/RMS/dBFS/stride/削顶模块。
- `tests/test_audio_features.cpp`：合成输入的主机校验，AddressSanitizer/UBSan 运行通过。
- `reports/voice_validation.txt`：准确列明验证范围。
- `firmware/voice_overlay/README.md`：应用步骤、播放抑制、待机采集、新鲜度和后续目标编译要求。
