# 01-profile与CRC

> 一句话定位：E2E 端到端保护的本质是"用 CRC 抓内容损坏、用计数器抓丢失/重复/乱序、用 Data ID 抓张冠李戴"——因为 CAN/Com 的 CRC 只覆盖总线那一段，覆盖不了发送方内存到接收方内存的整条拷贝链。
> 等级：L2 ｜ 前置：[从一个刹车失灵的故事说起-功能安全全景](../../00-入门导读/01-从一个刹车失灵的故事说起-功能安全全景.md)、[ASIL与安全机制](../../1-L1基础/ISO-26262基础/01-ASIL与安全机制.md)

## 核心概念

### 动机：为什么 Com/CAN 的 CRC 不够

一条信号从发送方 SWC 到接收方 SWC，要经过一大串"无人看守"的环节：发送方 SWC 内存 → RTE 拷贝 → Com 打包（信号池→I-PDU）→ PduR 路由 → CanIf/Can 驱动 → 总线传输 → 接收 Can 驱动 FIFO → Com 解包写信号池 → RTE → 接收方 SWC 内存。中间还有网关转发、缓冲区复用。**CAN 帧的 15 位 CRC 只保护"总线那一段"**（见 [05 区 CAN 帧格式](../../../05-汽车网络通讯/1-L1基础/CAN/协议原理/01-帧格式.md)），前后每一段内存拷贝、每一次调度延迟、每一个网关路由表项，都是 CRC 管不到的地方。

ISO 26262-6 附录 D 把通信失效模式列得很直白，E2E 逐条对号：

| 失效模式 | 直觉场景（总线 CRC 都"通过"） | E2E 对策 |
|---|---|---|
| 损坏 corruption | RAM 位翻转、缓冲被踩，拷贝时数据坏了 | CRC 校验 |
| 重复 repetition | 接收侧任务延迟，把上一帧又处理一遍 | 计数器不增长 → 判重复 |
| 丢失 loss | 接收 FIFO 溢出丢了一帧 | 计数器跳变超出容忍窗 → 判丢失 |
| 延迟 delay | 调度积压，老数据晚到 | 计数器落后期望值过多 |
| 乱序 sequence | 网关双路由/队列重排 | 计数器回退 → 判乱序 |
| 伪装/错插 masquerading/insertion | 路由错、报文 ID 冲突，把别人的数据当成这份 | Data ID 参与 CRC |

端到端保护的覆盖范围，一张图看懂"端"在哪：

![E2E 保护端到端覆盖范围示意图](../../_assets/svg/E2E保护-01-profile与CRC-01.svg)

### 三件武器：CRC / Counter / Data ID

- **CRC**：对（Data ID + 长度 + 计数器 + 数据）整体计算校验码，随数据传输；收方重算比对。抓"内容坏了"。
- **Counter**：发送方每发一帧 +1（回绕）；收方维护期望值，并允许一个"容忍窗口"（如丢了 2 帧内不报错）。新值等于期望 → 正常；比期望旧 → 重复/乱序；跳太远 → 丢失。**容忍窗口的存在是噪声（偶发丢帧）与故障（持续异常）的分界**，窗口大小按安全机制的 FTTI 论证。
- **Data ID**：给每条受保护报文一个唯一标识，通常**不随报文传输、隐式参与 CRC 计算**（P01/P02/P05/P06/P11/P22 隐式；而 P04/P07 的 32-bit Data ID 以及 P01/P11 Nibble 模式的 4-bit Nibble 则**显式随帧传输**）。收发双方各按配置取值：如果这条数据被"张冠李戴"（路由错、错插成别的报文），双方用的 Data ID 对不上，CRC 必然失败。

## 详解

### AUTOSAR CP R22-11 E2E Profile 完整选型矩阵

Profile 是 AUTOSAR `PRS_E2EProtocol` / `SWS_E2ELibrary` 预定义的保护字段打包格式。选型时必须同时看 **CRC 检错能力（汉明距）、计数器位宽与回绕值、Data ID 传递方式、动态长度支持、总线吞吐开销及规范生命周期状态**：

| Profile | CRC 算法与多项式 | Counter 位宽与回绕 | Data ID 宽度与模式 | 长度字段与最大负载 | 典型总线场景 | R22-11 状态与选型建议 |
|---|---|---|---|---|---|---|
| **P01** | CRC-8-SAE-J1850 (`0x1D`, 8-bit) | 4 bit (`0..14`，`0xF` 保留无效，14→0) | 16 bit 隐式（`BOTH`/`ALT`/`LOW`）或 `NIBBLE`（高 4 bit 显式） | 无随帧长度（定长，≤ 30 B / 240 bit） | 经典 CAN 8 B、LIN | **已弃用（Deprecated）** → 新项目改用 **P11** |
| **P02** | CRC-8H2F (`0x2F`, 8-bit) | 4 bit (`0..15`，15→0) | 8 bit × 16 项 `DataIDList`（按 Counter 轮换，隐式） | 无随帧长度（定长，≤ 256 B） | 经典 CAN / CAN-FD | **已弃用（Deprecated）** → 新项目改用 **P22** |
| **P04** | **CRC-32P4** (`0xF4ACFB13`, 32-bit) | 16 bit (`0..65535`，65535→0) | 32 bit **显式**（随 12 B 固定头发送，Big-Endian） | 16 bit 动态长度（12 B ～ 4096 B） | 车载以太网 / SOME/IP、FlexRay、大型 CAN-FD | **现行推荐**（变长中大报文 ≤ 4 KB） |
| **P05** | **CRC-16-CCITT** (`0x1021`, 16-bit) | 8 bit (`0..255`，255→0) | 16 bit **隐式**（无 List；CRC 末尾追加 Low+High 字节） | 无随帧长度（3 B 头：2B CRC-LE + 1B Counter，≤ 4096 B） | **CAN-FD 定长帧（8～64 B）**、FlexRay | **现行推荐**（定长 CAN-FD 黄金标准） |
| **P06** | **CRC-16-CCITT** (`0x1021`, 16-bit) | 8 bit (`0..255`，255→0) | 16 bit **隐式**（无 List；CRC 末尾追加 High+Low 字节（大端）） | 16 bit 动态长度（5 B 头：2B CRC + 2B Len + 1B Cnt，≤ 4096 B） | CAN-FD / FlexRay / 以太网变长中帧 | **现行**（需要动态长度但不想付 P04 的 12 B 头开销） |
| **P07** | **CRC-64-ECMA** (`0x42F0E1EBA9EA3693`, 64-bit) | 32 bit (`0..2^32-1`) | 32 bit **显式**（随 20 B 固定头发送，Big-Endian） | 32 bit 动态长度（20 B ～ 4 MB 级） | 车载以太网 / SOME/IP、ADAS 传感器大流 | **现行推荐**（超大数据流与高频帧防回绕） |
| **P11** | CRC-8-SAE-J1850 (`0x1D`, 8-bit) | 4 bit (`0..14`，`0xF` 无效，14→0) | 16 bit `BOTH`（全隐式）或 12 bit `NIBBLE`（低字节隐式+高 4 bit 显式） | 无随帧长度（定长，≤ 30 B / 240 bit） | 经典 CAN 8 B、LIN | **现行推荐**（P01 的标准替代，原生接入 `E2E_SM`） |
| **P22** | CRC-8H2F (`0x2F`, 8-bit) | 4 bit (`0..15`，15→0) | 8 bit × 16 项 `DataIDList`（按 Counter 轮换，隐式） | 无随帧长度（定长，≤ 256 B） | 经典 CAN 8 B、定长 CAN-FD | **现行推荐**（P02 的标准替代，原生接入 `E2E_SM`） |

> 规范核对要点（依据 **AUTOSAR CP R22-11 `PRS_E2EProtocol` / `SWS_E2ELibrary`**）：
> 1. **P05 与 P06 均使用 `CRC-16-CCITT (0x1021)`**，而 **CRC-32P4 (`0xF4ACFB13`) 属于 P04**（切勿误记 P06 使用 CRC-32）；
> 2. **P01/P11 的 4-bit Counter 有效范围仅为 `0..14`**（`0x0F` 为保留/非法值），因此 `14` 的下一帧直接回绕到 `0`；而 P02/P22 的 4-bit Counter 为 `0..15`；
> 3. **P01/P02 已被 R20-11/R22-11 标记弃用**，主要原因是历史状态码未统一对接通用状态机 `E2E_SM`；存量项目仍大量可见 P01/P02，新架构一律优先选 **P11/P22（经典 CAN 8 B）、P05（CAN-FD 定长）、P04/P07（以太网变长）**。

P02/P22 的 16 项 Data ID List 值得多看一眼：16 个表项按计数值轮换取用——同一报文在第 0 帧和第 1 帧用的 Data ID 不同，即使静态路由错误或偶发帧对齐，后续计数器变化也会立即暴露错插/伪装（masquerading）；代价是收发两端配置必须严格同版本（注意 E2E 无密钥，防的是功能安全领域的偶然错插而非信息安全领域的恶意伪造 spoofing，抗恶意攻击必须叠加 SecOC）。

![P02 8 字节布局与 CRC-8H2F 计算输入](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch04-1.svg)

> 图：Offset=0 时 P02 8 字节报文布局（Data[0] 为 CRC-8H2F、Data[1] 低 4 位为 Counter）及 DataIDList[Counter] 参与 CRC 复算范围（来源：[《AutoSAR CP开发学习资料》第4章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-4-章-E2E-端到端保护)）

### 三大主流 CRC 算法参数与 Data ID 隐式追加机制

不同 Profile 的 CRC 不仅多项式不同，**初值、输入/输出反转（RefIn/RefOut）、最终异或（XorOut）和字节序**全部严格绑定，任何一个参数写反都会导致"肉眼看数据完全一致，台架 CRC 100% 失败"：

| 参数项 | CRC-8-SAE-J1850（P01 / P11） | CRC-16-CCITT（P05 / P06） | CRC-32P4（P04） |
|---|---|---|---|
| 多项式（Normal） | `0x1D` ($x^8+x^4+x^3+x^2+1$) | `0x1021` ($x^{16}+x^{12}+x^5+1$) | `0xF4ACFB13`（AUTOSAR 优选高汉明距多项式） |
| AUTOSAR Crc API | `Crc_CalculateCRC8()` | `Crc_CalculateCRC16()` | `Crc_CalculateCRC32P4()` |
| 规范初值 / 异或 | 标准 API 初值 `0xFF`、异或 `0xFF`；**P01/P11 内部调用传 `Start=0xFF, IsFirstCall=FALSE` 且末尾再异或 `0xFF`**（等效初值 `0x00`、无最终异或） | 初值 `0xFFFF`，**最终异或 `0x0000`（无异或）** | 初值 `0xFFFFFFFF`，最终异或 `0xFFFFFFFF` |
| 位反转 RefIn/RefOut | `FALSE / FALSE` | `FALSE / FALSE` | `TRUE / TRUE`（反射算法） |
| 报文中 CRC 字节序 | 单字节（1 B） | **P05 为 Little-Endian（低字节在前）**；P06 为 Big-Endian | Big-Endian（4 B） |
| Data ID 参与方式 | 置于用户数据**之前**或按模式参与（隐式 / Nibble） | **隐式追加在报文所有字节之后：P05 先 Low 后 High（小端）；P06 先 High 后 Low（大端）** | **显式写入 12 B 帧头**并作为帧头字节参与 CRC |

**为什么 P05 不把 Data ID 发上总线，却依然能抓"路由错/伪装"？**
以 P05（`Offset = 0`，`Length = 8 B`）为例，线上发送的 8 字节布局为：`[CRC_Lo, CRC_Hi, Counter, Payload_0..4]`——总线上**完全看不到 Data ID**。计算 CRC-16-CCITT 时，发送端把 `Data[2..7]`（含 Counter 与 5 B 负载）送入 CRC 引擎后，**继续向同一个 CRC 寄存器追加 2 个本地配置字节：`DataID_Low = DataID & 0xFF`、`DataID_High = (DataID >> 8) & 0xFF`**。

**数值推演（已用 C11 验证）**：
- 设 `Counter = 0x01`，`Payload = {0x11, 0x22, 0x33, 0x44, 0x55}`，发送端配置的 `DataID = 0x1234`（追加 `{0x34, 0x12}`）：
  - 计算得 `CRC = 0x4FF2` → 按 P05 小端序写入报文头：`Data[0] = 0xF2`，`Data[1] = 0x4F`。
- 假设网关路由表出错，把该帧误投递给期望 `DataID = 0x1235`（仅相差 1 bit！）的接收端：
  - 接收端按本地配置追加 `{0x35, 0x12}` 重算得 `CRC = 0x7CC3 ≠ 0x4FF2` → 立即检出 `E2E_P05STATUS_ERROR` 并拒收！
- 收益：**零字节总线带宽开销**，却同时保护了通信矩阵映射、PduR 路由表和网关转发路径。

### C11 工程实现：CRC-16-CCITT 与 P05 隐式 Data ID 校验示例

下面给出符合 AUTOSAR `SWS_E2ELibrary` P05 字节序（小端 CRC 写入 + 跳过 CRC 2 字节 + 末尾追加 `DataID_Lo` 后 `DataID_Hi`）的独立 C11 实现骨架，可直接用于上位机台架测试向量对齐或底层自检验证：

```c
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* AUTOSAR Crc_CalculateCRC16 (CRC-16-CCITT-FALSE):
 * Poly = 0x1021, Init = 0xFFFF, RefIn = false, RefOut = false, XorOut = 0x0000
 */
static uint16_t e2e_crc16_ccitt_update(const uint8_t *data, size_t len,
                                       uint16_t start_val, bool is_first_call)
{
    uint16_t crc = is_first_call ? 0xFFFFU : start_val;

    for (size_t i = 0U; i < len; ++i) {
        crc ^= (uint16_t)((uint16_t)data[i] << 8U);
        for (uint8_t bit = 0U; bit < 8U; ++bit) {
            if ((crc & 0x8000U) != 0U) {
                crc = (uint16_t)((uint16_t)(crc << 1U) ^ 0x1021U);
            } else {
                crc = (uint16_t)(crc << 1U);
            }
        }
    }
    return crc;
}

/* AUTOSAR SWS_E2ELibrary Profile 05 CRC 计算:
 * - offset_bits 必须为 8 的整数倍，byte_offset = offset_bits / 8
 * - 跳过 Data[byte_offset .. byte_offset + 1] 两字节 CRC 域
 * - 依次覆盖前段字节、Counter 与后段负载，最后隐式追加 DataID_Low 与 DataID_High
 */
static uint16_t e2e_p05_compute_crc(const uint8_t *buf, uint16_t length,
                                    uint16_t offset_bits, uint16_t data_id)
{
    const uint16_t byte_offset = (uint16_t)(offset_bits / 8U);
    uint16_t crc = 0xFFFFU;

    if ((buf == NULL) || (length < 3U) || ((byte_offset + 3U) > length)) {
        return 0U;
    }

    if (byte_offset > 0U) {
        crc = e2e_crc16_ccitt_update(buf, byte_offset, 0xFFFFU, true);
        crc = e2e_crc16_ccitt_update(&buf[byte_offset + 2U],
                                     (size_t)(length - byte_offset - 2U),
                                     crc, false);
    } else {
        crc = e2e_crc16_ccitt_update(&buf[2U], (size_t)(length - 2U),
                                     0xFFFFU, true);
    }

    /* 隐式追加 16-bit DataID：先低字节（LSB），后高字节（MSB） */
    const uint8_t data_id_bytes[2] = {
        (uint8_t)(data_id & 0xFFU),
        (uint8_t)((data_id >> 8U) & 0xFFU)
    };
    crc = e2e_crc16_ccitt_update(data_id_bytes, 2U, crc, false);
    return crc;
}

/* P05 打包校验示例：写入 Counter 与小端序 CRC，并验证收端一致性 */
static bool e2e_p05_self_test_vector(void)
{
    uint8_t frame[8] = {0x00U, 0x00U, 0x01U, 0x11U, 0x22U, 0x33U, 0x44U, 0x55U};
    const uint16_t crc = e2e_p05_compute_crc(frame, 8U, 0U, 0x1234U);

    /* P05 CRC 在帧中按 Little-Endian 存储 */
    frame[0] = (uint8_t)(crc & 0xFFU);        /* 0xF2 */
    frame[1] = (uint8_t)((crc >> 8U) & 0xFFU);/* 0x4F */

    const uint16_t rx_crc_ok  = e2e_p05_compute_crc(frame, 8U, 0U, 0x1234U);
    const uint16_t rx_crc_bad = e2e_p05_compute_crc(frame, 8U, 0U, 0x1235U);
    return (crc == 0x4FF2U) && (rx_crc_ok == crc) && (rx_crc_bad != crc);
}
```

### 收方判定逻辑直觉

收到一帧：① 先核对 CRC（含 Data ID、Counter，以及 P04/P06/P07 的 Length 等字段）→ 错则判 `ERROR`（数据损坏）；② 再按模运算计算计数器差值 `DeltaCounter = (RxCounter - LastValidCounter) mod (MaxCounter + 1)`（天然覆盖 14→0、15→0 或 255→0 回绕）：`DeltaCounter == 1` 判 `OK` 并推进；`1 < DeltaCounter <= MaxDeltaCounter` 判 `OKSOMELOST`（曾丢失但仍在容忍窗内，仍可用并推进）；`DeltaCounter == 0` 判 `REPEATED`（重复）；其余超窗跳变或回退均统一归入 `WRONGSEQUENCE`（乱序或连续丢失超窗，AUTOSAR E2E 规范并无独立的"持续丢失"状态码）。只有检查通过（并经 `E2E_SM` 状态机确认），数据才交给应用。**CRC 过了不代表能信——计数器不过同样拒收**，很多初学者只盯 CRC。

### AUTOSAR 集成变体（配置细节回链 07 区）

E2E 在 AUTOSAR 里有三种挂法，原理相同、位置不同：

1. **E2E Transformer（RTE 侧）**：配置生成，SWC 无感，保护覆盖 RTE 拷贝链——当前推荐姿势；
2. **Com 内嵌 E2E**：保护挂在 [Com](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/01-Com.md) 的 I-PDU 收发路径上，覆盖信号池打包/解包段；
3. **应用手调 E2E 库**：SWC 或 CDD 里显式调 `E2E_PxxProtect/Check`，最灵活也最容易漏。

网关转发受保护 I-PDU 时注意：PduR 原样透传则保护连续；一旦重新组包/换 Profile，必须在网关处"先验后重造"，否则网关自己就成了保护盲区。

### 与 SecOC 的分工（一句话版）

E2E 防**随机失效**（CRC+计数器，无密钥，坏了能发现）；SecOC 防**蓄意攻击**（MAC 用密钥算，攻击者伪造不出来，Freshness 防重放）。两者常共存于同一条安全报文——SecOC 的栈与配置见 [07 区加密栈 SecOC 配置](../../../07-AUTOSAR架构/3-L3高级/加密栈/02-SecOC配置.md)，攻击侧全景见本区 [SecOC](../SecOC/README.md)。

## 易错点与陷阱

1. **"CAN 帧有 CRC，不用 E2E"**：现象——评审通过一个安全报文方案只有 CAN CRC；原因——CAN CRC 只覆盖总线段，SWC↔Com 的多次内存拷贝、调度延迟、网关路由全裸奔；对策——ASIL 要求通信保护的信号按 ISO 26262-6 附录 D 逐条对失效模式加 E2E。
2. **容忍窗口配 0**：现象——偶发一次丢帧/调度抖动就报 E2E 错误，产线误报泛滥；原因——把容忍窗口理解成"严格性"，其实它区分偶发噪声与持续故障；对策——按 FTTI 与丢帧率统计配 1～2 帧容忍，错误处理分"瞬时/持续"两档。
3. **Data ID 两端不一致或高低字节顺序写反**：现象——新 ECU 一上线，收方 CRC 全错；原因——通讯矩阵版本错位，或手写上位机/测试脚本把 P05 的 `DataID_Low` 与 `DataID_High` 追加顺序写反、或把 P05 小端 CRC 写成了大端；对策——Data ID 由系统描述统一生成下发，联调用标准测试向量先行对齐。
4. **复位后计数器失配**：现象——发送 ECU 复位后收方连续报乱序/重复；原因——发送方计数器清零、接收方期望值还停在旧值；对策——启动阶段设计重同步（首帧容忍/复位通知报文），或借助 `E2E_SM` 窗口在可控时间内重新收敛。
5. **保护挂错层，链路仍有裸奔段**：现象——SWC 里手调 E2E 库，但 Com 信号池与 RTE 拷贝仍在保护圈外；原因——只保护了"应用层副本"，端点没放真正两端；对策——优先 E2E Transformer 放 RTE/Com 一侧，让保护圈覆盖整条拷贝链（配置见 07 区）。
6. **新项目沿用已弃用的 P01/P02 或混淆 P04/P06 规范**：现象——集成 `E2E_SM` 时发现旧版 P01 状态码映射不兼容，或误按 32-bit CRC 去解析 P06；原因——沿用老项目模板未对照 R22-11 `PRS_E2EProtocol`；对策——新项目定长 CAN 选 P11/P22、定长 CAN-FD 选 P05、变长帧选 P06/P04/P07。

## 面试高频题

**Q：CAN 报文自带 CRC，为什么还要 E2E 保护？**
答：CAN 的 CRC 只覆盖总线传输这一段；从发送方 SWC 内存经 RTE、Com 打包、调度、网关路由到接收方 SWC 内存，中间每一次拷贝都可能位翻转/踩内存，还可能丢失、重复、延迟、乱序——这些都在帧 CRC 的保护范围之外。E2E 把保护端点放在两端应用门口，用 CRC+计数器+Data ID 对整条链路兜底，对应 ISO 26262-6 附录 D 的通信失效模式。

**Q：E2E 靠什么发现丢帧和重复帧？**
答：靠计数字段。发送方每帧计数器+1，接收方维护 `LastValidCounter` 并按模运算计算差值 `DeltaCounter = (RxCounter - LastValidCounter) mod (MaxCounter + 1)`（注意 P01/P11 模 15、`0xF` 无效，P02/P22 模 16，P05/P06 模 256）：`DeltaCounter == 1` 正常推进；`1 < DeltaCounter <= MaxDeltaCounter` 表示曾丢失但仍在容忍窗内；`DeltaCounter == 0` 判重复；其余回退或超窗跳变均归入 `WRONGSEQUENCE`。CRC 本身发现不了"内容完好但来得不对"的帧，计数器才是抓时序失效的武器。

**Q：Profile 1/11、Profile 5 和 Profile 4/7 有什么差别，怎么选型？**
答：P01（已弃用）及其现行替代 P11 面向经典 CAN 8 B 定长小帧：CRC-8-SAE-J1850 (`0x1D`)、4 位计数器（`0..14`）、16 位隐式/Nibble Data ID、无长度字段；P05 面向 CAN-FD 定长帧（≤4096 B）：CRC-16-CCITT (`0x1021`)、8 位计数器、16 位隐式 Data ID、3 字节固定头；P04/P07 面向车载以太网/SOME-IP 动态大帧：显式 32 位 Data ID 与动态长度，其中 P04 用 CRC-32P4 (`0xF4ACFB13`) + 16 位计数器（12 B 头，≤4 KB），P07 用 CRC-64 + 32 位计数器（20 B 头，MB 级数据流）。选型看四条：是否动态长度、最大帧长、计数器防回绕速率与带宽开销。

**Q：P05 的 Data ID 根本不发到总线上，怎么就能发现路由错误或伪装帧？**
答：P05 计算 CRC-16-CCITT 时，在覆盖完 Counter 与负载字节后，会按"先低字节、后高字节"把本地配置的 16-bit Data ID 隐式送入 CRC 引擎。若网关路由错把报文 A 送到报文 B 的接收通道，收发两端使用的 Data ID 不同，即使载荷字节 100% 一致，重算出的 16-bit CRC 也必然失配，从而以零总线带宽代价拦截错插。

**Q：E2E 和 SecOC 有什么区别？**
答：目标不同——E2E 防"自己坏"（随机失效：位翻转、丢失、乱序），用 CRC+计数器，无密钥，失效是概率事件；SecOC 防"有人弄坏你"（攻击），用密钥算 MAC 做认证、Freshness 防重放，攻击是意图事件。安全报文常两者叠加：SecOC 保"真"，E2E 保"全与序"。

## 延伸

- [ASIL与安全机制](../../1-L1基础/ISO-26262基础/01-ASIL与安全机制.md)：E2E 作为安全机制在概念链 TSR 层的出处；
- [07 区 Com 模块](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/01-Com.md)：信号池/I-PDU 打包——E2E 保护圈要盖住的那段；
- [05 区 CAN 帧格式](../../../05-汽车网络通讯/1-L1基础/CAN/协议原理/01-帧格式.md)：帧 CRC 字段与覆盖范围，理解"总线段"的边界；
- [07 区 SecOC 配置](../../../07-AUTOSAR架构/3-L3高级/加密栈/02-SecOC配置.md) 与 [Csm-CryIf-Crypto](../../../07-AUTOSAR架构/3-L3高级/加密栈/01-Csm-CryIf-Crypto.md)：与 E2E 共存的认证侧栈实现；
- [07 区 内存栈 冗余与CRC](../../../07-AUTOSAR架构/2-L2进阶/内存栈/03-冗余与CRC.md)：另一类 CRC 场景（存储完整性），对比着看 CRC 的用法差异。
