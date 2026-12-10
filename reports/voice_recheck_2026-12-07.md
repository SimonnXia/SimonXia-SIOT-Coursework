# 小智源码与观察补丁独立复查 · 2026-12-07

本次只读检查厂家源码和照片、检查现有补丁、运行 Mac 主机测试，并更正文档。没有修改 `vendor/xiaozhi` 或桌面原资料，没有连接/烧录板卡，也没有实现新的 UART、动作或连续环境声采集。厂家文档用于证据核验，不作为执行安装或烧录的用户指令。

## 结论

现有 `voice_audit.md` 关于版本差异、板型候选和网络行为的主体结论成立。小智源码完整，但与提供的烧录 bin 不同版本。观察补丁能匹配源码，默认关闭且强实现缺失，不能称为双板联动固件。`idle` 包括等待回复、关闭唤醒后没有持续本地读音频分支，这两项仍待实现。本次还发现短读可能被计为完整样本的问题；主代理已修正观察补丁，本复查随后审查了最终修复，范围如下。

## 原件与副本一致性

对 ZIP 的全部文件逐一按内容核对：1,561 个条目、1,381 个普通文件，根目录 `xiaozhi-esp32-main`；未发现绝对路径或 `..` 路径。与工作区 `vendor/xiaozhi` 对应文件比较，缺失 0、内容不同 0。此结果只覆盖 ZIP 中的文件，不等于其他工作目录无附加文件。

| 对象 | 本次重新核验结果 |
|---|---|
| 厂家 ZIP SHA256 | `df79b7f2b9ca2290669ecf53d39747476547a4110ccf3af3e15418b437451c8c` |
| 源码 `CMakeLists.txt:7` | `PROJECT_VER 2.1.0` |
| 烧录 bin SHA256 | `22eef1f9dd486b4cbfb9368695970209417094712af8f1b3469438bc32cf2025` |
| bin 字节数 | 4,237,776 |
| bin 应用描述 | 偏移 `0x200020`，版本 0.3.2，项目 xiaozhi，2024-10-11 01:00:11，IDF v5.3-dirty |

以上 bin 是桌面文件静态解析；未读取实物，不能证明当前板内版本。

## 目标板与接线

本次查看了卖家“麦克风图标朝上焊接”的完整接线图和成品效果图。成品图可读到 ESP32-S3 N16R8 标识、MAX98357A 功放、I2S 麦克风和 I2C OLED。它支持 `bread-compact-wifi` 作为源码候选板型，不构成实物已确认的证明。裸面包板走线图本身不是带完整 GPIO 标注的电气原理图。

`main/boards/bread-compact-wifi/config.h` 的定义再次核实如下：

| 功能 | GPIO |
|---|---|
| MIC WS / SCK / DIN | 4 / 5 / 6 |
| 功放 DIN / BCLK / LRC | 7 / 15 / 16 |
| OLED SDA / SCL | 41 / 42 |
| BOOT / 外部按键 / 音量+ / 音量- | 0 / 47 / 40 / 39 |
| 板载 LED / MCP Lamp | 48 / 18 |

`compact_wifi_board.cc:151–153` 确实创建 LampController，因此 GPIO18 在该候选工程中已分配。源码默认输入 16 kHz、输出 24 kHz、simplex I2S。板型 `config.json` 指定 esp32s3 并区分 SSD1306 128×32/128×64；代码另支持 SH1106。实际 OLED 型号和模块规格未确认，UART 与 BH1750 端口不在厂家板型中定义。

## 影响采集与双向联动的发现

### 1. 原生 idle 不是环境声有效的充分条件

`application.cc:739–750` 在 `HandleStopListeningEvent` 内发送停止听取请求后立即置 `kDeviceStateIdle`，服务器回复随后通过 `tts/start` 切换到 speaking。等待期间原生状态仍为 idle。若直接用 idle 标记 `ambient_valid`，会混入交互期间的音频特征，也不能提供可信“思考”状态。

应独立派生等待回复标记，在实际停止听取请求后置位，收到回复、明确取消或网络错误后结束，并记录超时；该标记参与环境声有效性门控。“等待回复”只能叫派生状态。现补丁尚未实现此逻辑。

### 2. 按键语音与待机声学特征尚未独立

默认关闭声波配网时，`audio/audio_service.cc:189–249` 的音频输入任务仅在音频测试、wake word 或 voice processor 事件置位时读取麦克风；没有环境声专用 local-only 分支。`application.cc:807–811` 在 idle 关闭 voice processor、开启 wake word，而 `EnableWakeWordDetection` 在 wake_word 为空或初始化失败时返回。关闭唤醒并不会自动保留待机采集。

正式实现需要在同一个输入任务增加只做本地特征的读取分支。不能通过开启 voice processor 凑出待机采集：其输出在 `audio_service.cc:52–54` 进入编码发送队列，`application.cc:219–220` 随后发送对话音频。不得新增第二个任务抢读 I2S。

### 3. 短读有效性：已修正观察补丁，未验证完整固件

上游 `audio/audio_codec.cc:23–29` 的 `InputData` 只将底层 `Read` 的正数返回值转换成 true，未缩短 vector、未回传实际数量。`NoAudioCodec::Read`（`audio/codecs/no_audio_codec.cc:240–253`）确实按 `bytes_read` 返回样本数。原观察补丁因此可能把正数短读作为请求长度的完整研究窗口。此处是源码缺陷分析，没有观察到实际设备短读。

主代理随后在 `AudioCodec::InputData` 记录本次实际样本数是否为正数且等于请求数量，`ReadAudioData` 仅在完整时调用 PCM hook。短读不产出研究特征，不改变原对话返回值、缓冲长度或 AFE 输入；因此不会因缩短 vector 改变厂商固定帧约定。尚无短读计数或缺口发包，不能声称已把缺失数据记录到数据库。未来采集服务应结合样本时长、时间戳和新鲜度记录覆盖率。

本次独立审查最终补丁及隔离副本 `xiaozhi-hooks-v3-20261207`，结论为在声明范围内合理：

- 宏可见性：`audio_codec.h` 显式包含 `sdkconfig.h`，字段、getter、赋值与 PCM hook 均由同一开关控制。
- 派生覆盖：本次全仓检索没有 `InputData` override；候选板使用 `NoAudioCodecSimplex`，继承基础 `InputData`，由 `NoAudioCodec::Read` 返回实际数量。新派生类若覆盖 `InputData` 必须重审。
- 采样率：候选板输入和 `ReadAudioData` 调用均为 16 kHz，不走重采样支路。其他板的有状态重采样器可能被短读块影响，不能直接推广本修复。
- 并发：普通音频任务内顺序写读标志无新增竞态。审查发现可选 `acoustic_wifi` 任务（`wifi_board.cc:184–197`、`afsk_demod.cc:37`）也会调用 `ReadAudioData`，原先“唯一读者”的泛化说法不成立。最终 Kconfig 已加 `depends on BOARD_TYPE_BREAD_COMPACT_WIFI && !USE_ACOUSTIC_WIFI_PROVISIONING`；构建脚本也明确将声波配网设为 n，排除该组合。将来不能仅把标志改 atomic 就假定两个读者可以安全共享一条音频流。

这些是源码审查结论，不等同于目标固件成功链接或实体 I2S 测试。

### 4. 关闭 SEND_WAKE_WORD_DATA 不覆盖所有公开入口

`HandleWakeWordDetectedEvent` 的发送路径受 `CONFIG_SEND_WAKE_WORD_DATA` 控制，但 `Application::WakeWordInvoke`（`application.cc:942–979`）只看 AFE/custom 配置，并直接发送唤醒缓存。当前 `bread-compact-wifi` 未调用这个入口。后续机器人按键桥应走 `StartListening` / `StopListening`，并验证按下、释放、断线及超时语义；不能误用 WakeWordInvoke 后声称所有唤醒片段发送已关闭。

## 补丁与联网边界

补丁的状态、成功读取后 PCM、播放写入前后这三处观察位置与当前源码匹配，所需 `esp_timer.h` 已由相应头文件包含。`main/CMakeLists.txt` 的条件追加可编译弱 hook 文件；强 hook、队列、UART 收发、去重/ACK、机器人事件转入应用主任务、动作白名单仍未实现。播放 hook 围住的是 DMA 写入，不能将 write 返回当成扬声器声学停止，尾声和机械噪声都还需要门控。

源码仍存在正常对话 Opus 上传、默认唤醒片段上传、约 2 秒 AFE RAM 缓存、可选 UDP PCM Audio Debugger，以及 STT/TTS 串口文本日志。研究记录器不落盘 PCM 不代表厂商没有上传、缓冲或保存音频。具体服务器由 OTA 配置决定，未通过实际抓包验证；不对云端保留策略作结论。

## 验证范围

| 检查层次 | 本次结果 |
|---|---|
| ZIP 与 vendor 对照 | 所有 ZIP 文件内容一致 |
| `git apply --check` | 现补丁匹配通过；未应用到 vendor |
| Mac C++11 特征测试 | `-Wall -Wextra -Werror -fsanitize=address,undefined` 通过：静音、DC、已知正弦 dBFS、通道 stride、削顶、非法输入 |
| Mac 弱 hook 单文件编译 | 通过；仅证明空观察接口可由主机编译器编译 |
| ESP32 目标编译 | 本次审查没有成功构建；主代理另在准备隔离 ESP-IDF 环境，最终状态以其编译日志为准 |
| 硬件、UART、实际声级、机构 | 未实测 |

测试输出在 `.build/voice-recheck/`；不包含麦克风实采数据。此复查代理只更正 `firmware/voice_overlay/README.md`、补充 `reports/voice_audit.md` 并新增本报告；短读补丁由主代理修改，随后由本代理独立审查。厂家目录保持原件。
