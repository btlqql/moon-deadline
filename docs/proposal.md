# MoonDeadline RTOS 完整项目申报书

**0.5.1 · 多队列原子接收与 Cortex-M3 裸机验收**

| 项目 | 内容 |
| --- | --- |
| 参赛账号 | `btlqql` |
| 项目仓库 | [btlqql/moon-deadline](https://github.com/btlqql/moon-deadline) |
| 申报修订版 | `0.5.1`，RC3 显式接口编译、多队列接收与目标架构验证 |
| 十一月终审基线 | `0.4.0`，代码基线 `8fbcd58` |
| 十二月初审核查版本 | `0.4.2`，代码基线 `bc01c2c387fa82c8521272f55e2d34e28088e975` |
| 首次 RC1 整改的代码基线 | `46ac0cfffdf4bc27de2a5236f6021a4551f0fbd5`，本版在此基础上加强验收和发布产物复查 |
| 目标工具链 | MoonBit compiler 与 core 均为 `1.0.0-rc3+59b6157b9` |
| 执行平台 | QEMU `mps2-an385` 模拟的单核 Cortex-M3 |
| 交付内容 | MoonBit RTOS 核心、任务固件、C/Thumb 端口、构建脚本与可核查运行证据 |
| 开源许可 | Apache-2.0 |

## 一、项目用途与使用流程

MoonDeadline 面向嵌入式教学、MoonBit 裸机端口验证和有界任务原型。开发者需要同时验证周期中断、任务抢占、上下文恢复、资源同步和消息传递。例如，采集任务等待定时通知，将采集值通过队列交给处理任务，再由消费任务核对顺序。任务的等待会改变就绪集合，持锁任务需要按锁等待者的优先级运行，这些语义由 MoonBit 核心提供。 [RTOS 核心](https://github.com/btlqql/moon-deadline/tree/v0.5.1/rtos) · [MoonBit 任务体](https://github.com/btlqql/moon-deadline/blob/v0.5.1/firmware/application.mbt)

项目提供从 MoonBit 源码生成 C、交叉链接 ARM ELF、由 QEMU 复位入口执行、输出 UART 断言及收集产物哈希的完整流程。参赛者和复核者可以运行同一组命令，追踪从运行时初始化到首个任务、抢占轮转、同步通信和结束检查的每个阶段。核心包还可在宿主后端单独调用，用于检查状态转移。 [构建执行脚本](https://github.com/btlqql/moon-deadline/blob/v0.5.1/scripts/rtos.py) · [端口接口说明](https://github.com/btlqql/moon-deadline/blob/v0.5.1/docs/RTOS.md)

### 0.5.1 验收版本

在仓库根目录执行 `moon run cmd/selector --target js`，可以观察控制消息先唤醒任务，随后读出缓存样本。两次读取均检查来源与剩余队列长度。 [可运行示例](https://github.com/btlqql/moon-deadline/blob/v0.5.1/cmd/selector/main.mbt)

RC3 的编译命令不再接受 `-std-path` 参数。固件构建显式传入 builtin 和 prelude 接口，记录其哈希。构建前逐字核对匹配的 Core LICENSE 和更新的 NOTICE，独立固件 ZIP 提供对应副本。历史 RC1 附件继续使用各自的原始提交与归属文件进行核验。

### 0.5.0 新增工作

采样任务和控制中断各自投递消息时，逐个轮询会占用处理时间，只阻塞在一个队列上又可能延误另一个来源。新增的 `receive_any` 接受四位选择掩码，让任务只登记一次等待。唤醒路径同时交付来源编号和消息，未获选的消息仍可由后续操作读取。多个队列预先有数据时按队列号选择，持续积压场景不保证跨队列公平。

本轮将同一套行为分别放入独立的列表模型和模拟器实际任务中检验。宿主测试穷举两个接收者的掩码与两次有序投递，覆盖 3,600 组组合。固件场景 6 在 tick 2 接收两个来源，在 tick 4 区分超时和迟到消息，在 tick 7 验证队列腾位后阻塞发送者恢复。新增来源表使启动 arena 使用量增加 72 字节。 [MoonBit 接口](https://github.com/btlqql/moon-deadline/blob/v0.5.1/rtos/queue.mbt) · [参考模型](https://github.com/btlqql/moon-deadline/blob/v0.5.1/rtos/select_wbtest.mbt) · [固件验收包](https://github.com/btlqql/moon-deadline/releases/download/v0.5.1/cortex-m3-firmware-and-uart.zip)

## 二、两次评审意见与对应修订

### 十二月初审的独立固件许可补件

初审指出，v0.4.2 的独立固件 ZIP 未随附 MoonBit 上游 Apache-2.0 许可全文。裸机适配器在对象和数组分配时调用官方头文件 `moonbit_runtime.h` 定义的 `Moonbit_init_dynamic_rc`，展开的引用计数代码随 ELF 分发。源码根目录的项目许可和固件接收者随包收到的上游许可副本是两个核查项。 [上游许可第 4 条](https://www.apache.org/licenses/LICENSE-2.0#redistribution) · [受限运行时](https://github.com/btlqql/moon-deadline/blob/v0.5.1/ports/cortex-m3/runtime.c)

0.4.3 开始，固件 ZIP 包内提供项目 `LICENSE` 和 `NOTICE`、MoonBit 原生 SDK 的 Apache-2.0 许可全文，以及 MoonBit Core 的许可全文和上游 `NOTICE`。打包脚本核对上游原文散列，检查各场景链接映射及 ELF 执行证据，通过后 CI 才上传附件。0.4.2 的发布附件也以原文件名补齐许可文件，可在新版核验工具中按原提交核对。 [固件直链](https://github.com/btlqql/moon-deadline/releases/download/v0.5.1/cortex-m3-firmware-and-uart.zip) · [来源和包内路径](https://github.com/btlqql/moon-deadline/blob/v0.5.1/THIRD_PARTY.md) · [旧版更正包](https://github.com/btlqql/moon-deadline/releases/download/v0.4.2/cortex-m3-firmware-and-uart.zip)

### 十一月终审的指定 RC1 启动修复

2026-12-04 的终审意见指出“申报的 Cortex-M3 固件在指定的 MoonBit 1.0.0-rc1 上无法链接，目标设备不能运行从复位到任务执行的核心流程。”

0.4.0 已交付调度、同步、队列和 Cortex-M3 端口，其历史验证使用 `0.10.15+943464bfa`。首次整改在评审指定的 RC1 上从构建链重新核查，识别出 core 输入布局及运行时初始化 ABI 两个依赖点。现有 RTOS 算法属于沿用的基线，本轮工作围绕 RC1 的链接、初始化顺序和复位到任务的可核查执行。 [0.4.0 历史说明](https://github.com/btlqql/moon-deadline/tree/8fbcd58) · [当前修订源码](https://github.com/btlqql/moon-deadline)

| 核查步骤 | 观察及修订 |
| --- | --- |
| 原脚本配 RC1 | 旧链接输入引用单体 `core.core`，RC1 的分包 bundle 无此文件，构建在生成目标 C 前中止 |
| 适配 core 输入后 | ARM 链接器进一步报告缺少 `moonbit_runtime_init`，表明新的全局初始化入口需要端口 ABI 支持 |
| 调整链接输入 | 使用匹配 RC1 的 `abort/abort.core`、`builtin/builtin.core`、`prelude/prelude.core` 与接口文件 |
| 适配初始化 | 有界运行时提供一次性 `moonbit_runtime_init`，在启动分配与资源建立前进入已初始化状态 |
| 加强核查 | 固定编译器与 core 版本，记录完整构建命令、源文件和 ABI 头哈希，并检查复位到任务的 UART 标记顺序 |

故障复现脚本从提交 `8fbcd58` 导出独立快照，先记录原脚本失败，再仅调整 core 输入复现 ARM 初始化符号失败。相应命令和日志保存在本轮证据目录，可沿相同步骤核查两个故障点。 [故障复现脚本](https://github.com/btlqql/moon-deadline/blob/v0.5.1/scripts/reproduce_rc1_failure.py) · [原始失败记录](https://github.com/btlqql/moon-deadline/blob/v0.5.1/docs/evidence/rtos-20261207/baseline-baseline.json)

固件构建也可从发行源码归档运行。没有 Git 元数据时，构建记录保留源码和产物的哈希，提交字段为空。 [构建脚本](https://github.com/btlqql/moon-deadline/blob/v0.5.1/scripts/rtos.py)

启动分配器先检查初始化状态、请求尺寸与 arena 容量，再按 8 字节对齐。冻结后拒绝分配，一次性初始化也拒绝重复调用。引用计数路径使用 RC3 官方头文件中的边界和辅助操作。上述限制与本项目常驻对象模型对应。 [受限运行时](https://github.com/btlqql/moon-deadline/blob/v0.5.1/ports/cortex-m3/runtime.c)

## 三、执行架构与分层责任

| 层次 | 已实现职责 |
| --- | --- |
| MoonBit 核心 | 固定容量任务表、优先级选择、等待与唤醒、传递式优先级继承、信号量和整数队列 |
| MoonBit 应用 | 忙任务、高优先级延时任务、锁竞争任务，以及采集—处理—消费任务体 |
| Cortex-M3 端口 | 复位向量、数据与 BSS 初始化、SVC 启动、PSP 栈、PendSV 保存恢复、SysTick 和 UART |
| 受限 ABI 适配 | 启动 arena、常驻资源的数组及引用计数、初始化状态与冻结检查 |
| Python 验证 | 版本校验、编译与链接、QEMU 启动、正负例状态判定、日志和哈希证据 |

复位处理器初始化数据区后调用编译器生成的 `moonbit_init()`，进入 RC3 运行时初始化及 MoonBit 全局初始化。随后建立同步对象和任务栈，冻结分配器，配置 SysTick，再由 SVC 恢复首个任务。PendSV 保存 R4–R11 和 PSP，并调用 MoonBit 的调度选择结果恢复任务。异常入口、地址映射与寄存器访问由 C/Thumb 端口实现。 [复位与异常端口](https://github.com/btlqql/moon-deadline/tree/v0.5.1/ports/cortex-m3) · [MoonBit FFI 文档](https://docs.moonbitlang.com/en/latest/language/ffi.html)

新增 UART 阶段标记依次为 `MOONDEADLINE_BOOT`、`MOONBIT_INIT_OK`、`TASKS_READY`、`FIRST_TASK`、`TASK_ENTER`。运行脚本要求这些阶段按顺序出现。正常例还要求退出码 0、唯一的 `RTOS_PASS` 及正常结束状态，故障例要求指定 PANIC、非零退出和 guard 拒绝。编译结果、目标执行和故障拒绝各自保留状态。 [启动核查脚本](https://github.com/btlqql/moon-deadline/blob/v0.5.1/scripts/rtos.py)

0.4.2 将 UART 验收收紧为一段完整的启动序列。首任务的 ID 要与实际首条任务进入记录一致，并在端口容量内。重复启动、错误任务 ID、同时出现不同终止状态、场景号或 tick 不符，均被回归用例覆盖。工具链预检在触碰上次产物前完成，遇到错误版本可保留上一份有效结果。 [UART 与预检回归](https://github.com/btlqql/moon-deadline/blob/v0.5.1/scripts/test_rtos_runner.py)

## 四、沿用的 RTOS 核心能力

固定资源包括 16 个任务槽、32 级优先级、8 个信号量、8 个非递归互斥锁、4 个队列，每队列最多保存 16 个 32 位整数。优先级数字越小越高，同级就绪任务按就绪序号轮转。超时参数 `-1` 表示持续等待，`0` 表示轮询，正数为相对 tick。单次时间推进和最大等待为 1,000,000 tick。 [内核接口](https://github.com/btlqql/moon-deadline/blob/v0.5.1/rtos/pkg.generated.mbti)

**锁与等待。** 高优先级任务等待锁时，其有效优先级可沿持锁等待链传递。计算受固定任务容量约束，超时、解锁和退出后重算。非递归锁拒绝自身重复获取及锁等待环，持有者退出时进行锁移交。 [同步源码](https://github.com/btlqql/moon-deadline/blob/v0.5.1/rtos/sync.mbt)

**队列与中断通知。** 阻塞发送者保留一个待发值，接收腾出空间后补入一次。发送超时与任务退出会清理等待。示例 SysTick 按先推进时钟和超时、后投递事件的顺序处理，ISR 提供非阻塞通知。 [队列源码](https://github.com/btlqql/moon-deadline/blob/v0.5.1/rtos/queue.mbt)

**时间与内存。** tick 采用 32 位回绕语义和 Int64 算术。资源在启动阶段创建并保持常驻。每个任务槽预留 4 KiB 栈，16 槽合计 64 KiB，启动 arena 预留 64 KiB，验证 trace 另占 64 KiB。栈范围、底部哨兵与寄存器 canary 为执行检查提供证据。 [端口与内存口径](https://github.com/btlqql/moon-deadline/blob/v0.5.1/docs/RTOS.md)

## 五、RC3 验证与证据判读

本轮复跑使用 MoonBit compiler/core `1.0.0-rc3+59b6157b9`、xPack ARM GCC `15.2.1`、xPack QEMU `9.2.4`。六组正例和三组故障注入均实际由 QEMU 从 ELF 复位入口执行，九例的 `reset_to_task_verified` 均为 `true`。正例退出码均为 0，并输出唯一的 `RTOS_PASS`。 [本轮验证材料入口](https://github.com/btlqql/moon-deadline/blob/v0.5.1/docs/VALIDATION.md)

| RC3 目标架构场景 | tick | 任务身份切换 | 任务断言 | 结果 |
| --- | ---: | ---: | ---: | --- |
| 抢占、同级轮转与寄存器 | 100 | 46 | 8 | 通过 |
| 优先级反转与锁继承 | 100 | 10 | 8 | 通过 |
| 三任务、两队列、20 条消息 | 100 | 84 | 140 | 通过 |
| 超时与 ISR 通知竞争 | 100 | 11 | 9 | 通过 |
| 压力与寄存器 | 150,010 | 150,012 | 3 | 通过 |
| 多队列接收、超时与阻塞恢复 | 100 | 14 | 26 | 通过 |
| 注入栈损坏 | 进入任务后注入 | — | — | `PANIC 72`，退出码 1，预期拒绝 |
| 注入运行期分配 | 进入任务后注入 | — | — | `PANIC 81`，退出码 1，预期拒绝 |
| 注入重复初始化 | 进入任务后注入 | — | — | `PANIC 88`，退出码 1，预期拒绝 |

运行记录同时保存源文件 SHA-256、生成 C 的 SHA-256、ELF 的 SHA-256、实际 core 输入和官方 ABI 头的哈希，以及所执行 QEMU 命令。复核者能够把本次执行与具体源码、工具链和产物关联。原始 `build.log` 保存实际编译命令，`uart.log` 保存目标输出，`result.json` 保存状态和哈希。使用 `--build-only` 时结果为构建完成，启动与任务状态由实际运行后填写。 [九例固件与记录](https://github.com/btlqql/moon-deadline/releases/download/v0.5.1/cortex-m3-firmware-and-uart.zip)

六组正例均为 20 次启动分配、1,560 字节 arena 使用，结束时分配次数保持启动值。1,560 字节对应 arena 使用量，总 RAM 还包括栈、arena 预留、trace 和端口数据。压力场景保留 4,096 条内部轨迹，导出前 256 条，累计丢弃 295,933 条。150,012 次身份切换来自内核计数器。QEMU 加速的虚拟 tick 描述目标执行顺序，实体硬件的中断延迟和最坏执行时间需要相应硬件上的测量。 [固件与 UART](https://github.com/btlqql/moon-deadline/releases/tag/v0.5.1)

RC3 的本地 JS、Wasm 与 Wasm GC 各在调试和发布模式执行 20 条 MoonBit 测试，其检查和构建均通过。Native 完成静态检查。独立 Python 参考模型另外核对 48 组离线分析输入。RC1 修复增加的负例包含重复初始化，直接验证 RC1 适配中一次性初始化约束。 [独立参考脚本](https://github.com/btlqql/moon-deadline/blob/v0.5.1/scripts/verify.py)

## 六、生态对照、来源与贡献范围

MoonDeadline 的独立工作为 MoonBit 固定资源内核与 Cortex-M3 异常执行端口、受限运行时及可复算场景的组合。固定优先级调度、优先级继承、环形队列和 Cortex-M 异常切换采用成熟方法。RC1 修订增加了匹配工具链的输入校验、初始化适配和复位到任务的阶段证据。 [来源与 AI 辅助说明](https://github.com/btlqql/moon-deadline/blob/v0.5.1/THIRD_PARTY.md)

一多 OS 当前 README 描述 Native/Wasm 双模、WASI 与 WIT 组件接口，以及组件编排和统一硬件抽象层。MoonDeadline 本版明确交付 MPS2 AN385 的 ARM ELF、PSP 任务栈和 SysTick/PendSV 路径。公开对照用于说明输入和执行责任，重复性判断范围以可访问项目资料为限。 [一多 OS](https://github.com/liaoran123/yiduo) · [MoonBit OS 提案](https://github.com/moonbitlang/core/issues/3322)

项目源码采用 Apache-2.0。官方 ABI 头和 core 是生成固件的上游输入，许可副本随 ZIP 分发。GNU ARM GCC 和 QEMU 是独立安装的构建与测试工具。固件包所附链接映射显示 `libgcc.a` 被加载，活动区无其成员。QEMU 官方文档将 `mps2-an385` 定义为 Cortex-M3 的 AN385 模拟平台。 [项目许可证](https://github.com/btlqql/moon-deadline/blob/v0.5.1/LICENSE) · [QEMU 平台文档](https://www.qemu.org/docs/master/system/arm/mps2.html)

## 七、复现步骤与评委演示

下载 0.5.1 的 `cortex-m3-firmware-and-uart.zip`。解压后可以直接查阅两份上游许可和归属声明。在同版源码目录执行第一条命令，可一起核对许可原文、九份 ELF、链接映射与执行结果。需要直接复跑时，加 `--replay-elf` 让 QEMU 执行发布包内的 ELF。离线核对只需要 Python 3.11+。 [发布附件](https://github.com/btlqql/moon-deadline/releases/tag/v0.5.1)

```sh
python -B scripts/verify_firmware.py --artifact cortex-m3-firmware-and-uart.zip
python -B scripts/verify_firmware.py --artifact cortex-m3-firmware-and-uart.zip --replay-elf
```

准备 Python 3.11 或更新版本、指定 RC3 compiler 与匹配 core、GNU ARM GCC 和 QEMU system-arm。工具置于 PATH，或用 `ARM_GCC`、`QEMU_ARM` 指定路径，`MOON_HOME` 指向匹配工具链。在 Windows 工作区内可将工具和输出全部置于 D 盘。以下代码块采用 POSIX shell 的环境变量语法。

```sh
moon -C "$MOON_HOME/lib/core" bundle --target native
python -B scripts/verify_firmware.py
python -B scripts/rtos.py --scenario 1 --verbose
python -B scripts/rtos.py --scenario 6
```

从 0.4.0 重现原始链接失败时，使用包含历史对象的 Git 克隆，切换到历史 RC1 工具链后执行 `python -B scripts/reproduce_rc1_failure.py`。 [基线复现命令](https://github.com/btlqql/moon-deadline/blob/v0.5.1/scripts/reproduce_rc1_failure.py)

1. 先展示 `moonc -v` 与 core 版本，再运行场景 1。检查 UART 的复位、初始化、任务建立、首任务和任务进入顺序。
2. 展示 `result.json` 中的 `reset_to_task_verified`、退出码和 ELF 哈希，核对 UART 的 tick、切换与结束检查。
3. 运行消息流水线和故障注入，对照消息断言与指定 PANIC，并打开构建日志检查实际使用的 RC3 输入文件。

## 八、适用边界与交付责任

当前执行验证范围为单核、特权任务模式、无 FPU/MPU 的 Cortex-M3 QEMU MPS2 AN385。裸机任务在启动时创建，使用固定资源和常驻对象。采集源由定时器和合成整数提供。平台外设地址与内存布局由端口固定，移植到其他芯片需要调整并复验。 [Cortex-M3 端口说明](https://github.com/btlqql/moon-deadline/blob/v0.5.1/docs/RTOS.md)

运行时适配服务于当前固件任务子集，程序的初始化和冻结检查均以此模型为依据。外部 IRQ 嵌套、DMA、实体板时钟误差、通用动态分配、驱动库、文件系统、网络和生产安全认证属于当前验证范围之外。栈哨兵在切换时检查，任务间权限隔离需要 MPU 等额外机制。

原根包保留离线 RTA、EDF 有限窗口和配置对比接口，既有分析假设独立记录。分析模型给出的响应界与本轮目标架构执行数据各有适用口径。参赛交付沿用同一代码库和真实历史，仓库已有超过 10 条有文件变化的提交。MoonCakes 核心包、GitHub 源码与 Markdown 申报材料共同构成可检查的提交物。 [原分析器说明](https://github.com/btlqql/moon-deadline/blob/v0.5.1/docs/ANALYZER.md) · [提交历史](https://github.com/btlqql/moon-deadline/commits/v0.5.1/)

## 九、公开发布

版本入口提供源码、完整申报书、一页说明和固件验收附件。 [GitHub 0.5.1](https://github.com/btlqql/moon-deadline/releases/tag/v0.5.1) · [MoonCakes 0.5.1](https://mooncakes.io/docs/btlqql/moon_deadline@0.5.1) · [0.4.1 历史核验](https://github.com/btlqql/moon-deadline/releases/tag/v0.4.1)

发行页附有公开 CI、下载包核验、实际 ELF 重放和独立安装记录。报名资格修改按当期官方流程在原表办理。 [十二月资格审核说明](https://github.com/moonbitlang/Hackathon2026/blob/73bfd75283df47b7233411d6a6c00129f18573ee/src/App.tsx#L95-L99)
