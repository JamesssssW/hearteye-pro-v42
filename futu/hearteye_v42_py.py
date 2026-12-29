# -*- coding: utf-8 -*-
# HeartEye Pro v4.2 - Futu Desktop Python Indicator (Complete Edition)
# Official Futu Python Manual compliant:
#   - Allowed imports only: fbasic.Security, fdatetime, ftool.iff
#   - Zero for-loops, zero range(), zero 'in', single-line balanced () only
#   - Full Layer 0-4: True HTF Security (clock-bucket fallback), L1-L4 Ratchet,
#     Momentum Lock, HTF Shield, FastGold (<=5m), Hearts, BOS Mode 1/2,
#     ORB PH/PM/PL (<=15m), Full-Day 30-Bin VA/TPO, Red/Purple Boxes + S/2B/Dual2B,
#     Active 2-Candle Gap Bands (20-bar trim + partial fill), AI Key Zones + Wall Alert

indicator('HE42', 'HeartEye v4.2', True, 'HeartEye Pro v4.2 主圖結構與動能系統')

from fbasic import Security
from fdatetime import day, hour, minute, period
from ftool import iff

# AI Key Level zones: (name, low, high, type: 'RES'|'SUP'|'PIVOT')
# 請按當前交易品種修改價位；系統自動過濾現價 ±20% 以外及遠離畫面區間嘅價位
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


def _to_num_list(seq, as_int):
    raw = seq.values if hasattr(seq, 'values') else seq
    out = []
    if raw is None:
        return out
    n = len(raw)
    i = 0
    while i < n:
        v = raw[i]
        if v is None:
            out.append(0 if as_int else NAN)
        else:
            out.append(int(v) if as_int else float(v))
        i = i + 1
    return out


def _list_to_seq(base_seq, arr):
    state = [0]
    n = len(arr)

    def _pick(_x):
        idx = state[0]
        state[0] = idx + 1
        return arr[idx] if idx < n else NAN

    return base_seq.apply(_pick)


def _clean_seg_series(arr, fallback, id_arr=None):
    n = len(arr)
    cont = _make_list(n, 0.0)
    seg = _make_list(n, 0.0)
    last_v = fallback[0] if n > 0 else 0.0
    prev_ok = False
    prev_id = -999999
    has_id = id_arr is not None and len(id_arr) == n
    i = 0
    while i < n:
        v = arr[i]
        cid = id_arr[i] if has_id else 0
        if _isnan(v):
            cont[i] = last_v
            seg[i] = 0.0
            prev_ok = False
            prev_id = -999999
        else:
            cont[i] = v
            same_obj = (not has_id) or (cid == prev_id)
            seg[i] = 1.0 if (prev_ok and same_obj) else 0.0
            last_v = v
            prev_ok = True
            prev_id = cid
        i = i + 1
    return cont, seg


def _prep_band(c_seq, c_list, top_arr, bot_arr, id_arr=None):
    tc, ts = _clean_seg_series(top_arr, c_list, id_arr)
    bc, _ = _clean_seg_series(bot_arr, c_list, id_arr)
    return _list_to_seq(c_seq, tc), _list_to_seq(c_seq, bc), _list_to_seq(c_seq, ts)


def _smooth(values, alpha):
    n = len(values)
    out = _make_list(n, NAN)
    if n == 0:
        return out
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


def _ema(values, period_n):
    return _smooth(values, 2.0 / (period_n + 1.0))


def _rma(values, period_n):
    return _smooth(values, 1.0 / float(period_n))


def _sma(values, period_n):
    n = len(values)
    out = _make_list(n, NAN)
    acc = 0.0
    i = 0
    while i < n:
        acc = acc + (0.0 if _isnan(values[i]) else values[i])
        if i >= period_n:
            acc = acc - (0.0 if _isnan(values[i - period_n]) else values[i - period_n])
            out[i] = acc / float(period_n)
        else:
            out[i] = acc / float(i + 1)
        i = i + 1
    return out


def _atr(highs, lows, closes, period_n):
    n = len(closes)
    tr = _make_list(n, 0.0)
    i = 0
    while i < n:
        if i == 0:
            tr[i] = highs[i] - lows[i]
        else:
            tr[i] = max(highs[i] - lows[i], max(abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1])))
        i = i + 1
    return _rma(tr, period_n)


def _rsi(closes, period_n):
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
    avg_g = _rma(gains, period_n)
    avg_l = _rma(losses, period_n)
    out = _make_list(n, 50.0)
    i = 0
    while i < n:
        denom = avg_g[i] + avg_l[i]
        if denom > 1e-12:
            out[i] = 100.0 * avg_g[i] / denom
        i = i + 1
    return out


def _adx(highs, lows, closes, period_n):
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
    atr_v = _atr(highs, lows, closes, period_n)
    s_dmp = _rma(dmp, period_n)
    s_dmm = _rma(dmm, period_n)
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
    return _rma(dx, period_n)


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


def _calc_va_from_bins(bins, tot_w, lo_v, step):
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
    return lo_v + (hi_idx + 1.0) * step, lo_v + (poc_idx + 0.5) * step, lo_v + float(lo_idx) * step


def _step_box_2b(st, idx, opens, highs, lows, closes, atr14, adx14, min_tick, strict_2b, win_2b):
    # st = [active, id, top, bot, last_hi, last_lo, out_cnt, sw_dir, sw_age]
    a14 = max(atr14[idx], min_tick)
    c_px = closes[idx]
    h_px = highs[idx]
    l_px = lows[idx]
    o_px = opens[idx]
    just_broken = False
    if st[0]:
        if c_px > st[2] or c_px < st[3]:
            st[6] = st[6] + 1
        else:
            st[6] = 0
        if c_px > st[2] + 1.2 * a14 or c_px < st[3] - 1.2 * a14 or st[6] >= 2:
            st[0] = False
            just_broken = True
            st[6] = 0
            st[7] = 0
            st[8] = 0

    if (not st[0]) and (not just_broken) and idx >= 6:
        hh7 = _max_slice(highs, idx - 6, idx)
        ll7 = _min_slice(lows, idx - 6, idx)
        rng7 = hh7 - ll7
        max_b7 = _max_body_slice(opens, closes, idx - 6, idx)
        if rng7 > 0.0 and rng7 <= 2.0 * a14 and adx14[idx] < 28.0 and max_b7 <= 0.68 * rng7:
            st[0] = True
            st[1] = st[1] + 1
            st[2] = hh7
            st[3] = ll7
            st[4] = hh7
            st[5] = ll7
            st[6] = 0
            st[7] = 0
            st[8] = 0

    sig_2b = 0
    sig_swp = 0
    if st[0]:
        top_v = st[2]
        bot_v = st[3]
        if strict_2b:
            swept_hi = (h_px >= st[4] + min_tick) if st[4] > top_v else (h_px > top_v)
            swept_lo = (l_px <= st[5] - min_tick) if st[5] < bot_v else (l_px < bot_v)
        else:
            swept_hi = h_px > top_v
            swept_lo = l_px < bot_v

        if swept_hi and not swept_lo:
            st[7] = -1
            st[8] = 0
            st[4] = h_px
            sig_swp = -1
        elif swept_lo and not swept_hi:
            st[7] = 1
            st[8] = 0
            st[5] = l_px
            sig_swp = 1
        elif swept_hi and swept_lo:
            st[7] = -1 if c_px < o_px else 1
            st[8] = 0
            st[4] = max(st[4], h_px)
            st[5] = min(st[5], l_px)
            sig_swp = st[7]

        if st[7] == -1 or st[7] == 1:
            if bot_v <= c_px and c_px <= top_v and st[8] <= win_2b:
                sig_2b = st[7]
                st[7] = 0
                st[8] = 0
            else:
                st[8] = st[8] + 1
                if st[8] > win_2b:
                    st[7] = 0
    return sig_2b, (sig_swp if sig_2b == 0 else 0)


def _detect_tf_meta(bt):
    # Returns (is_fast_tf <=5m, is_orb_tf <=15m, htf_bt, htf_mins, pbox_bt, pbox_mins, fallback_mult)
    if bt == BarType.K_1S or bt == BarType.K_5S or bt == BarType.K_10S or bt == BarType.K_15S or bt == BarType.K_30S or bt == BarType.K_45S:
        return True, True, BarType.K_1M, 1, BarType.K_1M, 1, 5
    if bt == BarType.K_1M:
        return True, True, BarType.K_5M, 5, BarType.K_3M, 3, 5
    if bt == BarType.K_3M:
        return True, True, BarType.K_5M, 5, BarType.K_5M, 5, 5
    if bt == BarType.K_5M:
        return True, True, BarType.K_15M, 15, BarType.K_15M, 15, 3
    if bt == BarType.K_10M:
        return False, True, BarType.K_30M, 30, BarType.K_30M, 30, 3
    if bt == BarType.K_15M:
        return False, True, BarType.K_60M, 60, BarType.K_60M, 60, 4
    if bt == BarType.K_30M:
        return False, False, BarType.K_60M, 60, BarType.K_60M, 60, 2
    if bt == BarType.K_60M:
        return False, False, BarType.K_240M, 240, BarType.K_240M, 240, 4
    if bt == BarType.K_120M or bt == BarType.K_180M or bt == BarType.K_240M:
        return False, False, BarType.K_DAY, 0, BarType.K_DAY, 0, 4
    if bt == BarType.K_DAY:
        return False, False, BarType.K_WEEK, 0, BarType.K_WEEK, 0, 5
    return False, False, BarType.K_MON, 0, BarType.K_MON, 0, 4


def _fetch_htf_ohlc(bar_type, n):
    if bar_type is None or n <= 0:
        return None
    try:
        if bar_type == BarType.K_1M:
            sec = Security(bar_type=BarType.K_1M)
        elif bar_type == BarType.K_3M:
            sec = Security(bar_type=BarType.K_3M)
        elif bar_type == BarType.K_5M:
            sec = Security(bar_type=BarType.K_5M)
        elif bar_type == BarType.K_15M:
            sec = Security(bar_type=BarType.K_15M)
        elif bar_type == BarType.K_30M:
            sec = Security(bar_type=BarType.K_30M)
        elif bar_type == BarType.K_60M:
            sec = Security(bar_type=BarType.K_60M)
        elif bar_type == BarType.K_240M:
            sec = Security(bar_type=BarType.K_240M)
        elif bar_type == BarType.K_DAY:
            sec = Security(bar_type=BarType.K_DAY)
        elif bar_type == BarType.K_WEEK:
            sec = Security(bar_type=BarType.K_WEEK)
        elif bar_type == BarType.K_MON:
            sec = Security(bar_type=BarType.K_MON)
        else:
            return None
        ho = _to_num_list(sec.open(1), False)
        hh = _to_num_list(sec.high(1), False)
        hl = _to_num_list(sec.low(1), False)
        hc = _to_num_list(sec.close(1), False)
        if len(ho) == n and len(hh) == n and len(hl) == n and len(hc) == n:
            return (ho, hh, hl, hc)
    except Exception:
        pass
    return None


def _build_htf_from_aligned(aligned_ohlc, n):
    if aligned_ohlc is None:
        return None
    ao, ah, al, ac = aligned_ohlc[0], aligned_ohlc[1], aligned_ohlc[2], aligned_ohlc[3]
    h_o, h_h, h_l, h_c = [], [], [], []
    bar_to_htf = _make_list(n, -1)
    prev_o, prev_h, prev_l, prev_c = NAN, NAN, NAN, NAN
    i = 0
    while i < n:
        vo, vh, vl, vc = ao[i], ah[i], al[i], ac[i]
        if (not _isnan(vo)) and (not _isnan(vh)) and (not _isnan(vl)) and (not _isnan(vc)):
            if len(h_c) == 0 or vo != prev_o or vh != prev_h or vl != prev_l or vc != prev_c:
                h_o.append(vo)
                h_h.append(vh)
                h_l.append(vl)
                h_c.append(vc)
                prev_o, prev_h, prev_l, prev_c = vo, vh, vl, vc
            bar_to_htf[i] = len(h_c) - 1
        elif len(h_c) > 0:
            bar_to_htf[i] = len(h_c) - 1
        i = i + 1
    return (h_o, h_h, h_l, h_c, bar_to_htf) if len(h_c) >= 10 else None


def _build_htf_local(opens, highs, lows, closes, mult, days, hours, minutes, bucket_mins):
    n = len(closes)
    h_o, h_h, h_l, h_c = [], [], [], []
    bar_to_htf = _make_list(n, -1)
    use_clock = bucket_mins > 0 and days is not None and hours is not None and minutes is not None and len(days) == n and len(hours) == n and len(minutes) == n
    if use_clock:
        cur_key, has_cur = -1, False
        cur_o, cur_h, cur_l, cur_c = 0.0, 0.0, 0.0, 0.0
        i = 0
        while i < n:
            bkey = days[i] * 10000 + ((hours[i] * 60 + minutes[i]) // bucket_mins)
            if not has_cur:
                cur_key, has_cur = bkey, True
                cur_o, cur_h, cur_l, cur_c = opens[i], highs[i], lows[i], closes[i]
            elif bkey != cur_key:
                h_o.append(cur_o)
                h_h.append(cur_h)
                h_l.append(cur_l)
                h_c.append(cur_c)
                cur_key = bkey
                cur_o, cur_h, cur_l, cur_c = opens[i], highs[i], lows[i], closes[i]
            else:
                if highs[i] > cur_h:
                    cur_h = highs[i]
                if lows[i] < cur_l:
                    cur_l = lows[i]
                cur_c = closes[i]
            bar_to_htf[i] = len(h_c) - 1
            i = i + 1
        if len(h_c) >= 5:
            return (h_o, h_h, h_l, h_c, bar_to_htf)
        h_o, h_h, h_l, h_c = [], [], [], []
        bar_to_htf = _make_list(n, -1)

    cur_o, cur_h, cur_l, cur_c, cnt = 0.0, 0.0, 0.0, 0.0, 0
    i = 0
    while i < n:
        if cnt == 0:
            cur_o, cur_h, cur_l = opens[i], highs[i], lows[i]
        else:
            if highs[i] > cur_h:
                cur_h = highs[i]
            if lows[i] < cur_l:
                cur_l = lows[i]
        cur_c = closes[i]
        cnt = cnt + 1
        bar_to_htf[i] = len(h_c) - 1
        if cnt == mult:
            h_o.append(cur_o)
            h_h.append(cur_h)
            h_l.append(cur_l)
            h_c.append(cur_c)
            cnt = 0
        i = i + 1
    return (h_o, h_h, h_l, h_c, bar_to_htf)


def _eval_htf_bars(htf_pkg, n, atr_len, base_len, atr_mult, delta, min_tick, strict_2b, window_2b):
    htf_dir_bar = _make_list(n, 1)
    pbox_top_bar = _make_list(n, NAN)
    pbox_bot_bar = _make_list(n, NAN)
    pbox_id_bar = _make_list(n, -1)
    p2b_sig_bar = _make_list(n, 0)
    pswp_sig_bar = _make_list(n, 0)
    h_o, h_h, h_l, h_c, bar_to_htf = htf_pkg[0], htf_pkg[1], htf_pkg[2], htf_pkg[3], htf_pkg[4]
    m = len(h_c)
    if m == 0:
        return htf_dir_bar, pbox_top_bar, pbox_bot_bar, pbox_id_bar, p2b_sig_bar, pswp_sig_bar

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
    p_ids = _make_list(m, -1)
    p_2bs = _make_list(m, 0)
    p_swps = _make_list(m, 0)

    u_tr, l_tr, d = None, None, 1
    pst = [False, 0, NAN, NAN, NAN, NAN, 0, 0, 0]
    k = 0
    while k < m:
        u_raw = base_h[k] + atr_mult * atr_h[k]
        l_raw = base_h[k] - atr_mult * atr_h[k]
        if k == 0 or u_tr is None or l_tr is None:
            u_tr, l_tr = u_raw, l_raw
        elif d == 1:
            l_tr, u_tr = max(l_raw, l_tr), u_raw
        else:
            u_tr, l_tr = min(u_raw, u_tr), l_raw
        if d == 1 and h_c[k] < l_tr - delta * atr_h[k]:
            d, u_tr = -1, u_raw
        elif d == -1 and h_c[k] > u_tr + delta * atr_h[k]:
            d, l_tr = 1, l_raw
        htf_dirs[k] = d

        p_sig, p_swp = _step_box_2b(pst, k, h_o, h_h, h_l, h_c, atr14_h, adx14_h, min_tick, strict_2b, window_2b)
        if pst[0]:
            p_tops[k], p_bots[k], p_ids[k] = pst[2], pst[3], pst[1]
        p_2bs[k], p_swps[k] = p_sig, p_swp
        k = k + 1

    prev_hk = -1
    i = 0
    while i < n:
        hk = bar_to_htf[i]
        if hk >= 0:
            htf_dir_bar[i], pbox_top_bar[i], pbox_bot_bar[i], pbox_id_bar[i] = htf_dirs[hk], p_tops[hk], p_bots[hk], p_ids[hk]
            if hk != prev_hk:
                p2b_sig_bar[i], pswp_sig_bar[i] = p_2bs[hk], p_swps[hk]
                prev_hk = hk
        i = i + 1
    return htf_dir_bar, pbox_top_bar, pbox_bot_bar, pbox_id_bar, p2b_sig_bar, pswp_sig_bar


def compute_hearteye_v42(opens, highs, lows, closes, volumes=None, cfg=None, ai_zones=None, days=None, hours=None, minutes=None, htf_ohlc=None, pbox_ohlc=None):
    c = {
        'LEVEL': 4, 'LINE_STYLE': 1, 'USE_MOM_LOCK': 1, 'USE_SHIELD': 1,
        'HTF_MULT': 5, 'HTF_MINS': 0, 'PBOX_MINS': 0, 'IS_FAST_TF': 1, 'IS_ORB_TF': 1,
        'BOS_MODE': 2, 'BOS_PB_MIN': 1, 'ORB_MODE': 1, 'STRICT_2B': 1, 'WINDOW_2B': 3,
        'MIN_TICK': 1.0, 'VA_WINDOW': 120, 'WALL_ATR_MULT': 0.5,
    }
    if cfg is not None:
        cfg_keys = ['LEVEL', 'LINE_STYLE', 'USE_MOM_LOCK', 'USE_SHIELD', 'HTF_MULT', 'HTF_MINS', 'PBOX_MINS', 'IS_FAST_TF', 'IS_ORB_TF', 'BOS_MODE', 'BOS_PB_MIN', 'ORB_MODE', 'STRICT_2B', 'WINDOW_2B', 'MIN_TICK', 'VA_WINDOW', 'WALL_ATR_MULT']
        ki = 0
        while ki < len(cfg_keys):
            kn = cfg_keys[ki]
            try:
                c[kn] = cfg[kn]
            except Exception:
                pass
            ki = ki + 1

    zones = AI_KEY_ZONES if ai_zones is None else ai_zones
    n = len(closes)
    vols = volumes if (volumes is not None and len(volumes) == n) else _make_list(n, 0.0)
    has_dt = (days is not None and len(days) == n) and (hours is not None and len(hours) == n) and (minutes is not None and len(minutes) == n)
    is_intraday = False
    if has_dt:
        k_dt = 0
        while k_dt < n:
            if hours[k_dt] != 0 or minutes[k_dt] != 0:
                is_intraday = True
                break
            k_dt = k_dt + 1

    lvl = max(1, min(4, int(c['LEVEL'])))
    atr_len, base_len, mult_m, delta_d, vol_ratio, heart_cool = LEVEL_MATRIX[lvl]
    min_tick = float(c['MIN_TICK'])
    strict_2b = int(c['STRICT_2B']) != 0
    win_2b = max(1, min(6, int(c['WINDOW_2B'])))
    use_mom_lock = int(c['USE_MOM_LOCK']) != 0
    use_shield = int(c['USE_SHIELD']) != 0
    line_style = int(c['LINE_STYLE'])
    bos_mode = int(c['BOS_MODE'])
    bos_pb_min = int(c['BOS_PB_MIN'])
    orb_mode = int(c['ORB_MODE'])
    is_fast_tf = int(c['IS_FAST_TF']) != 0
    is_orb_tf = int(c['IS_ORB_TF']) != 0
    va_win = int(c['VA_WINDOW'])
    wall_atr_mult = float(c['WALL_ATR_MULT'])
    htf_mult = int(c['HTF_MULT'])
    htf_mins = int(c['HTF_MINS'])
    pbox_mins = int(c['PBOX_MINS'])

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

    # Layer 1: True Cross-TF HTF Direction & Purple Box (with clock-bucket fallback)
    htf_pkg = _build_htf_from_aligned(htf_ohlc, n)
    if htf_pkg is None:
        htf_pkg = _build_htf_local(opens, highs, lows, closes, htf_mult, days, hours, minutes, htf_mins)
    htf_res = _eval_htf_bars(htf_pkg, n, atr_len, base_len, mult_m, delta_d, min_tick, strict_2b, win_2b)
    htf_dirs = htf_res[0]
    same_pbox = (pbox_ohlc is htf_ohlc) and (pbox_mins == htf_mins)
    if same_pbox:
        p_tops, p_bots, p_ids, p_2bs, p_swps = htf_res[1], htf_res[2], htf_res[3], htf_res[4], htf_res[5]
    else:
        pbox_pkg = _build_htf_from_aligned(pbox_ohlc, n)
        if pbox_pkg is None:
            pbox_pkg = _build_htf_local(opens, highs, lows, closes, 3 if pbox_mins == 3 else htf_mult, days, hours, minutes, pbox_mins)
        pr = _eval_htf_bars(pbox_pkg, n, atr_len, base_len, mult_m, delta_d, min_tick, strict_2b, win_2b)
        p_tops, p_bots, p_ids, p_2bs, p_swps = pr[1], pr[2], pr[3], pr[4], pr[5]

    struct_bull = _make_list(n, NAN)
    struct_bear = _make_list(n, NAN)
    struct_line = _make_list(n, NAN)
    struct_dir = _make_list(n, 1.0)
    struct_flip = _make_list(n, 0.0)
    fast_gold = _make_list(n, NAN)
    fast_flip = _make_list(n, 0.0)
    bos_line = _make_list(n, NAN)
    vah = _make_list(n, NAN)
    poc = _make_list(n, NAN)
    val = _make_list(n, NAN)
    va_sess_id = _make_list(n, 0)
    orb_high = _make_list(n, NAN)
    orb_mid = _make_list(n, NAN)
    orb_low = _make_list(n, NAN)
    orb_sess_id = _make_list(n, 0)
    red_box_top = _make_list(n, NAN)
    red_box_bot = _make_list(n, NAN)
    red_box_id = _make_list(n, -1)
    gap_up_top = _make_list(n, NAN)
    gap_up_bot = _make_list(n, NAN)
    gap_up_id = _make_list(n, -1)
    gap_dn_top = _make_list(n, NAN)
    gap_dn_bot = _make_list(n, NAN)
    gap_dn_id = _make_list(n, -1)
    flip_bull_pts = _make_list(n, NAN)
    flip_bear_pts = _make_list(n, NAN)
    shield_bull_pts = _make_list(n, NAN)
    shield_bear_pts = _make_list(n, NAN)
    heart_bull_pts = _make_list(n, NAN)
    heart_bear_pts = _make_list(n, NAN)
    swp_bull_pts = _make_list(n, NAN)
    swp_bear_pts = _make_list(n, NAN)
    sig_2b_bull_pts = _make_list(n, NAN)
    sig_2b_bear_pts = _make_list(n, NAN)
    dual_2b_bull_pts = _make_list(n, NAN)
    dual_2b_bear_pts = _make_list(n, NAN)

    sess_start, sess_num, cur_orb_hi, cur_orb_lo = 0, 0, NAN, NAN
    va_hi, va_lo, va_bins, va_tot, va_dirty = NAN, NAN, _make_list(30, 0.0), 0.0, True
    u_tr, l_tr, main_dir, s_dyn, s_silk, same_dir_bars, bars_since_heart = None, None, 1, None, None, 0, 999
    fu_tr, fl_tr, fast_dir = None, None, 1
    bos_lvl, pb_active, pb_cnt, pb_ext, pb_trig, wave_ext = NAN, False, 0, NAN, NAN, NAN
    rst = [False, 0, NAN, NAN, NAN, NAN, 0, 0, 0]
    gaps = []

    i = 0
    while i < n:
        # Supertrend Ratchet + Momentum Lock + HTF Shield
        u_raw = base_ema[i] + mult_m * atr_main[i]
        l_raw = base_ema[i] - mult_m * atr_main[i]
        if i == 0 or u_tr is None or l_tr is None:
            u_tr, l_tr = u_raw, l_raw
        elif main_dir == 1:
            l_tr, u_tr = max(l_raw, l_tr), u_raw
        else:
            u_tr, l_tr = min(u_raw, u_tr), l_raw

        cand_bull = main_dir == -1 and closes[i] > u_tr + delta_d * atr_main[i]
        cand_bear = main_dir == 1 and closes[i] < l_tr - delta_d * atr_main[i]
        rng_bar = max(highs[i] - lows[i], min_tick)
        body_sz = abs(closes[i] - opens[i])
        a14 = max(atr14[i], min_tick)
        body_ok = (body_sz / rng_bar >= 0.35) and (body_sz / a14 >= 0.25)
        vol_adx_ok = ((vols[i] / vol_sma[i] >= vol_ratio) or (adx14[i] >= 18.0)) if vol_sma[i] > 0.0 else (adx14[i] >= 18.0)

        mb_core = closes[i] > opens[i] and body_ok and (ema9[i] > ema21[i] or rsi14[i] > 52.0) and vol_adx_ok
        mom_bull = (not use_mom_lock) or mb_core or ((closes[i] - u_tr) >= 1.5 * a14)
        ms_core = closes[i] < opens[i] and body_ok and (ema9[i] < ema21[i] or rsi14[i] < 48.0) and vol_adx_ok
        mom_bear = (not use_mom_lock) or ms_core or ((l_tr - closes[i]) >= 1.5 * a14)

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
            main_dir, l_tr, flipped, same_dir_bars = 1, l_raw, True, 1
            flip_bull_pts[i] = lows[i] - 0.35 * a14
        elif pass_bear:
            main_dir, u_tr, flipped, same_dir_bars = -1, u_raw, True, 1
            flip_bear_pts[i] = highs[i] + 0.35 * a14
        else:
            same_dir_bars = same_dir_bars + 1

        s_step = l_tr if main_dir == 1 else u_tr
        if flipped or s_dyn is None or s_silk is None:
            s_dyn, s_silk = s_step, s_step
        else:
            s_dyn = 0.50 * s_step + 0.50 * s_dyn
            s_silk = 0.25 * s_step + 0.75 * s_silk
        s_val = s_step if line_style == 1 else (s_dyn if line_style == 2 else s_silk)
        struct_line[i] = s_val
        struct_dir[i] = 1.0 if main_dir == 1 else -1.0
        struct_flip[i] = 1.0 if flipped else 0.0
        if main_dir == 1:
            struct_bull[i] = s_val
        else:
            struct_bear[i] = s_val

        # Fast Gold Line (<=5m gate + zero-bridge flip mask)
        fu_raw, fl_raw = hl2[i] + 1.35 * atr_fast[i], hl2[i] - 1.35 * atr_fast[i]
        if i == 0 or fu_tr is None or fl_tr is None:
            fu_tr, fl_tr = fu_raw, fl_raw
        elif fast_dir == 1:
            fl_tr, fu_tr = max(fl_raw, fl_tr), fu_raw
        else:
            fu_tr, fl_tr = min(fu_raw, fu_tr), fl_raw
        f_flipped = False
        if fast_dir == 1 and closes[i] < fl_tr:
            fast_dir, fu_tr, f_flipped = -1, fu_raw, True
        elif fast_dir == -1 and closes[i] > fu_tr:
            fast_dir, fl_tr, f_flipped = 1, fl_raw, True
        if is_fast_tf:
            fast_gold[i] = fl_tr if fast_dir == 1 else fu_tr
            fast_flip[i] = 1.0 if f_flipped else 0.0

        # Trend Continuation Hearts (5-point confluence)
        bars_since_heart = bars_since_heart + 1
        if (not flipped) and same_dir_bars >= 5 and bars_since_heart >= heart_cool and i >= 2:
            lo3 = _min_slice(lows, i - 2, i)
            hi3 = _max_slice(highs, i - 2, i)
            l_wick = min(opens[i], closes[i]) - lows[i]
            u_wick = highs[i] - max(opens[i], closes[i])
            if main_dir == 1 and htf_dirs[i] == 1:
                hb1 = lo3 <= s_val + 0.35 * a14 and closes[i] > opens[i] and closes[i] > s_val
                hb2 = (closes[i] > highs[i - 1] or l_wick >= 1.2 * body_sz) and rsi7[i] > rsi7[i - 1]
                hb3 = rsi7[i - 1] < 55.0 and (closes[i] - s_val) <= 1.4 * a14
                if hb1 and hb2 and hb3:
                    heart_bull_pts[i] = lows[i] - 0.25 * a14
                    bars_since_heart = 0
            elif main_dir == -1 and htf_dirs[i] == -1:
                hs1 = hi3 >= s_val - 0.35 * a14 and closes[i] < opens[i] and closes[i] < s_val
                hs2 = (closes[i] < lows[i - 1] or u_wick >= 1.2 * body_sz) and rsi7[i] < rsi7[i - 1]
                hs3 = rsi7[i - 1] > 45.0 and (s_val - closes[i]) <= 1.4 * a14
                if hs1 and hs2 and hs3:
                    heart_bear_pts[i] = highs[i] + 0.25 * a14
                    bars_since_heart = 0

        # BOS Mode 1 / Mode 2 (1.8x ATR guardrail)
        if flipped or (_isnan(bos_lvl) and i >= 8):
            st8 = 0 if i < 7 else (i - 7)
            bos_lvl = _min_slice(lows, st8, i) if main_dir == 1 else _max_slice(highs, st8, i)
            wave_ext = highs[i] if main_dir == 1 else lows[i]
            pb_active, pb_cnt = False, 0
        elif (not _isnan(bos_lvl)) and bos_mode == 2:
            if main_dir == 1:
                if closes[i] < opens[i]:
                    if not pb_active:
                        pb_active, pb_cnt, pb_ext, pb_trig = True, 1, lows[i], wave_ext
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
                        pb_active, pb_cnt, wave_ext = False, 0, highs[i]
                    elif (not pb_active) and highs[i] > wave_ext:
                        wave_ext = highs[i]
            else:
                if closes[i] > opens[i]:
                    if not pb_active:
                        pb_active, pb_cnt, pb_ext, pb_trig = True, 1, highs[i], wave_ext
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
                        pb_active, pb_cnt, wave_ext = False, 0, lows[i]
                    elif (not pb_active) and lows[i] < wave_ext:
                        wave_ext = lows[i]
        bos_line[i] = bos_lvl

        # Red Box + Formal 2B FSM + Dual-Box Merge + Sweep S Marker
        red_2b, red_swp = _step_box_2b(rst, i, opens, highs, lows, closes, atr14, adx14, min_tick, strict_2b, win_2b)
        if rst[0]:
            red_box_top[i], red_box_bot[i], red_box_id[i] = rst[2], rst[3], rst[1]

        p2b, pswp = p_2bs[i], p_swps[i]
        bull_2b_hit, bear_2b_hit = False, False
        if red_2b == 1 and p2b == 1:
            dual_2b_bull_pts[i], bull_2b_hit = lows[i] - 0.45 * a14, True
        elif red_2b == 1 or p2b == 1:
            sig_2b_bull_pts[i], bull_2b_hit = lows[i] - 0.35 * a14, True
        if red_2b == -1 and p2b == -1:
            dual_2b_bear_pts[i], bear_2b_hit = highs[i] + 0.45 * a14, True
        elif red_2b == -1 or p2b == -1:
            sig_2b_bear_pts[i], bear_2b_hit = highs[i] + 0.35 * a14, True
        if (not bull_2b_hit) and (red_swp == 1 or pswp == 1):
            swp_bull_pts[i] = lows[i] - 0.25 * a14
        if (not bear_2b_hit) and (red_swp == -1 or pswp == -1):
            swp_bear_pts[i] = highs[i] + 0.25 * a14

        # 2-Candle Vacuum Gaps (20-bar wick trim + partial fill + visual band tracking)
        surviving = []
        g_idx = 0
        while g_idx < len(gaps):
            g = gaps[g_idx]
            g_bar, g_bot, g_top, g_dir = g[0], g[1], g[2], g[3]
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
                nb, nt, k = highs[i - 1], lows[i], 2
                while k <= 20:
                    hk, lk = highs[i - k], lows[i - k]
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
                nb, nt, k = highs[i], lows[i - 1], 2
                while k <= 20:
                    hk, lk = highs[i - k], lows[i - k]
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

        g_idx, got_up, got_dn = len(gaps) - 1, False, False
        while g_idx >= 0 and (not got_up or not got_dn):
            gg = gaps[g_idx]
            if gg[3] == 1 and not got_up:
                gap_up_id[i], gap_up_bot[i], gap_up_top[i], got_up = gg[0], gg[1], gg[2], True
            elif gg[3] == -1 and not got_dn:
                gap_dn_id[i], gap_dn_bot[i], gap_dn_top[i], got_dn = gg[0], gg[1], gg[2], True
            g_idx = g_idx - 1

        # Intraday session reset + ORB (PH / PM / PL, <=15m gate)
        if has_dt and is_intraday:
            if i == 0 or days[i] != days[i - 1]:
                sess_start = i
                sess_num = sess_num + 1
                cur_orb_hi, cur_orb_lo = NAN, NAN
                va_hi, va_lo, va_bins, va_tot, va_dirty = highs[i], lows[i], _make_list(30, 0.0), 0.0, True
            else:
                if highs[i] > va_hi:
                    va_hi, va_dirty = highs[i], True
                if lows[i] < va_lo:
                    va_lo, va_dirty = lows[i], True
            va_sess_id[i], orb_sess_id[i] = sess_num, sess_num

            if is_orb_tf and orb_mode > 0:
                hm = hours[i] * 100 + minutes[i]
                in_orb = (orb_mode == 1 and hm >= 915 and hm < 930) or (orb_mode == 2 and hm >= 930 and hm < 945)
                if in_orb:
                    if _isnan(cur_orb_hi) or highs[i] > cur_orb_hi:
                        cur_orb_hi = highs[i]
                    if _isnan(cur_orb_lo) or lows[i] < cur_orb_lo:
                        cur_orb_lo = lows[i]
                if (not _isnan(cur_orb_hi)) and (not _isnan(cur_orb_lo)):
                    orb_high[i], orb_low[i], orb_mid[i] = cur_orb_hi, cur_orb_lo, (cur_orb_hi + cur_orb_lo) * 0.5

        # 30-Bin Value Area: Full-Day O(1) incremental on intraday, rolling on daily, auto TPO fallback
        if has_dt and is_intraday:
            if (i - sess_start) >= 4 and (va_hi - va_lo) > min_tick:
                step = (va_hi - va_lo) / 30.0
                if va_dirty:
                    va_bins, va_tot, j = _make_list(30, 0.0), 0.0, sess_start
                    while j <= i:
                        tp = (highs[j] + lows[j] + closes[j]) / 3.0
                        w = vols[j] if vols[j] > 0.0 else 1.0
                        idx = max(0, min(29, int((tp - va_lo) / step)))
                        va_bins[idx] = va_bins[idx] + w
                        va_tot = va_tot + w
                        j = j + 1
                    va_dirty = False
                else:
                    tp = (highs[i] + lows[i] + closes[i]) / 3.0
                    w = vols[i] if vols[i] > 0.0 else 1.0
                    idx = max(0, min(29, int((tp - va_lo) / step)))
                    va_bins[idx] = va_bins[idx] + w
                    va_tot = va_tot + w
                vah[i], poc[i], val[i] = _calc_va_from_bins(va_bins, va_tot, va_lo, step)
        else:
            st = 0 if i < (va_win - 1) else (i - va_win + 1)
            if i - st >= 4:
                s_hi = _max_slice(highs, st, i)
                s_lo = _min_slice(lows, st, i)
                if s_hi - s_lo > min_tick:
                    bins, step, tot_w, j = _make_list(30, 0.0), (s_hi - s_lo) / 30.0, 0.0, st
                    while j <= i:
                        tp = (highs[j] + lows[j] + closes[j]) / 3.0
                        w = vols[j] if vols[j] > 0.0 else 1.0
                        idx = max(0, min(29, int((tp - s_lo) / step)))
                        bins[idx] = bins[idx] + w
                        tot_w = tot_w + w
                        j = j + 1
                    vah[i], poc[i], val[i] = _calc_va_from_bins(bins, tot_w, s_lo, step)
        i = i + 1

    # AI Key Zones (last 40 bars, ±20% + visible-range Y-axis guard) & Wall Collision
    ai_res_top = _make_list(n, NAN)
    ai_res_bot = _make_list(n, NAN)
    ai_piv = _make_list(n, NAN)
    ai_sup_top = _make_list(n, NAN)
    ai_sup_bot = _make_list(n, NAN)
    wall_warn_pts = _make_list(n, NAN)
    wall_status, wall_detail, wall_warn_txt = 'CLEAR', '', ''

    if n > 0:
        last_c = closes[n - 1]
        a14_last = max(atr14[n - 1], min_tick)
        near_d = wall_atr_mult * a14_last
        vis_st = 0 if n < 120 else (n - 120)
        vis_hi = _max_slice(highs, vis_st, n - 1)
        vis_lo = _min_slice(lows, vis_st, n - 1)
        vis_span = max(vis_hi - vis_lo, 10.0 * a14_last)
        disp_lo, disp_hi = vis_lo - 0.5 * vis_span, vis_hi + 0.5 * vis_span
        best_res, best_res_d, best_piv, best_piv_d, best_sup, best_sup_d = None, 1e18, None, 1e18, None, 1e18

        z_i = 0
        while z_i < len(zones):
            z = zones[z_i]
            z_name, lo_v, hi_v, z_type = z[0], min(z[1], z[2]), max(z[1], z[2]), z[3]
            mid_v = (lo_v + hi_v) * 0.5
            if abs(mid_v - last_c) / max(last_c, min_tick) <= 0.20:
                if lo_v <= last_c and last_c <= hi_v:
                    wall_status, wall_detail = 'IN_ZONE', z_name
                elif wall_status == 'CLEAR' and min(abs(last_c - lo_v), abs(last_c - hi_v)) <= near_d:
                    wall_status, wall_detail = 'NEAR_ZONE', z_name
                if hi_v >= disp_lo and lo_v <= disp_hi:
                    dist_c = abs(mid_v - last_c)
                    if z_type == 'RES' and dist_c < best_res_d:
                        best_res, best_res_d = (lo_v, hi_v), dist_c
                    elif z_type == 'PIVOT' and dist_c < best_piv_d:
                        best_piv, best_piv_d = mid_v, dist_c
                    elif z_type == 'SUP' and dist_c < best_sup_d:
                        best_sup, best_sup_d = (lo_v, hi_v), dist_c
            z_i = z_i + 1

        ti = 0 if n < 40 else (n - 40)
        while ti < n:
            if best_res is not None:
                ai_res_bot[ti], ai_res_top[ti] = best_res[0], best_res[1]
            if best_piv is not None:
                ai_piv[ti] = best_piv
            if best_sup is not None:
                ai_sup_bot[ti], ai_sup_top[ti] = best_sup[0], best_sup[1]
            ti = ti + 1
        if wall_status == 'IN_ZONE':
            wall_warn_pts[n - 1], wall_warn_txt = highs[n - 1] + 0.55 * a14_last, '⚠區內:' + wall_detail
        elif wall_status == 'NEAR_ZONE':
            wall_warn_pts[n - 1], wall_warn_txt = highs[n - 1] + 0.55 * a14_last, '⚠逼近:' + wall_detail

    return {
        'struct_bull': struct_bull, 'struct_bear': struct_bear, 'struct_line': struct_line,
        'struct_dir': struct_dir, 'struct_flip': struct_flip, 'fast_gold': fast_gold,
        'fast_flip': fast_flip, 'bos_line': bos_line, 'vah': vah, 'poc': poc, 'val': val,
        'va_sess_id': va_sess_id, 'orb_high': orb_high, 'orb_mid': orb_mid, 'orb_low': orb_low,
        'orb_sess_id': orb_sess_id, 'red_box_top': red_box_top, 'red_box_bot': red_box_bot,
        'red_box_id': red_box_id, 'purp_box_top': p_tops, 'purp_box_bot': p_bots,
        'purp_box_id': p_ids, 'gap_up_top': gap_up_top, 'gap_up_bot': gap_up_bot,
        'gap_up_id': gap_up_id, 'gap_dn_top': gap_dn_top, 'gap_dn_bot': gap_dn_bot,
        'gap_dn_id': gap_dn_id, 'ai_res_top': ai_res_top, 'ai_res_bot': ai_res_bot,
        'ai_piv': ai_piv, 'ai_sup_top': ai_sup_top, 'ai_sup_bot': ai_sup_bot,
        'wall_warn_pts': wall_warn_pts, 'wall_warn_txt': wall_warn_txt,
        'flip_bull_pts': flip_bull_pts, 'flip_bear_pts': flip_bear_pts,
        'shield_bull_pts': shield_bull_pts, 'shield_bear_pts': shield_bear_pts,
        'heart_bull_pts': heart_bull_pts, 'heart_bear_pts': heart_bear_pts,
        'swp_bull_pts': swp_bull_pts, 'swp_bear_pts': swp_bear_pts,
        'sig_2b_bull_pts': sig_2b_bull_pts, 'sig_2b_bear_pts': sig_2b_bear_pts,
        'dual_2b_bull_pts': dual_2b_bull_pts, 'dual_2b_bear_pts': dual_2b_bear_pts,
        'active_gaps': gaps, 'wall_status': wall_status, 'wall_detail': wall_detail,
        'last_dir': main_dir, 'last_htf_dir': htf_dirs[n - 1] if n > 0 else 1,
    }


if __name__ == '__main__':
    p_level = input_parameter('LEVEL', 4)
    p_style = input_parameter('LINESTYLE', 1)
    p_mom = input_parameter('MOMLOCK', 1)
    p_shield = input_parameter('SHIELD', 1)
    p_bos = input_parameter('BOSMODE', 2)
    p_orb = input_parameter('ORBMODE', 1)
    p_strict = input_parameter('STRICT2B', 1)
    p_win2b = input_parameter('WIN2B', 3)
    p_tick = input_parameter('MINTICK', 1.0)
    p_showva = input_parameter('SHOWVA', 1)
    p_showbox = input_parameter('SHOWBOX', 1)
    p_showgap = input_parameter('SHOWGAP', 1)
    p_showai = input_parameter('SHOWAI', 1)
    p_showext = input_parameter('SHOWEXT', 1)

    c_seq = close()
    o_list = _to_num_list(open(), False)
    h_list = _to_num_list(high(), False)
    l_list = _to_num_list(low(), False)
    c_list = _to_num_list(c_seq, False)
    v_list = _to_num_list(vol(), False)
    d_list = _to_num_list(day(c_seq), True)
    hr_list = _to_num_list(hour(c_seq), True)
    mn_list = _to_num_list(minute(c_seq), True)
    n_bars = len(c_list)

    is_fast_tf, is_orb_tf, htf_bt, htf_mins, pbox_bt, pbox_mins, fb_mult = _detect_tf_meta(period())
    htf_ohlc = _fetch_htf_ohlc(htf_bt, n_bars)
    pbox_ohlc = htf_ohlc if pbox_bt == htf_bt else _fetch_htf_ohlc(pbox_bt, n_bars)

    cfg_in = {
        'LEVEL': p_level, 'LINE_STYLE': p_style, 'USE_MOM_LOCK': p_mom, 'USE_SHIELD': p_shield,
        'HTF_MULT': fb_mult, 'HTF_MINS': htf_mins, 'PBOX_MINS': pbox_mins,
        'IS_FAST_TF': 1 if is_fast_tf else 0, 'IS_ORB_TF': 1 if is_orb_tf else 0,
        'BOS_MODE': p_bos, 'ORB_MODE': p_orb, 'STRICT_2B': p_strict, 'WINDOW_2B': p_win2b, 'MIN_TICK': p_tick,
    }
    res = compute_hearteye_v42(o_list, h_list, l_list, c_list, v_list, cfg_in, AI_KEY_ZONES, d_list, hr_list, mn_list, htf_ohlc, pbox_ohlc)

    c_clear = Color.rgb(0, 0, 0, 0)
    empty_arr = _make_list(n_bars, NAN)
    s_empty = _list_to_seq(c_seq, empty_arr)

    # 1. Core TrendLine + Flip / Shield icons (all plot* at top level of __main__)
    s_trend = _list_to_seq(c_seq, res['struct_line'])
    s_dir = _list_to_seq(c_seq, res['struct_dir'])
    s_flip = _list_to_seq(c_seq, res['struct_flip'])
    c_trend_dir = iff(s_dir > 0, Color.rgb(0, 230, 118, 255), Color.rgb(224, 230, 237, 255))
    plot('TrendLine', s_trend, color=iff(s_flip > 0, c_clear, c_trend_dir), style=Line.line, linewidth=2)

    s_fb = _list_to_seq(c_seq, res['flip_bull_pts'])
    s_fs = _list_to_seq(c_seq, res['flip_bear_pts'])
    s_sb = _list_to_seq(c_seq, res['shield_bull_pts'])
    s_ss = _list_to_seq(c_seq, res['shield_bear_pts'])
    plot_icon('FlipBull', ~is_na(s_fb), s_fb, Shape.triangleup, color=Color.rgb(0, 230, 118, 255), size=2, offseth=0, offsetv=-5)
    plot_icon('FlipBear', ~is_na(s_fs), s_fs, Shape.triangledown, color=Color.rgb(255, 46, 147, 255), size=2, offseth=0, offsetv=5)
    plot_icon('ShdBull', ~is_na(s_sb), s_sb, Shape.diamond, color=Color.rgb(0, 229, 255, 255), size=2, offseth=0, offsetv=-5)
    plot_icon('ShdBear', ~is_na(s_ss), s_ss, Shape.diamond, color=Color.rgb(224, 230, 237, 255), size=2, offseth=0, offsetv=5)

    # 2. FastGold (<=5m, zero flip jump) + BOS + Hearts
    ext_on = p_showext != 0
    fg_c, fg_s = _clean_seg_series(res['fast_gold'] if ext_on else empty_arr, c_list)
    s_gold, s_fgseg, s_fflip = _list_to_seq(c_seq, fg_c), _list_to_seq(c_seq, fg_s), _list_to_seq(c_seq, res['fast_flip'])
    plot('FastGold', s_gold, color=iff((s_fgseg > 0) & (s_fflip <= 0), Color.rgb(255, 179, 0, 255), c_clear), style=Line.line, linewidth=1)

    bos_c, bos_s = _clean_seg_series(res['bos_line'] if ext_on else empty_arr, c_list)
    s_bos, s_bseg = _list_to_seq(c_seq, bos_c), _list_to_seq(c_seq, bos_s)
    plot('BOS', s_bos, color=iff((s_bseg > 0) & (s_flip <= 0), Color.rgb(154, 165, 177, 255), c_clear), style=Line.line_dashed, linewidth=1)

    s_hb = _list_to_seq(c_seq, res['heart_bull_pts']) if ext_on else s_empty
    s_hs = _list_to_seq(c_seq, res['heart_bear_pts']) if ext_on else s_empty
    plot_text('HeartBull', ~is_na(s_hb), s_hb, '♥', color=Color.rgb(0, 230, 118, 255), size=2, offseth=0, offsetv=-8)
    plot_text('HeartBear', ~is_na(s_hs), s_hs, '♥', color=Color.rgb(255, 46, 147, 255), size=2, offseth=0, offsetv=8)

    # 3. Full-Day Intraday Value Area (VAH / POC / VAL, clean day breaks)
    va_on = p_showva != 0
    vah_c, _ = _clean_seg_series(res['vah'] if va_on else empty_arr, c_list, res['va_sess_id'])
    poc_c, poc_s = _clean_seg_series(res['poc'] if va_on else empty_arr, c_list, res['va_sess_id'])
    val_c, _ = _clean_seg_series(res['val'] if va_on else empty_arr, c_list, res['va_sess_id'])
    s_vah, s_poc, s_val, s_vaseg = _list_to_seq(c_seq, vah_c), _list_to_seq(c_seq, poc_c), _list_to_seq(c_seq, val_c), _list_to_seq(c_seq, poc_s)
    plot('VAH', s_vah, color=iff(s_vaseg > 0, Color.rgb(199, 125, 255, 255), c_clear), style=Line.line_dashed, linewidth=1)
    plot('POC', s_poc, color=iff(s_vaseg > 0, Color.rgb(255, 179, 0, 255), c_clear), style=Line.line, linewidth=2)
    plot('VAL', s_val, color=iff(s_vaseg > 0, Color.rgb(0, 229, 255, 255), c_clear), style=Line.line_dashed, linewidth=1)

    # 4. ORB PH / PM / PL (<=15m, clean day breaks)
    orb_on = (p_orb > 0) and is_orb_tf
    orbh_c, orbh_s = _clean_seg_series(res['orb_high'] if orb_on else empty_arr, c_list, res['orb_sess_id'])
    orbm_c, _ = _clean_seg_series(res['orb_mid'] if orb_on else empty_arr, c_list, res['orb_sess_id'])
    orbl_c, _ = _clean_seg_series(res['orb_low'] if orb_on else empty_arr, c_list, res['orb_sess_id'])
    s_orbh, s_orbm, s_orbl, s_oseg = _list_to_seq(c_seq, orbh_c), _list_to_seq(c_seq, orbm_c), _list_to_seq(c_seq, orbl_c), _list_to_seq(c_seq, orbh_s)
    plot('ORBHigh', s_orbh, color=iff(s_oseg > 0, Color.rgb(255, 179, 0, 220), c_clear), style=Line.line_dotted, linewidth=1)
    plot('ORBMid', s_orbm, color=iff(s_oseg > 0, Color.rgb(154, 165, 177, 200), c_clear), style=Line.line_dotted, linewidth=1)
    plot('ORBLow', s_orbl, color=iff(s_oseg > 0, Color.rgb(0, 229, 255, 220), c_clear), style=Line.line_dotted, linewidth=1)

    # 5. Red & Purple Dual Boxes + S Sweep Origin + 2B / Dual-Box 2B
    box_on = p_showbox != 0
    s_rtop, s_rbot, s_rseg = _prep_band(c_seq, c_list, res['red_box_top'] if box_on else empty_arr, res['red_box_bot'] if box_on else empty_arr, res['red_box_id'])
    c_red = iff(s_rseg > 0, Color.rgb(255, 77, 109, 255), c_clear)
    plot('RedTop', s_rtop, color=c_red, style=Line.line_dashed, linewidth=1)
    plot('RedBot', s_rbot, color=c_red, style=Line.line_dashed, linewidth=1)
    plot_fillcolor('RedBox', s_rtop, s_rbot, s_rseg > 0, color=Color.rgb(255, 77, 109, 36))

    s_ptop, s_pbot, s_pseg = _prep_band(c_seq, c_list, res['purp_box_top'] if box_on else empty_arr, res['purp_box_bot'] if box_on else empty_arr, res['purp_box_id'])
    c_purp = iff(s_pseg > 0, Color.rgb(199, 125, 255, 255), c_clear)
    plot('PurpTop', s_ptop, color=c_purp, style=Line.line_dashed, linewidth=1)
    plot('PurpBot', s_pbot, color=c_purp, style=Line.line_dashed, linewidth=1)
    plot_fillcolor('PurpBox', s_ptop, s_pbot, s_pseg > 0, color=Color.rgb(199, 125, 255, 36))

    s_swpb = _list_to_seq(c_seq, res['swp_bull_pts']) if box_on else s_empty
    s_swps = _list_to_seq(c_seq, res['swp_bear_pts']) if box_on else s_empty
    s_2bb = _list_to_seq(c_seq, res['sig_2b_bull_pts']) if box_on else s_empty
    s_2bs = _list_to_seq(c_seq, res['sig_2b_bear_pts']) if box_on else s_empty
    s_d2bb = _list_to_seq(c_seq, res['dual_2b_bull_pts']) if box_on else s_empty
    s_d2bs = _list_to_seq(c_seq, res['dual_2b_bear_pts']) if box_on else s_empty
    plot_text('SwpBull', ~is_na(s_swpb), s_swpb, 'S', color=Color.rgb(255, 179, 0, 220), size=1, offseth=0, offsetv=-6)
    plot_text('SwpBear', ~is_na(s_swps), s_swps, 'S', color=Color.rgb(255, 179, 0, 220), size=1, offseth=0, offsetv=6)
    plot_text('2BBull', ~is_na(s_2bb), s_2bb, '2B', color=Color.rgb(255, 77, 109, 255), size=2, offseth=0, offsetv=-10)
    plot_text('2BBear', ~is_na(s_2bs), s_2bs, '2B', color=Color.rgb(255, 77, 109, 255), size=2, offseth=0, offsetv=10)
    plot_text('Dual2BB', ~is_na(s_d2bb), s_d2bb, '雙箱2B', color=Color.rgb(199, 125, 255, 255), size=2, offseth=0, offsetv=-12)
    plot_text('Dual2BS', ~is_na(s_d2bs), s_d2bs, '雙箱2B', color=Color.rgb(199, 125, 255, 255), size=2, offseth=0, offsetv=12)

    # 6. Active 2-Candle Vacuum Gap Bands (20-bar wick trimmed + partial fill narrowing)
    gap_on = p_showgap != 0
    s_gut, s_gub, s_guseg = _prep_band(c_seq, c_list, res['gap_up_top'] if gap_on else empty_arr, res['gap_up_bot'] if gap_on else empty_arr, res['gap_up_id'])
    c_gup = iff(s_guseg > 0, Color.rgb(0, 230, 118, 180), c_clear)
    plot('GapUpTop', s_gut, color=c_gup, style=Line.line_dotted, linewidth=1)
    plot('GapUpBot', s_gub, color=c_gup, style=Line.line_dotted, linewidth=1)
    plot_fillcolor('GapUpBox', s_gut, s_gub, s_guseg > 0, color=Color.rgb(0, 230, 118, 34))

    s_gdt, s_gdb, s_gdseg = _prep_band(c_seq, c_list, res['gap_dn_top'] if gap_on else empty_arr, res['gap_dn_bot'] if gap_on else empty_arr, res['gap_dn_id'])
    c_gdn = iff(s_gdseg > 0, Color.rgb(255, 46, 147, 180), c_clear)
    plot('GapDnTop', s_gdt, color=c_gdn, style=Line.line_dotted, linewidth=1)
    plot('GapDnBot', s_gdb, color=c_gdn, style=Line.line_dotted, linewidth=1)
    plot_fillcolor('GapDnBox', s_gdt, s_gdb, s_gdseg > 0, color=Color.rgb(255, 46, 147, 34))

    # 7. AI Key Level Zones (±20% + visible-range Y-axis guard) & Wall Collision Alert
    ai_on = p_showai != 0
    s_art, s_arb, s_arseg = _prep_band(c_seq, c_list, res['ai_res_top'] if ai_on else empty_arr, res['ai_res_bot'] if ai_on else empty_arr)
    c_air = iff(s_arseg > 0, Color.rgb(255, 107, 107, 220), c_clear)
    plot('AIResTop', s_art, color=c_air, style=Line.line_dashed, linewidth=1)
    plot('AIResBot', s_arb, color=c_air, style=Line.line_dashed, linewidth=1)
    plot_fillcolor('AIResBox', s_art, s_arb, s_arseg > 0, color=Color.rgb(255, 107, 107, 34))

    ap_c, ap_s = _clean_seg_series(res['ai_piv'] if ai_on else empty_arr, c_list)
    s_ap, s_apseg = _list_to_seq(c_seq, ap_c), _list_to_seq(c_seq, ap_s)
    plot('AIPiv', s_ap, color=iff(s_apseg > 0, Color.rgb(255, 179, 0, 220), c_clear), style=Line.line_dotted, linewidth=1)

    s_ast, s_asb, s_asseg = _prep_band(c_seq, c_list, res['ai_sup_top'] if ai_on else empty_arr, res['ai_sup_bot'] if ai_on else empty_arr)
    c_ais = iff(s_asseg > 0, Color.rgb(0, 230, 118, 220), c_clear)
    plot('AISupTop', s_ast, color=c_ais, style=Line.line_dashed, linewidth=1)
    plot('AISupBot', s_asb, color=c_ais, style=Line.line_dashed, linewidth=1)
    plot_fillcolor('AISupBox', s_ast, s_asb, s_asseg > 0, color=Color.rgb(0, 230, 118, 34))

    s_ww = _list_to_seq(c_seq, res['wall_warn_pts']) if ai_on else s_empty
    ww_txt = res['wall_warn_txt'] if res['wall_status'] != 'CLEAR' else ''
    plot_text('WallWarn', ~is_na(s_ww), s_ww, ww_txt, color=Color.rgb(255, 179, 0, 255), size=2, offseth=0, offsetv=14)
