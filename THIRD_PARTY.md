# 来源、许可与 AI 辅助说明

本项目源码采用 Apache-2.0。MoonBit 调度、等待、优先级继承、信号量、队列、测试，以及 C/Thumb 平台胶水均为本仓库 AI 辅助编写；参赛者负责理解、演示与维护。没有把其他参赛仓库代码或 FreeRTOS 调度实现移植后冒称原创。

| 依赖/参考 | 使用方式与归属 |
|---|---|
| MoonBit 官方原生 SDK 头文件与 core | 使用 `1.0.0-rc3+59b6157b9` 的 ABI 头文件和 core，固定来源及随包原文见下文 |
| [MoonBit FFI](https://docs.moonbitlang.com/en/latest/language/ffi.html) | 原生代码生成、导出及 C 接口定义参考 |
| [Arm Cortex-M3 文档](https://developer.arm.com/documentation/dui0552/latest/) | 异常帧、PSP、PRIMASK、SysTick/PendSV 等硬件机制参考；未复制 CMSIS/厂商驱动源码 |
| [QEMU](https://www.qemu.org/docs/master/system/arm/mps2.html) | 独立测试程序，不嵌入库；适用上游 QEMU GPL 等许可，项目 Apache 许可不覆盖 QEMU |
| [xPack GNU ARM GCC](https://github.com/xpack-dev-tools/arm-none-eabi-gcc-xpack) / [xPack QEMU](https://github.com/xpack-dev-tools/qemu-arm-xpack) | Windows 构建/测试工具，独立安装；下载校验记录保存在本地工具清单，不上传工具二进制 |
| GNU libgcc | 作为链接输入。发布脚本检查每份链接映射，活动区出现 `libgcc.a` 成员即停止打包。仅出现 `LOAD` 和已丢弃输入段的记录通过此检查 |
| RTA / Audsley | 保留分析器依据经典公开算法独立编写；RTA 参考 Joseph/Pandya 1986，DOI:10.1093/comjnl/29.5.390 |

`ports/cortex-m3/runtime.c` 为本项目的常驻对象实现受限 ABI 适配。该适配调用官方头文件 `moonbit_runtime.h` 中的 `Moonbit_init_dynamic_rc`，在 `moonbit_malloc` 与 `moonbit_malloc_array` 中展开引用计数编码并编入 ELF。编译还会用到其他官方 ABI 头，并由编译器将 core 的 `abort`、`builtin`、`prelude` 作为代码生成输入。生成代码的行数不计入原创贡献。 [本项目适配器](ports/cortex-m3/runtime.c) · [上游宏定义](https://github.com/moonbitlang/moonbit-native-runtime/blob/4d24a89c0ac7c0510582a3ff2904792e90fb57c1/include/moonbit_runtime.h)

## Cortex-M3 固件 ZIP 中的许可与归属

| 包内路径 | 内容与固定来源 |
| --- | --- |
| `LICENSE`、`NOTICE` | 项目 Apache-2.0 正文和固件的来源归属说明 |
| `licenses/moonbit-native-runtime/LICENSE` | MoonBit 原生 SDK 头文件的上游 Apache-2.0 全文。上游的开源仓库提供许可原文。实际构建采用 RC3 SDK 内的四个头文件，`moonbit_runtime.h` 有别于公开运行时仓库的 RC2 快照，保留原有 Apache-2.0 声明。各文件 SHA-256 随固件清单交付。 [上游 LICENSE](https://github.com/moonbitlang/moonbit-native-runtime/blob/4d24a89c0ac7c0510582a3ff2904792e90fb57c1/LICENSE) |
| `licenses/moonbit-core/LICENSE`、`licenses/moonbit-core/NOTICE` | MoonBit Core 的 Apache-2.0 全文和上游归属文件，来自 RC3 的 `d104911bea55fa9aa6b76ccc9fecb2348ea79eeb` 并与 SDK 所附原文一致。 [上游 LICENSE](https://github.com/moonbitlang/core/blob/d104911bea55fa9aa6b76ccc9fecb2348ea79eeb/LICENSE) · [上游 NOTICE](https://github.com/moonbitlang/core/blob/d104911bea55fa9aa6b76ccc9fecb2348ea79eeb/NOTICE) |

三份上游文本的 SHA-256 固定在核验脚本中。自 0.4.3 起，每例 `result.json` 记录 `moonbit.h`、`moonbit-fundamental.h`、`moonbit_runtime.h`、`moonbit_simd.h`、core 输入和链接映射的 SHA-256。0.5.1 固件 ZIP 附带九份 ELF、构建日志、链接映射、UART 记录和结果 JSON。MoonBit 编译器、GNU ARM GCC、QEMU 为独立安装的工具。 [许可检查与打包](scripts/verify_firmware.py) · [Apache-2.0 §4](https://www.apache.org/licenses/LICENSE-2.0#redistribution)
