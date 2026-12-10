# 01-DSL-DSD-DSP分层

> 一句话定位：Dcm 内部的"总机—分机台—业务员"三层分工图——DSL 管收发与定时、DSD 管会话安全门与查表分发、DSP 管每个服务怎么干，配置工具里 90% 的 Dcm 参数都在给这三层填表。
> 等级：L2 ｜ 前置：[从诊断仪的一次连接说起](../../00-入门导读/01-从诊断仪的一次连接说起-诊断全景.md)

## 原理

AUTOSAR Dcm（Diagnostic Communication Manager）把"说 UDS"这件事拆成三层，各自回答一个问题：**DSL 收到了吗、DSD 让不让进、DSP 怎么干**。

![Dcm 三层架构与配置表关系](../../_assets/svg/Dcm配置-01-DSL-DSD-DSP分层-01.svg)

三层职责一句话版：

| 层 | 类比 | 干什么 | 不干什么 |
|---|---|---|---|
| DSL | 话务总机 | 从 PduR/CanTp 收请求进 RxBuffer、鉴定协议与寻址方式、维护会话状态（S3Server 心跳）、P2/P2* 定时与 `0x78` RCRRP 自动发送、安全访问延时惩罚、把响应送回 TxBuffer | 不解析 DID/RID 业务语义 |
| DSD | 分机台接线员 | 查 `DcmDsdServiceTable` 判断 **SID 级与子功能级** 的会话门/安全门、分发给对应 DSP 处理函数、处理服务/子功能级 NRC（`0x11`/`0x7F`/`0x12`/`0x7E`/SID 级 `0x33`） | 不查 DID/RID 表，不真正读写数据 |
| DSP | 业务员 | 按 SID 干活：22 读 DID、2E 写 DID、31 例程、19/14 转手给 Dem，**并在 DSP 层查 `DcmDspDid` / `DcmDspRoutine` 表做 DID/RID 存在性(`0x31`)、DID 会话(`0x31`)、DID 安全(`0x33`)与条件(`0x22`)校验**；10/27 也在 DSP 实现服务逻辑（状态切换由 DSL 记账） | 不管底层 PduR 缓冲与定时监督 |

## 详解

### 一个 22 请求穿三层

![22 F1 90 从 CanTp 到应用 SWC 的三层穿越路径](../../_assets/svg/Dcm配置-01-DSL-DSD-DSP分层-02.svg)

（注：Dcm 响应发送经 `PduR_DcmTransmit → CanTp_Transmit`，多帧由 CanTp 回调 `Dcm_CopyTxData` 取数，而非 `Dcm_TriggerTransmit`；依据：项目手册第8章，[来源](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-8-章-诊断)）

第 4～6 步是配置正确性的分水岭：**DSD 仅管 SID 级（`0x22` 服务当前会话不可用回 `0x7F`，注意 `0x22` 无子功能不会回 `0x7E`），而 `DcmDspDid` 查表在 DSP 层完成——DID 不存在或当前会话不可读均回 NRC `0x31`，没解锁回 `0x33`**，这也是排障时先查 DSD 服务表还是 DSP DID 表的依据。

### 两类缓冲的关系

- **DSL 缓冲（DslRxBuffer/DslTxBuffer）**：协议级大缓冲，按"一条完整诊断报文"分配——Rx 聚齐 SF/FF+CF，Tx 装下整条多帧响应再由 CanTp 搬运。容量必须 ≥ 本 ECU 允许的最大诊断报文长度（UDS on CAN 常见 4095 字节上限，实际按项目最大 DID/19 响应留）；
- **DSP 缓冲（DspBuffer/DcmDspDid 使用的临时区）**：服务级工作区，DSP 处理时组织响应数据。多份 DID 连读（22 F1 90 F1 91）时数据逐条拼进 TxBuffer，总量超限在 DSD 检查阶段就应拦下。

一条铁律：**DSL 缓冲不够，多帧根本收不全；DSP/总长度不够，收全了也回不了**——配置评审时两类缓冲分开核对。

### MainFunction 周期模型

Dcm 是纯轮询模块，没有自己的任务：`Dcm_MainFunction()`（如 5～10ms 周期）推动内部状态机走一步。DSL 在 IDLE→RX→PROCESSING→TX 各态间推进，DSD 在请求完整后的那个周期完成查表分发；DSP 若同步处理，同周期就出结果；若操作耗时（Flash 擦除、EEPROM 写），DSP 返回 `DCM_E_PENDING`，**DSL** 在 P2 到期前自动发 `7F SID 78`（RCRRP）挂起，之后每过一个 P2* 窗口可再补 `0x78`，直到结果就绪。**所有定时的粒度都是 MainFunction 周期**——P2 配 50ms 而主函数 20ms，实际响应时刻永远偏在 20ms 网格上。

![Dcm服务分发调用链](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch08-2.svg)

> 图：展示 CanTp 收到请求后经 Dcm 三任务（Rx/Worker/Tx）与状态门禁分派至 Dcm_SvcXX 的完整调用链（来源：[《AutoSAR CP开发学习资料》第8章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-8-章-诊断)）

### 三类静态表

Dcm 的"智能"全部来自配置期生成的静态表，运行时只查表不解释：

| 表 | 顶层容器 | 回答的问题 | 谁在查 |
|---|---|---|---|
| 协议表 | DcmDslProtocolRow | 用哪套协议（OBD/UDS on CAN/DoIP）、同一 `DcmDslConnection` 下物理/功能寻址 `DcmDslProtocolRx`、缓冲、P2 调整量、引用哪张 `DcmDsdServiceTable` | DSL |
| 会话表 | DcmDspSessionRow | 有哪些会话（0x01/0x02/0x03）及每会话的 `P2ServerMax`/`P2*ServerMax`；服务/子服务/DID 引用该会话 | DSD / DSP |
| 安全表 | DcmDspSecurityRow | 有哪些安全等级（0x01/0x02…对应锁 1/锁 2），seed/key 算法、错误尝试次数与延时惩罚 | DSD/DSP/DSL |

会话表与安全表的逐项配置见 [03-会话与安全配置](03-会话与安全配置.md)；服务/DID 条目见 [02-DID路由](02-DID路由.md)。

## 配置层

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| DcmDslProtocolRow / DcmDslConnection | 一套协议实例及其连接：协议类型+寻址 `DcmDslProtocolRx`（物理与功能寻址挂在同一连接下共享 `DcmDslProtocolSIDTable`）+缓冲+服务表引用 | 每协议 1 行，物理+功能 RxPDU 同挂该连接 | 漏配功能寻址 `DcmDslProtocolRx` 或单独拆出协议行且关联了漏配服务表，导致功能寻址无响应 |
| DcmDslProtocolRxBufferId/TxBufferId | 协议行绑定的 DSL 收/发缓冲 | 缓冲容量 128～4095 字节 | 缓冲小于最大多帧响应→FF 阶段就被拒；多个协议行共用小缓冲互相踩 |
| DcmDspSessionRow>DcmDspSessionP2ServerMax | 按会话配置的非扩展定时 P2Server（`DcmDslProtocolRow` 仅含协议调整量 `DcmTimStrP2ServerAdjust`） | 50ms（OEM 常见 25～100ms） | 忘了与 MainFunction 周期匹配，配置值永远达不到 |
| DcmDspSessionRow>DcmDspSessionP2StarServerMax | 按会话配置的 0x78 后扩展定时 P2*Server（`DcmDslProtocolRow` 仅含 `DcmTimStrP2StarServerAdjust`） | 5000ms（典型 5000/10000） | 与 OEM 规范不一致：诊断仪侧计时先到，报 P2 超时 |
| S3Server（ISO 14229-2 / SWS 常量） | 非默认会话空闲保活窗（DSL 监督；非 `DcmDslProtocolRow` 标准参数） | 5000ms（协议固定常量） | 两次请求空闲间隔超 5s 或未发 `3E 80` 时 ECU 跌回默认会话 |
| DcmDsdServiceTable / DcmDsdService / DcmDsdSubService | DSD 服务表：SID+子服务+会话/安全引用 | 22/2E/19/14/31/27/10 各一容器 | 只配了 SID 没挂子服务：22 可用但 `19 02` 回 `0x12`（`subFunctionNotSupported`） |
| DcmDspSessionRow | 会话定义：ID（0x01/0x02/0x03） | 3 行（默认/编程/扩展） | 少配编程会话：Bootloader 刷写前 10 02 直接被拒 |
| DcmGeneral>DcmMainFunctionPeriod | 主函数周期声明 | 5～10ms | 声明值与 OS 任务实际周期不一致→定时全部失真 |
| DcmDslBuffer（每个） | 缓冲容量字节数 | 见上 | 容量算成了"帧长"而非"报文长"，8 字节思维配诊断栈 |

![Dcm功能寻址预处理转发](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch16-66.png)

> 图：代码实证在 ServiceRequestSupplierNotification_Indication 中识别功能寻址并调用 PduR_CddTransmit 转发至目标总线（来源：[《AutoSAR CP开发学习资料》第16章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-16-章-诊断报文路由配置)）

## 易错点与陷阱

1. **现象：多帧请求收不全、FF 后无响应。原因：DSL Rx 缓冲小于请求总长（如 2E 长写）。对策：按本项目最大诊断报文（含 19 04 快照、2E 大 DID）核容，留余量。**
2. **现象：P2 明明配了 50ms，CANoe 里量到 60～70ms。原因：MainFunction 周期 20ms，定时被量化；且 DSD 查表在"下一周期"才执行。对策：P2 目标值 ≥ 2×主函数周期；对齐 OS 任务周期与 DcmMainFunctionPeriod 声明。**
3. **现象：功能寻址发 22 全车无响应，物理寻址正常。原因：物理与功能寻址虽应挂在同一 `DcmDslProtocolRow → DcmDslConnection` 的多条 `DcmDslProtocolRx` 下（共享服务表），但常漏配功能寻址 `DcmDslProtocolRx`、或错误拆成独立协议行并引用了漏配服务表的 `DcmDsdServiceTable`，或该服务/DID 禁止功能寻址。对策：核对 `DcmDslConnection` 下物理/功能 `DcmDslProtocolRx` 与 `DcmDslProtocolSIDTable` 引用。**
4. **现象：扩展会话里切完一次请求或刚做完耗时操作，随后发 2E 偶发失败回 0x7F。原因：注意按 ISO 14229-2 与 `[SWS_Dcm_00141]`，诊断请求从 `StartOfReception` 开始接收起 `S3Server` 立即停止计时，直至最终响应 `TxConfirmation` 完成后才重启，因此长操作期间（只要 `0x78` 持续维系 P2*）S3 不会超时；真正导致回落的原因是“上一条响应完成后到下一条请求到达前”的空闲间隔超过了 5s（或诊断仪未发 `3E 80` 保活）。对策：核对诊断脚本两条请求间空闲间隔，长间隔前加周期 `3E 80`。**
5. **现象：换了一家供应商的 Dcm，同样的配置 P2 行为不同。原因：不同实现 P2 起算点口径不同（从收完请求 vs 从 DSD 分发）。对策：集成验收用示波器/CANoe 统计量测，不纸上谈兵。**
6. **现象：0x78 挂起后再无下文，诊断仪超时。原因：DSP 异步操作完成回调没把结果送回 DSD（应用侧没实现 Poll/结果通知），DSD 永远等不到。对策：检查 DSP 服务实现模板里 Pending→Result 的通知路径，联调用例必须覆盖长服务。**

![PBS下Dcm接收放行与响应拦截链](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch05-23.svg)

> 图：代码级实证 ComM 处于 SILENT_COMMUNICATION（PBS）时 Dcm_NetStartOfReception 放行但 Dcm_NetTransmitUsdtResponse 因 TX_EN=0 拦截响应（来源：[《AutoSAR CP开发学习资料》第5章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-5-章-网络管理)）

## 面试高频题

- **Q：DSL/DSD/DSP 各自的职责边界？**
  A：DSL 管协议与连接——收发缓冲、协议鉴定、S3/P2/P2* 定时、安全延时；DSD 管门禁与分发——查会话表安全表、格式检查、调 DSP、决定 NRC；DSP 管服务语义——DID 读写、例程、转 Dem。一句话：DSL 收发、DSD 查表、DSP 干活。
- **Q：一个 22 请求的 NRC 0x31/0x7F/0x33 分别产生在哪一层？规范里的 0x7E/0x7F 有什么区别？**
  A：跨层分工：**DSD** 只管 SID 与子功能门禁——`0x7F` 表示整个**服务**在当前会话不支持（其他会话支持）、`0x7E` 表示**子功能**在当前会话不支持（其他会话支持；全会话不支持分别是 `0x11` 与 `0x12`），`0x22` 无子功能故不会产生 `0x7E`；**DSP（`DcmDspDid`）** 负责 DID 级校验——DID 不存在或当前会话不支持均回 `0x31`，安全等级不足回 `0x33`。DSL 只在缓冲/定时失败时兜底（如 `0x78` 定时监督与 `0x21`/`0x22` 忙/时机）。
- **Q：Dcm 为什么必须是周期轮询的？P2 精度和 MainFunction 周期什么关系？**
  A：AUTOSAR 服务栈约定无自循环、由 OS 任务驱动；Dcm 状态机每次 MainFunction 推进一步，所有定时（P2/S3/延时）的分辨率=主函数周期。P2 实际值 = 配置值向上取整到主函数周期网格，再加任务抖动。
- **Q：DSL 的 Tx 缓冲和 DSP 用的缓冲是什么关系？**
  A：DSL 缓冲是协议级整报文容器（按最大多帧报文分配，CanTp 从这里分段搬运）；DSP 处理时把各 DID 数据组织进响应（可看作往 DSL Tx 缓冲/服务级工作区拼装）。容量计算口径不同：前者按协议最大长度，后者按单服务响应长度。

## 延伸

- [02-DID路由](02-DID路由.md)：DSP 里最大的一摊——DID 到数据源的三通道映射；
- [03-会话与安全配置](03-会话与安全配置.md)：会话表/安全表逐项展开与 S3/P2/P2* 时序；
- [从诊断仪的一次连接说起](../../00-入门导读/01-从诊断仪的一次连接说起-诊断全景.md)：三层图在整个诊断链路里的位置；
- [01-CanTp分段15765-2](../../../05-汽车网络通讯/2-L2进阶/传输层/01-CanTp分段15765-2.md)：DSL 收发缓冲的"另一头"——多帧搬运工；
- [通讯服务栈](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/README.md)：Dcm 在服务栈里与 PduR/Com 的邻居关系。

---

维护约定：笔记命名 `序号-主题.md`；真实截图放 `_images/`；流程/时序/状态/架构图统一以静态 SVG 存于本区 `_assets/svg/`（PlantUML 源码存 `_assets/puml/`），规范见 [图表规范与模板](../../../00-总览/图表规范与模板.md)。
