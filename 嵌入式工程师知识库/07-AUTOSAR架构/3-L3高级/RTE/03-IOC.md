# 03-IOC

> 一句话定位：IOC 是 OS 内建的跨 OS-Application/跨核（1:1 / N:1）快速数据通道——SWC 跨核 S/R 端口的底层落地，绕过整个通信栈的"核间直通车"。
> 等级：L2→L3 ｜ 前置：[01-S-R与C-S端口](01-S-R与C-S端口.md)

## 太长不看

> - 人话直觉：两个核之间挖一条专用小隧道，写方把数据塞进隧道口，读方从另一头取——不用惊动 Com/PduR 整个邮政系统。
> - 本篇解决：IOC 的定位与数据流、为什么跨核 S/R 不走普通路径、生成代码长什么样、限制清单。
> - 赶时间记住：①IOC=跨核直通，AUTOSAR SWS_OS 仅支持 **1:1 与 N:1** 拓扑（多接收方由 RTE 拆成多条通道）；②区分两套标准 API：**Unqueued（last-is-best）用 `IocWrite`/`IocRead`**，**Queued（FIFO）用 `IocSend`/`IocReceive`**；③默认被动轮询取数，也可选配 SWS 接收回调 `OsIocReceiverPullCB`（在 Vector MICROSAR OS 中经 `X-Signal` 核间中断触发接收核 ISR）。

## 原理

### IOC 的定位：三层视图看同一样东西

![IOC 的三层定位：从 SWC 视角到硬件](../../_assets/svg/RTE-03-IOC-01.svg)

IOC（Inter-OS-Application Communicator）由 OS 提供：配置 `OsIocCommunication`（数据元素、通信语义、收发方 OS-Application）后，**配置器按语义生成两套严格区分的标准 API（`AUTOSAR_SWS_OS §8.5`）**：
- **Unqueued（last-is-best 覆盖语义）**：`IocWrite_<IocId>` / `IocRead_<IocId>`（写新值覆盖旧值，对应非队列 S/R 端口 `Rte_Write`/`Rte_Read`）；
- **Queued（FIFO 队列语义）**：`IocSend_<IocId>` / `IocReceive_<IocId>`（逐条入队出队，队列满返回 `IOC_E_LIMIT`、空返回 `IOC_E_NO_DATA`，对应队列 S/R 或跨核 C/S 通道）。

| 语义类型 | 对应 S/R 端口形态 | 生成的标准 IOC API | 核心特性与返回值 |
|---|---|---|---|
| **Unqueued（last-is-best）** | 非队列 S/R（`Rte_Write` / `Rte_Read`） | `IocWrite_<IocId>` / `IocRead_<IocId>` | 写新值覆盖旧值，适合车速等状态量 |
| **Queued（FIFO 队列）** | 队列 S/R（`Rte_Send` / `Rte_Receive`）或跨核 C/S | `IocSend_<IocId>` / `IocReceive_<IocId>` | 逐条入队出队；满返 `IOC_E_LIMIT`，空返 `IOC_E_NO_DATA` |

内部自带互斥与顺序保护，SWC 侧的跨核 S/R 端口由 RTE 自动映射到对应 IOC 通道，应用代码完全无感（OS 侧多核背景见 [05-多核OS](../../2-L2进阶/系统服务栈/Os/05-多核OS.md)）。

### IOC 数据流：核 A 写 → 缓冲 → 核 B 读

![IOC Unqueued（last-is-best）数据流（核 0 提供者 → 核 1 需求者）](../../_assets/svg/RTE-03-IOC-02.svg)

### 为什么跨核 S/R 不走普通路径

| 路径 | 做了什么 | 问题 |
|---|---|---|
| 普通 S/R（同核） | RTE 直接读写本核缓冲 | 跨核时：两核直接读写同一裸变量→**数据撕裂/竞态**，没人保护 |
| 绕道通信栈（Com/PduR） | 序列化→Com→PduR→再回对方核 | 层层拷贝+排队，延迟与开销大，还要占 PDU 资源——杀鸡用牛刀 |
| IOC | OS 生成的专用通道：缓冲+互斥+一致性 | 点对点直达，开销最小，语义由 OS 保障 |

结论：跨核 S/R 的正确落点就是 IOC——它就是为"跨 OS-Application/跨核的裸数据直通"而生。

### 生成代码形态直觉

```c
/* RTE 侧（直觉化）：SwcA 的非队列写端口在核0，SwcB 的读端口在核1 */
/* Rte_<SwcA>.h 里你调的还是普通宏： */
Rte_Write_SwcA_VehSpd(62);            /* 用户代码不变 */
/* Rte.c 里宏展开后（Unqueued last-is-best 场景）： */
#define Rte_Write_SwcA_VehSpd(v)  IocWrite_IocG_VehSpd(v)   /* Unqueued 直通 IOC */
/* 若为 Queued（队列型）通道，则展开为 IocSend_<IocId> / IocReceive_<IocId> */
/* OS 生成（Os_Ioc.c）：内部带互斥保护，无需用户加锁 */
/* SwcB 侧对称：IocRead_IocG_VehSpd() 喂给 Rte_Read_SwcB_VehSpd */
```

识别特征：生成工程里出现 `Ioc*` 前缀文件/函数、arxml 里 `IOC-SETTING`/`IocGroup` 容器——说明这条 S/R 通道跨了 OS-Application 或核。

### 与接收回调 / 核间中断的配合

IOC 数据通道本身默认采用**被动轮询模式**（写方写入共享缓冲，读方由自身周期 Task 轮询 `IocRead`/`IocReceive` 取数）；若需要"数据一到位立刻通知接收核处理"，有两条标准/工程落点：① 在 IOC 通道上配置 SWS 标准接收回调 **`OsIocReceiverPullCB`**（`SWS_Os_00671`），由 OS 底层借助核间中断（如 **Vector MICROSAR OS 实现**中的 **`X-Signal`** 机制）触发接收核 ISR/回调；② 在应用或 BSW 层显式叠加核间中断主动唤醒对方核任务（详见 [02-IOC与核间中断](../多核集成/02-IOC与核间中断.md)）。

![跨核同步C/S调用RPC全链代码](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch15-7.svg)

> 图（Vector MICROSAR OS 实现示例）：以 Dcm（Core0）跨核读 CDC_SWC（Core1）DID 为例，串联 Spinlock 保护的 IOC 共享队列与双向 `X-Signal`（MICROSAR 跨核中断机制）唤醒实现同步 RPC（来源：[《AutoSAR CP开发学习资料》第15章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-15-章-OS-调度)）

> [!TIP]
> **被动取件 vs 主动唤醒边界**：未配置 `OsIocReceiverPullCB` 接收回调时，IOC 只是被动共享通道，不会主动唤醒目标核 Task；对延迟敏感的事件流或同步 RPC，需启用接收回调（底层经核间中断如 `X-Signal` 触发）或显式叠加跨核激活。

## 详解

### IOC 的限制清单（点到即止）

- **通道拓扑与锁代价**：按 `AUTOSAR_SWS_OS §7.11.1 & ECUC_Os_00323`，`OsIocReceiverProperties` 多重性恒为 **1**，因此单条 IOC 通道**仅支持 1:1 与 N:1**（多接收方 1:N / N:M 场景不由单条 IOC 通道承载，而是由 RTE 拆分成多条 1:1 或 N:1 通道实现）。在 **Vector MICROSAR OS 实现**中，1:1 原子宽度数据可做到跨核无锁，N:1 或非原子宽数据跨核访问会触发自旋锁与系统调用陷阱；若配置了接收回调 Notification（`OsIocReceiverPullCB`），发送核经 `X-Signal` 核间中断触发接收核 ISR；复杂多播仍应拆通道或走通信栈；
- **无协议语义**：没有超时、重传、确认、过滤——它是数据通道不是通信服务，可靠性语义归应用；
- **队列语义有坑**：last-is-best 覆盖旧值是"设计如此"；队列型深度有限，**溢出丢弃通常没有通知**——依赖队列别丢的场景要自己加上层校验；
- **无变化通知**：写一百次同值，读方无从区分"没写过/写了一堆"——需要边沿语义就传计数器或叠中断；
- **配置期静态**：通道在配置里定死，运行期不能增删。

> [!WARNING]
> **拓扑限制与队列静默溢出**：依据 `AUTOSAR_SWS_OS §7.11.1`，单条 IOC 通道仅支持 **1:1 与 N:1**（多接收方 1:N 广播需由 RTE 拆成多条独立通道）；此外，Queued IOC 队列满时 `IocSend` 会返回 `IOC_E_LIMIT` 并丢弃新写入，调用方忽略返回值就会静默丢事件。

### IOC vs 跨核 SpinLock 手写共享区

BSW 模块或 CDD 之间（不走 SWC 端口）的跨核数据，两条路：直配 IOC（推荐，OS 生成互斥），或手写共享变量+SpinLock（仅当数据结构复杂到 IOC 装不下）。手写路径的风险与纪律见 [03-共享资源保护](../多核集成/03-共享资源保护.md)——能 IOC 就别手写。

### 怎么知道某条 S/R 走了 IOC

三步定位：①工具里看端口连接的 SWC 是否分属不同核/OS-Application；②查生成 `Rte.c` 中该端口的宏定义有无 `Ioc` 字样；③看 Os 配置里的 IocGroup 列表。排障"跨核数据老是很旧"时，先确认读方 Task 周期——last-is-best 下读方跑得慢，永远只见最新值，中间值全被覆盖。

## 配置层/工程关联

- RTE 配置直觉：SWC 映射分核后（映射见 [02-Runnable映射](02-Runnable映射.md)），**跨核端口连接自动触发 IOC 生成**——工具不问你，直接生成；评审时盯"跨核端口清单"即可；
- Os 配置侧：IocGroup 的数据类型、队列深度、属性（有/无通知）在 OS 配置器里可微调（若 RTE 自动生成则只读）；
- 性能预算：每个跨核 S/R 通道都有互斥开销，**高频写端口跨核是延迟放大器**——架构评审时按"每周期跨核字节数"设上限；
- 调试：IOC 数据可在调试器里直接看（缓冲就是共享 RAM 变量），比走 Com 的信号好查。

## 易错点与陷阱

1. **把 IOC 当通信栈用**：指望超时/重传/确认——没有；可靠性语义（如丢帧检测）要应用层自建。
2. **队列型 IOC 溢出无感**：深度配 4，突发写 10 次，丢 6 次静默无声——队列深度按最坏突发配，或干脆用 last-is-best+状态量建模。
3. **读方周期太慢还怪数据旧**：last-is-best 只保最新不保不丢，低频读方天然"跳帧"；要逐帧就别用 S/R 语义。
4. **跨核高频小数据**：每次 IOC 都有锁开销，1ms 级高频跨核小信号会烧掉互斥带宽——数据和消费者同核是第一原则。
5. **手改生成的 IOC 代码**：下次生成全冲掉；所有调整回配置工具做（生成代码纪律见 [04-生成代码解读](04-生成代码解读.md)）。
6. **忘了轮询模式与回调/中断通知的边界**：未配置接收回调（`OsIocReceiverPullCB`）时，IOC 只是被动数据通道、不会主动唤醒对方核；要事件到达即刻响应，要么在 OS/RTE 配好接收回调通知（底层经核间中断如 MICROSAR `X-Signal` 触发），要么显式叠加核间中断触发接收核 Task。

> [!CAUTION]
> **高频小信号跨核是互斥带宽黑洞**：`1ms` 级高频跨核小信号会成倍放大 `Os_Ioc.c` 内的自旋锁或系统调用开销；架构评审应统计每周期跨核字节与调用频次，优先将强耦合生产者与消费者收敛到同一核。

## 面试高频题

**Q1：IOC 是什么？它和 Com/PduR 通信栈的本质区别？**

<details>
<summary>点击展开参考答案与解析</summary>

IOC（Inter-OS-Application Communicator）是 OS 内建的跨 OS-Application/跨核快速数据通道（标准 SWS 仅支持 **1:1 与 N:1** 拓扑，多接收方由 RTE 拆成多条通道）：按语义生成 **Unqueued 的 `IocWrite`/`IocRead`** 与 **Queued 的 `IocSend`/`IocReceive`**，缓冲落共享 RAM，互斥与一致性由 OS 保障、用户不写锁。与通信栈的本质区别：IOC 是裸数据直通车，无超时/重传/确认/过滤等协议语义；Com/PduR 是完整通信服务（序列化、排队、选路），跨核用它纯属绕路且开销大。

</details>

**Q2：SWC 的 S/R 端口跨核时，RTE 底层发生了什么？应用代码需要改吗？**

<details>
<summary>点击展开参考答案与解析</summary>

RTE 检测到端口两端 SWC 分属不同核/OS-Application，自动生成 IOC 包装：非队列（last-is-best）S/R 的 `Rte_Write` / `Rte_Read` 宏展开为 **`IocWrite_<IocId>` / `IocRead_<IocId>`**，队列型 S/R 的 `Rte_Send` / `Rte_Receive` 展开为 **`IocSend_<IocId>` / `IocReceive_<IocId>`**，缓冲+互斥由 OS 生成代码负责。应用代码完全无感、一行不改——跨核是部署映射决定的事。

</details>

**Q3：IOC 的 last-is-best 语义意味着什么？什么场景不能用？**

<details>
<summary>点击展开参考答案与解析</summary>

意味着 Unqueued 缓冲（`IocWrite`/`IocRead`）永远只存最新值，写两次读一次时中间值被覆盖丢弃——状态量语义（只关心最新，如车速）正合适。不能用的场景：事件流/逐帧处理（每个都必须处理，如报文计数、按键事件）——要逐帧就别用 Unqueued，改用 Queued（`IocSend`/`IocReceive`，注意队列满时返回 `IOC_E_LIMIT` 需处理）或传计数器/叠通知机制做边沿触发。

</details>

**Q4：IOC 和核间中断/接收回调各自的分工？典型组合是什么？**

<details>
<summary>点击展开参考答案与解析</summary>

默认轮询模式下，IOC 负责跨核载荷搬运（写方写缓冲、读方周期任务轮询取）；核间中断负责主动事件唤醒（"数据到了立刻打断对方核"）。典型组合：纯状态量用 Unqueued IOC 周期轮询即可；事件型跨核数据或同步跨核 C/S RPC 则用"IOC 传载荷 + 接收回调 `OsIocReceiverPullCB`（底层由核间中断如 Vector MICROSAR `X-Signal` 触发）或显式核间中断激活接收核 Task"。

</details>

## 延伸

- [01-S-R与C-S端口](01-S-R与C-S端口.md)：上层语义——IOC 只是它的跨核实现
- [05-多核OS](../../2-L2进阶/系统服务栈/Os/05-多核OS.md)：IOC 作为 OS 服务的定义面
- [02-IOC与核间中断](../多核集成/02-IOC与核间中断.md)：被动数据+主动通知的组合拳
- [03-核间通讯与共享资源](../../../02-芯片与体系结构/3-L3高级/多核架构/03-核间通讯与共享资源.md)：共享 RAM 与一致性的硬件底账
- [04-生成代码解读](04-生成代码解读.md)：从 Rte 宏追到 `IocWrite`/`IocSend` 的完整路径
- 工程深入场景：域控项目把感知数据从核 1 搬到核 0 的 SecOC 发送链，先导出跨核端口清单逐一评估——周期状态量留 IOC last-is-best，事件流改"IOC 传载荷+核间中断触发对方核 Task"组合，最后用核间 trace 量每条通道的端到端延迟分布，超预算的通道回架构层重新分核。
