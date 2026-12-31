# 01-SPI时序

> 一句话定位：把 SPI 的四根线、四种时钟模式、全双工本质一次讲透，之后读 LPSPI/ASCLIN 手册、配 MCAL Spi 模块时不再靠猜。
> 等级：L2 ｜ 前置：[MCAL第一课-从点灯到分层驱动](../../00-入门导读/01-MCAL第一课-从点灯到分层驱动.md)

> [!TIP]
> **30 秒建立核心直觉**：
> 新手调试 SPI 读取外部芯片（如 SBC / NorFlash）时常有两大困惑：**① 我只想“纯读” 1 个状态字节，为什么要硬往发送寄存器里塞一个无意义的 `0xFF`？ ② 线序全对，读回来却永远是 `0xFF`、全 `0x00` 或所有数据整体错移 1 bit？**
> **物理真相极简单**：SPI 主机与从机实质上是**两个首尾相连成闭环的移位寄存器**——时钟 `SCK` 只在主机“发送”时才跳变；不塞 `Dummy` 字节就没有时钟把从机数据推回来！而错移 1 bit 或全 `0xFF`，九成是因为 **CPOL/CPHA 时钟边沿撞上了数据切换沿**（或把 AUTOSAR 的 `SpiDataShiftEdge` 理解反了），抑或是 **CS 片选在多字节间隙中途拉高** 截断了从机状态机。

---

## 一、先建硅片物理直觉：为什么 SPI 天然是一个“移位寄存器闭环”？

**SPI（Serial Peripheral Interface）** 是一种**四线制全双工同步串行总线**：
- **`SCK`**（Serial Clock）：主机独占产生的同步时钟节拍；
- **`MOSI`**（Master Out Slave In）：主机发、从机收的数据线；
- **`MISO`**（Master In Slave Out）：从机发、主机收的数据线；
- **`CS / SS`**（Chip Select）：低有效（通常）片选信号，圈定一条命令的起止边界。

和 I2C 相比，SPI 没有设备地址广播、没有 ACK 应答位、也没有复杂的总线仲裁——全部通信节奏完全听命于主机打出的 `SCK` 脉冲，这正是它能轻松跑到 `10～50 MHz`、比 I2C 快一个数量级的物理原因。

![SPI 全双工：两个移位寄存器接成一个环](../../_assets/svg/Spi-01-SPI时序-01.svg)

死盯上面这张闭环拓扑图，两条铁律不用背就能直接推导出来：

1. **没有“纯发”，也没有“纯读”，只有“互换（Swap）”**：主机移位寄存器从高位（MSB `b7`）沿着 `MOSI` 往外吐 `1 bit`，同一拍 `SCK` 下，从机移位寄存器同步从 `MISO` 把 `s7` 推进主机低位（LSB `b0`）。`8` 拍过后，主从寄存器恰好完成一次 **1 字节对换**。
   - *推论 A（发必须收）*：哪怕你只想写控制字，硬件照样往主机 RX FIFO 里塞回 1 字节。如果软件“只写不读”，RX FIFO 很快溢出，后续真实回传数据直接丢失！
   - *推论 B（读必须发 Dummy）*：想让从机吐出寄存器状态，主机必须发送同等字节数的占位数据（常用 `0xFF` 或 `0x00`，对 Flash 器件常用 `0xFF` 防误判且更省电）来驱动 `SCK` 时钟。

---

## 二、撕开时序黑盒：CPOL / CPHA 四模式、波形采样与片选边界

### 1. CPOL 与 CPHA：两比特决定四张时序波形

- **`CPOL`（Clock Polarity，时钟极性）**：决定空闲（未发时钟脉冲）时 `SCK` 停在低电平（`0`）还是高电平（`1`）；
- **`CPHA`（Clock Phase，时钟相位）**：决定数据在每个周期的**第几个边沿被采样锁存**——`CPHA = 0` 在**第 1 个边沿采样**（CS 拉低前数据就得摆好，第 2 个边沿才切换下一位）；`CPHA = 1` 在**第 1 个边沿切换准备**，第 2 个边沿才稳定采样（相当于给慢速从机多留半拍建立时间）。

| 模式 | CPOL | CPHA | SCK 空闲 | 采样沿（锁存） | 切换沿（改变） | AUTOSAR `SpiShiftClockIdleLevel` / `SpiDataShiftEdge` | 典型应用与记忆口诀 |
| --- | :---: | :---: | :---: | :---: | :---: | --- | --- |
| **Mode 0** | `0` | `0` | **低** | **第 1 沿（上升）** | 第 2 沿（下降） | `LOW` / **`TRAILING`** | **最通用**：CS 拉低即给数，上升沿读数（如 `TCAN1145`、多数 Flash） |
| **Mode 1** | `0` | `1` | **低** | **第 2 沿（下降）** | 第 1 沿（上升） | `LOW` / **`LEADING`** | 先晃半拍再采，给从机留足准备窗口 |
| **Mode 2** | `1` | `0` | **高** | **第 1 沿（下降）** | 第 2 沿（上升） | `HIGH` / **`TRAILING`** | Mode 0 的时钟反相版 |
| **Mode 3** | `1` | `1` | **高** | **第 2 沿（上升）** | 第 1 沿（下降） | `HIGH` / **`LEADING`** | **覆盖另一半器件**：与 Mode 0 共同覆盖 90% 芯片（如 `TJA1145`） |

![SPI 模式 0（CPOL=0, CPHA=0）时序波形](../../_assets/svg/Spi-01-SPI时序-01-wave.svg)

![SPI 模式 3（CPOL=1, CPHA=1）时序波形](../../_assets/svg/Spi-01-SPI时序-02-wave.svg)

对照上面两张高频实战波形图可见：无论是 **Mode 0** 还是 **Mode 3**，最终稳态采样都落在 **上升沿（图中圆圈 `a` 处）**，区别在于 **Mode 0 空闲为低且第 1 沿直接采 `B7`，而 Mode 3 空闲为高且先走 1 个下降沿切换出 `B7` 再于上升沿采**。看从机芯片手册时，直接对照手册时序图里 `t_SU`（建立时间）/ `t_HD`（保持时间）标注在哪个边沿即可，无需凭空猜。

> [!WARNING]
> **AUTOSAR 配置第一大认知陷阱：`SpiDataShiftEdge` 指的是“切换沿”，不是“采样沿”！**
> 在 AUTOSAR `SWS_SPIHandlerDriver` 的 `SpiExternalDevice` 容器中，`SpiDataShiftEdge` 定义的是 **“数据在哪个边沿被移出/切换（Shift Edge）”**：
> - **`CPHA = 0`（Mode 0 / Mode 2）**：第 1 沿采样，**第 2 沿（`TRAILING`）才切换下一位** → 必须配 **`TRAILING`**（如 TI `TCAN1145`）；
> - **`CPHA = 1`（Mode 1 / Mode 3）**：**第 1 沿（`LEADING`）切换出数据**，第 2 沿采样 → 必须配 **`LEADING`**（如 NXP `TJA1145`）。
>
> **工程教训**：PIN2PIN 替换两款收发器或新调从机时若把 `LEADING` 和 `TRAILING` 理解反了，波形上会完美呈现 **“全体数据错移 1 bit”或“MISO 读值永远错乱”**！

### 2. 片选（CS）的三种控制形态与断帧风险

| 片选形态 | 谁来控制拉低/拉高 CS | 优缺点与时序特征 | 典型工程场景 |
| --- | --- | --- | --- |
| **硬件引擎片选**（`CS_VIA_PERIPHERAL_ENGINE`） | SPI 控制器硬件自动按寄存器参数拉放 | `t_CSS`/`t_CSH` 精度达纳秒级，CPU 零负担；但若不配连续位，字节/Job 间隙可能自动抬高 CS | 单帧定长寄存器访问、高速连续 DMA 传输 |
| **硬件连续保持片选**（`CONT` / `BACON.LAST`） | 控制器配合命令字按序列首尾保持 CS | 既保留硬件纳秒级精确建立/保持时间，又能跨多个 Channel/Job 保持 CS 低电平 | **MCAL 默认主力**：读 Flash（发命令+地址+收 256 B 数据必须同一 CS） |
| **软件 GPIO 片选**（`CS_VIA_GPIO` / 手动 `Dio`） | 驱动或应用软件通过 GPIO 电平拉放 | 引脚分配绝对灵活、不受硬件片选路数限制；但切换速度受总线/中断延迟影响 | 超多从机扩展、非标准拉低保持时间器件 |

**关键风险**：绝大多数 SPI NorFlash 和车用 SBC（如系统基础芯片）把 **“CS 上升沿”** 硬定义为 **“当前指令结束”**。如果多字节读命令在“命令字节”和“数据字节”之间 CS 偷偷弹起一个毛刺脉冲，从机状态机立刻复位作废——这就是 MCAL 里要用 Job/Sequence 统一托管 CS 保持策略的原因（详见 [04-MCAL配置要点](04-MCAL配置要点.md)）。

---

## 三、双平台硬件单元对照与 MCAL 时序配置要点

### 1. 主从时钟、波特率与双平台硬件底座（TC377 vs S32K）

主机产生 `SCK`，实际波特率由外设功能时钟分频得到。配置时钟前必须守住三条规则：**① 不超从机 `f_SCK(max)` 上限**（超了硬件不会报错，只会在接收端悄悄采样错误）；**② 核对 PCB 走线与隔离器件延迟**（高速下往返延迟可能吃掉半个周期导致建立时间违例）；**③ 核对分频粒度**（LPSPI 为整数分频，ASCLIN 支持小数分频，填工具的目标频率未必等于实际输出频率，务必回读验证）。

| 对照项 | TC377（`QSPI0～4` 主力 / `ASCLIN-SPI` 仅主站补充） | S32K（`LPSPI`） |
| --- | --- | --- |
| **模块定位** | **QSPI0～4** 为 5 个专用高速 SPI（MCAL `Spi` 底座）；ASCLIN 为三合一复用（仅 Master） | 独立专用的低功耗 LPSPI 外设（S32K14x 3 路，S32K3xx 4～6 路） |
| **时钟模式支持** | 4 模式齐备（`CPOL`/`CPHA` 独立控制位） | 4 模式齐备（`TCR.CPOL`/`CPHA`） |
| **TX / RX FIFO** | QSPI：4×32 bit TX/RX FIFO；ASCLIN：TX/RX 各 16 B FIFO | TX / RX 各 4×32 bit FIFO（S32K1/K3），支持 Watermark 水线 |
| **片选与保持** | QSPI 硬件 SLSO 矩阵 + `BACON` 控制字（`LAST` 位保片选）；ASCLIN 硬件 SLSO 或 GPIO | `TCR.CIN`/`CONT`/`PCS` 控制连续保持 + `CCR` 延迟参数 |
| **波特率时钟源** | 经 CCU 产生 `fQSPI`/`fASCLIN` 后按整数/分数分频 | K1 查 `SCG`/`PCC`，K3 查 `MC_CGM` 后整数分频 |
| **主从角色支持** | QSPI 支持 Master/Slave；ASCLIN **仅 Master** | Master / Slave 全支持 |

### 2. AUTOSAR MCAL `Spi` 时序核心配置速查表

在 EB tresos / DaVinci 中，决定时序波形的参数主要落在 **`SpiExternalDevice`**（对应器件电气特性）与 **`SpiChannel`**（对应数据格式与占位值）中：

| 配置项（SWS 标准名） | 所在容器 | 含义与合法枚举 | 常见默认/典型值 | 现场高频易错点 |
| --- | --- | --- | --- | --- |
| **`SpiShiftClockIdleLevel`** | `SpiExternalDevice` | `CPOL`：空闲时 `SCK` 电平（`LOW` / `HIGH`） | `LOW`（Mode 0/1） | 与从机空闲电平不符，首个时钟沿就反相 |
| **`SpiDataShiftEdge`** | `SpiExternalDevice` | `CPHA`：数据**切换沿**（`TRAILING`=Mode 0/2，`LEADING`=Mode 1/3） | `TRAILING`（Mode 0） | **最容易和“采样沿”搞反**，导致数据整体错位 1 bit |
| **`SpiBaudrate`** | `SpiExternalDevice` | 期望 `SCK` 频率（Hz） | `1000000`～`10000000` | 受硬件分频粒度限制，实际频率可能有偏差且不可超从机上限 |
| **`SpiTransferStart`** | `SpiChannel` | 先发高位还是低位（`MSB` / `LSB`） | `MSB` | 配反导致收发字节全部位镜像（`0x80` 变成 `0x01`） |
| **`SpiDefaultData`** | `SpiChannel` | 当 `SrcDataBufferPtr == NULL_PTR` 时自动填充发送的 Dummy 值 | `0xFFu` | 纯读时忘了配成 `0xFF`/`0x00`，把随机默认字节当命令发出 |
| **`SpiCsSelection`** | `SpiExternalDevice` | 片选驱动模式（`CS_VIA_PERIPHERAL_ENGINE` / `CS_VIA_GPIO`） | 按硬件设计选 | 多 Job 序列配成每帧自动弹起 CS，把多字节命令拦腰截断 |
| **`SpiTimeClk2Cs`** | `SpiExternalDevice` | 末个 `SCK` 沿到 `CS` 释放的保持时间（秒，关联 `t_CSH`） | 按从机手册 `≥ t_CSH` | 设成 `0` 导致高速器件最后一位还没锁存 CS 就被拉高 |

---

## 四、四步渐进式实战代码（从裸机踩坑到 AUTOSAR `Spi_SetupEB` 异步量产）

按“**① 裸机只写不读踩坑 → ② 裸机合规 SwapByte → ③ MCAL `IB` 同步启动读 → ④ AUTOSAR `Spi_SetupEB` 零拷贝异步量产写法**”四步演进：

```c
#include "Std_Types.h"
#include "Spi.h"

/* ============================================================================
 * 第 1 步（反面教材）：只写 TX 不读 RX + 没等移位结束就提前抬高 CS
 * ============================================================================ */
void BadSpi_WriteOnly(uint8 cmd)
{
    Spi_CsLow();
    SpiHw->TDATA = cmd;
    /* 致命错 1：只等 TXE（发送缓冲空），此时最后 1 字节还在移位器里往外挪，根本没发完！ */
    while (0u == (SpiHw->SR & SPI_SR_TXE)) { }
    Spi_CsHigh();   /* 灾难：在 SCK 第 5 拍时直接拉高 CS，强行掐断通信！ */
    /* 致命错 2：从未读取 SpiHw->RDATA，连续发几次后 RX FIFO 溢出并锁死新数据接收！ */
}

/* ============================================================================
 * 第 2 步（裸机基础合规）：严格成对“发送+等待 RXNE+读取 RDATA”的 SwapByte
 * ============================================================================ */
uint8 SafeBare_SwapByte(uint8 txByte)
{
    while (0u == (SpiHw->SR & SPI_SR_TXE)) { /* 1. 等待发送缓冲空 */ }
    SpiHw->TDATA = txByte;                   /* 2. 写入即触发 8 拍 SCK 移位 */
    while (0u == (SpiHw->SR & SPI_SR_RXNE)) { /* 3. 等 RXNE 置位——只有收满 8 bit 才真发完！ */ }
    return (uint8)(SpiHw->RDATA & 0xFFu);    /* 4. 必读 RDATA 取回字节并清除标志防溢出 */
}

uint8 SafeBare_ReadSlaveStatus(void)
{
    uint8 statusVal;
    Spi_CsLow();
    (void)SafeBare_SwapByte(0x05u);          /* 发命令字节：返回值无意义但必须消费清标志 */
    statusVal = SafeBare_SwapByte(0xFFu);    /* 发 0xFF Dummy 换取 8 拍时钟推回状态字 */
    Spi_CsHigh();                            /* 此时所有 SCK 均已稳妥停拍，安全拉高 CS */
    return statusVal;
}

/* ============================================================================
 * 第 3 步（MCAL 启动期同步写法）：IB 内部缓冲 + Spi_SyncTransmit（不依赖 OS/中断）
 * ============================================================================ */
static const Spi_DataBufferType s_IdCmd[1] = {0x9Fu}; /* NorFlash JEDEC-ID 命令 */
static Spi_DataBufferType       s_IdRx[3];

Std_ReturnType McuEarly_ReadFlashIdSync(uint8 *pOutId)
{
    Std_ReturnType retVal = E_NOT_OK;

    if (NULL_PTR != pOutId)
    {
        /* 适用于启动早期（中断与 OS 未就绪）；缺点是会拷贝数据到驱动内部 IB 且阻塞 CPU */
        if (E_OK == Spi_WriteIB(SpiConf_SpiChannel_Chan_IdCmd, s_IdCmd))
        {
            if (E_OK == Spi_SyncTransmit(SpiConf_SpiSequence_Seq_ReadId))
            {
                if (E_OK == Spi_ReadIB(SpiConf_SpiChannel_Chan_IdRx, s_IdRx))
                {
                    pOutId[0] = s_IdRx[0];
                    pOutId[1] = s_IdRx[1];
                    pOutId[2] = s_IdRx[2];
                    retVal = E_OK;
                }
            }
        }
    }
    return retVal;
}

/* ============================================================================
 * 第 4 步（AUTOSAR 量产级异步零拷贝）：Spi_SetupEB + Spi_AsyncTransmit + 状态机
 * ============================================================================ */
#define SPI_FLASH_PAGE_BYTES  (256u)

/* 必须使用静态持久区缓冲！异步发送期间，硬件 DMA/中断 ISR 持续读取此内存 */
static Spi_DataBufferType s_PageTxBuf[SPI_FLASH_PAGE_BYTES];
static Spi_DataBufferType s_PageRxBuf[SPI_FLASH_PAGE_BYTES];

Std_ReturnType AppSpi_StartReadFlashPageAsync(uint32 flashAddr)
{
    Std_ReturnType retVal = E_NOT_OK;
    static Spi_DataBufferType s_CmdHdr[4];

    /* 1) 只有空闲/上一轮结束时才允许准备缓冲并提交，防止覆盖正在 DMA 传输的数组 */
    if (SPI_SEQ_PENDING != Spi_GetSequenceResult(SpiConf_SpiSequence_Seq_ReadPage))
    {
        s_CmdHdr[0] = 0x03u;
        s_CmdHdr[1] = (uint8)((flashAddr >> 16) & 0xFFu);
        s_CmdHdr[2] = (uint8)((flashAddr >> 8)  & 0xFFu);
        s_CmdHdr[3] = (uint8)(flashAddr & 0xFFu);

        /* Channel 1（命令头）：仅发不收 → DesDataBufferPtr 传 NULL_PTR */
        if (E_OK == Spi_SetupEB(SpiConf_SpiChannel_Chan_ReadCmd,
                                s_CmdHdr, NULL_PTR, 4u))
        {
            /* Channel 2（数据段）：纯读不发 → SrcDataBufferPtr 传 NULL_PTR，
               驱动自动重复发送 Channel 配置项 SpiDefaultData (0xFF) 产生时钟！ */
            if (E_OK == Spi_SetupEB(SpiConf_SpiChannel_Chan_PageData,
                                    NULL_PTR, s_PageRxBuf, SPI_FLASH_PAGE_BYTES))
            {
                /* Job 内两个 Channel 共享同一 CS 保持策略，一气呵成读完 256 字节 */
                retVal = Spi_AsyncTransmit(SpiConf_SpiSequence_Seq_ReadPage);
            }
        }
    }
    return retVal;
}

boolean AppSpi_IsPageReadReady(const Spi_DataBufferType **ppOutBuf)
{
    boolean isReady = FALSE;

    if ((NULL_PTR != ppOutBuf) &&
        (SPI_SEQ_OK == Spi_GetSequenceResult(SpiConf_SpiSequence_Seq_ReadPage)))
    {
        *ppOutBuf = s_PageRxBuf;
        isReady = TRUE;
    }
    return isReady;
}
```

> [!CAUTION]
> **`Spi_SetupEB` 异步编程两条不可触碰的高压红线**：
> 1. **严禁把函数栈上的局部数组传给 `Spi_SetupEB`**：`Spi_AsyncTransmit()` 会在几微秒内立刻返回，底层水线中断或 DMA 在接下来的几毫秒内才会真正去读/写你传入的指针。一旦把栈数组 `uint8 localBuf[64]` 塞进 `Spi_SetupEB`，函数退出栈帧被回收后，SPI 控制器就会发出全乱码并把后续调用栈覆盖崩溃！
> 2. **多字节连续命令严禁在 Job 之间释放 CS**：像第 4 步“先发 4 字节读命令+地址，再收 256 字节数据”，若分成两个 Job 却未配 CS 连续保持，从机在命令字节后收到 CS 上升沿就会立刻终止本次读命令，返回一串全 `0xFF`。

---

## 五、易错点与陷阱速查表

| 常见陷阱 | 真实触发现象与后果 | 正确避坑做法 |
| --- | --- | --- |
| **1. `SpiDataShiftEdge` 配反** | 读数固定全 `0xFF`、`0x00` 或全部字节精准错位 `1 bit` | 牢记它是**切换沿**：Mode 0/2 配 **`TRAILING`**，Mode 1/3 配 **`LEADING`**；示波器抓四线核实 |
| **2. 只发不读导致 RX FIFO 溢出** | 连续发写命令后突然丢中断或后续读操作错位 | 裸机封装成“发 1 字节必读 1 字节”的 `Swap`；MCAL 用 `NULL_PTR` 丢弃不需要的 RX 时驱动会自动消费 FIFO |
| **3. 硬件 CS 中途自动释放** | 读 NorFlash 命令发出去了，读回字节全 `0xFF` | 在 MCAL Job 中正确配置硬件连续保持（`CONT`/`BACON.LAST`）或改 `CS_VIA_GPIO` |
| **4. 栈数组配合 `Spi_SetupEB` 异步发** | 偶发乱码、踩坏栈帧导致 HardFault / Trap | EB 缓冲一律用 `static` 全局或永久内存池，且通过 `SPI_SEQ_PENDING` 防并发踩踏 |
| **5. 波特率超从机上限或 MSB/LSB 反** | 低速正常、高速偶发错数；或数据呈现位镜像（`0x80` ↔ `0x01`） | 降到手册 `f_SCK(max)` 一半先验证；发 `0xA5` 非对称测试字快速抓出位序/相位错 |
| **6. 多从机共用 MISO 脚未呈高阻** | 某一从机未选通时仍驱动 MISO，拉垮整条总线通信 | 确认每个从机 `CS=1` 时 MISO 确为三态（Hi-Z），否则加三态缓冲门隔离或上拉 |

> [!TIP]
> **示波器 / 逻辑分析仪三步排障黄金法则**：
> 只要 SPI 不通，先别急着逐行看代码，直接抓 **`CS`、`SCK`、`MOSI`、`MISO`** 四条线放大第一个字节：
> ① 看 **`CS` 拉低期间 `SCK` 空闲电平和总脉冲数**（是不是 8 的整数倍，中途 `CS` 有没有异常弹高）；
> ② 看 **MOSI 第一个跳变沿与 SCK 第一个采样沿的对齐关系**（确认主机发出的模式是否与从机手册一致）；
> ③ 看 **MISO 上有没有真正吐出非全高/非全低的跳变**（能分辨出“从机压根没回”还是“回对了但主机采偏了”）。

---

## 六、面试高频题（先独立思考，再点开核对解析）

**Q1：SPI 四种时钟模式（Mode 0～3）怎么最快记住？在 AUTOSAR MCAL 里对应的参数为什么容易配反？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **快速记忆法**：`CPOL` 决定 `SCK` 空闲电平（`0` 低、`1` 高）；`CPHA` 决定**第几个边沿采样**（`0` 第 1 沿采、`1` 第 2 沿采）。其中 **Mode 0**（空闲低、上升沿采）与 **Mode 3**（空闲高、上升沿采）覆盖了 90% 以上的工业与车规器件，Mode 2 和 Mode 1 分别是它们的时钟反相版。
2. **AUTOSAR 避坑点**：MCAL `SpiExternalDevice` 里的配置项 **`SpiDataShiftEdge`** 定义的是**数据切换沿（Shift Edge）**而非采样沿！因此 `CPHA = 0`（第 1 沿采样、第 2 沿切换）要配 **`TRAILING`**；`CPHA = 1`（第 1 沿切换、第 2 沿采样）才配 **`LEADING`**——比如把 TJA1145（Mode 1/3 常见 `LEADING`）换成 TCAN1145（Mode 0 `TRAILING`）时就必须同步修改该参数。

</details>

**Q2：为什么说 SPI 天然是全双工？想用 SPI 实现“只读不写”该怎么做？**

<details>
<summary>点击展开参考答案与解析</summary>

- **全双工本质**：主机和从机内部的移位寄存器通过 `MOSI` 和 `MISO` 首尾相接构成一个闭环。时钟 `SCK` 每跳一拍，两边同时向对方移出 `1 bit` 并从对方移入 `1 bit`，所以主机发送 1 字节必然同时收到 1 字节，不存在物理上的半双工或单向读。
- **“只读”实现**：主机必须发送同等长度的 **Dummy 占位字节**（通常 `0xFF` 或 `0x00`）来产生 `SCK` 节拍把从机数据“推”出来。在 AUTOSAR MCAL 中使用 `Spi_SetupEB(Chan, NULL_PTR, rxBuf, len)` 时，只要将 `SrcDataBufferPtr` 设为 `NULL_PTR`，驱动便会自动使用该通道配置的 **`SpiDefaultData`**（如 `0xFF`）作为 Dummy 数据发出去，非常简洁高效。

</details>

**Q3：为什么裸机写 SPI 时“只等发送缓冲空（TXE）就拉高 CS”会出严重 Bug？**

<details>
<summary>点击展开参考答案与解析</summary>

因为大多数硬件 SPI 控制器都带有**发送缓冲（TX FIFO / TDR）与移位寄存器（Shift Register）两级结构**。`TXE` 置位只代表“数据刚从 TX FIFO 搬进移位寄存器”，此时 8 个 bit 可能才刚刚发出第 1 位甚至还没开始发！如果立刻拉高 `CS`，就会在通信进行到一半时把从机直接踢出选通态。正确做法是等待 **`RXNE`（接收非空，说明 8 拍已走完）或硬件传输完成标志（如 LPSPI `TCF` / QSPI `PT`）** 之后再释放 `CS`。

</details>

**Q4：SPI 与 I2C、UART 在车载硬件选型上如何取舍？**

<details>
<summary>点击展开参考答案与解析</summary>

- **SPI**：速率极高（`10～50 MHz`）、硬件简单全双工、无地址与 ACK 开销，但需要 4 根线且每增加一个从机通常要多一根 `CS` 引脚，适合高吞吐或实时控制类片外器件（如 NorFlash、高边驱动器、多通道 SBC、IMU/ADC）；
- **I2C**：仅需 2 根线（SCL/SDA）、原生支持多从机寻址与硬件 ACK 应答，但半双工且速率通常只有 `100 kHz～1 MHz`，适合引脚紧张的低速板级器件（温湿度传感器、RTC、小型 EEPROM）；
- **UART**：异步通信无需时钟线、适合点对点低速日志调试或通过 LIN 收发器接车内单线低成本子节点。

</details>

**Q5：SPI 物理层本身没有 ACK 应答位，车规应用靠什么保证它的通信可靠性？**

<details>
<summary>点击展开参考答案与解析</summary>

主要靠**三层防御**：① **时序合规层**：严格匹配 `CPOL/CPHA`、不超 `f_SCK(max)`、配置足够的 `SpiTimeClk2Cs` 建立/保持延时及连续 CS 保持；② **上层协议校验层**：在帧格式里加入命令回声、长度校验、CRC8/CRC16 校验码或写后回读校验（Read-Back Verify，例如 SBC 寄存器配置完必须回读确认写入成功）；③ **驱动监控层**：开启控制器 RX 溢出/TX 下溢/超时监控并在错误时上报 Dem/Det。

</details>

---

## 七、延伸

- [02-S32K-LPSPI](02-S32K-LPSPI.md)：时序参数落到 NXP 的 FIFO 与水线；
- [03-TC377-ASCLIN-SPI](03-TC377-ASCLIN-SPI.md)：英飞凌专用 QSPI 与 ASCLIN-SPI 的分工及输入源选择；
- [04-MCAL配置要点](04-MCAL配置要点.md)：Channel → Job → Sequence 三级结构与 IB/EB 同步异步的完整展开；
- [MCAL第一课-从点灯到分层驱动](../../00-入门导读/01-MCAL第一课-从点灯到分层驱动.md)：本时序如何被包进 MCAL 统一门面；
- [01-CCU与时钟树](../../../02-芯片与体系结构/2-L2进阶/TC377平台/时钟系统/01-CCU与时钟树.md)：波特率的时钟从哪来。

---

维护约定：笔记命名 `序号-主题.md`；真实截图放 `_images/`；流程/时序/状态/架构图统一以静态 SVG 存于本区 `_assets/svg/`（PlantUML 源码存 `_assets/puml/`），规范见 [图表规范与模板](../../../00-总览/图表规范与模板.md)。
