# 03-TC377-ASCLIN-SPI

> 一句话定位：理清 TC377 上专用 **QSPI（MCAL Spi 主力）** 与 **ASCLIN-SPI（仅 Master 的轻量补充）** 的分工边界，以及 ASCLIN "输入源选择"这个 S32K 上没有的配置坑。
> 等级：L2 ｜ 前置：[01-SPI时序](01-SPI时序.md)

## 原理

ASCLIN = **ASC/LIN/SPI 三合一串行接口**。英飞凌把三种串行协议的公共部分（引脚、16 字节 TX/RX FIFO、分数波特率发生器、中断）做进同一个模块，运行时只能以**一种模式**工作——这是外设资源复用的取舍：当片上专用 QSPI 通道紧张、又只需要低中速 **SPI Master** 通信时，可借用空闲 ASCLIN 充当轻量级 SPI 主站；代价是三协议互斥、**不支持 SPI Slave**，且配置容易与 UART/LIN 串台。

![ASCLIN 三合一：IOCR.ALTI 仅控制 RX/MISO 输入路由](../../_assets/svg/Spi-03-TC377-ASCLIN-SPI-01.svg)

### 与专用 QSPI 的关系（核心架构事实）

- **TC377 内置 5 个专用 QSPI 模块（QSPI0～QSPI4）**，支持 Master/Slave、高速全双工、硬件片选矩阵（SLSO）以及与 DMA 的深度配合；
- **英飞凌 TC3xx MCAL `Spi` 驱动运行在专用 QSPI 之上**，而非 ASCLIN；标准 AUTOSAR 工程中的 SPI 外设（SBC、EEPROM、外部 ADC、高边驱动等）首选 QSPI + MCAL `Spi`；
- **ASCLIN 的 SPI 模式仅作轻量补充**：① **仅支持 Master 模式，不支持 Slave 模式**（需要 SPI Slave 时必须使用 QSPI）；② 通常通过 iLLD（`IfxAsclin_Spi`）或 CDD 驱动使用，用于 QSPI 资源已占满时的低中速主站扩展。

> [!IMPORTANT]
> **TC377 SPI 外设选型铁律：`QSPI0～4` 是主力，`ASCLIN-SPI` 只是 Master 补充**
> 凡是标准 AUTOSAR MCAL `Spi` 驱动、高速器件或 **SPI Slave** 需求，硬件上**必须规划到专用 `QSPI0～4`**；`ASCLIN` 仅在 QSPI 通道紧张且只需低中速 **SPI Master** 时，以 iLLD/CDD 形式补位。

### 输入源选择（Input Multiplexing）

TC377 上**"引脚复用"和"输入信号选择"是两件事**：Port 模块把某引脚设为 ASCLIN 功能，只是把输出路径接上；输入方向还要在 ASCLIN 的输入控制寄存器（`IOCR.ALTI`）里声明"本模块的 RX/MISO 从几号脚进来"——同一个 ASCLIN 的输入可以来自多组可选引脚（板级布线自由），但配错就是"发得出收不到"。

> [!CAUTION]
> **跨平台移植最易踩的两颗雷：`IOCR.ALTI` 漏配 & `ASCLIN` 实例撞车**
> 1. S32K 上引脚复用通常同时接通输入，而 TC377 必须在 `ASCLIN.IOCR.ALTI`（或 `QSPI.PISEL`）里显式指定 RX/MISO 输入源，否则示波器看 MOSI/SCLK 正常、MISO 却永远读回全 `0`/`0xFF`；
> 2. 同一个 `ASCLINx` 模块不能同时跑 UART、LIN 与 SPI，严禁让 MCAL `Lin` 与自研 `ASCLIN-SPI` CDD 指向同一个硬件实例。

### TX/RX FIFO 与波特率/帧时序

- **16 字节 TX/RX FIFO**：TX 与 RX 各提供 **16 字节** FIFO，支持按 8/16/32 位宽读写（`TXFIFOCON.INW`/`RXFIFOCON.OUTW`）及水线中断（`INTLEVEL`），配合中断或 DMA 完成批量收发；
- **分数波特率与帧时序**：ASCLIN 使用预分频（`BITCON.PRESCALER`）、过采样（`BITCON.OVERSAMPLING`）与分数分频（`BRG.NUMERATOR`/`BRG.DENOMINATOR`）生成时钟，再通过 `FRAMECON` 中的前置（`LEAD`）、空闲（`IDLE`）、尾随（`STOP`）延迟字段调整片选与数据帧边沿时序。

## 双平台硬件单元对照

| 对照项 | TC377（ASCLIN-SPI，轻量补充） | TC377（QSPI0～4，MCAL Spi 主力） | S32K（LPSPI） |
|---|---|---|---|
| 模块定位 | ASC/LIN/SPI 三合一，模式互斥 | 5 个专用高速 SPI 外设 | 独立专用 SPI 外设 |
| 主/从支持 | **仅支持 Master，不支持 Slave** | Master / Slave 全支持 | Master / Slave 全支持 |
| AUTOSAR 落地 | 多以 iLLD（`IfxAsclin_Spi`）+ CDD 接入 | 英飞凌 TC3xx MCAL `Spi` 驱动底座 | NXP MCAL `Spi` / SDK / RTD 底座 |
| 输入路径 | 须配 `IOCR.ALTI` 输入源选择 | 须配 `PISEL` 输入源选择 | 引脚复用即输入（固定映射） |
| FIFO | TX/RX 各 16 字节 FIFO + 水线 | 硬件 TX/RX FIFO + BACON 控制字 + DMA | 4×32bit FIFO + 水线 + DMA |
| 片选 | SLSO 硬件片选或软件 GPIO | 多路 SLSO 硬件片选矩阵 | 命令字 PCS 位选 CS |

## 配置要点（ASCLIN-SPI vs MCAL Spi）

| 配置项 | 含义 | 典型值 / 落地方式 | 易错点 |
|---|---|---|---|
| 硬件外设选型 | 选 QSPI（MCAL Spi）还是 ASCLIN（CDD/iLLD） | 常规/Slave 必选 QSPI0～4；仅主站且缺口才用 ASCLIN | 误以为 TC377 没有 QSPI，或试图把 ASCLIN 配成 Slave |
| ASCLIN 实例与模式 | 选哪个 ASCLIN、以 SPI Master 模式初始化 | `IfxAsclin_Spi` / CDD 独占实例 | 同实例被 ASC/LIN 配置重复占用，后初始化的覆盖前者 |
| 输入源选择 | MISO 从哪个引脚进入模块 | 按 Port 分配核对 `IOCR.ALTI` | Port 配了复用却忘了选输入源：只发不收 |
| 帧与时钟时序 | `BRG`/`BITCON` 波特率与 `FRAMECON` LEAD/IDLE/STOP | 按从机手册换算 | 沿用 ASC 串口参数，导致时钟极性/相位或片选建立时间不足 |
| 时钟源 | ASCLIN 功能时钟（`CSR.CLKSEL`） | 与 Mcu 时钟树一致 | Mcu 降频后波特率跟着变，未联动校准 |
| 主/从角色 | **ASCLIN-SPI 仅支持 MASTER** | MASTER（Slave 改用 QSPI） | 需要从站时误选 ASCLIN，硬件根本不支持 |

## 代码示例

下面以 **MCAL `Spi` 标准接口（TC377 底层跑在 QSPI 之上）** 演示 `Spi_SyncTransmit` 与 `Spi_SetAsyncMode` 的合规用法；若需使用 ASCLIN-SPI，则在 CDD 内部调用 iLLD `IfxAsclin_Spi_exchange()` 并保持对外接口隔离。

```c
/* MCAL Spi 标准接口示例（TC377 底层为 QSPI0~QSPI4，S32K 底层为 LPSPI） */
static uint8 au8Cmd[1]  = {0x9Fu};              /* JEDEC-ID 命令 */
static uint8 au8IdRx[3];

Std_ReturnType Spi_ReadFlashId(void)
{
    /* 1) 同步阻塞传输：适合启动期读器件 ID，不依赖 Spi_SetAsyncMode */
    (void)Spi_WriteIB(SpiConf_SpiChannel_Chan_Cmd, au8Cmd);
    if (E_OK != Spi_SyncTransmit(SpiConf_SpiSequence_Seq_IdRead))
    {
        return E_NOT_OK;                        /* 失败：查输入源/片选/波特率/通道状态 */
    }
    (void)Spi_ReadIB(SpiConf_SpiChannel_Chan_IdRx, au8IdRx);

    /* 2) 异步传输模式切换（仅影响 Spi_AsyncTransmit，标准枚举为 POLLING / INTERRUPT） */
    /* 例如启动阶段无中断时用 SPI_POLLING_MODE（配合 Spi_MainFunction_Handling 轮询），
       进入运行期后切回 SPI_INTERRUPT_MODE 走中断/DMA 通知 */
    if (E_OK != Spi_SetAsyncMode(SPI_INTERRUPT_MODE))
    {
        return E_NOT_OK;                        /* 异步序列仍在传输中时不允许切换 */
    }
    return E_OK;
}
```

## 易错点与陷阱

1. **误把 ASCLIN 当 MCAL Spi 主力或用于 SPI Slave**：TC377 内置 5 个专用 QSPI 模块（QSPI0～4），MCAL `Spi` 跑在 QSPI 之上，而 ASCLIN-SPI 仅支持 Master；需要 Slave 或标准 MCAL Spi 应直接规划 QSPI。
2. **同一 ASCLIN 被三协议抢占**：现象是 LIN 突然收不到帧或 SPI 读数全 FF；原因是 ASC/LIN/SPI（如 MCAL Lin 与自定义 CDD）指向同一个 ASCLIN 实例；对策：维护全芯片 ASCLIN 实例分配表，一实例一协议。
3. **只发不收**：示波器看 MOSI/SCLK 有波形、MISO 读回全 0 或全 FF；原因是 `IOCR.ALTI` 输入源选择没指向实际引脚（Port 复用≠输入接通）；对策：逐一核对数据手册的引脚输入映射表。
4. **混淆 `Spi_SetAsyncMode` 枚举含义**：`Spi_SetAsyncMode` 的标准参数仅有 **`SPI_POLLING_MODE`** 与 **`SPI_INTERRUPT_MODE`**（`AUTOSAR_SWS_SPIHandlerDriver`），用于控制异步传输 `Spi_AsyncTransmit` 的完成机制，而非在同步/异步之间切换（且仅在 `SPI_LEVEL_DELIVERED == 2` 时提供）。
5. **Mcu 降频忘了联动 SPI 时钟**：改低 PLL 或 `fASCLIN`/`fQSPI` 分频后波特率与时序整体偏慢甚至超时；对策：波特率与 Mcu 时钟树联动评审。
6. **在 ASCLIN-SPI 中遗漏片选建立/保持延迟**：从机首字节丢失或末字节粘连；对策：按从机手册核对 `FRAMECON.LEAD`/`STOP`/`IDLE` 与 CPOL/CPHA 配置。

> [!TIP]
> **`Spi_SetAsyncMode` 的真实边界**：按 AUTOSAR SWS，`Spi_SetAsyncMode()` 仅在 `SPI_LEVEL_DELIVERED == 2` 时可用，合法参数仅有 `SPI_POLLING_MODE`（配合 `Spi_MainFunction_Handling`）与 `SPI_INTERRUPT_MODE`，它只控制异步传输 `Spi_AsyncTransmit` 的推进方式，且必须在无异步 Sequence 运行时才能切换。

## 面试高频题

1. **TC377 上 QSPI 和 ASCLIN-SPI 怎么选？**

<details>
<summary>点击展开参考答案与解析</summary>

TC377 内置 5 个专用 `QSPI`（`QSPI0～4`），支持高速 Master/Slave 且是英飞凌 TC3xx MCAL `Spi` 的标准硬件底座，常规量产和所有 Slave 场景都用 QSPI；`ASCLIN-SPI` 仅支持 Master，只适合在 QSPI 通道紧张时通过 iLLD/CDD 充当低中速主站补充。

</details>

2. **输入源选择（`IOCR.ALTI`）和 Port 引脚复用有什么区别？**

<details>
<summary>点击展开参考答案与解析</summary>

Port 复用管"引脚电气属性与输出路由归属"，输入源选择（ASCLIN 为 `IOCR.ALTI`，QSPI 为 `PISEL`）管"芯片内部把哪根脚的信号接进外设 RX/MISO 输入端"——两步都配对数据通路才通；S32K 上输入通常随引脚复用固定映射，因此从 S32K 移植到 TC377 时最容易漏配输入源选择。

</details>

3. **ASCLIN 三合一的好处与代价？**

<details>
<summary>点击展开参考答案与解析</summary>

好处是外设资源复用、引脚灵活（空闲单元可按板级需求充当 UART/LIN/SPI Master）；代价是三协议互斥、SPI 仅支持 Master，配置不当极易与 MCAL `Lin`/串口发生实例抢占。

</details>

4. **`Spi_SetAsyncMode` 的两个合法参数是什么？什么时候生效？**

<details>
<summary>点击展开参考答案与解析</summary>

依据 `AUTOSAR_SWS_SPIHandlerDriver`，参数类型为 `Spi_AsyncModeType`，仅有 `SPI_POLLING_MODE`（轮询模式，靠 `Spi_MainFunction_Handling` 推进）与 `SPI_INTERRUPT_MODE`（中断模式）；它只影响异步传输 `Spi_AsyncTransmit`，且仅在配置为 Level 2（同时支持同步与异步）且当前无异步序列在跑时允许切换。

</details>

## 延伸

- [01-SPI时序](01-SPI时序.md)：模式与全双工基础；
- [04-MCAL配置要点](04-MCAL配置要点.md)：MCAL Spi（TC377 QSPI / S32K LPSPI）之上的 Channel/Job/Sequence；
- [01-iLLD分层设计](../../../02-芯片与体系结构/2-L2进阶/TC377平台/资源与iLLD/01-iLLD分层设计.md)：ASCLIN-SPI 通过 CDD 封装时常用 iLLD（注：英飞凌 MCAL 与 iLLD 相互独立）；
- [01-CCU与时钟树](../../../02-芯片与体系结构/2-L2进阶/TC377平台/时钟系统/01-CCU与时钟树.md)：ASCLIN/QSPI 功能时钟来源。

---

维护约定：笔记命名 `序号-主题.md`；真实截图放 `_images/`；流程/时序/状态/架构图统一以静态 SVG 存于本区 `_assets/svg/`（PlantUML 源码存 `_assets/puml/`），规范见 [图表规范与模板](../../../00-总览/图表规范与模板.md)。
