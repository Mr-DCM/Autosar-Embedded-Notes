# 01-Det

> 一句话定位：Det 是开发期的"BSW 错误黑匣子"——各模块 API 一发现参数/状态不对就 Det_ReportError 上报，调试器断点或串口打印即抓现行，量产一个编译开关裁成零开销。
> 等级：L1→L2 ｜ 前置：[AUTOSAR第一课-一座城的分区图](../../../00-入门导读/01-AUTOSAR第一课-一座城的分区图.md)

## 原理

### Det 的定位：开发期错误追踪

Det（Default Error Tracer）不做存储、不做诊断、不通知任何人——它只是全栈统一的**错误上报汇聚点**。BSW 模块的 API 入口检查失败时（参数非法、状态机不符、初始化未做），调用：

```c
Std_ReturnType Det_ReportError(uint16 ModuleId, uint8 InstanceId,
                               uint8 ApiId, uint8 ErrorId);
```

四个参数一次说清：**哪个模块（ModuleId）、哪个实例（InstanceId）、哪个 API（ApiId）、什么错（ErrorId）**。错误码语义在各模块 SWS 的错误表里定义（如 `CANIF_E_PARAM_POINTER`）。

![Det：开发错误上报的汇聚与出口](../../../_assets/svg/系统服务栈-Det与Dlt-01-Det-01.svg)

### 与 Dem 的区别：两个"报错"别再混

| 维度 | Det（开发错误追踪） | Dem（诊断事件管理） |
|---|---|---|
| 抓什么 | **开发期错误**：参数错、时序错、状态机错（集成 bug） | **运行期故障**：传感器失效、通讯丢失、过压（产品故障） |
| 谁上报 | BSW 模块 API 入口检查 | 应用/BSW 按故障逻辑主动报 |
| 去哪里 | 调试器/串口/计数器（给开发者） | DTC 存储、UDS 19 服务（给售后/诊断仪） |
| 生命周期 | 开发期开、量产裁 | 量产必须保留 |
| 典型条目 | `DET_E_PARAM_POINTER` | `U0100 CAN 通讯丢失` |
| 是否存储 | 不存（或仅计数） | 存 NvM（快照/老化/里程） |

一句直觉：**Det 抓"代码写错了"，Dem 记"车坏了"**。

> [!TIP]
> **AUTOSAR R4.3+ 三类错误细分（面试加分项）**：Det 不止 `Det_ReportError`（开发错误，量产通过 `<Module>DevErrorDetect = STD_OFF` 编掉）；R4.3+ 还新增了 **`Det_ReportRuntimeError`**（运行期偶发异常，如队列满/Rx 溢出，量产常保留计数或轻量回调）和 **`Det_ReportTransientFault`**（瞬态硬件干扰，如 Flash/通信校验瞬时故障），三者共用 `ModuleId/InstanceId/ApiId/ErrorId` 四元组签名但量产裁剪策略不同。

## 详解

### 开发期：两种抓现行的方法

**方法一：调试器断点（最直接）**

在 Det_ReportError（或集成的 Hook 函数）下断点，触发即停下——看调用栈直接回到出错现场：

```c
/* 集成层：把断点下在真正干活的钩子上（DetNotification > DetErrorHook） */
Std_ReturnType Det_ErrorHook(uint16 mid, uint8 iid, uint8 api, uint8 err)
{
    /* 空函数，纯断点锚点 */
    volatile uint16 trap = mid;  /* 看变量防被优化 */
    (void)iid; (void)api; (void)err; (void)trap;
    return E_OK;
}

Std_ReturnType Det_ReportError(uint16 ModuleId, uint8 InstanceId,
                               uint8 ApiId, uint8 ErrorId)
{
    return Det_ErrorHook(ModuleId, InstanceId, ApiId, ErrorId);
}
```

**方法二：串口打印集成（无调试器/路试场景）**

把四个 ID 转成一条 trace 文本走串口（或 Dlt，见 [02-Dlt](02-Dlt.md)）：

```c
Std_ReturnType Det_ErrorHook(uint16 mid, uint8 iid, uint8 api, uint8 err)
{
    (void)printf("[DET] M=%03u I=%u API=%03u E=%03u\n",
                 mid, iid, api, err);   /* 映射表把 ID 翻成名字更佳 */
    return E_OK;
}
```

路试/台架联调时 Det 消息随日志流出来，配合时间戳还原"哪个调用在什么时序下被拒"——比事后猜调用序高效得多。

### 量产裁剪：零开销

- **模块级预处理裁（真正零开销的关键）**：将各 BSW 模块的 `<Module>DevErrorDetect` 配为 `STD_OFF` 后，调用方内部的 `if (Ptr == NULL_PTR) { Det_ReportError(...); }` 判断分支会在预处理阶段被整段剔除——既省下 Flash 体积，也消除了每次 API 入口的指针/状态检查开销；
- **Det 侧接收开关**：若仅关闭 Det 模块自身开关（厂商开关如 `DetEnableDet = FALSE`）却忘了关各模块的 `DevErrorDetect`，调用方仍会白跑参数检查再跳进一个空壳 `Det_ReportError`，无法实现真正的零开销；
- **运行期留计数折中**：量产版通常保留全局错误计数器或环形缓冲区（仅记录 `Det_ReportRuntimeError` 或关键错误计数），用于售后或路试复盘“历史上是否命中过某异常”，CPU 开销极低。

> [!CAUTION]
> **严禁在 `Det_ErrorHook` 中执行阻塞或重负载操作**：不要在 Hook 里直接刷阻塞串口 `printf`、写 Flash/NvM 或加长锁——这会彻底扭曲调用出错时的现场时序，导致“一开 Det 时序类 Bug 反而消失或加重”；规范做法是仅置位原子标志、写入无锁环形缓冲或触发调试器断点。

典型配置梯度：Debug 版（全模块 `DevErrorDetect` 开 + Hook 打印/Dlt 转发）→ 台架版（关键模块开 + 计数）→ 量产版（`DevErrorDetect` 全关，仅留 `RuntimeError` 计数）。

## 配置层

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| `DetGeneral`（`DetForwardToDlt` / 厂商 `DetEnableDet`） | Det 模块开关与向 Dlt 转发开关 | 开发 TRUE / 量产关闭 | 量产忘关各模块检测：白耗 CPU（每 API 都检查） |
| `DetNotification`（`DetErrorHook`） | 错误回调（断点/打印/转发锚点） | 集成实现 | 钩子里做重活：把 API 调用时序拖变形 |
| 各模块 `<Module>DevErrorDetect`（如 `CanIfPublicDevErrorDetect`） | 模块级开发错误检测开关 | 关键模块开 | 全模块全开：CPU 被检查吃掉几个百分点 |
| ModuleId 分配表 | 模块编号（Det 分配） | 按 AUTOSAR 规范表 | 自研模块乱占号，日志翻译错位 |
| 打印映射表 | ID→名字翻译 | 数组/脚本生成 | 只打数字没映射：现场对着 SWS 查表抓瞎 |
| 量产计数模式 | 计数器替代上报 | 常开 | 计数器无溢出保护：诊断读数失真 |

## 易错点与陷阱

1. **把 Det 当故障存储用**：想从 Det 里读"DTC"——它不存储不诊断，产品故障必须走 Dem/UDS；Det 只服务开发过程。
2. **量产忘裁**：DetEnable 和全模块 DetDevErrorDetect 都开着，每个 API 调用多一轮参数检查，CPU 白烧、时序变慢，还可能引发新的时序问题；量产配置评审单列此项。
3. **钩子里做重活**：在 Det 回调里刷屏 printf/写 Flash，把出错现场后的时序完全改变——问题"一挂断点就消失"；钩子只置标志/环形缓冲。
4. **只打数字不打名字**：现场拿到一串 ID 没有映射表，查错效率暴跌；维护 ID→名字映射（生成脚本随配置发布）。
5. **跨核 Det 汇聚无序**：多核各自上报，日志时间线交错难读；按核打标签或分通道输出。
6. **Det 报错但没人看**：台架日志里 Det 消息常年堆积无人分析，真正要紧的参数错被噪声淹没；每日构建日志扫描 Det 计数列为质量门禁。

## 面试高频题

**Q1：Det 和 Dem 的区别？**

<details>
<summary>点击展开参考答案与解析</summary>

Det 抓开发期错误（BSW API 参数/状态检查失败，面向开发者，量产通常编译裁剪）；Dem 管运行期故障（产品级 DTC 存储、UDS `0x19` 读取、快照与老化计数，量产必须保留）。一句话总结：Det 抓“代码写错了”，Dem 记“车坏了”。

</details>

**Q2：`Det_ReportError` 的四个参数分别是什么？**

<details>
<summary>点击展开参考答案与解析</summary>

依次为 `ModuleId`（哪个模块）、`InstanceId`（哪个硬件/逻辑实例）、`ApiId`（哪个 API 服务）、`ErrorId`（什么具体错误）；错误码的具体语义按 `ModuleId` 查阅对应模块 AUTOSAR SWS 文档中的 Development Errors 表即可精确定位。

</details>

**Q3：量产版 Det 怎么配置才能达到真正的“零开销”？**

<details>
<summary>点击展开参考答案与解析</summary>

核心是关闭**各 BSW 模块**的 `<Module>DevErrorDetect`（设为 `STD_OFF`），而不仅是把 `Det_ReportError` 改成空函数——只有模块侧开关关闭，API 入口的 `if` 合法性判断分支才会连同上报调用一起被预处理器剥离，实现 Flash 与 CPU 零开销。若需保留售后观测，可仅对 `Det_ReportRuntimeError` 保留轻量计数器。

</details>

**Q4：开发期怎么高效利用 Det 定位时序或集成类 Bug？**

<details>
<summary>点击展开参考答案与解析</summary>

两种标准姿势：① 在 `Det_ErrorHook` 下调试器断点，一旦命中直接查看 Call Stack，一秒还原“谁在错误状态调了该 API”；② 无调试器路试场景下将 `Det_ErrorHook` 接入无锁环形缓冲或 `Dlt_DetForwardErrorTrace`，配合时间戳在上位机日志时间线上串联上下文时序。

</details>

## 延伸

- [02-Dlt](02-Dlt.md)：Det 出口的日志化与远程抓取；
- [Hook](../Os/04-Hook.md)：ErrorHook 报 OS 错误的同款思路；
- [WdgM 监督实体与checkpoint](../WdgM/01-监督实体与checkpoint.md)：另一类"开发期可观测"机制；
- [AUTOSAR第一课-一座城的分区图](../../../00-入门导读/01-AUTOSAR第一课-一座城的分区图.md)：Det 在服务栈中的位置。
