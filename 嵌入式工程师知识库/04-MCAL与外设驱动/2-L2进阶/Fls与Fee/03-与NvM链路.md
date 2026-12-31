# 03-与NvM链路

> 一句话定位：把一次 NvM_WriteBlock 从应用到 Flash 硅片的完整旅程拉直了看——四层调用、异步工单、逐层回调，以及"你以为写了，其实还没落盘"的三种写策略。
> 等级：L2 ｜ 前置：[02-Fee模拟EEPROM](02-Fee模拟EEPROM.md)

> [!TIP]
> **一句话核心直觉**：从 `NvM_WriteBlock()` 到物理 Flash 落盘是一条“**向下登记工单、周期 `MainFunction` 接力推进、完成反向回调上报**”的四层异步流水线（`NvM → MemIf → Fee → Fls`）。返回 `E_OK` 远不代表写入完成——只有 `NvM_GetErrorStatus()` 变为 `NVM_REQ_OK`，数据才真正安全进入 Flash。

## 原理

### 四层调用链：各管一段，谁也不越界

| 层 | 管什么 | 典型 API |
|---|---|---|
| NvM（服务层） | 块的对外契约：RAM 镜像、CRC、写策略、作业管理 | NvM_WriteBlock/NvM_ReadBlock/NvM_MainFunction |
| MemIf（抽象层） | 只是个路由器：按 DeviceIndex 把调用转给 Fee 或 Ea | MemIf_Write/…（透明转发） |
| Fee（ECU 抽象层） | 模拟 EEPROM：块号→动态物理地址、磨损均衡 | Fee_Write/Fee_Read/Fee_MainFunction |
| Fls（MCAL） | 真碰硬件：按扇区/页擦写 D-Flash | Fls_Erase/Fls_Write/Fls_MainFunction |

MemIf 是四层里最"薄"的一层——它存在的唯一意义是：上层不必关心这块数据存在 Fee 还是 Ea（外接 EEPROM）背后是哪颗芯片。

### 一次 NvM_WriteBlock 的旅程（时序图）

![一次 NvM_WriteBlock 的完整旅程（含逐层回调）](../../_assets/svg/Fls与Fee-03-与NvM链路-01.svg)

三个读图要点：

1. **每一层都是"受理+推进+回调"三板斧**：API 调用只登记，MainFunction 周期推进，完成后逐层上报——异步是整条链的公约数；
2. **回调方向与调用方向相反**：调用时 NvM→MemIf→Fee→Fls，上报时 Fls→Fee→NvM，一去一回像多米诺；
3. **一次 NvM 写可能对应多张 Fls 工单**：垃圾回收的"擦一页+搬 N 块+写新块"是接力赛，中间任何一步都可能插着别人的块。

![NvM 到 Fls 全链调用与三级异步节拍](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch10-3.svg)

> 图：完整串联 `ReadAll`/`WriteAll`/`ReadBlock`/`WriteBlock` 入口、`NvM_Fsm` 状态机、`Fee_MainFunction` 节拍器、GC/换扇区分支与反向回调链（来源：[《AutoSAR CP开发学习资料》第10章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-10-章-存储管理)）

### NvM Block 与 Fee Block 的对应关系

- NvM 侧每块配置：NvMBlockDescriptor（NvMNvBlockLength、RAM 镜像、CRC 类型、写策略、NvMNvBlockBaseNumber）；
- Fee 侧每块配置：FeeBlockNumber、FeeBlockSize、立即写属性；
- 对应铁律：**NvM 的块号映射到 Fee 的块号**；块长不是"RAM 长度原样下传"——NvM 若配 CRC，**CRC 与块 ID 管理数据（合计 8 字节量级，以工具链生成为准）计入 NvMNvBlockLength 并随数据一并写入底层**，因此 Fee 侧块长必须按"数据长度 + 管理区"配置，按纯数据长度配会导致写作业长度校验不过；
- 多设备时 NvM 的 DeviceIndex 决定走 Fee 还是 Ea——MemIf 就是按它分发的。
### "NvM 写入到底何时真正落 Flash"：三种写策略

这是本链路最重要的一张表——同一个 NvM_WriteBlock，落盘时机完全不同：

| 策略 | 落盘时机 | 掉电风险 | 适用 |
|---|---|---|---|
| **隐式同步写**（Permanent RAM 镜像 + `NvM_SetRamBlockStatus`） | 应用直接改 Permanent RAM 并调 `NvM_SetRamBlockStatus(TRUE)` 标脏；由 `NvM_WriteAll`（下电）或周期同步统一落盘 | 周期间隔内掉电丢本批更新 | 大多数标定/配置块（默认选择） |
| **显式异步写**（`NvM_WriteBlock` / Mirror 回调） | 应用主动调用 `NvM_WriteBlock` 将写任务入队，由 `NvM_MainFunction` 异步落盘 | 同上，但触发点更可控 | 需要应用决定"何时触发写"的块 |
| **立即写**（高优先级块 + `FeeImmediateData`） | `NvM_WriteBlock` 后抢占队列并在当前周期穿透 Fee/Fls 落盘 | 最小窗口，基本落盘 | 安全关键少量数据（如碰撞标志） |

一句话记：**普通块"攒着批量存"保护寿命，立即块"一次到位"保护数据**——立即写得省着用，否则磨损均衡白做。

### 双平台对照

| 对照维度 | TC377 路径 | S32K 路径 |
|---|---|---|
| NvM→Fls 全链 | NvM→MemIf→Fee→Fls(DFlash/DMU) | NvM→MemIf→Fee→Fls(FlexNVM/FTFC)，或 EEE 分支 |
| Fee 之下的物理 | DFlash 经 DMU 擦写 | FlexNVM 经 FTFC 擦写；EEE 时由 **FTFC（FlexRAM+FlexNVM 状态机）** 硬件代管 |
| 完成通知源 | Flash 完成中断/DMU 状态 | FTFC CCIF 标志中断 |
| 典型写策略 | 隐式为主+关键块立即写 | 同左；EEE 块硬件 record 机制兜底掉电 |
| 寿命压力点 | DFlash 扇区擦写计数 | EEE 备份区 record 消耗/传统分区擦写计数 |

## 配置要点

- **NvM 侧**：块描述表（长度/CRC/优先级/写策略/DeviceIndex）、RAM 镜像与 NvM_MainFunction 周期、作业队列深度 NvMSizeOfJobQueue；
- **Fee/Fls 侧**：块表逐块对齐（见 02 篇）、扇区归属、通知回调指向正确（Fls 的 JobEnd→Fee，Fee 的 JobEnd→NvM）；
- **调度**：NvM_MainFunction/Fee_MainFunction/Fls_MainFunction（轮询模式）都要进周期任务表，周期关系建议 NvM ≥ Fee ≥ Fls 密度；
- **Shutdown 路径**：EcuM 下电流程要给 NvM 留"把脏块写完"的时间预算（NvM_WriteAll/超时）；
- **优先级块**：碰撞/故障码等高优先块配 NvMDatasetSelection 与立即写，别排队排在慢块后面。

> [!WARNING]
> **块长对齐与三层节拍匹配**：若 NvM 启用了 CRC 或静态块 ID 校验，`FeeBlockSize` 必须包含管理开销而不能只填纯 RAM 结构体大小，否则底层长度校验必败；同时 `NvM_MainFunction` / `Fee_MainFunction` / `Fls_MainFunction` 必须全部挂载到周期调度表，且下层推进节拍应不慢于上层（通常 `Fls` 最快、`NvM` 最慢），防止垃圾回收期间作业积压超时。

## 代码示例

```c
/* 应用视角：三种写策略的典型用法 */
#define NVM_BLK_CFG      NvMConf_NvMBlockDescriptor_Block_Cfg      /* 普通块 */
#define NVM_BLK_CRASH    NvMConf_NvMBlockDescriptor_Block_CrashRec /* 立即块 */

void App_NvM_WriteDemo(void)
{
    NvM_RequestResultType res = NVM_REQ_PENDING;

    /* 1) 隐式写：只写 RAM 镜像，NvM 攒批落盘（默认策略） */
    memcpy(cfgRamMirror, &newCfg, sizeof(newCfg));
    NvM_SetRamBlockStatus(NVM_BLK_CFG, TRUE);   /* 标脏，等周期/Shutdown 落盘 */

    /* 2) 显式单次写：直接发起一个写作业（异步，受理即返回） */
    (void)NvM_WriteBlock(NVM_BLK_CFG, cfgRamMirror);

    /* 3) 立即写：关键数据当周期穿透落盘（配置 NvMWriteVerification+Fee 立即属性） */
    (void)NvM_WriteBlock(NVM_BLK_CRASH, &crashRec);

    /* 查作业结果（异步链的终点确认；实际工程用状态机/回调，别死等） */
    while (res == NVM_REQ_PENDING) {
        NvM_MainFunction();                     /* 周期推进：NvM→MemIf→Fee→Fls */
        NvM_GetErrorStatus(NVM_BLK_CFG, &res);
    }
    /* res == NVM_REQ_OK：此时（且仅此时）数据真正进了 Flash */
}
```

> [!CAUTION]
> **下电掉电丢数与“立即写”滥用红线**：普通标定块采用隐式写时，更新仅存在于 RAM 镜像，若下电状态机（EcuM/BswM）未给 `NvM_WriteAll()` 留足含最坏 Fee 垃圾回收时间的落盘窗口就切断电源，重启后配置必丢；相反，若滥用 `FeeImmediateData` 立即写，每次改动都穿透擦写 Flash，会迅速耗尽扇区寿命。
## 易错点与陷阱

1. **现象**：NvM_WriteBlock 返回 E_OK 就断电，重启数据丢了。**原因**：E_OK 只表示作业受理，异步链还没走完；隐式写更是只写了 RAM。**对策**：轮询 NvM_GetErrorStatus 到 NVM_REQ_OK（或等作业回调）才认为落盘；下电流程走 NvM_WriteAll。
2. **现象**：MainFunction 全挂了但作业永无进展。**原因**：NvM/Fee/Fls 三层调度周期漏配或顺序错（如 Fls 轮询没进任务表）。**对策**：检查三层 MainFunction 的调度表条目与相对周期。
3. **现象**：两块数据偶尔"串台"。**原因**：块号映射错位（NvM 与 Fee 块表没对齐）或 DeviceIndex 配错走到 Ea。**对策**：块表逐块评审；用 NvM_ReadBlock+已知模式数据全块自测。
4. **现象**：立即写块用太多，Flash 寿命骤减。**原因**：立即写绕过攒批，每次更新都真擦写。**对策**：只给真正安全关键的少量小块开立即写。
5. **现象**：Shutdown 时写一半被硬断电。**原因**：下电序列没给 NvM 留足写完脏块的时间/未等 NVM_REQ_OK。**对策**：EcuM 下电状态机里显式等待 NvM 写完成或超时降级记录 DTC。
6. **现象**：垃圾回收期间高优先块也被拖慢。**原因**：所有块排同一个作业队列，慢回收挡路。**对策**：关键块配高优先级/立即写属性；评估 Fee 回收拆步。

## 面试高频题

**Q1：画/描述一次 NvM 写的调用链。**

<details>
<summary>点击展开参考答案与解析</summary>

答：NvM_WriteBlock(登记)→NvM_MainFunction→MemIf_Write→Fee_Write(追加写)→Fls_Erase/Write(异步工单)→硬件完成→Fls_JobEndNotification→Fee→NvM 置 NVM_REQ_OK。

</details>

**Q2：MemIf 存在的意义是什么？**

<details>
<summary>点击展开参考答案与解析</summary>

答：薄路由层：按 DeviceIndex 在 Fee/Ea 之间转发，让 NvM 不关心存储介质是片内模拟 EEPROM 还是外挂 EEPROM。

</details>

**Q3：NvM 写入何时真正落 Flash？三种策略各适合谁？**

<details>
<summary>点击展开参考答案与解析</summary>

答：隐式（RAM 标脏攒批，默认）、显式（应用定时点）、立即写（关键小数据当周期穿透）；寿命与掉电安全的权衡。

</details>

**Q4：一次 NvM_WriteBlock 会触发几次 Fls 作业？**

<details>
<summary>点击展开参考答案与解析</summary>

答：至少一次写；页满时是"擦页+搬多块+写新块"接力，故作业超时必须按最坏（含回收）预算。

</details>

## 延伸

- [01-Fls驱动](01-Fls驱动.md)｜[02-Fee模拟EEPROM](02-Fee模拟EEPROM.md)：链路下两层的物理与算法底座；
- [内存栈](../../../07-AUTOSAR架构/2-L2进阶/内存栈/README.md)：NvM/MemIf 在 AUTOSAR 内存栈中的全貌；
- [EcuM 上下电时序](../../../07-AUTOSAR架构/2-L2进阶/系统服务栈/EcuM/02-上下电时序.md)：上下电序列与 NvM 落盘时间预算的来源；
- [SchM 调度表](../../../07-AUTOSAR架构/2-L2进阶/SchM与调度/01-调度表.md)：三层 MainFunction 挂周期任务表的机制；
- [环形缓冲区](../../../01-编程语言/2-L2进阶/数据结构与算法-C实现/01-环形缓冲区.md)：异步"受理-推进-回调"在数据结构层的同类直觉。