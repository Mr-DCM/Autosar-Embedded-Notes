# 02-Fee模拟EEPROM

> 一句话定位：在"只能整扇区擦、写只能 1→0"的 Flash 上，用"追加写 + 页状态机 + 磨损均衡"造出一块看起来随写随改、掉电不丢、还活得够久的假 EEPROM。
> 等级：L2 ｜ 前置：[01-Fls驱动](01-Fls驱动.md)

> [!TIP]
> **30 秒建立核心直觉**：
> 芯片只给了“一擦就必须整块抹掉 `4～16 KB`、每个扇区擦写 `10 万次` 左右就会报废”的 Data Flash，可上层 `NvM` 却只想改 `8 字节` 车窗标定参数——**`Fee` 凭什么把笨重的 Flash 变成“随写随改、掉电不丢”的假 EEPROM？**
> **底层魔术只有三句话**：① **绝不原地修改**，每次更新都在扇区空白尾部**追加写新副本**，顺手把旧块头标废；② **读数据时倒着找**，同一块号每次写都住进新地址，重启扫一遍最新 `VALID` 头就拼出完整视图；③ **写满才搬家擦旧区（GC）**，把几十次小改攒成 `1` 次整扇区擦除，并优先把新数据搬给擦写次数最少的备用扇区（磨损均衡）。

---

## 一、先建硬件物理直觉：为什么不能直接在 Flash 上改一个字节？

如果把真正的硬件 **EEPROM** 比作“可以拿橡皮擦掉单个错别字、原位重写”的铅笔笔记本，那么车载 MCU 片内的 **Data Flash（DFlash）** 就是一块“只能用刻刀雕刻、想改一个字必须整页撕毁重抄”的石板。强行拿 Flash 原地改数据，立刻撞死在三条物理铁律上：

1. **擦写粒度鸿沟巨大**：只想修改 `8 字节` 故障计数，Flash 却要求以 **Sector（扇区，典型 `4～16 KB`）** 为最小单元整块擦除——为了改 1 句话把整座仓库搬空擦净再搬回，时间和寿命都吃不消。*(注：双平台擦除极性不同——S32K FTFC/C40 等 NOR Flash 擦除态为 `0xFF`、只能 `1→0` 编程；AURIX TC377 DFlash 物理擦除态为 `0x00`、按 `8 B` ECC 页单向编程，且不能对未编程空白页或半写页直接做普通指针解引用，须靠 `Fee_Init` 与 `Fls_BlankCheck` 识别以防 ECC Trap。)*
2. **扇区寿命有限**：片内 DFlash 典型擦写上限在 **10 万次**量级（具体以芯片手册为准）。假设每 `100 ms` 原地擦写一次，`100,000 × 0.1 s ≈ 2.7 小时`——车还没开出试验场，Flash 扇区就先磨穿报废了。
3. **半写掉电必毁数据**：如果原地“先擦除整扇区 → 再写入新数据”，一旦刚擦完还没写完就突然下电，**新数据没落地、旧数据已被抹光**，车规场景绝对不可接受。

为了用物理受限的 DFlash 模拟出随时可改写的 EEPROM，AUTOSAR **Fee（Flash EEPROM Emulation）** 设计了一套精巧的“**双扇区追加写 + 垃圾回收（GC）**”立体机制：

![AUTOSAR FEE 双扇区追加写与垃圾回收磨损均衡（3D 概念图）](../../_assets/png/Fls与Fee-02-Fee模拟EEPROM-3D-01.png)

顺着上图 3D 剖面的 4 个关键区域，一秒就能看懂硅片里发生了什么：

1. **只写空白尾部（② 有效块 + 状态管理头 & ③ 已废弃旧版本）**：每次修改某块数据时，Fee 不去擦旧地址，而是在当前活跃扇区（左区）的空白尾部按序**追加（Append）**写入绿色“新副本 + 有效状态头”，随后仅花极小代价把原地旧副本的块头标为废弃（灰色 `③`）。**哪怕新副本写到一半突然断电，原地老版本（或上一版有效块）依然完好无损**，彻底杜绝掉电擦毁全部参数！
2. **写满再搬家（① GC 垃圾回收 & ④ 备用扇区）**：当左扇区被新老副本塞满后触发 **GC（Garbage Collection）**——Fee 从头扫描左扇区，**只把每个 `BlockNumber` 最新的绿色有效块（`①`）搬迁进右边的备用扇区（`④`）**，废弃的灰色垃圾块全部留在原地不搬；搬迁完毕后，再把右区晋升为新的 `Active` 扇区，同时对左区执行一次整扇区 `Fls_Erase` 擦回 `Clean Standby` 备用。

---

## 二、撕开内部机制黑盒：虚拟页、块头映射、页状态机与寿命估算

理解了双扇区立体直觉，再看 Fee 内部在软件与 Flash 页边界上遵循的四个核心构件：

### 1. 动态块表：地址是“查”出来的，不是“写死”的

- **Fee Block**：上层 `NvM` 眼中“一个可独立读写的非易失数据单元”，由 `FeeBlockNumber`、块长度 `FeeBlockSize` 和属性（如 `FeeImmediateData`）描述。
- **虚拟页 / 逻辑扇区（Virtual Page / Cluster）**：Fee 将 `Fls` 提供的 DFlash 物理扇区组合成若干逻辑扇区（最简为 2 个互相轮转的 Bank，也可配多页组成 Cluster）。每区头部固定存有**页状态头**（页状态 + 擦写计数 `EraseCnt`）。
- **块头（Block Header）**：每次写入数据时，Fee 都在净数据前面附带一小段块管理头——包含**块号、长度、状态位（`VALID` / `INVALID`）**（部分实现还带有写完成提交标志，确保写一半断电不会误判为有效）。
- **核心认知**：**`FeeBlockNumber → Flash 物理地址` 的映射是动态漂移的**。每次更新同一块都搬去新空白位置，读取时只需按“从新到旧反向扫描”或查询 RAM 索引表，找到最新那个 `VALID` 副本。

### 2. 追加写与磨损均衡（GC）完整流程

![Fee 追加写与磨损均衡（垃圾回收）直觉](../../_assets/svg/Fls与Fee-02-Fee模拟EEPROM-01.svg)

对照流程图中的两条路径：

- **常态路径（Branch A：空间足够）**：检查活跃页剩余空间 ≥ `块头 + 对齐后数据长度` → 在尾部追加写新副本（置 `VALID`） → 回头把旧副本块头置为 `INVALID` → 上报 `MEMIF_JOB_OK`。
- **页满路径（Branch B：触发 GC 与磨损均衡）**：空间不足时触发 GC——① 从所有空闲备用区里挑选 **`min(EraseCnt)`（擦写次数最低）** 的健康页（**这就是磨损均衡的核心：谁擦得少就让谁干活**）；② 若目标页未擦净则调用 `Fls_Erase` 擦除并使擦写计数 `+1`；③ 仅把当前活跃页中所有依然 `VALID` 的最新副本搬迁到目标页；④ 把目标页标记为新 `ACTIVE`，旧页置为 `FULL/ERASE` 等待整扇区擦除回收。

### 3. 页状态机与半写掉电恢复机制

每个逻辑扇区/虚拟页在页头中维护清晰的状态机流转：**`EMPTY`（擦净待用）→ `ACTIVE`（当前追加写）→ `FULL`（写满待搬迁）→ `ERASE`（已搬空等待擦除）**。

![Fee 虚拟页映射、磨损均衡与双副本掉电恢复机制](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch10-2.svg)

> 图：以逻辑扇区 A/B 轮转及块号 7（序号 12/13）双副本 Header 直观展示虚拟页动态映射、磨损均衡与半写掉电恢复过程（来源：[《AutoSAR CP开发学习资料》第10章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-10-章-存储管理)）

掉电重启时，初始化阶段 `Fee_Init` 扫描所有页头即可自洽恢复：
- **新副本写到一半断电**：由于新副本还没有完成提交标志（`VALID` 尾标/状态位未落盘），扫描时直接被视作无效垃圾跳过，系统自动回退读取上一条完整的 `VALID` 副本；
- **新副本已完整落盘、还没来得及失效旧副本就断电**：两份副本都是 `VALID`，Fee 依据追加写顺序（或序号）选择**更新的那一份**，确保状态单调向前、绝不倒退。

### 4. 工程寿命估算公式（设计评审必算的一笔账）

Fee 把“单次小块改写”放大成“整扇区擦除”的收益，可以用下面这条公式精确量化：

```text
N_write_eff ≈ N_erase_cycle × ( V_sector_eff / ΣBlock_valid )
```

- `N_erase_cycle`：芯片手册标定的单个 DFlash 扇区最小擦写寿命（如 `100,000` 次）；
- `V_sector_eff`：用于 Fee 的全部扇区有效可用净容量（扣除页头与预留冗余后）；
- `ΣBlock_valid`：单次写入数据簇（含块头与页对齐填充）的总占用体积。

**举例算账**：假设使用 `8` 个 `4 KB` DFlash 扇区（总容量 `32 KB`），扣除页头和 **≥ 20% 冗余预留**后，有效周转空间约 `24 KB`；若平均每次写入 `128 B`（含块头），则每擦除一轮约可吸收 `24 KB / 128 B = 192` 次块更新；乘以 `100,000` 次物理擦写寿命，全寿命总写入次数可达 **约 `1,920 万次`**。但如果反过来**每天每 `10 ms` 写一次**，一年就需要写 `3.15 × 10^9` 次——不出三天照样把全盘彻底磨穿！

> [!CAUTION]
> **两条不可逾越的生命周期与实时性红线**：
> 1. **严禁在 `10 ms` 周期任务里高频无条件调用 `NvM_WriteBlock()`**：高频运行时数据（如里程累计、实时故障计数）应留在 RAM 镜像里，仅在 **下电阶段（Shutdown）** 配合 `NvM_WriteAll()` 统一落盘；只有碰撞记录等极端安全关键小块才允许配置 `FeeImmediateData` 立即落盘。
> 2. **警惕 GC 搬迁引起的百毫秒级阻塞窗口**：一次全扇区 GC 需要遍历并搬移所有有效块再擦除旧区，总耗时可能高达 **数十至上百毫秒**。绝对不能在下电快关断窗口（Power-Down Window）剩余时间不足的情况下毫无余量地触发全区搬迁，且 `NvM` 与 `EcuM` 下电超时预算必须按“**最坏 GC 搬迁 + 写入**”来估算。

---

## 三、双平台对照（TC377 vs S32K）与配置要点

AUTOSAR 把 `Fee` 定义在 ECU 抽象层（上接 `MemIf/NvM`），但落到英飞凌 `TC377` 与 NXP `S32K` 上时，底层“软件模拟 vs 硬件自带状态机”的形态截然不同：

| 对照维度 | TC377（AURIX TC3xx 软件 Fee） | S32K1xx（硬件 EEE：FlexRAM + FlexNVM） | S32K（传统 D-Flash 软件 Fee） |
| --- | --- | --- | --- |
| **实现本质** | AUTOSAR `Fee` 跑在 DFlash 上，纯软件栈管理 | **FTFC 硬件状态机**在 `FlexRAM` + `FlexNVM` 备份区自动管磨损与掉电 | 与 TC377 同理：AUTOSAR `Fee` 跑在普通 Flash 分区 |
| **Flash 擦除极性** | 物理擦除态 **`0x00`**，按 `8 B` 页带 ECC 单向写入 | FTFC 擦除态 **`0xFF`**，按 `8 B` Phrase `1→0` 编程（对上呈现为 `4 KB FlexRAM` 可字节改写） | NOR Flash 擦除态 **`0xFF`**，只能 `1→0` 编程 |
| **空白区读安全** | 读未初始化/全 `0x00` 空白页易触发 **ECC Trap**，须靠 `Fee_Init` / `Fls_BlankCheck` | 硬件状态机托管 record，CPU 可直接读写 `FlexRAM` | 空白页读出 `0xFF`（C40/FTFC 需防 ECC 未初始化半字读异常） |
| **磨损均衡与掉电** | 软件块头（`VALID/INVALID`）+ 页状态机（`EMPTY/ACTIVE/FULL/ERASE`） | FTFC 硬件 `record` 机制自动管磨损均衡与掉电恢复 | 同 TC377 软件 Fee |
| **典型扇区粒度** | DFlash 扇区 `4 KB`，页写入粒度 `8 B` | 备份区按 `record` 计寿命（手册单独列出 `EEPROM endurance`） | S32K14x FlexNVM `2 KB`（K148 `4 KB`）；S32K3 C40 `8 KB` |
| **NvM 向上接口** | 标准 `Fee` 接口对接 `MemIf` → `NvM` | 同左（常封装成 `Fee`/`Eep` 形态供 `NvM` 调用） | 同左 |

下面列出 EB tresos / DaVinci 中配 `Fee` 时最容易踩坑的核心参数：

| 配置项 | 所属概念 | 工程含义与配置准则 | 高频翻车后果 |
| --- | --- | --- | --- |
| **`FeeVirtualPageSize`** | 虚拟页对齐单位 | 块写入在扇区内的最小地址步进（常设为底层物理页 `8 B` 或其整数倍） | 配错导致块头与数据未按 Flash 页/Phrase 对齐，`Fls_Write` 直接报参数或 ECC 错误 |
| **`FeeBlockNumber` / `FeeBlockSize`** | 块描述表 | 必须与上层 `NvMNvBlockLength` 逐块对齐（**含 NvM CRC 与静态块 ID**） | 长度差 2 字节导致读写错位、校验失败或报错 `FEE_E_INCONSISTENT` |
| **`FeeImmediateData`** | 立即写属性 | 允许抢占普通队列并依靠预留缓冲尽快落盘，仅给碰撞/安全关键小块开启 | 滥用导致普通写频繁被打断，甚至挤占预留擦除空间 |
| **扇区空间余量（冗余度）** | 容量规划 | 全部 `VALID` 块总长应 **≤ 单有效扇区容量的 80%**（始终预留 **≥ 20% 扇区冗余**） | 空间卡死导致每写几块就触发一次 GC，陷入反复搬迁死循环（GC Thrashing） |
| **`FeeMainFunction` 周期** | 调度配置 | 需进周期任务表推进异步搬迁，建议调度节拍 `Fls ≤ Fee ≤ NvM` | 忘了进调度表，作业永远卡在 `MEMIF_BUSY` / `MEMIF_JOB_PENDING` |
| **`FeeDeviceIndex`** | 路由索引 | 多存储设备时供 `MemIf` 区分路由到 `Fee` 还是外挂 `Ea` | 配错导致 `NvM` 请求路由到不存在的设备或另一块 Flash |

> [!WARNING]
> **块长对齐与空间预留铁律**：
> 1. 配置 `FeeBlockSize` 时，千万不能只填应用结构体的 `sizeof`！若 `NvM` 侧对该块勾选了 CRC（如 `CRC16` 占 `2 B`、`CRC32` 占 `4 B`）或静态块 ID（`Static Block ID`），NvM 下传给 `Fee` 的实际数据长度是 **净数据 + 管理开销**，必须与 `NvMNvBlockLength` 逐字节对应。
> 2. 计算单扇区能容纳多少数据块时，必须把 **每块的块头开销 + 按 `FeeVirtualPageSize` 向上取整的对齐填充** 全算进去，并确保总有效数据占用不超过单扇区可用空间的 `80%`（留足 `>= 20%` 冗余给 GC 腾挪）。

---

## 四、四步渐进式实战代码（从违背物理规矩到 AUTOSAR 合规驱动）

按“**① 违背物理铁律的反面教材 → ② 误把异步当同步 → ③ Fee 核心追加写与异步 GC 模型 → ④ AUTOSAR 集成级非阻塞调用与对齐防线**”四步演进：

```c
#include "Std_Types.h"
#include "MemIf_Types.h"
#include "Fls.h"
#include "Fee.h"

/* ============================================================================
 * 第 1 步（反面教材）：直接拿 Fls_Write 原地覆写，或先标废旧块再写新块
 * ============================================================================ */
void BadStorage_UpdateDirect(const uint8 *pNewData, Fls_LengthType len)
{
    /* 致命错 1：未先整扇区擦除就往固定地址原地重写，Flash 无法把 0 写回 1，ECC 必炸 */
    (void)Fls_Write(0xAF000000UL, pNewData, len);
}

void BadStorage_InvalidateFirst(uint32 oldHdrAddr, uint32 newCopyAddr,
                                const uint8 *pNewData, uint16 len)
{
    /* 致命错 2：先标记旧副本 INVALID，再写新副本！
       若两步之间突然掉电，新旧两份数据同时失效，重启直接读出全空白/丢参数！ */
    static const uint8 invalidMarker[8] = {0x00u, 0x00u, 0x00u, 0x00u, 0x00u, 0x00u, 0x00u, 0x00u};
    (void)Fls_Write(oldHdrAddr, invalidMarker, 8u);
    (void)Fls_Write(newCopyAddr, pNewData, len);
}

/* ============================================================================
 * 第 2 步（常见误区）：用对了 Fee_Write 接口，但误以为返回 E_OK 就是写完了
 * ============================================================================ */
void NaiveCaller_SaveAndPowerOff(const uint8 *pCalData)
{
    if (E_OK == Fee_Write(FeeConf_FeeBlockConfiguration_CalData, pCalData))
    {
        /* 陷阱：SWS_Fee 的 E_OK 仅代表“工单已被受理”（状态变为 MEMIF_BUSY），
           此时数据大概率还在 RAM 指针里等待 Fee_MainFunction 推进！立刻下电必丢数据！ */
        Mcu_PerformReset(); /* 灾难：写到一半强行复位或断电 */
    }
}

/* ============================================================================
 * 第 3 步（Fee 内部核心机理简化示意）：先写新副本 VALID → 再标废旧头 → 满页触发异步 GC
 * ============================================================================ */
Std_ReturnType FeeInternal_AppendWriteModel(uint16 blockNum, const uint8 *pDataBuf)
{
    uint16 alignedSize = Fee_AlignToVirtualPage(Fee_GetBlockSize(blockNum));

    /* 1) 检查当前 ACTIVE 扇区剩余空白尾部是否容得下“块头 + 对齐数据” */
    if (Fee_ActiveSectorFreeBytes() < (FEE_BLOCK_HDR_SIZE + alignedSize))
    {
        /* 扇区已满：登记异步垃圾回收任务，由 Fee_MainFunction 挑选 min(EraseCnt) 页搬迁 */
        Fee_RequestGarbageCollection();
        return E_OK; /* 仍受理本次写工单，等 GC 搬空旧页后接续写入 */
    }

    /* 2) 先落盘新副本（块头带 BlockNum|VALID + 数据）：即使写到一半掉电，旧副本依然健康 */
    if (E_OK != Fls_Write(Fee_ActiveTailAddr(), Fee_PackHeaderAndPayload(blockNum, pDataBuf),
                          (Fls_LengthType)(FEE_BLOCK_HDR_SIZE + alignedSize)))
    {
        return E_NOT_OK;
    }

    /* 3) 仅在新副本提交成功后，才花极小代价将老副本块头标为 INVALID（无需擦整区） */
    if (Fee_HasOldValidCopy(blockNum))
    {
        (void)Fls_Write(Fee_OldCopyHdrAddr(blockNum), Fee_GetInvalidHdrBytes(), FEE_HDR_FLAG_SIZE);
    }

    return E_OK;
}

/* ============================================================================
 * 第 4 步（AUTOSAR 合规级调用范式）：静态对齐缓冲 + 非阻塞状态机推进 + 完成判定
 * ============================================================================ */
#define APP_CAL_PAYLOAD_SIZE   (64u)
#define APP_NVM_CRC16_SIZE     (2u)
#define FEE_VIRTUAL_PAGE_SIZE  (8u)
#define APP_FEE_BLOCK_SIZE     (APP_CAL_PAYLOAD_SIZE + APP_NVM_CRC16_SIZE) /* 假设为 66 B */

/* 编译期兜底：确保存储区对齐及缓冲尺寸满足设计约束 */
typedef struct {
    uint8 payload[APP_CAL_PAYLOAD_SIZE];
    uint8 crc16[APP_NVM_CRC16_SIZE];
} AppCalStorage_t;

_Static_assert(sizeof(AppCalStorage_t) == APP_FEE_BLOCK_SIZE,
               "Fee block size mismatch with NvM layout!");

/* 异步传输期间，缓冲必须在静态区长期存活，严禁使用函数栈局部变量 */
static AppCalStorage_t s_FeeWriteBuf;

typedef enum {
    FEE_APP_IDLE = 0u,
    FEE_APP_WRITING,
    FEE_APP_DONE,
    FEE_APP_ERROR
} FeeApp_StateType;

static FeeApp_StateType s_FeeAppState = FEE_APP_IDLE;

Std_ReturnType AppFee_StartSaveCal(const AppCalStorage_t *pSrc)
{
    Std_ReturnType retVal = E_NOT_OK;

    if ((NULL_PTR != pSrc) && (MEMIF_IDLE == Fee_GetStatus()))
    {
        uint16 idx;
        for (idx = 0u; idx < (uint16)sizeof(AppCalStorage_t); idx++)
        {
            ((uint8 *)&s_FeeWriteBuf)[idx] = ((const uint8 *)pSrc)[idx];
        }

        if (E_OK == Fee_Write(FeeConf_FeeBlockConfiguration_CalData, (const uint8 *)&s_FeeWriteBuf))
        {
            s_FeeAppState = FEE_APP_WRITING;
            retVal = E_OK;
        }
    }
    return retVal;
}

void AppFee_Cyclic10ms(void)
{
    MemIf_JobResultType jobRes;

    /* 周期推进底层状态机（若由 BSW SchM 统一调度，此处无需重复调用 Fee_MainFunction） */
    if (FEE_APP_WRITING == s_FeeAppState)
    {
        jobRes = Fee_GetJobResult();
        if (MEMIF_JOB_OK == jobRes)
        {
            s_FeeAppState = FEE_APP_DONE;   /* 此时（且仅此时）新副本才真正在 Flash 落盘 */
        }
        else if (MEMIF_JOB_PENDING != jobRes)
        {
            s_FeeAppState = FEE_APP_ERROR;  /* 捕获 FAILED / CANCELED / INCONSISTENT */
        }
        else
        {
            /* MEMIF_JOB_PENDING：继续等待下一拍周期推进或 GC 完成 */
        }
    }
}
```

> [!TIP]
> **线上排障快速定位口诀（读出全 `0xFF` / 旧值或报错 `FEE_E_INCONSISTENT`）**：
> 1. **先查冷启动时序**：上电是否还没等 `Fee_Init()` + 后台扫描完成（`Fee_GetStatus() == MEMIF_IDLE`），上层就急着发起 `NvM_ReadAll()`？特别是 **TC377 DF0 空白区**，未经 `Fee_Init` 识别直接读极易触发 ECC Trap。
> 2. **再查单页对齐与冗余**：核对 `FeeBlockSize` 是否遗漏了 NvM CRC 字节，以及 `FeeVirtualPageSize` 向上对齐后的总容量是否挤爆了 **80% 扇区红线**（不留 `>= 20%` 冗余就会导致 GC 搬迁死循环或一致性校验失败）。
> 3. **最后查下电掉电窗口**：抓取供电下降沿与 `Fls` 擦写引脚/测试口波形，确认硬件断电维持时间大于“单次写 + 最坏 GC 搬迁”的总窗口，避免写入被腰斩截断。

---

## 五、易错点与陷阱速查表

| 常见陷阱 | 真实触发现象与工程后果 | 正确避坑做法 |
| --- | --- | --- |
| **1. NvM 与 Fee 块表长度差几个字节** | 读写全乱或报 `MEMIF_BLOCK_INCONSISTENT` 校验失败 | 以 NvM 描述表为单一事实源，把 CRC（2/4 B）和静态块 ID 一并计入 `FeeBlockSize` |
| **2. 在 10 ms 任务里频繁写 NvM** | 实车跑半年到一年后 DFlash 报坏块、掉参数 | 运行期只在 RAM 改镜像，统一留到 `Shutdown` 走 `NvM_WriteAll()`；按寿命公式留 10 倍裕量 |
| **3. “先失效旧块、再写新块”** | 掉电重启后该参数既无新值又丢旧值，退回默认值 | 死守“**先写新副本并完整提交，再将旧块头标废**”原子顺序 |
| **4. 扇区装得太满（未留 ≥ 20% 冗余）** | 几乎每次写入都触发 GC 搬家，总线阻塞且扇区寿命暴跌 | 设计期控制有效块总和 ≤ 单可用扇区 `80%`，算入块头与 `FeeVirtualPageSize` 对齐填充 |
| **5. 按单块写入时间估算下电超时** | 碰巧在页满触发 GC 时下电，NvM 作业周期性超时被强断电 | 按最坏情况（**整页 GC 搬迁 + 扇区擦除 + 写新块**）预算 `EcuM` 下电等待时间，或开启异步拆分 GC |
| **6. S32K 混用硬件 EEE 与软件 Fee** | EEE 里读不到软件 Fee 写的块，看起来“数据莫名丢失” | 立项阶段锁定 FlexNVM 分区方案，同一套数据绝不跨两套存储视图读写 |

---

## 六、面试高频题（先独立思考，再点开核对解析）

**Q1：Flash 不能原地改写单字节，AUTOSAR Fee 是怎么让上层感觉“随写随改”的？**

<details>
<summary>点击展开参考答案与解析</summary>

依靠 **“追加写（Append） + 块头状态标废 + 页满垃圾回收（GC）”** 三步机制：
1. 每次修改块数据时不擦除原位置，而是在活跃扇区的空白尾部追加写入新副本，随后仅修改老副本块头为 `INVALID`；
2. 块号到物理地址是动态映射的，读取时从后往前扫描（或查重启建立的 RAM 索引表），只取最新那个 `VALID` 副本；
3. 当活跃扇区写满时触发 GC，把还有效的最新副本搬迁到空闲备用扇区，再将装满废弃垃圾的旧扇区整块擦除回收。

</details>

**Q2：为什么 Fee 必须做磨损均衡？它是怎么挑出下一个备用扇区的？**

<details>
<summary>点击展开参考答案与解析</summary>

- **原因**：Flash 的物理寿命以**单个物理扇区的擦写次数**为上限（如 10 万次）。如果反复只用一两个扇区承接高频热点块的写入与擦除，它们会率先磨穿报废，而其他扇区几乎全新，导致整块芯片提前失效。
- **做法**：Fee 在每个逻辑扇区/虚拟页的页头里记录该区的**擦写计数（`EraseCnt`）**。每次页面写满触发 GC 换页时，算法优先选择 **`EraseCnt` 最低**的健康备用扇区接班成为新 `ACTIVE` 区，长期下来将整片 DFlash 的物理擦写磨损均匀摊平到所有扇区上。

</details>

**Q3：写到一半突然整车断电，Fee 靠什么保证掉电一致性（不丢旧也不读出半成品）？**

<details>
<summary>点击展开参考答案与解析</summary>

靠 **“页状态机 + 块头提交标志 + 先写新后失效旧”** 三重防线：
1. **数据写顺序铁律**：永远先把新副本（含块头与净数据）完整写进空白尾部，最后才去修改旧块头为 `INVALID`；
2. **半写识别**：若新副本写到一半断电，其尾部提交标志或校验尚未写入，重启后 `Fee_Init` 扫描扇区时会直接把它判定为无效垃圾跳过，继续使用未曾破坏的旧 `VALID` 副本；
3. **跨页状态机**：页头状态（`EMPTY → ACTIVE → FULL → ERASE`）保证即使在 GC 搬迁或擦除旧页途中掉电，备用区或源区里也总有一份完整的有效视图可恢复。

</details>

**Q4：为什么设计规范要求 Fee 扇区至少预留 ≥ 20% 冗余空间，且严禁在 10 ms 任务里调 `NvM_WriteBlock()`？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **预留 ≥ 20% 冗余的原因**：如果所有有效块的总占用（含块头和 `FeeVirtualPageSize` 对齐开销）逼近单扇区容量的 100%，每次 GC 搬完有效块后新扇区就已经快满了，下一次哪怕只写 1 个小块又立刻触发全区 GC——这就是严重的 **GC 反复搬迁死循环（Thrashing）**，不仅拖死 CPU 和通信，还会成百倍加速扇区磨穿；
2. **严禁 10 ms 高频调用 `NvM_WriteBlock()`**：根据寿命估算公式 `N_write_eff ≈ N_erase_cycle × (V_sector_eff / ΣBlock_valid)`，虽然追加写能把单次擦除寿命放大几十上百倍，但 `10 ms` 周期（100 Hz）意味着每天写入近千万次，几天之内就会突破 DFlash 物理擦写上限导致永久性坏块。运行期数据应放 RAM 镜像，下电再经 `NvM_WriteAll()` 落盘。

</details>

**Q5：S32K1xx 的硬件 EEE 和软件 Fee 在工程上怎么选？对上层 NvM 有区别吗？**

<details>
<summary>点击展开参考答案与解析</summary>

- **对上层 NvM 接口一致**：两者向上都能通过标准 `Fee`/`Eep` → `MemIf` 对接 `NvM`，应用层感知不到差异；
- **工程选型权衡**：
  - **硬件 EEE（FlexRAM + FlexNVM）**：类似“拎包入住”，由芯片 FTFC 硬件状态机全权管理 record 磨损均衡与掉电恢复，CPU 可直接按字节访问 `FlexRAM`，开发省心，但容量受限于 FlexRAM 大小（如 `4 KB`）且需芯片前期执行一次 `Program Partition` 不可逆分区；
  - **软件 Fee（传统 D-Flash 分区）**：类似“自己搭帐篷”，容量可以灵活扩展到整片 DFlash（数十到数百 KB），但擦写策略、GC 耗时预算、ECC 空白检测与磨损均衡全部依赖软件栈和工程师精确配置。

</details>

---

## 七、延伸

- [01-Fls驱动](01-Fls驱动.md)：本篇追加写所依赖的"先擦后写、双平台擦除极性"物理底座；
- [03-与NvM链路](03-与NvM链路.md)：Fee 的作业如何被 NvM 的三种写策略调度；
- [EEE模拟EEPROM](../../../02-芯片与体系结构/1-L1基础/S32K平台/存储器与Flash/02-EEE模拟EEPROM.md)：S32K 硬件 EEE 的 record 与备份区机制；
- [DMU与扇区](../../../02-芯片与体系结构/2-L2进阶/TC377平台/存储器映射/03-DMU与扇区.md)：TC377 D-Flash 扇区组织与擦写命令细节；
- [状态机](../../../01-编程语言/2-L2进阶/数据结构与算法-C实现/04-状态机.md)：页状态机背后通用的状态机设计方法。
