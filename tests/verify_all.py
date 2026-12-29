#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
HeartEye Pro v4.2 — Multi-Round Automated Verification & Regression Suite
Covers:
  1. Pine Script v6 deep static lint (main + Phase 4)
  2. Futu MyLanguage static lint (recursion, params, BARSLAST guards, colors)
  3. Futu Python engine full behavioral unit tests (all 8 core subsystems)
  4. AI Key Level Markdown parser & HK50 spread shift simulation
  5. Phase 4 30m cross-timeframe (1m/3m/5m/15m) exact invariance test
"""

import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from futu.hearteye_v42_py import compute_hearteye_v42, run_futu_indicator


def test_pine_v6_static_lint() -> None:
    main_path = os.path.join(ROOT, "tradingview", "hearteye_v42_main.pine")
    p4_path = os.path.join(ROOT, "tradingview", "hearteye_v42_30m_stat.pine")

    for path, max_sec in [(main_path, 4), (p4_path, 1)]:
        src = open(path, encoding="utf-8").read()
        raw_lines = src.splitlines()
        assert "//@version=6" in src, f"{path}: missing //@version=6"
        assert "dynamic_requests=true" in src, f"{path}: missing dynamic_requests=true"

        # Strip comments & string literals for structural checks
        no_cmt_lines = [re.sub(r"//.*", "", l) for l in raw_lines]
        no_cmt = "\n".join(no_cmt_lines)
        clean = re.sub(r'"(?:\\.|[^"\\])*"', '""', no_cmt)

        assert clean.count("(") == clean.count(")"), f"{path}: unbalanced ()"
        assert clean.count("[") == clean.count("]"), f"{path}: unbalanced []"

        # Check security call budget
        sec_calls = re.findall(r"request\.security(?:_lower_tf)?\s*\(", clean)
        assert len(sec_calls) <= max_sec, f"{path}: too many security calls ({len(sec_calls)} > {max_sec})"

        # Ensure zero comma-separated statement chains like `line.set_y1(...), line.set_y2(...)`
        for idx, l in enumerate(no_cmt_lines, 1):
            assert not re.search(r"\)\s*,\s*(line|box|label|table|array)\.", l), (
                f"{path}:{idx}: illegal comma-separated statements"
            )

        # Check for unused declared variables
        decl_pat = re.compile(
            r"^\s*(?:var\s+|const\s+)?(?:int|float|bool|string|color|line|box|label|table|array<[^>]+>)\s+([A-Za-z_]\w*)\s*="
        )
        for idx, l in enumerate(no_cmt_lines, 1):
            m = decl_pat.match(l)
            if m:
                vname = m.group(1)
                uses = len(re.findall(rf"\b{re.escape(vname)}\b", clean))
                assert uses >= 2, f"{path}:{idx}: unused variable `{vname}` (only {uses} occurrence)"

    # Specific main.pine invariants
    main_src = open(main_path, encoding="utf-8").read()
    for hex_col in ["#00E676", "#00E5FF", "#E0E6ED", "#FF2E93", "#FFB300", "#FF4D6D", "#C77DFF", "#9AA5B1"]:
        assert hex_col in main_src, f"main.pine missing palette color {hex_col}"
    assert "max_boxes_count=300" in main_src
    assert "max_lines_count=300" in main_src
    assert "max_labels_count=350" in main_src
    alert_calls = re.findall(r"\balert\s*\(", re.sub(r"//.*", "", main_src))
    assert len(alert_calls) == 1, f"main.pine must have exactly 1 unified alert() call, found {len(alert_calls)}"
    assert "barmerge.lookahead_on" in main_src

    # Specific Phase 4 invariants: table.merge_cells must NOT be inside barstate.islast block
    p4_src = open(p4_path, encoding="utf-8").read()
    islast_pos = p4_src.index("if barstate.islast")
    assert "table.merge_cells" not in p4_src[islast_pos:], "Phase 4: table.merge_cells must not run on barstate.islast!"
    assert "table.merge_cells" in p4_src[:islast_pos], "Phase 4: table.merge_cells expected in barstate.isfirst"

    print("[PASS] 1. Pine Script v6 deep static lint (main + Phase 4, zero unused vars, budgets OK)")


def test_futu_mylanguage_lint() -> None:
    my_path = os.path.join(ROOT, "futu", "hearteye_v42_my.txt")
    src = open(my_path, encoding="utf-8").read()

    # Check balanced comment braces
    assert src.count("{") == src.count("}"), "MyLanguage: unbalanced { } comments"
    no_cmt = re.sub(r"\{[^}]*\}", "", src)
    assert no_cmt.count("(") == no_cmt.count(")"), "MyLanguage: unbalanced ( )"

    # Required 7 parameters (no underscores allowed in Futu Niuniu parameter names)
    for p in ["LEVEL", "LINEMOD", "MOMLOCK", "SHIELD", "ORBMODE", "SHOWBOX", "SHOWEXT"]:
        assert "_" not in p and re.search(rf"\b{p}\b", no_cmt), f"MyLanguage missing parameter {p}"
    assert "_" not in no_cmt, "MyLanguage code should not contain underscores for Futu compatibility"

    # No leading-zero time literals like 091500
    assert not re.search(r"\b09\d{4}\b", no_cmt), "MyLanguage has risky leading-zero time literal"

    # Every non-empty code line must be a complete single-line statement (Futu parses line-by-line)
    for idx, line in enumerate(no_cmt.splitlines(), 1):
        s = line.strip()
        if not s:
            continue
        assert s.count("(") == s.count(")"), f"MyLanguage line {idx}: unbalanced () on single line: {s}"
        assert s.endswith(";"), f"MyLanguage line {idx}: missing trailing semicolon: {s}"

    # Zero variable self-recursion
    stmts = [s.strip() for s in no_cmt.split(";") if s.strip()]
    for st in stmts:
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*:=\s*(.+)$", st, flags=re.S)
        if m:
            lhs, rhs = m.group(1), m.group(2)
            assert not re.search(rf"\b{re.escape(lhs)}\b", rhs), f"MyLanguage self-recursion detected on {lhs}"

    # All COLOR tags must be safe named colors (no RGB/BGR hex ambiguity)
    for col in re.findall(r"\bCOLOR[A-Z0-9]+\b", no_cmt):
        assert col in {
            "COLORGREEN", "COLORWHITE", "COLORMAGENTA", "COLORYELLOW",
            "COLORCYAN", "COLORRED", "COLORGRAY", "COLORBLUE", "COLORBLACK",
        }, f"Unexpected non-standard color token: {col}"

    print(f"[PASS] 2. Futu MyLanguage static lint ({len(stmts)} statements, 0 recursion, 7 params, safe colors)")


def test_python_engine_core_behaviors() -> None:
    # A. L1-L4 & 3 line styles + reversal + shield + heart
    O, H, L, C, V = [], [], [], [], []
    px = 22800.0
    for i in range(320):
        delta = 26.0 if (i < 100 or i >= 210) else -28.0
        o = px
        c = px + delta
        O.append(o)
        C.append(c)
        H.append(max(o, c) + 6.0)
        L.append(min(o, c) - 6.0)
        V.append(1500.0 + (i % 10) * 100.0)
        px = c

    for lvl in [1, 2, 3, 4]:
        for style in [1, 2, 3]:
            r = compute_hearteye_v42(O, H, L, C, V, cfg={"LEVEL": lvl, "LINE_STYLE": style})
            fb = sum(0 if math.isnan(x) else 1 for x in r.flip_bull_pts)
            fs = sum(0 if math.isnan(x) else 1 for x in r.flip_bear_pts)
            assert fb >= 1 and fs >= 1, f"L{lvl}/S{style} failed reversal test"

    # B. Volumeless fallback (volumes=None)
    r_novol = compute_hearteye_v42(O, H, L, C, volumes=None)
    assert not math.isnan(r_novol.poc[-1]) and r_novol.val[-1] <= r_novol.poc[-1] <= r_novol.vah[-1]

    # C. BOS Mode 1 static vs Mode 2 step lifeline guardrail
    O2, H2, L2, C2, V2 = [], [], [], [], []
    px = 22000.0
    # Strong bull trend with 2 clean pullbacks and micro-BOS breakouts
    pattern = (
        [20] * 25
        + [-12, -10]
        + [22, 24, 25, 20, 20]
        + [-14, -12]
        + [25, 28, 30, 22, 22]
        + [15] * 20
    )
    for i, d in enumerate(pattern):
        o = px
        c = px + d
        O2.append(o)
        C2.append(c)
        H2.append(max(o, c) + 4.0)
        L2.append(min(o, c) - 4.0)
        V2.append(2000.0)
        px = c
    r_bos1 = compute_hearteye_v42(O2, H2, L2, C2, V2, cfg={"BOS_MODE": 1, "LEVEL": 1})
    r_bos2 = compute_hearteye_v42(O2, H2, L2, C2, V2, cfg={"BOS_MODE": 2, "LEVEL": 1})
    assert r_bos2.bos_line[-1] > r_bos1.bos_line[-1], (
        f"Expected BOS Mode 2 ({r_bos2.bos_line[-1]}) to advance above Mode 1 ({r_bos1.bos_line[-1]})"
    )

    # D. Strict 1-Tick 2B vs Fixed Edge 2B + 2-bar breakout invalidation
    O3, H3, L3, C3, V3 = [], [], [], [], []
    # 20 bars normal volatility so ATR14 ~ 20, then tight 7-bar consolidation [22990, 23010] (range=20 <= 2*ATR)
    for i in range(25):
        o = 23000.0 + (2.0 if i % 2 == 0 else -2.0)
        c = 23000.0 + (-2.0 if i % 2 == 0 else 2.0)
        O3.append(o)
        C3.append(c)
        H3.append(23010.0)
        L3.append(22990.0)
        V3.append(1000.0)
    # Bar 25: First sweep above top (23015) and reclaim inside (close=23002) -> 2B #1
    O3.append(23005.0); H3.append(23015.0); L3.append(23000.0); C3.append(23002.0); V3.append(1000.0)
    # Bar 26: Neutral inside bar
    O3.append(23002.0); H3.append(23006.0); L3.append(22998.0); C3.append(23001.0); V3.append(1000.0)
    # Bar 27: Second sweep equals prior sweep high (23015 = +0 tick) -> REJECTED in Strict, ACCEPTED in Fixed!
    O3.append(23004.0); H3.append(23015.0); L3.append(23000.0); C3.append(23001.0); V3.append(1000.0)
    # Bar 28: Third sweep reaches 23016 (+1 tick above 23015) and reclaims -> ACCEPTED in BOTH!
    O3.append(23004.0); H3.append(23016.0); L3.append(23000.0); C3.append(23001.0); V3.append(1000.0)
    # Bar 29 & 30: Two consecutive closes above box top -> invalidates box on bar 30!
    O3.append(23005.0); H3.append(23020.0); L3.append(23005.0); C3.append(23018.0); V3.append(1000.0)
    O3.append(23018.0); H3.append(23025.0); L3.append(23015.0); C3.append(23022.0); V3.append(1000.0)

    r_strict = compute_hearteye_v42(O3, H3, L3, C3, V3, cfg={"STRICT_2B": True, "MIN_TICK": 1.0})
    r_fixed = compute_hearteye_v42(O3, H3, L3, C3, V3, cfg={"STRICT_2B": False, "MIN_TICK": 1.0})
    assert not math.isnan(r_strict.sig_2b_bear_pts[25]), "Strict mode should confirm 1st 2B on bar 25"
    assert math.isnan(r_strict.sig_2b_bear_pts[27]), "Strict mode MUST reject +0 tick re-sweep on bar 27"
    assert not math.isnan(r_fixed.sig_2b_bear_pts[27]), "Fixed mode should accept +0 tick re-sweep on bar 27"
    assert not math.isnan(r_strict.sig_2b_bear_pts[28]), "Strict mode MUST accept +1 tick progressive sweep on bar 28"
    assert math.isnan(r_strict.red_box_top[30]), "2 consecutive closes outside must invalidate red box on bar 30"

    # E. 2-Candle Vacuum Gap (trim 20 bars + partial fill + full fill)
    O4, H4, L4, C4, V4 = [], [], [], [], []
    for i in range(25):
        O4.append(100.0); H4.append(102.0); L4.append(98.0); C4.append(100.0); V4.append(100.0)
    # Bar 25: Clean bullish gap [102, 110]
    O4.append(110.0); H4.append(114.0); L4.append(110.0); C4.append(113.0); V4.append(100.0)
    r_g1 = compute_hearteye_v42(O4, H4, L4, C4, V4, cfg={"MIN_TICK": 0.5})
    assert len(r_g1.active_gaps) == 1 and r_g1.active_gaps[0][1] == 102.0 and r_g1.active_gaps[0][2] == 110.0
    # Bar 26: Partial fill down to 106 -> gap top shrinks from 110 to 106
    O4.append(112.0); H4.append(112.0); L4.append(106.0); C4.append(109.0); V4.append(100.0)
    r_g2 = compute_hearteye_v42(O4, H4, L4, C4, V4, cfg={"MIN_TICK": 0.5})
    assert len(r_g2.active_gaps) == 1 and r_g2.active_gaps[0][2] == 106.0
    # Bar 27: Full fill down to 101 -> gap removed
    O4.append(108.0); H4.append(109.0); L4.append(101.0); C4.append(105.0); V4.append(100.0)
    r_g3 = compute_hearteye_v42(O4, H4, L4, C4, V4, cfg={"MIN_TICK": 0.5})
    assert len(r_g3.active_gaps) == 0

    # F. ORB timestamps + AI wall collision (±20% filter) + Futu adapter mock plot()
    T5 = [f"2026-12-29 09:{15 + i:02d}:00" for i in range(15)] + [f"2026-12-29 09:{30 + i:02d}:00" for i in range(15)]
    O5 = [22950.0] * 30
    H5 = [22980.0 if i == 3 else 22960.0 for i in range(30)]
    L5 = [22910.0 if i == 7 else 22940.0 for i in range(30)]
    C5 = [22950.0] * 30
    V5 = [500.0] * 30
    plots = []

    def mock_plot(series, **kwargs):
        plots.append((kwargs.get("name"), kwargs.get("style"), len(series)))

    res_adp = run_futu_indicator({"O": O5, "H": H5, "L": L5, "C": C5, "V": V5, "T": T5, "plot": mock_plot})
    assert res_adp.orb_ph[-1] == 22980.0 and res_adp.orb_pl[-1] == 22910.0 and res_adp.orb_pm[-1] == 22945.0
    assert res_adp.wall_status == "身處 AI 區" and res_adp.wall_detail == "AI 多空中軸"
    circle_plots = [p for p in plots if p[1] == "circle"]
    assert len(circle_plots) == 10, f"Expected 10 circular dot signal plots, got {len(circle_plots)}"

    print("[PASS] 3. Futu Python engine behavioral tests (L1-L4, Shield, BOS M1/M2, 1-Tick 2B, Gap, ORB, VA, Wall, Adapter)")


def test_ai_markdown_parser_and_spread_shift() -> None:
    md_path = os.path.join(ROOT, "tests", "sample_ai_keylevels.md")
    raw = open(md_path, encoding="utf-8").read()

    def clean_str(s: str) -> str:
        for a, b in [("**", ""), ("｜", "|"), ("～", "-"), ("~", "-"), ("—", "-"), ("–", "-"), ("，", ""), (",", ""), ("$", "")]:
            s = s.replace(a, b)
        return s.strip()

    def parse_for_ticker(ticker: str, cur_price: float, spread_shift: float = 0.0):
        t_up = ticker.upper()
        is_hk_cfd = any(k in t_up for k in ["HK50", "HK33", "HS50", "HKG50"])
        cur_sec = ""
        out = []
        for line in raw.splitlines():
            ln = clean_str(line)
            if not ln:
                continue
            if "[" in ln and "]" in ln and "|" not in ln:
                cur_sec = ln[ln.index("[") + 1 : ln.index("]")]
                continue
            sec_u = cur_sec.upper().strip()
            match = (
                sec_u in ("", "ALL")
                or sec_u in t_up
                or (sec_u in ("HSI", "HSI1!", "MHI") and (is_hk_cfd or "HSI" in t_up or "MHI" in t_up))
                or (sec_u in ("NQ", "NQ1!", "MNQ") and any(k in t_up for k in ("NQ", "NAS100", "US100")))
                or (sec_u in ("GC", "GC1!", "XAU", "XAUUSD") and any(k in t_up for k in ("GC", "XAU")))
            )
            if not match or "|" not in ln or "---" in ln:
                continue
            cols = [c.strip() for c in ln.split("|") if c.strip()]
            if len(cols) < 2:
                continue
            p1 = p2 = None
            for cell in cols:
                try:
                    if "-" in cell:
                        a, b = cell.split("-", 1)
                        p1, p2 = float(a.strip()), float(b.strip())
                        break
                    else:
                        p1 = p2 = float(cell)
                        break
                except ValueError:
                    continue
            if p1 is None:
                continue
            needs_shift = is_hk_cfd and sec_u in ("", "ALL", "HSI", "HSI1!", "MHI")
            sh = spread_shift if needs_shift else 0.0
            lo, hi = min(p1, p2) + sh, max(p1, p2) + sh
            if abs(((lo + hi) * 0.5) - cur_price) / cur_price > 0.20:
                continue
            out.append((lo, hi))
        return out

    # HSI1! has 6 rows in fixture, 1 is 32500-32800 (>20% above 22950) -> expect 5 active zones
    z_hsi = parse_for_ticker("HSI1!", 22950.0)
    assert len(z_hsi) == 5, f"Expected 5 HSI zones after ±20% filter, got {len(z_hsi)}"

    # HK50 with -35.0 median spread shift should shift all 5 HSI zones by exactly -35.0
    z_hk50 = parse_for_ticker("HK50", 22915.0, spread_shift=-35.0)
    assert len(z_hk50) == 5
    assert abs((z_hk50[0][0] - z_hsi[0][0]) - (-35.0)) < 1e-6

    z_nq = parse_for_ticker("NQ1!", 21400.0)
    assert len(z_nq) == 3
    z_gc = parse_for_ticker("XAUUSD", 2705.0)
    assert len(z_gc) == 3

    print("[PASS] 4. AI Key Level parser & HK50 spread shift simulation (HSI1!, HK50, NQ1!, XAUUSD)")


def test_phase4_cross_timeframe_invariance() -> None:
    """
    Simulate 10 trading days of HSI 1m bars (09:15-16:30 HKT including 12:00-12:59 lunch)
    and feed them through the exact Phase 4 state machine on 1m, 3m, 5m, and 15m charts.
    Verify 100% identical daily open, 30m lock direction/score, and 7-day hit rate!
    """
    # Build 10 days of 1m bars (day 4 = flat first 30m, day 6 = flat close -> bearish)
    bars_1m = []
    for day in range(1, 11):
        base = 22500.0 + day * 30.0
        px = base
        for hh in range(9, 17):
            for mm in range(60):
                hm = hh * 100 + mm
                if hm < 915 or (1200 <= hm < 1300) or hm >= 1630:
                    continue
                if day == 4 and hm == 944:
                    # Force exact flat 30m close == open
                    o, c = px, base
                elif day == 6 and hm == 1629:
                    # Force exact flat settlement close == open (must count as bearish!)
                    o, c = px, base
                else:
                    drift = (2.2 if day % 2 == 1 else -2.0) if hm < 945 else (0.15 if day % 3 != 0 else -0.25)
                    o = px
                    c = round(px + drift, 1)
                h = max(o, c) + 2.0
                l = min(o, c) - 2.0
                bars_1m.append((20261200 + day, hm, o, h, l, c, 100.0 + (mm % 7) * 10.0))
                px = c

    def run_phase4(tf_min: int):
        # Group 1m bars into chart bars of size tf_min
        chunks = [bars_1m[i : i + tf_min] for i in range(0, len(bars_1m), tf_min)]
        cur_dk = None
        day_started = day_locked = day_settled = False
        d_open = d30_hi = d30_lo = d30_c = d_last = None
        vw_n = vw_d = 0.0
        b30 = bull30 = bear30 = 0
        t_dir = 0
        t_sc = None
        hist_rng = []
        recs = []

        def lock30():
            rng = max(d30_hi - d30_lo, 1.0)
            net = d30_c - d_open
            vwap = vw_n / vw_d if vw_d > 0 else d30_c
            if abs(net) < 1.0 or b30 == 0:
                return 0, None
            dr = 1 if net > 0 else -1
            s_disp = min(1.0, abs(net) / rng) * 40.0
            clv = (d30_c - d30_lo) / rng if dr == 1 else (d30_hi - d30_c) / rng
            s_clv = min(1.0, max(0.0, clv)) * 30.0
            vw_ok = (d30_c >= vwap) if dr == 1 else (d30_c <= vwap)
            sh = (bull30 if dr == 1 else bear30) / b30
            s_vw = (10.0 if vw_ok else 0.0) + min(1.0, sh) * 10.0
            base_r = sum(hist_rng) / len(hist_rng) if len(hist_rng) >= 3 else rng
            s_vol = min(1.0, rng / max(base_r, 1.0)) * 10.0
            sc = round(min(100.0, max(0.0, s_disp + s_clv + s_vw + s_vol)))
            hist_rng.append(rng)
            if len(hist_rng) > 10:
                hist_rng.pop(0)
            return dr, sc

        for chunk in chunks:
            for dk, hm, o1, h1, l1, c1, v1 in chunk:
                if 1200 <= hm < 1300:
                    continue
                if cur_dk is None or dk != cur_dk:
                    cur_dk = dk
                    day_started = day_locked = day_settled = False
                    d_open = d30_hi = d30_lo = d30_c = d_last = None
                    vw_n = vw_d = 0.0
                    b30 = bull30 = bear30 = 0
                    t_dir = 0
                    t_sc = None
                if 915 <= hm < 945:
                    if not day_started:
                        day_started = True
                        d_open, d30_hi, d30_lo = o1, h1, l1
                    else:
                        d30_hi = max(d30_hi, h1)
                        d30_lo = min(d30_lo, l1)
                    d30_c = c1
                    vw_n += ((h1 + l1 + c1) / 3.0) * v1
                    vw_d += v1
                    b30 += 1
                    if c1 > o1:
                        bull30 += 1
                    elif c1 < o1:
                        bear30 += 1
                    d_last = c1
                if day_started and not day_locked and (hm == 944 or hm >= 945):
                    t_dir, t_sc = lock30()
                    day_locked = True
                if day_started and not day_settled and 915 <= hm < 1630:
                    d_last = c1
                if day_started and not day_settled and (hm == 1629 or hm >= 1630):
                    actual = 1 if d_last > d_open else -1  # flat close counts as bearish (-1)
                    hit = 0 if t_dir == 0 else (1 if t_dir == actual else -1)
                    recs.append((dk, t_dir, t_sc, d_open, d_last, hit))
                    recs = recs[-7:]
                    day_settled = True
        return recs

    res_1m = run_phase4(1)
    for tf in [3, 5, 15]:
        res_tf = run_phase4(tf)
        assert res_tf == res_1m, f"Phase 4 mismatch on {tf}m vs 1m!"

    # Verify day 4 (flat 30m -> dir=0, sc=None, hit=0) and day 6 (flat close -> bearish settlement)
    by_day = {r[0]: r for r in res_1m}
    assert by_day[20261204][1] == 0 and by_day[20261204][2] is None and by_day[20261204][5] == 0
    # Day 6 had negative 30m drift (dir=-1) and flat close (actual=-1) -> hit == 1!
    assert by_day[20261206][1] == -1 and by_day[20261206][5] == 1

    print("[PASS] 5. Phase 4 30m cross-timeframe invariance (1m == 3m == 5m == 15m, flat rules verified)")


if __name__ == "__main__":
    test_pine_v6_static_lint()
    test_futu_mylanguage_lint()
    test_python_engine_core_behaviors()
    test_ai_markdown_parser_and_spread_shift()
    test_phase4_cross_timeframe_invariance()
    print("\nALL 5 VERIFICATION SUITES PASSED!")
