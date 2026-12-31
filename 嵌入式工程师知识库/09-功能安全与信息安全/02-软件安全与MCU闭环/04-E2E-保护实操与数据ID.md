# 02-保护实操与数据ID

> 一句话定位：E2E 落到 AUTOSAR 工程里就三件事——E2E 库挂在哪、Data ID 怎么配、检查失败了消费端拿什么值顶上；其中 Data ID 配错是最经典的"间歇性抽风"来源。
> 等级：L2 ｜ 前置：[01-profile与CRC](03-E2E-profile与CRC.md)

## 原理

01 篇讲了"CRC+计数器+Data ID"三件武器的机制，本篇回答落地问题：**这些计算发生在 AUTOSAR 分层结构的哪个位置、`E2E_SM` 状态机参数怎么按 ASIL 与 FTTI 整定、失败之后消费端怎么安全替代，以及如何在台架用故障注入闭环验证**。

E2E 保护链路的两个角色分工：

![E2E 保护端与检查端交互流程（以 P05 为例）](../_assets/svg/E2E保护-02-保护实操与数据ID-01.svg)

**核心直觉**：保护端负责"算好并附加"，检查端负责"重算并裁决"，两者唯一共享的是配置（Profile、Data ID、容忍窗口）——所以 E2E 的大部分 bug 本质是**两端配置不同步**。

## 详解

### 1. E2E 库在 AUTOSAR 里的位置

| 集成方式 | 位置 | 谁调用 | 优缺点 |
|---|---|---|---|
| **E2E Transformer** | RTE 侧（RTE 生成代码调用 E2E 库） | RTE，SWC 无感 | 覆盖 RTE 拷贝链，当前主流；但要求信号组/Transformer 配置到位 |
| **Com 内嵌 E2E** | Com 的 I-PDU 收发路径 | Com | 覆盖信号池打包段，配置集中在 Com；RTE 拷贝在圈外 |
| **手调 E2E 库** | SWC/CDD 里显式调 `E2E_P05Protect/Check` | 应用 | 最灵活，端点可以贴到真正的应用门口；最容易漏调、重复调 |

E2E 库本身（如 `E2E_P05Protect/Check` 与 `E2E_SMCheck`）是 AUTOSAR E2E 规范定义的标准函数集，Vector/EB 各家实现一致，**差别全在配置容器**。P05 在 CAN FD 定长报文项目里很常见（CRC-16-CCITT + 8-bit Counter，无随帧 Length 字段，采用固定 16-bit 隐式 Data ID；字段定义以 AUTOSAR `PRS_E2EProtocol` §6.6 / `SWS_E2ELibrary` 为准，见 [01 篇 Profile 对比](03-E2E-profile与CRC.md)）。

### 2. Data ID 机制：AUTOSAR 规范中的四类模式

| 模式 | 工作方式 | 防护特性 | 典型 Profile |
|---|---|---|---|
| **固定 16-bit 隐式 Data ID** | 每条报文配置固定 16-bit 值，不随帧传输，隐式参与 CRC | 零带宽开销防路由错、报文混插 | P05 / P06 |
| **16-bit Data ID 映射模式（BOTH/ALT/LOW/NIBBLE）** | 单个 16-bit Data ID 按配置决定高低字节隐式、奇偶计数交替隐式，或低字节（8-bit）隐式参与 CRC + 高 4-bit Nibble 显式随帧传输 | 兼顾 8/16-bit Data ID 带宽与防错插 | P01 / P11 |
| **16 项 Data ID List 轮换** | 8-bit 基准 + 16 项表，按 4-bit 计数器索引轮换隐式参与 CRC | 增强：同一报文各帧轮换不同 Data ID，防跨帧错插与静态路由错（无密钥，不防恶意伪造） | P02 / P22 |
| **32-bit 显式 Data ID** | 32-bit Data ID 随帧头显式传输并参与 CRC | 大搜索空间，适合车载以太网 / SOME-IP 动态大系统 | P04 / P07 |

Data ID 怎么逐条对应失效模式：

- **错插/伪装**：别的报文被路由进本通道 → 双方 Data ID 对不上 → CRC 失败；
- **重复/丢失/延迟**：靠计数器 + 容忍窗口判（Data ID 不直接管，其中 P02/P22 的 16 项 List 轮换还能让未同步计数的旧帧/错序帧连 CRC 都过不了）；
- **16 vs 32 位**：宽度影响碰撞概率与搜索空间，经典 CAN / CAN FD 用 16-bit 足够，以太网大系统建议 32-bit（P04/P07 显式传输）。

### 3. 保护端 / 检查端职责表（P05 为例）

| 职责 | 保护端 Protector（发送侧） | 检查端 Checker（接收侧） |
|---|---|---|
| 计数器 | 每帧 +1（`0x00..0xFF` 递增，至 `0xFF` 直接回绕到 `0x00`，无跳过值、不可配） | 维护 `LastValidCounter`，按模 256 差值 `DeltaCounter` 与 `MaxDeltaCounter` 窗口判定 |
| CRC 计算 | 用 User Data + 8-bit Counter + 16-bit 隐式 Data ID（低字节+高字节）计算 CRC-16-CCITT（无随帧 Length 字段） | 用**同一套配置**重算比对 |
| 状态上报 | 一般无 | `E2E_P05Check()` 返回 `Std_ReturnType`，具体状态写入 `StatePtr->Status`（`E2E_P05STATUS_OK` / `OKSOMELOST` / `REPEATED` / `WRONGSEQUENCE` / `ERROR` / `NONEWDATA`），再经 `E2E_P05MapStatusToSM()` 映射进状态机 |
| 数据交付 | 原样发出（3 B 固定头：2B CRC-16 + 1B Counter） | 仅在 `E2E_SM` 处于 `E2E_SM_VALID` 时交付新数据，其余状态按策略输出安全替代值 |

### 4. E2E 状态机（`E2E_SMCheck`）工程整定指南

单帧 `E2E_P05Check()` 只回答"这一帧对不对"，而**判断"这条通信链路当前可不可信"必须靠 `E2E_SM` 状态机**。AUTOSAR CP R22-11 定义了 5 个状态（`E2E_SM_DEINIT` / `NODATA` / `INIT` / `VALID` / `INVALID`），通过滑动窗口（`ProfileStatusWindow[]`）对连续若干帧的检查结果进行抗抖与滞回裁决：

![E2E 状态机 E2E_SM 五态转移与安全替代策略](../_assets/svg/E2E保护-02-E2E状态机SMCheck.svg)

#### 五态语义与迁移条件（AUTOSAR CP R22-11 `SWS_E2ELibrary`）

1. **`E2E_SM_DEINIT`**：未初始化态；调用 `E2E_SMInit()` 后清空滑窗并迁入 `E2E_SM_NODATA`。
2. **`E2E_SM_NODATA`**：上电或总线静默等待首帧态；收到 `E2E_P_NONEWDATA` 或 `E2E_P_ERROR` 留在原地，收到首帧非 `ERROR`/非 `NONEWDATA` 状态即迁入 `E2E_SM_INIT`（若开启 `TransitToInvalidExtended`，连续收到 `NONEWDATA`/`ERROR` 达阈值也可直接进入 `INVALID`）。
3. **`E2E_SM_INIT`**：建链评估态（滑窗大小 `WindowSizeInit`，老版本与 `WindowSizeValid` 共用）；若 `ErrorCount > MaxErrorStateInit` 清空滑窗并迁入 `INVALID`；否则若 `OkCount >= MinOkStateInit` 迁入 `VALID`（按 `[PRS_E2E_00345]` 不清空滑窗，保留既有样本供 `VALID` 态承接）。
4. **`E2E_SM_VALID`**：正常可信态（滑窗大小 `WindowSizeValid`）；只有同时满足 `ErrorCount <= MaxErrorStateValid` 且 `OkCount >= MinOkStateValid` 才维持 `VALID`，否则立即转入 `INVALID`。
5. **`E2E_SM_INVALID`**：故障锁定态（滑窗大小 `WindowSizeInvalid`）；消费端严禁使用新报文，必须满足更严格的恢复门限（`OkCount >= MinOkStateInvalid` 且 `ErrorCount <= MaxErrorStateInvalid`）才允许恢复到 `VALID`。

> [!IMPORTANT]
> **状态映射与断线防卡死要点（`E2E_P05MapStatusToSM`）**：`E2E_P05STATUS_OK` 与 `E2E_P05STATUS_OKSOMELOST` 均映射为 `E2E_P_OK`（计入 `OkCount`）；`ERROR` / `WRONGSEQUENCE` / `REPEATED` 均触发 `ErrorCount` 计数（具体取决于 `ClearToInvalid` 与状态机配置）；`NONEWDATA` 不推进滑窗，必须结合 Com 接收超时或 `MaxNoNewOrRepeatedData` 防止总线断线"卡死在 VALID"。

#### 关键参数整定表：ASIL D vs ASIL B 典型工程预设

以下给出两组经过 FTTI 时间预算校核的典型预设（均为 P05 周期报文）：

| 参数名（`E2E_P05ConfigType` / `E2E_SMConfigType`） | 工程含义与约束关系 | ASIL D 预设（扭矩请求，`T=10 ms`，`FTTI=50 ms`） | ASIL B 预设（车速/电流，`T=20 ms`，`FTTI=200 ms`） |
|---|---|---|---|
| `MaxDeltaCounter`（P05） | 单次允许最大计数器增量（容忍丢帧数 = `MaxDeltaCounter - 1`） | `2`（最多容忍单次丢 1 帧 = 20 ms） | `3`（最多容忍连续丢 2 帧 = 60 ms） |
| `WindowSizeValid` | `VALID` 态滑动窗口长度（样本数，须 `>= MinOkStateValid`） | `3`（覆盖 30 ms 观测窗） | `5`（覆盖 100 ms 观测窗） |
| `MinOkStateInit` | `INIT → VALID` 所需最少 `OK` 帧数（建链防抖） | `2`（上电 20 ms 内建链） | `3`（上电 60 ms 内建链） |
| `MaxErrorStateInit` | `INIT` 态允许最大错误数（超限直转 `INVALID`） | `0`（建链期零容错） | `1`（允许上电偶发 1 帧抖动） |
| `MinOkStateValid` | 维持 `VALID` 态在滑窗内所需最少 `OK` 帧数 | `2`（3 帧窗内至少 2 帧 OK） | `3`（5 帧窗内至少 3 帧 OK） |
| `MaxErrorStateValid` | 维持 `VALID` 态允许最大错误数（决定故障检出时间！） | `1`（连续第 2 帧错即判 `INVALID`） | `2`（连续第 3 帧错即判 `INVALID`） |
| `MinOkStateInvalid` | `INVALID → VALID` 恢复所需最少连续/窗内 `OK` 帧数 | `3`（须连续 3 帧无错才解锁） | `4`（须连续 4 帧无错才解锁） |
| `MaxErrorStateInvalid` | `INVALID → VALID` 恢复窗口内允许的最大错误数 | `0`（恢复期严格零误差） | `0`（恢复期严格零误差） |
| **最坏持续故障检出耗时 `T_det`** | `(MaxErrorStateValid + 1) × T_msg` | **`20 ms`**（留 30 ms 给执行器安全状态 `< 50 ms`） | **`60 ms`**（留 140 ms 给降级反应 `< 200 ms`） |

### 5. 消费端失败策略：替代值与冻结值

E2E 检查失败 ≠ 立即复位，**消费端拿到错误后给什么值**才是安全设计的关键（在 Com 配置叫信号失效替换，在 SWC 侧是应用逻辑）：

| 策略 | 行为 | 适用 |
|---|---|---|
| **冻结值 Freeze** | 保持最后一次有效值，起超时计时 | 短时抖动可容忍的缓变信号（车温、电量） |
| **替代值 Substitute** | 立即换成预定义安全值（0 或限幅值） | 快变控制信号（扭矩请求→替换为 0） |
| **失效通知** | 置 DEM 故障 + 通知应用 | 所有情况都应叠加，供上层决策降级 |

替代值策略在信号级配置（Com 的 Signal Invalid Value / E2E Transformer 的错误通知回调），冻结/替代的选择写进安全分析（违背哪条安全目标就选多保守的策略）。

### 6. C11 工程骨架：`E2E_P05Protect/Check` + `E2E_SMCheck` 安全替代封装

下面给出完整的 C11 封装骨架，展示 P05 发送保护、接收检查、`E2E_P05CheckStatusType` 到 `E2E_PCheckStatusType` 的精确映射、滑窗状态机推进，以及 `SMState != E2E_SM_VALID` 时的安全默认值替代逻辑：

```c
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifndef AUTOSAR_E2E_DEMO_TYPES_H
#define AUTOSAR_E2E_DEMO_TYPES_H

typedef enum {
    E2E_P05STATUS_OK = 0U,
    E2E_P05STATUS_DATAINVALID,
    E2E_P05STATUS_REPEATED,
    E2E_P05STATUS_OKSOMELOST,
    E2E_P05STATUS_WRONGSEQUENCE,
    E2E_P05STATUS_ERROR,
    E2E_P05STATUS_NONEWDATA
} E2E_P05CheckStatusType;

typedef enum {
    E2E_P_OK = 0U,
    E2E_P_REPEATED,
    E2E_P_WRONGSEQUENCE,
    E2E_P_ERROR,
    E2E_P_NONEWDATA
} E2E_PCheckStatusType;

typedef enum {
    E2E_SM_DEINIT = 0U,
    E2E_SM_NODATA,
    E2E_SM_INIT,
    E2E_SM_VALID,
    E2E_SM_INVALID
} E2E_SMStateType;

typedef struct {
    uint16_t DataID;
    uint16_t DataLength;       /* 字节数，如 8 */
    uint16_t Offset;           /* bit 偏移，须为 8 的倍数 */
    uint8_t  MaxDeltaCounter;  /* 如 ASIL D 取 2 */
} E2E_P05ConfigType;

typedef struct {
    uint8_t Counter;
} E2E_P05ProtectStateType;

typedef struct {
    E2E_P05CheckStatusType Status;
    uint8_t                Counter;
} E2E_P05CheckStateType;

typedef struct {
    uint8_t WindowSizeValid;
    uint8_t MinOkStateInit;
    uint8_t MaxErrorStateInit;
    uint8_t MinOkStateValid;
    uint8_t MaxErrorStateValid;
    uint8_t MinOkStateInvalid;
    uint8_t MaxErrorStateInvalid;
} E2E_SMConfigType;

#define E2E_SM_MAX_WINDOW 8U

typedef struct {
    E2E_PCheckStatusType ProfileStatusWindow[E2E_SM_MAX_WINDOW];
    uint8_t              WindowTopIndex;
    uint8_t              OkCount;
    uint8_t              ErrorCount;
    E2E_SMStateType      SMState;
} E2E_SMCheckStateType;

#endif /* AUTOSAR_E2E_DEMO_TYPES_H */

static uint16_t e2e_p05_demo_crc16(const uint8_t *buf, uint16_t len, uint16_t data_id)
{
    uint16_t crc = 0xFFFFU;
    for (uint16_t i = 2U; i < len; ++i) {
        crc ^= (uint16_t)((uint16_t)buf[i] << 8U);
        for (uint8_t b = 0U; b < 8U; ++b) {
            crc = ((crc & 0x8000U) != 0U)
                      ? (uint16_t)((uint16_t)(crc << 1U) ^ 0x1021U)
                      : (uint16_t)(crc << 1U);
        }
    }
    const uint8_t id_le[2] = {(uint8_t)(data_id & 0xFFU), (uint8_t)(data_id >> 8U)};
    for (uint8_t i = 0U; i < 2U; ++i) {
        crc ^= (uint16_t)((uint16_t)id_le[i] << 8U);
        for (uint8_t b = 0U; b < 8U; ++b) {
            crc = ((crc & 0x8000U) != 0U)
                      ? (uint16_t)((uint16_t)(crc << 1U) ^ 0x1021U)
                      : (uint16_t)(crc << 1U);
        }
    }
    return crc;
}

static bool e2e_p05_protect_wrapper(const E2E_P05ConfigType *cfg,
                                    E2E_P05ProtectStateType *st,
                                    uint8_t *data, uint16_t len)
{
    if ((cfg == NULL) || (st == NULL) || (data == NULL) || (len != cfg->DataLength) || (len < 3U)) {
        return false;
    }
    data[2] = st->Counter;
    const uint16_t crc = e2e_p05_demo_crc16(data, len, cfg->DataID);
    data[0] = (uint8_t)(crc & 0xFFU);
    data[1] = (uint8_t)((crc >> 8U) & 0xFFU);
    st->Counter = (uint8_t)(st->Counter + 1U); /* uint8 自然模 256 回绕 */
    return true;
}

static E2E_PCheckStatusType e2e_p05_map_status_to_sm(E2E_P05CheckStatusType s)
{
    switch (s) {
    case E2E_P05STATUS_OK:
    case E2E_P05STATUS_OKSOMELOST:
        return E2E_P_OK;
    case E2E_P05STATUS_REPEATED:
        return E2E_P_REPEATED;
    case E2E_P05STATUS_WRONGSEQUENCE:
        return E2E_P_WRONGSEQUENCE;
    case E2E_P05STATUS_NONEWDATA:
        return E2E_P_NONEWDATA;
    default:
        return E2E_P_ERROR;
    }
}

static void e2e_p05_check_wrapper(const E2E_P05ConfigType *cfg,
                                  E2E_P05CheckStateType *st,
                                  const uint8_t *data, uint16_t len,
                                  bool new_data_available)
{
    if ((cfg == NULL) || (st == NULL)) {
        return;
    }
    if (!new_data_available) {
        st->Status = E2E_P05STATUS_NONEWDATA;
        return;
    }
    if ((data == NULL) || (len != cfg->DataLength) || (len < 3U)) {
        st->Status = E2E_P05STATUS_ERROR;
        return;
    }
    const uint16_t rx_crc   = (uint16_t)((uint16_t)data[0] | (uint16_t)((uint16_t)data[1] << 8U));
    const uint16_t calc_crc = e2e_p05_demo_crc16(data, len, cfg->DataID);
    if (rx_crc != calc_crc) {
        st->Status = E2E_P05STATUS_ERROR;
        return;
    }
    const uint8_t rx_cnt = data[2];
    const uint8_t delta  = (uint8_t)(rx_cnt - st->Counter); /* 模 256 差值 */
    if (delta == 0U) {
        st->Status = E2E_P05STATUS_REPEATED;
    } else if (delta == 1U) {
        st->Counter = rx_cnt;
        st->Status  = E2E_P05STATUS_OK;
    } else if (delta <= cfg->MaxDeltaCounter) {
        st->Counter = rx_cnt;
        st->Status  = E2E_P05STATUS_OKSOMELOST;
    } else {
        st->Counter = rx_cnt;
        st->Status  = E2E_P05STATUS_WRONGSEQUENCE;
    }
}

static void e2e_sm_add_status(const E2E_SMConfigType *cfg, E2E_SMCheckStateType *sm,
                              E2E_PCheckStatusType p_status)
{
    if ((cfg == NULL) || (sm == NULL)) {
        return;
    }
    const uint8_t win = (cfg->WindowSizeValid <= E2E_SM_MAX_WINDOW)
                            ? cfg->WindowSizeValid
                            : E2E_SM_MAX_WINDOW;
    if (win == 0U) {
        return;
    }
    sm->ProfileStatusWindow[sm->WindowTopIndex] = p_status;
    sm->WindowTopIndex = (uint8_t)((sm->WindowTopIndex + 1U) % win);

    uint8_t ok_cnt = 0U, err_cnt = 0U;
    for (uint8_t i = 0U; i < win; ++i) {
        if (sm->ProfileStatusWindow[i] == E2E_P_OK) {
            ok_cnt++;
        } else if (sm->ProfileStatusWindow[i] != E2E_P_NONEWDATA) {
            err_cnt++;
        }
    }
    sm->OkCount    = ok_cnt;
    sm->ErrorCount = err_cnt;
}

static void e2e_sm_clear_window(E2E_SMCheckStateType *sm)
{
    for (uint8_t i = 0U; i < E2E_SM_MAX_WINDOW; ++i) {
        sm->ProfileStatusWindow[i] = E2E_P_NONEWDATA;
    }
    sm->WindowTopIndex = 0U;
    sm->OkCount        = 0U;
    sm->ErrorCount     = 0U;
}

static E2E_SMStateType e2e_sm_check_wrapper(const E2E_SMConfigType *cfg,
                                            E2E_SMCheckStateType *sm,
                                            E2E_PCheckStatusType p_status)
{
    if ((cfg == NULL) || (sm == NULL)) {
        return E2E_SM_DEINIT;
    }
    switch (sm->SMState) {
    case E2E_SM_NODATA:
        if ((p_status != E2E_P_ERROR) && (p_status != E2E_P_NONEWDATA)) {
            sm->SMState = E2E_SM_INIT;
        }
        break;
    case E2E_SM_INIT:
        if (p_status != E2E_P_NONEWDATA) {
            e2e_sm_add_status(cfg, sm, p_status);
        }
        if (sm->ErrorCount > cfg->MaxErrorStateInit) {
            e2e_sm_clear_window(sm);
            sm->SMState = E2E_SM_INVALID;
        } else if (sm->OkCount >= cfg->MinOkStateInit) {
            /* 按 AUTOSAR [PRS_E2E_00345]，INIT -> VALID 不清空滑窗 */
            sm->SMState = E2E_SM_VALID;
        }
        break;
    case E2E_SM_VALID:
        if (p_status != E2E_P_NONEWDATA) {
            e2e_sm_add_status(cfg, sm, p_status);
        }
        if ((sm->ErrorCount > cfg->MaxErrorStateValid) ||
            (sm->OkCount < cfg->MinOkStateValid)) {
            e2e_sm_clear_window(sm);
            sm->SMState = E2E_SM_INVALID;
        }
        break;
    case E2E_SM_INVALID:
        if (p_status != E2E_P_NONEWDATA) {
            e2e_sm_add_status(cfg, sm, p_status);
        }
        if ((sm->ErrorCount <= cfg->MaxErrorStateInvalid) &&
            (sm->OkCount >= cfg->MinOkStateInvalid)) {
            /* 按 AUTOSAR [PRS_E2E_00345]，INVALID -> VALID 不清空滑窗 */
            sm->SMState = E2E_SM_VALID;
        }
        break;
    default:
        break;
    }
    return sm->SMState;
}

/* 消费端安全门控：非 E2E_SM_VALID 时强制输出安全默认扭矩 0 Nm */
static int16_t swc_consume_torque_req(const E2E_P05ConfigType *p05_cfg,
                                      E2E_P05CheckStateType *p05_st,
                                      const E2E_SMConfigType *sm_cfg,
                                      E2E_SMCheckStateType *sm_st,
                                      const uint8_t *rx_frame, uint16_t len,
                                      bool rx_indication)
{
    const int16_t SAFE_DEFAULT_TORQUE_NM = 0;

    if ((p05_cfg == NULL) || (p05_st == NULL) || (sm_cfg == NULL) || (sm_st == NULL)) {
        return SAFE_DEFAULT_TORQUE_NM;
    }

    e2e_p05_check_wrapper(p05_cfg, p05_st, rx_frame, len, rx_indication);
    const E2E_PCheckStatusType mapped = e2e_p05_map_status_to_sm(p05_st->Status);
    const E2E_SMStateType sm_state    = e2e_sm_check_wrapper(sm_cfg, sm_st, mapped);

    if ((sm_state == E2E_SM_VALID) && rx_indication && (rx_frame != NULL) && (len >= 5U)) {
        /* 解包已验证的扭矩信号（Data[3..4] 小端有符号整型） */
        const uint16_t raw = (uint16_t)((uint16_t)rx_frame[3] | (uint16_t)((uint16_t)rx_frame[4] << 8U));
        return (int16_t)raw;
    }

    if (sm_state != E2E_SM_VALID) {
        /* 此处应同步调用 Dem_SetEventStatus(DEM_EVENT_E2E_TORQUE_FAIL, DEM_EVENT_STATUS_PREFAILED) */
    }
    return SAFE_DEFAULT_TORQUE_NM;
}
```

## 实操/配置

### SW-C 级配置步骤（以 E2E Transformer + P05 为例）

| 步骤 | 做什么 | 关键参数 |
|---|---|---|
| 1. 系统侧定义 | 在系统描述（通讯矩阵 ARXML）给安全 I-PDU 标注 E2E 属性 | Profile=P05、16-bit Data ID、`MaxDeltaCounter` 容忍窗口 |
| 2. 发送侧 Transformer | E2E Transformer 配置挂在信号组/I-PDU 上 | CRC offset、计数器位置、最大差值 tolerance |
| 3. 接收侧 Transformer | 同一套参数照抄（工具从系统描述分发，别手抄） | 同上 + `E2E_SM` 窗口参数 + 接收超时 |
| 4. 错误处理 | 注册 Transformer 错误回调 / Com 的 E2E 指示 | 错误类型→DEM 事件码→安全替代值/降级动作 |
| 5. 联调与故障注入 | 台架先用标准测试向量对齐，再跑完 6 类故障注入用例 | 双端一致性 + FTTI 检出实测 |

**tolerance（容忍窗口）怎么定**：统计正常工况最大丢帧/调度抖动帧数 N，配 N+1～2 裕量；同时满足"连续丢失超过窗口的时间 < FTTI"。配 0 必误报（见 01 篇陷阱 2）。

> [!TIP]
> **配置底线速查**：`MaxDeltaCounter` 绝不可配为 `0`（单次丢帧即判错引发频繁闪断），且 `(MaxErrorStateValid + 1) × T_msg` 必须为执行器进入安全状态留足时间裕量（`< FTTI`）；同一条 I-PDU 链路**严禁**同时叠加 Com 内嵌 E2E 与 RTE `E2EXf`，否则外层字段被当成载荷重算导致 100% 校验失败。

在 CANdb++ 中，网络级默认容差与 E2E_SM 状态机窗口参数可统一配置在 Network Attributes 页（全网报文继承、报文级可覆盖）：

![CANdb++ Network 级 E2E P02 属性](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch04-3.png)

> 图：CAN FD 网络下 CANdb++ 的 Network 级 E2E P02 容差（MaxDeltaCounterInit 等）与 E2E_SM 窗口默认参数示例（来源：[《AutoSAR CP开发学习资料》第4章](../../22-项目实战/03-AUTOSAR-CP项目手册/04-E2E端到端保护配置.md)）

### Data ID 分配约定（工程实践）

- 每条受保护报文全网唯一，由通讯矩阵工具统一生成（见 [通讯矩阵ARXML](../../06-汽车网络通讯/03-通讯数据库/03-通讯矩阵ARXML.md)），禁止各 ECU 手工填；
- 版本变更（增删报文）时 Data ID 表整体重新下发，避免"新 ECU 用新表、老 ECU 用旧表"；
- 注意 Data ID / Data ID List 是明文通信配置数据（不具备密码学保密强度），仅用于功能安全防偶然错插/路由错误；若需抗恶意伪造（spoofing），必须叠加 SecOC 密码学认证。

下图为 P02 报文级属性在 CANdb++ 中的典型配置，`E2EDataId01`～`E2EDataId16` 按通信矩阵表依次填入，并配套报文周期与 `E2EDataLength`（bit）：

![CANdb++ 报文级 E2EDataId01～16 列表与报文属性](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch04-4.png)

> 图：P02 报文级 16 项 DataIDList（E2EDataId01～16）与报文周期/长度属性配置实例（来源：[《AutoSAR CP开发学习资料》第4章](../../22-项目实战/03-AUTOSAR-CP项目手册/04-E2E端到端保护配置.md)）

### 6 场景 E2E 故障注入测试矩阵（ISO 26262-6 §10 必测项）

仅测"正常收发不报错"完全无法证明 E2E 有效，ASIL B～D 集成测试必须在 HIL/台架用 CANoe/CAPL 逐一注入以下 6 类故障并实测检出时延：

| 序号 | 故障注入场景 | 台架注入手法（CANoe / 节点插桩） | 期望 P05 状态 | 期望 `E2E_SM` 与消费端反应 | 验收指标 |
|---|---|---|---|---|---|
| 1 | **单/多位翻转（Bit-Flip）** | 在 `VALID` 态修改载荷任意 1 bit 且不重算 CRC（连续 ≥ `MaxErrorValid+1` 帧） | `E2E_P05STATUS_ERROR` | 检出后迁入 `INVALID`，输出安全默认值（扭矩=0），上报 DEM | 检出时间 `T_det ≤ (MaxErrorValid+1)×T_msg < FTTI` |
| 2 | **计数器冻结/重复（Repeat）** | 锁定 `Counter` 保持上一帧值不变，但用该冻结 Counter 重算合法 CRC | `E2E_P05STATUS_REPEATED` | CRC 通过但仍计入错误，超限迁入 `INVALID` 并替代 | 证明不会因"CRC 正确"而放行僵尸帧 |
| 3 | **计数器超窗跳变（Jump）** | 使 `Counter` 一次性跳变 `Delta = MaxDeltaCounter + 1` 并重算合法 CRC | `E2E_P05STATUS_WRONGSEQUENCE` | 立即计入错误，连续超限迁入 `INVALID` | 同时验证 `Delta == MaxDeltaCounter` 应判 `OKSOMELOST` 不误报 |
| 4 | **总线断线/停发（Timeout / NODATA）** | 停止发送节点报文输出，持续超过 Com 接收超时周期 | `E2E_P05STATUS_NONEWDATA` | 配合 Com Deadline Monitoring 或 `TransitToInvalidExtended` 进入 `INVALID` | 验证绝不因 `NONEWDATA` 忽略更新而永久锁死在 `VALID` |
| 5 | **错插/伪装（Wrong DataID）** | 发送端改用相邻报文 `DataID + 1` 计算 CRC，其余字段完全正常 | `E2E_P05STATUS_ERROR` | 持续 CRC 失配，迁入 `INVALID` 并拒收 | 100% 检出路由/矩阵错配 |
| 6 | **突发错误后自愈（Burst Recovery）** | 注入连续错误使其进入 `INVALID`，随后恢复发送正常帧 | `E2E_P05STATUS_OK` | 收到 `< MinOkStateInvalid` 帧时保持 `INVALID`；达到门限后无缝恢复 `VALID` | 验证无抖动闪断，恢复延迟符合安全降级退出规范 |

## 易错点与陷阱

1. **现象：某条信号间歇性 E2E 错，重启又好。 原因：收发两端 Data ID（或 List 表项）版本不一致，恰好旧帧计数器落在轮换表"碰巧对齐"的项上，表现为间歇性。 对策：Data ID 全部由系统描述统一生成下发，联调先跑 E2E 握手/版本检查。**
2. **现象：网关转发后收方永远 CRC 错。 原因：网关两侧用了不同 Data ID（各段总线独立分配），透传时保护字段是按发送侧 Data ID 算的。 对策：网关对受保护 Pdu 做"验后重造"（先按 A 侧 Data ID 校验，再按 B 侧重算保护字段），或全网统一 Data ID。**
3. **现象：同一个 I-PDU 既被 Transformer 保护、又被 SWC 手调 E2E 库再保护一层。 原因：集成时两层都配了 E2E，保护字段嵌套，收方算 CRC 时把外层字段当数据。 对策：一条数据链路只允许一个保护点，配置评审专项检查"重复保护"。**
4. **现象：共享 Pdu（多信号组拼一个 I-PDU）只有部分信号需要保护，整帧保护后 CRC 每次都变。 原因：把保护配在整 Pdu 级，未受保护信号组的正常更新也刷新计数器，接收端非保护消费者误判数据"总在变"。 对策：按信号组拆分保护范围，或整 Pdu 保护时明确所有消费者都做 E2E 检查。**
5. **现象：总线拔线后 `E2E_SM` 一直停在 `E2E_SM_VALID`，消费端死用最后一帧旧扭矩。 原因：`E2E_P_NONEWDATA` 默认不向滑窗写入错误，且未配 Com 接收超时或未开启 R22-11 的 `TransitToInvalidExtended` / `MaxNoNewOrRepeatedData`。 对策：总线断线必配 Com Rx Timeout 联动或显式超时计数器，并在故障注入场景 4 中强制验证。**
6. **现象：复位后收方连续报 `E2E_P05STATUS_WRONGSEQUENCE`（或通用 `E2E_P_WRONGSEQUENCE`）几秒才恢复。 原因：发送方复位计数器清零，收方期望值停在高位，或 `MinOkStateInvalid` 窗口配得过大。 对策：核对 `E2E_SM` 的 `MinOkStateInvalid` 恢复周期，并在重启场景下用首帧同步策略避免硬等回绕。**
7. **工程补充（发送端首帧 Counter=0 实现）**：若整车要求上电或 BusOff 恢复激活后首帧 Counter 必须为 0，可在应用发送任务中按 `Com_IPduGroupState` 状态门控：IPDU Group 未激活期间持续将 `E2EXf_P02ProtectState_*.Counter` 预置为 `0x0F`，激活后首帧经递增逻辑即可稳定输出 `Counter=0`（注：在应用任务直接写入 `E2EXf` 内部状态结构体属于特定项目/Vector MICROSAR 变通做法，破坏了 AUTOSAR BSW 封装边界；若开启 MPU 或多 `OsApplication` 内存分区隔离，跨区写 BSW 静态变量会触发保护异常，工程上应优先通过标准 `E2EXf`/Com 配置实现）。

![AppCanOutput.c 中 IPduGroup 未激活时预置 Counter=0xF](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch04-21.png)

> 图：按 Com_IPduGroupState 门控发送，未激活时预置 E2EXf_P02ProtectState_*.Counter=0x0F 以确保激活首帧 Counter=0（来源：[《AutoSAR CP开发学习资料》第4章](../../22-项目实战/03-AUTOSAR-CP项目手册/04-E2E端到端保护配置.md)）

> [!CAUTION]
> **MPU / 多分区内存隔离红线**：应用任务直接改写 `E2EXf_P02ProtectState_*.Counter` 属于突破 BSW 封装边界的工程变通；一旦工程开启 MPU 或多 `OsApplication` 分区隔离，跨区写入 BSW 静态变量会直接触发 Memory Protection Trap，量产项目应优先通过标准 `E2EXf`/Com 初始化与状态机配置实现首帧清零。

## 面试高频题

**Q1：Data ID 在 E2E 里起什么作用？为什么不随报文传输？**

<details>
<summary>点击展开参考答案与解析</summary>

Data ID 是每条受保护报文的唯一暗号，和长度、计数器、数据一起参与 CRC 计算。不上总线恰恰是精髓：路由错/伪装的帧，接收方用自己的 Data ID 重算 CRC 必然对不上，等于零字节开销获得"防张冠李戴"能力；同时 P02/P22 的 List 轮换模式还能让未对齐计数器的旧帧连 CRC 都过不去。

</details>

**Q2：`E2E_SM` 状态机有哪几个状态？为什么不能只看单帧 `E2E_P05Check` 结果？**

<details>
<summary>点击展开参考答案与解析</summary>

共 5 个状态：`DEINIT` → `NODATA` → `INIT` ↔ `VALID` ↔ `INVALID`。单帧检查无法区分偶发 EMC 丢帧和持续硬故障——如果单帧出错就切安全状态，整车误报率无法接受；如果无状态机滞回，临界抖动会导致信号在正常值与替代值间高频震荡。`E2E_SM` 用滑窗参数（`WindowSizeValid`、`MaxErrorStateValid`、`MinOkStateInvalid` 等）在抗偶发抖动与满足 FTTI 检出时间之间做量化权衡。

</details>

**Q3：E2E 检查失败时消费端应该怎么处理？**

<details>
<summary>点击展开参考答案与解析</summary>

分三层——数据层：仅 `E2E_SM_VALID` 交付新数据，其余 4 态按信号特性给冻结值（缓变量）或替代安全值（快变控制量如扭矩置 0）；故障层：错误类型映射 DEM 事件，区分瞬时/持续；系统层：持续超时触发上层降级甚至进入安全状态，时限按 FTTI 论证。切忌"失败就复位"一刀切。

</details>

**Q4：E2E 库在 AUTOSAR 中有哪几种集成方式，怎么选？**

<details>
<summary>点击展开参考答案与解析</summary>

三种：E2E Transformer（RTE 侧，生成代码调用，SWC 无感，覆盖 RTE 拷贝链，主流推荐）；Com 内嵌（挂 I-PDU 收发路径，覆盖信号池段）；应用手调 E2E 库（最灵活、端点可贴应用门口，但最易漏调和重复调）。选型看保护圈要盖住哪段链路，且一条链路只能有一个保护点。

</details>

**Q5：`MaxDeltaCounter` 和 `MaxErrorStateValid` 怎么按 FTTI 配合整定？**

<details>
<summary>点击展开参考答案与解析</summary>

`MaxDeltaCounter` 决定单次偶发丢帧容忍（`Delta <= MaxDeltaCounter` 仍判 `OKSOMELOST` → 映射为 `E2E_P_OK`），`MaxErrorStateValid` 决定连续硬错检出耗时 `T_det = (MaxErrorStateValid + 1) × T_msg`。两者都受 FTTI 约束：单次丢帧引入的最大数据陈旧度 `(MaxDeltaCounter) × T_msg` 以及持续故障检出耗时 `T_det` 加上执行器进入安全状态的时间，都必须严格小于 FTTI。

</details>

## 延伸

- [01-profile与CRC](03-E2E-profile与CRC.md)——本篇前置：三件武器与 Profile 家族对比；
- [CMAC与新鲜度](../03-信息安全与HSM/02-SecOC-CMAC与新鲜度.md)——SecOC 侧的"防伪造+防重放"，与 E2E 分工互补；
- [通讯矩阵ARXML](../../06-汽车网络通讯/03-通讯数据库/03-通讯矩阵ARXML.md)——Data ID 全网统一分配的系统描述载体；
- [WdgM与Windowed-WDT](05-WdgM与Windowed-WDT.md)——E2E 之外另一类"发现异常"的安全机制，一个管通信一个管程序流。
