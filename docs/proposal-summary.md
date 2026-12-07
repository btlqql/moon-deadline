# MoonDeadline RTOS 一页项目说明

**0.4.2 · 指定 MoonBit RC1 的 Cortex-M3 启动验收**

参赛账号为 `btlqql`。MoonDeadline 用 MoonBit 实现固定资源的抢占调度、优先级继承、信号量和有界消息队列，面向嵌入式教学和裸机端口验证。Cortex-M3 端口通过 PSP 独立栈、SysTick、SVC 与 PendSV 执行实际 MoonBit 任务。 [项目仓库](https://github.com/btlqql/moon-deadline)

### 本轮修订与已有能力

2026-12-04 终审指出指定 MoonBit 1.0.0-rc1 上固件无法链接，复位到任务流程无法运行。本轮在 RC1 重现旧单体 `core.core` 输入缺失，并在适配分包布局后重现 ARM 链接器缺少 `moonbit_runtime_init`。修订为匹配 RC1 的 core 输入、一次性运行时初始化、初始化状态及分配边界检查，并记录复位、全局初始化、任务创建、首任务和任务进入的顺序证据。调度和同步通信属于 0.4.0 已有能力。 [构建脚本](https://github.com/btlqql/moon-deadline/blob/v0.4.2/scripts/rtos.py) · [受限运行时](https://github.com/btlqql/moon-deadline/blob/v0.4.2/ports/cortex-m3/runtime.c)

### 已执行结果

compiler 与 core 均使用 `1.0.0-rc1+3c0520448`。QEMU MPS2 AN385 五组正例均从复位进入任务后完成，覆盖抢占轮转、锁继承、20 条消息流水线、超时与 ISR 竞争，以及 150,010 tick 和 150,012 次任务身份切换的压力场景。三组实际故障注入分别触发栈损坏 `PANIC 72`、运行期分配 `PANIC 81`、重复初始化 `PANIC 88`，均按预期拒绝。每例保留构建命令、UART、源码与 ELF 哈希。 [本轮验证](https://github.com/btlqql/moon-deadline/blob/v0.4.2/docs/VALIDATION.md)

### 复现与范围

下载发布附件后，可用 Python 3.11+ 离线核对八份 ELF 和 UART。加 `--replay-elf` 直接使用 QEMU 重放。已有指定 RC1、GNU ARM GCC 和 QEMU 的环境可执行第二条命令，从源码重编并运行全部验收场景。 [发布附件](https://github.com/btlqql/moon-deadline/releases/tag/v0.4.2)

```sh
python -B scripts/verify_firmware.py --artifact cortex-m3-firmware-and-uart.zip
python -B scripts/verify_firmware.py
```

固定容量为 16 个任务槽、32 级优先级、8 信号量、8 互斥锁和 4 队列。验证平台为 QEMU Cortex-M3，资源在启动创建。实体硬件、驱动、中断延迟和 WCET 属于当前验证范围之外。项目沿用同一仓库历史，代码采用 Apache-2.0，源码中记录官方 ABI、ARM 工具链、libgcc、QEMU 及 AI 辅助开发的来源。 [完整端口范围](https://github.com/btlqql/moon-deadline/blob/v0.4.2/docs/RTOS.md) · [许可与来源](https://github.com/btlqql/moon-deadline/blob/v0.4.2/THIRD_PARTY.md)

0.4.2 对 UART 验收增加首任务、场景与结束状态的一致性检查。旧故障复现使用包含 0.4.0 历史的 Git 克隆。 [MoonCakes](https://mooncakes.io/docs/btlqql/moon_deadline@0.4.2)
