# 01-NvM块管理

> 一句话定位：NVRAM 管理器的"户口系统"——应用要存的一切数据（配置/标定/诊断快照）都被登记成一个个 NvM 块，块的类型、CRC、优先级、RAM 镜像方式决定了它在掉电、坏块、掉电窗口下能不能活下来。
> 等级：L2 ｜ 前置：[07 区导读](../../00-入门导读/01-AUTOSAR第一课-一座城的分区图.md)

## 原理

### NvM Job 异步处理 sequence

![一次 NvM 作业的生命周期（以写为例）](../../_assets/svg/内存栈-01-NvM块管理-01.svg)

核心直觉：**NvM 的 API 都是"递交"，不是"完成"**——调用返回 E_OK 只代表作业进了队列；真正的读写在 MainFunction 的周期节拍里逐个作业推进，应用要么轮询 `NvM_GetErrorStatus`，要么注册单块回调。跨层全程异步，这决定了"写完没"永远是一个要显式确认的问题。

### 块：应用数据单元的户口

| 数据类别 | 典型内容 | 块特征 | 建议类型 |
|---|---|---|---|
| 配置数据 | 车型编码、用户设置（座椅记忆/收音机） | 上电读、偶尔写 | Native 或 Redundant |
| 标定/工程数据 | VIN、下线写入的参数 | 一次性写入、绝不能错 | Redundant + CRC |
| 诊断运行数据 | DTC 快照、里程计数 | 频繁写、可容忍个别失败 | Native + CRC（或 Dataset） |
| 事件计数/里程 | 磨损计数、运行小时 | 高频写、磨损敏感 | Dataset 或细粒度小块 |

### 三种块类型（选择即容错策略）

| 类型 | 份数 | 读时择优 | 适用 |
|---|---|---|---|
| Native | 1 份 | 无 | 可重取数据、掉电丢一版无碍 |
| Redundant | 2 份（主+副本） | 有 | 一份损坏仍可用，关键数据标配 |
| Dataset | N 份（按索引选） | 按 `NvM_SetDataIndex` 选定索引 | 多套参数（如多车型配置）、轮换写降磨损 |

### RAM 镜像与同步机制：显式 vs 隐式（注意触发与同步解耦）

| 维度 | 显式同步（Explicit Sync） | 隐式同步（Implicit Sync） |
|---|---|---|
| 谁触发落盘 | 应用调 `NvM_WriteBlock` 或 `NvM_SetRamBlockStatus(TRUE)` + `NvM_WriteAll` | **同样**由 `NvM_WriteBlock` 或 `NvM_SetRamBlockStatus(TRUE)` + `NvM_WriteAll` 触发（NvM 不会每周期自动扫 RAM 写 Flash） |
| 数据交换方式 | 应用独占工作 RAM，读写时通过同步回调与 **NvM Mirror** 安全拷贝 | 应用与 NvM **直接共享同一块 Permanent RAM Block**，无拷贝回调 |
| 代价与风险 | 需配 NvM Mirror 缓冲与拷贝回调，但可加锁防数据撕裂 | 省 Mirror RAM，但作业 `PENDING` 期间应用并发修改易致数据撕裂 |
| 典型场景 | 运行期频繁更新且需随时落盘的多字段结构体/关键数据 | 仅在初始化/下电静默期写入、或严格单写者控制的简单块 |

## 详解

**优先级与排队直觉**：NvM 内部维护多个作业队列（高/常规/低），`NvMBlockPriority`（0 最高）决定块入哪条；MainFunction 每周期按优先级取作业。直觉：**下电前必须写完的块给高优先级；高频写的大块给低优先级**，别让里程类数据把关键块的队列堵住。

**ReadAll/WriteAll 是批量通道**：上电时 EcuM 发起 `NvM_ReadAll`（把配置了 ReadAll 标志的块批量读入 RAM 镜像），下电前 `NvM_WriteAll`（把 WriteAll 标志的块批量落盘）——这是系统级时序的一环，见 [EcuM 上下电时序](../系统服务栈/EcuM/02-上下电时序.md)。单块的 NvM_ReadBlock/NvM_WriteBlock 是运行期补充通道。

**BlockId 的两个世界**：配置里的 BlockId 是 NvM 内部编号（Block 0 保留用于 `ReadAll`/`WriteAll` 多块请求，Block 1 为 `NvMConfigurationId`，用户块通常从 2 开始），另有 `NvM_BlockIdType` 供 API 使用；工具生成保证 SWC 看到的句柄一致。手写接口层时把 MemIf 的 DeviceBlockNumber 与 NvM BlockId 混着用是最经典的一类配置事故。

**为什么每个块都要 RAM 镜像**：Flash/Eeprom 写入以页/扇区为单位且擦写慢，NvM 的模型是"RAM 是工作副本、NV 是持久副本"——所有读写先对 RAM，持久化由作业机制搬运。显式同步使用独立的 NvM Mirror + 读写回调搬运；隐式同步使用 Permanent RAM Block 共享（或通过 `NvM_WriteBlock(BlockId, SrcPtr)` 传入临时源指针）。

## 配置层

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| NvMBlockUseCrc | 块是否附 CRC 校验 | 关键数据 true | 误以为不开 CRC 会影响触发；开启 `NvMCalcRamBlockCrc` 时可助 `WriteAll` 跳过未变更块 |
| NvMMaxNumOfWriteRetries | 写失败重试次数 | 2~3 | 0→一次瞬时失败即报错；过大→下电序列拖长 |
| NvMBlockPriority | 作业优先级 | 0（高）~255（低） | 全 0→队列退化成 FIFO，关键块被堵 |
| NvMSelectBlockForReadAll/WriteAll | 是否进批量通道 | 常用块 true | 下电写漏配→运行时写了但断电即丢 |
| `NvMNvBlockNum` / `NvM_SetDataIndex` | Dataset 份数与运行期索引 API | 1~255（按需） | 索引越界→读到错误数据集 |
| `NvMBlockUseSyncMechanism` | 显式/隐式同步开关（`TRUE`=显式 Mirror+回调，`FALSE`=隐式共享） | 并发修改块 `TRUE`，静默块 `FALSE` | 误以为开/关决定是否自动周期写 Flash |
| RAM 镜像（`NvMRamBlockDataAddress`） | 永久 RAM 地址（显式下配 `NvMMirror` 与同步回调） | 显式配回调+Mirror，隐式给静态全局区 | 指针指向栈/临时区→异步写入时机踩空 |
| NvMMainFunctionPeriod | 作业推进节拍 | 5~10ms | 太长→上电 ReadAll 拖慢 ECU 起动 |

## 易错点与陷阱

1. **"写完了"的错觉**：现象是调完 `NvM_WriteBlock` 返回 `E_OK` 就断电，重启数据是旧值；原因是 API 只代表入队，作业还没被 MainFunction 推进到 Flash；对策：下电前显式等 `NvM_GetErrorStatus` 退出 `NVM_REQ_PENDING` 变为 `NVM_REQ_OK`（或全部块作业完成）才允许 KL30 断，见 [02-写队列与显隐同步](02-写队列与显隐同步.md) 的掉电窗口分析。
2. **BlockId 与 DeviceBlockNumber 错位**：现象是块 A 的数据写进了块 B 的 NV 区；原因是接口层手写映射表时对不上 MemIf/Fee 的编号；对策：映射关系必须由工具生成，评审只看 ARXML 不看手写数组。
3. **优先级全默认导致关键块延迟**：现象是下电序列里 NvM_WriteAll 超时、被 EcuM 砍断；原因是高频大块（如整页日志）与关键小块同优先级排队；对策：日志类降优先级或移出 WriteAll 通道。
4. **未调 `NvM_SetRamBlockStatus(TRUE)` 导致 `WriteAll` 丢更新**：现象是隐式同步改了 RAM 但下电 `WriteAll` 没写；原因是不存在后台自动轮询，应用修改永久 RAM 后必须调 `NvM_SetRamBlockStatus(BlockId, TRUE)` 标脏（或直接调 `NvM_WriteBlock`）；对策：标脏纪律入编码规范，且关键数据开启 CRC（见 [03-冗余与CRC](03-冗余与CRC.md)）。
5. **Dataset 索引未初始化就读**：现象是首上电读到全 FF 或错误数据集；原因是运行期在 `ReadAll`/单块读前未用 `NvM_SetDataIndex()` 设好目标索引；对策：初始化序列显式设索引，块首读校验 CRC。
6. **RAM 镜像指向临时缓冲**：现象是偶发写入旧数据；原因是镜像指针指到栈变量/复用缓冲，MainFunction 异步取数时内容已被改写；对策：Permanent RAM 指向静态全局区，并发写入场景改用显式同步（Mirror + 回调加锁拷贝）。

## 面试高频题

- **Q：NvM_WriteBlock 调用返回后数据就掉电安全了吗？**
  A：没有。返回 `E_OK` 只表示作业入队；落盘要经 MainFunction→MemIf→Fee→Fls 全链异步推进。掉电安全要等 `NvM_GetErrorStatus` 返回 `NVM_REQ_OK`（或收到块完成回调），下电序列必须预留这个窗口。
- **Q：三种块类型怎么选？**
  A：Native 单份，适合可重取/丢失无碍的数据；Redundant 主备两份读时择优，关键标定与 VIN 类数据标配；Dataset 多套按索引切换，适合多配置集与高频轮换写降磨损。选择本质是在 RAM/Flash 开销与容错需求间做权衡。
- **Q：显式与隐式同步的区别？**
  A：两者区别在于 **应用 RAM 与 NvM 之间如何交换数据**（而非谁触发落盘——两者均由 `NvM_WriteBlock` 或 `NvM_SetRamBlockStatus(TRUE)` + `NvM_WriteAll` 触发）：隐式同步共享同一块 Permanent RAM Block，省 Mirror RAM 但写期间并发修改会数据撕裂；显式同步通过 NvM Mirror + `NvMWriteRamBlockToNvCallback`/`NvMReadRamBlockFromNvCallback` 回调安全搬运，适合运行期并发更新的关键结构体。
- **Q：NvM_ReadAll/WriteAll 与单块 API 什么关系？**
  A：ReadAll/WriteAll 是系统级批量通道（EcuM 上电/下电时序调用），按块的 ReadAll/WriteAll 标志圈定成员；单块 API 是运行期事件驱动的补充。两者共用同一套作业队列与优先级机制。

## 延伸

- [02-写队列与显隐同步](02-写队列与显隐同步.md)：写链全链时序与掉电窗口定量分析；
- [03-冗余与CRC](03-冗余与CRC.md)：块类型与 CRC 的容错细节；
- [04-MemIf-Fee-Ea](04-MemIf-Fee-Ea.md)：块作业在 NvM 之下如何落到物理介质；
- [与 NvM 链路](../../../04-MCAL与外设驱动/2-L2进阶/Fls与Fee/03-与NvM链路.md)：04 区视角的同一链路；
- [EcuM 上下电时序](../系统服务栈/EcuM/02-上下电时序.md)：ReadAll/WriteAll 在系统时序中的位置。
