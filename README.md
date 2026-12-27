# MoonDeadline RTOS

MoonBit 实现的有界抢占式 RTOS 核心与 Cortex-M3 裸机执行端口，Apache-2.0，源码版本 0.5.1。

任务调度、等待/唤醒、传递式优先级继承、信号量和消息队列由 MoonBit 实现；C/Thumb 汇编负责复位、异常入口、独立任务栈及硬件寄存器访问。MoonBit 任务编译为 ARM ELF，在 **QEMU `mps2-an385` Cortex-M3** 上从复位入口运行。没有实体开发板验证。

## 两条消息的最短复现

安装 [MoonBit](https://www.moonbitlang.com/download/) 和配套 Core `1.0.0-rc3+59b6157b9`，准备 Node.js 22。以下命令运行 MoonBit 内核，不需要 ARM 编译器或模拟器。

```sh
git clone --branch v0.5.1 https://github.com/btlqql/moon-deadline.git
cd moon-deadline
moonc -v
moon run cmd/selector --target js
```

[示例程序](cmd/selector/main.mbt) 先让任务等待两个队列，再连续发送控制消息和样本。程序核对来源、数据和队列余量，任一条件错误即终止。预期输出如下。

```text
control=201 pending=1
sample=101 pending=0
```

## 同时等待采样和控制消息

一个处理任务可以阻塞等待任一指定队列。队列 0 传采样值，队列 1 传控制消息。位掩码 `3` 选择两者。任务只登记一次等待，可使用 `received_from` 和 `received` 读取本次成功接收的来源及数据。在测试包导入 `"btlqql/moon_deadline/rtos" @rt` 后可以运行以下示例。

```moonbit
test "control wins while sample stays buffered" {
  let k = @rt.Kernel::new()
  assert_eq(k.create(1, 1), 0)
  assert_eq(k.queue(0, 1), 0)
  assert_eq(k.queue(1, 1), 0)
  assert_eq(k.receive_any(1, 3, 5), 1)
  assert_eq(k.send_isr(1, 201), 0)
  assert_eq(k.send_isr(0, 101), 0)
  assert_eq(k.completion(1), 0)
  assert_eq(k.received_from(1), 1)
  assert_eq(k.received(1), 201)
  assert_eq(k.queue_size(0), 1)
}
```

`python -B scripts/rtos.py --scenario 6` 在 Cortex-M3 模拟器上验证相同的收发顺序、超时竞争和阻塞发送者恢复。若多个已选队列已有积压，优先读队列号最小的一个，持续满载时高编号队列可能延后。 [完整语义](docs/RTOS.md) · [3,600 组穷举对照](rtos/select_wbtest.mbt)

## 运行裸机示例

需要 Python **3.11+**、MoonBit **`1.0.0-rc3+59b6157b9`** 及完全相同版本的 core、GNU Arm Embedded GCC、QEMU system-arm。工具加入 PATH；可通过 `ARM_GCC`、`QEMU_ARM` 指定完整程序路径，`MOON_HOME` 指向工具链目录。Windows 默认工具链位于 `D:/Codex/toolchains/moon-1.0.0-rc3`；工具与输出均可放在 D 盘。

先构建匹配的 native core。Windows PowerShell 可执行：

```powershell
$env:MOON_HOME = 'D:/Codex/toolchains/moon-1.0.0-rc3'
& "$env:MOON_HOME/bin/moon.exe" -C "$env:MOON_HOME/lib/core" bundle --target native --warn-list -a
```

Linux 安装后若尚未设置该变量，执行 `export MOON_HOME="$(dirname "$(dirname "$(command -v moon)")")"`。然后执行 `moon -C "$MOON_HOME/lib/core" bundle --target native --warn-list -a`。在仓库根目录执行以下命令复跑全部验收场景。

```sh
python -B scripts/verify_firmware.py
```

每次保存 ELF、链接映射、构建命令、UART 及输入 SHA-256，位于 `_build/rtos/`。这组验收包含六个完成场景及三个指定故障。要单独观察抢占场景，可执行 `python -B scripts/rtos.py --scenario 1 --verbose`。工具链检查失败时，原有运行记录可继续使用。 [固件脚本](scripts/rtos.py)

## 核对发布附件

将 0.5.1 的 `cortex-m3-firmware-and-uart.zip` 下载到同版源码目录。包内有项目许可、MoonBit SDK 头文件的 Apache-2.0 许可全文，以及 MoonBit Core 的许可全文与归属声明。第一条命令只需 Python 3.11+，可离线核对许可原文、九份 ELF 的 SHA-256、链接映射与 UART 执行结果。第二条命令另需 QEMU，直接执行 ZIP 中的 ELF。 [固件下载](https://github.com/btlqql/moon-deadline/releases/download/v0.5.1/cortex-m3-firmware-and-uart.zip) · [许可来源与分发范围](THIRD_PARTY.md)

```sh
python -B scripts/verify_firmware.py --artifact cortex-m3-firmware-and-uart.zip
python -B scripts/verify_firmware.py --artifact cortex-m3-firmware-and-uart.zip --replay-elf
```

从源码验收并生成同结构 ZIP 的命令为 `python -B scripts/verify_firmware.py --package _build/distribution/cortex-m3-firmware-and-uart.zip`。CI 在检查通过后上传这份 ZIP。 [发布与复核记录](docs/PUBLICATION.md)

0.4.1 修复了指定 RC1 下的两层问题：旧 `core.core` 输入已失效，生成的 `moonbit_init()` 新调用 `moonbit_runtime_init(0,0)`。端口现在提供与受限 boot arena 配套的一次初始化，并拒绝重复初始化。原始失败命令与修复后执行结果均在 [RC1 历史证据](docs/evidence/rtos-20261207/summary.json)；切换至 RC1 工具链并在包含历史对象的 Git 克隆中，可用 `python scripts/reproduce_rc1_failure.py` 从保留的 0.4.0 快照重现两层失败。普通固件构建支持下载的源码压缩包，不要求 Git 元数据。

| 场景 | 已实现行为与检查 |
|---|---|
| 1 抢占与轮转 | 三个不主动让出的忙任务轮转；高优先级任务在 tick 5 唤醒抢占；检查 R4–R11、局部值和栈底哨兵 |
| 2 优先级反转 | 低任务继承高任务优先级越过中任务，在 tick 5 释放锁；解锁后恢复基础优先级 |
| 3 采集处理流水线 | SysTick 通知采集任务，采集→处理→消费三条 MoonBit 任务，经两队列逐项验证 20 条整数消息 |
| 4 超时竞争 | 同 tick 先超时再投递中断事件；检查令牌、满队列发送超时清理和消息保留 |
| 5 压力 | 150,010 ticks，150,012 次任务身份切换，寄存器/栈检查通过，启动后分配次数不变 |
| 6 多源接收 | 同一 tick 的两条中断消息、超时与迟到采样、任务直接投递及满队列发送者恢复，共 26 条任务断言 |
| 故障注入 | 破坏栈底 `PANIC 72`；启动后分配 `PANIC 81`；任务运行后重复初始化 `PANIC 88`，均为预期拒绝 |

完整复现见 [端口说明](docs/RTOS.md)，原始结果见 [验证记录](docs/VALIDATION.md)；公共结果见 [Actions](https://github.com/btlqql/moon-deadline/actions)。QEMU 加速虚拟时间不表示实体硬件性能。

## 在另一个 MoonBit 工程中复用核心

```sh
moon add btlqql/moon_deadline@0.5.1
```

在 `moon.pkg` 导入 `"btlqql/moon_deadline/rtos" @rt`。接口见 [rtos/pkg.generated.mbti](rtos/pkg.generated.mbti)。

```moonbit
let k = @rt.Kernel::new()
ignore(k.create(1, 5))
ignore(k.semaphore(0, 0, 1))
ignore(k.take(1, 0, -1)) // 阻塞
ignore(k.give(0))        // 唤醒
let selected = k.pick()  // 1
```

MoonCakes 提供跨后端复用的核心语义；裸机固件、端口和构建脚本从 GitHub 获取。固件位于单独模块，避免硬件 FFI 混入宿主程序。JS/Wasm 上调用核心不会产生硬件任务切换。

## 工程范围

单核 Cortex-M3，无 FPU/MPU；16 任务槽、32 级优先级（数字越小越高）、8 信号量、8 非递归互斥锁、4 队列，每队列最多 16 个 32 位整数。SysTick 100 Hz；PendSV 保存 R4–R11，硬件保存其余异常帧；SVC 启动首个任务。内核调用关闭中断串行化。

所有内核资源启动时创建并固定生命周期，启动后禁止分配/释放对象；任务体只使用不分配的整数操作与端口调用。适配器不是通用 MoonBit 内存运行时。固定栈每任务 4 KiB，16 槽共 64 KiB，启动堆预留 64 KiB，验证 trace 另占 64 KiB。实测堆使用 1,560 字节不代表总 RAM。

无物理板、驱动库、通用动态任务创建、文件系统、网络、硬实时 WCET 证明或安全认证。栈哨兵在切换时检测，不能替代 MPU 隔离。适用于嵌入式教学、移植验证和有界 MoonBit 任务原型。

## 兼容保留的离线分析工具

根包保留 0.3.0 的 RTA、EDF 有限窗口、预算搜索和配置对比 API。独立假设见 [分析工具说明](docs/ANALYZER.md)，离线响应时间界不能当作内核实测 WCET。

```sh
moon run cmd/main --target js -- examples/config-regression.json
moon check --target all --deny-warn
moon test --target js --deny-warn
moon test --target wasm --deny-warn
moon test --target wasm-gc --deny-warn
moon test --target native --deny-warn
python scripts/verify.py
```

20 条 MoonBit 测试（8 条分析、12 条 RTOS），另有 48 组分析器独立参考模型；RTOS 测试包含 4,096 次 FIFO 混合操作、时钟回绕、锁继承链、退出清理和资源边界。

## 参赛材料

[Markdown 申报书](docs/proposal.md) · [一页项目说明](docs/proposal-summary.md) · [整改核对](docs/REVIEW.md) · [生态对照](docs/ECOSYSTEM.md) · [来源许可](THIRD_PARTY.md) · [真实提交历史](https://github.com/btlqql/moon-deadline/commits/main/)

保留原仓库及 0.3.0 历史，以同一项目实质更新申报；核心、端口和样例不拆成多个参赛作品。公开发布不等同于重新提交报名表或审核通过。
