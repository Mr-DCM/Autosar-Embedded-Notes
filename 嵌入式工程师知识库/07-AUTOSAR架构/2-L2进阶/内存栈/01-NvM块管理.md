# 01-NvM块管理

> 一句话定位：NVRAM 管理器的"户口系统"——应用要存的一切数据（配置/标定/诊断快照）都被登记成一个个 NvM 块，块的类型、CRC、优先级、RAM 镜像方式决定了它在掉电、坏块、掉电窗口下能不能活下来。
> 等级：L2 ｜ 前置：[07 区导读](../../00-入门导读/01-AUTOSAR第一课-一座城的分区图.md)

> [!TIP]
> **30 秒建立核心直觉**：
> 芯片里的 SRAM 读写只需几个时钟周期（纳秒级），而 Data Flash（DFlash）按页编程、按扇区擦除动辄耗时**几毫秒到几十毫秒**——如果应用调 `NvM_WriteBlock()` 时硬等 Flash 写完再返回，10 ms 任务周期早就超时、看门狗都要咬人了！
> 因此 **AUTOSAR NvM 把持久化拆成"RAM 工作副本 + NV 持久副本"两张皮**：`NvM_WriteBlock()` 返回 `E_OK` **只代表存单进了排队队列，绝不代表已经落盘**！真正的数据搬运由 `NvM_MainFunction()` 在后台按优先级一拍一拍推进给 `MemIf → Fee → Fls`——块能不能扛住突然断电与并发改写，全看你给它上的**"户口属性"（Native/Redundant/Dataset + CRC + 显隐同步）**。

---

## 一、先建硬件与队列直觉：为什么 NvM 全程必须异步？

先通过一条写作业的完整生命周期时序图，把"递交"和"落盘"之间的巨大时间差看清：

![一次 NvM 作业的生命周期（以写为例）](../../_assets/svg/内存栈-01-NvM块管理-01.svg)

从物理介质到软件模型，必须建立三个底层直觉：
1. **DFlash 与 EEPROM 的物理约束**：车规 MCU（如 TC377 / S32K）片内通常没有真字节级 EEPROM，而是由 **`Fee`（Flash EEPROM Emulation）+ `Fls` 在 DFlash 上做磨损均衡与扇区轮换模拟**。单次擦除扇区甚至触发 GC（垃圾回收）搬迁时耗时巨大，必须由周期性 `NvM_MainFunction` → `Fee_MainFunction` → `Fls_MainFunction` 状态机分步推进，决不可阻塞调用者。
2. **RAM 是工作区，NV 是仓库**：应用高频读写的是内存里的结构体（RAM 镜像），持久化只是把某个时间点的快照搬进 NV 介质。**只要作业还处于 `NVM_REQ_PENDING`，底层驱动就仍在读取这块内存算 CRC 并往 Flash 搬字节！**
3. **优先级队列与拥塞保护**：`NvM` 内部按 **`NvMBlockPriority`**（`0` 最高～`255` 最低）调度排队作业。下电前必须抢在电容掉光前写完的关键小块要配高优先级；而几百字节的历史里程/日志大块要压低优先级，防止堵死救命通道。

---

## 二、核心户口设计：块类型、RAM 同步与批量通道

### 1. 应用数据如何上户口？（选型速查）

| 数据类别 | 典型工程内容 | 读写与磨损特征 | 建议块策略 |
|---|---|---|---|
| **配置数据** | 车型编码、用户记忆（座椅/后视镜/收音机） | 上电读、极少写 | `Native` 或 `Redundant` + CRC |
| **标定 / 身份数据** | VIN 码、EOL 下线标定参数、安全密钥关联参数 | 产线写入一次、**绝不允许错** | **`Redundant` + CRC**（双份兜底） |
| **诊断运行数据** | DTC 快照（Freeze Frame）、扩展计数 | 故障发生时写、可容忍偶发失败 | `Native + CRC`（或按故障槽 `Dataset`） |
| **高频事件 / 里程** | 磨损计数、里程表、运行小时数 | 高频擦写、磨损极其敏感 | **`Dataset` 多份轮换写**或拆分为细粒度小块 |

### 2. 三种块类型对比（容错与寿命的权衡）

| 块类型 | 物理份数 | 读时择优策略 | 典型工程用途 |
|---|---|---|---|
| **`NVM_BLOCK_NATIVE`** | **1 份** | 无备份（若开启 CRC 校验失败直接报 `NVM_REQ_INTEGRITY_FAILED`，由应用或 ROM 默认值兜底） | 可重新计算、或丢一版影响可控的数据 |
| **`NVM_BLOCK_REDUNDANT`** | **2 份**（主 + 备） | **自动择优**：主块 CRC 坏了自动回退读备份块，再写回修复 | VIN、关键标定、不能容忍单点损坏的核心状态 |
| **`NVM_BLOCK_DATASET`** | **N 份**（`NvMNvBlockNum`） | 不自动择优；由应用先调 **`NvM_SetDataIndex(BlockId, idx)`** 显式选定读/写第几份 | 多车型多套参数切换、循环日志槽位、轮换写降单块磨损 |

### 3. 显式同步（Explicit Sync）vs 隐式同步（Implicit Sync）

> [!IMPORTANT]
> **必须彻底纠正的一个高频误解（触发与同步解耦原则）**：
> 很多资料误以为"显式同步需要手动调 API 触发、隐式同步会自动周期写 Flash"——**大错特错！**
> `NvM` **永远不会**后台自动轮询 RAM 发现变化就去写 Flash（否则 DFlash 几天就擦报废了）。**无论是显式同步还是隐式同步，触发落盘的方式完全相同**：要么单块调用 `NvM_WriteBlock()`，要么调 `NvM_SetRamBlockStatus(BlockId, TRUE)` 标脏后等下电 `NvM_WriteAll()` 批量写！二者的真正区别在于**应用 RAM 与 NvM 之间如何交换数据**：

| 对比维度 | 显式同步（Explicit Sync, `NvMBlockUseSyncMechanism = TRUE`） | 隐式同步（Implicit Sync, `NvMBlockUseSyncMechanism = FALSE`） |
|---|---|---|
| **谁触发落盘** | `NvM_WriteBlock()` 或 `NvM_SetRamBlockStatus(TRUE)` + `NvM_WriteAll()` | **完全相同**：`NvM_WriteBlock()` 或 `NvM_SetRamBlockStatus(TRUE)` + `NvM_WriteAll()` |
| **数据交换机制** | 应用独占自己的工作 RAM；在 NvM 实际处理作业时回调 **`NvMWriteRamBlockToNvCallback`** / **`NvMReadRamBlockFromNvCallback`**，将数据安全拷入/拷出 **`NvM Mirror`** | 应用与 NvM **直接共享同一块静态 Permanent RAM Block**（无额外拷贝回调，也可在 `WriteBlock` 时传临时源指针） |
| **并发安全与代价** | 需多占用一份 `NvM Mirror` 缓冲并实现拷贝回调，但可在回调内加临界区锁，**彻底杜绝数据撕裂** | 省下 Mirror RAM 与拷贝代码，但作业处于 `PENDING` 期间若应用任务并发改写 RAM，会造成**CRC 与数据半新半旧撕裂** |
| **典型适用场景** | 运行期高频更新且随时可能触发落盘的多字段结构体 / 安全关键块 | 仅在初始化或下电静默窗口写入、或严格单写者控制的简单块 |

### 4. `ReadAll` / `WriteAll` 批量通道与 `BlockId` 编号体系

- **系统批量通道**：上电 `Startup II` 阶段由 `EcuM` 发起 `NvM_ReadAll()`（把勾选 `NvMSelectBlockForReadAll` 的块批量载入 RAM 镜像）；下电阶段由 `BswM`/`EcuM` 发起 `NvM_WriteAll()`（把勾选 `NvMSelectBlockForWriteAll` 且通过 `NvM_SetRamBlockStatus(TRUE)` 标脏或配置了强制写的块批量落盘），详见 [EcuM 上下电时序](../系统服务栈/EcuM/02-上下电时序.md)。开启 `NvMCalcRamBlockCrc` 时，`WriteAll` 还能比对 RAM CRC 跳过未变更块以大幅缩短下电窗口。
- **`BlockId` 两个世界边界**：

> [!WARNING]
> **严禁手写 `BlockId` 或将其与 `MemIf/Fee` 的 `BlockNumber` 混为一谈！**
> 1. **NvM 保留块号**：`Block 0` 专门保留用于查询 `ReadAll`/`WriteAll` 多块批量请求的全局状态；`Block 1` 固定保留给 `NvMConfigurationId`（检测软件升级后 NV 结构布局是否变更）；用户业务块通常从 **`Block 2`** 开始编号。
> 2. **跨层编号映射差异**：一个 `Dataset` 或 `Redundant` 类型的 NvM Block 在 `Fee` 底层会占用多个连续的物理设备块编号（`DeviceBlockNumber`）。两者映射关系必须完全由配置工具从 ARXML 自动生成，手写数组映射是灾难根源。

---

## 三、配置层关键参数速查表

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| `NvMBlockUseCrc` / `NvMCalcRamBlockCrc` | NV 介质是否附带 CRC / 是否同时维护 RAM CRC | 关键数据 `true` | 开 `CalcRamBlockCrc` 后若直接改 RAM 却不调 `SetRamBlockStatus(TRUE)`，校验与跳过判断会错乱 |
| `NvMMaxNumOfWriteRetries` | 写失败后自动重试次数 | `2～3` | 配 `0`→偶发电压扰动即失败；配过大→下电卡死超时 |
| `NvMBlockPriority` | 作业调度优先级（`0` 最高～`255` 最低） | 关键块配小值，日志块配大值 | 全部默认 `0`→队列退化成 FIFO，下电大块把关键小块堵死 |
| `NvMSelectBlockForReadAll` / `WriteAll` | 是否纳入上电/下电系统批量通道 | 常用常驻块 `true` | 漏勾 `WriteAll`→运行期只标了脏却断电即丢 |
| `NvMNvBlockNum` / `NvM_SetDataIndex` | `Dataset` 份数配置与运行期索引 API | `1～255`（按需） | 索引未初始化或越界→首上电读到错误数据集或全 `0xFF` |
| `NvMBlockUseSyncMechanism` | 显隐同步切换（`TRUE`=显式 Mirror+回调，`FALSE`=隐式共享） | 并发修改块 `TRUE`，静默块 `FALSE` | 误以为 `TRUE`/`FALSE` 决定是否后台自动定期写 Flash |
| `NvMRamBlockDataAddress` / `NvMMirror` | 隐式永久 RAM 地址 / 显式 Mirror 缓冲与回调 | 必须指向静态全局区 | 隐式模式下指向栈变量或临时复用数组→异步写入时机踩空崩溃 |
| `NvMMainFunctionPeriod` | NvM 状态机推进周期 | `5～10 ms` | 配得过长→拖慢上电 `ReadAll` 导致首帧 CAN 超时 |

---

## 四、四步渐进式实战代码（从悬空指针到显隐同步合规写法）

对照下面四步代码，彻底把"异步入队 + 镜像安全 + 防撕裂 + 批量等待"写进肌肉记忆：

```c
#include "NvM.h"
#include "SchM_App.h"

/* ============================================================================
 * 第 1 步（反面教材）：栈临时缓冲传参 + 以为 E_OK 就是写进 Flash 了
 * ============================================================================ */
void App_BadSaveVoltage(uint16 battMv)
{
    uint8 localStackBuf[4];   /* 致命错 1：栈变量！函数一返回内存立刻被后续调用冲毁 */
    localStackBuf[0] = (uint8)(battMv >> 8);
    localStackBuf[1] = (uint8)(battMv & 0xFFu);

    if (NvM_WriteBlock(NvMConf_NvMBlockDescriptor_BattLog, localStackBuf) == E_OK) {
        /* 致命错 2：此时作业仅仅进了队列！NvM_MainFunction 还没开始搬运；
         * 如果立刻切断 KL30 或函数返回后栈被覆写，Flash 里写进去全是乱码甚至直接丢数据！ */
        Power_CutOffNow();
    }
}

/* ============================================================================
 * 第 2 步（隐式同步合规写法）：静态 Permanent RAM + 标脏 + 状态机等落盘
 * 适用：仅在静默期写、或确保 PENDING 期间不被并发改写的简单配置块
 * ============================================================================ */
typedef struct {
    uint32 odoKm;
    uint16 seatPos;
    uint8  themeId;
    uint8  reserved;
} App_UserCfg_t;

/* 必须放静态全局区，且在 DaVinci/tresos 配进 NvMRamBlockDataAddress */
App_UserCfg_t App_UserCfgRam;

Std_ReturnType App_RequestSaveUserCfg_Implicit(uint8 newTheme)
{
    NvM_RequestResultType jobStatus = NVM_REQ_OK;

    /* 2.1 先查当前块是否仍在异步搬运，防止在 PENDING 期间冲撞共享 RAM */
    (void)NvM_GetErrorStatus(NvMConf_NvMBlockDescriptor_UserCfg, &jobStatus);
    if (jobStatus == NVM_REQ_PENDING) {
        return E_NOT_OK;  /* 上一笔还没写完，稍后重试，绝不并发写同一块 Permanent RAM */
    }

    /* 2.2 更新永久 RAM 并调用 NvM_SetRamBlockStatus(TRUE) 标脏（供 WriteAll 识别），
     *     若需立即落盘则补充调用 NvM_WriteBlock(..., NULL_PTR) */
    App_UserCfgRam.themeId = newTheme;
    (void)NvM_SetRamBlockStatus(NvMConf_NvMBlockDescriptor_UserCfg, TRUE);
    return NvM_WriteBlock(NvMConf_NvMBlockDescriptor_UserCfg, NULL_PTR);
}

/* ============================================================================
 * 第 3 步（显式同步生产级写法）：Mirror 回调 + 临界区防数据撕裂
 * 适用：多任务高频更新的多字段结构体（彻底解耦工作 RAM 与后台写窗口）
 * ============================================================================ */
typedef struct {
    uint32 totalEnergyWh;
    uint32 chargeCycles;
} App_EnergyStats_t;

static App_EnergyStats_t App_WorkingStats; /* 仅供应用高速读写，不直接暴露给底层 Fls */

/* NvM 在 MainFunction 准备往底层写之前回调此函数，将一致快照拷进 NvMBuffer (Mirror) */
Std_ReturnType App_NvMWriteMirror_EnergyStats(void *NvMBuffer)
{
    App_EnergyStats_t *pMirror = (App_EnergyStats_t *)NvMBuffer;

    SchM_Enter_App_NvLock();
    *pMirror = App_WorkingStats; /* 关中断/锁内原子整块拷贝，杜绝高低字段新旧撕裂 */
    SchM_Exit_App_NvLock();
    return E_OK;
}

/* NvM_ReadAll 或 ReadBlock 校验通过后回调此函数，安全恢复到应用工作区 */
Std_ReturnType App_NvMReadMirror_EnergyStats(const void *NvMBuffer)
{
    const App_EnergyStats_t *pMirror = (const App_EnergyStats_t *)NvMBuffer;

    SchM_Enter_App_NvLock();
    App_WorkingStats = *pMirror;
    SchM_Exit_App_NvLock();
    return E_OK;
}

/* ============================================================================
 * 第 4 步（Dataset 索引控制 + WriteAll 掉电窗口安全检查）
 * ============================================================================ */
Std_ReturnType App_WriteDatasetSlot(uint8 slotIndex, const uint8 *staticSlotPtr)
{
    /* 必须在发起读写前设置目标 Dataset 索引（0 ～ NvMNvBlockNum-1） */
    if (NvM_SetDataIndex(NvMConf_NvMBlockDescriptor_CrashLog, slotIndex) == E_OK) {
        return NvM_WriteBlock(NvMConf_NvMBlockDescriptor_CrashLog, staticSlotPtr);
    }
    return E_NOT_OK;
}

boolean BswM_IsNvMWriteAllFinished(void)
{
    NvM_RequestResultType multiStatus = NVM_REQ_PENDING;
    /* 查询保留块 Block 0 获取 ReadAll / WriteAll 整体批量结果 */
    (void)NvM_GetErrorStatus(0u, &multiStatus);
    return (multiStatus != NVM_REQ_PENDING);
}
```

> [!CAUTION]
> **两条不能碰的掉电数据丢失红线**：
> 1. **永远别在返回 `E_OK` 时就允许电源芯片断电**：下电序列必须循环推进 `NvM_MainFunction` / `Fee_MainFunction` / `Fls_MainFunction` 直到 `Block 0`（`WriteAll`）或关键单块退出 `NVM_REQ_PENDING` 且变为 `NVM_REQ_OK` 后，才可放行 `EcuM_AL_SwitchOff()` 断电（具体掉电窗口定量分析见 [02-写队列与显隐同步](02-写队列与显隐同步.md)）。
> 2. **隐式同步的永久 RAM 在 `PENDING` 期间就是"只读禁区"**：一旦你图省事把 `NvMBlockUseSyncMechanism` 设为 `FALSE`，就必须在软件架构上保证写期间不改写那块静态 RAM，否则必出 CRC 与载荷对不上的"自杀式坏块"。

---

## 五、易错点与陷阱速查表

| 常见陷阱 | 真实触发场景与后果 | 正确避坑做法 |
|---|---|---|
| **1. "返回 `E_OK` 就等于写完了"** | 调完 `NvM_WriteBlock` 立即关机/复位，重启发现数据还是旧值甚至损坏页 | 轮询 `NvM_GetErrorStatus` 等退出 `NVM_REQ_PENDING` 变为 `NVM_REQ_OK`（或用回调）后再下电 |
| **2. 隐式同步修改 RAM 忘标脏** | 改了 `Permanent RAM` 但没调 `NvM_SetRamBlockStatus(BlockId, TRUE)`，下电 `NvM_WriteAll` 直接跳过该块 | 建立编码规范：改完永久 RAM 后立即标脏（关键块建议配 CRC，见 [03-冗余与CRC](03-冗余与CRC.md)） |
| **3. 传栈变量指针给 `NvM_WriteBlock`** | 局部数组地址入队后函数返回，等 `MainFunction` 来取数据时栈帧已被覆写 | 源指针必须为全局/静态存储区（或改用显式同步 Mirror 回调） |
| **4. BlockId 与 Fee BlockNumber 混用** | 手写映射表把 NvM `BlockId` 直接当 `Fee` 物理块号用，导致 A 块覆盖 B 块（尤其 `Dataset` 占多块） | 映射关系全交工具自动生成，评审只查 ARXML 配置 |
| **5. 优先级全配 `0` 堵死下电** | 几百字节历史日志和关键配置全设为 `NvMBlockPriority = 0`，日志堵住队列导致下电 `WriteAll` 被看门狗或限时砍断 | 关键小块给高优先级（小数字），大块/日志降优先级或移出 `WriteAll` |
| **6. `Dataset` 索引未设或越界** | 上电直接单块读未先 `NvM_SetDataIndex()`，导致读到错误索引数据甚至全 `0xFF` | 读写 `Dataset` 块前必须显式调用 `NvM_SetDataIndex()` 并检查返回值 |

---

## 六、面试高频题（先独立思考，再点开核对解析）

**Q1：`NvM_WriteBlock()` 返回 `E_OK` 后，如果此时直接拔掉蓄电池，新数据能保住吗？为什么？**

<details>
<summary>点击展开参考答案与解析</summary>

**保不住。** `NvM_WriteBlock()` 是纯异步入队接口，返回 `E_OK` 只代表请求已放入 NvM 内部优先级队列（状态置为 `NVM_REQ_PENDING`），此时一个字节都还没有进 DFlash。真正写盘需要等到后续 `NvM_MainFunction()` 出队，经 `MemIf → Fee → Fls` 驱动完成底层擦写并通过 `NvM_JobEndNotification` 回调确认。想要保证掉电安全，必须等待 `NvM_GetErrorStatus()` 变为 `NVM_REQ_OK`（或单块完成回调触发）后才允许断电。

</details>

**Q2：Native、Redundant、Dataset 三种 NvM 块类型如何选型？各自代价是什么？**

<details>
<summary>点击展开参考答案与解析</summary>

- **Native（1 份）**：无物理冗余、Flash 开销最低，适合丢一版或恢复默认值不影响安全的普通配置；
- **Redundant（2 份：主 + 备）**：占双倍 NV 空间，读时主块 CRC 校验失败可自动切换备块并尝试自愈修复，是 VIN、安全里程碑、关键标定参数标配；
- **Dataset（N 份按索引切换）**：不自动择优，需运行期用 `NvM_SetDataIndex()` 显式选定读/写第几套，适合多车型配置切换以及用多槽位轮换写入以延长 Flash 寿命的场景。

</details>

**Q3：显式同步（Explicit Sync）和隐式同步（Implicit Sync）的本质区别是什么？难道隐式同步会后台自动定时写 Flash 吗？**

<details>
<summary>点击展开参考答案与解析</summary>

**NvM 绝不会后台自动扫 RAM 写 Flash！** 显式和隐式在"谁触发写盘"上完全一致——都是由应用调 `NvM_WriteBlock()` 或 `NvM_SetRamBlockStatus(TRUE)` + 下电 `NvM_WriteAll()` 触发。

二者核心区别在**应用 RAM 与 NvM 之间的内存交换机制**：
- **隐式同步（`NvMBlockUseSyncMechanism = FALSE`）**：应用与 NvM 共享同一块静态 Permanent RAM Block，省下了 Mirror 内存与拷贝函数，但如果作业 `PENDING` 期间应用并发改写 RAM 会导致数据撕裂；
- **显式同步（`TRUE`）**：应用独享工作 RAM，在 NvM 真正执行读写时通过 `NvMWriteRamBlockToNvCallback` / `NvMReadRamBlockFromNvCallback` 回调将数据在锁保护下安全拷贝到 `NvM Mirror` 缓冲中，适合运行期高频并发修改的多字段关键结构体。

</details>

**Q4：`NvM_ReadAll` / `NvM_WriteAll` 与单块 API（`ReadBlock`/`WriteBlock`）是什么关系？为何下电前需要调 `NvM_SetRamBlockStatus(TRUE)`？**

<details>
<summary>点击展开参考答案与解析</summary>

`ReadAll`/`WriteAll` 是由 `EcuM`/`BswM` 在系统上电（Startup II）与下电准备阶段发起的**多块批量通道**，会自动扫描勾选了 `NvMSelectBlockForReadAll` / `WriteAll` 标志的所有块依次排队读写；单块 API 则是运行期按需读写的事件通道，二者底层共享同一套 NvM 作业队列与优先级机制。

对于隐式同步绑定了 Permanent RAM 的块，下电 `NvM_WriteAll` 默认只处理"有效且已变更（changed）"的块；如果应用改完内存却忘了调用 **`NvM_SetRamBlockStatus(BlockId, TRUE)`** 标脏，`WriteAll` 就会直接跳过该块，造成掉电数据丢失。

</details>

**Q5：NvM 里的 `Block 0` 和 `Block 1` 有什么特殊保留用途？为什么不能将用户业务块编号为 `0` 或 `1`？**

<details>
<summary>点击展开参考答案与解析</summary>

按 AUTOSAR `SWS_NvM` 规范：
- **`Block 0`** 保留用于承载**多块操作请求（`NvM_ReadAll` / `NvM_WriteAll` / `NvM_ValidateAll`）的全局结果状态**——系统模块查询 `NvM_GetErrorStatus(0, &status)` 来判定批量读写是否全部结束；
- **`Block 1`** 固定保留给 **`NvMConfigurationId`**，用于在软件刷写升级、NV 块布局发生变更时自动识别版本不匹配并触发重新初始化/重整。因此用户数据块的 `NvMNvramBlockIdentifier` 均从 **`2`** 起编排。

</details>

---

## 七、延伸

- [02-写队列与显隐同步](02-写队列与显隐同步.md)：写链全链时序与掉电窗口定量分析；
- [03-冗余与CRC](03-冗余与CRC.md)：块类型与 CRC 的容错细节；
- [04-MemIf-Fee-Ea](04-MemIf-Fee-Ea.md)：块作业在 NvM 之下如何落到物理介质；
- [与 NvM 链路](../../../04-MCAL与外设驱动/2-L2进阶/Fls与Fee/03-与NvM链路.md)：04 区视角的同一链路；
- [EcuM 上下电时序](../系统服务栈/EcuM/02-上下电时序.md)：ReadAll/WriteAll 在系统时序中的位置。
