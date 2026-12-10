# 13-SBC应用设计

> 一句话定位：以英飞凌 TLF35584 为例，讲透 SBC 供电轨控制、SPI 访问与保护序列纪律、监控器喂养前置条件、状态机诊断三板斧及 EcuM 两步下电（STANDBY→SLEEP）配置与命名映射。
> 等级：L2 ｜ 前置：[SBC与PMIC](../../../02-芯片与体系结构/2-L2进阶/芯片行业版图/04-SBC与PMIC.md)、[SPI时序](../../../04-MCAL与外设驱动/2-L2进阶/Spi/01-SPI时序.md)、[EcuM上下电时序](../../../07-AUTOSAR架构/2-L2进阶/系统服务栈/EcuM/02-上下电时序.md) ｜ 来源：[《AutoSAR CP开发学习资料》第13章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-13-章-SBC)

## 1. 本章在项目中的位置

SBC（以 TLF35584 为例）负责 MCU 供电轨控制、窗口看门狗/ERR 监控及深度休眠断电，上接 EcuM/BswM 上下电状态机，下经 QSPI 与 MCAL 通信。本章沉淀实车配置、SPI 帧纪律与两步下电修复；原理详见 [SBC与PMIC](../../../02-芯片与体系结构/2-L2进阶/芯片行业版图/04-SBC与PMIC.md) 与 [EcuM上下电时序](../../../07-AUTOSAR架构/2-L2进阶/系统服务栈/EcuM/02-上下电时序.md)。

## 2. 实施步骤 / 配置流程

### 2.1 电源架构与供电轨全景

TLF35584 的输出分两类，核心控制边界如下：

| 类别 | 轨 | 控制方式 |
| --- | --- | --- |
| **主轨** | **VUC / LDO_μC**（MCU 供电） | **不受 DEVCTRL 寄存器任何开关位控制，只由设备状态机决定**——芯片停在 NORMAL 它就一直供电。DaVinci 的 `SbcEnableSupplyStandby` 永远关不掉 VUC |
| 辅助轨 | TRK1/TRK2/LDO_Com/LDO_Stby/VoltRef | DEVCTRL 的 bit3～7（VREFEN/COMEN/TRK1EN/TRK2EN），可按 normal/standby 两套配置切换 |

- **MCU 供电轨 = VUC / LDO_μC**：这就是"下电"的最终目标，关断它只能走设备状态机（见 2.6）。
- **收发器先行**：CAN 收发器在休眠前先做自己的 `STANDBY → SLEEP`，保留总线唤醒路径。

### 2.2 SPI 访问规则与三条纪律

- **硬件连接**：QSPI2（基址 `0xF0001E00`）Channel5 / SLSO5，CS 硬件控制低有效，2MHz。
- **16bit 帧格式**：`bit15=R/W，bit14:9=地址，bit8:1=数据，bit0=偶校验`（覆盖前 15bit）。
- **时序约束**：每个 16bit 帧一个独立 CS 脉冲；状态切换请求在 `DEVCTRLN` 帧的 **CS 上升沿**被芯片接管。

三条访问纪律：

1. **受保护寄存器序列**（`SYSPCFG0/1`、`WDCFG0`，`0x04~0x0A`）：`PROTCFG(0x03)` 解锁**连写 `0xAB, 0xEF, 0x56, 0x12`** → 写目标寄存器 → 加锁**连写 `0xDF, 0x34, 0xBE, 0xCA`**——各自连续发送，中间不得插入其它访问；受保护寄存器**回读为反码**（Vector 驱动校验 `数据 ^ 回读 == 0xFF`）；加锁后读 `PROTSTAT` 确认 `LOCK=1`。
2. **控制帧成对反码**：`DEVCTRL(0x15)` / `DEVCTRLN(0x16)` 必须紧邻成对写、互为逐位反码（`DEVCTRLN == ~DEVCTRL`），中间插入任何访问 → **`SYSSF.NO_OP` 静默拒收**（无错误帧、仅不生效——"写了没反应"先读它）。
3. **写操作 MISO 回环**：写操作硬件行为 `MISO == MOSI`——发 `0x8756` 应回 `0x8756`，回全 `0` 说明物理层或供电异常。

- **金标准帧对**（含偶校验位的完整帧字，抓帧比对用）：硬件 STANDBY = `0xAA09 + 0xADF7`；SBC 软件待机 = `0xAA05 + 0xADFB`（注：`0xADFB` 二进制含 12 个 `1` 满足全帧偶校验，若 Bit0 置 `0` 为 `0xADFA` 则会因奇校验触发 `SPISF.PARE`）。

### 2.3 监控器体系与喂养前置条件

TLF35584 包含窗口看门狗（`WDCFG0` 配置）、**ERR 错误监控**（`SYSPCFG1` bit3 `ERREN`）、电压监控（`VMONF` 位）等监控器。

- **铁律**：每个使能的监控器都要回答"谁去喂它"——硬件无电路喂、软件无人周期服务，就必须关掉，否则状态机不放行。
- **配置要点**：DaVinci `SbcInitConfig` 中 `SYSPCFG1` 的 POR 默认值为 `0x08`（`ERREN=1`）。若硬件上 ERR 引脚无电路喂养信号，会导致 `INITERR.ERRF` 置位，`INIT → NORMAL` 永久卡死。无硬件喂养电路时应将 `SYSPCFG1` 设为 `0x00`；若确实需要 ERR 监控，则必须硬件喂信号或软件周期驱动，满足 **≥3 个监测周期**。
- **教训四条**：
  1. **芯片 POR 默认值 ≠ 应用正确值**——InitConfig 逐位核对，特别是监控类使能位；
  2. 每个使能的监控器都要有明确的喂养者；
  3. 状态机卡死固定按诊断三板斧定位（见 2.4）；
  4. 冷热复位读值一致 ≠ 历史锁存，也可能是条件持续成立。

### 2.4 状态机、真状态判断与关键寄存器速查

- **硬件状态机**：`INIT(1) → NORMAL(2) → SLEEP(3) / STANDBY(4)`（`DEVSTAT.STATE` 字段）。
- **`INIT → NORMAL` 前置条件**：① 窗口看门狗已被服务或重配置；② ERR 监控已被服务（ERR 引脚 ≥3 个监测周期有效信号）**或被关闭**——任一不满足芯片就停在 INIT。
- **判断硬件真实状态**：`Sbc_SystemStatus.Mode` 只是驱动的记账，不是硬件事实；判断永远读 **`DEVSTAT(0x27).STATE`**（进入硬件断电后 SPI 已死，不可再读）。

状态机卡死诊断三板斧：

1. **`SYSSF(0x1D)`**：bit5 `NO_OP` 置位？是 → 写序列/反码/成对约束错了（通信本身正常）；
2. **`INITERR(0x1B)`**：`ERRF`/`VMONF`/看门狗位？→ 哪类前置条件不满足（**rw1c 且跨 MCU 复位保持**，需区分历史锁存与条件持续成立）；
3. **`DEVSTAT(0x27)`**：`STATE` = 芯片此刻真实状态，一切以它为准。

**关键寄存器速查表**：

| 寄存器 | 地址 | 要点 |
| --- | --- | --- |
| `PROTCFG` | `0x03` | 解锁连写 `0xAB,0xEF,0x56,0x12`；加锁 `0xDF,0x34,0xBE,0xCA`；`SYSPCFG0/1`、`WDCFG0` 受保护，`DEVCTRL/DEVCTRLN` **不**受保护 |
| `SYSPCFG0` | `0x04` | 唤醒使能位图（normal/standby/sleep 三套，进对应模式时写入）；sleep 值决定休眠期间 WKI 唤醒源 |
| `SYSPCFG1` | `0x05` | bit3=`ERREN`（错误监控），Init 建议 `0x00`（POR 默认 `0x08` 是坑，见 2.3） |
| `WDCFG0` | `0x08` | 看门狗配置 |
| `DEVCTRL` | `0x15` | bit2:0=`STATEREQ`（2=NORMAL、3=SLEEP、4=硬件 STANDBY，硬件处理后自清）；bit3=`VREFEN`；bit5=`COMEN`；bit6/7=`TRK1EN/TRK2EN`。**VUC 不在此寄存器，只由状态机决定** |
| `DEVCTRLN` | `0x16` | 必须 `= ~DEVCTRL` 逐位反码，与 `DEVCTRL` 紧邻成对写，否则 `SYSSF.NO_OP` 静默拒收 |
| `SYSSF` | `0x1D` | bit5=`NO_OP`（无效写标志，排查"写不生效"时读它） |
| `INITERR` | `0x1B` | INIT 期错误锁存：bit5=`ERRF`（ERR 监控失败）等；rw1c 且跨 MCU 复位保持 |
| `DEVSTAT` | `0x27` | bit2:0=`STATE`：1=INIT / 2=NORMAL / 3=SLEEP / 4=STANDBY（芯片真实状态，唯一可信源） |

### 2.5 复位后首帧错误与 SPI 相位配置

- **软复位 RX FIFO 排空**：TC3xx 应用复位不复位 QSPI 外设，上次运行残留接收字会导致 `Sbc_30_Tlf35584_Init` 首帧读取陈旧值并触发 DET。修复落点：在 `Spi_Init` 之后、`Sbc_30_Tlf35584_Init` 之前的初始化序列中显式排空 RX FIFO（`while (RXFIFOLEVEL != 0)` 读 `RXEXIT`）。
- **SPI 相位换算**：依据 TLF35584 数据手册（§13.1），SDI（MOSI）在 SCL **上升沿采样**、SDO 在 SCL 下降沿移出，配合 `CPOL=0`（空闲低电平）属于标准 **Motorola SPI Mode 0（`CPOL=0, CPHA=0`）**。AURIX QSPI 的 **`ECON.CPH` 与 Motorola `CPHA` 语义一致（`ECON.CPH == CPHA`）**：`CPH=0` 表示后沿移出、前沿采样（Mode 0 when `CPOL=0`），`CPH=1` 表示前沿移出、后沿采样（Mode 1 when `CPOL=0`），且 QSPI `ECON` 复位值 `0x1450` 默认 `CPH=1, CPOL=0`（Mode 1）。因此接入 TLF35584 时 EB tresos 中 `SpiJob_SBC` 的 Clock Phase 必须配为 **`0`**（`CPH=0, CPOL=0`）：

| Motorola 模式 | CPOL | CPHA | 主机移出沿 | 从机采样沿 | AURIX `ECON.CPH` | MCAL 配置 |
| --- | --- | --- | --- | --- | --- | --- |
| **Mode 0 ← TLF35584** | **0** | **0** | **下降沿（后沿）** | **上升沿（前沿）** | **0** | **`CPH=0, CPOL=0` ✓** |
| Mode 1 | 0 | 1 | 上升沿（前沿） | 下降沿（后沿） | 1 | `CPH=1, CPOL=0` |
| Mode 2 | 1 | 0 | 上升沿（后沿） | 下降沿（前沿） | 0 | `CPH=0, CPOL=1` |
| Mode 3 | 1 | 1 | 下降沿（前沿） | 上升沿（后沿） | 1 | `CPH=1, CPOL=1` |

### 2.6 下电状态切换与 Vector/芯片手册命名映射

Vector 驱动的 `CanSetMode` 状态迁移真值表决定了不能从 `NORMAL` 一步请求 `SLEEP`：

| 当前软件模式 | 请求模式 | 结果 |
| --- | --- | --- |
| `NORMAL` | `STANDBY` | ✓ 放行（写 `DEVCTRLstandby \| 0x02`，芯片仍 NORMAL、VUC 不断电） |
| `NORMAL` | `SLEEP` | ✗ 直接拒绝（一个 SPI 帧都不发） |
| `STANDBY(2)` | `SLEEP(3)` | ✓ 放行 → 发 `0x04/0xFB` 帧（完整帧字 `0xAA09+0xADF7`），硬件断电 |

**下电修复与三条纪律**（图见第 3 节）：

1. **代码修改位置**：在 `EcuM_AL_SwitchOff` 内、收发器 `STANDBY → SLEEP` 之后，**连续调用**两次 `Sbc_SetMode`——第一次 `STANDBY`（关闭辅助轨并推进软件状态机），第二次 `SLEEP`（真正下电）。
2. **三条纪律**：两步必须连续调用；第二步返回后**不再访问 SBC**（含 `Sbc_GetStatus`——SPI 已死）；`SLEEP` 后一切结束（进 `while(1)` 等断电）。
3. **DaVinci 配套修改**：`SbcEnableSupplyStandby` 五项（`TRK1 / TRK2 / LDO_Com / VoltRef / LDO_Stby`）全部 `true → false`（生成 `SupplyConfig={0xE8,0x00,0x01,0x01,0x00}`）——不修则第一步不关辅助轨；但单独修改此项不足以断 VUC。
4. **验证金标准**：SPI 抓帧第 4 步出现 `0xAA09+0xADF7`；VUC 在发帧后数十 ms 内掉 0；唤醒实测（CAN 总线报文唤醒 + KL30 掉电恢复各一次）。

**Vector 与芯片手册的命名错位对照**（非 bug，属 AUTOSAR EcuM 语义抽象层映射）：

| Vector API 模式 | 驱动写 `STATEREQ` | 芯片实际硬件态 | VUC | 唤醒后 |
| --- | --- | --- | --- | --- |
| `NORMAL` | 2 | `NORMAL` | ON | — |
| **`STANDBY`** | **2（强制）** | **仍是 `NORMAL`**（仅辅助轨切配置） | **ON** | `SetMode(NORMAL)`，MCU 全程不断电 |
| **`SLEEP`** | **4** | **硬件 `STANDBY`** | **OFF（实测）** | `WKI → INIT → 冷启动 → 重新 Init` |
| （驱动不支持） | 3 | 芯片 `SLEEP`（μC 热待机） | ON | WAKE 态中断唤醒，MCU 不重启 |

## 3. 关键时序与图

### 13.5 下电状态切换

![下电修复：两步连调的最小改法](assets/ch13-1.svg)
> 图：展示 `EcuM_AL_SwitchOff` 内收发器 `STANDBY→SLEEP` 后连续调用 `Sbc_SetMode(STANDBY)` 与 `Sbc_SetMode(SLEEP)` 的最小代码改法及三条执行纪律。

![完整下电时序（五步）](assets/ch13-2.svg)
> 图：展示从 BswM 关机请求、收发器先行休眠到两次 `Sbc_SetMode` 下电及数十 ms 内 VUC 掉 0 的五步完整链路。

## 4. 常见问题汇总

### 4.1 TLF35584 卡 INIT→NORMAL：ERREN 使能无人喂

- **问题**：SPI 通信已打通但 `Sbc_30_Tlf35584_Init` 最后一步 `DEVSTAT` 校验失败进入 DET，状态机卡死在 `INIT`。
- **现象**：寄存器读写与保护序列均正常，`DEVSTAT` 校验期望 `STATE=2`（NORMAL），实测恒为 `1`（INIT）；读 `INITERR=0x20`（`ERRF` 位锁定），冷复位与热复位后读值完全一致。
- **根因**：`INIT → NORMAL` 要求窗口看门狗与 ERR 监控均已服务或关闭。DaVinci `SbcInitConfig` 中 `SYSPCFG1=0x08`（bit3 `ERREN=1`），该值恰与芯片 POR 默认值相同而未被怀疑；但硬件上 ERR 引脚无电路喂养监控信号，`ERRF` 持续置位导致前置条件永不满足。利用 `DbgDevstat / DbgDevctrl / DbgSyssf / DbgIniterr / DbgSyspcfg` 五变量取证可见 `SYSSF=0`（排除写拒收）、`INITERR=0x20`（锁定 ERRF）、`DEVSTAT=1`（卡 INIT）。此外 `INITERR` 为 rw1c 且跨复位保持，冷热复位读值一致也可能是条件持续成立而非历史残留。
- **解决**：在 DaVinci `SbcInitConfig` 将 `SYSPCFG1` 由 `0x08` 改为 `0x00`（关闭 `ERREN`）后重新生成，`INIT → NORMAL` 正常放行。若应用确实需要 ERR 监控，则必须硬件接驱动或软件周期驱动信号并满足 ≥3 个监测周期。
- **预防**：逐位核对 InitConfig 与 POR 默认值差异，严禁"使能监控器却无人喂养"；状态机卡死固定走 `SYSSF(0x1D)` → `INITERR(0x1B)` → `DEVSTAT(0x27)` 三板斧取证。

### 4.2 SPI 复位后首帧读值全错（QSPI RX FIFO 残留）

- **问题**：上电或调试器应用复位后，`Sbc_30_Tlf35584_Init` 首次 SPI 读寄存器取到错误值并触发 DET。
- **现象**：`Sbc_30_Tlf35584_Init` 首帧读值全错或超时，读 `QSPI2 STATUS.RXFIFOLEVEL != 0`；完全断电再上电**不复现**，软复位后**必现**。
- **根因**：TC3xx 应用复位不会复位 QSPI 外设，上次运行遗留在 RX FIFO 中的陈旧接收字被本次 SBC 驱动首次读取当作芯片响应取走，导致反码校验（`数据 ^ 回读 == 0xFF`）失败。
- **解决**：在 `Spi_Init` 之后、`Sbc_30_Tlf35584_Init` 之前的初始化序列中显式排空 RX FIFO（`while (RXFIFOLEVEL != 0)` 连续读取 `RXEXIT` 弹空），排空后首帧即恢复正常。
- **预防**：凡"完全断电正常、软复位必现的首帧错误"，第一排查外设 FIFO/状态残留（适用于 SBC、收发器、传感器等所有外挂 SPI 器件）。

### 4.3 SPI 整帧固定 1-bit 移位（CPH/CPHA 相位配错）

- **问题**：TLF35584 受保护寄存器写后回读反码校验全部失败，数据呈系统性移位。
- **现象**：`数据 ^ 回读 == 0xFF` 校验全败；示波器抓原始帧逐位比对发现所有位呈固定 1-bit 位移（"整体移一位就对上"）。
- **根因**：TLF35584 固定为 SPI **Mode 0** 从机（`CPOL=0, CPHA=0`，SDI 在 SCL 上升沿采样、SDO 下降沿移出）。AURIX `ECON.CPH` 与 Motorola `CPHA` 语义一致（`ECON.CPH == CPHA`），而 QSPI `ECON` 复位值 `0x1450` 默认 `CPH=1`（Mode 1，主机在上升沿移出 MOSI、下降沿采样 MISO），导致"主机换数据"与"从机采数据"撞在同一个上升沿，每位采到偏移 1-bit 的值。
- **解决**：在 EB tresos 中将 `SpiJob_SBC` 的 Clock Phase 从 `1` 改为 `0` 并重新生成（`Spi_PBcfg.c` 中 `(CPH, CPOL)` 由 `(1,0)` 变为 `(0,0)`，匹配 Mode 0），修复后反码校验 7/7 全部通过。
- **预防**：AURIX 平台接入任何 SPI 器件前先按 `ECON.CPH == CPHA` 核对极性/相位并纳入评审 checklist；遇到全数据固定错位 N bit 时优先抓原始波形比对边沿。

### 4.4 休眠下电不掉电：Vector STANDBY 语义与两步切换

- **问题**：整车关机流程执行完毕且软件日志显示下电成功，但 ECU 实测静态电流维持、MCU 不断电。
- **现象**：NvM 落盘与收发器 `STANDBY→SLEEP` 完成，`EcuM_AL_SwitchOff` 停在末尾 `while(1)`；`Sbc_SystemStatus.Mode` 显示 STANDBY 成功，但万用表实测 VUC 持续供电；同硬件旧版自写驱动正常。
- **根因**：存在三层叠加原因：① 反汇编 `Sbc_Ll_Sys_SetMode` 证实 Vector 的 `STANDBY` 分支强制写 `DEVCTRLstandby | 0x02`（`STATEREQ=2=NORMAL`），仅切换辅助轨而不关 VUC，真正关 VUC（硬件 `STANDBY`，`STATEREQ=4`）对应的是 Vector 的 **`SLEEP`**；② 驱动写完 STANDBY 后回读 `DEVSTAT` 校验 `STATE=2` 必然通过，造成"下电成功"假象（`Sbc_SystemStatus.Mode` 仅是驱动记账）；③ `CanSetMode` 真值表拒绝 `NORMAL → SLEEP`（一帧 SPI 都不发），仅允许 `STANDBY(2) → SLEEP(3)`，因此单独改目标模式为 `SLEEP` 无效。
- **解决**：在 `EcuM_AL_SwitchOff`（收发器 `STANDBY→SLEEP` 后）连续调用 `Sbc_SetMode(STANDBY)` 与 `Sbc_SetMode(SLEEP)`（发 `0xAA09+0xADF7` 帧对）；第二步返回后禁止再访问 SBC；配套将 DaVinci `SbcEnableSupplyStandby` 五项全设为 `false`。
- **预防**：下电调试必须以硬件主轨实测（VUC 掉 0）与 SPI 抓帧（`0xAA09+0xADF7`）作为验收金标准，切勿轻信驱动内部状态变量；阅读 Vector SBC TR 时先建立与芯片手册的状态命名映射表。

## 5. 踩坑清单 / 经验法则

- [ ] **POR 默认值核对**：逐位检查 `SbcInitConfig`（尤其 `SYSPCFG1.ERREN`、`WDCFG0`），绝不直接沿用芯片 POR 默认值 `0x08`。
- [ ] **监控器喂养闭环**：每个使能的监控器必须明确"谁来喂"，无硬件/软件喂养者必须关闭。
- [ ] **保护序列与成对反码**：`PROTCFG` 解锁/加锁序列及 `DEVCTRL/DEVCTRLN` 反码帧对中间禁止插帧；写不生效先查 `SYSSF.NO_OP`。
- [ ] **以硬件寄存器为准**：判断状态只看 `DEVSTAT(0x27).STATE`，`INITERR(0x1B)` 需注意 rw1c 跨复位保持特性。
- [ ] **软复位排空 RX FIFO**：在 `Spi_Init` 后、`Sbc_30_Tlf35584_Init` 前排空 QSPI RX FIFO，消除软复位首帧误判。
- [ ] **SPI 相位换算**：记住 AURIX `ECON.CPH == CPHA`，TLF35584（Mode 0，SDI 上升沿采样）必须配 `CPH=0, CPOL=0`。
- [ ] **两步下电与禁访纪律**：`EcuM_AL_SwitchOff` 必须先 `STANDBY` 再 `SLEEP` 连调，且第二步后禁止调用 `Sbc_GetStatus` 等任何 SBC 接口；`SbcEnableSupplyStandby` 五项全置 `false`。
- [ ] **双金标准验收**：SPI 抓帧确认 `0xAA09+0xADF7` + 实测 VUC 数十 ms 内掉 0 + 实测 CAN 唤醒与 KL30 恢复。

## 6. 关联概念卡

- [SBC与PMIC：ECU 的心脏起搏器](../../../02-芯片与体系结构/2-L2进阶/芯片行业版图/04-SBC与PMIC.md)
- [KL30-KL15供电](../../../03-硬件基础/2-L2进阶/ECU硬件常识/01-KL30-KL15供电.md)
- [唤醒电路](../../../03-硬件基础/2-L2进阶/ECU硬件常识/02-唤醒电路.md)
- [SPI时序](../../../04-MCAL与外设驱动/2-L2进阶/Spi/01-SPI时序.md)
- [SPI MCAL配置要点](../../../04-MCAL与外设驱动/2-L2进阶/Spi/04-MCAL配置要点.md)
- [看门狗原理](../../../04-MCAL与外设驱动/2-L2进阶/Wdg/01-看门狗原理.md)
- [EcuM上下电时序](../../../07-AUTOSAR架构/2-L2进阶/系统服务栈/EcuM/02-上下电时序.md)
- [睡眠电流假醒排查](../../../09-调试与测试/3-L3高级/调试方法论/04-睡眠电流假醒.md)
- [WdgM与Windowed-WDT](../../../11-功能安全与信息安全/2-L2进阶/看门狗与监控/01-WdgM与Windowed-WDT.md)
