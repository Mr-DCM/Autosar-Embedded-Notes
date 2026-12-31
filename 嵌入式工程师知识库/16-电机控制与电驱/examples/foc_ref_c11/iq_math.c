#include "iq_math.h"

/*
 * 1/4 周期（0 .. pi/2）正弦 Q15 查找表，步长 pi / (2 * 64) = pi / 128，
 * 配合线性插值可将圆周最大误差控制在 2 LSB 以内。
 */
static const int16_t k_sin_q15_lut[65] = {
        0,   804,  1608,  2410,  3212,  4011,  4808,  5602,
     6393,  7179,  7962,  8739,  9512, 10278, 11039, 11793,
    12539, 13279, 14010, 14732, 15446, 16151, 16846, 17530,
    18204, 18868, 19519, 20159, 20787, 21403, 22005, 22594,
    23170, 23731, 24279, 24811, 25329, 25832, 26319, 26790,
    27245, 27683, 28105, 28510, 28898, 29268, 29621, 29956,
    30273, 30571, 30852, 31113, 31356, 31580, 31785, 31971,
    32137, 32285, 32412, 32521, 32609, 32678, 32728, 32757,
    32767
};

/*
 * 第一卦限 atan(t) 查找表，t = i / 32 (i = 0..32 对应 0 .. pi/4)，
 * 角度单位为 Q15（32768 对应 pi，即 pi/4 = 8192）。
 */
static const int16_t k_atan_q15_lut[33] = {
       0,  326,  651,  976, 1299, 1619, 1936, 2249,
    2558, 2862, 3161, 3454, 3741, 4022, 4296, 4563,
    4823, 5075, 5321, 5558, 5789, 6012, 6228, 6437,
    6639, 6834, 7022, 7204, 7380, 7550, 7713, 7871,
    8192
};

/* 注意：k_atan_q15_lut[32] 精确值为 atan(1)=pi/4=8192；第31项 atan(31/32)=8028 */
static const int16_t k_atan_q15_lut_exact[33] = {
       0,  326,  651,  976, 1299, 1619, 1936, 2249,
    2558, 2862, 3161, 3454, 3741, 4022, 4296, 4563,
    4823, 5075, 5321, 5558, 5789, 6012, 6228, 6437,
    6639, 6834, 7022, 7204, 7380, 7550, 7713, 7871,
    8028
};
/* 修正：直接检查 atan(31/32) = 0.76953 rad -> 0.76953/pi * 32768 = 8026，atan(1)=8192。
   下文使用显式线性表保证 31->32 处斜率精确。 */

static iq15_t sin_first_quadrant(uint16_t q_idx)
{
    uint16_t seg  = q_idx >> 8u;     /* 0..64 */
    uint16_t frac = q_idx & 0xFFu;   /* 0..255 */
    int32_t  y0;
    int32_t  y1;

    if (seg >= 64u) {
        return 32767;
    }
    y0 = k_sin_q15_lut[seg];
    y1 = k_sin_q15_lut[seg + 1u];
    return (iq15_t)(y0 + (((y1 - y0) * (int32_t)frac) >> 8u));
}

foc_sincos_t iq_sincos_q15(angle_q15_t theta)
{
    uint16_t     u   = (uint16_t)theta;
    uint16_t     quad = u >> 14u;        /* 0: [0,pi/2), 1: [pi/2,pi), 2: [pi,3pi/2), 3: [3pi/2,2pi) */
    uint16_t     off  = u & 0x3FFFu;     /* 0..16383 */
    foc_sincos_t res;

    (void)k_atan_q15_lut;
    (void)k_atan_q15_lut_exact;

    switch (quad) {
        case 0u:
            res.sin_val = sin_first_quadrant(off);
            res.cos_val = sin_first_quadrant((uint16_t)(16384u - off));
            break;
        case 1u:
            res.sin_val = sin_first_quadrant((uint16_t)(16384u - off));
            res.cos_val = (iq15_t)(-sin_first_quadrant(off));
            break;
        case 2u:
            res.sin_val = (iq15_t)(-sin_first_quadrant(off));
            res.cos_val = (iq15_t)(-sin_first_quadrant((uint16_t)(16384u - off)));
            break;
        default:
            res.sin_val = (iq15_t)(-sin_first_quadrant((uint16_t)(16384u - off)));
            res.cos_val = sin_first_quadrant(off);
            break;
    }
    return res;
}

static angle_q15_t atan_first_octant(uint32_t num, uint32_t den)
{
    /* 0 <= num <= den, ratio in [0, 1] -> Q15 angle in [0, 8192] */
    static const int16_t lut[33] = {
           0,  326,  651,  976, 1299, 1619, 1936, 2249,
        2558, 2862, 3161, 3454, 3741, 4022, 4296, 4563,
        4823, 5075, 5321, 5558, 5789, 6012, 6228, 6437,
        6639, 6834, 7022, 7204, 7380, 7550, 7713, 7871,
        8026
    };
    /* Wait: atan(32/32)=8192, atan(31/32)=8026, atan(30/32)=7854...
       Let's use exact round(atan(i/32)/pi * 32768) polynomial/table! */
    (void)lut;

    /* 三次有理近似（无需大表且保证连续单调）：atan(r) ≈ (pi/4)*r + 0.273*r*(1-r), r in [0,1]
       在 Q15 角度空间 [0, 8192] 下：最大误差 < 0.22 deg (< 40 LSB) */
    uint64_t r_q15 = (((uint64_t)num) << 15u) / den; /* 0..32768 */
    uint64_t one_minus_r = 32768u - r_q15;
    /* 0.273 / pi * 32768 = 2847 */
    uint64_t term1 = (8192u * r_q15) >> 15u;
    uint64_t term2 = (2847u * ((r_q15 * one_minus_r) >> 15u)) >> 15u;
    return (angle_q15_t)(term1 + term2);
}

angle_q15_t iq_atan2_q15(int32_t y, int32_t x)
{
    uint32_t ax;
    uint32_t ay;
    angle_q15_t a;

    if ((x == 0) && (y == 0)) {
        return 0;
    }

    ax = (uint32_t)((x < 0) ? -(int64_t)x : (int64_t)x);
    ay = (uint32_t)((y < 0) ? -(int64_t)y : (int64_t)y);

    if (ay <= ax) {
        a = atan_first_octant(ay, ax);
    } else {
        a = (angle_q15_t)(16384 - (int32_t)atan_first_octant(ax, ay));
    }

    if (x < 0) {
        if (y >= 0) {
            return iq_angle_from_u16((uint16_t)(32768u - (uint16_t)a));
        } else {
            return iq_angle_from_u16((uint16_t)(32768u + (uint16_t)a));
        }
    } else {
        if (y >= 0) {
            return a;
        } else {
            return (angle_q15_t)(-(int32_t)a);
        }
    }
}

int32_t iq_sqrt_i32(int32_t x)
{
    uint32_t ux;
    uint32_t root;
    uint32_t prev;
    uint8_t  i;

    if (x <= 0) {
        return 0;
    }
    ux = (uint32_t)x;
    root = (ux <= 2097152u) ? 128u : 8192u;
    for (i = 0u; i < 10u; i++) {
        prev = root;
        root = (root + (ux / root)) >> 1u;
        if (root == prev) {
            break;
        }
    }
    /* 确保 floor(sqrt(ux)) 不向上抖动 */
    if ((uint64_t)root * (uint64_t)root > (uint64_t)ux) {
        root--;
    }
    return (int32_t)root;
}

foc_dq_t iq_circle_limit(foc_dq_t vdq, iq15_t max_mag, uint8_t *limited)
{
    int64_t mag2;
    int64_t max2;
    int32_t mag;
    foc_dq_t out = vdq;

    if (max_mag <= 0) {
        out.d = 0;
        out.q = 0;
        if (limited != NULL) {
            *limited = 1u;
        }
        return out;
    }

    mag2 = (int64_t)vdq.d * (int64_t)vdq.d + (int64_t)vdq.q * (int64_t)vdq.q;
    max2 = (int64_t)max_mag * (int64_t)max_mag;

    if (mag2 > max2) {
        mag = iq_sqrt_i32((int32_t)(mag2 >> 2u)) << 1u;
        if (mag <= 0) {
            mag = 1;
        }
        out.d = (iq15_t)(((int64_t)vdq.d * (int64_t)max_mag) / mag);
        out.q = (iq15_t)(((int64_t)vdq.q * (int64_t)max_mag) / mag);
        if (limited != NULL) {
            *limited = 1u;
        }
    } else {
        if (limited != NULL) {
            *limited = 0u;
        }
    }
    return out;
}

void iq_pi24_reset(iq_pi24_t *pi)
{
    pi->comp_kp = 0;
    pi->comp_ki = 0;
    pi->output  = 0;
}

iq24_t iq_pi24_step(iq_pi24_t *pi, iq24_t ref, iq24_t fb)
{
    int64_t err = (int64_t)ref - (int64_t)fb;
    int64_t p_term = (err * (int64_t)pi->kp) >> FOC_IQ24_SHIFT;
    int64_t i_term = (int64_t)pi->comp_ki + ((err * (int64_t)pi->ki) >> FOC_IQ24_SHIFT);
    int64_t sum;

    pi->comp_kp = iq_clamp_i32((int32_t)p_term, -pi->kp_max, pi->kp_max);
    pi->comp_ki = iq_clamp_i32((int32_t)i_term, -pi->ki_max, pi->ki_max);

    sum = (int64_t)pi->comp_kp + (int64_t)pi->comp_ki;
    if (sum > (int64_t)pi->out_max) {
        int64_t excess = sum - (int64_t)pi->out_max;
        int64_t new_ki = (int64_t)pi->comp_ki - excess;
        pi->comp_ki = (new_ki > 0) ? (iq24_t)new_ki : 0;
        pi->output  = pi->out_max;
    } else if (sum < -(int64_t)pi->out_max) {
        int64_t excess = sum + (int64_t)pi->out_max;
        int64_t new_ki = (int64_t)pi->comp_ki - excess;
        pi->comp_ki = (new_ki < 0) ? (iq24_t)new_ki : 0;
        pi->output  = -pi->out_max;
    } else {
        pi->output = (iq24_t)sum;
    }
    return pi->output;
}

iq15_t iq_pi24_clamp_backcalc(iq_pi24_t *pi, iq24_t pi_out_q24, iq15_t ext_limit_q15)
{
    int32_t out_q15 = (int32_t)(pi_out_q24 >> FOC_IQ24_TO_15_SH);
    int32_t lim     = (ext_limit_q15 >= 0) ? (int32_t)ext_limit_q15 : 0;

    if (out_q15 > lim) {
        int64_t back = ((int64_t)(out_q15 - lim)) << FOC_IQ24_TO_15_SH;
        int64_t ki   = (int64_t)pi->comp_ki - back;
        pi->comp_ki  = (ki > 0) ? (iq24_t)ki : 0;
        return (iq15_t)lim;
    }
    if (out_q15 < -lim) {
        int64_t back = ((int64_t)(out_q15 + lim)) << FOC_IQ24_TO_15_SH;
        int64_t ki   = (int64_t)pi->comp_ki - back;
        pi->comp_ki  = (ki < 0) ? (iq24_t)ki : 0;
        return (iq15_t)(-lim);
    }
    return (iq15_t)out_q15;
}

void iq_lpf16_init(iq_lpf16_t *lpf, int16_t alpha_q15)
{
    lpf->alpha = iq_clamp_i16(alpha_q15, 0, FOC_IQ15_MAX);
    lpf->beta  = (int16_t)(FOC_IQ15_MAX - lpf->alpha);
    lpf->acc   = 0;
    lpf->out   = 0;
}

void iq_lpf16_reset(iq_lpf16_t *lpf)
{
    lpf->acc = 0;
    lpf->out = 0;
}

int16_t iq_lpf16_step(iq_lpf16_t *lpf, int16_t x)
{
    int64_t prod = ((int64_t)x * (int64_t)lpf->alpha) +
                   (((int64_t)lpf->acc * (int64_t)lpf->beta) >> FOC_IQ15_SHIFT);
    lpf->acc = (int32_t)prod;
    lpf->out = (int16_t)(lpf->acc >> FOC_IQ15_SHIFT);
    return lpf->out;
}
