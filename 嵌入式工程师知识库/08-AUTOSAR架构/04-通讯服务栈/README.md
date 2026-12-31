# 04-通讯服务栈

> 上级目录：[08-AUTOSAR架构](../README.md)

## 笔记清单

| 序号 | 笔记 | 等级 | 一句话定位 |
| :---: | --- | :---: | --- |
| 01 | [01-Com](01-Com.md) | L2 | 通讯栈里唯一懂"信号"的一层——应用只管 Com_SendSignal / Com_ReceiveSignal，打包进 I-PDU、按发送模式调度、接收超时监控全归 Com；总线行为"对不对"，十有八九先查 Com… |
| 02 | [02-PduR](02-PduR.md) | L2 | 栈内的邮政分拣中心——一张静态路由表决定每个 PDU 从哪来、到哪去，自己不产生也不修改数据；Com/CanTp/Dcm/CanIf 之间所有转接都查它，配漏一行就单向断流。 |
| 03 | [03-CanSM](03-CanSM.md) | L2 | CAN 通道的模式大管家——把 ComM 的通信模式请求翻译成对 CanIf（控制器）和 CanTrcv（收发器）的操作，并独扛 BusOff 恢复序列；"这条通道为什么不发了"的排障，从它的状态机开始。 |
| 04 | [04-LinSM](04-LinSM.md) | L2 | LIN 网络的模式与调度表管家——由 ComM 通过 `LinSM_RequestComMode` 驱动休眠与唤醒，同时向 BswM/应用提供 `LinSM_ScheduleRequest` 切表接口；LIN 网络… |
| 05 | [05-CanNm-LinNm](05-CanNm-LinNm.md) | L2 | AUTOSAR 里网络管理协议栈的"驱动集成层"——NM 状态机的协议原理（状态定义、超时语义）在 05 区讲透了，本篇只讲它怎么嵌进 BSW：CanNm 的配置项体系、ComM→Nm→CanNm 的请求/指示链，… |
| 06 | [06-CanIf-LinIf](06-CanIf-LinIf.md) | L2 | 通讯栈的"硬件抽象收口层"——把 CanDrv/LinDrv 的多控制器、多硬件对象差异抹平，向上提供统一的 PDU 收发与确认接口；Hoh/Hth 映射、Tx Confirmation 断链这类"配置即死活"的问… |
| 07 | [07-CanTrcv](07-CanTrcv.md) | L2 | CAN 收发器芯片的管理层——把 TJA1145 这类"带 SPI 控制接口和状态机的外设"抽象成 Normal/Standby/Sleep 三档模式与一条唤醒事件上报链；睡眠电流超标、整机唤不醒这两类故障的最后一… |
