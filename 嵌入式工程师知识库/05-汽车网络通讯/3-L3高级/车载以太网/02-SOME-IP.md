# 02-SOME-IP

> 一句话定位：SOME/IP 是把"函数调用"搬上车载以太网的中间件协议——服务提供方 Offer、需求方 Subscribe、事件按需推送，取代了 CAN 世界"无脑周期广播一切"的粗放模式。
> 等级：L2→L3 ｜ 前置：[01-100BASE-T1](01-100BASE-T1.md)

## 太长不看

> - 人话直觉：CAN 信号是小区广播喇叭（不管你听不听，每 100ms 喊一遍）；SOME/IP 是外卖（下单才做、订阅才送、还能问"答不答应"）；
> - 本篇解决：面向服务到底换了什么、SOME/IP 报文头长什么样、SD 三剑客（Offer/Find/Subscribe）如何把服务接起来；
> - 赶时间记住：①服务=方法(可请求响应)+事件(订阅后推送)+字段(读写通知)，接口用 ServiceID/MethodID/EventID 编址；②SOME/IP-SD 统一使用端口 **30490**（`FindService`/周期 `OfferService` 走 UDP 多播，`SubscribeEventgroup`/`Ack` 走 UDP 单播），通过 Offer/Find/Subscribe 建链；③Session ID 与持续置 1 的 Reboot 标志防"重启后旧会话污染"。

## 原理

面向信号 vs 面向服务，一张表说清范式差异，其余都是工程细节：

| 维度 | 经典信号通信（CAN/Com） | 服务通信（SOME/IP） |
|---|---|---|
| 通信触发 | 周期广播为主，变化也广播 | 请求-响应、订阅-推送按需 |
| 耦合关系 | 矩阵写死：谁收什么信号 | 运行时发现+订阅：服务实例在线才通 |
| 数据形态 | 定长 bit 位排布 | 序列化结构（SOME/IP 序列化负载 / TLV），可扩展 |
| 交互模式 | 只有"发"和"收" | 方法调用（有响应）、事件通知、字段读写 |
| 带宽使用 | 不需要也在发 | 没订阅就不发 |
| 典型载体 | CAN/FD + Com/PduR | 以太网 + TCP/UDP + SOME/IP 栈 |

服务发现与订阅建立的时序：

![SOME/IP-SD：Offer → Find → Subscribe → 事件推送](../../_assets/svg/车载以太网-02-SOME-IP-01.svg)

## 详解

### SOME/IP 报文头速览

| 字段 | 长度 | 含义 |
|---|---|---|
| Message ID | 4B | = Service ID(2B，服务) + Method ID(2B，方法/事件；最高位 0=方法、1=事件) |
| Length | 4B | 从 Request ID 起到报文尾的总长度 |
| Request ID | 4B | = Client ID(2B) + Session ID(2B)；区分"谁的哪次请求"，响应对号入座 |
| Protocol Version | 1B | 协议版本（0x01） |
| Interface Version | 1B | 服务接口版本——版本不匹配直接拒 |
| Message Type | 1B | 0x00 请求 / 0x01 无返回请求(发后不管) / 0x02 通知 / 0x80 响应 / 0x81 错误 |
| Return Code | 1B | 成功/服务错误码（请求方向填 0x00） |

头部 16 字节后跟序列化负载（常用 SOME/IP/TP 处理超 UDP MTU 的大报文分段）。三个工程抓手：**Message ID 是路由钥匙**（TCP/IP 栈按它分派给服务实例）、**Session ID 单调递增**（新旧会话判别）、**Interface Version 是兼容性闸门**。

> [!TIP]
> **SOME/IP 头部速算防错**：`Length` 字段是从 `Request ID` 起始一直算到报文末尾的总字节数（即 **`Length = 8 + Payload字节数`**，空负载最小为 `8`）；同时在 `Message ID` 里看 `Method ID` 最高 bit（`bit15 == 0` 为 Method、`bit15 == 1` 为 Event/Notification），抓包时一眼能分清请求与推送。

### SD（Service Discovery）协议直觉

- 载体：统一使用端口 **30490**（`FindService` 与周期 `OfferService` 走 UDP 多播，对 `FindService` 的应答 `OfferService` 可单播；`SubscribeEventgroup` 与 `SubscribeEventgroupAck` **必须走 UDP 单播**）；报文体 = 若干 16 字节 **Entry**（含 Type、Service/Instance ID、**24-bit TTL**、Eventgroup ID 等） + 若干 **Option**（仅承载 IPv4/IPv6 Endpoint、Multicast、Configuration、Load Balancing 等）；
- Offer：服务端周期多播"我有服务 X，地址端口在这，TTL 3 秒"——TTL 过期没续租即视为下线（软状态，不需要显式"下线报文"）；
- Find：客户端冷启动后主动问"谁有服务 X"，避免干等 Offer 周期；
- Subscribe：客户端通过 **UDP 单播** 订阅事件组（eventgroup），服务端单播 Ack 后才开始推事件（Event Notification `0x02` 的 `Client ID` 固定填 `0x0000`）——**没订阅就没有流量**，这是与 CAN 广播最大的行为差异；
- Reboot 机制：按 `PRS_SOMEIPSD_00256/00257`，节点重启后**所有后续 SD 报文**的 Reboot 标志均须置 **`1`**，直到 16 位 Session ID 从 `0xFFFF` 回绕到 `0x0001` 时才清为 **`0`**（不可仅首个报文置 1，防 UDP 丢包漏检）；对端检测到“Reboot 0→1”或“Reboot=1 且新 Session ID ≤ 旧 Session ID”即清空旧会话/旧订阅，防“幽灵会话”。

### 排障直觉（借 CANoe 思维迁移）

以太网侧的"trace"= 抓包（Wireshark 自带 SOME/IP-SD 解析）：故障三板斧——①Offer 在不在（服务端没起来/多播路由不通）；②Subscribe 有没有 Ack（版本不匹配/权限拒绝）；③事件帧 RequestID/Session 是否对得上（旧会话残留）。与 CAN 侧"先看总线有没有这帧"完全同构。

## 配置层

AUTOSAR CP 里 SOME/IP 由服务发现 **`Sd`**（Service Discovery）、序列化 **`SomeIpXf`**（SOME/IP Transformer）、Socket 适配 **`SoAd`** 与数据面 **`LdCom`** / **`SomeIpTp`**（底层接 `TcpIp`/`EthIf`/`Eth`）协同承担，点到即止列关键项：

| 配置项 | 所在模块 | 含义 | 典型值 | 易错点 |
|---|---|---|---|---|
| Service/Instance/Method ID | 服务定义(ARXML) | 编址三件套 | OEM 服务清单 | 两端版本不一致→请求无人认领 |
| 多播地址与端口 | SoAd/SD | SD 通信参数 | 224.x.x.x:30490 | 交换机 IGMP 配置缺失→多播不通 |
| Offer 初始延迟/周期 | SD | 上线节奏 | 随机退避+1s 级周期 | 全网同时 Offer→风暴 |
| TTL | SD | 软状态租期 | 3s | TTL < 重申周期→服务频繁"假下线" |
| 订阅超时/重试 | 客户端 SD | 无 Ack 的处理 | 秒级 | 重试过猛放大风暴 |
| SOME/IP-TP 使能 | SomeIpTp | 大报文 UDP 分段 | MTU 1500 内尽量不用 | 忘配→超 MTU 报文被丢 |

> [!WARNING]
> **多播不通与 TTL 震荡两大致命参数**：在车载交换机开启 VLAN / IGMP Snooping 的网络里，如果缺少 IGMP Querier 或多播静态转发表，SD 的 `OfferService` / `FindService` 根本过不了交换机；同时 `TTL` 必须大于 `Offer 周期 × 允许丢包数`（如 1s 周期配 3s TTL），否则服务会周期性“假下线再重连”。

## 易错点与陷阱

1. **Interface Version 演进踩雷**：服务端升级改了序列化布局但版本号没动，客户端解析错位——版本号与接口变更必须同节奏（服务清单管理）；
2. **多播不通当协议 bug 查**：交换机没开 IGMP Snooping/Querier，SD 多播根本到不了对端；先 ping/抓包验证多播可达性再看栈；
3. **TTL 与续租周期失衡**：续租周期配置大于 TTL，服务周期性"消失再出现"，上层表现为主题间歇断流；
4. **重启后幽灵会话**：没处理 Reboot 标志，客户端沿用旧 Session 订阅，服务端视作无效，事件"订阅了却不来"；
5. **把订阅当矩阵的一次性配置**：服务实例不在（模块没起）时订阅一直失败，上线依赖顺序（先起服务再起客户端）要进启动脚本/状态机。

> [!CAUTION]
> **接口版本与 Reboot 标志红线**：`Interface Version` 属于服务契约闸门——修改序列化字段布局却不升主版本号，会导致对端静默解析出“错位脏数据”；而服务端重启后若未按 `PRS_SOMEIPSD_00256/00257` 将 `Reboot` 标志持续置 `1` 直至 Session ID 回绕，客户端旧订阅不会重建，现象就是“服务明明 Offer 了却永远收不到事件”。

## 面试高频题（先独立思考，再点开核对解析）

**Q1：SOME/IP 与经典 CAN 信号通信的本质区别是什么？**

<details>
<summary>点击展开参考答案与解析</summary>

范式从**“静态矩阵写死的周期广播”**演进为**“运行时发现与按需订阅的面向服务通信（SOA）”**：提供方支持方法请求-响应、事件订阅后按需推送、字段读写与通知；耦合关系由“按固定字节 bit 位绑定”转为“Service/Instance/Method 接口契约 + 序列化负载”，无订阅时零事件流量，代价是引入了 SD 服务发现与会话状态管理。

</details>

**Q2：SOME/IP-SD 的三个核心报文类型与传输方式是什么？**

<details>
<summary>点击展开参考答案与解析</summary>

统一使用 UDP **30490** 端口：① **`OfferService`**：服务端周期多播宣告服务与终点 Endpoint（对 `FindService` 的应答可单播），16 字节 Entry 中含 24-bit TTL 维持软状态；② **`FindService`**：客户端冷启动后多播主动询问服务位置；③ **`SubscribeEventgroup` / `Ack`**：客户端与服务端之间**必须走 UDP 单播**完成事件组订阅与确认。

</details>

**Q3：SOME/IP 报文头里 `Request ID` 由什么组成、为什么需要它？**

<details>
<summary>点击展开参考答案与解析</summary>

`Request ID`（4 字节）= **`Client ID`（2B）+ `Session ID`（2B）**。在并发请求场景下，它让服务端和客户端精确区分“**哪个客户端发起的哪一次调用**”，使方法响应（`0x80`）或错误（`0x81`）能够严格对号入座；对于事件通知（`0x02`），`Client ID` 固定填 `0x0000`。此外，Session ID 单调递增（配合 SD 的 Reboot 标志）用于识别节点重启后的会话失效。

</details>

**Q4：为什么服务端重启时不能只在第一条 SD 报文里把 `Reboot` 标志置 `1`？**

<details>
<summary>点击展开参考答案与解析</summary>

因为 SOME/IP-SD 承载在无连接、不保可靠送达的 UDP 之上，第一条报文一旦丢包，客户端将永远错过重启信号并继续沿用旧订阅状态。因此 `PRS_SOMEIPSD_00256/00257` 规定：节点重启后**所有后续 SD 报文**的 `Reboot` 标志都必须保持 `1`，直到 16 位 `Session ID` 从 `0xFFFF` 回绕到 `0x0001` 时才清为 `0`；对端检测到 `Reboot 0→1` 或 `Reboot=1 且新 Session ID ≤ 旧 Session ID` 即可可靠触发重建订阅。

</details>

## 延伸

- [01-100BASE-T1](01-100BASE-T1.md)：SOME/IP 赖以奔跑的物理层地基；
- [03-DoIP](03-DoIP.md)：同一张以太网上的诊断运输层；
- [03-通讯矩阵ARXML](../../1-L1基础/通讯数据库/03-通讯矩阵ARXML.md)：服务定义（Service/Method ID）同样源于 ARXML 建模；
- [通讯服务栈](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/README.md)：SoAd/LdCom/SomeIpTp 的栈内位置；
- 工程深入场景：联调首日用 Wireshark 过滤 `someip-sd`，确认 Offer/Subscribe/Ack 三段齐全且 TTL 续租正常，再放业务流量——SD 层通了，90% 的"服务不可用"就地消失。

---

维护约定：笔记命名 `序号-主题.md`；真实截图放 `_images/`；流程/时序/状态/架构图统一以静态 SVG 存于本区 `_assets/svg/`（PlantUML 源码存 `_assets/puml/`），规范见 [图表规范与模板](../../../00-总览/图表规范与模板.md)。
