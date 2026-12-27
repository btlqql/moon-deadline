# 评审意见整改核对

## 十二月验收工具链与交付

当前验收版本 0.5.1 使用 compiler 和 Core `1.0.0-rc3+59b6157b9`。验收者可运行 `moon run cmd/selector --target js` 检查两次交付，再按 [验证记录](VALIDATION.md) 核对六个正例、三个保护用例以及随包许可。下文按反馈发生时的版本保留原问题与整改过程。

## 十二月初审反馈与 0.4.3 分发修订

反馈指出，v0.4.2 的独立固件 ZIP 随 ELF 分发了 MoonBit 官方 SDK 头文件展开的引用计数代码，包内缺上游 Apache-2.0 许可副本。独立 ZIP 现随包交付 MoonBit 原生 SDK 的 Apache-2.0 许可全文及 MoonBit Core 的许可全文和归属声明。源码根许可证与上游原文各有独立路径。CI 验收包含 ZIP 内容、许可原文、链接映射和八份 ELF 的运行证据。 [许可来源和包内路径](../THIRD_PARTY.md) · [核验脚本](../scripts/verify_firmware.py) · [固件下载](https://github.com/btlqql/moon-deadline/releases/download/v0.4.3/cortex-m3-firmware-and-uart.zip)

## 2026-12-04 终审反馈与 0.4.1 修复

反馈指出申报固件在指定 MoonBit 1.0.0-rc1 下无法链接，不能运行从复位到任务执行的核心流程。0.4.1 已在精确的 compiler/core `1.0.0-rc1+3c0520448` 下复现并修复两层故障：失效的 monolithic `core.core` 输入，以及 RC1 新调用而旧适配器缺失的 `moonbit_runtime_init`。

修复后的实际 QEMU 执行覆盖复位、MoonBit 初始化、资源就绪、SVC 首任务选择和真实任务入口，5 个正例均 `RTOS_PASS`；栈损坏、启动后分配、重复初始化 3 个负例按 `PANIC 72/81/88` 拒绝。具体命令、源文件散列、工具版本与原始失败/成功日志见 [本轮验证](VALIDATION.md)。这是目标架构 QEMU 结果，没有实体板记录。

0.4.1 的 CI 同时固定 compiler 与 core 精确 RC1，检查四个宿主后端及全部 8 个 QEMU 用例，失败会阻止作业通过；具体公共结果以对应 Actions 运行记录为准。

## 历史初审整改与现有功能

依据用户提供的《MoonDeadline》初审回执：旧作品聚焦受限模型的离线分析、范围及生态增量不足、未完成基本 MVP；建议面向明确硬件平台实现 RTOS 核心/运行时，覆盖任务调度、上下文切换、时钟、同步通信与实际执行。

| 审核关注点 | 本次已交付 | 可核查证据 |
|---|---|---|
| 从离线分析转向执行系统 | 独立 PSP 任务栈、Cortex-M3 ARM ELF 从复位启动 | `ports/cortex-m3/`、`firmware/`、UART 启动与退出记录 |
| 任务调度 | 优先级抢占、同级轮转、阻塞/唤醒/退出、idle | `rtos/kernel.mbt`，QEMU 场景 1 |
| 上下文切换 | SVC 启动、PendSV 保存/恢复 R4–R11 与 PSP | `context.S`、寄存器 canary、150,012 次身份切换 |
| 时钟 | SysTick 驱动、延时、超时、32 位 tick 回绕语义 | 场景 1/4，回绕单元测试 |
| 同步 | 有界信号量、非递归锁、传递式优先级继承、循环等待拒绝 | 场景 2，继承链/超时/退出测试 |
| 通信与实用场景 | ISR 通知、两个队列、采集处理消费 20 条消息、背压与超时清理 | 场景 3/4，4096 次 FIFO 参考核对 |
| 可验证 MVP | 指定 RC1 下 5 正例、3 故障注入、UART/ELF/源码哈希/版本证据 | `scripts/rtos.py`、`docs/VALIDATION.md`、CI |
| MoonBit 为主 | 调度和同步通信语义、实际任务体均为 MoonBit | 公开源文件；C/汇编限定硬件胶水与验证仪器 |
| 重复性 | 核对一多 OS 等职责与技术路径；保留同一仓库 | `docs/ECOSYSTEM.md`，不声称生态唯一 |
| 开源与发布 | Apache-2.0，GitHub 完整端口与独立固件 ZIP，MoonCakes 核心包 | `THIRD_PARTY.md`，公开链接与发布核验 |
| 提交次数 | 保留旧 12 条及本轮实质提交，无空提交/改时间 | [公开历史](https://github.com/btlqql/moon-deadline/commits/main/) |

平台验证为 QEMU MPS2 AN385，未使用实体开发板。回执的“实际运行”以目标架构 ELF 裸机执行提供证据；如果评委要求实体板，这部分条件当前未满足。没有把 QEMU 结果写成板测、工业实用部署或硬实时保证。

2026-11-06 的规则核对记录引用 [官方十一月页面源码](https://github.com/moonbitlang/Hackathon2026/blob/main/src/App.tsx)：MoonBit 为主、公开可追溯提交、可运行示例与必要测试、本期实质增量、开源合规和 AI 可解释；重复、拆分及简单修改不计入。该历史回执列出的修改时间为 2026-11-30。用户补充的至少 10 次提交无另列起止时间，按仓库真实历史核对。

本文件是交付证据对照，不代表主办方已批准。报名表的重新提交和群昵称事项不通过代码发布自动完成。
