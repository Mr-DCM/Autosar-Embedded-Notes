# 02-协议与AUTOSAR标准清单

> 一句话定位：总线诊断协议（CAN/J1939/LIN/FlexRay/UDS/ISO-TP/DoIP）与 CP AUTOSAR R4.2.2～R19-11 官方标准包原件索引，本地实体归档见 `references/标准与书籍/`。
> 等级：L1 ｜ 前置：[01-本地存档总清单](01-本地存档总清单.md)

## 一、诊断与通信协议原件（原 1 号书架）

### 定位

总线与诊断协议的**原件架**：CAN/J1939/LIN/FlexRay 四大总线 + UDS/15765/DoIP 诊断三件套的官方 PDF/DOC。协议原理怎么学见 [05-汽车网络通讯](../../06-汽车网络通讯/README.md)，本架只管"以哪份原文为准"。

### 存放状态（2026-09 清点）

本架为**索引架**：下表 PDF/DOC 原件因版权与体积**不入 git**（`.gitignore` 已排除），当前未存于本目录——完整账本见 [_本地存档清单](01-本地存档总清单.md)，获取渠道见 [6-在线资源](../../32-资源收藏/02-标准与文献获取/README.md)；两张 J1939 要点截图（jpg）随原件统一归档于项目根目录 `references/标准与书籍/`。原件归位本地后，更新清单状态列即可。

### 资源清单

##### CAN与J1939

| 文件 | 说明 | 官方获取 |
|---|---|---|
| CAN2.0 Specification_BOSCH_en.pdf | BOSCH CAN 2.0 英文原版（A/B 部分） | BOSCH 历史发布，CiA/Kvaser 有说明页 |
| CAN2.0总线协议中文版.pdf | CAN 2.0 中文翻译 | 民间翻译，争议条款回英文原版 |
| SAE-J1939-73中文.pdf | J1939-73 应用层诊断中文版 | SAE 正式版付费，见 [下载指南](../../32-资源收藏/02-标准与文献获取/01-官方标准下载指南.md) |
| J1939-21.jpg / J1939-81.jpg | J1939-21 传输协议 / -81 网络管理要点截图 | sae.org |
| can入门教程.pdf | CAN 入门教材（中文） | 入门读物，非规范 |

##### LIN-FlexRay与总线综述

| 文件 | 说明 | 官方获取 |
|---|---|---|
| LIN入门书.pdf | LIN 2.x 规范式入门书（中文） | LIN Consortium 2.2A 为最后联盟版本 |
| FlexRay通信协议中文版.pdf | FlexRay 2.x/3.x 协议中文版 | FlexRay Consortium 3.0.1 为终版 |
| 详解LIN CAN FlexRay MOST四大汽车总线.pdf/.docx | 四大总线综述（中文） | 综述读物，建立全景用 |

##### UDS-ISO14229

| 文件 | 说明 | 官方获取 |
|---|---|---|
| ISO_14229-1_2013.en.PDF.pdf | ISO 14229-1:2013 英文原版 | iso.org OBP 只读预览 |
| ISO14229中文.pdf / ISO14229 UDS中文翻译版.pdf | UDS 中文翻译两版 | 民间翻译，条款号以英文原版为准 |
| 中华人民共和国国家标准_道路车辆 统一诊断服务(UDS).pdf | GB/T 转 UDS 国标 | 国家标准全文公开系统可在线读 |

##### ISO15765与DoIP

| 文件 | 说明 | 官方获取 |
|---|---|---|
| ISO 15765-2 2016(E)_Third edition.pdf | ISO-TP 第三版（现行为主流版） | iso.org |
| ISO 15765-2(2004).pdf | ISO-TP 2004 旧版（对照老工程用） | iso.org |
| DoIP_faltblatt_softing.pdf | DoIP 概览（Softing 白皮书） | 厂商白皮书，正式版 ISO 13400 付费 |

### 下载与归架约定

- 新协议原件按"协议族"子目录归档，`协议名-版本.格式` 命名；中英版本共存时分开命名不覆盖；
- ISO/SAE 正式件的引用一律带"标准号+版本年份"；民间翻译版只作定位辅助；
- 怎么读这些协议原文 → [7-阅读笔记/ISO标准](../01-规范与标准笔记/README.md)；去哪下 → [6-在线资源](../../32-资源收藏/02-标准与文献获取/README.md)。

## 二、AUTOSAR CP 官方标准包（原 2 号书架）

### 定位

CP AUTOSAR 官方标准的**原件架**：五个版本的全功能域 zip + R4.2.2 常用域已解包 PDF。SWS 检索手法与索引见 [7-阅读笔记/AUTOSAR规范](../01-规范与标准笔记/README.md)，官方下载见 [6-在线资源/01](../../32-资源收藏/02-标准与文献获取/01-官方标准下载指南.md)。

### 存放状态（2026-09 清点）

本架为**索引架**：各版本 zip 与解包 PDF 因体积**不入 git**（`.gitignore` 已排除），当前未存于本目录——完整账本见 [_本地存档清单](01-本地存档总清单.md)；AUTOSAR 官网注册后可免费重新下载全部版本（见 [下载指南](../../32-资源收藏/02-标准与文献获取/01-官方标准下载指南.md)），恢复成本低。原件归位本地后，更新清单状态列即可。

### 版本清单

| 版本 | 形态 | 说明 |
|---|---|---|
| CP AUTOSAR R19-11 | 22 个功能域 zip（含 ReleaseDocumentation） | 年度版命名起点，工程常见的经典版本 |
| CP AUTOSAR R4.4.0 | 22 个功能域 zip | R4.x 后期版本 |
| CP AUTOSAR R4.3.1 / R4.3.0 | 功能域 zip | R4.x 中期版本 |
| CP AUTOSAR R4.2.2 | 功能域 zip + **已解包 PDF** | 工程存量最大版本，已解包 Communication/Diagnostics/ModeManagement/SystemServices/MethodologyAndTemplates 五个域 |
| AUTOSAR_SWS_CANTransportLayer.pdf | 单篇 | 从 1 号架调入的传输层 SWS（15765 在 AUTOSAR 侧的实现规范） |

### R4.2.2 已解包域速览

| 域 | 重点文档 |
|---|---|
| Communication | SWS_CANInterface / SWS_CANDriver / SWS_PDURouter / SWS_COM / SWS_SOMEIPTransformer / SWS_TcpIp 等 66 篇 |
| Diagnostics | SWS_DiagnosticCommunicationManager（Dcm）、SWS_DiagnosticEventManager（Dem）、SWS_DiagnosticLogAndTrace |
| ModeManagement | SWS_ECUStateManager（EcuM）、SWS_BSWModeManager、EXP_ModeManagementGuide |
| SystemServices | SWS_OS、SWS_COMManager、SWS_DefaultErrorTracer、TR_TimingAnalysis |
| MethodologyAndTemplates | RS_Methodology、TPS_SystemTemplate、TPS_SoftwareComponentTemplate、ECU 配置模板族 |

### 归架约定

- 新版本按 `CP AUTOSAR Rxx-xx/` 建目录，功能域 zip 不解压直存；只有"高频查阅域"才解包存 PDF；
- 同一文档跨版本共存（如 SWS_CANInterface 在 R4.2.2 与 R19-11 各一份），以版本目录区分，不互相覆盖；
- 引用规范条目必须带版本（如 "SWS_CanIf_00815 (R4.2.2)"）——版本错配是评审常见击穿点。
