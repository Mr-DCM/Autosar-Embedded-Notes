#ifndef CLARKE_PARK_H
#define CLARKE_PARK_H

#include "iq_math.h"

/* 等幅值 Clarke 变换：I_alpha = Ia, I_beta = (Ib - Ic) / sqrt(3) */
static inline foc_ab_t foc_clarke(foc_abc_t abc)
{
    foc_ab_t ab;
    int32_t beta = (((int32_t)abc.b - (int32_t)abc.c) * FOC_IQ15_INVSQRT3) >> FOC_IQ15_SHIFT;
    ab.alpha = abc.a;
    ab.beta  = iq_clamp_i16(beta, FOC_IQ15_MIN, FOC_IQ15_MAX);
    return ab;
}

/* Park 变换：alpha-beta 静止坐标系 -> d-q 旋转坐标系 */
static inline foc_dq_t foc_park(foc_ab_t ab, angle_q15_t theta)
{
    foc_sincos_t sc = iq_sincos_q15(theta);
    foc_dq_t dq;

    dq.d = (iq15_t)((((int32_t)ab.alpha * (int32_t)sc.cos_val) +
                     ((int32_t)ab.beta  * (int32_t)sc.sin_val)) >> FOC_IQ15_SHIFT);
    dq.q = (iq15_t)((((int32_t)ab.beta  * (int32_t)sc.cos_val) -
                     ((int32_t)ab.alpha * (int32_t)sc.sin_val)) >> FOC_IQ15_SHIFT);
    return dq;
}

/* 反 Park 变换：d-q 旋转坐标系 -> alpha-beta 静止坐标系 */
static inline foc_ab_t foc_inv_park(foc_dq_t dq, angle_q15_t theta)
{
    foc_sincos_t sc = iq_sincos_q15(theta);
    foc_ab_t ab;

    ab.alpha = (iq15_t)((((int32_t)dq.d * (int32_t)sc.cos_val) -
                         ((int32_t)dq.q * (int32_t)sc.sin_val)) >> FOC_IQ15_SHIFT);
    ab.beta  = (iq15_t)((((int32_t)dq.q * (int32_t)sc.cos_val) +
                         ((int32_t)dq.d * (int32_t)sc.sin_val)) >> FOC_IQ15_SHIFT);
    return ab;
}

#endif /* CLARKE_PARK_H */
