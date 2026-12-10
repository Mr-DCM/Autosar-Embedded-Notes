# 车载以太网

> 上级目录：[3-L3高级](../../README.md)
> 主等级：L2→L3

## 定位

100BASE-T1、SOME/IP、DoIP。

## 计划笔记

- [x] 01-100BASE-T1.md
- [x] 02-SOME-IP.md
- [x] 03-DoIP.md

## 已完成笔记

| 序号 | 标题 | 等级 | 前置 | 一句话定位 |
|---|---|---|---|---|
| 01 | [100BASE-T1](01-100BASE-T1.md) | L2→L3 | [从一帧CAN报文说起](../../00-入门导读/01-从一帧CAN报文说起-车载网络全景.md) | 单对线全双工 100M：vs TX 差异表、PHY-xMII-MAC 连接、TC10 休眠唤醒 |
| 02 | [SOME-IP](02-SOME-IP.md) | L2→L3 | [01-100BASE-T1](01-100BASE-T1.md) | 面向服务 vs 面向信号、报文头速览表、SD 三剑客 Offer/Find/Subscribe 与订阅时序 |
| 03 | [DoIP](03-DoIP.md) | L2→L3 | [01-100BASE-T1](01-100BASE-T1.md) | UDP/TCP 13400、发现+路由激活两步握手、0x8001 诊断报文与逻辑地址 |

---

维护约定：笔记命名 `序号-主题.md`；真实截图放 `_images/`；流程/时序/状态/架构图统一以静态 SVG 存于本区 \_assets/svg/\（PlantUML 源码存 \_assets/puml/\），规范见 [图表规范与模板](../../../00-总览/图表规范与模板.md)。
