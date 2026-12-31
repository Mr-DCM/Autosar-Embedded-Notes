#ifndef FOC_TYPES_H
#define FOC_TYPES_H

#include <stdint.h>
#include <stddef.h>

/*
 * 定点数据格式约定（面向无 FPU 车规 Cortex-M0+/M23 控制器）：
 * - iq15_t: Q15 有符号定点数，[-32768, 32767] 映射 [-1.0, +1.0)
 * - iq24_t: Q24 有符号定点数，用于高精度 PI 积分与参数配置
 * - iq30_t: 中间乘加扩展定点数
 * - angle_q15_t: 电角度定点表示，[-32768, 32767] 映射 [-pi, +pi)
 */
typedef int16_t iq15_t;
typedef int32_t iq24_t;
typedef int32_t iq30_t;
typedef int16_t angle_q15_t;

#define FOC_IQ15_SHIFT      (15u)
#define FOC_IQ24_SHIFT      (24u)
#define FOC_IQ24_TO_15_SH   (9u)
#define FOC_IQ15_MAX        ((iq15_t)32767)
#define FOC_IQ15_MIN        ((iq15_t)-32768)
#define FOC_IQ15(x)         ((iq15_t)((x) * 32767.0))
#define FOC_IQ24(x)         ((iq24_t)((x) * 16777215.0))

#define FOC_IQ15_SQRT3      ((int32_t)56754) /* sqrt(3) * 32768 */
#define FOC_IQ15_INVSQRT3   ((int32_t)18918) /* (1/sqrt(3)) * 32768 */

typedef struct {
    iq15_t a;
    iq15_t b;
    iq15_t c;
} foc_abc_t;

typedef struct {
    iq15_t alpha;
    iq15_t beta;
} foc_ab_t;

typedef struct {
    iq15_t d;
    iq15_t q;
} foc_dq_t;

typedef struct {
    iq15_t sin_val;
    iq15_t cos_val;
} foc_sincos_t;

/* 单电阻采样本周期/上一周期采样相标识 */
typedef enum {
    FOC_SAMP_NONE = 0u,
    FOC_SAMP_POS_A,
    FOC_SAMP_POS_B,
    FOC_SAMP_POS_C,
    FOC_SAMP_NEG_A,
    FOC_SAMP_NEG_B,
    FOC_SAMP_NEG_C,
    FOC_SAMP_OLD_A,
    FOC_SAMP_OLD_B,
    FOC_SAMP_OLD_C
} foc_samp_phase_t;

/* 外环应用层状态（1 kHz） */
typedef enum {
    FOC_CTRL_INIT = 0u,
    FOC_CTRL_READY,
    FOC_CTRL_OPEN_LOOP,
    FOC_CTRL_RUN,
    FOC_CTRL_STOP,
    FOC_CTRL_FAULT
} foc_ctrl_state_t;

/* 内环电流/启动状态（10 kHz） */
typedef enum {
    FOC_DLOOP_INIT = 0u,
    FOC_DLOOP_READY,
    FOC_DLOOP_ALIGN_DLY,
    FOC_DLOOP_IF_RAMP,
    FOC_DLOOP_OTC_BLEND,
    FOC_DLOOP_FOC_RUN,
    FOC_DLOOP_STOP,
    FOC_DLOOP_FAULT
} foc_dloop_state_t;

/* 故障位域（综合硬故障与软件保护） */
typedef union {
    uint32_t word;
    struct {
        uint32_t hw_oc      : 1; /* 硬件比较器过流 */
        uint32_t sw_oc      : 1; /* 软件合成电流过流 */
        uint32_t stall      : 1; /* 机械堵转 */
        uint32_t vbus_ov    : 1; /* 母线过压 */
        uint32_t vbus_uv    : 1; /* 母线欠压 */
        uint32_t open_phase : 1; /* 静态或在线缺相 */
        uint32_t adc_offset : 1; /* 运放偏置校准超限 */
        uint32_t reserved   : 25;
    } bits;
} foc_fault_flags_t;

/* 故障黑匣子冻结帧快照（首次故障触发瞬间锁存） */
typedef struct {
    uint8_t  locked;
    uint8_t  ctrl_state;
    uint8_t  dloop_state;
    uint32_t fault_word;
    uint16_t vbus_0p01v;
    int32_t  ibus_ma;
    int16_t  ref_spd_rpm;
    int16_t  fb_spd_rpm;
    iq15_t   ref_id;
    iq15_t   ref_iq;
    iq15_t   fb_id;
    iq15_t   fb_iq;
    iq15_t   ref_vd;
    iq15_t   ref_vq;
    uint16_t oc_deb_cnt;
    uint16_t stall_deb_cnt;
} foc_snapshot_t;

#endif /* FOC_TYPES_H */
