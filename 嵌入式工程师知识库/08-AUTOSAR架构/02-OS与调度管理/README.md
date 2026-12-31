# 02-OS与调度管理

> 上级目录：[08-AUTOSAR架构](../README.md)

## 笔记清单

| 序号 | 笔记 | 等级 | 一句话定位 |
| :---: | --- | :---: | --- |
| 01 | [01-OS-任务与调度](01-OS-任务与调度.md) | L2 | 任务四状态机 + 优先级抢占调度是整栋 BSW 大楼的地基——所有 MainFunction 周期、事件等待、中断后重调度，都跑在这套 OSEK 血统的机制上。 |
| 02 | [02-OS-事件与资源](02-OS-事件与资源.md) | L2 | 事件给扩展任务"睡觉等活儿"的能力，资源用优先级天花板给共享数据"上锁不反转"的秩序——一静一动，撑起 OS 的同步世界。 |
| 03 | [03-OS-Alarm与ScheduleTable](03-OS-Alarm与ScheduleTable.md) | L2 | OS 里所有"按时间干活"的活儿都由 Counter 驱动——Alarm 是单点定时器，ScheduleTable 是带相位的时序脚本，RTE 的周期采样、任务激活全靠它们。 |
| 04 | [04-OS-Hook](04-OS-Hook.md) | L2 | Hook 是 OS 留给集成者的"官方后门"——在 OSEK 五种标准 Hook（启动、停机、切入、切出、错误）基础上，AUTOSAR OS SC2～SC4 还引入了核心安全钩子 `ProtectionHook` … |
| 05 | [05-OS-多核OS](05-OS-多核OS.md) | L2→L3 | 多核 OS 的核心只有三件事——核各自跑一份调度器（任务静态绑定不迁移）、核间互斥换 SpinLock（短平快）、跨核数据走 IOC（OS 内建的基于共享缓冲拷贝与互斥保护的跨核通信通道）。 |
| 06 | [06-SchM调度表](06-SchM调度表.md) | L2 | 讲透 AUTOSAR OS 的 ScheduleTable——一张在时间轴上摆好 expiry point 的"节目单"：duration 与周期、expiry point 如何联动 Task/Event、隐式/显… |
| 07 | [07-Runnable到Task映射](07-Runnable到Task映射.md) | L2 | 讲清 RTE 如何把 SWC 的 Runnable 映射进 Os Task——周期/事件/模式切换三类触发、映射配置长什么样、OS-Application 与核心绑定、同 Task 内顺序执行语义，最后完整走查一个… |
