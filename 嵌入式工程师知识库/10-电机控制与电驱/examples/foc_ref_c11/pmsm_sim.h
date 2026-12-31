#ifndef PMSM_SIM_H
#define PMSM_SIM_H

#include "foc_types.h"
#include "svpwm_1r.h"

/*
 * 离散 PMSM + 水泵二次方液压负载被控对象模型（PC 仿真验证专用）：
 * - 输入：foc_ctrl 输出的静止系调制电压矢量 + 母线电压 + 负载系数
 * - 输出：模拟单电阻采样窗两个触发时刻的母线瞬时电流 adc_i0 / adc_i1（Q15）
 */
typedef struct {
    double pole_pairs;
    double rs_ohm;
    double ld_h;
    double lq_h;
    double psi_f_wb;
    double inertia_kgm2;
    double viscous_b;
    double pump_load_k;     /* 水泵负载转矩系数: T_load = load_base + pump_load_k * wm^2 */
    double load_base_nm;
    double i_base_a;

    /* 物理状态变量 */
    double id_a;
    double iq_a;
    double wm_rad_s;
    double theta_e_rad;
} pmsm_sim_t;

void pmsm_sim_init(pmsm_sim_t *sim, double i_base_a);
void pmsm_sim_step(pmsm_sim_t *sim,
                   double dt_s,
                   foc_ab_t v_ab_q15,
                   double vbus_v,
                   const svpwm_1r_out_t *svpwm,
                   uint8_t pwm_enabled,
                   iq15_t *out_adc_i0,
                   iq15_t *out_adc_i1);
int16_t pmsm_sim_mech_rpm(const pmsm_sim_t *sim);

#endif /* PMSM_SIM_H */
