# 01-profile与CRC

> 一句话定位：E2E 端到端保护的本质是"用 CRC 抓内容损坏、用计数器抓丢失/重复/乱序、用 Data ID 抓张冠李戴"——因为 CAN/Com 的 CRC 只覆盖总线那一段，覆盖不了发送方内存到接收方内存的整条拷贝链。
> 等级：L2 ｜ 前置：[从一个刹车失灵的故事说起-功能安全全景](../../00-入门导读/01-从一个刹车失灵的故事说起-功能安全全景.md)、[ASIL与安全机制](../../1-L1基础/ISO-26262基础/01-ASIL与安全机制.md)

> [!TIP]
> **30 秒建立核心直觉**：
> 很多工程师误以为“CAN 帧自带 15 位 CRC，所以总线传数据本身就是安全的”。其实 CAN CRC **只管从发送控制器到接收控制器的那一小段物理铜线**！
> 从发送方 SWC 内存拷贝给 RTE/Com、进出邮箱队列、穿过网关路由表，再到接收方任务调度解包——这前后两段全在 CAN CRC 视野之外的“无人区”。**E2E（End-to-End）** 就像给敏感快递在发货仓库门口贴上 **火漆封条（CRC）+ 流水号（Counter）+ 暗藏收件码（Data ID）**，直到收货仓库拆箱时才核验，整条拷贝链任何一处出错都能一网打尽。

---

## 一、先建直觉：CAN 帧自带 CRC，为什么安全报文还要套一层 E2E？

### 1. 撕开“无人区”：端到端的“端”到底在哪里？

一条车控信号（如“刹车助力请求”）从发送方 SWC 到接收方 SWC，要经历一长串无人看守的软件与硬件接力：

```
Tx SWC 内存 → RTE 拷贝 → Com 打包（信号池→I-PDU）→ PduR 路由 → CanIf/Can 驱动
    → [ CAN 总线（仅这段受帧 CRC 保护） ]
    → 接收 Can FIFO → Com 解包 → RTE → Rx SWC 内存
```

中间还常穿插网关转发、OS 任务抢占延迟与缓冲区复用。**CAN 帧的 15 位 CRC 只保护“总线那一段”**（见 [05 区 CAN 帧格式](../../../05-汽车网络通讯/1-L1基础/CAN/协议原理/01-帧格式.md)），内存位翻转、指针踩踏、网关路由错表项、任务卡死导致的旧数据重复，CAN 控制器都会微笑着给出“帧 CRC 校验通过”。下面这张图一眼看穿盲区所在：

![E2E 保护端到端覆盖范围示意图](../../_assets/svg/E2E保护-01-profile与CRC-01.svg)

### 2. 六大通信失效模式与 E2E “三件武器”精确对号

ISO 26262-6 附录 D 把通信失效模式列得十分直白，E2E 用 **CRC / Counter / Data ID** 逐条精准打击：

| 失效模式 | 直觉场景（总线 CRC 都“通过”） | E2E 对策 |
|---|---|---|
| **损坏（Corruption）** | RAM 位翻转、缓冲被踩，拷贝时数据坏了 | **CRC 校验** |
| **重复（Repetition）** | 接收侧任务延迟或发送卡死，把上一帧又处理一遍 | **计数器不增长 → 判重复** |
| **丢失（Loss）** | 接收 FIFO 溢出或路由丢包少了一帧 | **计数器跳变超出容忍窗 → 判丢失** |
| **延迟（Delay）** | 调度积压，老数据晚到 | **计数器落后期望值过多** |
| **乱序（Sequence）** | 网关双路由/队列重排导致前后颠倒 | **计数器回退或超窗 → 判乱序** |
| **伪装/错插（Masquerading/Insertion）** | 路由错、报文 ID 冲突，把别人的数据当成这份 | **Data ID 参与 CRC** |

三件武器的分工一句话记牢：

- **CRC**：对 `(Data ID + 长度 + 计数器 + 数据)` 整体计算校验码并随帧发出；收方重算比对，专抓“**内容坏了**”。
- **Counter**：发送方每发一帧 `+1`（模回绕）；收方维护期望值并允许一个“容忍窗口”（如丢 1～2 帧内仍可接受）。**容忍窗口是区分偶发总线噪声与持续通信故障的分界线**，窗口上限必须按 FTTI 论证。
- **Data ID**：给每条受保护报文一个唯一标识。多数 Profile（P01/P02/P05/P06/P11/P22）将其**隐式参与 CRC 计算而不占用总线字节**（P04/P07 的 32-bit Data ID 以及 P01/P11 Nibble 模式的 4-bit Nibble 则**显式随帧传输**）。一旦报文被网关张冠李戴，双方本地 Data ID 对不上，CRC 必败。

---

## 二、撕开 Profile 黑盒：AUTOSAR R22-11 八大 Profile 与 CRC 参数细节

### 1. AUTOSAR CP R22-11 E2E Profile 完整选型矩阵

Profile 是 AUTOSAR `PRS_E2EProtocol` / `SWS_E2ELibrary` 预定义的保护字段打包格式。选型必须同时看 **CRC 检错能力、Counter 位宽与回绕值、Data ID 传递方式、动态长度支持、总线开销与规范生命周期**：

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

> [!IMPORTANT]
> **AUTOSAR CP R22-11 `PRS_E2EProtocol` 三个高频踩坑细节**：
> 1. **P05 与 P06 均使用 `CRC-16-CCITT (0x1021)`**，而 **`CRC-32P4 (0xF4ACFB13)` 属于 P04**（切勿误记 P06 使用 CRC-32）；
> 2. **P01/P11 的 4-bit Counter 有效范围仅为 `0..14`**（`0x0F` 为保留/非法值），因此 `14` 的下一帧直接回绕到 `0`；而 P02/P22 的 4-bit Counter 为 `0..15`；
> 3. **P01/P02 已被 R20-11/R22-11 标记弃用**，主要原因是历史状态码未统一对接通用状态机 `E2E_SM`；存量项目仍大量可见 P01/P02，新架构一律优先选 **P11/P22（经典 CAN 8 B）、P05（CAN-FD 定长）、P04/P07（以太网变长）**。

P02/P22 的 16 项 `DataIDList` 值得多看一眼：16 个表项按计数值轮换取用——同一报文在第 0 帧和第 1 帧用的 Data ID 不同，即使静态路由错误或偶发帧对齐，后续计数器变化也会立即暴露错插/伪装（masquerading）。（注意 E2E 无密钥，防的是功能安全领域的偶然错插而非信息安全领域的恶意伪造 spoofing，抗恶意攻击必须叠加 SecOC。）

![P02 8 字节布局与 CRC-8H2F 计算输入](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch04-1.svg)

> 图：Offset=0 时 P02 8 字节报文布局（Data[0] 为 CRC-8H2F、Data[1] 低 4 位为 Counter）及 DataIDList[Counter] 参与 CRC 复算范围（来源：[《AutoSAR CP开发学习资料》第4章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-4-章-E2E-端到端保护)）

### 2. 三大主流 CRC 算法参数与 P05 隐式 Data ID 数值推演

不同 Profile 的 CRC 不仅多项式不同，**初值、输入/输出反转（RefIn/RefOut）、最终异或（XorOut）和字节序**全部严格绑定，任何一个参数写反都会导致“肉眼看数据完全一致，台架 CRC 100% 失败”：

| 参数项 | CRC-8-SAE-J1850（P01 / P11） | CRC-16-CCITT（P05 / P06） | CRC-32P4（P04） |
|---|---|---|---|
| 多项式（Normal） | `0x1D` ($x^8+x^4+x^3+x^2+1$) | `0x1021` ($x^{16}+x^{12}+x^5+1$) | `0xF4ACFB13`（AUTOSAR 优选高汉明距多项式） |
| AUTOSAR Crc API | `Crc_CalculateCRC8()` | `Crc_CalculateCRC16()` | `Crc_CalculateCRC32P4()` |
| 规范初值 / 异或 | 标准 API 初值 `0xFF`、异或 `0xFF`；**P01/P11 内部调用传 `Start=0xFF, IsFirstCall=FALSE` 且末尾再异或 `0xFF`**（等效初值 `0x00`、无最终异或） | 初值 `0xFFFF`，**最终异或 `0x0000`（无异或）** | 初值 `0xFFFFFFFF`，最终异或 `0xFFFFFFFF` |
| 位反转 RefIn/RefOut | `FALSE / FALSE` | `FALSE / FALSE` | `TRUE / TRUE`（反射算法） |
| 报文中 CRC 字节序 | 单字节（1 B） | **P05 为 Little-Endian（低字节在前）**；P06 为 Big-Endian | Big-Endian（4 B） |
| Data ID 参与方式 | 置于用户数据**之前**或按模式参与（隐式 / Nibble） | **隐式追加在报文所有字节之后：P05 先 Low 后 High（小端）；P06 先 High 后 Low（大端）** | **显式写入 12 B 帧头**并作为帧头字节参与 CRC |

**为什么 P05 不把 Data ID 发上总线，却依然能抓“路由错/伪装”？**
以 P05（`Offset = 0`，`Length = 8 B`）为例，线上发送的 8 字节布局为：`[CRC_Lo, CRC_Hi, Counter, Payload_0..4]`——总线上**完全看不到 Data ID**。计算 CRC-16-CCITT 时，发送端把 `Data[2..7]`（含 Counter 与 5 B 负载）送入 CRC 引擎后，**继续向同一个 CRC 寄存器追加 2 个本地配置字节：`DataID_Low = DataID & 0xFF`、`DataID_High = (DataID >> 8) & 0xFF`**。

**数值推演（已用 C11 验证）**：
- 设 `Counter = 0x01`，`Payload = {0x11, 0x22, 0x33, 0x44, 0x55}`，发送端配置的 `DataID = 0x1234`（追加 `{0x34, 0x12}`）：
  - 计算得 `CRC = 0x4FF2` → 按 P05 小端序写入报文头：`Data[0] = 0xF2`，`Data[1] = 0x4F`。
- 假设网关路由表出错，把该帧误投递给期望 `DataID = 0x1235`（仅相差 1 bit！）的接收端：
  - 接收端按本地配置追加 `{0x35, 0x12}` 重算得 `CRC = 0x7CC3 ≠ 0x4FF2` → 立即检出 `E2E_P05STATUS_ERROR` 并拒收！
- 收益：**零字节总线带宽开销**，却同时保护了通信矩阵映射、PduR 路由表和网关转发路径。

---

## 三、渐进式 C11 实战：从“只验 CRC 的假 E2E”到“Profile 05 + 模运算窗口”

### 第 1 步（反面教材）：只验裸 CRC 且不防 Counter 冻结/回退

```c
#include <stdbool.h>
#include <stdint.h>

/* 反面教材：只算 Payload 的裸 CRC，既不追加 DataID，也不检查 Counter 递进！ */
bool Bad_CheckFrameOnlyCrc(const uint8_t frame[8], uint16_t (*calc_crc)(const uint8_t *, uint16_t))
{
    uint16_t rx_crc = (uint16_t)(((uint16_t)frame[0] << 8U) | frame[1]); /* 错把 P05 小端当大端！ */
    uint16_t local_crc = calc_crc(&frame[2], 6U);

    /* 致命漏洞：
     * 1. 未隐式追加 DataID，邻近报文路由错位也校验通过；
     * 2. 完全不看 frame[2] (Counter)，发送任务死锁反复发同一帧旧数据，收端照单全收！ */
    return (rx_crc == local_crc);
}
```

### 第 2 步（AUTOSAR SWS_E2ELibrary P05 标准实现）：CRC-16-CCITT + 隐式 Data ID 校验向量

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

### 第 3 步：收方状态判定与模运算窗口（CRC 过了不代表能信！）

收到一帧后，接收方严格按两段判据处理：① 先核对 CRC（含 Data ID、Counter，以及 P04/P06/P07 的 Length 等字段）→ 错则直接判 `ERROR`；② CRC 通过后，按模运算计算计数器差值 `DeltaCounter = (RxCounter - LastValidCounter) mod (MaxCounter + 1)`（天然覆盖 `14→0`、`15→0` 或 `255→0` 回绕）：

| 判定条件 | E2E 状态码 | 含义与处理动作 |
|---|---|---|
| CRC 校验失败 | `ERROR` | 内容/DataID 损坏，直接丢弃，不更新 `LastValidCounter` |
| `DeltaCounter == 1` | `OK` | 连续正常到达，推进 `LastValidCounter` 并交付数据 |
| `1 < DeltaCounter <= MaxDeltaCounter` | `OKSOMELOST` | 曾丢失少量帧但仍在容忍窗内，推进 `LastValidCounter` 并交付 |
| `DeltaCounter == 0` | `REPEATED` | 发送/接收停滞重复帧，拒绝当作新鲜数据交付 |
| `DeltaCounter > MaxDeltaCounter` 或回退 | `WRONGSEQUENCE` | 乱序或连续丢失超窗（AUTOSAR 规范并无独立“持续丢失”码） |

> [!WARNING]
> **初学者两大误区**：① **“CRC 过了就行”**：如果不按 `DeltaCounter` 与通用状态机 `E2E_SM` 拦截 `REPEATED` / `WRONGSEQUENCE`，发送任务卡死反复重传旧扭矩值也能蒙混过关；② **“容忍窗 `MaxDeltaCounter` 设成 0 最安全”**：设成 0 会导致任何一次偶发单帧丢失或轻度调度抖动直接报警降级，产线误报泛滥——应按 FTTI 与总线丢帧率统计合理配置 `1～2` 帧容忍，并用 `E2E_SM` 窗口计数区分“瞬时噪声”与“持续失联”。

---

## 四、AUTOSAR 集成挂点、网关策略与 SecOC 分工

### 1. AUTOSAR 三种集成方式对比

E2E 在 AUTOSAR 里有三种挂法，原理相同、保护端点不同：

1. **E2E Transformer（RTE 侧）**：配置工具自动生成，SWC 代码无感，保护圈完整覆盖 RTE 拷贝链——**当前量产首选姿势**；
2. **Com 内嵌 E2E**：保护挂在 [Com](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/01-Com.md) 的 I-PDU 收发路径上，覆盖信号池打包/解包段；
3. **应用手调 E2E 库**：SWC 或 CDD 里显式调 `E2E_PxxProtect/Check`，最灵活但也最容易漏保 RTE 拷贝段。

> [!CAUTION]
> **网关转发与挂载层次两条硬防线**：
> 1. **网关转发受保护 I-PDU 时**：若 `PduR` 原样透传字节流则端到端保护连续；**一旦网关需要解包重组成新报文或切换 Profile，必须在网关内部“先执行收端 E2E Check，再重新 Protect”**，绝不允许只拆包重组不复算，否则网关自己就成了黑洞盲区；
> 2. **防止挂载点过深导致保护圈缩水**：切忌只把 E2E 库放在远离 RTE 的底层驱动里，否则 `SWC ↔ RTE ↔ Com` 内存拷贝依旧处于裸奔状态。

### 2. 与 SecOC 的分工（一句话版）

E2E 防**随机失效**（CRC + 计数器，无密钥，坏了能发现）；SecOC 防**蓄意攻击**（MAC 用密钥算，攻击者伪造不出来，Freshness 防重放）。两者常共存于同一条安全报文——SecOC 的栈与配置见 [07 区加密栈 SecOC 配置](../../../07-AUTOSAR架构/3-L3高级/加密栈/02-SecOC配置.md)，攻击侧全景见本区 [SecOC](../SecOC/README.md)。

---

## 五、易错点与陷阱速查表

| # | 常见误区 / 现场故障 | 根因分析 | 工程对策 |
|---|---|---|---|
| 1 | **"CAN 帧有 CRC，不用 E2E"** | CAN CRC 只覆盖物理总线段，SWC↔Com 的多次内存拷贝、调度延迟与网关路由全裸奔 | ASIL 要求通信保护的信号按 ISO 26262-6 附录 D 逐条对失效模式加 E2E |
| 2 | **容忍窗口 `MaxDeltaCounter` 配 0** | 把容忍窗口误当成“严格性”，导致偶发单次丢帧或任务抖动即触发故障误报 | 按 FTTI 与丢帧率统计配 1～2 帧容忍，配合 `E2E_SM` 区分“瞬时/持续”故障 |
| 3 | **Data ID 两端不一致或高低字节序写反** | 通信矩阵版本错位，或上位机脚本把 P05 的 `DataID_Low`/`DataID_High` 追加顺序、小端 CRC 字节序写反 | Data ID 由 ARXML 统一生成下发，联调前先用标准测试向量对齐（如 `0x4FF2`） |
| 4 | **ECU 复位后计数器失配** | 发送方重启计数器清零，接收方 `LastValidCounter` 还停在旧值，连续报 `REPEATED`/`WRONGSEQUENCE` | 启动阶段设计重同步策略，或借助 `E2E_SM` 窗口在可控时间内重新收敛 |
| 5 | **保护挂错层，链路仍有裸奔段** | 仅在底层 CDD 或某段局部函数调 E2E，导致 Com 信号池与 RTE 拷贝处于保护圈外 | 优先启用 **E2E Transformer** 放 RTE/Com 边界，让保护圈覆盖整条拷贝链 |
| 6 | **新项目沿用已弃用的 P01/P02 或混淆 P04/P06** | 集成 `E2E_SM` 时发现旧版 P01 状态映射不兼容，或误按 32-bit CRC 去解析 P06 | 对照 R22-11 `PRS_E2EProtocol`：定长 CAN 选 **P11/P22**、定长 CAN-FD 选 **P05**、变长帧选 **P06/P04/P07** |

---

## 六、面试高频题（先独立思考，再点开核对解析）

**Q1：CAN 报文自带 CRC，为什么还要 E2E 保护？**

<details>
<summary>点击展开参考答案与解析</summary>

CAN 的 15 位 CRC 只覆盖总线物理传输这一段；从发送方 SWC 内存经 RTE、Com 打包、调度、网关路由到接收方 SWC 内存，中间每一次拷贝都可能位翻转或踩内存，还可能丢失、重复、延迟、乱序——这些都在帧 CRC 的保护范围之外。E2E 把保护端点放在两端应用门口，用 `CRC + Counter + Data ID` 对整条链路兜底，对应 ISO 26262-6 附录 D 的通信失效模式。

</details>

**Q2：E2E 靠什么发现丢帧和重复帧？**

<details>
<summary>点击展开参考答案与解析</summary>

靠计数字段。发送方每帧计数器 `+1`，接收方维护 `LastValidCounter` 并按模运算计算差值 `DeltaCounter = (RxCounter - LastValidCounter) mod (MaxCounter + 1)`（注意 P01/P11 模 15、`0xF` 无效，P02/P22 模 16，P05/P06 模 256）：`DeltaCounter == 1` 正常推进；`1 < DeltaCounter <= MaxDeltaCounter` 表示曾丢失但仍在容忍窗内；`DeltaCounter == 0` 判重复；其余回退或超窗跳变均归入 `WRONGSEQUENCE`。CRC 本身发现不了“内容完好但来得不对”的帧，计数器才是抓时序失效的武器。

</details>

**Q3：Profile 1/11、Profile 5 和 Profile 4/7 有什么差别，怎么选型？**

<details>
<summary>点击展开参考答案与解析</summary>

P01（已弃用）及其现行替代 P11 面向经典 CAN 8 B 定长小帧：CRC-8-SAE-J1850 (`0x1D`)、4 位计数器（`0..14`）、16 位隐式/Nibble Data ID、无长度字段；P05 面向 CAN-FD 定长帧（≤ 4096 B）：CRC-16-CCITT (`0x1021`)、8 位计数器、16 位隐式 Data ID、3 字节固定头；P04/P07 面向车载以太网/SOME-IP 动态大帧：显式 32 位 Data ID 与动态长度，其中 P04 用 CRC-32P4 (`0xF4ACFB13`) + 16 位计数器（12 B 头，≤ 4 KB），P07 用 CRC-64 + 32 位计数器（20 B 头，MB 级数据流）。选型看四条：是否动态长度、最大帧长、计数器防回绕速率与带宽开销。

</details>

**Q4：P05 的 Data ID 根本不发到总线上，怎么就能发现路由错误或伪装帧？**

<details>
<summary>点击展开参考答案与解析</summary>

P05 计算 CRC-16-CCITT 时，在覆盖完 Counter 与负载字节后，会按“**先低字节、后高字节**”把本地配置的 16-bit Data ID 隐式送入 CRC 引擎。若网关路由错把报文 A 送到报文 B 的接收通道，收发两端使用的 Data ID 不同，即使载荷字节 100% 一致，重算出的 16-bit CRC 也必然失配，从而以零总线带宽代价拦截错插。

</details>

**Q5：E2E 和 SecOC 都是“校验”，它们什么关系？**

<details>
<summary>点击展开参考答案与解析</summary>

目标不同——**E2E 防“自己坏”**（随机失效：位翻转、丢失、乱序），用 CRC + 计数器，无密钥，失效是概率事件；**SecOC 防“有人弄坏你”**（恶意攻击），用密钥算 MAC 做认证、Freshness 防重放，攻击是意图事件。安全报文常两者叠加：SecOC 保“真”，E2E 保“全与序”。

</details>

---

## 七、延伸

- [ASIL与安全机制](../../1-L1基础/ISO-26262基础/01-ASIL与安全机制.md)：E2E 作为安全机制在概念链 TSR 层的出处；
- [07 区 Com 模块](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/01-Com.md)：信号池/I-PDU 打包——E2E 保护圈要盖住的那段；
- [05 区 CAN 帧格式](../../../05-汽车网络通讯/1-L1基础/CAN/协议原理/01-帧格式.md)：帧 CRC 字段与覆盖范围，理解"总线段"的边界；
- [07 区 SecOC 配置](../../../07-AUTOSAR架构/3-L3高级/加密栈/02-SecOC配置.md) 与 [Csm-CryIf-Crypto](../../../07-AUTOSAR架构/3-L3高级/加密栈/01-Csm-CryIf-Crypto.md)：与 E2E 共存的认证侧栈实现；
- [07 区 内存栈 冗余与CRC](../../../07-AUTOSAR架构/2-L2进阶/内存栈/03-冗余与CRC.md)：另一类 CRC 场景（存储完整性），对比着看 CRC 的用法差异。
