# 01-IDE与版本管理

> 上级目录：[20-工具链与工程化](../README.md)

## 笔记清单

| 序号 | 笔记 | 等级 | 一句话定位 |
| :---: | --- | :---: | --- |
| 01 | [01-AURIX-Dev-Studio](01-AURIX-Dev-Studio.md) | L1→L2 | 英飞凌给 AURIX（TC2xx/TC3xx）做的免费 Eclipse 系 IDE——建工程、挂 iLLD 驱动、编译、经 DAP miniWiggler 烧录调试一条龙，是 TC377 平台的"官方驾驶舱"。 |
| 02 | [02-S32DS](02-S32DS.md) | L1→L2 | NXP 给 S32 车规 MCU 做的 Eclipse 系 IDE——S32K1 配 SDK+Processor Expert，S32K3 换 RTD+S32 Config Tools，编译烧录调试（openSDA… |
| 03 | [03-VSCode](03-VSCode.md) | L1→L2 | 一个"编辑器底座 + 扩展生态"——本体很轻，装上 C/C++ 扩展能看代码，配上 tasks.json 能当命令行工作流的驾驶舱；在嵌入式团队里通常当 IDE 的副业、脚本与文档的主力。 |
| 04 | [04-Git基础](04-Git基础.md) | L1 | 分布式版本管理系统——把"谁在何时改了什么"全部记成不可变快照，工具链里的"时光机"，嵌入式工程师的第一件基础设施。 |
| 05 | [05-分支策略](05-分支策略.md) | L1→L2 | 决定"大家往哪提交、版本怎么长出来"的团队约定——主干/分支怎么分、feature/bugfix/release/hotfix 怎么命名、A 样 B 样基线怎么打 tag，是多人协作不打架的规则层。 |
| 06 | [06-ARXML的版本管理](06-ARXML的版本管理.md) | L2 | 给"工具生成的大 XML"立规矩——ARXML 是 EB tresos/DaVinci 模型的序列化产物，diff 噪音大、冲突难手解；核心打法是"真源入库、diff 用工具视图、冲突以工具为准重新导出"。 |
