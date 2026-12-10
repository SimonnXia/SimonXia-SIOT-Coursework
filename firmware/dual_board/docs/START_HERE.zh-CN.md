# Simon 的双 ESP32-S3 联动：当前交付与接线验收

2026-12-08。小智实物已到；SIOT Device 在运输中。此工程是基于已取得的小智 2.1.0 源码新增的 UART 桥，以及一个**独立的机器人控制程序**。它不是 SIOT Device 厂家源码，不包含其原有表情、网页校准或全部机构功能。没有烧录任何设备，也没有硬件实测结果。

## 1. 你想要的互动如何实现

1. BH1750 接机器人板 B，每秒读取一次照度。
2. B 对照度作 5 点中值滤波。低于等于 120 lx 持续约 10 个合格采样后，向小智 A 发低光

；达到 160 lx 才退出低光状态。这些是待实验调节的工程参数，不是健康标准。
3. A 空闲且未处于云端对话时，播放中文本地语音：“现在光线有些暗，可以打开台灯或调整照明。”这是预生成的固定提醒，不是现场生成的 AI 回答。忙碌时丢弃此次提示，不积压到以后播报；通信失败也不会无限重试。
4. 舵机经实物校准并启用后，B 可同时作一次小幅单轴动作。默认不输出 PWM。`nod` 只是待映射的动作名，尚未证明 SIOT Device 的某个轴真能实现“点头”。装饰头不应擅自改成活动机构；可映射为原机构实际支持的轻摆。
5. 你正常和小智对话时，AI 可调用 `self.desk.get_light` 读当前照度，或调用 `self.robot.perform_action` 请求 `nod`、`center`、`stop`。AI 是否调用工具需要联网对话实测。工具返回 queued 只表示排队；ACK 表示接受；DONE 只表示 PWM 序列已结束，没有位置传感器证明实体动作。

两板通过独立 UART1 通信。小智原有 Wi-Fi 和云端对话仍保留。不要把 UART1 接到 USB 的 D+/D− 或与 UART0 下载/调试口混用。

## 2. 逻辑接线图（不是已确认 GPIO 接线图）

```text
小智 ESP32-S3 A                         机器人 ESP32-S3 B
已确认空闲 GPIO -> UART1 TX ──────────> UART1 RX <- 已确认空闲 GPIO
已确认空闲 GPIO <- UART1 RX <────────── UART1 TX <- 已确认空闲 GPIO
GND                       ──────────── GND
模块麦克风 -> 原有 I2S                   BH1750 SDA -> 已确认 I2C SDA
原扬声器/功放 <- 原音频输出              BH1750 SCL -> 已确认 I2C SCL
                                         BH1750 VCC/GND -> 合适电源/共地
                                         已确认 PWM GPIO -> 原机构舵机信号
                                         舵机 -> 足够电流的规定电压电源
电脑 USB A <- A 的调试串口                电脑 USB B <- B 的调试串口
```

UART 为 115200、8N1、3.3 V 逻辑，只连交叉 TX/RX 与共地。不要把两板的 5 V 电源端直接并联，不从 GPIO/3.3 V 引脚给舵机供电。BH1750 模块的电源和上拉电阻需要核对，SDA/SCL 不可被上拉到 5 V。以上仍需结合实际板卡电路确认。

本次代码的默认 UART、I2C、舵机 GPIO 全为 `-1`；物理核对开关默认关闭。两个芯片同为 ESP32-S3，并不能确定开发板引脚、Flash/PSRAM、屏幕和供电完全相同。

小智候选 `bread-compact-wifi` 源码使用：麦克风 WS4/SCK5/DIN6，扬声器 DOUT7/BCLK15/LRCK16，屏幕 SDA41/SCL42，BOOT0，触摸47，音量40/39，LED48，灯18。先核对实物再选剩余 GPIO；避开 Flash/PSRAM、USB、启动配置及下载口。候选构建采用 16 MB Flash、octal PSRAM、SSD1306 128×32，**这些不是实物识别结果**。

已有 SIOT Device 材料的左右舵机 GPIO36/38 标注冲突，不能照抄。另一轴39也需实物确认。原 OLED、触摸、红外和旧 MG90S 假设均未沿用。

## 3. 模块麦克风与数据采集

- 麦克风始终是小智板连接的硬件模块，不调用电脑麦克风。
- 新代码读取厂家已有音频输入任务提供的 PCM，不再启动第二个 I2S 读取器。16 kHz 下每 1600 个麦克风采样形成 100 ms 窗口；双通道时仅取厂家定义的麦克风通道，剔除直流，计算相对 dBFS。
- 每秒发送最新有效窗口；这不是 1 秒平均，更不是经过校准的 dB SPL。削顶、非预期采样率、过期读数、对话、播音、接收到运动状态等情况输出 `valid:false`，不填零、不伪造安静。
- 待机采集依赖厂家唤醒词任务确实在读麦克风。关闭唤醒读音后可能没有连续环境特征；此时必须记录缺失，不可为了补数据而自动启动云端听音。
- 自定义桥不存储或上传环境原始 PCM；小智原有语音对话仍会发送音频到服务端。构建关闭调试音频与唤醒音频发送选项，但这不等于关闭所有联网行为。代码没有调用 `WakeWordInvoke` 假装用户说话。
- A 的调试串口输出 W1 SOUND，B 输出 W1 LUX，可由 SIOT DeviceRecorder 的两个串口分别接收。每个串口只对应一块板的会话编号；不要将两个流混入同一个接收器。实际 USB 端口选择取决于板上 USB 转串口/原生 USB 设计。
- 当前遥测只在两板完成握手后发出。缺 SIOT Device 时不会伪造七天数据。Recorder 仍需在实物连接后验证端到端录制、断线、重启和导出。

## 4. 两种亮度规则与实验边界

默认 `SIOT_FUSION=n`，是方便联调的只看光照模式；仍要求小智当前空闲才提示。可启用 `SIOT_FUSION`：还需要新鲜、有效的模块声级，且过去 20 秒出现过不低于暂定 −45 dBFS 的声音。

声音活动不等于人在座。静默阅读可能漏报，背景视频可能误报。需要分别记录静默阅读、空桌、人在座活动和背景视频场景，以独立人工标签比较两种规则。不要将这种门控写成已验证的“准确人体检测”。当前未实现自动底噪自适应，也没有用户实验准确率。

## 5. 电脑测试、真实编译、硬件实测分开做

**电脑逻辑测试**（全为合成输入）：

```sh
c++ -std=c++17 -Wall -Wextra -Werror -Wno-misleading-indentation \
  -Ifirmware/dual_board/common firmware/dual_board/tests/test_control.cc \
  -o /tmp/siot-dual-control-tests
/tmp/siot-dual-control-tests
```

**生成独立构建目录**（不会修改厂家源码）：

```sh
python3 tools/prepare_dual_build.py \
  --destination /Users/summer/.cache/siot-builds/dual-your-new-build
```

在已安装 ESP-IDF 5.5 的终端激活环境。进入生成的 `voice`：

```sh
idf.py -DIDF_TARGET=esp32s3 \
  '-DSDKCONFIG_DEFAULTS=sdkconfig.defaults;siot.defaults' \
  -DBOARD_TYPE=bread-compact-wifi -DBOARD_NAME=bread-compact-wifi build
```

进入相邻 `robot`：

```sh
idf.py -DIDF_TARGET=esp32s3 build
```

这是 ESP32-S3 目标编译，不是烧录，也不能证明外设可用。软件验证采用的启用配置仅用于编译检查，标为 **DO_NOT_FLASH**；其 GPIO 不是接线建议。正式硬件配置必须重新核对并重新构建。`siot-evidence/result.json` 是旧的准备阶段记录，最终构建状态以本次报告目录的 `build_results.json` 为准。

**硬件验收顺序**见 `HARDWARE_ACCEPTANCE.md`。现在不提供对未知 SIOT Device 板直接执行的烧录指令。

## 6. 文件与来源

- `voice/bridge.cc`：小智功能增量；`tools/prepare_dual_build.py` 将它与既有音频 hooks 补丁加入隔离副本。
- `robot/main/robot.cc`：新写的机器人控制程序，绝非厂家原程序。
- `common/`：W1/CRC32、有界队列、启动会话、心跳、短期命令许可。
- 传输 CRC 用来检错，启动会话/许可用来限制意外重放；不构成加密认证，适用于机体内受控的有线连接。
- 厂家 Xiaozhi 2.1.0 源码和许可保留在 `vendor/xiaozhi`，用户提供源码与该副本的逐文件比对无差异。厂家 0.3.2 bin 不等同于此构建。
- 本次桥接、规则、测试和文档由 Simon 在 AI 编程辅助下产生，实际课程提交须按 handbook 说明 AI 使用及个人验证工作。
- 固定语音以本机 macOS Tingting 生成，经 FFmpeg 编码为单声道 16 kHz、60 ms 帧 Opus/Ogg；不包含环境录音。
- 外设依据：[Espressif ESP32-S3 LEDC](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32s3/api-reference/peripherals/ledc.html)、[ROHM BH1750 数据手册镜像](https://www.mouser.com/datasheet/2/348/bh1750fvi-e-186247.pdf)。BH1750 用默认 MTreg=69 的一次高分辨率测量，等待至少180 ms，原始值除以1.2；满量程饱和值判为无效。
