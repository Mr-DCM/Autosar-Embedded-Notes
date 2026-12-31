# 01-架构总览与方法论

> 上级目录：[08-AUTOSAR架构](../README.md)

## 笔记清单

| 序号 | 笔记 | 等级 | 一句话定位 |
| :---: | --- | :---: | --- |
| 01 | [01-分层架构](01-分层架构.md) | L1 | 把 AUTOSAR Classic 的五层从上到下一次讲透——每层管什么、代表模块是谁、层与层靠什么接口咬合，以及"可替换性"这套设计背后的经济账。 |
| 02 | [02-Classic-vs-Adaptive](02-Classic-vs-Adaptive.md) | L2→L3 | 说清 Classic Platform（CP）与 Adaptive Platform（AP）为什么是两座不同的城——AP 为高算力智驾/座舱而生，十条对比表 + ara 平台概念图，帮你建立"何时会碰到 AP"的雷… |
| 03 | [03-版本演进](03-版本演进.md) | L1→L2 | 一张时间线看清 AUTOSAR 从 R4.0 奠基到 R19-11 新命名再到 R24-11 的关键变化，回答"我手上这个项目到底用哪一版、去哪儿查、版本差异影响我什么"。 |
| 04 | [04-如何查SWS](04-如何查SWS.md) | L1→L2 | 认全 AUTOSAR 文档家族（SWS/RS/BSWMD/TPS），摸清 SWS 的章节套路，练会"带着问题查原文"的三步法——从此任何模块的行为争议都能自己翻规范裁决，而不是靠猜或问人。 |
| 05 | [05-ECU配置结构](05-ECU配置结构.md) | L2 | 说清"一个 ECU 的配置"到底是什么——EcuC 这棵 ARXML 大树如何由一个个模块配置组成、ModuleDef→ContainerDef→ParamDef 三级定义如何管住千军万马的参数，以及 tresos… |
| 06 | [06-容器与参数](06-容器与参数.md) | L2 | 把 ECUC 值侧的两种节点——容器（Container）与参数（Parameter/Reference）——的 ARXML 语法逐行解剖，讲透 def-ref 配对机制、多重容器层级与路径寻址，读完能"看着标签说… |
| 07 | [07-ARXML手读](07-ARXML手读.md) | L2 | 拿一段真实的 CanIf/Os 配置，从"打开文件两眼一黑"练到"三招定位任意配置"——缩进层级怎么找、SHORT-NAME/DEFINITION-REF/VALUE 三板斧怎么搜、ADMIN-DATA 里藏着谁改… |
| 08 | [08-diff-review技巧](08-diff-review技巧.md) | L2 | 两版配置之间"改了什么、谁改的、改得对不对"——规范化格式化→文本 diff→只看 ECUC 容器与参数增删改→tresos/ARTOP 差异报告兜底，配一张评审 checklist，让每次配置变更都有迹可查。 |
