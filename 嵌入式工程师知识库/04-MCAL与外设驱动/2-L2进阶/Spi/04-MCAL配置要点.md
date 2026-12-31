# 04-MCAL配置要点

> 一句话定位：拆开 MCAL Spi 最难懂的 Channel→Job→Sequence 三级结构，讲清同步/异步、IB/EB 缓冲与回调纪律，让 EB tresos 里那棵配置树有骨架可抓。
> 等级：L2 ｜ 前置：[02-S32K-LPSPI](02-S32K-LPSPI.md) + [03-TC377-ASCLIN-SPI](03-TC377-ASCLIN-SPI.md)

## 原理

### 三级结构：为什么不是"一发就完"

SPI 硬件的自然节奏是"**一次片选周期 = 一段连续字节流**"，而应用的需求是"读器件 ID、写 256 字节、读状态"这类**命令序列**。MCAL 用三级结构把两者对齐：

| 层级 | 直觉 | 对应硬件 | 关键属性 |
|---|---|---|---|
| SpiChannel | 一段缓冲（一次"喂数"） | FIFO 里的一段数据 | 数据宽度、长度、IB/EB、默认填充值 |
| SpiJob | **一次 CS 有效周期** | 一个片选+一组时序参数（LPSPI 命令字/ASCLIN 组） | 绑定 SpiDevice、CS 形态、优先级 |
| SpiSequence | 一次完整业务命令 | 多个 Job 的编排，异步调度单位 | 一次 Spi_AsyncTransmit 的粒度 |

例：读 NorFlash 一页 = Sequence{ Job1(CS 保持：发读命令+地址), Job2(同 CS：收数据) }——**Job2 必须共享 Job1 的 CS 周期或配置 CS 连续**，这正是"读命令被截断"问题在配置层的解法。

![Spi_AsyncTransmit 一次调度：Sequence 逐 Job、Job 逐 Channel](../../_assets/svg/Spi-04-MCAL配置要点-01.svg)

### 同步 vs 异步

- **异步**：`Spi_AsyncTransmit(Seq)` 立即返回，数据靠水线中断/DMA 搬运，完成时触发序列配置项 `SpiSeqEndNotification` 指定的回调（下文以 `Spi_EndFunctionalCall` 示意）——运行期主力；
- **同步**：`Spi_SyncTransmit(Seq)` 阻塞到传完（轮询硬件），**不依赖中断**——启动早期（OS/中断未就绪）读器件 ID、标定一次性刷写的首选。

### IB 与 EB 缓冲

| 类型 | 数据放哪 | API | 取舍 |
|---|---|---|---|
| IB（Internal Buffer） | 驱动内部静态数组 | Spi_WriteIB / Spi_ReadIB | 安全（缓冲归驱动管），但有拷贝开销与长度上限 |
| EB（External Buffer） | 直接用上层指针 | Spi_SetupEB | 零拷贝，但**上层必须保证传输期间缓冲有效** |

### 回调纪律（一句话）

`Spi_EndFunctionalCall` 在**中断上下文**执行：只做"置事件/计数/翻标志"，解析数据、日志、再发 SPI 一律回任务层做。

> [!CAUTION]
> **EB 缓冲生存期与 `Spi_AsyncTransmit` 返回值红线**：`Spi_AsyncTransmit()` 返回 `E_OK` 仅仅表示序列进入 `SPI_SEQ_PENDING` 队列，**绝不代表总线发送已完成**！若通过 `Spi_SetupEB()` 传入函数栈上的局部数组，或未等 `Spi_GetSequenceResult() == SPI_SEQ_OK` / 完成回调就覆盖缓冲，总线会直接发出乱码甚至踩坏内存。

## 双平台硬件单元对照

| 对照项 | TC377（MCAL `Spi` 跑在 `QSPI0～4`） | S32K（`LPSPI`） |
|---|---|---|
| Job 承载 | `QSPI` `BACON` 控制字 + 发送队列 | `LPSPI` 命令字序列 |
| Channel 切换 | 队列/DMA 边界自动衔接 | 按命令字/中断逐段喂数 |
| 完成判定 | `QSPI` 传输完成/相位标志 | `TCF` + FIFO 空 |
| CS 保持实现 | `BACON.LAST` / 软件 CS 形态 | 命令字 `CONT` 位 / 软件形态 |
| 搬运方式 | 水线中断/DMA | 水线中断/DMA |
| 配置载体 | EB tresos + MCAL 描述文件 | EB tresos + S32K MCAL 描述文件 |

## MCAL 配置要点

| 配置项 | 层级 | 含义 | 典型值 | 易错点 |
|---|---|---|---|---|
| SpiDataWidth / SpiBufferLength | Channel | 单字位宽/缓冲长度 | 8bit / 1～N | 与上层实际报文长度不一致：多丢少补 Default |
| SpiDefaultData | Channel | 不足位/未初始化时填充 | 0xFF | 读器件时忘了它会被当 dummy 发出去 |
| SpiBufferType | Channel | IB 或 EB | IB 起步 | EB 与异步组合最易踩生存期坑 |
| SpiDeviceAssignment | Job | 绑定 Device（波特率/模式载体） | 每 CS 一个 Device | 两个从机共用 Device，时序参数互相覆盖 |
| SpiCsSelection | Job | CS/连续片选形态 | CS 连续 | 多 Job 序列选了"每 Job 释放"，命令被截断 |
| SpiJobPriority | Job | 同 HW 并发时顺序 | 常态默认 | 改了优先级又依赖先后顺序，时序反了 |
| SpiSeqAllowedHwUnit | Sequence | 允许跑在哪个 HW | 单一 HW | 配了两个 HW 又无调度逻辑，结果不确定 |
| SpiTransmitMode | Sequence | 同步/异步 | 异步 | 同步序列被运行期任务调用，长阻塞 |

> [!WARNING]
> **多 Job 断片选与 `SpiDefaultData` 隐形踩坑**：① 像“读 Flash 一页（发命令/地址 Job1 + 收数据 Job2）”这类跨 Job 序列，若未配置 CS 连续保持（TC377 `BACON.LAST` / S32K `CONT`），Job1 结束会拉高片选导致从机直接复位当前命令；② 调用 `Spi_WriteIB()` 时若实际有效数据短于 `SpiBufferLength`，不足部分会自动填充 `SpiDefaultData`（常见 `0xFF`）发出。

## 代码示例

```c
/* IB（Internal Buffer）：初始化期读 ID（同步，不依赖中断） */
static uint8 au8IdCmd[1] = {0x9Fu};
static uint8 au8IdRx[3];

void FlashInit_ReadId(void)
{
    (void)Spi_WriteIB(SpiConf_SpiChannel_Chan_Tx, au8IdCmd);
    if (E_OK == Spi_SyncTransmit(SpiConf_SpiSequence_Seq_Id))
    {
        (void)Spi_ReadIB(SpiConf_SpiChannel_Chan_Rx, au8IdRx);
    }
}

/* EB（External Buffer）：运行期整页写（异步零拷贝，缓冲必须静态有效） */
static uint8 au8Page[256];                 /* 静态缓冲：保证异步传输结束前不被释放 */
Std_ReturnType FlashWritePage(const uint8 *pu8Src)
{
    uint16 i;
    for (i = 0u; i < 256u; i++) { au8Page[i] = pu8Src[i]; }
    (void)Spi_SetupEB(SpiConf_SpiChannel_Chan_DataTx, au8Page, NULL_PTR, 256u);
    return Spi_AsyncTransmit(SpiConf_SpiSequence_Seq_PageWrite); /* 立即返回 */
}

/* 完成回调（配置项 SpiSeqEndNotification 指向的函数）：中断上下文，只做轻量动作 */
volatile boolean bSeqDone = FALSE;
void Spi_EndFunctionalCall(void)
{
    bSeqDone = TRUE;                       /* 置标志，业务逻辑回任务里做 */
}
```

> [!TIP]
> **同步 vs 异步工程选型口诀**：**启动早期用同步，进 OS 后全异步**——`Spi_SyncTransmit` 不依赖中断，适合上电读 Flash/SBC ID；进周期任务后若滥用同步传输会直接拉爆任务 WCET 与看门狗；提交异步传输必须检查返回值是否为 `E_NOT_OK`（HW Unit 忙时按排队/重试策略处理）。

## 易错点与陷阱

1. **Sequence 忙时返回 E_NOT_OK 被忽略**：现象是"偶发丢一次发送"；原因是上一个序列还没传完又提交；对策：检查返回值+忙则重试/排队，别盲调。
2. **EB 缓冲生存期**：异步还没传完，上层把栈上数组返回/复用，发出垃圾数据；对策：EB 缓冲用静态分配，完成回调后才允许复用。
3. **SpiWriteIB 长度语义**：按配置的 BufferLength 拷贝，调用方给短了会补 DefaultData——把 0xFF 当真实数据发出去；对策：配置长度=真实报文长度，或改 EB。
4. **回调里做重活/再调 Spi API**：回调里同步等下一次传输或长循环，中断堆积、系统卡死；对策：回调只置事件，任务层消化。
5. **多 Job 序列的 CS 形态配错**：每个 Job 都"独立 CS"，跨 Job 命令被从机当作新命令；对策：序列内 Job 配 CS 连续/保持，仅最后一个释放。
6. **同步传输在运行期滥用**：阻塞几十 ms 的任务抖动、看门狗逼近；对策：同步只用于启动早期，运行期一律异步。

## 面试高频题

**Q1：为什么 MCAL Spi 要分 Channel / Job / Sequence 三级？**

<details>
<summary>点击展开参考答案与解析</summary>

为了把上层软件的业务命令精准对齐 SPI 硬件片选节奏：`SpiChannel` 对齐“喂数/收数的数据缓冲段（IB/EB）”；`SpiJob` 对齐“一次 CS 片选有效周期及对应 `SpiDevice` 波特率/极性相位”；`SpiSequence` 对齐“一次完整业务命令的异步调度单元”（如把发命令+收数据的多个 Job 编排在同一条 Sequence 下并保持 CS 连续）。

</details>

**Q2：IB（Internal Buffer）和 EB（External Buffer）怎么选？**

<details>
<summary>点击展开参考答案与解析</summary>

- **IB**：驱动内部管理静态数组，通过 `Spi_WriteIB`/`Spi_ReadIB` 拷贝数据，省心安全但受限于拷贝开销与静态长度，适合短命令与状态寄存器读写；
- **EB**：通过 `Spi_SetupEB` 直接传递上层数组指针，零拷贝且支持大块吞吐（如整页 Flash 烧写或大批传感器读取），但上层必须保证缓冲静态分配且在整条 Sequence 完成前不被覆盖；
- **混合常见配法**：命令头用 IB、大块 Payload 用 EB。

</details>

**Q3：`Spi_AsyncTransmit` 返回 `E_OK` 代表发送完成了吗？**

<details>
<summary>点击展开参考答案与解析</summary>

**不代表。** 返回 `E_OK` 仅代表 `HW Unit` 空闲且已受理本次调度请求（序列状态置为 `SPI_SEQ_PENDING`）；真正完成必须等待 `Spi_GetSequenceResult(Seq) == SPI_SEQ_OK` 或配置的完成回调 `SpiSeqEndNotification` 被触发。

</details>

**Q4：完成回调 `SpiSeqEndNotification` 里能干什么、不能干什么？**

<details>
<summary>点击展开参考答案与解析</summary>

该回调在硬件中断（或底层传输完成轮询）上下文执行：**能做**的只有置完成标志、递增统计计数、激活 OS 任务或发送事件；**严禁**阻塞等待、跑长耗时协议解析/日志打印，或在未确认重入安全与状态机切换时直接在回调内部死等/递归发起下一次 SPI 传输。

</details>

## 延伸

- [02-S32K-LPSPI](02-S32K-LPSPI.md) / [03-TC377-ASCLIN-SPI](03-TC377-ASCLIN-SPI.md)：三级结构落到的两套硬件；
- [MCAL第一课-从点灯到分层驱动](../../00-入门导读/01-MCAL第一课-从点灯到分层驱动.md)：配置生成流程的地基；
- [02-iLLD与MCAL的关系](../../../02-芯片与体系结构/2-L2进阶/TC377平台/资源与iLLD/02-iLLD与MCAL的关系.md)：MCAL Spi 实现底下那层；
- [03-中断优先级实践](../../../02-芯片与体系结构/2-L2进阶/TC377平台/中断系统/03-中断优先级实践.md)：水线中断优先级怎么定。

---

维护约定：笔记命名 `序号-主题.md`；真实截图放 `_images/`；流程/时序/状态/架构图统一以静态 SVG 存于本区 `_assets/svg/`（PlantUML 源码存 `_assets/puml/`），规范见 [图表规范与模板](../../../00-总览/图表规范与模板.md)。
