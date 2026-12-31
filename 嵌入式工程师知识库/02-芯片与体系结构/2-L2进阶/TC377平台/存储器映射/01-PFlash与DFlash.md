# PFlash 与 DFlash：代码与数据各回各家

> 一句话定位：PFlash（程序闪存）放代码与常量、支持片上执行与双 Bank 在线升级；DFlash（数据闪存）放运行参数、被 Fee 用来仿真 EEPROM——两者分工、组织与保护机制完全不同。
> 等级：L2 ｜ 前置：[02-存储器映射初识](../../../00-入门导读/02-存储器映射初识.md)

## 原理

### 两种 Flash 的分工

- PFlash（Program Flash，程序闪存）：
  - 存放程序（`.text`）、常量（`.rodata`）（注：TC377 的启动头 **BMHD 位于 DFlash0 的 UCB 区 `UCB_BMHD0..3_ORIG/COPY`**，而非 PFlash；仅上一代 TC2xx 将 BMHD 置于 PFlash）；
  - 支持片上执行（XIP，eXecute In Place），CPU 经 SRI 总线（Shared Resource Interconnect，共享资源互连）直接取指；
  - 带**地址折叠 ECC**（Address-folded Error Correction Code）保护：**已擦除但未编程的 PFlash 区域**直接读取会因全 `0x00` 擦除态与地址校验码不匹配而触发不可纠正 ECC 陷阱（Class 4 Bus Trap）；
  - TC37x 组织为双 Bank（Bank0/Bank1），是 OTA（Over The Air，在线升级）与"擦写不停机"的物理基础；总容量、每 Bank 大小查 DS（数据手册）存储器组织章节。
- DFlash（Data Flash，数据闪存）：
  - 存放运行参数、标定量、诊断数据，以及 **DFlash0 中的 UCB 配置区**（含 `UCB_BMHD0..3_ORIG/COPY`、`UCB_SWAP_ORIG/COPY`、写保护 `PROCON` 等）；
  - 不用于取指（把函数放进去跑不是设计用途）；
  - AUTOSAR 中由 Fee（Flash EEPROM Emulation，闪存仿真 EEPROM）把它抽象成"逻辑块"，上层 NvM（NVRAM Manager，非易失内存管理）只见块号不见扇区；
  - TC37x 含 DFlash0/DFlash1 等分区，具体布局查 DS。

### 擦除单位 vs 编程单位

Flash 物理特性：通用 NOR Flash 多为擦除态 `0xFF`、编程 `1→0`，但 **AURIX TC3xx（TC377）的 PFlash 与 DFlash 物理擦除态均为全 `0x00`，编程将位从 `0` 写成 `1`**，擦除必须整扇区进行（恢复为 `0x00`）。

| 概念 | 含义 | 典型量级 | 权威出处 |
|---|---|---|---|
| 擦除单位（Sector，扇区） | 一次擦除动作覆盖的最小区域 | 数 KB 到数十 KB | DS 扇区表 |
| 编程单位（Page，页） | 一次编程命令写入的最小数据块 | 数十字节 | DS 扇区表 |

推论：改一个字节往往要"读出整扇区 → 内存中改 → 擦除扇区 → 回写"，这正是 Fee 要做地址管理、磨损均衡（Wear Leveling）的原因。

> [!CAUTION]
> **切忌直接 CPU 读取已擦除未编程的 PFlash**：TC377 的 PFlash 物理擦除态为全 `0x00`，且采用**地址折叠 ECC**（ECC 校验码与物理地址绑定）。对未编程的空白 PFlash 做普通指针读（包括 `memcpy`/`memcmp` 判空）会因全 `0` 码字与地址不匹配而立即触发**不可纠正 ECC Trap（Class 4 Bus Trap）**；判空必须通过 DMU 硬件 `Verify Erased` 命令完成（DFlash 读取空白页则返回 `0x00` 并置位 `ALL0` 标志）。

### 双 Bank 切换与 OTA

![TC377 非易失存储与 AUTOSAR 软件承接](../../../_assets/svg/TC377平台-存储器映射-01-PFlash与DFlash-01.svg)

OTA 典型布局（概念，A/B 分区大小按项目划分）：

![TC377 双 Bank PFlash 在线升级与 DFlash0 UCB_SWAP 硬件切区](../../../_assets/svg/TC377平台-存储器映射-01-PFlash与DFlash-02.svg)

- 升级期间 CPU 从 Bank A 取指，擦写 Bank B，互不阻塞（原理详见 [03-DMU与扇区](03-DMU与扇区.md)）；
- 新程序校验通过后置换启动选择，失败则回退旧 Bank——"不断电升级 + 失败可回滚"都建立在这对 Bank 上。

### 上电启动与 BMHD / UCB_SWAP（概念）

在 TC377（TC3xx）中，**BMHD（Boot Mode Header，启动模式头）存放在 DFlash0 的 UCB 区（`UCB_BMHD0..3_ORIG/COPY`，共 4 组 8 份）**，而非 PFlash（TC2xx 才把 BMHD 放进 PFlash）。BMHD 内含 `BMI`、`BMHDID (0xB359)`、用户启动地址 `STAD` 与 `CRCBMHD/CRCBMHD_N` 校验字（字段布局与校验算法查 UM 启动章节）：

- 上电后 SSW 按 `BMHD0_ORIG → BMHD0_COPY → ... → BMHD3_COPY` 顺序逐个校验，找到第一份校验通过的 BMHD 即按其配置跳至 `STAD`；
- 双 Bank OTA 切区**不靠在 Bank0/Bank1 里分别放 BMHD**，而是通过 DFlash0 中的 **`UCB_SWAP_ORIG/COPY`** 实现硬件地址重映射（标准分区 `STD` / 交替分区 `ALT`）：新程序写入非活跃 Bank 并校验通过后，写入下一条有效 `UCB_SWAP` 标记，复位后由 SSW 透明交换两个 Bank 的逻辑映射，升级失败可回退原 Bank；
- 全部 BMHD 校验失败时的兜底行为（进入 ASC/CAN BSL 引导装载器）查 UM 启动章节，量产工装要按兜底路径准备烧写手段。

### 典型分区方案（概念示例）

| 分区 | 放什么 | 变更频率 | 管理方 |
|---|---|---|---|
| 程序区（Bank A/B） | 应用 + BSW 完整镜像 | 随 OTA | bootloader |
| 只读数据区 | 常量表、校准表 | 随版本发布 | 构建系统 |
| DFlash 逻辑块区 | Fee 管理的运行参数 | 运行期高频 | Fee |
| DFlash 产线数据区 | 序列号、产线校准 | 产线一次性 | 产线工装 |

分区边界要在链接脚本与 Fee/Fls 配置里保持同一套数字——三处各写一份常量是漂移的起点。

> [!TIP]
> **分区边界单源维护（SSOT）**：将 PFlash A/B 边界、DFlash Fee 区与产线区起止地址统一抽成一份公共头文件或构建脚本参数，供链接脚本（`.lsl`）、MCAL `Fls` 与 `Fee` 共同引用，杜绝三处手抄常量的隐性漂移。

### 写保护概念

- 每个扇区可配置写保护（Write Protection），防止误擦写破坏程序；
- 保护配置存放在 UCB（User Configuration Block，用户配置块）中，如 PFlash/DFlash 各自的保护配置字段（字段名与布局查 UM 的 UCB 章节）；
- UCB 本身也是 Flash：写入"确认（Confirm）"字后固化，修改需先解除保护/输入密码（Password），密码丢失可能导致无法再改保护配置——按"接近烧砖"的严重度对待。

> [!WARNING]
> **UCB 固化与密码丢失红线**：写错 `UCB_BMHD*` 或忘记同步写入 `ORIG` + `COPY` 双副本、或在丢失密码的情况下固化 `PROCON*` 写保护，会导致调试口锁死或扇区永久无法擦写。任何 UCB 烧写都必须先校验 CRC 与内容，再写入 `CONFIRMATION` 字。

## 寄存器与位表

> 本篇只给"要看什么"，具体寄存器名、位定义、地址、命令码一律以 UM（用户手册）/DS 对应章节为准，不抄手册、更不凭记忆写位号。

| 关注对象 | 作用 | 关键概念 | 权威出处 |
|---|---|---|---|
| 擦写命令接口 | DMU 接收擦除/编程/校验命令的入口 | 命令序列（Command Sequence） | UM Flash 章节 |
| 扇区保护寄存器/UCB | 扇区级写保护、密码 | UCB 的 PROCON 类字段 | UM UCB 章节 |
| BMHD | 启动头：启动地址、校验和 | `UCB_BMHD0..3`（各含 `ORIG` + `COPY` 共 8 个 UCB） | UM 启动章节 |
| swap 配置 | 双 Bank 交换 | UCB 中 swap 相关字段 | UM Flash Swap 章节 |
| ECC 状态 | 正确/错误统计与告警 | ECC 错误寄存器 | UM Flash 章节 |

## 双平台对照（AURIX vs S32K）

| 维度 | TC377（AURIX TC3xx） | S32K1xx（Cortex-M4） |
|---|---|---|
| 代码闪存 | PFlash，双 Bank，支持 XIP 与 Bank 交换 | Program Flash，单体为主，OTA 依赖 bootloader 搬运 |
| 数据闪存 | DFlash0/1，纯数据用途 | FlexNVM，可配置为普通数据闪存或 EEEPROM 备份 |
| 仿真 EEPROM | Fee 纯软件实现（逻辑块+磨损均衡） | FTFC 支持硬件 EEE 加速（仍需软件层适配） |
| 擦写控制器 | DMU（详见 03 篇），命令序列式 | FTFC 闪存控制器，命令+状态标志式 |
| 在线升级 | 双 Bank + swap，天然 A/B | 单体闪存，A/B 需自行在应用层做搬运与回退 |
| 扇区/页大小 | 查 DS 扇区表 | 查 S32K 参考手册 FTFC 章节 |

## 代码/实操

- iLLD（Infineon Low Level Driver）提供 Flash 擦/写/校验的封装（`IfxFlash_*` 前缀），典型调用顺序"解锁 → 擦扇区 → 校验 → 页编程 → 校验 → 回锁"（接口签名以所用 iLLD 版本为准）；
- MCAL/BSW 层：Fls 按 Bank/扇区配置作业队列，Fee 把 NvM 逻辑块映射到 DFlash 物理地址，配置方法见 [Fls与Fee](../../../../04-MCAL与外设驱动/2-L2进阶/Fls与Fee/README.md)；
- TRACE32：用内存窗口直接查看扇区内容、BMHD 字段与 UCB 配置；擦写异常时先看 Flash 模块状态/错误码寄存器（地址查 UM），再对照 map 文件确认是否擦到了在用区域。

## 易错点与陷阱

1. 把 Fee 管辖的 DFlash 当"裸 Flash"直接擦写：逻辑块地址映射被破坏，NvM 读出的数据错乱且难以复现；
2. OTA 擦写目标 Bank 时恰好从该 Bank 取指：读通路被擦写阻塞，程序跑飞或 Trap（机制见 03 篇）；
3. 直接读**已擦除但未编程的 PFlash 区域**：TC3xx Flash 物理擦除态为全 `0x00`，而 PFlash 采用**地址折叠 ECC**（全 `0` 数据与全 `0` ECC 位对该地址并非合法码字），因此 CPU 直接读取已擦除未编程的 PFlash 会触发不可纠正 ECC Bus Trap（Class 4），而非"读到 0x00 没事"；对比之下，**DFlash** 采用数据 ECC，读取已擦除页会返回 `0x00` 并在 ECC 状态中置位 `ALL0` 标志（判空应使用 DMU `Verify Erased` 命令，切忌盲读未编程 PFlash）；
4. UCB 确认字一写就固化：工厂/产线烧写流程里必须有 UCB 烧写与校验的独立步骤和检查单；
5. 页编程时数据量不足一页或地址跨页：编程命令被拒绝，错误码要当场查，不能"重试碰运气"；
6. 以为"写一个字节只影响一个字节"：忽略擦除粒度，导致高频小写入快速磨损某个扇区；
7. OTA 只刷代码不校验镜像或错写 `UCB_SWAP`：新 Bank 完整性校验与 `UCB_SWAP` 切换标记未同步确认，导致无法切换或回滚分支从未真正验证过；
8. 分区边界三处硬编码（链接脚本/Fls/Fee 各一份）：任何一处改动没同步，运行期读写到"邻居"分区，问题表现为数据偶发错乱。

## 面试高频题

1. **PFlash 和 DFlash 的分工是什么？为什么不用一块 Flash 通吃？**

<details>
<summary>点击展开参考答案与解析</summary>

PFlash 为取指优化（XIP、等待状态、双 Bank），DFlash 为数据更新优化（擦写次数寿命、页大小适合小写入）。分开后代码区可整片写保护，数据区高频擦写不危及程序，寿命模型也各自独立。

</details>

2. **擦除单位与编程单位为什么差这么多？**

<details>
<summary>点击展开参考答案与解析</summary>

Flash 物理上按"块"擦除（浮栅集体复位），按"页"编程（页缓冲一次写入保证位线时序）。擦大写小是所有 NOR Flash 的共性，也正是 Fee 地址管理与磨损均衡存在的原因。

</details>

3. **双 Bank 怎么支撑 OTA？**

<details>
<summary>点击展开参考答案与解析</summary>

A/B 各存一份完整程序，运行 A 擦写 B；升级完成经 `UCB_SWAP` 机制切换到 B，失败回退 A。擦写与取指在不同 Bank，互不阻塞。

</details>

4. **误擦了程序区会怎样？为什么写保护能挡住？**

<details>
<summary>点击展开参考答案与解析</summary>

轻则取指读到错误数据触发 ECC Trap，重则直接变砖需重刷。扇区写保护配置固化在 UCB 中，DMU 对受保护扇区拒绝擦写命令，属于硬件级兜底。

</details>

5. **Fee 和直接操作 DFlash 的区别？**

<details>
<summary>点击展开参考答案与解析</summary>

Fee 提供"逻辑块"抽象，内部做地址翻译、磨损均衡、掉电一致性；直接操作 DFlash 则要自己处理这一切，且与 Fee 并存会互相踩踏（详见 Fls与Fee 目录）。

</details>

6. **BMHD 和 `UCB_SWAP` 在 TC377 启动和 OTA 里起什么作用？**

<details>
<summary>点击展开参考答案与解析</summary>

TC377 的 BMHD 存放在 **DFlash0 UCB（`UCB_BMHD0..3_ORIG/COPY`）** 而非 PFlash，上电由 SSW 按顺序校验 CRC 通过后跳至 `STAD` 启动；双 Bank OTA 切区则靠 DFlash0 中的 **`UCB_SWAP_ORIG/COPY`** 控制硬件地址重映射，新 Bank 镜像校验通过后更新 `UCB_SWAP` 完成切换，失败可回退旧 Bank。

</details>

## 延伸

- [02-DSRAM-PSPR-DSPR.md](02-DSRAM-PSPR-DSPR.md)：易失存储的分区决策；
- [03-DMU与扇区.md](03-DMU与扇区.md)：擦写命令序列与擦写期间的行为；
- [Fls与Fee](../../../../04-MCAL与外设驱动/2-L2进阶/Fls与Fee/README.md)：上层软件如何使用这两种 Flash；
- [TC377平台](../README.md) / [02-芯片与体系结构](../../README.md)。
