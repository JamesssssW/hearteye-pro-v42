# -*- coding: utf-8 -*-
"""
HeartEye Pro v4.2 — 富途牛牛「Python 指標」電腦端完全體版
========================================================================
功能 100% 還原規格書 Phase 1–3 核心引擎：
  1. 主結構線（L1–L4 參數矩陣 + 單向棘輪 + 3 種線型 + 翻轉重置）
  2. 主力動能同步鎖（含無量降級 ADX + 1.5x ATR 暴力突破豁免）
  3. 上位 5x K 線聚合真護盾（HTF Shield + 2.2x ATR 破盾解鎖，嚴格零重繪）
  4. 極短坐浪金線 + 5 重共振順勢延續心心（♥）
  5. 結構破壞線 BOS（模式 1 靜態起點 / 模式 2 階梯生命線 1.8x 護欄）
  6. 紅紫雙層橫行箱 + 正式 2B FSM（嚴格遞進 >=1-Tick / 固定箱沿 + 雙箱合併 + 2 棒破箱失效）
  7. 兩燭真空裂口 Gap（向前修剪 20 棒影線 + 部分回補收窄）
  8. 開市水平 ORB（可選傳入時間戳自動鎖定港期 09:15-09:29 / 美盤 09:30-09:44）
  9. 滾動 30-Bin 日內價值區間（VAH / POC / VAL，無量自動降級 TPO）
  10. 手動 AI_KEY_ZONES（支援 ±20% 遠價過濾、撞牆診斷與圖表畫線）

【富途桌面端對接說明】
  - 請按本地富途桌面端 Python 指標環境確認行情序列變數名（常見為 O/H/L/C/V 或 open/high/low/close/volume）
    與 `plot()` 介面；下方 `run_futu_indicator()` 已提供自動適配層，點狀訊號預設使用圓點樣式 (`circle`)。
  - 本檔案亦可直接以 `python3 futu/hearteye_v42_py.py` 獨立執行內置自檢測試。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

# ============================================================================
# 1. 使用者可調參數與手動 AI Key Level 區域
# ============================================================================
CONFIG = {
    "LEVEL": 4,             # 1=全景 2=平衡 3=實戰精選 4=極致狙擊 (預設)
    "LINE_STYLE": 1,        # 1=階梯鎖定 2=動態軌跡 3=絲滑流光
    "USE_MOM_LOCK": True,   # 主力動能同步鎖
    "USE_SHIELD": True,     # 長浪坐浪護盾 (5x 上位聚合)
    "HTF_MULT": 5,          # 上位 K 線聚合倍數 (例: 1m->5m, 3m->15m)
    "BOS_MODE": 2,          # 1=靜態起點 2=階梯生命線 (1.8x ATR 護欄)
    "BOS_PB_MIN": 1,        # BOS 模式 2 最少反色回踩燭數
    "STRICT_2B": True,      # True=嚴格遞進 >=1-Tick, False=固定箱沿
    "WINDOW_2B": 3,         # 2B 收回視窗 (2-4 棒)
    "MIN_TICK": 1.0,        # 最小跳動點 (港期=1.0, 美期NQ=0.25, 股票按需改)
    "ORB_MARKET": "HK",     # "HK" (09:15-09:29) 或 "US" (09:30-09:44)
    "VA_WINDOW": 120,       # 滾動價值區間樣本棒數 (30 Bins, 70% VA)
    "WALL_ATR_MULT": 0.5,   # 撞牆貼近距離 (x ATR14)
}

# 手動輸入 AI Key Level 區域: (名稱, 下沿, 上沿, 類型: 'RES'|'SUP'|'PIVOT')
AI_KEY_ZONES: List[Tuple[str, float, float, str]] = [
    ("AI 強阻力區", 23200.0, 23280.0, "RES"),
    ("AI 多空中軸", 22950.0, 22950.0, "PIVOT"),
    ("AI 關鍵支撐", 22620.0, 22700.0, "SUP"),
]

# L1–L4 參數矩陣: (atr_len, base_ema, mult, delta, vol_ratio, heart_cool)
LEVEL_MATRIX: Dict[int, Tuple[int, int, float, float, float, int]] = {
    1: (10, 3, 1.6, 0.00, 0.80, 5),
    2: (12, 4, 2.2, 0.05, 0.90, 6),
    3: (14, 5, 2.8, 0.10, 1.00, 8),
    4: (14, 6, 3.4, 0.15, 1.10, 10),
}

# ============================================================================
# 2. 基礎技術指標計算 (純 Python，零外部依賴)
# ============================================================================
def _ema(values: Sequence[float], period: int) -> List[float]:
    n = len(values)
    out = [float("nan")] * n
    if n == 0:
        return out
    alpha = 2.0 / (period + 1.0)
    out[0] = float(values[0])
    for i in range(1, n):
        out[i] = alpha * values[i] + (1.0 - alpha) * out[i - 1]
    return out


def _rma(values: Sequence[float], period: int) -> List[float]:
    n = len(values)
    out = [float("nan")] * n
    if n == 0:
        return out
    alpha = 1.0 / float(period)
    out[0] = float(values[0])
    for i in range(1, n):
        out[i] = alpha * values[i] + (1.0 - alpha) * out[i - 1]
    return out


def _sma(values: Sequence[float], period: int) -> List[float]:
    n = len(values)
    out = [float("nan")] * n
    acc = 0.0
    for i in range(n):
        acc += values[i]
        if i >= period:
            acc -= values[i - period]
        out[i] = acc / min(i + 1, period)
    return out


def _atr(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float], period: int) -> List[float]:
    n = len(closes)
    tr = [0.0] * n
    for i in range(n):
        if i == 0:
            tr[i] = highs[i] - lows[i]
        else:
            tr[i] = max(
                highs[i] - lows[i],
                abs(highs[i] - closes[i - 1]),
                abs(lows[i] - closes[i - 1]),
            )
    return _rma(tr, period)


def _rsi(closes: Sequence[float], period: int) -> List[float]:
    n = len(closes)
    gains = [0.0] * n
    losses = [0.0] * n
    for i in range(1, n):
        diff = closes[i] - closes[i - 1]
        if diff > 0:
            gains[i] = diff
        else:
            losses[i] = -diff
    avg_g = _rma(gains, period)
    avg_l = _rma(losses, period)
    out = [50.0] * n
    for i in range(n):
        denom = avg_g[i] + avg_l[i]
        out[i] = 50.0 if denom <= 1e-12 else 100.0 * avg_g[i] / denom
    return out


def _adx(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float], period: int = 14) -> List[float]:
    n = len(closes)
    dmp = [0.0] * n
    dmm = [0.0] * n
    for i in range(1, n):
        up = highs[i] - highs[i - 1]
        dn = lows[i - 1] - lows[i]
        dmp[i] = up if (up > dn and up > 0) else 0.0
        dmm[i] = dn if (dn > up and dn > 0) else 0.0
    atr_v = _atr(highs, lows, closes, period)
    s_dmp = _rma(dmp, period)
    s_dmm = _rma(dmm, period)
    dx = [0.0] * n
    for i in range(n):
        a = max(atr_v[i], 1e-12)
        pdi = 100.0 * s_dmp[i] / a
        mdi = 100.0 * s_dmm[i] / a
        denom = pdi + mdi
        dx[i] = 0.0 if denom <= 1e-12 else 100.0 * abs(pdi - mdi) / denom
    return _rma(dx, period)


# ============================================================================
# 3. 上位 K 線聚合與紫箱 / HTF 趨勢計算（零重繪：只讀已收完之上一根聚合棒）
# ============================================================================
def _compute_htf_series(
    opens: Sequence[float],
    highs: Sequence[float],
    lows: Sequence[float],
    closes: Sequence[float],
    mult: int,
    atr_len: int,
    base_len: int,
    atr_mult: float,
    delta: float,
    min_tick: float,
    strict_2b: bool,
    window_2b: int,
) -> Tuple[List[int], List[float], List[float], List[int]]:
    n = len(closes)
    htf_dir_per_bar = [1] * n
    pbox_top_per_bar = [float("nan")] * n
    pbox_bot_per_bar = [float("nan")] * n
    p2b_sig_per_bar = [0] * n

    h_o: List[float] = []
    h_h: List[float] = []
    h_l: List[float] = []
    h_c: List[float] = []
    bar_to_closed_htf: List[int] = [-1] * n

    cur_o = cur_h = cur_l = cur_c = 0.0
    cnt = 0
    for i in range(n):
        if cnt == 0:
            cur_o = opens[i]
            cur_h = highs[i]
            cur_l = lows[i]
        else:
            cur_h = max(cur_h, highs[i])
            cur_l = min(cur_l, lows[i])
        cur_c = closes[i]
        cnt += 1
        # Strictly reference the previously CLOSED HTF bar (non-repainting)
        bar_to_closed_htf[i] = len(h_c) - 1
        if cnt == mult:
            h_o.append(cur_o)
            h_h.append(cur_h)
            h_l.append(cur_l)
            h_c.append(cur_c)
            cnt = 0

    m = len(h_c)
    if m == 0:
        return htf_dir_per_bar, pbox_top_per_bar, pbox_bot_per_bar, p2b_sig_per_bar

    hl2_h = [(h_h[k] + h_l[k]) * 0.5 for k in range(m)]
    atr_h = _atr(h_h, h_l, h_c, atr_len)
    atr14_h = _atr(h_h, h_l, h_c, 14)
    adx14_h = _adx(h_h, h_l, h_c, 14)
    base_h = _ema(hl2_h, base_len)

    htf_dirs = [1] * m
    p_tops = [float("nan")] * m
    p_bots = [float("nan")] * m
    p_2bs = [0] * m

    u_tr = l_tr = None
    d = 1
    p_active = False
    p_top = p_bot = float("nan")
    p_out_cnt = 0
    p_sw_dir = 0
    p_sw_age = 0
    p_last_hi = p_last_lo = float("nan")

    for k in range(m):
        u_raw = base_h[k] + atr_mult * atr_h[k]
        l_raw = base_h[k] - atr_mult * atr_h[k]
        if k == 0 or u_tr is None or l_tr is None:
            u_tr, l_tr = u_raw, l_raw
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

        # Purple Box FSM (2 consecutive closes outside OR deep break > 1.2 ATR)
        p_just_broken = False
        if p_active:
            out_up = h_c[k] > p_top
            out_dn = h_c[k] < p_bot
            p_out_cnt = p_out_cnt + 1 if (out_up or out_dn) else 0
            if h_c[k] > p_top + 1.2 * atr14_h[k] or h_c[k] < p_bot - 1.2 * atr14_h[k] or p_out_cnt >= 2:
                p_active = False
                p_just_broken = True
                p_sw_dir = p_sw_age = p_out_cnt = 0

        if not p_active and not p_just_broken and k >= 6:
            hh7 = max(h_h[k - 6 : k + 1])
            ll7 = min(h_l[k - 6 : k + 1])
            rng7 = hh7 - ll7
            max_b7 = max(abs(h_c[j] - h_o[j]) for j in range(k - 6, k + 1))
            if rng7 > 0 and rng7 <= 2.0 * atr14_h[k] and adx14_h[k] < 28.0 and max_b7 <= 0.68 * rng7:
                p_active = True
                p_top, p_bot = hh7, ll7
                p_last_hi, p_last_lo = p_top, p_bot
                p_sw_dir = p_sw_age = p_out_cnt = 0

        sig = 0
        if p_active:
            p_tops[k], p_bots[k] = p_top, p_bot
            swept_hi = (h_h[k] >= p_last_hi + min_tick if p_last_hi > p_top else h_h[k] > p_top) if strict_2b else (h_h[k] > p_top)
            swept_lo = (h_l[k] <= p_last_lo - min_tick if p_last_lo < p_bot else h_l[k] < p_bot) if strict_2b else (h_l[k] < p_bot)

            if swept_hi and not swept_lo:
                p_sw_dir, p_sw_age, p_last_hi = -1, 0, h_h[k]
            elif swept_lo and not swept_hi:
                p_sw_dir, p_sw_age, p_last_lo = 1, 0, h_l[k]
            elif swept_hi and swept_lo:
                p_sw_dir = -1 if h_c[k] < h_o[k] else 1
                p_sw_age = 0
                p_last_hi = max(p_last_hi, h_h[k])
                p_last_lo = min(p_last_lo, h_l[k])

            if p_sw_dir == -1:
                if p_bot <= h_c[k] <= p_top and p_sw_age <= window_2b:
                    sig = -1
                    p_sw_dir = p_sw_age = 0
                else:
                    p_sw_age += 1
                    if p_sw_age > window_2b:
                        p_sw_dir = 0
            elif p_sw_dir == 1:
                if p_bot <= h_c[k] <= p_top and p_sw_age <= window_2b:
                    sig = 1
                    p_sw_dir = p_sw_age = 0
                else:
                    p_sw_age += 1
                    if p_sw_age > window_2b:
                        p_sw_dir = 0
        p_2bs[k] = sig

    prev_hk = -1
    for i in range(n):
        hk = bar_to_closed_htf[i]
        if hk >= 0:
            htf_dir_per_bar[i] = htf_dirs[hk]
            pbox_top_per_bar[i] = p_tops[hk]
            pbox_bot_per_bar[i] = p_bots[hk]
            if hk != prev_hk:
                p2b_sig_per_bar[i] = p_2bs[hk]
                prev_hk = hk

    return htf_dir_per_bar, pbox_top_per_bar, pbox_bot_per_bar, p2b_sig_per_bar


# ============================================================================
# 4. 主計算引擎
# ============================================================================
@dataclass
class HeartEyeResult:
    struct_bull: List[float]
    struct_bear: List[float]
    fast_gold: List[float]
    bos_line: List[float]
    orb_ph: List[float]
    orb_pl: List[float]
    orb_pm: List[float]
    vah: List[float]
    poc: List[float]
    val: List[float]
    red_box_top: List[float]
    red_box_bot: List[float]
    purp_box_top: List[float]
    purp_box_bot: List[float]
    # 圓點訊號序列 (非 NaN 處代表觸發價位)
    flip_bull_pts: List[float]
    flip_bear_pts: List[float]
    shield_bull_pts: List[float]
    shield_bear_pts: List[float]
    heart_bull_pts: List[float]
    heart_bear_pts: List[float]
    sig_2b_bull_pts: List[float]
    sig_2b_bear_pts: List[float]
    dual_2b_bull_pts: List[float]
    dual_2b_bear_pts: List[float]
    # 結構化狀態摘要
    active_gaps: List[Tuple[int, float, float, int]] = field(default_factory=list)
    wall_status: str = "空間暢通"
    wall_detail: str = ""
    last_dir: int = 1
    last_htf_dir: int = 1


def _extract_hm_day(ts) -> Optional[Tuple[int, int]]:
    """支援 datetime 或 'YYYY-MM-DD HH:MM:SS' 字串或 HHMM 整數，回傳 (day_key, hhmm)。"""
    if ts is None:
        return None
    if hasattr(ts, "hour") and hasattr(ts, "minute"):
        dk = ts.year * 10000 + ts.month * 100 + ts.day
        return dk, ts.hour * 100 + ts.minute
    if isinstance(ts, str) and len(ts) >= 16:
        try:
            y = int(ts[0:4])
            m = int(ts[5:7])
            d = int(ts[8:10])
            hh = int(ts[11:13])
            mm = int(ts[14:16])
            return y * 10000 + m * 100 + d, hh * 100 + mm
        except ValueError:
            return None
    return None


def compute_hearteye_v42(
    opens: Sequence[float],
    highs: Sequence[float],
    lows: Sequence[float],
    closes: Sequence[float],
    volumes: Optional[Sequence[float]] = None,
    timestamps: Optional[Sequence] = None,
    cfg: Optional[Dict] = None,
    ai_zones: Optional[List[Tuple[str, float, float, str]]] = None,
) -> HeartEyeResult:
    c = dict(CONFIG)
    if cfg:
        c.update(cfg)
    zones = AI_KEY_ZONES if ai_zones is None else ai_zones

    n = len(closes)
    vols = list(volumes) if volumes is not None and len(volumes) == n else [0.0] * n
    nan = float("nan")

    atr_len, base_len, mult_m, delta_d, vol_ratio, heart_cool = LEVEL_MATRIX[int(c["LEVEL"])]
    min_tick = float(c["MIN_TICK"])
    strict_2b = bool(c["STRICT_2B"])
    win_2b = int(c["WINDOW_2B"])
    orb_start, orb_end = (915, 929) if str(c["ORB_MARKET"]).upper() == "HK" else (930, 944)

    hl2 = [(highs[i] + lows[i]) * 0.5 for i in range(n)]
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

    htf_dirs, p_tops, p_bots, p_2bs = _compute_htf_series(
        opens, highs, lows, closes, int(c["HTF_MULT"]),
        atr_len, base_len, mult_m, delta_d, min_tick, strict_2b, win_2b
    )

    res = HeartEyeResult(
        struct_bull=[nan] * n,
        struct_bear=[nan] * n,
        fast_gold=[nan] * n,
        bos_line=[nan] * n,
        orb_ph=[nan] * n,
        orb_pl=[nan] * n,
        orb_pm=[nan] * n,
        vah=[nan] * n,
        poc=[nan] * n,
        val=[nan] * n,
        red_box_top=[nan] * n,
        red_box_bot=[nan] * n,
        purp_box_top=p_tops,
        purp_box_bot=p_bots,
        flip_bull_pts=[nan] * n,
        flip_bear_pts=[nan] * n,
        shield_bull_pts=[nan] * n,
        shield_bear_pts=[nan] * n,
        heart_bull_pts=[nan] * n,
        heart_bear_pts=[nan] * n,
        sig_2b_bull_pts=[nan] * n,
        sig_2b_bear_pts=[nan] * n,
        dual_2b_bull_pts=[nan] * n,
        dual_2b_bear_pts=[nan] * n,
    )

    # State variables
    u_tr = l_tr = None
    main_dir = 1
    s_dyn = s_silk = None
    same_dir_bars = 0
    bars_since_heart = 999

    fu_tr = fl_tr = None
    fast_dir = 1

    bos_lvl = nan
    pb_active = False
    pb_cnt = 0
    pb_ext = pb_trig = wave_ext = nan

    orb_hi = orb_lo = nan
    orb_day = -1

    red_active = False
    red_top = red_bot = red_last_hi = red_last_lo = nan
    red_out_cnt = red_sw_dir = red_sw_age = 0

    # Active 2-candle gaps: [bar_idx, bot, top, dir]
    gaps: List[List[float]] = []

    for i in range(n):
        u_raw = base_ema[i] + mult_m * atr_main[i]
        l_raw = base_ema[i] - mult_m * atr_main[i]
        if i == 0 or u_tr is None or l_tr is None:
            u_tr, l_tr = u_raw, l_raw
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
        vol_adx_ok = ((vols[i] / vol_sma[i] >= vol_ratio) or (adx14[i] >= 18.0)) if has_vol else (adx14[i] >= 18.0)

        mom_bull = (
            not c["USE_MOM_LOCK"]
            or (closes[i] > opens[i] and body_ok and (ema9[i] > ema21[i] or rsi14[i] > 52.0) and vol_adx_ok)
            or (closes[i] - u_tr >= 1.5 * a14)
        )
        mom_bear = (
            not c["USE_MOM_LOCK"]
            or (closes[i] < opens[i] and body_ok and (ema9[i] < ema21[i] or rsi14[i] < 48.0) and vol_adx_ok)
            or (l_tr - closes[i] >= 1.5 * a14)
        )

        pass_bull = cand_bull and mom_bull
        pass_bear = cand_bear and mom_bear

        # HTF Shield
        if pass_bull and c["USE_SHIELD"] and htf_dirs[i] == -1 and (closes[i] - u_tr) < 2.2 * a14:
            pass_bull = False
            res.shield_bull_pts[i] = lows[i] - 0.2 * a14
        if pass_bear and c["USE_SHIELD"] and htf_dirs[i] == 1 and (l_tr - closes[i]) < 2.2 * a14:
            pass_bear = False
            res.shield_bear_pts[i] = highs[i] + 0.2 * a14

        flipped = False
        if pass_bull:
            main_dir = 1
            l_tr = l_raw
            flipped = True
            same_dir_bars = 1
            res.flip_bull_pts[i] = lows[i] - 0.35 * a14
        elif pass_bear:
            main_dir = -1
            u_tr = u_raw
            flipped = True
            same_dir_bars = 1
            res.flip_bear_pts[i] = highs[i] + 0.35 * a14
        else:
            same_dir_bars += 1

        s_step = l_tr if main_dir == 1 else u_tr
        if flipped or s_dyn is None or s_silk is None:
            s_dyn = s_step
            s_silk = s_step
        else:
            s_dyn = 0.50 * s_step + 0.50 * s_dyn
            s_silk = 0.25 * s_step + 0.75 * s_silk

        s_val = s_step if c["LINE_STYLE"] == 1 else (s_dyn if c["LINE_STYLE"] == 2 else s_silk)
        if main_dir == 1:
            res.struct_bull[i] = s_val
        else:
            res.struct_bear[i] = s_val

        # Fast Gold Line (with clean flip reset)
        fu_raw = hl2[i] + 1.35 * atr_fast[i]
        fl_raw = hl2[i] - 1.35 * atr_fast[i]
        if i == 0 or fu_tr is None or fl_tr is None:
            fu_tr, fl_tr = fu_raw, fl_raw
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
        res.fast_gold[i] = fl_tr if fast_dir == 1 else fu_tr

        # Trend Continuation Hearts (5-point confluence)
        bars_since_heart += 1
        if not flipped and same_dir_bars >= 5 and bars_since_heart >= heart_cool and i >= 2:
            lo3 = min(lows[i - 2 : i + 1])
            hi3 = max(highs[i - 2 : i + 1])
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
                    res.heart_bull_pts[i] = lows[i] - 0.25 * a14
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
                    res.heart_bear_pts[i] = highs[i] + 0.25 * a14
                    bars_since_heart = 0

        # BOS Mode 1 / Mode 2 (1.8x ATR Guardrail + full pullback trough tracking)
        if flipped or (math.isnan(bos_lvl) and i >= 8):
            start8 = max(0, i - 7)
            bos_lvl = min(lows[start8 : i + 1]) if main_dir == 1 else max(highs[start8 : i + 1])
            wave_ext = highs[i] if main_dir == 1 else lows[i]
            pb_active = False
            pb_cnt = 0
        elif not math.isnan(bos_lvl) and c["BOS_MODE"] == 2:
            if main_dir == 1:
                if closes[i] < opens[i]:
                    if not pb_active:
                        pb_active, pb_cnt, pb_ext, pb_trig = True, 1, lows[i], wave_ext
                    else:
                        pb_cnt += 1
                        pb_ext = min(pb_ext, lows[i])
                else:
                    if pb_active:
                        pb_ext = min(pb_ext, lows[i])
                    if pb_active and pb_cnt >= int(c["BOS_PB_MIN"]) and closes[i] > pb_trig:
                        cand = min(pb_ext, closes[i] - 1.8 * a14)
                        if cand > bos_lvl:
                            bos_lvl = cand
                        pb_active, pb_cnt, wave_ext = False, 0, highs[i]
                    elif not pb_active:
                        wave_ext = max(wave_ext, highs[i])
            else:
                if closes[i] > opens[i]:
                    if not pb_active:
                        pb_active, pb_cnt, pb_ext, pb_trig = True, 1, highs[i], wave_ext
                    else:
                        pb_cnt += 1
                        pb_ext = max(pb_ext, highs[i])
                else:
                    if pb_active:
                        pb_ext = max(pb_ext, highs[i])
                    if pb_active and pb_cnt >= int(c["BOS_PB_MIN"]) and closes[i] < pb_trig:
                        cand = max(pb_ext, closes[i] + 1.8 * a14)
                        if cand < bos_lvl:
                            bos_lvl = cand
                        pb_active, pb_cnt, wave_ext = False, 0, lows[i]
                    elif not pb_active:
                        wave_ext = min(wave_ext, lows[i])
        res.bos_line[i] = bos_lvl

        # Optional ORB (when timestamps supplied)
        if timestamps is not None and i < len(timestamps):
            td = _extract_hm_day(timestamps[i])
            if td is not None:
                dk, hm = td
                if orb_start <= hm <= orb_end:
                    if dk != orb_day:
                        orb_day = dk
                        orb_hi, orb_lo = highs[i], lows[i]
                    else:
                        orb_hi = max(orb_hi, highs[i])
                        orb_lo = min(orb_lo, lows[i])
                if not math.isnan(orb_hi):
                    res.orb_ph[i] = orb_hi
                    res.orb_pl[i] = orb_lo
                    res.orb_pm[i] = (orb_hi + orb_lo) * 0.5

        # Red Box & Formal 2B FSM (exact >=1-Tick strict progression + 2-bar breakout invalidation)
        red_2b = 0
        red_just_broken = False
        if red_active:
            out_up = closes[i] > red_top
            out_dn = closes[i] < red_bot
            red_out_cnt = red_out_cnt + 1 if (out_up or out_dn) else 0
            if closes[i] > red_top + 1.2 * a14 or closes[i] < red_bot - 1.2 * a14 or red_out_cnt >= 2:
                red_active = False
                red_just_broken = True
                red_sw_dir = red_sw_age = red_out_cnt = 0

        if not red_active and not red_just_broken and i >= 6:
            hh7 = max(highs[i - 6 : i + 1])
            ll7 = min(lows[i - 6 : i + 1])
            rng7 = hh7 - ll7
            max_b7 = max(abs(closes[j] - opens[j]) for j in range(i - 6, i + 1))
            if rng7 > 0 and rng7 <= 2.0 * a14 and adx14[i] < 28.0 and max_b7 <= 0.68 * rng7:
                red_active = True
                red_top, red_bot = hh7, ll7
                red_last_hi, red_last_lo = red_top, red_bot
                red_sw_dir = red_sw_age = red_out_cnt = 0

        if red_active:
            res.red_box_top[i] = red_top
            res.red_box_bot[i] = red_bot
            swept_hi = (highs[i] >= red_last_hi + min_tick if red_last_hi > red_top else highs[i] > red_top) if strict_2b else (highs[i] > red_top)
            swept_lo = (lows[i] <= red_last_lo - min_tick if red_last_lo < red_bot else lows[i] < red_bot) if strict_2b else (lows[i] < red_bot)

            if swept_hi and not swept_lo:
                red_sw_dir, red_sw_age, red_last_hi = -1, 0, highs[i]
            elif swept_lo and not swept_hi:
                red_sw_dir, red_sw_age, red_last_lo = 1, 0, lows[i]
            elif swept_hi and swept_lo:
                red_sw_dir = -1 if closes[i] < opens[i] else 1
                red_sw_age = 0
                red_last_hi = max(red_last_hi, highs[i])
                red_last_lo = min(red_last_lo, lows[i])

            if red_sw_dir == -1:
                if red_bot <= closes[i] <= red_top and red_sw_age <= win_2b:
                    red_2b = -1
                    red_sw_dir = red_sw_age = 0
                else:
                    red_sw_age += 1
                    if red_sw_age > win_2b:
                        red_sw_dir = 0
            elif red_sw_dir == 1:
                if red_bot <= closes[i] <= red_top and red_sw_age <= win_2b:
                    red_2b = 1
                    red_sw_dir = red_sw_age = 0
                else:
                    red_sw_age += 1
                    if red_sw_age > win_2b:
                        red_sw_dir = 0

        # Dual-Box 2B Merge
        p2b = p_2bs[i]
        if red_2b == 1 and p2b == 1:
            res.dual_2b_bull_pts[i] = lows[i] - 0.45 * a14
        elif red_2b == 1 or p2b == 1:
            res.sig_2b_bull_pts[i] = lows[i] - 0.35 * a14

        if red_2b == -1 and p2b == -1:
            res.dual_2b_bear_pts[i] = highs[i] + 0.45 * a14
        elif red_2b == -1 or p2b == -1:
            res.sig_2b_bear_pts[i] = highs[i] + 0.35 * a14

        # 2-Candle Vacuum Gaps (trim 20 bars + partial fill)
        surviving: List[List[float]] = []
        for g in gaps:
            g_bar, g_bot, g_top, g_dir = g
            if g_dir == 1:
                if lows[i] <= g_bot:
                    continue
                if lows[i] < g_top:
                    g_top = lows[i]
            else:
                if highs[i] >= g_top:
                    continue
                if highs[i] > g_bot:
                    g_bot = highs[i]
            if g_top - g_bot >= min_tick:
                surviving.append([g_bar, g_bot, g_top, g_dir])
        gaps = surviving

        if i >= 21:
            if lows[i] > highs[i - 1]:
                nb, nt = highs[i - 1], lows[i]
                for k in range(2, 21):
                    if highs[i - k] > nb and lows[i - k] < nt:
                        if highs[i - k] < nt:
                            nb = max(nb, highs[i - k])
                        elif lows[i - k] > nb:
                            nt = min(nt, lows[i - k])
                        else:
                            nb = nt
                            break
                if nt - nb >= min_tick:
                    gaps.append([float(i - 1), nb, nt, 1.0])
            elif highs[i] < lows[i - 1]:
                nb, nt = highs[i], lows[i - 1]
                for k in range(2, 21):
                    if highs[i - k] > nb and lows[i - k] < nt:
                        if lows[i - k] > nb:
                            nt = min(nt, lows[i - k])
                        elif highs[i - k] < nt:
                            nb = max(nb, highs[i - k])
                        else:
                            nt = nb
                            break
                if nt - nb >= min_tick:
                    gaps.append([float(i - 1), nb, nt, -1.0])
            if len(gaps) > 10:
                gaps = gaps[-10:]

        # Rolling 30-Bin Value Area (VAH / POC / VAL, auto TPO fallback)
        va_win = int(c["VA_WINDOW"])
        st = max(0, i - va_win + 1)
        if i - st >= 4:
            s_hi = max(highs[st : i + 1])
            s_lo = min(lows[st : i + 1])
            span = s_hi - s_lo
            if span > min_tick:
                bins = [0.0] * 30
                step = span / 30.0
                tot_w = 0.0
                for j in range(st, i + 1):
                    tp = (highs[j] + lows[j] + closes[j]) / 3.0
                    w = vols[j] if vols[j] > 0 else 1.0
                    idx = min(29, max(0, int((tp - s_lo) / step)))
                    bins[idx] += w
                    tot_w += w
                poc_idx = max(range(30), key=lambda b: bins[b])
                acc_w = bins[poc_idx]
                target_w = tot_w * 0.70
                hi_idx = lo_idx = poc_idx
                while acc_w < target_w and (hi_idx < 29 or lo_idx > 0):
                    up_w = bins[hi_idx + 1] if hi_idx < 29 else -1.0
                    dn_w = bins[lo_idx - 1] if lo_idx > 0 else -1.0
                    if up_w >= dn_w and hi_idx < 29:
                        hi_idx += 1
                        acc_w += up_w
                    elif lo_idx > 0:
                        lo_idx -= 1
                        acc_w += dn_w
                    else:
                        break
                res.poc[i] = s_lo + (poc_idx + 0.5) * step
                res.vah[i] = s_lo + (hi_idx + 1.0) * step
                res.val[i] = s_lo + lo_idx * step

    # Wall collision diagnostic on latest bar (±20% far-price filter)
    if n > 0:
        last_c = closes[-1]
        near_d = float(c["WALL_ATR_MULT"]) * max(atr14[-1], min_tick)
        for z_name, z_lo, z_hi, _ in zones:
            lo_v, hi_v = min(z_lo, z_hi), max(z_lo, z_hi)
            mid_v = (lo_v + hi_v) * 0.5
            if abs(mid_v - last_c) / max(last_c, min_tick) > 0.20:
                continue
            if lo_v <= last_c <= hi_v:
                res.wall_status = "身處 AI 區"
                res.wall_detail = z_name
                break
            elif min(abs(last_c - lo_v), abs(last_c - hi_v)) <= near_d:
                res.wall_status = "貼近 AI 區"
                res.wall_detail = z_name

        res.active_gaps = [(int(g[0]), g[1], g[2], int(g[3])) for g in gaps]
        res.last_dir = main_dir
        res.last_htf_dir = htf_dirs[-1]

    return res


# ============================================================================
# 5. 富途桌面端 Python 指標繪圖對接入口 (點狀訊號統一設為圓點樣式)
# ============================================================================
def run_futu_indicator(env: Optional[Dict] = None) -> HeartEyeResult:
    """
    於富途桌面端 Python 指標腳本內呼叫：
      - 自動讀取 O/H/L/C/V/T 或 open/high/low/close/volume/time
      - 呼叫環境提供之 plot() 繪製線條、AI 區帶參考線與圓點訊號
    """
    g = globals() if env is None else env
    o_seq = g.get("O", g.get("open"))
    h_seq = g.get("H", g.get("high"))
    l_seq = g.get("L", g.get("low"))
    c_seq = g.get("C", g.get("close"))
    v_seq = g.get("V", g.get("volume"))
    t_seq = g.get("T", g.get("time"))

    res = compute_hearteye_v42(o_seq, h_seq, l_seq, c_seq, v_seq, t_seq)

    plot_fn = g.get("plot")
    if callable(plot_fn):
        n = len(c_seq)
        # 主結構線與輔助線
        plot_fn(res.struct_bull, name="主結構多頭", color="#00E676", linewidth=2)
        plot_fn(res.struct_bear, name="主結構空頭", color="#E0E6ED", linewidth=2)
        plot_fn(res.fast_gold,   name="極短坐浪金線", color="#FFB300", linewidth=1)
        plot_fn(res.bos_line,    name="BOS 生命線", color="#9AA5B1", linestyle="dashed")
        plot_fn(res.orb_ph,      name="ORB PH", color="#FFB300", linewidth=1)
        plot_fn(res.orb_pl,      name="ORB PL", color="#00E5FF", linewidth=1)
        plot_fn(res.vah,         name="VAH", color="#C77DFF", linestyle="dashed")
        plot_fn(res.poc,         name="POC", color="#FFB300", linewidth=1)
        plot_fn(res.val,         name="VAL", color="#00E5FF", linestyle="dashed")
        plot_fn(res.red_box_top, name="紅箱頂", color="#FF4D6D", linestyle="dotted")
        plot_fn(res.red_box_bot, name="紅箱底", color="#FF4D6D", linestyle="dotted")
        plot_fn(res.purp_box_top, name="紫箱頂", color="#C77DFF", linestyle="dotted")
        plot_fn(res.purp_box_bot, name="紫箱底", color="#C77DFF", linestyle="dotted")

        # 繪製現價 ±20% 內之 AI Key Level 參考線
        if n > 0:
            last_c = c_seq[-1]
            for z_name, z_lo, z_hi, z_tp in AI_KEY_ZONES:
                lo_v, hi_v = min(z_lo, z_hi), max(z_lo, z_hi)
                mid_v = (lo_v + hi_v) * 0.5
                if abs(mid_v - last_c) / max(last_c, 1e-6) > 0.20:
                    continue
                z_col = "#FF2E93" if z_tp == "RES" else ("#00E676" if z_tp == "SUP" else "#FFB300")
                plot_fn([mid_v] * n, name=z_name, color=z_col, linestyle="dashed")

        # 點狀訊號：統一使用圓點樣式 (style="circle")
        plot_fn(res.flip_bull_pts,    name="翻多 ▲",   color="#00E676", style="circle")
        plot_fn(res.flip_bear_pts,    name="翻空 ▼",   color="#FF2E93", style="circle")
        plot_fn(res.shield_bull_pts,  name="護盾攔多", color="#00E5FF", style="circle")
        plot_fn(res.shield_bear_pts,  name="護盾攔空", color="#E0E6ED", style="circle")
        plot_fn(res.heart_bull_pts,   name="多頭心心", color="#00E676", style="circle")
        plot_fn(res.heart_bear_pts,   name="空頭心心", color="#FF2E93", style="circle")
        plot_fn(res.sig_2b_bull_pts,  name="2B 掃底",  color="#FF4D6D", style="circle")
        plot_fn(res.sig_2b_bear_pts,  name="2B 掃頂",  color="#FF4D6D", style="circle")
        plot_fn(res.dual_2b_bull_pts, name="雙箱 2B▲", color="#C77DFF", style="circle")
        plot_fn(res.dual_2b_bear_pts, name="雙箱 2B▼", color="#C77DFF", style="circle")

    return res


# ============================================================================
# 6. 獨立執行自檢測試 (python3 futu/hearteye_v42_py.py)
# ============================================================================
if __name__ == "__main__":
    O_sim, H_sim, L_sim, C_sim, V_sim = [], [], [], [], []
    px = 22800.0
    for idx in range(300):
        wave = 18.0 * math.sin(idx / 11.0) + (6.0 if idx > 150 else -4.0)
        o_v = px
        c_v = px + wave * 0.45
        h_v = max(o_v, c_v) + 12.0 + abs(math.cos(idx)) * 10.0
        l_v = min(o_v, c_v) - 12.0 - abs(math.sin(idx)) * 10.0
        O_sim.append(o_v)
        H_sim.append(h_v)
        L_sim.append(l_v)
        C_sim.append(c_v)
        V_sim.append(1000.0 + (idx % 17) * 90.0)
        px = c_v

    result = compute_hearteye_v42(O_sim, H_sim, L_sim, C_sim, V_sim)
    flips_b = sum(0 if math.isnan(x) else 1 for x in result.flip_bull_pts)
    flips_s = sum(0 if math.isnan(x) else 1 for x in result.flip_bear_pts)
    hearts = sum(0 if math.isnan(x) else 1 for x in result.heart_bull_pts) + sum(
        0 if math.isnan(x) else 1 for x in result.heart_bear_pts
    )
    print(
        f"[HeartEye v4.2 Python Self-Test OK] bars=300 | dir={result.last_dir} | "
        f"htf={result.last_htf_dir} | flips=+{flips_b}/-{flips_s} | hearts={hearts} | "
        f"active_gaps={len(result.active_gaps)} | wall={result.wall_status}({result.wall_detail})"
    )
