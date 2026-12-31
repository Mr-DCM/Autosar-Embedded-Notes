# 05-TC377平台

> 上级目录：[02-芯片与体系结构](../README.md)

## 笔记清单

| 序号 | 笔记 | 等级 | 一句话定位 |
| :---: | --- | :---: | --- |
| 01 | [01-存储-PFlash与DFlash](01-存储-PFlash与DFlash.md) | L2 | PFlash（程序闪存）放代码与常量、支持片上执行与双 Bank 在线升级；DFlash（数据闪存）放运行参数、被 Fee 用来仿真 EEPROM——两者分工、组织与保护机制完全不同。 |
| 02 | [02-存储-DSRAM-PSPR-DSPR](02-存储-DSRAM-PSPR-DSPR.md) | L2 | DSPR/PSPR 是每核私有的紧耦合 RAM（本核访问零等待），DLMU/DAM0 是挂在 SRI 总线上的共享 RAM（注：工程上常泛称共享 SRAM 为 DSRAM，TC377 并无名为 DSRAM 的硬件模… |
| 03 | [03-存储-DMU与扇区](03-存储-DMU与扇区.md) | L2 | DMU（Flash 管理单元）把脆弱的浮栅擦写包装成"命令序列 + 验证 + 保护"的可控接口——理解它才能解释擦写卡顿、验证失败、ENDINIT 上锁与读保护。 |
| 04 | [04-时钟-CCU与时钟树](04-时钟-CCU与时钟树.md) | L2 | 外部晶振/内部 RC 经 CCU（中央时钟单元）选源、倍频（PLL）、分频后分发给内核、总线和各外设——树上任何一级配错，下游全部"跑调"。 |
| 05 | [05-时钟-PLL配置](05-时钟-PLL配置.md) | L2 | PLL（锁相环）用"预分频 P × 倍频 N ÷ 后分频 K2"把低成本晶振倍到内核主频，锁定检测、VCO 约束与频率规划是性能与安全的交界线。 |
| 06 | [06-时钟-外设时钟门控](06-时钟-外设时钟门控.md) | L2 | 每个外设的时钟可独立开关（为功耗、也为故障隔离），但"先配寄存器、后开时钟"的顺序错误会让配置悄无声息地丢失——本篇讲机理、讲顺序、讲排障清单。 |
| 07 | [07-中断-SRC模块](07-中断-SRC模块.md) | L2 | AURIX 没有 NVIC 那样的集中式控制器，而是给每个中断源配一个 SRC（服务请求节点）——使能、优先级、目标核、触发方式全在这个源自己的寄存器里定。 |
| 08 | [08-中断-IR路由与多核分配](08-中断-IR路由与多核分配.md) | L2 | IR（中断路由器）按每个 SRC 的 TOS 把请求投递到某个核——中断跟着"外设归属核"走；分错核的现象是"这边核干等中断、那边核莫名进异常"。 |
| 09 | [09-中断-中断优先级实践](09-中断-中断优先级实践.md) | L2 | TC3xx 用 SRPN（0～255，号大优先）做硬件仲裁，但 AUTOSAR OS 的 Cat1/Cat2 分类与内核临界区给这些数字套上了工程约束——优先级表是团队资产，不是个人灵感。 |
| 10 | [10-GTM-架构概览](10-GTM-架构概览.md) | L3 | GTM（Generic Timer Module，通用定时器模块）是 TC377 内部的"定时器矩阵"IP，把时钟生成、时间基准、PWM 输出、输入捕获、数据路由做成一组可自由拼接的积木——在 EB tresos … |
| 11 | [11-GTM-TOM与ATOM](11-GTM-TOM与ATOM.md) | L3 | TOM（Timer Output Module，定时器输出模块）用"通道对共享计数器 + 两个比较值"产生基础 PWM，ATOM（Advanced TOM）在此之上加灵活的影子更新与 ARU 数据流联动等高级能力，… |
| 12 | [12-GTM-与MCAL-Pwm的关系](12-GTM-与MCAL-Pwm的关系.md) | L3 | EB tresos 里配的每个 Pwm 通道，最终由英飞凌 MCAL Pwm 驱动落到某个 GTM TOM/ATOM 通道 + CMU 时钟 + 输出映射 + 引脚复用上；看懂这条落点链路，"配置没报错但不出波形"… |
| 13 | [13-iLLD-分层设计](13-iLLD-分层设计.md) | L2 | iLLD（Infineon Low Level Drivers，英飞凌底层驱动库，随 AURIX Development Studio 交付）自下而上分"寄存器层 → 驱动层 → 服务层"，用"Config 结构体… |
| 14 | [14-iLLD-与MCAL的关系](14-iLLD-与MCAL的关系.md) | L2 | MCAL（Microcontroller Abstraction Layer，微控制器抽象层）是 AUTOSAR 标准化、可移植的外设接口（EB tresos 配置生成），iLLD 是英飞凌私有底层库（裸驱/快速原… |
| 15 | [15-iLLD-常用接口速查](15-iLLD-常用接口速查.md) | L2 | CDD/裸驱里最常用外设的 iLLD 接口一页速查（Port、GTM TOM PWM、EVADC、ASCLIN、SPI、MCAN、WDT）——所有函数签名**以对应 `Ifx*.h` 头文件为准**，本表只保证"叫… |
