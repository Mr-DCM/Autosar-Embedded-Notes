# 07-诊断与标定

> 上级目录：[嵌入式工程师知识库](../README.md)

## 定位

**主业深挖区**：围绕车规诊断与标定工程全链路——UDS 每服务一档（SID10～SID37）与 OBD 法规、Dcm/Dem 配置体系、DID/RID 与 ODX/CDD 数据库、XCP 标定测量，以及双分区 Bootloader 刷写原理。

## 专题目录导航

| 专题 | 篇数 | 难度覆盖 | 涵盖主题 |
| --- | :---: | :---: | --- |
| [00-入门导读](00-入门导读/README.md) | 1 | L1 | 从诊断仪的一次连接说起-诊断全景 |
| [01-UDS与OBD协议](01-UDS与OBD协议/README.md) | 12 | L1～L3 | 服务总览、OBD法规与模式、会话控制、ECU复位 等 |
| [02-Dcm配置](02-Dcm配置/README.md) | 3 | L2 | DSL-DSD-DSP分层、DID路由、会话与安全配置 |
| [03-Dem配置](03-Dem配置/README.md) | 4 | L2 | 事件与DTC、冻结帧、老化与操作循环、Dem与Dcm联动 |
| [04-诊断数据与DID-RID](04-诊断数据与DID-RID/README.md) | 4 | L2 | 命名与字节序规范、设计模板、ODX、CDD与CANdela |
| [05-XCP与标定](05-XCP与标定/README.md) | 3 | L2 | XCP-on-CAN、A2L文件、CANape实操 |
| [06-Bootloader](06-Bootloader/README.md) | 4 | L2～L3 | 刷写流程总览、34-37实现细节、双分区与回滚、Fls依赖 |

## 按难度爬坡路线（L1 → L2 → L3）

- **入门导读**：[01-从诊断仪的一次连接说起-诊断全景](00-入门导读/01-从诊断仪的一次连接说起-诊断全景.md)
- **L1 基础（5 篇）**：[01-服务总览](01-UDS与OBD协议/01-服务总览.md) · [12-OBD法规与模式](01-UDS与OBD协议/12-OBD法规与模式.md) · [SID10-会话控制](01-UDS与OBD协议/SID10-会话控制.md) · [SID11-ECU复位](01-UDS与OBD协议/SID11-ECU复位.md) · [SID22-读DID](01-UDS与OBD协议/SID22-读DID.md)
- **L2 进阶（25 篇）**：[SID14-清DTC](01-UDS与OBD协议/SID14-清DTC.md) · [SID19-读DTC](01-UDS与OBD协议/SID19-读DTC.md) · [SID27-安全访问](01-UDS与OBD协议/SID27-安全访问.md) · [SID29-认证](01-UDS与OBD协议/SID29-认证.md) · [SID2E-写DID](01-UDS与OBD协议/SID2E-写DID.md) · [SID31-例程控制](01-UDS与OBD协议/SID31-例程控制.md) · [SID34-37-刷写下载](01-UDS与OBD协议/SID34-37-刷写下载.md) · [01-DSL-DSD-DSP分层](02-Dcm配置/01-DSL-DSD-DSP分层.md) · [02-DID路由](02-Dcm配置/02-DID路由.md) · [03-会话与安全配置](02-Dcm配置/03-会话与安全配置.md) · [01-事件与DTC](03-Dem配置/01-事件与DTC.md) · [02-冻结帧](03-Dem配置/02-冻结帧.md) · [03-老化与操作循环](03-Dem配置/03-老化与操作循环.md) · [04-Dem与Dcm联动](03-Dem配置/04-Dem与Dcm联动.md) · [01-命名与字节序规范](04-诊断数据与DID-RID/01-命名与字节序规范.md) · [02-设计模板](04-诊断数据与DID-RID/02-设计模板.md) · [03-ODX](04-诊断数据与DID-RID/03-ODX.md) · [04-CDD与CANdela](04-诊断数据与DID-RID/04-CDD与CANdela.md) · [01-XCP-on-CAN](05-XCP与标定/01-XCP-on-CAN.md) · [02-A2L文件](05-XCP与标定/02-A2L文件.md) · [03-CANape实操](05-XCP与标定/03-CANape实操.md) · [01-刷写流程总览](06-Bootloader/01-刷写流程总览.md) · [02-34-37实现细节](06-Bootloader/02-34-37实现细节.md) · [03-双分区与回滚](06-Bootloader/03-双分区与回滚.md) · [04-Fls依赖](06-Bootloader/04-Fls依赖.md)
- **L3 高级**：本域高阶工程实践已融入上述 `L2→L3` 进阶篇，不单设深水区。

---

维护约定：笔记命名 `序号-主题.md`；架构/流程/电路图以静态 SVG 存于本区 `_assets/svg/`（3D 剖面 PNG 存 `_assets/png/`），规范见 [图表规范与模板](../00-总览/图表规范与模板.md)。
