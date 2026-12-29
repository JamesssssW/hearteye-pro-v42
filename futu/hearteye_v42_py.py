# -*- coding: utf-8 -*-
# HeartEye Pro v4.2 - Futu Desktop Python Indicator (Sandbox Safe)
# Rules: 0 imports, 0 range() (while loops only), 0 dataclasses/typing,
#        top-level indicator() + plot() calls, plot names <= 25 chars.

indicator('HE42', 'HeartEye v4.2', True)

# Default AI Key Level zones: (name, low, high, type: 'RES'|'SUP'|'PIVOT')
AI_KEY_ZONES = [
    ('AI Resistance', 23200.0, 23280.0, 'RES'),
    ('AI Pivot', 22950.0, 22950.0, 'PIVOT'),
    ('AI Support', 22620.0, 22700.0, 'SUP'),
]

# L1-L4 matrix: (atr_len, base_ema, mult, delta, vol_ratio, heart_cool)
LEVEL_MATRIX = {
    1: (10, 3, 1.6, 0.00, 0.80, 5),
    2: (12, 4, 2.2, 0.05, 0.90, 6),
    3: (14, 5, 2.8, 0.10, 1.00, 8),
    4: (14, 6, 3.4, 0.15, 1.10, 10),
}

NAN = float('nan')


def _isnan(x):
    return x != x


def _make_list(n, val):
    out = []
    i = 0
    while i < n:
        out.append(val)
        i = i + 1
    return out


def _to_float_list(seq):
    raw = seq
    if hasattr(seq, 'values'):
        raw = seq.values
    out = []
    if raw is None:
        return out
    n = len(raw)
    i = 0
    while i < n:
        v = raw[i]
        if v is None:
            out.append(NAN)
        else:
            out.append(float(v))
        i = i + 1
    return out


def _ema(values, period):
    n = len(values)
    out = _make_list(n, NAN)
    if n == 0:
        return out
    alpha = 2.0 / (period + 1.0)
    out[0] = values[0]
    i = 1
    while i < n:
        if _isnan(values[i]):
            out[i] = out[i - 1]
        elif _isnan(out[i - 1]):
            out[i] = values[i]
        else:
            out[i] = alpha * values[i] + (1.0 - alpha) * out[i - 1]
        i = i + 1
    return out


def _rma(values, period):
    n = len(values)
    out = _make_list(n, NAN)
    if n == 0:
        return out
    alpha = 1.0 / float(period)
    out[0] = values[0]
    i = 1
    while i < n:
        if _isnan(values[i]):
            out[i] = out[i - 1]
        elif _isnan(out[i - 1]):
            out[i] = values[i]
        else:
            out[i] = alpha * values[i] + (1.0 - alpha) * out[i - 1]
        i = i + 1
    return out


def _sma(values, period):
    n = len(values)
    out = _make_list(n, NAN)
    acc = 0.0
    i = 0
    while i < n:
        v = 0.0 if _isnan(values[i]) else values[i]
        acc = acc + v
        if i >= period:
            pv = 0.0 if _isnan(values[i - period]) else values[i - period]
            acc = acc - pv
            out[i] = acc / float(period)
        else:
            out[i] = acc / float(i + 1)
        i = i + 1
    return out


def _atr(highs, lows, closes, period):
    n = len(closes)
    tr = _make_list(n, 0.0)
    i = 0
    while i < n:
        if i == 0:
            tr[i] = highs[i] - lows[i]
        else:
            d1 = highs[i] - lows[i]
            d2 = abs(highs[i] - closes[i - 1])
            d3 = abs(lows[i] - closes[i - 1])
            tr[i] = max(d1, max(d2, d3))
        i = i + 1
    return _rma(tr, period)


def _rsi(closes, period):
    n = len(closes)
    gains = _make_list(n, 0.0)
    losses = _make_list(n, 0.0)
    i = 1
    while i < n:
        diff = closes[i] - closes[i - 1]
        if diff > 0.0:
            gains[i] = diff
        else:
            losses[i] = -diff
        i = i + 1
    avg_g = _rma(gains, period)
    avg_l = _rma(losses, period)
    out = _make_list(n, 50.0)
    i = 0
    while i < n:
        denom = avg_g[i] + avg_l[i]
        if denom > 1e-12:
            out[i] = 100.0 * avg_g[i] / denom
        i = i + 1
    return out


def _adx(highs, lows, closes, period):
    n = len(closes)
    dmp = _make_list(n, 0.0)
    dmm = _make_list(n, 0.0)
    i = 1
    while i < n:
        up = highs[i] - highs[i - 1]
        dn = lows[i - 1] - lows[i]
        if up > dn and up > 0.0:
            dmp[i] = up
        if dn > up and dn > 0.0:
            dmm[i] = dn
        i = i + 1
    atr_v = _atr(highs, lows, closes, period)
    s_dmp = _rma(dmp, period)
    s_dmm = _rma(dmm, period)
    dx = _make_list(n, 0.0)
    i = 0
    while i < n:
        a = max(atr_v[i], 1e-12)
        pdi = 100.0 * s_dmp[i] / a
        mdi = 100.0 * s_dmm[i] / a
        denom = pdi + mdi
        if denom > 1e-12:
            dx[i] = 100.0 * abs(pdi - mdi) / denom
        i = i + 1
    return _rma(dx, period)


def _max_slice(arr, start, end):
    val = arr[start]
    j = start + 1
    while j <= end:
        if arr[j] > val:
            val = arr[j]
        j = j + 1
    return val


def _min_slice(arr, start, end):
    val = arr[start]
    j = start + 1
    while j <= end:
        if arr[j] < val:
            val = arr[j]
        j = j + 1
    return val


def _max_body_slice(opens, closes, start, end):
    val = abs(closes[start] - opens[start])
    j = start + 1
    while j <= end:
        b = abs(closes[j] - opens[j])
        if b > val:
            val = b
        j = j + 1
    return val


def _compute_htf_series(opens, highs, lows, closes, mult, atr_len, base_len, atr_mult, delta, min_tick, strict_2b, window_2b):
    n = len(closes)
    htf_dir_bar = _make_list(n, 1)
    pbox_top_bar = _make_list(n, NAN)
    pbox_bot_bar = _make_list(n, NAN)
    p2b_sig_bar = _make_list(n, 0)

    h_o = []
    h_h = []
    h_l = []
    h_c = []
    bar_to_htf = _make_list(n, -1)

    cur_o = 0.0
    cur_h = 0.0
    cur_l = 0.0
    cur_c = 0.0
    cnt = 0
    i = 0
    while i < n:
        if cnt == 0:
            cur_o = opens[i]
            cur_h = highs[i]
            cur_l = lows[i]
        else:
            if highs[i] > cur_h:
                cur_h = highs[i]
            if lows[i] < cur_l:
                cur_l = lows[i]
        cur_c = closes[i]
        cnt = cnt + 1
        # Strictly read last CLOSED HTF bar (non-repainting)
        bar_to_htf[i] = len(h_c) - 1
        if cnt == mult:
            h_o.append(cur_o)
            h_h.append(cur_h)
            h_l.append(cur_l)
            h_c.append(cur_c)
            cnt = 0
        i = i + 1

    m = len(h_c)
    if m == 0:
        return htf_dir_bar, pbox_top_bar, pbox_bot_bar, p2b_sig_bar

    hl2_h = []
    k = 0
    while k < m:
        hl2_h.append((h_h[k] + h_l[k]) * 0.5)
        k = k + 1

    atr_h = _atr(h_h, h_l, h_c, atr_len)
    atr14_h = _atr(h_h, h_l, h_c, 14)
    adx14_h = _adx(h_h, h_l, h_c, 14)
    base_h = _ema(hl2_h, base_len)

    htf_dirs = _make_list(m, 1)
    p_tops = _make_list(m, NAN)
    p_bots = _make_list(m, NAN)
    p_2bs = _make_list(m, 0)

    u_tr = None
    l_tr = None
    d = 1
    p_active = False
    p_top = NAN
    p_bot = NAN
    p_out_cnt = 0
    p_sw_dir = 0
    p_sw_age = 0
    p_last_hi = NAN
    p_last_lo = NAN

    k = 0
    while k < m:
        u_raw = base_h[k] + atr_mult * atr_h[k]
        l_raw = base_h[k] - atr_mult * atr_h[k]
        if k == 0 or u_tr is None or l_tr is None:
            u_tr = u_raw
            l_tr = l_raw
        elif d == 1:
            l_tr = max(l_raw, l_tr)
            u_tr = u_raw
        else:
            u_tr = min(u_raw, u_tr)
            l_tr = l_raw

        if d == 1 and h_c[k] < l_tr - delta * atr_h[k]:
            d = -1
            u_tr = u_raw
        elif d == -1 and h_c[k] > u_tr + delta * atr_h[k]:
            d = 1
            l_tr = l_raw
        htf_dirs[k] = d

        p_just_broken = False
        if p_active:
            out_up = h_c[k] > p_top
            out_dn = h_c[k] < p_bot
            if out_up or out_dn:
                p_out_cnt = p_out_cnt + 1
            else:
                p_out_cnt = 0
            if h_c[k] > p_top + 1.2 * atr14_h[k] or h_c[k] < p_bot - 1.2 * atr14_h[k] or p_out_cnt >= 2:
                p_active = False
                p_just_broken = True
                p_sw_dir = 0
                p_sw_age = 0
                p_out_cnt = 0

        if not p_active and not p_just_broken and k >= 6:
            hh7 = _max_slice(h_h, k - 6, k)
            ll7 = _min_slice(h_l, k - 6, k)
            rng7 = hh7 - ll7
            max_b7 = _max_body_slice(h_o, h_c, k - 6, k)
            if rng7 > 0.0 and rng7 <= 2.0 * atr14_h[k] and adx14_h[k] < 28.0 and max_b7 <= 0.68 * rng7:
                p_active = True
                p_top = hh7
                p_bot = ll7
                p_last_hi = p_top
                p_last_lo = p_bot
                p_sw_dir = 0
                p_sw_age = 0
                p_out_cnt = 0

        sig = 0
        if p_active:
            p_tops[k] = p_top
            p_bots[k] = p_bot
            if strict_2b:
                swept_hi = (h_h[k] >= p_last_hi + min_tick) if p_last_hi > p_top else (h_h[k] > p_top)
                swept_lo = (h_l[k] <= p_last_lo - min_tick) if p_last_lo < p_bot else (h_l[k] < p_bot)
            else:
                swept_hi = h_h[k] > p_top
                swept_lo = h_l[k] < p_bot

            if swept_hi and not swept_lo:
                p_sw_dir = -1
                p_sw_age = 0
                p_last_hi = h_h[k]
            elif swept_lo and not swept_hi:
                p_sw_dir = 1
                p_sw_age = 0
                p_last_lo = h_l[k]
            elif swept_hi and swept_lo:
                p_sw_dir = -1 if h_c[k] < h_o[k] else 1
                p_sw_age = 0
                p_last_hi = max(p_last_hi, h_h[k])
                p_last_lo = min(p_last_lo, h_l[k])

            if p_sw_dir == -1:
                if p_bot <= h_c[k] and h_c[k] <= p_top and p_sw_age <= window_2b:
                    sig = -1
                    p_sw_dir = 0
                    p_sw_age = 0
                else:
                    p_sw_age = p_sw_age + 1
                    if p_sw_age > window_2b:
                        p_sw_dir = 0
            elif p_sw_dir == 1:
                if p_bot <= h_c[k] and h_c[k] <= p_top and p_sw_age <= window_2b:
                    sig = 1
                    p_sw_dir = 0
                    p_sw_age = 0
                else:
                    p_sw_age = p_sw_age + 1
                    if p_sw_age > window_2b:
                        p_sw_dir = 0
        p_2bs[k] = sig
        k = k + 1

    prev_hk = -1
    i = 0
    while i < n:
        hk = bar_to_htf[i]
        if hk >= 0:
            htf_dir_bar[i] = htf_dirs[hk]
            pbox_top_bar[i] = p_tops[hk]
            pbox_bot_bar[i] = p_bots[hk]
            if hk != prev_hk:
                p2b_sig_bar[i] = p_2bs[hk]
                prev_hk = hk
        i = i + 1

    return htf_dir_bar, pbox_top_bar, pbox_bot_bar, p2b_sig_bar


def compute_hearteye_v42(opens, highs, lows, closes, volumes=None, cfg=None, ai_zones=None):
    c = {
        'LEVEL': 4,
        'LINE_STYLE': 1,
        'USE_MOM_LOCK': 1,
        'USE_SHIELD': 1,
        'HTF_MULT': 5,
        'BOS_MODE': 2,
        'BOS_PB_MIN': 1,
        'STRICT_2B': 1,
        'WINDOW_2B': 3,
        'MIN_TICK': 1.0,
        'VA_WINDOW': 120,
        'WALL_ATR_MULT': 0.5,
    }
    if cfg is not None:
        for key_name in cfg:
            c[key_name] = cfg[key_name]

    zones = AI_KEY_ZONES if ai_zones is None else ai_zones
    n = len(closes)
    if volumes is not None and len(volumes) == n:
        vols = volumes
    else:
        vols = _make_list(n, 0.0)

    lvl = int(c['LEVEL'])
    if lvl < 1:
        lvl = 1
    if lvl > 4:
        lvl = 4
    params = LEVEL_MATRIX[lvl]
    atr_len = params[0]
    base_len = params[1]
    mult_m = params[2]
    delta_d = params[3]
    vol_ratio = params[4]
    heart_cool = params[5]

    min_tick = float(c['MIN_TICK'])
    strict_2b = int(c['STRICT_2B']) != 0
    win_2b = int(c['WINDOW_2B'])
    use_mom_lock = int(c['USE_MOM_LOCK']) != 0
    use_shield = int(c['USE_SHIELD']) != 0
    line_style = int(c['LINE_STYLE'])
    bos_mode = int(c['BOS_MODE'])
    bos_pb_min = int(c['BOS_PB_MIN'])
    va_win = int(c['VA_WINDOW'])
    wall_atr_mult = float(c['WALL_ATR_MULT'])

    hl2 = []
    i = 0
    while i < n:
        hl2.append((highs[i] + lows[i]) * 0.5)
        i = i + 1

    atr_main = _atr(highs, lows, closes, atr_len)
    atr14 = _atr(highs, lows, closes, 14)
    atr_fast = _atr(highs, lows, closes, 7)
    base_ema = _ema(hl2, base_len)
    ema9 = _ema(closes, 9)
    ema21 = _ema(closes, 21)
    rsi14 = _rsi(closes, 14)
    rsi7 = _rsi(closes, 7)
    adx14 = _adx(highs, lows, closes, 14)
    vol_sma = _sma(vols, 20)

    htf_res = _compute_htf_series(
        opens, highs, lows, closes, int(c['HTF_MULT']),
        atr_len, base_len, mult_m, delta_d, min_tick, strict_2b, win_2b
    )
    htf_dirs = htf_res[0]
    p_tops = htf_res[1]
    p_bots = htf_res[2]
    p_2bs = htf_res[3]

    struct_bull = _make_list(n, NAN)
    struct_bear = _make_list(n, NAN)
    fast_gold = _make_list(n, NAN)
    bos_line = _make_list(n, NAN)
    vah = _make_list(n, NAN)
    poc = _make_list(n, NAN)
    val = _make_list(n, NAN)
    red_box_top = _make_list(n, NAN)
    red_box_bot = _make_list(n, NAN)
    flip_bull_pts = _make_list(n, NAN)
    flip_bear_pts = _make_list(n, NAN)
    shield_bull_pts = _make_list(n, NAN)
    shield_bear_pts = _make_list(n, NAN)
    heart_bull_pts = _make_list(n, NAN)
    heart_bear_pts = _make_list(n, NAN)
    sig_2b_bull_pts = _make_list(n, NAN)
    sig_2b_bear_pts = _make_list(n, NAN)
    dual_2b_bull_pts = _make_list(n, NAN)
    dual_2b_bear_pts = _make_list(n, NAN)

    u_tr = None
    l_tr = None
    main_dir = 1
    s_dyn = None
    s_silk = None
    same_dir_bars = 0
    bars_since_heart = 999

    fu_tr = None
    fl_tr = None
    fast_dir = 1

    bos_lvl = NAN
    pb_active = False
    pb_cnt = 0
    pb_ext = NAN
    pb_trig = NAN
    wave_ext = NAN

    red_active = False
    red_top = NAN
    red_bot = NAN
    red_last_hi = NAN
    red_last_lo = NAN
    red_out_cnt = 0
    red_sw_dir = 0
    red_sw_age = 0

    gaps = []

    i = 0
    while i < n:
        u_raw = base_ema[i] + mult_m * atr_main[i]
        l_raw = base_ema[i] - mult_m * atr_main[i]
        if i == 0 or u_tr is None or l_tr is None:
            u_tr = u_raw
            l_tr = l_raw
        elif main_dir == 1:
            l_tr = max(l_raw, l_tr)
            u_tr = u_raw
        else:
            u_tr = min(u_raw, u_tr)
            l_tr = l_raw

        cand_bull = main_dir == -1 and closes[i] > u_tr + delta_d * atr_main[i]
        cand_bear = main_dir == 1 and closes[i] < l_tr - delta_d * atr_main[i]

        rng_bar = max(highs[i] - lows[i], min_tick)
        body_sz = abs(closes[i] - opens[i])
        a14 = max(atr14[i], min_tick)
        body_ok = (body_sz / rng_bar >= 0.35) and (body_sz / a14 >= 0.25)
        has_vol = vol_sma[i] > 0.0
        if has_vol:
            vol_adx_ok = (vols[i] / vol_sma[i] >= vol_ratio) or (adx14[i] >= 18.0)
        else:
            vol_adx_ok = adx14[i] >= 18.0

        mom_bull = (
            (not use_mom_lock)
            or (closes[i] > opens[i] and body_ok and (ema9[i] > ema21[i] or rsi14[i] > 52.0) and vol_adx_ok)
            or (closes[i] - u_tr >= 1.5 * a14)
        )
        mom_bear = (
            (not use_mom_lock)
            or (closes[i] < opens[i] and body_ok and (ema9[i] < ema21[i] or rsi14[i] < 48.0) and vol_adx_ok)
            or (l_tr - closes[i] >= 1.5 * a14)
        )

        pass_bull = cand_bull and mom_bull
        pass_bear = cand_bear and mom_bear

        if pass_bull and use_shield and htf_dirs[i] == -1 and (closes[i] - u_tr) < 2.2 * a14:
            pass_bull = False
            shield_bull_pts[i] = lows[i] - 0.2 * a14
        if pass_bear and use_shield and htf_dirs[i] == 1 and (l_tr - closes[i]) < 2.2 * a14:
            pass_bear = False
            shield_bear_pts[i] = highs[i] + 0.2 * a14

        flipped = False
        if pass_bull:
            main_dir = 1
            l_tr = l_raw
            flipped = True
            same_dir_bars = 1
            flip_bull_pts[i] = lows[i] - 0.35 * a14
        elif pass_bear:
            main_dir = -1
            u_tr = u_raw
            flipped = True
            same_dir_bars = 1
            flip_bear_pts[i] = highs[i] + 0.35 * a14
        else:
            same_dir_bars = same_dir_bars + 1

        s_step = l_tr if main_dir == 1 else u_tr
        if flipped or s_dyn is None or s_silk is None:
            s_dyn = s_step
            s_silk = s_step
        else:
            s_dyn = 0.50 * s_step + 0.50 * s_dyn
            s_silk = 0.25 * s_step + 0.75 * s_silk

        if line_style == 1:
            s_val = s_step
        elif line_style == 2:
            s_val = s_dyn
        else:
            s_val = s_silk

        if main_dir == 1:
            struct_bull[i] = s_val
        else:
            struct_bear[i] = s_val

        # Fast Gold Line
        fu_raw = hl2[i] + 1.35 * atr_fast[i]
        fl_raw = hl2[i] - 1.35 * atr_fast[i]
        if i == 0 or fu_tr is None or fl_tr is None:
            fu_tr = fu_raw
            fl_tr = fl_raw
        elif fast_dir == 1:
            fl_tr = max(fl_raw, fl_tr)
            fu_tr = fu_raw
        else:
            fu_tr = min(fu_raw, fu_tr)
            fl_tr = fl_raw
        if fast_dir == 1 and closes[i] < fl_tr:
            fast_dir = -1
            fu_tr = fu_raw
        elif fast_dir == -1 and closes[i] > fu_tr:
            fast_dir = 1
            fl_tr = fl_raw
        fast_gold[i] = fl_tr if fast_dir == 1 else fu_tr

        # Trend Continuation Hearts (5-point confluence)
        bars_since_heart = bars_since_heart + 1
        if (not flipped) and same_dir_bars >= 5 and bars_since_heart >= heart_cool and i >= 2:
            lo3 = _min_slice(lows, i - 2, i)
            hi3 = _max_slice(highs, i - 2, i)
            l_wick = min(opens[i], closes[i]) - lows[i]
            u_wick = highs[i] - max(opens[i], closes[i])
            if main_dir == 1 and htf_dirs[i] == 1:
                if (
                    lo3 <= s_val + 0.35 * a14
                    and closes[i] > opens[i]
                    and closes[i] > s_val
                    and (closes[i] > highs[i - 1] or l_wick >= 1.2 * body_sz)
                    and rsi7[i] > rsi7[i - 1]
                    and rsi7[i - 1] < 55.0
                    and (closes[i] - s_val) <= 1.4 * a14
                ):
                    heart_bull_pts[i] = lows[i] - 0.25 * a14
                    bars_since_heart = 0
            elif main_dir == -1 and htf_dirs[i] == -1:
                if (
                    hi3 >= s_val - 0.35 * a14
                    and closes[i] < opens[i]
                    and closes[i] < s_val
                    and (closes[i] < lows[i - 1] or u_wick >= 1.2 * body_sz)
                    and rsi7[i] < rsi7[i - 1]
                    and rsi7[i - 1] > 45.0
                    and (s_val - closes[i]) <= 1.4 * a14
                ):
                    heart_bear_pts[i] = highs[i] + 0.25 * a14
                    bars_since_heart = 0

        # BOS Mode 1 / Mode 2 (1.8x ATR guardrail)
        if flipped or (_isnan(bos_lvl) and i >= 8):
            st8 = 0 if i < 7 else (i - 7)
            if main_dir == 1:
                bos_lvl = _min_slice(lows, st8, i)
                wave_ext = highs[i]
            else:
                bos_lvl = _max_slice(highs, st8, i)
                wave_ext = lows[i]
            pb_active = False
            pb_cnt = 0
        elif (not _isnan(bos_lvl)) and bos_mode == 2:
            if main_dir == 1:
                if closes[i] < opens[i]:
                    if not pb_active:
                        pb_active = True
                        pb_cnt = 1
                        pb_ext = lows[i]
                        pb_trig = wave_ext
                    else:
                        pb_cnt = pb_cnt + 1
                        if lows[i] < pb_ext:
                            pb_ext = lows[i]
                else:
                    if pb_active and lows[i] < pb_ext:
                        pb_ext = lows[i]
                    if pb_active and pb_cnt >= bos_pb_min and closes[i] > pb_trig:
                        cand = min(pb_ext, closes[i] - 1.8 * a14)
                        if cand > bos_lvl:
                            bos_lvl = cand
                        pb_active = False
                        pb_cnt = 0
                        wave_ext = highs[i]
                    elif not pb_active:
                        if highs[i] > wave_ext:
                            wave_ext = highs[i]
            else:
                if closes[i] > opens[i]:
                    if not pb_active:
                        pb_active = True
                        pb_cnt = 1
                        pb_ext = highs[i]
                        pb_trig = wave_ext
                    else:
                        pb_cnt = pb_cnt + 1
                        if highs[i] > pb_ext:
                            pb_ext = highs[i]
                else:
                    if pb_active and highs[i] > pb_ext:
                        pb_ext = highs[i]
                    if pb_active and pb_cnt >= bos_pb_min and closes[i] < pb_trig:
                        cand = max(pb_ext, closes[i] + 1.8 * a14)
                        if cand < bos_lvl:
                            bos_lvl = cand
                        pb_active = False
                        pb_cnt = 0
                        wave_ext = lows[i]
                    elif not pb_active:
                        if lows[i] < wave_ext:
                            wave_ext = lows[i]
        bos_line[i] = bos_lvl

        # Red Box & Formal 2B FSM
        red_2b = 0
        red_just_broken = False
        if red_active:
            out_up = closes[i] > red_top
            out_dn = closes[i] < red_bot
            if out_up or out_dn:
                red_out_cnt = red_out_cnt + 1
            else:
                red_out_cnt = 0
            if closes[i] > red_top + 1.2 * a14 or closes[i] < red_bot - 1.2 * a14 or red_out_cnt >= 2:
                red_active = False
                red_just_broken = True
                red_sw_dir = 0
                red_sw_age = 0
                red_out_cnt = 0

        if (not red_active) and (not red_just_broken) and i >= 6:
            hh7 = _max_slice(highs, i - 6, i)
            ll7 = _min_slice(lows, i - 6, i)
            rng7 = hh7 - ll7
            max_b7 = _max_body_slice(opens, closes, i - 6, i)
            if rng7 > 0.0 and rng7 <= 2.0 * a14 and adx14[i] < 28.0 and max_b7 <= 0.68 * rng7:
                red_active = True
                red_top = hh7
                red_bot = ll7
                red_last_hi = red_top
                red_last_lo = red_bot
                red_sw_dir = 0
                red_sw_age = 0
                red_out_cnt = 0

        if red_active:
            red_box_top[i] = red_top
            red_box_bot[i] = red_bot
            if strict_2b:
                swept_hi = (highs[i] >= red_last_hi + min_tick) if red_last_hi > red_top else (highs[i] > red_top)
                swept_lo = (lows[i] <= red_last_lo - min_tick) if red_last_lo < red_bot else (lows[i] < red_bot)
            else:
                swept_hi = highs[i] > red_top
                swept_lo = lows[i] < red_bot

            if swept_hi and not swept_lo:
                red_sw_dir = -1
                red_sw_age = 0
                red_last_hi = highs[i]
            elif swept_lo and not swept_hi:
                red_sw_dir = 1
                red_sw_age = 0
                red_last_lo = lows[i]
            elif swept_hi and swept_lo:
                red_sw_dir = -1 if closes[i] < opens[i] else 1
                red_sw_age = 0
                red_last_hi = max(red_last_hi, highs[i])
                red_last_lo = min(red_last_lo, lows[i])

            if red_sw_dir == -1:
                if red_bot <= closes[i] and closes[i] <= red_top and red_sw_age <= win_2b:
                    red_2b = -1
                    red_sw_dir = 0
                    red_sw_age = 0
                else:
                    red_sw_age = red_sw_age + 1
                    if red_sw_age > win_2b:
                        red_sw_dir = 0
            elif red_sw_dir == 1:
                if red_bot <= closes[i] and closes[i] <= red_top and red_sw_age <= win_2b:
                    red_2b = 1
                    red_sw_dir = 0
                    red_sw_age = 0
                else:
                    red_sw_age = red_sw_age + 1
                    if red_sw_age > win_2b:
                        red_sw_dir = 0

        # Dual-Box 2B Merge
        p2b = p_2bs[i]
        if red_2b == 1 and p2b == 1:
            dual_2b_bull_pts[i] = lows[i] - 0.45 * a14
        elif red_2b == 1 or p2b == 1:
            sig_2b_bull_pts[i] = lows[i] - 0.35 * a14

        if red_2b == -1 and p2b == -1:
            dual_2b_bear_pts[i] = highs[i] + 0.45 * a14
        elif red_2b == -1 or p2b == -1:
            sig_2b_bear_pts[i] = highs[i] + 0.35 * a14

        # 2-Candle Vacuum Gaps (trim 20 bars + partial fill)
        surviving = []
        g_idx = 0
        while g_idx < len(gaps):
            g = gaps[g_idx]
            g_bar = g[0]
            g_bot = g[1]
            g_top = g[2]
            g_dir = g[3]
            alive = True
            if g_dir == 1:
                if lows[i] <= g_bot:
                    alive = False
                elif lows[i] < g_top:
                    g_top = lows[i]
            else:
                if highs[i] >= g_top:
                    alive = False
                elif highs[i] > g_bot:
                    g_bot = highs[i]
            if alive and (g_top - g_bot >= min_tick):
                surviving.append([g_bar, g_bot, g_top, g_dir])
            g_idx = g_idx + 1
        gaps = surviving

        if i >= 21:
            if lows[i] > highs[i - 1]:
                nb = highs[i - 1]
                nt = lows[i]
                k = 2
                while k <= 20:
                    hk = highs[i - k]
                    lk = lows[i - k]
                    if hk > nb and lk < nt:
                        if hk < nt:
                            nb = max(nb, hk)
                        elif lk > nb:
                            nt = min(nt, lk)
                        else:
                            nb = nt
                            break
                    k = k + 1
                if nt - nb >= min_tick:
                    gaps.append([i - 1, nb, nt, 1])
            elif highs[i] < lows[i - 1]:
                nb = highs[i]
                nt = lows[i - 1]
                k = 2
                while k <= 20:
                    hk = highs[i - k]
                    lk = lows[i - k]
                    if hk > nb and lk < nt:
                        if lk > nb:
                            nt = min(nt, lk)
                        elif hk < nt:
                            nb = max(nb, hk)
                        else:
                            nt = nb
                            break
                    k = k + 1
                if nt - nb >= min_tick:
                    gaps.append([i - 1, nb, nt, -1])
            if len(gaps) > 10:
                gaps = gaps[len(gaps) - 10:]

        # Rolling 30-Bin Value Area (VAH / POC / VAL, auto TPO fallback)
        st = 0 if i < (va_win - 1) else (i - va_win + 1)
        if i - st >= 4:
            s_hi = _max_slice(highs, st, i)
            s_lo = _min_slice(lows, st, i)
            span = s_hi - s_lo
            if span > min_tick:
                bins = _make_list(30, 0.0)
                step = span / 30.0
                tot_w = 0.0
                j = st
                while j <= i:
                    tp = (highs[j] + lows[j] + closes[j]) / 3.0
                    w = vols[j] if vols[j] > 0.0 else 1.0
                    idx = int((tp - s_lo) / step)
                    if idx < 0:
                        idx = 0
                    if idx > 29:
                        idx = 29
                    bins[idx] = bins[idx] + w
                    tot_w = tot_w + w
                    j = j + 1

                poc_idx = 0
                poc_w = bins[0]
                b = 1
                while b < 30:
                    if bins[b] > poc_w:
                        poc_w = bins[b]
                        poc_idx = b
                    b = b + 1

                acc_w = bins[poc_idx]
                target_w = tot_w * 0.70
                hi_idx = poc_idx
                lo_idx = poc_idx
                while acc_w < target_w and (hi_idx < 29 or lo_idx > 0):
                    up_w = bins[hi_idx + 1] if hi_idx < 29 else -1.0
                    dn_w = bins[lo_idx - 1] if lo_idx > 0 else -1.0
                    if up_w >= dn_w and hi_idx < 29:
                        hi_idx = hi_idx + 1
                        acc_w = acc_w + up_w
                    elif lo_idx > 0:
                        lo_idx = lo_idx - 1
                        acc_w = acc_w + dn_w
                    else:
                        break
                poc[i] = s_lo + (poc_idx + 0.5) * step
                vah[i] = s_lo + (hi_idx + 1.0) * step
                val[i] = s_lo + float(lo_idx) * step

        i = i + 1

    # Wall collision diagnostic on latest bar
    wall_status = 'CLEAR'
    wall_detail = ''
    if n > 0:
        last_c = closes[n - 1]
        near_d = wall_atr_mult * max(atr14[n - 1], min_tick)
        z_i = 0
        while z_i < len(zones):
            z = zones[z_i]
            z_name = z[0]
            lo_v = min(z[1], z[2])
            hi_v = max(z[1], z[2])
            mid_v = (lo_v + hi_v) * 0.5
            if abs(mid_v - last_c) / max(last_c, min_tick) <= 0.20:
                if lo_v <= last_c and last_c <= hi_v:
                    wall_status = 'IN_ZONE'
                    wall_detail = z_name
                    break
                if min(abs(last_c - lo_v), abs(last_c - hi_v)) <= near_d:
                    wall_status = 'NEAR_ZONE'
                    wall_detail = z_name
            z_i = z_i + 1

    return {
        'struct_bull': struct_bull,
        'struct_bear': struct_bear,
        'fast_gold': fast_gold,
        'bos_line': bos_line,
        'vah': vah,
        'poc': poc,
        'val': val,
        'red_box_top': red_box_top,
        'red_box_bot': red_box_bot,
        'purp_box_top': p_tops,
        'purp_box_bot': p_bots,
        'flip_bull_pts': flip_bull_pts,
        'flip_bear_pts': flip_bear_pts,
        'shield_bull_pts': shield_bull_pts,
        'shield_bear_pts': shield_bear_pts,
        'heart_bull_pts': heart_bull_pts,
        'heart_bear_pts': heart_bear_pts,
        'sig_2b_bull_pts': sig_2b_bull_pts,
        'sig_2b_bear_pts': sig_2b_bear_pts,
        'dual_2b_bull_pts': dual_2b_bull_pts,
        'dual_2b_bear_pts': dual_2b_bear_pts,
        'active_gaps': gaps,
        'wall_status': wall_status,
        'wall_detail': wall_detail,
        'last_dir': main_dir,
        'last_htf_dir': htf_dirs[n - 1] if n > 0 else 1,
    }


if __name__ == '__main__':
    p_level = input_parameter('LEVEL', 4)
    p_style = input_parameter('LINESTYLE', 1)
    p_mom = input_parameter('MOMLOCK', 1)
    p_shield = input_parameter('SHIELD', 1)
    p_bos = input_parameter('BOSMODE', 2)
    p_strict = input_parameter('STRICT2B', 1)
    p_tick = input_parameter('MINTICK', 1.0)

    o_list = _to_float_list(open())
    h_list = _to_float_list(high())
    l_list = _to_float_list(low())
    c_list = _to_float_list(close())
    v_list = _to_float_list(volume())

    cfg_in = {
        'LEVEL': p_level,
        'LINE_STYLE': p_style,
        'USE_MOM_LOCK': p_mom,
        'USE_SHIELD': p_shield,
        'BOS_MODE': p_bos,
        'STRICT_2B': p_strict,
        'MIN_TICK': p_tick,
    }
    res = compute_hearteye_v42(o_list, h_list, l_list, c_list, v_list, cfg_in, AI_KEY_ZONES)

    # Lines (Futu plot arg order: name, series, color=...)
    plot('BullLine', res['struct_bull'], color=Color.hex('#00E676'))
    plot('BearLine', res['struct_bear'], color=Color.hex('#E0E6ED'))
    plot('FastGold', res['fast_gold'], color=Color.hex('#FFB300'))
    plot('BOS', res['bos_line'], color=Color.hex('#9AA5B1'))
    plot('VAH', res['vah'], color=Color.hex('#C77DFF'))
    plot('POC', res['poc'], color=Color.hex('#FFB300'))
    plot('VAL', res['val'], color=Color.hex('#00E5FF'))
    plot('RedTop', res['red_box_top'], color=Color.hex('#FF4D6D'))
    plot('RedBot', res['red_box_bot'], color=Color.hex('#FF4D6D'))
    plot('PurpTop', res['purp_box_top'], color=Color.hex('#C77DFF'))
    plot('PurpBot', res['purp_box_bot'], color=Color.hex('#C77DFF'))

    # Point signals (change style to dot/circle in Futu editor if supported)
    plot('FlipBull', res['flip_bull_pts'], color=Color.hex('#00E676'))
    plot('FlipBear', res['flip_bear_pts'], color=Color.hex('#FF2E93'))
    plot('ShdBull', res['shield_bull_pts'], color=Color.hex('#00E5FF'))
    plot('ShdBear', res['shield_bear_pts'], color=Color.hex('#E0E6ED'))
    plot('HeartBull', res['heart_bull_pts'], color=Color.hex('#00E676'))
    plot('HeartBear', res['heart_bear_pts'], color=Color.hex('#FF2E93'))
    plot('2BBull', res['sig_2b_bull_pts'], color=Color.hex('#FF4D6D'))
    plot('2BBear', res['sig_2b_bear_pts'], color=Color.hex('#FF4D6D'))
    plot('Dual2BB', res['dual_2b_bull_pts'], color=Color.hex('#C77DFF'))
    plot('Dual2BS', res['dual_2b_bear_pts'], color=Color.hex('#C77DFF'))
