# 新准备包工具独立审查

日期：2026-12-07。范围：`tools/wire.py`、`tools/capture.py`、`tools/rehearse.py`、`firmware/common/wire.hpp` 及对应测试。该代码是本次新建准备包，不是已经恢复的历史 Starter；本审查不证明已接入 ESP32、不包含重传调度器，也未读取或操作硬件串口。

## 已修复的问题

| 问题 | 修复 | 验证 |
|---|---|---|
| 同一 source/provenance/session/seq 的不同内容被 `INSERT OR IGNORE` 静默吞掉 | 只忽略明确的唯一键重复；比较原有 kind 与规范化 payload，不同则抛出 `SequenceConflict`，保留原记录，单列统计 | 原值保留、真重复不增加行、冲突计数测试 |
| 非法 provenance 会触发 CHECK 后被 `OR IGNORE` 隐藏成重复 | 写入前明确校验 `real`/`synthetic` | 非法值拒绝且行数不变 |
| JSON 同名键被标准解析覆盖，造成不明确数据 | `object_pairs_hook` 拒绝重复键 | 正确帧内的重复 `lux` 拒绝 |
| 串流在换行前结束，残留帧没有被计错 | 加入 `Decoder.finish()`，结束/中断采集时计一次截断帧；溢出已计错的不重复计数 | 截断、重复 finish、溢出和恢复测试 |
| 任意 source 值可进入 CSV，包括公式前缀 | 限制为 1-64 位设备标签，首字母/数字，其余字母/数字/点/下划线/冒号/短横线 | 公式开头标签拒绝 |
| 枚举值传数组/对象时抛 TypeError，错误类型不统一 | STATUS/EVENT 先校验字符串 | 数组状态明确 ValueError |
| stdin 的缓冲 `read(256)` 可能等待更多字节，增加实时采集延迟 | 使用 `read1(4096)`，及时消费现有数据 | CLI 管道测试 |
| 串口恢复 termios 失败时可能跳过关闭文件描述符 | 关闭操作放入独立 finally | 静态检查；未打开实物串口验证 |
| C++ `OrderedCommands.accept()` 可接受绕过解析器构造的非法 Frame | 先调用 `valid()`；拒绝时不消耗序号 | 非法 payload 拒绝后相同序号合法帧可接受 |
| 原整数溢出测试同时带错 CRC，未真正到达整数范围检查 | 测试构造正确 CRC，增加 uint32 最大值往返 | C++ 与 Python 各自范围测试 |

## 验证结果

执行 `python3 -B tools/rehearse.py`，退出码 0。审查时的脚本编译 `tests/wire_test.cpp`，使用 `clang++ -std=c++11 -Wall -Wextra -Werror`；Python unittest 共 **8 个测试通过**。测试包括 C++/Python 格式一致性、分块/溢出恢复、范围/非法帧、截断结束、数据去重与来源标记、冲突保护、隐私/schema 拒绝，以及真实 CLI 入口的合成输入到 SQLite/CSV 路径。

CLI 测试注入有效帧、重复帧、同序号冲突、含 transcript 的未允许 payload、末尾截断帧，确认统计分别为 accepted=1、duplicates=1、sequence_conflicts=1、schema_errors=1、frame_errors=1，导出中没有未允许文本。

审查时 `rehearse.py` 没有编译运行 `tests/test_audio_features.cpp`。已通知主任务统一加入；本文件中的 8 测试结论不包含音频特征测试，不应扩展解释为完整固件验证。

## 仍需清楚保留的边界

- CRC32 检测偶发传输损坏，不提供身份认证、保密或防恶意伪造；序号与手动 session 绑定也不是认证握手。
- `OrderedCommands` 仅防止已绑定 session 下的重复/旧序号再次被接受；它不是完整 ACK/重试、重连、超时、动作白名单或物理限位实现。语义上要求调用方提供有序命令流并在序号耗尽前更换会话。
- `source` 与 `provenance` 由操作人填写，数据库分开存储它们不代表工具能自动证明数据来自实物。不能把模拟输入标记 real 后视为实测。
- 数据库去重键假定一个 source 内，session/seq 为整个消息流唯一（不能每种 kind 各自从相同序号起步）。每次重启必须产生新 session，避免旧会话碰撞；板端生成与握手尚未实现。
- 目前 SOUND 只接收 uptime_ms/dbfs/valid，LUX 只接收 uptime_ms/lux/valid。它尚无活动占比、质量原因、采样窗口、boot_id 的额外字符串、同步误差等完整研究元数据。后续扩展要版本化协议与 schema，不可悄悄修改字段含义。
- STATUS 枚举没有独立 thinking；实际厂家状态是否存在、如何推导须明确后再扩展，不能把 waiting/listening 冒充已获得模型内部思考状态。
- `received_utc` 和 `received_monotonic_ns` 是网关接收时刻，不能直接当板端采样时刻或用跨设备时间相减报告单向延迟。
- 采集器不发送命令，也没有云连接；但这不能证明厂家语音固件不上传音频。厂家联网行为须另查。
- 主机测试没有验证 POSIX 串口驱动的 DTR/RTS 电气行为。程序未主动设置它们，打开端口时驱动仍可能改变线路；未据此承诺绝不复位板子。

以上边界不影响本次工具作为 host-only 准备包交付，但必须在最终完成说明里保留。
