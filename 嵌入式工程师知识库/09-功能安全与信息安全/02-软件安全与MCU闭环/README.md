# 02-软件安全与MCU闭环

> 上级目录：[09-功能安全与信息安全](../README.md)

## 笔记清单

| 序号 | 笔记 | 等级 | 一句话定位 |
| :---: | --- | :---: | --- |
| 01 | [01-ASIL分解与FFI免于干扰](01-ASIL分解与FFI免于干扰.md) | L2 | ASIL 分解是用"独立冗余"换取单通道研发流程降级，FFI（免于干扰）是用"空间 + 时间 + 通信三维硬隔离"让 QM 与 ASIL 软件安全共处同一颗 MCU——没有充分独立性（DFA）的分解都是伪分解，没有… |
| 02 | [02-TC377-SMU与芯片级安全闭环](02-TC377-SMU与芯片级安全闭环.md) | L2→L3 | 软件看门狗和 E2E 挡不住硅片里的随机硬件故障——AURIX TC377 通过双核锁步、LBIST/MBIST、全内存 ECC、电源/时钟监控把芯片内部异常统一汇聚到 SMU，再经 FSP 引脚联动外部 SBC（… |
| 03 | [03-E2E-profile与CRC](03-E2E-profile与CRC.md) | L2 | E2E 端到端保护的本质是"用 CRC 抓内容损坏、用计数器抓丢失/重复/乱序、用 Data ID 抓张冠李戴"——因为 CAN/Com 的 CRC 只覆盖总线那一段，覆盖不了发送方内存到接收方内存的整条拷贝链。 |
| 04 | [04-E2E-保护实操与数据ID](04-E2E-保护实操与数据ID.md) | L2 | E2E 落到 AUTOSAR 工程里就三件事——E2E 库挂在哪、Data ID 怎么配、检查失败了消费端拿什么值顶上；其中 Data ID 配错是最经典的"间歇性抽风"来源。 |
| 05 | [05-WdgM与Windowed-WDT](05-WdgM与Windowed-WDT.md) | L2 | 喂狗从"别太晚"升级为"必须在窗口内、还得答对题"——窗口看门狗抓"喂早=跑飞、喂晚=卡死"，问答式抓"瞎猫碰上死耗子"，WdgM 三监督（Alive/Deadline/Logical）把"活着"升级为"活对了"，… |
| 06 | [06-Alive-Supervision与Deadline](06-Alive-Supervision与Deadline.md) | L2 | WdgM 的三监督分别从"次数、时长、顺序"三个角度证明程序"活对了"——Alive 抓停转和风暴、Deadline 抓阻塞和跳步、Logical 抓走错路，判定都基于 SE 本地/全局状态机，喂不喂狗由 WdgM… |
