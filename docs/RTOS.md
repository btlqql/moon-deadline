# Cortex-M3 运行与接口

## 平台与构建

目标为 QEMU MPS2 AN385，Cortex-M3，Thumb，无宿主操作系统。FLASH 从 0 开始、RAM 从 0x20000000 开始，UART0 位于 0x40004000。布局由 `ports/cortex-m3/link.ld` 定义；不直接适用于 STM32 等不同外设映射的芯片。

固定 MoonBit **`1.0.0-rc1+3c0520448`**，必须同时安装完全相同版本的 core 并 bundle native；Python 需要 3.11+。脚本核对 `moonc -v` 和 core 的 `moon.mod` 版本，引用工具链提供的 ABI 头。ARM GCC、QEMU 放在 PATH，或指定 `ARM_GCC`、`QEMU_ARM`。`MOON_HOME` 指向工具链目录，Windows 默认 `D:/Codex/toolchains/moon-1.0.0-rc1`。

```sh
moon -C "$MOON_HOME/lib/core" bundle --target native --warn-list -a
python scripts/rtos.py --scenario 6
python scripts/rtos.py --scenario 3 --verbose
python scripts/rtos.py --scenario 5 --output _build/reproduce
python scripts/rtos.py --fault stack
python scripts/rtos.py --fault allocation
python scripts/rtos.py --fault initialization
```

`--build-only` 只编译，不产生运行验证结论。执行参数为 `-M mps2-an385 -nographic -semihosting -icount shift=10,align=off,sleep=off`。UART 是目标外设输出；semihosting 仅用于验证进程退出。加速虚拟时间和主机墙钟时间不能当作 MCU 延迟指标。

上述 bundle 命令采用 POSIX 环境变量写法，PowerShell 对应 `$env:MOON_HOME`。源码压缩包无需 `.git` 也可构建运行；版本记录的 `source_head` 为 null，仍记录全部源码散列。重现历史失败的独立脚本需要包含旧提交对象的 Git 克隆。

## 分层与执行

```mermaid
flowchart TB
  A[MoonBit 任务体] --> B[C 端口调用：关中断、阻塞返回]
  B --> C[MoonBit RTOS：优先级、等待、同步和队列]
  T[SysTick 硬件异常] --> C
  C --> P[PendSV：保存 PSP 与 R4–R11，恢复选中任务]
  P --> A
```

复位初始化数据/BSS，调用 MoonBit 全局初始化、建立固定资源和独立栈。RC1 生成的 `moonbit_init()` 首先调用 `moonbit_runtime_init(0,0)`，由本端口建立一次 boot arena 初始化状态，再创建常驻 MoonBit 内核资源。SVC 进入首个 PSP 任务；SysTick 推进 tick、处理超时并触发 PendSV。PendSV 保存现场并询问 MoonBit 的 `pick()`，C 中没有另一份调度算法。任务返回后进入退出路径；无就绪业务任务时 idle 执行 WFI。

UART 依次记录 `MOONDEADLINE_BOOT`、`MOONBIT_INIT_OK`、`TASKS_READY`、`FIRST_TASK`、`TASK_ENTER`。脚本检查完整顺序和首个选择任务与实际进入任务的身份一致，避免把只完成链接或只打印启动行视为核心流程通过。

任务为特权 Thread 模式，IRQ mask 保护内核入口与引用计数访问；无权限隔离。端口 API 由任务调用，ISR 只允许 `give` / `send_isr` 等不阻塞通知，示例由 SysTick 投递。更高优先级外部 IRQ 驱动未验证。

## 核心语义

| 内容 | 行为 |
|---|---|
| `create(id,p)` | 槽 0–15，优先级 0–31；纯核心允许退出后重置槽；裸机仅启动时创建 |
| `pick()` | 有效优先级优先，同优先级按就绪序号 FIFO |
| `advance(n)` | tick 按 32 位回绕，Int64 算术；单次 n 为 0–1,000,000；正数推进轮转当前任务 |
| 延时/让出 | `sleep` 进入延时等待；`yield_task` 重排就绪次序 |
| 信号量 | 有界计数；优先唤醒最高优先级等待者，直接交付不同时增加计数 |
| 互斥锁 | 单持有者、非递归、拒绝等待环；至多 16 轮传递继承；超时/解锁/退出后重算 |
| 队列 | 有界整数 FIFO；阻塞发送保留一个值；接收腾空后恰好补入一次；超时/退出清理等待 |
| 等待顺序 | 优先级优先，同优先级按任务就绪序号；不承诺跨优先级公平 |

返回码：0 成功、1 已阻塞、-1 非法参数/状态、-2 超时、-3 轮询不可用/已满、-4 非持锁者、-5 递归或循环锁等待。timeout 为 -1 永久等待、0 轮询、正数相对 tick（最多 1,000,000）。纯核心返回 1 后由调用方推进调度并读取 `completion`；裸机包装保存上下文，等原任务恢复后返回最终状态。

同一次 SysTick 按“先时钟和超时、再投递事件”处理。已超时任务不吞掉新令牌/消息，可再次轮询取得。事件为定时器与合成整数源，不是实体传感器。

## 多队列接收

`receive_any(task, mask, timeout)` 使用低四位选择队列。可用掩码为 1 到 15，每一位指向已创建的队列。验证所有选择后再出队，任何非法选择返回 -1，已有消息保持原位。若多队列有积压，优先读取最小队列号，再按队列内部 FIFO 处理。没有跨队列轮转保证。

空队列集合中的一次阻塞使用一个等待记录、一个位掩码和一个超时点。单队列与多队列等待者参与同一轮选择，先比较有效优先级，再比较就绪序号。任务发送和中断投递共用直接交付逻辑，成功唤醒即撤销整组等待。选中的队列原先满载时，接收腾出的槽位会补入一个等待发送的值。每次选择扫描至多 4 个队列和 16 个任务。端口须串行化内核入口。

成功接收后通过 `received_from(task)` 读取队列号，`received(task)` 读取数据。首次交付前来源为 -1，轮询失败或超时保留上次成功的来源和数据，任务槽复用时清空。宿主程序检查返回值，遇到 1 时等待 `completion` 变为 0 后再使用数据。QEMU 端口在 PendSV 恢复任务后直接返回最终结果。

场景 6 的 UART 格式为 `SELECT tick 队列号 数据`。tick 2 控制消息先交付，采样值随后从队列读取。tick 4 先报告 `SELECT_TIMEOUT 4`，再读同一 tick 新入队的采样值。tick 5 由任务投递控制消息，tick 7 依次读出 103 和 104，发送者在腾出容量后恢复。 [任务体](../firmware/application.mbt) · [宿主对照](../rtos/select_wbtest.mbt)

## 内存与错误

初始化创建 20 个常驻对象，实测启动 arena 使用 1,560 字节，之后不创建字符串、闭包、可增长集合或临时堆对象。`runtime.c` 提供 boot arena、数组和常驻引用计数适配；冻结后的分配、释放到零或 panic 均终止运行，不能作为通用垃圾回收实现。RC1 初始化入口拒绝非空宿主参数、初始化前分配、重复初始化及重复冻结，防止重置在用的 arena。分配长度先检查再对齐/移位，避免 ARM32 大尺寸回绕；引用计数采用官方上界与宏，并启用 `MOONBIT_RC_BOUND_CHECK=1`。未启用通用循环回收。编译器会内联 allocator，因此同时封锁 `malloc` 和数组分配。

实际负例分别在任务开始后注入栈损坏、分配请求和重复 `moonbit_runtime_init(0,0)`，验证 `PANIC 72/81/88`。大尺寸溢出、非空宿主参数、重复冻结等额外保护为当前代码边界检查，本轮未单独注入这些故障。

每任务槽 4 KiB 栈，底部 64 字节哨兵；切换时检查 PSP 与哨兵。trace 保存 4096 条，导出前 256 条，溢出计数单列；压力测试不是全量轨迹。`switch_count` 只在任务身份变化时增加；`TASK_RUNS` 是恢复次数，可能含恢复同一任务。

## 修改应用

`firmware/application.mbt` 是实际目标任务；`port.c` 启动配置选择任务、优先级和资源。修改后重新验证。任务只使用无需分配的值和已有 FFI；引入新运行时符号或堆对象的语言特性必须先适配。固件是单独模块，通过脚本直接编译父目录的核心源文件，不通过宿主 `moon run` 启动。

参考：[QEMU 平台文档](https://www.qemu.org/docs/master/system/arm/mps2.html)、[MoonBit FFI](https://docs.moonbitlang.com/en/latest/language/ffi.html)、[Arm Cortex-M3 用户指南](https://developer.arm.com/documentation/dui0552/latest/)。没有实体板结果或硬实时最坏时间证明。
