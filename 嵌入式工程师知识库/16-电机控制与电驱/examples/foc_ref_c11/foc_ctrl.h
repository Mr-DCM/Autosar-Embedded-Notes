#ifndef FOC_CTRL_H
#define FOC_CTRL_H

#include "foc_types.h"
#include "iq_math.h"
#include "svpwm_1r.h"
#include "flux_obs.h"

typedef struct {
    uint8_t  pole_pairs;
    uint16_t pwm_freq_hz;
    uint16_t rs_mohm;
    uint16_t ls_uh;
    int32_t  i_base_ma;

    /* 启动参数 */
    uint16_t align_dly_ticks;   /* 预留直流偏置对齐时间 (10 kHz tick) */
    iq15_t   start_cur_q15;     /* I/F 强拖电流 */
    int16_t  if_start_rpm;      /* 强拖起始机械转速 */
    int16_t  if_end_rpm;        /* 强拖目标机械转速 */
    int16_t  if_acc_erpm_s;     /* 强拖电角加速度 (erpm/s) */
    int16_t  otc_spd_rpm;       /* 允许切闭环最低机械转速 */
    angle_q15_t otc_err_max;    /* 切闭环角度差门限 */
    uint16_t otc_timeout_ticks; /* I/F 超时强制切闭环节拍数 */
    angle_q15_t otc_blend_step; /* Otc 角度差斜坡归零步长 */

    /* 双环与保护参数 */
    int16_t  spd_max_rpm;
    int16_t  spd_ramp_rpm_ms;
    iq15_t   iq_max_q15;
    iq15_t   sw_oc_set_q15;     /* 过流触发阈值 */
    iq15_t   sw_oc_rst_q15;     /* 过流滞回恢复阈值 */
    uint16_t sw_oc_deb_ms;      /* 过流消抖时间 */
    int16_t  stall_spd_min_rpm; /* 堵转转速门限 */
    iq15_t   stall_cur_min_q15; /* 堵转电流门限 */
    uint16_t stall_deb_ms;      /* 堵转消抖时间 */

    /* 水泵功率/母线电流双限幅参数 */
    int32_t  pwr_limit_mw;      /* 总功率上限 (mW) */
    int32_t  ibus_limit_ma;     /* 母线电流上限 (mA) */
    int16_t  pump_low_spd_rpm;  /* 限功降速最低保护转速 (机械 rpm) */
    iq15_t   pwr_ff_k;          /* 前馈系数 (Iq_max ∝ Vbus / omega) */
    iq15_t   ibus_trim_max_q15; /* 慢速母线电流闭环最大下压量 */

    /* MTPA 与弱磁参数 */
    angle_q15_t mtpa_lead_ang;  /* 基准 MTPA 超前角 */
    angle_q15_t fw_ang_max;     /* 最大弱磁追加超前角 */
} foc_ctrl_cfg_t;

typedef struct {
    foc_ctrl_cfg_t   cfg;
    foc_ctrl_state_t ctrl_sta;
    foc_dloop_state_t dloop_sta;
    foc_fault_flags_t faults;
    foc_snapshot_t   snapshot;

    /* 外部输入与实时物理测量 */
    uint8_t  cmd_on;
    uint8_t  cmd_clear_fault;
    int16_t  cmd_spd_rpm;
    uint16_t vbus_0p01v;

    /* 内部控制与滤波变量 */
    uint8_t     pwm_enabled;
    foc_abc_t   i_abc_prev;
    foc_abc_t   i_abc_fb;
    foc_ab_t    i_ab_fb;
    foc_dq_t    i_dq_fb;
    foc_dq_t    ref_idq;
    foc_dq_t    ref_idq_ramp;
    foc_dq_t    v_dq;
    foc_ab_t    v_ab;
    angle_q15_t theta_use;
    uint8_t     vdq_limited;
    svpwm_1r_out_t svpwm;

    /* 无感观测器与状态机辅助 */
    flux_obs_t  obs;
    uint16_t    align_cnt;
    uint16_t    if_cnt;
    int32_t     if_erpm_q15;
    angle_q15_t if_theta;
    int32_t     otc_theta_err_q24;
    angle_q15_t otc_err_prev;
    uint8_t     otc_err_deb_cnt;
    uint8_t     otc_ready;

    /* PI 控制器 */
    iq_pi24_t   pi_id;
    iq_pi24_t   pi_iq;
    iq_pi24_t   pi_spd;
    iq_pi24_t   pi_fw;

    /* 弱磁与母线突变瞬态抑制 */
    angle_q15_t weak_ang;
    iq15_t      last_vbus_0p01v;
    iq15_t      vbus_damp_q15;

    /* 外环与限功/限流中间变量 */
    int16_t     spd_fb_rpm;
    int16_t     spd_ramp_erpm;
    int16_t     spd_ref_out_erpm;
    int16_t     pwr_lim_last_erpm;
    int32_t     pwr_lim_integ;
    iq15_t      ref_trq_ff_q15;
    iq15_t      ibus_trim_q15;
    iq15_t      ref_trq_max_q15;
    iq15_t      is_mag_q15;
    iq_lpf16_t  is_lpf;
    iq_lpf16_t  spd_lpf;
    iq_lpf16_t  vbus_lpf;
    int32_t     est_pwr_mw;
    int32_t     est_ibus_ma;
    int32_t     ibus_lpf_ma;

    /* 保护消抖计数器 */
    uint16_t    oc_deb_cnt;
    uint8_t     sw_oc_latched;
    uint16_t    stall_deb_cnt;
    uint8_t     stall_latched;
} foc_ctrl_t;

void foc_ctrl_default_cfg(foc_ctrl_cfg_t *cfg);
void foc_ctrl_init(foc_ctrl_t *ctx, const foc_ctrl_cfg_t *cfg);

/* 10 kHz 高频核心中断入口：采样重构 -> 观测 -> 内环状态机 -> Id/Iq 环 -> 移相 SVPWM */
void foc_ctrl_step_hf(foc_ctrl_t *ctx, iq15_t adc_i0, iq15_t adc_i1, uint16_t vbus_0p01v);

/* 1 kHz 低频主循环入口：电流/功率估算 -> 双层限功限流 -> 速度环 -> 过流/堵转保护 -> 黑匣子锁存 */
void foc_ctrl_step_lf(foc_ctrl_t *ctx);

/* 外部注入硬件过流等硬故障（立即封锁 PWM 并触发快照锁存） */
void foc_ctrl_inject_hw_fault(foc_ctrl_t *ctx, uint32_t fault_mask);

#endif /* FOC_CTRL_H */
