#ifndef SVPWM_1R_H
#define SVPWM_1R_H

#include "foc_types.h"

/*
 * 单电阻移相 SVPWM 输出结构：
 * - duty_h1 / duty_h2: 中心对齐前半周期与后半周期各相高电平占空比 [0, 32767]
 * - duty_avg / shift:  等效硬件定时器参数（均值占空比 + 对称边沿偏移）
 * - trig0 / trig1:     前半周期两个 ADC 采样点位置 [0, 32767]
 * - samp0 / samp1:     两个触发点对应的物理重构相（含窄窗回退 OLD 标记）
 */
typedef struct {
    iq15_t duty_h1[3];
    iq15_t duty_h2[3];
    iq15_t duty_avg[3];
    iq15_t shift[3];
    iq15_t trig0;
    iq15_t trig1;
    foc_samp_phase_t samp0;
    foc_samp_phase_t samp1;
    uint8_t sector;
} svpwm_1r_out_t;

void svpwm_1r_calc(foc_ab_t v_ab, iq15_t min_samp_win, iq15_t samp_guard, svpwm_1r_out_t *out);

foc_abc_t svpwm_1r_reconstruct(iq15_t i0,
                               iq15_t i1,
                               foc_samp_phase_t samp0,
                               foc_samp_phase_t samp1,
                               const foc_abc_t *prev_abc);

#endif /* SVPWM_1R_H */
