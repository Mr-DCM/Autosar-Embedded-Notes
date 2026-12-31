# 配置要点

> 一句话定位：把 CMAC 与新鲜度从原理落到工程——Secured I-PDU 怎么在 8 字节里排版、新鲜度谁来管、认证失败怎么收场，模块参数级配置见 07 区加密栈。
> 等级：L2→L3 ｜ 前置：[SecOC/01-CMAC与新鲜度](02-SecOC-CMAC与新鲜度.md)

## 太长不看

- 配置 SecOC 的第一刀是选定 Profile 并切分 PDU：`Data | Trunc-FV | Trunc-MAC` 三段之和不可超过 DLC；AUTOSAR CP R22-11 标准定义了 **Profile 1（24b MAC + 8b FV）**、**Profile 2（24b MAC + 0b FV）**、**Profile 3（JASPAR：28b MAC + 4b FV）**，CAN-FD/以太网高强度场景常采用扩展自定义配置（**64b MAC + 16b FV**）。
- 新鲜度值不由 SecOC 自身维护，而是通过 **FvM Callout**（`Fvm_GetTxFreshness` / `Fvm_GetRxFreshness`）与 SecOC 交互；认证结果经 `SecOC_VerifyStatusCallout` 上报并联动 `Dem` 记录 DTC，禁止静默丢帧。
- 密钥永远不在 ECU 软件里出现明文：ARXML 仅引用 `CsmKeyId`，真正运算由 [Csm/CryIf/Crypto 栈](../../08-AUTOSAR架构/07-多核与加密栈/04-Csm-CryIf-Crypto.md) 下发到 [HSM/SHE](README.md) 内部完成。
- 量产联调最常翻车的 6 类问题：唤醒丢失 Sync 帧、断电后 Trip Counter 失步、CAN-FD Padding 字节不匹配、大小端 FV 截断位序写反、高负载 `Csm` 异步队列溢出、密钥槽 ID 错位。

### 工程深入场景

一套标准的量产前 SecOC 集成验收 checklist：①双侧 `DataToAuthenticator` 组装参数（`DataID`、Authentic 长度、FV 完整/截断位宽、大小端与 Padding）基线比对；②标准 KAT 向量过 AES-128-CMAC 算法一致性；③FvM 冷启动、KL30 断电、长静默、跨 ResetCycle 边界四场景同步实测；④注入伪造帧/重放帧验证 `SecOC_VerifyStatusCallout` 替代值与 Dem DTC 上报；⑤峰值总线负载下实测 `Com 触发 → CanIf TxConfirmation` 端到端延迟并核对 `Csm` 队列水线。

## 核心概念

SecOC 在通信栈里的位置与调用链——PduR 路由 Secured I-PDU 时插入 SecOC，密码运算全部委托给加密服务栈，密钥则在硬件安全模块里：

![SecOC 在 AUTOSAR 通信栈与加密服务栈中的调用链](../_assets/svg/SecOC-02-配置要点-01.svg)

## 详解

### 1. AUTOSAR CP R22-11 SecOC Profile 1 / 2 / 3 与 CAN-FD 扩展配置对照

依据 `AUTOSAR CP R22-11 SWS_SecOC`，工程上通过配置容器 `SecOCRxPduProcessing` / `SecOCTxPduProcessing` 下的 `SecOCAuthInfoTruncLength`（线缆截断 MAC 长度，取 128-bit CMAC 的 MSB）、`SecOCFreshnessValueLength`（参与 CMAC 计算的完整 FV 位宽）和 `SecOCFreshnessValueTruncLength`（随帧发送的截断 FV 位宽，取完整 FV 的 LSB）来锁定协议契约：

| 配置档位 | 算法族 | `SecOCAuthInfoTruncLength` (Tx MAC, MSB) | `SecOCFreshnessValueLength` (Full FV) | `SecOCFreshnessValueTruncLength` (Tx FV, LSB) | 线缆固定开销 | 适用总线与典型定位 |
|---|---|---:|---:|---:|---:|---|
| **Profile 1** (`24Bit-CMAC-8Bit-FV`) | AES-128-CMAC | **24 bit**（3 B） | 8 ～ 64 bit（典型 64 bit） | **8 bit**（1 B） | 32 bit（4 B） | Classic CAN 8 B 通用主力（4 B Data + 1 B FV + 3 B MAC） |
| **Profile 2** (`24Bit-CMAC-No-FV`) | AES-128-CMAC | **24 bit**（3 B） | **0 bit**（标准默认无 FV）\* | **0 bit**（不发 FV） | 24 bit（3 B） | 无法建立 FV 同步的极简链路（**无防重放能力**，须由上层/外部机制补偿） |
| **Profile 3** (`JASPAR`) | AES-128-CMAC | **28 bit**（3.5 B） | **64 bit**（Trip+Reset+Msg） | **4 bit**（0.5 B） | 32 bit（4 B） | JASPAR 联盟 Classic CAN 8 B 方案（4 B Data + 4b FV + 28b MAC） |
| **CAN-FD / 以太网高强度扩展**（OEM Custom） | AES-128-CMAC | **64 bit**（8 B） | **64 bit**（同步/时间基 FV） | **16 bit**（2 B） | 80 bit（10 B） | CAN-FD（16/24/64 B）与 SOME/IP 核心控车/域控互联，碰撞率 $2^{-64}$ |

> [!WARNING]
> **规范辨析（面试与评审高频坑）**：
> 1. **Profile 2 的 `0 bit` 语义**：`SWS_SecOC` 标准 Profile 2 默认 `FreshnessValueLength = 0`（完全不用 FV，仅防篡改不防重放）；部分 OEM 会在自定义配置里配成"`Full FV = 64 bit` + `Tx Trunc FV = 0 bit`"（依靠 `StbM` 全局时间或单帧计数隐式推进，线上省掉 FV 字节），评审 ARXML 时务必看清 `SecOCFreshnessValueLength` 是否为 0。
> 2. **Profile 3 vs CAN-FD 64b/16b**：AUTOSAR 官方 `SWS_SecOC` 中的 Profile 3 特指 JASPAR（**28-bit MAC + 4-bit Tx FV**，总计恰好 4 B 塞进 Classic CAN）；而 CAN-FD / 域控项目常用的 **64-bit MAC + 16-bit Tx FV** 属于扩展自定义参数组合（常被口头简称"高安全 Profile"），配置 ARXML 时不要盲选 Profile 3 模板后期望自动生成 64-bit MAC。
> 3. **安全底线**：任何车控报文均严禁将 `SecOCAuthInfoTruncLength` 低于 **24 bit**；且 E2E 与 SecOC 叠加时，遵循**"E2E 在 Com 侧先算、SecOC 在 PduR 侧后包"**的固定分层顺序。

### 2. 新鲜度值管理与可编译 C11 FvM / Callout 骨架

AUTOSAR 把新鲜度策略从 `SecOC` 解耦到应用/复杂驱动侧的 **FvM（Freshness Value Manager）**，同时在校验完成后触发 `SecOC_VerifyStatusCallout`。下面给出符合 `AUTOSAR CP R22-11 SWS_SecOC` 签名习惯的可编译 C11 骨架（所有长度参数遵循标准以 **bit** 为单位）：

```c
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

/* 轻量 AUTOSAR 基础类型桩（独立编译校验用；实车工程直接包含 Std_Types.h / SecOC.h / Dem.h） */
#ifndef AUTOSAR_STD_TYPES_STUB
#define AUTOSAR_STD_TYPES_STUB
typedef uint8_t  Std_ReturnType;
typedef uint8_t  uint8;
typedef uint16_t uint16;
typedef uint32_t uint32;
#endif

#ifndef E_OK
#define E_OK        ((Std_ReturnType)0x00u)
#define E_NOT_OK    ((Std_ReturnType)0x01u)
#define E_BUSY      ((Std_ReturnType)0x02u)
#endif

typedef enum {
    SECOC_VERIFICATIONSUCCESS        = 0u,
    SECOC_VERIFICATIONFAILURE        = 1u,
    SECOC_FRESHNESSFAILURE           = 2u,
    SECOC_AUTHENTICATIONBUILDFAILURE = 3u,
    SECOC_NO_VERIFICATION            = 4u
} SecOC_VerificationResultType;

typedef struct {
    uint16                       freshnessValueID;
    SecOC_VerificationResultType verificationStatus;
    uint16                       secOCDataId;
} SecOC_VerificationStatusType;

typedef uint16 Dem_EventIdType;
typedef uint8  Dem_EventStatusType;
#define DEM_EVENT_STATUS_PASSED ((Dem_EventStatusType)0x00u)
#define DEM_EVENT_STATUS_FAILED ((Dem_EventStatusType)0x01u)

/* 桩函数声明：实车链接 AUTOSAR Dem 模块 */
extern Std_ReturnType Dem_SetEventStatus(Dem_EventIdType EventId, Dem_EventStatusType EventStatus);

#define FVM_MAX_CHANNELS          (8u)
#define FVM_FULL_FV_BITS          (64u)
#define FVM_TRUNC_FV_BITS         (8u)
#define FVM_MAX_VERIFY_ATTEMPTS   (3u)
#define FVM_DTC_FAIL_THRESHOLD    (5u)
#define DEM_EVENT_SECOC_AUTH_FAIL ((Dem_EventIdType)0x0101u)
#define DEM_EVENT_SECOC_FV_SYNC   ((Dem_EventIdType)0x0102u)

typedef struct {
    uint64_t tx_full_fv;
    uint64_t rx_last_verified_fv;
    uint64_t rx_pending_cand_fv;
    uint16   consec_auth_fail;
    uint16   consec_fv_fail;
    bool     sync_valid;
} Fvm_ChannelCtxType;

static Fvm_ChannelCtxType g_fvm_ctx[FVM_MAX_CHANNELS];

/* 工具函数：将 64-bit FV 按大端序 (MSB first) 写入缓冲区 */
static void fvm_store_be64(uint8 *buf, uint64_t val)
{
    for (uint32 i = 0u; i < 8u; ++i) {
        buf[i] = (uint8)((val >> (56u - (i * 8u))) & 0xFFu);
    }
}

/* 1. 发送侧 Callout：向 SecOC 提供最新 64-bit 完整新鲜度值 */
Std_ReturnType Fvm_GetTxFreshness(uint16 SecOCFreshnessValueID,
                                  uint8 *SecOCFreshnessValue,
                                  uint32 *SecOCFreshnessValueLength)
{
    if ((SecOCFreshnessValueID >= FVM_MAX_CHANNELS) ||
        (SecOCFreshnessValue == NULL) || (SecOCFreshnessValueLength == NULL)) {
        return E_NOT_OK;
    }
    if (*SecOCFreshnessValueLength < FVM_FULL_FV_BITS) {
        return E_NOT_OK;
    }

    Fvm_ChannelCtxType *ctx = &g_fvm_ctx[SecOCFreshnessValueID];
    if (!ctx->sync_valid) {
        return E_BUSY; /* 唤醒后尚未收到 Master Sync 帧，暂缓发送或走降级 */
    }
    if (ctx->tx_full_fv == UINT64_MAX) {
        return E_NOT_OK; /* 绝不允许回绕至 0 */
    }

    ctx->tx_full_fv += 1u;
    fvm_store_be64(SecOCFreshnessValue, ctx->tx_full_fv);
    *SecOCFreshnessValueLength = FVM_FULL_FV_BITS;
    return E_OK;
}

/* 2. 接收侧 Callout：依据 8-bit 截断 FV 与前向步进次数重构候选 64-bit FV */
Std_ReturnType Fvm_GetRxFreshness(uint16 SecOCFreshnessValueID,
                                  const uint8 *SecOCTruncatedFreshnessValue,
                                  uint32 SecOCTruncatedFreshnessValueLength,
                                  uint16 SecOCAuthVerifyAttempts,
                                  uint8 *SecOCFreshnessValue,
                                  uint32 *SecOCFreshnessValueLength)
{
    if ((SecOCFreshnessValueID >= FVM_MAX_CHANNELS) ||
        (SecOCTruncatedFreshnessValue == NULL) ||
        (SecOCFreshnessValue == NULL) || (SecOCFreshnessValueLength == NULL)) {
        return E_NOT_OK;
    }
    if ((SecOCTruncatedFreshnessValueLength != FVM_TRUNC_FV_BITS) ||
        (*SecOCFreshnessValueLength < FVM_FULL_FV_BITS)) {
        return E_NOT_OK;
    }
    if (SecOCAuthVerifyAttempts > FVM_MAX_VERIFY_ATTEMPTS) {
        return E_NOT_OK;
    }

    Fvm_ChannelCtxType *ctx = &g_fvm_ctx[SecOCFreshnessValueID];
    if (!ctx->sync_valid) {
        return E_BUSY;
    }

    uint64_t rx_lsb8    = (uint64_t)SecOCTruncatedFreshnessValue[0];
    uint64_t last_fv    = ctx->rx_last_verified_fv;
    uint64_t last_upper = last_fv & ~0xFFULL;
    uint64_t last_lsb8  = last_fv & 0xFFULL;

    /* 严格单调前向步进：若收到低位 <= 本地低位，必然发生跨 256 进位，绝不向后回退 */
    uint64_t carry = (rx_lsb8 <= last_lsb8) ? 1ULL : 0ULL;
    uint64_t step  = carry + (uint64_t)SecOCAuthVerifyAttempts;
    if (step > ((UINT64_MAX - last_upper) >> 8u)) {
        return E_NOT_OK;
    }

    uint64_t cand_fv = last_upper + (step << 8u) + rx_lsb8;
    if (cand_fv <= last_fv) {
        return E_NOT_OK;
    }

    ctx->rx_pending_cand_fv = cand_fv; /* 暂存候选值，仅在 CMAC 校验通过后才提交 */
    fvm_store_be64(SecOCFreshnessValue, cand_fv);
    *SecOCFreshnessValueLength = FVM_FULL_FV_BITS;
    return E_OK;
}

/* 3. 校验结果 Callout：成功则推进本地 FV；失败则累计故障并上报 Dem DTC */
void SecOC_VerifyStatusCallout(SecOC_VerificationStatusType verificationStatus)
{
    uint16 id = verificationStatus.freshnessValueID;
    if (id >= FVM_MAX_CHANNELS) {
        return;
    }
    Fvm_ChannelCtxType *ctx = &g_fvm_ctx[id];

    switch (verificationStatus.verificationStatus) {
        case SECOC_VERIFICATIONSUCCESS:
            if (ctx->rx_pending_cand_fv > ctx->rx_last_verified_fv) {
                ctx->rx_last_verified_fv = ctx->rx_pending_cand_fv;
            }
            ctx->consec_auth_fail = 0u;
            ctx->consec_fv_fail   = 0u;
            (void)Dem_SetEventStatus(DEM_EVENT_SECOC_AUTH_FAIL, DEM_EVENT_STATUS_PASSED);
            (void)Dem_SetEventStatus(DEM_EVENT_SECOC_FV_SYNC, DEM_EVENT_STATUS_PASSED);
            break;

        case SECOC_VERIFICATIONFAILURE:
            if (ctx->consec_auth_fail < UINT16_MAX) {
                ctx->consec_auth_fail += 1u;
            }
            if (ctx->consec_auth_fail >= FVM_DTC_FAIL_THRESHOLD) {
                (void)Dem_SetEventStatus(DEM_EVENT_SECOC_AUTH_FAIL, DEM_EVENT_STATUS_FAILED);
            }
            break;

        case SECOC_FRESHNESSFAILURE:
            if (ctx->consec_fv_fail < UINT16_MAX) {
                ctx->consec_fv_fail += 1u;
            }
            if (ctx->consec_fv_fail >= FVM_DTC_FAIL_THRESHOLD) {
                (void)Dem_SetEventStatus(DEM_EVENT_SECOC_FV_SYNC, DEM_EVENT_STATUS_FAILED);
            }
            break;

        default:
            /* SECOC_AUTHENTICATIONBUILDFAILURE / SECOC_NO_VERIFICATION: 记入诊断计数 */
            break;
    }
}
```

> [!CAUTION]
> **FV 验后提交与防回绕红线**：`Fvm_GetRxFreshness` 算出的候选 FV 只能暂存到 `rx_pending_cand_fv`，**必须在 `SecOC_VerifyStatusCallout` 收到 `SECOC_VERIFICATIONSUCCESS` 后才推进 `rx_last_verified_fv`**——若在验签前提前更新本地值，攻击者仅凭一帧伪造的高 FV 报文就能把接收端计数器拉爆，导致永久拒绝正常报文（DoS）。同样，发送侧计数器到达 `UINT64_MAX` 或 NvM Trip 上限时**必须阻断并报错，严禁回绕归零**。

### 3. 认证失败处理与时序预算

- **认证失败分层收场**：丢弃本帧（底线）→ Com 侧替代值/默认值（防应用消费陈旧信号）→ `SecOC_VerifyStatusCallout` 累计失败次数并经 `Dem` 记录 DTC / 上报 IDS 安全事件 → 关键车控信号触发安全降级（与 E2E / [看门狗与监控](../02-软件安全与MCU闭环/README.md) 联动）。
- **时序预算公式**：单帧发送端附加延迟 $T_{\text{SecOC,Tx}} = T_{\text{FvM}} + T_{\text{CsmQueue}} + T_{\text{HSM\_IPC}} + T_{\text{AES\_CMAC}}$。硬件 HSM/CSEc 单次 64 B CMAC 仅约 `20～80 µs`，但峰值并发时 `Csm` 队列排队延迟可达 `0.5～2 ms`。10 ms 周期车控报文必须用示波器/Trace 实测 `Com_MainFunctionTx` 到 `CanIf_TxConfirmation` 的最坏响应时间，并为高优先级底盘/动力 PDU 分配独立的高优先级 `CsmJob` / 加密通道。

### 4. SecOC 工程排障 6 大典型案例速查表

| 编号 | 现场故障现象 | 根因定位 | 诊断证据与抓包特征 | 根治对策 |
|---|---|---|---|---|
| **1** | 休眠唤醒后前 `0.5～2 s` 业务报文大面积认证失败，随后自动恢复 | **唤醒后丢失 Master 首帧 Sync Message**：Slave 比 Master 晚醒（或早醒）错过了唤醒首条 Sync 帧，FvM 停留在旧 `Trip`/`Reset` 值 | 总线 Trace 显示业务帧早于 Sync 帧发出，或 Slave `Fvm_GetRxFreshness` 持续返回 `E_BUSY` / `SECOC_FRESHNESSFAILURE` | Master 唤醒后连续快速重发 3 帧 Sync Message（如间隔 20 ms），且业务发送侧在 `sync_valid == false` 期间按 OEM 规范抑制发送或走受控降级 |
| **2** | 拔插蓄电池（KL30 断电）后某 ECU 永久无法通过认证，重新刷写/清 NvM 才恢复 | **Trip Counter 掉电未落盘导致失步**：KL30 突断使 Master 上一次 `NvM_WriteBlock(Trip)` 未完成，重启后 Trip 倒退，而带电池保持/已同步的 Slave 拒绝更低 Trip | 读 DID 对比 Master 与 Slave 的 Trip Counter，发现 `Master.Trip < Slave.Trip` | Master 在**上电自检阶段即立即递增并同步写 NvM**（不等下电写）；且上电检测异常掉电标志时对 Trip 额外跳增安全步长（如 `+10`） |
| **3** | Classic CAN 迁移到 CAN-FD 后，Payload 与 FV 全对但 CMAC 100% 校验失败 | **CAN-FD DLC 填充字节不匹配**：发端 `CanIf` 填 `0xFF`，收端按 `0x00` 解包或把填充字节错算进了 `Authentic I-PDU` 长度 | 用脚本按 KAT 重算 CMAC：仅当改写尾随 Padding 字节（`0x00` ↔ `0xFF`）后 MAC 才吻合 | 双侧严格锁定 `SecOCAuthenticPduLength`（只覆盖真实业务字节，不含 DLC 补齐字节），并统一 CAN-FD `CanFdPaddingValue` |
| **4** | 双侧使用相同测试密钥和相同计数器，收发各自自测通过但联调全挂 | **大小端 FV 截断或 `DataID` 字节序写反**：一侧把 64-bit FV 按小端序拼入 `DataToAuthenticator`，或截断取了高 8 bit 而非低 8 bit | 抓取送入 `Csm_MacGenerate` 的原始字节数组，发现 `DataID` 或 `Full FV` 字节顺序镜像反转 | 严格按 `SWS_SecOC §7.5.1` 统一大端序（MSB first），集成第一天必跑双方同一组 KAT 输入/输出向量 |
| **5** | 低负载正常，整车急加速/诊断并发时偶发 `SECOC_AUTHENTICATIONBUILDFAILURE` 与丢帧 | **`Csm` 异步作业队列溢出**：高总线负载叠加 UDS 刷写/验签，占满 `CsmQueueSize`，`Csm_MacGenerate` 返回 `CRYPTO_E_QUEUE_FULL` | 监控 `Csm` 返回码统计及任务 Trace，发现 `Crypto` 驱动处于 `CRYPTO_E_BUSY` 期间队列深度触顶 | 按峰值并发帧数 × 2 扩容 `CsmQueueSize`，并为高优先级车控 SecOC 与低优先级诊断/OTA 划分独立 `Csm` 优先级通道 |
| **6** | 更换产线样件或升级 HSM 固件后，特定几条 PDU 100% 校验失败，其余正常 | **Key Slot ID 映射错位**：`SecOC` 的 `CsmKeyRef` → `CryIfKey` → HSM 底层物理 `KEY_x` 槽号在收发一侧错配（如用 `KEY_3` 对 `KEY_5`） | 仅共用某把 Group Key 的 PDU 集体失败；读取 HSM Key Slot 清单与 ARXML 映射表比对即暴露 | 把"PDU ↔ DataID ↔ CsmKeyId ↔ HSM 物理槽号"四列映射表纳入双侧接口控制文档（ICD）做 CI 自动校验 |

> [!TIP]
> **联调首日必做 KAT 对账**：双侧通车联调前，先用标准测试密钥对同一组 `DataToAuthenticator`（`DataID (BE) || Authentic I-PDU || 完整 FV (BE)`）原始字节流跑通 **AES-128-CMAC Known Answer Test（KAT）**，可在 10 分钟内排掉绝大部分大小端序、截断 bit 偏移与 CAN-FD Padding 错配。

## 易错点与陷阱

1. **现象：改版后一侧 MAC 从 3 B 变 4 B，另一侧还在用旧布局，认证 100% 失败。** 原因：Secured I-PDU 排版是收发双侧契约，单侧 ARXML 重新生成即错位。对策：排版参数（Authentic 长度/FV 与 MAC 截断长度/偏移）纳入整车网络矩阵基线管理。
2. **现象：SecOC 校验通过但 E2E 校验失败（或反之）。** 原因：两层保护组装顺序错位，或 SecOC 失败上抛替代值触发了 E2E 误报。对策：固定"E2E 在 Com 侧先算、SecOC 在 PduR 侧后包"，联调同时注入单层故障验证两层解耦。
3. **现象：诊断/刷写会话下 SecOC 干扰 UDS 刷写。** 原因：刷写流量误配进 SecOC 保护或共用同一 Csm 通道造成饥饿。对策：诊断物理寻址刷写通道与车控 SecOC 使用独立密钥槽及独立 Csm 队列优先级。
4. **现象：HSM 未就绪时 SecOC 报 Key 未初始化，启动序崩溃。** 原因：启动依赖未排好，`SecOC_Init` 早于 HSM 固件就绪。对策：ECU 启动序列显式等待 HSM Ready 标志（见 [TC377 HSM 安全启动](04-TC377-HSM.md)），未就绪前走受控默认值策略而非死等阻塞。

## 面试高频题

**Q：AUTOSAR CP R22-11 里 SecOC Profile 1、2、3 的核心参数分别是什么？CAN-FD 上怎么配？**

<details>
<summary>点击展开参考答案与解析</summary>

三者均采用 AES-128-CMAC。Profile 1 为 24-bit MAC + 8-bit Tx FV（4 B 开销，Classic CAN 主力）；Profile 2 为 24-bit MAC + 0-bit Tx FV（默认无 FV，仅用于无法同步 FV 的受限场景）；Profile 3 为 JASPAR 方案，28-bit MAC + 4-bit Tx FV + 64-bit Full FV（总开销仍为 4 B）。在 CAN-FD（16/24/64 B）高安全场景下，通常使用自定义扩展配置，将 MAC 提升至 64 bit（8 B）、Tx FV 提升至 16 bit（2 B）。

</details>

**Q：`Fvm_GetRxFreshness` 的 `SecOCAuthVerifyAttempts` 参数怎么工作？为什么校验通过后才能更新本地 FV？**

<details>
<summary>点击展开参考答案与解析</summary>

当首轮候选 FV 算出的 CMAC 不匹配时，SecOC 会递增 `SecOCAuthVerifyAttempts`（`0, 1, 2...` 直到上限）反复调用 `Fvm_GetRxFreshness` 请求下一个严格单调递增的前向候选 FV 并重算 CMAC。候选 FV 必须暂存，**只有收到 `SecOC_VerifyStatusCallout(SECOC_VERIFICATIONSUCCESS)` 后才提交更新 `last_verified_fv`**——若在验签前就更新，攻击者发一帧带超大伪造 FV 的假报文就能把接收端计数器"拉爆"造成永久拒绝服务（DoS）。

</details>

**Q：SecOC 和加密服务栈（Csm/CryIf/Crypto）是什么关系？**

<details>
<summary>点击展开参考答案与解析</summary>

SecOC 只负责协议编排——组包、调 FvM 获取新鲜度、拼装 `DataToAuthenticator` 与比对结果，本身不执行密码运算；CMAC 计算通过 `Csm_MacGenerate`/`Csm_MacVerify` 委托给加密服务栈，经 `CryIf` 抽象路由到具体芯片的 `Crypto` 驱动，最终在 HSM/SHE 硬件中完成。这种分层使跨平台移植（如 TC377 换 S32K）只需替换底层 Crypto 驱动与密钥槽映射。

</details>

## 延伸

- [SecOC/01-CMAC与新鲜度](02-SecOC-CMAC与新鲜度.md)：本篇的原理底座与 JASPAR 同步新鲜度详解
- [07 区 SecOC 配置](../../08-AUTOSAR架构/07-多核与加密栈/05-SecOC配置.md)：模块参数级配置实操（SecOC 配置容器、Csm job 映射）
- [07 区 Csm-CryIf-Crypto](../../08-AUTOSAR架构/07-多核与加密栈/04-Csm-CryIf-Crypto.md)：CMAC 作业排队、通道与优先级配置
- [TC377-HSM](04-TC377-HSM.md)：CMAC 密钥槽与硬件加速的落点
- [05 区 CAN-FD 帧与 BRS](../../06-汽车网络通讯/01-CAN与CAN-FD/05-FD帧与BRS.md)：DLC 不够时上 FD 的帧格式基础
