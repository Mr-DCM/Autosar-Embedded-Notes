# 01-Fls驱动

> 一句话定位：把"Flash 先擦后写、双平台擦除极性（NOR/S32K 擦=全 1 写 `1→0`，AURIX TC3xx 擦=全 0）"这套物理规矩，装进 Fls 这个"递工单式"异步驱动的标准接口里，让上层拿到一把用不坏的仓库钥匙。
> 等级：L2 ｜ 前置：[MCAL第一课-从点灯到分层驱动](../../00-入门导读/01-MCAL第一课-从点灯到分层驱动.md)

> [!TIP]
> **一句话核心直觉**：`Fls` 是典型的**“递工单式”异步驱动**——`Fls_Erase/Write/Read/Compare/BlankCheck` 返回 `E_OK` 仅代表驱动受理成功（进入 `MEMIF_BUSY`），真正落盘靠 `Fls_MainFunction()` 或完成中断推进；且 **TC377 物理擦除态是全 `0x00`（直读未写 PFlash 会触发 ECC Trap）**，与 **S32K/传统 NOR 全 `0xFF`** 截然相反。

## 原理

### 先立三条物理铁律

Flash 的存储单元像一块只能“单向写入、擦除复位”的画板（需特别留意两家芯片擦除极性不同）：

1. **擦 = 整扇区复位为擦除态**：擦除以扇区（Sector）为原子单位，一次把整块置回擦除态——**传统 NOR Flash（如 S32K1xx FTFC / S32K3xx C40）擦除态为全 1（`0xFF`）**；而 **Infineon AURIX TC3xx（TC377）PFlash 与 DFlash 物理擦除态均为全 0（`0x00`）**（且已擦除 TC3xx PFlash 因全 0 ECC 无效，不可直接 CPU 指针读，须走硬件 `Fls_BlankCheck`/校验命令）；
2. **写 = 单向编程不可逆**：编程以页（Page/Phrase）为原子单位（NOR/S32K 只能 `1→0`；TC3xx 只能从未编程空白页写成目标 ECC 字），想反向回退只能整扇区重擦；
3. **先擦后写**：往未擦除的脏扇区写新数据会导致校验失败或 ECC 错误——所以永远“擦→写→校验”成套出现。

层级直觉一句话：**Bank（整栋仓库）> Sector（擦除的房间）> Page（一次搬运的箱子）**。配置工具里填的扇区表，就是把这三个层级翻译成"地址+长度"的清单。

### Fls 的作业模型：递工单，不是亲自搬

`Fls_Erase`/`Fls_Write`/`Fls_Read`/`Fls_Compare`/`Fls_BlankCheck` 在 AUTOSAR `SWS_Fls` 中**均为异步作业接口**：返回 `E_OK` 只表示**工单受理**（状态进入 `MEMIF_BUSY`），硬件或驱动由 `Fls_MainFunction`/完成中断推进；干完了 Fls 通过回调（`Fls_JobEndNotification` / `Fls_JobErrorNotification`，经配置指向 Fee 的通知函数）上报，上层也可以用 `Fls_GetJobResult` 轮询结果（同步状态查询 API 仅有 `Fls_GetStatus`/`Fls_GetJobResult`/`Fls_Cancel`/`Fls_SetMode`）。

| 接口类别 | 代表 API | 返回与推进语义 |
|---|---|---|
| 异步作业接口 | `Fls_Erase` / `Fls_Write` / `Fls_Read` / `Fls_Compare` / `Fls_BlankCheck` | 返回 `E_OK` 仅代表工单受理（状态进入 `MEMIF_BUSY`），由 `Fls_MainFunction` 或完成中断推进 |
| 同步查询/控制 | `Fls_GetStatus` / `Fls_GetJobResult` / `Fls_Cancel` / `Fls_SetMode` | 立即返回当前模块状态（`IDLE`/`BUSY`）或上一工单结果（`JOB_OK`/`PENDING`/`FAILED`） |

![Fls 模块状态与作业结果（AUTOSAR SWS_Fls 全异步作业生命周期）](../../_assets/svg/Fls与Fee-01-Fls驱动-01.svg)
记住三件套：**Fls_GetStatus 看忙不忙（IDLE/BUSY），Fls_GetJobResult 看上一张工单干得怎样（OK/FAILED/PENDING/CANCELED），通知回调是"干完了主动喊你"**。

### 双分区直觉：程序区与数据区

Fls 扇区表覆盖的 Flash 通常划成两段用途：**Program 分区**（P-Flash，放代码，刷写时才碰它）和 **EE 分区**（D-Flash/FlexNVM，日常给 Fee 存标定/配置数据）。TC377 的 PFlash 双 bank 还支持"边跑边换 bank 刷程序"；S32K 则用一次性 Program Partition 命令把 FlexNVM 切成"EEE 备份区 + 传统 D-Flash 区"——这笔账在 02 篇 Fee 里接着算。

## 双平台对照

| 对照维度 | TC377（AURIX TC3xx） | S32K1xx |
|---|---|---|
| 程序存储 | PFlash0/1 两个 bank（MB 级），支持 bank 交换刷写 | P-Flash（512KB 级），代码与常量 |
| 数据存储 | DFlash0/1（数百 KB），专给 Fee 用 | FlexNVM（256KB 级），可切分成 EEE 备份/D-Flash |
| 写入粒度 | PFlash 页编程 32B；DFlash 页 8B | phrase 编程 8B，必须按 phrase 对齐 |
| 擦除粒度 | PFlash 16KB；DFlash 4KB | S32K14x：P-Flash 4KB / FlexNVM 2KB（S32K148 均 4KB；S32K11x 为 2KB） |
| 擦写管理单元 | DMU：擦/写命令经 DMU 寄存器提交执行 | FTFC：命令写入 + 等 CCIF 标志的经典流程 |
| 模拟 EEPROM | 纯软件 Fee（DFlash 上自建磨损均衡） | 硬件 EEE（**FTFC 驱动 FlexRAM+FlexNVM 状态机**管磨损）或软件 Fee |
| 保护机制 | 写保护寄存器 + 安全寄存器组，写前先解锁 | FTFC 保护/加速机制，program verify 校验 |

一句话记：**TC377 是"两间独立仓库"（PFlash/DFlash 各有管家 DMU），S32K 是"一间可装修的仓库"（FTFC 统管，FlexNVM 交付前要先 Program Partition 装修一次）**。

## 配置要点

- **扇区表（FlsSectorList）**：每个逻辑扇区的起始地址、大小、所属 device；Fee 用哪几个扇区在这里就定了——Fls 配置里"动了就翻车"的核心表；
- **作业模式**：JobEndNotification/JobErrorNotification 填上层函数（通常 Fee_JobEndNotification/Fee_JobErrorNotification）；或选轮询模式，并保证 Fls_MainFunction 进周期任务表；
- **基地址与总量**：FlsBaseAddress + FlsTotalSize 要与链接脚本/内存映射一致，DFlash 的 CPU 数据映射地址别和操作地址段搞混；
- **驱动代码位置**：擦写 P-Flash 时驱动自身不能在被擦的 bank 里跑——把擦写 API 配到 RAM 段执行（或用双 bank 规避）；
- **超时参数**：擦写最坏等待周期数（如 FlsMaxWriteNormalModeCycles）喂给超时监控，别拿默认值一把梭。

> [!CAUTION]
> **擦写程序区（P-Flash）防跑飞红线**：单 Bank Flash 控制器在擦除或编程某 P-Flash Bank 期间，CPU 绝对不能从同一 Bank 取指运行（否则立即触发总线异常或复位）。若工程需要在线擦写自身 P-Flash，必须将 `Fls` 擦写核心代码段通过 `MemMap` 重定位到 **RAM（PSPR/SRAM）** 中执行，或启用 TC377 双 Bank A/B 切换刷写。

## 代码示例

```c
/* 上层视角：一次"擦+写+校验"的异步状态机（轮询风格示意） */
#define EE_SECTOR_ADDR   FLS_DF_SECTOR0_START      /* 数据 Flash 某扇区 */
#define EE_SECTOR_SIZE   FLS_DF_SECTOR0_SIZE

typedef enum { ST_IDLE, ST_ERASING, ST_WRITING, ST_COMPARING, ST_DONE, ST_FAULT } JobState_t;
static JobState_t st = ST_IDLE;
static const uint8 *gBuf = NULL_PTR;
static Fls_LengthType gLen = 0u;

void EeJob_Init(void)
{
    Fls_Init(&Fls_ConfigSet_0);                    /* 上电一次 */
}

void EeJob_Start(const uint8 *buf, Fls_LengthType len)
{
    if ((Fls_GetStatus() != MEMIF_IDLE) ||          /* 忙则拒收——Fls 不排队 */
        ((len % FLS_PAGE_SIZE) != 0U)) {            /* 页对齐铁律 */
        st = ST_FAULT;  return;
    }
    gBuf = buf;
    gLen = len;
    /* 1) 先擦：整扇区、异步递交 */
    if (Fls_Erase(EE_SECTOR_ADDR, EE_SECTOR_SIZE) != E_OK) { st = ST_FAULT; return; }
    st = ST_ERASING;
}

void EeJob_Cyclic(void)                             /* 挂周期任务表 */
{
    switch (st) {
    case ST_ERASING:
        if (Fls_GetJobResult() == MEMIF_JOB_OK) {
            /* 2) 后写：对刚擦净的空白扇区按页对齐写入数据 */
            (void)Fls_Write(EE_SECTOR_ADDR, gBuf, gLen);
            st = ST_WRITING;
        } else if (Fls_GetJobResult() != MEMIF_JOB_PENDING) {
            st = ST_FAULT;                          /* FAILED/CANCELED */
        }
        break;
    case ST_WRITING:
        if (Fls_GetJobResult() == MEMIF_JOB_OK) {
            /* 3) 校验：Fls_Compare 同样是异步工单，受理后等下一拍 JobResult */
            if (Fls_Compare(EE_SECTOR_ADDR, gBuf, gLen) == E_OK) {
                st = ST_COMPARING;
            } else {
                st = ST_FAULT;
            }
        } else if (Fls_GetJobResult() != MEMIF_JOB_PENDING) {
            st = ST_FAULT;
        }
        break;
    case ST_COMPARING:
        if (Fls_GetJobResult() == MEMIF_JOB_OK) {
            st = ST_DONE;                           /* 数据完全一致 */
        } else if (Fls_GetJobResult() != MEMIF_JOB_PENDING) {
            st = ST_FAULT;                          /* MEMIF_BLOCK_INCONSISTENT 等 */
        }
        break;
    default: break;                                 /* IDLE/DONE/FAULT 不动 */
    }
}

/* 中断模式则没有上面的轮询：硬件完成中断里 Fls 直接调
   Fls_JobEndNotification()（配置指向 Fee_JobEndNotification），逐层上报 */
```

> [!WARNING]
> **长度对齐与非排队拒收陷阱**：`Fls` 内部不维护多工单排队——在 `MEMIF_BUSY` 期间再次下发 `Fls_Erase` / `Fls_Write` 会直接返回 `E_NOT_OK`；同时写入起始地址与长度必须按目标页/Phrase 粒度对齐（TC377 DFlash `8 B` / PFlash `32 B`，S32K `8 B`），未对齐会直接触发 DET 参数错误。
## 易错点与陷阱

1. **现象**：Fls_Write 返回 E_OK，校验或读回失败/还是擦除态（S32K 为 `0xFF`、TC377 为 `0x00`）。**原因**：没先擦，或"擦后写过又原地覆写"违背单向写入规则（TC377 直接 CPU 指针读未写 PFlash 还会因 ECC 全 0 触发 Bus Error Trap）。**对策**：写前先 `Fls_Erase`（并用 `Fls_BlankCheck` / `Fls_Compare` 异步确认）。
2. **现象**：作业永远停在 MEMIF_JOB_PENDING。**原因**：轮询模式忘了把 Fls_MainFunction 挂进调度表，或中断模式回调/中断没使能。**对策**：先确认推进机制（中断 or 轮询）真的在跑。
3. **现象**：写长度非页大小整数倍时报参数错。**原因**：硬件按页/phrase 编程，尾巴没法"写半页"。**对策**：上层缓冲补齐到页边界，长度按页对齐传。
4. **现象**：擦写程序区偶发程序跑飞/复位。**原因**：驱动代码在被擦写的 P-Flash bank 里执行，把自己脚下的地板拆了。**对策**：擦写 API 全部放 RAM 执行，或用双 bank 交换。
5. **现象**：连续两次作业，第二次返回 E_NOT_OK。**原因**：BUSY 状态又递交新工单，Fls 不排队。**对策**：上层自己的小状态机等回到 IDLE 再发下一张。
6. **现象**：双平台移植后扇区地址全错。**原因**：扇区表按另一颗芯片的映射抄的（如把 DFlash 地址当 PFlash）。**对策**：以各自芯片手册存储映射章节为准重新生成配置。

## 面试高频题

**Q1：为什么 Flash 必须先擦后写？擦和写的单位与极性有什么区别？**

<details>
<summary>点击展开参考答案与解析</summary>

答：Flash 编程是单向物理改写（传统 NOR/S32K 只能 `1→0`，擦除态 `0xFF`；AURIX TC3xx 物理擦除态为 `0x00` 且按带 ECC 空白页写入，均不能在非空白区直接原地覆写），回退空白只能整扇区重擦；擦以扇区为单位（TC377 PFlash 16KB/DFlash 4KB、S32K14x P-Flash 4KB/FlexNVM 2KB），写以页/phrase 为单位（TC377 32B/8B、S32K 8B）。

</details>

**Q2：Fls_Erase 返回 E_OK 时擦完了吗？怎么知道真完成？**

<details>
<summary>点击展开参考答案与解析</summary>

答：没有，只表示工单受理；完成靠 Fls_JobEndNotification 回调或 Fls_GetJobResult 轮询，状态由 MEMIF_BUSY 回 IDLE。

</details>

**Q3：Fls 哪些 API 异步、哪些同步？为什么这么设计？**

<details>
<summary>点击展开参考答案与解析</summary>

答：Erase/Write/Read/Compare/BlankCheck 均为异步作业（硬件 Flash 控制器的读取校验/擦写可能跨毫秒或需与后台状态机协同，返回 `E_OK` 仅代表工单受理）；仅 `GetStatus`/`GetJobResult`/`Cancel`/`SetMode` 等状态控制 API 为同步。

</details>

**Q4：TC377 与 S32K 在"给 Fee 供数据 Flash"上最大的差异？**

<details>
<summary>点击展开参考答案与解析</summary>

答：TC377 全靠软件 Fee 在 DFlash 上自建磨损均衡；S32K1xx 可用硬件 EEE（FlexRAM+FlexNVM 备份，芯片管磨损），也可把 FlexNVM 当传统 D-Flash 跑软件 Fee。

</details>

## 延伸

- [02-Fee模拟EEPROM](02-Fee模拟EEPROM.md)：本篇的"擦后写"如何被 Fee 包装成"看起来随写随改"的 EEPROM；
- [03-与NvM链路](03-与NvM链路.md)：Fls 工单完成的通知如何一层层爬回 NvM；
- [PFlash与DFlash](../../../02-芯片与体系结构/2-L2进阶/TC377平台/存储器映射/01-PFlash与DFlash.md)：TC377 两类 Flash 的地址与组织细节；
- [FTFC机制](../../../02-芯片与体系结构/1-L1基础/S32K平台/存储器与Flash/01-FTFC机制.md)：S32K 擦写命令与 CCIF 流程的平台细节；
- [MCAL第一课-从点灯到分层驱动](../../00-入门导读/01-MCAL第一课-从点灯到分层驱动.md)：Fls 在 MCAL 13 模块里的位置速览。