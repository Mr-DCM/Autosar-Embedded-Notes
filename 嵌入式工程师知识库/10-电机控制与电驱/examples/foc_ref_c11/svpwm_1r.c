#include "svpwm_1r.h"
#include "iq_math.h"

/*
 * 由电压矢量 v_ab（|v| <= 32767 对应内切圆最大调制 Vbus/sqrt(3)）计算三相中心对齐占空比，
 * 再对前半周期进行双边非对称移相（H1 增减 delta，H2 反向等量补偿），保障单电阻采样窗口。
 */
void svpwm_1r_calc(foc_ab_t v_ab, iq15_t min_samp_win, iq15_t samp_guard, svpwm_1r_out_t *out)
{
    int32_t va = (int32_t)v_ab.alpha;
    int32_t vb = ((-(int32_t)v_ab.alpha) + (((int32_t)v_ab.beta * FOC_IQ15_SQRT3) >> FOC_IQ15_SHIFT)) >> 1;
    int32_t vc = ((-(int32_t)v_ab.alpha) - (((int32_t)v_ab.beta * FOC_IQ15_SQRT3) >> FOC_IQ15_SHIFT)) >> 1;

    int32_t v_max = va;
    int32_t v_min = va;
    int32_t v_cm;
    int32_t d[3];
    uint8_t idx[3] = {0u, 1u, 2u}; /* 排序后 idx[0]=min, idx[1]=mid, idx[2]=max */
    uint8_t i;
    uint8_t j;

    if (vb > v_max) { v_max = vb; }
    if (vc > v_max) { v_max = vc; }
    if (vb < v_min) { v_min = vb; }
    if (vc < v_min) { v_min = vc; }

    /* 零序三次谐波注入：等价于标准 6 扇区 SVPWM */
    v_cm = -((v_max + v_min) >> 1);
    d[0] = 16384 + (((va + v_cm) * FOC_IQ15_INVSQRT3) >> FOC_IQ15_SHIFT);
    d[1] = 16384 + (((vb + v_cm) * FOC_IQ15_INVSQRT3) >> FOC_IQ15_SHIFT);
    d[2] = 16384 + (((vc + v_cm) * FOC_IQ15_INVSQRT3) >> FOC_IQ15_SHIFT);

    for (i = 0u; i < 3u; i++) {
        d[i] = iq_clamp_i32(d[i], 0, FOC_IQ15_MAX);
        out->duty_h1[i] = (iq15_t)d[i];
        out->duty_h2[i] = (iq15_t)d[i];
    }

    /* 按升序排列三相索引：idx[0] 最低占空比，idx[2] 最高占空比 */
    for (i = 0u; i < 2u; i++) {
        for (j = (uint8_t)(i + 1u); j < 3u; j++) {
            if (out->duty_h1[idx[j]] < out->duty_h1[idx[i]]) {
                uint8_t tmp = idx[i];
                idx[i] = idx[j];
                idx[j] = tmp;
            }
        }
    }

    /* 映射扇区编号（1..6） */
    out->sector = (uint8_t)(1u + idx[2] * 2u + ((idx[1] > idx[0]) ? 0u : 1u));

    {
        uint8_t p_min = idx[0];
        uint8_t p_mid = idx[1];
        uint8_t p_max = idx[2];

        int32_t win_lo = (int32_t)out->duty_h1[p_mid] - (int32_t)out->duty_h1[p_min];
        int32_t win_hi = (int32_t)out->duty_h1[p_max] - (int32_t)out->duty_h1[p_mid];

        /* 1) 若低侧区间 (mid - min) 不足最小采样窗口：优先把 min 在 H1 向下移、H2 向上补 */
        if (win_lo < (int32_t)min_samp_win) {
            int32_t need  = (int32_t)min_samp_win - win_lo;
            int32_t room_dn = (int32_t)out->duty_h1[p_min];
            int32_t room_h2 = (int32_t)FOC_IQ15_MAX - (int32_t)out->duty_h2[p_min];
            int32_t shift_min = need;
            if (shift_min > room_dn) { shift_min = room_dn; }
            if (shift_min > room_h2) { shift_min = room_h2; }

            out->duty_h1[p_min] = (iq15_t)((int32_t)out->duty_h1[p_min] - shift_min);
            out->duty_h2[p_min] = (iq15_t)((int32_t)out->duty_h2[p_min] + shift_min);
            need -= shift_min;

            /* 若 min 贴底仍不够，则尝试将 mid 在 H1 向上移（不挤压高侧过多余量时） */
            if (need > 0) {
                int32_t room_up = (int32_t)FOC_IQ15_MAX - (int32_t)out->duty_h1[p_mid];
                int32_t room_mid_h2 = (int32_t)out->duty_h2[p_mid];
                int32_t shift_mid = need;
                if (shift_mid > room_up) { shift_mid = room_up; }
                if (shift_mid > room_mid_h2) { shift_mid = room_mid_h2; }

                out->duty_h1[p_mid] = (iq15_t)((int32_t)out->duty_h1[p_mid] + shift_mid);
                out->duty_h2[p_mid] = (iq15_t)((int32_t)out->duty_h2[p_mid] - shift_mid);
            }
        }

        /* 2) 重新评估高侧区间 (max - mid)：优先把 max 在 H1 向上移、H2 向下补 */
        win_hi = (int32_t)out->duty_h1[p_max] - (int32_t)out->duty_h1[p_mid];
        if (win_hi < (int32_t)min_samp_win) {
            int32_t need = (int32_t)min_samp_win - win_hi;
            int32_t room_up = (int32_t)FOC_IQ15_MAX - (int32_t)out->duty_h1[p_max];
            int32_t room_h2 = (int32_t)out->duty_h2[p_max];
            int32_t shift_max = need;
            if (shift_max > room_up) { shift_max = room_up; }
            if (shift_max > room_h2) { shift_max = room_h2; }

            out->duty_h1[p_max] = (iq15_t)((int32_t)out->duty_h1[p_max] + shift_max);
            out->duty_h2[p_max] = (iq15_t)((int32_t)out->duty_h2[p_max] - shift_max);
            need -= shift_max;

            /* 若 max 贴顶仍不够，且低侧有富余，则把 mid 在 H1 向下移 */
            if (need > 0) {
                int32_t cur_lo = (int32_t)out->duty_h1[p_mid] - (int32_t)out->duty_h1[p_min];
                int32_t spare_lo = (cur_lo > (int32_t)min_samp_win) ? (cur_lo - (int32_t)min_samp_win) : 0;
                int32_t room_mid_h2 = (int32_t)FOC_IQ15_MAX - (int32_t)out->duty_h2[p_mid];
                int32_t shift_mid = need;
                if (shift_mid > spare_lo) { shift_mid = spare_lo; }
                if (shift_mid > room_mid_h2) { shift_mid = room_mid_h2; }

                out->duty_h1[p_mid] = (iq15_t)((int32_t)out->duty_h1[p_mid] - shift_mid);
                out->duty_h2[p_mid] = (iq15_t)((int32_t)out->duty_h2[p_mid] + shift_mid);
            }
        }

        /* 3) 确定两个单电阻采样窗口触发点与对应物理相（极窄时回退 OLD） */
        win_lo = (int32_t)out->duty_h1[p_mid] - (int32_t)out->duty_h1[p_min];
        win_hi = (int32_t)out->duty_h1[p_max] - (int32_t)out->duty_h1[p_mid];

        /* 采样窗口在前半周期：高有效从 (32767 - duty_h1) 处开始导通 */
        if (win_hi >= (int32_t)min_samp_win) {
            int32_t t_start = (int32_t)FOC_IQ15_MAX - (int32_t)out->duty_h1[p_max];
            int32_t t_end   = (int32_t)FOC_IQ15_MAX - (int32_t)out->duty_h1[p_mid];
            out->trig0 = (iq15_t)(t_start + ((t_end - t_start + (int32_t)samp_guard) >> 1));
            out->samp0 = (p_max == 0u) ? FOC_SAMP_POS_A :
                         (p_max == 1u) ? FOC_SAMP_POS_B : FOC_SAMP_POS_C;
        } else {
            out->trig0 = 1;
            out->samp0 = (p_max == 0u) ? FOC_SAMP_OLD_A :
                         (p_max == 1u) ? FOC_SAMP_OLD_B : FOC_SAMP_OLD_C;
        }

        if (win_lo >= (int32_t)min_samp_win) {
            int32_t t_start = (int32_t)FOC_IQ15_MAX - (int32_t)out->duty_h1[p_mid];
            int32_t t_end   = (int32_t)FOC_IQ15_MAX - (int32_t)out->duty_h1[p_min];
            out->trig1 = (iq15_t)(t_start + ((t_end - t_start + (int32_t)samp_guard) >> 1));
            out->samp1 = (p_min == 0u) ? FOC_SAMP_NEG_A :
                         (p_min == 1u) ? FOC_SAMP_NEG_B : FOC_SAMP_NEG_C;
        } else {
            out->trig1 = (iq15_t)(FOC_IQ15_MAX - 1);
            out->samp1 = (p_min == 0u) ? FOC_SAMP_OLD_A :
                         (p_min == 1u) ? FOC_SAMP_OLD_B : FOC_SAMP_OLD_C;
        }
    }

    for (i = 0u; i < 3u; i++) {
        out->duty_avg[i] = (iq15_t)(((int32_t)out->duty_h1[i] + (int32_t)out->duty_h2[i]) >> 1);
        out->shift[i]    = (iq15_t)(((int32_t)out->duty_h1[i] - (int32_t)out->duty_h2[i]) >> 1);
    }
}

foc_abc_t svpwm_1r_reconstruct(iq15_t i0,
                               iq15_t i1,
                               foc_samp_phase_t samp0,
                               foc_samp_phase_t samp1,
                               const foc_abc_t *prev_abc)
{
    foc_abc_t abc = {0, 0, 0};
    iq15_t val[3] = {0, 0, 0};
    uint8_t known[3] = {0u, 0u, 0u};

    switch (samp0) {
        case FOC_SAMP_POS_A: val[0] = i0; known[0] = 1u; break;
        case FOC_SAMP_POS_B: val[1] = i0; known[1] = 1u; break;
        case FOC_SAMP_POS_C: val[2] = i0; known[2] = 1u; break;
        case FOC_SAMP_OLD_A: val[0] = prev_abc->a; known[0] = 1u; break;
        case FOC_SAMP_OLD_B: val[1] = prev_abc->b; known[1] = 1u; break;
        case FOC_SAMP_OLD_C: val[2] = prev_abc->c; known[2] = 1u; break;
        default: break;
    }

    switch (samp1) {
        case FOC_SAMP_NEG_A: val[0] = (iq15_t)(-(int32_t)i1); known[0] = 1u; break;
        case FOC_SAMP_NEG_B: val[1] = (iq15_t)(-(int32_t)i1); known[1] = 1u; break;
        case FOC_SAMP_NEG_C: val[2] = (iq15_t)(-(int32_t)i1); known[2] = 1u; break;
        case FOC_SAMP_OLD_A: if (known[0] == 0u) { val[0] = prev_abc->a; known[0] = 1u; } break;
        case FOC_SAMP_OLD_B: if (known[1] == 0u) { val[1] = prev_abc->b; known[1] = 1u; } break;
        case FOC_SAMP_OLD_C: if (known[2] == 0u) { val[2] = prev_abc->c; known[2] = 1u; } break;
        default: break;
    }

    /* 利用基尔霍夫定律 Ia + Ib + Ic = 0 补全第三相 */
    if ((known[0] != 0u) && (known[1] != 0u) && (known[2] == 0u)) {
        val[2] = (iq15_t)(-((int32_t)val[0] + (int32_t)val[1]));
    } else if ((known[0] != 0u) && (known[2] != 0u) && (known[1] == 0u)) {
        val[1] = (iq15_t)(-((int32_t)val[0] + (int32_t)val[2]));
    } else if ((known[1] != 0u) && (known[2] != 0u) && (known[0] == 0u)) {
        val[0] = (iq15_t)(-((int32_t)val[1] + (int32_t)val[2]));
    } else {
        return *prev_abc;
    }

    abc.a = iq_clamp_i16(val[0], FOC_IQ15_MIN, FOC_IQ15_MAX);
    abc.b = iq_clamp_i16(val[1], FOC_IQ15_MIN, FOC_IQ15_MAX);
    abc.c = iq_clamp_i16(val[2], FOC_IQ15_MIN, FOC_IQ15_MAX);
    return abc;
}
