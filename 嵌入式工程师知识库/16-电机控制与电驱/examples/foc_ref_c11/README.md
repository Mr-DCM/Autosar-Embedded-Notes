# foc_ref_c11 — 车规无感 FOC 定点 C11 教学与仿真参考库

> 上级目录：[16-电机控制与电驱](../../README.md)

## 定位

本目录为 **全原创、零第三方版权依赖、纯 ISO C11** 的定点无感 FOC 教学与闭环仿真参考实现，专为在 PC 上复现无 FPU 车规水泵控制核心算法而编写，不依赖特定厂商寄存器或商业静态库。

## 文件清单

| 文件 | 职责 | 对应知识库笔记 |
|---|---|---|
| [foc_types.h](foc_types.h) | Q15/Q24 定点类型、四层状态枚举、故障位域与故障黑匣子快照结构 | [03-无FPU定点数学IQMath与坐标变换](../../1-L1基础/电机物理与基础/03-无FPU定点数学IQMath与坐标变换.md) |
| [iq_math.h](iq_math.h) / [iq_math.c](iq_math.c) | 象限折叠 sin/cos、定点 atan2、牛顿整型开方、圆限幅、LPF 与反算抗饱和 PI | [03-无FPU定点数学IQMath与坐标变换](../../1-L1基础/电机物理与基础/03-无FPU定点数学IQMath与坐标变换.md) |
| [clarke_park.h](clarke_park.h) | 等幅值 Clarke、Park、InvPark 内联定点变换 | [03-无FPU定点数学IQMath与坐标变换](../../1-L1基础/电机物理与基础/03-无FPU定点数学IQMath与坐标变换.md) |
| [svpwm_1r.h](svpwm_1r.h) / [svpwm_1r.c](svpwm_1r.c) | 零序注入 SVPWM、双边非对称移相扩大采样窗、单电阻电流重构 | [01-SVPWM原理与双边移相单电阻重构](../../2-L2进阶/SVPWM与单电阻采样/01-SVPWM原理与双边移相单电阻重构.md) |
| [flux_obs.h](flux_obs.h) / [flux_obs.c](flux_obs.c) | 自适应截止频率 LPF 磁链观测器、动态电感缩放、环形缓冲差分测速与前馈 PLL | [01-无感磁链观测器与PLL角度跟踪](../../2-L2进阶/闭环控制与观测器/01-无感磁链观测器与PLL角度跟踪.md) |
| [foc_ctrl.h](foc_ctrl.h) / [foc_ctrl.c](foc_ctrl.c) | 10 kHz 内环 + 1 kHz 外环控制器（I/F 启动、Otc 融切、弱磁、双层限功限流、保护快照） | [02-无感启动策略与四层状态机协同](../../2-L2进阶/闭环控制与观测器/02-无感启动策略与四层状态机协同.md) |
| [pmsm_sim.h](pmsm_sim.h) / [pmsm_sim.c](pmsm_sim.c) | 离散 PMSM 与水泵二次方负载仿真模型 | [01-电子水泵无感FOC执行器工程落地](../../../12-项目实战/2-L2进阶/车规电子水泵FOC实战/01-电子水泵无感FOC执行器工程落地.md) |
| [main_test.c](main_test.c) | 5 组闭环与边界断言自测 | [03-实时波形调试与量产代码审阅清单](../../3-L3高级/高阶控制与保护/03-实时波形调试与量产代码审阅清单.md) |
| [Makefile](Makefile) / [build_and_test.ps1](build_and_test.ps1) | Linux/macOS CI 与 Windows 本地一键编译仿真脚本 | — |

## 本地编译与运行

Windows（PowerShell + MinGW GCC）：

```powershell
powershell -ExecutionPolicy Bypass -File "嵌入式工程师知识库/16-电机控制与电驱/examples/foc_ref_c11/build_and_test.ps1"
```

Linux / macOS：

```bash
make -C 嵌入式工程师知识库/16-电机控制与电驱/examples/foc_ref_c11 test
```
