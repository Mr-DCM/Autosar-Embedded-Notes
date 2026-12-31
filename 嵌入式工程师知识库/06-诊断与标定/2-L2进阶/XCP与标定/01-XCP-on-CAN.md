# 01-XCP-on-CAN

> 一句话定位：XCP 是与 UDS 平行的测量标定协议——诊断仪"一问一答"问 ECU，标定工具靠 XCP 对 ECU 内存做高频读（测量）与在线写（标定），本篇讲它在 CAN 上的落地。
> 等级：L2 ｜ 前置：[从诊断仪的一次连接说起](../../00-入门导读/01-从诊断仪的一次连接说起-诊断全景.md)

> [!TIP]
> **30 秒建立核心直觉**：
> UDS（`0x22` 读 DID）像是在酒店前台按门牌号查记录，每秒问几句还行，想以 `10 ms` 周期同时录 100 个内部控制变量的波形？CAN 总线立刻就会被“一问一答”的应答包堵死。
> **XCP（eXtensible Calibration Protocol）** 干脆绕过业务编码，让 CANape / INCA 直接拿着变量的 **ECU 内存物理地址** 读写 RAM：一次连接握手（`CONNECT` + `GET_DAQ_PROCESSOR_INFO`）后，ECU 就会在每个任务周期把几十个变量打包进同一帧 CAN 报文主动推送上来——**单条默认 1 对 CAN ID 就能跑满测量和在线标定**。

---

## 一、先建架构直觉：XCP 为什么需要“CTO + DTO”两条通道？

把一台发动机/电驱控制器想象成正在高速运转的实验台，标定工程师手里拿着两件工具：
- 一支**对讲机**（偶尔发指令：“把指针指向地址 `0x70001100`”、“把 PI 比例系数从 `1.2` 改成 `1.5`”、“开始按 `10 ms` 录波形”）；
- 一条**高速数据传送带**（指令下完之后，ECU 自己每个周期把 30 个传感器和中间变量整齐打包甩出来）。

这就是 ASAM MCD-1 XCP（前身 CCP）的**一主多从（1 Master : N Slaves）双通道模型**：

![XCP-on-CAN 两条通道：CTO 问答与 DTO 上报](../../_assets/svg/XCP与标定-01-XCP-on-CAN-01.svg)

1. **CTO（Command Transfer Object）命令通道**：一问一答（Master 发 `CMD`，Slave 回 `RES`/`ERR`），数据量极小（经典 CAN `8` 字节足够），绝不走 CanTp 多帧分段。
2. **DTO（Data Transfer Object）数据通道**：主要是 ECU 按事件驱动主动上报的 **DAQ（Data Acquisition）测量帧**（以及反向写入激励 **STIM**）。一帧里能密密麻麻塞入多个内存变量（由 **ODT 表** 指定偏移和长度），所有标定录波流量几乎全走这里。

### 经典实现视角：CTO 与 DTO 在 ECU 内部走的是哪条代码路径？

![CTO 命令路径（CAN Rx ISR 上下文）](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch09-3.svg)

> 图（Vector MICROSAR 工程实现示例）：在 Vector MICROSAR 实现中，CTO 命令从 `CanIf_RxIndication` 到 `CanIf_Transmit` 可配置为全程在 CAN Rx 中断内完成解析与响应（具体执行上下文因协议栈实现与配置而异；来源：[《AutoSAR CP开发学习资料》第9章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-9-章-XCP-标定与测量)）

![DTO 路径（任务生产与双路径消费）](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch09-4.svg)

> 图（Vector MICROSAR 工程实现示例）：在 Vector MICROSAR 实现中，DTO 由周期任务调用 `Xcp_Event` 入队 `SendQueue`，经 `CanXcp_MainFunction` 主路径与 TX 确认 ISR 加速路径双路径出队（`CanXcp_MainFunction` 为 Vector 传输层模块符号；来源：[《AutoSAR CP开发学习资料》第9章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-9-章-XCP-标定与测量)）

---

## 二、撕开协议黑盒：CAN ID 映射、PID 五类包型与 DAQ 四级结构

### 1. 默认只需 1 对 CAN ID，全靠首字节 PID 分家！

很多工程师常误以为“一个 DAQ 列表必须配一个 CAN ID”。依据 ASAM MCD-1 XCP-on-CAN（Part 3），单个 ECU **默认只需分配 1 对 CAN ID**：`CAN_ID_MASTER`（上位机 → ECU）和 `CAN_ID_SLAVE`（ECU → 上位机），五类协议包全靠每帧第 1 个字节 **PID（Packet Identifier）** 区分：

| 包型 | 传输方向 | 默认承载 CAN ID | 首字节 PID 范围 | 核心用途 |
| --- | --- | --- | :---: | --- |
| **CMD** | Master → Slave | `CAN_ID_MASTER` | `0xC0～0xFF` | 命令传输（`CONNECT`、`SET_MTA`、`DOWNLOAD`、`START_STOP` 等） |
| **STIM** | Master → Slave | `CAN_ID_MASTER` | `0x00～0xBF` | 激励数据注入（旁路开环测试时上位机给 ECU 灌输入量） |
| **RES / ERR** | Slave → Master | `CAN_ID_SLAVE` | `0xFF` / `0xFE` | 命令正响应（`0xFF`） / 错误负响应（`0xFE + ErrorCode`） |
| **EV / SERV** | Slave → Master | `CAN_ID_SLAVE` | `0xFD` / `0xFC` | 异步事件通知（`0xFD`） / 服务请求（`0xFC`） |
| **DAQ** | Slave → Master | `CAN_ID_SLAVE`（或专用 `DAQ_LIST_CAN_ID`） | `0x00～0xFB` | 高频测量数据帧（PID 值对应绝对 ODT 号） |

> [!NOTE]
> **什么时候才需要多条 XCP CAN ID？**
> 仅当项目为了在硬件 CAN 邮箱做过滤、或区分不同采样周期 DAQ 列表的 CAN 总线仲裁优先级，并显式启用了多 ID 扩展（为各 DAQ 列表单独配置 `DAQ_LIST_CAN_ID` / `GET_DAQ_ID`）时，才会在通讯矩阵预留的 XCP ID 段内追加多条 `CAN_ID_SLAVE`。切勿在项目里私自占用未规划的 CAN ID。

### 2. 核心 CTO 命令速查表

| 命令码 | 命令名称 | 一句话作用 | 典型工程场景 |
| :---: | --- | --- | --- |
| **`0xFF`** | `CONNECT` | 建立 XCP 会话，返回资源位（`CAL/PAG`、`DAQ`、`STIM`、`PGM`）、字节序、`MAX_CTO`/`MAX_DTO` | CANape 点击“Connect”发出的第 1 帧 |
| **`0xFE`** | `DISCONNECT` | 断开 XCP 连接并停掉激活的 DAQ | 测量结束后安全释放会话 |
| **`0xFD`** | `GET_STATUS` | 查询当前会话状态、资源锁定保护状态（Seed & Key） | 排查标定/测量权限是否未解锁 |
| **`0xF8` / `0xF7`** | `GET_SEED` / `UNLOCK` | 获取种子并回传密钥，解锁受保护资源（`CAL/PAG`/`DAQ`） | 量产前带保护样件连接标定 |
| **`0xF6`** | `SET_MTA` | 设置内部内存指针 **MTA（Memory Transfer Address）** | 读、写、刷写内存前的“光标定位” |
| **`0xF5`** | `UPLOAD` | 从当前 MTA 起连续读 N 字节（传输后 MTA 自动后移） | **POLLING 轮询** 方式读少量变量 |
| **`0xF0`** | `DOWNLOAD` | 向当前 MTA 起连续写 N 字节（传输后 MTA 自动后移） | 在线修改 RAM 标定参数（如 PID 增益） |
| **`0xEB` / `0xEA`** | `SET_CAL_PAGE` / `GET_CAL_PAGE` | 切换或查询当前标定参考页（Flash）与工作页（RAM） | 标定调参 vs 一键回退原厂默认参数 |
| **`0xE4`** | `COPY_CAL_PAGE` | 将 Flash 参考页完整复制到 RAM 工作页（注意：`0xE4` 并非 DAQ 命令） | 标定初始化或放弃当前修改 |
| **`0xDA`** | `GET_DAQ_PROCESSOR_INFO` | 查询 ECU 的 **DAQ 处理器属性**（是否支持动态 DAQ、`MAX_DAQ`、`MAX_EVENT_CHANNEL`、`DAQ_KEY_BYTE`） | CANape 连接后决定走静态还是动态配表 |
| **`0xD6～0xD3`** | `FREE_DAQ` / `ALLOC_DAQ` / `ALLOC_ODT` / `ALLOC_ODT_ENTRY` | 动态清零并申请 DAQ 列表、ODT 帧槽、Entry 变量槽内存 | 动态 DAQ 初始化四连步 |
| **`0xE2` / `0xE1`** | `SET_DAQ_PTR` / `WRITE_DAQ` | 选中目标 ODT Entry 槽位，写入变量内存地址与字节长度 | 把 A2L 里的信号地址绑进测量帧 |
| **`0xDE` / `0xDD`** | `START_STOP_DAQ_LIST` / `START_STOP_SYNCH` | 启停单个或全部已选中的 DAQ 列表 | 点击“Start Measurement”正式录波 |

### 3. POLLING vs DAQ：两种取数方式的根本分水岭

| 对比维度 | **POLLING（`UPLOAD` 轮询）** | **DAQ（事件驱动打包上报）** |
| --- | --- | --- |
| **发起方式** | Master 不断发 `SET_MTA` + `UPLOAD` 一问一答 | Master 配好 ODT 后，ECU 按任务周期主动推送 `DTO` |
| **总线带宽效率** | 极低：读 20 个变量要至少 20～40 帧往返 | 极高：一帧（如 `8 B`）可紧凑拼装多个变量（`PID 1B + 7B 数据`） |
| **采样时间一致性** | 差：20 个量分属不同时刻，相位错位无法做闭环对齐 | 极佳：同一 ODT 甚至同 Event Channel 内的变量在同任务周期采集 |
| **工程适用场景** | 偶发读 1～5 个状态量、改写单次标定量 | **正式台架/实车测量**（几十上百个量、周期 `5～100 ms`） |

![DAQ 测量层级与 ODT 映射](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch09-1.svg)

> 图：DAQ 测量四级结构 `Event Channel → DAQ List → ODT → Entry` 及仅首 ODT 携带时间戳的打包规则（来源：[《AutoSAR CP开发学习资料》第9章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-9-章-XCP-标定与测量)）

![动态 DAQ 配置九步命令时序](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch09-2.svg)

> 图：动态 DAQ 从 `FREE_DAQ(0xD6)` 到 `START_STOP` 的九步严格时序及跨帧 ODT/Entry 数量演算示例（来源：[《AutoSAR CP开发学习资料》第9章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-9-章-XCP-标定与测量)）

---

## 三、核心配置落表：AUTOSAR Xcp 模块与 CAN 总线协同约束

AUTOSAR 侧 `Xcp` 模块与上位机 CANape/INCA（加 A2L 文件，见 [02-A2L文件](02-A2L文件.md)）之间是严格的“**ECU 配骨架，A2L 报坐标**”关系：

| AUTOSAR 配置容器 / 参数 | 工程含义 | 典型值 / 约束 | 高频错配陷阱 |
| --- | --- | --- | --- |
| `XcpGeneral / XcpConfig / XcpPdu` | 绑定 XCP 的 `XcpRxPdu` / `XcpTxPdu`（对应 CanIf CAN ID） | `XcpMaxCto = 8`、`XcpMaxDto = 8`（经典 CAN）；CAN FD 可扩至 `64` | Master/Slave CAN ID 配反，抓包只见 CMD 不见 RES |
| 字节序（Endianness） | ECU CPU 内存字节序声明 | TC377 / S32K 均为小端（Intel，`BYTE_ORDER_LSB_FIRST` / A2L 写 `MSB_LAST`） | ECU 字节序与 A2L 的 `BYTE_ORDER` 不一致，多字节变量高低字节反转 |
| `XcpEventChannel` | DAQ 采样事件通道，绑定周期任务（如 `10 ms` / `100 ms`） | 按 OS Task 划分事件通道号及 `MaxDaqList` | 任务里忘调 `Xcp_Event(channelId)`，测量曲线一条死直线 |
| 标定页（CAL_PAGE）开关 | 通过 `XcpGeneral` 功能开关与底层标定内存映射实现 `SET/GET_CAL_PAGE`（注：标准 `SWS_XCP` 无独立 `XcpCalPage` 容器） | RAM Working Page + Flash Reference Page（或 Overlay 硬件映射） | 未启用 RAM Working Page 就调 `DOWNLOAD` 直接写 Flash 区域，引发总线写异常或改完无反应 |
| `GET_SEED` / `UNLOCK` 资源保护 | 针对 `CAL/PAG`、`DAQ`、`STIM`、`PGM` 的 Seed-Key 校验 | 密钥 DLL 算法与 ECU 端一致 | 上位机选错 DLL 路径或密钥字节序反了，解锁失败 |

![DAQ 生产/消费双路径架构与停等约束](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch09-26.svg)

> 图（Vector MICROSAR 工程实现示例）：展示 Vector MICROSAR 方案下每核每通道 256B `SendQueue` 生产/消费双路径总览、停等吞吐公式及 ISR 排空机制与发送优先级（256B 队列与双路径调度属厂商/项目实现细节，非 AUTOSAR 通用强制规定；来源：[《AutoSAR CP开发学习资料》第9章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-9-章-XCP-标定与测量)）

> [!WARNING]
> **XCP 与 UDS 同线共存的总线负载红线**：
> XCP（走 CanIf 直发单帧，不经过 CanTp）与 UDS（Dcm + CanTp）在架构上**完全独立、互不依赖**，只需要把两者的 CAN ID 在通讯矩阵里错开即可同时在线。
> 唯一致命冲突在**物理带宽**：高频 `5 ms` / `10 ms` 挂满十几个 ODT 的 DAQ 流量极易把经典 CAN（500 kbps）负载率瞬间推破 **`50%`**：不仅挤掉低优先级的 UDS 诊断帧导致 P2 超时，还可能触发应用控制报文延迟或丢帧。**控制 DAQ 总线负载在 `30%` 以下，刷写 UDS 前务必先断/停 XCP DAQ！**

---

## 四、四步渐进式实战：一次 XCP 握手查能力与 ECU 侧标定避坑

### 1. 抓包报文实战：从 `CONNECT` 到 `GET_DAQ_PROCESSOR_INFO`

看懂 CANoe / CANalyzer 抓包里的前几帧报文，就掌握了 XCP 一半的排障能力：

```text
# ============================================================================
# 第 1 步：建立连接（0xFF CONNECT）—— 摸清 ECU 支持哪些能力与字节序
# ============================================================================
Master (Tx): FF 00                     # CONNECT, Mode=0x00 (Normal)
Slave  (Rx): FF 05 00 08 08 00 01 00   # RES(0xFF)
    # 逐字节解码响应：
    #   Byte 1 = 0x05 (0000 0101b): RESOURCE -> bit0=1(支持 CAL/PAG), bit2=1(支持 DAQ)
    #   Byte 2 = 0x00             : COMM_MODE_BASIC -> bit0=0(Intel 小端字节序)
    #   Byte 3 = 0x08             : MAX_CTO = 8 字节
    #   Byte 4..5 = 0x0008        : MAX_DTO = 8 字节（小端 08 00）

# ============================================================================
# 第 2 步：查 DAQ 能力（0xDA GET_DAQ_PROCESSOR_INFO）—— 排障灰显窗口核心命令！
# ============================================================================
Master (Tx): DA                        # GET_DAQ_PROCESSOR_INFO
Slave  (Rx): FF 11 04 00 03 00 00      # RES(0xFF)
    # 逐字节解码 DAQ 能力：
    #   Byte 1 = 0x11 (0001 0001b): DAQ_PROPERTIES -> bit0=1(支持动态 DAQ), bit4=1(支持时间戳)
    #   Byte 2..3 = 0x0004        : MAX_DAQ = 4（最多支持 4 个 DAQ 列表）
    #   Byte 4..5 = 0x0003        : MAX_EVENT_CHANNEL = 3（3 个事件通道）

# ============================================================================
# 第 3 步：定位并改写一个标定量（0xF6 SET_MTA + 0xF0 DOWNLOAD）
# ============================================================================
Master (Tx): F6 00 00 00 00 11 00 70   # SET_MTA: Ext=0, Addr=0x70001100 (小端 00 11 00 70)
Slave  (Rx): FF                        # RES(0xFF)
Master (Tx): F0 02 64 00               # DOWNLOAD 2 字节: 0x0064 (=100)
Slave  (Rx): FF                        # RES(0xFF) 写入 RAM Working Page 成功
```

### 2. ECU 侧 C 代码防坑实战：为什么 `DOWNLOAD` 回了 `FF` 车却没变化？

```c
#include "Std_Types.h"
#include "Xcp.h"

/* ============================================================================
 * 第 1 步（反面教材）：标定量被放在 Flash const 或在循环里被应用初始化强行覆盖
 * 后果：
 *   1) 若是 const，Flash 根本不能被 XCP DOWNLOAD 字节改写（直接回 ERR 写失败）；
 *   2) 若在 RAM 却忘记用 volatile 或被 Init/周期逻辑覆盖，DOWNLOAD 刚改完就被刷回旧值！
 * ============================================================================ */
const uint16 Bad_Cal_Kp = 100u;     /* 在 .rodata (PFlash) 里，无法在线标定修改！ */

void Bad_Control_10ms(void)
{
    uint16 localKp = 100u;          /* 局部变量或宏常数，A2L 里压根没有固定全局地址！ */
    (void)localKp;
}

/* ============================================================================
 * 第 2 步（规范标定变量声明）：放入专有标定段 + volatile 防编译器寄存器缓存折叠
 * ============================================================================ */
#define CAL_START_SEC_CALIB_16BIT
#include "Cal_MemMap.h"
/* 链接脚本将该段落在可由 Overlay / RAM 工作页接管的地址区，加 volatile 禁止常量折叠 */
volatile uint16 Cal_Pid_Kp = 100u;
#define CAL_STOP_SEC_CALIB_16BIT
#include "Cal_MemMap.h"

/* ============================================================================
 * 第 3 步（测量事件驱动）：在 10ms 任务周期末尾调用 Xcp_Event() 触发同周期对齐采样
 * ============================================================================ */
volatile sint16 Meas_MotorTorque_Nm = 0;

void App_MotorCtrl_10ms(void)
{
    /* 1. 使用 RAM Working Page 里的最新 Cal_Pid_Kp 计算控制量 */
    Meas_MotorTorque_Nm = (sint16)(Cal_Pid_Kp * 2u);

    /* 2. 紧跟控制输出计算之后触发 Event Channel 0，确保 ODT 里各量严格同帧同步 */
    Xcp_Event(XcpConf_XcpEventChannel_XcpEventChannel_10ms);
}
```

> [!CAUTION]
> **ECU 侧编译器“常量折叠优化”是隐蔽的标定杀手**：
> 如果在 C 代码里声明了 `const volatile` 却没配对链接脚本与硬件 Overlay（或标定 RAM Working Page），或者普通全局变量未加 `volatile` 导致编译器开启 `-O2` 优化后直接把标定量内联成立即数常数，**CANape 上显示 `DOWNLOAD` 100% 成功且地址内容也确实变了，但控制算法永远用旧数在算**！务必在链接脚本（`.lsl`/`.ld`）和 MemMap 段宏中正确规划 `.cal` 工作区并检查汇编/MAP 文件地址归属。

---

## 五、一图收束：CANape 连不上 / 测量没数据时按哪四步查？

1. **连不上（只发 `FF 00` 没回包）**：先抓包核对 `CAN_ID_MASTER` 与 `CAN_ID_SLAVE` 是否配反，以及波特率/CAN FD 帧格式是否与 ECU 一致。
2. **能连上但 DAQ 按钮灰掉 / 报配置错误**：看 `CONNECT` 响应的 `RESOURCE` bit2，以及 **`GET_DAQ_PROCESSOR_INFO (0xDA)`** 返回的 `MAX_DAQ` / `DAQ_PROPERTIES`（静态 vs 动态 DAQ 配置是否与 A2L 一致）。
3. **值能改但控制逻辑不变**：核对 `GET_CAL_PAGE` 激活的是 RAM Working Page 还是 Flash Reference Page，检查变量是否真在 RAM 页且未被应用代码覆写。
4. **数值乱跳或高低字节反了**：对比 A2L 的 `BYTE_ORDER`（TC377/S32K 均小端 `MSB_LAST`）与 XCP 模块字节序，并用 MAP 文件重新校验 A2L 地址是否过期！

---

## 六、易错点与陷阱速查表

| 常见陷阱 | 真实触发场景与后果 | 正确避坑做法 |
| --- | --- | --- |
| **1. `CMD`/`RES` CAN ID 填反** | CANape 点击 Connect 一直超时，总线抓包只见 Master 发出的 `FF 00` | 确认通信方向：Master 发出的 CAN ID 必须等于 ECU 侧 `XcpRxPdu` 配置 ID |
| **2. POLLING 行但 DAQ 窗口全灰** | 点 Start Measurement 失败，或只能轮询不能周期录波 | 检查 `CONNECT (0xFF)` `RESOURCE` bit2 及 **`GET_DAQ_PROCESSOR_INFO (0xDA)`** 返回的能力与 `MAX_DAQ`，确认动态/静态 DAQ 与 `START_STOP` 链路 |
| **3. `DOWNLOAD` 成功但整车无变化** | CANape 写值显示绿色成功，实际算法响应完全不动 | 调 `GET_CAL_PAGE` 确认激活在 RAM 工作页；检查标定量是否放错纯 Flash `const` 段或被应用代码覆写 |
| **4. 多字节物理量读出乱码/跳变** | `uint16` / `float` 在图形窗口锯齿乱跳或放大数万倍 | 对齐 A2L 的 `BYTE_ORDER`（`MSB_LAST` 小端）与 ECU 端 `Xcp` 字节序；重新刷 A2L 地址消除与最新 `.elf` 错位 |
| **5. 开全速 DAQ 后 CAN 总线 Error 帧暴增** | 一次勾选 100 个信号放 `5 ms` 通道，经典 CAN 总线负载飙到 `70%` | 合理合并 ODT 紧凑排布，把非高频量移至 `20～100 ms` 通道，总负载控在 `30%` 以内 |
| **6. 刷写期间忘关 XCP DAQ** | 一边挂着 CANape 录波一边做 UDS `34/36/37` 刷写，UDS 频繁 `P2` 超时中断 | UDS 刷写前断开 XCP 测量或停掉 DAQ；确保 XCP 与 UDS 物理/功能 ID 在通讯矩阵彻底错开 |

---

## 七、面试高频题（先独立思考，再点开核对解析）

**Q1：XCP 和 UDS 同在一条 CAN 总线上，它们在定位、传输层和 AUTOSAR 模块上有什么区别？如何共存？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **核心差异**：UDS（ISO 14229）面向产线/售后的按业务编码“问答式”诊断与刷写，多帧依赖 **CanTp** 分段传输，在 AUTOSAR 里对应 **`Dcm` / `Dem`** 模块；XCP（ASAM MCD-1）面向研发/标定台架的高频内存地址直接读写与波形采集，单帧通过 **CanIf** 直发不走 CanTp，在 AUTOSAR 里对应 **`Xcp`** 模块。
2. **共存方式**：两个协议栈在 ECU 里互相独立，只需在整车通讯矩阵中将 **XCP 的 `CAN_ID_MASTER`/`CAN_ID_SLAVE` 与 UDS 的物理/功能寻址 CAN ID 错开**，各自挂接 CanIf 路由即可；唯一需要注意控制 DAQ 总线负载（建议 `< 30%`），避免高流量测量挤占 UDS 诊断帧。

</details>

**Q2：XCP 测量为什么通常选 DAQ 而不是 POLLING？连接后上位机为什么要发 `0xFF CONNECT` 和 `0xDA GET_DAQ_PROCESSOR_INFO`？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **DAQ vs POLLING**：`POLLING`（`SET_MTA` + `UPLOAD`）是一问一答轮询，带宽碎片化严重且不同变量采样时刻错位；`DAQ` 由 ECU 按事件周期（`Xcp_Event`）将多个变量紧凑拼入 ODT 帧主动推送，既极省总线带宽又保证同周期采样时间严格对齐。
2. **`0xFF` 与 `0xDA` 的作用**：`0xFF CONNECT` 用于建立会话并获取 ECU 总体资源（是否支持 `CAL/PAG`、`DAQ`、`STIM`）、字节序和 `MAX_CTO`/`MAX_DTO`；紧接着发送 **`0xDA GET_DAQ_PROCESSOR_INFO`** 用于探测 ECU 的 DAQ 能力细节（如是否支持动态 DAQ 分配、最大 DAQ 列表数 `MAX_DAQ`、事件通道数 `MAX_EVENT_CHANNEL` 和时间戳支持），之后 CANape 才按序发出 `FREE_DAQ`/`ALLOC_DAQ`/`WRITE_DAQ` 等指令完成配表。

</details>

**Q3：为什么 XCP 读写内存前都要先发 `SET_MTA`？它带来了什么协议设计优势？**

<details>
<summary>点击展开参考答案与解析</summary>

经典 CAN 单帧最多只有 **8 个字节**。如果每次 `UPLOAD` 或 `DOWNLOAD` 都带 4 字节地址（+1 字节地址扩展）再加命令头，一帧里根本剩不下几个字节装实际数据。因此 XCP 引入了内部 **MTA（Memory Transfer Address）指针寄存器**：先发一次 `SET_MTA` 定好起始地址，随后的 `UPLOAD`/`DOWNLOAD` 命令只需携带**长度和数据**，且每次读写后 MTA 自动按长度后移——读连续结构体/数组时只需定址一次，极大压榨了 8 字节 CAN 帧的有效载荷率。

</details>

**Q4：XCP-on-CAN 默认需要规划几条 CAN ID？如何仅靠 1 对 CAN ID 区分 CMD、RES、ERR 和 DAQ 数据？**

<details>
<summary>点击展开参考答案与解析</summary>

按 ASAM MCD-1 XCP-on-CAN 规范，单个 ECU **默认只需 1 对 CAN ID**：`CAN_ID_MASTER`（上位机发向 ECU）和 `CAN_ID_SLAVE`（ECU 发向上位机）。所有包型通过 CAN 帧的 **第 1 个字节（PID）** 区分：在 `CAN_ID_MASTER` 上，`0xC0～0xFF` 是 CMD 命令、`0x00～0xBF` 是 STIM 激励；在 `CAN_ID_SLAVE` 上，`0xFF` 是正响应 RES、`0xFE` 是错误 ERR、`0xFD` 是事件 EV、`0xFC` 是 SERV、而 **`0x00～0xFB`** 全都是 DAQ 测量数据帧（PID 值直接对应绝对 ODT 编号）。只有启用多 ID 扩展时才会为特定 DAQ 列表追加专用 CAN ID。

</details>

**Q5：为什么在 CANape 里明明看到 `DOWNLOAD` 返回正响应 `0xFF`，但标定修改却完全没在控制效果上生效？**

<details>
<summary>点击展开参考答案与解析</summary>

常见有三大原因：① **标定页未切到 RAM Working Page**：标定只支持改写 RAM 工作页或带硬件 Overlay 的映射区，当前激活页若仍在 Flash Reference Page 或误把变量放进了不可写 `.rodata`（Flash `const`），修改就不会生效；② **软件覆盖**：应用层周期代码误对该标定量重新赋初值；③ **A2L 地址过期或编译器优化**：修改代码重编 `.elf` 后未更新 A2L 变量地址，或者变量未加 `volatile` 被编译器内联成立即数常数，导致读写的 RAM 地址已不再被控制算法读取。

</details>

---

## 八、延伸

- [A2L文件](02-A2L文件.md)——XCP 只管传输，地址与换算全在 A2L；
- [CANape实操](03-CANape实操.md)——把本篇命令落到工具操作；
- [CanTp分段15765-2](../../../05-汽车网络通讯/2-L2进阶/传输层/01-CanTp分段15765-2.md)——XCP 报文单帧直发不走 CanTp，UDS 多帧才走，对比着看更清楚；
- [从诊断仪的一次连接说起](../../00-入门导读/01-从诊断仪的一次连接说起-诊断全景.md)——"UDS 问答线 vs XCP 观测线"的分区全景。

---

维护约定：笔记命名 `序号-主题.md`；真实截图放 `_images/`；流程/时序/状态/架构图统一以静态 SVG 存于本区 `_assets/svg/`（PlantUML 源码存 `_assets/puml/`），规范见 [图表规范与模板](../../../00-总览/图表规范与模板.md)。
