# 06-CanDrv与LinDrv

> 上级目录：[05-MCAL与外设驱动](../README.md)

## 笔记清单

| 序号 | 笔记 | 等级 | 一句话定位 |
| :---: | --- | :---: | --- |
| 01 | [01-CanDrv接口契约](01-CanDrv接口契约.md) | L2 | 把 CanDrv 与 CanIf 之间"服务下行、回调上行"的双向契约列成账本，讲透 Hth/Hoh 硬件对象与 CAN_BUSY 的来龙去脉——CAN 配置岗位的日常语言。 |
| 02 | [02-LinDrv接口契约](02-LinDrv接口契约.md) | L2 | 理清 LinDrv 的帧头/响应两段式世界、LinIf 的调度表确认回调，以及 M2A/A2M 报文方向——LIN 配置岗日常最易含糊的一页账。 |
| 03 | [03-与CanIf-LinIf集成](03-与CanIf-LinIf集成.md) | L2 | 把"一帧 CAN 从 Com 到总线的全链路时序"、"控制器三态状态机"和"Can_Init→CanIf_Init→STARTED 的铁律顺序"钉成一张挂墙图。 |
| 04 | [04-中断与轮询模式](04-中断与轮询模式.md) | L2 | 搞清 CanDrv/LinDrv 的 TX/RX/BusOff 事件走中断还是走 MainFunction 轮询、时间片怎么排、中断配置从哪生成——最后一张把通讯栈"跑起来"的机制图。 |
