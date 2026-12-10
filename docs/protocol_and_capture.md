# 12月7日准备版协议与电脑记录器（历史接口）

12月8日新增双板桥见 [当前说明](../firmware/dual_board/docs/START_HERE.zh-CN.md)。新桥仅将 SOUND/LUX 数值流送给 SIOT DeviceRecorder；其内部 HELLO/ACTION/ACK/DONE/STATUS/EVENT 不等同于本文旧 Python 记录器的状态模式。不要用旧模式解释新控制消息。以下保留为旧准备版说明。

状态：本仓库的新实现，未从旧 Starter 恢复；目前没有板端 UART 驱动、重传调度或 SIOT Device 动作适配。不能直接把本工具烧进两块板。默认不连接硬件、不保存原声。

## 1. 接线逻辑

```text
语音板 A TX（GPIO 待定） ───→ 机器人板 B RX（GPIO 待定）
语音板 A RX（GPIO 待定） ←─── 机器人板 B TX（GPIO 待定）
语音板 A GND            ──── 机器人板 B GND
BH1750 SDA/SCL          ──── B 的已核实 I2C 总线（待定）
```

计划 UART 115200、8N1、3.3 V 逻辑；这是设计目标，不是原固件已有设置。不要把 TX/RX 接 5 V；两板 USB/5 V 正极不因通信而直接相连，供电拓扑须检查防回灌。舵机使用经过容量验证的电源支路；共地。尚无最终 GPIO 接线图。

## 2. 当前已实现的帧格式

ASCII 行：`W1|session|seq|KIND|payload|CRC32\n`。

- `session` 是发送方启动会话号，`seq` 在一次启动内单调递增。均为非零 uint32，回绕前必须重新握手建立会话。生产实现应保证会话号不复用；随机32位存在碰撞可能。
- `KIND` 为1-12位大写ASCII；payload <=192字节、可打印ASCII，不得含 `|`。采集端payload用紧凑JSON；中文文本不放此链路。
- CRC32采用多项式0xEDB88320，初值与最终xor均为0xffffffff，校验从W1到payload末尾的字节。8位大写十六进制。
- 行上限300字节（不含LF）；超长输入丢到下一LF再恢复。无效帧不产生动作。
- 这只是检错，**不提供身份认证或防恶意篡改**。当前只为短距离板间串口设计。

`OrderedCommands` 为一个已明确绑定的会话拒绝重复/旧序号。它不是完整会话握手，也不负责电机白名单。命令通道未来采用逐条等待ACK，避免乱序；断线不重放过期动作。跨重启缓存丢失，不能自动重试未决动作。

## 3. 采集端当前严格支持的数据

| KIND | JSON字段（不允许额外字段） |
|---|---|
| SOUND | uptime_ms 整数、dbfs 数值或null、valid 布尔 |
| LUX | uptime_ms 整数、lux 数值或null、valid 布尔 |
| STATUS | uptime_ms、state：unknown/starting/idle/connecting/listening/speaking/offline/fault |
| EVENT | uptime_ms、event：button/dark/reminder/dismissed/action_started/action_done/action_failed |

无效值必须标valid=false；valid=true时不可null。声级范围-120至0 dBFS是当前记录器契约。它不是dBA。字段以最小可验证范围实现；完整实验计划中的质量原因、同步误差、策略结果、clip比例等尚须扩展版本，不能认为当前记录器已全覆盖。尚未实现HTTP服务或仪表板。

每条记录保存UTC接收时刻、电脑单调时钟、source、provenance、session、seq、kind、payload。接收时刻不代表采样时刻。原固件不输出W1格式；需实施板端适配后才可用串口实时采集。

## 4. 运行和验证

在项目根目录：

```sh
python3 -B tools/rehearse.py
```

这将用本机clang++编译C++11帧模块，执行Python合成测试，不打开串口、不调用ESP-IDF。

已实现板端W1后，先用系统列出的实际串口路径运行（下面路径只是占位，不能照抄）：

```sh
python3 -B tools/capture.py --port /dev/cu.ACTUAL_DEVICE --baud 115200 --source robot --provenance real --db data/real/session.sqlite3 --export data/real/session.csv
```

工具读取数据，Ctrl-C结束并导出CSV。运行时不要同时由串口监视器占用端口。无硬件时可从stdin输入W1测试帧；必须用 `--provenance synthetic` 与 `data/synthetic/`。本机测试用了临时目录，未生成可冒充实测的数据集。

## 5. 双向执行尚待实现的约束

A→B：状态与声学特征；基于已核实动作的白名单ACTION（例如原机只有两轴头颈，不能承诺挥手）。B→A：触摸/按键、低光事件、动作接受与完成反馈。小智源码没有原生thinking枚举；如需显示，应定义并验证派生状态，不能把网络连接状态直接称为思考。

新增HELLO握手需确认设备角色、协议版本、启动会话、能力集合和安全状态。ACK包括请求会话/序号和accepted/rejected；DONE另报。超时、重试次数和命令有效期须实测选择并记录；不让过期动作在恢复连接后突然执行。动作只允许固件明确映射的枚举，不执行模型输出的任意GPIO/角度。接到EVENT不能自动打开麦克风上传或启动任意TTS；先验证小智允许的本地交互入口。

首次验证先用逻辑事件模拟动作，再解锁一个经过限位校准的动作。模型文件缺失、引脚冲突与原代码缺失未解决前不烧录机器人固件。
