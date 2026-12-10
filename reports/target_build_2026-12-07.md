# 小智 ESP32-S3 目标编译验证 · 2026-12-07

两次 **ESP32-S3 目标固件构建均通过**：厂家 2.1.0 C++ 源码基线，以及启用最新 SIOT 观察补丁的 hooks-v3。两次都完成交叉编译、ELF 链接、bin 生成及分区容量检查。这与 Mac 原生 C++/Python 测试是不同的验证层次；**没有连接实物、没有烧录、没有双板联动或声音实测**。

## 构建结果

| 项目 | 厂家源码基线 | hooks-v3 |
|---|---|---|
| IDF 退出码 | 0 | 0 |
| 配置/符号复核退出码 | 0 | 0 |
| 实际 sdkconfig 不符项 | 无 | 无 |
| xiaozhi.bin 大小 | 2,597,024 bytes | 2,597,232 bytes |
| 最小 app 分区 | 0x3f0000 bytes | 0x3f0000 bytes |
| app 分区余量 | 37% | 37% |
| 开始时间（上海） | 2026-12-07 11:16:23 | 2026-12-07 11:24:40 |
| 完成时间（上海） | 2026-12-07 11:24:40 | 2026-12-07 11:29:15 |

完整日志、配置、依赖锁及校验值已保存在项目内 [target_build_evidence](target_build_evidence/)。基线结果见 [baseline/result.json](target_build_evidence/baseline/result.json)，补丁版结果见 [hooks/result.json](target_build_evidence/hooks/result.json)。日志末尾的 flash 命令由 IDF 自动打印，未执行。

## 工具链与来源

- ESP-IDF **v5.5**，commit `8c750b088c7cd857d079c0eeb495da199b359461`；使用 Espressif 发布的完整 ZIP，包含子模块。ZIP SHA256：`54880b2565de01dc1d1210330e4514e8b2f816ea62219068ad943e6a0e8b588f`。
- Apple arm64 主机；目标编译器 GNU Xtensa ESP32-S3 **14.2.0**，工具包 `esp-14.2.0_20241119`；CMake **3.30.2**；Ninja **1.12.1**；隔离 Python **3.12.7** 环境。
- IDF 路径：`/Users/summer/.cache/siot-toolchain/esp-idf-v5.5`；`IDF_TOOLS_PATH=/Users/summer/.cache/siot-toolchain/tools`。只为当前命令设置环境，未改 shell profile。
- 按 [Espressif v5.5 macOS/ESP32-S3 安装文档](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32s3/get-started/linux-macos-setup.html) 执行 `./install.sh esp32s3` 与 `python3 tools/idf_tools.py install cmake ninja`；两步退出码均为 0。工具下载采用官方 `dl.espressif.cn/github_assets`，归档经官方清单 SHA256 校验。
- [安装退出码](target_build_evidence/install-results.json)、[激活检查](target_build_evidence/activation.log)、[Python 依赖版本](target_build_evidence/python-freeze.txt)、[预缓存归档校验](target_build_evidence/prefetch_results.json) 可供复核。

## 编译配置与复现

两版都选 `bread-compact-wifi`、ESP32-S3、16 MB Flash、octal PSRAM，以及 **SSD1306 128×32 的编译假设**。这些选择通过读取最终 `sdkconfig` 验证，但尚未与实物型号核对。不能把编译成功当作 OLED、内存或接线的硬件认定。

两版显式关闭 `SEND_WAKE_WORD_DATA`、`USE_AUDIO_DEBUGGER`、`USE_ACOUSTIC_WIFI_PROVISIONING`；补丁版另启用 `SIOT_VOICE_HOOKS`。语音唤醒检测仍为厂家默认，按键语音与连续 local-only 待机采集尚未实现。关闭上述发送/调试选项不等于关闭原生云端对话音频上传。

基线保留原厂家 C++ 源码，只增加本次编译配置；不是卖家 0.3.2 bin 的精确重建。原桌面资料和 `vendor/xiaozhi` 未被安装、构建修改。

两版使用同一份 53 项解析依赖锁。`dependencies.lock` SHA256 均为：

```text
24a3c3fdfc26723a015c9afcc5253aa064530a7aa117471144bccb6a17d485fc
```

新开终端时，先仅在当前终端激活缓存工具链（不修改 shell profile）：

```sh
export IDF_TOOLS_PATH=/Users/summer/.cache/siot-toolchain/tools
. /Users/summer/.cache/siot-toolchain/esp-idf-v5.5/export.sh
```

进入下列对应构建副本后，实际编译参数为：

```sh
idf.py -DIDF_TARGET=esp32s3 \
  '-DSDKCONFIG_DEFAULTS=sdkconfig.defaults;siot.defaults' \
  -DBOARD_TYPE=bread-compact-wifi \
  -DBOARD_NAME=bread-compact-wifi build
```

空格路径不用于 IDF 构建。已完成的两个独立副本：

- `/Users/summer/.cache/siot-builds/xiaozhi-baseline-20261207`
- `/Users/summer/.cache/siot-builds/xiaozhi-hooks-v3-20261207`

每个副本的 `build/` 保留 xiaozhi.bin、xiaozhi.elf、bootloader、partition table、OTA 初值及 generated_assets；完整哈希在对应 `result.json`。这些是未烧录的构建产物。

## 补丁确实编入的证据

最新补丁 SHA256：`dd091d83f33c23e88435aec6532e23f46f8a20eeda92330846beac30885cb791`。构建版本使用短读门控，且 Kconfig 限定受审查板型并关闭声学 Wi-Fi 配网。

`xtensa-esp32s3-elf-nm -C` 检查补丁版 ELF 得到：

```text
4218abf8 W siot_voice_on_pcm
4218ac00 W siot_voice_on_playback_write
4218abf0 W siot_voice_on_state
```

基线没有上述符号。`W` 表示 **弱符号**，这里三个函数仍是默认空实现：只能证明观察接口已参与目标编译与链接，不能声称特征采集、UART 或机器人动作已经接通。证据见 [hooks/hook_symbols.txt](target_build_evidence/hooks/hook_symbols.txt)。

主 bin SHA256：

| 构建 | SHA256 |
|---|---|
| baseline | `e6a72a5b318630b9bdfba61c8ba86c8fd784b8e58f31c3585d25eeb0ce167297` |
| hooks-v3 | `fa387116ea4d5e6a80d9bc74abb08c7b3bf9cff6806a3ca57c091840e510eb8a` |

## 保留的限制

构建仍有厂家依赖中的非致命警告：触摸 API 已弃用、esp_video 的 `_IO/_IOR/_IOW` 宏重定义。此次未为消除警告而更改第三方组件；原始日志完整保留。

本次没有 SIOT Device 可编译源码，因此 **机器人板目标编译仍未完成**。也没有 UART 强实现、BH1750 板端驱动、真实动作白名单及实物联动证据。源代码可构建不证明引脚、供电、待机声音覆盖、播放抑制时长、装壳或机构运动可用。后续需取得缺失厂家工程/模型，并按实体验收计划分阶段验证。
