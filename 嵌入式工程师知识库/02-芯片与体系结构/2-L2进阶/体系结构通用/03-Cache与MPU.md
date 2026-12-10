# Cache 与 MPU

> 一句话定位：核与慢存储之间的"隐形加速层"和"电子围栏"——Cache 带来性能也带来一致性坑，MPU 在无 MMU 的 MCU 上做内存隔离，两者都是 ECU 上"偶发诡异问题"的高发区。
> 等级：L2→L3 ｜ 前置：[04-MPU](../../1-L1基础/ARM-Cortex-M/04-MPU.md)

## 太长不看

- **人话直觉**：Cache 是草稿纸（快慢），MPU 是门禁卡（能不能进）。
- **本篇解决**：DMA 搬完数据 CPU 读到旧值怎么回事？MPU 只在有 MMU 的芯片上才有用吗？
- **赶时间记住 3 条**：
  1. 局部性是 Cache 有效的根；
  2. DMA 写后 CPU 读旧值=一致性坑，invalidate/clean 解决；
  3. MPU 按 region 划权限，裸机也能用。

## 原理

### 1. Cache 的存在动机

- 核心速度与主存（SRAM/Flash）速度差距持续拉大，不加缓存，核每几拍就要空等存储。
- 局部性原理（Principle of Locality）：时间局部性（刚访问的很快再被访问）+ 空间局部性（临近地址大概率一起被访问）——Cache 按**行（line）**整块搬运，命中就近、不中才走慢总线。
- Cache 是**地址到数据的隐藏副本**：对程序透明，也正是所有一致性问题的根源。

### 2. 写策略：写直达 vs 写回

| 策略 | 英文 | 写命中动作 | 优点 | 代价 |
|---|---|---|---|---|
| 写直达 | Write-Through | 同时写 cache 与主存 | 主存永远新鲜，一致性简单 | 写流量大、慢总线被打爆 |
| 写回 | Write-Back | 只写 cache，置脏位（Dirty），换出时才写回主存 | 写快、总线流量小 | 主存可能过期，必须维护脏行 |

配合**写分配（Write-Allocate）**与**写不分配（No-Write-Allocate）**决定写未命中时是否把该行取进 cache。MCU 上的 L1 cache 多为写回型（具体策略以各核手册为准）。

### 3. Cache 一致性三大来源与对策

| 来源 | 场景 | 典型症状 | 对策 |
|---|---|---|---|
| DMA | DMA 直接搬内存，CPU cache 里留着旧副本（收）或主存还是旧数据（发） | 收到旧帧/发出旧帧，偶发 | DMA 缓冲放非缓存区；或发送前清理（clean）cache、接收后失效（invalidate）cache |
| 多核 | 各核私有 D-cache 缓存同一共享变量 | 一核改了另一核看不见 | 共享区设为共享/非缓存，或软件维护清理/失效（见多核笔记） |
| 自修改代码 | 写完代码立即执行 | 执行旧指令 | 写后做指令 cache 失效 + 同步屏障（isb/dsb 类），MCU 上尽量避免自修改代码 |

> 口诀：**CPU 写 → 给别人看之前 clean（清理/写回）；CPU 读别人写的 → 先 invalidate（失效）再读。**

### 4. 为什么 TC377 的 DSPR/PSPR 常免 Cache 之忧

- DSPR/PSPR 是每核**私有**的紧耦合内存（Tightly Coupled Memory）：固定地址、单周期直达、**根本不经过 cache**——没有副本就没有一致性问题。
- 数据放 DSPR、代码放 PSPR，等于"手工管理的确定性 cache"：不命中、不失效、抖动为零，这正是功能安全代码的惯用放法。
- 代价：容量小、每核独占（跨核访问走总线，变慢），详见 [05-存储层次](05-存储层次.md)。

### 5. MPU vs MMU

| 维度 | MPU（Memory Protection Unit） | MMU（Memory Management Unit） |
|---|---|---|
| 地址转换 | 无，物理地址直通 | 虚拟地址 → 物理地址转换（页表） |
| 粒度 | 区域（region，若干个，粒度可到 KB 级） | 页（4KB 量级） |
| 功能 | 权限检查（读/写/执行、特权级） | 权限 + 进程隔离 + 换页 + demand paging |
| 功耗/延迟 | 极低 | 有 TLB miss 代价 |
| 典型场景 | MCU：任务隔离、外设保护、栈保护 | 应用处理器：Linux/Android 等 |

MCU 上要的是 MPU 的"**防呆**"：错误访问当场触发 fault（快失败），而不是污染数据后难查。

### 6. 区域权限与背景区域

- 每个区域（region）可独立设定：基地址、大小、特权/非特权的读/写/执行权限（XN = eXecute Never）、可缓存属性（TEX/C/B 等，架构相关）。
- **背景区域（Background Region）**：未命中任何已定义区域时的默认属性——通常映射整个地址空间的默认访问规则；把背景区域关掉可以做到"白名单"式防护（默认全禁止，仅定义的区域可访问），但漏配哪个区哪里就 fault。
- ECU 上的典型用法：OS/内核区只读（防跑飞改写）、每任务栈限界（栈溢出当场 fault）、外设区按任务授权、代码区 XN 之外全只读。

![核—Cache/TCM—总线—DMA—外设的访问路径与保护点](../../_assets/svg/体系结构通用-03-Cache与MPU-01.svg)

## 寄存器与位表

### Cortex-M MPU（ARMv7-M，S32K 上存在与否及区域数查对应 RM）

| 寄存器 | 作用 | 关键字段/位 |
|---|---|---|
| MPU_TYPE | 只读能力描述 | DREGION（支持的硬件区域数，S32K 各型号不同，查 RM） |
| MPU_CTRL | 总开关 | ENABLE；PRIVDEFENA（背景区域使能）——位号查 ARMv7-M ARM/RM |
| MPU_RNR | 选择当前配置的区域号 | REGION 域 |
| MPU_RBAR | 区域基地址 | ADDR + VALID + REGION |
| MPU_RASR | 区域属性与大小 | XN（禁止执行）、AP（访问权限编码表查手册）、TEX/C/B（缓存属性）、SRD（子区域屏蔽）、SIZE（区域大小编码）、ENABLE |

AP 权限编码（特权/非特权 × 读/写）与 SIZE 编码表**查 ARMv7-M Architecture Reference Manual 或厂商 RM**，不同核代间有差异。

### TriCore（TC377）

TC377（`TC1.6.2P`）核内同样具备**硬件内存保护单元（MPU）**：由 `SYSCON.PROTEN` 总开关控制，提供多组保护寄存器集（`PRS0..5`）及数据/代码范围保护寄存器（`DPR0..17`、`CPR0..9` 与 `DPRE`/`DPWE`/`CPXE` 权限位图），用于支撑 AUTOSAR OS 内存保护（Memory Protection）与外设隔离——其范围式（下界+上界地址对）模型与 Cortex-M 的 2 的幂次方 Region 模型不同，具体位定义**查 TC3xx Architecture Manual 与 TC377 UM 内存保护章节**。

## 双平台对照

| 维度 | TC377（TriCore TC1.6.2P） | S32K（Cortex-M4 / M7） |
|---|---|---|
| 指令缓存 | 每核 **32 KB P-Cache**（2 路组相联，缓存 PFlash 取指；PSPR 不经过 Cache） | S32K1 (M4) 无 I-Cache（靠 Flash 预取缓冲）；S32K3 (M7) 带 I-Cache（容量查 RM） |
| 数据缓存 | 每核 **16 KB D-Cache**（缓存经 `0x8/0x9` 段的远端访存；DSPR 与 `0xA/0xB` 段绕过 Cache） | S32K1 (M4) 无 D-Cache；S32K3 (M7) 带 D-Cache |
| 一致性风险 | 核私有 DSPR 零 Cache 风险；若 DMA 与 CPU 共享 DLMU/DAM0，建议映射至非缓存段（`0xB`/`0xA`） | S32K3 (M7) 上 DMA × D-Cache 是经典坑点，需 clean/invalidate 或配 Non-cacheable MPU 区域 |
| 内存保护 | 硬件范围式 MPU（`DPRx`/`CPRx` + `PRS`，`SYSCON.PROTEN` 使能） | S32K1 (M4) 无核内 ARM MPU，采用总线交叉开关上的 **System MPU（`SYSMPU`）**；S32K3 (M7) 带 16 区 ARM MPU + XRDC |
| 栈保护手段 | OS 栈监控 + DSPR 范围保护（`DPRx`） | MPU 区域做栈护栏（溢出触及低地址禁区即 MemManage Fault） |
| 典型工程结论 | 热点数据/代码放 DSPR/PSPR 天然免 Cache；共享 DMA 缓冲走非缓存地址段 | S32K3 上对 DMA 缓冲设非缓存区或手动 clean/invalidate |

## 代码/实操

MPU 配置步骤（CMSIS 风格概念示例，寄存器名以厂商头文件为准）：

```c
/* 概念示例：把共享 DMA 缓冲区设为非缓存、全访问 */
/* 1. 使能 MPU（含背景区域与否按需） */
/* 2. 选区域号 -> 写基地址 -> 写属性(大小/AP/非缓存属性) -> 使能该区域 */
/* 3. 执行数据同步屏障后切换任务/退出 handler 生效  */
/* 具体 API：CMSIS 的 ARM_MPU_SetRegion() / ARM_MPU_Enable()，
   属性宏与区域大小编码见对应平台的 MPU 头文件，不手拼位号 */
```

## 易错点与陷阱

1. **DMA 收发偶发出旧/坏数据**：第一反应查 cache——发送侧没 clean（CPU 改的还在 cache 行里），或接收侧没 invalidate（读到 cache 里的旧行）。
2. **非缓存区当万能药**：全片非缓存会显著掉速；只对 DMA 缓冲、核间共享区做非缓存或共享属性。
3. **MPU 区域没覆盖外设地址**：任务一旦访问未授权外设区直接 MemManage fault，白名单模式下漏配哪个区哪里 fault。
4. **背景区域误解**：PRIVDEFENA 打开时特权代码"默认能访问全图"，保护强度取决于你还配了什么；要强隔离就明确规划背景区域语义。
5. **栈保护区域边界设太大**：MPU 区域粒度有限（大小编码 + 对齐要求），护栏和真实栈底之间留不出足够余量，溢出先破坏相邻区再 fault，现场已经难看。
6. **自修改代码/搬运代码后不失效 I-cache**（有 I-cache 的核）：执行到旧指令。MCU 上尽量启动期一次搬完，运行期不做代码替换。

## 面试高频题

1. **写直达和写回的区别？各自适合什么场景？**
   答：写直达同时写 cache 和主存，主存永远一致，适合写少、一致性敏感场景；写回只写 cache 并标脏，换出才写回，写快但需要 clean/invalidate 维护，适合通用计算。MCU L1 多为写回。
2. **DMA 和 CPU cache 的一致性问题怎么产生、怎么解决？**
   答：DMA 直接访主存，CPU cache 里可能有副本：发送方向 CPU 新数据滞留 cache（要先 clean 写回），接收方向 cache 旧行挡住新数据（要先 invalidate）。工程上更稳的是把 DMA 缓冲放非缓存/共享区。
3. **MPU 和 MMU 的区别？MCU 为什么用 MPU？**
   答：MMU 做虚拟地址转换 + 页粒度保护，支撑多进程；MPU 只做区域式权限检查，无转换、低延迟低功耗。MCU 无虚拟内存需求，要的是任务隔离、栈护栏、外设授权的快失败。
4. **什么是背景区域？**
   答：访问未命中任何已配置区域时使用的默认属性（由使能位控制），相当于兜底规则；白名单式配置即关闭背景区域，未定义即禁止。
5. **为什么 TC377 上较容易规避 Cache 一致性问题？**
   答：虽然 TC377 核内带 32 KB P-Cache 与 16 KB D-Cache，但每核私有 DSPR/PSPR 根本不经过 Cache，且地址空间明确区分了可缓存段（`0x8/0x9`）与非缓存段（`0xA/0xB`）；把共享/DMA 缓冲放到非缓存段或本核 DSPR，即可从地址映射上免除一致性风险。
6. **如何在 ECU 上用 MPU 保护任务栈？**
   答：给每个任务栈尾部（低地址端）设一小块"禁止写"区域作为护栏，溢出触及护栏立即 fault，handler 里定位任务；比 OS 轮询水印更及时。

## 延伸

- [04-总线与DMA](04-总线与DMA.md)：一致性问题的另一端——DMA 引擎怎么工作
- [05-存储层次](05-存储层次.md)：DSPR/PSPR/TCM 在金字塔中的位置
- [01-寄存器模型](01-寄存器模型.md)：fault 之后先看哪些寄存器
- [ARM-Cortex-M](../../1-L1基础/ARM-Cortex-M/README.md)：M4/M7 MPU 细节
- [多核架构](../../3-L3高级/多核架构/README.md)：核间共享与一致性问题
- [上级目录](../README.md)
- 工程深入场景：S32K3（M7 带 D-cache）项目里 CAN 报文经 DMA 收发，台架偶发"收到旧帧/坏帧"——十有八九是收发两侧没做 invalidate/clean；量产前把 DMA 缓冲改设非缓存 MPU 区域，问题消失，这是本篇一致性口诀最常兑现的场景。
