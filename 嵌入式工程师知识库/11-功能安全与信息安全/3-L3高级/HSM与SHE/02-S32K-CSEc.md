# S32K-CSEc

> 一句话定位：S32K1xx 上的 CSEc——SHE 规范的"官方硬件实现"，固定微码、可配 3/10/20 个用户密钥槽（SHE 基数 10 槽）、CMAC 安全启动，够 SecOC 用但没有非对称引擎，与 TC377 HSM 一高一低正好凑成双平台对照组。
> 等级：L2→L3 ｜ 前置：[TC377-HSM](01-TC377-HSM.md)

## 太长不看

- **千万别把 S32K1xx 和 S32K3xx 混为一谈**：**S32K1xx**（Cortex-M4F/M0+）的安全引擎是嵌入在 **FTFC（Flash 模块）** 内的 **CSEc**（SHE 1.1 规范硬化、固定微码、仅 AES-128 对称、无 RSA/ECC/SHA-2）；而 **S32K3xx**（Cortex-M7 主核）已全面换代为独立的 **HSE_B** 子系统（独立 Cortex-M0+ 安全核 + MU 邮箱 + 完整 AES-128/192/256、SHA-2、RSA/ECC PKI 与可升级固件）。
- CSEc 通过 FlexNVM 分区命令（`PGMPART`）启用，可配置 **3 / 10 / 20 个** Flash 用户密钥槽（10 槽对应标准 SHE `KEY_1..KEY_10`），密钥操作经 128 B 专属 **CSEc PRAM** 邮箱投递并由 `FTFC->FSTAT[CCIF]` 握手。
- S32K1xx CSEc 支持三种硬件安全启动模式：**Sequential（串行） / Parallel（并行） / Strict（严格串行）**——核心权衡是冷启动首帧时间 vs 启动期代码完整性与密钥解锁约束。
- 四个一踩就报废或锁死芯片的致命坑：`PGMPART` 错配 `DEPART`/`EEESIZE`、对 `MASTER_ECU_KEY` 误置 `WRITE_PROT`、启用 `BOOT_MAC_KEY` + `DEBUG_PROT` 后 mass-erase 被拒（需 `DBG_CHAL`/`DBG_AUTH` 解锁）、以及高频写密钥烧穿 FlexNVM 模拟 EEPROM 擦写寿命。

### 工程深入场景

S32K1xx 量产线的标准密钥注入流水线：① 空白片先执行一次 `PGMPART` 命令划分 FlexNVM 模拟 EEPROM 与 CSEc 密钥槽数量（如 10 槽或 20 槽）；② 产线工装通过 `CMD_LOAD_KEY`（M1～M3）先注入 `MASTER_ECU_KEY`，再逐一注入 `BOOT_MAC_KEY` 与 SecOC 业务 `KEY_x` 并核验回执 `M4/M5`；③ 烧录 Bootloader 与 App 镜像后，由 `CMD_BOOT_DEFINE` 配置启动模式与 `BOOT_SIZE`，计算并写入 `BOOT_MAC`。注意：样件与量产件的密钥域与生命周期截然不同，联调前务必核对芯片是否已锁 `DEBUG_PROT`。

## 核心概念

SHE Boot 安全启动流程——CSEc 上电自动校验 Boot 区、Bootloader 校验 App、确认通过后调用 `CMD_BOOT_OK` 解锁受 `BOOT_PROT` 保护密钥的三段式：

![S32K1xx CSEc SHE Boot 三段式安全启动流程](../../_assets/svg/HSM与SHE-02-S32K-CSEc-01.svg)

## 详解

### 1. 严防混淆：S32K1xx (`FTFC + CSEc`) vs S32K3xx (`HSE_B`) vs TC377 HSM

工程评审与面试中最常见的致命张冠李戴，是把 S32K1xx 的轻量 CSEc 与 S32K3xx 的独立 HSE_B 混为一谈。三者硬件定位对照如下：

| 对比维度 | NXP **S32K1xx**（`FTFC + CSEc`） | NXP **S32K3xx**（`HSE_B`） | Infineon **TC377**（片上 `HSM`） |
|---|---|---|---|
| **主核架构** | Arm Cortex-M4F（S32K14x）/ M0+（S32K11x） | Arm **Cortex-M7**（单核/双核/锁步，最高 320 MHz） | 3× TriCore TC1.6.2P（CPU0/CPU1 锁步） |
| **安全子系统形态** | **无独立安全 CPU**；固化微码引擎嵌入 Flash 控制器 `FTFC`，借用 FlexNVM/FlexRAM | **独立安全岛**（内置专用 **Arm Cortex-M0+** 安全核 + 硬件密码引擎） | **独立安全岛**（内置专用 **Arm Cortex-M3** 安全核 + 96 KB 独占 SRAM） |
| **主核通信机制** | 128 B 专属 **CSEc PRAM**（`0x1400_0000`）+ `FTFC->FSTAT[CCIF]` | 专用硬件 **MU（Messaging Unit）** 邮箱与中断 | **HSM Bridge（`HT2HSM`/`HSM2HT`）** + 非缓存共享内存（`0xBxxxxxxx`） |
| **密码算法能力** | **仅 AES-128**（ECB/CBC/CMAC）+ TRNG/PRNG；**无 SHA-2、无 RSA/ECC** | **全套对称+非对称**：AES-128/192/256、SHA-2、**RSA / ECC PKI**、TRNG | **全套对称+非对称**：AES-128、SHA-256、**PKC（RSA/ECC）**、TRNG |
| **固件可升级性** | 微码固化在芯片 ROM，**不可升级** | 支持 NXP 签名加密的 **HSE_B 固件现场升级** | 支持第三方/自研 HSM 固件升级（锁定在 PFlash0 独占区） |
| **EVITA 定位 & 典型场景** | **EVITA Light（SHE 1.1）**：车身/执行器节点 ECU 的 SecOC + CMAC 安全启动 | **EVITA Medium～Full**：域控、中央网关、OTA 非对称验签、V2X/TLS | **EVITA Medium～Full**：动力/底盘域控、网关、ASIL D + 高安全融合 |

> [!TIP]
> **从 S32K1xx 迁移到 S32K3xx 的软件分层边界**：若项目从 S32K1xx 升级到 S32K3xx，AUTOSAR 上层加密服务栈（`Csm` → `CryIf` → `SecOC`）配置架构可基本复用，但底层 **`Crypto` MCAL 驱动必须彻底更换**（从 `FTFC + CSEc PRAM` 换为 `HSE_B MU` 邮箱驱动），且只有 S32K3xx `HSE_B` 才能硬件原生胜任 OTA 的 RSA/ECDSA 非对称验签。

### 2. SHE 1.1 密钥槽地图、属性标志位与 M1–M5 密钥更新协议

#### 2.1 SHE 1.1 密钥槽地图（含 S32K1xx 20 槽扩展）

| Key ID (`hex`) | 密钥名称 | 存储介质 | 核心用途与权限特点 |
|---|---|---|---|
| `0x00` | `SECRET_KEY` | 芯片出厂熔丝/只读区 | 芯片唯一硬件根密钥，**永不可读出、永不可修改**，仅用于导出芯片唯一派生信息（如 `CMD_EXPORT_RAM_KEY` 保护或产线溯源） |
| `0x01` | `MASTER_ECU_KEY` | FlexNVM（安全 EEPROM） | 全片最高授权密钥；更新 `BOOT_MAC_KEY`、`KEY_x` 与执行 `CMD_DBG_AUTH` 解锁调试/擦除密钥区的根本授权锚 |
| `0x02` | `BOOT_MAC_KEY` | FlexNVM | 安全启动专用 AES-128 密钥，用于硬件自动校验 Boot 区 CMAC |
| `0x03` | `BOOT_MAC` | FlexNVM | 存放 Boot 区预期 128-bit CMAC 摘要（不是密钥本体，供上电比对） |
| `0x04 ~ 0x0D` | `KEY_1 ~ KEY_10` | FlexNVM | HIS-SHE 1.1 标准 10 个用户持久密钥槽（SecOC 业务密钥、UDS `0x27` 密钥等） |
| `0x0E` | `RAM_KEY` | 内部易失性 RAM | **掉电即失**，适合临时会话密钥；可通过 `CMD_LOAD_PLAIN_KEY`（仅开发）或 `M1~M3` 装载 |
| `0x04 ~ 0x0D`（`KBS=1`） | `KEY_11 ~ KEY_20` | FlexNVM（S32K1xx 扩展） | 当 `PGMPART` 配为 20 槽模式时，通过命令头 `Key Bank Select (KBS = 1)` 访问扩展的 10 个用户槽 |

#### 2.2 密钥属性标志位（FID，随 `M2` 写入每个 Flash 密钥槽）

- **`WRITE_PROT`**：置 `1` 后该槽**永久只读、不可再用 `CMD_LOAD_KEY` 更新**（防篡改，但对 `MASTER_ECU_KEY` 置位极度危险！）。
- **`BOOT_PROT`**：置 `1` 后，若上电 Secure Boot 失败（或调用了 `CMD_BOOT_FAILURE`），**本次上电周期内**该密钥被硬件锁定禁止使用。
- **`DEBUG_PROT`**：置 `1` 后，只要检测到外部调试器（SWD/JTAG）挂载，硬件自动禁用该密钥（防在线提取或借调试器调用加密预言机）。
- **`KEY_USAGE`**：`0` = 仅限 AES 加密/解密；`1` = 仅限 **CMAC 生成/校验**（职责分离，防止 SecOC CMAC 密钥被滥用来做加密预言机攻击）。
- **`WILDCARD`**：置 `1` 时允许 `M1` 中的 `UID = 0` 通配更新（便于产线广播同密钥，但安全性降低，量产一般置 `0` 强制绑定单芯片 120-bit `UID`）。
- **`VERIFY_ONLY`**：置 `1` 时（结合 `KEY_USAGE=1`）仅允许 `CMD_VERIFY_MAC`，禁止 `CMD_GENERATE_MAC`（接收端专用，攻破接收 ECU 也无法伪造发送端 MAC！）。

#### 2.3 M1–M5 安全密钥更新协议（`CMD_LOAD_KEY`，HIS-SHE 1.1 §4.13.3）

即使在不可信的产线总线或售后诊断通道上更新密钥，也绝不发送明文新密钥，而是通过 5 组 128-bit 密文块完成双向认证闭环：

1. **派生存取子密钥**（Miyaguchi-Preneel 单向压缩函数 `MP_KDF`）：
   - $K_1 = \text{MP\_KDF}(K_{\text{AuthID}} \;\|\; \text{KEY\_UPDATE\_ENC\_C})$（加密子密钥，常量 `0x010153484500800000000000000000B0`）
   - $K_2 = \text{MP\_KDF}(K_{\text{AuthID}} \;\|\; \text{KEY\_UPDATE\_MAC\_C})$（认证子密钥，常量 `0x010253484500800000000000000000B0`）
2. **主机下发 `M1`（16 B）+ `M2`（32 B）+ `M3`（16 B）**：
   - `M1 = UID (120 bit) || Target_ID (4 bit) || Auth_ID (4 bit)`（锁定目标芯片与授权槽）
   - `M2 = AES-128-CBC_Enc(K1, IV=0, CID (28 bit 严格递增防重放) || FID (6 bit 属性) || 0...0 (94 bit) || Key_New (128 bit))`
   - `M3 = AES-128-CMAC(K2, M1 || M2)`（校验 `M1||M2` 完整性，防篡改）
3. **CSEc 校验并落盘后回传证明 `M4`（32 B）+ `M5`（16 B）**：
   - 硬件验证 `M3` 且 `CID > CID_old` 后解密写入新密钥与新 `CID`，随后派生 $K_3, K_4$ 生成 `M4 = UID || Target_ID || Auth_ID || AES_ECB(K3, CID_new || 1 || 0...)` 与 `M5 = CMAC(K4, M4)`，回传产线服务器完成入库闭环确认。

### 3. S32K1xx CSEc 三种安全启动模式深度对比

调用 `CMD_BOOT_DEFINE`（仅可配置一次，除非通过 `DBG_AUTH` 重置安全区）选定启动模式与覆盖范围 `BOOT_SIZE`（单位为 bit，必须与链接脚本 Bootloader 镜像长度严格一致）：

| 维度 | **Sequential Boot（串行启动）** | **Parallel Boot（并行启动）** | **Strict Sequential Boot（严格串行）** |
|---|---|---|---|
| **上电时主核行为** | CSEc 先阻塞校验 `BOOT_SIZE` 区域 CMAC，**校验完成后才释放 Cortex-M4F 复位** | 上电后**立即释放主核与 CSEc 并行运行**；主核可马上初始化时钟与 CAN | 同 Sequential，先完全阻塞校验完成后才释放主核复位 |
| **冷启动首帧速度** | 中（校验 64 KB 约数毫秒；若覆盖 512 KB App 则耗时拉长） | **最快**（主核 0 等待即可发首帧 CAN NM） | 较慢（须完整验完才启动） |
| **校验失败后果** | 设置 `BOOT_STATUS` 失败标志，**锁定所有 `BOOT_PROT` 密钥**，但仍释放主核允许进入恢复模式 | 校验失败后同样锁定 `BOOT_PROT` 密钥；但失败前主核已跑了一段未经验证的代码 | 校验失败后锁定 `BOOT_PROT` 密钥；且**强约束 `CMD_BOOT_OK` 与自动计算行为**，严禁跳过校验阶段直接使用受保护密钥 |
| **安全强度与适用场景** | **平衡主力**：校验精简 Bootloader（32～64 KB）既快又堵死冷启动抢跑，再由 BL 校验 App | 对冷启动耗时极其严苛的节点（须注意：主核在校验结束前不能访问 `BOOT_PROT` 密钥且存在时间窗口风险） | 最高安全合规需求（如防篡改要求严苛的关键控制节点） |

> [!NOTE]
> **安全启动失败语义辨析**：调用 `CMD_BOOT_FAILURE` **只会在本次上电周期内锁定带 `BOOT_PROT` 标志的密钥**，**不会永久锁死芯片或禁止下次上电启动**；下次复位仍会重新执行 Secure Boot。

### 4. 可编译 C11 参考：S32K1xx CSEc PRAM 命令投递与 `CMD_GENERATE_MAC` / `CMD_BOOT_OK` 骨架

下面给出符合 NXP S32K1xx RM（FTFC / CSEc 章节）寄存映射逻辑的可编译 C11 驱动骨架，展示 128-bit 大端命令头组装、`FTFC->FSTAT[CCIF]` 轮询以及 SHE 错误码判定：

```c
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

/* S32K1xx FTFC 状态寄存器位定义与 CSEc PRAM 视图（独立编译桩；实车映射至 0x4002_0000 / 0x1400_0000） */
#define FTFC_FSTAT_CCIF_MASK       (0x80u)
#define FTFC_FSTAT_ACCERR_MASK     (0x20u)
#define FTFC_FSTAT_FPVIOL_MASK     (0x10u)

#define CSEC_CMD_GENERATE_MAC      (0x05u)
#define CSEC_CMD_BOOT_FAILURE      (0x0Eu)
#define CSEC_CMD_BOOT_OK           (0x0Fu) /* 注：0x11 为 CMD_BOOT_DEFINE，0x12 为 CMD_DBG_CHAL */
#define CSEC_FMT_COPY              (0x00u)
#define CSEC_CALL_SEQ_FIRST        (0x00u)

/* HIS-SHE 1.1 标准错误码 (PRAM Word 1 高 16 位) */
#define CSEC_ERC_NO_ERROR          (0x0001u)
#define CSEC_ERC_SEQUENCE_ERROR    (0x0002u)
#define CSEC_ERC_KEY_NOT_AVAILABLE (0x0004u)
#define CSEC_ERC_KEY_INVALID       (0x0008u)
#define CSEC_ERC_NO_SECURE_BOOT    (0x0020u)
#define CSEC_ERC_KEY_WRITE_PROT    (0x0040u)
#define CSEC_ERC_MEMORY_FAILURE    (0x0400u)
#define CSEC_ERC_BUSY              (0x1000u)

typedef struct {
    volatile uint8_t fstat;
} FtfcRegsMock;

typedef struct {
    volatile uint32_t words[32]; /* 128 B CSEc PRAM (0x1400_0000 .. 0x1400_007F) */
} CsecPramMock;

static FtfcRegsMock g_ftfc_regs = { FTFC_FSTAT_CCIF_MASK };
static CsecPramMock g_csec_pram;

static uint32_t csec_pack_header(uint8_t cmd, uint8_t fmt, uint8_t seq, uint8_t key_id)
{
    /* S32K1xx CSEc PRAM Word 0 (Big-Endian 协议视图):
     * [31:24] FuncID(Cmd) | [23:16] FuncFormat | [15:8] CallSeq | [7:0] KeyID
     */
    return ((uint32_t)cmd << 24u) |
           ((uint32_t)fmt << 16u) |
           ((uint32_t)seq << 8u)  |
           ((uint32_t)key_id);
}

static bool csec_wait_ccif(uint32_t max_loops)
{
    while (((g_ftfc_regs.fstat & FTFC_FSTAT_CCIF_MASK) == 0u) && (max_loops > 0u)) {
        max_loops -= 1u;
    }
    return (g_ftfc_regs.fstat & FTFC_FSTAT_CCIF_MASK) != 0u;
}

static uint16_t csec_read_erc(void)
{
    /* 命令执行完毕后，PRAM Word 1 高 16 位返回 ErrorBits (S32K1xx RM Table: CSEc Header) */
    return (uint16_t)((g_csec_pram.words[1] >> 16u) & 0xFFFFu);
}

/* 1. 调用 CSEc 对单块 (<= 112 B) 数据生成 128-bit AES-CMAC */
uint16_t S32kCsec_GenerateMacSingleBlock(uint8_t key_id,
                                         const uint8_t *msg,
                                         uint32_t msg_len_bytes,
                                         uint8_t out_mac[16])
{
    if ((msg == NULL) || (out_mac == NULL) || (msg_len_bytes == 0u) || (msg_len_bytes > 112u)) {
        return CSEC_ERC_SEQUENCE_ERROR;
    }
    if (!csec_wait_ccif(100000u)) {
        return CSEC_ERC_BUSY;
    }

    /* 清除旧的访问/保护错误标志 */
    g_ftfc_regs.fstat = (uint8_t)(FTFC_FSTAT_ACCERR_MASK | FTFC_FSTAT_FPVIOL_MASK);

    /* Word 3 写消息位长度 (bit)；Word 4..31 (Page 1..7) 写消息净荷 */
    g_csec_pram.words[3] = msg_len_bytes * 8u;
    for (uint32_t w = 0u; w < 28u; ++w) {
        g_csec_pram.words[4u + w] = 0u;
    }
    for (uint32_t i = 0u; i < msg_len_bytes; ++i) {
        uint32_t word_idx = 4u + (i / 4u);
        uint32_t shift    = 24u - ((i % 4u) * 8u);
        g_csec_pram.words[word_idx] |= ((uint32_t)msg[i] << shift);
    }

    /* 最后写 Word 0 命令头即自动触发 CSEc 执行（硬件拉低 CCIF 直到完成） */
    g_csec_pram.words[0] = csec_pack_header(CSEC_CMD_GENERATE_MAC,
                                            CSEC_FMT_COPY,
                                            CSEC_CALL_SEQ_FIRST,
                                            key_id);

    if (!csec_wait_ccif(100000u)) {
        return CSEC_ERC_BUSY;
    }

    uint16_t erc = csec_read_erc();
    if (erc != CSEC_ERC_NO_ERROR) {
        return erc;
    }

    /* 输出 128-bit CMAC 位于 PRAM Page 2 (Word 8..11，大端序) */
    for (uint32_t i = 0u; i < 16u; ++i) {
        uint32_t w = g_csec_pram.words[8u + (i / 4u)];
        out_mac[i] = (uint8_t)((w >> (24u - ((i % 4u) * 8u))) & 0xFFu);
    }
    return CSEC_ERC_NO_ERROR;
}

/* 2. Bootloader 验完 App 后向 CSEc 报告 BOOT_OK 解锁 BOOT_PROT 密钥（或失败报告 BOOT_FAILURE） */
uint16_t S32kCsec_ReportBootResult(bool app_verified_ok)
{
    if (!csec_wait_ccif(100000u)) {
        return CSEC_ERC_BUSY;
    }
    uint8_t cmd = app_verified_ok ? CSEC_CMD_BOOT_OK : CSEC_CMD_BOOT_FAILURE;
    g_csec_pram.words[0] = csec_pack_header(cmd, CSEC_FMT_COPY, CSEC_CALL_SEQ_FIRST, 0x00u);

    if (!csec_wait_ccif(100000u)) {
        return CSEC_ERC_BUSY;
    }
    return csec_read_erc();
}
```

### 5. S32K1xx CSEc 四大"致命级"硬件陷阱

| 陷阱编号 | 致命现象 | 硬件级根因 | 工程避坑与补救铁律 |
|---|---|---|---|
| **坑 1：`PGMPART` 错配 `DEPART` / `EEESIZE`** | 启用 CSEc 后无法访问 `KEY_11..KEY_20`，或 FlexNVM EEPROM 擦写寿命骤降、甚至命令报 `ERC_MEMORY_FAILURE` | CSEc 依赖 `FTFC` 的 `Program Partition (PGMPART)` 命令将 FlexNVM 划作模拟 EEPROM 备份区并指定 `CSEc Key Size`（`0x01`=1～5 槽 / `0x02`=1～10 槽 / `0x03`=1～20 槽）与 `SFE=1`。若 `DEPART` 给 EEPROM 留的 FlexNVM 备份比太小（官方推荐备份比 ≥ 16:1），或忘了设置 `EEESIZE = 4 KB (0x02)`，后续**不能直接重新分区**（必须先全片擦除） | 在芯片首次初始化脚本中固化标准 `PGMPART` 参数组合（以 S32K144 64 KB FlexNVM 为例：`DEPART=0x04` 全 64 KB 归 EEPROM 备份、`EEESIZE=0x02` 4 KB FlexRAM、`CSEc Key Size=0x02/0x03`、`SFE=1`），并做回读断言 |
| **坑 2：`MASTER_ECU_KEY` 误置 `WRITE_PROT`** | 芯片永久无法更换任何受主密钥授权的槽位，且后续无法通过 `CMD_DBG_AUTH` 清空密钥区回收板卡 | 对 `MASTER_ECU_KEY`（槽 `0x01`）写入 `FID.WRITE_PROT = 1` 是**硬件不可逆操作**！它不仅锁死 `MASTER_ECU_KEY` 自身，更直接导致依赖主密钥解除保护的恢复流程永久失效 | **产线脚本强制拦截对 `0x01` 槽置位 `WRITE_PROT`**；仅在极少数明确不允许售后换钥/返工的一次性量产方案中，经架构师双签核准才考虑启用 |
| **坑 3：启用 `BOOT_MAC_KEY` + `DEBUG_PROT` 后 Mass-Erase 被拒** | 调试器执行常规 `Erase All Blocks / Mass Erase` 失败，板卡无法重新烧录或重置密钥区 | 一旦写入了非空密钥（尤其带 `WRITE_PROT` / `DEBUG_PROT` 或激活了 `BOOT_MAC_KEY`），为防止攻击者一键清空密钥并覆盖 Flash，`FTFC` 硬件会**拒绝普通 Mass Erase 擦除安全密钥区** | 必须先通过 **`CMD_DBG_CHAL`** 从芯片取 128-bit 随机挑战数，用产线保存的 **`MASTER_ECU_KEY` + 芯片 120-bit UID** 计算应答并下发 **`CMD_DBG_AUTH`**——认证通过后 CSEc 会自动擦除全部用户密钥并解除锁定，之后才可正常重分区/重烧录 |
| **坑 4：FlexRAM / FlexNVM 模拟 EEPROM 耐久耗尽** | 运行数月后 `CMD_LOAD_KEY` 或伴随的 EEPROM 写操作开始偶发失败，触发 Flash ECC 错 | S32K1xx 的 CSEc 密钥与单调计数器（`CID`）底层共享 FlexNVM 模拟 EEPROM 扇区；如果把高频变化的会话密钥或 SecOC 报文计数器频繁调用 `CMD_LOAD_KEY` 写入 Flash 槽，会迅速耗尽 FlexNVM 擦写耐久上限 | 长期密钥放 Flash 槽（生命周期内极少更新），**高频会话密钥放 `RAM_KEY`（`0x0E`）**；普通应用 EEPROM 写入尽量与 CSEc 错峰，并按 NXP AN11983 核算 FlexNVM 备份比与总写入字节寿命 |

> [!CAUTION]
> **S32K1xx 两条不可逆与总线阻塞红线**：① **绝不对 `MASTER_ECU_KEY`（`0x01` 槽）误置 `WRITE_PROT`**，否则一旦同时启用 `DEBUG_PROT` 或 `BOOT_MAC_KEY`，连 `CMD_DBG_AUTH` 回收解锁路径都会永久失效；② **CSEc 与 PFlash/FlexNVM 擦写共用唯一 `FTFC->FSTAT[CCIF]` 状态机**，写 NvM 期间所有 SecOC CMAC 请求会被阻塞数毫秒，必须调度错峰并预留发送时序裕量。

## 易错点与陷阱

1. **现象：掉电重启后 SecOC 报 `ERC_KEY_EMPTY` / Key 未初始化。** 原因：把会话密钥放在 `RAM_KEY`（`0x0E`），掉电即失，上电未重建。对策：长期 SecOC 密钥放 Flash 槽（`KEY_1..KEY_10`）；若用 `RAM_KEY`，上电握手阶段用 `CMD_GENERATE_RND` / 密钥派生流程重新装载。
2. **现象：BOOT_MAC 校验偶尔通过偶尔失败。** 原因：链接脚本里 Boot 区长度、未用区域填充值（`0xFF`）与 `CMD_BOOT_DEFINE` 的 `BOOT_SIZE` 对不上。对策：在链接脚本固定 Boot 区边界并对空隙强制 `FILL(0xFF)`，构建工具与产线共用同一份镜像描述符。
3. **现象：CSEc 命令偶发超时，总线高负载或写 NVM 时更明显。** 原因：CSEc 寄生在 `FTFC` 内，执行任何 PFlash/DFlash 擦写命令时 `CCIF=0`，会直接阻塞同在 `FTFC` 上的 CSEc CMAC 命令！对策：应用层的 Fee/NvM 写入与高优先级 SecOC CMAC 调度错峰，并将最坏 `FTFC` 擦写等待时间计入 SecOC 发送时序预算。
4. **现象：`CMD_LOAD_KEY` 换钥后部分 ECU 间歇性 SecOC 认证失败。** 原因：换钥窗口内新旧密钥切换不同步。对策：采用双槽过渡（如先注入 `KEY_6` 切流成功后再作废 `KEY_5`），并监控 `SecOC_VerifyStatusCallout` 失败计数确认全网收敛。

## 面试高频题

**Q1：S32K1xx 的 CSEc 和 S32K3xx 的 HSE_B 有什么本质区别？**

<details>
<summary>点击展开参考答案与解析</summary>

两者是完全不同的两代安全架构。S32K1xx（Cortex-M4F/M0+）的 CSEc 没有独立 CPU，是嵌入在 `FTFC` Flash 模块里的固定微码引擎，仅符合 SHE 1.1（AES-128 对称运算，无 SHA-2/RSA/ECC，不可升级固件，借用 FlexNVM 模拟 EEPROM 存 3/10/20 个密钥槽）；而 S32K3xx（Cortex-M7 主核）的 HSE_B 是独立硬件安全岛，内置专用 **Arm Cortex-M0+** 安全核、MU 邮箱通信、可升级固件及完整 AES/SHA-2/RSA/ECC PKI 加速器，可直接胜任 OTA 非对称验签与域控网关安全需求。

</details>

**Q2：S32K1xx CSEc 的 Sequential / Parallel / Strict 三种安全启动模式怎么选？**

<details>
<summary>点击展开参考答案与解析</summary>

Sequential 模式上电由 CSEc 先阻塞校验 `BOOT_SIZE` 再释放主核，安全与启动速度最均衡，适合只校验精简 Bootloader（32～64 KB）再由 BL 验 App 的量产架构；Parallel 模式上电立刻释放主核与 CSEc 并行，首帧最快但存在校验完成前主核先跑未经验证代码的窗口风险；Strict 模式是最严格的串行校验，适用于对启动期零窗口有强合规要求的节点。

</details>

**Q3：启用 CSEc `DEBUG_PROT` 和 `BOOT_MAC_KEY` 后板卡擦不掉了怎么办？**

<details>
<summary>点击展开参考答案与解析</summary>

这是 SHE 1.1 的防篡改保护机制，不能靠强行 Mass Erase 绕过。合法解锁流程是向 CSEc 发 `CMD_DBG_CHAL` 获取 128-bit 随机挑战，利用产线归档的 `MASTER_ECU_KEY` 与芯片 120-bit UID 计算认证应答并发送 `CMD_DBG_AUTH`；认证通过后 CSEc 自动清空所有密钥槽并恢复 Flash 擦写权限。前提是当初绝对没有给 `MASTER_ECU_KEY` 误置不可逆的 `WRITE_PROT`！

</details>

**Q4：为什么 S32K1xx 上写 NvM/EEPROM 时会导致 SecOC CMAC 延迟突然暴涨？**

<details>
<summary>点击展开参考答案与解析</summary>

因为 CSEc 直接复用 `FTFC` Flash 控制器状态机（共享 `FSTAT[CCIF]`）。当主核发起一次 FlexNVM/PFlash 擦写（耗时数毫秒）时，`CCIF` 持续为 0，在此期间所有下发给 CSEc 的 `CMD_GENERATE_MAC` 都会被迫排队阻塞。因此必须把 NvM 写操作避开关键控车窗口，或合理拆分写入时机并预留时序余量。

</details>

## 延伸

- [TC377-HSM](01-TC377-HSM.md)：双平台对照组的另一半，AURIX TC377 独立 Cortex-M3 HSM 与分阶段安全启动
- [SecOC/02-配置要点](../../2-L2进阶/SecOC/02-配置要点.md)：CSEc 服务的最大客户，密钥槽映射与失败处理
- [07 区 Csm-CryIf-Crypto](../../../07-AUTOSAR架构/3-L3高级/加密栈/01-Csm-CryIf-Crypto.md)：Crypto 驱动如何把作业翻成 CSEc 命令
- [07 区 SecOC 配置](../../../07-AUTOSAR架构/3-L3高级/加密栈/02-SecOC配置.md)：跨平台时"不动的那层"配置长什么样
- [从一个刹车失灵的故事说起——功能安全全景](../../00-入门导读/01-从一个刹车失灵的故事说起-功能安全全景.md)：Security 支柱为什么从这儿长出来
