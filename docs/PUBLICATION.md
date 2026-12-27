# 公开发布核验

## 0.5.1 目标平台复验

[GitHub 发行版](https://github.com/btlqql/moon-deadline/releases/tag/v0.5.1) · [MoonCakes](https://mooncakes.io/docs/btlqql/moon_deadline@0.5.1) · [RC3 复现说明](VALIDATION.md)

独立固件 ZIP 随包提供 RC3 新版 Core NOTICE。验证器根据已发表的四个 RC1 提交精确识别历史工具链，按旧散列复核历史归属文件。0.5.0 仍要求九个场景。当前构建以及缺少 Git 元数据的源码包使用 RC3，须验证两个接口输入和新归属文件。

## 0.5.0 多队列接收

兼容单队列调用，新接口为 `receive_any` 和 `received_from`。同版 CI 运行四个宿主后端和九个 Cortex-M3 场景，ZIP 由许可检查和运行验收脚本生成。核验旧版 ZIP 时，脚本通过三个已发布 RC1 提交识别旧格式。 [固件附件](https://github.com/btlqql/moon-deadline/releases/tag/v0.5.0) · [MoonCakes](https://mooncakes.io/docs/btlqql/moon_deadline@0.5.0)

## 0.4.3 固件分发修订

固件 ZIP 随包提供本项目许可、MoonBit 原生 SDK 的许可全文、MoonBit Core 的许可全文与归属声明。核验脚本固定上游原文 SHA-256，核对实际出包文件和八份链接映射，并在校验通过后生成附件。 [许可证来源](../THIRD_PARTY.md) · [发行与核验记录](https://github.com/btlqql/moon-deadline/releases/tag/v0.4.3) · [固件 ZIP](https://github.com/btlqql/moon-deadline/releases/download/v0.4.3/cortex-m3-firmware-and-uart.zip) · [MoonCakes 0.4.3](https://mooncakes.io/docs/btlqql/moon_deadline@0.4.3)

0.4.2 原始发行的独立 ZIP 缺少上述上游文本。0.4.2 及同一 RC1 工具链的 0.4.1 固件 ZIP 以相同文件名补入许可副本。原发布的 ELF、UART、构建日志、链接映射和结果 JSON 的内容一致。历史 Actions 记录用于回溯测试，固件请从对应发行页获取带许可版本。 [0.4.2 固件下载](https://github.com/btlqql/moon-deadline/releases/download/v0.4.2/cortex-m3-firmware-and-uart.zip) · [0.4.1 固件下载](https://github.com/btlqql/moon-deadline/releases/download/v0.4.1/cortex-m3-ci-47863527661.zip)

## 指定 MoonBit RC1 的 0.4.1

固定提交 `e5d325f85870a71ce8d0a49efd2f5352e1fc1015` 使用 compiler 与 core `1.0.0-rc1+3c0520448`。Ubuntu CI 运行四个宿主后端与 Cortex-M3 固件作业。八份固件记录各自包含启动顺序、退出状态、构建命令及 ELF 散列。 [版本与附件](https://github.com/btlqql/moon-deadline/releases/tag/v0.4.1) · [对应 CI](https://github.com/btlqql/moon-deadline/actions/runs/47863527661)

独立 MoonBit 工程安装注册表包并通过 JS、Wasm、Wasm GC 的 RTOS 接口核对。另从注册表源码包构建 Cortex-M3 首个场景，QEMU 完成启动和任务执行并退出 0。 [MoonCakes 0.4.1](https://mooncakes.io/docs/btlqql/moon_deadline@0.4.1) · [下载包运行记录](https://github.com/btlqql/moon-deadline/releases/download/v0.4.1/moon-deadline-registry-qemu.json)

## 0.4.0 历史记录

日期：2026-11-06。仓库沿用 [btlqql/moon-deadline](https://github.com/btlqql/moon-deadline)。

- 本次发布代码基线：`ba1bf28f054192be4a3b76cfc40d2ba86a186ed7`，公开 main 与本地 Git 对象相同；该基线为 19 条真实提交，后续发布记录提交继续累计。
- [最终发布基线公共 CI](https://github.com/btlqql/moon-deadline/actions/runs/42245873910) 已完成且成功，包含四个宿主后端和 Cortex-M3/QEMU 正负例验证。
- [MoonCakes 0.4.0](https://mooncakes.io/docs/btlqql/moon_deadline@0.4.0) 已正式发布，注册表版本已核实，公开文档 HTTP 200。
- 独立目录从公开注册表安装精确版本 0.4.0，无本地路径依赖。两项公开 API 测试（消息唤醒/优先级选择、锁继承/超时撤销）在 JS、Wasm、Wasm-GC 各通过，合计 6 次执行。
- 下载包中的 `moon.mod` 与三份 RTOS 核心源码，经换行归一化后与本次 GitHub 发布基线逐字节相同。
- [完整版 MD 申报书](proposal.md) 和 [一页说明](proposal-summary.md) 已随公开仓库交付；只陈述已实现与验证的范围。

本记录是发布后的新增文档，不修改已发布包的算法实现。MoonCakes 提供语义核心；完整固件与硬件端口从 GitHub 获取。

历次裸机执行验证来自 QEMU Cortex-M3。2026-11-30 为十一月回执所列时间。十二月报名资格审核与修改方式见当期公开说明。 [十二月报名说明](https://github.com/moonbitlang/Hackathon2026/blob/73bfd75283df47b7233411d6a6c00129f18573ee/src/App.tsx#L95-L99)
