# 03-S32K平台

> 上级目录：[02-芯片与体系结构](../README.md)

## 笔记清单

| 序号 | 笔记 | 等级 | 一句话定位 |
| :---: | --- | :---: | --- |
| 01 | [01-内核与资源对比](01-内核与资源对比.md) | L1 | K1（Cortex-M4）与 K3（Cortex-M7）是同门两代——内核代差、安全引擎换代（CSEc→HSE）、触发与引脚架构重构，选型结论直接决定驱动层、信息安全方案与工具链形态。 |
| 02 | [02-SDK与RTD生态对比](02-SDK与RTD生态对比.md) | L1→L2 | K1 时代"裸机 SDK 与 AUTOSAR MCAL 两条平行产品线"，K3 时代合并为 RTD（Real-Time Drivers）一套包——理解这次合并，才能理解为什么 K3 工程里厂商驱动与 MCAL 的边… |
| 03 | [03-时钟-SCG与PCC](03-时钟-SCG与PCC.md) | L1→L2 | SCG（System Clock Generator，系统时钟发生器）负责"造钟"——管振荡器/PLL 与系统时钟域；PCC（Peripheral Clock Control，外设时钟控制）负责"发钟"——每个外设… |
| 04 | [04-时钟-SIM复用配置](04-时钟-SIM复用配置.md) | L1→L2 | SIM（System Integration Module，系统集成模块）在"模块级"做信号路由——外设时钟源分发、触发/输入源选择都归它；而 PORT 模块管"引脚级"复用——谁懂分工，谁就不会在错误的寄存器里找… |
| 05 | [05-存储-FTFC机制](05-存储-FTFC机制.md) | L1→L2 | FTFC 统一管理 Program Flash 与 FlexNVM 的擦、写、保护与读时序——命令靠 FCCOB 寄存器组提交、完成靠 CCIF 标志轮询，擦写期间取指会停摆，是所有"写 Flash 时死机"问题的源头。 |
| 06 | [06-存储-EEE模拟EEPROM](06-存储-EEE模拟EEPROM.md) | L1→L2 | EEE（EEPROM Emulation）把 FlexNVM 的一部分划成备份区、FlexRAM 当缓冲——应用写 RAM 即返回，硬件后台搬进 Data Flash 并做磨损均衡，是 S32K1 独有、K3 已移… |
| 07 | [07-存储-分区与安全](07-存储-分区与安全.md) | L1→L2 | Flash 保护区 + 安全状态位 + 后门密钥 + Mass Erase 解锁，共同回答一个问题——"这颗芯片量产之后，谁能改里面的东西"；EOL（End of Line，产线烧录）顺序错了，代价是整批板子无法返工。 |
| 08 | [08-外设速查表](08-外设速查表.md) | L1→L2 | 一张表看懂 S32K 两代外设的命名、量级与 AUTOSAR MCAL 归属——通道数与频率一律"查 DS"，本表只给"查之前就该知道的事"。 |
