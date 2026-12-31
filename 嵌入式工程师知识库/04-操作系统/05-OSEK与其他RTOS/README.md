# 05-OSEK与其他RTOS

> 上级目录：[04-操作系统](../README.md)

## 笔记清单

| 序号 | 笔记 | 等级 | 一句话定位 |
| :---: | --- | :---: | --- |
| 01 | [01-OSEK内核](01-OSEK内核.md) | L2 | 汽车工业给"单核 MCU 上的硬实时"定下的静态内核标准——固定优先级抢占 + 资源天花板 + Alarm/Counter 模型，一切编译期定死，是 AUTOSAR OS 的直系祖先。 |
| 02 | [02-AUTOSAR-OS扩展](02-AUTOSAR-OS扩展.md) | L2 | AUTOSAR OS = OSEK 内核 + 四件新行李——ScheduleTable、OS-Application 分区、多核 SpinLock/IOC、多源 Counter，把 90 年代的静态内核标准升级到多… |
| 03 | [03-商业实现对比](03-商业实现对比.md) | L2 | OSEK/AUTOSAR OS 是一份规范文本，EB tresos、Vector MICROSAR、ETAS RTA-CAR 各自把它做成商品——内核语义跟着标准走、大同小异，真正决定日常体验与选型的是工具链、认证… |
| 04 | [04-RTX概览](04-RTX概览.md) | L1→L2 | ARM 官方参考实现级 RTOS——随 Keil MDK 发行、Apache 2.0 开源、CMSIS-RTOS2 API 的参考实现，学 Cortex-M 生态绕不开的"官方示范答案"；对 AUTOSAR 工程师… |
| 05 | [05-RT-Thread概览](05-RT-Thread概览.md) | L2 | 国产开源 RTOS 的事实标准——内核中规中矩，真正的护城河是"设备驱动框架 + 软件包仓库 + 中文社区"这一整层生态；对 AUTOSAR 工程师的价值是看懂"一个嵌入式 OS 生态是怎么长出来的"。 |
| 06 | [06-VxWorks概览](06-VxWorks概览.md) | L2→L3 | Wind River 的商业闭源 RTOS，高端工控/航天/网络设备里的重炮——Wind 内核 + 完整 POSIX + 成熟工具链（Workbench），授权昂贵；汽车主线不在它身上，仪表/座舱偶见，认门牌即可。 |
