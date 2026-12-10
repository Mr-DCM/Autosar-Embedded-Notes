# 加密栈

> 上级目录：[07-AUTOSAR架构](../../README.md)
> 主等级：L2→L3

## 定位

Csm/CryIf/Crypto、SecOC 配置。

## 计划笔记

- [x] 01-Csm-CryIf-Crypto.md
- [x] 02-SecOC配置.md

## 已完稿

| 篇目 | 等级 | 一句话定位 | 前置 |
|---|---|---|---|
| [01-Csm-CryIf-Crypto](01-Csm-CryIf-Crypto.md) | L2→L3 | Csm 门面+CryIf 路由+Crypto 干活，Job 异步兑现 | [AUTOSAR第一课](../../00-入门导读/01-AUTOSAR第一课-一座城的分区图.md) |
| [02-SecOC配置](02-SecOC配置.md) | L2→L3 | MAC 防篡改+新鲜度防重放：报文布局、验证链、配置链 | [Csm-CryIf-Crypto](01-Csm-CryIf-Crypto.md) |

> 项目实践见：[第11章 升级与刷写](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/11-升级与刷写.md)

---

维护约定：笔记命名 `序号-主题.md`；真实截图放 `_images/`；流程/时序/状态/架构图统一以静态 SVG 存于本区 `_assets/svg/`（PlantUML 源码存 `_assets/puml/`），规范见 [图表规范与模板](../../../00-总览/图表规范与模板.md)。
