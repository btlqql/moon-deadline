# 运行验证记录

## 0.5.1 · RC3 复测

在 compiler 和 Core `1.0.0-rc3+59b6157b9` 上，`moon check --target all --deny-warn` 通过。JS、Wasm、Wasm GC 分别在调试和发布模式通过 20 条测试。独立分析核对 48 个模型，`python -B scripts/test_rtos_runner.py` 通过 17 条验收脚本测试。

RC3 不接受旧的 `-std-path`。构建改为显式导入 `builtin.mi` 和 `prelude.mi`，以 `foreign_library` 编译桥接代码，再链接三个 Core 包、调度内核和任务。每例记录两份接口摘要。启动前比较安装目录与分发目录中的 Core 许可及归属副本。

在 [九例固件包](https://github.com/btlqql/moon-deadline/releases/download/v0.5.1/cortex-m3-firmware-and-uart.zip) 中，六个正例都从复位执行到任务完成。场景 6 依次报告控制消息 201、采样值 101、等待超时和迟到的样本 102。场景 5 在 150,010 tick 完成 150,012 次切换。三个保护用例分别以 72、81 和 88 终止。以下 RC1 结果用于历史对照。

## 0.5.0 多队列接收

同版源码执行 `moon test --target js --deny-warn` 可运行 20 条测试。新增 4 条覆盖非法掩码的原子拒绝、满队列发送恢复、优先级继承、回绕超时和槽复用。其中一条对两个等待任务各 15 种有效掩码、两次有序投递各 4 个队列逐项穷举，共 3,600 组。参考模型使用独立的消息列表，与内核比较交付对象、队列号、数据、剩余缓冲数量和顺序。 [测试代码](../rtos/select_wbtest.mbt)

指定 RC1 的 Cortex-M3 固件覆盖 6 个正例与 3 个注入故障。第 6 个正例运行 100 tick，完成 14 次任务身份切换和 26 条任务断言，记录 6 次交付与 1 次超时。新增来源数组后，6 个正例启动分配均为 20 次，共 1,560 字节。终止前检查运行期分配次数。 [发行证据](https://github.com/btlqql/moon-deadline/releases/tag/v0.5.0) · [交付时序](RTOS.md)

已合并的 MoonBit async 调度修复记录了宿主测试器额外驱动调度的情形。这里也在实际运行环境检查任务唤醒。UART 需依次给出 tick、真实来源与数据，并且阻塞发送者必须回到自己的任务栈继续执行。 [MoonBit async #500](https://github.com/moonbitlang/async/pull/500)

## 首次 RC1 修复记录

本轮整改于 2026-12-07 开始，最终代码复验于北京时间 2026-12-08 完成；每例真实 UTC 时间见结果 JSON。平台为 Windows 上的 QEMU MPS2 AN385 / Cortex-M3。原始 UART、完整构建命令、工具版本、源码与 ELF SHA256 位于 [evidence/rtos-20261207/summary.json](evidence/rtos-20261207/summary.json) 及同目录。目录沿用本轮开始日期；原始日志由实际执行收集。

验证代码基线为 `46ac0cfffdf4bc27de2a5236f6021a4551f0fbd5`，compiler 和 core 均为 `1.0.0-rc1+3c0520448`；版本检查不接受旧版工具链。

## 失败复现与修复

从提交基线 `8fbcd58d2e0612ab23407e36b65cba91e670832e` 独立导出源文件，执行原脚本，首先复现 RC1 已不存在的 `bundle/core.core` 输入错误。仅把 core 输入改为 RC1 的 `abort/builtin/prelude` 三包后，ARM 链接器报 `undefined reference to moonbit_runtime_init`，未生成可执行固件。两步的完整命令、退出码、源文件散列及原始输出见 [baseline-baseline.json](evidence/rtos-20261207/baseline-baseline.json)、[旧布局失败](evidence/rtos-20261207/baseline-build-failure.log) 和 [ARM 链接失败](evidence/rtos-20261207/baseline-arm-link-failure.log)。

0.4.1 提供一次性的裸机 `moonbit_runtime_init(int,char**)`，适配分包 core 输入，随后重新生成 C、交叉链接 ELF 并启动 QEMU。不是把构建成功作为执行成功；所有正负例均检查从复位到实际任务入口的 UART 序列及任务身份。

## 裸机执行

| 场景 | ticks | 任务身份切换 | 任务断言 | 结果 |
|---|---:|---:|---:|---|
| 抢占/轮转/寄存器 | 100 | 46 | 8 | RTOS_PASS，退出 0 |
| 优先级继承 | 100 | 10 | 8 | RTOS_PASS，退出 0 |
| 三任务两队列流水线 | 100 | 84 | 140 | RTOS_PASS，退出 0 |
| 超时与 ISR 通知 | 100 | 11 | 9 | RTOS_PASS，退出 0 |
| 压力/寄存器 | 150010 | 150012 | 3 | RTOS_PASS，退出 0 |
| 注入栈损坏 | — | — | — | PANIC 72，非零退出，预期拒绝 |
| 注入启动后分配 | — | — | — | PANIC 81，非零退出，预期拒绝 |
| 注入重复运行时初始化 | — | — | — | PANIC 88，非零退出，预期拒绝 |

“任务断言”不含每次切换的栈范围/哨兵检查和结束时的场景、分配次数断言。五个正例均为 19 次启动分配、1,488 字节 arena 使用，启动后分配次数不变。这个数不含预留堆、固定任务栈、trace、C 数据和主栈。

压力场景保留 4,096 条内部 trace，导出前 256 条；丢弃 295,933 条明确记录。150,012 是内核累计任务身份切换数，另有寄存器 canary 和完成标志核对，不声称导出了每次切换。150,010 ticks 对应配置的虚拟时钟推进，不能换成实体板性能或实际墙钟持续时间。

本地工具为 MoonBit compiler `v1.0.0-rc1+3c0520448`、同版 core、xPack ARM GCC 15.2.1、xPack QEMU 9.2.4。三个负例均在真实进入任务后注入故障；重复初始化返回 `PANIC 88`，没有清空在用的内存状态。

另将必需源码复制到不含 `.git` 的独立目录，实际重新编译并执行 QEMU 场景 1，退出 0 且 `RTOS_PASS`；结果记录 `source_head: null` 并保留源码散列。见 [源码包结果](evidence/rtos-20261207/source-archive-result.json)、[UART](evidence/rtos-20261207/source-archive-uart.log) 和 [构建命令](evidence/rtos-20261207/source-archive-build.log)。

## 宿主与公共验证

本轮指定 RC1 下，本地 JS、Wasm、Wasm-GC 分别完成 check/build 并实际通过 16 条测试；native 完成静态检查。48 组分析器独立参考模型通过。完整输出见 [host-validation.log](evidence/rtos-20261207/host-validation.log)。本地未执行宿主 native 测试。

当前 CI 已改为同时固定 compiler/core `1.0.0-rc1+3c0520448`，包含四个宿主后端、5 个 QEMU 正例和 3 个负例，并上传 ELF、映射、构建命令和 UART。该配置的公共执行结果以对应 GitHub Actions 运行记录为准。

## 历史验证

保留 2026-11-06 的 [原始证据](evidence/rtos-20261106/summary.json)。当时使用 `0.10.15+943464bfa`；[公共验证 42244932557](https://github.com/btlqql/moon-deadline/actions/runs/42244932557) 对 `cab0269664190c9064eb93402f73b82550295531` 已成功，四后端各 16 条测试、48 组参考模型、5 组 QEMU 正例和 2 组负例。该历史成功只对应旧版 ABI，不能替代本轮指定 RC1 的复验。

## 验证覆盖与限制

RTOS 单元测试覆盖：同级轮转、优先级唤醒、满队列阻塞发送恰好一次、超时清理、传递继承链、锁等待环拒绝、32 位时钟回绕、同 tick 令牌守恒、任务退出清理/锁移交/槽复用、所有固定容量边界、4,096 次混合 FIFO 操作与独立参考状态一致。

QEMU 执行覆盖了 Cortex-M3 上下文、异常和内核路径，不覆盖实体板时钟误差、DMA、外部中断嵌套、FPU、多核、MPU 隔离、硬实时 WCET 或生产可靠性认证。
