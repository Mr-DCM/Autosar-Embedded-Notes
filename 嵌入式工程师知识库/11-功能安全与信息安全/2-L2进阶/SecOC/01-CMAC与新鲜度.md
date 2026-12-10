# CMAC与新鲜度

> 一句话定位：SecOC 的两根支柱——CMAC 证明"报文是我发的、没被改过"，Freshness Value 证明"这是新的报文、不是重放"，两者缺一即破防。
> 等级：L2→L3 ｜ 前置：[从一个刹车失灵的故事说起——功能安全全景](../../00-入门导读/01-从一个刹车失灵的故事说起-功能安全全景.md)、[ISO-21434概览/01-概览](../ISO-21434概览/01-概览.md)

## 太长不看

- CAN/CAN-FD 报文天然无发送者身份，开源工具加一个总线接口就能伪造车控指令——SecOC 给报文加"暗号"（AES-128-CMAC）和"流水号"（新鲜度值 Freshness Value, FV）。
- CMAC 是认证不是加密：保护**完整性与真实性**（防篡改、防伪造），不保护机密性；车控报文威胁模型里攻击者要的是"发假命令"而不是"看懂报文"，因此多数只认证不加密。
- 只加 MAC 不加新鲜度值，攻击者可原样重放合法旧报文（旧的开锁、旧的扭矩），必须有严格单调变化的完整 FV 参与 MAC 计算，且接收端**绝不向后回退校验**。
- Classic CAN 8 字节空间极度紧张（如 4 B 数据 + 1 B 截断 FV + 3 B 截断 MAC），升级到 CAN-FD（16/24/64 B）才能从容容纳 E2E + 64-bit MAC + 16-bit FV；而量产落地成败 90% 取决于 **JASPAR 同步新鲜度（Trip + Reset + Message Counter）** 在掉电重启、长停静默与丢帧下的鲁棒同步。

### 工程深入场景

量产 SecOC 调试期 90% 的问题不在"AES-CMAC 算得对不对"，而在收发双方新鲜度值**不同步**（接收端推算的 FV 与发送端错位，认证全挂）。真正上量产线前必须专项演练四种极端工况：**冷启动首帧、KL30 断电重启（Trip Counter 持久化）、总线长时静默后恢复、Message Counter 跨截断边界回绕**。

## 核心概念

发送端用共享密钥对（`DataID || Authentic I-PDU || Complete Freshness Value`，依据 `AUTOSAR SWS_SecOC` §7.5.1 将 16-bit 大端 `DataID` 置于最前端以防跨 PDU 替换重放）计算 128-bit AES-CMAC，截取高 N 位（MSB）随数据与截断 FV 一并发送；接收端用同样密钥与"本地推算的完整 FV"重算并比对——通过才把 Authentic I-PDU 交给上层：

![SecOC 接收端 CMAC 与新鲜度值校验流程](../../_assets/svg/SecOC-01-CMAC与新鲜度-01.svg)

进一步拆解到线缆字节布局与 64-bit JASPAR 同步新鲜度值结构：

![SecOC Secured I-PDU 字节布局与 JASPAR 64-bit 同步新鲜度拆解](../../_assets/svg/SecOC-01-CMAC与新鲜度-02.svg)

## 详解

### 1. 动机：CAN 报文为什么能被伪造

经典 CAN 的设计前提是"总线上都是自己人"：帧格式里只有 ID、DLC、数据和 15-bit CRC——CRC 防传输误码，不防恶意篡改（攻击者改完数据自己把 CRC 算对即可）。总线物理上是共享广播介质，接入点除 OBD 口外还有网关背板、TBox 无线入口。结论：**传输正确性（E2E/CRC）与内容真实性（SecOC）是两个正交问题**——E2E 防"路上坏了"（随机失效），SecOC 防"源头是假的"（恶意攻击），关键车控信号常同时叠加 E2E（内层，Com 侧）与 SecOC（外层，PduR 侧）。

### 2. CMAC 认证 vs 加密：为什么车控报文只认证不加密

| 维度 | 对称加密（如 AES-CBC / AES-CTR） | CMAC 认证（如 AES-128-CMAC，RFC 4493） |
|---|---|---|
| 保护安全属性 | 机密性：让窃听者看不懂内容 | 完整性 + 真实性：防篡改、防冒充发送者 |
| 输出形态 | 与明文等长的密文 | 固定 128-bit 标签（可截断为 24~64 bit 附加在帧尾） |
| 总线可观测性 | 破坏信号可读性，抓包/售后诊断退化 | 业务信号保持明文，总线分析与诊断完全兼容 |
| 车控报文需求 | 多数不需要（仅密钥分发/防盗码等机密数据需要） | 必需（防伪造制动/转向/扭矩/解锁指令） |

CMAC 的本质是用对称密钥将变长输入 `DataToAuthenticator` 压缩为 128-bit 不可伪造指纹。它与 CRC 的核心差异在于**安全性锚在密钥保密性**——密钥绝不可出现在主核 Flash/RAM 明文中，必须锁入 [HSM/SHE 硬件安全模块](../../3-L3高级/HSM与SHE/README.md)。

### 3. Secured I-PDU 字节布局与位预算（Classic CAN vs CAN-FD）

依据 `AUTOSAR SWS_SecOC`，一帧静态长度的 Secured I-PDU 按序拼接三段（若未启用可选 Secured Header）：

$$\text{Secured I-PDU} = \underbrace{\text{Authentic I-PDU Payload}}_{\text{含业务信号与可选 E2E}} \;\|\; \underbrace{\text{Truncated FV}}_{\text{取 Full FV 低位 LSB}} \;\|\; \underbrace{\text{Truncated CMAC}}_{\text{取 128-bit MAC 高位 MSB}}$$

**注意 CAN-FD 的离散 DLC 阶梯**：CAN-FD 物理帧长只允许 `0..8, 12, 16, 20, 24, 32, 48, 64` 字节。若 `Authentic + TruncFV + TruncMAC` 恰好不是合法 DLC，底层 `CanIf`/`Can` 会补齐 Padding Byte（常见 `0xFF` 或 `0x00`）——**Authentic I-PDU 实际参与 CMAC 计算的长度必须在收发双方严格一致**，否则 DLC 填充字节会导致 100% 认证失败。

| 总线形态与典型场景 | 物理 DLC | Authentic Payload（含 E2E） | Truncated FV（LSB） | Truncated CMAC（MSB） | 填充/余量 | 净荷利用率 & 工程评估 |
|---|---:|---:|---:|---:|---:|---|
| Classic CAN · Profile 1 | 8 B | **4 B**（32 bit） | 1 B（8 bit） | 3 B（24 bit） | 0 B | 50%；极紧绷，叠加 E2E Profile 11（12 bit）后业务仅剩 20 bit |
| Classic CAN · Profile 3 (JASPAR) | 8 B | **4 B**（32 bit） | 0.5 B（4 bit） | 3.5 B（28 bit） | 0 B | 50%；跨字节半字节位偏移，须注意大小端位打包一致性 |
| CAN-FD 16 B · 中高安全 | 16 B | **8 B**（含 3 B E2E P05） | 2 B（16 bit） | 4 B（32 bit） | 2 B 预留 | 50%；兼容原 Classic CAN 8 B 矩阵直迁，无需重拆信号 |
| CAN-FD 16 B · 高强度认证 | 16 B | **6 B** | 2 B（16 bit） | 8 B（64 bit） | 0 B | 37.5%；64-bit MAC 将单次伪造碰撞压到 $2^{-64}$ |
| CAN-FD 24 B · 动力/底盘域控 | 24 B | **14 B**（多信号打包 + E2E） | 2 B（16 bit） | 8 B（64 bit） | 0 B | 58.3%；单帧可保护整组电机扭矩/转速/状态信号 |
| CAN-FD 64 B · 跨域大帧 | 64 B | **54 B** | 2 B（16 bit） | 8 B（64 bit） | 0 B | 84.4%；最高带宽效率，单次 CMAC 分摊开销最低 |

> **安全底线**：CMAC 碰撞攻击是**在线攻击**——攻击者每次猜测必须真实发帧且触发接收端失败计数/报警/锁定。AUTOSAR 标准 Profile 要求截断 MAC **不得低于 24 bit**（$2^{-24} \approx 6 \times 10^{-8}$ 单次命中率，配合失败限流足以防御在线盲猜）；切忌为了省出 1 字节把 MAC 砍到 12~16 bit。

### 4. Freshness Value 演进与两种主流方案深度对比

防重放的本质是让每一次合法发送的 `Complete FV` 在车辆全生命周期内**严格单调递增且永不复用**。工程上有两套主流方案：

#### 方案 A：单调计数器（Monotonic Counter）
每个 Secured I-PDU 独立维护一个 32/48/64-bit 递增计数器，每发一帧加 1，并将高水位持久化到 NvM。实现简单，但存在两个量产痛点：① 每个 ECU 掉电前必须可靠落盘全部 PDU 计数器，若 KL30 突然掉电导致写 NvM 失败，重启后计数器回退，接收端拒绝所有后续报文；② 车辆长停或某节点离线期间丢帧超过截断窗口（例如 8-bit 截断超过 255 帧）后，缺少全车统一时钟/同步帧将其拉回。

#### 方案 B：JASPAR 同步新鲜度方案（Synchronized Trip + Reset + Message Counter）
AUTOSAR `SWS_SecOC` 推荐的整车级多节点同步方案。全车指定一个 **Sync Master ECU**（通常为中央网关 CGW 或 BCM），维护全局 `Trip Counter` 与周期递增的 `Reset Counter`，通过一条**自身受 CMAC 保护的 Sync Message** 定期广播给所有 Slave ECU。

典型 **64-bit Composite Freshness Value** 位分配（与前图 2 一一对应）：

| 字段 | 位宽（示例） | 维护者与更新触发 | 持久化与同步机制 | 工程作用 |
|---|---:|---|---|---|
| **Trip Counter** | 16 bit（`0..65535`） | Sync Master 每次上电/KL15 唤醒 `+1` | Master 写入 **NvM**（16 bit 支持 65,535 次点火，远超整车 15 年约 30,000 次生命周期） | 保证跨点火/断电重启后 FV 绝对高于历史周期，彻底堵死跨周期重放 |
| **Reset Counter** | 24 bit（`0..16,777,215`） | Sync Master 按固定周期 `ResetCycle`（常见 `100 ms ~ 1 s`）递增 `+1` | 随 **Sync Message**（`Trip + Reset + SyncMAC`）周期广播，单次 Trip 满量程按 1 s 步进可达 194 天 | 周期性将全车所有节点拉齐到同一时间片，自动治愈丢帧/休眠漂移 |
| **Message Counter Upper** | 16 bit | 发送/接收 ECU 各自本地维护 | 每发送一帧 `MsgCounter++`；每当 `Reset Counter` 递增，**清零重计** | 吸收一个 `ResetCycle` 内的多帧发送（10 ms 周期在 1 s 内仅发 100 帧） |
| **Message Counter Lower** | 6 bit（`0..63`） | 发送端取 `MsgCounter` 低 6 位随帧发 | 与 `ResetFlag` 拼成 8-bit `Truncated FV` 放入 Secured I-PDU | 供接收端在丢帧时直接对齐低位，消除逐个盲试 |
| **Reset Flag** | 2 bit（`0..3`） | 取发送时刻 `Reset Counter` 最低 2 位 | 随帧放入 `Truncated FV` 最低 2 位 | **边界消歧神器**：当业务帧恰好跨越 Sync Message 到达边缘时，接收端凭 2-bit ResetFlag 判断该帧属于 `Reset_curr - 1`、`Reset_curr` 还是 `Reset_curr + 1` |

#### 两种方案核心指标对照

| 对比维度 | 纯单调计数器（Monotonic Counter） | JASPAR 同步计数器（Trip + Reset + Msg） |
|---|---|---|
| NvM 写耐久压力 | 高：每个发送 ECU 都要频繁持久化多条 PDU 计数器 | **极低**：仅 Master 在上电/下电时写 1 次 `Trip Counter` |
| 休眠唤醒/静默恢复 | 难：长静默易超出接收窗口，需额外诊断重同步 | **快**：唤醒后收到首条 Sync Message（≤ 1 个 ResetCycle）即全网对齐 |
| 抗 KL30 意外断电 | 弱：单节点 NvM 丢失即永久失步 | **强**：Master 下次上电递增 Trip（或预留安全步长 `+Δ`），全车自动前移 |
| 单点依赖与复杂度 | 低：无 Master 依赖，实现极简 | 中：需保证 Sync Master 可用性与 Sync Message 优先路由 |
| 接收端防重放窗口 | `MaxAttempt` 次严格前向步进（`FV_cand > FV_last`） | 先按 `ResetFlag` 选定 Reset 候选，再按 `Delta`/`MaxAttempt` 严格前向步进，**绝不向后回退** |

### 5. 可编译 C11 参考：JASPAR 64-bit 新鲜度组装与严格前向重构

下面给出可直接编译的 C11 核心算法骨架，演示发送端如何打包 64-bit 完整 FV + 8-bit 截断 FV，以及接收端如何利用 `ResetFlag` 和 `attempt` 构造**严格单调前向**的候选 FV（满足防重放安全红线 `fv_cand > last_verified_fv`）：

```c
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* 64-bit JASPAR FV 位布局:
 * [63:48] Trip Counter  (16 bit)
 * [47:24] Reset Counter (24 bit)
 * [23: 2] Msg Counter   (22 bit: Upper 16b + Lower 6b)
 * [ 1: 0] Reset Flag    ( 2 bit: Reset Counter LSB[1:0])
 */
#define FV_TRIP_SHIFT        (48u)
#define FV_RESET_SHIFT       (24u)
#define FV_MSG_SHIFT         (2u)
#define FV_MSG_LOWER_BITS    (6u)
#define FV_MSG_LOWER_MASK    ((1u << FV_MSG_LOWER_BITS) - 1u)
#define FV_RESET_FLAG_MASK   (0x03u)
#define FV_MAX_MSG_COUNTER   (0x3FFFFFu)
#define FV_MAX_SYNC_ATTEMPTS (3u)

typedef struct {
    uint16_t trip_cnt;
    uint32_t reset_cnt;               /* 仅低 24 位有效 */
    uint32_t last_msg_cnt;            /* 本 Reset 周期内上次已认证的 22-bit MsgCounter */
    uint32_t last_msg_cnt_prev_reset; /* 上一 Reset 周期末的 22-bit MsgCounter（用于 Sync 边界迟到在途帧还原高位） */
    uint64_t last_verified_fv;        /* 历史最高已认证完整 FV，严禁回退 */
    bool     sync_ready;              /* 唤醒后是否已收到首帧认证通过的 Sync Message */
} JasparFvmState;

static uint64_t jaspar_pack_full_fv(uint16_t trip, uint32_t reset24, uint32_t msg22)
{
    uint64_t full = 0u;
    full |= ((uint64_t)trip << FV_TRIP_SHIFT);
    full |= ((uint64_t)(reset24 & 0xFFFFFFu) << FV_RESET_SHIFT);
    full |= ((uint64_t)(msg22 & FV_MAX_MSG_COUNTER) << FV_MSG_SHIFT);
    full |= (uint64_t)(reset24 & FV_RESET_FLAG_MASK);
    return full;
}

/* 发送端：生成完整 64-bit FV 与 8-bit 线缆截断 FV (MsgLower[5:0] || ResetFlag[1:0]) */
bool jaspar_build_tx_fv(JasparFvmState *st, uint64_t *out_full_fv, uint8_t *out_trunc8)
{
    if ((st == NULL) || (out_full_fv == NULL) || (out_trunc8 == NULL) || (!st->sync_ready)) {
        return false;
    }
    if (st->last_msg_cnt >= FV_MAX_MSG_COUNTER) {
        return false; /* 防止单周期溢出回绕，等待下一次 ResetCounter 递增 */
    }
    st->last_msg_cnt += 1u;
    *out_full_fv = jaspar_pack_full_fv(st->trip_cnt, st->reset_cnt, st->last_msg_cnt);
    *out_trunc8  = (uint8_t)(((st->last_msg_cnt & FV_MSG_LOWER_MASK) << 2u) |
                             (st->reset_cnt & FV_RESET_FLAG_MASK));
    return true;
}

/* 接收端：根据 8-bit 截断 FV 与重试次数 attempt (0..MaxAttempt) 构造严格单调前向候选 FV */
bool jaspar_reconstruct_rx_fv(const JasparFvmState *st,
                              uint8_t rx_trunc8,
                              uint16_t attempt,
                              uint64_t *out_cand_fv)
{
    if ((st == NULL) || (out_cand_fv == NULL) || (!st->sync_ready) ||
        (attempt > FV_MAX_SYNC_ATTEMPTS)) {
        return false;
    }

    uint8_t  rx_rflag = (uint8_t)(rx_trunc8 & FV_RESET_FLAG_MASK);
    uint32_t rx_mlow  = (uint32_t)((rx_trunc8 >> 2u) & FV_MSG_LOWER_MASK);
    uint8_t  cur_rflag = (uint8_t)(st->reset_cnt & FV_RESET_FLAG_MASK);

    /* 步骤 1：用 2-bit ResetFlag 对齐 Sync 边界（允许领先 1 拍或落后 1 拍，仍受最终单调门限约束） */
    bool     is_next_reset = false;
    bool     is_prev_reset = false;
    uint32_t cand_reset    = st->reset_cnt;
    if (rx_rflag == ((cur_rflag + 1u) & FV_RESET_FLAG_MASK)) {
        if (st->reset_cnt == 0xFFFFFFu) {
            return false; /* 24-bit ResetCounter 达到上限，等待递增 TripCounter 复位 */
        }
        cand_reset    = st->reset_cnt + 1u;
        is_next_reset = true;
    } else if ((rx_rflag == ((cur_rflag + 3u) & FV_RESET_FLAG_MASK)) && (st->reset_cnt > 0u)) {
        cand_reset    = st->reset_cnt - 1u;
        is_prev_reset = true;
    } else if (rx_rflag != cur_rflag) {
        return false; /* 偏差 >= 2 个 ResetCycle，拒绝盲猜，等待最新 Sync 帧 */
    }

    /* 步骤 2：重构 22-bit MsgCounter
     * - is_next_reset（发端先切入新周期）：新周期从 0 起算，直接用 rx_mlow + attempt 进位；
     * - is_prev_reset（收端刚收到新 Sync，本帧属上一周期在途迟到帧）：用 last_msg_cnt_prev_reset 还原高位
     *   （若新周期已有更高 FV 通过认证，后续 cand_fv <= last_verified_fv 红线将自动拦截）；
     * - 同周期：用当前 last_msg_cnt 还原高位并处理低 6 位回绕进位。
     */
    uint32_t cand_msg = 0u;
    if (is_next_reset) {
        cand_msg = rx_mlow + ((uint32_t)attempt << FV_MSG_LOWER_BITS);
    } else {
        uint32_t ref_msg    = is_prev_reset ? st->last_msg_cnt_prev_reset : st->last_msg_cnt;
        uint32_t base_upper = ref_msg & ~FV_MSG_LOWER_MASK;
        uint32_t base_lower = ref_msg & FV_MSG_LOWER_MASK;
        uint32_t wrap_carry = (rx_mlow <= base_lower) ? 1u : 0u;
        cand_msg = base_upper + ((wrap_carry + (uint32_t)attempt) << FV_MSG_LOWER_BITS) + rx_mlow;
    }

    if (cand_msg > FV_MAX_MSG_COUNTER) {
        return false;
    }

    uint64_t cand_fv = jaspar_pack_full_fv(st->trip_cnt, cand_reset, cand_msg);

    /* 安全红线：候选完整 FV 必须严格大于上次已验证值，绝不允许回退匹配旧报文 */
    if (cand_fv <= st->last_verified_fv) {
        return false;
    }

    *out_cand_fv = cand_fv;
    return true;
}
```

## 易错点与陷阱

1. **现象：收发报文内容完全一致，认证失败率却随时间上升。** 原因：双方新鲜度值计数器漂移（丢帧、静默期未同步递增）超出前向步进上限。对策：采用 JASPAR Sync Message 周期拉齐，接收窗口参数 `SecOCFreshnessCounterSyncAttempts` 按最坏连续丢帧率整定，量产前专项测试断电重启与长停场景。
2. **现象：把 FV 截断字段当"数据"比对通过就放行，或允许向后减 1 校验以"提高通过率"。** 原因：混淆"FV 提示字段"与"校验基准"，破坏单调防重放不变量。对策：MAC 计算必须用本地重构的完整 FV，且强制 `FV_cand > FV_last_verified`，**严禁向后回退**。
3. **现象：MAC 只算了数据没算 DataID（或字节序相反）。** 原因：收发两端的 `DataToAuthenticator = DataID (16b BE) || Authentic I-PDU || Full FV (MSB)` 组装规则不一致。对策：双侧 `SecOCRx/TxPduProcessing` 参数集逐字段核对，联调前先过标准已知答案测试（KAT）向量。
4. **现象：CAN-FD 帧切换 DLC 后认证 100% 失败。** 原因：Authentic I-PDU 实际长度与物理 DLC 间的填充字节（`0x00` vs `0xFF`）在发端与收端配置不一致或被错误纳入/排除在 CMAC 输入之外。对策：显式冻结 `SecOCAuthenticPduLength` 与 CAN-FD Padding Value。
5. **现象：加了 SecOC 后 10 ms 周期报文发送抖动超标。** 原因：CMAC 用软件 AES 算，占用主核时间片。对策：走 Csm→CryIf→Crypto 驱动到硬件（HSM/CSEc）作业队列，并实测最坏排队延迟计入 Com 时序预算。
6. **现象：开发环境用测试密钥、上量产线忘了换。** 原因：密钥注入流程与产线烧录流程脱节。对策：密钥由产线经 HSM 安全通道注入（见 [HSM 与 SHE](../../3-L3高级/HSM与SHE/README.md)），固件中禁止硬编码任何明文密钥。

## 面试高频题

**Q：SecOC 为什么用 CMAC 而不直接加密报文？**
答：CMAC 保护完整性与真实性，加密保护机密性，车控报文的威胁是"伪造/篡改指令"而非"被读懂"，加密对此无效；且 CMAC 标签定长可截断，对带宽和实时性友好，不破坏信号可观测性与诊断抓包。只有密钥分发、防盗数据这类内容本身机密的报文才加密，且通常在诊断/升级层实现。

**Q：新鲜度值为什么要参与 MAC 计算？JASPAR 方案里为什么还要额外带 2-bit ResetFlag？**
答：若计数器不参与 MAC（或校验信任报文携带值），攻击者可原样重放"数据+计数器+MAC"三元组。FV 参与计算且接收端强制严格单调前向（`FV_cand > FV_last`）后，旧报文即失效。引入 2-bit `ResetFlag`（取自 Reset Counter 最低两位）是为了解决"业务帧与 Master Sync 帧到达顺序竞争"问题：当 Master 刚递增 Reset Counter、Sync 帧尚未到达 Slave 时，Slave 凭 ResetFlag 即可准确判定业务帧属于 `Reset + 1` 而不会误判认证失败。

**Q：SecOC 的 MAC 截断到 24 bit，安全吗？**
答：单次碰撞概率为 $2^{-24}$，但 CMAC 伪造属于**在线攻击**——攻击者每次猜测必须真实上总线发帧并累计认证失败计数，配合失败报警/限流/锁定机制，在线尝试次数被极度压缩；而在带宽宽裕的 CAN-FD/Ethernet 上推荐提升至 32~64 bit。

**Q：E2E 和 SecOC 都是"校验"，它们什么关系？**
答：E2E（CRC+Counter）防**传输过程中**的随机失效，无密钥、防不了恶意伪造；SecOC（CMAC+FV）防**恶意**的伪造与重放，依赖硬件密钥。两者正交且常叠加在同一关键信号上：E2E 在 Com 侧先包，SecOC 在 PduR 侧后包；E2E 支撑功能安全通信失效检测与 FFI（加 E2E 本身不构成 ASIL 分解/降权），SecOC 落实 ISO 21434 网络安全目标。

## 延伸

- [SecOC/02-配置要点](02-配置要点.md)：本目录续篇，AUTOSAR R22-11 Profile 1/2/3、FvM Callout 代码与排障实战
- [HSM与SHE](../../3-L3高级/HSM与SHE/README.md)：CMAC 密钥的硬件保险箱
- [07 区 SecOC 配置](../../../07-AUTOSAR架构/3-L3高级/加密栈/02-SecOC配置.md)：SecOC 模块参数级配置实操（本区讲原理，07 区讲配置）
- [07 区 Csm-CryIf-Crypto](../../../07-AUTOSAR架构/3-L3高级/加密栈/01-Csm-CryIf-Crypto.md)：CMAC 作业在栈里的调用链
- [从一帧 CAN 报文说起——车载网络全景](../../../05-汽车网络通讯/00-入门导读/01-从一帧CAN报文说起-车载网络全景.md)：SecOC 保护的对象——一帧 CAN 报文本身
