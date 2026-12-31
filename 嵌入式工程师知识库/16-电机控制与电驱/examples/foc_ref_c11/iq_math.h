#ifndef IQ_MATH_H
#define IQ_MATH_H

#include "foc_types.h"

/* 带限幅状态与抗积分饱和反算的 IQ24 PI 控制器 */
typedef struct {
    iq24_t kp;
    iq24_t ki;
    iq24_t kp_max;
    iq24_t ki_max;
    iq24_t out_max;
    iq24_t comp_kp;
    iq24_t comp_ki;
    iq24_t output;
} iq_pi24_t;

/* 一阶定点低通滤波器：y[k] = (alpha * x[k] + beta * y[k-1]) >> 15 */
typedef struct {
    int16_t alpha;
    int16_t beta;
    int32_t acc;
    int16_t out;
} iq_lpf16_t;

static inline int16_t iq_clamp_i16(int32_t v, int16_t lo, int16_t hi)
{
    if (v < (int32_t)lo) {
        return lo;
    }
    if (v > (int32_t)hi) {
        return hi;
    }
    return (int16_t)v;
}

static inline int32_t iq_clamp_i32(int32_t v, int32_t lo, int32_t hi)
{
    if (v < lo) {
        return lo;
    }
    if (v > hi) {
        return hi;
    }
    return v;
}

static inline int32_t iq_abs_i32(int32_t v)
{
    return (v < 0) ? -v : v;
}

static inline int8_t iq_sign_i32(int32_t v)
{
    if (v > 0) {
        return 1;
    }
    if (v < 0) {
        return -1;
    }
    return 0;
}

/* 无符号 16-bit 补码转回 [-32768, 32767]，避免 C11 有符号溢出 UB */
static inline angle_q15_t iq_angle_from_u16(uint16_t u)
{
    return (u <= 32767u) ? (angle_q15_t)u : (angle_q15_t)((int32_t)u - 65536);
}

static inline angle_q15_t iq_angle_add(angle_q15_t a, angle_q15_t b)
{
    return iq_angle_from_u16((uint16_t)((uint16_t)a + (uint16_t)b));
}

static inline angle_q15_t iq_angle_diff(angle_q15_t a, angle_q15_t b)
{
    return iq_angle_from_u16((uint16_t)((uint16_t)a - (uint16_t)b));
}

static inline iq15_t iq_ramp_i16(iq15_t dst, iq15_t src, iq15_t step)
{
    int32_t diff = (int32_t)dst - (int32_t)src;
    if (diff > (int32_t)step) {
        return (iq15_t)((int32_t)src + (int32_t)step);
    }
    if (diff < -(int32_t)step) {
        return (iq15_t)((int32_t)src - (int32_t)step);
    }
    return dst;
}

static inline int32_t iq_ramp_i32(int32_t dst, int32_t src, int32_t step)
{
    int64_t diff = (int64_t)dst - (int64_t)src;
    if (diff > (int64_t)step) {
        return src + step;
    }
    if (diff < -(int64_t)step) {
        return src - step;
    }
    return dst;
}

foc_sincos_t iq_sincos_q15(angle_q15_t theta);
angle_q15_t  iq_atan2_q15(int32_t y, int32_t x);
int32_t      iq_sqrt_i32(int32_t x);
foc_dq_t     iq_circle_limit(foc_dq_t vdq, iq15_t max_mag, uint8_t *limited);

void   iq_pi24_reset(iq_pi24_t *pi);
iq24_t iq_pi24_step(iq_pi24_t *pi, iq24_t ref, iq24_t fb);
iq15_t iq_pi24_clamp_backcalc(iq_pi24_t *pi, iq24_t pi_out_q24, iq15_t ext_limit_q15);

void    iq_lpf16_init(iq_lpf16_t *lpf, int16_t alpha_q15);
void    iq_lpf16_reset(iq_lpf16_t *lpf);
int16_t iq_lpf16_step(iq_lpf16_t *lpf, int16_t x);

#endif /* IQ_MATH_H */
